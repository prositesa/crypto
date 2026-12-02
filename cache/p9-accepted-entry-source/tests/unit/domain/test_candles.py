"""Tests of the candles module (Phase 3, task T6): timeframes, candle, aggregation, merge, plan.

Real wire data comes from the captured pages in ``tests/unit/domain/data`` (``klines_*.json``,
described in the README there); the expected numbers are either independent oracles (``datetime``
for bucket arithmetic, plain Decimal sums for aggregation) or values written out by hand. The
structural checks of ``Candle`` are tested at their boundaries. The judgements (a zero price is
INVALID, a gap is a fault) belong to the data-quality rules of task T9, so what is tested here is
that such a value is CARRIED, not refused. The properties live in ``test_candles_properties.py``.
"""

import ast
import dataclasses
import random
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.candle_support import (
    BASE_OPEN_MS,
    DAY_MS,
    FETCH_MS,
    MINUTE_MS,
    TEST_SYMBOL,
    TICK,
    TOLERANCE,
    bar_of_row,
    bars_of,
    candles_of,
    load_klines,
    make_candle,
    minute_candles,
    utc_ms,
)
from tests.unit.domain.market_support import IO_ROOTS, imported_modules
from trader_domain.candles import (
    KLINE_MAX_LIMIT,
    MAX_PAGES_PER_SERIES,
    MAX_PLAN_PAGES,
    PAGE_LIMIT,
    SCOPE_TIMEFRAMES,
    TIMEFRAMES,
    Candle,
    CandleGap,
    CandleKind,
    CandleSource,
    HistoryFrame,
    HistoryPlan,
    HistoryScope,
    HistoryTier,
    PageRequest,
    PartialBucket,
    Replacement,
    Timeframe,
    aggregate_candles,
    bar_close_ms,
    bars_for_days,
    bucket_open_ms,
    candles_differ,
    drop_forming_bar,
    earlier_page_end_ms,
    find_gaps,
    frame_for_days,
    history_is_complete,
    is_bar_closed,
    kline_weight,
    last_closed_open_ms,
    merge_candles,
    page_ends_history,
    pages_for_days,
    parse_timeframe,
    plan_history,
    tier_for_scope,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar, KlinePage

MODULE = PROJECT_ROOT / "src" / "trader_domain" / "candles.py"
CHINESE_SYMBOL = "币安人生USDT"
TIMEFRAME_TABLE = [
    (Timeframe.M1, "1m", 60_000, 1),
    (Timeframe.M3, "3m", 180_000, 3),
    (Timeframe.M5, "5m", 300_000, 5),
    (Timeframe.M15, "15m", 900_000, 15),
    (Timeframe.M30, "30m", 1_800_000, 30),
    (Timeframe.H1, "1h", 3_600_000, 60),
    (Timeframe.H4, "4h", 14_400_000, 240),
    (Timeframe.D1, "1d", 86_400_000, 1440),
]
UNIVERSE_SYMBOLS = 819  # 789 USD-M and 30 COIN-M TRADING symbols (plan T6, LIVE 2026-10-10)


def minute_open(index: int) -> int:
    """The open time of the 1m bar ``index`` minutes after ``BASE_OPEN_MS``."""
    return BASE_OPEN_MS + index * MINUTE_MS


# --- timeframes ----------------------------------------------------------------------------------


def test_the_timeframes_are_exactly_the_eight_of_the_master_prompt() -> None:
    table = [(m, m.value, m.milliseconds, m.one_minute_bars) for m in Timeframe]
    assert table == TIMEFRAME_TABLE
    assert tuple(Timeframe) == TIMEFRAMES
    assert [t.milliseconds for t in TIMEFRAMES] == sorted(t.milliseconds for t in TIMEFRAMES)
    assert all(DAY_MS % t.milliseconds == 0 for t in Timeframe)


def test_a_timeframe_text_is_matched_exactly() -> None:
    for timeframe in Timeframe:
        assert parse_timeframe(timeframe.value) is timeframe
    for bad in ("1s", "1M", "1w", "3h", "1H", "1D", " 1m", "1m ", "1m\n", "", "m1", None, 1, b"1m"):
        assert parse_timeframe(bad) is None


@pytest.mark.parametrize(
    ("timeframe", "moment", "expected"),
    [
        (Timeframe.M1, utc_ms(2026, 10, 10, 8, 0, 59) + 999, utc_ms(2026, 10, 10, 8, 0)),
        (Timeframe.M3, utc_ms(2026, 10, 10, 8, 4, 59) + 999, utc_ms(2026, 10, 10, 8, 3)),
        (Timeframe.M3, utc_ms(2026, 10, 10, 8, 3), utc_ms(2026, 10, 10, 8, 3)),
        (Timeframe.M3, utc_ms(2026, 10, 10, 8, 2, 59) + 999, utc_ms(2026, 10, 10, 8, 0)),
        (Timeframe.M5, utc_ms(2026, 10, 10, 8, 9, 59) + 999, utc_ms(2026, 10, 10, 8, 5)),
        (Timeframe.M15, utc_ms(2026, 10, 10, 8, 44, 59) + 999, utc_ms(2026, 10, 10, 8, 30)),
        (Timeframe.M30, utc_ms(2026, 10, 10, 8, 29, 59) + 999, utc_ms(2026, 10, 10, 8, 0)),
        (Timeframe.M30, utc_ms(2026, 10, 10, 8, 30), utc_ms(2026, 10, 10, 8, 30)),
        (Timeframe.H1, utc_ms(2026, 10, 10, 8, 59, 59) + 999, utc_ms(2026, 10, 10, 8)),
        (Timeframe.H4, utc_ms(2026, 10, 10, 7, 59, 59) + 999, utc_ms(2026, 10, 10, 4)),
        (Timeframe.H4, utc_ms(2026, 10, 10, 8), utc_ms(2026, 10, 10, 8)),
        (Timeframe.H4, utc_ms(2026, 10, 10, 23, 59, 59) + 999, utc_ms(2026, 10, 10, 20)),
        (Timeframe.D1, utc_ms(2026, 10, 10, 23, 59, 59) + 999, utc_ms(2026, 10, 10)),
        (Timeframe.D1, utc_ms(2026, 10, 10), utc_ms(2026, 10, 10)),
        (Timeframe.D1, utc_ms(2026, 10, 10, 1, 30), utc_ms(2026, 10, 10)),
        (Timeframe.D1, utc_ms(2026, 10, 9, 23, 59, 59) + 999, utc_ms(2026, 10, 9)),
    ],
)
def test_a_bucket_opens_on_the_utc_epoch_grid(
    timeframe: Timeframe, moment: int, expected: int
) -> None:
    """The daily bar opens at 00:00 UTC: a time-zone shift would move 01:30 to the day before."""
    assert bucket_open_ms(moment, timeframe) == expected


@pytest.mark.parametrize("bad", [-1, True, 1.0, "5", None, 2**63])
def test_a_bucket_needs_a_plain_non_negative_int_time(bad: Any) -> None:
    with pytest.raises(ValueError, match="ts_ms"):
        bucket_open_ms(bad, Timeframe.M1)


def test_a_bucket_needs_a_timeframe_member_not_its_text() -> None:
    with pytest.raises(TypeError, match="Timeframe"):
        bucket_open_ms(BASE_OPEN_MS, "1m")  # type: ignore[arg-type]


def test_the_close_time_is_the_open_time_plus_the_length_minus_one() -> None:
    assert bar_close_ms(BASE_OPEN_MS, Timeframe.M1) == BASE_OPEN_MS + 59_999
    assert bar_close_ms(utc_ms(2026, 10, 10), Timeframe.D1) == utc_ms(2026, 10, 11) - 1
    with pytest.raises(ValueError, match="open_time_ms"):
        bar_close_ms(-1, Timeframe.M1)


# --- closed or forming ---------------------------------------------------------------------------


def test_a_bar_is_closed_when_its_close_time_is_not_after_now_minus_the_uncertainty() -> None:
    assert is_bar_closed(1_000, 1_000, 0)  # equal: closed
    assert not is_bar_closed(1_001, 1_000, 0)  # one millisecond later: forming
    assert not is_bar_closed(1_000, 1_000, 1)  # the uncertainty pushes "now" back
    assert is_bar_closed(1_000, 1_001, 1)
    assert not is_bar_closed(0, 100, 101)  # now minus the uncertainty is before the epoch
    for bad in (-1, True, 1.5, None):
        with pytest.raises(ValueError, match="must be an int"):
            is_bar_closed(bad, 1_000, 0)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="must be an int"):
            is_bar_closed(1_000, bad, 0)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="must be an int"):
            is_bar_closed(1_000, 1_000, bad)  # type: ignore[arg-type]


