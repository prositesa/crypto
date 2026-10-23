"""The Bybit market parsers (task MV7 ``parse_market.py``) on CAPTURED answers (``data``).

A test that changes a captured answer says SYNTHETIC and names the one change.
"""

import copy
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.adapters.bybit.support import START_UTC_NS, capture, envelope, payload
from trader.adapters.bybit.endpoints import BybitCategory, OpenInterestInterval
from trader.adapters.bybit.parse_market import (
    KLINE_SETTLE_MS,
    RISK_LIMIT_SOURCE,
    BybitSide,
    BybitTicker,
    FundingRequest,
    KlineKind,
    KlineRequest,
    OpenInterestRequest,
    RecentTradeRequest,
    check_symbol,
    parse_funding_history,
    parse_kline_page,
    parse_open_interest,
    parse_orderbook,
    parse_recent_trades,
    parse_risk_limit,
    parse_server_time,
    parse_system_status,
    parse_ticker_row,
    parse_tickers,
    ticker_fields,
)
from trader.adapters.bybit.parsing import ParseFailure
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.risk_inputs import BracketBasis, BracketSource
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST

LINEAR = BybitCategory.LINEAR
MINUTE_MS = 60_000
HOUR_MS = 3_600_000


def raw_list(name: str) -> list[Any]:
    rows: list[Any] = capture(name)["body"]["result"]["list"]
    return rows


# --- server time and system status -------------------------------------------------------------


@pytest.mark.parametrize("name", ["time.json", "time_bytick.json"])
def test_the_server_time_of_both_origins(name: str) -> None:
    body = capture(name)["body"]
    millis = parse_server_time(payload(name))
    assert millis == int(body["result"]["timeNano"]) // 1_000_000
    assert millis == body["time"]  # LIVE: the envelope time is the same millisecond


def test_two_readings_of_the_server_time_that_disagree_are_not_read() -> None:
    """SYNTHETIC: ``timeSecond`` one second off."""
    wrong = copy.deepcopy(payload("time.json"))
    wrong["result"]["timeSecond"] = str(int(wrong["result"]["timeSecond"]) + 1)
    with pytest.raises(ParseFailure, match="disagrees"):
        parse_server_time(wrong)


def test_the_captured_system_status_has_no_entry() -> None:
    status = parse_system_status(payload("system_status.json"))
    assert (status.entries, status.rejected) == ((), 0)
    assert status.venue_time_ms == capture("system_status.json")["body"]["time"]


def test_a_maintenance_entry_is_read_and_a_bad_one_counted() -> None:
    """SYNTHETIC entries in the DOC shape (none was announced at capture time)."""
    good = {"id": "m1", "title": "Upgrade", "state": "scheduled", "begin": "100", "end": "200"}
    reversed_window = {**good, "id": "m2", "begin": "300"}
    status = parse_system_status(envelope({"list": [good, reversed_window, "junk"]}))
    assert [(entry.entry_id, entry.begin_ms, entry.end_ms) for entry in status.entries] == [
        ("m1", 100, 200)
    ]
    assert status.rejected == 2


# --- tickers -------------------------------------------------------------------------------------


def test_the_bulk_tickers_keep_every_row_of_the_category() -> None:
    batch = parse_tickers(
        payload("tickers_linear_all_selected.json"), category=LINEAR, fetched_utc_ns=START_UTC_NS
    )
    symbols = [row["symbol"] for row in raw_list("tickers_linear_all_selected.json")]
    assert [ticker.symbol for ticker in batch.tickers] == symbols
    assert (batch.rejected, batch.fetched_utc_ns) == (0, START_UTC_NS)
    assert {"BTCPERP", "BTCUSDT-16OCT26", "ANTHROPICUSDT"} <= set(symbols)


