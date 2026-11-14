"""The Bybit market client (task MV7 ``market_client.py``, ``client.py``) on a scripted transport.

No socket: ``ScriptedTransport`` answers from CAPTURED bodies (``data``) or from SYNTHETIC envelopes
for the answers no capture shows (a rate-limit code, a region code, the 403 ban, a server error),
and records every request; ``ManualClock`` makes the budget exact.
"""

import asyncio
import copy
import dataclasses
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from tests.unit.adapters.bybit.support import (
    SCRIPTED_ORIGIN,
    Rig,
    body_bytes,
    capture,
    captured,
    envelope,
    fault,
    payload,
    query_of,
    response,
    rig,
)
from trader.adapters.base import public_surface, write_names
from trader.adapters.base.transport import (
    FaultPhase,
    FaultReason,
    HttpMethod,
    HttpRequest,
    TransportClosedError,
)
from trader.adapters.bybit.budget import IP_BAN_S, THROTTLE_DEFAULT_S
from trader.adapters.bybit.client import (
    RULE_NOT_IN_TABLE,
    RULE_PARAMETERS,
    BybitReadClient,
)
from trader.adapters.bybit.endpoints import (
    FUNDING_HISTORY,
    INSTRUMENTS,
    KLINE,
    SERVER_TIME,
    TICKERS,
    OpenInterestInterval,
    ReadEndpoint,
)
from trader.adapters.bybit.market_client import (
    MAX_LISTING_PAGES,
    RULE_CURSOR_REPEATED,
    RULE_TOO_MANY_PAGES,
    BybitMarketClient,
)
from trader.adapters.bybit.parse_instruments import ExclusionReason
from trader.adapters.bybit.parse_market import KlineKind
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

INSTRUMENTS_PATH = "/v5/market/instruments-info"
TICKERS_PATH = "/v5/market/tickers"
TIME_PATH = "/v5/market/time"


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one call of a client in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def failure(call: Callable[[], Awaitable[object]]) -> MarketRestError:
    with pytest.raises(MarketRestError) as caught:
        run(call)
    return caught.value


def serve_time(scripted: Rig) -> None:
    scripted.transport.on(TIME_PATH, captured("time.json"))


# --- what each read sends --------------------------------------------------------------------


def test_every_read_is_one_unsigned_get_to_the_settings_origin() -> None:
    scripted = rig()
    serve_time(scripted)
    assert run(scripted.client.fetch_server_time) == capture("time.json")["body"]["time"]
    (request,) = scripted.transport.requests
    assert (request.origin, request.path, request.method) == (
        SCRIPTED_ORIGIN,
        TIME_PATH,
        HttpMethod.GET,
    )
    assert (request.query, request.headers) == ((), ())
    assert scripted.transport.deadlines_seen == [scripted.settings.deadlines()]
    assert scripted.used() == 1


