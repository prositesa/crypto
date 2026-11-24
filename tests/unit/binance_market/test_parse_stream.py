"""The stream decoder on CAPTURED wire frames of all four contract families (Phase 3, task T7).

Every frame in tests/unit/binance_market/data is a public frame recorded on 2026-10-10 (see its
README). The expected values of the literal tests are typed here from the wire text, not computed by
the decoder; the oracle test re-reads every frame with the plain ``json`` module. Rejections,
tolerance and the "never raises" fuzz are in test_parse_stream_rejections.py.
"""

import json
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.binance_market.support import (
    MAX_DATA_BYTES,
    README,
    data_dir_bytes,
    family,
    load_mark_arrays,
    load_runs,
    load_samples,
    text_of,
)
from trader.adapters.binance.parse_stream import (
    REASON_BAD_REPLY_ITEM,
    BinanceStreamDecoder,
)
from trader_domain.clock import SystemClock
from trader_domain.contract_family import SessionGroup
from trader_domain.market_models import (
    BookTop,
    DataSource,
    KlineBar,
    MarkPriceTick,
    SessionType,
)
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    ControlReplyKind,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    SessionEvent,
    StreamDecoder,
    UnknownEvent,
)
from trader_domain.trade_display import AggregateTradeEvent

DECODER = BinanceStreamDecoder()
MAX_PUSH_DELAY_MS = 25
SMOKE_BOUND_NS = 100_000_000
"""The one generous time bound of this file: 100 ms for a 125 KB array (about 10 ms measured)."""
"""LIVE 2026-10-10: on the aggregate stream E minus T was 0 or 1 ms, once 23 ms (9,253 rows)."""


def decode(sample_id: str) -> DecodedFrame:
    return DECODER.decode(text_of(sample_id))


def book(sample_id: str) -> BookTopEvent:
    result = decode(sample_id)
    assert isinstance(result, BookTopEvent), result
    return result


def depth(sample_id: str) -> DepthEvent:
    result = decode(sample_id)
    assert isinstance(result, DepthEvent), result
    return result


def mark(sample_id: str) -> MarkPriceEvents:
    result = decode(sample_id)
    assert isinstance(result, MarkPriceEvents), result
    return result


def kline(sample_id: str) -> KlineEvent:
    result = decode(sample_id)
    assert isinstance(result, KlineEvent), result
    return result


def session(sample_id: str) -> SessionEvent:
    result = decode(sample_id)
    assert isinstance(result, SessionEvent), result
    return result


# --- the fixtures are what the README says ------------------------------------------------------


def test_the_fixtures_are_captured_data_and_small() -> None:
    assert "CAPTURED" in README.read_text(encoding="utf-8")
    assert 0 < data_dir_bytes() < MAX_DATA_BYTES
    assert {item.family for item in load_samples().values()} == {
        "usdm_perpetual",
        "tradfi",
        "quarterly",
        "coinm_dstream",
        "coinm_fstream",
        "all_book_tickers",
        "chinese",
        "trading_session",
        "unread",
        "control",
    }
    for item in load_samples().values():
        assert item.source
        assert item.captured_utc.startswith("2026-10-10T08:")


def test_the_decoder_is_a_stream_decoder_for_the_type_checker() -> None:
    decoder: StreamDecoder = BinanceStreamDecoder()
    assert isinstance(decoder.decode(text_of("ctl_ack")), ControlReply)


def test_the_decoder_has_one_public_method_and_it_only_reads() -> None:
    assert {name for name in dir(BinanceStreamDecoder) if not name.startswith("_")} == {"decode"}


# --- USD-M crypto perpetual -----------------------------------------------------------------------


def test_a_book_ticker_frame_is_the_exact_top_of_the_book() -> None:
    event = book("usdm_perp_book_ticker")
    assert event.stream == "btcusdt@bookTicker"
    assert event.pair == "BTCUSDT"
    assert event.top == BookTop(
        symbol="BTCUSDT",
        bid=Decimal("82784.30"),
        bid_qty=Decimal("6.401"),
        ask=Decimal("82784.40"),
        ask_qty=Decimal("5.654"),
        update_id=11781078308680,
        event_ms=1791619681137,
        tx_ms=1791619681137,
        source=DataSource.STREAM,
        venue_tag=1,
    )
    # the text form is kept: a trailing zero is part of the exchange's number
    assert (str(event.top.bid), str(event.top.ask_qty)) == ("82784.30", "5.654")


