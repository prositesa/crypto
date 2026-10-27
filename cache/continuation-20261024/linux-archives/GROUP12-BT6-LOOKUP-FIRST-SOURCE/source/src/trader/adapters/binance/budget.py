"""Request-weight budget of the Binance REST path: lanes, the one-minute window, throttle and ban.

Owner document: EXECUTION.md section 12 (rate-limit budget: four lanes PROTECT, EXEC, RECON, DATA;
the last three together use at most ``rate.ip_weight_fraction`` of the live pool; 429 stops the
non-essential lanes, 418 stops everything), research/binance.md BX-RL-01 to BX-RL-03 and BX-DC-12
(the numbers), GLOSSARY.md ``RateGovernor``.
Filled in: Phase 2 (AR-P-02), read side. The order pool (``X-MBX-ORDER-COUNT-*``) is only recorded:
no request of this package consumes it.

What the budget does, in order, for every request:

1. ``admit`` checks the ban, the throttle and (outside PROTECT) the cap of the lane, and reserves
   the weight of the request BEFORE it is sent. A request that does not fit is refused locally with
   a ``BudgetRefusal``; nothing is sent.
2. ``record_response`` replaces the guess by the exchange's own counter (``X-MBX-USED-WEIGHT-1M``)
   when the response carries one, except for an endpoint whose counter the exchange documents as
   inaccurate (``bookTicker``, BX-RL-02). The counter includes other clients on the same IP.
3. ``record_throttle`` turns an HTTP 429 (non-essential lanes wait) or 418 (everything waits) into
   a deadline. ``Retry-After`` is used when the response carries it; otherwise the documented
   minimum applies.

The estimate of the weight used in the current window is the LARGER of (a) the weight this process
charged in the last 60 seconds and (b) the last counter the exchange reported plus everything
charged since the request that carried it. Both only ever over-estimate (a fixed server window that
has just rolled looks fuller than it is), never under-estimate: the cost of a wrong guess is a
refused non-essential read, not a ban.

PROTECT is never throttled locally (EXECUTION 12): it is still counted, but only a ban stops it. A
lane other than PROTECT may use at most ``floor(limit * fraction)`` of the pool, so the rest of the
pool is reserved for protection and emergency calls (BX-CFG-14).

Time comes from the injected ``Clock`` (monotonic readings only). Not thread safe: one owner, the
asyncio loop of ``core``.
"""

from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader.adapters.base.transport import RateLimitHeaders, RateLimitKind
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.outcomes import HTTP_TEAPOT_BAN

WEIGHT_WINDOW_S: Final = 60
"""The weight pool is per minute (BX-RL-01: ``REQUEST_WEIGHT`` 2400 per minute)."""
DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE: Final = 2400
"""BX-RL-01 and BX-DC-12: the IP pool until ``exchangeInfo.rateLimits`` says otherwise."""
BAN_MINIMUM_S: Final = 120
"""BX-RL-03: an IP ban "scaling from 2 minutes to 3 days"; used when no Retry-After arrives."""
BAN_MAXIMUM_S: Final = 3 * 86_400
"""BX-RL-03: the longest documented ban (3 days); a larger Retry-After is cut to this."""
THROTTLE_DEFAULT_S: Final = WEIGHT_WINDOW_S
"""A 429 without Retry-After blocks the non-essential lanes for one weight window (engineering
choice: the window in which the pool was exceeded cannot have rolled before that)."""
RETRY_AFTER_MINIMUM_S: Final = 1
"""A Retry-After of zero or less is read as one second, never as "no wait"."""
ORDER_COUNT_WINDOWS_S: Final = (10, 60)
"""The windows of ``X-MBX-ORDER-COUNT-*`` that are recorded (BX-RL-02: 10S and 1M seen)."""
_WEIGHT_HEADER_1M: Final = "x-mbx-used-weight-1m"


class Lane(StrEnum):
    """The four lanes of the RateGovernor (GLOSSARY.md, EXECUTION 12)."""

    PROTECT = "PROTECT"
    EXEC = "EXEC"
    RECON = "RECON"
    DATA = "DATA"


