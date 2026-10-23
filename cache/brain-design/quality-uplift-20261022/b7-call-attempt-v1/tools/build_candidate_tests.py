"""Build the B7 CALL_ATTEMPT candidate (v2) of tests/unit/brain/test_records.py from its preimage.

Cache-only tool (DQ-B7-CALLATTEMPT-DESIGN). Exact, assert-once anchor edits on the pinned
preimage (sha256 49d73558...). The old tests change in exactly two places: SAMPLES gains the
CALL_ATTEMPT sample after the 17 first-vocabulary records, and the golden test reads GOLDEN_TIP at
the last first-vocabulary line (the constant itself is unchanged). Usage:

    python -I build_candidate_tests.py <preimage.py> <candidate.py> [<goldens.json>]

With a goldens file, its pinned values replace the placeholders of the new golden constants.
v2 answers the round-2 review (history/v1 keeps v1).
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
    AiCallRecord,
    AttemptBinding,
    AttemptError,
    AttemptEvent,
    AttemptFault,
    AttemptReason,
    AttemptStage,
    AttemptState,
    AttemptStatus,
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
TAIL_IMPORTS_NEW = r'''    SwitchReason,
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
CARD_TEXT: Final = "rôle: FORECASTER, answer in JSON only"
SYSTEM_TEXT: Final = "charter\r\n" + CARD_TEXT
"""A text with CRLF and a non-ASCII letter: hashed exactly as given, never normalised."""
CARD: Final = ("test-card-v1", CARD_TEXT)
"""A SYNTHETIC reviewed role card, (version, exact text): SYSTEM_TEXT holds its text."""
OTHER_ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
RESPONSE_FRAME: Final = b"\x00\x00\x00\x02{}"
"""SYNTHETIC bytes that came back from the link: a refusal hashes them and never parses them."""


def envelope(pack: EvidencePack) -> str:
    """The user text of the B8 prompt binding: the canonical JSON envelope of the whole pack."""
    return canonical_bytes({"evidence_pack": loads_strict(pack_bytes(pack))}).decode("ascii")


def reviewed_pack() -> EvidencePack:
    """The sample pack with a self-review: the same market content and pack_ref, other bytes."""
    review = SelfReview(
        invalid_outputs="INSUFFICIENT_DATA", late_answers="INSUFFICIENT_DATA",
        calibration="INSUFFICIENT_DATA", confident_misses="INSUFFICIENT_DATA",
        lessons="INSUFFICIENT_DATA",
    )  # fmt: skip
    return evidence_pack(self_review=review)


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
    card: tuple[str, str] | None = CARD,
) -> AttemptBinding:
    """The binding of ``request`` (by default ``attempt_request()``), hashed from its frame."""
    chosen = attempt_request() if request is None else request
    return AttemptBinding.of_call(
        chosen,
        frame_of(chosen),
        pack,
        card=card,
        provider_id=provider,
        symbol=symbol,
        round_no=round_no,
        attempt=attempt,
    )


def probe_binding() -> AttemptBinding:
    """The binding of a PROBE canary to Claude: no pack and no role card."""
    probe = attempt_request(purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None)
    return binding(probe, pack=None, card=None)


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

NEW_TESTS = r'''GOLDEN_TIP_WITH_ATTEMPT: Final = "@@GOLDEN_TIP_WITH_ATTEMPT@@"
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
    card_sha = hashlib.sha256(CARD_TEXT.encode("utf-8")).hexdigest()
    assert (bound.card_version, bound.card_sha256) == ("test-card-v1", card_sha)
    hashes = (
        bound.pack_sha256, bound.full_pack_sha256, bound.system_text_sha256,
        bound.user_text_sha256, bound.text_pair_sha256, bound.request_frame_sha256,
        bound.card_sha256,
    )  # fmt: skip
    assert len(set(hashes)) == len(hashes)


def test_the_hash_helpers_refuse_values_of_another_type() -> None:
    request = attempt_request()
    with pytest.raises(TypeError, match="texts are str"):
        text_pair_sha256(SYSTEM_TEXT, b"pack")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="texts are str"):
        text_pair_sha256(b"charter", request.user_text)  # type: ignore[arg-type]


def test_a_self_review_moves_the_full_pack_and_text_hashes_but_not_the_market_hash() -> None:
    reviewed = reviewed_pack()
    plain = binding()
    other = binding(attempt_request(user_text=envelope(reviewed)), pack=reviewed)
    assert (other.pack_sha256, other.pack_ref) == (plain.pack_sha256, plain.pack_ref)
    assert other.system_text_sha256 == plain.system_text_sha256
    moved = ("full_pack_sha256", "user_text_sha256", "text_pair_sha256", "request_frame_sha256")
    for name in moved:
        assert getattr(other, name) != getattr(plain, name), name


def test_a_binding_hashes_only_the_pack_its_user_text_embeds() -> None:
    # The market hash and pack_ref leave the self-review out, so a pack that differs only in its
    # self-review passes them: the user text must hold the exact pack_bytes of the pack offered.
    reviewed = reviewed_pack()
    assert (reviewed.content_sha256(), reviewed.pack_ref) == (PACK.content_sha256(), PACK_REF)
    shown = attempt_request(user_text=envelope(reviewed))
    for request, pack in ((shown, PACK), (attempt_request(), reviewed)):
        with pytest.raises(ValueError, match="its user text embeds"):
            binding(request, pack=pack)
    with pytest.raises(ValueError, match="its user text embeds"):
        binding(attempt_request(user_text="a text without the pack"), pack=PACK)
    bound = binding(shown, pack=reviewed)
    assert pack_bytes(reviewed).decode("ascii") in shown.user_text
    assert bound.full_pack_sha256 == hashlib.sha256(pack_bytes(reviewed)).hexdigest()


def of_call(request: object, frame: object, pack: object = PACK, card: object = CARD) -> object:
    """``AttemptBinding.of_call`` for Claude's forecast call on any offered values."""
    return AttemptBinding.of_call(
        request,  # type: ignore[arg-type]
        frame,  # type: ignore[arg-type]
        pack,  # type: ignore[arg-type]
        card=card,  # type: ignore[arg-type]
        provider_id=P.CLAUDE_CLI,
        symbol=None,
        round_no=0,
        attempt=0,
    )


