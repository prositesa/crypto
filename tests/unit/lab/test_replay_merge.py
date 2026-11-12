"""BT11 (part), L0: ReplayClock and the streaming k-way merge, checked against ordered_events.

Every control runs the merge on concrete events and compares the actual outcome (handed-out
events, clock readings, refusal type and text, pull counts) with ordered_events or with
literals. Each control runs on the real module and on an unmutated in-memory copy (GREEN), then
on mutants of replay_merge's own source text (compiled in memory, never written to disk), and
must turn RED for every mutant registered against it. The connected-path control feeds the
merge with BarClosed events that the real ChunkStream.bar_closed builds lazily, one row at a
time, over BT2 chunk bytes written by bar_chunk, next to FuturesStat and FundingSettled streams.
"""

import ast
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import cache
from itertools import pairwise
from pathlib import Path
from types import CodeType, ModuleType
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.lab import FAMILY, KEY, make_candle
from trader_domain import replay_merge
from trader_domain.bar_chunk import DAY_MS, BarChunk, ChunkSpec
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.chunk_stream import ChunkStream
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, utc_datetime_from_ns
from trader_domain.contract_family import ContractVenue
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.manage_vocab import FundingModel
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    CandleData,
    FundingSettled,
    FuturesStat,
    FuturesStatKind,
    ReplayEvent,
    UniverseChange,
    event_order_key,
    ordered_events,
)
from trader_domain.replay_merge import (
    ReplayClock,
    ReplayClockError,
    ReplayDuplicateError,
    ReplayError,
    ReplayLoop,
    ReplayStreamOrderError,
    merged_events,
)
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader_domain.clock import Clock

FOREIGN_KEY = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
KEYS = (KEY, FOREIGN_KEY)
# Source lags differ per kind, so exchange time order is NOT availability order.
TRADE_LAG_NS = 3
STAT_LAG_NS = 50
SEEDS = tuple(range(40))
MAX_STEPS = 1_000
SOURCE = Path(replay_merge.__file__).read_text(encoding="utf-8")
CAUGHT = (ValueError, TypeError, AttributeError)

type Label = tuple[str, str]
type Reading = tuple[ReplayEvent, int, int]
type RefusalCase = tuple[str, tuple[tuple[Any, ...], ...], int, tuple[ReplayEvent, ...], Label]

END: Label = ("END", "")
ACCEPTED: Label = ("ACCEPTED", "")
ORDER: Label = (
    "ReplayStreamOrderError",
    "a replay stream must already be ordered by event_order_key",
)
NOT_EVENT: Label = ("ReplayStreamOrderError", "a replay stream yields ReplayEvent values only")
DUPLICATE: Label = (
    "ReplayDuplicateError",
    "duplicate replay ordering identity; merge needs a unique source sequence",
)
DUPLICATE_INSIDE: Label = (
    "ReplayDuplicateError",
    "duplicate replay ordering identity inside one stream",
)
BACKWARDS: Label = ("ReplayClockError", "the replay clock never moves backwards")
BAD_TIME: Label = ("ReplayClockError", "replay time is a nonnegative integer of nanoseconds")
NOT_REPLAY_CLOCK: Label = ("ReplayClockError", "a replay merge is driven by a ReplayClock only")
# The real ChunkStream's own refusal of a row past its last one (chunk_stream.py, row()).
STREAM_FAILED: Label = ("ValueError", "row index lies inside the chunk")

# Connected path: 19 one-minute bars over midnight with minute 1438 missing, so the chunk has
# two day blocks and one gap. Statistics become available at the very instant of some bars (a
# kind-rank tie) and half a minute after others; one funding settles at midnight, one ties a bar.
SEE_NS = 250_000_000
MINUTE_MS = 60_000
HALF_MINUTE_NS = 30 * NS_PER_S
FUNDING_INTERVAL_NS = 8 * 3_600 * NS_PER_S
BAR_MINUTES = (*range(1430, 1438), *range(1439, 1450))
TIED_ROWS = (1, 8, 12)
LATER_ROWS = (4, 15)
FUNDING_TIED_ROW = 14
CUT_ROW = 9
START_NS = BAR_MINUTES[0] * MINUTE_MS * NS_PER_MS
BAR_REF = "chunk:fixture"
STREAM_OF_KIND = {"FUTURES_STAT": 0, "FUNDING_SETTLED": 1, "BAR_CLOSED": 2}
TRIPWIRE = 64


# --------------------------------------------------------------------------- fixtures


def _event(
    available_ns: int, seq: int, *, variant: int = 0, key: InstrumentKey = KEY
) -> ReplayEvent:
    lag = (TRADE_LAG_NS, STAT_LAG_NS, 0)[variant]
    common: dict[str, Any] = {
        "exchange_ns": available_ns - lag,
        "available_ns": available_ns,
        "key": key,
        "family": FAMILY,
        "epoch_id": "epoch-1",
        "source_ref": "synthetic fixture",
        "seq": seq,
    }
    if variant == 0:
        return AggTradePrint(
            **common,
            trade_id=f"trade-{seq}",
            price=Decimal("100.01"),
            quantity=Decimal("0.1"),
            buyer_maker=True,
        )
    if variant == 1:
        return FuturesStat(**common, statistic=FuturesStatKind.OI, open_interest_qty=Decimal(2))
    return UniverseChange(**common, listed=True)


