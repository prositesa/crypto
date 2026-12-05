"""The market client against the loopback fake hosts (Phase 3, task T8): the real stdlib transport.

Two plaintext fake servers on 127.0.0.1 stand for ``fapi`` and ``dapi``. They record every request,
so these tests see what really went on the wire: only GET, no key header, no signature, no
timestamp; the right host for each family; the symbol of a Chinese-named contract percent-encoded
and read back. They answer the situations the plan names: 429 with ``Retry-After``, 418, HTTP 200
with an empty depth, a removed path with an HTML 404, and ``premiumIndex`` as an object and as an
array. The bodies are the CAPTURED ones of ``rest_data``.
"""

import asyncio
import gc
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import (
    FORMING_CLOSE_MS,
    LoopbackMarket,
    decoded,
    loopback_market,
    raw_body,
)
from tests.unit.binance_read.fake_exchange import Fault, Reply, Route, error_reply, json_reply
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from trader.adapters.binance.endpoints import HostKind
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.venues import BINANCE_SEGMENTS

LATE = FORMING_CLOSE_MS + 600_000
HTML = raw_body("html_404_cloudfront.html")


def scenario[T](body: Callable[[LoopbackMarket], Awaitable[T]], *, now_ms: int | None = None) -> T:
    """Run ``body`` against a market client on the fake hosts; close everything, collect garbage."""

    async def main() -> T:
        with loopback_rig() as rig:
            market = loopback_market(rig, now_ms=now_ms)
            try:
                return await body(market)
            finally:
                await market.transport.aclose()
                await market.adapter.close()
                gc.collect()

    return asyncio.run(main())


async def failure_of(call: Awaitable[object]) -> MarketRestError:
    """The ``MarketRestError`` the awaited call raises (the test fails if it returns)."""
    with pytest.raises(MarketRestError) as caught:
        await call
    return caught.value


def fixed(body: bytes) -> Route:
    """A route that answers HTTP 200 with ``body``."""
    return lambda _request: Reply(body=body)


def respond_all(rig: LoopbackRig) -> None:
    """Serve every market path of both fakes with its captured body."""
    for fake, routes in (
        (
            rig.futures,
            {
                "/fapi/v1/time": "server_time.json",
                "/fapi/v1/exchangeInfo": "exchange_info_fapi.json",
                "/fapi/v1/depth": "depth_btcusdt_l100.json",
                "/fapi/v1/klines": "klines_btcusdt_1m_last40.json",
                "/fapi/v1/ticker/bookTicker": "book_tickers_fapi.json",
                "/fapi/v1/premiumIndex": "premium_index_fapi.json",
                "/fapi/v1/tradingSchedule": "trading_schedule.json",
            },
        ),
        (
            rig.coin_m,
            {
                "/dapi/v1/exchangeInfo": "exchange_info_dapi.json",
                "/dapi/v1/depth": "depth_btcusd_perp_l5.json",
                "/dapi/v1/klines": "klines_btcusd_perp_1m_l3.json",
                "/dapi/v1/ticker/bookTicker": "book_tickers_dapi.json",
                "/dapi/v1/premiumIndex": "premium_index_dapi.json",
            },
        ),
    ):
        for path, name in routes.items():
            fake.route(path, fixed(raw_body(name)))


async def read_everything(market: LoopbackMarket) -> None:
    client = market.client
    await client.fetch_server_time()
    for venue in BINANCE_SEGMENTS:
        await client.fetch_listing(venue)
        await client.fetch_book_tickers(venue)
        await client.fetch_mark_prices(venue)
    await client.fetch_depth(ContractVenue.USD_M, "BTCUSDT", 100)
    await client.fetch_depth(ContractVenue.COIN_M, "BTCUSD_PERP", 5)
    await client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
    await client.fetch_klines(ContractVenue.COIN_M, "BTCUSD_PERP", "1m", 499, 1_791_619_999_999)
    await client.fetch_trading_schedule()


def test_every_read_is_a_plain_get_without_a_key_a_signature_or_a_timestamp() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        await read_everything(market)
        for fake in (market.futures, market.coin_m):
            assert fake.requests, "each host was asked"
            assert fake.methods_seen() == {"GET"}
            for request in fake.requests:
                assert not request.has_api_key_header
                assert not {"signature", "timestamp", "recvWindow"} & set(request.query)

    scenario(body, now_ms=LATE)