def test_the_newest_closed_bar_follows_the_closed_test() -> None:
    boundary = utc_ms(2026, 10, 10, 8, 1)
    # The bar 08:00 closes at 08:00:59.999, one millisecond before the boundary: equal counts.
    assert last_closed_open_ms(boundary - 1, Timeframe.M1, 0) == utc_ms(2026, 10, 10, 8)
    assert last_closed_open_ms(boundary - 2, Timeframe.M1, 0) == utc_ms(2026, 10, 10, 7, 59)
    assert last_closed_open_ms(boundary, Timeframe.M1, 0) == utc_ms(2026, 10, 10, 8)
    # The uncertainty of the exchange clock holds the newest bar back.
    assert last_closed_open_ms(boundary + 145, Timeframe.M1, 147) == utc_ms(2026, 10, 10, 7, 59)
    assert last_closed_open_ms(boundary + 146, Timeframe.M1, 147) == utc_ms(2026, 10, 10, 8)
    now = utc_ms(2026, 10, 10, 8, 10, 31)
    assert last_closed_open_ms(now, Timeframe.H4, 0) == utc_ms(2026, 10, 10, 4)
    assert last_closed_open_ms(now, Timeframe.D1, 0) == utc_ms(2026, 10, 9)


def test_no_bar_is_closed_before_the_first_one_ends() -> None:
    assert last_closed_open_ms(0, Timeframe.M1, 0) is None
    assert last_closed_open_ms(MINUTE_MS - 2, Timeframe.M1, 0) is None
    assert last_closed_open_ms(MINUTE_MS - 1, Timeframe.M1, 0) == 0
    assert last_closed_open_ms(MINUTE_MS, Timeframe.M1, MINUTE_MS + 1) is None


# --- the forming bar of a REST page --------------------------------------------------------------


def test_the_last_row_of_the_captured_page_is_the_forming_bar() -> None:
    """usdm-rest 05_klines_btc_1m_l499, fetched 08:00:31.865: the 08:00:00 row is forming."""
    rows = bars_of("btcusdt_1m")
    assert len(rows) == PAGE_LIMIT
    split = drop_forming_bar(rows, FETCH_MS, 0)
    assert len(split.closed) == PAGE_LIMIT - 1
    assert [bar.open_time_ms for bar in split.forming] == [utc_ms(2026, 10, 10, 8)]
    assert split.forming_dropped
    assert split.closed == rows[:-1]
    assert split.closed[-1].close_time_ms == utc_ms(2026, 10, 10, 7, 59, 59) + 999


def test_the_boundary_of_the_closed_test_applies_to_the_last_row() -> None:
    rows = bars_of("btcusdt_1m")
    last_close = rows[-1].close_time_ms  # 08:00:59.999
    assert not drop_forming_bar(rows, last_close, 0).forming_dropped  # equal: closed
    assert drop_forming_bar(rows, last_close - 1, 0).forming_dropped  # one ms before: forming
    assert drop_forming_bar(rows, last_close, 1).forming_dropped  # the uncertainty holds it back
    assert not drop_forming_bar(rows, last_close + 1, 1).forming_dropped
    assert not drop_forming_bar(rows, last_close, 0).forming


def test_an_answer_that_ends_in_the_past_has_no_forming_bar() -> None:
    rows = bars_of("btcusdt_1m")
    split = drop_forming_bar(rows[:-1], FETCH_MS, 0)
    assert split.closed == rows[:-1]
    assert split.forming == ()
    assert not split.forming_dropped


def test_every_not_closed_row_is_held_back() -> None:
    rows = bars_of("btcusdt_1m")[-3:]
    split = drop_forming_bar(rows, rows[1].close_time_ms - 1, 0)  # two rows are not closed
    assert split.closed == rows[:1]
    assert split.forming == rows[1:]
    assert drop_forming_bar((), FETCH_MS, 0).closed == ()


def test_unordered_or_repeated_rows_are_refused() -> None:
    rows = bars_of("btcusdt_1m")
    with pytest.raises(ValueError, match="ascending"):
        drop_forming_bar((rows[1], rows[0]), FETCH_MS, 0)
    with pytest.raises(ValueError, match="ascending"):
        drop_forming_bar((rows[0], rows[0]), FETCH_MS, 0)
    with pytest.raises(ValueError, match="uncertainty_ms"):
        drop_forming_bar(rows, FETCH_MS, -1)


def test_the_captured_xauusdt_hour_page_ends_in_a_forming_hour() -> None:
    """usdm-rest 24_klines_xau_1h_l99, fetched 08:04:02: the hour of 08:00 is forming."""
    rows = bars_of("xauusdt_1h")
    split = drop_forming_bar(rows, utc_ms(2026, 10, 10, 8, 4, 2), 0)
    assert len(rows) == 99
    assert [bar.open_time_ms for bar in split.forming] == [utc_ms(2026, 10, 10, 8)]
    assert len(split.closed) == 98


def test_the_captured_coin_m_page_ends_in_a_forming_minute() -> None:
    """dapi 12_klines_perp (limit 3, fetched 08:03:57): the minute of 08:03 is forming."""
    split = drop_forming_bar(bars_of("btcusd_perp_1m_coinm"), utc_ms(2026, 10, 10, 8, 3, 57), 0)
    assert len(split.closed) == 2
    assert split.forming[0].open_time_ms == utc_ms(2026, 10, 10, 8, 3)


def test_a_short_answer_is_the_complete_history() -> None:
    assert history_is_complete(17, PAGE_LIMIT)  # a new listing: fewer bars than asked
    assert history_is_complete(0, PAGE_LIMIT)
    assert not history_is_complete(PAGE_LIMIT, PAGE_LIMIT)  # a full page: more may exist
    assert not history_is_complete(PAGE_LIMIT + 0, PAGE_LIMIT)
    assert history_is_complete(PAGE_LIMIT - 1, PAGE_LIMIT)
    with pytest.raises(ValueError, match="requested_limit"):
        history_is_complete(1, 0)


def klines_page(
    rows: tuple[KlineBar, ...], *, forming_dropped: bool, end_ms: int | None
) -> KlinePage:
    return KlinePage(
        venue=ContractVenue.USD_M,
        symbol=TEST_SYMBOL,
        interval="1m",
        bars=rows,
        forming_dropped=forming_dropped,
        requested_limit=PAGE_LIMIT,
        end_ms=end_ms,
        fetched_utc_ns=FETCH_MS * 1_000_000,
    )


def test_a_full_page_is_not_the_end_of_the_history_even_with_the_forming_bar_dropped() -> None:
    rows = bars_of("btcusdt_1m")
    split = drop_forming_bar(rows, FETCH_MS, 0)
    unbounded = klines_page(split.closed, forming_dropped=split.forming_dropped, end_ms=None)
    assert len(unbounded.bars) == PAGE_LIMIT - 1  # 498 closed bars, but 499 rows came back
    assert not page_ends_history(unbounded)
    bounded = klines_page(rows[:-1], forming_dropped=False, end_ms=rows[-2].close_time_ms)
    assert len(bounded.bars) == PAGE_LIMIT - 1
    assert page_ends_history(bounded)  # 498 rows for a request of 499: nothing older exists


def test_a_short_page_ends_the_history() -> None:
    rows = bars_of("btcusdt_1m")[:17]
    assert page_ends_history(klines_page(rows, forming_dropped=False, end_ms=None))
    assert page_ends_history(klines_page(rows, forming_dropped=True, end_ms=None))
    assert page_ends_history(klines_page((), forming_dropped=False, end_ms=0))
    full = bars_of("btcusdt_1m")
    assert not page_ends_history(
        klines_page(full, forming_dropped=False, end_ms=full[-1].close_time_ms)
    )


def test_the_next_older_page_ends_one_millisecond_before_the_oldest_bar() -> None:
    rows = bars_of("btcusdt_1m")
    assert earlier_page_end_ms(rows[0].open_time_ms) == rows[0].open_time_ms - 1
    assert earlier_page_end_ms(1) == 0
    with pytest.raises(ValueError, match="first_open_time_ms"):
        earlier_page_end_ms(0)


# --- kline weights -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("limit", "weight"),
    [
        *[(1, 1), (98, 1), (99, 1), (100, 2), (101, 2), (499, 2)],
        *[(500, 5), (501, 5), (1000, 5), (1001, 10), (1499, 10), (1500, 10)],
    ],
)
def test_a_klines_request_is_charged_by_the_doc_table(limit: int, weight: int) -> None:
    assert kline_weight(limit) == weight


@pytest.mark.parametrize("bad", [0, -1, 1501, True, 1.0, "499", None])
def test_a_klines_limit_outside_the_endpoint_range_is_refused(bad: Any) -> None:
    with pytest.raises(ValueError, match="limit"):
        kline_weight(bad)


def test_the_page_size_is_the_cheapest_per_bar_and_the_only_one_planned() -> None:
    assert PAGE_LIMIT == 499
    assert KLINE_MAX_LIMIT == 1_500
    assert kline_weight(PAGE_LIMIT) == 2
    assert kline_weight(PAGE_LIMIT + 1) == 5  # 500 would cost 2.5 times as much under the DOC table
    assert pytest.approx(0.00401, abs=1e-5) == 2 / 499  # D1: weight per bar at limit 499
    assert pytest.approx(0.00667, abs=1e-5) == 10 / 1500  # ... against limit 1500
    assert kline_weight(PAGE_LIMIT) * KLINE_MAX_LIMIT < kline_weight(KLINE_MAX_LIMIT) * PAGE_LIMIT


# --- the candle ----------------------------------------------------------------------------------