def _rng(seed: int, purpose: str) -> SplitMix64Stream:
    return SplitMix64Stream.for_trial(
        seed=seed, experiment="replay-merge", trial="unit", purpose=purpose
    )


def _pool(seed: int, count: int = 24, *, start_ns: int = 100) -> list[ReplayEvent]:
    """Unique-key events whose available_ns values collide often (six instants)."""
    rng = _rng(seed, "pool")
    return [
        _event(
            start_ns + rng.next_uint64() % 6,
            seq,
            variant=rng.next_uint64() % 3,
            key=KEYS[rng.next_uint64() % 2],
        )
        for seq in range(count)
    ]


def _shuffled[T](items: Iterable[T], rng: SplitMix64Stream) -> list[T]:
    result = list(items)
    for last in range(len(result) - 1, 0, -1):
        other = rng.next_uint64() % (last + 1)
        result[last], result[other] = result[other], result[last]
    return result


def _split(events: Iterable[ReplayEvent], seed: int, ways: int) -> list[list[ReplayEvent]]:
    """Deal events to ``ways`` streams, each ordered by its own key, in a seeded stream order."""
    rng = _rng(seed, "split")
    streams: list[list[ReplayEvent]] = [[] for _ in range(ways)]
    for event in _shuffled(events, rng):
        streams[rng.next_uint64() % ways].append(event)
    return _shuffled((sorted(stream, key=event_order_key) for stream in streams), rng)


def _merge(streams: Iterable[Iterable[ReplayEvent]], start_ns: int = 0) -> list[ReplayEvent]:
    return list(merged_events(tuple(streams), ReplayClock(start_ns)))


class _Spy:
    """An iterator that counts how many elements were pulled from it."""

    def __init__(self, events: Iterable[ReplayEvent]) -> None:
        self._source = iter(events)
        self.pulled = 0

    def __iter__(self) -> Iterator[ReplayEvent]:
        return self

    def __next__(self) -> ReplayEvent:
        event = next(self._source)
        self.pulled += 1
        return event


def _order_fixture() -> tuple[tuple[ReplayEvent, ...], ...]:
    """Ties at one instant across kinds, sequences and venues, in three ordered streams."""
    trade = _event(100, 0)
    stat = _event(100, 0, variant=1)
    later_trade = _event(100, 1)
    listing = _event(101, 0, variant=2)
    foreign = _event(100, 0, key=FOREIGN_KEY)
    return ((stat, listing), (trade, later_trade), (foreign,))


@cache
def _refusal_cases() -> tuple[RefusalCase, ...]:
    """Name, streams, clock start, events handed out before the refusal, and the refusal."""
    low, middle, high = _event(10, 0), _event(10, 1), _event(11, 0)
    late = _event(10, 5)
    twin = low.model_copy(update={"source_ref": "another source"})
    early, early_other = _event(9, 0), _event(9, 1)
    stat, trade = _event(110, 0, variant=1), _event(110, 0)
    before, after = _event(10, 0), _event(12, 0)
    return (
        ("lower seq first", ((middle, low, high), (late,)), 0, (middle,), ORDER),
        ("lower seq last", ((low, high, middle), (late,)), 0, (low, late, high), ORDER),
        ("earlier instant after a later one", ((high, low), (late,)), 0, (late, high), ORDER),
        ("lower kind rank at one instant", ((stat, trade),), 0, (stat,), ORDER),
        ("not a replay event", (("not an event",),), 0, (), NOT_EVENT),
        ("twin in another stream", ((low, middle), (twin,)), 0, (), DUPLICATE),
        (
            "twin found later",
            ((early, low), (early_other,), (twin,)),
            0,
            (early, early_other),
            DUPLICATE,
        ),
        ("twin in the same stream", ((low, twin),), 0, (low,), DUPLICATE_INSIDE),
        ("event before the clock", ((before, after),), 11, (), BACKWARDS),
    )


def _strictly_ordered(stream: Iterable[ReplayEvent]) -> bool:
    keys = [event_order_key(event) for event in stream]
    return all(first < second for first, second in pairwise(keys))


def _look_ahead_fixture() -> tuple[tuple[ReplayEvent, ...], ...]:
    """Four ordered streams of six events each; their available_ns values interleave."""
    return tuple(
        tuple(
            _event(100 + 4 * step + way, 4 * step + way, variant=way % 3, key=KEYS[way % 2])
            for step in range(6)
        )
        for way in range(4)
    )


def _endless_trades() -> Iterator[ReplayEvent]:
    """No end for a reader that pulls only one look-ahead element; reading ahead trips it."""
    for seq in range(TRIPWIRE):
        yield _event(100 + seq, seq)
    raise AssertionError("a never-ending stream was read far beyond one look-ahead element")


def _candle(minute: int, shift: int) -> CandleData:
    base = Decimal(100 + shift) + Decimal("0.25")
    return CandleData.from_candle(
        replace(
            make_candle(),
            open_time_ms=minute * MINUTE_MS,
            close_time_ms=(minute + 1) * MINUTE_MS - 1,
            open=base,
            high=base + 2,
            low=base - 1,
            close=base + 1,
            trades=3 + shift,
        )
    )


