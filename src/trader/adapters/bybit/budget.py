"""Request budget of the Bybit public REST reads: one IP pool, the product share, the 403 ban.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "budget.py: IP pool 600 per 5 s with a product share of 0.5. An HTTP 403 stops every Bybit REST
    call for 600 s and raises VENUE_DOWN. Rate headers X-Bapi-Limit*") and the FV research of
    2026-10-23 (.cache/fv-design/research/bybit.md section 9, DOC v5/rate-limit): every REST
    request of one IP counts against ONE pool of 600 requests in a 5-second window, shared by both
    REST origins; over it the venue answers HTTP 403 "access too frequent", and the client must then
    stop every session and wait at least 10 minutes. The per-UID limits of the private endpoints
    (``X-Bapi-Limit``, ``X-Bapi-Limit-Status``, ``X-Bapi-Limit-Reset-Timestamp``, retCode 10006) do
    not apply to the public reads: LIVE 2026-10-15 none of the 29 public answers carried those
    headers (.cache/mv-design/fixtures/bybit/README.md fact 9).
Filled in: multi-venue task MV7, READ SIDE ONLY.

What the budget does for every request (the Binance ``WeightBudget`` is the model; a Bybit public
request has no weight, it counts 1):

1. ``admit`` refuses locally, before anything is sent, when the venue is DOWN (a 403 ban is
   running: every lane, PROTECT included), when a throttle is running (every lane but PROTECT), when
   the lanes other than PROTECT have used their share of the window (``floor(600 x 0.5)`` = 300 in
   any 5 s), or when the request would be the 601st of the window in ANY lane. The last rule is
   stricter than the Binance budget, whose PROTECT lane is only counted: on Bybit going over the pool
   is a ban of at least 10 minutes for every call, protection included, so the request that would
   cause it is refused instead.
2. ``record_ip_ban`` (HTTP 403) marks the venue DOWN for ``ban_s`` (600 s, never less; a longer
   ``Retry-After`` is kept, up to 3 days). Every later ``admit`` raises ``BudgetRefusal`` with the
   reason ``VENUE_DOWN`` until the ban has run out. A later, shorter ban never shortens it.
3. ``record_throttle`` (HTTP 429, a rate-limit retCode) holds the lanes other than PROTECT for the
   ``Retry-After`` or, without one, one window (5 s).
4. ``record_response`` keeps the ``X-Bapi-Limit*`` readings of the last answer that carried them
   (``RateHeaders``) and counts the answers whose headers could not be read; nothing is decided on
   them (they describe per-UID limits of signed endpoints, task MV9 and later).

A reservation of a request that never left the machine (a CONNECT fault, a local refusal of the
transport) is given back with ``refund``. Time comes from the injected ``Clock`` (monotonic readings
only). Not thread safe: one owner, the asyncio loop of ``core``.
"""

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader.adapters.base.transport import HttpResponse
from trader_domain.clock import NS_PER_S, Clock

IP_POOL_REQUESTS: Final = 600
"""DOC v5/rate-limit (FV research section 9): requests of one IP in one window, both origins."""
IP_POOL_WINDOW_S: Final = 5
"""DOC v5/rate-limit: the window of the IP pool, in seconds."""
PRODUCT_SHARE_DEFAULT: Final = 0.5
"""Multi-venue plan MV7: the share of the IP pool the lanes other than PROTECT may use. Proposed
default, not financial advice, to be calibrated."""
IP_BAN_S: Final = 600
"""DOC v5/rate-limit ("403, access too frequent": stop all sessions and wait at least 10 minutes);
multi-venue plan MV7: 600 s. A ban is never shorter than this."""
BAN_MAXIMUM_S: Final = 3 * 86_400
"""Engineering bound, no document id: a ``Retry-After`` above three days is cut to it."""
THROTTLE_DEFAULT_S: Final = IP_POOL_WINDOW_S
"""Engineering bound: without ``Retry-After`` a throttle lasts one window, because the window in
which the pool was exceeded cannot have rolled before that."""
RETRY_AFTER_MINIMUM_S: Final = 1
"""A ``Retry-After`` of zero or less is read as one second, never as "no wait"."""
RATE_HEADER_MAX_DIGITS: Final = 15
"""Engineering bound: a value of an ``X-Bapi-Limit*`` header has at most this many digits (a reset
timestamp in milliseconds has 13)."""

HEADER_LIMIT: Final = "x-bapi-limit"
HEADER_LIMIT_STATUS: Final = "x-bapi-limit-status"
HEADER_LIMIT_RESET: Final = "x-bapi-limit-reset-timestamp"
_RATE_HEADERS: Final = (HEADER_LIMIT, HEADER_LIMIT_STATUS, HEADER_LIMIT_RESET)


class Lane(StrEnum):
    """The four lanes of the RateGovernor (GLOSSARY.md, EXECUTION 12). Every MV7 read is DATA."""

    PROTECT = "PROTECT"
    EXEC = "EXEC"
    RECON = "RECON"
    DATA = "DATA"


