"""P12 BT11 (part), L0: ReplayMarketFacts, the as-of market view of one replay.

PLAN 4.1 (the ReplayMarketFacts row) and BT11: "ReplayMarketFacts serves only data with
available_ns <= now and closed bars, else LookAheadError". The view is fed with the events a
ReplayLoop (trader_domain.replay_merge) hands out, in that order, and reads ``now`` from the
SAME ReplayClock that loop advances: the constructor takes that exact type only, so a
ManualClock (which can step back) or a stand-in is refused. An event of a loop that runs on
another clock is ahead of this clock and is refused like any other look-ahead.

Taking an event (``ingest``):

* an event whose ``available_ns`` lies after the clock is refused with LookAheadError and nothing
  is held. Availability is ``available_ns`` (PLAN 4.7: a 1m bar at close + 1 ms + L_see, a 5m
  statistic at timestamp + 900 s), never ``exchange_ns``;
* events are taken in strictly increasing ``event_order_key``. An event at or before the last one
  taken is time reversal and is refused (FactsOrderError), and so is a closed bar that is not
  newer than the newest bar held for its (InstrumentKey, CandleKind): one closed series per pair,
  never silently replaced by a late or a duplicate bar;
* a refused event changes nothing.

Closed bars: only 1m bars are held (a bar of another timeframe is refused), per (InstrumentKey,
CandleKind), in a ring of ``bar_capacity`` bars that the caller states (at most
MAX_BAR_CAPACITY). The ring keeps the Candle of each event it takes, with that event's
``available_ns``; nothing is converted in bulk, and a request builds Decimal sums only for the
buckets it serves.

Serving bars (``closed_candles``, and ``stamped_candles`` with the time of each bar): at most
``count`` closed bars of one timeframe, the newest ones available at ``until_ns``, oldest first,
the shape of the existing MarketFacts port (brain_pack.MarketFacts.closed_candles).

* ``until_ns`` after the clock is LookAheadError. An earlier ``until_ns`` is answered from the
  bars available then, so an answer never depends on events taken after ``until_ns`` (LA-1).
* A 1m bar is served from its own ``available_ns``, so never at its close millisecond (LA-3).
* A coarser timeframe is aggregated by candles.aggregate_candles from the held 1m bars available
  at ``until_ns``, and only COMPLETE buckets are served: a bucket whose last 1m bar is not
  available yet (forming) or that lacks a minute (a gap) is never served. Each served bar is
  stamped with the ``available_ns`` of its last 1m member, its confirming close (LA-9).
* A request that needs more 1m bars than the ring holds (``count * one_minute_bars`` above
  ``bar_capacity``), or whose answer would reach bars the ring has already dropped, is refused
  with FactsWindowError instead of being answered short. A short answer is given only while the
  ring has never dropped a bar, so it is the whole history.

Served at now only (no time argument; whatever is held was available when it was taken): the
latest FundingSettled, the latest FilterSnapshot (as filter_history's point-in-time FilterLookup)
and the latest UniverseChange (the listing state) per InstrumentKey, and the latest FuturesStat
per (InstrumentKey, FuturesStatKind). filter_history.FilterHistory itself does not fit: it is
built from the whole snapshot tuple at once, and before its first snapshot it serves that
snapshot labelled FILTERS_CURRENT, which is later than the request; a replay never may. Its
FilterLookup validator still checks every snapshot served here against ``now``. AggTradePrint and
LiquidationPrint are taken (availability and order checked) but not held: no reader exists yet.

Several events can share one ``available_ns``. A request made between two of them sees the
events taken so far; the runner decides after the last event of an instant.

Out of scope here: the market_quality gap verdict, the archive_reader I/O and the trader_lab
shell. Pure and deterministic: no file, network or host clock read, no entropy, and no hash(),
id() or set iteration.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Final

from trader_domain.candles import (
    Candle,
    CandleKind,
    Timeframe,
    aggregate_candles,
    bucket_open_ms,
)
from trader_domain.filter_history import FilterLookup
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    FilterSnapshot,
    FundingSettled,
    FuturesStat,
    FuturesStatKind,
    LiquidationPrint,
    ReplayEvent,
    UniverseChange,
    event_order_key,
)
from trader_domain.replay_merge import OrderKey, ReplayClock, ReplayClockError, ReplayError
from trader_domain.venues import InstrumentKey

MAX_BAR_CAPACITY: Final = 43_200
"""Engineering bound, no document id: 30 days of 1m bars per (InstrumentKey, CandleKind). The 1h
series of regime_v1 needs 169 closed hours, 10,140 bars."""

_EVENT_TYPES: Final = (
    BarClosed,
    AggTradePrint,
    LiquidationPrint,
    FuturesStat,
    FundingSettled,
    UniverseChange,
    FilterSnapshot,
)


class ReplayFactsError(ReplayError):
    """A request or an input that the as-of view of a replay refuses."""


class LookAheadError(ReplayFactsError):
    """Data that is not available at the replay clock yet: an event, or a request, after now."""


class FactsOrderError(ReplayFactsError):
    """Time reversal: an event not after the last one taken, or a bar not newer than its series."""


class FactsWindowError(ReplayFactsError):
    """A bar request that the bounded ring cannot answer exactly."""


@dataclass(frozen=True, slots=True)
class StampedCandle:
    """One served closed bar and the replay time it became available (its confirming close)."""

    candle: Candle
    available_ns: int


def _checked_key(value: object) -> InstrumentKey:
    if not isinstance(value, InstrumentKey):
        raise ReplayFactsError("facts are kept per InstrumentKey")
    return value


def _checked_kind(value: object) -> CandleKind:
    if not isinstance(value, CandleKind):
        raise ReplayFactsError("bars are kept per CandleKind")
    return value


def _checked_timeframe(value: object) -> Timeframe:
    if not isinstance(value, Timeframe):
        raise ReplayFactsError("bars are served per Timeframe")
    return value


def _checked_statistic(value: object) -> FuturesStatKind:
    if not isinstance(value, FuturesStatKind):
        raise ReplayFactsError("statistics are kept per FuturesStatKind")
    return value


class _BarRing:
    """The closed 1m bars of one (InstrumentKey, CandleKind), oldest first, at most ``limit``."""

    __slots__ = ("_entries", "_evicted", "_limit")

    def __init__(self, limit: int) -> None:
        self._entries: deque[tuple[int, Candle]] = deque()
        self._limit = limit
        self._evicted = False

    @property
    def size(self) -> int:
        """How many bars the ring holds."""
        return len(self._entries)

    def take(self, available_ns: int, bar: Candle) -> None:
        """Hold the next bar; the oldest one is dropped once the ring is over its limit.

        Raises:
            FactsOrderError: the bar does not open after the newest bar held.
        """
        if self._entries and bar.open_time_ms <= self._entries[-1][1].open_time_ms:
            raise FactsOrderError(
                "a closed bar must be newer than the newest bar held for its key and kind"
            )
        self._entries.append((available_ns, bar))
        if len(self._entries) > self._limit:
            self._entries.popleft()
            self._evicted = True

    def newest_first(self, until_ns: int) -> Iterator[tuple[int, Candle]]:
        """The held bars available at ``until_ns``, with that time, newest first."""
        for available_ns, bar in reversed(self._entries):
            if available_ns <= until_ns:
                yield available_ns, bar

    def require_whole(self) -> None:
        """Refuse an answer that ran out of held bars after the ring had dropped one.

        Raises:
            FactsWindowError: the ring has dropped a bar, so older bars may be missing.
        """
        if self._evicted:
            raise FactsWindowError("the answer reaches bars that the ring no longer holds")


def _latest_bars(ring: _BarRing, count: int, until_ns: int) -> tuple[StampedCandle, ...]:
    """The newest ``count`` 1m bars available at ``until_ns``, oldest first."""
    found: list[StampedCandle] = []
    for available_ns, bar in ring.newest_first(until_ns):
        found.append(StampedCandle(bar, available_ns))
        if len(found) == count:
            break
    else:
        ring.require_whole()
    found.reverse()
    return tuple(found)


def _buckets(
    entries: Iterable[tuple[int, Candle]], timeframe: Timeframe
) -> Iterator[tuple[int, list[Candle]]]:
    """Newest-first 1m bars grouped by bucket, each group with the time of its newest bar."""
    bucket = -1
    stamp = 0
    members: list[Candle] = []
    for available_ns, member in entries:
        start = bucket_open_ms(member.open_time_ms, timeframe)
        if start != bucket:
            if members:
                yield stamp, members
            bucket, stamp, members = start, available_ns, []
        members.append(member)
    if members:
        yield stamp, members


def _latest_buckets(
    ring: _BarRing, timeframe: Timeframe, count: int, until_ns: int
) -> tuple[StampedCandle, ...]:
    """The newest ``count`` complete buckets available at ``until_ns``, aggregated, oldest first."""
    expected = timeframe.one_minute_bars
    chosen: list[tuple[int, list[Candle]]] = []
    for stamp, members in _buckets(ring.newest_first(until_ns), timeframe):
        if len(members) == expected:
            chosen.append((stamp, members))
            if len(chosen) == count:
                break
    else:
        ring.require_whole()
    chosen.reverse()
    result = aggregate_candles((bar for _, group in chosen for bar in group), timeframe)
    return tuple(
        StampedCandle(candle, confirmed_ns)
        for (confirmed_ns, _), candle in zip(chosen, result.candles, strict=True)
    )


class ReplayMarketFacts:
    """The as-of view of one replay, fed by its ReplayLoop and read under the loop's clock."""

    __slots__ = (
        "_capacity",
        "_clock",
        "_filters",
        "_funding",
        "_last_key",
        "_listing",
        "_rings",
        "_statistics",
    )

    def __init__(self, clock: ReplayClock, *, bar_capacity: int) -> None:
        """Bind the view to the clock of its replay; ``bar_capacity`` bounds every 1m ring.

        Raises:
            ReplayClockError: ``clock`` is not exactly a ReplayClock.
            ReplayFactsError: ``bar_capacity`` is not an int from 1 to MAX_BAR_CAPACITY.
        """
        if type(clock) is not ReplayClock:
            raise ReplayClockError("replay facts are read under a ReplayClock only")
        if type(bar_capacity) is not int or not 1 <= bar_capacity <= MAX_BAR_CAPACITY:
            raise ReplayFactsError(f"bar_capacity is an int from 1 to {MAX_BAR_CAPACITY}")
        self._clock = clock
        self._capacity = bar_capacity
        self._last_key: OrderKey | None = None
        self._rings: dict[tuple[InstrumentKey, CandleKind], _BarRing] = {}
        self._funding: dict[InstrumentKey, FundingSettled] = {}
        self._filters: dict[InstrumentKey, FilterSnapshot] = {}
        self._listing: dict[InstrumentKey, UniverseChange] = {}
        self._statistics: dict[tuple[InstrumentKey, FuturesStatKind], FuturesStat] = {}

    @property
    def bar_capacity(self) -> int:
        """The most 1m bars held for one (InstrumentKey, CandleKind)."""
        return self._capacity

    @property
    def clock(self) -> ReplayClock:
        """The original replay clock shared by every as-of reader of these market facts."""
        return self._clock

    @property
    def last_order_key(self) -> OrderKey | None:
        """The last actual event ingested; readers keep their own independent progress."""
        return self._last_key

    def ingest(self, event: ReplayEvent) -> None:
        """Take the next event of the replay, as its ReplayLoop handed it out.

        Raises:
            ReplayFactsError: not a replay event, or a closed bar that is not a 1m bar.
            LookAheadError: the event's ``available_ns`` lies after the replay clock.
            FactsOrderError: time reversal (see the module docstring).
        """
        if type(event) not in _EVENT_TYPES:
            raise ReplayFactsError("replay facts take ReplayEvent values only")
        if event.available_ns > self._clock.now_utc_ns():
            raise LookAheadError("an event is taken only once the clock reaches its available_ns")
        key = event_order_key(event)
        if self._last_key is not None and key <= self._last_key:
            raise FactsOrderError("events are taken in strictly increasing event_order_key")
        self._hold(event)
        self._last_key = key

    def _hold(self, event: ReplayEvent) -> None:
        match event:
            case BarClosed():
                self._hold_bar(event)
            case FundingSettled():
                self._funding[event.key] = event
            case FuturesStat():
                self._statistics[event.key, event.statistic] = event
            case UniverseChange():
                self._listing[event.key] = event
            case FilterSnapshot():
                self._filters[event.key] = event
            case AggTradePrint() | LiquidationPrint():
                pass

    def _hold_bar(self, event: BarClosed) -> None:
        bar = event.candle.as_candle()
        if bar.timeframe is not Timeframe.M1:
            raise ReplayFactsError("only closed 1m bars are held; coarser bars are aggregated")
        slot = (event.key, bar.kind)
        ring = self._rings.get(slot)
        if ring is None:
            ring = _BarRing(self._capacity)
            self._rings[slot] = ring
        ring.take(event.available_ns, bar)

    def held(self, key: InstrumentKey, kind: CandleKind) -> int:
        """How many 1m bars are held for (key, kind); never more than ``bar_capacity``."""
        ring = self._rings.get((_checked_key(key), _checked_kind(kind)))
        return 0 if ring is None else ring.size

    def stamped_candles(
        self,
        key: InstrumentKey,
        kind: CandleKind,
        timeframe: Timeframe,
        count: int,
        until_ns: int,
    ) -> tuple[StampedCandle, ...]:
        """At most ``count`` closed bars available at ``until_ns``, oldest first, with their time.

        Raises:
            ReplayFactsError: a malformed request.
            LookAheadError: ``until_ns`` lies after the replay clock.
            FactsWindowError: the ring cannot answer exactly (see the module docstring).
        """
        frame = _checked_timeframe(timeframe)
        ring = self._ring_for(key, kind, frame, count, until_ns)
        if ring is None:
            return ()
        if frame is Timeframe.M1:
            return _latest_bars(ring, count, until_ns)
        return _latest_buckets(ring, frame, count, until_ns)

    def closed_candles(
        self,
        key: InstrumentKey,
        kind: CandleKind,
        timeframe: Timeframe,
        count: int,
        until_ns: int,
    ) -> tuple[Candle, ...]:
        """At most ``count`` closed bars available at ``until_ns``, oldest first.

        Raises: as ``stamped_candles``.
        """
        served = self.stamped_candles(key, kind, timeframe, count, until_ns)
        return tuple(stamped.candle for stamped in served)

    def _ring_for(
        self, key: object, kind: object, timeframe: Timeframe, count: int, until_ns: int
    ) -> _BarRing | None:
        slot = (_checked_key(key), _checked_kind(kind))
        if type(count) is not int or count < 1:
            raise ReplayFactsError("count is a positive int")
        if type(until_ns) is not int or until_ns < 0:
            raise ReplayFactsError("until_ns is a nonnegative int of nanoseconds")
        if until_ns > self._clock.now_utc_ns():
            raise LookAheadError("bars are served only up to the replay clock")
        if count * timeframe.one_minute_bars > self._capacity:
            raise FactsWindowError("the request needs more 1m bars than the ring holds")
        return self._rings.get(slot)

    def funding(self, key: InstrumentKey) -> FundingSettled | None:
        """The latest funding settlement of ``key`` taken so far, or None."""
        return self._funding.get(_checked_key(key))

    def filters(self, key: InstrumentKey) -> FilterLookup | None:
        """The latest filter snapshot of ``key``, as a point-in-time lookup at now, or None."""
        snapshot = self._filters.get(_checked_key(key))
        if snapshot is None:
            return None
        return FilterLookup(
            at_ns=self._clock.now_utc_ns(),
            snapshot=snapshot,
            labels=(),
            source_ref=snapshot.source_ref,
            point_in_time=True,
        )

    def listing(self, key: InstrumentKey) -> UniverseChange | None:
        """The latest universe change of ``key`` (its listing state) taken so far, or None."""
        return self._listing.get(_checked_key(key))

    def statistic(self, key: InstrumentKey, statistic: FuturesStatKind) -> FuturesStat | None:
        """The latest futures statistic of that kind for ``key`` taken so far, or None."""
        return self._statistics.get((_checked_key(key), _checked_statistic(statistic)))