def test_a_ticker_maps_the_plans_fields() -> None:
    raw = raw_list("tickers_linear_btcusdt.json")[0]
    batch = parse_tickers(
        payload("tickers_linear_btcusdt.json"), category=LINEAR, fetched_utc_ns=START_UTC_NS
    )
    ticker = batch.get("BTCUSDT")
    assert ticker is not None
    assert ticker.mark_price == Decimal(raw["markPrice"])
    assert ticker.index_price == Decimal(raw["indexPrice"])
    assert ticker.funding_rate == Decimal(raw["fundingRate"])
    assert ticker.next_funding_ms == int(raw["nextFundingTime"])
    assert ticker.funding_interval_hours == 8
    assert (ticker.bid_price, ticker.bid_size) == (
        Decimal(raw["bid1Price"]),
        Decimal(raw["bid1Size"]),
    )
    assert (ticker.ask_price, ticker.ask_size) == (
        Decimal(raw["ask1Price"]),
        Decimal(raw["ask1Size"]),
    )
    assert ticker.turnover_24h == Decimal(raw["turnover24h"])
    assert ticker.open_interest == Decimal(raw["openInterest"])
    assert ticker.delivery_ms is None  # "0"
    assert ticker.pre_listing_phase is None  # ""
    assert batch.venue_time_ms == capture("tickers_linear_btcusdt.json")["body"]["time"]


def test_the_empty_string_conventions_of_a_dated_future_and_a_pre_market_row() -> None:
    tickers = {
        ticker.symbol: ticker
        for ticker in parse_tickers(
            payload("tickers_linear_all_selected.json"), category=LINEAR, fetched_utc_ns=1
        ).tickers
    }
    future = tickers["BTCUSDT-16OCT26"]
    assert (future.funding_rate, future.funding_interval_hours, future.next_funding_ms) == (
        None,
        None,
        None,
    )
    assert future.delivery_ms == 1_792_137_600_000
    assert tickers["ANTHROPICUSDT"].pre_listing_phase == "ContinuousTrading"
    assert tickers["PUFFERUSDT"].funding_interval_hours == 1  # mutation M7-2: never 8 by default
    assert tickers["0GUSDT"].funding_interval_hours == 4
    assert tickers["ANTHROPICUSDT"].price_24h_pcnt is not None
    assert tickers["ANTHROPICUSDT"].price_24h_pcnt < 0


def test_a_ticker_gives_its_mark_as_the_shared_record() -> None:
    ticker = parse_ticker_row(raw_list("tickers_linear_btcusdt.json")[0])
    tick = ticker.mark_price_tick(1_792_105_619_352, DataSource.REST)
    assert tick is not None
    assert (tick.symbol, tick.mark, tick.index, tick.funding_rate) == (
        "BTCUSDT",
        ticker.mark_price,
        ticker.index_price,
        ticker.funding_rate,
    )
    assert tick.next_funding_ms == ticker.next_funding_ms
    assert BybitTicker(symbol="BTCUSDT").mark_price_tick(1, DataSource.STREAM) is None


def test_a_bad_ticker_row_is_counted_and_an_answer_of_bad_rows_only_is_not_data() -> None:
    """SYNTHETIC: a price with an exponent, a negative mark, a symbol with a space."""
    rows = raw_list("tickers_linear_all_selected.json")
    broken = [
        {**rows[0], "lastPrice": "1e3"},
        {**rows[1], "markPrice": "-1"},
        {**rows[2], "symbol": "BTC USDT"},
    ]
    mixed = parse_tickers(
        envelope({"category": "linear", "list": [*broken, rows[3]]}),
        category=LINEAR,
        fetched_utc_ns=1,
    )
    assert ([ticker.symbol for ticker in mixed.tickers], mixed.rejected) == ([rows[3]["symbol"]], 3)
    with pytest.raises(ParseFailure, match="no_usable_row"):
        parse_tickers(
            envelope({"category": "linear", "list": broken}), category=LINEAR, fetched_utc_ns=1
        )


def test_ticker_fields_name_only_what_the_row_names() -> None:
    assert ticker_fields({"symbol": "BTCUSDT", "ask1Price": "1.5", "bid1Size": ""}) == {
        "ask_price": Decimal("1.5"),
        "bid_size": None,
    }


@pytest.mark.parametrize("symbol", ["btcusdt", "BTC.USDT", "哈基米USDT", "B", "A" * 41, ""])
def test_a_symbol_that_is_not_a_bybit_symbol_is_refused_by_name(symbol: str) -> None:
    with pytest.raises(ValueError, match="symbol"):
        check_symbol(symbol)