class RefusalReason(StrEnum):
    """Why a request was refused locally (nothing was sent)."""

    VENUE_DOWN = "venue_down"
    """A 403 ban is running: every Bybit REST call stops (multi-venue plan MV7)."""
    THROTTLE_ACTIVE = "throttle_active"
    """A 429 or a rate-limit code holds the lanes other than PROTECT."""
    SHARE_SPENT = "share_spent"
    """The lanes other than PROTECT used their share of the window."""
    POOL_FULL = "pool_full"
    """The request would be over the venue's own pool in this window: any lane."""


class BudgetRefusal(Exception):  # noqa: N818 - a refusal, not an error of the program
    """The request does not fit the budget now. Nothing was sent."""

    def __init__(self, reason: RefusalReason, retry_after_ns: int) -> None:
        """Create the refusal; ``retry_after_ns`` is a lower bound on the wait (never negative)."""
        super().__init__(f"request refused locally: {reason.value}")
        self.reason = reason
        self.retry_after_ns = max(retry_after_ns, 0)


@dataclass(frozen=True, slots=True)
class Ticket:
    """The reservation of one request. Hand it back to ``record_response`` or ``refund``."""

    number: int
    lane: Lane
    admitted_mono_ns: int


@dataclass(frozen=True, slots=True)
class RateHeaders:
    """The ``X-Bapi-Limit*`` readings of one answer (None: absent) and the unreadable names."""

    limit: int | None
    remaining: int | None
    reset_ms: int | None
    malformed: tuple[str, ...] = ()

    @property
    def present(self) -> bool:
        """True when the answer carried at least one readable reading."""
        return any(value is not None for value in (self.limit, self.remaining, self.reset_ms))


NO_RATE_HEADERS: Final = RateHeaders(limit=None, remaining=None, reset_ms=None)
"""The readings of an answer without ``X-Bapi-Limit*`` headers (every public answer, LIVE)."""


def read_rate_headers(response: HttpResponse) -> RateHeaders:
    """The ``X-Bapi-Limit*`` readings of ``response``; never raises.

    A value that is not plain digits (at most ``RATE_HEADER_MAX_DIGITS``) is not converted: its
    name is listed in ``malformed`` and the reading stays None (fail closed).
    """
    values: dict[str, int | None] = dict.fromkeys(_RATE_HEADERS)
    malformed: list[str] = []
    for name in _RATE_HEADERS:
        raw = response.header(name)
        if raw is None:
            continue
        text = raw.strip()
        if text.isascii() and text.isdigit() and len(text) <= RATE_HEADER_MAX_DIGITS:
            values[name] = int(text)
        else:
            malformed.append(name)
    return RateHeaders(
        limit=values[HEADER_LIMIT],
        remaining=values[HEADER_LIMIT_STATUS],
        reset_ms=values[HEADER_LIMIT_RESET],
        malformed=tuple(malformed),
    )


@dataclass(frozen=True, slots=True)
class BudgetSnapshot:
    """The state of the budget at one instant, for the status page and the tests."""

    requests_per_window: int
    window_s: int
    cap_non_protect: int
    used_in_window: int
    venue_down: bool
    venue_down_until_mono_ns: int | None
    throttled_until_mono_ns: int | None
    ip_bans: int
    last_rate_headers: RateHeaders | None
    unreadable_rate_headers: int


def share_cap(requests_per_window: int, share: float) -> int:
    """The most requests the lanes other than PROTECT may send in one window: floor(pool x share).

    Raises:
        ValueError: the pool is not positive or ``share`` is not in (0, 1].
    """
    if requests_per_window <= 0 or not 0 < share <= 1:
        raise ValueError("the pool must be positive and the share in (0, 1]")
    return int(Decimal(requests_per_window) * Decimal(str(share)))


