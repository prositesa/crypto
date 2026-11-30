"""Canonical calculation evidence for a PAPER child; no native ownership or I/O."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_continuation import SliceContinuation
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import RiskCheckRecord, content_hash
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_verdict import ApprovedOrderIntent


class SliceRiskEvidence(BaseModel):
    """Raw v3 operands plus the continuation needed for their distinct replay.

    The contained v3 context is not an ordinary entry replay. The independent
    continuation verifier below is the acceptance path for this wrapper.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    format: Literal["trader.paper-slice-recheck.v1"]
    parent_answer: GateAnswer
    parent_record_json: str
    key: DispatchKey
    context_json: str


def slice_evidence_json(
    parent: GateAnswer, parent_record: RiskCheckRecord, key: DispatchKey,
    context: DecisionContextV3,
) -> str:
    model = SliceRiskEvidence(
        format="trader.paper-slice-recheck.v1", parent_answer=parent,
        parent_record_json=parent_record.to_json(), key=key,
        context_json=context.to_bytes().decode("ascii"),
    )
    return canonical_bytes(model.model_dump(mode="json")).decode("ascii")


def decode_slice_evidence(text: str) -> tuple[SliceRiskEvidence, DecisionContextV3]:
    model = SliceRiskEvidence.model_validate_json(text, strict=True)
    if canonical_bytes(model.model_dump(mode="json")).decode("ascii") != text:
        raise ValueError("PAPER_SLICE_CANONICAL_EVIDENCE_REQUIRED")
    raw = model.context_json.encode("ascii")
    context = DecisionContextV3.model_validate_json(raw, strict=True)
    if context.to_bytes() != raw:
        raise ValueError("PAPER_SLICE_CANONICAL_CONTEXT_REQUIRED")
    return model, context


def verify_slice_recheck_json(
    text: str, *, candidate: ApprovedOrderIntent, record: DispatchRecord,
    ledger: ReservationLedger,
) -> bool:
    """Verify stored child calculation against the exact BEFORE ledger and row.

    The native owner separately binds the immutable parent receipt, complete
    financial coordinate, actual task and physical FULL publication. This pure
    calculation proof cannot establish those runtime ownership facts.
    """
    from trader_domain.risk_verify import verify_slice_continuation  # noqa: PLC0415

    try:
        evidence, context = decode_slice_evidence(text)
        data, decision = context.payload, context.payload.decision
        source = decision.inputs.native_paper
        parent_record = RiskCheckRecord.from_json(evidence.parent_record_json)
        answer = data.expected_answer
        if (
            type(source) is not NativePaperSourceV2 or source.evaluation_ledger != ledger
            or answer.approval != candidate or evidence.key != record.key
            or candidate.intent_id != record.key.intent_id or candidate.key != record.instrument
            or candidate.book is not record.scope.book or record.quantity is None
            or record.quantity > candidate.quantity
            or content_hash(parent_record.intent) != content_hash(decision.intent)
            or content_hash(parent_record.verdict)
            != content_hash(evidence.parent_answer.verdict.to_record())
            or content_hash(answer) != data.expected_answer_sha256
        ):
            return False
        return verify_slice_continuation(
            decision.intent, decision.inputs, decision.limits, decision.pre_state,
            decision.derived.restore(), context.evaluation_policy(), answer,
            continuation=SliceContinuation(evidence.parent_answer, evidence.key),
            aggregate=data.aggregate_context(),
        )
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return False
