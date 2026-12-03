"""Phase 5 E11: the one core RateGovernor behind the keyless Binance trade face.

P5 AMENDMENT 5 E11: the RateGovernor stays in core, sits below the gate's caps and reads the
rate headers the gate returns. This adapter admits each write with the lane and weight of its
WriteRow and declared effect, keeps the ticket, and hands the gate's answer back to the governor:
the SENT rate headers, a 429 or 418 with its Retry-After, or a refund when no byte left core.

Lanes (si-design G18 / G13, with core's governor lanes):
- a risk-reducing write (declared RISK_REDUCING, or a cancel without an envelope) is PROTECT:
  never capped by the shared CORE fraction; when it bears IP weight it is also charged to
  CORE_REDUCE (300 a minute, fapi and dapi one pool) and refused locally, retryable, above it;
- every other write is EXEC, under ``rate.ip_weight_fraction`` of the pool. Its charge is at
  least 1: a weight-0 USD-M entry is over-counted, never free (the governor has no weight-0
  EXEC admission).

No send, signing, retry or trade authority is created here.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.adapters.base.sbox_client import ClientRefusedError
from trader.adapters.base.transport import rate_limit_headers_from_pairs, retry_after_from_pairs
from trader.execution.rate import GovernorTicket, RateGovernor
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.guard_wire import (
    FaultPhase,
    GateEffect,
    GateOutcome,
    GateOutcomeKind,
    WriteRequest,
    decode,
)
from trader_domain.rate_budget import BudgetRefusal, Lane, RateLimitHeaders
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import VenueId

WRITE_WEIGHTS: Mapping[str, int] = MappingProxyType(
    {
        "BN-UM-ORDER-NEW": 0,
        "BN-UM-ORDER-CANCEL": 1,
        "BN-UM-ORDER-AMEND": 0,
        "BN-UM-ALGO-NEW": 0,
        "BN-UM-ALGO-CANCEL": 1,
        "BN-UM-LEVERAGE": 1,
        "BN-UM-MARGIN-TYPE": 1,
        "BN-CM-ORDER-NEW": 1,
        "BN-CM-ORDER-CANCEL": 1,
        "BN-CM-ORDER-AMEND": 1,
        "BN-CM-ALGO-NEW": 1,
        "BN-CM-ALGO-CANCEL": 1,
        "BN-CM-LEVERAGE": 1,
        "BN-CM-MARGIN-TYPE": 1,
    }
)
"""The DOC IP weight of every row (BX-RL-04; the gate's allow-list carries the same numbers):
USD-M placements and amends cost 0, cancels and settings 1; every COIN-M write costs 1."""
ORDER_COUNTED: frozenset[WriteOperation] = frozenset(
    {WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW, WriteOperation.ORDER_AMEND}
)
"""The writes that count against the exchange order-count buckets (G13)."""

CANCELS: Final = frozenset({WriteOperation.ORDER_CANCEL, WriteOperation.ALGO_CANCEL})
NO_HEADERS: Final = RateLimitHeaders(readings=(), malformed=())
THROTTLE_STATUSES: Final = frozenset({418, 429})


class TradeRateError(ValueError):
    """A write row or permit the governor adapter does not own; nothing was admitted."""


@dataclass(frozen=True, slots=True)
class RatePermit:
    """One live governor admission for one write row; handed back exactly once."""

    ticket: GovernorTicket
    row: WriteRow


def _economic_request(request: WriteRequest) -> tuple[object, ...]:
    envelope = request.envelope
    return (
        request.venue,
        request.segment,
        request.endpoint_id,
        tuple(sorted(request.params.items())),
        request.client_id,
        request.intent_id,
        None
        if envelope is None
        else (
            envelope.origin,
            envelope.effect,
            envelope.reference_symbol,
            envelope.declared_stop,
            envelope.worst_entry_price,
            envelope.target_leverage,
            envelope.margin_type,
        ),
    )


class RateSendPermit:
    """One original ticket and economic request, consumed at the first-byte boundary."""

    def __init__(self, governor: RateGovernor, permit: RatePermit, request: WriteRequest) -> None:
        self._governor, self._permit = governor, permit
        self._request = _economic_request(request)
        self._consumed = False

    @property
    def consumed(self) -> bool:
        return self._consumed

    def consume(self, data: bytes) -> None:
        if self._consumed:
            raise ClientRefusedError("TRADE_RATE_PERMIT_CONSUMED")
        self._consumed = True
        try:
            outer = loads_strict(data)
        except ValueError:
            raise ClientRefusedError("TRADE_RATE_PRE_SEND_REFUSED") from None
        if type(outer) is not dict or "payload" not in outer:
            raise ClientRefusedError("TRADE_RATE_PRE_SEND_REFUSED")
        try:
            request = decode(WriteRequest, canonical_bytes(outer["payload"]))
        except (ValueError, TypeError, KeyError):
            raise ClientRefusedError("TRADE_RATE_PRE_SEND_REFUSED") from None
        if _economic_request(request) != self._request:
            raise ClientRefusedError("TRADE_RATE_PRE_SEND_REFUSED")
        try:
            self._governor.recheck(self._permit.ticket)
        except (BudgetRefusal, ValueError, TypeError):
            raise ClientRefusedError("TRADE_RATE_PRE_SEND_REFUSED") from None


class GovernorRateSource:
    """The face's RateSource over the shared core RateGovernor of one venue."""

    def __init__(
        self,
        governor: RateGovernor,
        *,
        venue: VenueId = VenueId.BINANCE,
        weights: Mapping[str, int] = WRITE_WEIGHTS,
    ) -> None:
        if type(governor) is not RateGovernor or type(venue) is not VenueId:
            raise TradeRateError("TRADE_RATE_NATIVE_GOVERNOR_REQUIRED")
        if any(type(weight) is not int or weight < 0 for weight in weights.values()):
            raise TradeRateError("TRADE_RATE_WEIGHTS_REFUSED")
        self._governor = governor
        self._venue = venue
        self._weights: Mapping[str, int] = MappingProxyType(dict(weights))
        self._open: set[int] = set()
        self._bound: set[int] = set()

    async def acquire(
        self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
    ) -> RatePermit | None:
        """Admit one write, or None when the local budget refuses (retryable, zero bytes)."""
        if type(row) is not WriteRow or type(deadline_ns) is not int:
            raise TradeRateError("TRADE_RATE_NATIVE_ROW_REQUIRED")
        if effect is not None and type(effect) is not GateEffect:
            raise TradeRateError("TRADE_RATE_NATIVE_EFFECT_REQUIRED")
        weight = self._weights.get(row.endpoint_id)
        if weight is None:
            raise TradeRateError("TRADE_RATE_ROW_WEIGHT_MISSING")
        reducing = effect is GateEffect.RISK_REDUCING or (
            effect is None and row.operation in CANCELS
        )
        try:
            ticket = self._governor.admit(
                self._venue,
                Lane.PROTECT if reducing else Lane.EXEC,
                weight if reducing else max(weight, 1),
                counts_as_order=row.operation in ORDER_COUNTED,
                core_reduce=reducing and weight > 0,
            )
        except BudgetRefusal:
            return None
        self._open.add(id(ticket))
        return RatePermit(ticket, row)

    def send_permit(
        self, permit: object, request: WriteRequest, *, scope: VenueScope
    ) -> RateSendPermit:
        reducing = (
            request.envelope is not None and request.envelope.effect is GateEffect.RISK_REDUCING
        ) or (
            request.envelope is None
            and isinstance(permit, RatePermit)
            and permit.row.operation in CANCELS
        )
        if (
            type(permit) is not RatePermit
            or id(permit.ticket) not in self._open
            or id(permit.ticket) in self._bound
            or request.endpoint_id != permit.row.endpoint_id
            or request.venue is not scope.venue_id
            or permit.ticket.venue is not scope.venue_id
            or request.segment != scope.segment.value
            or (permit.ticket.budget_ticket.lane is Lane.PROTECT) != reducing
        ):
            raise TradeRateError("TRADE_RATE_PERMIT_BINDING_REFUSED")
        self._bound.add(id(permit.ticket))
        return RateSendPermit(self._governor, permit, request)

    def release(self, permit: object) -> None:
        """No byte left core: refund the admission once."""
        self._governor.refund(self._take(permit).ticket)

    def settle(self, permit: object, reply: GateOutcome | None) -> None:
        """Account the gate's answer for this admission exactly once."""
        ticket = self._take(permit).ticket
        if type(reply) is not GateOutcome:
            # No answer: the bytes may have left, so the charge stays.
            self._governor.record_response(ticket, NO_HEADERS)
            return
        if reply.outcome is GateOutcomeKind.FAULT and reply.fault_phase is not FaultPhase.CONNECT:
            self._governor.record_response(ticket, NO_HEADERS)
            return
        sent = reply.sent
        if reply.outcome is not GateOutcomeKind.SENT or sent is None:
            # REFUSED, NOT_READY or FAULT CONNECT: zero bytes were sent (4.4).
            self._governor.refund(ticket)
            return
        pairs = tuple(sent.rate_headers.items())
        self._governor.record_response(ticket, rate_limit_headers_from_pairs(pairs))
        if sent.status in THROTTLE_STATUSES:
            self._governor.record_throttle(self._venue, sent.status, retry_after_from_pairs(pairs))

    def _take(self, permit: object) -> RatePermit:
        if type(permit) is not RatePermit or id(permit.ticket) not in self._open:
            raise TradeRateError("TRADE_RATE_FOREIGN_OR_SETTLED_PERMIT")
        self._open.remove(id(permit.ticket))
        self._bound.discard(id(permit.ticket))
        return permit
