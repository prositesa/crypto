"""Per-venue admission budgets; no order, network or signing authority."""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from math import isfinite
from threading import Lock

from trader.adapters.base.transport.ratelimit import RateLimitHeaders, RateLimitKind
from trader.adapters.binance.budget import (
    BudgetRefusal,
    BudgetSnapshot,
    Lane,
    RefusalReason,
    Ticket,
    WeightBudget,
)
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.venues import VenueId

_WINDOW_NS = 60 * NS_PER_S


def _positive_int(value: int) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("a rate limit must be a positive integer")
    return value


def _cap(limit: int, fraction: float) -> int:
    _positive_int(limit)
    if type(fraction) not in (int, float) or not isfinite(fraction) or not 0 < fraction <= 1:
        raise ValueError("a rate fraction must be finite and in (0, 1]")
    return int(Decimal(limit) * Decimal(str(fraction)))


@dataclass(frozen=True, slots=True)
class VenueRatePolicy:
    """The two independent limits that one venue may use in one minute."""

    weight_limit_per_minute: int
    weight_fraction: float
    order_limit_per_minute: int
    order_fraction: float

    def __post_init__(self) -> None:
        _cap(self.weight_limit_per_minute, self.weight_fraction)
        _cap(self.order_limit_per_minute, self.order_fraction)


@dataclass(frozen=True, slots=True)
class GovernorTicket:
    """An admitted request bound to one venue and one native budget ticket."""

    venue: VenueId
    budget_ticket: Ticket
    counts_as_order: bool


@dataclass(frozen=True, slots=True)
class VenueRateSnapshot:
    """An immutable view of a venue's two budgets and open tickets."""

    weight: BudgetSnapshot
    orders_used_estimate: int
    orders_cap_per_minute: int
    orders_observed_used: int | None
    open_tickets: int


@dataclass(frozen=True, slots=True)
class _OrderCharge:
    number: int
    admitted_mono_ns: int


@dataclass(frozen=True, slots=True)
class _OrderObservation:
    value: int
    ticket_number: int
    seen_mono_ns: int


class _OrderBudget:
    def __init__(self, clock: Clock, *, limit_per_minute: int, fraction: float) -> None:
        self._clock = clock
        self._cap = _cap(limit_per_minute, fraction)
        self._charges: deque[_OrderCharge] = deque()
        self._observation: _OrderObservation | None = None

    def admit(self, lane: Lane, weight: BudgetSnapshot) -> None:
        now = self._clock.monotonic_ns()
        if weight.banned_until_mono_ns is not None:
            raise BudgetRefusal(
                RefusalReason.BAN_ACTIVE, weight.banned_until_mono_ns - now
            )
        if lane is Lane.PROTECT:
            return
        if weight.throttled_until_mono_ns is not None:
            raise BudgetRefusal(
                RefusalReason.THROTTLE_ACTIVE, weight.throttled_until_mono_ns - now
            )
        if self._used(now) + 1 > self._cap:
            raise BudgetRefusal(RefusalReason.WEIGHT_CAP, self._next_relief(now))

    def add(self, ticket: Ticket) -> None:
        self._charges.append(_OrderCharge(ticket.number, ticket.admitted_mono_ns))

    def refund(self, number: int) -> None:
        self._charges = deque(charge for charge in self._charges if charge.number != number)

    def record_response(self, ticket: Ticket, headers: RateLimitHeaders) -> None:
        value = headers.value(RateLimitKind.ORDER_COUNT, 60)
        if value is None:
            return
        now = self._clock.monotonic_ns()
        held = self._observation
        if (
            held is None
            or ticket.number >= held.ticket_number
            or now - held.seen_mono_ns >= _WINDOW_NS
        ):
            self._observation = _OrderObservation(value, ticket.number, now)

    def snapshot(self) -> tuple[int, int, int | None]:
        now = self._clock.monotonic_ns()
        self._expire(now)
        observed = self._observation.value if self._observation is not None else None
        return self._used(now), self._cap, observed

    def _used(self, now: int) -> int:
        self._expire(now)
        own = len(self._charges)
        observation = self._observation
        if observation is None or now - observation.seen_mono_ns >= _WINDOW_NS:
            return own
        newer = sum(charge.number > observation.ticket_number for charge in self._charges)
        return max(own, observation.value + newer)

    def _next_relief(self, now: int) -> int:
        expiries = [charge.admitted_mono_ns + _WINDOW_NS for charge in self._charges]
        if self._observation is not None:
            expiries.append(self._observation.seen_mono_ns + _WINDOW_NS)
        return max(0, min(expiries, default=now) - now)

    def _expire(self, now: int) -> None:
        while self._charges and now - self._charges[0].admitted_mono_ns >= _WINDOW_NS:
            self._charges.popleft()
        if self._observation is not None and now - self._observation.seen_mono_ns >= _WINDOW_NS:
            self._observation = None


@dataclass(slots=True)
class _VenueBudget:
    weight: WeightBudget
    orders: _OrderBudget
    lock: Lock = field(default_factory=Lock)
    tickets: dict[int, GovernorTicket] = field(default_factory=dict)
    next_zero_ticket: int = -1


