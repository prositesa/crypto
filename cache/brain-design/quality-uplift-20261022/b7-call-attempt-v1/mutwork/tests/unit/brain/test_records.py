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
    PACK,
    PACK_REF,
    SYMBOL,
    P,
    forecast_model,
    full_quorum,
)
from tests.unit.brain.pack_builders import ACCOUNT, AS_OF_MS, CYCLE, evidence_pack, symbol_facts
from tests.unit.brain.record_builders import (
    AT_NS,
    EMPTY_SHA,
    FORECAST_REQUEST,
    MODEL,
    OTHER_SHA,
    PACK_SHA,
    ai_call,
    call_result,
    direction_label,
    forecast_call,
    pooled,
    prediction,
    sample_records,
)
from trader_domain.brain_catalog import ProviderId, Role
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
from trader_domain.brain_pack import EvidencePack, SelfReview, pack_bytes
from trader_domain.brain_records import (
    ATTEMPT_REASONS,
    GENESIS_HASH,
    HANDOFF_OF_STAGE,
    NOT_SENT_STATES,
    RECORD_KINDS_V1,
    RECORD_MODELS,
    TEXT_PAIR_SCHEME,
    AdminVerb,
    AttemptBinding,
    AttemptError,
    AttemptEvent,
    AttemptFault,
    AttemptReason,
    AttemptStage,
    AttemptState,
    BrainAdminRecord,
    BrainRecord,
    CallAttemptRecord,
    CandidateRecord,
    ChainError,
    ChainFault,
    CheckpointRecord,
    CheckStatus,
    CycleStartedRecord,
    DecisionRecord,
    Handoff,
    JournalEntry,
    KindCount,
    OutcomeLabelRecord,
    OutcomeView,
    PoolRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    SwitchReason,
    attempt_states,
    chain,
    read_entry,
    text_pair_sha256,
    verify_chain,
)
from trader_domain.brain_targets import LabelStatus, VoidReason
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainReason,
    CallOutcome,
    CallPurpose,
    LinkFrame,
    LinkVerb,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict

# --- call attempt builders (task B7); SYNTHETIC values on the samples of record_builders --------

AGY_MODEL: Final = "gemini-2.5-pro"
SYSTEM_TEXT: Final = "charter\r\nr\u00f4le: FORECASTER, answer in JSON only"
"""A text with CRLF and a non-ASCII letter: hashed exactly as given, never normalised."""
OTHER_ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"


def envelope(pack: EvidencePack) -> str:
    """The user text of the B8 prompt binding: the canonical JSON envelope of the whole pack."""
    return canonical_bytes({"evidence_pack": loads_strict(pack_bytes(pack))}).decode("ascii")


def attempt_request(**changes: object) -> BrainCallRequest:
    """The forecast call to Claude of ``ai_call``, as core hands it to the link."""
    fields: dict[str, object] = {
        "request_id": FORECAST_REQUEST,
        "cycle_id": CYCLE,
        "role": Role.FORECASTER,
        "purpose": CallPurpose.DECISION,
        "output_schema_id": "brain.forecast.v1",
        "pack_sha256": PACK_SHA,
        "pack_ref": PACK_REF,
        "system_text": SYSTEM_TEXT,
        "user_text": envelope(PACK),
        "model_id": MODEL,
        "account_id": ACCOUNT,
        "deadline_utc_ns": AT_NS + 100_000_000_000,
    }
    fields.update(changes)
    return BrainCallRequest.model_validate(fields)


def frame_of(request: BrainCallRequest) -> bytes:
    """The exact frame core hands to the link for ``request`` (header included)."""
    decision = request.purpose is CallPurpose.DECISION
    verb = LinkVerb.CALL_REQUEST if decision else LinkVerb.PROBE_CANARY
    return encode_frame(LinkFrame(verb, request))


def binding(
    request: BrainCallRequest | None = None,
    *,
    provider: ProviderId = P.CLAUDE_CLI,
    symbol: str | None = None,
    round_no: int = 0,
    attempt: int = 0,
    pack: EvidencePack | None = PACK,
) -> AttemptBinding:
    """The binding of ``request`` (by default ``attempt_request()``), hashed from its frame."""
    chosen = attempt_request() if request is None else request
    return AttemptBinding.of_call(
        chosen,
        frame_of(chosen),
        pack,
        provider_id=provider,
        symbol=symbol,
        round_no=round_no,
        attempt=attempt,
    )