# --- order book ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "symbol"),
    [("orderbook_btcusdt_l50.json", "BTCUSDT"), ("orderbook_rlusdusdt_l50.json", "RLUSDUSDT")],
)
def test_the_book_snapshot(name: str, symbol: str) -> None:
    result = capture(name)["body"]["result"]
    snapshot = parse_orderbook(payload(name), symbol=symbol, requested_limit=50)
    assert snapshot.last_update_id == result["u"]
    assert (snapshot.event_ms, snapshot.tx_ms) == (result["ts"], result["cts"])
    assert snapshot.requested_limit == 50
    assert len(snapshot.bids) == len(snapshot.asks) == 50
    assert snapshot.bids[0] == (Decimal(result["b"][0][0]), Decimal(result["b"][0][1]))
    assert snapshot.asks[0][0] > snapshot.bids[0][0]


def test_a_book_of_another_symbol_or_with_a_broken_level_is_not_read() -> None:
    with pytest.raises(ParseFailure, match="wrong_symbol"):
        parse_orderbook(payload("orderbook_btcusdt_l50.json"), symbol="ETHUSDT", requested_limit=50)
    broken = copy.deepcopy(payload("orderbook_btcusdt_l50.json"))
    broken["result"]["b"][3] = ["82259.00"]
    with pytest.raises(ParseFailure, match="not_a_level"):
        parse_orderbook(broken, symbol="BTCUSDT", requested_limit=50)
    unordered = copy.deepcopy(payload("orderbook_btcusdt_l50.json"))
    unordered["result"]["b"].reverse()
    with pytest.raises(ParseFailure, match="invalid_snapshot"):
        parse_orderbook(unordered, symbol="BTCUSDT", requested_limit=50)
    with pytest.raises(ParseFailure, match="invalid_snapshot"):
        parse_orderbook(payload("orderbook_btcusdt_l50.json"), symbol="BTCUSDT", requested_limit=10)


# --- klines --------------------------------------------------------------------------------------


def kline_request(kind: KlineKind, frame: Timeframe, limit: int) -> KlineRequest:
    return KlineRequest(kind=kind, category=LINEAR, symbol="BTCUSDT", timeframe=frame, limit=limit)


def test_a_trade_kline_page_is_oldest_first_without_the_forming_bar() -> None:
    rows = raw_list("kline_btcusdt_1m_l10.json")
    page = parse_kline_page(
        payload("kline_btcusdt_1m_l10.json"),
        request=kline_request(KlineKind.TRADE, Timeframe.M1, 10),
        fetched_utc_ns=START_UTC_NS,
    )
    assert page.forming_dropped
    assert [bar.start_ms for bar in page.bars] == [int(row[0]) for row in reversed(rows[1:])]
    newest = page.bars[-1]
    assert (newest.open, newest.high, newest.low, newest.close) == tuple(
        Decimal(text) for text in rows[1][1:5]
    )
    assert (newest.volume, newest.turnover) == (Decimal(rows[1][5]), Decimal(rows[1][6]))
    assert newest.end_ms == newest.start_ms + MINUTE_MS - 1
    assert page.venue_time_ms - newest.end_ms >= KLINE_SETTLE_MS


def test_a_bar_that_ended_within_the_settle_time_is_held_back() -> None:
    """SYNTHETIC: the answer time moved to 1 s after the end of the newest closed bar."""
    rows = raw_list("kline_btcusdt_1m_l10.json")
    early = copy.deepcopy(payload("kline_btcusdt_1m_l10.json"))
    early["time"] = int(rows[1][0]) + MINUTE_MS - 1 + 1_000
    page = parse_kline_page(
        early, request=kline_request(KlineKind.TRADE, Timeframe.M1, 10), fetched_utc_ns=1
    )
    assert page.forming_dropped
    assert len(page.bars) == 8
    late = copy.deepcopy(payload("kline_btcusdt_1m_l10.json"))
    late["time"] = int(rows[0][0]) + MINUTE_MS - 1 + KLINE_SETTLE_MS
    page = parse_kline_page(
        late, request=kline_request(KlineKind.TRADE, Timeframe.M1, 10), fetched_utc_ns=1
    )
    assert (page.forming_dropped, len(page.bars)) == (False, 10)


