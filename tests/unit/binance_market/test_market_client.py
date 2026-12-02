"""The market REST client on the scripted transport (Phase 3, task T8): what it asks and returns.

No socket: ``ScriptedTransport`` answers from CAPTURED bodies (``rest_data``) and records every
request, ``ManualClock`` makes the budget exact. The failure mapping is in
``test_market_client_failures.py``, the loopback tests in ``test_market_client_loopback.py`` and the
shared pool in ``test_shared_budgets.py``.
"""

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import (
    FORMING_CLOSE_MS,
    FORMING_OPEN_MS,
    LATE_NOW_MS,
    START_UTC_NS,
    UNCERTAINTY_MS,
    ScriptedMarket,
    decoded,
    raw_body,
    scripted_market,
)
from tests.unit.binance_read.scripted import query_of, response
from trader.adapters.base import public_surface, write_names
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import (
    CLOCK_RETRY_NS,
    BinanceMarketClient,
    ExchangeNow,
)
from trader_domain.candles import PAGE_LIMIT, page_ends_history
from trader_domain.clock import NS_PER_MS, ClockOffsetUnavailableError
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault
from trader_domain.order_book import BookState, LocalOrderBook, SyncOutcome

FUTURES = "https://futures.example.invalid"
COIN_M = "https://coinm.example.invalid"
SERVER_TIME_MS = 1_791_619_348_938


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one call of a client in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def serve(rig: ScriptedMarket, path: str, name: str) -> None:
    """Answer ``path`` with the captured body ``name``."""
    rig.scripted.on(path, response(raw_body(name)))


def klines_by_limit(rig: ScriptedMarket, path: str, name: str) -> None:
    """Answer a klines request with the LAST ``limit`` rows of the captured page."""
    rows = decoded(name)

    def answer(request: Any) -> Any:
        limit = int(query_of(request)["limit"])
        return response(rows[-limit:])

    rig.scripted.on(path, answer)


# --- the port -----------------------------------------------------------------------------------


def test_the_client_satisfies_the_market_rest_port_with_the_same_parameter_names() -> None:
    rig = scripted_market()
    port: MarketRest = rig.client  # a type error under mypy --strict if the client does not fit
    assert isinstance(port, BinanceMarketClient)
    for name in (
        "fetch_listing",
        "fetch_depth",
        "fetch_klines",
        "fetch_book_tickers",
        "fetch_mark_prices",
        "fetch_trading_schedule",
        "fetch_server_time",
    ):
        wanted = list(inspect.signature(getattr(MarketRest, name)).parameters)
        found = list(inspect.signature(getattr(BinanceMarketClient, name)).parameters)
        assert found == wanted, name
        assert inspect.iscoroutinefunction(getattr(BinanceMarketClient, name))


# --- server time and the listing ----------------------------------------------------------------


def test_server_time_is_the_server_time_of_the_answer_for_weight_one() -> None:
    rig = scripted_market()
    serve(rig, "/fapi/v1/time", "server_time.json")
    assert run(rig.client.fetch_server_time) == SERVER_TIME_MS
    (request,) = rig.scripted.requests
    assert (request.origin, request.path, request.query) == (FUTURES, "/fapi/v1/time", ())
    assert rig.used() == 1


@pytest.mark.parametrize(
    ("venue", "origin", "path", "name", "count"),
    [
        (ContractVenue.USD_M, FUTURES, "/fapi/v1/exchangeInfo", "exchange_info_fapi.json", 35),
        (ContractVenue.COIN_M, COIN_M, "/dapi/v1/exchangeInfo", "exchange_info_dapi.json", 30),
    ],
)
def test_the_listing_of_each_host_is_read_from_its_own_host_for_weight_one(
    venue: ContractVenue, origin: str, path: str, name: str, count: int
) -> None:
    rig = scripted_market()
    serve(rig, path, name)
    listing = run(lambda: rig.client.fetch_listing(venue))
    assert listing.venue is venue
    assert len(listing.records) == count
    assert listing.fetched_utc_ns == rig.clock.now_utc_ns() == START_UTC_NS
    (request,) = rig.scripted.requests
    assert (request.origin, request.path, request.query) == (origin, path, ())
    assert rig.used() == 1


