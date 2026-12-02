"""All saved MV8 public/business frame types, native control encoding and MV6 replay."""

import json
from decimal import Decimal

import pytest

from tests.unit.adapters.okx.support import capture
from trader.adapters.okx.endpoints import TIMEFRAME_OF_INTERVAL
from trader.adapters.okx.parse_market import OkxCandle, OkxFunding, OkxMarkPrice, OkxTicker
from trader.adapters.okx.stream_catalog import OkxTopic, candle_topic, plan_controls
from trader.adapters.okx.stream_codec import (
    OkxDataEvent,
    OkxLiquidation,
    OkxTradeDetail,
    decode_frame,
)
from trader_domain.candles import Timeframe
from trader_domain.market_ports import MalformedFrame, UnknownEvent
from trader_domain.stream_seam import ControlDialect, DialectReply, StreamRoute, encode_control
from trader_domain.ws_book import OkxBookChannel, OkxBookFrame, OkxBookSync, Resync


def _event(message: object, route: StreamRoute | None = None) -> OkxDataEvent:
    value = decode_frame(json.dumps(message), route=route)
    assert isinstance(value, OkxDataEvent), value
    return value


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("ws_tickers_btc.json", OkxTicker),
        ("ws_funding_rate_btc.json", OkxFunding),
        ("ws_mark_price_btc.json", OkxMarkPrice),
        ("ws_trades_btc.json", OkxTradeDetail),
        ("ws_liquidation_orders_swap.json", OkxLiquidation),
        ("ws_candle1m_btc_business.json", OkxCandle),
        ("ws_books_btc.json", OkxBookFrame),
        ("ws_books5_btc.json", OkxBookFrame),
        ("ws_bbo_tbt_btc.json", OkxBookFrame),
    ],
)
def test_every_captured_data_frame_retains_rows_and_native_units(
    name: str, kind: type[object]
) -> None:
    events = [_event(row["msg"]) for row in capture(name)["frames"] if row.get("dir") != "out"]
    assert events
    for event in events:
        assert event.values
        assert all(isinstance(value, kind) for value in event.values)
    if kind is OkxTradeDetail:
        for event in events:
            for value in event.values:
                assert isinstance(value, OkxTradeDetail)
                assert value.count >= 1
                assert value.seq_id >= 0
                assert type(value.trade.size) is Decimal


@pytest.mark.parametrize(
    ("name", "channel"),
    [
        ("ws_books_btc.json", OkxBookChannel.BOOKS),
        ("ws_books5_btc.json", OkxBookChannel.BOOKS5),
        ("ws_bbo_tbt_btc.json", OkxBookChannel.BBO_TBT),
    ],
)
def test_real_book_frames_feed_existing_mv6_sync_without_cursor_or_contract_conversion(
    name: str, channel: OkxBookChannel
) -> None:
    sync = OkxBookSync("BTC-USDT-SWAP", channel)
    for row in capture(name)["frames"]:
        if row.get("dir") == "out":
            continue
        event = decode_frame(json.dumps(row["msg"]))
        assert isinstance(event, OkxDataEvent)
        assert len(event.values) == 1
        frame = event.values[0]
        assert isinstance(frame, OkxBookFrame)
        outcome = sync.apply(frame)
        assert not isinstance(outcome, Resync), outcome
        assert sync.last_confirmed_ms == frame.ts_ms
    view = sync.view()
    assert view is not None
    assert view.bids


def test_business_candle_confirmations_and_route_do_not_depend_on_subscribe_ack() -> None:
    raw = capture("ws_candle1m_btc_business.json")["frames"]
    events = [_event(row["msg"], StreamRoute.OKX_BUSINESS) for row in raw]
    confirmations: list[bool] = []
    for event in events:
        for value in event.values:
            assert isinstance(value, OkxCandle)
            confirmations.append(value.confirmed)
    assert confirmations == [
        False,
        False,
        False,
        True,
        False,
    ]
    assert isinstance(
        decode_frame(json.dumps(raw[0]["msg"]), route=StreamRoute.OKX_PUBLIC), MalformedFrame
    )


