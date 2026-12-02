"""The candle store on the stream path (Phase 3, task T14): closed bars, forming bar, aggregation.

What the stream hands the store, and what the store may say about it: a closed 1m bar is appended
when it fits, a forming bar waits in its own slot and is never a bar, a coarser bar exists only when
every one of its minutes does, and every refusal is counted. The market is the synthetic minute
market of ``candlekit`` (a flat zero-volume minute every eleventh, like the exchange sends for a
quiet symbol); the aggregates are checked against ``oracle``, which adds the minutes by plain loops.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.unit.marketdata.candlekit import (
    DAY,
    DAY_START_MS,
    HOUR,
    MINUTE,
    OTHER,
    SYMBOL,
    TICK,
    Rig,
    candle_of,
    coarse_bar,
    make_rig,
    minute_bar,
    minute_candle,
    oracle,
    stream_event,
)
from trader.marketdata.candle_store import (
    M1_CAPACITY,
    MAX_SERIES_BARS,
    MAX_TRACKED_SYMBOLS,
    CandleStore,
    frame_pages,
    series_capacity,
)
from trader.marketdata.state import Receipt
from trader_domain.candles import Candle, CandleSource, Timeframe
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar
from trader_domain.market_source import MarketSourcePublishStatus, OwnedContractPrice

if TYPE_CHECKING:
    from trader_domain.venues import InstrumentKey

Q = DAY_START_MS + 8 * HOUR  # 08:00:00 UTC, a multiple of 1m, 3m, 5m, 15m, 30m, 1h and 4h


def live(first_open: int = Q, minutes: int = 15) -> Rig:
    """A rig whose clock starts at ``first_open`` with ``minutes`` live minutes already fed."""
    rig = make_rig(start_ms=first_open)
    rig.run_minutes(first_open, minutes)
    return rig


def check_against_oracle(candle: Candle, first_open: int, minutes: int) -> None:
    expected = oracle(first_open, minutes)
    assert candle.open_time_ms == first_open
    assert candle.source is CandleSource.AGGREGATED
    assert candle.closed
    assert (candle.open, candle.high, candle.low, candle.close) == (
        expected.open,
        expected.high,
        expected.low,
        expected.close,
    )
    assert (candle.volume, candle.quote_volume, candle.trades) == (
        expected.volume,
        expected.quote_volume,
        expected.trades,
    )


# --- closed bars ---------------------------------------------------------------------------------


def test_contiguous_closed_minutes_are_kept_and_read_back_whole() -> None:
    rig = live(minutes=5)
    bars = rig.store.closed(SYMBOL, Timeframe.M1)
    assert [b.open_time_ms for b in bars] == [Q + n * MINUTE for n in range(5)]
    assert bars[0] == minute_candle(Q, source=CandleSource.STREAM)
    assert all(b.closed and b.source is CandleSource.STREAM for b in bars)
    assert rig.store.latest(SYMBOL, Timeframe.M1) == bars[-1]
    assert rig.store.count(SYMBOL, Timeframe.M1) == 5
    counters = rig.store.counters
    assert (counters.klines_seen, counters.closed_seen, counters.added) >= (5, 5, 5)
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps, coverage.incomplete) == (5, (), False)


def test_closed_reads_the_newest_bars_oldest_first() -> None:
    rig = live(minutes=10)
    assert [b.open_time_ms for b in rig.store.closed(SYMBOL, Timeframe.M1, 3)] == [
        Q + 7 * MINUTE,
        Q + 8 * MINUTE,
        Q + 9 * MINUTE,
    ]
    assert rig.store.closed(SYMBOL, Timeframe.M15) == ()
    assert rig.store.latest(SYMBOL, Timeframe.M15) is None


def test_a_flat_zero_volume_minute_is_a_bar_like_any_other() -> None:
    flat_index = next(n for n in range(30) if minute_bar(Q + n * MINUTE).trades == 0)
    rig = live(minutes=flat_index + 2)
    flat = rig.store.closed(SYMBOL, Timeframe.M1)[flat_index]
    assert flat.volume == 0
    assert flat.open == flat.high == flat.low == flat.close
    assert rig.store.coverage(SYMBOL, Timeframe.M1).gaps == ()  # type: ignore[union-attr]


# --- the forming bar -----------------------------------------------------------------------------


def test_a_forming_bar_waits_in_its_own_slot_and_is_never_a_closed_bar() -> None:
    rig = make_rig(start_ms=Q)
    rig.feed_forming(Q)
    forming = rig.store.forming(SYMBOL, Timeframe.M1)
    assert forming is not None
    assert not forming.closed
    assert forming.open_time_ms == Q
    assert rig.store.count(SYMBOL, Timeframe.M1) == 0
    assert rig.store.closed(SYMBOL, Timeframe.M1) == ()
    assert rig.store.latest(SYMBOL, Timeframe.M1) is None
    assert rig.store.counters.forming_seen == 1
    facts = {f.timeframe: f for f in rig.store.series_facts(SYMBOL) or ()}
    assert facts[Timeframe.M1].latest_closed_open_ms is None


def test_the_forming_bar_is_replaced_by_a_newer_one_and_cleared_by_its_close() -> None:
    rig = make_rig(start_ms=Q)
    rig.feed_forming(Q)
    rig.feed_forming(Q)
    rig.feed_forming(Q + MINUTE)
    forming = rig.store.forming(SYMBOL, Timeframe.M1)
    assert forming is not None
    assert forming.open_time_ms == Q + MINUTE
    rig.live_minute(Q)  # the close of the first minute does not clear the second minute's slot
    still = rig.store.forming(SYMBOL, Timeframe.M1)
    assert still is not None
    assert still.open_time_ms == Q + MINUTE
    assert rig.store.count(SYMBOL, Timeframe.M1) == 1
    rig.live_minute(Q + MINUTE)
    assert rig.store.forming(SYMBOL, Timeframe.M1) is None
    assert rig.store.count(SYMBOL, Timeframe.M1) == 2


def test_a_forming_message_for_a_minute_that_is_closed_already_is_ignored() -> None:
    rig = live(minutes=3)
    rig.feed_forming(Q + MINUTE)
    assert rig.store.forming(SYMBOL, Timeframe.M1) is None
    assert rig.store.count(SYMBOL, Timeframe.M1) == 3


# --- aggregation ---------------------------------------------------------------------------------


def test_fifteen_minutes_make_the_coarser_bars_of_their_buckets() -> None:
    rig = live(minutes=15)
    threes = rig.store.closed(SYMBOL, Timeframe.M3)
    fives = rig.store.closed(SYMBOL, Timeframe.M5)
    quarters = rig.store.closed(SYMBOL, Timeframe.M15)
    assert (len(threes), len(fives), len(quarters)) == (5, 3, 1)
    for index, bar in enumerate(threes):
        check_against_oracle(bar, Q + index * 3 * MINUTE, 3)
    for index, bar in enumerate(fives):
        check_against_oracle(bar, Q + index * 5 * MINUTE, 5)
    check_against_oracle(quarters[0], Q, 15)
    assert rig.store.closed(SYMBOL, Timeframe.M30) == ()


def test_thirty_minutes_make_the_half_hour_bar_too() -> None:
    rig = live(minutes=30)
    assert len(rig.store.closed(SYMBOL, Timeframe.M15)) == 2
    halves = rig.store.closed(SYMBOL, Timeframe.M30)
    assert len(halves) == 1
    check_against_oracle(halves[0], Q, 30)


def test_a_partial_bucket_is_never_exposed_as_a_closed_bar() -> None:
    rig = live(minutes=14)  # the fifteenth minute has not closed
    assert rig.store.closed(SYMBOL, Timeframe.M15) == ()
    assert rig.store.latest(SYMBOL, Timeframe.M15) is None
    assert rig.store.forming(SYMBOL, Timeframe.M15) is None  # no forming bar is derived either
    assert (
        len(rig.store.closed(SYMBOL, Timeframe.M3)) == 4
    )  # minutes 12 and 13 are a partial bucket
    assert len(rig.store.closed(SYMBOL, Timeframe.M5)) == 2
    rig.live_minute(Q + 14 * MINUTE)
    assert len(rig.store.closed(SYMBOL, Timeframe.M15)) == 1
    assert len(rig.store.closed(SYMBOL, Timeframe.M3)) == 5


def test_a_bucket_with_a_hole_in_its_last_minute_is_not_built_from_the_next_bucket() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(
        Q, 16, skip=[Q + 14 * MINUTE]
    )  # the next quarter has begun; minute 14 is missing
    assert len(rig.store.closed(SYMBOL, Timeframe.M15)) == 0
    assert [b.open_time_ms for b in rig.store.closed(SYMBOL, Timeframe.M5)] == [
        Q,
        Q + 5 * MINUTE,
    ]  # minutes 10 to 14 are not whole, minute 15 starts the next bucket
    assert rig.store.count(SYMBOL, Timeframe.M1) == 15
    rig.feed(Q + 14 * MINUTE)  # the late closing message makes the bucket whole
    quarters = rig.store.closed(SYMBOL, Timeframe.M15)
    assert [b.open_time_ms for b in quarters] == [Q]
    check_against_oracle(quarters[0], Q, 15)


def test_a_late_minute_does_not_make_a_bucket_whole_when_another_minute_is_still_missing() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 16, skip=[Q + 12 * MINUTE, Q + 13 * MINUTE])  # the next quarter has begun
    rig.feed(
        Q + 13 * MINUTE
    )  # a late closing message: the series now holds 15 bars, 14 in the bucket
    assert rig.store.count(SYMBOL, Timeframe.M1) == 15
    assert rig.store.closed(SYMBOL, Timeframe.M15) == ()
    assert rig.store.latest(SYMBOL, Timeframe.M15) is None
    rig.feed(Q + 12 * MINUTE)  # and now it is whole
    quarters = rig.store.closed(SYMBOL, Timeframe.M15)
    assert [b.open_time_ms for b in quarters] == [Q]
    check_against_oracle(quarters[0], Q, 15)


def test_an_hour_makes_the_hour_bar() -> None:
    rig = live(minutes=60)
    hours = rig.store.closed(SYMBOL, Timeframe.H1)
    assert len(hours) == 1
    check_against_oracle(hours[0], Q, 60)
    assert len(rig.store.closed(SYMBOL, Timeframe.M30)) == 2


def test_four_hours_make_the_four_hour_bar() -> None:
    rig = live(minutes=240)
    fours = rig.store.closed(SYMBOL, Timeframe.H4)
    assert len(fours) == 1
    check_against_oracle(fours[0], Q, 240)
    assert len(rig.store.closed(SYMBOL, Timeframe.H1)) == 4


def test_a_whole_utc_day_makes_the_day_bar() -> None:
    rig = live(DAY_START_MS, minutes=DAY // MINUTE)
    days = rig.store.closed(SYMBOL, Timeframe.D1)
    assert len(days) == 1
    check_against_oracle(days[0], DAY_START_MS, DAY // MINUTE)
    assert len(rig.store.closed(SYMBOL, Timeframe.H4)) == 6
    assert rig.store.count(SYMBOL, Timeframe.M1) == DAY // MINUTE


def test_a_day_that_starts_late_has_no_day_bar() -> None:
    rig = live(DAY_START_MS + MINUTE, minutes=DAY // MINUTE - 1)  # the first minute is missing
    assert rig.store.closed(SYMBOL, Timeframe.D1) == ()


def test_aggregated_bars_follow_the_utc_epoch_buckets() -> None:
    rig = live(Q + 4 * MINUTE, minutes=30)  # starts inside the first 15m bucket
    quarters = rig.store.closed(SYMBOL, Timeframe.M15)
    # the bucket at Q has 11 of its 15 minutes and the bucket at Q + 30m has 4: only one is whole
    assert [b.open_time_ms for b in quarters] == [Q + 15 * MINUTE]
    check_against_oracle(quarters[0], Q + 15 * MINUTE, 15)


# --- repeats and conflicts -----------------------------------------------------------------------


def test_the_same_closed_message_twice_changes_nothing() -> None:
    rig = live(minutes=3)
    before = rig.store.closed(SYMBOL, Timeframe.M1)
    counters = rig.store.counters
    rig.feed(Q + MINUTE)
    assert rig.store.closed(SYMBOL, Timeframe.M1) == before
    assert rig.store.counters.same == counters.same + 1
    assert rig.store.counters.added == counters.added


def test_a_different_stream_message_for_a_held_minute_replaces_it_and_its_aggregate() -> None:
    rig = live(minutes=3)
    changed = minute_bar(Q + MINUTE, shift=Decimal(5))
    rig.feed(Q + MINUTE, bar=changed)
    held = rig.store.closed(SYMBOL, Timeframe.M1)[1]
    assert held.open == changed.open
    assert rig.store.counters.replaced == 2  # the minute, and the 3m bar built from it
    three = rig.store.closed(SYMBOL, Timeframe.M3)[0]
    assert three.high >= changed.high  # the bucket was built again from the new minute
    assert three.high == max(minute_bar(Q).high, changed.high, minute_bar(Q + 2 * MINUTE).high)


def test_a_stream_message_never_replaces_a_rest_bar_that_differs() -> None:
    rig = make_rig(start_ms=Q)
    rig.store.add_history(SYMBOL, Timeframe.M1, [minute_candle(Q, source=CandleSource.REST)])
    rig.feed(Q, bar=minute_bar(Q, shift=Decimal(5)))
    held = rig.store.closed(SYMBOL, Timeframe.M1)[0]
    assert held.source is CandleSource.REST
    assert held.open == minute_bar(Q).open
    assert rig.store.counters.refused == 1


def test_a_stream_message_within_one_tick_of_a_rest_bar_changes_nothing() -> None:
    rig = make_rig(start_ms=Q)
    rig.store.add_history(SYMBOL, Timeframe.M1, [minute_candle(Q, source=CandleSource.REST)])
    rig.feed(Q, bar=minute_bar(Q, shift=TICK))
    assert rig.store.closed(SYMBOL, Timeframe.M1)[0].source is CandleSource.REST
    assert rig.store.counters.same == 1
    assert rig.store.counters.refused == 0


# --- what is refused -----------------------------------------------------------------------------


def test_a_symbol_that_is_not_tracked_is_counted_and_dropped() -> None:
    rig = make_rig(start_ms=Q)
    rig.store.on_kline(stream_event(Q, symbol=OTHER), rig.receipt())
    assert rig.store.counters.untracked == 1
    assert rig.store.coverage(OTHER, Timeframe.M1) is None
    assert rig.store.closed(OTHER, Timeframe.M1) == ()
    assert rig.store.series_facts(OTHER) is None


def test_an_interval_that_is_none_of_the_eight_is_counted_with_a_sample() -> None:
    rig = make_rig(start_ms=Q)
    rig.store.on_kline(stream_event(Q, interval="1s"), rig.receipt())
    counters = rig.store.counters
    assert counters.rejected_bars == 1
    assert counters.reject_samples == (f"{SYMBOL} interval 1s",)
    assert rig.store.count(SYMBOL, Timeframe.M1) == 0


def test_a_bar_that_does_not_fit_its_bucket_is_counted_and_dropped() -> None:
    rig = make_rig(start_ms=Q)
    misaligned = KlineBar(
        open_time_ms=Q + 1_000,
        close_time_ms=Q + 1_000 + MINUTE - 1,
        open=Decimal(1),
        high=Decimal(1),
        low=Decimal(1),
        close=Decimal(1),
        volume=Decimal(0),
        quote_volume=Decimal(0),
        trades=0,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
    )
    rig.store.on_kline(stream_event(Q + 1_000, bar=misaligned), rig.receipt())
    assert rig.store.counters.rejected_bars == 1
    assert rig.store.count(SYMBOL, Timeframe.M1) == 0


def test_a_closed_bar_of_another_interval_is_kept_in_that_frame() -> None:
    rig = make_rig(start_ms=Q + 15 * MINUTE)
    rig.store.on_kline(
        stream_event(Q, interval="15m", bar=coarse_bar(Timeframe.M15, Q)), rig.receipt()
    )
    kept = rig.store.closed(SYMBOL, Timeframe.M15)
    assert len(kept) == 1
    assert kept[0].source is CandleSource.STREAM
    assert rig.store.count(SYMBOL, Timeframe.M1) == 0


# --- bounds --------------------------------------------------------------------------------------


def test_a_full_series_drops_its_oldest_bars() -> None:
    minutes = M1_CAPACITY + 100
    rig = live(minutes=minutes)
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert coverage.count == M1_CAPACITY
    assert coverage.last_open_ms == Q + (minutes - 1) * MINUTE
    assert coverage.first_open_ms == Q + 100 * MINUTE
    assert coverage.gaps == ()
    assert rig.store.counters.trimmed >= 100  # the 3m frame is over its capacity too


@pytest.mark.parametrize(
    ("timeframe", "min_days", "capacity", "pages"),
    [
        (Timeframe.M1, 30, M1_CAPACITY, 1),
        (Timeframe.M3, 30, 499, 1),
        (Timeframe.M5, 30, 499, 1),
        (Timeframe.M15, 30, 2_994, 6),  # 30 days of 15m are 2,880 bars: 6 pages of 499
        (Timeframe.M30, 30, 499, 1),
        (Timeframe.H1, 30, 998, 2),  # 720 bars: 2 pages
        (Timeframe.H4, 30, 499, 1),  # 180 bars: 1 page
        (Timeframe.D1, 30, 499, 1),
        (Timeframe.M15, 1, 499, 1),
        (Timeframe.M15, 90, 8_982, 18),  # 8,640 bars: 18 pages
    ],
)
def test_the_capacity_and_the_depth_of_a_frame_follow_the_days_asked_for(
    timeframe: Timeframe, min_days: int, capacity: int, pages: int
) -> None:
    assert series_capacity(timeframe, min_days) == capacity
    assert frame_pages(timeframe, min_days) == pages
    assert capacity <= MAX_SERIES_BARS


# --- tracking ------------------------------------------------------------------------------------


def test_tracking_is_idempotent_and_keeps_the_bars() -> None:
    rig = live(minutes=3)
    rig.store.track(SYMBOL, ContractVenue.USD_M, Decimal("0.01"))
    assert rig.store.count(SYMBOL, Timeframe.M1) == 3
    assert rig.store.tracked == (SYMBOL,)


def test_a_symbol_that_is_untracked_loses_its_bars() -> None:
    rig = live(minutes=3)
    rig.store.track(OTHER, ContractVenue.COIN_M, Decimal("0.1"))
    assert rig.store.tracked == (SYMBOL, OTHER)
    assert rig.store.venue_of(OTHER) is ContractVenue.COIN_M
    assert rig.store.untrack(SYMBOL)
    assert not rig.store.untrack(SYMBOL)
    assert rig.store.closed(SYMBOL, Timeframe.M1) == ()
    assert rig.store.venue_of(SYMBOL) is None
    assert list(rig.store.tracked) == [OTHER]


@pytest.mark.parametrize(
    "tick", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity"), 0.1, "0.1", None]
)
def test_a_tick_size_that_is_not_a_positive_decimal_is_refused(tick: object) -> None:
    rig = make_rig(start_ms=Q)
    with pytest.raises(ValueError, match="tick_size"):
        rig.store.track("XRPUSDT", ContractVenue.USD_M, tick)  # type: ignore[arg-type]


@pytest.mark.parametrize("symbol", ["", None, 5])
def test_a_symbol_that_is_not_a_text_is_refused(symbol: object) -> None:
    rig = make_rig(start_ms=Q)
    with pytest.raises(ValueError, match="symbol"):
        rig.store.track(symbol, ContractVenue.USD_M, TICK)  # type: ignore[arg-type]


def test_the_number_of_tracked_symbols_is_bounded() -> None:
    rig = make_rig(start_ms=Q, symbols=())
    for number in range(MAX_TRACKED_SYMBOLS):
        rig.store.track(f"S{number}USDT", ContractVenue.USD_M, TICK)
    with pytest.raises(ValueError, match="too many"):
        rig.store.track("ONEMOREUSDT", ContractVenue.USD_M, TICK)
    rig.store.track("S0USDT", ContractVenue.USD_M, TICK)  # a known symbol is no new symbol


def test_the_facts_of_a_tracked_symbol_cover_the_eight_frames_in_order() -> None:
    rig = make_rig(start_ms=Q)
    facts = rig.store.series_facts(SYMBOL)
    assert facts is not None
    assert [f.timeframe for f in facts] == list(Timeframe)
    assert all(f.latest_closed_open_ms is None and f.hole_since_mono_ns is None for f in facts)


def test_the_store_holds_the_whole_universe_of_the_bootstrap_with_room_to_spare() -> None:
    # ``market bootstrap --scope universe`` tracks every TRADING symbol of both hosts in one store
    # (819 on 2026-10-10); a bound below that would stop the run before its first page
    assert MAX_TRACKED_SYMBOLS >= 819 + 100
    rig = make_rig(start_ms=Q, symbols=())
    for number in range(819):
        rig.store.track(f"S{number}USDT", ContractVenue.USD_M, TICK)
    assert len(rig.store.tracked) == 819


def test_original_series_observation_survives_getters_without_a_new_clock_read() -> None:
    rig = live(minutes=3)
    reading = rig.store.series_observation(SYMBOL, Timeframe.M1)
    assert reading is not None
    assert reading.monotonic_after_ns == rig.clock.monotonic_ns()
    before = rig.store.closed(SYMBOL, Timeframe.M1)
    rig.advance(20_000)
    for _ in range(3):
        assert rig.store.series_observation(SYMBOL, Timeframe.M1) is reading
        assert rig.store.closed(SYMBOL, Timeframe.M1) == before
        coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
        assert coverage is not None
        assert coverage.count == 3
    rig.feed(Q + 2 * MINUTE)
    assert rig.store.series_observation(SYMBOL, Timeframe.M1) is reading
    rig.live_minute(Q + 3 * MINUTE)
    later = rig.store.series_observation(SYMBOL, Timeframe.M1)
    assert later is not None
    assert later.monotonic_after_ns > reading.monotonic_after_ns
    # A standalone Store verification has no invented governing Source publication.
    assert rig.store.series_observation_publication(SYMBOL, Timeframe.M1) is None


def test_original_series_observation_preserves_gap_and_records_real_rest_repair() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 20, skip=tuple(Q + n * MINUTE for n in range(5, 10)))
    before = rig.store.series_observation(SYMBOL, Timeframe.M1)
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert before is not None
    assert coverage is not None
    assert coverage.incomplete
    assert coverage.gaps
    rig.advance(1)
    assert rig.service()
    after = rig.store.series_observation(SYMBOL, Timeframe.M1)
    repaired = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert after is not None
    assert after.monotonic_after_ns > before.monotonic_after_ns
    assert repaired is not None
    assert repaired.count == 20
    assert repaired.gaps == ()
    assert not repaired.incomplete


def test_original_history_verification_can_observe_unchanged_series_again() -> None:
    rig = make_rig(start_ms=Q + HOUR)
    rig.history(Timeframe.M1, Q, 10)
    before = rig.store.series_observation(SYMBOL, Timeframe.M1)
    bars = rig.store.closed(SYMBOL, Timeframe.M1)
    assert before is not None
    rig.advance(1)
    rig.history(Timeframe.M1, Q, 10)
    after = rig.store.series_observation(SYMBOL, Timeframe.M1)
    assert after is not None
    assert after.monotonic_after_ns > before.monotonic_after_ns
    assert rig.store.closed(SYMBOL, Timeframe.M1) == bars


@pytest.mark.parametrize("foreign", ["symbol", "timeframe", "incarnation"])
def test_original_series_observation_cannot_be_borrowed_by_another_series(
    foreign: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = make_rig(symbols=(SYMBOL, OTHER), start_ms=Q)
    rig.run_minutes(Q, 3)
    rig.feed(Q + 2 * MINUTE, symbol=OTHER)
    frame = rig.store._symbols[SYMBOL].frames[Timeframe.M1]
    original = frame.observation
    assert original is not None
    if foreign == "symbol":
        borrowed = rig.store._symbols[OTHER].frames[Timeframe.M1].observation
    elif foreign == "timeframe":
        borrowed = rig.store._symbols[SYMBOL].frames[Timeframe.M3].observation
    else:
        assert rig.store.untrack(SYMBOL)
        rig.store.track(SYMBOL, ContractVenue.USD_M, TICK)
        borrowed, frame = original, rig.store._symbols[SYMBOL].frames[Timeframe.M1]
    assert borrowed is not None
    with monkeypatch.context() as patch:
        patch.setattr(frame, "observation", borrowed)
        assert rig.store.series_observation(SYMBOL, Timeframe.M1) is None
    if foreign != "incarnation":
        assert rig.store.series_observation(SYMBOL, Timeframe.M1) is original[1]
    else:
        assert rig.store.series_observation(SYMBOL, Timeframe.M1) is None


class _OriginalClockCallback:
    def __init__(self, clock: ManualClock, *, utc: bool) -> None:
        self.clock, self.utc = clock, utc

    def __call__(self) -> int:
        return self.clock.now_utc_ns() if self.utc else self.clock.monotonic_ns()


class _OriginalPropertyClock:
    def __init__(self, clock: ManualClock, form: str) -> None:
        self.clock, self.form = clock, form
        self.mono = _OriginalClockCallback(clock, utc=False)
        self.utc = _OriginalClockCallback(clock, utc=True)

    def now_utc(self) -> datetime:
        return self.clock.now_utc()

    @property
    def monotonic_ns(self) -> Callable[[], int]:
        if self.form == "fresh-function":

            def read() -> int:
                return self.clock.monotonic_ns()

            return read
        return self.mono if self.form == "functor" else self.clock.monotonic_ns

    @property
    def now_utc_ns(self) -> Callable[[], int]:
        if self.form == "fresh-function":

            def read() -> int:
                return self.clock.now_utc_ns()

            return read
        return self.utc if self.form == "functor" else self.clock.now_utc_ns


@pytest.mark.parametrize("form", ["bound", "fresh-function", "functor"])
def test_original_property_clock_callback_values_are_observed_without_a_clock_allowlist(
    form: str,
) -> None:
    rig = make_rig(start_ms=Q)
    clock = _OriginalPropertyClock(rig.clock, form)
    store = CandleStore(clock, rig.store._settings, rig.store._exchange)
    store.track(SYMBOL, ContractVenue.USD_M, TICK)
    rig.go_to(Q + MINUTE)
    store.on_kline(stream_event(Q), rig.receipt())
    first = store.series_observation(SYMBOL, Timeframe.M1)
    assert first is not None
    assert first.monotonic_after_ns == rig.clock.monotonic_ns()
    assert first.host_utc_ns == rig.clock.now_utc_ns()
    rig.go_to(Q + 2 * MINUTE)
    store.on_kline(stream_event(Q + MINUTE), rig.receipt())
    second = store.series_observation(SYMBOL, Timeframe.M1)
    assert second is not None
    assert second.monotonic_after_ns > first.monotonic_after_ns
    assert second.host_utc_ns > first.host_utc_ns
    assert store.count(SYMBOL, Timeframe.M1) == 2
    assert store.series_observation_publication(SYMBOL, Timeframe.M1) is None


# --- the raw 1m contract price: ordering, currency, failure and publication (W1-S04 controls) --

# A forming message of the next bar Q + 2m (an event is never older than its bar).
LATER_EVENT_MS = Q + 2 * MINUTE + 1_000


def _staged(
    rig: Rig,
    store: CandleStore,
    open_ms: int,
    *,
    closed: bool,
    event_ms: int,
    mono_ns: int | None = None,
) -> OwnedContractPrice | None:
    """Stage one raw 1m price through the store's own staging step, as ``on_kline`` does."""
    sym = store._symbols[SYMBOL]
    frame = sym.frames[Timeframe.M1]
    event = replace(stream_event(open_ms, closed=closed), event_ms=event_ms)
    receipt = Receipt(
        mono_ns=rig.clock.monotonic_ns() if mono_ns is None else mono_ns,
        utc_ns=rig.clock.now_utc_ns(),
    )
    candle = candle_of(event.bar, Timeframe.M1, source=CandleSource.STREAM, closed=closed)
    if not closed:
        frame.forming = candle
    store._source_raw_contract = event, receipt, candle
    try:
        store._stage_contract_price(sym, frame, candle)
    finally:
        store._source_raw_contract = None
    held = frame.contract_price
    return None if held is None else held[0]