def test_a_diff_depth_frame_keeps_the_ids_the_times_and_the_zero_quantities() -> None:
    event = depth("usdm_perp_depth")
    delta = event.delta
    assert event.stream == "btcusdt@depth@100ms"
    assert (event.pair, event.venue_tag) == ("BTCUSDT", 1)
    assert delta.symbol == "BTCUSDT"
    assert (delta.first_id, delta.last_id, delta.prev_id) == (
        11781078299633,
        11781078309832,
        11781078299395,
    )
    assert (delta.event_ms, delta.tx_ms) == (1791619681151, 1791619681148)
    assert (len(delta.bids), len(delta.asks)) == (36, 15)
    assert delta.bids[0] == (Decimal("32284.30"), Decimal("0.192"))
    assert delta.asks[0] == (Decimal("82784.40"), Decimal("5.686"))
    removal = (Decimal("74553.00"), Decimal("0.000"))
    assert removal in delta.bids
    assert delta.bids[delta.bids.index(removal)][1].is_zero()
    assert delta.bids[delta.bids.index(removal)][1].as_tuple().exponent == -3
    assert (Decimal("82867.00"), Decimal("0.000")) in delta.asks
    assert all(isinstance(value, Decimal) for level in delta.bids for value in level)


def test_a_single_mark_price_frame_has_one_tick_and_t_is_the_next_funding_time() -> None:
    event = mark("usdm_perp_mark_price")
    assert event.stream == "btcusdt@markPrice@1s"
    assert event.is_array is False
    assert (event.rejected, event.samples) == (0, ())
    assert event.ticks == (
        MarkPriceTick(
            symbol="BTCUSDT",
            mark=Decimal("82786.24767391"),
            index=Decimal("82830.84630435"),
            next_funding_ms=1791648000000,
            event_ms=1791619557000,
            source=DataSource.STREAM,
            estimated_settle=Decimal("82779.56350145"),
            funding_rate=Decimal("-0.00000500"),
            venue_tag=1,
        ),
    )


def test_a_kline_frame_carries_the_bar_and_the_closed_flag() -> None:
    open_bar = kline("usdm_perp_kline_open")
    closed_bar = kline("usdm_perp_kline_closed")
    assert open_bar.closed is False
    assert closed_bar.closed is True
    assert (closed_bar.stream, closed_bar.symbol, closed_bar.interval) == (
        "btcusdt@kline_1m",
        "BTCUSDT",
        "1m",
    )
    assert closed_bar.event_ms == 1791619560596
    assert closed_bar.bar == KlineBar(
        open_time_ms=1791619500000,
        close_time_ms=1791619559999,
        open=Decimal("82780.00"),
        high=Decimal("82784.30"),
        low=Decimal("82779.90"),
        close=Decimal("82784.30"),
        volume=Decimal("24.292"),
        quote_volume=Decimal("2010918.90020"),
        trades=583,
        taker_buy_volume=Decimal("14.543"),
        taker_buy_quote_volume=Decimal("1203895.57730"),
    )
    assert (open_bar.bar.trades, open_bar.event_ms) == (567, 1791619556294)


# --- TradFi, quarterly, COIN-M ------------------------------------------------------------


def test_a_tradfi_symbol_decodes_like_any_other_and_its_funding_rate_is_zero() -> None:
    top = book("tradfi_xau_book_ticker").top
    assert (top.symbol, top.bid, top.ask, top.venue_tag) == (
        "XAUUSDT",
        Decimal("4196.29"),
        Decimal("4196.30"),
        1,
    )
    tick = mark("tradfi_xau_mark_price").ticks[0]
    assert tick.funding_rate == Decimal("0.00000000")
    assert tick.next_funding_ms == 1791633600000
    assert kline("tradfi_xau_kline_closed").bar.trades == 30
    delta = depth("tradfi_nvda_depth").delta
    assert (len(delta.bids), delta.asks) == (3, ())  # an event that touches one side only
    assert (delta.first_id, delta.last_id, delta.prev_id) == (
        11781078301754,
        11781078305487,
        11781078275727,
    )