def test_each_family_is_read_from_its_own_host() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        await read_everything(market)
        assert {request.path for request in market.futures.requests} == {
            "/fapi/v1/time",
            "/fapi/v1/exchangeInfo",
            "/fapi/v1/ticker/bookTicker",
            "/fapi/v1/premiumIndex",
            "/fapi/v1/depth",
            "/fapi/v1/klines",
            "/fapi/v1/tradingSchedule",
        }
        assert {request.path for request in market.coin_m.requests} == {
            "/dapi/v1/exchangeInfo",
            "/dapi/v1/ticker/bookTicker",
            "/dapi/v1/premiumIndex",
            "/dapi/v1/depth",
            "/dapi/v1/klines",
        }

    scenario(body, now_ms=LATE)


def test_the_weights_of_one_of_each_read_go_to_one_pool() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        await read_everything(market)
        # time 1, listings 1 + 1, books 5 + 5, marks 10 + 10, depth 5 + 2, klines 2 + 2, schedule 5
        assert market.used() == 1 + 2 + 10 + 20 + 7 + 4 + 5
        assert market.budgets[HostKind.COIN_M].snapshot().own_in_window == market.used()

    scenario(body, now_ms=LATE)


def test_the_klines_of_dapi_are_asked_with_symbol_interval_limit_and_end_time_only() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        await market.client.fetch_klines(
            ContractVenue.COIN_M, "BTCUSD_PERP", "15m", 499, 1_791_619_999_999
        )
        (request,) = market.coin_m.requests
        assert request.query == {
            "symbol": "BTCUSD_PERP",
            "interval": "15m",
            "limit": "499",
            "endTime": "1791619999999",
        }

    scenario(body, now_ms=LATE)


def test_a_chinese_named_symbol_travels_percent_encoded_and_arrives_whole() -> None:
    async def body(market: LoopbackMarket) -> None:
        rows = decoded("depth_btcusdt_l100.json")
        for side in ("bids", "asks"):
            rows[side] = rows[side][:5]
        market.futures.respond("/fapi/v1/depth", rows)
        await market.client.fetch_depth(ContractVenue.USD_M, "币安人生USDT", 5)
        (request,) = market.futures.requests
        assert request.query["symbol"] == "币安人生USDT"
        assert "%" in request.raw_query  # the wire form is percent-encoded UTF-8 (BX-ENV-07)

    scenario(body)


# --- the situations the plan names ----------------------------------------------------------------


def test_a_429_with_retry_after_is_throttled_for_that_long() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.coin_m.fail(
            "/dapi/v1/ticker/bookTicker",
            error_reply(429, -1003, "SYNTHETIC", headers=(("Retry-After", "5"),)),
        )
        error = await failure_of(market.client.fetch_book_tickers(ContractVenue.COIN_M))
        assert error.fault is MarketRestFault.THROTTLED
        assert error.http_status == 429
        assert 4 * NS_PER_S < (error.retry_after_ns or 0) <= 5 * NS_PER_S
        assert market.used() == 5  # charged
        # the next call is refused locally, on EITHER host: nothing reaches a server
        market.futures.respond("/fapi/v1/time", {"serverTime": 1_791_619_348_938})
        refused = await failure_of(market.client.fetch_server_time())
        assert refused.fault is MarketRestFault.THROTTLED
        assert refused.http_status is None
        assert market.futures.requests == []

    scenario(body)


def test_a_418_is_a_ban_and_no_host_is_asked_again() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.fail(
            "/fapi/v1/premiumIndex",
            error_reply(418, -1003, "SYNTHETIC", headers=(("Retry-After", "120"),)),
        )
        market.coin_m.respond("/dapi/v1/premiumIndex", decoded("premium_index_dapi.json"))
        error = await failure_of(market.client.fetch_mark_prices(ContractVenue.USD_M))
        assert error.fault is MarketRestFault.BANNED
        assert error.http_status == 418
        assert 119 * NS_PER_S < (error.retry_after_ns or 0) <= 120 * NS_PER_S
        refused = await failure_of(market.client.fetch_mark_prices(ContractVenue.COIN_M))
        assert refused.fault is MarketRestFault.BANNED  # the ban covers every host
        assert market.coin_m.requests == []

    scenario(body)


def test_http_200_with_an_empty_depth_is_a_valid_snapshot() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.coin_m.respond("/dapi/v1/depth", decoded("depth_btcusd_260925_expired.json"))
        snapshot = await market.client.fetch_depth(ContractVenue.COIN_M, "BTCUSD_260925", 1000)
        assert (snapshot.bids, snapshot.asks) == ((), ())
        assert market.client.diagnostics().faults == {}

    scenario(body)