@pytest.mark.parametrize("refusal", ["same_event", "same_receipt", "earlier_bar", "closed_bar"])
def test_contract_price_takes_only_a_newer_reception_of_the_raw_minute(refusal: str) -> None:
    rig = make_rig(start_ms=Q + 3 * MINUTE)
    first = _staged(
        rig, rig.store, Q + MINUTE, closed=refusal == "closed_bar", event_ms=Q + MINUTE + 1_000
    )
    assert first is not None
    rig.advance(1)
    if refusal == "same_event":
        held = _staged(rig, rig.store, Q + MINUTE, closed=False, event_ms=first.event_ms)
    elif refusal == "same_receipt":
        held = _staged(
            rig,
            rig.store,
            Q + MINUTE,
            closed=False,
            event_ms=first.event_ms + 1,
            mono_ns=first.received_mono_ns,
        )
    elif refusal == "earlier_bar":
        held = _staged(rig, rig.store, Q, closed=False, event_ms=first.event_ms + 1)
    else:  # a closed price never regresses to a forming one of the same bar
        held = _staged(rig, rig.store, Q + MINUTE, closed=False, event_ms=first.event_ms + 1)
    assert held is first
    rig.advance(1)
    newer = _staged(rig, rig.store, Q + 2 * MINUTE, closed=False, event_ms=LATER_EVENT_MS)
    assert newer is not None
    assert newer is not first
    assert newer.open_time_ms == Q + 2 * MINUTE
    assert newer.received_mono_ns == rig.clock.monotonic_ns()


