from tests.unit.risk.test_paper_native_context import paper_native_case, native_context, anchors
from trader_domain.risk_inputs import NativePaperRecheckData, NativePaperSourceV2
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import ReservationLedger, empty_ledger, reserve, revoke
from trader_domain.risk_intent import RiskBook
from trader.risk.reservations import reservation_spec_from_context
from pydantic import TypeAdapter
context = native_context(paper_native_case())
answer = context.replay(**anchors(context)).answer
view = NativePaperRecheckData(prior_answer_json=canonical_bytes(loads_strict(TypeAdapter(GateAnswer).dump_json(answer))).decode("ascii"), prior_record_json=context.cited_record().to_json(), evaluation_utc_ns=context.payload.decision.inputs.now_utc_ns)
spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
ledger = reserve(empty_ledger(RiskBook.PAPER), spec).ledger
expected = revoke(ledger, spec.original.reservation_id, view.evaluation_utc_ns)
assert view.evaluation_ledger(ledger) == expected.ledger
assert expected.changed and not expected.duplicate
expired = expected.ledger
assert view.evaluation_ledger(expired) == expired
assert revoke(expired, spec.original.reservation_id, view.evaluation_utc_ns).duplicate
print("HOST_PUBLIC_DATA_RECHECK_AND_EXPIRED_DUPLICATE_PASS")
