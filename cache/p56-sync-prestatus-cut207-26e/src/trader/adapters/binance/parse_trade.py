"""Classify gate evidence with the accepted L0 write classifier; never derive fills here.

A place/cancel/amend reply is not a query or userTrades. In particular its avgPrice,
executedQty and fee fields cannot manufacture a VenueOrder/VenueFill snapshot.
Query/native-history parsing remains owned by the later gate.read consumer.
"""

from dataclasses import replace
from typing import Final

from trader.adapters.base.transport import retry_after_from_pairs
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, WireError, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, classify_write_outcome
from trader_domain.venues import require_binance_segment

WAIT_STATUSES: Final = frozenset({403, 418, 429})
"""The answers whose ``Retry-After`` reaches the caller (BX-RL-03; ClassifiedOutcome)."""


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
    outcome = classify_write_outcome(segment=segment, gate_outcome=captured)
    sent = captured.sent if captured is not None else None
    if (
        captured is None
        or captured.outcome is not GateOutcomeKind.SENT
        or sent is None
        or sent.status not in WAIT_STATUSES
        or outcome.http_status != sent.status
    ):
        return outcome
    # The classifier never sets the wait; the layer that read the headers does (BX-RL-03).
    waited = retry_after_from_pairs(sent.rate_headers.items())
    return outcome if waited is None else replace(outcome, retry_after_s=waited)
