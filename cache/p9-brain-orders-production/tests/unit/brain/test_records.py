"""The journal records and their hash chain (brain plan task B4).

One strict model per record kind, ids checked against their formulas, structured fields only
where a decision is recorded, ABSTAIN never recorded as a direction, a sign-in code never
recorded, and a chain in which one flipped byte anywhere in a line breaks the chain at that line.
"""

import hashlib
import json
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import (
    PACK_REF,
    SYMBOL,
    P,
    forecast_model,
    full_quorum,
)
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE
from tests.unit.brain.record_builders import (
    AT_NS,
    EMPTY_SHA,
    OTHER_SHA,
    ai_call,
    call_result,
    direction_label,
    forecast_call,
    pooled,
    prediction,
    sample_records,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import (
    Candidate,
    NoDecisionReason,
    Skip,
    SkipReason,
    discussion_outcome,
    no_decision_outcome,
)
from trader_domain.brain_ids import cycle_id_of, decision_id_of, episode_id_of, request_id_of
from trader_domain.brain_outputs import ForecastStatus, PlanSide
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_MODELS,
    RECORD_PAIRS,
    AdminVerb,
    AiDispatchRecord,
    BrainAdminRecord,
    CandidateRecord,
    ChainError,
    ChainFault,
    CheckStatus,
    CycleStartedRecord,
    DecisionRecord,
    JournalEntry,
    JournalRecord,
    OutcomeLabelRecord,
    OutcomeView,
    PoolRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    SwitchReason,
    chain,
    read_entry,
    verify_chain,
)
from trader_domain.brain_targets import LabelStatus, VoidReason
from trader_domain.brain_wire import BrainReason, CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes

SAMPLES: Final = sample_records()
LEGACY_KIND_COUNT: Final = 17  # Accepted B4v1 corpus/order/hashes remain the original17.
LEGACY_KINDS: Final = (
    RecordKind.CYCLE_STARTED,
    RecordKind.CYCLE_SKIPPED,
    RecordKind.CYCLE_ABORTED,
    RecordKind.AI_CALL,
    RecordKind.POOL,
    RecordKind.CANDIDATE,
    RecordKind.DECISION,
    RecordKind.PREDICTION,
    RecordKind.OUTCOME_LABEL,
    RecordKind.SCORE,
    RecordKind.WEIGHT_SNAPSHOT,
    RecordKind.CALIBRATION_SNAPSHOT,
    RecordKind.PROVIDER_STATE,
    RecordKind.BRAIN_ADMIN,
    RecordKind.SECURITY_EVENT,
    RecordKind.DAY_ANCHOR,
    RecordKind.CHECKPOINT,
)


def entries() -> list[JournalEntry]:
    chained: list[JournalEntry] = []
    previous = GENESIS_HASH
    for kind in LEGACY_KINDS:
        record = SAMPLES[kind]
        entry = JournalEntry.seal(previous, record)
        chained.append(entry)
        previous = entry.record_hash
    return chained


LINES: Final = [entry.line() for entry in entries()]


def changed(record: JournalRecord, **fields: object) -> dict[str, Any]:
    """The fields of ``record`` with some replaced (for a model to validate again)."""
    data: dict[str, Any] = dict(record)
    data.update(fields)
    return data


# --- the kinds ----------------------------------------------------------------------------------


def test_every_kind_has_exactly_one_model() -> None:
    assert set(RECORD_MODELS) == set(RecordKind)
    assert set(SAMPLES) == set(RecordKind)
    for kind, model in RECORD_MODELS.items():
        assert model.model_fields["kind"].default is kind


@pytest.mark.parametrize("kind", list(RecordKind))
def test_every_record_reads_back_to_itself(kind: RecordKind) -> None:
    record = SAMPLES[kind]
    entry = JournalEntry.seal(GENESIS_HASH, record)
    again = read_entry(entry.line())
    assert again == entry
    assert again.line() == entry.line()
    assert RECORD_MODELS[kind].model_validate_json(canonical_bytes(record.body())) == record


@pytest.mark.parametrize("kind", list(RecordKind))
def test_a_record_refuses_an_unknown_field_and_a_float(kind: RecordKind) -> None:
    body = SAMPLES[kind].body()
    model = RECORD_MODELS[kind]
    with pytest.raises(ValidationError):
        model.model_validate_json(canonical_bytes({**body, "note": "x"}))
    with pytest.raises(ValidationError):
        model.model_validate_json(
            json.dumps({**json.loads(canonical_bytes(body)), "at_utc_ns": 1.5})
        )