class RateGovernor:
    """Admission and response accounting for independent per-venue budgets."""

    def __init__(self, policies: Mapping[VenueId, VenueRatePolicy], clock: Clock) -> None:
        if not isinstance(policies, Mapping) or not policies:
            raise ValueError("at least one explicit venue policy is required")
        self._clock = clock
        self._routes: dict[VenueId, _VenueBudget] = {}
        for venue, policy in policies.items():
            if type(venue) is not VenueId or type(policy) is not VenueRatePolicy:
                raise ValueError("each rate policy must be bound to a VenueId")
            self._routes[venue] = _VenueBudget(
                WeightBudget(
                    clock,
                    limit_per_minute=policy.weight_limit_per_minute,
                    non_protect_fraction=policy.weight_fraction,
                ),
                _OrderBudget(
                    clock,
                    limit_per_minute=policy.order_limit_per_minute,
                    fraction=policy.order_fraction,
                ),
            )

    def admit(
        self, venue: VenueId, lane: Lane, weight: int, *, counts_as_order: bool
    ) -> GovernorTicket:
        """Admit one request or refuse it without granting any send authority."""
        route = self._route(venue)
        if type(lane) is not Lane:
            raise ValueError("a native Lane is required")
        if type(weight) is not int or weight < 0:
            raise ValueError("request weight must be a non-negative integer")
        if type(counts_as_order) is not bool:
            raise ValueError("order accounting must be explicitly boolean")
        if weight == 0 and lane is not Lane.PROTECT:
            raise ValueError("only PROTECT has a weight-zero placement")
        with route.lock:
            if weight:
                ticket = route.weight.admit(lane, weight)
            else:
                ticket = Ticket(route.next_zero_ticket, lane, 0, self._clock.monotonic_ns())
                route.next_zero_ticket -= 1
            try:
                if counts_as_order:
                    route.orders.admit(lane, route.weight.snapshot())
            except BudgetRefusal:
                if ticket.weight:
                    route.weight.refund(ticket)
                raise
            if counts_as_order:
                route.orders.add(ticket)
            admitted = GovernorTicket(venue, ticket, counts_as_order)
            route.tickets[ticket.number] = admitted
            return admitted

    def refund(self, ticket: GovernorTicket) -> None:
        """Return a never-sent admission once, preserving the exchange counters."""
        if type(ticket) is not GovernorTicket:
            raise ValueError("a native governor ticket is required")
        route = self._route(ticket.venue)
        with route.lock:
            self._take(route, ticket)
            if ticket.budget_ticket.weight:
                route.weight.refund(ticket.budget_ticket)
            if ticket.counts_as_order:
                route.orders.refund(ticket.budget_ticket.number)
            del route.tickets[ticket.budget_ticket.number]

    def record_response(
        self,
        ticket: GovernorTicket,
        headers: RateLimitHeaders,
        *,
        weight_header_reliable: bool = True,
    ) -> None:
        """Consume one admission and adopt the gate-returned native counters."""
        if type(ticket) is not GovernorTicket:
            raise ValueError("a native governor ticket is required")
        if type(headers) is not RateLimitHeaders or type(weight_header_reliable) is not bool:
            raise ValueError("native rate headers and an explicit reliability flag are required")
        route = self._route(ticket.venue)
        with route.lock:
            self._take(route, ticket)
            route.weight.record_response(
                ticket.budget_ticket, headers, weight_header_reliable=weight_header_reliable
            )
            if ticket.counts_as_order:
                route.orders.record_response(ticket.budget_ticket, headers)
            del route.tickets[ticket.budget_ticket.number]

    def record_throttle(
        self, venue: VenueId, http_status: int, retry_after_s: int | None
    ) -> int:
        """Record a native 429 or 418; no local retry is authorized by this method."""
        if type(http_status) is not int or http_status not in {418, 429}:
            raise ValueError("only native 418 and 429 are throttle inputs")
        if retry_after_s is not None and type(retry_after_s) is not int:
            raise ValueError("Retry-After must be integer seconds or None")
        route = self._route(venue)
        with route.lock:
            return route.weight.record_throttle(http_status, retry_after_s)

    def snapshot(self, venue: VenueId) -> VenueRateSnapshot:
        """Return a consistent per-venue snapshot without exposing mutable tickets."""
        route = self._route(venue)
        with route.lock:
            used, cap, observed = route.orders.snapshot()
            return VenueRateSnapshot(
                route.weight.snapshot(), used, cap, observed, len(route.tickets)
            )

    def _route(self, venue: VenueId) -> _VenueBudget:
        if type(venue) is not VenueId or venue not in self._routes:
            raise ValueError("no explicit rate policy for this venue")
        return self._routes[venue]

    @staticmethod
    def _take(route: _VenueBudget, ticket: GovernorTicket) -> None:
        if type(ticket) is not GovernorTicket or type(ticket.budget_ticket) is not Ticket:
            raise ValueError("a native governor ticket is required")
        if route.tickets.get(ticket.budget_ticket.number) is not ticket:
            raise ValueError("foreign, copied or already-consumed ticket")