def test_a_binding_is_computed_from_the_request_its_frame_its_pack_and_its_card() -> None:
    request = attempt_request()
    frame = frame_of(request)
    assert of_call(request, frame) == binding()
    later = frame_of(attempt_request(deadline_utc_ns=AT_NS + 1))
    for wrong_frame in (frame[:-1], frame + b" ", later):
        with pytest.raises(ValueError, match="frame is not"):
            of_call(request, wrong_frame)
    for wrong_pack in (evidence_pack(symbol_facts()), reviewed_pack(), None):
        with pytest.raises(ValueError, match="pack is not"):
            of_call(request, frame, wrong_pack)
    for wrong_card in (("test-card-v1", "another card"), ("test-card-v1", ""), None):
        with pytest.raises(ValueError, match="card is not"):
            of_call(request, frame, PACK, wrong_card)
    with pytest.raises(ValidationError):
        of_call(request, frame, PACK, ("", CARD_TEXT))
    for offered, bytes_of in ((request.model_dump(), frame), (request, bytearray(frame))):
        with pytest.raises(TypeError, match="BrainCallRequest and frame its bytes"):
            of_call(offered, bytes_of)
    with pytest.raises(TypeError, match="EvidencePack"):
        of_call(request, frame, PACK.model_dump())
    for card_like in (list(CARD), CARD[:1], ("test-card-v1", CARD_TEXT.encode()), CARD_TEXT):
        with pytest.raises(TypeError, match="card is"):
            of_call(request, frame, PACK, card_like)


def test_a_probe_binding_names_no_pack_or_card_and_hashes_its_canary_frame() -> None:
    probe = attempt_request(purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None)
    bound = probe_binding()
    assert (bound.pack_sha256, bound.pack_ref, bound.full_pack_sha256) == (None, None, None)
    assert (bound.card_version, bound.card_sha256) == (None, None)
    canary = encode_frame(LinkFrame(LinkVerb.PROBE_CANARY, probe))
    assert bound.request_frame_sha256 == hashlib.sha256(canary).hexdigest()
    with pytest.raises(ValueError, match="pack is not"):
        binding(probe, pack=PACK, card=None)
    with pytest.raises(ValueError, match="card is not"):
        binding(probe, pack=None, card=CARD)


