"""Real Hub/Source statistics custody; old seven-read ports remain optional.

The peer's declared statistics pass through the actual unsigned HTTP adapter,
original Hub constructor and Source. These are DATA measurements, not financial
issuance, a full risk approval or default consumer readiness.
"""

import asyncio
import gc
import subprocess
import sys
from collections.abc import AsyncIterator, Callable, Iterable, Iterator
from contextlib import asynccontextmanager, contextmanager
from copy import copy
from dataclasses import replace
from datetime import datetime
from inspect import CO_ASYNC_GENERATOR, CO_COROUTINE, CO_GENERATOR
from pathlib import Path
from types import CellType, CodeType, FunctionType, MethodType
from weakref import ReferenceType, ref

import pytest

from tests.unit.binance_read.fake_exchange import Recorded, Reply, json_reply
from tests.unit.marketdata.support import RecordingMarketSourceWriter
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
from trader.marketdata import session as hub_module
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.inputs import RiskCollector
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import HubQuoteStatistics24hRead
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


def _healthy(reads: actor_cases._NativeHubReads, reading: HubQuoteStatistics24hRead) -> None:
    reads.statistics_source._validate_quote_statistics_24h_read(reading)
    reads.hub._validate_quote_statistics_24h_read(reading)


def test_actual_http_statistics_reach_same_hub_quote_without_financial_publication(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            case, key = (original.active.case, original.intent.instrument_key)
            before = await physical_census(case)
            reading = reads.statistics[key]
            _healthy(reads, reading)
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


def test_actual_hub_read_copy_and_foreign_hub_refuse_with_original_restored(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            _healthy(reads, reading)
            with pytest.raises(MarketRestError):
                reads.statistics_source._validate_quote_statistics_24h_read(copy(reading))
            foreign = original.active.case.public_source._hub_required()
            assert foreign is not reads.hub
            with pytest.raises(MarketRestError, match="actual same-Hub"):
                foreign._validate_quote_statistics_24h_read(reading)
            calls = 0

            class Unissued:
                def __hash__(self) -> int:
                    nonlocal calls
                    calls += 1
                    raise AssertionError("unissued receiver hash must not execute")

            with pytest.raises(MarketRestError):
                vars(MarketHub)["_validate_quote_statistics_24h_read"](Unissued(), reading)
            assert calls == 0
            _healthy(reads, reading)

    asyncio.run(scenario())


def _field_targets(reading: HubQuoteStatistics24hRead) -> tuple[tuple[object, str], ...]:
    observation, statistics = (reading.observation, reading.observation.statistics)
    return (
        *((reading, name) for name in ("symbol", "venue", "observation", "completed_mono_ns")),
        *(
            (observation, name)
            for name in (
                "statistics",
                "body_available_mono_ns",
                "page_accepted_mono_ns",
                "body_sha256",
            )
        ),
        *(
            (statistics, name)
            for name in ("symbol", "venue", "quote_volume", "last_price", "open_ms", "close_ms")
        ),
    )


def test_issued_read_and_nested_payload_field_changes_refuse_before_quote_consumer(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            key = original.intent.instrument_key
            reading = reads.statistics[key]
            for owner, name in _field_targets(reading):
                value = object.__getattribute__(owner, name)
                try:
                    object.__setattr__(owner, name, object())
                    with pytest.raises(MarketRestError):
                        reads.quote(key)
                finally:
                    object.__setattr__(owner, name, value)
                _healthy(reads, reading)

    asyncio.run(scenario())


@pytest.mark.parametrize("method", ["__hash__", "__eq__", "__getattribute__"])
def test_actual_read_definition_is_checked_before_weak_lookup_or_payload_getter(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            calls = 0

            def donor(*_args: object) -> object:
                nonlocal calls
                calls += 1
                raise AssertionError("donated DATA lookup must not execute")

            with monkeypatch.context() as change:
                change.setattr(HubQuoteStatistics24hRead, method, donor)
                with pytest.raises(MarketRestError):
                    reads.hub._validate_quote_statistics_24h_read(reading)
                assert calls == 0
            _healthy(reads, reading)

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


def test_original_supplier_clock_donation_after_http_await_refuses_before_callback(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            case, key = (original.active.case, original.intent.instrument_key)
            reading = reads.statistics[key]
            client = reads.statistics_source._risk_client
            assert type(client) is BinanceMarketClient
            calls = 0

            def donor() -> int:
                nonlocal calls
                calls += 1
                raise AssertionError("donated Clock callback must not execute")

            own = object.__getattribute__(reads.clock, "__dict__")
            assert "monotonic_ns" not in own
            with monkeypatch.context() as change:

                def donate() -> None:
                    change.setitem(own, "monotonic_ns", donor)

                operation = vars(BinanceMarketClient)["fetch_usdm_quote_statistics_24h_observed"]
                assert type(operation) is FunctionType
                with _at_actual_return(operation, client, donate) as seen:
                    with pytest.raises((MarketRestError, RuntimeError)):
                        await reads.statistics_source.quote_statistics_24h_snapshot(key.symbol)
                    assert seen == [True]
                    assert calls == 0
            assert "monotonic_ns" not in own
            _healthy(reads, reading)
            assert not case.owner._works
            assert await case.paper.owner.run(lambda writer: not writer.transaction_active)

    asyncio.run(scenario())


def test_completed_measurement_weak_witness_does_not_keep_discarded_read_alive(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            key = original.intent.instrument_key
            reading = reads.statistics.pop(key)
            _healthy(reads, reading)
            witness = ref(reading)
            del reading
            gc.collect()
            assert witness() is None
            assert not original.active.case.owner._works

    asyncio.run(scenario())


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


@pytest.mark.parametrize("field", ["operation", "monotonic"])
def test_original_issued_origin_callback_change_refuses_before_dispatch(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            origin = object.__getattribute__(reads.hub, "__dict__")["_statistics_origin"]
            original_callback = object.__getattribute__(origin, field)
            calls = 0

            def donor(*_args: object, **_kwargs: object) -> object:
                nonlocal calls
                calls += 1
                raise AssertionError("changed issued-Origin callback must not execute")

            try:
                object.__setattr__(origin, field, donor)
                with pytest.raises(MarketRestError):
                    await reads.statistics_source.quote_statistics_24h_snapshot(reading.symbol)
                assert calls == 0
            finally:
                object.__setattr__(origin, field, original_callback)
            _healthy(reads, reading)
            assert not original.active.case.owner._works

    asyncio.run(scenario())


def _supplier_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("donated actual supplier Code must not execute")


async def _supplier_coroutine_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("donated actual coroutine supplier Code must not execute")


@contextmanager
def _code_entries(code: CodeType) -> Iterator[list[bool]]:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next((index for index, name in enumerate(tools) if name is None))
    hits: list[bool] = []

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code:
            hits.append(True)

    monitor.use_tool_id(tool, "actual-statistics-callee-entry")
    try:
        assert monitor.get_events(tool) == monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield hits
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def _actual_cell(function: FunctionType, name: str) -> CellType:
    assert function.__closure__ is not None
    return function.__closure__[function.__code__.co_freevars.index(name)]


@pytest.mark.parametrize("field", ["operation", "monotonic"])
@pytest.mark.parametrize("replacement", ["tuple", "native_method"])
def test_actual_suppliers_cannot_disable_guard_and_same_function_code_fence(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, field: str, replacement: str
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            origin = object.__getattribute__(reads.hub, "__dict__")["_statistics_origin"]
            carrier = origin.suppliers
            assert type(carrier) is MethodType
            assert carrier.__func__ is hub_module._quote_statistics_object_current
            snapshots = carrier.__self__
            assert type(snapshots) is tuple
            with pytest.raises(AttributeError):
                object.__setattr__(carrier, "__self__", ())
            with pytest.raises(AttributeError):
                object.__setattr__(carrier, "__func__", _supplier_code_donor)
            assert carrier.__self__ is snapshots
            require_function = vars(hub_module)["_require_quote_statistics_origin"]
            assert type(require_function) is FunctionType
            registry = _actual_cell(require_function, "records").cell_contents
            witness = registry[reads.hub]
            assert all(type(value) is ReferenceType for value in witness)
            assert witness[-1]() is carrier
            selected = object.__getattribute__(origin, field)
            operation = selected.__func__ if type(selected) is MethodType else selected
            assert type(operation) is FunctionType
            assert operation.__closure__ is None
            before = len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr"))
            replacement_value = () if replacement == "tuple" else MethodType(carrier.__func__, ())
            try:
                object.__setattr__(origin, "suppliers", replacement_value)
                with monkeypatch.context() as change:
                    donor = (
                        _supplier_coroutine_code_donor
                        if field == "operation"
                        else _supplier_code_donor
                    )
                    kind_mask = CO_COROUTINE | CO_GENERATOR | CO_ASYNC_GENERATOR
                    assert (
                        operation.__code__.co_flags & kind_mask
                        == donor.__code__.co_flags & kind_mask
                    )
                    assert donor.__closure__ is None
                    change.setattr(operation, "__code__", donor.__code__)
                    with _code_entries(donor.__code__) as hits:
                        with pytest.raises(MarketRestError):
                            await reads.hub.quote_statistics_24h_snapshot(reading.symbol)
                        assert hits == []
            finally:
                object.__setattr__(origin, "suppliers", carrier)
            assert len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr")) == before
            assert origin.suppliers is carrier
            _healthy(reads, reading)
            assert not original.active.case.owner._works

    asyncio.run(scenario())


def test_actual_original_guard_primitive_cell_is_checked_before_guard_dispatch(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            require = vars(hub_module)["_require_quote_statistics_origin"]
            assert type(require) is FunctionType
            guard = _actual_cell(require, "originals").cell_contents
            assert type(guard) is FunctionType
            cell = _actual_cell(guard, "raw_any")
            calls = 0
            original_any: Callable[[Iterable[object]], bool] = cell.cell_contents

            def donor(values: Iterable[object]) -> bool:
                nonlocal calls
                calls += 1
                return original_any(values)

            with monkeypatch.context() as change:
                change.setattr(cell, "cell_contents", donor)
                with pytest.raises(MarketRestError):
                    reads.hub._validate_quote_statistics_24h_read(reading)
                assert calls == 0
            _healthy(reads, reading)

    asyncio.run(scenario())


def test_actual_require_primitive_cell_during_port_await_is_not_called_after_return(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            client = reads.statistics_source._risk_client
            require = vars(hub_module)["_require_quote_statistics_origin"]
            assert type(require) is FunctionType
            cell = _actual_cell(require, "raw_type")
            calls = 0

            def donor(value: object) -> type:
                nonlocal calls
                calls += 1
                return type(value)

            with monkeypatch.context() as change:

                def donate() -> None:
                    change.setattr(cell, "cell_contents", donor)

                operation = vars(BinanceMarketClient)["fetch_usdm_quote_statistics_24h_observed"]
                assert type(operation) is FunctionType
                with _at_actual_return(operation, client, donate) as seen:
                    with pytest.raises(MarketRestError):
                        await reads.hub.quote_statistics_24h_snapshot(reading.symbol)
                    assert seen == [True]
                    assert calls == 0
            _healthy(reads, reading)

    asyncio.run(scenario())


def test_actual_tracker_proxy_returning_original_data_is_refused_before_getter_or_get(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            tracker = reads.hub._tracker
            record = tracker.record(reading.symbol)
            assert record is not None
            assert record.is_trading
            calls = 0

            class Proxy:
                def record(self, _symbol: str) -> object:
                    nonlocal calls
                    calls += 1
                    return record

            before = len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr"))
            with monkeypatch.context() as change:
                change.setattr(reads.hub, "_tracker", Proxy())
                with pytest.raises(MarketRestError):
                    await reads.hub.quote_statistics_24h_snapshot(reading.symbol)
                assert calls == 0
            assert len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr")) == before
            assert reads.hub._tracker is tracker
            _healthy(reads, reading)

    asyncio.run(scenario())


def test_actual_record_admission_keeps_unsupported_symbols_and_segments_at_zero_get(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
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
            _healthy(reads, reading)

    asyncio.run(scenario())


@pytest.mark.parametrize("getter", ["is_trading", "status"])
def test_actual_record_property_code_is_checked_before_selected_admission(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, getter: str
) -> None:

    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            reading = reads.statistics[original.intent.instrument_key]
            descriptor = vars(ContractRecord)[getter]
            assert type(descriptor) is property
            operation = descriptor.fget
            assert type(operation) is FunctionType
            assert operation.__closure__ is None
            before = len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr"))
            with monkeypatch.context() as change:
                change.setattr(operation, "__code__", _supplier_code_donor.__code__)
                with _code_entries(_supplier_code_donor.__code__) as hits:
                    with pytest.raises(MarketRestError):
                        await reads.hub.quote_statistics_24h_snapshot(reading.symbol)
                    assert hits == []
            assert len(initial_inputs[0].futures.requests_for("/fapi/v1/ticker/24hr")) == before
            _healthy(reads, reading)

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


@contextmanager
def _original_clock_capture_count(clock: _HubClockData) -> Iterator[list[int]]:
    monitor, code = (sys.monitoring, hub_module._quote_statistics_clock.__code__)
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next((index for index, name in enumerate(tools) if name is None))
    starts: list[int] = []
    counts: list[int] = []

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code and sys._getframe(1).f_locals.get("value") is clock:
            starts.append(clock.getter_calls)

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        if actual is code and sys._getframe(1).f_locals.get("value") is clock:
            counts.append(clock.getter_calls - starts.pop())

    monitor.use_tool_id(tool, "actual-clock-metadata-getter-count")
    try:
        assert monitor.get_events(tool) == monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield counts
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert not starts
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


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
            with _original_clock_capture_count(clock) as counts:
                hub = MarketHub(
                    replace(parts, clock=clock, stats=client, transport=streams), config
                )
            assert counts == ([0] if mode == "slots" else [1])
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

    async def scenario() -> None:
        async with _clock_protocol_hub(initial_inputs, monkeypatch, mode) as (hub, client, clock):
            at_return: list[int] = []
            operation = vars(BinanceMarketClient)["fetch_usdm_quote_statistics_24h_observed"]
            assert type(operation) is FunctionType
            with _at_actual_return(
                operation, client, lambda: at_return.append(clock.getter_calls)
            ) as seen:
                reading = await hub.quote_statistics_24h_snapshot("BTCUSDT")
            assert seen == [True]
            assert at_return == [clock.getter_calls]
            assert clock.callback_calls > 0
            hub._validate_quote_statistics_24h_read(reading)
            assert (
                reading.observation.body_available_mono_ns
                <= reading.observation.page_accepted_mono_ns
                <= reading.completed_mono_ns
            )

    asyncio.run(scenario())


def _one_cell_clock_donor() -> CodeType:
    actual = object()

    def donor() -> int:
        if actual is not None:
            raise AssertionError("retained property Clock Code must not execute")
        raise AssertionError("retained property Clock Code must not execute")

    return donor.__code__


@pytest.mark.parametrize(
    "mode", ["slots", "property_method", "property_function", "property_functor_method"]
)
def test_retained_clock_callback_code_change_after_actual_port_is_refused_before_use(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:

    async def scenario() -> None:
        async with _clock_protocol_hub(initial_inputs, monkeypatch, mode) as (hub, client, _clock):
            reading = await hub.quote_statistics_24h_snapshot("BTCUSDT")
            origin = object.__getattribute__(hub, "__dict__")["_statistics_origin"]
            selected = origin.monotonic
            callback = selected.__func__ if type(selected) is MethodType else selected
            if mode == "property_functor_method":
                assert type(callback) is _MethodHubClockFunctor
                callback = vars(_MethodHubClockFunctor)["__call__"]
            assert type(callback) is FunctionType
            donor = (
                _one_cell_clock_donor() if callback.__closure__ else _supplier_code_donor.__code__
            )
            operation = vars(BinanceMarketClient)["fetch_usdm_quote_statistics_24h_observed"]
            assert type(operation) is FunctionType
            with monkeypatch.context() as change:

                def donate() -> None:
                    change.setattr(callback, "__code__", donor)

                with (
                    _code_entries(donor) as hits,
                    _at_actual_return(operation, client, donate) as seen,
                ):
                    with pytest.raises(MarketRestError):
                        await hub.quote_statistics_24h_snapshot("BTCUSDT")
                    assert seen == [True]
                    assert hits == []
            hub._validate_quote_statistics_24h_read(reading)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "mode", ["property_method", "property_function", "property_functor_method"]
)
def test_clock_property_definition_change_is_refused_without_getter_redispatch(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:

    async def scenario() -> None:
        async with _clock_protocol_hub(initial_inputs, monkeypatch, mode) as (hub, _client, clock):
            reading = await hub.quote_statistics_24h_snapshot("BTCUSDT")
            descriptor = vars(_PropertyHubClock)["monotonic_ns"]
            assert type(descriptor) is property
            getter = descriptor.fget
            assert type(getter) is FunctionType
            previous = clock.getter_calls
            with monkeypatch.context() as change:
                change.setattr(getter, "__code__", _supplier_code_donor.__code__)
                with _code_entries(_supplier_code_donor.__code__) as hits:
                    with pytest.raises(MarketRestError):
                        await hub.quote_statistics_24h_snapshot("BTCUSDT")
                    assert hits == []
                    assert clock.getter_calls == previous
            hub._validate_quote_statistics_24h_read(reading)

    asyncio.run(scenario())


_VIEW_BEFORE_CONSUMER = """
import asyncio
import importlib
import sys

sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
target = sys.argv[3]
from trader.marketdata import session, state

assert "trader.sys.service.runtime_inputs" not in sys.modules
from tests.unit.binance_market.rest_support import loopback_market
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.marketdata.hubkit import ORIGINS, FixedJitter, RecordingSink
from tests.unit.marketdata.support import RecordingMarketSourceWriter, make_policy, make_settings
from trader.adapters.base.transport import PatternScrubber, StreamSettings, create_stream_transport
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.restmeter import MeteredRest

from trader_domain.market_quality import RestRttWindow

class UnusedWaiter:
    async def wait_until(self, deadline_mono_ns):
        raise AssertionError("stopped metadata Hub must not wait")

hits = []
def donor(*args, **kwargs):
    hits.append("Code")
    raise AssertionError("view supplier donor must not execute")

class HostileMeta(type):
    def __getattribute__(cls, name):
        if name == "__dict__":
            hits.append("namespace")
            raise AssertionError("class namespace donor must not execute")
        return super().__getattribute__(name)

class HostileView(metaclass=HostileMeta):
    pass

async def scenario():
    with loopback_rig() as peer:
        market = loopback_market(peer)
        streams = create_stream_transport(
            StreamSettings(allowed_origins=frozenset()), peer.clock, PatternScrubber()
        )
        try:
            settings = make_settings(book_min_levels=3)
            hub = session.MarketHub(
                session.HubParts(
                    transport=streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=MeteredRest(market.client, peer.clock, RestRttWindow()),
                    clock_service=market.adapter._clock_service,
                    source_writer=RecordingMarketSourceWriter(),
                    clock=peer.clock,
                    waiter=UnusedWaiter(),
                    jitter=FixedJitter(1.0),
                    rate_sink=RecordingSink(),
                ),
                session.HubConfig(settings=settings, policy=make_policy(), origins=ORIGINS),
            )
            assert "trader.sys.service.runtime_inputs" not in sys.modules
            metadata = vars(session.MarketHub)["_quote_statistics_24h_metadata"]
            current = lambda: metadata(hub)
            current()
            actual_view = hub.view
            assert actual_view is vars(hub)["_view"]
            assert actual_view.symbol("BTCUSDT") is None
            original = None
            selected = None
            if target == "view_alias":
                original = state.MarketViewImpl
                state.MarketViewImpl = HostileView
            elif target != "healthy":
                selected = (
                    vars(session.MarketHub)["view"].fget
                    if target == "view"
                    else vars(state.MarketViewImpl)[target]
                )
                assert selected.__closure__ is None and donor.__closure__ is None
                kind_mask = 0x20 | 0x80 | 0x200
                assert selected.__code__.co_flags & kind_mask == donor.__code__.co_flags & kind_mask
                original = selected.__code__
                selected.__code__ = donor.__code__
            try:
                importlib.import_module("trader.sys.service.runtime_inputs")
                assert hits == []
                if target == "healthy":
                    current()
                    assert hub.view is actual_view
                    verdict = actual_view.verdict("BTCUSDT")
                    assert verdict.excluded and not verdict.gate_open
                else:
                    try:
                        current()
                    except RuntimeError as error:
                        assert str(error) in (
                            "PAPER_HUB_ORIGINAL_READS_REQUIRED",
                            "PAPER_READ_DEFINING_ORIGIN_REQUIRED",
                        )
                    else:
                        raise AssertionError("changed earlier producer metadata was accepted")
                    assert hits == []
            finally:
                if target == "view_alias":
                    state.MarketViewImpl = original
                elif selected is not None:
                    selected.__code__ = original
            current()
            assert hub.view is actual_view
            assert actual_view.symbol("BTCUSDT") is None
            assert hits == []
            assert not hub.running and hub.live_tasks == 0
        finally:
            await streams.aclose()
            await market.transport.aclose()
            await market.adapter.close()

asyncio.run(scenario())
print("VIEW_EARLIER_ORIGIN_CLOSED")
"""


@pytest.mark.parametrize("target", ["healthy", "view", "symbol", "verdict", "view_alias"])
def test_earlier_view_origin_refuses_code_and_class_donors_before_consumer_capture(
    target: str,
) -> None:
    # Actual own-package producer is loaded before the consumer in a fresh interpreter.
    # The stopped original Hub uses native ports/owned Clock, never a financial Source grant.
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            _VIEW_BEFORE_CONSUMER,
            str(root / "src"),
            str(root),
            target,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "VIEW_EARLIER_ORIGIN_CLOSED"