def test_daily_bars_start_at_midnight_utc() -> None:
    page = parse_kline_page(
        payload("kline_btcusdt_d_l3.json"),
        request=kline_request(KlineKind.TRADE, Timeframe.D1, 3),
        fetched_utc_ns=1,
    )
    assert len(page.bars) == 2
    assert page.forming_dropped
    assert all(bar.start_ms % 86_400_000 == 0 for bar in page.bars)


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("mark_price_kline_btcusdt_1m_l5.json", KlineKind.MARK),
        ("index_price_kline_btcusdt_1m_l5.json", KlineKind.INDEX),
    ],
)
def test_mark_and_index_klines_have_five_slots_and_no_volume(name: str, kind: KlineKind) -> None:
    page = parse_kline_page(
        payload(name), request=kline_request(kind, Timeframe.M1, 5), fetched_utc_ns=1
    )
    assert len(page.bars) == 4
    assert all(bar.volume is None and bar.turnover is None for bar in page.bars)
    with pytest.raises(ParseFailure, match="wrong_slot_count"):
        parse_kline_page(
            payload(name), request=kline_request(KlineKind.TRADE, Timeframe.M1, 5), fetched_utc_ns=1
        )


def test_an_empty_kline_answer_is_an_empty_page_never_a_success_of_a_bad_interval() -> None:
    """LIVE: ``interval=7`` answered retCode 0 and an EMPTY list. The client never sends it (only
    the eight intervals exist in ``KlineRequest``); an empty answer to a valid request is a page
    without bars, which ``forming_dropped`` False and no bar say plainly."""
    page = parse_kline_page(
        payload("kline_btcusdt_interval7_empty.json"),
        request=kline_request(KlineKind.TRADE, Timeframe.M1, 10),
        fetched_utc_ns=1,
    )
    assert (page.bars, page.forming_dropped) == ((), False)


def test_a_kline_page_that_breaks_its_order_or_its_interval_fails_whole() -> None:
    request = kline_request(KlineKind.TRADE, Timeframe.M1, 10)
    reordered = copy.deepcopy(payload("kline_btcusdt_1m_l10.json"))
    reordered["result"]["list"].reverse()
    with pytest.raises(ParseFailure, match="not_newest_first"):
        parse_kline_page(reordered, request=request, fetched_utc_ns=1)
    with pytest.raises(ParseFailure, match="not_on_the_interval"):
        parse_kline_page(
            payload("kline_btcusdt_1m_l10.json"),
            request=kline_request(KlineKind.TRADE, Timeframe.H1, 10),
            fetched_utc_ns=1,
        )
    with pytest.raises(ParseFailure, match="more_rows_than_asked"):
        parse_kline_page(
            payload("kline_btcusdt_1m_l10.json"),
            request=kline_request(KlineKind.TRADE, Timeframe.M1, 9),
            fetched_utc_ns=1,
        )
    inconsistent = copy.deepcopy(payload("kline_btcusdt_1m_l10.json"))
    inconsistent["result"]["list"][2][3] = "99999999"  # low above high
    with pytest.raises(ParseFailure, match="inconsistent_bar"):
        parse_kline_page(inconsistent, request=request, fetched_utc_ns=1)
    with pytest.raises(ParseFailure, match="wrong_symbol"):
        parse_kline_page(
            payload("kline_btcusdt_1m_l10.json"),
            request=KlineRequest(KlineKind.TRADE, LINEAR, "ETHUSDT", Timeframe.M1, 10),
            fetched_utc_ns=1,
        )


@pytest.mark.parametrize(
    "arguments",
    [
        {"limit": 0},
        {"limit": 1001},
        {"limit": True},
        {"end_ms": 0},
        {"symbol": "btcusdt"},
    ],
)
def test_a_kline_request_that_may_not_be_sent_is_refused(arguments: dict[str, Any]) -> None:
    values: dict[str, Any] = {
        "kind": KlineKind.TRADE,
        "category": LINEAR,
        "symbol": "BTCUSDT",
        "timeframe": Timeframe.M1,
        "limit": 10,
        **arguments,
    }
    with pytest.raises(ValueError):  # noqa: PT011 - each argument has its own message
        KlineRequest(**values)
    with pytest.raises(TypeError):
        KlineRequest(KlineKind.TRADE, LINEAR, "BTCUSDT", "1m", 10)  # type: ignore[arg-type]