def test_the_listing_does_not_use_the_frozen_server_time_of_its_body() -> None:
    rig = scripted_market()
    serve(rig, "/fapi/v1/exchangeInfo", "exchange_info_fapi.json")
    listing = run(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    frozen_ns = decoded("exchange_info_fapi.json")["serverTime"] * NS_PER_MS
    assert listing.fetched_utc_ns != frozen_ns
    assert listing.fetched_utc_ns == START_UTC_NS


def test_listing_retains_the_same_exchange_info_rate_limits_without_another_request() -> None:
    rig = scripted_market()
    path = "/fapi/v1/exchangeInfo"
    assert rig.client.rate_limit_observation(ContractVenue.USD_M) is None
    body = decoded("exchange_info_fapi.json")
    rig.scripted.on(path, response(body))
    before = rig.clock.monotonic_ns()
    listing = run(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    get_observation = getattr(rig.client, "rate_limit_observation", None)
    assert callable(get_observation), "listing dropped the original rate-limit observation"
    observation = get_observation(ContractVenue.USD_M)
    assert observation is not None
    rows = body["rateLimits"]
    assert observation.weight_limit_per_minute == next(
        row["limit"] for row in rows if row["rateLimitType"] == "REQUEST_WEIGHT"
    )
    assert observation.order_limit_per_minute == next(
        row["limit"]
        for row in rows
        if row["rateLimitType"] == "ORDERS" and row["interval"] == "MINUTE"
    )
    assert observation.venue is listing.venue is ContractVenue.USD_M
    assert before <= observation.started_mono_ns <= rig.clock.monotonic_ns()
    assert len(rig.scripted.requests) == 1


def test_rate_observations_keep_each_binance_host_separate() -> None:
    rig = scripted_market()
    serve(rig, "/fapi/v1/exchangeInfo", "exchange_info_fapi.json")
    serve(rig, "/dapi/v1/exchangeInfo", "exchange_info_dapi.json")
    run(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    run(lambda: rig.client.fetch_listing(ContractVenue.COIN_M))
    for venue, name in (
        (ContractVenue.USD_M, "exchange_info_fapi.json"),
        (ContractVenue.COIN_M, "exchange_info_dapi.json"),
    ):
        observed = rig.client.rate_limit_observation(venue)
        assert observed is not None
        assert observed.venue is venue
        rows = decoded(name)["rateLimits"]
        assert observed.order_limit_per_minute == next(
            row["limit"]
            for row in rows
            if row["rateLimitType"] == "ORDERS" and row["interval"] == "MINUTE"
        )
    assert len(rig.scripted.requests) == 2


@pytest.mark.parametrize("damage", ["missing", "malformed", "duplicate"])
def test_new_listing_with_unusable_rates_revokes_the_old_observation(damage: str) -> None:
    rig = scripted_market()
    path = "/fapi/v1/exchangeInfo"
    body = decoded("exchange_info_fapi.json")
    rig.scripted.on(path, response(body))
    run(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    assert rig.client.rate_limit_observation(ContractVenue.USD_M) is not None
    if damage == "missing":
        body.pop("rateLimits")
    elif damage == "malformed":
        body["rateLimits"][0]["limit"] = "invalid"
    else:
        body["rateLimits"].append(dict(body["rateLimits"][0]))
    rig.scripted.on(path, response(body))
    assert run(lambda: rig.client.fetch_listing(ContractVenue.USD_M)).records
    assert rig.client.rate_limit_observation(ContractVenue.USD_M) is None
    assert len(rig.scripted.requests) == 2


def test_late_older_listing_does_not_replace_the_newer_rate_observation() -> None:
    rig = scripted_market()
    path = "/fapi/v1/exchangeInfo"
    older = decoded("exchange_info_fapi.json")
    newer = decoded("exchange_info_fapi.json")
    newer["rateLimits"][1]["limit"] -= 1
    hold = asyncio.Event()
    rig.scripted.hold = hold
    rig.scripted.on(
        path,
        lambda request: response(older if request is rig.scripted.requests[0] else newer),
    )

    async def exercise() -> None:
        first = asyncio.create_task(rig.client.fetch_listing(ContractVenue.USD_M))
        await rig.scripted.arrived.wait()
        rig.scripted.hold = None
        await rig.client.fetch_listing(ContractVenue.USD_M)
        hold.set()
        await first

    asyncio.run(exercise())
    current = rig.client.rate_limit_observation(ContractVenue.USD_M)
    assert current is not None
    assert current.order_limit_per_minute == newer["rateLimits"][1]["limit"]
    assert len(rig.scripted.requests) == 2


def test_the_listing_keeps_what_it_could_not_read_as_skipped_and_counts_it() -> None:
    rig = scripted_market()
    body = decoded("exchange_info_fapi.json")
    victim = body["symbols"][0]["symbol"]
    body["symbols"][0]["filters"] = []
    rig.scripted.on("/fapi/v1/exchangeInfo", response(body))
    listing = run(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    assert listing.skipped_symbols == (victim,)
    assert victim in listing.listed_symbols
    assert rig.client.diagnostics().rejected_rows == 1


# --- depth --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("venue", "origin", "path", "name", "symbol", "limit", "weight"),
    [
        (
            ContractVenue.USD_M,
            FUTURES,
            "/fapi/v1/depth",
            "depth_btcusdt_l100.json",
            "BTCUSDT",
            100,
            5,
        ),
        (
            ContractVenue.COIN_M,
            COIN_M,
            "/dapi/v1/depth",
            "depth_btcusd_perp_l5.json",
            "BTCUSD_PERP",
            5,
            2,
        ),
    ],
)
def test_a_depth_snapshot_is_asked_with_the_symbol_and_the_limit_and_remembers_the_limit(
    venue: ContractVenue,
    origin: str,
    path: str,
    name: str,
    symbol: str,
    limit: int,
    weight: int,
) -> None:
    rig = scripted_market()
    serve(rig, path, name)
    snapshot = run(lambda: rig.client.fetch_depth(venue, symbol, limit))
    assert snapshot.requested_limit == limit
    assert snapshot.last_update_id == decoded(name)["lastUpdateId"]
    (request,) = rig.scripted.requests
    assert (request.origin, request.path) == (origin, path)
    assert query_of(request) == {"symbol": symbol, "limit": str(limit)}
    assert rig.used() == weight


@pytest.mark.parametrize(
    ("limit", "weight"), [(5, 2), (10, 2), (20, 2), (50, 2), (100, 5), (500, 10), (1000, 20)]
)
def test_the_weight_charged_for_a_depth_snapshot_follows_the_limit(limit: int, weight: int) -> None:
    rig = scripted_market()
    body = decoded("depth_btcusdt_l100.json")
    for side in ("bids", "asks"):
        body[side] = body[side][:limit]
    rig.scripted.on("/fapi/v1/depth", response(body))
    run(lambda: rig.client.fetch_depth(ContractVenue.USD_M, "BTCUSDT", limit))
    assert rig.used() == weight


def test_a_thin_book_asked_with_a_large_limit_comes_out_complete() -> None:
    """Hand-off H2-F6, end to end: the limit travels from the request into the snapshot."""
    rig = scripted_market()
    serve(rig, "/fapi/v1/depth", "depth_naverusdt_thin_l1000.json")
    snapshot = run(lambda: rig.client.fetch_depth(ContractVenue.USD_M, "NAVERUSDT", 1000))
    assert (len(snapshot.bids), len(snapshot.asks)) == (112, 204)
    book = LocalOrderBook("NAVERUSDT", max_buffer_events=100, min_levels=10)
    assert book.load_snapshot(snapshot) is SyncOutcome.SEEDED
    view = book.view(None)
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (True, True)
    assert book.state is BookState.SEEDED
    assert rig.used() == 20


def test_an_expired_contract_answers_an_empty_snapshot_which_is_valid() -> None:
    rig = scripted_market()
    serve(rig, "/dapi/v1/depth", "depth_btcusd_260925_expired.json")
    snapshot = run(lambda: rig.client.fetch_depth(ContractVenue.COIN_M, "BTCUSD_260925", 1000))
    assert (snapshot.bids, snapshot.asks) == ((), ())
    assert rig.client.diagnostics().unreadable_answers == 0


def test_a_chinese_named_symbol_is_asked_as_it_is() -> None:
    rig = scripted_market()
    body = decoded("depth_btcusdt_l100.json")
    for side in ("bids", "asks"):
        body[side] = body[side][:5]
    rig.scripted.on("/fapi/v1/depth", response(body))
    run(lambda: rig.client.fetch_depth(ContractVenue.USD_M, "币安人生USDT", 5))
    (request,) = rig.scripted.requests
    assert query_of(request)["symbol"] == "币安人生USDT"


# --- klines -------------------------------------------------------------------------------------


def test_the_forming_bar_is_cut_with_the_exchange_time_and_its_uncertainty() -> None:
    now_ms = START_UTC_NS // NS_PER_MS  # 08:00:31, 28.0 s before the forming bar closes
    rig = scripted_market(now_ms=now_ms)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    page = run(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", PAGE_LIMIT, None)
    )
    assert page.forming_dropped is True
    assert len(page.bars) == 39
    assert page.bars[-1].open_time_ms == FORMING_OPEN_MS - 60_000
    assert all(bar.close_time_ms < FORMING_OPEN_MS for bar in page.bars)
    assert (page.venue, page.symbol, page.interval) == (ContractVenue.USD_M, "BTCUSDT", "1m")
    assert (page.requested_limit, page.end_ms) == (499, None)
    assert page.fetched_utc_ns == START_UTC_NS


@pytest.mark.parametrize(
    ("now_ms", "dropped", "count"),
    [
        (FORMING_CLOSE_MS + UNCERTAINTY_MS, False, 40),  # equal: closed
        (FORMING_CLOSE_MS + UNCERTAINTY_MS - 1, True, 39),  # one millisecond earlier: forming
        (FORMING_CLOSE_MS, True, 39),  # the clock reads the close but may be 147 ms ahead
        (FORMING_CLOSE_MS - 1, True, 39),
    ],
)
def test_a_bar_is_closed_exactly_when_its_close_time_is_at_most_now_minus_the_uncertainty(
    now_ms: int, dropped: bool, count: int
) -> None:
    rig = scripted_market(now_ms=now_ms)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    page = run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None))
    assert page.forming_dropped is dropped
    assert len(page.bars) == count


def test_a_page_that_ends_in_the_past_has_no_forming_bar() -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    rows = decoded("klines_btcusdt_1m_last40.json")[:-1]
    rig.scripted.on("/fapi/v1/klines", response(rows))
    end_ms = FORMING_OPEN_MS - 1
    page = run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, end_ms))
    assert page.forming_dropped is False
    assert len(page.bars) == 39
    assert page.end_ms == end_ms
    (request,) = rig.scripted.requests
    assert query_of(request)["endTime"] == str(end_ms)


