"""P12 BT11 (part), L0: ReplayClock and the streaming k-way merge of replay events.

Only the merge and the clock exist. There is no ReplayMarketFacts (and no LookAheadError), no
archive-reader shell over chunk_stream and no BacktestRunner. Of the BT11 look-ahead canaries
only the prefix invariance of the merge itself (LA-1) is covered; LA-2..LA-9 are still open.

Why L0 and not trader_lab/replay.py (PLAN 4.2): the merge and the clock are pure, and the
trader_lab package stays closed by the SCOPE-EMPTY tripwire (tests/architecture/rules/scope.py,
PHASE_12_PACKAGES), so they live next to the other BT11 L0 kernel, chunk_stream.

Why ReplayClock is not ManualClock (PLAN 4.1 reads "ReplayClock (ManualClock, clock.py:92)"):
ManualClock (trader_domain/clock.py:125) has step_utc_ns, which moves the wall clock by a delta
of either sign, so it can step backwards. A replay clock is only ever set to the available_ns of
the event being handed out and never moves backwards, so it is its own class with no backwards
step, and the merge and the loop accept that exact type only (no subclass, no stand-in).

Pure and deterministic (laws S5/S6): no file, network or host clock read, no entropy, and no
hash(), id() or set iteration. The total order is exactly event_order_key of
trader_domain.replay_events; the stream position only separates heap entries whose keys are
equal, and equal keys are refused before either event is handed out. Every input is consumed
lazily with at most one look-ahead element per stream, so no stream is ever materialised.

A refusal is final: after any error the merge, and a ReplayLoop over it, raises that same error
instance again on every later next(), never StopIteration, so a caller that catches one refusal
and keeps iterating cannot mistake it for the end of the replay (no silent truncation).
"""

import heapq
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Self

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

if TYPE_CHECKING:
    from types import TracebackType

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
    """Two events carry the same ordering identity; input order must never break a tie."""


class ReplayClockError(ReplayError):
    """A bad replay time, a step backwards, or a clock that is not exactly a ReplayClock."""


def _instant(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ReplayClockError("replay time is a nonnegative integer of nanoseconds")
    return value


class ReplayClock:
    """Clock protocol of L0 for a replay: time is the ``available_ns`` of the last event.

    It never reads the host clock and only moves forward. The monotonic reading is the
    replay time elapsed since the start, so both readings advance together. Unlike
    ManualClock it has no step that can move the wall clock backwards.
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


class _ReplayMerge:
    """The merge as an explicit iterator, so that a refusal stays final.

    A generator would be finished after its first error and answer StopIteration from then
    on. This iterator keeps the first error (with its original traceback, so re-raising it
    does not grow the traceback) and raises that same instance on every later call. Any
    other error, including one raised by an input stream, ends the merge the same way: a
    step that did not complete leaves its look-ahead state unknown, so it is never resumed.
    """

    __slots__ = (
        "_clock",
        "_failure",
        "_failure_traceback",
        "_heap",
        "_last_keys",
        "_refill",
        "_sources",
    )

    def __init__(self, streams: Iterable[Iterable[ReplayEvent]], clock: ReplayClock) -> None:
        if type(clock) is not ReplayClock:
            raise ReplayClockError("a replay merge is driven by a ReplayClock only")
        self._clock = clock
        self._sources = tuple(iter(stream) for stream in streams)
        self._last_keys: list[OrderKey | None] = [None] * len(self._sources)
        self._heap: list[tuple[OrderKey, int, ReplayEvent]] = []
        self._refill: tuple[int, ...] = tuple(range(len(self._sources)))
        self._failure: BaseException | None = None
        self._failure_traceback: TracebackType | None = None

    def __iter__(self) -> Self:
        """The merge is its own single-use iterator."""
        return self

    def __next__(self) -> ReplayEvent:
        """The next event in the total order, after the clock is advanced to it.

        Raises:
            StopIteration: every stream ended and no refusal happened.
            ReplayError: the refusal of this step, or the first refusal of an earlier one.
        """
        if self._failure is not None:
            raise self._failure.with_traceback(self._failure_traceback)
        try:
            event = self._advance()
        except BaseException as error:
            self._failure = error
            self._failure_traceback = error.__traceback__
            raise
        if event is None:
            raise StopIteration
        return event

    def _advance(self) -> ReplayEvent | None:
        """Refill the stream of the last handed-out event, then hand out the smallest key."""
        for index in self._refill:
            pulled = _pull(self._sources[index], self._last_keys[index])
            if pulled is not None:
                self._last_keys[index] = pulled[0]
                heapq.heappush(self._heap, (pulled[0], index, pulled[1]))
        self._refill = ()
        if not self._heap:
            return None
        key, index, event = heapq.heappop(self._heap)
        if self._heap and self._heap[0][0] == key:
            raise ReplayDuplicateError(
                "duplicate replay ordering identity; merge needs a unique source sequence"
            )
        self._clock.advance_to(event.available_ns)
        self._refill = (index,)
        return event


def merged_events(
    streams: Sequence[Iterable[ReplayEvent]], clock: ReplayClock
) -> Iterator[ReplayEvent]:
    """Merge already-ordered streams into the one total order of ``event_order_key``.

    Before each event is handed out the clock is advanced to its ``available_ns``. A stream
    is read one element at a time: the element after a handed-out event is pulled only when
    the caller asks for the next event. The clock is checked here, before anything is read.

    Raises:
        ReplayClockError: ``clock`` is not exactly a ReplayClock (raised by this call), or an
            event would move the clock backwards (raised by a later next()).
        ReplayStreamOrderError: a stream goes backwards in its own key or yields a non-event.
        ReplayDuplicateError: two events share one ordering identity.
    """
    return _ReplayMerge(streams, clock)


class ReplayLoop:
    """One single-use replay pass: the merged events and the clock they drive."""

    __slots__ = ("_clock", "_events")

    def __init__(self, streams: Sequence[Iterable[ReplayEvent]], clock: ReplayClock) -> None:
        """Bind the ordered input streams to the clock; nothing is read yet.

        Raises:
            ReplayClockError: ``clock`` is not exactly a ReplayClock.
        """
        self._events = merged_events(tuple(streams), clock)
        self._clock = clock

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
