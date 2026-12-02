"""The packed series of closed bars (Phase 3, task T14): exact round trip, order, holes, bounds.

``PackedSeries`` keeps closed bars as an array of open times and one text row of nine numbers per
bar, because 1.2 million ``Candle`` objects (the universe in three frames) would take 1.5 GB. These
tests pin what that costs in exactness (nothing: the exponent of every Decimal survives), what it
buys (a bar costs about 150 bytes, not 1,200), and the rules of the structure: strictly ascending
open times, a capacity that drops the OLDEST bars, and holes that are derived from the open times.
"""

import random
import tracemalloc
from decimal import Decimal
from itertools import pairwise

import pytest

from tests.unit.marketdata.candlekit import MINUTE, SYMBOL, minute_candle
from trader.marketdata.candle_series import (
    GapState,
    PackedSeries,
    pack_row,
    sync_gap_states,
    unpack_candle,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

BASE = 1_791_619_200_000  # 08:00:00 UTC, a minute boundary
BYTES_PER_CANDLE_OBJECT = 1_196  # measured on this PC for the same bar (see the module docstring)


def minutes(
    first_index: int, count: int, source: CandleSource = CandleSource.STREAM
) -> list[Candle]:
    return [minute_candle(BASE + (first_index + n) * MINUTE, source=source) for n in range(count)]


def series(capacity: int = 100) -> PackedSeries:
    return PackedSeries(SYMBOL, Timeframe.M1, capacity)


def wide_candle(price: Decimal, volume: Decimal) -> Candle:
    return Candle(
        symbol=SYMBOL,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=BASE,
        close_time_ms=BASE + MINUTE - 1,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=volume,
        quote_volume=volume * 2,
        trades=3,
        taker_buy_volume=volume,
        taker_buy_quote_volume=volume,
        closed=True,
    )


# --- the row ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("price", "volume"),
    [
        (Decimal("82784.30"), Decimal("1234.567")),  # trailing zero kept
        (Decimal("0E-8"), Decimal("0.000")),  # a zero with an exponent (a flat quiet minute)
        (Decimal("0.00000001"), Decimal("1E+3")),  # a tiny price, a volume in exponent form
        (Decimal("1E+3"), Decimal(5)),
        (Decimal("123456789012345678.123456789012"), Decimal("99999999999999.99999999")),
        (Decimal(0), Decimal(0)),
    ],
)
def test_a_row_gives_back_every_number_with_its_exponent(price: Decimal, volume: Decimal) -> None:
    candle = wide_candle(price, volume)
    back = unpack_candle(SYMBOL, Timeframe.M1, BASE, CandleSource.REST, pack_row(candle))
    assert back == candle
    for name in ("open", "high", "low", "close", "volume", "quote_volume"):
        assert getattr(back, name).as_tuple() == getattr(candle, name).as_tuple(), name


def test_a_row_is_the_text_of_nine_numbers() -> None:
    row = pack_row(minute_candle(BASE))
    assert len(row.split(" ")) == 9
    assert isinstance(row, str)


def test_a_row_that_is_not_nine_numbers_is_refused() -> None:
    with pytest.raises(ValueError, match="nine"):
        unpack_candle(SYMBOL, Timeframe.M1, BASE, CandleSource.REST, "1 2 3")


@pytest.mark.parametrize("source", list(CandleSource))
def test_the_source_of_a_bar_survives_the_packing(source: CandleSource) -> None:
    held = series()
    held.append(minute_candle(BASE, source=source))
    assert held.source_at(0) is source
    assert held.candle_at(0).source is source
    assert held.candle_at(0) == minute_candle(BASE, source=source)


def test_a_packed_bar_costs_a_small_fraction_of_a_candle_object() -> None:
    bars = [minute_candle(BASE + n * MINUTE) for n in range(3_000)]
    held = series(capacity=3_000)
    tracemalloc.start()
    try:
        held.prepend_block(bars)
        current, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert current / len(bars) < BYTES_PER_CANDLE_OBJECT / 4
    assert held.candle_at(1_234) == bars[1_234]


# --- changing the series -----------------------------------------------------------------------


def test_bars_are_appended_in_order_and_found_by_open_time() -> None:
    held = series()
    for candle in minutes(0, 5):
        held.append(candle)
    assert len(held) == 5
    assert (held.first_open, held.last_open) == (BASE, BASE + 4 * MINUTE)
    assert held.find(BASE + 2 * MINUTE) == 2
    assert held.find(BASE + 2 * MINUTE + 1) is None
    assert held.find(BASE - MINUTE) is None
    assert held.open_at(3) == BASE + 3 * MINUTE


