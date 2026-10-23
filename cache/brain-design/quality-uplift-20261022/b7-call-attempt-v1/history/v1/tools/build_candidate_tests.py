"""Build the B7 CALL_ATTEMPT candidate of tests/unit/brain/test_records.py from its preimage.

Cache-only tool (DQ-B7-CALLATTEMPT-DESIGN). Exact, assert-once anchor edits on the pinned
preimage (sha256 49d73558...). The old tests change in exactly two places: SAMPLES gains the
CALL_ATTEMPT sample after the 17 first-vocabulary records, and the golden test reads GOLDEN_TIP at
the last first-vocabulary line (the constant itself is unchanged). Usage:

    python -I build_candidate_tests.py <preimage.py> <candidate.py> [<goldens.json>]

With a goldens file, its pinned values replace the placeholders of the new golden constants.
"""

import hashlib
import json
import sys
from pathlib import Path

PREIMAGE_SHA256 = "49d73558cd017d59275d6d158e3fc16cf5cd9d30e962d402a89813ca0ab2c13b"
PLACEHOLDER = "0" * 64

IMPORTS_OLD = '''from tests.unit.brain.discussion_builders import (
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
'''
IMPORTS_NEW = '''from tests.unit.brain.discussion_builders import (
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
'''

OUTPUTS_OLD = '''from trader_domain.brain_outputs import ForecastStatus, PlanSide
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_MODELS,
    AdminVerb,
    BrainAdminRecord,
    BrainRecord,
    CandidateRecord,
    ChainError,
    ChainFault,
    CheckStatus,
    CycleStartedRecord,
    DecisionRecord,
    JournalEntry,
    OutcomeLabelRecord,
'''
OUTPUTS_NEW = '''from trader_domain.brain_outputs import ForecastStatus, PlanSide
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
'''

TAIL_IMPORTS_OLD = '''    SwitchReason,
    chain,
    read_entry,
    verify_chain,
)
from trader_domain.brain_targets import LabelStatus, VoidReason
from trader_domain.brain_wire import BrainReason, CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes

SAMPLES: Final = sample_records()
'''
TAIL_IMPORTS_NEW = '''    SwitchReason,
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
SYSTEM_TEXT: Final = "charter\\r\\nr\\u00f4le: FORECASTER, answer in JSON only"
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
'''

GOLDEN_OLD = '''def test_the_sample_journal_has_a_pinned_tip() -> None:
    # Golden: the canonical bytes of every sample record and the chain formula. A change of any
    # record's shape or of the chain changes this value (and needs a new record version).
    assert verify_chain(LINES)[-1].record_hash == GOLDEN_TIP


GOLDEN_TIP: Final = "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5"
'''
GOLDEN_NEW = '''def test_the_sample_journal_has_a_pinned_tip() -> None:
    # Golden: the canonical bytes of every sample record and the chain formula. A change of any
    # record's shape or of the chain changes this value (and needs a new record version).
    # CALL_ATTEMPT is appended after the first vocabulary: the tip of its 17 lines is unchanged.
    chained = verify_chain(LINES)
    assert chained[len(RECORD_KINDS_V1) - 1].record_hash == GOLDEN_TIP
    assert chained[-1].record_hash == GOLDEN_TIP_WITH_ATTEMPT


GOLDEN_TIP: Final = "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5"
'''

NEW_TESTS = '''GOLDEN_TIP_WITH_ATTEMPT: Final = "@@GOLDEN_TIP_WITH_ATTEMPT@@"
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
    normalised = SYSTEM_TEXT.replace("\\r\\n", "\\n").encode("utf-8")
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


GOLDEN_ATTEMPT_TIP: Final = "@@GOLDEN_ATTEMPT_TIP@@"
"""The tip of ``attempt_journal`` from GENESIS (task B7)."""
'''


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"anchor {what}: found {count} times, expected 1")
    return text.replace(old, new)


def main() -> int:
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    goldens = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")) if len(sys.argv) > 3 else {}
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PREIMAGE_SHA256:
        raise SystemExit("preimage sha256 differs from the pin")
    text = raw.decode("utf-8")
    text = replace_once(text, IMPORTS_OLD, IMPORTS_NEW, "builder imports")
    text = replace_once(text, OUTPUTS_OLD, OUTPUTS_NEW, "record imports")
    text = replace_once(text, TAIL_IMPORTS_OLD, TAIL_IMPORTS_NEW, "tail imports and SAMPLES")
    text = replace_once(text, GOLDEN_OLD, GOLDEN_NEW, "golden test")
    if not text.endswith(GOLDEN_NEW):
        raise SystemExit("anchor end: the preimage does not end with the golden")
    tests = NEW_TESTS
    for name in ("GOLDEN_TIP_WITH_ATTEMPT", "GOLDEN_ATTEMPT_TIP"):
        tests = tests.replace(f"@@{name}@@", goldens.get(name, PLACEHOLDER))
    text += "\n\n" + tests
    data = text.encode("utf-8")
    target.write_bytes(data)
    print(target, hashlib.sha256(data).hexdigest(), len(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