def forecaster(provider: ProviderId, model_id: str, attempt: int = 0) -> AttemptBinding:
    """The binding of the cycle's forecast call to ``provider``."""
    request = attempt_request(
        request_id=request_id_of(CYCLE, Role.FORECASTER, provider, attempt), model_id=model_id
    )
    return binding(request, provider=provider, attempt=attempt)


def attempt_sample() -> CallAttemptRecord:
    """The BEGIN of the cycle's forecast call to Gemini (agy): the sample of CALL_ATTEMPT."""
    return CallAttemptRecord.begin(forecaster(P.AGY_CLI, AGY_MODEL), at_utc_ns=AT_NS)


# The sample journal: the 17 records of the first vocabulary (record_builders), then CALL_ATTEMPT.
SAMPLES: Final = {**sample_records(), RecordKind.CALL_ATTEMPT: attempt_sample()}


def entries() -> list[JournalEntry]:
    chained: list[JournalEntry] = []
    previous = GENESIS_HASH
    for record in SAMPLES.values():
        entry = JournalEntry.seal(previous, record)
        chained.append(entry)
        previous = entry.record_hash
    return chained


LINES: Final = [entry.line() for entry in entries()]


def changed(record: BrainRecord, **fields: object) -> dict[str, Any]:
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
    assert [entry.record.kind for entry in chained] == list(RecordKind)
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


@pytest.mark.parametrize("target", range(len(RecordKind)))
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
    # CALL_ATTEMPT is appended after the first vocabulary: the tip of its 17 lines is unchanged.
    chained = verify_chain(LINES)
    assert chained[len(RECORD_KINDS_V1) - 1].record_hash == GOLDEN_TIP
    assert chained[-1].record_hash == GOLDEN_TIP_WITH_ATTEMPT


GOLDEN_TIP: Final = "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5"


GOLDEN_TIP_WITH_ATTEMPT: Final = "4ba2b19f9cce729027a521e13f78ecf28d69f44c83ba2c584a2d5283102c86d8"
"""The tip of the sample journal with the CALL_ATTEMPT sample appended (task B7)."""


# --- call attempts (task B7) --------------------------------------------------------------------

V1_KIND_VALUES: Final = (
    "CYCLE_STARTED", "CYCLE_SKIPPED", "CYCLE_ABORTED", "AI_CALL", "POOL", "CANDIDATE", "DECISION",
    "PREDICTION", "OUTCOME_LABEL", "SCORE", "WEIGHT_SNAPSHOT", "CALIBRATION_SNAPSHOT",
    "PROVIDER_STATE", "BRAIN_ADMIN", "SECURITY_EVENT", "DAY_ANCHOR", "CHECKPOINT",
)  # fmt: skip


def test_call_attempt_is_appended_after_the_first_vocabulary() -> None:
    kinds = list(RecordKind)
    assert [kind.value for kind in RECORD_KINDS_V1] == list(V1_KIND_VALUES)
    assert kinds == [*RECORD_KINDS_V1, RecordKind.CALL_ATTEMPT]
    assert RECORD_MODELS[RecordKind.CALL_ATTEMPT] is CallAttemptRecord
    assert verify_chain(LINES[: len(V1_KIND_VALUES)])[-1].record_hash == GOLDEN_TIP


def test_a_binding_hashes_the_exact_core_bytes() -> None:
    request = attempt_request()
    frame = frame_of(request)
    bound = binding(request)
    utf8 = SYSTEM_TEXT.encode("utf-8")
    assert bound.system_text_sha256 == hashlib.sha256(utf8).hexdigest()
    normalised = SYSTEM_TEXT.replace("\r\n", "\n").encode("utf-8")
    assert bound.system_text_sha256 != hashlib.sha256(normalised).hexdigest()
    assert bound.user_text_sha256 == hashlib.sha256(request.user_text.encode("utf-8")).hexdigest()
    pair = json.dumps(
        {"system_text": SYSTEM_TEXT, "user_text": request.user_text},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )  # fmt: skip
    assert bound.text_pair_sha256 == hashlib.sha256(pair.encode("ascii")).hexdigest()
    assert bound.text_pair_sha256 == text_pair_sha256(SYSTEM_TEXT, request.user_text)
    assert bound.text_pair_scheme == TEXT_PAIR_SCHEME == "core-text-pair-v1"
    # The frame hash covers the 4-byte header too.
    assert frame[:4] == len(frame[4:]).to_bytes(4, "big")
    assert bound.request_frame_sha256 == hashlib.sha256(frame).hexdigest()
    assert bound.full_pack_sha256 == hashlib.sha256(pack_bytes(PACK)).hexdigest()
    assert bound.pack_sha256 == PACK_SHA == PACK.content_sha256()
    hashes = (
        bound.pack_sha256, bound.full_pack_sha256, bound.system_text_sha256,
        bound.user_text_sha256, bound.text_pair_sha256, bound.request_frame_sha256,
    )  # fmt: skip
    assert len(set(hashes)) == len(hashes)
    with pytest.raises(TypeError):
        text_pair_sha256(SYSTEM_TEXT, b"pack")  # type: ignore[arg-type]