# --- funding history ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "symbol", "spacing"),
    [
        ("funding_history_btcusdt_l10.json", "BTCUSDT", 8 * HOUR_MS),
        ("funding_history_pufferusdt_l10.json", "PUFFERUSDT", HOUR_MS),
    ],
)
def test_funding_history_is_oldest_first_at_the_symbols_own_interval(
    name: str, symbol: str, spacing: int
) -> None:
    """Mutation M7-2: the spacing is the symbol's (PUFFERUSDT pays every hour), never 8 h."""
    page = parse_funding_history(payload(name), request=FundingRequest(LINEAR, symbol, 10))
    assert len(page.rows) == 10
    assert set(page.spacings_ms()) == {spacing}
    newest = raw_list(name)[0]
    assert page.rows[-1].funding_ms == int(newest["fundingRateTimestamp"])
    assert page.rows[-1].rate == Decimal(newest["fundingRate"])


def test_a_funding_row_of_another_symbol_fails_the_page() -> None:
    with pytest.raises(ParseFailure, match="wrong_symbol"):
        parse_funding_history(
            payload("funding_history_btcusdt_l10.json"),
            request=FundingRequest(LINEAR, "ETHUSDT", 10),
        )


def test_a_funding_request_with_a_start_needs_an_end_after_it() -> None:
    FundingRequest(LINEAR, "BTCUSDT", 10, start_ms=1, end_ms=2)
    FundingRequest(LINEAR, "BTCUSDT", 10, end_ms=2)
    for start, end in ((1, None), (3, 2)):
        with pytest.raises(ValueError, match="start time"):
            FundingRequest(LINEAR, "BTCUSDT", 10, start_ms=start, end_ms=end)
    with pytest.raises(ValueError, match="limit"):
        FundingRequest(LINEAR, "BTCUSDT", 201)


# --- open interest --------------------------------------------------------------------------------


def test_open_interest_is_oldest_first_with_the_cursor_of_the_older_page() -> None:
    request = OpenInterestRequest(LINEAR, "BTCUSDT", OpenInterestInterval.MIN5, 5)
    page = parse_open_interest(payload("open_interest_btcusdt_5min_l5.json"), request=request)
    assert [later.time_ms - earlier.time_ms for earlier, later in pairwise(page.rows)] == [
        300_000
    ] * 4
    assert page.rows[-1].open_interest == Decimal(
        raw_list("open_interest_btcusdt_5min_l5.json")[0]["openInterest"]
    )
    assert page.next_cursor == "lastid%3D6463937%26lasttime%3D1792104300"


def test_an_open_interest_request_with_a_bad_cursor_is_refused() -> None:
    with pytest.raises(ValueError, match="cursor"):
        OpenInterestRequest(LINEAR, "BTCUSDT", OpenInterestInterval.MIN5, 5, cursor="a b")
    with pytest.raises(TypeError):
        OpenInterestRequest(LINEAR, "BTCUSDT", "5min", 5)  # type: ignore[arg-type]


# --- risk-limit tiers -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "symbol", "tiers"),
    [("risk_limit_btcusdt.json", "BTCUSDT", 35), ("risk_limit_rlusdusdt.json", "RLUSDUSDT", 30)],
)
def test_the_risk_limit_tiers_are_a_notional_bracket_table(
    name: str, symbol: str, tiers: int
) -> None:
    limits = parse_risk_limit(
        payload(name),
        category=LINEAR,
        symbol=symbol,
        segment=ContractVenue.BYBIT_LINEAR,
        as_of_utc_ns=START_UTC_NS,
    )
    raw = raw_list(name)
    table = limits.table
    assert len(table.tiers) == len(limits.tiers) == tiers
    assert (table.basis, table.source, table.venue) == (
        BracketBasis.NOTIONAL,
        RISK_LIMIT_SOURCE,
        ContractVenue.BYBIT_LINEAR,
    )
    assert table.source is BracketSource.SIGNED_READ  # the reported label of a public read
    assert table.as_of_utc_ns == START_UTC_NS
    assert table.tiers[0].floor == 0
    assert table.tiers[0].cum == 0  # mmDeduction "" on tier 1
    for tier, row in zip(table.tiers, raw, strict=True):
        assert tier.cap == Decimal(row["riskLimitValue"])
        assert tier.maint_margin_ratio == Decimal(row["maintenanceMargin"])
    assert table.tiers[1].floor == Decimal(raw[0]["riskLimitValue"])
    assert table.tiers[1].cum == Decimal(raw[1]["mmDeduction"])
    assert limits.tiers[0].lowest_risk
    assert not limits.tiers[1].lowest_risk


