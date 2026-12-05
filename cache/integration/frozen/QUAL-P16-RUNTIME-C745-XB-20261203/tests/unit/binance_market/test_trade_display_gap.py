"""The actual P6 Trade ingress gap on the existing Phase 3 decoder."""

import json
from dataclasses import asdict
from decimal import Decimal

import pytest

from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader_domain.market_ports import MalformedFrame, UnknownEvent


@pytest.mark.parametrize(("symbol", "venue_tag"), [("BTCUSDT", 1), ("BTCUSD_PERP", 2)])
def test_all_market_ticker_reaches_typed_ingress(symbol: str, venue_tag: int) -> None:
    payload = {
        "e": "24hrTicker",
        "E": 1_790_000_000_100,
        "s": symbol,
        "st": venue_tag,
        "p": "100.5",
        "P": "0.5",
        "w": "19950.25",
        "c": "20100.5",
        "Q": "2",
        "o": "20000",
        "h": "20200",
        "l": "19800",
        "v": "1000",
        "q": "20000000",
        "O": 1_789_913_600_000,
        "C": 1_790_000_000_000,
        "F": 40,
        "L": 80,
        "n": 41,
    }
    result = BinanceStreamDecoder().decode(json.dumps({"stream": "!ticker@arr", "data": [payload]}))
    assert not isinstance(result, UnknownEvent), "required all-market 24h stream is still unread"
    assert not isinstance(result, MalformedFrame)
    parsed = asdict(result)
    assert parsed["ticks"][0]["symbol"] == symbol
    assert parsed["ticks"][0]["last_price"] == Decimal("20100.5")
    assert parsed["ticks"][0]["venue_tag"] == venue_tag


@pytest.mark.parametrize(("symbol", "venue_tag"), [("BTCUSDT", 1), ("BTCUSD_PERP", 2)])
def test_selected_aggregate_print_reaches_typed_ingress(symbol: str, venue_tag: int) -> None:
    payload = {
        "e": "aggTrade",
        "E": 1_790_000_000_100,
        "T": 1_790_000_000_090,
        "s": symbol,
        "st": venue_tag,
        "a": 50,
        "p": "20100.5",
        "q": "2",
        "f": 40,
        "l": 41,
        "m": True,
    }
    stream = f"{symbol.lower()}@aggTrade"
    result = BinanceStreamDecoder().decode(json.dumps({"stream": stream, "data": payload}))
    assert not isinstance(result, UnknownEvent), "required selected-symbol prints are still unread"
    assert not isinstance(result, MalformedFrame)
    parsed = asdict(result)
    assert parsed["trade"]["symbol"] == symbol
    assert parsed["trade"]["aggregate_id"] == 50
    assert parsed["trade"]["price"] == Decimal("20100.5")
    assert parsed["trade"]["buyer_maker"] is True
    assert parsed["trade"]["venue_tag"] == venue_tag