def test_the_exchange_time_is_read_once_and_before_the_request_is_sent() -> None:
    rig_holder: list[ScriptedMarket] = []
    seen: list[int] = []

    def source() -> ExchangeNow:
        seen.append(len(rig_holder[0].scripted.requests))
        return ExchangeNow(now_ms=START_UTC_NS // NS_PER_MS, uncertainty_ms=UNCERTAINTY_MS)

    rig = scripted_market(exchange_now=source)
    rig_holder.append(rig)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None))
    assert seen == [0]  # once, with no request sent yet (a bar that closed after it stays forming)


def test_an_unusable_exchange_clock_fails_before_anything_is_sent_or_charged() -> None:
    def unusable() -> ExchangeNow:
        raise ClockOffsetUnavailableError("no usable clock offset: NO_SAMPLE")

    rig = scripted_market(exchange_now=unusable)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None))
    assert caught.value.fault is MarketRestFault.BUDGET_REFUSED
    assert caught.value.retry_after_ns == CLOCK_RETRY_NS
    assert rig.scripted.requests == []
    assert rig.used() == 0


@pytest.mark.parametrize(
    ("limit", "weight"),
    [(40, 1), (99, 1), (100, 2), (101, 2), (499, 2), (500, 5), (501, 5), (1000, 5), (1001, 10)],
)
def test_the_weight_charged_for_klines_is_the_doc_table(limit: int, weight: int) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    klines_by_limit(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    page = run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", limit, None))
    assert rig.used() == weight
    assert page.requested_limit == limit
    (request,) = rig.scripted.requests
    assert query_of(request)["limit"] == str(limit)


@pytest.mark.parametrize(
    ("venue", "path", "name", "symbol"),
    [
        (ContractVenue.USD_M, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json", "BTCUSDT"),
        (ContractVenue.COIN_M, "/dapi/v1/klines", "klines_btcusd_perp_1m_l3.json", "BTCUSD_PERP"),
    ],
)
def test_every_page_of_the_plan_costs_two_on_both_hosts(
    venue: ContractVenue, path: str, name: str, symbol: str
) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, path, name)
    run(lambda: rig.client.fetch_klines(venue, symbol, "1m", PAGE_LIMIT, None))
    assert rig.used() == 2


def test_the_dapi_klines_are_asked_with_symbol_and_never_with_pair() -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/dapi/v1/klines", "klines_btcusd_perp_1m_l3.json")
    page = run(
        lambda: rig.client.fetch_klines(ContractVenue.COIN_M, "BTCUSD_PERP", "1h", 499, None)
    )
    (request,) = rig.scripted.requests
    assert (request.origin, request.path) == (COIN_M, "/dapi/v1/klines")
    assert query_of(request) == {"symbol": "BTCUSD_PERP", "interval": "1h", "limit": "499"}
    assert "pair" not in query_of(request)
    assert page.interval == "1h"
    assert page.bars[0].volume == Decimal(1675)  # contracts


def test_a_short_answer_is_complete_history_and_not_an_error() -> None:
    """A new listing has fewer bars than a page asks for (17 symbols in the last 14 days)."""
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/dapi/v1/klines", "klines_btcusd_260925_1d_expired.json")
    page = run(
        lambda: rig.client.fetch_klines(ContractVenue.COIN_M, "BTCUSD_260925", "1d", 499, None)
    )
    assert len(page.bars) == 2
    assert page_ends_history(page)
    assert rig.client.diagnostics().unreadable_answers == 0


@pytest.mark.parametrize("frame", ["1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"])
def test_the_eight_intervals_are_sent_as_they_are(frame: str) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    page = run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", frame, 499, None))
    assert page.interval == frame
    assert query_of(rig.scripted.requests[0])["interval"] == frame


def test_an_answer_with_more_rows_than_the_limit_or_out_of_order_is_unreadable() -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 10, None))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    rows = decoded("klines_btcusdt_1m_last40.json")
    rows[5], rows[6] = rows[6], rows[5]
    rig.scripted.on("/fapi/v1/klines", response(rows))
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None))
    assert caught.value.fault is MarketRestFault.UNREADABLE