def test_an_empty_minute_is_a_flat_bar_with_zero_volume_and_no_trades() -> None:
    event = kline("tradfi_naver_kline_empty")
    bar = event.bar
    assert event.closed is True
    assert bar.open == bar.high == bar.low == bar.close == Decimal("135.91000")
    assert (bar.volume, bar.quote_volume, bar.trades) == (Decimal(0), Decimal(0), 0)
    assert (bar.taker_buy_volume, bar.taker_buy_quote_volume) == (Decimal(0), Decimal(0))


def test_a_delivery_contract_has_next_funding_zero_and_funding_rate_zero_and_that_is_normal() -> (
    None
):
    event = mark("quarterly_mark_price")
    (tick,) = event.ticks
    assert tick.symbol == "BTCUSDT_261225"
    assert tick.next_funding_ms == 0
    assert tick.funding_rate == Decimal("0.00000000")
    assert tick.mark == Decimal("83675.61390580")
    assert book("quarterly_book_ticker").top.symbol == "BTCUSDT_261225"
    assert book("quarterly_book_ticker").pair == "BTCUSDT"
    assert depth("quarterly_depth").delta.symbol == "BTCUSDT_261225"
    assert kline("quarterly_kline_closed").symbol == "BTCUSDT_261225"


@pytest.mark.parametrize("host", ["dstream", "fstream"])
def test_a_coin_m_symbol_has_venue_tag_2_and_integer_contract_quantities(host: str) -> None:
    top = book(f"coinm_{host}_book_ticker").top
    assert (top.symbol, top.venue_tag) == ("BTCUSD_PERP", 2)
    assert top.bid_qty == top.bid_qty.to_integral_value()  # contracts are whole numbers
    assert book(f"coinm_{host}_book_ticker").pair == "BTCUSD"
    event = depth(f"coinm_{host}_depth")
    assert event.venue_tag == 2
    assert all(quantity == quantity.to_integral_value() for _, quantity in event.delta.bids)
    tick = mark(f"coinm_{host}_mark_price").ticks[0]
    assert (tick.symbol, tick.venue_tag, tick.next_funding_ms) == ("BTCUSD_PERP", 2, 1791648000000)


def test_the_coin_m_frames_of_dstream_have_the_exact_values_of_the_wire() -> None:
    assert book("coinm_dstream_book_ticker").top == BookTop(
        symbol="BTCUSD_PERP",
        bid=Decimal("82724.1"),
        bid_qty=Decimal(822),
        ask=Decimal("82724.2"),
        ask_qty=Decimal(5289),
        update_id=11781084665113,
        event_ms=1791619777556,
        tx_ms=1791619777556,
        source=DataSource.STREAM,
        venue_tag=2,
    )
    delta = depth("coinm_dstream_depth").delta
    assert (delta.first_id, delta.last_id, delta.prev_id) == (
        11781084649754,
        11781084658121,
        11781084648911,
    )
    assert (Decimal("82711.3"), Decimal(0)) in delta.bids
    assert (Decimal("81395.3"), Decimal(3251)) in delta.bids


def test_a_coin_m_kline_reports_contracts_and_coin() -> None:
    event = kline("coinm_dstream_kline")
    assert (event.symbol, event.interval, event.closed) == ("BTCUSD_PERP", "1m", False)
    assert event.bar.volume == Decimal(353)  # contracts
    assert event.bar.quote_volume == Decimal("0.42671966")  # coin
    assert event.bar.trades == 5


def test_coin_m_frames_from_fstream_and_from_dstream_have_the_same_shape() -> None:
    for kind in ("book_ticker", "depth", "mark_price"):
        from_d = decode(f"coinm_dstream_{kind}")
        from_f = decode(f"coinm_fstream_{kind}")
        assert type(from_d) is type(from_f)
    assert load_samples()["coinm_fstream_book_ticker"].stream == "btcusd_perp@bookTicker"