def test_a_self_review_moves_the_full_pack_and_text_hashes_but_not_the_market_hash() -> None:
    review = SelfReview(
        invalid_outputs="INSUFFICIENT_DATA", late_answers="INSUFFICIENT_DATA",
        calibration="INSUFFICIENT_DATA", confident_misses="INSUFFICIENT_DATA",
        lessons="INSUFFICIENT_DATA",
    )  # fmt: skip
    reviewed = evidence_pack(self_review=review)
    plain = binding()
    other = binding(attempt_request(user_text=envelope(reviewed)), pack=reviewed)
    assert (other.pack_sha256, other.pack_ref) == (plain.pack_sha256, plain.pack_ref)
    assert other.system_text_sha256 == plain.system_text_sha256
    moved = ("full_pack_sha256", "user_text_sha256", "text_pair_sha256", "request_frame_sha256")
    for name in moved:
        assert getattr(other, name) != getattr(plain, name), name


def test_a_binding_is_computed_from_the_request_its_frame_and_its_pack() -> None:
    request = attempt_request()
    frame = frame_of(request)
    later = frame_of(attempt_request(deadline_utc_ns=AT_NS + 1))
    btc_only = evidence_pack(symbol_facts())
    for wrong_frame in (frame[:-1], frame + b" ", later):
        with pytest.raises(ValueError, match="frame is not"):
            AttemptBinding.of_call(
                request, wrong_frame, PACK, provider_id=P.CLAUDE_CLI, symbol=None, round_no=0,
                attempt=0,
            )  # fmt: skip
    for wrong_pack in (btc_only, None):
        with pytest.raises(ValueError, match="pack is not"):
            AttemptBinding.of_call(
                request, frame, wrong_pack, provider_id=P.CLAUDE_CLI, symbol=None, round_no=0,
                attempt=0,
            )  # fmt: skip
    with pytest.raises(TypeError, match="frame its bytes"):
        AttemptBinding.of_call(
            request, bytearray(frame), PACK,  # type: ignore[arg-type]
            provider_id=P.CLAUDE_CLI, symbol=None, round_no=0, attempt=0,
        )  # fmt: skip
    with pytest.raises(TypeError, match="EvidencePack"):
        AttemptBinding.of_call(
            request, frame, PACK.model_dump(),  # type: ignore[arg-type]
            provider_id=P.CLAUDE_CLI, symbol=None, round_no=0, attempt=0,
        )  # fmt: skip


def test_a_probe_binding_names_no_pack_and_hashes_its_canary_frame() -> None:
    probe = attempt_request(purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None)
    bound = binding(probe, pack=None)
    assert (bound.pack_sha256, bound.pack_ref, bound.full_pack_sha256) == (None, None, None)
    canary = encode_frame(LinkFrame(LinkVerb.PROBE_CANARY, probe))
    assert bound.request_frame_sha256 == hashlib.sha256(canary).hexdigest()
    with pytest.raises(ValueError, match="pack is not"):
        binding(probe, pack=PACK)