# --- the bulk reads -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("venue", "origin", "path", "name", "count"),
    [
        (ContractVenue.USD_M, FUTURES, "/fapi/v1/ticker/bookTicker", "book_tickers_fapi.json", 15),
        (ContractVenue.COIN_M, COIN_M, "/dapi/v1/ticker/bookTicker", "book_tickers_dapi.json", 35),
    ],
)
def test_the_book_tickers_of_a_host_cost_five_and_carry_no_parameter(
    venue: ContractVenue, origin: str, path: str, name: str, count: int
) -> None:
    rig = scripted_market()
    serve(rig, path, name)
    batch = run(lambda: rig.client.fetch_book_tickers(venue))
    assert len(batch.tops) == count
    assert batch.venue is venue
    assert batch.fetched_utc_ns == START_UTC_NS
    assert all(top.source is DataSource.REST for top in batch.tops)
    (request,) = rig.scripted.requests
    assert (request.origin, request.path, request.query) == (origin, path, ())
    assert rig.used() == 5


@pytest.mark.parametrize(
    ("venue", "origin", "path", "name", "count"),
    [
        (ContractVenue.USD_M, FUTURES, "/fapi/v1/premiumIndex", "premium_index_fapi.json", 12),
        (ContractVenue.COIN_M, COIN_M, "/dapi/v1/premiumIndex", "premium_index_dapi.json", 30),
    ],
)
def test_the_mark_prices_of_a_host_cost_ten_on_both_hosts(
    venue: ContractVenue, origin: str, path: str, name: str, count: int
) -> None:
    rig = scripted_market()
    serve(rig, path, name)
    batch = run(lambda: rig.client.fetch_mark_prices(venue))
    assert len(batch.ticks) == count
    (request,) = rig.scripted.requests
    assert (request.origin, request.path, request.query) == (origin, path, ())
    assert rig.used() == 10