def test_a_forming_contract_price_is_current_only_while_its_bar_is_forming() -> None:
    rig = make_rig(start_ms=Q + 2 * MINUTE)
    staged = _staged(rig, rig.store, Q + MINUTE, closed=False, event_ms=Q + MINUTE + 1_000)
    assert staged is not None
    assert rig.store.contract_publication(SYMBOL) is staged
    frame = rig.store._symbols[SYMBOL].frames[Timeframe.M1]
    forming = frame.forming
    frame.forming = None  # the bar is no longer the forming one (its closed message came)
    assert rig.store.contract_publication(SYMBOL) is None
    frame.forming = forming
    assert rig.store.contract_publication(SYMBOL) is staged


class _ContractSink:
    """A bound Source stand-in: its view, its begin/abort log and one scripted completion."""

    def __init__(self, store: CandleStore, mode: str) -> None:
        self.store = store
        self.mode = mode
        self.series: dict[tuple[InstrumentKey, Timeframe], SimpleNamespace] = {}
        observations = SimpleNamespace(series=self.series)
        root = SimpleNamespace(market=SimpleNamespace(observations=observations))
        self.view = SimpleNamespace(
            candles=store, repository={"_root": root}, binding_stamp=("binding", 1)
        )
        self.begun: list[object] = []
        self.aborted: list[object] = []

    def _contract_source_view(self) -> SimpleNamespace | None:
        return None if self.mode == "unbound" else self.view

    def _source_begin(self, invocation: object, control: object) -> object:
        del control
        self.begun.append(invocation)
        return self.view

    def _source_complete(self, invocation: object) -> MarketSourcePublishStatus:
        if self.mode == "failing":
            raise RuntimeError("SYNTHETIC publication failure")
        terminal = self.store._source_contract_terminal
        assert terminal is not None
        assert terminal[0] is invocation
        price = terminal[1]
        moved = 1 if self.mode == "foreign" else 0
        issued = replace(
            price,
            event_ms=price.event_ms + moved,
            connection="usdm-1",
            generation=1,
            frame_sequence=7,
        )
        self.series[price.key, Timeframe.M1] = SimpleNamespace(contract_price=issued)
        return MarketSourcePublishStatus.PUBLISHED

    def _source_abort(self, invocation: object) -> None:
        self.aborted.append(invocation)