def test_a_captured_btcusdt_row_makes_a_valid_candle() -> None:
    candles = candles_of("btcusdt_1m")
    first = candles[0]
    assert (first.symbol, first.timeframe, first.kind, first.source) == (
        "BTCUSDT",
        Timeframe.M1,
        CandleKind.TRADE,
        CandleSource.REST,
    )
    assert first.open_time_ms == utc_ms(2026, 10, 9, 23, 42)
    assert first.close_time_ms == first.open_time_ms + 59_999
    assert (first.open, first.high, first.low, first.close) == (
        Decimal("82554.50"),
        Decimal("82556.30"),
        Decimal("82554.40"),
        Decimal("82556.30"),
    )
    assert (first.volume, first.quote_volume, first.trades) == (
        Decimal("4.765"),
        Decimal("393375.93420"),
        276,
    )
    assert first.closed
    with pytest.raises(dataclasses.FrozenInstanceError):
        first.closed = False  # type: ignore[misc]
    assert len(candles) == PAGE_LIMIT


def test_every_captured_page_fits_its_timeframe_grid() -> None:
    """All rows of all captured pages open on the grid and close at open + length - 1."""
    for name in (
        "btcusdt_1m",
        "xauusdt_1h",
        "premium_xauusdt_1h",
        "netusdt_1m_flat",
        "usdbrlusdt_1m_flat",
        "btcusd_perp_1m_coinm",
        "btcusd_260925_1d_expired",
    ):
        case = load_klines(name)
        timeframe = Timeframe(case["interval"])
        for row in case["rows"]:
            assert row[0] % timeframe.milliseconds == 0, (name, row[0])
            assert row[6] == row[0] + timeframe.milliseconds - 1, (name, row[0])


def test_the_captured_daily_bars_open_at_midnight_utc() -> None:
    """dapi BTCUSD_260925 1d (08:14:18): the bars of 2026-09-24 and 2026-09-25 open at 00:00 UTC."""
    candles = candles_of("btcusd_260925_1d_expired")
    assert [c.open_time_ms for c in candles] == [utc_ms(2026, 9, 24), utc_ms(2026, 9, 25)]
    assert all(c.timeframe is Timeframe.D1 for c in candles)
    assert candles[0].close_time_ms == utc_ms(2026, 9, 25) - 1


def test_a_coin_m_candle_carries_contracts_as_volume_and_coin_as_quote_volume() -> None:
    candles = candles_of("btcusd_perp_1m_coinm")
    assert candles[0].symbol == "BTCUSD_PERP"
    assert candles[0].volume == Decimal(1675)  # contracts
    assert candles[0].quote_volume == Decimal("2.02562247")  # coin


def test_a_quiet_minute_is_a_flat_bar_with_zero_volume_and_it_is_carried() -> None:
    """LIVE: every minute has a bar; a quiet one repeats the previous close with volume 0."""
    for name, flat_count in (("netusdt_1m_flat", 11), ("usdbrlusdt_1m_flat", 14)):
        candles = candles_of(name)
        flat = [(before, c) for before, c in pairwise(candles) if c.volume == 0]
        for before, c in flat:
            assert c.open == c.high == c.low == c.close == before.close
            assert c.quote_volume == 0
            assert c.trades == 0
        assert len(flat) + (candles[0].volume == 0) == flat_count
    first = candles_of("netusdt_1m_flat")[0]
    assert (first.open, first.volume, first.trades) == (Decimal("361.88000"), Decimal(0), 0)


def test_a_premium_index_candle_may_have_negative_prices_and_no_other_kind_may() -> None:
    premium = candles_of("premium_xauusdt_1h")
    assert premium[0].kind is CandleKind.PREMIUM
    assert any(c.low < 0 for c in premium)  # LIVE: premium index klines go negative
    negative: dict[str, Any] = {
        "open": Decimal(-1),
        "high": Decimal("-0.5"),
        "low": Decimal(-2),
        "close": Decimal(-1),
    }
    assert make_candle(kind=CandleKind.PREMIUM, **negative).low == Decimal(-2)
    for kind in (CandleKind.TRADE, CandleKind.MARK, CandleKind.INDEX):
        with pytest.raises(ValueError, match="must not be negative"):
            make_candle(kind=kind, **negative)
    with pytest.raises(ValueError, match="volume"):
        make_candle(kind=CandleKind.PREMIUM, volume=Decimal(-1))