def test_a_binding_names_its_own_request_pack_and_card() -> None:
    data = dict(binding())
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
    for missing in ("card_version", "card_sha256"):
        with pytest.raises(ValidationError, match="role card version and hash"):
            AttemptBinding.model_validate({**data, missing: None})
    probe = dict(probe_binding())
    for named in ({"card_version": "test-card-v1"}, {"card_sha256": OTHER_SHA}):
        with pytest.raises(ValidationError, match="role card version and hash"):
            AttemptBinding.model_validate({**probe, **named})
    advised = advisor()
    assert (advised.episode_id, advised.symbol, advised.round_no) == (EPISODE, SYMBOL, 1)
    risk = attempt_request(
        request_id=advisor_request_id(), role=Role.RISK, output_schema_id=ADVISOR_SCHEMA
    )
    with pytest.raises(ValidationError, match="round 1, 2 or 3"):
        binding(risk, provider=P.CODEX_CLI, symbol=SYMBOL, round_no=0)


OTHER_SYMBOL: Final = "ETHUSDT"
ADVISOR_SCHEMA: Final = "brain.advisor.v1"
EPISODE: Final = episode_id_of(CYCLE, SYMBOL)


def advisor_request_id(round_no: int = 1, symbol: str = SYMBOL) -> str:
    episode = episode_id_of(CYCLE, symbol)
    return request_id_of(episode, Role.RISK, P.CODEX_CLI, 0, round_no=round_no)


def advisor() -> AttemptBinding:
    """The binding of Codex's RISK advice on SYMBOL in round 1."""
    risk = attempt_request(
        request_id=advisor_request_id(), role=Role.RISK, output_schema_id=ADVISOR_SCHEMA
    )
    return binding(risk, provider=P.CODEX_CLI, symbol=SYMBOL, round_no=1)


def test_a_stored_binding_keeps_its_scope_round_and_pack_rules() -> None:
    data = dict(binding())
    with pytest.raises(ValidationError, match="names its episode"):
        AttemptBinding.model_validate({**data, "symbol": SYMBOL})
    with pytest.raises(ValidationError, match="forecast call is round 0"):
        AttemptBinding.model_validate({**data, "round_no": 1})
    other_episode = episode_id_of(CYCLE, OTHER_SYMBOL)
    forged = {
        **dict(advisor()),
        "episode_id": other_episode,
        "request_id": request_id_of(other_episode, Role.RISK, P.CODEX_CLI, 0, round_no=1),
    }
    with pytest.raises(ValidationError, match="episode_id is not the id"):
        AttemptBinding.model_validate(forged)
    probe = dict(probe_binding())
    for extra in ({"full_pack_sha256": OTHER_SHA}, {"pack_sha256": PACK_SHA, "pack_ref": PACK_REF}):
        with pytest.raises(ValidationError, match="market pack"):
            AttemptBinding.model_validate({**probe, **extra})


def test_the_attempt_vocabulary_is_closed_and_pinned() -> None:
    assert [item.value for item in AttemptEvent] == ["BEGIN", "LOCAL_REFUSAL"]
    assert [item.value for item in AttemptStage] == [
        "ADMISSION", "PRE_HANDOFF", "EXCHANGE", "RESPONSE", "CLEANUP",
    ]  # fmt: skip
    assert [item.value for item in AttemptReason] == [
        "DUPLICATE_REQUEST", "DEADLINE_EXHAUSTED", "DEADLINE_UNREADABLE", "TIMING_INVALID",
        "LINK_FAILED", "NO_RESPONSE", "RESPONSE_AFTER_DEADLINE", "FRAME_REFUSED",
        "RESULT_REFUSED", "CLEANUP_FAILED",
    ]  # fmt: skip
    assert [item.value for item in Handoff] == ["NOT_ATTEMPTED", "ATTEMPTED"]
    table = {stage.value: sorted(item.value for item in items)
             for stage, items in ATTEMPT_REASONS.items()}  # fmt: skip
    # A deadline port that failed is never an exhausted deadline; malformed C9 values are
    # neither (they fail before BEGIN, so only at ADMISSION).
    assert table == {
        "ADMISSION": [
            "DEADLINE_EXHAUSTED", "DEADLINE_UNREADABLE", "DUPLICATE_REQUEST", "TIMING_INVALID",
        ],
        "PRE_HANDOFF": ["DEADLINE_EXHAUSTED", "DEADLINE_UNREADABLE"],
        "EXCHANGE": ["LINK_FAILED", "NO_RESPONSE"],
        "RESPONSE": [
            "DEADLINE_UNREADABLE", "FRAME_REFUSED", "RESPONSE_AFTER_DEADLINE", "RESULT_REFUSED",
        ],
        "CLEANUP": ["CLEANUP_FAILED"],
    }  # fmt: skip
    assert set().union(*ATTEMPT_REASONS.values()) == set(AttemptReason)
    assert set(HANDOFF_OF_STAGE) == set(AttemptStage)
    not_sent = {stage for stage, handoff in HANDOFF_OF_STAGE.items()
                if handoff is Handoff.NOT_ATTEMPTED}  # fmt: skip
    assert not_sent == {AttemptStage.ADMISSION, AttemptStage.PRE_HANDOFF}


