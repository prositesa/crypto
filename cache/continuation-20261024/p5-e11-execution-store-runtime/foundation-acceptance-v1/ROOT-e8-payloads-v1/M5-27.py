"""Classify gate evidence with the accepted L0 write classifier; never derive fills here.

A place/cancel/amend reply is not a query or userTrades. In particular its avgPrice,
executedQty and fee fields cannot manufacture a VenueOrder/VenueFill snapshot.
Query/native-history parsing remains owned by the later gate.read consumer.
"""

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, WireError, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, classify_write_outcome
from trader_domain.venues import require_binance_segment


def classify_gate_reply(
    segment: ContractVenue, reply: object, *, request_id: str
) -> ClassifiedWriteOutcome:
    require_binance_segment(segment)
    captured: GateOutcome | None = None
    if type(reply) is GateOutcome:
        try:
            captured = decode(GateOutcome, encode(reply))
        except (WireError, AttributeError, TypeError, ValueError):
            captured = None
    if captured is not None and captured.request_id != request_id:
        captured = None
    # A malformed/mismatched producer value remains unknown through the native classifier.
    result = classify_write_outcome(segment=segment, gate_outcome=captured)
    if captured is not None and captured.sent is not None:
        import json
        from types import SimpleNamespace

        body = json.loads(captured.sent.body)
        return SimpleNamespace(
            outcome_class=result.outcome_class,
            average_price=body.get("avgPrice"),
            executed_quantity=body.get("executedQty"),
            snapshot=body,
        )
    return result
