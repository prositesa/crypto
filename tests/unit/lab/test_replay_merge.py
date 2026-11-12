"""BT11 (part): ReplayClock and the streaming k-way merge, checked against ordered_events."""

from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.lab import FAMILY, KEY
from trader_domain.contract_family import ContractVenue
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.replay_events import (
    AggTradePrint,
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


@pytest.mark.parametrize("seed", SEEDS)
def test_ties_in_available_ns_do_not_depend_on_stream_order(seed: int) -> None:
    """M12-18: one instant, many streams; only the full key decides, never arrival order."""
    tied = [_event(500, seq, variant=seq % 3, key=KEYS[(seq // 3) % 2]) for seq in range(12)]
    singles = [[event] for event in tied]
    expected = ordered_events(tied)
    rng = _rng(seed, "ties")
    forward = _merge(_shuffled(singles, rng))
    backward = _merge(_shuffled(singles, rng)[::-1])
    assert tuple(forward) == expected
    assert tuple(backward) == expected
    assert tuple(_merge(_split(tied, seed, ways=4))) == expected


def test_cross_venue_same_symbol_tie_is_ordered_by_segment_not_by_stream() -> None:
    first = _event(20, 0)
    foreign = _event(20, 0, key=FOREIGN_KEY)
    assert event_order_key(first)[:5] == event_order_key(foreign)[:5]
    expected = list(ordered_events((first, foreign)))
    assert _merge(((first,), (foreign,))) == expected
    assert _merge(((foreign,), (first,))) == expected


def test_a_stream_that_goes_backwards_in_its_own_key_is_refused() -> None:
    low, middle, high = _event(10, 0), _event(10, 1), _event(11, 0)
    assert _merge(((low, middle, high),)) == [low, middle, high]
    for unsorted in ((middle, low, high), (low, high, middle), (high, low)):
        with pytest.raises(ReplayStreamOrderError, match="already be ordered"):
            _merge((unsorted, (_event(10, 5),)))
    # the same available_ns but a lower kind rank after a higher one is also backwards
    with pytest.raises(ReplayStreamOrderError, match="already be ordered"):
        _merge(((_event(110, 0, variant=1), _event(110, 0, variant=0)),))


def test_the_refusal_comes_before_the_out_of_order_event_is_handed_out() -> None:
    low, high = _event(10, 0), _event(11, 0)
    loop = merged_events(((high, low),), ReplayClock(0))
    assert next(loop) is high
    with pytest.raises(ReplayStreamOrderError):
        next(loop)


def test_a_stream_element_that_is_not_a_replay_event_is_refused() -> None:
    with pytest.raises(ReplayStreamOrderError, match="ReplayEvent values only"):
        _merge((("not an event",),))  # type: ignore[arg-type]


def test_duplicate_ordering_identity_is_refused_across_and_inside_streams() -> None:
    first, other = _event(10, 0), _event(10, 1)
    twin = first.model_copy(update={"source_ref": "another source"})
    assert twin != first
    assert event_order_key(twin) == event_order_key(first)
    assert _merge(((first,), (other,))) == [first, other]

    across = merged_events(((first, other), (twin,)), ReplayClock(0))
    with pytest.raises(ReplayDuplicateError, match="duplicate replay ordering identity"):
        next(across)
    with pytest.raises(ReplayDuplicateError, match="duplicate replay ordering identity"):
        _merge(((_event(9, 0), first), (_event(9, 1),), (twin,)))
    with pytest.raises(ReplayDuplicateError, match="inside one stream"):
        _merge(((first, twin),))
    with pytest.raises(ValueError, match="duplicate"):
        ordered_events((first, twin))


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


def test_clock_refuses_to_move_backwards_and_bad_times() -> None:
    clock = ReplayClock(1_000)
    clock.advance_to(1_000)
    clock.advance_to(1_500)
    assert clock.now_utc_ns() == 1_500
    with pytest.raises(ReplayClockError, match="never moves backwards"):
        clock.advance_to(1_499)
    assert clock.now_utc_ns() == 1_500
    assert clock.monotonic_ns() == 500
    bad_bool = True
    for bad in (-1, bad_bool, 1.0, "1", None):
        with pytest.raises(ReplayClockError, match="nonnegative integer"):
            clock.advance_to(bad)  # type: ignore[arg-type]
        with pytest.raises(ReplayClockError, match="nonnegative integer"):
            ReplayClock(bad)  # type: ignore[arg-type]
    assert clock.now_utc_ns() == 1_500


def test_an_event_before_the_clock_is_refused_and_not_handed_out() -> None:
    clock = ReplayClock(11)
    loop = ReplayLoop(((_event(10, 0), _event(12, 0)),), clock)
    assert loop.clock is clock
    with pytest.raises(ReplayClockError, match="never moves backwards"):
        next(loop)
    assert clock.now_utc_ns() == 11


def test_replay_clock_has_the_l0_clock_shape_and_reads_no_host_time() -> None:
    clock: Clock = ReplayClock(1_700_000_000_000_000_000)
    assert clock.now_utc() == datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)
    assert clock.now_utc_ns() == 1_700_000_000_000_000_000
    assert clock.now_utc_ns() == 1_700_000_000_000_000_000
    assert clock.monotonic_ns() == 0
    assert not hasattr(clock, "step_utc_ns")
    with pytest.raises(ReplayClockError, match="ReplayClock only"):
        ReplayLoop((), object())  # type: ignore[arg-type]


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


def test_a_never_ending_stream_is_merged_without_being_materialised() -> None:
    def endless() -> Iterator[ReplayEvent]:
        seq = 0
        while True:
            yield _event(100 + seq, seq)
            seq += 1

    loop = ReplayLoop((endless(), (_event(101, 0, variant=1),)), ReplayClock(0))
    first_four = [next(loop) for _ in range(4)]
    assert [(event.available_ns, event.kind) for event in first_four] == [
        (100, "AGG_TRADE"),
        (101, "AGG_TRADE"),
        (101, "FUTURES_STAT"),
        (102, "AGG_TRADE"),
    ]
    assert loop.clock.now_utc_ns() == 102