def test_a_binding_names_its_own_request_and_pack() -> None:
    bound = binding()
    data = dict(bound)
    with pytest.raises(ValidationError, match="request_id is not"):
        AttemptBinding.model_validate({**data, "provider_id": P.AGY_CLI})
    with pytest.raises(ValidationError, match="names its episode"):
        AttemptBinding.model_validate({**data, "episode_id": episode_id_of(CYCLE, SYMBOL)})
    with pytest.raises(ValidationError, match="market pack"):
        AttemptBinding.model_validate({**data, "full_pack_sha256": None})
    with pytest.raises(ValidationError, match="pack_ref is not"):
        AttemptBinding.model_validate({**data, "pack_ref": "pk_0000000000000000"})
    with pytest.raises(ValidationError):
        AttemptBinding.model_validate({**data, "text_pair_scheme": "core-text-pair-v2"})
    episode = episode_id_of(CYCLE, SYMBOL)
    risk = attempt_request(
        request_id=request_id_of(episode, Role.RISK, P.CODEX_CLI, 0, round_no=1),
        role=Role.RISK,
        output_schema_id="brain.advisor.v1",
    )
    advisor = binding(risk, provider=P.CODEX_CLI, symbol=SYMBOL, round_no=1)
    assert (advisor.episode_id, advisor.symbol, advisor.round_no) == (episode, SYMBOL, 1)
    with pytest.raises(ValidationError, match="round 1, 2 or 3"):
        binding(risk, provider=P.CODEX_CLI, symbol=SYMBOL, round_no=0)


def test_the_attempt_vocabulary_is_closed_and_pinned() -> None:
    assert [item.value for item in AttemptEvent] == ["BEGIN", "LOCAL_REFUSAL"]
    assert [item.value for item in AttemptStage] == [
        "ADMISSION", "PRE_HANDOFF", "EXCHANGE", "RESPONSE", "CLEANUP",
    ]  # fmt: skip
    assert [item.value for item in Handoff] == ["NOT_ATTEMPTED", "ATTEMPTED"]
    table = {stage.value: sorted(item.value for item in items)
             for stage, items in ATTEMPT_REASONS.items()}  # fmt: skip
    assert table == {
        "ADMISSION": ["DEADLINE_EXHAUSTED", "DUPLICATE_REQUEST"],
        "PRE_HANDOFF": ["DEADLINE_EXHAUSTED"],
        "EXCHANGE": ["LINK_FAILED", "NO_RESPONSE"],
        "RESPONSE": ["FRAME_REFUSED", "RESPONSE_AFTER_DEADLINE", "RESULT_REFUSED"],
        "CLEANUP": ["CLEANUP_FAILED"],
    }
    assert set().union(*ATTEMPT_REASONS.values()) == set(AttemptReason)
    assert set(HANDOFF_OF_STAGE) == set(AttemptStage)
    not_sent = {stage for stage, handoff in HANDOFF_OF_STAGE.items()
                if handoff is Handoff.NOT_ATTEMPTED}  # fmt: skip
    assert not_sent == {AttemptStage.ADMISSION, AttemptStage.PRE_HANDOFF}


@pytest.mark.parametrize("stage", list(AttemptStage))
@pytest.mark.parametrize("reason", list(AttemptReason))
def test_a_refusal_names_a_reason_of_its_stage_and_the_handoff_it_implies(
    stage: AttemptStage, reason: AttemptReason
) -> None:
    response = OTHER_SHA if stage is AttemptStage.RESPONSE else None
    if reason in ATTEMPT_REASONS[stage]:
        record = CallAttemptRecord.refusal(
            binding(), stage, reason, at_utc_ns=AT_NS, response_frame_sha256=response
        )
        assert record.handoff is HANDOFF_OF_STAGE[stage]
        read = RECORD_MODELS[RecordKind.CALL_ATTEMPT].model_validate_json(
            canonical_bytes(record.body())
        )
        assert read == record
    else:
        with pytest.raises(ValidationError, match="not one of its stage"):
            CallAttemptRecord.refusal(
                binding(), stage, reason, at_utc_ns=AT_NS, response_frame_sha256=response
            )


