"""Per-call CODE review from original journal facts; all inputs are synthetic DATA.

No inference, native admission, credentials, lesson authority or financial effect
is supplied here. The separate original test retains the actual production
compiler/queue/INVALID/repair causal lifetime.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_scores as score_data
from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    changed,
    evidence_pack,
    forecast_answer,
    symbol_facts,
    text,
)
from tests.unit.brain.test_original_timing_runtime import ready
from tests.unit.brain.test_pack import _review as legacy_review
from tests.unit.brain.test_prompt_compiler import envelope, prompt_guard, route
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse the actual opt-in STATUS owner fixture.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.agent.brain.scores import scored_join
from trader.agent.brain.self_review import SelfReviewOverlay, _allocate, build_self_review
from trader.sys.service.brain_packs import PackStore, PackStoreError
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    MAX_PACK_BYTES,
    SELF_REVIEW_MAX_BYTES,
    Calibration,
    EvidencePack,
    FormatMistake,
    InvalidOutputs,
    LateAnswers,
    OmittedByBudgetV1,
    OutcomeClass,
    RepairOutcome,
    ScopedCalibrationV2,
    SelfReview,
    SelfReviewV2,
    pack_bytes,
)
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiDispatchRecord,
    AiDispatchRecordV3,
    CheckStatus,
    JournalEntry,
    OutcomeLabelRecord,
    PredictionRecord,
    ScoreRecord,
)
from trader_domain.brain_scoring import cell_score
from trader_domain.brain_wire import (
    MAX_FRAME_BYTES,
    MAX_SYSTEM_TEXT_BYTES,
    MAX_USER_TEXT_BYTES,
    BrainReason,
    LinkFrame,
    LinkVerb,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from trader_domain.brain_records import JournalRecord


P = ProviderId.CLAUDE_CLI
OTHER_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
BASE = evidence_pack()
NOW_NS = old.AT_NS + NS_PER_S
DEADLINE_NS = NOW_NS + 150 * NS_PER_S


def completed(  # noqa: PLR0913 -- Explicit synthetic original identities, not a fake completion type.
    index: int,
    *,
    provider: ProviderId = P,
    account: str = ACCOUNT,
    role: Role = Role.FORECASTER,
    attempt: int = 0,
    message: str | None = None,
    reason: BrainReason = BrainReason.INVALID_OUTPUT,
    deadline: int = DEADLINE_NS,
    raw: str = "{}",
) -> AiCallRecord:
    cycle = cycle_id_of(AS_OF_MS + index * 1000)
    episode = None if role is Role.FORECASTER else episode_id_of(cycle, "BTCUSDT")
    round_no = 0 if episode is None else 3
    request = request_id_of(episode or cycle, role, provider, attempt, round_no=round_no)
    at = old.AT_NS + index * 1000
    return old.ai_call(
        at_utc_ns=at,
        request_id=request,
        cycle_id=cycle,
        episode_id=episode,
        symbol=None if episode is None else "BTCUSDT",
        role=role,
        round_no=round_no,
        attempt=attempt,
        output_schema_id="brain.forecast.v1" if episode is None else "brain.decision.v1",
        deadline_utc_ns=deadline,
        result=old.call_result(
            request_id=request,
            provider_id=provider,
            account_id=account,
            output_json=raw,
            output_sha256=hashlib.sha256(raw.encode("ascii")).hexdigest(),
            started_utc_ns=at - 2,
            received_utc_ns=at - 1,
            latency_ms=1,
        ),
        check=CheckStatus.PARSED if message is None else CheckStatus.ABSTAIN,
        check_reason=None if message is None else reason,
        check_message=message,
    )


def review_of(  # noqa: PLR0913 -- Original cuts and callee identity remain independently testable.
    entries: Sequence[JournalEntry],
    *,
    market: EvidencePack = BASE,
    provider: ProviderId = P,
    account: str = ACCOUNT,
    role: Role = Role.FORECASTER,
    model: str = old.MODEL,
    cli: str | None = "2.1.292",
    now_ns: int = NOW_NS,
    cut_ms: int = AS_OF_MS,
    load: Callable[[str], EvidencePack | None] | None = None,
) -> SelfReviewOverlay:
    return build_self_review(
        entries,
        provider_id=provider,
        account_id=account,
        role=role,
        model_id=model,
        cli_version=cli,
        market_pack=market,
        as_of_utc_ns=now_ns,
        as_of_exch_ms=cut_ms,
        round_deadline_s=150,
        load_pack={BASE.content_sha256(): BASE}.get if load is None else load,
    )


def overlay_pack(market: EvidencePack, selected: SelfReviewOverlay) -> EvidencePack:
    return EvidencePack.seal(
        as_of_exch_ms=market.as_of_exch_ms,
        symbols=market.symbols,
        self_review=selected.review,
    )


def test_original_subject_prefix_counts_messages_lateness_and_repair() -> None:
    own = completed(1, message="original validator fact")
    repair = completed(1, attempt=1)
    rows = score_data.sealed(
        (
            own,
            completed(2, account=OTHER_ACCOUNT, message="foreign account"),
            completed(3, provider=ProviderId.CODEX_CLI, message="foreign provider"),
            completed(4, role=Role.FINAL, message="foreign role"),
            repair,
            completed(5, message="original late", reason=BrainReason.LATE),
        )
    )
    review = review_of(rows).review
    assert isinstance(review, SelfReview)
    assert review.invalid_outputs == InvalidOutputs(
        count_7d=1,
        last=(FormatMistake(message="original validator fact", repair=RepairOutcome.REPAIRED),),
    )
    assert review.late_answers == LateAnswers(answers_7d=3, late_7d=1, round_deadline_s=150)
    assert review.calibration == review.confident_misses == review.lessons == INSUFFICIENT_DATA
    document = canonical_bytes(review.model_dump(mode="python"))
    assert b"foreign" not in document
    different_deadline = score_data.sealed((own, completed(1, attempt=1, deadline=DEADLINE_NS + 1)))
    unchanged = review_of(different_deadline).review
    assert unchanged is not None
    assert isinstance(unchanged.invalid_outputs, InvalidOutputs)
    assert unchanged.invalid_outputs.last[0].repair is RepairOutcome.NOT_ATTEMPTED


def test_captured_prefix_is_stable_and_reopen_uses_same_actual_journal(tmp_path: Path) -> None:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    clock = ManualClock(NOW_NS)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        journal.append(completed(1, message="first actual validator"))
        prefix = journal.replay()
        original = review_of(prefix)
        journal.append(completed(2, message="later actual validator"))
        latest = review_of(journal.replay())
        assert review_of(prefix) == original
        assert original != latest
        tip = journal.tip
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as reopened:
        assert reopened.tip == tip
        assert review_of(reopened.replay()) == latest
    assert original.review is not None
    assert latest.review is not None
    assert isinstance(original.review.invalid_outputs, InvalidOutputs)
    assert isinstance(latest.review.invalid_outputs, InvalidOutputs)
    assert original.review.invalid_outputs.count_7d == 1
    assert latest.review.invalid_outputs.count_7d == 2


def test_recent_window_does_not_guess_after_clock_backstep_or_quote_raw_output() -> None:
    raw = '{"untrusted":"not the validator message"}'
    own = completed(1, message="exact CODE message", raw=raw)
    entries = score_data.sealed((own,))
    selected = review_of(entries).review
    assert selected is not None
    assert b"not the validator" not in canonical_bytes(selected.model_dump(mode="python"))
    stepped = review_of(entries, now_ns=own.at_utc_ns - 1).review
    assert stepped is not None
    assert stepped.invalid_outputs == stepped.late_answers == INSUFFICIENT_DATA
    expired = review_of(entries, now_ns=own.at_utc_ns + 8 * 86400 * NS_PER_S).review
    assert expired is not None
    assert isinstance(expired.invalid_outputs, InvalidOutputs)
    assert expired.invalid_outputs.count_7d == 0


def scored_world(count: int = 30) -> score_data.World:
    records: list[JournalRecord] = []
    packs: dict[str, EvidencePack] = {}
    answer = score_data.Answer(
        P, h1=(80, 10, 10), outcome=OutcomeClass.DOWN, horizons=score_data.BOTH
    )
    for index in range(count):
        pack, original = score_data.cycle_records(index, (answer,))
        value = changed(
            forecast_answer(pack), "forecasts.0.h1", {"up_pct": 80, "flat_pct": 10, "down_pct": 10}
        )
        value = changed(value, "forecasts.0.h4", {"up_pct": 80, "flat_pct": 10, "down_pct": 10})
        value = changed(value, "forecasts.0.confidence_pct", 80)
        raw = text(value)
        records.extend(
            (
                original[0],
                score_data.call_record(index, answer, pack, raw),
                *score_data.predictions(index, answer, pack, raw),
                *(row for row in original if isinstance(row, OutcomeLabelRecord)),
            )
        )
        packs[pack.content_sha256()] = pack
    return score_data.World(tuple(records), packs)


def scored_publication(given: score_data.World, cut: int) -> tuple[ScoreRecord, ...]:
    rows = scored_join(given.entries, load_pack=given.packs.get, as_of_ms=cut).rows
    snapshots: list[ScoreRecord] = []
    for cell in sorted({row.cell for row in rows}, key=lambda cell: cell.horizon_s):
        score = cell_score(
            cell,
            tuple(row.row for row in rows if row.cell == cell),
            as_of_ms=cut,
            cadence_s=score_data.CADENCE_MS // 1000,
        )
        snapshots.append(
            ScoreRecord(at_utc_ns=cut * NS_PER_MS, score=score, score_sha256=score.sha256())
        )
    return tuple(snapshots)


def calibration_of(given: score_data.World, cut: int) -> tuple[ScopedCalibrationV2, ...]:
    selected = review_of(
        given.entries,
        model="model-a",
        cut_ms=cut,
        now_ns=(cut + 1) * NS_PER_MS,
        load=given.packs.get,
    ).review
    assert isinstance(selected, SelfReviewV2)
    assert isinstance(selected.calibration, tuple)
    return selected.calibration


def other_account(record: JournalRecord) -> JournalRecord:
    if isinstance(record, AiCallRecord):
        value = record.model_dump(mode="python")
        value["result"]["account_id"] = OTHER_ACCOUNT
        return AiCallRecord.model_validate(value, strict=True)
    if isinstance(record, PredictionRecord):
        return PredictionRecord.model_validate(
            {**record.model_dump(mode="python"), "account_id": OTHER_ACCOUNT}, strict=True
        )
    return record


def snapshot_facts(snapshot: ScoreRecord, capsys: pytest.CaptureFixture[str]) -> str:
    """Bounded synthetic source facts remain visible in the official run log."""
    score = snapshot.score
    facts = canonical_bytes(
        {
            "cell": score.cell.model_dump(mode="python"),
            "as_of_ms": score.as_of_ms,
            "n_forecast": score.n_forecast,
            "population_n": score.skill_all.n,
            "n_eff": score.skill_all.n_eff,
        }
    ).decode("ascii")
    with capsys.disabled():
        print("SELF_REVIEW_ORIGINAL_SCORE " + facts)  # noqa: T201 -- Bounded synthetic producer facts for the official causal log.
    return facts


def test_calibration_reuses_original_population_per_target_horizon_and_latest_cut(
    capsys: pytest.CaptureFixture[str],
) -> None:
    given = scored_world()
    cut = score_data.ready_ms(29, score_data.FOUR_HOURS_S)
    scores = scored_publication(given, cut)
    older = scored_publication(given, score_data.ready_ms(28))
    published = given.plus(*scores, *older)  # A later arrival has an older source cut.
    rows = calibration_of(published, cut)
    assert [(row.target_version, row.horizon_s) for row in rows] == [(1, 3600), (1, 14400)]
    for row, snapshot in zip(rows, scores, strict=True):
        facts = snapshot_facts(snapshot, capsys)
        assert snapshot.score.n_forecast == snapshot.score.skill_all.n == 30, facts
        if row.horizon_s == 3600:
            assert snapshot.score.skill_all.n_eff >= 30, facts
        if snapshot.score.skill_all.n_eff < 30:
            assert row.calibration == INSUFFICIENT_DATA, facts
            continue
        assert isinstance(row.calibration, Calibration)
        assert row.calibration.n_eff == int(snapshot.score.skill_all.n_eff)
        assert sum(bucket.n for bucket in row.calibration.buckets) == 30
        assert row.calibration.buckets[0].stated_pct == 80
        assert row.calibration.buckets[0].realised_pct == 0
    selected = review_of(
        published.entries, model="model-a", cut_ms=cut, now_ns=cut * NS_PER_MS, load=given.packs.get
    ).review
    assert selected is not None
    assert isinstance(selected.confident_misses, tuple)
    assert len(selected.confident_misses) == 5
    assert all(row.confidence_pct == row.stated_pct == 80 for row in selected.confident_misses)
    assert all(row.actual is OutcomeClass.DOWN for row in selected.confident_misses)


def test_later_label_and_foreign_account_do_not_enter_original_calibration_population(
    capsys: pytest.CaptureFixture[str],
) -> None:
    given = scored_world(40)
    cut = score_data.ready_ms(39, score_data.FOUR_HOURS_S)
    removed = tuple(
        row
        for row in given.records
        if isinstance(row, OutcomeLabelRecord)
        and row.subject_id
        == next(
            item.prediction_id
            for item in given.records
            if isinstance(item, PredictionRecord)
            and item.cycle_id == cycle_id_of(score_data.boundary(39))
            and item.symbol == "BTCUSDT"
        )
    )
    prefix = score_data.World(
        tuple(row for row in given.records if row not in removed), given.packs
    )
    snapshots = scored_publication(prefix, cut)
    published = prefix.plus(*snapshots, *removed)
    rows = calibration_of(published, cut)
    for row, snapshot in zip(rows, snapshots, strict=True):
        facts = snapshot_facts(snapshot, capsys)
        assert snapshot.score.n_forecast == snapshot.score.skill_all.n == 39, facts
        if row.horizon_s == 3600:
            assert snapshot.score.skill_all.n_eff >= 30, facts
        if snapshot.score.skill_all.n_eff < 30:
            assert row.calibration == INSUFFICIENT_DATA, facts
            continue
        assert isinstance(row.calibration, Calibration)
        assert row.calibration.n_eff == int(snapshot.score.skill_all.n_eff), facts
        assert sum(bucket.n for bucket in row.calibration.buckets) == 39, facts
    foreign_pack, foreign = score_data.cycle_records(40, (score_data.Answer(P),))
    changed_records = tuple(other_account(record) for record in foreign)
    # This foreign source is physically after the publication and deliberately
    # unavailable from its loader; it cannot poison the earlier own population.
    assert foreign_pack.content_sha256() not in published.packs
    later = published.plus(*changed_records)
    backwards_cut = score_data.ready_ms(40)  # H1 is one hour before the original H4 cut.
    assert backwards_cut < cut
    backwards = review_of(
        later.entries,
        model="model-a",
        cut_ms=backwards_cut,
        now_ns=backwards_cut * NS_PER_MS,
        load=given.packs.get,
    ).review
    assert backwards is not None
    assert backwards.calibration == INSUFFICIENT_DATA
    assert calibration_of(later, score_data.ready_ms(40, score_data.FOUR_HOURS_S)) == rows


@pytest.mark.parametrize("different", ["account", "model", "cli", "missing_cli", "missing_pack"])
def test_calibration_never_borrows_an_incompatible_or_missing_population(different: str) -> None:
    given = scored_world()
    cut = score_data.ready_ms(29, score_data.FOUR_HOURS_S)
    if different == "account":
        given = score_data.World(tuple(other_account(row) for row in given.records), given.packs)
    published = given.plus(*scored_publication(given, cut), completed(100, message="own format"))
    selected = review_of(
        published.entries,
        model="other-model" if different == "model" else "model-a",
        cli=None if different == "missing_cli" else "3.0.0" if different == "cli" else "2.1.292",
        cut_ms=cut,
        now_ns=cut * NS_PER_MS,
        load=(lambda _sha: None) if different == "missing_pack" else given.packs.get,
    ).review
    assert selected is not None
    assert isinstance(selected.invalid_outputs, InvalidOutputs)
    assert selected.invalid_outputs.count_7d == 1
    if isinstance(selected.calibration, tuple):
        assert all(row.calibration == INSUFFICIENT_DATA for row in selected.calibration)
    else:
        assert selected.calibration == INSUFFICIENT_DATA


def test_old_review_golden_and_default_compiler_bytes_are_unchanged() -> None:
    review = SelfReview(
        invalid_outputs=INSUFFICIENT_DATA,
        late_answers=INSUFFICIENT_DATA,
        calibration=INSUFFICIENT_DATA,
        confident_misses=INSUFFICIENT_DATA,
        lessons=INSUFFICIENT_DATA,
    )
    assert canonical_bytes(review.model_dump(mode="python")) == (
        b'{"calibration":"INSUFFICIENT_DATA","confident_misses":"INSUFFICIENT_DATA",'
        b'"invalid_outputs":"INSUFFICIENT_DATA","late_answers":"INSUFFICIENT_DATA",'
        b'"lessons":"INSUFFICIENT_DATA"}'
    )
    compiled = compile_forecast_call(route(), CYCLE, BASE, DEADLINE_NS, 0, None)
    requested = compiled.prepared.outbound_request()
    assert requested.user_text.encode("ascii") == (
        b'{"pack":' + pack_bytes(BASE) + b',"validator_message":null}'
    )
    assert compiled.original_pack_document == pack_bytes(BASE)
    assert "self_review_omission" not in envelope(requested)


def large_values() -> dict[str, object]:
    given = legacy_review(misses=5)
    return {
        **given.model_dump(mode="python"),
        "invalid_outputs": InvalidOutputs(
            count_7d=3,
            last=tuple(
                FormatMistake(message=letter * 200, repair=RepairOutcome.NOT_ATTEMPTED)
                for letter in "abc"
            ),
        ),
        "lessons": tuple(letter * 300 for letter in "defg"),
    }


def test_byte_selection_retains_whole_known_sections_in_order_with_explicit_reason() -> None:
    selected = _allocate(large_values(), BASE)
    assert selected.omission is None
    assert isinstance(selected.review, SelfReviewV2)
    assert isinstance(selected.review.invalid_outputs, InvalidOutputs)
    assert tuple(row.message for row in selected.review.invalid_outputs.last) == tuple(
        letter * 200 for letter in "abc"
    )
    assert isinstance(selected.review.late_answers, LateAnswers)
    assert isinstance(selected.review.calibration, Calibration)
    assert selected.review.confident_misses == legacy_review(misses=5).confident_misses
    assert isinstance(selected.review.lessons, OmittedByBudgetV1)
    assert selected.review.lessons.reason == "SELF_REVIEW_BYTE_CAP"
    assert len(canonical_bytes(selected.review.model_dump(mode="python"))) <= SELF_REVIEW_MAX_BYTES
    packed = overlay_pack(BASE, selected)
    assert EvidencePack.model_validate_json(pack_bytes(packed), strict=True) == packed
    assert packed.content_sha256() == BASE.content_sha256()


def test_v2_requires_its_closed_discriminator_and_unique_typed_scopes() -> None:
    selected = _allocate(large_values(), BASE)
    assert isinstance(selected.review, SelfReviewV2)
    document = selected.review.model_dump(mode="python")
    for changed_value in (
        {key: value for key, value in document.items() if key != "schema_id"},
        {**document, "schema_id": "brain.self_review.v3"},
        {**document, "lessons": {"state": "OMITTED_BY_BUDGET", "reason": "MODEL_QUOTA"}},
        {
            **document,
            "lessons": {
                "state": "OMITTED_BY_BUDGET",
                "reason": "SELF_REVIEW_BYTE_CAP",
                "text": "extra",
            },
        },
    ):
        with pytest.raises(ValidationError):
            SelfReviewV2.model_validate(changed_value, strict=True)
    scoped = ScopedCalibrationV2(target_version=1, horizon_s=3600, calibration=INSUFFICIENT_DATA)
    with pytest.raises(ValidationError, match="unique and ascending"):
        SelfReviewV2.model_validate({**document, "calibration": (scoped, scoped)}, strict=True)


def almost_full_market() -> EvidencePack:
    fixed = symbol_facts("AAAUSDT", "67000", bars=200)

    def at(count: int) -> EvidencePack:
        return evidence_pack(fixed, symbol_facts("BBBUSDT", "67000", bars=count))

    first = len(pack_bytes(at(1)))
    step = len(pack_bytes(at(2))) - first
    count = (MAX_PACK_BYTES - first) // step + 1
    base = at(count)
    assert 0 <= MAX_PACK_BYTES - len(pack_bytes(base)) < step
    return base


def test_full_market_stays_unchanged_and_wrapper_fits_actual_wire_caps(tmp_path: Path) -> None:
    base = almost_full_market()
    selected = review_of((), market=base)
    assert selected.review is None
    assert selected.omission == OmittedByBudgetV1(
        state="OMITTED_BY_BUDGET", reason="EVIDENCE_PACK_BYTE_CAP"
    )
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    original = pack_bytes(base)
    repair = "missing field; " * 13 + "check"
    assert len(repair) == 200
    with PackStore(directory) as store:
        receipt = store.put(base)
        compiled = compile_forecast_call(
            route(),
            CYCLE,
            base,
            DEADLINE_NS,
            1,
            repair,
            self_review_omission=selected.omission,
        )
        request = compiled.prepared.outbound_request()
        visible = envelope(request, repair)
        assert visible["self_review_omission"] == selected.omission.model_dump(mode="python")
        assert visible["pack"]["self_review"] is None
        assert "self_review" not in visible["pack"]["sections"]
        assert compiled.original_pack_document == original
        assert store.get(receipt.content_sha256) == base
        assert pack_bytes(base) == original
        # The existing native codecs enforce the real limits; no reserve or
        # reduction of the market document makes this previously valid call fit.
        assert (MAX_USER_TEXT_BYTES, MAX_SYSTEM_TEXT_BYTES, MAX_FRAME_BYTES) == (
            98304,
            32768,
            524288,
        )
        assert len(request.user_text.encode("ascii")) <= MAX_USER_TEXT_BYTES
        assert len(request.system_text.encode("ascii")) <= MAX_SYSTEM_TEXT_BYTES
        assert len(encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, request))) - 4 <= MAX_FRAME_BYTES
        assert prompt_guard(request) is None


def test_reviewed_document_audit_and_guard_preserve_market_store(
    tmp_path: Path, owned_status_files: Path
) -> None:
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)
    benign = f"pack_ref={BASE.pack_ref} source=docs/spec/operations.md"
    own = score_data.sealed((completed(1, message=benign),))
    selected = review_of(own)
    reviewed = overlay_pack(BASE, selected)
    with PackStore(directory) as store:
        receipt = store.put(BASE)
        compiled = compile_forecast_call(route(), CYCLE, reviewed, DEADLINE_NS, 0, None)
        request = compiled.prepared.outbound_request()
        assert prompt_guard(request) is None
        assert benign in request.user_text
        assert compiled.original_pack_document == pack_bytes(reviewed)
        assert compiled.original_pack_document != pack_bytes(BASE)
        inspection = compiled.prepared.inspection()
        assert (
            inspection.full_pack_canonical_sha256
            == hashlib.sha256(pack_bytes(reviewed)).hexdigest()
        )
        assert (
            inspection.user_text_utf8_sha256
            == hashlib.sha256(request.user_text.encode("ascii")).hexdigest()
        )
        assert request.request_id == request_id_of(CYCLE, Role.FORECASTER, route().provider_id, 0)
        assert request.pack_sha256 == reviewed.content_sha256() == receipt.content_sha256
        assert store.get(receipt.content_sha256) == BASE
        with pytest.raises(PackStoreError):
            store.put(reviewed)

    async def guard() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            assert job.plan is not None
            assert job.pack is not None
            literal = "sk-" + "A" * 24
            unsafe = review_of(score_data.sealed((completed(1, message=literal),)))
            reviewed = overlay_pack(job.pack, unsafe)
            compiled = compile_forecast_call(
                rig.runtime.forecast_routes()[0],
                job.request.cycle_id,
                reviewed,
                job.request.deadline_utc_ns,
                0,
                None,
            )
            requested = compiled.prepared.outbound_request()
            assert literal in requested.user_text
            plan = compiled.plan(
                provider_id=P,
                episode_id=None,
                symbol=None,
                round_no=0,
                attempt=0,
                started_record_hash=job.plan.started_record_hash,
                episode_opened_record_hash=None,
                original_deadline=job.plan.original_deadline,
                at_utc_ns=rig.clock.now_utc_ns(),
            )
            before_budget = rig.runtime.budget.view(P)
            with pytest.raises(RuntimeRefusedError, match="PROMPT_REFUSED"):
                rig.runtime.submit(replace(job, request=requested, pack=reviewed, plan=plan))
            assert not any(
                isinstance(entry.record, AiCallPlannedRecord) for entry in rig.journal.replay()
            )
            assert not any(
                isinstance(entry.record, (AiDispatchRecord, AiDispatchRecordV3))
                and entry.record.request_id == requested.request_id
                for entry in rig.journal.replay()
            )
            assert all(
                literal.encode("ascii") not in entry.line() for entry in rig.journal.replay()
            )
            assert rig.runtime.budget.view(P) == before_budget
            assert rig.channel.sent.empty()

    # Native old-carrier short-literal coverage remains OPEN for the actual HB
    # union; this control proves only the original Core pre-append/debit guard.
    asyncio.run(guard())