def _bound_store(mode: str) -> tuple[Rig, _ContractSink, OwnedContractPrice]:
    """A store holding one unbound staged price, then bound to a scripted Source."""
    rig = make_rig(start_ms=Q + 3 * MINUTE)
    first = _staged(rig, rig.store, Q + MINUTE, closed=False, event_ms=Q + MINUTE + 1_000)
    assert first is not None
    sink = _ContractSink(rig.store, mode)
    rig.store._source_operations._bind(sink)
    rig.advance(1)
    return rig, sink, first


def test_an_unbound_source_view_stages_nothing() -> None:
    rig, sink, first = _bound_store("unbound")
    held = _staged(rig, rig.store, Q + 2 * MINUTE, closed=False, event_ms=LATER_EVENT_MS)
    assert held is first
    assert sink.begun == []


def test_a_failed_contract_price_publication_clears_the_held_price() -> None:
    rig, sink, _first = _bound_store("failing")
    with pytest.raises(RuntimeError, match=r"^SYNTHETIC publication failure$"):
        _staged(rig, rig.store, Q + 2 * MINUTE, closed=False, event_ms=LATER_EVENT_MS)
    frame = rig.store._symbols[SYMBOL].frames[Timeframe.M1]
    assert frame.contract_price is None
    assert frame.contract_published is None
    assert rig.store.contract_publication(SYMBOL) is None
    assert len(sink.begun) == len(sink.aborted) == 1