def test_a_begin_holds_the_binding_only_and_a_refusal_its_own_fields() -> None:
    begun = CallAttemptRecord.begin(binding(), at_utc_ns=AT_NS)
    body = json.loads(canonical_bytes(begun.body()))
    model = CallAttemptRecord
    for extra in ({"stage": "ADMISSION"}, {"response_frame_sha256": OTHER_SHA}):
        with pytest.raises(ValidationError, match="binding only"):
            model.model_validate_json(canonical_bytes({**body, **extra}))
    refusal = {**body, "event": "LOCAL_REFUSAL"}
    with pytest.raises(ValidationError, match="names its stage"):
        model.model_validate_json(canonical_bytes(refusal))
    exchange = {**refusal, "stage": "EXCHANGE", "reason": "NO_RESPONSE"}
    with pytest.raises(ValidationError, match="its stage implies"):
        model.model_validate_json(canonical_bytes({**exchange, "handoff": "NOT_ATTEMPTED"}))
    answered = {**exchange, "handoff": "ATTEMPTED", "response_frame_sha256": OTHER_SHA}
    with pytest.raises(ValidationError, match="hashes the response frame"):
        model.model_validate_json(canonical_bytes(answered))
    response = {**answered, "stage": "RESPONSE", "reason": "FRAME_REFUSED"}
    with pytest.raises(ValidationError, match="hashes the response frame"):
        model.model_validate_json(canonical_bytes({**response, "response_frame_sha256": None}))
    cleanup = {**answered, "stage": "CLEANUP", "reason": "CLEANUP_FAILED"}
    for hashed in (OTHER_SHA, None):
        model.model_validate_json(canonical_bytes({**cleanup, "response_frame_sha256": hashed}))


def test_a_call_attempt_fabricates_no_result_abstain_or_time() -> None:
    assert set(CallAttemptRecord.model_fields) == {
        "kind", "v", "at_utc_ns", "event", "binding", "stage", "reason", "handoff",
        "response_frame_sha256",
    }  # fmt: skip
    names = [*CallAttemptRecord.model_fields, *AttemptBinding.model_fields]
    timed = {name for name in names if "utc" in name or name.endswith("_ns") or "time" in name}
    assert timed == {"at_utc_ns", "deadline_utc_ns"}
    local = {item.value for vocabulary in (AttemptEvent, AttemptStage, AttemptReason, Handoff)
             for item in vocabulary}  # fmt: skip
    foreign = {item.value for vocabulary in (BrainReason, CallOutcome, CheckStatus)
               for item in vocabulary}  # fmt: skip
    assert not local & foreign
    refused = CallAttemptRecord.refusal(
        binding(), AttemptStage.EXCHANGE, AttemptReason.NO_RESPONSE, at_utc_ns=AT_NS
    )
    body = json.loads(canonical_bytes(refused.body()))
    assert "ABSTAIN" not in json.dumps(body)
    forged = (
        {"result": json.loads(canonical_bytes(call_result().model_dump(mode="python")))},
        {"outcome": "ABSTAIN"},
        {"check": "ABSTAIN"},
        {"received_utc_ns": AT_NS},
    )
    for extra in forged:
        with pytest.raises(ValidationError):
            CallAttemptRecord.model_validate_json(canonical_bytes({**body, **extra}))


def test_a_real_ai_call_closes_its_begin() -> None:
    bound = binding()
    pair = bound.text_pair_sha256
    assert bound.mismatches(ai_call(prompt_sha256=pair)) == ()
    # A transport ABSTAIN is a real result of the runner: it closes the attempt too.
    failed = call_result(
        outcome=CallOutcome.ABSTAIN, reason=BrainReason.TIMEOUT, output_json=None,
        output_sha256=None, exit_code=None, signal=15,
    )  # fmt: skip
    closing = ai_call(result=failed, check=CheckStatus.NOT_CHECKED, prompt_sha256=pair)
    assert bound.mismatches(closing) == ()
    assert bound.mismatches(ai_call()) == ("text_pair_sha256",)
    assert bound.mismatches(ai_call(prompt_sha256=pair, deadline_utc_ns=AT_NS)) == (
        "deadline_utc_ns",
    )
    other_model = call_result(model="claude-opus-4-1")
    assert bound.mismatches(ai_call(prompt_sha256=pair, result=other_model)) == ("model_id",)
    other_account = call_result(account_id=OTHER_ACCOUNT)
    assert bound.mismatches(ai_call(prompt_sha256=pair, result=other_account)) == ("account_id",)
    repair = request_id_of(CYCLE, Role.FORECASTER, P.CLAUDE_CLI, 1)
    repaired = ai_call(
        request_id=repair, attempt=1, result=call_result(request_id=repair), prompt_sha256=pair
    )
    assert bound.mismatches(repaired) == ("request_id", "attempt")
    with pytest.raises(TypeError, match="AiCallRecord"):
        bound.mismatches(CallAttemptRecord.begin(bound, at_utc_ns=AT_NS))  # type: ignore[arg-type]