def test_the_aggregate_book_ticker_rows_keep_their_symbol_pair_and_venue_tag() -> None:
    usdm = book("all_book_ticker_usdm")
    coinm = book("all_book_ticker_coinm")
    assert usdm.stream == coinm.stream == "!bookTicker"
    assert (usdm.top.symbol, usdm.pair, usdm.top.venue_tag) == ("ENAUSDC", "ENAUSDC", 1)
    assert (coinm.top.symbol, coinm.pair, coinm.top.venue_tag) == ("ETHUSD_261225", "ETHUSD", 2)
    assert 0 <= usdm.top.event_ms - usdm.top.tx_ms <= MAX_PUSH_DELAY_MS  # E is about T there


# --- Chinese-named symbols ----------------------------------------------------------------------


def test_a_chinese_symbol_round_trips_through_the_stream_name_and_the_event() -> None:
    event = book("chinese_book_ticker")
    assert event.stream == "币安人生usdt@bookTicker"
    assert event.top.symbol == "币安人生USDT"
    assert event.pair == "币安人生USDT"
    assert event.top.bid == Decimal("0.5978000")
    all_row = book("chinese_all_book_ticker")
    assert all_row.top.symbol == "龙虾USDT"
    assert all_row.stream == "!bookTicker"


def test_a_stream_the_catalog_never_builds_is_unknown_even_when_the_payload_is_valid() -> None:
    event = decode("chinese_partial_depth_unknown_stream")
    assert event == UnknownEvent(stream="币安人生usdt@depth5@500ms", event_type="depthUpdate")


# --- trading sessions -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sample_id", "group", "start_ms", "end_ms"),
    [
        ("session_EquityUpdate", SessionGroup.EQUITY, 1791590400000, 1791763200000),
        ("session_CommodityUpdate", SessionGroup.COMMODITY, 1791579600000, 1791756000000),
        ("session_KR_EquityUpdate", SessionGroup.KR_EQUITY, 1791440400000, 1791763200000),
        ("session_HK_EquityUpdate", SessionGroup.HK_EQUITY, 1791532800000, 1791768600000),
        ("session_CN_EquityUpdate", SessionGroup.CN_EQUITY, 1791529020000, 1791768600000),
        ("session_FXUpdate", SessionGroup.FX, 1791579600000, 1791752400000),
    ],
)
def test_each_of_the_six_trading_session_frames_names_its_market_group(
    sample_id: str, group: SessionGroup, start_ms: int, end_ms: int
) -> None:
    event = session(sample_id)
    assert event.stream == "tradingSession"
    state = event.state
    assert state.group is group
    assert state.session_type is SessionType.NO_TRADING
    assert state.is_no_trading
    assert (state.start_ms, state.end_ms, state.event_ms) == (start_ms, end_ms, 1791619556285)


# --- event kinds Phase 3 does not read ----------------------------------------------------------


@pytest.mark.parametrize(
    ("sample_id", "stream", "event_type"),
    [
        ("unknown_force_order", "!forceOrder@arr", "forceOrder"),
        ("unknown_ticker_24h", "xauusdt@ticker", "24hrTicker"),
        ("unknown_mini_ticker", "xauusdt@miniTicker", "24hrMiniTicker"),
        ("unknown_continuous_kline", "btcusdt_perpetual@continuousKline_1m", "continuous_kline"),
        ("unknown_index_price", "btcusdt@indexPrice", "IndexUpdate"),
        ("unknown_asset_index_array", "!assetIndex@arr", "assetIndexUpdate"),
        ("unknown_mini_ticker_array", "!miniTicker@arr", "24hrMiniTicker"),
    ],
)
def test_a_well_formed_frame_of_an_unread_kind_is_an_unknown_event_never_an_error(
    sample_id: str, stream: str, event_type: str
) -> None:
    assert decode(sample_id) == UnknownEvent(stream=stream, event_type=event_type)


# --- control replies: bare, never wrapped --------------------------------------------------