def test_a_bar_that_is_not_newer_than_the_newest_cannot_be_appended() -> None:
    held = series()
    held.append(minute_candle(BASE + MINUTE))
    with pytest.raises(ValueError, match="newer"):
        held.append(minute_candle(BASE + MINUTE))
    with pytest.raises(ValueError, match="newer"):
        held.append(minute_candle(BASE))
    assert len(held) == 1


def test_a_bar_is_inserted_between_its_neighbours_only() -> None:
    held = series()
    held.append(minute_candle(BASE))
    held.append(minute_candle(BASE + 3 * MINUTE))
    held.insert_at(held.insertion_index(BASE + MINUTE), minute_candle(BASE + MINUTE))
    assert [held.open_at(i) for i in range(3)] == [BASE, BASE + MINUTE, BASE + 3 * MINUTE]
    with pytest.raises(ValueError, match="not newer"):
        held.insert_at(1, minute_candle(BASE - MINUTE))  # older than the bar before it
    with pytest.raises(ValueError, match="not older"):
        held.insert_at(1, minute_candle(BASE + 5 * MINUTE))  # newer than the bar after it
    assert len(held) == 3


def test_a_bar_is_replaced_at_its_own_open_time_only() -> None:
    held = series()
    held.append(minute_candle(BASE, source=CandleSource.STREAM))
    held.replace_at(0, minute_candle(BASE, source=CandleSource.REST))
    assert held.source_at(0) is CandleSource.REST
    with pytest.raises(ValueError, match="open time"):
        held.replace_at(0, minute_candle(BASE + MINUTE))


def test_a_block_older_than_the_series_goes_in_front_in_one_step() -> None:
    held = series()
    for candle in minutes(10, 3):
        held.append(candle)
    held.prepend_block(minutes(0, 10))
    assert len(held) == 13
    assert [held.open_at(i) for i in range(13)] == [BASE + n * MINUTE for n in range(13)]
    assert held.gaps() == ()


def test_a_block_that_overlaps_or_is_not_ascending_is_refused() -> None:
    held = series()
    for candle in minutes(5, 3):
        held.append(candle)
    with pytest.raises(ValueError, match="older"):
        held.prepend_block(minutes(0, 6))
    with pytest.raises(ValueError, match="ascending"):
        held.prepend_block([minute_candle(BASE + MINUTE), minute_candle(BASE)])
    assert len(held) == 3


def test_the_oldest_bars_are_dropped_beyond_the_capacity() -> None:
    held = series(capacity=5)
    for candle in minutes(0, 8):
        held.append(candle)
    assert held.is_full
    assert held.trim() == 3
    assert [held.open_at(i) for i in range(5)] == [BASE + n * MINUTE for n in range(3, 8)]
    assert held.trim() == 0


def test_a_series_needs_a_capacity() -> None:
    with pytest.raises(ValueError, match="capacity"):
        PackedSeries(SYMBOL, Timeframe.M1, 0)


def test_newest_gives_the_last_bars_oldest_first() -> None:
    held = series()
    for candle in minutes(0, 10):
        held.append(candle)
    assert [c.open_time_ms for c in held.newest(3)] == [BASE + n * MINUTE for n in (7, 8, 9)]
    assert len(held.newest(None)) == 10
    assert len(held.newest(100)) == 10
    assert held.newest(0) == ()


def test_run_start_needs_every_bar_of_the_run() -> None:
    held = series()
    for candle in minutes(0, 10):
        if candle.open_time_ms != BASE + 4 * MINUTE:
            held.append(candle)
    assert held.run_start(BASE, 4) == 0
    assert held.run_start(BASE, 5) is None  # the fifth minute is missing
    assert held.run_start(BASE + 5 * MINUTE, 5) == 4
    assert held.run_start(BASE + 6 * MINUTE, 5) is None  # runs past the newest bar
    assert held.run_start(BASE + 4 * MINUTE, 2) is None  # does not start on a held bar


# --- holes --------------------------------------------------------------------------------------


def expected_gaps(opens: set[int]) -> list[tuple[int, int]]:
    ordered = sorted(opens)
    found = []
    for earlier, later in pairwise(ordered):
        if later - earlier > MINUTE:
            found.append((earlier + MINUTE, later - MINUTE))
    return found