# --- ids and digests are checked against their formulas -------------------------------------------


def test_a_cycle_record_names_its_own_boundary_and_pack() -> None:
    record = SAMPLES[RecordKind.CYCLE_STARTED]
    with pytest.raises(ValidationError, match="boundary"):
        CycleStartedRecord.model_validate(changed(record, cycle_id=cycle_id_of(AS_OF_MS + 1)))
    with pytest.raises(ValidationError, match="pack_ref"):
        CycleStartedRecord.model_validate(changed(record, pack_ref="pk_0000000000000000"))
    with pytest.raises(ValidationError, match="API-key"):
        CycleStartedRecord.model_validate(changed(record, providers=(P.ANTHROPIC_API,)))


def test_an_ai_call_record_names_its_own_request() -> None:
    with pytest.raises(ValidationError, match="another request"):
        ai_call(request_id=request_id_of(CYCLE, Role.FORECASTER, P.CLAUDE_CLI, 1))
    wrong = request_id_of(CYCLE, Role.FORECASTER, P.AGY_CLI, 0)
    with pytest.raises(ValidationError, match="request_id is not"):
        ai_call(request_id=wrong, result=call_result(request_id=wrong))
    with pytest.raises(ValidationError, match="names its episode"):
        ai_call(episode_id=episode_id_of(CYCLE, SYMBOL))
    with pytest.raises(ValidationError, match="names its pack"):
        ai_call(purpose=CallPurpose.PROBE)


def test_an_ai_call_record_checks_answers_and_only_answers() -> None:
    assert ai_call().check is CheckStatus.PARSED
    abstained = ai_call(
        check=CheckStatus.ABSTAIN,
        check_reason=BrainReason.INVALID_OUTPUT,
        check_message="forecasts[0].h1: up_pct + flat_pct + down_pct must be 98 to 102",
    )
    assert abstained.check_reason is BrainReason.INVALID_OUTPUT
    with pytest.raises(ValidationError, match="names its reason"):
        ai_call(check=CheckStatus.ABSTAIN)
    with pytest.raises(ValidationError, match="is checked"):
        ai_call(check=CheckStatus.NOT_CHECKED)
    failed = call_result(
        outcome=CallOutcome.ABSTAIN, reason=BrainReason.TIMEOUT, output_json=None,
        output_sha256=None, exit_code=None, signal=15,
    )  # fmt: skip
    assert ai_call(result=failed, check=CheckStatus.NOT_CHECKED).result.outcome is (
        CallOutcome.ABSTAIN
    )
    with pytest.raises(ValidationError, match="is checked"):
        ai_call(result=failed)


def test_a_discussion_call_is_in_its_episode_and_round() -> None:
    episode = episode_id_of(CYCLE, SYMBOL)
    request = request_id_of(episode, Role.RISK, P.CODEX_CLI, 0, round_no=1)
    record = ai_call(
        request_id=request,
        result=call_result(request_id=request, provider_id=P.CODEX_CLI),
        episode_id=episode,
        symbol=SYMBOL,
        role=Role.RISK,
        round_no=1,
        output_schema_id="brain.advisor.v1",
    )
    assert record.episode_id == episode
    with pytest.raises(ValidationError, match="round 1, 2 or 3"):
        ai_call(
            request_id=request_id_of(episode, Role.RISK, P.CODEX_CLI, 0),
            result=call_result(
                request_id=request_id_of(episode, Role.RISK, P.CODEX_CLI, 0),
                provider_id=P.CODEX_CLI,
            ),
            episode_id=episode,
            symbol=SYMBOL,
            role=Role.RISK,
        )


def test_a_prediction_names_its_own_id_and_keeps_no_free_text() -> None:
    record = prediction()
    assert record.status is ForecastStatus.FORECAST
    assert "rationale" not in json.dumps(json.loads(canonical_bytes(record.body())))
    assert record.plan is not None
    assert record.plan.side is PlanSide.LONG
    with pytest.raises(ValidationError, match="prediction_id"):
        PredictionRecord.model_validate(changed(record, model_id="other-model"))
    with pytest.raises(ValidationError, match="forecast call"):
        PredictionRecord.model_validate(
            changed(record, request_id=request_id_of(CYCLE, Role.FORECASTER, P.AGY_CLI, 0))
        )
    with pytest.raises(ValidationError, match="before the pack"):
        PredictionRecord.model_validate(changed(record, receipt_exch_ms=AS_OF_MS - 1))