@pytest.mark.parametrize(
    ("sample_id", "expected"),
    [
        ("ctl_ack", ControlReply(kind=ControlReplyKind.ACK, request_id=1)),
        (
            "ctl_list_with_invalid_names",
            ControlReply(
                kind=ControlReplyKind.LISTING,
                request_id=8,
                streams=(
                    "btcusdt@bookTicker",
                    "btcusdt@bogus",
                    "BTCUSDT@bookTicker",
                    "btcusdt@aggTrade",
                ),
            ),
        ),
        ("ctl_list_empty", ControlReply(kind=ControlReplyKind.LISTING, request_id=1)),
        (
            "ctl_error_code_2",
            ControlReply(
                kind=ControlReplyKind.ERROR,
                request_id=12,
                error_code=2,
                error_message="Invalid request: streams must have non-zero length",
            ),
        ),
        (
            "ctl_error_code_4",
            ControlReply(
                kind=ControlReplyKind.ERROR,
                request_id=121,
                error_code=4,
                error_message="Too many subscriptions",
            ),
        ),
        ("ctl_ack_string_id", ControlReply(kind=ControlReplyKind.ACK, request_id=None)),
        ("ctl_ack_null_id", ControlReply(kind=ControlReplyKind.ACK, request_id=None)),
    ],
)
def test_the_control_replies_of_the_exchange_decode_without_an_envelope(
    sample_id: str, expected: ControlReply
) -> None:
    assert decode(sample_id) == expected


@pytest.mark.parametrize("sample_id", ["ctl_get_property_false", "ctl_get_property_true"])
def test_a_reply_that_is_neither_an_acknowledgement_nor_a_list_nor_an_error_is_malformed(
    sample_id: str,
) -> None:
    result = decode(sample_id)
    assert isinstance(result, MalformedFrame)
    assert (result.stream, result.reason) == (None, REASON_BAD_REPLY_ITEM)


def test_an_acknowledgement_proves_nothing_so_it_is_not_a_data_event() -> None:
    result = decode("ctl_ack")
    assert isinstance(result, ControlReply)
    assert result.kind is ControlReplyKind.ACK
    assert result.streams == ()


# --- every captured frame, against a plain reading of its JSON ----------------------------------


EXPECTED_TYPE_BY_MARKER = (
    ("ctl_get_property", MalformedFrame),
    ("ctl_", ControlReply),
    ("unknown_agg_trade_", AggregateTradeEvent),
    ("unknown_", UnknownEvent),
    ("chinese_partial", UnknownEvent),
    ("session_", SessionEvent),
    ("kline", KlineEvent),
    ("book_ticker", BookTopEvent),
    ("depth", DepthEvent),
    ("mark_price", MarkPriceEvents),
)
"""The kind each sample id stands for: the first marker found in the id decides."""


def expected_type(sample_id: str) -> type:
    for marker, kind in EXPECTED_TYPE_BY_MARKER:
        if marker in sample_id:
            return kind
    raise AssertionError(sample_id)


def test_every_sample_frame_decodes_to_the_kind_its_id_says() -> None:
    for sample_id in load_samples():
        assert type(decode(sample_id)) is expected_type(sample_id), sample_id


def number(text: str) -> Decimal:
    return Decimal(text)


def test_the_oracle_reads_every_book_depth_mark_and_kline_frame_the_same_way() -> None:
    checked = 0
    for sample_id, item in load_samples().items():
        if item.family == "control":
            continue
        result = decode(sample_id)
        raw: Any = json.loads(item.text)["data"]
        if isinstance(result, BookTopEvent):
            top = result.top
            assert (top.bid, top.bid_qty, top.ask, top.ask_qty) == (
                number(raw["b"]),
                number(raw["B"]),
                number(raw["a"]),
                number(raw["A"]),
            )
            assert (top.update_id, top.event_ms, top.tx_ms, top.venue_tag) == (
                raw["u"],
                raw["E"],
                raw["T"],
                raw["st"],
            )
        elif isinstance(result, DepthEvent):
            delta = result.delta
            assert (delta.first_id, delta.last_id, delta.prev_id) == (raw["U"], raw["u"], raw["pu"])
            assert (delta.event_ms, delta.tx_ms) == (raw["E"], raw["T"])
            assert list(delta.bids) == [(number(p), number(q)) for p, q in raw["b"]]
            assert list(delta.asks) == [(number(p), number(q)) for p, q in raw["a"]]
        elif isinstance(result, MarkPriceEvents):
            (tick,) = result.ticks
            assert (tick.mark, tick.index, tick.estimated_settle) == (
                number(raw["p"]),
                number(raw["i"]),
                number(raw["P"]),
            )
            assert tick.funding_rate == number(raw["r"])
            assert (tick.event_ms, tick.next_funding_ms) == (raw["E"], raw["T"])
        elif isinstance(result, KlineEvent):
            inner = raw["k"]
            assert result.bar.open_time_ms == inner["t"]
            assert result.bar.close_time_ms == inner["T"]
            assert result.bar.volume == number(inner["v"])
            assert result.bar.quote_volume == number(inner["q"])
            assert result.closed is inner["x"]
        else:
            continue
        checked += 1
    assert checked >= 20