def test_a_hole_is_the_run_of_missing_open_times_between_two_held_bars() -> None:
    held = series()
    for index in (0, 1, 4, 5, 9):
        held.append(minute_candle(BASE + index * MINUTE))
    assert held.gaps() == (
        (BASE + 2 * MINUTE, BASE + 3 * MINUTE),
        (BASE + 6 * MINUTE, BASE + 8 * MINUTE),
    )


@pytest.mark.parametrize("seed", range(40))
def test_the_holes_equal_a_plain_recount_after_any_mix_of_changes(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - a deterministic model world, not a secret
    present = {n for n in range(60) if rng.random() < 0.7}
    order = list(present)
    rng.shuffle(order)
    held = series(capacity=1_000)
    for n in order:
        candle = minute_candle(BASE + n * MINUTE)
        if held.last_open is None or candle.open_time_ms > held.last_open:
            held.append(candle)
        else:
            held.insert_at(held.insertion_index(candle.open_time_ms), candle)
        if rng.random() < 0.2:
            assert list(held.gaps()) == expected_gaps(_opens(held))
    assert list(held.gaps()) == expected_gaps({BASE + n * MINUTE for n in present})


def _opens(held: PackedSeries) -> set[int]:
    return {held.open_at(i) for i in range(len(held))}


def test_a_trim_drops_the_holes_that_lose_their_older_bar() -> None:
    held = series(capacity=6)
    for index in (0, 1, 4, 5, 8, 9, 10):
        held.append(minute_candle(BASE + index * MINUTE))
    assert len(held.gaps()) == 2
    assert held.trim() == 1  # the bar at index 0 goes; the hole after index 1 is still bounded
    assert list(held.gaps()) == expected_gaps(_opens(held))
    held.append(minute_candle(BASE + 11 * MINUTE))
    held.append(minute_candle(BASE + 12 * MINUTE))
    held.trim()
    assert list(held.gaps()) == expected_gaps(_opens(held))
    held.trim()
    assert list(held.gaps()) == expected_gaps(_opens(held))


# --- the memory of a hole -----------------------------------------------------------------------


def state(first: int, last: int, since: int = 100, *, absent: bool = False) -> GapState:
    return GapState(BASE + first * MINUTE, BASE + last * MINUTE, since, absent=absent)


def hole(first: int, last: int) -> tuple[int, int]:
    return (BASE + first * MINUTE, BASE + last * MINUTE)


def test_a_hole_that_did_not_change_keeps_its_state() -> None:
    old = [state(2, 3, since=10, absent=True)]
    states, created = sync_gap_states(old, [hole(2, 3)], now_mono_ns=500)
    assert states == old
    assert states[0] is old[0]
    assert created == 0


def test_a_new_hole_starts_now_and_is_counted() -> None:
    states, created = sync_gap_states([], [hole(2, 3), hole(7, 7)], now_mono_ns=500)
    assert [(s.first_ms, s.last_ms, s.since_mono_ns) for s in states] == [
        (hole(2, 3)[0], hole(2, 3)[1], 500),
        (hole(7, 7)[0], hole(7, 7)[1], 500),
    ]
    assert created == 2


def test_a_hole_that_shrinks_keeps_the_earliest_time_it_was_seen() -> None:
    old = [state(2, 9, since=10, absent=True)]
    states, created = sync_gap_states(old, [hole(2, 5)], now_mono_ns=500)
    assert states[0].since_mono_ns == 10  # no fresh deadline for a partly filled hole
    assert states[0].absent is False  # the situation is different now
    assert created == 0


def test_a_hole_that_splits_gives_both_parts_the_old_time() -> None:
    old = [state(2, 9, since=10)]
    states, created = sync_gap_states(old, [hole(2, 3), hole(7, 9)], now_mono_ns=500)
    assert [s.since_mono_ns for s in states] == [10, 10]
    assert created == 0


def test_holes_that_merge_take_the_earliest_time() -> None:
    old = [state(2, 3, since=30), state(5, 6, since=10)]
    states, _ = sync_gap_states(old, [hole(2, 6)], now_mono_ns=500)
    assert len(states) == 1
    assert states[0].since_mono_ns == 10


def test_a_hole_that_is_filled_leaves_no_state() -> None:
    states, created = sync_gap_states([state(2, 3)], [], now_mono_ns=500)
    assert states == []
    assert created == 0


def test_the_missing_count_of_a_hole() -> None:
    assert state(2, 2).missing(MINUTE) == 1
    assert state(2, 9).missing(MINUTE) == 8
