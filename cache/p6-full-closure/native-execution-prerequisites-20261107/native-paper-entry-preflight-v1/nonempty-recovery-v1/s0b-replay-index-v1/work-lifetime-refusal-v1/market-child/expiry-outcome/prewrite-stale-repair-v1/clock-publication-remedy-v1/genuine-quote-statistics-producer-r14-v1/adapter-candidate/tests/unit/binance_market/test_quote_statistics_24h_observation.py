"""Strict USD-M 24h statistics DATA over the original real loopback HTTP pipeline.

The synthetic peer owns no exchange/Clock/Source/financial authority. The real
stdlib transport supplies body receipt and SHA; the client samples page acceptance.
"""

import asyncio
import gc
import sys
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from types import CodeType, FunctionType
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import (
    START_MONO_NS,
    LoopbackMarket,
    loopback_market,
    scripted_market,
)
from tests.unit.binance_read.fake_exchange import Reply, error_reply
from tests.unit.binance_read.rig import loopback_rig
from trader.adapters.base.transport import HttpRequest, HttpResponse
from trader.adapters.binance import market_client as client_module
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.market_endpoints import MARKET_ENDPOINTS, USD_M_QUOTE_STATISTICS_24H
from trader.adapters.binance.parse_market_rest import parse_usdm_quote_statistics_24h
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import QuoteStatistics24hObservation
from trader_domain.market_ports import MarketRestError, MarketRestFault

PATH = "/fapi/v1/ticker/24hr"
SYMBOL = "BTCUSDT"
BODY = (
    b'{ "symbol":"BTCUSDT", "quoteVolume":"123456.2500", "lastPrice":"42.1250",'
    b' "openTime":1700000000000, "closeTime":1700086399999, "ignored":"new field" }'
)
_POST_INIT_DONOR_CALLS: list[str] = []


def _payload(**changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        "symbol": SYMBOL,
        "quoteVolume": "123456.2500",
        "lastPrice": "42.1250",
        "openTime": 1_700_000_000_000,
        "closeTime": 1_700_086_399_999,
    }
    values.update(changes)
    return values


def _scenario(body: Callable[[LoopbackMarket], Awaitable[None]]) -> None:
    async def main() -> None:
        with loopback_rig() as rig:
            market = loopback_market(rig)
            try:
                await body(market)
            finally:
                await market.transport.aclose()
                await market.adapter.close()
                gc.collect()

    asyncio.run(main())


@contextmanager
def _on_original_return(code: CodeType, action: Callable[[], None]) -> Iterator[list[int]]:
    """One bounded original-code return event; restore the exact local monitor scope."""
    tool = next(
        (value for value in range(5, -1, -1) if sys.monitoring.get_tool(value) is None), None
    )
    assert tool is not None
    hits = [0]

    def returned(actual: CodeType, _offset: int, _result: object) -> None:
        if actual is code and hits[0] == 0:
            hits[0] += 1
            action()

    sys.monitoring.use_tool_id(tool, "quote statistics callback boundary")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        yield hits
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


def _post_init_donor(self: object) -> None:
    _POST_INIT_DONOR_CALLS.append(type(self).__name__)


def test_quote_statistics_parser_retains_exact_exchange_window_and_decimals() -> None:
    row = parse_usdm_quote_statistics_24h(_payload(ignored="new field"), symbol=SYMBOL)
    assert row.symbol == SYMBOL
    assert row.venue is ContractVenue.USD_M
    assert row.quote_volume.as_tuple() == Decimal("123456.2500").as_tuple()
    assert row.last_price.as_tuple() == Decimal("42.1250").as_tuple()
    assert (row.open_ms, row.close_ms) == (1_700_000_000_000, 1_700_086_399_999)
    assert (
        parse_usdm_quote_statistics_24h(_payload(quoteVolume="0"), symbol=SYMBOL).quote_volume == 0
    )


@pytest.mark.parametrize("field", ["symbol", "quoteVolume", "lastPrice", "openTime", "closeTime"])
def test_quote_statistics_parser_requires_every_field(field: str) -> None:
    row = _payload()
    del row[field]
    with pytest.raises(ParseFailure):
        parse_usdm_quote_statistics_24h(row, symbol=SYMBOL)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("symbol", "OTHERUSDT"),
        ("symbol", ""),
        ("quoteVolume", -1),
        ("quoteVolume", Decimal(1)),
        ("quoteVolume", "-1"),
        ("quoteVolume", "+1"),
        ("quoteVolume", " 1"),
        ("quoteVolume", "1e2"),
        ("quoteVolume", "NaN"),
        ("quoteVolume", "Infinity"),
        ("quoteVolume", "\u0661"),
        ("quoteVolume", "1" * 65),
        ("lastPrice", "0"),
        ("lastPrice", "-1"),
        ("lastPrice", 1.25),
        ("openTime", True),
        ("openTime", -1),
        ("openTime", "1700000000000"),
        ("closeTime", 1.0),
        ("closeTime", 2**63),
        ("closeTime", 1_699_999_999_999),
    ],
)
def test_quote_statistics_parser_refuses_malformed_field(field: str, value: object) -> None:
    with pytest.raises(ParseFailure):
        parse_usdm_quote_statistics_24h(_payload(**{field: value}), symbol=SYMBOL)


