"""The candle store on CAPTURED klines (Phase 3, task T14).

The pages are public Binance Futures bodies taken on Saturday 2026-10-10 between 08:00 and 08:05 UTC
(tests/unit/domain/data, described in its README): 498 closed 1m bars of BTCUSDT and the forming
one, 15 minutes of NETUSDT that start flat (zero volume, as the exchange sends for a quiet symbol)
and then trade, and 99 hours of XAUUSDT. The stream path gets the minutes as closed messages and
must build exactly what a plain recount of the captured rows gives; the history path gets the
hours as a REST block.
"""

from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.domain.candle_support import bar_of_row, candles_of, load_klines, utc_ms
from tests.unit.marketdata.candlekit import Rig, make_rig, stream_event
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

FRAMES = (Timeframe.M3, Timeframe.M5, Timeframe.M15, Timeframe.M30, Timeframe.H1)


def captured_rig(symbol: str, first_open_ms: int) -> Rig:
    """A rig that tracks ``symbol``; the exchange time is not usable, so nothing is called late."""
    return make_rig(symbols=(symbol,), start_ms=first_open_ms, unusable=True)


def feed_rows(rig: Rig, symbol: str, rows: list[list[Any]], *, closed: bool = True) -> None:
    for row in rows:
        bar = bar_of_row(row)
        rig.store.on_kline(
            stream_event(row[0], symbol=symbol, bar=bar, closed=closed), rig.receipt()
        )