def test_the_replay_vocabulary_is_closed_and_pinned() -> None:
    assert [item.value for item in AttemptState] == [
        "REFUSED_BEFORE_BEGIN", "OPEN_MAYBE_SENT", "REFUSED_NOT_SENT", "REFUSED_MAYBE_SENT",
        "RESULT",
    ]  # fmt: skip
    assert [item.value for item in AttemptFault] == [
        "BEGIN_AFTER_USE", "ADMISSION_AFTER_USE", "DUPLICATE_WITHOUT_USE",
        "REFUSAL_WITHOUT_BEGIN", "RESULT_WITHOUT_BEGIN", "ALREADY_CLOSED", "BINDING_MISMATCH",
        "RESULT_MISMATCH",
    ]  # fmt: skip


@pytest.mark.parametrize("stage", list(AttemptStage))
@pytest.mark.parametrize("reason", list(AttemptReason))
def test_a_refusal_names_a_reason_of_its_stage_and_the_handoff_it_implies(
    stage: AttemptStage, reason: AttemptReason
) -> None:
    response = RESPONSE_FRAME if stage is AttemptStage.RESPONSE else None
    if reason in ATTEMPT_REASONS[stage]:
        record = CallAttemptRecord.refusal(
            binding(), stage, reason, at_utc_ns=AT_NS, response_frame=response
        )
        assert record.handoff is HANDOFF_OF_STAGE[stage]
        read = RECORD_MODELS[RecordKind.CALL_ATTEMPT].model_validate_json(
            canonical_bytes(record.body())
        )
        assert read == record
    else:
        with pytest.raises(ValidationError, match="not one of its stage"):
            CallAttemptRecord.refusal(
                binding(), stage, reason, at_utc_ns=AT_NS, response_frame=response
            )


def test_a_refusal_hashes_the_response_frame_it_is_given() -> None:
    bound = binding()
    record = CallAttemptRecord.refusal(
        bound, AttemptStage.RESPONSE, AttemptReason.FRAME_REFUSED, at_utc_ns=AT_NS,
        response_frame=RESPONSE_FRAME,
    )  # fmt: skip
    assert record.response_frame_sha256 == hashlib.sha256(RESPONSE_FRAME).hexdigest()
    cleanup = CallAttemptRecord.refusal(
        bound, AttemptStage.CLEANUP, AttemptReason.CLEANUP_FAILED, at_utc_ns=AT_NS
    )
    assert cleanup.response_frame_sha256 is None
    for given in (RESPONSE_FRAME.hex(), bytearray(RESPONSE_FRAME)):
        with pytest.raises(TypeError, match="response_frame"):
            CallAttemptRecord.refusal(
                bound, AttemptStage.RESPONSE, AttemptReason.FRAME_REFUSED, at_utc_ns=AT_NS,
                response_frame=given,  # type: ignore[arg-type]
            )  # fmt: skip
    with pytest.raises(ValidationError, match="hashes the response frame"):
        CallAttemptRecord.refusal(
            bound, AttemptStage.RESPONSE, AttemptReason.FRAME_REFUSED, at_utc_ns=AT_NS
        )


def test_a_begin_holds_the_binding_only_and_a_refusal_its_own_fields() -> None:
    begun = CallAttemptRecord.begin(binding(), at_utc_ns=AT_NS)
    body = json.loads(canonical_bytes(begun.body()))
    model = CallAttemptRecord
    extras = (
        {"stage": "ADMISSION"}, {"reason": "NO_RESPONSE"}, {"handoff": "ATTEMPTED"},
        {"handoff": "NOT_ATTEMPTED"}, {"response_frame_sha256": OTHER_SHA},
    )  # fmt: skip
    for extra in extras:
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