def test_a_chinese_symbol_and_zero_numbers_are_carried() -> None:
    zero = Decimal(0)
    candle = make_candle(
        symbol=CHINESE_SYMBOL,
        open=zero,
        high=zero,
        low=zero,
        close=zero,
        volume=zero,
        quote_volume=zero,
        trades=0,
        taker_buy_volume=zero,
        taker_buy_quote_volume=zero,
    )
    assert candle.symbol == CHINESE_SYMBOL
    assert candle.high == 0


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"symbol": ""}, "symbol"),
        ({"symbol": "BTC USDT"}, "symbol"),
        ({"symbol": "BTC\nUSDT"}, "symbol"),
        ({"symbol": "X" * 65}, "symbol"),
        ({"symbol": 1}, "symbol"),
        ({"timeframe": "1m", "close_time_ms": BASE_OPEN_MS + 59_999}, "timeframe"),
        ({"kind": "TRADE"}, "kind"),
        ({"source": "REST"}, "source"),
        ({"closed": 1}, "closed"),
        ({"closed": None}, "closed"),
        ({"open_time_ms": BASE_OPEN_MS + 1, "close_time_ms": BASE_OPEN_MS + 60_000}, "boundary"),
        ({"close_time_ms": BASE_OPEN_MS + 60_000}, "close_time_ms"),
        ({"close_time_ms": BASE_OPEN_MS + 59_998}, "close_time_ms"),
        ({"open_time_ms": -60_000, "close_time_ms": -1}, "open_time_ms"),
        ({"open_time_ms": True}, "open_time_ms"),
        ({"open_time_ms": float(BASE_OPEN_MS)}, "open_time_ms"),
        ({"trades": -1}, "trades"),
        ({"trades": True}, "trades"),
        ({"trades": 1.0}, "trades"),
        ({"open": 100.0}, "open"),
        ({"high": Decimal("NaN")}, "high"),
        ({"low": Decimal("Infinity")}, "low"),
        ({"close": Decimal("-0.5")}, "close"),
        ({"open": Decimal("1" * 41)}, "open"),
        ({"close": Decimal("1E+31")}, "close"),
        ({"volume": Decimal("-0.001")}, "volume"),
        ({"quote_volume": Decimal("NaN")}, "quote_volume"),
        ({"taker_buy_volume": Decimal(-1)}, "taker_buy_volume"),
        ({"taker_buy_quote_volume": 1}, "taker_buy_quote_volume"),
        ({"low": Decimal("100.6")}, "not consistent"),  # low above the close
        ({"low": Decimal("100.1")}, "not consistent"),  # low above the open
        ({"high": Decimal("99.9")}, "not consistent"),  # high below the open
        ({"high": Decimal("100.4")}, "not consistent"),  # high below the close
    ],
)
def test_a_candle_that_no_exchange_could_send_is_refused(
    overrides: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        make_candle(**overrides)


def test_prices_that_touch_the_range_are_consistent() -> None:
    candle = make_candle(open=Decimal(100), close=Decimal(100), high=Decimal(100), low=Decimal(100))
    assert candle.open == candle.high == candle.low == candle.close
    edge = make_candle(low=Decimal("99.9"), open=Decimal("99.9"), high=Decimal(101))
    assert edge.low == edge.open


def test_a_candle_is_built_from_a_parsed_bar_and_checks_the_bar_against_the_timeframe() -> None:
    row = load_klines("btcusdt_1m")["rows"][5]
    bar = bar_of_row(row)
    candle = Candle.from_bar(
        symbol=TEST_SYMBOL,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.STREAM,
        bar=bar,
        closed=True,
    )
    assert (candle.open_time_ms, candle.close_time_ms, candle.trades) == (row[0], row[6], row[8])
    assert (candle.volume, candle.taker_buy_quote_volume) == (Decimal(row[5]), Decimal(row[10]))
    assert candle.source is CandleSource.STREAM
    with pytest.raises(ValueError, match=r"boundary|close_time_ms"):
        Candle.from_bar(
            symbol=TEST_SYMBOL,
            timeframe=Timeframe.M5,
            kind=CandleKind.TRADE,
            source=CandleSource.STREAM,
            bar=bar,
            closed=True,
        )


@pytest.mark.parametrize("closed", [True, False])
def test_a_bar_keeps_the_closed_flag_it_is_built_with(closed: bool) -> None:
    """A stream bar with ``x`` false is a forming candle: it must never become a closed one (that
    would open a look-ahead path), and nothing downstream may treat it as a series member."""
    bar = bar_of_row(load_klines("btcusdt_1m")["rows"][5])
    candle = Candle.from_bar(
        symbol=TEST_SYMBOL,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.STREAM,
        bar=bar,
        closed=closed,
    )
    assert candle.closed is closed
    assert candle.to_record()["closed"] == int(closed)
    if closed:
        assert merge([], [candle]).candles == (candle,)
    else:
        with pytest.raises(ValueError, match="only closed"):
            merge([], [candle])


# Every timeframe above 1m has a grid that is coarser than the minute: a bar that opens a whole
# minute off its grid is aligned to the minute (so it passes a 1m check) but it is not a bar of the
# timeframe, and the stream and REST parsers count it as malformed through this refusal.
GRID_MIDNIGHT_MS = utc_ms(2026, 10, 10)
COARSE_TIMEFRAMES = [timeframe for timeframe in Timeframe if timeframe is not Timeframe.M1]


@pytest.mark.parametrize("timeframe", COARSE_TIMEFRAMES, ids=lambda t: t.value)
def test_a_bar_that_opens_a_minute_off_the_grid_is_refused_whatever_the_timeframe(
    timeframe: Timeframe,
) -> None:
    on_grid = GRID_MIDNIGHT_MS + timeframe.milliseconds  # a later bucket, still on the grid
    assert make_candle(timeframe=timeframe, open_time_ms=on_grid).open_time_ms == on_grid
    for offset in (MINUTE_MS, timeframe.milliseconds - MINUTE_MS):
        off_grid = GRID_MIDNIGHT_MS + offset
        assert off_grid % MINUTE_MS == 0
        assert off_grid % timeframe.milliseconds != 0
        with pytest.raises(ValueError, match="bucket boundary"):
            make_candle(timeframe=timeframe, open_time_ms=off_grid)


def test_the_record_is_canonical_flat_and_text_or_int_only() -> None:
    plain = make_candle(open=Decimal("100.0"), volume=Decimal("10.000"))
    same = make_candle(open=Decimal(100), volume=Decimal(10))
    assert plain.to_record() == same.to_record()
    record = plain.to_record()
    assert list(record) == sorted(record)
    assert all(type(value) in {str, int} for value in record.values())
    assert record["kind"] == "candle"
    assert record["candle_kind"] == "TRADE"
    assert record["timeframe"] == "1m"
    assert record["source"] == "REST"
    assert record["open"] == "100"
    assert record["volume"] == "10"
    assert record["closed"] == 1
    assert make_candle(closed=False).to_record()["closed"] == 0
    negative = make_candle(
        kind=CandleKind.PREMIUM,
        open=Decimal("-0.00010"),
        high=Decimal(0),
        low=Decimal("-0.0002"),
        close=Decimal("-0.0001"),
    )
    assert negative.to_record()["open"] == "-0.0001"
    assert negative.to_record()["high"] == "0"


# --- aggregation ---------------------------------------------------------------------------------


FIVE_BARS = [
    # open, high, low, close, volume, quote volume, trades, taker volume, taker quote volume
    ("100", "105", "99", "102", "1.5", "150", 3, "0.5", "50"),
    ("102", "110", "101", "103", "2.5", "250", 4, "1", "100"),
    ("103", "104", "95", "96", "3", "300", 5, "1.5", "150"),
    ("96", "97", "96", "97", "0", "0", 0, "0", "0"),
    ("97", "100", "96", "99", "4", "400", 6, "2", "200"),
]


def five_minute_bars(first_open_ms: int, **overrides: Any) -> list[Candle]:
    bars: list[Candle] = []
    for index, (o, h, low, c, v, q, t, bv, bq) in enumerate(FIVE_BARS):
        bars.append(
            make_candle(
                open_time_ms=first_open_ms + index * MINUTE_MS,
                open=Decimal(o),
                high=Decimal(h),
                low=Decimal(low),
                close=Decimal(c),
                volume=Decimal(v),
                quote_volume=Decimal(q),
                trades=t,
                taker_buy_volume=Decimal(bv),
                taker_buy_quote_volume=Decimal(bq),
                **overrides,
            )
        )
    return bars


FIVE_MINUTE_OPEN = utc_ms(2026, 10, 10, 8, 5)


def test_a_complete_bucket_is_aggregated_exactly() -> None:
    result = aggregate_candles(five_minute_bars(FIVE_MINUTE_OPEN), Timeframe.M5)
    assert result.partial == ()
    assert result.is_complete
    (candle,) = result.candles
    assert candle == Candle(
        symbol=TEST_SYMBOL,
        timeframe=Timeframe.M5,
        kind=CandleKind.TRADE,
        source=CandleSource.AGGREGATED,
        open_time_ms=FIVE_MINUTE_OPEN,
        close_time_ms=FIVE_MINUTE_OPEN + 299_999,
        open=Decimal(100),  # the first bar's open
        high=Decimal(110),  # the extreme, from the second bar
        low=Decimal(95),  # the extreme, from the third bar
        close=Decimal(99),  # the last bar's close
        volume=Decimal(11),
        quote_volume=Decimal(1100),
        trades=18,
        taker_buy_volume=Decimal(5),
        taker_buy_quote_volume=Decimal(500),
        closed=True,
    )


def test_the_order_and_the_source_of_the_input_do_not_change_the_aggregate() -> None:
    bars = five_minute_bars(FIVE_MINUTE_OPEN)
    expected = aggregate_candles(bars, Timeframe.M5)
    shuffled = list(bars)
    random.Random(7).shuffle(shuffled)  # noqa: S311 - a fixed shuffle for a test, not a secret
    assert aggregate_candles(shuffled, Timeframe.M5) == expected
    mixed = [dataclasses.replace(bar, source=CandleSource.STREAM) for bar in bars[:2]] + bars[2:]
    assert aggregate_candles(mixed, Timeframe.M5) == expected  # the result is AGGREGATED anyway
    assert aggregate_candles(iter(bars), Timeframe.M5) == expected


def test_a_bucket_with_a_hole_is_flagged_and_never_closed() -> None:
    bars = five_minute_bars(FIVE_MINUTE_OPEN)
    del bars[2]
    result = aggregate_candles(bars, Timeframe.M5)
    assert result.candles == ()
    assert not result.is_complete
    assert result.partial == (
        PartialBucket(
            timeframe=Timeframe.M5,
            open_time_ms=FIVE_MINUTE_OPEN,
            close_time_ms=FIVE_MINUTE_OPEN + 299_999,
            present=4,
            expected=5,
            missing_open_ms=(FIVE_MINUTE_OPEN + 2 * MINUTE_MS,),
        ),
    )


def test_a_forming_minute_does_not_close_its_bucket() -> None:
    bars = five_minute_bars(FIVE_MINUTE_OPEN)
    bars[4] = dataclasses.replace(bars[4], closed=False)
    result = aggregate_candles(bars, Timeframe.M5)
    assert result.candles == ()
    assert result.partial[0].present == 4
    assert result.partial[0].missing_open_ms == (FIVE_MINUTE_OPEN + 4 * MINUTE_MS,)


def test_a_bucket_of_only_forming_minutes_is_partial_with_nothing_present() -> None:
    result = aggregate_candles([make_candle(closed=False)], Timeframe.M3)
    assert result.candles == ()
    assert result.partial[0].present == 0
    assert len(result.partial[0].missing_open_ms) == 3


def test_complete_and_partial_buckets_come_out_oldest_first() -> None:
    start = FIVE_MINUTE_OPEN - 2 * MINUTE_MS  # 08:03: the first bucket is cut short
    bars = minute_candles(start, 2 + 5 + 3)  # 08:03-08:04, 08:05-08:09, 08:10-08:12
    result = aggregate_candles(reversed(bars), Timeframe.M5)
    assert [c.open_time_ms for c in result.candles] == [FIVE_MINUTE_OPEN]
    assert [(p.open_time_ms, p.present) for p in result.partial] == [
        (FIVE_MINUTE_OPEN - 5 * MINUTE_MS, 2),
        (FIVE_MINUTE_OPEN + 5 * MINUTE_MS, 3),
    ]
    assert result.partial[0].missing_open_ms == tuple(
        FIVE_MINUTE_OPEN - 5 * MINUTE_MS + i * MINUTE_MS for i in range(3)
    )


@pytest.mark.parametrize("timeframe", [t for t in Timeframe if t is not Timeframe.M1])
def test_every_timeframe_needs_all_of_its_minutes(timeframe: Timeframe) -> None:
    count = timeframe.one_minute_bars
    bucket = bucket_open_ms(utc_ms(2026, 10, 10, 12, 30), timeframe)
    full = minute_candles(bucket, count)
    done = aggregate_candles(full, timeframe)
    assert [c.open_time_ms for c in done.candles] == [bucket]
    assert done.candles[0].close_time_ms == bucket + timeframe.milliseconds - 1
    assert done.candles[0].trades == sum(c.trades for c in full)
    short = aggregate_candles(full[:-1], timeframe)
    assert short.candles == ()
    assert short.partial[0].present == count - 1
    assert short.partial[0].expected == count
    assert short.partial[0].missing_open_ms == (full[-1].open_time_ms,)


def test_the_kind_and_the_symbol_of_the_input_are_kept() -> None:
    marks = minute_candles(FIVE_MINUTE_OPEN, 5, symbol=CHINESE_SYMBOL, kind=CandleKind.MARK)
    (candle,) = aggregate_candles(marks, Timeframe.M5).candles
    assert (candle.symbol, candle.kind) == (CHINESE_SYMBOL, CandleKind.MARK)


def test_quiet_flat_minutes_aggregate_to_a_flat_bar() -> None:
    """The captured NETUSDT flat minutes of 07:50-08:04: two complete 5m bars with no volume."""
    flat = candles_of("netusdt_1m_flat", closed_before_ms=utc_ms(2026, 10, 10, 8, 4, 22))
    result = aggregate_candles(flat, Timeframe.M5)
    assert [c.open_time_ms for c in result.candles] == [
        utc_ms(2026, 10, 10, 7, 50),
        utc_ms(2026, 10, 10, 7, 55),
    ]
    for candle in result.candles:
        assert candle.open == candle.high == candle.low == candle.close == Decimal("361.88000")
        assert candle.volume == 0 == candle.trades
    (forming,) = (
        result.partial
    )  # the bucket of 08:00 holds four closed minutes and the forming 08:04
    assert (forming.open_time_ms, forming.present) == (utc_ms(2026, 10, 10, 8), 4)


def test_sums_are_exact_beyond_the_default_decimal_precision() -> None:
    big = Decimal("10000000000000000000.000000000")  # 29 significant digits: more than 28
    start = utc_ms(2026, 10, 10, 8, 9)  # a 3m boundary
    bars = [
        make_candle(open_time_ms=start + i * MINUTE_MS, volume=big if i == 0 else Decimal("1E-9"))
        for i in range(3)
    ]
    (candle,) = aggregate_candles(bars, Timeframe.M3).candles
    assert candle.volume == Decimal("10000000000000000000.000000002")


def test_one_day_of_captured_minutes_makes_partial_days_and_complete_four_hour_bars() -> None:
    """The captured BTCUSDT page runs 23:42 on 10-09 to the forming 08:00 on 10-10."""
    closed = candles_of("btcusdt_1m", closed_before_ms=FETCH_MS)
    assert sum(c.closed for c in closed) == PAGE_LIMIT - 1
    result = aggregate_candles(closed, Timeframe.H4)
    assert [c.open_time_ms for c in result.candles] == [
        utc_ms(2026, 10, 10),
        utc_ms(2026, 10, 10, 4),
    ]
    assert [(p.open_time_ms, p.present) for p in result.partial] == [
        (utc_ms(2026, 10, 9, 20), 18),
        (utc_ms(2026, 10, 10, 8), 0),
    ]
    day = aggregate_candles(closed, Timeframe.D1)
    assert day.candles == ()
    assert [(p.open_time_ms, p.present) for p in day.partial] == [
        (utc_ms(2026, 10, 9), 18),
        (utc_ms(2026, 10, 10), 480),
    ]


def test_captured_minutes_aggregate_to_the_direct_computation() -> None:
    """Each closed 15m and 1h bucket equals a plain recomputation from the raw rows."""
    rows = [r for r in load_klines("btcusdt_1m")["rows"] if r[6] < FETCH_MS]
    candles = candles_of("btcusdt_1m", closed_before_ms=FETCH_MS)
    for timeframe in (Timeframe.M15, Timeframe.H1):
        length = timeframe.milliseconds
        result = aggregate_candles(candles, timeframe)
        assert result.candles
        for candle in result.candles:
            group = [r for r in rows if candle.open_time_ms <= r[0] < candle.open_time_ms + length]
            assert len(group) == timeframe.one_minute_bars
            assert candle.open == Decimal(group[0][1])
            assert candle.close == Decimal(group[-1][4])
            assert candle.high == max(Decimal(r[2]) for r in group)
            assert candle.low == min(Decimal(r[3]) for r in group)
            assert candle.volume == sum((Decimal(r[5]) for r in group), Decimal(0))
            assert candle.quote_volume == sum((Decimal(r[7]) for r in group), Decimal(0))
            assert candle.trades == sum(r[8] for r in group)
            assert candle.taker_buy_volume == sum((Decimal(r[9]) for r in group), Decimal(0))


def test_aggregation_refuses_what_it_cannot_aggregate() -> None:
    bars = minute_candles(FIVE_MINUTE_OPEN, 5)
    with pytest.raises(ValueError, match="coarser than 1m"):
        aggregate_candles(bars, Timeframe.M1)
    with pytest.raises(TypeError, match="Timeframe"):
        aggregate_candles(bars, "5m")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="only 1m"):
        aggregate_candles(
            [make_candle(timeframe=Timeframe.M5, open_time_ms=FIVE_MINUTE_OPEN)], Timeframe.H1
        )
    with pytest.raises(ValueError, match="different symbols or kinds"):
        aggregate_candles(
            [bars[0], make_candle(symbol="ETHUSDT", open_time_ms=bars[1].open_time_ms)],
            Timeframe.M5,
        )
    with pytest.raises(ValueError, match="different symbols or kinds"):
        aggregate_candles(
            [bars[0], make_candle(kind=CandleKind.MARK, open_time_ms=bars[1].open_time_ms)],
            Timeframe.M5,
        )
    with pytest.raises(ValueError, match="same open time"):
        aggregate_candles([bars[0], bars[0]], Timeframe.M5)