def recount(rows: list[list[Any]], timeframe: Timeframe) -> dict[int, tuple[Decimal | int, ...]]:
    """The whole buckets of ``rows`` (1m rows), by plain loops over the strings of the capture."""
    length = timeframe.milliseconds
    buckets: dict[int, list[list[Any]]] = defaultdict(list)
    for row in rows:
        buckets[row[0] // length * length].append(row)
    whole = timeframe.one_minute_bars
    found: dict[int, tuple[Decimal | int, ...]] = {}
    for opened, members in buckets.items():
        if len(members) != whole:
            continue
        members.sort(key=lambda row: row[0])
        found[opened] = (
            Decimal(members[0][1]),
            max(Decimal(row[2]) for row in members),
            min(Decimal(row[3]) for row in members),
            Decimal(members[-1][4]),
            sum((Decimal(row[5]) for row in members), Decimal(0)),
            sum((Decimal(row[7]) for row in members), Decimal(0)),
            sum(row[8] for row in members),
            sum((Decimal(row[9]) for row in members), Decimal(0)),
            sum((Decimal(row[10]) for row in members), Decimal(0)),
        )
    return found


def as_tuple(candle: Candle) -> tuple[Decimal | int, ...]:
    return (
        candle.open,
        candle.high,
        candle.low,
        candle.close,
        candle.volume,
        candle.quote_volume,
        candle.trades,
        candle.taker_buy_volume,
        candle.taker_buy_quote_volume,
    )


@pytest.mark.parametrize("timeframe", FRAMES)
def test_captured_btcusdt_minutes_make_what_a_plain_recount_of_the_rows_gives(
    timeframe: Timeframe,
) -> None:
    case = load_klines("btcusdt_1m")
    rows = case["rows"][:-1]  # the last row is the forming bar of the capture
    assert len(rows) == 498
    rig = captured_rig("BTCUSDT", rows[0][0])
    feed_rows(rig, "BTCUSDT", rows)
    expected = recount(rows, timeframe)
    assert expected, "the capture holds at least one whole bucket of this frame"
    built = {c.open_time_ms: c for c in rig.store.closed("BTCUSDT", timeframe)}
    assert set(built) == set(expected)
    for opened, candle in built.items():
        assert as_tuple(candle) == expected[opened], (timeframe, opened)
        assert candle.source is CandleSource.AGGREGATED
        assert candle.closed


def test_the_captured_minutes_are_kept_whole_and_the_forming_bar_waits_apart() -> None:
    case = load_klines("btcusdt_1m")
    rows = case["rows"]
    rig = captured_rig("BTCUSDT", rows[0][0])
    feed_rows(rig, "BTCUSDT", rows[:-1])
    feed_rows(rig, "BTCUSDT", rows[-1:], closed=False)
    coverage = rig.store.coverage("BTCUSDT", Timeframe.M1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps, coverage.incomplete) == (498, (), False)
    assert coverage.last_open_ms == rows[-2][0]
    forming = rig.store.forming("BTCUSDT", Timeframe.M1)
    assert forming is not None
    assert (forming.open_time_ms, forming.closed) == (rows[-1][0], False)
    assert all(c.close_time_ms < rows[-1][6] for c in rig.store.closed("BTCUSDT", Timeframe.M1))
    stored = rig.store.closed("BTCUSDT", Timeframe.M1)
    assert [c.close for c in stored[:2]] == [Decimal(rows[0][4]), Decimal(rows[1][4])]


def test_a_symbol_that_starts_flat_and_then_trades_is_aggregated_like_any_other() -> None:
    case = load_klines("netusdt_1m_flat")
    rows = case["rows"]
    assert Decimal(rows[0][5]) == 0  # flat first ...
    assert Decimal(rows[-1][5]) > 0  # ... then trading
    rig = captured_rig("NETUSDT", rows[0][0])
    feed_rows(rig, "NETUSDT", rows)
    flat = [c for c in rig.store.closed("NETUSDT", Timeframe.M1) if c.volume == 0]
    assert flat, "the capture holds flat minutes"
    assert all(c.open == c.high == c.low == c.close and c.trades == 0 for c in flat)
    for timeframe in (Timeframe.M3, Timeframe.M5):
        expected = recount(rows, timeframe)
        built = {c.open_time_ms: as_tuple(c) for c in rig.store.closed("NETUSDT", timeframe)}
        assert built == expected, timeframe
    coverage = rig.store.coverage("NETUSDT", Timeframe.M1)
    assert coverage is not None
    assert coverage.gaps == ()


def test_a_missing_minute_of_a_captured_page_is_a_hole_and_the_page_mends_it() -> None:
    case = load_klines("btcusdt_1m")
    rows = case["rows"][:-1]
    gone = rows[200][0]
    rig = captured_rig("BTCUSDT", rows[0][0])
    feed_rows(rig, "BTCUSDT", rows[:200] + rows[201:])
    coverage = rig.store.coverage("BTCUSDT", Timeframe.M1)
    assert coverage is not None
    assert [(g.first_missing_open_ms, g.missing_count) for g in coverage.gaps] == [(gone, 1)]
    # the captured minute, as REST would send it, fills the hole (the block is one bar)
    rig.store.add_history("BTCUSDT", Timeframe.M1, [_rest_candle("BTCUSDT", rows[200])])
    coverage = rig.store.coverage("BTCUSDT", Timeframe.M1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps) == (498, ())


def _rest_candle(symbol: str, row: list[Any]) -> Candle:
    return Candle.from_bar(
        symbol=symbol,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        bar=bar_of_row(row),
        closed=True,
    )


def test_captured_hours_are_history_without_a_hole_and_the_forming_hour_is_not_in_it() -> None:
    fetched = utc_ms(2026, 10, 10, 8, 4, 2)  # when the page was read; its last hour is forming
    bars = [c for c in candles_of("xauusdt_1h", closed_before_ms=fetched) if c.closed]
    assert len(bars) == 98
    rig = captured_rig("XAUUSDT", bars[0].open_time_ms)
    merge = rig.store.add_history("XAUUSDT", Timeframe.H1, bars)
    assert (merge.added, merge.unchanged, merge.replaced) == (98, 0, 0)
    coverage = rig.store.coverage("XAUUSDT", Timeframe.H1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps) == (98, ())
    assert coverage.last_open_ms == bars[-1].open_time_ms
    again = rig.store.add_history("XAUUSDT", Timeframe.H1, bars)
    assert (again.added, again.unchanged) == (0, 98)
    assert rig.store.closed("XAUUSDT", Timeframe.H1) == tuple(bars)