@pytest.mark.parametrize(
    ("path", "name", "call", "query"),
    [
        ("/v5/system/status", "system_status.json", lambda c: c.fetch_system_status(), {}),
        (
            TICKERS_PATH,
            "tickers_linear_all_selected.json",
            lambda c: c.fetch_tickers(),
            {"category": "linear"},
        ),
        (
            TICKERS_PATH,
            "tickers_linear_btcusdt.json",
            lambda c: c.fetch_ticker("BTCUSDT"),
            {"category": "linear", "symbol": "BTCUSDT"},
        ),
        (
            "/v5/market/orderbook",
            "orderbook_btcusdt_l50.json",
            lambda c: c.fetch_orderbook("BTCUSDT", 50),
            {"category": "linear", "symbol": "BTCUSDT", "limit": "50"},
        ),
        (
            "/v5/market/kline",
            "kline_btcusdt_1m_l10.json",
            lambda c: c.fetch_klines("BTCUSDT", Timeframe.M1, 10),
            {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "10"},
        ),
        (
            "/v5/market/kline",
            "kline_btcusdt_d_l3.json",
            lambda c: c.fetch_klines("BTCUSDT", Timeframe.D1, 3, 1_792_108_799_999),
            {
                "category": "linear",
                "symbol": "BTCUSDT",
                "interval": "D",
                "limit": "3",
                "end": "1792108799999",
            },
        ),
        (
            "/v5/market/mark-price-kline",
            "mark_price_kline_btcusdt_1m_l5.json",
            lambda c: c.fetch_klines("BTCUSDT", Timeframe.M1, 5, kind=KlineKind.MARK),
            {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "5"},
        ),
        (
            "/v5/market/index-price-kline",
            "index_price_kline_btcusdt_1m_l5.json",
            lambda c: c.fetch_klines("BTCUSDT", Timeframe.M1, 5, kind=KlineKind.INDEX),
            {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "5"},
        ),
        (
            "/v5/market/funding/history",
            "funding_history_pufferusdt_l10.json",
            lambda c: c.fetch_funding_history(
                "PUFFERUSDT", 10, start_ms=1, end_ms=1_792_105_200_000
            ),
            {
                "category": "linear",
                "symbol": "PUFFERUSDT",
                "limit": "10",
                "startTime": "1",
                "endTime": "1792105200000",
            },
        ),
        (
            "/v5/market/open-interest",
            "open_interest_btcusdt_5min_l5.json",
            lambda c: c.fetch_open_interest(
                "BTCUSDT", OpenInterestInterval.MIN5, 5, cursor="c%3D1"
            ),
            {
                "category": "linear",
                "symbol": "BTCUSDT",
                "intervalTime": "5min",
                "limit": "5",
                "cursor": "c%3D1",
            },
        ),
        (
            "/v5/market/risk-limit",
            "risk_limit_btcusdt.json",
            lambda c: c.fetch_risk_limit("BTCUSDT"),
            {"category": "linear", "symbol": "BTCUSDT"},
        ),
        (
            "/v5/market/recent-trade",
            "recent_trade_btcusdt_l20.json",
            lambda c: c.fetch_recent_trades("BTCUSDT", 20),
            {"category": "linear", "symbol": "BTCUSDT", "limit": "20"},
        ),
    ],
)
def test_each_read_sends_its_path_and_exactly_its_parameters(
    path: str,
    name: str,
    call: Callable[[BybitMarketClient], Awaitable[object]],
    query: dict[str, str],
) -> None:
    scripted = rig()
    scripted.transport.on(path, captured(name))
    assert run(lambda: call(scripted.client)) is not None
    (request,) = scripted.transport.requests
    assert request.path == path
    assert query_of(request) == query
    assert list(query_of(request)) == list(query)  # in this order
    assert request.headers == ()
    assert scripted.used() == 1
    assert scripted.client.diagnostics().faults == {}


def test_the_listing_is_walked_by_cursor_until_the_cursor_is_empty() -> None:
    """The Closed list: two CAPTURED pages, the cursor of page 1 sent as Bybit returned it."""
    scripted = rig()
    cursor = capture("instruments_linear_closed_page1_selected.json")["body"]["result"][
        "nextPageCursor"
    ]

    def answer(request: HttpRequest) -> Any:
        sent = query_of(request).get("cursor")
        if sent is None:
            return captured("instruments_linear_closed_page1_selected.json")
        assert sent == cursor
        return captured("instruments_linear_closed_page2_cursor.json")

    scripted.transport.on(INSTRUMENTS_PATH, answer)
    listing = run(scripted.client.fetch_listing)
    first, second = scripted.transport.requests
    assert query_of(first) == {"category": "linear", "limit": "1000"}
    assert query_of(second) == {"category": "linear", "limit": "1000", "cursor": cursor}
    # on the wire the cursor is escaped once more, the form Bybit accepted LIVE (README fact 3)
    assert "cursor=first%253D10000000AIDOGEUSDT%2526last%253DXRPUSDT-26JUN26" in second.target()
    assert listing.pages == 2
    assert listing.listing.records == ()
    assert listing.excluded["STGUSDT"] is ExclusionReason.NOT_TRADING
    assert listing.excluded["ZRCUSDT"] is ExclusionReason.NOT_TRADING
    assert scripted.used() == 2