@pytest.mark.parametrize("payload", [None, [], [_payload()], "data", 1, {1: "data"}])
def test_quote_statistics_parser_refuses_non_single_native_object(payload: object) -> None:
    with pytest.raises(ParseFailure):
        parse_usdm_quote_statistics_24h(payload, symbol=SYMBOL)


def test_quote_statistics_loopback_is_one_unsigned_usdm_get_with_original_receipts() -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        before = market.rig.clock.monotonic_ns()
        observed = await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        after = market.rig.clock.monotonic_ns()
        assert observed.statistics == parse_usdm_quote_statistics_24h(_payload(), symbol=SYMBOL)
        assert before <= observed.body_available_mono_ns <= observed.page_accepted_mono_ns <= after
        assert observed.body_sha256 == sha256(BODY).hexdigest()
        (sent,) = market.futures.requests
        assert (sent.method, sent.path, sent.query) == ("GET", PATH, {"symbol": SYMBOL})
        assert not sent.has_api_key_header
        assert market.coin_m.requests == []
        assert market.rig.spot.requests == []
        assert market.used() == 1
        assert market.client.diagnostics().faults == {}
        assert MARKET_ENDPOINTS[USD_M_QUOTE_STATISTICS_24H.name] is USD_M_QUOTE_STATISTICS_24H
        assert USD_M_QUOTE_STATISTICS_24H.weight(symbol_given=False) == 40
        assert USD_M_QUOTE_STATISTICS_24H.signed is False

    _scenario(body)


@pytest.mark.parametrize(
    "payload", [[_payload()], _payload(symbol="OTHERUSDT"), _payload(lastPrice="0")]
)
def test_quote_statistics_loopback_bad_answer_stays_charged(payload: object) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.respond(PATH, payload)
        with pytest.raises(MarketRestError) as caught:
            await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert caught.value.fault is MarketRestFault.UNREADABLE
        assert market.used() == 1
        assert len(market.futures.requests) == 1
        assert market.coin_m.requests == []
        assert market.client.diagnostics().unreadable_answers == 1

    _scenario(body)


@pytest.mark.parametrize("symbol", ["", "BTC USDT", "BTC/USDT"])
def test_quote_statistics_loopback_local_symbol_refusal_sends_nothing(symbol: str) -> None:
    async def body(market: LoopbackMarket) -> None:
        with pytest.raises(MarketRestError) as caught:
            await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=symbol)
        assert caught.value.fault is MarketRestFault.REJECTED
        assert market.futures.requests == []
        assert market.coin_m.requests == []
        assert market.used() == 0

    _scenario(body)