def test_a_refusal_without_its_stage_reason_or_handoff_is_refused() -> None:
    # A stored refusal with no handoff must never replay as "not sent".
    record = CallAttemptRecord.refusal(
        binding(), AttemptStage.EXCHANGE, AttemptReason.NO_RESPONSE, at_utc_ns=AT_NS
    )
    body = json.loads(canonical_bytes(record.body()))
    for missing in ("handoff", "stage", "reason"):
        with pytest.raises(ValidationError, match="names its stage, reason and handoff"):
            CallAttemptRecord.model_validate_json(canonical_bytes({**body, missing: None}))


def test_the_nested_binding_refuses_an_unknown_field_a_float_and_a_numeric_string() -> None:
    body = json.loads(canonical_bytes(CallAttemptRecord.begin(binding(), at_utc_ns=AT_NS).body()))
    inner = body["binding"]
    forged = (
        canonical_bytes({**body, "binding": {**inner, "note": "x"}}),
        canonical_bytes({**body, "binding": {**inner, "received_utc_ns": AT_NS}}),
        json.dumps({**body, "binding": {**inner, "attempt": 0.0}}).encode("ascii"),
        json.dumps({**body, "binding": {**inner, "round_no": "0"}}).encode("ascii"),
    )
    for line in forged:
        with pytest.raises(ValidationError):
            CallAttemptRecord.model_validate_json(line)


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
    refused_ = CallAttemptRecord.refusal(
        binding(), AttemptStage.EXCHANGE, AttemptReason.NO_RESPONSE, at_utc_ns=AT_NS
    )
    body = json.loads(canonical_bytes(refused_.body()))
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


def advisor_call(round_no: int = 1, symbol: str = SYMBOL) -> AiCallRecord:
    request = advisor_request_id(round_no, symbol)
    return ai_call(
        request_id=request, episode_id=episode_id_of(CYCLE, symbol), symbol=symbol,
        role=Role.RISK, round_no=round_no, output_schema_id=ADVISOR_SCHEMA,
        result=call_result(request_id=request, provider_id=P.CODEX_CLI),
        prompt_sha256=advisor().text_pair_sha256,
    )  # fmt: skip


def forecast_call_as(role: Role, provider: ProviderId, cycle: str = CYCLE) -> AiCallRecord:
    request = request_id_of(cycle, role, provider, 0)
    return ai_call(
        request_id=request, cycle_id=cycle, role=role,
        result=call_result(request_id=request, provider_id=provider),
        prompt_sha256=binding().text_pair_sha256,
    )  # fmt: skip


def test_mismatches_names_exactly_the_fields_that_differ() -> None:
    bound = binding()
    pair = bound.text_pair_sha256
    # Not part of request_id: a result for another schema never closes the BEGIN.
    other_schema = ai_call(prompt_sha256=pair, output_schema_id=ADVISOR_SCHEMA)
    assert bound.mismatches(other_schema) == ("output_schema_id",)
    other = evidence_pack(symbol_facts())
    moved = ai_call(prompt_sha256=pair, pack_sha256=other.content_sha256(), pack_ref=other.pack_ref)
    assert bound.mismatches(moved) == ("pack_sha256", "pack_ref")
    probe = ai_call(
        prompt_sha256=pair, purpose=CallPurpose.PROBE, pack_sha256=None, pack_ref=None,
        check=CheckStatus.NOT_CHECKED,
    )  # fmt: skip
    assert bound.mismatches(probe) == ("purpose", "pack_sha256", "pack_ref")
    # Fields that request_id folds in are still named.
    assert bound.mismatches(forecast_call_as(Role.FORECASTER, P.AGY_CLI)) == (
        "request_id", "provider_id",
    )  # fmt: skip
    assert bound.mismatches(forecast_call_as(Role.SCREENER, P.CLAUDE_CLI)) == ("request_id", "role")
    later_cycle = cycle_id_of(1_792_001_700_000)
    assert later_cycle != CYCLE
    assert bound.mismatches(forecast_call_as(Role.FORECASTER, P.CLAUDE_CLI, later_cycle)) == (
        "request_id", "cycle_id",
    )  # fmt: skip
    advised = advisor()
    assert advised.mismatches(advisor_call()) == ()
    assert advised.mismatches(advisor_call(round_no=2)) == ("request_id", "round_no")
    assert advised.mismatches(advisor_call(symbol=OTHER_SYMBOL)) == (
        "request_id", "episode_id", "symbol",
    )  # fmt: skip