def test_a_listing_of_trading_rows_reads_records_and_risk_specs() -> None:
    scripted = rig()
    scripted.transport.queue(
        INSTRUMENTS_PATH,
        captured("instruments_linear_page1_limit3.json"),
        captured("instruments_linear_page2_cursor.json"),
        captured("instruments_linear_delivering.json"),
    )
    listing = run(scripted.client.fetch_listing)
    assert [record.symbol for record in listing.listing.records] == [
        "0GUSDT",
        "1000000BABYDOGEUSDT",
        "1000000MOGUSDT",
        "10000NEXUSDT",
        "10000SATSUSDT",
    ]
    assert len(listing.risk.specs) == 5
    assert listing.pages == 3
    cursors = [query_of(request).get("cursor") for request in scripted.transport.requests]
    assert cursors == [
        None,
        "first%3D0GUSDT%26last%3D1000000MOGUSDT",
        "first%3D10000NEXUSDT%26last%3D1000BONKPERP",
    ]


def test_a_cursor_that_comes_back_twice_ends_the_walk_unreadable() -> None:
    scripted = rig()
    scripted.transport.on(INSTRUMENTS_PATH, captured("instruments_linear_page1_limit3.json"))
    error = failure(scripted.client.fetch_listing)
    assert error.fault is MarketRestFault.UNREADABLE
    assert RULE_CURSOR_REPEATED in str(error)
    assert len(scripted.transport.requests) == 2


def test_a_walk_longer_than_the_bound_ends_unreadable() -> None:
    """SYNTHETIC: every page answers with a new cursor."""
    scripted = rig()
    rows = capture("instruments_linear_page1_limit3.json")["body"]["result"]["list"]
    count = iter(range(1, 100))

    def answer(_request: HttpRequest) -> Any:
        page = next(count)
        body = copy.deepcopy(capture("instruments_linear_page1_limit3.json")["body"])
        body["result"]["list"] = [{**rows[0], "symbol": f"A{page}USDT"}]
        body["result"]["nextPageCursor"] = f"page{page}"
        return response(body)

    scripted.transport.on(INSTRUMENTS_PATH, answer)
    error = failure(scripted.client.fetch_listing)
    assert error.fault is MarketRestFault.UNREADABLE
    assert RULE_TOO_MANY_PAGES in str(error)
    assert len(scripted.transport.requests) == MAX_LISTING_PAGES


def test_a_single_ticker_answer_must_hold_that_symbol_only() -> None:
    scripted = rig()
    scripted.transport.on(TICKERS_PATH, captured("tickers_linear_all_selected.json"))
    error = failure(lambda: scripted.client.fetch_ticker("BTCUSDT"))
    assert error.fault is MarketRestFault.UNREADABLE


# --- local refusals: nothing sent, nothing charged ------------------------------------------------


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.fetch_orderbook("btcusdt", 50),
        lambda c: c.fetch_orderbook("BTCUSDT", 501),
        lambda c: c.fetch_orderbook("哈基米USDT", 50),
        lambda c: c.fetch_klines("BTCUSDT", "7", 10),
        lambda c: c.fetch_klines("BTCUSDT", Timeframe.M1, 0),
        lambda c: c.fetch_klines("BTCUSDT", Timeframe.M1, 10, kind="kline"),
        lambda c: c.fetch_funding_history("BTCUSDT", 10, start_ms=1),
        lambda c: c.fetch_open_interest("BTCUSDT", "5min", 5),
        lambda c: c.fetch_recent_trades("BTCUSDT", 1001),
        lambda c: c.fetch_ticker("BTC USDT"),
        lambda c: c.fetch_risk_limit(""),
        lambda c: c.fetch_instruments_page(limit=1001),
        lambda c: c.fetch_instruments_page(cursor="a b"),
    ],
)
def test_a_request_that_may_not_be_sent_is_rejected_before_anything_happens(
    call: Callable[[BybitMarketClient], Awaitable[object]],
) -> None:
    scripted = rig()
    error = failure(lambda: call(scripted.client))
    assert error.fault is MarketRestFault.REJECTED
    assert "local:request_not_sent" in str(error)
    assert scripted.transport.requests == []
    assert scripted.used() == 0


