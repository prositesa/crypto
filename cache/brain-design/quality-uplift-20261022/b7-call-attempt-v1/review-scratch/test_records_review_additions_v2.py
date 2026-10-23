"""Reviewer-proposed additions for the v2 B7 CALL_ATTEMPT candidate (test-strength review).

Each test names the reviewer mutants (tools/review_mutants_v2.py, TMnn) it kills. They reuse the
candidate test module's builders; on adoption they belong in tests/unit/brain/test_records.py
(most as extra rows of the existing parametrised tables).
"""

import json

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import PACK_REF
from tests.unit.brain.record_builders import AT_NS, ai_call
from tests.unit.brain.test_records import (
    BEGIN,
    BOUND,
    CARD,
    CARD_TEXT,
    DEADLINE,
    RESPONSE_FRAME,
    RESULT,
    ST,
    F,
    R,
    S,
    attempt_request,
    binding,
    frame_of,
    of_call,
    probe_binding,
    refused,
)
from trader_domain.brain_records import (
    ATTEMPT_REASONS,
    AttemptBinding,
    AttemptError,
    AttemptFault,
    AttemptStage,
    AttemptStatus,
    BrainRecord,
    CallAttemptRecord,
    CheckStatus,
    attempt_states,
)
from trader_domain.brain_wire import CallPurpose
from trader_domain.canonical_json import canonical_bytes

MAYBE_SENT = refused(S.EXCHANGE, R.NO_RESPONSE)
NOT_SENT = refused(S.PRE_HANDOFF, R.DEADLINE_EXHAUSTED)


@pytest.mark.parametrize(
    ("records", "position", "fault"),
    [
        # TM01: a closed MAYBE SENT attempt is never closed again, least of all as NOT SENT.
        ([BEGIN, MAYBE_SENT, NOT_SENT], 2, F.ALREADY_CLOSED),
        ([BEGIN, MAYBE_SENT, refused(S.CLEANUP, R.CLEANUP_FAILED)], 2, F.ALREADY_CLOSED),
        # TM02: a result after a refusal that proved NOT SENT is a fault, never a RESULT.
        ([BEGIN, NOT_SENT, RESULT], 2, F.ALREADY_CLOSED),
        # TM03 / TM04: a closed request id is never begun again, whatever closed it.
        ([BEGIN, NOT_SENT, BEGIN], 2, F.BEGIN_AFTER_USE),
        ([BEGIN, MAYBE_SENT, BEGIN], 2, F.BEGIN_AFTER_USE),
        # TM18: an ADMISSION refusal never resets a begun-and-closed attempt.
        ([BEGIN, MAYBE_SENT, DEADLINE], 2, F.ADMISSION_AFTER_USE),
        ([BEGIN, NOT_SENT, DEADLINE], 2, F.ADMISSION_AFTER_USE),
        # TM05: the whole binding is compared, the role card version included (it is not in the
        # request frame).
        ([BEGIN, refused(S.EXCHANGE, R.NO_RESPONSE, binding(card=("test-card-v2", CARD_TEXT)))],
         1, F.BINDING_MISMATCH),
    ],
    ids=["refusal-after-maybe-sent", "cleanup-after-maybe-sent", "result-after-not-sent",
         "begin-after-not-sent", "begin-after-maybe-sent", "admission-after-maybe-sent",
         "admission-after-not-sent", "other-card-version"],
)  # fmt: skip
def test_a_closed_attempt_is_never_closed_again_or_reopened(
    records: list[BrainRecord], position: int, fault: AttemptFault
) -> None:
    with pytest.raises(AttemptError) as broken:
        attempt_states(records)
    assert (broken.value.position, broken.value.fault) == (position, fault)