@cache
def _chunk() -> tuple[bytes, str]:
    """BT2 canonical bytes and their digest, written through bar_chunk."""
    spec = ChunkSpec(
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        price_scale=Decimal("0.01"),
        quantity_scale=Decimal("0.001"),
        quote_scale=Decimal("0.0001"),
    )
    bars = tuple(_candle(minute, row) for row, minute in enumerate(BAR_MINUTES))
    chunk = BarChunk(spec=spec, bars=bars)
    return chunk.canonical_bytes(), chunk.digest()


def _reader() -> ChunkStream:
    raw, digest = _chunk()
    return ChunkStream(raw, expected_sha256=digest)


def _policy() -> AvailabilityPolicy:
    return AvailabilityPolicy(see_ns=SEE_NS)


def _lazy_bars(reader: ChunkStream, rows: range) -> Iterator[ReplayEvent]:
    """BarClosed events of the real reader, each built only when the merge pulls it."""
    policy = _policy()
    for row in rows:
        yield reader.bar_closed(row, policy=policy, source_ref=BAR_REF, seq=row)


def _stat(timestamp_ns: int, seq: int) -> FuturesStat:
    return FuturesStat(
        exchange_ns=timestamp_ns,
        available_ns=_policy().statistics(timestamp_ns),
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        source_ref="stat:fixture",
        seq=seq,
        statistic=FuturesStatKind.OI,
        open_interest_qty=Decimal(seq + 1),
    )


def _funding(settled_ns: int, seq: int) -> FundingSettled:
    return FundingSettled(
        exchange_ns=settled_ns,
        available_ns=_policy().funding(settled_ns),
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        source_ref="funding:fixture",
        seq=seq,
        rate=Decimal("0.0001"),
        interval_ns=FUNDING_INTERVAL_NS,
        funding_model=FundingModel.DISCRETE,
    )


@cache
def _connected_fixture() -> tuple[
    tuple[BarClosed, ...], tuple[FuturesStat, ...], tuple[FundingSettled, ...]
]:
    """The oracle side: every bar built eagerly, plus the statistic and funding streams."""
    reader = _reader()
    policy = _policy()
    bars = tuple(
        reader.bar_closed(row, policy=policy, source_ref=BAR_REF, seq=row)
        for row in range(reader.row_count)
    )
    lag = policy.statistics_lag_ns
    tied = [bars[row].available_ns - lag for row in TIED_ROWS]
    later = [bars[row].available_ns - lag + HALF_MINUTE_NS for row in LATER_ROWS]
    times = sorted((*tied, *later))
    stats = tuple(_stat(time_ns, seq) for seq, time_ns in enumerate(times))
    fundings = (
        _funding(DAY_MS * NS_PER_MS, 0),
        _funding(bars[FUNDING_TIED_ROW].available_ns, 1),
    )
    return bars, stats, fundings


@cache
def _stream_failure_fixture() -> tuple[tuple[ReplayEvent, ...], tuple[FuturesStat, ...]]:
    """The events handed out before the bar stream fails, and the statistic stream.

    The bar stream asks the real ChunkStream for one row past its last, so the reader raises
    its own ValueError (not a ReplayError) right after the last bar. The statistic stream ends
    with one statistic available half a minute after that bar: it is already in the merge's
    heap when the bar stream fails, so a merge that forgot the failure would go on and hand
    it out instead of raising again.
    """
    bars, stats, _ = _connected_fixture()
    lag = _policy().statistics_lag_ns
    late = _stat(bars[-1].available_ns - lag + HALF_MINUTE_NS, len(stats))
    return ordered_events((*bars, *stats)), (*stats, late)


def _failing_streams(stats: tuple[FuturesStat, ...]) -> tuple[Iterable[ReplayEvent], ...]:
    """A fresh pair on every call, because a generator stream can be consumed only once."""
    reader = _reader()
    return stats, _lazy_bars(reader, range(reader.row_count + 1))


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


def _both(first: Callable[[str], str], second: Callable[[str], str]) -> Callable[[str], str]:
    return lambda source: second(first(source))