def test_a_row_that_is_not_in_the_table_or_a_foreign_parameter_is_refused() -> None:
    scripted = rig()
    reader = scripted.read_client
    copied = dataclasses.replace(SERVER_TIME)
    for endpoint, params, rule in (
        (copied, (), RULE_NOT_IN_TABLE),
        (KLINE, (("category", "linear"), ("symbol", "BTCUSDT")), RULE_PARAMETERS),
        (
            FUNDING_HISTORY,
            (("category", "linear"), ("symbol", "X1"), ("limit", "1"), ("side", "Buy")),
            RULE_PARAMETERS,
        ),
        (TICKERS, (("category", "linear"), ("category", "spot")), RULE_PARAMETERS),
    ):

        async def call(
            endpoint: ReadEndpoint = endpoint, params: tuple[tuple[str, str], ...] = params
        ) -> object:
            return await reader.get(endpoint, params)

        with pytest.raises(ExchangeReadError) as caught:
            run(call)
        assert (caught.value.outcome.outcome_class, caught.value.outcome.rule) == (
            OutcomeClass.REJECTED,
            rule,
        )
    assert scripted.transport.requests == []
    assert scripted.used() == 0


# --- what the venue answered ----------------------------------------------------------------------


def test_a_parameter_error_is_rejected_with_the_venue_code() -> None:
    scripted = rig()
    scripted.transport.on(TICKERS_PATH, captured("error_tickers_unknown_symbol.json"))
    error = failure(lambda: scripted.client.fetch_ticker("NOSUCHCOINUSDT"))
    assert (error.fault, error.exchange_code, error.http_status) == (
        MarketRestFault.REJECTED,
        10001,
        200,
    )
    assert error.retry_after_ns is None


def test_a_region_refusal_is_rejected_and_named() -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, response(envelope({}, ret_code=10024)))
    error = failure(scripted.client.fetch_server_time)
    assert (error.fault, error.exchange_code) == (MarketRestFault.REJECTED, 10024)
    assert "code:10024:region" in str(error)


def test_a_rate_limit_code_holds_the_data_lane_without_another_request() -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, response(envelope({}, ret_code=10006)))
    error = failure(scripted.client.fetch_server_time)
    assert error.fault is MarketRestFault.THROTTLED
    assert error.retry_after_ns == THROTTLE_DEFAULT_S * NS_PER_S
    again = failure(scripted.client.fetch_server_time)
    assert again.fault is MarketRestFault.THROTTLED
    assert len(scripted.transport.requests) == 1
    scripted.clock.advance_ns(THROTTLE_DEFAULT_S * NS_PER_S)
    serve_time(scripted)
    run(scripted.client.fetch_server_time)
    assert len(scripted.transport.requests) == 2


def test_a_403_stops_every_bybit_call_for_600_seconds() -> None:
    """Mutation M7-4 at the client: after a 403 no request leaves for 600 s, whatever the read."""
    scripted = rig()
    scripted.transport.on(TIME_PATH, response(b"", status=403))
    error = failure(scripted.client.fetch_server_time)
    assert (error.fault, error.http_status) == (MarketRestFault.BANNED, 403)
    assert error.retry_after_ns == IP_BAN_S * NS_PER_S
    assert scripted.budget.venue_down
    scripted.transport.on(TICKERS_PATH, captured("tickers_linear_btcusdt.json"))
    scripted.clock.advance_ns(IP_BAN_S * NS_PER_S - 1)
    for call in (scripted.client.fetch_server_time, scripted.client.fetch_tickers):
        refused = failure(call)
        assert refused.fault is MarketRestFault.BANNED
        assert refused.retry_after_ns == 1
    assert len(scripted.transport.requests) == 1
    scripted.clock.advance_ns(1)
    serve_time(scripted)
    run(scripted.client.fetch_server_time)
    assert len(scripted.transport.requests) == 2