def test_a_bulk_answer_that_is_an_object_is_read_as_one_row() -> None:
    rig = scripted_market()
    serve(rig, "/fapi/v1/premiumIndex", "premium_index_fapi_single.json")
    batch = run(lambda: rig.client.fetch_mark_prices(ContractVenue.USD_M))
    assert [tick.symbol for tick in batch.ticks] == ["BTCUSDT"]


def test_the_bad_rows_of_a_bulk_answer_are_counted_and_the_answer_survives() -> None:
    rig = scripted_market()
    rows = decoded("book_tickers_fapi.json")
    rows[0]["bidPrice"] = "x"
    rows[1]["askQty"] = None
    rig.scripted.on("/fapi/v1/ticker/bookTicker", response(rows))
    batch = run(lambda: rig.client.fetch_book_tickers(ContractVenue.USD_M))
    assert len(batch.tops) == 13
    assert batch.rejected_rows == 2
    diagnostics = rig.client.diagnostics()
    assert diagnostics.rejected_rows == 2
    assert diagnostics.unreadable_answers == 0
    assert len(diagnostics.samples) == 2
    assert all("book_ticker" in sample for sample in diagnostics.samples)


def test_the_trading_schedule_costs_five_and_is_read_from_fapi() -> None:
    rig = scripted_market()
    serve(rig, "/fapi/v1/tradingSchedule", "trading_schedule.json")
    schedule = run(rig.client.fetch_trading_schedule)
    assert len(schedule.sessions) == 147
    assert schedule.fetched_utc_ns == START_UTC_NS
    (request,) = rig.scripted.requests
    assert (request.origin, request.path, request.query) == (
        FUTURES,
        "/fapi/v1/tradingSchedule",
        (),
    )
    assert rig.used() == 5