NEVER = "if False:"
MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    # the heap key is reduced to available_ns, so stream position breaks every tie
    "key-reduced-to-available-ns": _both(
        _swap(
            "heapq.heappush(self._heap, (pulled[0], index, pulled[1]))",
            "heapq.heappush(self._heap, (pulled[0][:1], index, pulled[1]))",
        ),
        _swap(
            "if self._heap and self._heap[0][0] == key:",
            "if self._heap and event_order_key(self._heap[0][2]) == event_order_key(event):",
        ),
    ),
    "pops-largest": _swap(
        "key, index, event = heapq.heappop(self._heap)",
        "key, index, event = self._heap.pop(self._heap.index(max(self._heap)))",
    ),
    "stream-order-check-inverted": _swap(
        "if previous is not None and key <= previous:",
        "if previous is not None and key >= previous:",
    ),
    "clock-at-exchange-ns": _swap(
        "self._clock.advance_to(event.available_ns)", "self._clock.advance_to(event.exchange_ns)"
    ),
    "clock-not-advanced": _swap("        self._clock.advance_to(event.available_ns)\n", ""),
    "non-event-admitted": _swap("if not isinstance(event, _EVENT_TYPES):", NEVER),
    "stream-order-unchecked": _swap(
        '        raise ReplayStreamOrderError("a replay stream must already be ordered by'
        ' event_order_key")\n',
        "        pass\n",
    ),
    "duplicate-inside-unchecked": _swap("        if key == previous:\n", "        if False:\n"),
    "duplicate-across-unchecked": _swap("if self._heap and self._heap[0][0] == key:", NEVER),
    "clock-backwards-admitted": _swap(
        "if _instant(available_ns) < self._utc_ns:", "if _instant(available_ns) < 0:"
    ),
    "clock-time-unchecked": _swap("if type(value) is not int or value < 0:", NEVER),
    "clock-type-unchecked": _swap("if type(clock) is not ReplayClock:", NEVER),
    "clock-subclass-admitted": _swap(
        "if type(clock) is not ReplayClock:", "if not isinstance(clock, ReplayClock):"
    ),
    "refusal-not-final": _swap("        if self._failure is not None:\n", "        if False:\n"),
    "refusal-then-end": _swap(
        "raise self._failure.with_traceback(self._failure_traceback)", "raise StopIteration"
    ),
    "refusal-traceback-grows": _swap(
        "raise self._failure.with_traceback(self._failure_traceback)", "raise self._failure"
    ),
    # only the merge's own refusals are kept, so a stream's error is forgotten after one raise
    "stream-failure-not-final": _swap(
        "except BaseException as error:", "except ReplayError as error:"
    ),
    "streams-materialised": _swap(
        "self._sources = tuple(iter(stream) for stream in streams)",
        "self._sources = tuple(iter(tuple(stream)) for stream in streams)",
    ),
    "refill-every-stream": _swap(
        "self._refill = (index,)", "self._refill = tuple(range(len(self._sources)))"
    ),
}
KILLS: dict[str, tuple[str, ...]] = {
    "order": ("key-reduced-to-available-ns", "pops-largest", "stream-order-check-inverted"),
    "ties": ("key-reduced-to-available-ns",),
    "clock": ("clock-at-exchange-ns", "clock-not-advanced"),
    "refusals": (
        "non-event-admitted",
        "stream-order-unchecked",
        "duplicate-inside-unchecked",
        "duplicate-across-unchecked",
        "clock-backwards-admitted",
        "clock-time-unchecked",
        "clock-type-unchecked",
        "clock-subclass-admitted",
    ),
    "final": (
        "refusal-not-final",
        "refusal-then-end",
        "refusal-traceback-grows",
        "stream-failure-not-final",
    ),
    "look-ahead": ("streams-materialised", "refill-every-stream"),
    "endless": ("streams-materialised",),
    "connected": (
        "key-reduced-to-available-ns",
        "pops-largest",
        "clock-at-exchange-ns",
        "clock-not-advanced",
        "streams-materialised",
        "refill-every-stream",
    ),
}


@cache
def _mutant_code(name: str) -> CodeType:
    return compile(MUTANTS[name](SOURCE), replay_merge.__file__, "exec")


def mutant(name: str) -> ModuleType:
    """A fresh module from the merge's source with one mutation, compiled in memory."""
    module_name = "replay_merge_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(_mutant_code(name), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[..., None], names: tuple[str, ...], *args: object) -> None:
    """The real module and its unmutated copy keep the control GREEN; each mutant turns it RED."""
    control(replay_merge, *args)
    control(mutant("identity"), *args)
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name), *args)


def _label(error: object) -> Label:
    return (type(error).__name__, str(error))


def _step(iterator: Iterator[ReplayEvent]) -> ReplayEvent | Label:
    """The next event, END, or the label of the error the step actually raised."""
    try:
        return next(iterator)
    except StopIteration:
        return END
    except CAUGHT as error:
        return _label(error)


def _drain(iterator: Iterator[ReplayEvent], clock: Any) -> tuple[tuple[Reading, ...], Label]:
    """Every handed-out event with the clock readings at its handout, then how the merge ended."""
    readings: list[Reading] = []
    for _ in range(MAX_STEPS):
        outcome = _step(iterator)
        if isinstance(outcome, tuple):
            return tuple(readings), outcome
        readings.append((outcome, clock.now_utc_ns(), clock.monotonic_ns()))
    raise AssertionError("the merge did not end within its step bound")


def _constructed(function: Callable[..., object], *args: object) -> Label:
    """ACCEPTED, or the label of the error the call actually raised."""
    try:
        function(*args)
    except CAUGHT as error:
        return _label(error)
    return ACCEPTED


def _attempt(iterator: Iterator[ReplayEvent]) -> ReplayEvent | BaseException | None:
    """One next(): the event, the very error instance it raised, or None at the end."""
    try:
        return next(iterator)
    except StopIteration:
        return None
    except CAUGHT as error:
        return error


def _depth(error: BaseException) -> int:
    depth, entry = 0, error.__traceback__
    while entry is not None:
        depth, entry = depth + 1, entry.tb_next
    return depth


def _subclass_clock(module: ModuleType) -> object:
    """An instance of a subclass of the module's ReplayClock: a stand-in, not the exact type."""
    subclass = type("SteppingClock", (module.ReplayClock,), {})
    instance: object = subclass(0)
    return instance


# --------------------------------------------------------------------------- controls


def control_order(module: ModuleType) -> None:
    streams = _order_fixture()
    expected = ordered_events(event for stream in streams for event in stream)
    for arrangement in (streams, streams[::-1]):
        clock = module.ReplayClock(0)
        readings, outcome = _drain(module.merged_events(arrangement, clock), clock)
        assert (tuple(event for event, _, _ in readings), outcome) == (expected, END)


