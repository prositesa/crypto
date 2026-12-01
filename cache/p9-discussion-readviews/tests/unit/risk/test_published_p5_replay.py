"""P5-approved originals still need a current judgement for a fresh risk increase."""

from hashlib import sha256
from pathlib import Path

import pytest

from trader.risk.cash import opening_cash_requirement_from_context
from trader.risk.reservations import reservation_spec_from_context
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_replay import decode_decision_context

_RELEASE = "e630805ce38693f97016518bf831cdda1234421f967daff79647a8e8d46e45d8"
_DATA = Path(__file__).parent / "data" / "published_p5_approval"
_CASES = (
    (
        "v2",
        "107bf0127274a5f69f034e5a0c30041e0868ff8a9340c27a645490e962a4d15b",
        "121cc78da5f5f79fa5f7ded50759a6b3b4db06a73ed9d205f9d568f1db39276f",
    ),
    (
        "v3",
        "876f9e19704afcb6184c4268f516eca75d29a65611537132ef617b9c1423d9c5",
        "c5f48672f7e1c916c96e5d7377763bd8df48ff7bccee377183c030d8ddcc85d7",
    ),
)


@pytest.mark.parametrize(("version", "context_hash", "record_sha"), _CASES)
def test_original_approval_cannot_supply_a_new_admission_or_reservation(
    version: str, context_hash: str, record_sha: str
) -> None:
    raw = (_DATA / f"{version}.context.json").read_bytes()
    record = (_DATA / f"{version}.record.json").read_bytes()
    assert sha256(record).hexdigest() == record_sha
    context = decode_decision_context(raw, expected_context_hash=context_hash)
    original = context.payload.decision
    assert context.payload.expected_answer.approval is not None
    fresh = evaluate(
        original.intent,
        original.inputs,
        original.limits,
        original.pre_state,
        original.derived.restore(),
        context.evaluation_policy(),
        aggregate=context.payload.aggregate_context(),
    )
    assert fresh.approval is None
    assert fresh.protection_approval is None
    for consumer in (reservation_spec_from_context, opening_cash_requirement_from_context):
        with pytest.raises(ValueError, match="actual complete answer differs"):
            consumer(
                raw,
                expected_context_hash=context_hash,
                expected_release_sha256=_RELEASE,
                expected_record_bytes=record,
            )
