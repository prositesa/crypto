"""Real Hub/Source statistics custody; old seven-read ports remain optional.

The peer's declared statistics pass through the actual unsigned HTTP adapter,
original Hub constructor and Source. These are DATA measurements, not financial
issuance, a full risk approval or default consumer readiness.
"""

import asyncio
import gc
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from types import CodeType, FunctionType, MethodType
from typing import cast

import pytest

from tests.unit.binance_read.fake_exchange import Recorded, Reply, json_reply
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import RecordingMarketSourceWriter, run_async
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    initial_inputs,
    physical_census,
)
from trader.adapters.base.transport import PatternScrubber, StreamSettings, create_stream_transport
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.inputs import RiskCollector
from trader_domain.clock import Clock, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import (
    QuoteStatistics24hObservation,
    UsdMQuoteStatistics24h,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.venues import VenueId

__all__ = ["initial_inputs"]


@asynccontextmanager
async def _actual_statistics(
    initial: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[actor_cases._ControlledManualChain, actor_cases._NativeHubReads]]:
    async with (
        read_cases._active_case(initial, monkeypatch) as active,
        actor_cases._controlled_manual_chain(active, initial, observe_cost=False) as original,
    ):
        collector = original.risk._source
        assert isinstance(collector, RiskCollector)
        reads = collector._venues[VenueId.BINANCE].funding
        assert type(reads) is actor_cases._NativeHubReads
        assert reads.statistics_source is original.plans._owned().market
        assert reads.statistics_source._hub_required() is reads.hub
        assert reads.statistics_source._controller is active.case.owner.market_source()
        yield (original, reads)


def _stopped_genuine_hub_parts(hub: MarketHub) -> tuple[HubParts, HubConfig]:
    """Borrow original ports without rebinding a Clock provider; no Source is issued."""
    collaborators = hub._supervisor._parts
    assert collaborators.clock is hub._clock
    assert collaborators.waiter is hub._waiter
    assert collaborators.catalog is hub._catalog
    parts = HubParts(
        transport=collaborators.transport,
        catalog=collaborators.catalog,
        decoder=collaborators.decoder,
        rest=hub._rest,
        clock_service=hub._clock_service,
        source_writer=RecordingMarketSourceWriter(),
        clock=hub._clock,
        waiter=hub._waiter,
        jitter=collaborators.jitter,
        rate_sink=collaborators.rate_sink,
        rest_pool=hub._rest_pool,
        candles=hub._candles,
    )
    assert parts.stats is None
    return parts, HubConfig(
        settings=hub._settings,
        policy=hub._policy,
        origins=hub._supervisor._config.origins,
    )


def test_actual_http_statistics_reach_same_hub_quote_without_financial_publication(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            case, key = (original.active.case, original.intent.instrument_key)
            before = await physical_census(case)
            reading = reads.statistics[key]
            statistics, observation = (reading.observation.statistics, reading.observation)
            assert reading.symbol == key.symbol == statistics.symbol
            assert reading.venue is statistics.venue is ContractVenue.USD_M
            assert statistics.close_ms - statistics.open_ms == 24 * 60 * 60 * 1000
            assert statistics.quote_volume > 0
            assert statistics.last_price > 0
            assert (
                observation.body_available_mono_ns
                <= observation.page_accepted_mono_ns
                <= reading.completed_mono_ns
            )
            assert len(observation.body_sha256) == 64
            quote = reads.quote(key)
            assert quote is not None
            assert quote.volume is not None
            assert quote.volume.quote_volume_24h == statistics.quote_volume
            assert quote.volume.as_of_utc_ns == statistics.close_ms * 1000000
            assert quote.last_price == statistics.last_price
            assert quote.last_price_as_of_utc_ns == statistics.close_ms * 1000000
            assert not case.owner._works
            assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
            assert await physical_census(case) == before

    asyncio.run(scenario())


@contextmanager
def _at_actual_return(
    function: FunctionType, expected: object, action: Callable[[], None]
) -> Iterator[list[bool]]:
    monitor, code = (sys.monitoring, function.__code__)
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next((index for index, name in enumerate(tools) if name is None))
    seen: list[bool] = []

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        if actual is code and sys._getframe(1).f_locals.get("self") is expected:
            assert not seen
            seen.append(True)
            action()

    monitor.use_tool_id(tool, "actual-hub-statistics-return")
    try:
        assert monitor.get_events(tool) == monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def test_old_seven_read_hub_without_optional_statistics_stays_explicitly_unavailable(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (_original, reads):
            parts, config = _stopped_genuine_hub_parts(reads.hub)
            assert not hasattr(parts.rest, "fetch_usdm_quote_statistics_24h_observed")
            assert parts.stats is None
            hub = MarketHub(parts, config)
            before = len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr"))
            with pytest.raises(MarketRestError) as caught:
                await hub.quote_statistics_24h_snapshot("BTCUSDT")
            assert caught.value.fault is MarketRestFault.UNREADABLE
            assert len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr")) == before
            assert not hub.running
            assert hub.live_tasks == 0

    asyncio.run(scenario())


def test_actual_record_admission_keeps_unsupported_symbols_and_segments_at_zero_get(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            assert original.intent.instrument_key in reads.statistics
            before = len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr"))
            for symbol in ("NOT_LISTED", "BTCUSD_PERP", "OMGUSDT"):
                record = reads.hub._tracker.record(symbol)
                assert (
                    record is None
                    or record.venue is not ContractVenue.USD_M
                    or (not record.is_trading)
                )
                with pytest.raises(MarketRestError) as refused:
                    await reads.hub.quote_statistics_24h_snapshot(symbol)
                assert refused.value.fault is MarketRestFault.REJECTED
                assert len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr")) == before

    asyncio.run(scenario())


class _HubClockData:
    __slots__ = (
        "_function",
        "_method_function",
        "_original",
        "callback_calls",
        "getter_calls",
        "mode",
    )

    def __init__(self, original: Clock, mode: str) -> None:
        self._original = original
        self.mode = mode
        self.getter_calls = self.callback_calls = 0

        def read() -> int:
            self.callback_calls += 1
            return self._original.monotonic_ns()

        self._function = read
        self._method_function = _MethodHubClockFunctor()

    def _read(self) -> int:
        self.callback_calls += 1
        return self._original.monotonic_ns()

    def now_utc_ns(self) -> int:
        return self._original.now_utc_ns()

    def now_utc(self) -> datetime:
        return self._original.now_utc()


class _MethodHubClockFunctor:
    __slots__ = ()

    def __call__(self, clock: _HubClockData) -> int:
        return clock._read()


class _SlotHubClock(_HubClockData):
    __slots__ = ()

    def monotonic_ns(self) -> int:
        return self._read()


class _PropertyHubClock(_HubClockData):
    __slots__ = ()

    @property
    def monotonic_ns(self) -> Callable[[], int]:
        self.getter_calls += 1
        if self.mode == "property_functor_method":
            return MethodType(self._method_function, self)
        return self._function if self.mode == "property_function" else self._read


@asynccontextmanager
async def _clock_protocol_hub(
    initial: InitialInputs, monkeypatch: pytest.MonkeyPatch, mode: str
) -> AsyncIterator[tuple[MarketHub, BinanceMarketClient, _SlotHubClock | _PropertyHubClock]]:
    async with _actual_statistics(initial, monkeypatch) as (_original, reads):
        peer = initial[0]
        actual = reads.statistics_source._risk_client
        assert actual._clock is reads.hub._clock
        clock = (
            _SlotHubClock(reads.hub._clock, mode)
            if mode == "slots"
            else _PropertyHubClock(reads.hub._clock, mode)
        )
        client = BinanceMarketClient(
            actual._client,
            budgets=actual._budgets,
            clock=clock,
            exchange_now=actual._exchange_now,
        )

        def declared(message: Recorded) -> Reply:
            assert message.method == "GET"
            assert message.query == {"symbol": "BTCUSDT"}
            closed = peer.futures.server_time_ms()
            return json_reply(
                {
                    "symbol": "BTCUSDT",
                    "quoteVolume": "123456.25",
                    "lastPrice": "42.125",
                    "openTime": closed - 86400000,
                    "closeTime": closed,
                }
            )

        peer.futures.route("/fapi/v1/ticker/24hr", declared)
        parts, config = _stopped_genuine_hub_parts(reads.hub)
        streams = create_stream_transport(
            StreamSettings(
                allowed_origins=frozenset(config.origins.values()),
                allow_plaintext_loopback=True,
                compression=config.settings.compression,
            ),
            clock,
            PatternScrubber(),
        )
        assert type(streams) is WebSocketStreamTransport
        try:
            hub = MarketHub(replace(parts, clock=clock, stats=client, transport=streams), config)
            assert await hub._universe.read_once(ContractVenue.USD_M)
            yield (hub, client, clock)
            assert not hub.running
            assert hub.live_tasks == 0
            assert streams.live_session_count == 0
        finally:
            await streams.aclose()
            assert streams.live_session_count == 0
            gc.collect()


@pytest.mark.parametrize(
    "mode", ["slots", "property_method", "property_function", "property_functor_method"]
)
def test_original_hub_supports_slots_and_one_property_clock_getter_over_real_http(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    # The Hub reads its injected clock again after the port returns (completed_mono_ns), so the
    # Hub itself no longer counts getter calls here. The client's own rule of reading the
    # property getter once per page is covered by
    # test_quote_statistics_property_clock_keeps_same_epoch_and_reads_getter_once in
    # tests/unit/binance_market/test_quote_statistics_24h_observation.py.

    async def scenario() -> None:
        async with _clock_protocol_hub(initial_inputs, monkeypatch, mode) as (hub, client, clock):
            operation = vars(BinanceMarketClient)["fetch_usdm_quote_statistics_24h_observed"]
            assert type(operation) is FunctionType
            with _at_actual_return(operation, client, lambda: None) as seen:
                reading = await hub.quote_statistics_24h_snapshot("BTCUSDT")
            assert seen == [True]
            assert clock.callback_calls > 0
            assert (
                reading.observation.body_available_mono_ns
                <= reading.observation.page_accepted_mono_ns
                <= reading.completed_mono_ns
            )

    asyncio.run(scenario())


class _ScriptedStatistics:
    """A statistics port that answers each read with ``answer`` and lets the clock run on."""

    def __init__(self, clock: ManualClock, answer: Callable[[ManualClock, str], object]) -> None:
        self.clock = clock
        self.answer = answer
        self.symbols: list[str] = []

    async def fetch_usdm_quote_statistics_24h_observed(
        self, *, symbol: str
    ) -> QuoteStatistics24hObservation:
        self.symbols.append(symbol)
        result = self.answer(self.clock, symbol)
        self.clock.advance_ns(_READ_NS)
        return cast("QuoteStatistics24hObservation", result)


_READ_NS = 7_000_000


def _scripted_hub(
    answer: Callable[[ManualClock, str], object],
) -> tuple[MarketHub, _ScriptedStatistics]:
    """A fake-world Hub with the optional statistics port and the captured USD-M listing."""
    rig = make_hub()
    stats = _ScriptedStatistics(rig.clock, answer)
    hub = MarketHub(
        replace(rig.parts, stats=stats, source_writer=RecordingMarketSourceWriter()), rig.config
    )
    hub._tracker.update(rig.rest.listings[ContractVenue.USD_M], rig.clock.monotonic_ns())
    return hub, stats


def _observation(clock: ManualClock, symbol: str) -> QuoteStatistics24hObservation:
    close_ms = clock.now_utc_ns() // 1_000_000
    mono = clock.monotonic_ns()
    return QuoteStatistics24hObservation(
        statistics=UsdMQuoteStatistics24h(
            symbol=symbol,
            venue=ContractVenue.USD_M,
            quote_volume=Decimal("123456.25"),
            last_price=Decimal("42.125"),
            open_ms=close_ms - 86_400_000,
            close_ms=close_ms,
        ),
        body_available_mono_ns=mono,
        page_accepted_mono_ns=mono,
        body_sha256="0" * 64,
    )


def test_hub_read_completes_on_the_injected_clock_after_the_port_answers() -> None:
    hub, stats = _scripted_hub(_observation)
    before = stats.clock.monotonic_ns()
    reading = run_async(hub.quote_statistics_24h_snapshot("BTCUSDT"))
    assert stats.symbols == ["BTCUSDT"]
    assert reading.symbol == "BTCUSDT"
    assert reading.venue is ContractVenue.USD_M
    assert reading.observation.page_accepted_mono_ns == before
    assert reading.completed_mono_ns == before + _READ_NS == stats.clock.monotonic_ns()


def test_hub_read_refuses_a_port_answer_of_another_type_as_unreadable() -> None:
    hub, stats = _scripted_hub(lambda _clock, symbol: {"symbol": symbol})
    with pytest.raises(MarketRestError) as caught:
        run_async(hub.quote_statistics_24h_snapshot("BTCUSDT"))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert stats.symbols == ["BTCUSDT"]