def control_ties(module: ModuleType, seed: int) -> None:
    """M12-18: one instant, many streams; only the full key decides, never arrival order."""
    tied = [_event(500, seq, variant=seq % 3, key=KEYS[(seq // 3) % 2]) for seq in range(12)]
    expected = ordered_events(tied)
    singles = _shuffled(([event] for event in tied), _rng(seed, "ties"))
    for arrangement in (singles, singles[::-1], _split(tied, seed, ways=4)):
        clock = module.ReplayClock(0)
        readings, outcome = _drain(module.merged_events(arrangement, clock), clock)
        assert (tuple(event for event, _, _ in readings), outcome) == (expected, END)


def control_clock(module: ModuleType) -> None:
    streams = _order_fixture()
    expected = ordered_events(event for stream in streams for event in stream)
    assert any(event.exchange_ns < event.available_ns for event in expected)
    clock = module.ReplayClock(90)
    assert (clock.now_utc_ns(), clock.monotonic_ns()) == (90, 0)
    loop = module.ReplayLoop(streams, clock)
    assert loop.clock is clock
    readings, outcome = _drain(loop, clock)
    assert outcome == END
    assert readings == tuple(
        (event, event.available_ns, event.available_ns - 90) for event in expected
    )
    assert clock.now_utc() == utc_datetime_from_ns(expected[-1].available_ns)


def control_refusals(module: ModuleType) -> None:
    low, middle, high = _event(10, 0), _event(10, 1), _event(11, 0)
    positive: RefusalCase = ("ordered", ((low, middle, high),), 0, (low, middle, high), END)
    for name, streams, start, handed, label in (positive, *_refusal_cases()):
        clock = module.ReplayClock(start)
        readings, outcome = _drain(module.merged_events(streams, clock), clock)
        assert tuple(event for event, _, _ in readings) == handed, name
        assert outcome == label, name
        assert clock.now_utc_ns() == (handed[-1].available_ns if handed else start), name
    for stand_in in (ManualClock(0), object(), _subclass_clock(module)):
        assert _constructed(module.merged_events, ((),), stand_in) == NOT_REPLAY_CLOCK
        assert _constructed(module.ReplayLoop, ((),), stand_in) == NOT_REPLAY_CLOCK
    assert _constructed(module.merged_events, ((),), module.ReplayClock(0)) == ACCEPTED
    assert _constructed(module.ReplayLoop, ((),), module.ReplayClock(0)) == ACCEPTED
    clock = module.ReplayClock(1_000)
    clock.advance_to(1_000)
    clock.advance_to(1_500)
    assert _constructed(clock.advance_to, 1_499) == BACKWARDS
    assert (clock.now_utc_ns(), clock.monotonic_ns()) == (1_500, 500)
    bad_bool = True
    for bad in (-1, bad_bool, 1.0, "1", None):
        assert _constructed(module.ReplayClock, bad) == BAD_TIME, bad
        assert _constructed(clock.advance_to, bad) == BAD_TIME, bad
    assert clock.now_utc_ns() == 1_500


def _stays_final(iterator: Iterator[ReplayEvent], clock: Any, name: str) -> ValueError:
    """The next step fails; it and 3 more next() raise one instance and leave the clock alone."""
    reading = clock.now_utc_ns()
    outcome = _attempt(iterator)
    assert isinstance(outcome, ValueError), name
    first: ValueError = outcome
    depths: list[int] = []
    for _ in range(3):
        again = _attempt(iterator)
        assert again is first, name
        depths.append(_depth(first))
    assert depths == [depths[0]] * 3, (name, depths)
    assert clock.now_utc_ns() == reading, name
    return first


def control_final(module: ModuleType) -> None:
    """After a refusal or an input stream's own error every later next() raises that same
    error instance, never StopIteration or a later event, and the clock does not move."""
    for name, streams, start, handed, label in _refusal_cases():
        for entry in (module.merged_events, module.ReplayLoop):
            clock = module.ReplayClock(start)
            iterator: Iterator[ReplayEvent] = entry(streams, clock)
            for event in handed:
                assert _attempt(iterator) is event, name
            first = _stays_final(iterator, clock, name)
            assert isinstance(first, module.ReplayError), name
            assert _label(first) == label, name
    # Its own branch: the error is the real reader's ValueError, not a ReplayError, and the
    # bars are rebuilt by each fresh reader, so they are compared by value.
    before, stats = _stream_failure_fixture()
    for entry in (module.merged_events, module.ReplayLoop):
        clock = module.ReplayClock(START_NS)
        iterator = entry(_failing_streams(stats), clock)
        for event in before:
            assert _attempt(iterator) == event, "stream failure"
        assert clock.now_utc_ns() == before[-1].available_ns
        first = _stays_final(iterator, clock, "stream failure")
        assert type(first) is ValueError
        assert not isinstance(first, module.ReplayError)
        assert _label(first) == STREAM_FAILED


def control_look_ahead(module: ModuleType) -> None:
    streams = _look_ahead_fixture()
    spies = [_Spy(stream) for stream in streams]
    loop = module.ReplayLoop(spies, module.ReplayClock(0))
    assert [spy.pulled for spy in spies] == [0, 0, 0, 0]
    owner = {event_order_key(event): way for way, stream in enumerate(streams) for event in stream}
    handed = [0, 0, 0, 0]
    outcome: ReplayEvent | Label = ("NOT STARTED", "")
    for count in range(1, MAX_STEPS):
        outcome = _step(loop)
        if isinstance(outcome, tuple):
            break
        handed[owner[event_order_key(outcome)]] += 1
        assert all(spy.pulled <= done + 1 for spy, done in zip(spies, handed, strict=True))
        assert sum(spy.pulled for spy in spies) <= count + len(spies)
    assert outcome == END
    assert handed == [6, 6, 6, 6]
    assert [spy.pulled for spy in spies] == [6, 6, 6, 6]


def control_endless(module: ModuleType) -> None:
    clock = module.ReplayClock(0)
    loop = module.ReplayLoop((_endless_trades(), (_event(101, 0, variant=1),)), clock)
    first_four = [next(loop) for _ in range(4)]
    assert [(event.available_ns, event.kind) for event in first_four] == [
        (100, "AGG_TRADE"),
        (101, "AGG_TRADE"),
        (101, "FUTURES_STAT"),
        (102, "AGG_TRADE"),
    ]
    assert clock.now_utc_ns() == 102


def _replayed(
    module: ModuleType,
    rows: range,
    stats: tuple[FuturesStat, ...],
    fundings: tuple[FundingSettled, ...],
) -> list[Reading]:
    """Lazily built bars merged with the other two streams; each step keeps one look-ahead."""
    spies = [_Spy(stats), _Spy(fundings), _Spy(_lazy_bars(_reader(), rows))]
    clock = module.ReplayClock(START_NS)
    loop = module.ReplayLoop(spies, clock)
    assert [spy.pulled for spy in spies] == [0, 0, 0]
    readings: list[Reading] = []
    handed = [0, 0, 0]
    for _ in range(MAX_STEPS):
        outcome = _step(loop)
        if isinstance(outcome, tuple):
            assert outcome == END, outcome
            return readings
        readings.append((outcome, clock.now_utc_ns(), clock.monotonic_ns()))
        handed[STREAM_OF_KIND[outcome.kind]] += 1
        assert all(spy.pulled <= done + 1 for spy, done in zip(spies, handed, strict=True))
    raise AssertionError("the merge did not end within its step bound")


def control_connected(module: ModuleType) -> None:
    bars, stats, fundings = _connected_fixture()
    expected = ordered_events((*bars, *stats, *fundings))
    full = _replayed(module, range(len(bars)), stats, fundings)
    assert tuple(event for event, _, _ in full) == expected
    assert [(now, elapsed) for _, now, elapsed in full] == [
        (event.available_ns, event.available_ns - START_NS) for event in expected
    ]
    # LA-1: the first outputs and clock readings do not depend on data available after the cut.
    cut = bars[CUT_ROW].available_ns
    early = _replayed(
        module,
        range(CUT_ROW + 1),
        tuple(stat for stat in stats if stat.available_ns <= cut),
        tuple(funding for funding in fundings if funding.available_ns <= cut),
    )
    assert len(early) == sum(1 for event in expected if event.available_ns <= cut)
    assert full[: len(early)] == early
    assert tuple(event for event, _, _ in full[len(early) :]) == tuple(
        event for event in expected if event.available_ns > cut
    )


FORBIDDEN_CALLS = frozenset(
    {
        "open", "hash", "id", "print", "input", "float", "round", "eval", "exec", "__import__",
        "set", "frozenset",
    }
)  # fmt: skip
EXPECTED_IMPORTS = frozenset(
    {
        "heapq",
        "collections.abc",
        "datetime",
        "types",
        "typing",
        "trader_domain.clock",
        "trader_domain.replay_events",
    }
)


def control_purity(source: str) -> None:
    tree = ast.parse(source)
    imported: set[str] = set()
    clock_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            assert node.level == 0
            imported.add(node.module)
            if node.module == "trader_domain.clock":
                clock_names.update(alias.name for alias in node.names)
    assert imported == EXPECTED_IMPORTS
    assert clock_names == {"utc_datetime_from_ns"}
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & FORBIDDEN_CALLS, sorted(calls & FORBIDDEN_CALLS)
    assert not any(isinstance(node, ast.Set | ast.SetComp) for node in ast.walk(tree))


PURITY_MUTANTS = (
    _swap("import heapq\n", "import heapq\nimport random\n"),
    _swap("import heapq\n", "import heapq\nimport time\n"),
    _swap(
        "if self._heap and self._heap[0][0] == key:",
        "if self._heap and hash(self._heap[0][0]) == hash(key):",
    ),
    _swap(
        "self._sources = tuple(iter(stream) for stream in streams)",
        "self._sources = tuple(iter(stream) for stream in streams if id(stream))",
    ),
    _swap(
        "from trader_domain.clock import utc_datetime_from_ns\n",
        "from trader_domain.clock import SystemClock, utc_datetime_from_ns\n",
    ),
    _swap("for index in self._refill:", "for index in set(self._refill):"),
    _swap("self._refill = (index,)", "self._refill = {index}"),
)


# --------------------------------------------------------------------------- tests


@pytest.mark.parametrize("seed", SEEDS)
def test_merge_equals_ordered_events_on_the_concatenation(seed: int) -> None:
    pool = _pool(seed)
    streams = _split(pool, seed, ways=1 + seed % 5)
    merged = _merge(streams)
    assert tuple(merged) == ordered_events(pool)
    assert len(merged) == len(pool)


def test_merge_of_nothing_and_of_empty_streams_is_empty() -> None:
    assert _merge(()) == []
    assert _merge(((), iter(()))) == []
    lone = _event(7, 0)
    assert _merge(((), (lone,), ())) == [lone]


@pytest.mark.parametrize("seed", SEEDS)
def test_prefix_invariance_when_later_events_are_appended(seed: int) -> None:
    """LA-1: the first n outputs and clock readings do not depend on later events."""
    early = _pool(seed)
    late = [
        _event(event.available_ns + 1_000, event.seq + 1_000, variant=index % 3, key=event.key)
        for index, event in enumerate(_pool(seed + 1_000))
    ]
    ways = 2 + seed % 3
    early_streams = _split(early, seed, ways)
    late_streams = _split(late, seed + 7, ways)
    extended = [first + second for first, second in zip(early_streams, late_streams, strict=True)]

    base_clock = ReplayClock(0)
    base = [(event, base_clock.now_utc_ns()) for event in merged_events(early_streams, base_clock)]
    extended_clock = ReplayClock(0)
    grown = [
        (event, extended_clock.now_utc_ns()) for event in merged_events(extended, extended_clock)
    ]
    assert len(base) == len(early)
    assert grown[: len(base)] == base
    assert [event for event, _ in grown[len(base) :]] == list(ordered_events(late))


def test_the_total_order_decides_ties_across_kinds_sequences_and_venues() -> None:
    killed(control_order, KILLS["order"])


@pytest.mark.parametrize("seed", SEEDS)
def test_ties_in_available_ns_do_not_depend_on_stream_order(seed: int) -> None:
    killed(control_ties, KILLS["ties"], seed)


def test_cross_venue_same_symbol_tie_is_ordered_by_segment_not_by_stream() -> None:
    first = _event(20, 0)
    foreign = _event(20, 0, key=FOREIGN_KEY)
    assert event_order_key(first)[:5] == event_order_key(foreign)[:5]
    expected = list(ordered_events((first, foreign)))
    assert _merge(((first,), (foreign,))) == expected
    assert _merge(((foreign,), (first,))) == expected


def test_refusal_fixtures_qualify_against_ordered_events() -> None:
    """Each refused input really breaks the order or the uniqueness that ordered_events needs."""
    low = _event(10, 0)
    twin = low.model_copy(update={"source_ref": "another source"})
    assert twin != low
    assert event_order_key(twin) == event_order_key(low)
    with pytest.raises(ValueError, match="duplicate"):
        ordered_events((low, twin))
    stat, trade = _event(110, 0, variant=1), _event(110, 0)
    assert event_order_key(trade) < event_order_key(stat)
    for name, streams, start, handed, label in _refusal_cases():
        assert all(start <= event.available_ns for event in handed), name
        assert list(handed) == sorted(handed, key=event_order_key), name
        elements = [element for stream in streams for element in stream]
        if label == NOT_EVENT:
            assert not all(isinstance(element, AggTradePrint) for element in elements), name
        elif label == ORDER:
            assert not all(_strictly_ordered(stream) for stream in streams), name
        elif label == BACKWARDS:
            assert min(event.available_ns for event in elements) < start, name
        else:
            assert label in {DUPLICATE, DUPLICATE_INSIDE}, name
            with pytest.raises(ValueError, match="duplicate"):
                ordered_events(elements)


def test_stream_failure_fixture_fails_in_the_real_reader_after_its_last_bar() -> None:
    """The failing bar stream yields every bar, then raises the reader's own ValueError once;
    after that the finished generator answers StopIteration, which is why the merge itself
    must keep the error. One statistic is still waiting after the last bar."""
    bars, _, _ = _connected_fixture()
    before, stats = _stream_failure_fixture()
    assert before[-1] == bars[-1]
    assert _strictly_ordered(stats)
    assert all(stat.available_ns < bars[-1].available_ns for stat in stats[:-1])
    assert stats[-1].available_ns == bars[-1].available_ns + HALF_MINUTE_NS
    pair = _failing_streams(stats)
    assert pair[0] is stats
    stream = iter(pair[1])
    assert [next(stream) for _ in bars] == list(bars)
    with pytest.raises(ValueError, match=r"^row index lies inside the chunk$") as caught:
        next(stream)
    assert not isinstance(caught.value, ReplayError)
    assert _label(caught.value) == STREAM_FAILED
    assert next(stream, None) is None


def test_every_refusal_is_typed_and_comes_before_the_refused_event_is_handed_out() -> None:
    killed(control_refusals, KILLS["refusals"])


def test_a_refusal_is_final_and_every_later_next_raises_the_same_error() -> None:
    killed(control_final, KILLS["final"])


def test_every_refusal_is_one_typed_replay_error() -> None:
    assert issubclass(ReplayStreamOrderError, ReplayError)
    assert issubclass(ReplayDuplicateError, ReplayError)
    assert issubclass(ReplayClockError, ReplayError)
    assert issubclass(ReplayError, ValueError)


@pytest.mark.parametrize("seed", SEEDS[:10])
def test_clock_equals_available_ns_at_every_handout_and_never_goes_back(seed: int) -> None:
    pool = _pool(seed)
    clock = ReplayClock(90)
    assert clock.now_utc_ns() == 90
    assert clock.monotonic_ns() == 0
    readings: list[int] = []
    for event in ReplayLoop(_split(pool, seed, ways=3), clock):
        assert clock.now_utc_ns() == event.available_ns
        assert clock.now_utc_ns() != event.exchange_ns or event.kind == "UNIVERSE_CHANGE"
        assert clock.monotonic_ns() == event.available_ns - 90
        readings.append(clock.now_utc_ns())
    assert len(readings) == len(pool)
    assert readings == sorted(readings)
    assert readings[-1] == max(event.available_ns for event in pool)
    assert any(event.exchange_ns < event.available_ns for event in pool)


def test_clock_follows_available_ns_and_not_exchange_ns() -> None:
    killed(control_clock, KILLS["clock"])


def test_replay_clock_has_the_l0_clock_shape_and_reads_no_host_time() -> None:
    clock: Clock = ReplayClock(1_700_000_000_000_000_000)
    assert clock.now_utc() == datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)
    assert clock.now_utc_ns() == 1_700_000_000_000_000_000
    assert clock.now_utc_ns() == 1_700_000_000_000_000_000
    assert clock.monotonic_ns() == 0
    # ManualClock (clock.py:125) can step its wall clock backwards; ReplayClock has no such step.
    assert hasattr(ManualClock(0), "step_utc_ns")
    assert not hasattr(clock, "step_utc_ns")
    assert not hasattr(clock, "advance_ns")
    with pytest.raises(ReplayClockError, match="ReplayClock only"):
        ReplayLoop((), object())  # type: ignore[arg-type]
    with pytest.raises(ReplayClockError, match="ReplayClock only"):
        merged_events((), ManualClock(0))  # type: ignore[arg-type]


@pytest.mark.parametrize("seed", SEEDS[:10])
def test_the_loop_pulls_at_most_one_look_ahead_element_per_stream(seed: int) -> None:
    pool = _pool(seed, count=40)
    streams = _split(pool, seed, ways=4)
    spies = [_Spy(stream) for stream in streams]
    loop = ReplayLoop(spies, ReplayClock(0))
    assert [spy.pulled for spy in spies] == [0, 0, 0, 0]

    owner = {
        event_order_key(event): index for index, stream in enumerate(streams) for event in stream
    }
    handed = [0, 0, 0, 0]
    count = 0
    for event in loop:
        count += 1
        handed[owner[event_order_key(event)]] += 1
        for index, spy in enumerate(spies):
            assert spy.pulled <= handed[index] + 1
        assert sum(spy.pulled for spy in spies) <= count + len(spies)
    assert count == len(pool)
    assert sum(spy.pulled for spy in spies) == len(pool)


def test_look_ahead_is_one_element_per_stream_and_nothing_is_read_at_construction() -> None:
    killed(control_look_ahead, KILLS["look-ahead"])


def test_a_never_ending_stream_is_merged_without_being_materialised() -> None:
    killed(control_endless, KILLS["endless"])


def test_connected_fixture_has_two_day_blocks_a_gap_and_cross_stream_ties() -> None:
    reader = _reader()
    assert [(b.day_start_ms, b.first_row, b.row_count) for b in reader.day_blocks] == [
        (0, 0, 9),
        (DAY_MS, 9, 10),
    ]
    assert [(gap.start_ms, gap.end_ms) for gap in reader.gaps] == [
        (1438 * MINUTE_MS, 1439 * MINUTE_MS)
    ]
    bars, stats, fundings = _connected_fixture()
    assert len(bars) == len(BAR_MINUTES) == 19
    assert bars[0].available_ns == (1430 + 1) * MINUTE_MS * NS_PER_MS + SEE_NS
    assert all(bar.exchange_ns < bar.available_ns for bar in bars)
    assert min(event.available_ns for event in (*bars, *stats, *fundings)) >= START_NS
    order = ordered_events((*bars, *stats, *fundings))
    for row in TIED_ROWS:
        position = order.index(bars[row])
        assert order[position + 1].kind == "FUTURES_STAT", row
        assert order[position + 1].available_ns == bars[row].available_ns, row
    position = order.index(bars[FUNDING_TIED_ROW])
    assert order[position + 1].kind == "FUNDING_SETTLED"
    assert order[position + 1].available_ns == bars[FUNDING_TIED_ROW].available_ns
    cut = bars[CUT_ROW].available_ns
    assert sum(1 for stat in stats if stat.available_ns <= cut) == 3
    assert sum(1 for funding in fundings if funding.available_ns <= cut) == 1


def test_chunk_stream_bars_merge_into_ordered_events_and_stay_prefix_invariant() -> None:
    killed(control_connected, KILLS["connected"])


def test_merge_module_stays_pure_l0() -> None:
    control_purity(SOURCE)
    for transform in PURITY_MUTANTS:
        with pytest.raises(AssertionError):
            control_purity(transform(SOURCE))


def test_every_registered_mutant_changes_and_compiles_the_source() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name
        assert _mutant_code(name).co_filename == replay_merge.__file__, name


def test_every_mutant_is_registered_against_a_control() -> None:
    registered = [name for names in KILLS.values() for name in names]
    assert set(registered) == set(MUTANTS) - {"identity"}