# --- the weights, all in one table ----------------------------------------------------------------


def test_the_total_weight_of_one_of_each_read_is_the_sum_of_the_table() -> None:
    """1 + 1 + 1 + 2 + 5 + 5 + 10 + 10 + 5 + 2 = 42 across both hosts, one pool."""
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/fapi/v1/time", "server_time.json")
    serve(rig, "/fapi/v1/exchangeInfo", "exchange_info_fapi.json")
    serve(rig, "/dapi/v1/exchangeInfo", "exchange_info_dapi.json")
    serve(rig, "/dapi/v1/depth", "depth_btcusd_perp_l5.json")
    serve(rig, "/fapi/v1/ticker/bookTicker", "book_tickers_fapi.json")
    serve(rig, "/dapi/v1/ticker/bookTicker", "book_tickers_dapi.json")
    serve(rig, "/fapi/v1/premiumIndex", "premium_index_fapi.json")
    serve(rig, "/dapi/v1/premiumIndex", "premium_index_dapi.json")
    serve(rig, "/fapi/v1/tradingSchedule", "trading_schedule.json")
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")

    async def everything() -> None:
        await rig.client.fetch_server_time()
        await rig.client.fetch_listing(ContractVenue.USD_M)
        await rig.client.fetch_listing(ContractVenue.COIN_M)
        await rig.client.fetch_depth(ContractVenue.COIN_M, "BTCUSD_PERP", 5)
        await rig.client.fetch_book_tickers(ContractVenue.USD_M)
        await rig.client.fetch_book_tickers(ContractVenue.COIN_M)
        await rig.client.fetch_mark_prices(ContractVenue.USD_M)
        await rig.client.fetch_mark_prices(ContractVenue.COIN_M)
        await rig.client.fetch_trading_schedule()
        await rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)

    run(everything)
    assert rig.used() == 1 + 1 + 1 + 2 + 5 + 5 + 10 + 10 + 5 + 2
    snapshots = {host: budget.snapshot().own_in_window for host, budget in rig.budgets.items()}
    assert snapshots[HostKind.FUTURES] == snapshots[HostKind.COIN_M] == 42
    assert snapshots[HostKind.SPOT] == 0


