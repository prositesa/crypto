"""How the market client maps failures to ``MarketRestError`` (Phase 3, task T8).

Every case scripts one answer or one fault, calls one read and checks the fault, the wait the error
carries, the HTTP status and exchange code, and what the budget was charged. The rules under test:

* 418 is ``BANNED`` and 429 or 403 is ``THROTTLED``, with the wait the BUDGET knows (``Retry-After``
  when sent, the default when not), and a refusal of the budget has its own wait;
* a failed call is CHARGED and never refunded, except a request that never left (CONNECT fault);
* a 404 with an HTML body, a body that is not JSON and a body of the wrong shape are ``UNREADABLE``;
* the message is short and printable and never holds a body.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import (
    LATE_NOW_MS,
    ScriptedMarket,
    decoded,
    raw_body,
    scripted_market,
)
from tests.unit.binance_read.scripted import fault, response
from trader.adapters.base.transport import FaultPhase, FaultReason, TransportClosedError
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import (
    CLOCK_RETRY_NS,
    RULE_NOT_IN_TABLE,
    BinanceMarketClient,
    ExchangeNow,
)
from trader.adapters.binance.market_endpoints import (
    MARKET_ENDPOINTS,
    PREMIUM_INDEX,
    depth_endpoint,
)
from trader_domain.clock import NS_PER_S, ClockOffsetUnavailableError
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault

TIME = "/fapi/v1/time"
BOOK = "/fapi/v1/ticker/bookTicker"
COIN_M_BOOK = "/dapi/v1/ticker/bookTicker"
HTML = raw_body("html_404_cloudfront.html")
SERVER_ERROR = MarketRestFault.SERVER_ERROR


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one call of a client in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def failure_of(call: Callable[[], Awaitable[object]]) -> MarketRestError:
    """The ``MarketRestError`` a call raises (the test fails if it returns or raises another)."""
    with pytest.raises(MarketRestError) as caught:
        run(call)
    return caught.value


def time_call(rig: ScriptedMarket) -> Callable[[], Awaitable[object]]:
    return rig.client.fetch_server_time


def book_call(rig: ScriptedMarket, venue: ContractVenue) -> Callable[[], Awaitable[object]]:
    return lambda: rig.client.fetch_book_tickers(venue)


# --- rate limits and bans -----------------------------------------------------------------------


def test_a_429_with_retry_after_is_throttled_for_that_long_and_is_charged() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=429, headers=[("Retry-After", "7")]))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.THROTTLED
    assert error.http_status == 429
    assert error.retry_after_ns == 7 * NS_PER_S
    assert error.asked_wait_s == 7  # the exchange named the wait (H6-F2)
    assert rig.used() == 1  # a failed call is charged and never refunded


def test_a_429_without_retry_after_still_has_the_default_wait() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=429))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.THROTTLED
    assert error.retry_after_ns == THROTTLE_DEFAULT_S * NS_PER_S
    assert error.asked_wait_s is None  # the default is the program's, not the exchange's


def test_a_403_waf_limit_is_throttled_like_a_429() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=403))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.THROTTLED
    assert error.http_status == 403
    assert error.retry_after_ns == THROTTLE_DEFAULT_S * NS_PER_S


def test_a_418_is_a_ban_with_its_retry_after() -> None:
    rig = scripted_market()
    rig.scripted.on(BOOK, response({}, status=418, headers=[("Retry-After", "300")]))
    error = failure_of(book_call(rig, ContractVenue.USD_M))
    assert error.fault is MarketRestFault.BANNED
    assert error.http_status == 418
    assert error.retry_after_ns == 300 * NS_PER_S
    assert error.asked_wait_s == 300
    assert rig.used() == 5


def test_a_418_without_retry_after_waits_the_documented_minimum() -> None:
    rig = scripted_market()
    rig.scripted.on(BOOK, response({}, status=418))
    error = failure_of(book_call(rig, ContractVenue.USD_M))
    assert error.fault is MarketRestFault.BANNED
    assert error.retry_after_ns == BAN_MINIMUM_S * NS_PER_S
    assert error.asked_wait_s is None


def test_a_ban_seen_on_fapi_stops_dapi_and_the_spot_pool_too() -> None:
    """An IP ban covers every host (BX-RL-03): no request is sent to dapi afterwards."""
    rig = scripted_market()
    rig.scripted.on(BOOK, response({}, status=418, headers=[("Retry-After", "120")]))
    rig.scripted.on(COIN_M_BOOK, response(raw_body("book_tickers_dapi.json")))
    failure_of(book_call(rig, ContractVenue.USD_M))
    sent = len(rig.scripted.requests)
    error = failure_of(book_call(rig, ContractVenue.COIN_M))
    assert error.fault is MarketRestFault.BANNED
    assert error.http_status is None  # refused locally
    assert 0 < (error.retry_after_ns or 0) <= 120 * NS_PER_S
    assert len(rig.scripted.requests) == sent  # nothing reached dapi
    assert rig.budgets[HostKind.SPOT].snapshot().banned_until_mono_ns is not None


def test_a_429_on_dapi_throttles_fapi_because_the_pool_is_one() -> None:
    rig = scripted_market()
    rig.scripted.on(COIN_M_BOOK, response({}, status=429, headers=[("Retry-After", "30")]))
    rig.scripted.on(TIME, response(raw_body("server_time.json")))
    failure_of(book_call(rig, ContractVenue.COIN_M))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.THROTTLED
    assert error.http_status is None
    assert error.retry_after_ns == 30 * NS_PER_S
    assert [r.path for r in rig.scripted.requests] == ["/dapi/v1/ticker/bookTicker"]


def test_the_wait_probe_gives_its_weight_back_and_reads_the_retry_after_in_seconds() -> None:
    """Review B-20 (T8-41, T8-42): the budget would admit after all, so only the header is left."""
    rig = scripted_market()
    endpoint = depth_endpoint(ContractVenue.USD_M, 1000)  # weight 20
    assert endpoint.weight(symbol_given=True) == 20
    before = rig.used()
    assert rig.client._wait_ns(endpoint, 3, symbol_given=True) == 3 * NS_PER_S
    assert rig.used() == before  # the trial admission was refunded, not leaked into the pool
    assert rig.client._wait_ns(endpoint, None, symbol_given=True) is None
    assert rig.client._wait_ns(endpoint, 0, symbol_given=True) == 0
    assert rig.used() == before


def test_a_throttle_runs_out_and_the_next_call_goes_out() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=429, headers=[("Retry-After", "5")]))
    failure_of(time_call(rig))
    rig.scripted.on(TIME, response(raw_body("server_time.json")))
    rig.clock.advance_ns(5 * NS_PER_S)
    assert run(rig.client.fetch_server_time) == 1_791_619_348_938


def test_a_refusal_of_the_weight_cap_is_budget_refused_with_the_wait_and_nothing_is_sent() -> None:
    rig = scripted_market()
    cap = rig.budgets[HostKind.FUTURES].snapshot().cap_non_protect
    assert cap == 1200
    rig.budgets[HostKind.FUTURES].admit(Lane.RECON, cap)  # another reader has used the allowance
    rig.scripted.on(TIME, response(raw_body("server_time.json")))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.BUDGET_REFUSED
    assert error.http_status is None
    assert 0 < (error.retry_after_ns or 0) <= 60 * NS_PER_S
    assert rig.scripted.requests == []
    assert rig.used() == cap  # the refused call was not charged


def test_the_cap_wait_ends_when_the_oldest_charge_ages_out() -> None:
    rig = scripted_market()
    rig.budgets[HostKind.FUTURES].admit(Lane.RECON, 1200)
    rig.scripted.on(TIME, response(raw_body("server_time.json")))
    error = failure_of(time_call(rig))
    assert error.retry_after_ns == 60 * NS_PER_S
    rig.clock.advance_ns(error.retry_after_ns or 0)
    assert run(rig.client.fetch_server_time) == 1_791_619_348_938


# --- the exchange refuses -----------------------------------------------------------------------


def test_an_invalid_symbol_is_rejected_with_its_code_and_the_call_is_charged() -> None:
    rig = scripted_market()
    rig.scripted.on("/fapi/v1/depth", response(raw_body("klines_error_invalid_symbol.json"), 400))
    error = failure_of(lambda: rig.client.fetch_depth(ContractVenue.USD_M, "NOPEUSDT", 5))
    assert error.fault is MarketRestFault.REJECTED
    assert (error.http_status, error.exchange_code) == (400, -1121)
    assert error.retry_after_ns is None
    assert rig.used() == 2  # a failed call is never refunded


def test_the_code_wins_over_a_server_status() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({"code": -1001, "msg": "Internal error"}, status=500))
    error = failure_of(time_call(rig))
    assert error.fault is SERVER_ERROR  # -1001 is retryable
    assert error.exchange_code == -1001


def test_a_rate_limit_code_on_a_400_is_throttled_and_starts_a_back_off() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({"code": -1003, "msg": "Too many requests"}, status=400))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.THROTTLED
    assert error.exchange_code == -1003
    assert error.retry_after_ns == THROTTLE_DEFAULT_S * NS_PER_S


@pytest.mark.parametrize("code", [-1021, -2014, -2015, -4046])
def test_a_code_about_the_clock_a_key_or_a_state_is_rejected_never_retried(code: int) -> None:
    """These do not happen on a public read; if one does it is not a data answer."""
    rig = scripted_market()
    rig.scripted.on(TIME, response({"code": code, "msg": "x"}, status=400))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.REJECTED
    assert error.exchange_code == code


# --- server errors ------------------------------------------------------------------------------


def test_service_unavailable_is_a_server_error() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response(b"Service Unavailable.", status=503))
    error = failure_of(time_call(rig))
    assert error.fault is SERVER_ERROR
    assert error.http_status == 503


@pytest.mark.parametrize("status", [500, 502, 504, 599])
def test_any_5xx_without_a_code_is_a_server_error(status: int) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=status))
    error = failure_of(time_call(rig))
    assert error.fault is SERVER_ERROR
    assert error.http_status == status
    assert rig.used() == 1


# --- answers that cannot be read ----------------------------------------------------------------


def test_a_404_with_an_html_body_is_unreadable_not_a_crash_and_not_a_success() -> None:
    rig = scripted_market()
    rig.scripted.on("/fapi/v1/tradingSchedule", response(HTML, status=404))
    error = failure_of(rig.client.fetch_trading_schedule)
    assert error.fault is MarketRestFault.UNREADABLE
    assert error.http_status == 404
    assert rig.used() == 5  # charged
    assert "html" not in str(error).lower()
    assert "binance" not in str(error).lower()


def test_an_html_page_with_status_200_is_unreadable() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response(HTML, status=200))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.UNREADABLE
    assert rig.client.diagnostics().faults[MarketRestFault.UNREADABLE] == 1


@pytest.mark.parametrize(
    "body", [b"", b"{", b"not json", b"\xff\xfe", b"NaN", b'{"serverTime": Infinity}']
)
def test_a_body_that_is_not_acceptable_json_is_unreadable(body: bytes) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response(body))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.UNREADABLE


@pytest.mark.parametrize(
    "body", [[], {}, {"serverTime": "1"}, {"serverTime": -5}, {"serverTime": True}, 5]
)
def test_an_answer_of_the_wrong_shape_is_unreadable_and_counted(body: object) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response(body))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.UNREADABLE
    diagnostics = rig.client.diagnostics()
    assert diagnostics.unreadable_answers == 1
    assert diagnostics.faults == {MarketRestFault.UNREADABLE: 1}


def test_an_exchange_info_without_symbols_is_unreadable() -> None:
    rig = scripted_market()
    body = decoded("exchange_info_fapi.json")
    del body["symbols"]
    rig.scripted.on("/fapi/v1/exchangeInfo", response(body))
    error = failure_of(lambda: rig.client.fetch_listing(ContractVenue.USD_M))
    assert error.fault is MarketRestFault.UNREADABLE


def test_a_depth_body_naming_another_symbol_is_unreadable() -> None:
    rig = scripted_market()
    rig.scripted.on("/dapi/v1/depth", response(raw_body("depth_btcusd_perp_l5.json")))
    error = failure_of(lambda: rig.client.fetch_depth(ContractVenue.COIN_M, "ETHUSD_PERP", 5))
    assert error.fault is MarketRestFault.UNREADABLE


def test_a_book_answer_with_no_usable_row_is_unreadable() -> None:
    rig = scripted_market()
    rig.scripted.on(BOOK, response([{"symbol": "X"}]))
    error = failure_of(book_call(rig, ContractVenue.USD_M))
    assert error.fault is MarketRestFault.UNREADABLE


# --- transport faults ---------------------------------------------------------------------------


def test_a_connect_fault_is_unreachable_and_the_charge_is_given_back() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, fault(FaultPhase.CONNECT, FaultReason.CONNECTION_REFUSED))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.UNREACHABLE
    assert error.http_status is None
    assert rig.used() == 0  # nothing left the machine: the pipeline refunds only this case


@pytest.mark.parametrize("phase", [FaultPhase.WRITE, FaultPhase.READ])
def test_a_deadline_after_the_request_started_is_a_timeout_and_is_charged(
    phase: FaultPhase,
) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, fault(phase, FaultReason.DEADLINE_EXPIRED))
    error = failure_of(time_call(rig))
    assert error.fault is MarketRestFault.TIMEOUT
    assert rig.used() == 1


def test_a_connect_deadline_is_a_timeout_too() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, fault(FaultPhase.CONNECT, FaultReason.DEADLINE_EXPIRED))
    assert failure_of(time_call(rig)).fault is MarketRestFault.TIMEOUT


@pytest.mark.parametrize(
    "reason",
    [
        FaultReason.CONNECTION_RESET,
        FaultReason.PEER_CLOSED,
        FaultReason.NETWORK_UNREACHABLE,
        FaultReason.NAME_RESOLUTION_FAILED,
        FaultReason.TLS_HANDSHAKE_FAILED,
        FaultReason.TLS_CERTIFICATE_REJECTED,
        FaultReason.UNEXPECTED_ERROR,
    ],
)
def test_a_network_fault_is_unreachable(reason: FaultReason) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, fault(FaultPhase.READ, reason))
    assert failure_of(time_call(rig)).fault is MarketRestFault.UNREACHABLE


@pytest.mark.parametrize(
    "reason",
    [
        FaultReason.MALFORMED_RESPONSE,
        FaultReason.RESPONSE_TOO_LARGE,
        FaultReason.UNSUPPORTED_CONTENT_ENCODING,
    ],
)
def test_a_response_the_transport_refuses_is_unreadable(reason: FaultReason) -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, fault(FaultPhase.READ, reason))
    assert failure_of(time_call(rig)).fault is MarketRestFault.UNREADABLE


def test_a_closed_transport_is_unreachable_and_not_a_foreign_exception() -> None:
    rig = scripted_market()

    def closed(_request: object) -> Any:
        raise TransportClosedError("the transport was closed")

    rig.scripted.on(TIME, closed)
    assert failure_of(time_call(rig)).fault is MarketRestFault.UNREACHABLE


def test_a_closed_transport_is_not_charged_because_nothing_left_the_machine() -> None:
    """T8 review F1: the weight stayed reserved when the transport was closed."""
    rig = scripted_market()

    def closed(_request: object) -> Any:
        raise TransportClosedError("the transport was closed")

    rig.scripted.on(BOOK, closed)
    assert failure_of(book_call(rig, ContractVenue.USD_M)).fault is MarketRestFault.UNREACHABLE
    assert (
        rig.used() == 0
    )  # the scripted transport records the request it was given; the pool is free


# --- the closed set of endpoints is a runtime fact (T8 review F2) -------------------------------


def stray_row(path: str, name: str = "stray") -> Any:
    """A row that is not in the market table (a planted or copied one)."""
    return replace(PREMIUM_INDEX, name=name, path=path)


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/historicalTrades",
        "/fapi/v1/aggTrades",
        "/fapi/v1/" + "histor" + "icalTrades",
        "/futures/data/topLongShortAccountRatio",
        "/fapi/v1/ticker/24hr",
    ],
)
def test_a_row_that_is_not_in_the_table_is_refused_before_the_budget_is_touched(
    path: str,
) -> None:
    rig = scripted_market()
    error = failure_of(lambda: rig.client._get(stray_row(path)))
    assert error.fault is MarketRestFault.REJECTED
    assert RULE_NOT_IN_TABLE in str(error)
    assert rig.scripted.requests == []
    assert rig.used() == 0


def test_an_equal_copy_of_a_table_row_is_not_the_row() -> None:
    """The check is by identity: a copy with the same values is a different object."""
    rig = scripted_market()
    copy_of_premium = replace(PREMIUM_INDEX)
    assert copy_of_premium == PREMIUM_INDEX
    assert copy_of_premium is not PREMIUM_INDEX
    error = failure_of(lambda: rig.client._get(copy_of_premium))
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []


def test_every_row_of_the_table_passes_the_check() -> None:
    rig = scripted_market()
    for row in MARKET_ENDPOINTS.values():
        rig.scripted.on(row.path, response({}, status=500))
    for row in MARKET_ENDPOINTS.values():
        error = failure_of(lambda row=row: rig.client._get(row))  # type: ignore[misc]
        assert RULE_NOT_IN_TABLE not in str(error), row.name


# --- one pool, one set of budget objects (T8 review F5) -----------------------------------------


def test_a_market_client_with_other_budget_objects_than_its_read_client_is_refused() -> None:
    rig = scripted_market()
    other = default_budgets(rig.settings, rig.clock)
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    assert read_client.budgets is rig.budgets
    with pytest.raises(ValueError, match="budget objects of the read client"):
        BinanceMarketClient(
            read_client, budgets=other, clock=rig.clock, exchange_now=lambda: ExchangeNow(1, 1)
        )


def test_a_market_client_with_one_host_missing_from_its_budgets_is_refused() -> None:
    rig = scripted_market()
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    fewer = {HostKind.FUTURES: rig.budgets[HostKind.FUTURES]}
    with pytest.raises(ValueError, match="budget objects of the read client"):
        BinanceMarketClient(
            read_client, budgets=fewer, clock=rig.clock, exchange_now=lambda: ExchangeNow(1, 1)
        )


def test_the_same_budget_objects_in_another_mapping_are_accepted() -> None:
    rig = scripted_market()
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    copy_of_mapping = dict(rig.budgets)
    client = BinanceMarketClient(
        read_client,
        budgets=copy_of_mapping,
        clock=rig.clock,
        exchange_now=lambda: ExchangeNow(1, 1),
    )
    assert client.diagnostics().faults == {}


def test_a_host_that_is_not_configured_is_rejected_before_anything_is_sent() -> None:
    rig = scripted_market(coin_m_origin=None)
    error = failure_of(lambda: rig.client.fetch_book_tickers(ContractVenue.COIN_M))
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


# --- local refusals: nothing sent, nothing charged ----------------------------------------------

BAD_SYMBOLS: list[object] = [
    "",
    " ",
    "BTC USDT",
    "BTC&USDT",
    "BTC?USDT",
    "BTC/USDT",
    "BTC=USDT",
    "BTC%20USDT",
    "BTC\nUSDT",
    "btcusdt",
    "A" * 65,
    "BTC.USDT",
    5,
    None,
    b"BTCUSDT",
]


@pytest.mark.parametrize("symbol", BAD_SYMBOLS)
def test_a_symbol_that_is_not_a_symbol_is_never_sent(symbol: Any) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    depth = failure_of(lambda: rig.client.fetch_depth(ContractVenue.USD_M, symbol, 5))
    klines = failure_of(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, symbol, "1m", 499, None)
    )
    assert depth.fault is klines.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


@pytest.mark.parametrize("limit", [250, 0, 1, 99, 101, 499, 501, 2000, -5, True, "100", None])
def test_a_depth_limit_that_is_not_allowed_is_never_sent(limit: Any) -> None:
    rig = scripted_market()
    error = failure_of(lambda: rig.client.fetch_depth(ContractVenue.USD_M, "BTCUSDT", limit))
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


@pytest.mark.parametrize("frame", ["1s", "1M", "1w", "1H", "2m", "", " 1m", "1m ", "60", 1, None])
def test_an_interval_that_is_not_one_of_the_eight_is_never_sent(frame: Any) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    error = failure_of(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", frame, 499, None)
    )
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []


@pytest.mark.parametrize("limit", [0, -1, 1501, True, "499", 499.0, None])
def test_a_klines_limit_out_of_range_is_never_sent(limit: Any) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    error = failure_of(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", limit, None)
    )
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


@pytest.mark.parametrize("end_ms", [0, -1, True, "5", 1.5, 2**63])
def test_an_end_time_that_is_not_a_positive_integer_is_never_sent(end_ms: Any) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    error = failure_of(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, end_ms)
    )
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []


@pytest.mark.parametrize("venue", ["USD_M", "fapi", None, 1])
def test_a_venue_that_is_not_a_venue_is_never_sent(venue: Any) -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    calls: list[Callable[[], Awaitable[object]]] = [
        lambda: rig.client.fetch_listing(venue),
        lambda: rig.client.fetch_depth(venue, "BTCUSDT", 5),
        lambda: rig.client.fetch_klines(venue, "BTCUSDT", "1m", 499, None),
        lambda: rig.client.fetch_book_tickers(venue),
        lambda: rig.client.fetch_mark_prices(venue),
    ]
    for call in calls:
        assert failure_of(call).fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []


# --- messages and counters ----------------------------------------------------------------------


def test_the_message_is_short_printable_and_holds_no_body() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response(HTML, status=404))
    error = failure_of(time_call(rig))
    text = str(error)
    assert text.isprintable()
    assert len(text) <= 80
    assert text.startswith("server_time: UNREADABLE (")


def test_the_diagnostics_count_every_fault_and_keep_three_samples() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=500))
    for _ in range(5):
        failure_of(time_call(rig))
    rig.scripted.on(TIME, response(HTML, status=404))
    failure_of(time_call(rig))
    diagnostics = rig.client.diagnostics()
    assert diagnostics.faults == {SERVER_ERROR: 5, MarketRestFault.UNREADABLE: 1}
    assert len(diagnostics.samples) == 3
    assert all(sample.isprintable() for sample in diagnostics.samples)
    with pytest.raises(TypeError):
        diagnostics.faults[SERVER_ERROR] = 0  # type: ignore[index]


def test_an_exchange_time_reading_must_be_two_non_negative_integers() -> None:
    assert ExchangeNow(now_ms=1, uncertainty_ms=0).uncertainty_ms == 0
    for now_ms, uncertainty_ms in ((-1, 0), (1, -1), (True, 1), (1, 1.5)):
        with pytest.raises(ValueError, match="two non-negative integers"):
            ExchangeNow(now_ms=now_ms, uncertainty_ms=uncertainty_ms)  # type: ignore[arg-type]


# --- the wait of a refusal (T8 review F4: mutants C10 and S13) ----------------------------------


def test_the_wait_of_an_unthrottled_budget_is_the_retry_after_and_leaves_no_charge() -> None:
    rig = scripted_market()
    endpoint = depth_endpoint(ContractVenue.USD_M, 1000)
    assert rig.client._wait_ns(endpoint, 30, symbol_given=True) == 30 * NS_PER_S
    assert rig.used() == 0  # the trial admission was given back (a double charge otherwise)
    assert rig.client._wait_ns(endpoint, None, symbol_given=True) is None
    assert rig.used() == 0


def test_a_clock_that_cannot_be_told_waits_the_documented_second_and_charges_nothing() -> None:
    def unusable() -> ExchangeNow:
        raise ClockOffsetUnavailableError("no usable clock offset")

    rig = scripted_market(exchange_now=unusable)
    error = failure_of(
        lambda: rig.client.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
    )
    assert error.fault is MarketRestFault.BUDGET_REFUSED
    assert error.retry_after_ns == CLOCK_RETRY_NS == NS_PER_S
    assert rig.used() == 0
    assert rig.scripted.requests == []