class RefusalReason(StrEnum):
    """Why a request was refused locally."""

    BAN_ACTIVE = "ban_active"
    THROTTLE_ACTIVE = "throttle_active"
    WEIGHT_CAP = "weight_cap"


class BudgetRefusal(Exception):  # noqa: N818 - a refusal, not an error of the program
    """The request does not fit the budget now. Nothing was sent."""

    def __init__(self, reason: RefusalReason, retry_after_ns: int) -> None:
        """Create the refusal; ``retry_after_ns`` is a lower bound on the wait (never negative)."""
        super().__init__(f"request refused locally: {reason.value}")
        self.reason = reason
        self.retry_after_ns = max(retry_after_ns, 0)


@dataclass(slots=True)
class _RefundMark:
    refunded: bool = False


@dataclass(frozen=True, slots=True)
class _RefundReceipt:
    owner: object
    number: int
    weight: int
    mark: _RefundMark = field(default_factory=_RefundMark, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class Ticket:
    """The reservation of one request. Hand it back to ``record_response`` or ``refund``."""

    number: int
    lane: Lane
    weight: int
    admitted_mono_ns: int
    _refund: _RefundReceipt | None = field(default=None, repr=False, compare=False, kw_only=True)


@dataclass(frozen=True, slots=True)
class BudgetSnapshot:
    """The state of the budget at one instant, for the status page and the tests."""

    limit_per_minute: int | None
    cap_non_protect: int | None
    used_estimate: int
    own_in_window: int
    observed_used: int | None
    banned_until_mono_ns: int | None
    throttled_until_mono_ns: int | None
    missing_weight_headers: int
    unreadable_weight_headers: int
    order_counts: tuple[tuple[int, int], ...]
    """``(window_seconds, value)`` of the last ``X-MBX-ORDER-COUNT-*`` readings."""


@dataclass(frozen=True, slots=True)
class _Charge:
    number: int
    weight: int
    admitted_mono_ns: int


@dataclass(frozen=True, slots=True)
class _Observation:
    value: int
    ticket_number: int
    seen_mono_ns: int


def lane_cap(limit_per_minute: int, fraction: float) -> int:
    """The most weight a lane other than PROTECT may have used in a window: floor(limit x fraction).

    Raises:
        ValueError: ``fraction`` is not in (0, 1] or the limit is not positive.
    """
    if limit_per_minute <= 0 or not 0 < fraction <= 1:
        raise ValueError("the limit must be positive and the fraction in (0, 1]")
    return int(Decimal(limit_per_minute) * Decimal(str(fraction)))


class WeightBudget:
    """The weight pool of one host (the futures host, or the spot host of ``apiRestrictions``).

    ``limit_per_minute`` None means "the pool size is not known": no cap is enforced (the spot host
    pool is REQUIRES_VERIFICATION, EXECUTION 10.1), but a ban and a throttle still stop requests.
    """

    def __init__(
        self,
        clock: Clock,
        *,
        limit_per_minute: int | None,
        non_protect_fraction: float,
    ) -> None:
        """Create an empty budget. ``non_protect_fraction`` is ``rate.ip_weight_fraction``."""
        if limit_per_minute is not None:
            lane_cap(limit_per_minute, non_protect_fraction)  # validates both
        elif not 0 < non_protect_fraction <= 1:
            raise ValueError("the fraction must be in (0, 1]")
        self._clock = clock
        self._limit = limit_per_minute
        self._fraction = non_protect_fraction
        self._charges: deque[_Charge] = deque()
        self._observation: _Observation | None = None
        self._next_number = 1
        self._lifetime_owner = object()
        self._lifetime_charged_weight = 0
        self._banned_until: int | None = None
        self._throttled_until: int | None = None
        self._missing_weight = 0
        self._unreadable_weight = 0
        self._order_counts: dict[int, int] = {}

    # -- configuration -----------------------------------------------------------------------

    def adopt_limit(self, limit_per_minute: int) -> None:
        """Use the live pool size read from ``exchangeInfo.rateLimits`` (BX-RL-01).

        Raises:
            ValueError: the limit is not positive.
        """
        lane_cap(limit_per_minute, self._fraction)
        self._limit = limit_per_minute

    # -- admission ---------------------------------------------------------------------------

    def admit(self, lane: Lane, weight: int) -> Ticket:
        """Reserve ``weight`` for a request of ``lane``, or refuse it.

        Raises:
            ValueError: ``weight`` is not positive.
            BudgetRefusal: a ban or throttle is active, or the lane's cap would be exceeded.
        """
        if weight <= 0:
            raise ValueError("a request weighs at least 1")
        now = self._clock.monotonic_ns()
        self._expire(now)
        if self._banned_until is not None:
            raise BudgetRefusal(RefusalReason.BAN_ACTIVE, self._banned_until - now)
        if lane is not Lane.PROTECT:
            if self._throttled_until is not None:
                raise BudgetRefusal(RefusalReason.THROTTLE_ACTIVE, self._throttled_until - now)
            self._check_cap(weight, now)
        ticket = Ticket(
            self._next_number,
            lane,
            weight,
            now,
            _refund=_RefundReceipt(self._lifetime_owner, self._next_number, weight),
        )
        self._next_number += 1
        self._charges.append(_Charge(ticket.number, weight, now))
        self._lifetime_charged_weight += weight
        return ticket

    def _check_cap(self, weight: int, now: int) -> None:
        if self._limit is None:
            return
        cap = lane_cap(self._limit, self._fraction)
        if self._used(now) + weight > cap:
            raise BudgetRefusal(RefusalReason.WEIGHT_CAP, self._next_relief(now))

    def refund(self, ticket: Ticket) -> None:
        """Give a reservation back: the request was never sent (CONNECT fault, local refusal)."""
        receipt = ticket._refund  # noqa: SLF001 - the native budget's private ticket receipt
        if (
            receipt is not None
            and receipt.owner is self._lifetime_owner
            and (receipt.number, receipt.weight) == (ticket.number, ticket.weight)
            and not receipt.mark.refunded
        ):
            receipt.mark.refunded = True
            self._lifetime_charged_weight -= receipt.weight
        self._charges = deque(c for c in self._charges if c.number != ticket.number)

    # -- what the exchange said --------------------------------------------------------------

    def record_response(
        self, ticket: Ticket, headers: RateLimitHeaders, *, weight_header_reliable: bool = True
    ) -> None:
        """Adopt the exchange's own weight counter and remember the order counters.

        ``weight_header_reliable`` False is for an endpoint whose ``X-MBX-USED-WEIGHT-1M`` the
        exchange documents as inaccurate (``bookTicker``, BX-RL-02): that counter is neither adopted
        nor counted as missing, and the weight already charged for the request stands.
        """
        if weight_header_reliable:
            self._adopt_weight(ticket, headers)
        for window in ORDER_COUNT_WINDOWS_S:
            count = headers.value(RateLimitKind.ORDER_COUNT, window)
            if count is not None:
                self._order_counts[window] = count

    def _adopt_weight(self, ticket: Ticket, headers: RateLimitHeaders) -> None:
        now = self._clock.monotonic_ns()
        reading = headers.value(RateLimitKind.USED_WEIGHT, WEIGHT_WINDOW_S)
        if reading is not None:
            held = self._observation
            window_ns = WEIGHT_WINDOW_S * NS_PER_S
            # Answers can arrive out of order: a reading that belongs to an older request than the
            # one already held does not replace it (it is the newer reading of the counter).
            if (
                held is None
                or ticket.number >= held.ticket_number
                or now - held.seen_mono_ns >= window_ns
            ):
                self._observation = _Observation(reading, ticket.number, now)
        elif any(name.lower() == _WEIGHT_HEADER_1M for name in headers.malformed):
            self._unreadable_weight += 1
        else:
            self._missing_weight += 1

    def record_throttle(self, http_status: int, retry_after_s: int | None) -> int:
        """Remember a 429 (block non-essential lanes) or a 418 (block every lane).

        ``retry_after_s`` is the ``Retry-After`` header when the response had a readable one. A
        ban is never shortened by a later, smaller deadline. Returns the wait in seconds that this
        answer applied: the header bounded to 1 second .. 3 days, or the default when there was
        none (the caller reports it, because a new process starts with no memory of the ban).
        """
        now = self._clock.monotonic_ns()
        if http_status == HTTP_TEAPOT_BAN:
            seconds = _wait_seconds(retry_after_s, BAN_MINIMUM_S)
            self._banned_until = max(self._banned_until or 0, now + seconds * NS_PER_S)
        else:
            seconds = _wait_seconds(retry_after_s, THROTTLE_DEFAULT_S)
            self._throttled_until = max(self._throttled_until or 0, now + seconds * NS_PER_S)
        return seconds

    def ban(self, retry_after_s: int | None) -> None:
        """Apply a ban announced by ANOTHER host's budget (an IP ban covers every host)."""
        self.record_throttle(HTTP_TEAPOT_BAN, retry_after_s)

    # -- state -------------------------------------------------------------------------------

    @property
    def lifetime_charged_weight(self) -> int:
        """Own admitted weight minus once-only never-sent refunds, over this instance's life.

        Uncertain sends stay charged. Window expiry and exchange/IP counters do not affect this
        observation; reading it neither reads the clock nor changes admission or quota state.
        """
        return self._lifetime_charged_weight

    def snapshot(self) -> BudgetSnapshot:
        """The current state."""
        now = self._clock.monotonic_ns()
        self._expire(now)
        observed = self._observation.value if self._observation is not None else None
        return BudgetSnapshot(
            limit_per_minute=self._limit,
            cap_non_protect=(
                lane_cap(self._limit, self._fraction) if self._limit is not None else None
            ),
            used_estimate=self._used(now),
            own_in_window=sum(charge.weight for charge in self._charges),
            observed_used=observed,
            banned_until_mono_ns=self._banned_until,
            throttled_until_mono_ns=self._throttled_until,
            missing_weight_headers=self._missing_weight,
            unreadable_weight_headers=self._unreadable_weight,
            order_counts=tuple(sorted(self._order_counts.items())),
        )

    # -- internals ---------------------------------------------------------------------------

    def _expire(self, now: int) -> None:
        window_ns = WEIGHT_WINDOW_S * NS_PER_S
        while self._charges and now - self._charges[0].admitted_mono_ns >= window_ns:
            self._charges.popleft()
        if self._observation is not None and now - self._observation.seen_mono_ns >= window_ns:
            self._observation = None
        if self._banned_until is not None and now >= self._banned_until:
            self._banned_until = None
        if self._throttled_until is not None and now >= self._throttled_until:
            self._throttled_until = None

    def _used(self, now: int) -> int:
        """The larger of our own charges and the exchange's counter plus the newer charges."""
        own = sum(charge.weight for charge in self._charges)
        observation = self._observation
        if observation is None or now - observation.seen_mono_ns >= WEIGHT_WINDOW_S * NS_PER_S:
            return own
        newer = sum(c.weight for c in self._charges if c.number > observation.ticket_number)
        return max(own, observation.value + newer)

    def _next_relief(self, now: int) -> int:
        """A lower bound on the wait until the oldest thing that fills the window has aged out."""
        window_ns = WEIGHT_WINDOW_S * NS_PER_S
        expiries = [c.admitted_mono_ns + window_ns for c in self._charges]
        if self._observation is not None:
            expiries.append(self._observation.seen_mono_ns + window_ns)
        return min(expiries) - now if expiries else 0


def _wait_seconds(retry_after_s: int | None, default_s: int) -> int:
    if retry_after_s is None:
        return default_s
    return min(max(retry_after_s, RETRY_AFTER_MINIMUM_S), BAN_MAXIMUM_S)