BOUND: Final = binding()
BEGIN: Final = CallAttemptRecord.begin(BOUND, at_utc_ns=AT_NS - 6_000_000_000)
RESULT: Final = ai_call(prompt_sha256=BOUND.text_pair_sha256)
LATE: Final = binding(attempt_request(deadline_utc_ns=AT_NS + 1))


def refused(
    stage: AttemptStage, reason: AttemptReason, bound: AttemptBinding = BOUND
) -> CallAttemptRecord:
    response = OTHER_SHA if stage is AttemptStage.RESPONSE else None
    return CallAttemptRecord.refusal(
        bound, stage, reason, at_utc_ns=AT_NS, response_frame_sha256=response
    )


S, R, ST = AttemptStage, AttemptReason, AttemptState


@pytest.mark.parametrize(
    ("records", "state", "positions"),
    [
        ([BEGIN], ST.OPEN_MAYBE_SENT, (0,)),
        ([BEGIN, RESULT], ST.RESULT, (0, 1)),
        ([BEGIN, refused(S.PRE_HANDOFF, R.DEADLINE_EXHAUSTED)], ST.REFUSED_NOT_SENT, (0, 1)),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.EXCHANGE, R.LINK_FAILED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.RESPONSE, R.RESULT_REFUSED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.CLEANUP, R.CLEANUP_FAILED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([refused(S.ADMISSION, R.DEADLINE_EXHAUSTED)], ST.REFUSED_BEFORE_BEGIN, (0,)),
        ([RESULT], ST.RESULT_WITHOUT_BEGIN, (0,)),
        ([BEGIN, RESULT, refused(S.ADMISSION, R.DUPLICATE_REQUEST)], ST.RESULT, (0, 1, 2)),
        ([SAMPLES[RecordKind.CYCLE_STARTED], BEGIN, SAMPLES[RecordKind.CYCLE_ABORTED]],
         ST.OPEN_MAYBE_SENT, (1,)),
    ],
    ids=["crash-after-begin", "result", "pre-handoff", "no-response", "link-failed",
         "result-refused", "cleanup", "admission", "first-vocabulary", "duplicate-use",
         "other-kinds"],
)  # fmt: skip
def test_the_journal_says_what_became_of_each_attempt(
    records: list[BrainRecord], state: AttemptState, positions: tuple[int, ...]
) -> None:
    (status,) = attempt_states(records)
    assert (status.request_id, status.state, status.positions) == (
        FORECAST_REQUEST,
        state,
        positions,
    )


def test_a_begin_left_open_is_maybe_sent_and_never_not_sent() -> None:
    # A crash or a shutdown after BEGIN leaves it open: only a refusal before the handoff, or one
    # before BEGIN, proves that nothing was sent.
    assert {ST.REFUSED_BEFORE_BEGIN, ST.REFUSED_NOT_SENT} == NOT_SENT_STATES
    (status,) = attempt_states([BEGIN])
    assert status.state not in NOT_SENT_STATES
    with pytest.raises(TypeError, match="BrainRecords"):
        attempt_states([BEGIN, "BEGIN"])  # type: ignore[list-item]


@pytest.mark.parametrize(
    ("records", "position", "fault"),
    [
        ([BEGIN, BEGIN], 1, AttemptFault.BEGIN_AFTER_USE),
        ([RESULT, BEGIN], 1, AttemptFault.BEGIN_AFTER_USE),
        ([refused(S.ADMISSION, R.DEADLINE_EXHAUSTED), BEGIN], 1, AttemptFault.BEGIN_AFTER_USE),
        ([BEGIN, refused(S.ADMISSION, R.DEADLINE_EXHAUSTED)], 1,
         AttemptFault.ADMISSION_AFTER_USE),
        ([refused(S.EXCHANGE, R.NO_RESPONSE)], 0, AttemptFault.REFUSAL_WITHOUT_BEGIN),
        ([refused(S.ADMISSION, R.DEADLINE_EXHAUSTED), refused(S.PRE_HANDOFF,
          R.DEADLINE_EXHAUSTED)], 1, AttemptFault.REFUSAL_WITHOUT_BEGIN),
        ([BEGIN, RESULT, RESULT], 2, AttemptFault.ALREADY_CLOSED),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE), RESULT], 2, AttemptFault.ALREADY_CLOSED),
        ([BEGIN, RESULT, refused(S.EXCHANGE, R.NO_RESPONSE)], 2, AttemptFault.ALREADY_CLOSED),
        ([RESULT, refused(S.CLEANUP, R.CLEANUP_FAILED)], 1, AttemptFault.ALREADY_CLOSED),
        ([refused(S.ADMISSION, R.DUPLICATE_REQUEST), RESULT], 1, AttemptFault.ALREADY_CLOSED),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE, LATE)], 1, AttemptFault.BINDING_MISMATCH),
        ([BEGIN, ai_call()], 1, AttemptFault.RESULT_MISMATCH),
    ],
    ids=["second-begin", "begin-after-result", "begin-after-admission", "admission-after-begin",
         "refusal-without-begin", "refusal-after-admission", "second-result", "late-result",
         "refusal-after-result", "refusal-after-v1-result", "result-after-admission",
         "other-binding", "other-prompt"],
)  # fmt: skip
def test_nothing_reopens_or_rewrites_an_attempt(
    records: list[BrainRecord], position: int, fault: AttemptFault
) -> None:
    with pytest.raises(AttemptError) as broken:
        attempt_states(records)
    assert (broken.value.position, broken.value.fault) == (position, fault)


