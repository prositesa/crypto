"""Actual unsigned loopback HTTP, original receipts, shared weights and display units."""

import asyncio
from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest

from tests.unit.binance_market.rest_support import LoopbackMarket, loopback_market
from tests.unit.binance_read.fake_exchange import json_reply
from tests.unit.binance_read.rig import loopback_rig
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_market_rest import (
    parse_trade_open_interest,
    parse_trade_tickers_24h,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.trade_display import TradeVolumeUnit


def _payload(symbol: str) -> dict[str, object]:
    return {
        "symbol": symbol,
        "pair": "BTCUSD",
        "priceChange": "100.5",
        "priceChangePercent": "0.5",
        "weightedAvgPrice": "19950.25",
        "lastPrice": "20100.5",
        "lastQty": "2",
        "openPrice": "20000",
        "highPrice": "20200",
        "lowPrice": "19800",
        "volume": "1000",
        "quoteVolume": "20000000",
        "baseVolume": "7.25",
        "openTime": 1_789_913_600_000,
        "closeTime": 1_790_000_000_000,
        "firstId": 40,
        "lastId": 80,
        "count": 41,
        "newExchangeField": "ignored",
    }


def _scenario(body: Callable[[LoopbackMarket], Awaitable[None]]) -> None:
    async def main() -> None:
        with loopback_rig() as rig:
            market = loopback_market(rig)
            try:
                await body(market)
            finally:
                await market.transport.aclose()
                await market.adapter.close()

    asyncio.run(main())


@pytest.mark.parametrize(
    ("venue", "host", "path", "symbol", "counter", "unit"),
    [
        (
            ContractVenue.USD_M,
            HostKind.FUTURES,
            "/fapi/v1/ticker/24hr",
            "BTCUSDT",
            Decimal(20000000),
            TradeVolumeUnit.BASE_QUOTE,
        ),
        (
            ContractVenue.COIN_M,
            HostKind.COIN_M,
            "/dapi/v1/ticker/24hr",
            "BTCUSD_PERP",
            Decimal("7.25"),
            TradeVolumeUnit.CONTRACT_BASE,
        ),
    ],
)
def test_all_symbol_seed_uses_original_unsigned_shared_budget_read(
    venue: ContractVenue,
    host: HostKind,
    path: str,
    symbol: str,
    counter: Decimal,
    unit: TradeVolumeUnit,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        peer = market.futures if venue is ContractVenue.USD_M else market.coin_m
        peer.route(path, lambda _request: json_reply([_payload(symbol)]))
        before = market.rig.clock.monotonic_ns()
        read = await market.client.fetch_trade_tickers_24h(venue=venue)
        after = market.rig.clock.monotonic_ns()
        assert before <= read.body_available_mono_ns <= after
        assert read.venue is venue
        assert len(read.ticks) == 1
        ticker = read.ticks[0]
        assert ticker.symbol == symbol
        assert ticker.volume == Decimal(1000)
        assert ticker.counter_volume == counter
        assert ticker.volume_unit is unit
        assert ticker.last_price == Decimal("20100.5")
        assert ticker.close_time_ms == 1_790_000_000_000
        assert market.budgets[host].snapshot().own_in_window == 40
        (sent,) = peer.requests
        assert sent.method == "GET"
        assert sent.path == path
        assert sent.query == {}
        assert sent.has_api_key_header is False
        assert market.rig.spot.requests == []
        assert market.client.diagnostics().faults == {}

    _scenario(body)


@pytest.mark.parametrize(
    ("venue", "host", "path", "symbol"),
    [
        (ContractVenue.USD_M, HostKind.FUTURES, "/fapi/v1/openInterest", "BTCUSDT"),
        (ContractVenue.COIN_M, HostKind.COIN_M, "/dapi/v1/openInterest", "BTCUSD_PERP"),
    ],
)
def test_selected_interest_correlates_symbol_and_charges_shared_pool_once(
    venue: ContractVenue,
    host: HostKind,
    path: str,
    symbol: str,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        peer = market.futures if venue is ContractVenue.USD_M else market.coin_m
        peer.route(
            path,
            lambda _request: json_reply(
                {
                    "symbol": symbol,
                    "openInterest": "25.125",
                    "time": 1_790_000_000_000,
                }
            ),
        )
        before = market.rig.clock.monotonic_ns()
        read = await market.client.fetch_trade_open_interest(venue=venue, symbol=symbol)
        assert before <= read.body_available_mono_ns <= market.rig.clock.monotonic_ns()
        assert read.interest.symbol == symbol
        assert read.interest.venue is venue
        assert read.interest.quantity == Decimal("25.125")
        assert market.budgets[host].snapshot().own_in_window == 1
        (sent,) = peer.requests
        assert sent.query == {"symbol": symbol}
        assert sent.has_api_key_header is False

    _scenario(body)


def test_wrong_symbol_interest_is_rejected_after_the_real_charged_request() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(
            "/fapi/v1/openInterest",
            lambda _request: json_reply(
                {
                    "symbol": "OTHERUSDT",
                    "openInterest": "25",
                    "time": 1_790_000_000_000,
                }
            ),
        )
        with pytest.raises(MarketRestError) as caught:
            await market.client.fetch_trade_open_interest(
                venue=ContractVenue.USD_M, symbol="BTCUSDT"
            )
        assert caught.value.fault is MarketRestFault.UNREADABLE
        assert market.budgets[HostKind.FUTURES].snapshot().own_in_window == 1
        assert len(market.futures.requests) == 1

    _scenario(body)


@pytest.mark.parametrize(
    "venue", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
def test_foreign_venue_is_refused_before_reading_ticker_or_interest_fields(
    venue: ContractVenue,
) -> None:
    with pytest.raises(ValueError, match="not to Binance"):
        parse_trade_tickers_24h(venue, [None])
    with pytest.raises(ValueError, match="not to Binance"):
        parse_trade_open_interest(venue, None, symbol="BTCUSDT")