def test_native_okx_controls_encode_objects_and_keep_business_public_separate() -> None:
    ticker = OkxTopic("tickers", "BTC-USDT-SWAP")
    liquidation = OkxTopic("liquidation-orders")
    candle = candle_topic("BTC-USDT-SWAP", Timeframe.M1)
    controls = plan_controls(
        (ticker.name, liquidation.name), route=StreamRoute.OKX_PUBLIC, first_request_id=1
    )
    assert controls[0].dialect is ControlDialect.OKX
    assert json.loads(encode_control(controls[0])) == {
        "id": "1",
        "op": "subscribe",
        "args": [
            {"channel": "tickers", "instId": "BTC-USDT-SWAP"},
            {"channel": "liquidation-orders", "instType": "SWAP"},
        ],
    }
    assert candle.route is StreamRoute.OKX_BUSINESS
    assert candle_topic("BTC-USDT-SWAP", Timeframe.D1).channel == "candle1Dutc"
    with pytest.raises(ValueError, match="route"):
        plan_controls((ticker.name, candle.name), route=StreamRoute.OKX_PUBLIC, first_request_id=1)


@pytest.mark.parametrize("interval", tuple(TIMEFRAME_OF_INTERVAL))
def test_bare_interval_is_never_a_vendor_channel_and_prefixed_candle_is_business(
    interval: str,
) -> None:
    symbol = "BTC-USDT-SWAP"
    with pytest.raises(ValueError, match="unknown public OKX channel"):
        OkxTopic(interval, symbol)
    with pytest.raises(ValueError, match="unknown public OKX channel"):
        OkxTopic.parse(f"{interval}:{symbol}")
    with pytest.raises(ValueError, match="unknown public OKX channel"):
        plan_controls((f"{interval}:{symbol}",), route=StreamRoute.OKX_PUBLIC, first_request_id=1)
    raw = capture("ws_candle1m_btc_business.json")["frames"][0]["msg"]
    raw["arg"]["channel"] = interval
    assert isinstance(decode_frame(json.dumps(raw)), UnknownEvent)
    candle = OkxTopic(f"candle{interval}", symbol)
    assert candle.timeframe is TIMEFRAME_OF_INTERVAL[interval]
    assert candle.route is StreamRoute.OKX_BUSINESS
    assert OkxTopic.parse(candle.name) == candle
    controls = plan_controls((candle.name,), route=StreamRoute.OKX_BUSINESS, first_request_id=1)
    assert json.loads(encode_control(controls[0]))["args"][0]["channel"] == f"candle{interval}"


@pytest.mark.parametrize(
    "name",
    [
        "orders:BTC-USDT-SWAP",
        "tickers:BTC-USDT-SWAP,instType=SPOT",
        "liquidation-orders:instType=SPOT",
        "tickers:币安人生-USDT-SWAP",
        "candle7m:BTC-USDT-SWAP",
    ],
)
def test_catalogue_refuses_private_unknown_or_noncanonical_topics(name: str) -> None:
    with pytest.raises(ValueError, match=r"OKX|public|selector|spelling|instrument"):
        OkxTopic.parse(name)


@pytest.mark.parametrize(
    "wire",
    [
        "",
        "[]",
        "null",
        "{broken",
        '{"arg":{"channel":"books","instId":"BTC-USDT-SWAP"},"data":[{}]}',
        '{"arg":{"channel":"tickers","instId":"BTC-USDT-SWAP"},"data":[]}',
        '{"arg":{"channel":"candle1m","instId":"BTC-USDT-SWAP"},"data":[["0","1","1","1","1","1","1","1",{}]]}',
    ],
)
def test_malformed_frames_are_observable_and_never_wire_exceptions(wire: str) -> None:
    assert isinstance(decode_frame(wire), MalformedFrame)


def test_unknown_channel_and_native_text_pong_remain_distinct() -> None:
    assert isinstance(
        decode_frame('{"arg":{"channel":"future-public-feed","instId":"BTC-USDT-SWAP"},"data":[]}'),
        UnknownEvent,
    )
    assert isinstance(decode_frame("pong"), DialectReply)


def test_wrong_instrument_never_publishes_under_requested_topic() -> None:
    raw = capture("ws_tickers_btc.json")["frames"][0]["msg"]
    raw["data"][0]["instId"] = "ETH-USDT-SWAP"
    assert isinstance(decode_frame(json.dumps(raw)), MalformedFrame)