@pytest.mark.parametrize(
    ("status", "fault"), [(429, MarketRestFault.THROTTLED), (418, MarketRestFault.BANNED)]
)
def test_quote_statistics_loopback_original_cooldown_is_shared_and_never_retried(
    status: int, fault: MarketRestFault
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.fail(PATH, error_reply(status, -1003, headers=(("Retry-After", "5"),)))
        with pytest.raises(MarketRestError) as caught:
            await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert caught.value.fault is fault
        assert caught.value.http_status == status
        assert 4 * NS_PER_S < (caught.value.retry_after_ns or 0) <= 5 * NS_PER_S
        with pytest.raises(MarketRestError) as refused:
            await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert refused.value.fault is fault
        assert refused.value.http_status is None
        assert len(market.futures.requests) == 1
        assert market.used() == 1
        assert market.budgets[HostKind.FUTURES] is market.budgets[HostKind.COIN_M]

    _scenario(body)


def test_quote_statistics_parser_alias_donor_is_not_called_after_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        calls: list[str] = []

        def donor(payload: object, *, symbol: str) -> Any:
            calls.append(symbol)
            return parse_usdm_quote_statistics_24h(payload, symbol=symbol)

        with monkeypatch.context() as patch:

            def replace() -> None:
                patch.setattr(client_module, "parse_usdm_quote_statistics_24h", donor)

            with (
                _on_original_return(BinanceMarketClient._get_observed.__code__, replace) as hits,
                pytest.raises(MarketRestError, match="original callback metadata changed"),
            ):
                await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert hits == [1]
        assert calls == []
        assert len(market.futures.requests) == 1
        restored = await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert restored.statistics.symbol == SYMBOL
        assert market.used() == 2

    _scenario(body)


def test_quote_statistics_clock_donor_is_not_called_after_original_parser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        calls: list[str] = []
        original = market.rig.clock.monotonic_ns

        def donor(_self: object) -> int:
            calls.append("mono")
            return original()

        with monkeypatch.context() as patch:

            def replace() -> None:
                patch.setattr(type(market.rig.clock), "monotonic_ns", donor)

            with (
                _on_original_return(parse_usdm_quote_statistics_24h.__code__, replace) as hits,
                pytest.raises(MarketRestError, match="original callback metadata changed"),
            ):
                await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert hits == [1]
        assert calls == []
        restored = await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert restored.page_accepted_mono_ns >= restored.body_available_mono_ns
        assert market.used() == 2

    _scenario(body)


def test_quote_statistics_observation_validator_code_donor_is_not_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        _POST_INIT_DONOR_CALLS.clear()
        with monkeypatch.context() as patch:

            def replace() -> None:
                patch.setattr(
                    QuoteStatistics24hObservation.__post_init__,
                    "__code__",
                    _post_init_donor.__code__,
                )

            with (
                _on_original_return(parse_usdm_quote_statistics_24h.__code__, replace) as hits,
                pytest.raises(MarketRestError, match="original callback metadata changed"),
            ):
                await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert hits == [1]
        assert _POST_INIT_DONOR_CALLS == []
        restored = await market.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert restored.body_sha256 == sha256(BODY).hexdigest()
        assert market.used() == 2

    _scenario(body)


def _supplied_reply(mono: int | None) -> HttpResponse:
    """Mechanical negative/ordering DATA only; never an actual transport origin."""
    return HttpResponse(
        status=200,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=(),
        body=BODY,
        elapsed_ms=0,
        body_available_mono_ns=mono,
    )


@pytest.mark.parametrize("mono", [None, START_MONO_NS + 1])
def test_quote_statistics_supplied_missing_or_late_receipt_is_not_late_stamped(
    mono: int | None,
) -> None:
    async def body() -> None:
        rig = scripted_market()
        rig.scripted.on(PATH, _supplied_reply(mono))
        try:
            with pytest.raises(MarketRestError) as caught:
                await rig.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
            assert caught.value.fault is MarketRestFault.UNREADABLE
            assert len(rig.scripted.requests) == 1
            assert rig.used() == 1
        finally:
            await rig.transport.aclose()
            await rig.adapter.close()

    asyncio.run(body())


def test_quote_statistics_page_acceptance_samples_after_original_parser() -> None:
    async def body() -> None:
        rig = scripted_market()
        rig.scripted.on(PATH, _supplied_reply(START_MONO_NS))
        try:
            with _on_original_return(
                parse_usdm_quote_statistics_24h.__code__, lambda: rig.clock.advance_ns(NS_PER_S)
            ) as hits:
                observed = await rig.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
            assert hits == [1]
            assert observed.body_available_mono_ns == START_MONO_NS
            assert observed.page_accepted_mono_ns == START_MONO_NS + NS_PER_S
            assert observed.body_sha256 == sha256(BODY).hexdigest()
            assert len(rig.scripted.requests) == 1
            assert rig.used() == 1
        finally:
            await rig.transport.aclose()
            await rig.adapter.close()

    asyncio.run(body())


def test_quote_statistics_original_interruption_identity_is_preserved() -> None:
    async def body() -> None:
        rig = scripted_market()
        primary = asyncio.CancelledError("SYNTHETIC interruption")
        tasks: list[asyncio.Task[Any] | None] = []

        def interrupt(_sent: HttpRequest) -> HttpResponse:
            tasks.append(asyncio.current_task())
            raise primary

        rig.scripted.on(PATH, interrupt)
        original_task = asyncio.current_task()
        try:
            with pytest.raises(asyncio.CancelledError) as caught:
                await rig.client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
            assert caught.value is primary
            assert tasks == [original_task]
            assert len(rig.scripted.requests) == 1
            assert rig.used() == 1
        finally:
            await rig.transport.aclose()
            await rig.adapter.close()

    asyncio.run(body())


_PROPERTY_DONOR_CALLS: list[str] = []


class _PropertyClock:
    """Actual injected protocol Clock; its one getter returns original fixed callback DATA."""

    def __init__(self, original: Clock, mode: str) -> None:
        self._original = original
        self.mode = mode
        self.getter_calls = 0
        self.callback_calls = 0

        def read() -> int:
            self.callback_calls += 1
            return self._original.monotonic_ns()

        self._function = read

    @property
    def monotonic_ns(self) -> Callable[[], int]:
        self.getter_calls += 1
        return self._read if self.mode == "method" else self._function

    def _read(self) -> int:
        self.callback_calls += 1
        return self._original.monotonic_ns()

    def now_utc_ns(self) -> int:
        raise AssertionError("observed page must not read UTC")

    def now_utc(self) -> datetime:
        raise AssertionError("observed page must not read UTC")


def _property_client(market: LoopbackMarket, clock: Clock) -> BinanceMarketClient:
    """Use the SAME real original ReadClient/transport and budgets; no source origin is issued."""
    return BinanceMarketClient(
        market.client._client,
        budgets=market.budgets,
        clock=clock,
        exchange_now=market.client._exchange_now,
    )


def _property_method_donor(self: _PropertyClock) -> int:
    _PROPERTY_DONOR_CALLS.append("method")
    return self._original.monotonic_ns()


def _property_getter_donor(self: _PropertyClock) -> Callable[[], int]:
    _PROPERTY_DONOR_CALLS.append("getter")
    return self._read


def _property_function_donor_code(held: _PropertyClock) -> CodeType:
    def read() -> int:
        _PROPERTY_DONOR_CALLS.append("function")
        return held._original.monotonic_ns()

    return read.__code__


def _property_clock_subject(clock: _PropertyClock, mutation: str) -> tuple[FunctionType, CodeType]:
    original: object
    if mutation == "getter":
        slot = vars(_PropertyClock)["monotonic_ns"]
        assert isinstance(slot, property)
        original = slot.fget
        donor = _property_getter_donor.__code__
    elif mutation == "method":
        original = vars(_PropertyClock)["_read"]
        donor = _property_method_donor.__code__
    else:
        original = clock._function
        donor = _property_function_donor_code(clock)
    assert isinstance(original, FunctionType)
    assert len(original.__code__.co_freevars) == len(donor.co_freevars)
    return original, donor


@pytest.mark.parametrize("mode", ["method", "function"])
def test_quote_statistics_property_clock_keeps_same_epoch_and_reads_getter_once(mode: str) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        clock = _PropertyClock(market.rig.clock, mode)
        client = _property_client(market, clock)
        before = market.rig.clock.monotonic_ns()
        observed = await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        after = market.rig.clock.monotonic_ns()
        assert clock.getter_calls == 1
        assert clock.callback_calls == 1
        assert before <= observed.body_available_mono_ns <= observed.page_accepted_mono_ns <= after
        assert observed.body_sha256 == sha256(BODY).hexdigest()
        assert observed.statistics.symbol == SYMBOL
        assert len(market.futures.requests) == 1
        assert market.used() == 1
        assert market.coin_m.requests == []

    _scenario(body)


@pytest.mark.parametrize("mutation", ["getter", "method", "function"])
def test_quote_statistics_property_clock_callback_code_donor_is_not_called(
    mutation: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def body(market: LoopbackMarket) -> None:
        market.futures.route(PATH, lambda _: Reply(body=BODY))
        clock = _PropertyClock(market.rig.clock, "function" if mutation == "function" else "method")
        client = _property_client(market, clock)
        original, donor = _property_clock_subject(clock, mutation)
        _PROPERTY_DONOR_CALLS.clear()
        with monkeypatch.context() as patch:

            def replace() -> None:
                patch.setattr(original, "__code__", donor)

            with (
                _on_original_return(BinanceMarketClient._get_observed.__code__, replace) as hits,
                pytest.raises(MarketRestError, match="original callback metadata changed"),
            ):
                await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert hits == [1]
        assert _PROPERTY_DONOR_CALLS == []
        assert clock.getter_calls == 1
        assert clock.callback_calls == 0
        assert len(market.futures.requests) == 1
        restored = await client.fetch_usdm_quote_statistics_24h_observed(symbol=SYMBOL)
        assert clock.getter_calls == 2
        assert clock.callback_calls == 1
        assert restored.statistics.symbol == SYMBOL
        assert restored.page_accepted_mono_ns >= restored.body_available_mono_ns
        assert restored.body_sha256 == sha256(BODY).hexdigest()
        assert len(market.futures.requests) == 2
        assert market.used() == 2
        assert market.coin_m.requests == []

    _scenario(body)