class RequestBudget:
    """The IP pool of the Bybit REST origins for this process. See the module docstring."""

    def __init__(
        self,
        clock: Clock,
        *,
        requests_per_window: int = IP_POOL_REQUESTS,
        window_s: int = IP_POOL_WINDOW_S,
        product_share: float = PRODUCT_SHARE_DEFAULT,
        ban_s: int = IP_BAN_S,
    ) -> None:
        """Create an empty budget.

        Raises:
            ValueError: a bound is not positive, the share is not in (0, 1], the share leaves no
                request, or ``ban_s`` is below the documented 600 s.
        """
        if share_cap(requests_per_window, product_share) < 1:
            raise ValueError("the share of the pool must leave at least one request")
        if window_s <= 0:
            raise ValueError("the window must be positive")
        if ban_s < IP_BAN_S:
            raise ValueError("a ban lasts at least the documented 600 s")
        self._clock = clock
        self._limit = requests_per_window
        self._window_ns = window_s * NS_PER_S
        self._window_s = window_s
        self._cap = share_cap(requests_per_window, product_share)
        self._ban_s = ban_s
        self._admitted: deque[tuple[int, int, Lane]] = deque()
        self._next_number = 1
        self._down_until: int | None = None
        self._throttled_until: int | None = None
        self._bans = 0
        self._last_headers: RateHeaders | None = None
        self._unreadable_headers = 0

    # -- admission ---------------------------------------------------------------------------

    def admit(self, lane: Lane) -> Ticket:
        """Reserve one request of ``lane``, or refuse it (see the module docstring).

        Raises:
            BudgetRefusal: the venue is down, a throttle runs, the share or the pool is spent.
        """
        now = self._clock.monotonic_ns()
        self._expire(now)
        if self._down_until is not None:
            raise BudgetRefusal(RefusalReason.VENUE_DOWN, self._down_until - now)
        if lane is not Lane.PROTECT:
            if self._throttled_until is not None:
                raise BudgetRefusal(RefusalReason.THROTTLE_ACTIVE, self._throttled_until - now)
            others = sum(1 for _, _, held in self._admitted if held is not Lane.PROTECT)
            if others + 1 > self._cap:
                raise BudgetRefusal(RefusalReason.SHARE_SPENT, self._relief(now, protect=False))
        if len(self._admitted) + 1 > self._limit:
            raise BudgetRefusal(RefusalReason.POOL_FULL, self._relief(now, protect=True))
        ticket = Ticket(self._next_number, lane, now)
        self._next_number += 1
        self._admitted.append((ticket.number, now, lane))
        return ticket

    def refund(self, ticket: Ticket) -> None:
        """Give a reservation back: the request never left the machine."""
        self._admitted = deque(entry for entry in self._admitted if entry[0] != ticket.number)

    # -- what the venue said -------------------------------------------------------------------

    def record_response(self, ticket: Ticket, headers: RateHeaders) -> None:
        """Keep the ``X-Bapi-Limit*`` readings of an answer; count unreadable ones."""
        del ticket  # every request counts 1 whatever the answer; the reservation stands
        if headers.malformed:
            self._unreadable_headers += 1
        if headers.present:
            self._last_headers = headers

    def record_ip_ban(self, retry_after_s: int | None) -> int:
        """HTTP 403: the venue is DOWN for every lane. Returns the seconds this answer applied.

        The wait is ``ban_s`` or the ``Retry-After``, whichever is longer, at most three days; a
        running ban is never shortened.
        """
        now = self._clock.monotonic_ns()
        seconds = self._ban_s
        if retry_after_s is not None:
            seconds = max(seconds, min(retry_after_s, BAN_MAXIMUM_S))
        self._down_until = max(self._down_until or 0, now + seconds * NS_PER_S)
        self._bans += 1
        return seconds

    def record_throttle(self, retry_after_s: int | None) -> int:
        """HTTP 429 or a rate-limit code: hold the lanes other than PROTECT. Returns the seconds.

        The wait is the ``Retry-After`` (1 s to three days) or, without one, one window.
        """
        now = self._clock.monotonic_ns()
        if retry_after_s is None:
            seconds = THROTTLE_DEFAULT_S
        else:
            seconds = min(max(retry_after_s, RETRY_AFTER_MINIMUM_S), BAN_MAXIMUM_S)
        self._throttled_until = max(self._throttled_until or 0, now + seconds * NS_PER_S)
        return seconds

    # -- state -------------------------------------------------------------------------------

    @property
    def venue_down(self) -> bool:
        """True while a 403 ban runs (VENUE_DOWN: every Bybit REST call is refused)."""
        self._expire(self._clock.monotonic_ns())
        return self._down_until is not None

    def snapshot(self) -> BudgetSnapshot:
        """The current state."""
        now = self._clock.monotonic_ns()
        self._expire(now)
        return BudgetSnapshot(
            requests_per_window=self._limit,
            window_s=self._window_s,
            cap_non_protect=self._cap,
            used_in_window=len(self._admitted),
            venue_down=self._down_until is not None,
            venue_down_until_mono_ns=self._down_until,
            throttled_until_mono_ns=self._throttled_until,
            ip_bans=self._bans,
            last_rate_headers=self._last_headers,
            unreadable_rate_headers=self._unreadable_headers,
        )

    # -- internals ---------------------------------------------------------------------------

    def _expire(self, now: int) -> None:
        while self._admitted and now - self._admitted[0][1] >= self._window_ns:
            self._admitted.popleft()
        if self._down_until is not None and now >= self._down_until:
            self._down_until = None
        if self._throttled_until is not None and now >= self._throttled_until:
            self._throttled_until = None

    def _relief(self, now: int, *, protect: bool) -> int:
        """A lower bound on the wait until the oldest counted request has left the window."""
        counted = [
            admitted
            for _, admitted, lane in self._admitted
            if protect or lane is not Lane.PROTECT
        ]
        return min(counted) + self._window_ns - now if counted else 0


__all__ = [
    "BAN_MAXIMUM_S",
    "HEADER_LIMIT",
    "HEADER_LIMIT_RESET",
    "HEADER_LIMIT_STATUS",
    "IP_BAN_S",
    "IP_POOL_REQUESTS",
    "IP_POOL_WINDOW_S",
    "NO_RATE_HEADERS",
    "PRODUCT_SHARE_DEFAULT",
    "THROTTLE_DEFAULT_S",
    "BudgetRefusal",
    "BudgetSnapshot",
    "Lane",
    "RateHeaders",
    "RefusalReason",
    "RequestBudget",
    "Ticket",
    "read_rate_headers",
    "share_cap",
]