def test_an_abstain_prediction_carries_no_probability_and_no_side() -> None:
    # Property (d) on the record: an ABSTAIN row is never LONG, SHORT or HOLD.
    raw = forecast_model().model_dump(mode="json")
    raw["forecasts"][0].update(
        status="ABSTAIN",
        abstain_reason="CONFLICTING_SIGNALS",
        plan={**raw["forecasts"][0]["plan"], "side": "NONE", "order_kind": "NONE",
              "entry": "", "stop": "", "take_profit": ""},
    )  # fmt: skip
    row = forecast_model(raw).forecasts[0]
    record = PredictionRecord.of_row(row, forecast_call(), at_utc_ns=AT_NS)
    assert record.status is ForecastStatus.ABSTAIN
    assert (record.h1, record.h4, record.confidence_pct, record.regime_view, record.plan) == (
        None, None, None, None, None,
    )  # fmt: skip
    forecast_record = prediction()
    with pytest.raises(ValidationError, match="ABSTAIN row none"):
        PredictionRecord.model_validate(
            changed(
                forecast_record, status=ForecastStatus.ABSTAIN, abstain_reason=row.abstain_reason
            )
        )
    with pytest.raises(ValidationError, match="all its parts"):
        PredictionRecord.model_validate(changed(forecast_record, plan=None))


def test_the_pool_record_is_the_pool_and_its_hash() -> None:
    result = pooled()
    record = PoolRecord.of(result, cycle_id=CYCLE, at_utc_ns=AT_NS)
    assert record.pool_sha256 == result.sha256()
    assert canonical_bytes(record.pool.model_dump(mode="python")) == canonical_bytes(result.view())
    with pytest.raises(ValidationError, match="pool_sha256"):
        PoolRecord.model_validate(changed(record, pool_sha256=OTHER_SHA))


def test_the_candidate_record_holds_the_gates_verdict() -> None:
    result = pooled()
    chosen = CandidateRecord.of(
        result, Candidate(result.subject, PlanSide.LONG, result.probs[0], result.diversity,
                          result.sha256()),
        cycle_id=CYCLE, at_utc_ns=AT_NS,
    )  # fmt: skip
    assert chosen.episode_id == episode_id_of(CYCLE, SYMBOL)
    skipped = CandidateRecord.of(result, Skip(SkipReason.NO_EDGE), cycle_id=CYCLE, at_utc_ns=AT_NS)
    assert (skipped.episode_id, skipped.side, skipped.skip_reason) == (
        None,
        None,
        SkipReason.NO_EDGE,
    )
    with pytest.raises(ValueError, match="another pool"):
        CandidateRecord.of(
            result, Candidate(result.subject, PlanSide.LONG, result.probs[0], result.diversity,
                              OTHER_SHA),
            cycle_id=CYCLE, at_utc_ns=AT_NS,
        )  # fmt: skip
    with pytest.raises(ValidationError, match="a SKIP has no side"):
        CandidateRecord.model_validate(changed(skipped, side=PlanSide.LONG))


def test_the_decision_record_is_the_outcome_with_its_ids() -> None:
    record = SAMPLES[RecordKind.DECISION]
    assert isinstance(record, DecisionRecord)
    assert record.outcome.action is not None
    with pytest.raises(ValidationError, match="decision_id"):
        DecisionRecord.model_validate(
            changed(record, decision_id=decision_id_of(episode_id_of(CYCLE, "ETHUSDT")))
        )
    none = DecisionRecord.of(
        no_decision_outcome(NoDecisionReason.LATE, pack_ref=PACK_REF, symbol=SYMBOL),
        cycle_id=CYCLE,
        at_utc_ns=AT_NS,
    )
    assert (none.outcome.action, none.outcome.reason) == (None, NoDecisionReason.LATE)