# --- the two big mark price arrays --------------------------------------------------------------


def array_rows(array_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(load_mark_arrays()[array_id])["data"]
    return rows


@pytest.mark.parametrize(
    ("array_id", "rows"), [("mark_array_745_rows", 745), ("mark_array_217_rows", 217)]
)
def test_a_whole_mark_price_array_decodes_with_every_row_and_nothing_rejected(
    array_id: str, rows: int
) -> None:
    result = DECODER.decode(load_mark_arrays()[array_id])
    assert isinstance(result, MarkPriceEvents)
    assert result.is_array is True
    assert result.stream == "!markPrice@arr@1s"
    assert (len(result.ticks), result.rejected, result.samples) == (rows, 0, ())
    raw = array_rows(array_id)
    assert [tick.symbol for tick in result.ticks] == [row["s"] for row in raw]
    for tick, row in zip(result.ticks, raw, strict=True):
        assert (tick.mark, tick.index) == (number(row["p"]), number(row["i"]))
        assert tick.funding_rate == number(row["r"])
        assert (tick.event_ms, tick.next_funding_ms, tick.venue_tag) == (
            row["E"],
            row["T"],
            row["st"],
        )
        assert tick.source is DataSource.STREAM


def test_the_array_rows_are_returned_as_given_ghosts_tags_and_non_ascii_symbols_included() -> None:
    """No listing here: ghost rows and ``st`` mismatches are the hub's to filter."""
    ticks: list[MarkPriceTick] = []
    for array_id in ("mark_array_745_rows", "mark_array_217_rows"):
        event = DECODER.decode(load_mark_arrays()[array_id])
        assert isinstance(event, MarkPriceEvents)
        ticks.extend(event.ticks)
    symbols = {tick.symbol for tick in ticks}
    assert len(ticks) == 962
    assert len(symbols) == 962
    ghosts = {
        "AERGOUSDT",
        "BDXNUSDT",
        "BNBBTC",
        "BTCSTUSDT",
        "EOSUSDT",
        "FRONTUSDT",
        "MATICUSDT",
        "SXPUSDT",
    }
    assert ghosts <= symbols
    assert {"币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT"} <= symbols
    assert sum(1 for tick in ticks if tick.venue_tag == 2) == 30
    assert sum(1 for tick in ticks if tick.venue_tag == 1) == 932
    assert sum(1 for tick in ticks if tick.next_funding_ms == 0) == sum(
        1
        for array_id in ("mark_array_745_rows", "mark_array_217_rows")
        for row in array_rows(array_id)
        if row["T"] == 0
    )
    big = DECODER.decode(load_mark_arrays()["mark_array_745_rows"])
    small = DECODER.decode(load_mark_arrays()["mark_array_217_rows"])
    assert isinstance(big, MarkPriceEvents)
    assert isinstance(small, MarkPriceEvents)
    assert big.ticks[0] == MarkPriceTick(
        symbol="BTCUSDT",
        mark=Decimal("82784.44249275"),
        index=Decimal("82830.52847826"),
        next_funding_ms=1791648000000,
        event_ms=1791619780002,
        source=DataSource.STREAM,
        estimated_settle=Decimal("82790.00644481"),
        funding_rate=Decimal("-0.00000594"),
        venue_tag=1,
    )
    assert (big.ticks[-1].symbol, big.ticks[-1].mark) == ("FRONTUSDT", Decimal("0.45002205"))
    assert (small.ticks[0].symbol, small.ticks[0].next_funding_ms) == ("XAUUSDT", 1791633600000)
    assert (small.ticks[-1].symbol, small.ticks[-1].event_ms) == ("AKAMUSDT", 1791619780639)


def test_a_125_kb_array_decodes_inside_a_generous_smoke_bound() -> None:
    """Correctness is asserted above; this only catches an accidental quadratic (best of five)."""
    text = load_mark_arrays()["mark_array_745_rows"]
    assert len(text.encode("utf-8")) > 125_000
    clock = SystemClock()
    best_ns = 10**12
    for _ in range(5):
        started = clock.monotonic_ns()
        result = DECODER.decode(text)
        best_ns = min(best_ns, clock.monotonic_ns() - started)
        assert isinstance(result, MarkPriceEvents)
    assert best_ns < SMOKE_BOUND_NS


# --- consecutive frames --------------------------------------------------------------------------


def test_diff_depth_events_chain_pu_to_the_previous_u_on_both_hosts() -> None:
    for run_name in ("btcusdt_depth_chain", "coinm_depth_chain"):
        events = [DECODER.decode(text) for text in load_runs()[run_name]]
        assert len(events) == 20
        deltas = []
        for event in events:
            assert isinstance(event, DepthEvent), run_name
            deltas.append(event.delta)
        for earlier, later in pairwise(deltas):
            assert later.prev_id == earlier.last_id
            assert later.first_id <= later.last_id
            assert later.first_id > later.prev_id
            assert later.event_ms >= earlier.event_ms
    assert load_runs()["coinm_depth_chain"] != load_runs()["btcusdt_depth_chain"]


def test_a_run_of_book_ticker_frames_has_strictly_rising_update_ids_and_event_times() -> None:
    tops = []
    for text in load_runs()["btcusdt_book_ticker_run"]:
        event = DECODER.decode(text)
        assert isinstance(event, BookTopEvent)
        assert event.stream == "btcusdt@bookTicker"
        tops.append(event.top)
    assert len(tops) == 50
    assert all(later.update_id > earlier.update_id for earlier, later in pairwise(tops))
    assert all(later.event_ms >= earlier.event_ms for earlier, later in pairwise(tops))
    assert all(top.bid < top.ask and top.bid_qty > 0 for top in tops)


def test_the_aggregate_window_mixes_both_venues_and_every_row_is_a_book_top() -> None:
    events = [DECODER.decode(text) for text in load_runs()["all_book_ticker_window"]]
    assert len(events) == 150
    tops = []
    for event in events:
        assert isinstance(event, BookTopEvent)
        assert event.stream == "!bookTicker"
        tops.append(event.top)
    assert {top.venue_tag for top in tops} == {1, 2}
    assert len({top.symbol for top in tops}) > 100
    # E is T or one millisecond later (1,507 of 9,253 rows; once 23 ms): the push adds no real delay
    assert all(0 <= top.event_ms - top.tx_ms <= MAX_PUSH_DELAY_MS for top in tops)


# --- the family inventory ----------------------------------------------------------------------


def test_all_four_contract_families_and_both_hosts_are_covered_by_real_frames() -> None:
    seen = {item.family for item in load_samples().values()}
    assert {"usdm_perpetual", "tradfi", "quarterly", "coinm_dstream", "coinm_fstream"} <= seen
    assert len(family("trading_session")) == 6
    assert len(family("unread")) == 9
    assert len(family("control")) == 9


@pytest.mark.parametrize(
    ("sample_id", "symbol"),
    [("unknown_agg_trade_usdm", "BTCUSDT"), ("unknown_agg_trade_coinm", "BTCUSD_PERP")],
)
def test_captured_aggregate_print_is_now_a_readonly_display_input(
    sample_id: str, symbol: str
) -> None:
    event = decode(sample_id)
    assert isinstance(event, AggregateTradeEvent)
    assert event.trade.symbol == symbol
    assert event.trade.aggregate_id >= 0
    assert event.trade.price > 0
    assert event.trade.quantity > 0
