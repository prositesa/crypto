"""Exercise every MV8 endpoint through the real public port and the native transport seam."""

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.adapters.okx.support import payload, response, rig
from trader.adapters.okx import endpoints as ep
from trader_domain.candles import Timeframe
from trader_domain.market_ports import MarketRestError, MarketRestFault


@pytest.mark.parametrize(
    ("method", "name", "args", "kwargs", "endpoint"),
    [
        ("fetch_server_time", "time.json", (), {}, ep.SERVER_TIME),
        ("fetch_listing", "instruments_swap_btc.json", (), {}, ep.INSTRUMENTS),
        ("fetch_tickers", "tickers_swap_all_selected.json", (), {}, ep.TICKERS),
        (
            "fetch_funding",
            "funding_rate_btc.json",
            (),
            {"symbol": "BTC-USDT-SWAP"},
            ep.FUNDING_RATE,
        ),
        ("fetch_marks", "mark_price_btc.json", (), {"symbol": "BTC-USDT-SWAP"}, ep.MARK_PRICE),
        (
            "fetch_open_interest",
            "open_interest_btc.json",
            (),
            {"symbol": "BTC-USDT-SWAP"},
            ep.OPEN_INTEREST,
        ),
        ("fetch_price_limit", "price_limit_btc.json", ("BTC-USDT-SWAP",), {}, ep.PRICE_LIMIT),
        ("fetch_orderbook", "books_btc_sz50.json", ("BTC-USDT-SWAP",), {"limit": 50}, ep.ORDERBOOK),
        (
            "fetch_candles",
            "candles_btc_1m_l10.json",
            ("BTC-USDT-SWAP",),
            {"timeframe": Timeframe.M1, "limit": 10},
            ep.CANDLES,
        ),
        (
            "fetch_candles",
            "history_candles_btc_1h_l5.json",
            ("BTC-USDT-SWAP",),
            {"timeframe": Timeframe.H1, "limit": 5, "history": True},
            ep.HISTORY_CANDLES,
        ),
        ("fetch_trades", "trades_btc_l20.json", ("BTC-USDT-SWAP",), {"limit": 20}, ep.TRADES),
        (
            "fetch_funding_history",
            "funding_rate_history_btc_l10.json",
            ("BTC-USDT-SWAP",),
            {"limit": 10},
            ep.FUNDING_HISTORY,
        ),
        (
            "fetch_position_tiers",
            "position_tiers_btc_isolated.json",
            ("BTC-USDT-SWAP",),
            {"inst_family": "BTC-USDT", "quantity_step": Decimal("0.01")},
            ep.POSITION_TIERS,
        ),
        ("fetch_system_status", "system_status.json", (), {}, ep.SYSTEM_STATUS),
    ],
)
def test_each_native_public_method_sends_exact_table_path_once(
    method: str,
    name: str,
    args: tuple[object, ...],
    kwargs: dict[str, Any],
    endpoint: ep.ReadEndpoint,
) -> None:
    test = rig()
    test.transport.answer = response(payload(name))
    result = asyncio.run(getattr(test.client, method)(*args, **kwargs))
    assert result is not None
    assert len(test.transport.requests) == 1
    request = test.transport.requests[0]
    assert request.path == endpoint.path
    assert request.headers == ()
    assert request.max_response_bytes == test.read.settings.response_cap(endpoint.cap)
    query = dict(request.query)
    assert set(query) <= endpoint.params
    if "instType" in endpoint.required:
        assert query["instType"] == "SWAP"


@pytest.mark.parametrize(
    ("method", "args", "kwargs"),
    [
        ("fetch_orderbook", ("BTC-USDT-SWAP",), {"limit": True}),
        ("fetch_orderbook", ("BTC-USDT-SWAP",), {"limit": 401}),
        ("fetch_trades", ("BTC-USDT-SWAP",), {"limit": 501}),
        ("fetch_candles", ("BTC-USDT-SWAP",), {"timeframe": "1m"}),
        ("fetch_candles", ("BTC-USDT-SWAP",), {"timeframe": Timeframe.M1, "before_ms": -1}),
        (
            "fetch_position_tiers",
            ("BTC-USDT-SWAP",),
            {"inst_family": "ETH-USDT", "quantity_step": Decimal("0.01")},
        ),
    ],
)
def test_bad_request_is_refused_without_spending_or_sending(
    method: str, args: tuple[object, ...], kwargs: dict[str, Any]
) -> None:
    test = rig()
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(getattr(test.client, method)(*args, **kwargs))
    assert failure.value.fault is MarketRestFault.REJECTED
    assert test.transport.requests == []


def test_wrong_symbol_bulk_response_and_rejected_row_debt_never_become_successful_single_read() -> (
    None
):
    test = rig()
    test.transport.answer = response(payload("mark_price_btc.json"))
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(test.client.fetch_marks(symbol="ETH-USDT-SWAP"))
    assert failure.value.fault is MarketRestFault.UNREADABLE
    body = payload("tickers_swap_all_selected.json")
    body["data"][0]["ts"] = "bad"
    test.transport.answer = response(body)
    assert asyncio.run(test.client.fetch_tickers())
    assert test.client.diagnostics().rejected_rows == 1