def test_a_published_contract_price_keeps_the_issued_row_and_its_binding() -> None:
    rig, sink, first = _bound_store("published")
    staged = _staged(rig, rig.store, Q + 2 * MINUTE, closed=False, event_ms=LATER_EVENT_MS)
    assert staged is not None
    assert staged is not first
    published = rig.store._contract_published(SYMBOL)
    assert published is not None
    issued, _shape, binding = published
    assert issued is sink.series[staged.key, Timeframe.M1].contract_price
    assert (issued.event_ms, issued.frame_sequence) == (staged.event_ms, 7)
    assert binding == ("binding", 1)
    assert rig.store._contract_published(SYMBOL) is published
    assert sink.aborted == []


def test_a_published_row_of_another_price_is_refused_and_clears_the_held_price() -> None:
    rig, sink, _first = _bound_store("foreign")
    with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_PUBLISHED_PRICE_REQUIRED$"):
        _staged(rig, rig.store, Q + 2 * MINUTE, closed=False, event_ms=LATER_EVENT_MS)
    frame = rig.store._symbols[SYMBOL].frames[Timeframe.M1]
    assert frame.contract_price is None
    assert frame.contract_published is None
    assert rig.store._contract_published(SYMBOL) is None
    assert len(sink.aborted) == 1


class _ReversedMonotonicClock:
    """A clock whose monotonic readings fall: a bracket read on it is out of order."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.next = clock.monotonic_ns()

    def monotonic_ns(self) -> int:
        self.next -= 1
        return self.next

    def now_utc_ns(self) -> int:
        return self.clock.now_utc_ns()

    def now_utc(self) -> datetime:
        return self.clock.now_utc()


def test_an_out_of_order_observation_bracket_records_no_observation() -> None:
    rig = make_rig(start_ms=Q)
    clock = _ReversedMonotonicClock(rig.clock)
    store = CandleStore(clock, rig.store._settings, rig.store._exchange)
    store.track(SYMBOL, ContractVenue.USD_M, TICK)
    rig.go_to(Q + MINUTE)
    with pytest.raises(ValueError, match=r"^CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED$"):
        store.on_kline(stream_event(Q), rig.receipt())
    assert store.series_observation(SYMBOL, Timeframe.M1) is None