def test_nothing_in_gives_nothing_out() -> None:
    assert aggregate_candles([], Timeframe.H1) == aggregate_candles(iter(()), Timeframe.D1)
    assert aggregate_candles([], Timeframe.H1).candles == ()
    assert aggregate_candles([], Timeframe.H1).is_complete


# --- merging -------------------------------------------------------------------------------------


def series(
    count: int, source: CandleSource = CandleSource.STREAM, **overrides: Any
) -> list[Candle]:
    return [
        make_candle(open_time_ms=minute_open(i), source=source, **overrides) for i in range(count)
    ]


def merge(existing: list[Candle], incoming: list[Candle], **overrides: Any) -> Any:
    arguments: dict[str, Any] = {"tick_size": TICK, "volume_tolerance": TOLERANCE}
    arguments.update(overrides)
    return merge_candles(existing, incoming, **arguments)


def test_new_bars_are_added_in_open_time_order() -> None:
    bars = series(4, CandleSource.REST)
    result = merge([bars[2]], [bars[3], bars[0], bars[1]])
    assert result.candles == tuple(bars)
    assert result.added == (bars[3], bars[0], bars[1])
    assert (result.replaced, result.unchanged, result.refused) == ((), 0, 0)


def test_merging_twice_is_merging_once() -> None:
    held = series(5, CandleSource.STREAM)
    rest = [
        dataclasses.replace(b, source=CandleSource.REST, close=Decimal("100.9")) for b in held[1:4]
    ]
    rest.append(make_candle(open_time_ms=minute_open(7), source=CandleSource.REST))
    once = merge(held, rest)
    twice = merge(list(once.candles), rest)
    assert twice.candles == once.candles
    assert (twice.added, twice.replaced) == ((), ())
    assert twice.unchanged == len(rest)
    assert merge(list(twice.candles), rest).candles == once.candles


def test_a_rest_bar_replaces_a_stream_bar_that_differs_beyond_the_tick() -> None:
    stream = make_candle(source=CandleSource.STREAM, close=Decimal("100.5"))
    rest = make_candle(source=CandleSource.REST, close=Decimal("100.7"))  # two ticks apart
    result = merge([stream], [rest])
    assert result.candles == (rest,)
    assert result.replaced == (Replacement(previous=stream, current=rest),)
    assert (result.added, result.unchanged, result.refused) == ((), 0, 0)


@pytest.mark.parametrize(
    ("field", "one_tick", "beyond"),
    [
        ("open", "100.6", "100.6001"),
        ("high", "101.1", "101.1001"),
        ("low", "98.9", "98.8999"),
        ("close", "100.4", "100.3999"),
    ],
)
def test_each_of_the_four_prices_decides_alone(field: str, one_tick: str, beyond: str) -> None:
    """One tick (0.1) apart on a single price is the same bar; a hair more is a different one."""
    base = {
        "open": Decimal("100.5"),
        "high": Decimal("101.0"),
        "low": Decimal("99.0"),
        "close": Decimal("100.5"),
    }
    stream = make_candle(source=CandleSource.STREAM, **base)
    same = make_candle(source=CandleSource.REST, **{**base, field: Decimal(one_tick)})
    more = make_candle(source=CandleSource.REST, **{**base, field: Decimal(beyond)})
    assert not candles_differ(stream, same, tick_size=TICK, volume_tolerance=TOLERANCE)
    assert not candles_differ(same, stream, tick_size=TICK, volume_tolerance=TOLERANCE)
    assert candles_differ(stream, more, tick_size=TICK, volume_tolerance=TOLERANCE)
    assert candles_differ(more, stream, tick_size=TICK, volume_tolerance=TOLERANCE)
    assert merge([stream], [same]).replaced == ()
    assert merge([stream], [more]).replaced == (Replacement(previous=stream, current=more),)


def test_the_tolerance_on_volume_is_a_fraction_of_the_larger_volume() -> None:
    held = make_candle(source=CandleSource.STREAM, volume=Decimal(10))
    for volume, differs in ((Decimal(20), False), (Decimal("20.1"), True)):
        other = make_candle(source=CandleSource.REST, volume=volume)
        # tolerance 0.5 of the larger volume: |10 - 20| = 0.5 x 20 is the edge, the same bar
        assert (
            candles_differ(held, other, tick_size=TICK, volume_tolerance=Decimal("0.5")) is differs
        )
        assert (
            candles_differ(other, held, tick_size=TICK, volume_tolerance=Decimal("0.5")) is differs
        )
    near = make_candle(source=CandleSource.REST, volume=Decimal("10.010"))
    far = make_candle(source=CandleSource.REST, volume=Decimal("10.011"))
    assert not candles_differ(
        held, near, tick_size=TICK, volume_tolerance=TOLERANCE
    )  # 0.010 <= 0.010010
    assert candles_differ(held, far, tick_size=TICK, volume_tolerance=TOLERANCE)  # 0.011 > 0.010011
    zero = make_candle(volume=Decimal(0))
    assert not candles_differ(
        zero, make_candle(volume=Decimal("0.000")), tick_size=TICK, volume_tolerance=TOLERANCE
    )
    assert candles_differ(
        zero, make_candle(volume=Decimal("0.001")), tick_size=TICK, volume_tolerance=TOLERANCE
    )