def test_only_unsigned_gets_leave_the_client() -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    serve(rig, "/fapi/v1/time", "server_time.json")
    serve(rig, "/fapi/v1/exchangeInfo", "exchange_info_fapi.json")
    serve(rig, "/fapi/v1/klines", "klines_btcusdt_1m_last40.json")

    async def some() -> None:
        await rig.client.fetch_server_time()
        await rig.client.fetch_listing(ContractVenue.USD_M)
        await rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)

    run(some)
    assert len(rig.scripted.requests) == 3
    for request in rig.scripted.requests:
        assert request.method.value == "GET"
        assert request.headers == ()
        assert not {"signature", "timestamp", "recvWindow"} & set(query_of(request))


def test_the_public_surface_of_the_client_is_the_seven_reads_and_the_diagnostics() -> None:
    assert set(public_surface(BinanceMarketClient)) == {
        "fetch_listing",
        "fetch_depth",
        "fetch_klines",
        "fetch_book_tickers",
        "fetch_mark_prices",
        "fetch_trading_schedule",
        "fetch_server_time",
        # Phase 4 plan, task R3: the one read the risk engine adds beside the port, on the same
        # exchangeInfo row (tests/unit/adapters/binance/test_parse_instrument_risk.py)
        "fetch_instrument_risk",
        # Retained P5 USD-M funding/statistics reads on the original public client.
        "fetch_usdm_funding_history",
        "fetch_usdm_funding_history_observed",
        "fetch_usdm_quote_statistics_24h_observed",
        # .cache/p5-design/PLAN.md E15 and "Allowed edits to Phase 1-4 files": ONE additive public
        # read, fetch_mark_price_klines (GET markPriceKlines, fapi and dapi), for the gap catch-up
        "fetch_mark_price_klines",
        # Phase 6 Trade display: two unsigned reads, no write or financial authority.
        "fetch_trade_tickers_24h",
        "fetch_trade_open_interest",
        "rate_limit_observation",
        "diagnostics",
    }
    assert not write_names(public_surface(BinanceMarketClient))