def test_a_vetoed_decision_is_recorded_as_the_systems_no_trade() -> None:
    vetoed = discussion_outcome(
        full_quorum("ENTER_LONG", "BLOCKING"), pack_ref=PACK_REF, symbol=SYMBOL
    )
    record = DecisionRecord.of(vetoed, cycle_id=CYCLE, at_utc_ns=AT_NS)
    view = record.outcome.model_dump(mode="python")
    assert OutcomeView.model_validate_json(canonical_bytes(view)) == record.outcome
    with pytest.raises(ValidationError, match="the risk veto gives NO_TRADE"):
        OutcomeView.model_validate_json(canonical_bytes({**view, "action": "ENTER_LONG"}))
    with pytest.raises(ValidationError, match="SYSTEM's NO_TRADE"):
        OutcomeView.model_validate_json(canonical_bytes({**view, "source": "FINAL"}))


def test_an_outcome_view_never_holds_an_abstain_vote_or_a_no_decision_action() -> None:
    view = SAMPLES[RecordKind.DECISION].body()["outcome"]
    assert isinstance(view, dict)
    votes = [dict(vote) for vote in view["votes"]]
    votes[0]["stance"] = "ABSTAIN"
    with pytest.raises(ValidationError, match="ABSTAIN is absent"):
        OutcomeView.model_validate_json(canonical_bytes({**view, "votes": votes}))
    no_decision = {**view, "kind": "NO_DECISION", "reason": "AI_UNAVAILABLE"}
    with pytest.raises(ValidationError, match="NO_DECISION a reason"):
        OutcomeView.model_validate_json(canonical_bytes(no_decision))


def test_a_label_record_names_its_own_id_and_is_never_pending() -> None:
    record = SAMPLES[RecordKind.OUTCOME_LABEL]
    assert isinstance(record, OutcomeLabelRecord)
    with pytest.raises(ValidationError, match="label_id"):
        OutcomeLabelRecord.model_validate(changed(record, horizon_s=14_400))
    with pytest.raises(ValidationError, match="PENDING"):
        OutcomeLabelRecord.of_direction(
            direction_label(LabelStatus.PENDING), subject_id=record.subject_id, horizon_s=3_600,
            at_utc_ns=AT_NS,
        )  # fmt: skip
    with pytest.raises(ValidationError, match="VOID"):
        OutcomeLabelRecord.model_validate(changed(record, void_reason=VoidReason.GAP))
    with pytest.raises(ValidationError, match="prd_ or dec_"):
        OutcomeLabelRecord.model_validate(changed(record, subject_id=CYCLE))


def test_a_snapshot_record_carries_the_hash_of_its_snapshot() -> None:
    record = SAMPLES[RecordKind.SCORE]
    with pytest.raises(ValidationError, match="score_sha256"):
        ScoreRecord.model_validate(changed(record, score_sha256=OTHER_SHA))


def test_a_provider_state_record_is_a_transition() -> None:
    record = SAMPLES[RecordKind.PROVIDER_STATE]
    with pytest.raises(ValidationError, match="transition"):
        ProviderStateRecord.model_validate(changed(record, previous=ProviderBookState.QUOTA))
    with pytest.raises(ValidationError, match="DISABLED"):
        ProviderStateRecord.model_validate(
            changed(record, state=ProviderBookState.DISABLED, until_utc_ns=None)
        )
    with pytest.raises(ValidationError, match="cooldown"):
        ProviderStateRecord.model_validate(
            changed(record, state=ProviderBookState.ERROR, until_utc_ns=None)
        )


def test_an_admin_record_never_holds_a_code_only_its_length() -> None:
    record = SAMPLES[RecordKind.BRAIN_ADMIN]
    code = changed(
        record, verb=AdminVerb.SIGNIN_CODE, provider_id=P.CLAUDE_CLI, account_id=ACCOUNT,
        terms_status=None, code_chars=64,
    )  # fmt: skip
    assert BrainAdminRecord.model_validate(code).code_chars == 64
    with pytest.raises(ValidationError):
        BrainAdminRecord.model_validate({**code, "code": "paste-me-1234"})
    with pytest.raises(ValidationError, match="length"):
        BrainAdminRecord.model_validate(changed(record, code_chars=64))
    with pytest.raises(ValidationError, match="code_chars"):
        BrainAdminRecord.model_validate({**code, "code_chars": 7})
    with pytest.raises(ValidationError, match="terms shown"):
        BrainAdminRecord.model_validate(changed(record, terms_status=None))
    with pytest.raises(ValidationError, match="switch reason"):
        BrainAdminRecord.model_validate(changed(record, switch_reason=SwitchReason.BLOCKED))
    with pytest.raises(ValidationError, match="HUMAN"):
        BrainAdminRecord.model_validate(changed(record, actor="SYSTEM"))