def test_a_probe_attempt_is_closed_by_its_probe_result() -> None:
    bound = probe_binding()
    begun = CallAttemptRecord.begin(bound, at_utc_ns=AT_NS)
    answered = ai_call(
        prompt_sha256=bound.text_pair_sha256, purpose=CallPurpose.PROBE, pack_sha256=None,
        pack_ref=None, check=CheckStatus.NOT_CHECKED,
    )  # fmt: skip
    assert bound.mismatches(answered) == ()
    (status,) = attempt_states([begun, answered])
    assert (status.state, status.positions, status.binding) == (ST.RESULT, (0, 1), bound)


def test_a_stored_probe_binding_names_no_pack_ref_and_a_decision_names_one() -> None:
    # TM06: the pack rule covers pack_ref too, in both directions.
    probe = dict(probe_binding())
    with pytest.raises(ValidationError, match="market pack"):
        AttemptBinding.model_validate({**probe, "pack_ref": PACK_REF})
    with pytest.raises(ValidationError, match="market pack"):
        AttemptBinding.model_validate({**dict(BOUND), "pack_ref": None})


@pytest.mark.parametrize("stage", [AttemptStage.ADMISSION, AttemptStage.PRE_HANDOFF])
def test_a_refusal_before_the_handoff_never_stores_attempted(stage: AttemptStage) -> None:
    # TM07: the handoff rule holds in both directions.
    reason = min(ATTEMPT_REASONS[stage])
    body = json.loads(canonical_bytes(refused(stage, reason).body()))
    assert body["handoff"] == "NOT_ATTEMPTED"
    with pytest.raises(ValidationError, match="its stage implies"):
        CallAttemptRecord.model_validate_json(canonical_bytes({**body, "handoff": "ATTEMPTED"}))


@pytest.mark.parametrize("stage", list(AttemptStage))
def test_only_a_response_or_cleanup_refusal_hashes_a_response_frame(stage: AttemptStage) -> None:
    # TM08 / TM09: no stage before the response may name a response frame.
    reason = min(ATTEMPT_REASONS[stage])
    if stage in {AttemptStage.RESPONSE, AttemptStage.CLEANUP}:
        record = CallAttemptRecord.refusal(
            BOUND, stage, reason, at_utc_ns=AT_NS, response_frame=RESPONSE_FRAME
        )
        assert record.response_frame_sha256 is not None
    else:
        with pytest.raises(ValidationError, match="hashes the response frame"):
            CallAttemptRecord.refusal(
                BOUND, stage, reason, at_utc_ns=AT_NS, response_frame=RESPONSE_FRAME
            )


def test_a_binding_refuses_a_frame_header_and_a_card_of_another_shape() -> None:
    request = attempt_request()
    frame = frame_of(request)
    # TM19: the 4-byte length header is part of the frame that is compared.
    for header in ((len(frame) - 3).to_bytes(4, "big"), b"\x00\x00\x00\x00"):
        with pytest.raises(ValueError, match="frame is not"):
            of_call(request, header + frame[4:])
    # TM10: a card is exactly (version, text).
    with pytest.raises(TypeError, match="card is"):
        of_call(request, frame, card=(*CARD, "extra"))


def test_a_status_refuses_a_request_id_positions_or_binding_of_another_type() -> None:
    # TM11 / TM12 / TM13.
    for positions in ((True,), ("0",)):
        with pytest.raises(TypeError, match="a status is"):
            AttemptStatus(BOUND.request_id, ST.RESULT, positions, BOUND)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="a status is"):
        AttemptStatus(None, ST.REFUSED_BEFORE_BEGIN, (), None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="a status is"):
        AttemptStatus(BOUND.request_id, ST.RESULT, (), dict(BOUND))  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["role", "purpose", "provider_id"])
def test_the_nested_binding_is_strict_in_python_mode_too(field: str) -> None:
    # TM14 (RM24 / RV37): the float and numeric-string cases are refused by StrictInt alone; the
    # binding's own strict config is what refuses a plain string for an enum.
    inner = dict(BOUND)
    with pytest.raises(ValidationError):
        CallAttemptRecord.model_validate(
            {**dict(BEGIN), "binding": {**inner, field: str(inner[field].value)}}
        )
