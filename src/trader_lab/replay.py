"""P12 BT11 (part): ReplayClock and the streaming k-way merge of replay events.

Pure and deterministic (laws S5/S6): no file, network or host clock read, no entropy. The
total order is exactly ``trader_domain.replay_events.event_order_key``; the stream position
only separates heap entries whose keys are equal, and equal keys are refused before either
event is handed out. Every input is consumed lazily with at most one look-ahead element per
stream, so no stream is ever materialised.

This module is not a producer: the archive reader and ReplayMarketFacts are separate BT11
parts and are not implemented here.
"""

import heapq
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from typing import Self

from trader_domain.clock import utc_datetime_from_ns
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    FilterSnapshot,
    FundingSettled,
    FuturesStat,
    LiquidationPrint,
    ReplayEvent,
    UniverseChange,
    event_order_key,
)

type OrderKey = tuple[int, int, str, str, int, str]

_EVENT_TYPES = (
    BarClosed,
    AggTradePrint,
    LiquidationPrint,
    FuturesStat,
    FundingSettled,
    UniverseChange,
    FilterSnapshot,
)


class ReplayError(ValueError):
    """A replay input or clock request that would break the one total order."""


class ReplayStreamOrderError(ReplayError):
    """An input stream is not strictly increasing in its own ``event_order_key``."""


class ReplayDuplicateError(ReplayError):
    """Two streams carry the same ordering identity; input order must never break a tie."""


class ReplayClockError(ReplayError):
    """The replay clock was given a bad time or asked to move backwards."""


def _instant(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ReplayClockError("replay time is a nonnegative integer of nanoseconds")
    return value


class ReplayClock:
    """Clock protocol of L0 for a replay: time is the ``available_ns`` of the last event.

    It never reads the host clock and only moves forward. The monotonic reading is the
    replay time elapsed since the start, so both readings advance together.
    """

    __slots__ = ("_start_ns", "_utc_ns")

    def __init__(self, start_utc_ns: int) -> None:
        """Create a clock showing ``start_utc_ns`` (the replay window start)."""
        self._start_ns = _instant(start_utc_ns)
        self._utc_ns = self._start_ns

    def now_utc_ns(self) -> int:
        """Replay time in nanoseconds since the Unix epoch, UTC."""
        return self._utc_ns

    def now_utc(self) -> datetime:
        """The same replay instant as an aware UTC datetime."""
        return utc_datetime_from_ns(self._utc_ns)

    def monotonic_ns(self) -> int:
        """Replay nanoseconds elapsed since the clock's start; never goes backwards."""
        return self._utc_ns - self._start_ns

    def advance_to(self, available_ns: int) -> None:
        """Move to ``available_ns``; an equal time is allowed, an earlier one is refused.

        Raises:
            ReplayClockError: the time is malformed or earlier than the current reading.
        """
        if _instant(available_ns) < self._utc_ns:
            raise ReplayClockError("the replay clock never moves backwards")
        self._utc_ns = available_ns


def _pull(
    source: Iterator[ReplayEvent], previous: OrderKey | None
) -> tuple[OrderKey, ReplayEvent] | None:
    """Take one element of one stream and check it against that stream's previous key."""
    try:
        event = next(source)
    except StopIteration:
        return None
    if not isinstance(event, _EVENT_TYPES):
        raise ReplayStreamOrderError("a replay stream yields ReplayEvent values only")
    key = event_order_key(event)
    if previous is not None and key <= previous:
        if key == previous:
            raise ReplayDuplicateError("duplicate replay ordering identity inside one stream")
        raise ReplayStreamOrderError("a replay stream must already be ordered by event_order_key")
    return key, event


def merged_events(
    streams: Sequence[Iterable[ReplayEvent]], clock: ReplayClock
) -> Iterator[ReplayEvent]:
    """Merge already-ordered streams into the one total order of ``event_order_key``.

    Before each event is handed out the clock is advanced to its ``available_ns``. A stream
    is read one element at a time: the element after a handed-out event is pulled only when
    the caller asks for the next event.

    Raises:
        ReplayStreamOrderError: a stream goes backwards in its own key.
        ReplayDuplicateError: two events share one ordering identity.
        ReplayClockError: an event would move the clock backwards.
    """
    sources = [iter(stream) for stream in streams]
    last_keys: list[OrderKey | None] = [None] * len(sources)
    heap: list[tuple[OrderKey, int, ReplayEvent]] = []
    refill = list(range(len(sources)))
    while True:
        for index in refill:
            pulled = _pull(sources[index], last_keys[index])
            if pulled is not None:
                last_keys[index] = pulled[0]
                heapq.heappush(heap, (pulled[0], index, pulled[1]))
        if not heap:
            return
        key, index, event = heapq.heappop(heap)
        if heap and heap[0][0] == key:
            raise ReplayDuplicateError(
                "duplicate replay ordering identity; merge needs a unique source sequence"
            )
        clock.advance_to(event.available_ns)
        refill = [index]
        yield event


class ReplayLoop:
    """One single-use replay pass: the merged events and the clock they drive."""

    __slots__ = ("_clock", "_events")

    def __init__(self, streams: Sequence[Iterable[ReplayEvent]], clock: ReplayClock) -> None:
        """Bind the ordered input streams to the clock; nothing is read yet."""
        if type(clock) is not ReplayClock:
            raise ReplayClockError("a replay loop is driven by a ReplayClock only")
        self._clock = clock
        self._events = merged_events(tuple(streams), clock)

    @property
    def clock(self) -> ReplayClock:
        """The clock this loop advances."""
        return self._clock

    def __iter__(self) -> Self:
        """The loop is its own single-use iterator."""
        return self

    def __next__(self) -> ReplayEvent:
        """Advance the clock to the next event's ``available_ns`` and hand it out."""
        return next(self._events)