# --- the chain ----------------------------------------------------------------------------------


def test_the_record_hash_is_the_sha256_of_prev_hash_and_record() -> None:
    record = SAMPLES[RecordKind.CYCLE_ABORTED]
    text = json.dumps(
        {"prev_hash": GENESIS_HASH, "record": json.loads(canonical_bytes(record.body()))},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    assert chain(GENESIS_HASH, record) == hashlib.sha256(text.encode("ascii")).hexdigest()
    assert chain(EMPTY_SHA, record) != chain(GENESIS_HASH, record)
    with pytest.raises(ValueError, match="hex"):
        chain("A" * 64, record)


def test_a_whole_journal_verifies_from_genesis() -> None:
    chained = verify_chain(LINES)
    # The legacy corpus is the original 17 kinds in order; AI_DISPATCH/CYCLE_FINISHED are additive.
    assert [entry.record.kind for entry in chained] == list(LEGACY_KINDS)
    assert tuple(kind for kind in RecordKind if kind in LEGACY_KINDS) == LEGACY_KINDS
    assert chained[0].prev_hash == GENESIS_HASH
    with pytest.raises(ChainError) as start:
        verify_chain(LINES, start=EMPTY_SHA)
    assert (start.value.position, start.value.fault) == (0, ChainFault.LINK_BROKEN)


def test_a_missing_or_moved_line_breaks_the_link_after_it() -> None:
    with pytest.raises(ChainError) as missing:
        verify_chain([*LINES[:5], *LINES[6:]])
    assert (missing.value.position, missing.value.fault) == (5, ChainFault.LINK_BROKEN)
    with pytest.raises(ChainError) as moved:
        verify_chain([LINES[1], LINES[0], *LINES[2:]])
    assert moved.value.position == 0


@pytest.mark.parametrize("target", [0, 5, LEGACY_KIND_COUNT - 1])
def test_a_replayed_line_breaks_the_chain_at_the_replay(target: int) -> None:
    # A line written twice (a retried append) is never skipped as a harmless duplicate.
    with pytest.raises(ChainError) as replayed:
        verify_chain([*LINES[: target + 1], LINES[target], *LINES[target + 1 :]])
    assert (replayed.value.position, replayed.value.fault) == (target + 1, ChainFault.LINK_BROKEN)


def flipped(line: bytes, index: int) -> bytes:
    tampered = bytearray(line)
    tampered[index] ^= 0x01
    return bytes(tampered)


@pytest.mark.parametrize("target", [2, 3, 6])
def test_one_flipped_byte_anywhere_in_a_line_breaks_the_chain_at_that_line(target: int) -> None:
    # Every byte of a small line (CYCLE_ABORTED), of the largest (AI_CALL) and of the DECISION:
    # the line itself is refused (judged against the hash before it), the next is never reached.
    previous = verify_chain(LINES[:target])[-1].record_hash
    line = LINES[target]
    for index in range(len(line)):
        with pytest.raises(ChainError) as broken:
            verify_chain([flipped(line, index), LINES[target + 1]], start=previous)
        assert broken.value.position == 0, index


@pytest.mark.parametrize("target", range(LEGACY_KIND_COUNT))
def test_a_flipped_byte_in_any_record_breaks_the_whole_journal_there(target: int) -> None:
    line = LINES[target]
    with pytest.raises(ChainError) as broken:
        verify_chain([*LINES[:target], flipped(line, len(line) // 2), *LINES[target + 1 :]])
    assert broken.value.position == target


@pytest.mark.parametrize(
    ("line", "fault"),
    [
        (b"{" * 40, ChainFault.NOT_JSON),
        (b'{"prev_hash":"x","record":{}}', ChainFault.BAD_ENTRY),
        (
            canonical_bytes({"prev_hash": GENESIS_HASH, "record": {"kind": "TRADE"},
                             "record_hash": GENESIS_HASH}),
            ChainFault.UNKNOWN_KIND,
        ),
        (
            canonical_bytes({"prev_hash": GENESIS_HASH, "record": {"kind": "CYCLE_ABORTED"},
                             "record_hash": GENESIS_HASH}),
            ChainFault.BAD_RECORD,
        ),
        (b" " * (512 * 1024 + 1), ChainFault.TOO_LARGE),
    ],
    ids=["not-json", "not-an-entry", "unknown-kind", "bad-record", "too-large"],
)  # fmt: skip
def test_a_line_that_is_not_an_entry_is_refused(line: bytes, fault: ChainFault) -> None:
    with pytest.raises(ChainError) as refused:
        read_entry(line, position=7)
    assert (refused.value.position, refused.value.fault) == (7, fault)


def test_a_line_must_be_canonical_and_carry_its_own_hash() -> None:
    entry = entries()[0]
    spaced = json.dumps(json.loads(entry.line()), sort_keys=True).encode("ascii")
    with pytest.raises(ChainError) as loose:
        read_entry(spaced)
    assert loose.value.fault is ChainFault.NOT_CANONICAL
    wrong = JournalEntry(entry.prev_hash, entry.record, OTHER_SHA)
    with pytest.raises(ChainError) as mismatch:
        read_entry(wrong.line())
    assert mismatch.value.fault is ChainFault.HASH_MISMATCH


def test_the_sample_journal_has_a_pinned_tip() -> None:
    # Golden: the canonical bytes of every sample record and the chain formula. A change of any
    # record's shape or of the chain changes this value (and needs a new record version).
    assert verify_chain(LINES)[-1].record_hash == GOLDEN_TIP


GOLDEN_TIP: Final = "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5"


# AI_DISPATCH is additive; the old17-byte corpus and its literal GOLDEN_TIP above stay unchanged.


def test_dispatch_kind_is_appended_without_replacing_old_v1_corpus() -> None:
    legacy_kinds = (*LEGACY_KINDS, RecordKind.AI_DISPATCH)
    assert legacy_kinds[-1] is RecordKind.AI_DISPATCH
    assert tuple(kind for kind in RecordKind if kind in legacy_kinds) == legacy_kinds
    later_kinds = (
        RecordKind.CYCLE_FINISHED,
        RecordKind.AI_INVOCATION,
        RecordKind.ACCOUNT_OPERATION,
        RecordKind.CANARY_VERDICT,
        RecordKind.INSTALLATION_OBSERVATION,
        RecordKind.VERSION_STATUS_CONSUMPTION,
        RecordKind.MANAGEMENT_REVIEW,
    )
    assert tuple(kind for kind in RecordKind if kind in later_kinds) == later_kinds
    original_v1_kinds = (
        *legacy_kinds,
        RecordKind.ACCOUNT_OPERATION,
        RecordKind.CANARY_VERDICT,
        RecordKind.INSTALLATION_OBSERVATION,
        RecordKind.VERSION_STATUS_CONSUMPTION,
        RecordKind.MANAGEMENT_REVIEW,
    )
    assert (
        tuple(kind for kind, version in RECORD_PAIRS if version == 1 and kind in original_v1_kinds)
        == original_v1_kinds
    )
    assert len(entries()) == LEGACY_KIND_COUNT
    assert len(legacy_kinds) == LEGACY_KIND_COUNT + 1
    assert verify_chain(LINES)[-1].record_hash == GOLDEN_TIP


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("context_generation", True),
        ("deadline_utc_ns", True),
        ("charter_sha256", None),
        ("request_id", "req2_" + "0" * 26),
        ("context_ref", "../other"),
        ("provider_id", P.AGY_CLI),
        ("pack_ref", "pk_0000000000000000"),
    ],
)
def test_dispatch_record_refuses_unbound_or_forged_metadata(field: str, value: object) -> None:
    record = SAMPLES[RecordKind.AI_DISPATCH]
    with pytest.raises(ValidationError):
        AiDispatchRecord.model_validate(changed(record, **{field: value}), strict=True)


def test_dispatch_record_encodes_only_metadata_not_prompt_or_account_email() -> None:
    record = SAMPLES[RecordKind.AI_DISPATCH]
    assert type(record) is AiDispatchRecord
    line = JournalEntry.seal(GENESIS_HASH, record).line()
    assert read_entry(line).record == record
    assert b"system_text" not in line
    assert b"user_text" not in line
    assert b"email" not in line


def test_records_pins_its_subject_constants() -> None:
    assert RecordKind.CANARY_VERDICT.value == "CANARY_VERDICT"


def test_records_pins_its_subject_constants_2() -> None:
    assert RecordKind.INSTALLATION_OBSERVATION.value == "INSTALLATION_OBSERVATION"
    assert RecordKind.VERSION_STATUS_CONSUMPTION.value == "VERSION_STATUS_CONSUMPTION"