def test_the_bybit_maintenance_deduction_is_the_tier_continuity() -> None:
    """LIVE BTCUSDT tier 2: 510 = 300000 x (0.005 - 0.0033)."""
    limits = parse_risk_limit(
        payload("risk_limit_btcusdt.json"),
        category=LINEAR,
        symbol="BTCUSDT",
        segment=ContractVenue.BYBIT_LINEAR,
        as_of_utc_ns=1,
    )
    for before, after in pairwise(limits.table.tiers):
        expected = before.cum + after.floor * (after.maint_margin_ratio - before.maint_margin_ratio)
        assert after.cum == expected


def test_the_leverage_cap_is_cut_down_never_up() -> None:
    limits = parse_risk_limit(
        payload("risk_limit_btcusdt.json"),
        category=LINEAR,
        symbol="BTCUSDT",
        segment=ContractVenue.BYBIT_LINEAR,
        as_of_utc_ns=1,
    )
    assert limits.tiers[0].max_leverage == Decimal("150.00")
    assert limits.table.tiers[0].max_leverage == MAX_LEVERAGE_REQUEST == 125
    venue = {tier.tier_id: tier.max_leverage for tier in limits.tiers}
    assert venue[34] == Decimal("1.43")
    assert limits.table.tiers[33].max_leverage == 1
    assert all(
        Decimal(table_tier.max_leverage) <= venue_tier.max_leverage
        for table_tier, venue_tier in zip(limits.table.tiers, limits.tiers, strict=True)
    )


def test_a_partial_or_disordered_tier_table_is_not_read() -> None:
    more = copy.deepcopy(payload("risk_limit_btcusdt.json"))
    more["result"]["nextPageCursor"] = "next"
    disordered = copy.deepcopy(payload("risk_limit_btcusdt.json"))
    disordered["result"]["list"].reverse()
    other = copy.deepcopy(payload("risk_limit_btcusdt.json"))
    other["result"]["list"][5]["symbol"] = "ETHUSDT"
    for answer, reason in (
        (more, "partial_table"),
        (disordered, "tiers_not_ascending"),
        (other, "wrong_symbol"),
    ):
        with pytest.raises(ParseFailure, match=reason):
            parse_risk_limit(
                answer,
                category=LINEAR,
                symbol="BTCUSDT",
                segment=ContractVenue.BYBIT_LINEAR,
                as_of_utc_ns=1,
            )


# --- recent trades --------------------------------------------------------------------------------


def test_recent_trades_are_oldest_first() -> None:
    raw = raw_list("recent_trade_btcusdt_l20.json")
    trades = parse_recent_trades(
        payload("recent_trade_btcusdt_l20.json"), request=RecentTradeRequest(LINEAR, "BTCUSDT", 20)
    )
    assert len(trades) == 20
    assert [trade.exec_id for trade in trades] == [row["execId"] for row in reversed(raw)]
    assert all(earlier.time_ms <= later.time_ms for earlier, later in pairwise(trades))
    newest = trades[-1]
    assert (newest.price, newest.size, newest.side) == (
        Decimal(raw[0]["price"]),
        Decimal(raw[0]["size"]),
        BybitSide.SELL,
    )
    assert (newest.block_trade, newest.rpi_trade, newest.seq) == (False, False, int(raw[0]["seq"]))


def test_a_trade_with_an_unknown_side_fails_the_page() -> None:
    bad = copy.deepcopy(payload("recent_trade_btcusdt_l20.json"))
    bad["result"]["list"][0]["side"] = "None"
    with pytest.raises(ParseFailure, match="not_a_side"):
        parse_recent_trades(bad, request=RecentTradeRequest(LINEAR, "BTCUSDT", 20))
