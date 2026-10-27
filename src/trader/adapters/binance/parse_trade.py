"""Classify gate evidence with the accepted L0 write classifier; never derive fills here.

A place/cancel/amend reply is not a query or userTrades. In particular its avgPrice,
executedQty and fee fields cannot manufacture a VenueOrder/VenueFill snapshot.
Query/native-history parsing remains owned by the later gate.read consumer.
"""

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, WireError, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, classify_write_outcome
from trader_domain.venues import require_binance_segment


def classify_gate_reply(segment: ContractVenue, reply: GateOutcome) -> ClassifiedWriteOutcome:
    require_binance_segment(segment)
    captured: GateOutcome | None = None
    if type(reply) is GateOutcome:
        try:
            captured = decode(GateOutcome, encode(reply))
        except (WireError, AttributeError, TypeError, ValueError):
            captured = None
    # A malformed producer value remains unknown through the same native classifier.
    return classify_write_outcome(segment=segment, gate_outcome=captured)