def test_a_403_with_a_longer_retry_after_keeps_the_longer_wait() -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, response(b"", status=403, headers=(("Retry-After", "900"),)))
    error = failure(scripted.client.fetch_server_time)
    assert (error.fault, error.asked_wait_s, error.retry_after_ns) == (
        MarketRestFault.BANNED,
        900,
        900 * NS_PER_S,
    )


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (response(b"{}", status=429), MarketRestFault.THROTTLED),
        (response(b"oops", status=502), MarketRestFault.SERVER_ERROR),
        (response(envelope({}, ret_code=10016)), MarketRestFault.SERVER_ERROR),
        (response(envelope({}, ret_code=10002)), MarketRestFault.REJECTED),
        (response(envelope({}, ret_code=777)), MarketRestFault.UNREADABLE),
        (response(b"<html>", status=200), MarketRestFault.UNREADABLE),
        (response({"result": {}}, status=200), MarketRestFault.UNREADABLE),
        (fault(FaultPhase.READ, FaultReason.DEADLINE_EXPIRED), MarketRestFault.TIMEOUT),
        (fault(FaultPhase.CONNECT, FaultReason.CONNECTION_REFUSED), MarketRestFault.UNREACHABLE),
        (fault(FaultPhase.READ, FaultReason.RESPONSE_TOO_LARGE), MarketRestFault.UNREADABLE),
    ],
)
def test_every_failure_maps_to_one_fault_of_the_port(
    answer: Any, expected: MarketRestFault
) -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, answer)
    error = failure(scripted.client.fetch_server_time)
    assert error.fault is expected
    assert scripted.client.diagnostics().faults == {expected: 1}


def test_the_captured_unknown_path_answer_is_unreadable() -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, captured("error_unknown_path_404.json"))
    assert body_bytes("error_unknown_path_404.json") == b""
    error = failure(scripted.client.fetch_server_time)
    assert (error.fault, error.http_status) == (MarketRestFault.UNREADABLE, 404)


def test_a_request_that_never_left_is_not_charged_and_one_that_did_is() -> None:
    scripted = rig()
    scripted.transport.on(TIME_PATH, fault(FaultPhase.CONNECT))
    failure(scripted.client.fetch_server_time)
    assert scripted.used() == 0
    scripted.transport.on(TIME_PATH, fault(FaultPhase.READ))
    failure(scripted.client.fetch_server_time)
    assert scripted.used() == 1


def test_a_closed_transport_is_unreachable_and_not_charged() -> None:
    scripted = rig()

    def closed(_request: HttpRequest) -> Any:
        raise TransportClosedError("closed")

    scripted.transport.on(TIME_PATH, closed)
    error = failure(scripted.client.fetch_server_time)
    assert error.fault is MarketRestFault.UNREACHABLE
    assert "transport:closed" in str(error)
    assert scripted.used() == 0


def test_an_answer_that_does_not_parse_is_unreadable_and_counted() -> None:
    scripted = rig()
    scripted.transport.on("/v5/market/orderbook", captured("orderbook_btcusdt_l50.json"))
    error = failure(lambda: scripted.client.fetch_orderbook("ETHUSDT", 50))
    assert error.fault is MarketRestFault.UNREADABLE
    diagnostics = scripted.client.diagnostics()
    assert diagnostics.unreadable_answers == 1
    assert len(diagnostics.samples) == 1


def test_bulk_rows_left_out_are_counted_with_samples() -> None:
    """SYNTHETIC: two ticker rows with a price in exponent form."""
    scripted = rig()
    body = copy.deepcopy(payload("tickers_linear_all_selected.json"))
    for row in body["result"]["list"][:2]:
        row["lastPrice"] = "1e3"
    scripted.transport.on(TICKERS_PATH, response(body))
    batch = run(scripted.client.fetch_tickers)
    assert batch.rejected == 2
    diagnostics = scripted.client.diagnostics()
    assert diagnostics.rejected_rows == 2
    assert len(diagnostics.samples) == 2
    assert all(sample.startswith("tickers: ") for sample in diagnostics.samples)


# --- the surface ----------------------------------------------------------------------------------


@pytest.mark.parametrize("subject", [BybitMarketClient, BybitReadClient])
def test_the_clients_hold_no_write_name(subject: type) -> None:
    names = public_surface(subject)
    assert write_names(names) == ()
    assert not any("sign" in name.lower() for name in names)


def test_the_listing_reads_charge_one_request_a_page() -> None:
    scripted = rig()
    scripted.transport.on(INSTRUMENTS_PATH, captured("instruments_linear_delivering.json"))
    listing = run(scripted.client.fetch_listing)
    assert (listing.pages, scripted.used()) == (1, 1)
    assert INSTRUMENTS.path == INSTRUMENTS_PATH