def test_trades_and_quote_volume_do_not_decide() -> None:
    held = make_candle(source=CandleSource.STREAM)
    other = make_candle(source=CandleSource.REST, trades=999, quote_volume=Decimal(5))
    assert not candles_differ(held, other, tick_size=TICK, volume_tolerance=TOLERANCE)


def test_an_equal_bar_replaces_nothing_whatever_its_source() -> None:
    stream = make_candle(source=CandleSource.STREAM)
    rest = dataclasses.replace(stream, source=CandleSource.REST)
    result = merge([stream], [rest])
    assert result.candles == (stream,)  # the held STREAM bar stays: no churn on a confirmation
    assert (result.added, result.replaced, result.unchanged, result.refused) == ((), (), 1, 0)


def test_a_stream_bar_cannot_replace_a_rest_bar() -> None:
    rest = make_candle(source=CandleSource.REST)
    stream = make_candle(source=CandleSource.STREAM, close=Decimal("100.9"))
    result = merge([rest], [stream])
    assert result.candles == (rest,)
    assert (result.replaced, result.unchanged, result.refused) == ((), 0, 1)


def test_the_authority_order_is_rest_then_stream_then_aggregated() -> None:
    assert [
        s.authority for s in (CandleSource.REST, CandleSource.STREAM, CandleSource.AGGREGATED)
    ] == [3, 2, 1]
    far = {"close": Decimal("100.9")}
    for held_source, incoming_source, wins in (
        (CandleSource.AGGREGATED, CandleSource.STREAM, True),
        (CandleSource.AGGREGATED, CandleSource.REST, True),
        (CandleSource.STREAM, CandleSource.REST, True),
        (CandleSource.STREAM, CandleSource.AGGREGATED, False),
        (CandleSource.REST, CandleSource.AGGREGATED, False),
        (CandleSource.REST, CandleSource.STREAM, False),
        (CandleSource.REST, CandleSource.REST, True),  # the same authority: the later reading wins
        (CandleSource.STREAM, CandleSource.STREAM, True),
    ):
        held = make_candle(source=held_source)
        incoming = make_candle(source=incoming_source, **far)
        result = merge([held], [incoming])
        assert result.candles == ((incoming,) if wins else (held,)), (held_source, incoming_source)
        assert len(result.replaced) == int(wins)
        assert result.refused == int(not wins)


def test_a_series_keeps_its_untouched_bars_and_counts_each_outcome() -> None:
    held = series(6, CandleSource.STREAM)
    incoming = [
        dataclasses.replace(held[0], source=CandleSource.REST),  # equal
        dataclasses.replace(held[1], source=CandleSource.REST, close=Decimal("100.9")),  # differs
        dataclasses.replace(
            held[2], source=CandleSource.AGGREGATED, close=Decimal("100.9")
        ),  # refused
        make_candle(open_time_ms=minute_open(9), source=CandleSource.REST),  # new
    ]
    result = merge(held, incoming)
    assert [c.open_time_ms for c in result.candles] == [
        minute_open(i) for i in (0, 1, 2, 3, 4, 5, 9)
    ]
    assert result.candles[1] == incoming[1]
    assert result.candles[2] == held[2]
    assert result.candles[3:6] == tuple(held[3:])
    assert (len(result.added), len(result.replaced), result.unchanged, result.refused) == (
        1,
        1,
        1,
        1,
    )


def test_merging_refuses_what_is_not_a_clean_closed_series() -> None:
    bar = make_candle()
    with pytest.raises(ValueError, match="only closed"):
        merge([], [make_candle(closed=False)])
    with pytest.raises(ValueError, match="only closed"):
        merge([make_candle(closed=False)], [])
    for other in (
        make_candle(symbol="ETHUSDT", open_time_ms=minute_open(1)),
        make_candle(kind=CandleKind.MARK, open_time_ms=minute_open(1)),
        make_candle(
            timeframe=Timeframe.M5,
            open_time_ms=bucket_open_ms(BASE_OPEN_MS, Timeframe.M5) + 300_000,
        ),
    ):
        with pytest.raises(ValueError, match="different series"):
            merge([bar], [other])
        with pytest.raises(ValueError, match="different series"):
            merge([], [bar, other])
    with pytest.raises(ValueError, match="same open time"):
        merge([bar, bar], [])
    with pytest.raises(ValueError, match="same open time"):
        merge([], [bar, dataclasses.replace(bar, source=CandleSource.STREAM)])


@pytest.mark.parametrize(
    "tick", [Decimal(0), Decimal("-0.1"), Decimal("NaN"), Decimal("Infinity"), 0.1]
)
def test_a_bad_tick_size_is_refused(tick: Any) -> None:
    with pytest.raises(ValueError, match="tick_size"):
        merge([], [], tick_size=tick)


@pytest.mark.parametrize(
    "tolerance", [Decimal("-0.001"), Decimal(1), Decimal("NaN"), Decimal("Infinity"), 0.001]
)
def test_a_bad_volume_tolerance_is_refused(tolerance: Any) -> None:
    with pytest.raises(ValueError, match="volume_tolerance"):
        merge([], [], volume_tolerance=tolerance)
    assert merge([], [], volume_tolerance=Decimal(0)).candles == ()


def test_the_captured_page_merged_with_itself_changes_nothing() -> None:
    stream = candles_of("btcusdt_1m", source=CandleSource.STREAM, closed_before_ms=FETCH_MS)
    closed = [c for c in stream if c.closed]
    rest = [dataclasses.replace(c, source=CandleSource.REST) for c in closed]
    result = merge(closed, rest, tick_size=Decimal("0.1"))
    assert result.candles == tuple(closed)
    assert (result.added, result.replaced, result.unchanged) == ((), (), len(closed))


# --- gaps ----------------------------------------------------------------------------------------


def bars_at(*positions: int, timeframe: Timeframe = Timeframe.M1) -> list[Candle]:
    base = bucket_open_ms(BASE_OPEN_MS, timeframe)
    return [
        make_candle(open_time_ms=base + p * timeframe.milliseconds, timeframe=timeframe)
        for p in positions
    ]


def gap(first: int, last: int, timeframe: Timeframe = Timeframe.M1) -> CandleGap:
    base = bucket_open_ms(BASE_OPEN_MS, timeframe)
    length = timeframe.milliseconds
    return CandleGap(base + first * length, base + last * length, last - first + 1)


def test_a_contiguous_series_has_no_gap() -> None:
    assert find_gaps(bars_at(0, 1, 2, 3), Timeframe.M1) == ()
    assert find_gaps(bars_at(4), Timeframe.M1) == ()
    assert find_gaps([], Timeframe.M1) == ()


def test_the_captured_page_is_contiguous_and_a_removed_minute_is_a_gap() -> None:
    candles = candles_of("btcusdt_1m")
    assert find_gaps(candles, Timeframe.M1) == ()
    assert find_gaps(candles_of("xauusdt_1h"), Timeframe.H1) == ()
    removed = candles[:100] + candles[102:]
    assert find_gaps(removed, Timeframe.M1) == (
        CandleGap(candles[100].open_time_ms, candles[101].open_time_ms, 2),
    )


def test_holes_between_bars_are_reported_as_runs() -> None:
    assert find_gaps(bars_at(0, 2, 3, 7, 8, 9, 11), Timeframe.M1) == (
        gap(1, 1),
        gap(4, 6),
        gap(10, 10),
    )
    assert find_gaps(bars_at(0, 2, timeframe=Timeframe.H4), Timeframe.H4) == (
        gap(1, 1, Timeframe.H4),
    )


def test_bounds_make_a_missing_start_or_end_a_gap_too() -> None:
    base = bucket_open_ms(BASE_OPEN_MS, Timeframe.M1)
    series_ = bars_at(2, 3, 4)
    assert find_gaps(series_, Timeframe.M1, first_open_ms=base) == (gap(0, 1),)
    assert find_gaps(series_, Timeframe.M1, last_open_ms=base + 7 * MINUTE_MS) == (gap(5, 7),)
    assert find_gaps(
        series_, Timeframe.M1, first_open_ms=base, last_open_ms=base + 6 * MINUTE_MS
    ) == (gap(0, 1), gap(5, 6))
    # bars outside the span are ignored: bar 2 is skipped, 3 and 4 count
    assert (
        find_gaps(
            series_,
            Timeframe.M1,
            first_open_ms=base + 3 * MINUTE_MS,
            last_open_ms=base + 4 * MINUTE_MS,
        )
        == ()
    )
    assert find_gaps(
        series_, Timeframe.M1, first_open_ms=base + 3 * MINUTE_MS, last_open_ms=base + 5 * MINUTE_MS
    ) == (gap(5, 5),)


def test_an_empty_series_is_one_gap_only_when_the_span_is_given() -> None:
    base = bucket_open_ms(BASE_OPEN_MS, Timeframe.M1)
    assert find_gaps([], Timeframe.M1, first_open_ms=base) == ()
    assert find_gaps([], Timeframe.M1, last_open_ms=base) == ()
    assert find_gaps([], Timeframe.M1, first_open_ms=base, last_open_ms=base + 4 * MINUTE_MS) == (
        gap(0, 4),
    )