BOUND: Final = binding()
BEGIN: Final = CallAttemptRecord.begin(BOUND, at_utc_ns=AT_NS - 6_000_000_000)
RESULT: Final = ai_call(prompt_sha256=BOUND.text_pair_sha256)
LATE: Final = binding(attempt_request(deadline_utc_ns=AT_NS + 1))


def refused(
    stage: AttemptStage, reason: AttemptReason, bound: AttemptBinding = BOUND
) -> CallAttemptRecord:
    response = RESPONSE_FRAME if stage is AttemptStage.RESPONSE else None
    return CallAttemptRecord.refusal(bound, stage, reason, at_utc_ns=AT_NS, response_frame=response)


S, R, ST, F = AttemptStage, AttemptReason, AttemptState, AttemptFault
DUPLICATE: Final = refused(S.ADMISSION, R.DUPLICATE_REQUEST)
DEADLINE: Final = refused(S.ADMISSION, R.DEADLINE_EXHAUSTED)


@pytest.mark.parametrize(
    ("records", "state", "positions"),
    [
        ([BEGIN], ST.OPEN_MAYBE_SENT, (0,)),
        ([BEGIN, RESULT], ST.RESULT, (0, 1)),
        ([BEGIN, refused(S.PRE_HANDOFF, R.DEADLINE_EXHAUSTED)], ST.REFUSED_NOT_SENT, (0, 1)),
        ([BEGIN, refused(S.PRE_HANDOFF, R.DEADLINE_UNREADABLE)], ST.REFUSED_NOT_SENT, (0, 1)),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.EXCHANGE, R.LINK_FAILED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.RESPONSE, R.RESULT_REFUSED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.RESPONSE, R.DEADLINE_UNREADABLE)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([BEGIN, refused(S.CLEANUP, R.CLEANUP_FAILED)], ST.REFUSED_MAYBE_SENT, (0, 1)),
        ([DEADLINE], ST.REFUSED_BEFORE_BEGIN, (0,)),
        ([refused(S.ADMISSION, R.TIMING_INVALID)], ST.REFUSED_BEFORE_BEGIN, (0,)),
        ([DEADLINE, DUPLICATE], ST.REFUSED_BEFORE_BEGIN, (0, 1)),
        ([BEGIN, RESULT, DUPLICATE], ST.RESULT, (0, 1, 2)),
        ([SAMPLES[RecordKind.CYCLE_STARTED], BEGIN, SAMPLES[RecordKind.CYCLE_ABORTED]],
         ST.OPEN_MAYBE_SENT, (1,)),
    ],
    ids=["crash-after-begin", "result", "pre-handoff", "pre-handoff-unreadable", "no-response",
         "link-failed", "result-refused", "response-unreadable", "cleanup", "admission",
         "admission-timing", "duplicate-after-admission", "duplicate-use", "other-kinds"],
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
    assert status.binding == (None if state is ST.REFUSED_BEFORE_BEGIN else BOUND)


def test_a_begin_left_open_is_maybe_sent_and_never_not_sent() -> None:
    # A crash or a shutdown after BEGIN leaves it open: only a refusal before the handoff, or one
    # before BEGIN, proves that nothing was sent.
    assert {ST.REFUSED_BEFORE_BEGIN, ST.REFUSED_NOT_SENT} == NOT_SENT_STATES
    (status,) = attempt_states([BEGIN])
    assert status.state not in NOT_SENT_STATES
    with pytest.raises(TypeError, match="BrainRecords"):
        attempt_states([BEGIN, "BEGIN"])  # type: ignore[list-item]


def test_a_duplicate_refusal_never_closes_or_downgrades_an_attempt() -> None:
    # The duplicate is another use, refused before anything: the first use keeps its state.
    (status,) = attempt_states([BEGIN, DUPLICATE])
    assert (status.state, status.positions) == (ST.OPEN_MAYBE_SENT, (0, 1))
    (status,) = attempt_states([BEGIN, DUPLICATE, RESULT])
    assert (status.state, status.positions) == (ST.RESULT, (0, 1, 2))
    (status,) = attempt_states([BEGIN, DUPLICATE, refused(S.EXCHANGE, R.NO_RESPONSE)])
    assert status.state is ST.REFUSED_MAYBE_SENT
    (status,) = attempt_states([BEGIN, refused(S.EXCHANGE, R.LINK_FAILED), DUPLICATE])
    assert status.state is ST.REFUSED_MAYBE_SENT


