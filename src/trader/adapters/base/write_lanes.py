"""MV17: the per-UID write lanes of one venue account, with a share reserved for reducing writes.

Owner document: .cache/mv-design/PLAN.md task MV17 ("Budget lanes per UID (DOC rate-limit):
    create, amend and cancel 10/s each; 50% is reserved for reduce-only and cancels; settings 10/s").
Filled in: multi-venue task MV17.

Each lane counts the writes admitted in the last window (a sliding window over the injected
monotonic clock). A risk-increasing write may use only the unreserved part of a lane; a reduce-only
write or a cancel may use all of it, so entries can never starve the protection. Admission never
waits and never sends: ``acquire`` answers True (counted) or False (refused locally, NOT_SENT).
Not thread safe: one owner, the asyncio loop of core.
"""

from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.clock import Clock
from trader_domain.venue_write_binding import WriteRow

_NS_PER_S: Final = 1_000_000_000


@dataclass(frozen=True, slots=True)
class LaneSpec:
    """``capacity`` writes per ``window_s`` seconds; ``reserved`` of it only for reducing writes."""

    capacity: int
    window_s: int
    reserved: Fraction

    def __post_init__(self) -> None:
        if (
            type(self.capacity) is not int
            or self.capacity <= 0
            or type(self.window_s) is not int
            or self.window_s <= 0
            or type(self.reserved) is not Fraction
            or not 0 <= self.reserved < 1
        ):
            raise ValueError("a lane needs a positive capacity and window and a reserve below 1")

    @property
    def open_capacity(self) -> int:
        """What a risk-increasing write may use: floor(capacity x (1 - reserved))."""
        return int(self.capacity * (1 - self.reserved))


class UidWriteLanes:
    """The write lanes of one account, keyed by the allow-list row id each write names."""

    def __init__(self, clock: Clock, lanes: dict[str, LaneSpec]) -> None:
        if not lanes or any(type(spec) is not LaneSpec for spec in lanes.values()):
            raise ValueError("every lane needs its LaneSpec")
        self._clock = clock
        self._lanes = MappingProxyType(dict(lanes))
        self._used: dict[str, deque[int]] = {name: deque() for name in lanes}
        self._last = -1

    async def acquire(self, row: WriteRow, *, reducing: bool, deadline_ns: int) -> bool:
        spec = self._lanes.get(row.endpoint_id) if type(row) is WriteRow else None
        now = self._clock.monotonic_ns()
        if (
            spec is None
            or type(reducing) is not bool
            or type(now) is not int
            or now < self._last
            or type(deadline_ns) is not int
            or deadline_ns <= now
        ):
            return False
        self._last = now
        used = self._used[row.endpoint_id]
        horizon = now - spec.window_s * _NS_PER_S
        while used and used[0] <= horizon:
            used.popleft()
        limit = spec.capacity if reducing else spec.open_capacity
        if len(used) >= limit:
            return False
        used.append(now)
        return True

    def in_window(self, endpoint_id: str) -> int:
        """The writes counted in the lane's current window (as of the last admission)."""
        return len(self._used.get(endpoint_id, ()))
