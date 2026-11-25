"""OKX public IP budgets (MV8): per-endpoint rolling windows and WS connect rate.

Saved DOC public/market sections give the endpoint limits; Connect gives 3 attempts
per second per IP. One instance must be shared by every OKX client/origin in a process.
Per-instrument vendor pools are intentionally combined, a conservative capacity bound.
50011 or HTTP429 holds ALL REST pools. There is no retry, sleep or hidden queue.
"""

from collections import deque
from dataclasses import dataclass
from typing import Final

from trader.adapters.okx.endpoints import ReadEndpoint, is_listed
from trader_domain.clock import NS_PER_S, Clock

WS_CONNECTS_PER_SECOND: Final = 3
THROTTLE_DEFAULT_S: Final = 2
MAX_BACKOFF_S: Final = 3 * 86_400


class BudgetRefusal(Exception):  # noqa: N818 - a local admission outcome
    """Nothing was sent; the owner decides when to try again."""

    def __init__(self, reason: str, retry_after_ns: int) -> None:
        """Retain only a fixed reason and a nonnegative wait."""
        self.reason = reason
        self.retry_after_ns = max(0, retry_after_ns)
        super().__init__(f"OKX budget: {reason}")


@dataclass(frozen=True, slots=True)
class Ticket:
    """An opaque reservation of one endpoint's window."""

    number: int
    endpoint: ReadEndpoint
    admitted_mono_ns: int


class RequestBudget:
    """The shared pool owner; monotonic time is supplied by the native Clock."""

    def __init__(self, clock: Clock) -> None:
        """Start empty; opening a client sends nothing."""
        self._clock = clock
        self._requests: dict[str, deque[Ticket]] = {}
        self._connects: deque[int] = deque()
        self._next_number = 0
        self._throttle_until = 0

    def admit(self, endpoint: ReadEndpoint) -> Ticket:
        """Reserve a known endpoint or refuse before transport admission."""
        if not is_listed(endpoint):
            raise ValueError("endpoint is not a native public table row")
        now = self._clock.monotonic_ns()
        if now < self._throttle_until:
            raise BudgetRefusal("throttle_active", self._throttle_until - now)
        entries = self._requests.setdefault(endpoint.name, deque())
        window_ns = endpoint.window_s * NS_PER_S
        while entries and entries[0].admitted_mono_ns <= now - window_ns:
            entries.popleft()
        if len(entries) >= endpoint.requests_per_window:
            raise BudgetRefusal("pool_full", entries[0].admitted_mono_ns + window_ns - now)
        self._next_number += 1
        ticket = Ticket(self._next_number, endpoint, now)
        entries.append(ticket)
        return ticket

    def refund(self, ticket: Ticket) -> None:
        """Refund only this exact reservation when transport proves nothing left."""
        entries = self._requests.get(ticket.endpoint.name)
        if entries is not None:
            self._requests[ticket.endpoint.name] = deque(
                item for item in entries if item is not ticket
            )

    def record_throttle(self, retry_after_s: int | None = None) -> int:
        """A rate answer blocks all REST pools; a shorter later answer never shortens it."""
        wait = THROTTLE_DEFAULT_S if retry_after_s is None else retry_after_s
        wait = max(THROTTLE_DEFAULT_S, min(wait, MAX_BACKOFF_S))
        self._throttle_until = max(
            self._throttle_until, self._clock.monotonic_ns() + wait * NS_PER_S
        )
        return wait

    def admit_connect(self) -> None:
        """Count a WS connect attempt, shared across public and business routes."""
        now = self._clock.monotonic_ns()
        while self._connects and self._connects[0] <= now - NS_PER_S:
            self._connects.popleft()
        if len(self._connects) >= WS_CONNECTS_PER_SECOND:
            raise BudgetRefusal("connect_pool_full", self._connects[0] + NS_PER_S - now)
        self._connects.append(now)