@pytest.mark.parametrize(
    ("records", "position", "fault"),
    [
        ([BEGIN, BEGIN], 1, F.BEGIN_AFTER_USE),
        ([BEGIN, RESULT, BEGIN], 2, F.BEGIN_AFTER_USE),
        ([DEADLINE, BEGIN], 1, F.BEGIN_AFTER_USE),
        ([BEGIN, DEADLINE], 1, F.ADMISSION_AFTER_USE),
        ([DEADLINE, DEADLINE], 1, F.ADMISSION_AFTER_USE),
        ([DUPLICATE], 0, F.DUPLICATE_WITHOUT_USE),
        ([DUPLICATE, RESULT], 0, F.DUPLICATE_WITHOUT_USE),
        ([refused(S.EXCHANGE, R.NO_RESPONSE)], 0, F.REFUSAL_WITHOUT_BEGIN),
        ([DEADLINE, refused(S.PRE_HANDOFF, R.DEADLINE_EXHAUSTED)], 1, F.REFUSAL_WITHOUT_BEGIN),
        ([RESULT], 0, F.RESULT_WITHOUT_BEGIN),
        ([RESULT, BEGIN], 0, F.RESULT_WITHOUT_BEGIN),
        ([DEADLINE, RESULT], 1, F.RESULT_WITHOUT_BEGIN),
        ([BEGIN, RESULT, RESULT], 2, F.ALREADY_CLOSED),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE), RESULT], 2, F.ALREADY_CLOSED),
        ([BEGIN, RESULT, refused(S.EXCHANGE, R.NO_RESPONSE)], 2, F.ALREADY_CLOSED),
        ([BEGIN, refused(S.PRE_HANDOFF, R.DEADLINE_EXHAUSTED),
          refused(S.EXCHANGE, R.NO_RESPONSE)], 2, F.ALREADY_CLOSED),
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE, LATE)], 1, F.BINDING_MISMATCH),
        ([BEGIN, ai_call()], 1, F.RESULT_MISMATCH),
        ([BEGIN, ai_call(prompt_sha256=BOUND.text_pair_sha256, output_schema_id=ADVISOR_SCHEMA)],
         1, F.RESULT_MISMATCH),
    ],
    ids=["second-begin", "begin-after-result", "begin-after-admission", "admission-after-begin",
         "second-admission", "duplicate-without-use", "duplicate-then-result",
         "refusal-without-begin", "refusal-after-admission", "result-without-begin",
         "result-then-begin", "result-after-admission", "second-result", "late-result",
         "refusal-after-result", "second-refusal", "other-binding", "other-prompt",
         "other-schema"],
)  # fmt: skip
def test_nothing_reopens_or_rewrites_an_attempt(
    records: list[BrainRecord], position: int, fault: AttemptFault
) -> None:
    with pytest.raises(AttemptError) as broken:
        attempt_states(records)
    assert (broken.value.position, broken.value.fault) == (position, fault)


def test_attempt_states_keeps_the_order_of_first_records() -> None:
    codex = forecaster(P.CODEX_CLI, "gpt-5-codex")
    gemini = forecaster(P.AGY_CLI, AGY_MODEL)
    records = [
        refused(S.ADMISSION, R.DEADLINE_EXHAUSTED, codex),
        BEGIN,
        CallAttemptRecord.begin(gemini, at_utc_ns=AT_NS),
    ]
    expected = [codex.request_id, BOUND.request_id, gemini.request_id]
    assert [status.request_id for status in attempt_states(records)] == expected
    assert [status.request_id for status in attempt_states(records[::-1])] == expected[::-1]