def test_a_series_that_is_not_a_clean_ascending_series_is_refused() -> None:
    bars = bars_at(0, 1, 2)
    base = bucket_open_ms(BASE_OPEN_MS, Timeframe.M1)
    with pytest.raises(ValueError, match="ascending"):
        find_gaps([bars[1], bars[0]], Timeframe.M1)
    with pytest.raises(ValueError, match="ascending"):
        find_gaps([bars[0], bars[0]], Timeframe.M1)
    with pytest.raises(ValueError, match="another timeframe"):
        find_gaps(bars, Timeframe.M5)
    with pytest.raises(ValueError, match="bucket boundary"):
        find_gaps(bars, Timeframe.M1, first_open_ms=base + 1)
    with pytest.raises(ValueError, match="bucket boundary"):
        find_gaps(bars, Timeframe.M1, last_open_ms=base + 1)
    with pytest.raises(ValueError, match="after last_open_ms"):
        find_gaps(bars, Timeframe.M1, first_open_ms=base + 5 * MINUTE_MS, last_open_ms=base)
    with pytest.raises(TypeError, match="Timeframe"):
        find_gaps(bars, "1m")  # type: ignore[arg-type]


# --- the history plan ----------------------------------------------------------------------------

NOW_MS = utc_ms(2026, 10, 10, 8, 10, 31) + 865
"""08:10:31.865 UTC: inside the 08:10 minute, the 08:00 quarter hour and the 08:00 half hour."""
NEWEST_CLOSE_AT_NOW = {
    # close time of the newest bar that is closed at 08:10:31.865 UTC (oracle: wall-clock times)
    Timeframe.M1: utc_ms(2026, 10, 10, 8, 9, 59) + 999,
    Timeframe.M3: utc_ms(2026, 10, 10, 8, 8, 59) + 999,
    Timeframe.M5: utc_ms(2026, 10, 10, 8, 9, 59) + 999,
    Timeframe.M15: utc_ms(2026, 10, 10, 7, 59, 59) + 999,
    Timeframe.M30: utc_ms(2026, 10, 10, 7, 59, 59) + 999,
    Timeframe.H1: utc_ms(2026, 10, 10, 7, 59, 59) + 999,
    Timeframe.H4: utc_ms(2026, 10, 10, 7, 59, 59) + 999,
    Timeframe.D1: utc_ms(2026, 10, 9, 23, 59, 59) + 999,
}


def end_of(page: PageRequest) -> int:
    assert page.end_ms is not None
    return page.end_ms


def symbols(count: int) -> tuple[str, ...]:
    return tuple(f"SYM{index:04d}USDT" for index in range(count))


def test_the_constants_of_the_plan_are_the_decided_ones() -> None:
    assert PAGE_LIMIT == 499
    assert MAX_PAGES_PER_SERIES == 200
    assert MAX_PLAN_PAGES == 100_000
    assert [s.value for s in HistoryScope] == ["watch", "universe", "universe-full"]
    assert SCOPE_TIMEFRAMES[HistoryScope.WATCH] == TIMEFRAMES
    assert SCOPE_TIMEFRAMES[HistoryScope.UNIVERSE_FULL] == TIMEFRAMES
    assert SCOPE_TIMEFRAMES[HistoryScope.UNIVERSE] == (Timeframe.H1, Timeframe.H4, Timeframe.D1)
    with pytest.raises(TypeError):
        SCOPE_TIMEFRAMES[HistoryScope.WATCH] = ()  # type: ignore[index]


def test_one_symbol_at_eight_frames_is_sixteen_weight() -> None:
    plan = plan_history([tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])], NOW_MS)
    assert len(plan.pages) == 8
    assert plan.total_weight == 16
    assert dict(plan.per_symbol_weight) == {"BTCUSDT": 16}
    assert plan.series_count == 8
    assert all(page.limit == PAGE_LIMIT and page.weight == 2 for page in plan.pages)
    assert [page.timeframe for page in plan.pages] == list(TIMEFRAMES)
    assert all(page.page_index == 0 for page in plan.pages)


def test_the_universe_costs_the_planned_weight_and_time() -> None:
    """819 TRADING symbols (789 USD-M + 30 COIN-M, LIVE 08:10 UTC): the figures of plan task T6."""
    names = symbols(UNIVERSE_SYMBOLS)
    full = plan_history([tier_for_scope(HistoryScope.UNIVERSE_FULL, names)], NOW_MS)
    assert full.total_weight == 13_104
    assert full.seconds_at(600) == 1_311  # 21.84 minutes at 600 weight a minute, rounded up
    assert set(full.per_symbol_weight.values()) == {16}
    universe = plan_history([tier_for_scope(HistoryScope.UNIVERSE, names)], NOW_MS)
    assert universe.total_weight == 4_914
    assert universe.seconds_at(600) == 492  # 8.19 minutes
    assert set(universe.per_symbol_weight.values()) == {6}
    assert len(universe.pages) == UNIVERSE_SYMBOLS * 3
    assert universe.total_weight == sum(page.weight for page in universe.pages)


def test_the_first_page_of_a_series_ends_with_the_newest_closed_bar() -> None:
    plan = plan_history([tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])], NOW_MS)
    assert {page.timeframe: page.end_ms for page in plan.pages} == NEWEST_CLOSE_AT_NOW


def test_the_uncertainty_of_the_clock_holds_the_newest_bar_back() -> None:
    boundary = utc_ms(2026, 10, 10, 8, 10) + 100  # 100 ms after 08:10:00
    tier = tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])
    sure = {p.timeframe: p.end_ms for p in plan_history([tier], boundary).pages}
    unsure = {
        p.timeframe: p.end_ms for p in plan_history([tier], boundary, uncertainty_ms=147).pages
    }
    assert sure[Timeframe.M1] == utc_ms(2026, 10, 10, 8, 9, 59) + 999
    assert unsure[Timeframe.M1] == utc_ms(2026, 10, 10, 8, 8, 59) + 999  # 08:09 closed 100 ms ago
    assert sure[Timeframe.M5] == utc_ms(2026, 10, 10, 8, 9, 59) + 999
    assert unsure[Timeframe.M5] == utc_ms(2026, 10, 10, 8, 4, 59) + 999
    assert sure[Timeframe.D1] == unsure[Timeframe.D1]


def test_pages_tile_the_history_without_overlap_or_hole() -> None:
    tier = HistoryTier("deep", ("BTCUSDT",), tuple(HistoryFrame(t, 4) for t in TIMEFRAMES))
    plan = plan_history([tier], NOW_MS)
    for timeframe in TIMEFRAMES:
        pages = [p for p in plan.pages if p.timeframe is timeframe]
        assert [p.page_index for p in pages] == [0, 1, 2, 3]
        length = timeframe.milliseconds
        for newer, older in pairwise(pages):
            first_open_of_newer = end_of(newer) + 1 - PAGE_LIMIT * length
            assert end_of(older) == earlier_page_end_ms(first_open_of_newer)
        assert end_of(pages[0]) == NEWEST_CLOSE_AT_NOW[timeframe]
        assert (end_of(pages[0]) + 1) % length == 0  # every page ends where a bar ends


def test_thirty_days_of_fifteen_minute_bars_are_six_pages_and_twelve_weight() -> None:
    assert bars_for_days(Timeframe.M15, 30) == 2_880
    assert pages_for_days(Timeframe.M15, 30) == 6
    plan = plan_history(
        [HistoryTier("mi", ("BTCUSDT",), (frame_for_days(Timeframe.M15, 30),))], NOW_MS
    )
    assert (len(plan.pages), plan.total_weight) == (6, 12)
    assert [p.page_index for p in plan.pages] == [0, 1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    ("timeframe", "days", "bars", "pages"),
    [
        (Timeframe.M1, 30, 43_200, 87),
        (Timeframe.M1, 1, 1_440, 3),
        (Timeframe.H1, 30, 720, 2),
        (Timeframe.H4, 30, 180, 1),
        (Timeframe.D1, 30, 30, 1),
        (Timeframe.D1, 499, 499, 1),
        (Timeframe.D1, 500, 500, 2),  # one bar more than a page: a page limit of 500 would say 1
        (Timeframe.M30, 10, 480, 1),
        (Timeframe.M30, 11, 528, 2),
    ],
)
def test_the_pages_that_cover_a_number_of_days(
    timeframe: Timeframe, days: int, bars: int, pages: int
) -> None:
    assert bars_for_days(timeframe, days) == bars
    assert pages_for_days(timeframe, days) == pages
    assert frame_for_days(timeframe, days) == HistoryFrame(timeframe, pages)


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, None])
def test_days_must_be_a_positive_int(bad: Any) -> None:
    with pytest.raises(ValueError, match="days"):
        pages_for_days(Timeframe.H1, bad)