def test_a_removed_path_answers_an_html_404_which_is_unreadable_and_not_a_crash() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.fail("/fapi/v1/tradingSchedule", Reply(status=404, body=HTML))
        error = await failure_of(market.client.fetch_trading_schedule())
        assert error.fault is MarketRestFault.UNREADABLE
        assert error.http_status == 404
        assert market.used() == 5  # the failed call stays charged

    scenario(body)


def test_premium_index_is_read_whether_the_host_sends_an_object_or_an_array() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.respond("/fapi/v1/premiumIndex", decoded("premium_index_fapi_single.json"))
        market.coin_m.respond("/dapi/v1/premiumIndex", decoded("premium_index_dapi_single.json"))
        usd = await market.client.fetch_mark_prices(ContractVenue.USD_M)
        coin = await market.client.fetch_mark_prices(ContractVenue.COIN_M)
        assert [tick.symbol for tick in usd.ticks] == ["BTCUSDT"]
        assert [tick.symbol for tick in coin.ticks] == ["BTCUSD_PERP"]
        market.futures.respond("/fapi/v1/premiumIndex", decoded("premium_index_fapi.json"))
        assert len((await market.client.fetch_mark_prices(ContractVenue.USD_M)).ticks) == 12

    scenario(body)


def test_an_invalid_symbol_is_rejected_by_the_exchange_and_the_call_stays_charged() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.coin_m.fail("/dapi/v1/klines", error_reply(400, -1121, "Invalid symbol."))
        error = await failure_of(
            market.client.fetch_klines(ContractVenue.COIN_M, "NOPEUSD_PERP", "1m", 499, None)
        )
        assert error.fault is MarketRestFault.REJECTED
        assert (error.http_status, error.exchange_code) == (400, -1121)
        assert market.used() == 2

    scenario(body, now_ms=LATE)


def test_a_connection_reset_after_the_request_is_unreachable_and_charged() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.fail("/fapi/v1/time", Reply(fault=Fault.RESET))
        error = await failure_of(market.client.fetch_server_time())
        assert error.fault in {MarketRestFault.UNREACHABLE, MarketRestFault.TIMEOUT}
        assert market.used() == 1

    scenario(body)


def test_a_truncated_body_is_not_data() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.fail("/fapi/v1/ticker/bookTicker", Reply(body=b"[", fault=Fault.TRUNCATE))
        error = await failure_of(market.client.fetch_book_tickers(ContractVenue.USD_M))
        assert error.fault in {MarketRestFault.UNREADABLE, MarketRestFault.UNREACHABLE}

    scenario(body)


# --- the used-weight header on the wire -----------------------------------------------------------


def test_the_header_of_book_ticker_is_ignored_and_the_header_of_time_is_adopted() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(
            "/fapi/v1/ticker/bookTicker",
            lambda _: json_reply(
                decoded("book_tickers_fapi.json"), headers=(("X-MBX-USED-WEIGHT-1M", "777"),)
            ),
        )
        market.futures.respond("/fapi/v1/time", {"serverTime": 1_791_619_348_938})
        await market.client.fetch_book_tickers(ContractVenue.USD_M)
        assert market.budgets[HostKind.FUTURES].snapshot().observed_used is None
        await market.client.fetch_server_time()
        observed = market.budgets[HostKind.FUTURES].snapshot().observed_used
        assert observed is not None
        assert observed == market.futures.used_weight  # the fake's own running counter

    scenario(body)


def test_the_listing_of_a_host_that_sends_the_whole_body_is_read_in_full() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        listing = await market.client.fetch_listing(ContractVenue.COIN_M)
        assert len(listing.records) == 30
        assert listing.venue is ContractVenue.COIN_M

    scenario(body)


def test_the_read_returns_exactly_what_the_fake_held_not_a_cached_copy() -> None:
    async def body(market: LoopbackMarket) -> None:
        respond_all(market.rig)
        first: Any = await market.client.fetch_book_tickers(ContractVenue.USD_M)
        changed = decoded("book_tickers_fapi.json")
        changed[0]["bidPrice"] = "1.50"
        market.futures.respond("/fapi/v1/ticker/bookTicker", changed)
        second: Any = await market.client.fetch_book_tickers(ContractVenue.USD_M)
        assert first.tops[0].bid != second.tops[0].bid
        assert str(second.tops[0].bid) == "1.50"

    scenario(body)
