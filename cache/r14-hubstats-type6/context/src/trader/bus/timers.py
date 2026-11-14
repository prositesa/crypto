"""P5 E11 Timers: the one monotonic deadline heap of core (AR-E-01).

Every deadline in core (the report wait, the settle window, the indeterminate recheck, the
protection deadline, a GTX time-to-live) is a named entry of ONE heap keyed by the injected
clock's monotonic nanoseconds, never the wall clock and never a sleep (P5 section 3: no
time.sleep, no sleep loop; deadlines through Timers). The owner polls ``pop_due`` when it is
woken; Timers itself never waits, schedules a thread or touches the event loop.

Rules:
- a name holds at most one deadline; arming it again replaces the earlier deadline (the stale
  heap entry is skipped when it surfaces, so cancel and re-arm stay O(log n));
- due timers come out in (deadline, arm order) order, each exactly once;
- a deadline is a native non-negative integer, a name a non-empty string;
- the monotonic clock never runs backwards here: a reading below the last one is refused
  (TIMERS_CLOCK_REWOUND), so no timer fires early and none is silently skipped.
"""

import heapq
from dataclasses import dataclass

from trader_domain.clock import Clock


class TimersError(ValueError):
    """A composition or native-data fault; never a deadline outcome."""


@dataclass(frozen=True, slots=True)
class Due:
    """One timer that reached its deadline."""

    name: str
    deadline_ns: int


class Timers:
    """One monotonic deadline heap; names are the owner's (for example a dispatch key text)."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._heap: list[tuple[int, int, str]] = []
        self._live: dict[str, tuple[int, int]] = {}
        self._sequence = 0
        self._last_ns = -1
        self._now()

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise TimersError("TIMERS_CLOCK_REFUSED")
        if value < self._last_ns:
            raise TimersError("TIMERS_CLOCK_REWOUND")
        self._last_ns = value
        return value

    @staticmethod
    def _name(name: str) -> str:
        if type(name) is not str or not name:
            raise TimersError("TIMERS_NAME_REQUIRED")
        return name

    def schedule(self, name: str, deadline_ns: int) -> None:
        """Arm ``name`` at the monotonic ``deadline_ns``; an armed name is re-armed."""
        self._name(name)
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise TimersError("TIMERS_DEADLINE_REFUSED")
        self._sequence += 1
        self._live[name] = (deadline_ns, self._sequence)
        heapq.heappush(self._heap, (deadline_ns, self._sequence, name))

    def cancel(self, name: str) -> bool:
        """Disarm ``name``; False when it was not armed (already due or never armed)."""
        return self._live.pop(self._name(name), None) is not None

    def deadline_ns(self, name: str) -> int | None:
        """The armed deadline of ``name``, or None."""
        armed = self._live.get(self._name(name))
        return None if armed is None else armed[0]

    def _drop_stale(self) -> None:
        heap = self._heap
        while heap:
            deadline, sequence, name = heap[0]
            if self._live.get(name) == (deadline, sequence):
                return
            heapq.heappop(heap)

    def next_deadline_ns(self) -> int | None:
        """The earliest armed deadline, or None when nothing is armed."""
        self._drop_stale()
        return self._heap[0][0] if self._heap else None

    def pop_due(self) -> tuple[Due, ...]:
        """Disarm and return every timer whose deadline is at or before the clock now."""
        now = self._now()
        due: list[Due] = []
        heap = self._heap
        while True:
            self._drop_stale()
            if not heap or heap[0][0] > now:
                return tuple(due)
            deadline, _, name = heapq.heappop(heap)
            del self._live[name]
            due.append(Due(name, deadline))

    def __len__(self) -> int:
        return len(self._live)