def test_a_symbol_in_two_tiers_is_planned_once_at_the_greatest_depth() -> None:
    watch = HistoryTier(
        "watch",
        ("AAAUSDT", "BBBUSDT"),
        (HistoryFrame(Timeframe.M15, 6), HistoryFrame(Timeframe.H1, 1)),
    )
    universe = HistoryTier(
        "universe",
        ("BBBUSDT", "CCCUSDT"),
        (HistoryFrame(Timeframe.M15, 2), HistoryFrame(Timeframe.H4, 1)),
    )
    plan = plan_history([watch, universe], NOW_MS)
    counts: dict[tuple[str, Timeframe], int] = {}
    for page in plan.pages:
        counts[(page.symbol, page.timeframe)] = counts.get((page.symbol, page.timeframe), 0) + 1
    assert counts == {
        ("AAAUSDT", Timeframe.M15): 6,
        ("AAAUSDT", Timeframe.H1): 1,
        ("BBBUSDT", Timeframe.M15): 6,
        ("BBBUSDT", Timeframe.H1): 1,
        ("BBBUSDT", Timeframe.H4): 1,
        ("CCCUSDT", Timeframe.M15): 2,
        ("CCCUSDT", Timeframe.H4): 1,
    }
    assert dict(plan.per_symbol_weight) == {"AAAUSDT": 14, "BBBUSDT": 16, "CCCUSDT": 6}
    assert plan.total_weight == 36


def test_pages_are_grouped_by_series_and_newest_first() -> None:
    plan = plan_history(
        [
            HistoryTier(
                "t", ("AUSDT", "BUSDT"), (HistoryFrame(Timeframe.H1, 2), HistoryFrame(Timeframe.D1))
            )
        ],
        NOW_MS,
    )
    assert [(p.symbol, p.timeframe, p.page_index) for p in plan.pages] == [
        ("AUSDT", Timeframe.H1, 0),
        ("AUSDT", Timeframe.H1, 1),
        ("AUSDT", Timeframe.D1, 0),
        ("BUSDT", Timeframe.H1, 0),
        ("BUSDT", Timeframe.H1, 1),
        ("BUSDT", Timeframe.D1, 0),
    ]


def test_the_same_inputs_make_the_same_plan() -> None:
    tiers = [
        tier_for_scope(HistoryScope.WATCH, symbols(5)),
        tier_for_scope(HistoryScope.UNIVERSE, symbols(9)),
    ]
    assert plan_history(tiers, NOW_MS) == plan_history(list(tiers), NOW_MS)


def test_an_empty_plan_is_valid_and_costs_nothing() -> None:
    for plan in (
        plan_history([], NOW_MS),
        plan_history(
            [tier_for_scope(HistoryScope.WATCH, [])], NOW_MS
        ),  # book.watch_symbols is empty
    ):
        assert (plan.pages, plan.total_weight, dict(plan.per_symbol_weight)) == ((), 0, {})
        assert plan.series_count == 0
        assert plan.seconds_at(600) == 0


def test_the_per_symbol_weights_are_read_only() -> None:
    plan = plan_history([tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])], NOW_MS)
    with pytest.raises(TypeError):
        plan.per_symbol_weight["ETHUSDT"] = 1  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.total_weight = 0  # type: ignore[misc]


def test_a_plan_whose_totals_do_not_add_up_is_refused() -> None:
    page = PageRequest("BTCUSDT", Timeframe.H1, 1_000_000)
    HistoryPlan((page,), 2, {"BTCUSDT": 2})
    with pytest.raises(ValueError, match="do not add up"):
        HistoryPlan((page,), 3, {"BTCUSDT": 2})
    with pytest.raises(ValueError, match="do not add up"):
        HistoryPlan((page,), 2, {"BTCUSDT": 3})
    with pytest.raises(ValueError, match="do not add up"):
        HistoryPlan((page,), 2, {"ETHUSDT": 2})


def test_a_plan_that_cannot_be_made_is_refused() -> None:
    tier = tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])
    with pytest.raises(ValueError, match="has closed yet"):
        plan_history([tier], 1_000)  # nothing has closed one second after the epoch
    with pytest.raises(ValueError, match="before the epoch"):
        plan_history([tier], 10_000_000)  # 1m bars exist, but 499 of them reach before the epoch
    with pytest.raises(ValueError, match="now_ms"):
        plan_history([tier], -1)
    with pytest.raises(ValueError, match="uncertainty_ms"):
        plan_history([tier], NOW_MS, uncertainty_ms=-1)
    huge = HistoryTier(
        "huge", symbols(MAX_PLAN_PAGES // 8 + 1), tuple(HistoryFrame(t) for t in TIMEFRAMES)
    )
    with pytest.raises(ValueError, match="bound on pages"):
        plan_history([huge], NOW_MS)
    exactly = HistoryTier(
        "full", symbols(MAX_PLAN_PAGES // 8), tuple(HistoryFrame(t) for t in TIMEFRAMES)
    )
    assert len(plan_history([exactly], NOW_MS).pages) == MAX_PLAN_PAGES


def test_a_tier_and_a_request_that_no_plan_would_make_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one frame"):
        HistoryTier("t", ("BTCUSDT",), ())
    with pytest.raises(ValueError, match="twice"):
        HistoryTier("t", ("BTCUSDT",), (HistoryFrame(Timeframe.H1), HistoryFrame(Timeframe.H1, 2)))
    with pytest.raises(ValueError, match="symbol"):
        HistoryTier("t", ("BTC USDT",), (HistoryFrame(Timeframe.H1),))
    for pages in (0, -1, MAX_PAGES_PER_SERIES + 1, True):
        with pytest.raises(ValueError, match="pages"):
            HistoryFrame(Timeframe.H1, pages)
    with pytest.raises(TypeError, match="Timeframe"):
        HistoryFrame("1h")  # type: ignore[arg-type]
    assert HistoryFrame(Timeframe.H1, MAX_PAGES_PER_SERIES).pages == MAX_PAGES_PER_SERIES
    with pytest.raises(ValueError, match="limit"):
        PageRequest("BTCUSDT", Timeframe.H1, None, 500)  # 500 is the limit the tables disagree on
    with pytest.raises(ValueError, match="limit"):
        PageRequest("BTCUSDT", Timeframe.H1, None, 0)
    with pytest.raises(ValueError, match="end_ms"):
        PageRequest("BTCUSDT", Timeframe.H1, -1)
    with pytest.raises(ValueError, match="page_index"):
        PageRequest("BTCUSDT", Timeframe.H1, None, page_index=-1)
    with pytest.raises(ValueError, match="symbol"):
        PageRequest("", Timeframe.H1, None)
    with pytest.raises(TypeError, match="Timeframe"):
        PageRequest("BTCUSDT", "1h", None)  # type: ignore[arg-type]
    newest = PageRequest("BTCUSDT", Timeframe.H1, None)
    assert (newest.limit, newest.weight, newest.page_index) == (PAGE_LIMIT, 2, 0)
    assert PageRequest("BTCUSDT", Timeframe.H1, None, 99).weight == 1


def test_the_scope_tiers_name_their_frames_and_depth() -> None:
    watch = tier_for_scope(HistoryScope.WATCH, iter(["BTCUSDT", "ETHUSDT"]), pages=3)
    assert watch.name == "watch"
    assert watch.symbols == ("BTCUSDT", "ETHUSDT")
    assert watch.frames == tuple(HistoryFrame(t, 3) for t in TIMEFRAMES)
    universe = tier_for_scope(HistoryScope.UNIVERSE, ["BTCUSDT"])
    assert [f.timeframe for f in universe.frames] == [Timeframe.H1, Timeframe.H4, Timeframe.D1]
    assert {f.pages for f in universe.frames} == {1}


def test_the_plan_pace_is_rounded_up_to_whole_seconds() -> None:
    plan = plan_history([tier_for_scope(HistoryScope.WATCH, ["BTCUSDT"])], NOW_MS)  # 16 weight
    assert plan.seconds_at(16) == 60
    assert plan.seconds_at(17) == 57  # 56.47 seconds
    assert plan.seconds_at(1_000_000) == 1
    bad_rates: list[Any] = [0, -5, True, 1.5]
    for bad in bad_rates:
        with pytest.raises(ValueError, match="weight_per_minute"):
            plan.seconds_at(bad)


# --- the module is pure --------------------------------------------------------------------------


def test_the_module_does_no_io_reads_no_clock_and_uses_no_float() -> None:
    imported = imported_modules(MODULE)
    roots = {name.split(".")[0] for name in imported}
    assert not roots & IO_ROOTS
    assert "trader" not in roots
    text = MODULE.read_text(encoding="utf-8")
    assert "now_utc_ns" not in text
    assert "monotonic_ns" not in text
    tree = ast.parse(text)
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert "float" not in names
    assert not [
        n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float)
    ]


def test_c44_a_page_that_starts_exactly_at_the_epoch_is_planned_and_one_before_it_is_not() -> None:
    """Mutant C44 of the A mutation sweep: ``end - step <= -1`` refused the full 499-day history."""
    day = Timeframe.D1.milliseconds
    now_ms = 499 * day + 1_000  # day 498 (the 499th bar since the epoch) has just closed
    tier = HistoryTier("epoch", ("BTCUSDT",), (HistoryFrame(Timeframe.D1, 1),))
    plan = plan_history([tier], now_ms)
    [page] = plan.pages
    assert page.end_ms == 499 * day - 1  # 499 bars end here and begin exactly at 0
    deeper = HistoryTier("epoch", ("BTCUSDT",), (HistoryFrame(Timeframe.D1, 2),))
    with pytest.raises(ValueError, match="before the epoch"):
        plan_history([deeper], now_ms)