def test_a_checkpoint_counts_call_attempts() -> None:
    record = SAMPLES[RecordKind.CHECKPOINT]
    counts = (
        KindCount(kind=RecordKind.AI_CALL, count=3),
        KindCount(kind=RecordKind.CALL_ATTEMPT, count=4),
        KindCount(kind=RecordKind.POOL, count=2),
    )
    counted = CheckpointRecord.model_validate(changed(record, records=9, kind_counts=counts))
    assert counted.kind_counts[1].kind is RecordKind.CALL_ATTEMPT


def attempt_journal() -> list[BrainRecord]:
    """Claude begun and answered; Gemini begun and its answer refused; Codex refused before BEGIN;
    Claude's repair begun and left open (a crash after BEGIN)."""
    gemini = forecaster(P.AGY_CLI, AGY_MODEL)
    codex = forecaster(P.CODEX_CLI, "gpt-5-codex")
    repair = forecaster(P.CLAUDE_CLI, MODEL, attempt=1)
    return [
        BEGIN,
        RESULT,
        CallAttemptRecord.begin(gemini, at_utc_ns=AT_NS - 6_000_000_000),
        refused(S.RESPONSE, R.RESULT_REFUSED, gemini),
        refused(S.ADMISSION, R.DEADLINE_EXHAUSTED, codex),
        CallAttemptRecord.begin(repair, at_utc_ns=AT_NS + 1_000_000_000),
    ]


def sealed(records: list[BrainRecord]) -> list[bytes]:
    lines: list[bytes] = []
    previous = GENESIS_HASH
    for record in records:
        entry = JournalEntry.seal(previous, record)
        lines.append(entry.line())
        previous = entry.record_hash
    return lines


ATTEMPT_LINES: Final = sealed(attempt_journal())


def test_an_attempt_journal_reads_back_through_the_v1_reader_with_a_pinned_tip() -> None:
    records = attempt_journal()
    chained = verify_chain(ATTEMPT_LINES)
    assert [entry.record for entry in chained] == records
    states = [(status.state, status.positions) for status in attempt_states(records)]
    assert states == [
        (ST.RESULT, (0, 1)),
        (ST.REFUSED_MAYBE_SENT, (2, 3)),
        (ST.REFUSED_BEFORE_BEGIN, (4,)),
        (ST.OPEN_MAYBE_SENT, (5,)),
    ]
    assert chained[-1].record_hash == GOLDEN_ATTEMPT_TIP


@pytest.mark.parametrize("target", [2, 3])
def test_one_flipped_byte_anywhere_in_an_attempt_line_breaks_the_chain_at_that_line(
    target: int,
) -> None:
    # Every byte of Gemini's BEGIN and of its LOCAL_REFUSAL, judged against the hash before it.
    previous = verify_chain(ATTEMPT_LINES[:target])[-1].record_hash
    line = ATTEMPT_LINES[target]
    for index in range(len(line)):
        with pytest.raises(ChainError) as broken:
            verify_chain([flipped(line, index), ATTEMPT_LINES[target + 1]], start=previous)
        assert broken.value.position == 0, index


GOLDEN_ATTEMPT_TIP: Final = "e8106751aa1f652f3e6029c54d5860d70c3c7f8c6486d1cab8e0674a7b59a8e9"
"""The tip of ``attempt_journal`` from GENESIS (task B7)."""