def test_a_call_that_spans_midnight_replays_with_the_statuses_carried_in() -> None:
    day_one = attempt_states([BEGIN])
    assert [(item.state, item.positions, item.binding) for item in day_one] == [
        (ST.OPEN_MAYBE_SENT, (0,), BOUND)
    ]
    no_response = refused(S.EXCHANGE, R.NO_RESPONSE)
    # Read alone, the next daily file holds records of an attempt begun the day before.
    for alone, fault in (
        ([RESULT], F.RESULT_WITHOUT_BEGIN),
        ([no_response], F.REFUSAL_WITHOUT_BEGIN),
    ):
        with pytest.raises(AttemptError) as broken:
            attempt_states(alone)
        assert (broken.value.position, broken.value.fault) == (0, fault)
    day_two = attempt_states([RESULT], start=day_one)
    assert [(item.state, item.positions, item.binding) for item in day_two] == [
        (ST.RESULT, (0,), BOUND)
    ]
    (status,) = attempt_states([no_response], start=day_one)
    assert (status.state, status.positions) == (ST.REFUSED_MAYBE_SENT, (0,))
    (status,) = attempt_states([DUPLICATE], start=day_one)
    assert (status.state, status.positions) == (ST.OPEN_MAYBE_SENT, (0,))
    # A third day: the closed attempt is carried in, keeps no position and stays closed.
    (status,) = attempt_states([], start=day_two)
    assert (status.state, status.positions, status.binding) == (ST.RESULT, (), BOUND)
    for late, fault in ((RESULT, F.ALREADY_CLOSED), (BEGIN, F.BEGIN_AFTER_USE),
                        (DEADLINE, F.ADMISSION_AFTER_USE)):  # fmt: skip
        with pytest.raises(AttemptError) as broken:
            attempt_states([late], start=day_two)
        assert (broken.value.position, broken.value.fault) == (0, fault)
    (status,) = attempt_states([DUPLICATE], start=attempt_states([DEADLINE]))
    assert (status.state, status.positions, status.binding) == (ST.REFUSED_BEFORE_BEGIN, (0,), None)


def test_carried_statuses_come_first_and_new_ids_follow_in_order() -> None:
    codex = forecaster(P.CODEX_CLI, "gpt-5-codex")
    statuses = attempt_states(
        [refused(S.ADMISSION, R.DEADLINE_EXHAUSTED, codex), RESULT], start=attempt_states([BEGIN])
    )
    assert [(item.request_id, item.state, item.positions) for item in statuses] == [
        (BOUND.request_id, ST.RESULT, (1,)),
        (codex.request_id, ST.REFUSED_BEFORE_BEGIN, (0,)),
    ]


def test_a_carried_status_is_whole_and_named_once() -> None:
    (opened,) = attempt_states([BEGIN])
    with pytest.raises(ValueError, match="each request id once"):
        attempt_states([], start=[opened, opened])
    with pytest.raises(TypeError, match="AttemptStatus"):
        attempt_states([], start=[(opened.request_id, opened.state)])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="binding of its BEGIN"):
        AttemptStatus(BOUND.request_id, ST.OPEN_MAYBE_SENT, (), None)
    with pytest.raises(ValueError, match="binding of its BEGIN"):
        AttemptStatus(BOUND.request_id, ST.REFUSED_BEFORE_BEGIN, (), BOUND)
    codex = forecaster(P.CODEX_CLI, "gpt-5-codex")
    with pytest.raises(ValueError, match="status's request id"):
        AttemptStatus(codex.request_id, ST.RESULT, (), BOUND)
    with pytest.raises(TypeError, match="a status is"):
        AttemptStatus(BOUND.request_id, "RESULT", (), BOUND)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="a status is"):
        AttemptStatus(BOUND.request_id, ST.RESULT, [0], BOUND)  # type: ignore[arg-type]


def test_replay_follows_the_journal_order_not_the_write_times() -> None:
    # at_utc_ns is the writer's clock reading, which can step back; the hash chain orders the
    # journal. Replay judges records in that order and never compares their times (a non-goal
    # of design-v2, open question Q4).
    begun = CallAttemptRecord.begin(BOUND, at_utc_ns=AT_NS)
    earlier = CallAttemptRecord.refusal(BOUND, S.EXCHANGE, R.NO_RESPONSE, at_utc_ns=AT_NS - 1)
    (status,) = attempt_states([begun, earlier])
    assert status.state is ST.REFUSED_MAYBE_SENT
    after_deadline = CallAttemptRecord.begin(BOUND, at_utc_ns=BOUND.deadline_utc_ns + 1)
    (status,) = attempt_states([after_deadline])
    assert status.state is ST.OPEN_MAYBE_SENT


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
