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
from copy import copy
from dataclasses import replace
from types import CodeType, FunctionType
from weakref import ref

import pytest

from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_initial_state import (
    InitialInputs,
    initial_inputs,
    physical_census,
)
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.marketdata.session import MarketHub
from trader.risk.inputs import RiskCollector
from trader_domain.contract_family import ContractVenue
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


def _healthy(reads: actor_cases._NativeHubReads, reading: HubQuoteStatistics24hRead) -> None:
    reads.statistics_source._validate_quote_statistics_24h_read(reading)
    reads.hub._validate_quote_statistics_24h_read(reading)


def test_actual_http_statistics_reach_same_hub_quote_without_financial_publication(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_statistics(initial_inputs, monkeypatch) as (original, reads):
            case, key = original.active.case, original.intent.instrument_key
            before = await physical_census(case)
            reading = reads.statistics[key]
            _healthy(reads, reading)
            statistics, observation = reading.observation.statistics, reading.observation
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
            assert quote.volume.as_of_utc_ns == statistics.close_ms * 1_000_000
            assert quote.last_price == statistics.last_price
            assert quote.last_price_as_of_utc_ns == statistics.close_ms * 1_000_000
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
            rig = make_hub()
            foreign = MarketHub(
                replace(rig.parts, stats=reads.statistics_source._risk_client), rig.config
            )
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
    observation, statistics = reading.observation, reading.observation.statistics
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
    monitor, code = sys.monitoring, function.__code__
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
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
            case, key = original.active.case, original.intent.instrument_key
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


def test_old_seven_read_hub_without_optional_statistics_stays_explicitly_unavailable() -> None:
    rig = make_hub()
    assert not hasattr(rig.rest, "fetch_usdm_quote_statistics_24h_observed")
    assert rig.parts.stats is None

    async def scenario() -> None:
        with pytest.raises(MarketRestError) as caught:
            await rig.hub.quote_statistics_24h_snapshot("BTCUSDT")
        assert caught.value.fault is MarketRestFault.UNREADABLE
        assert rig.rest.calls == []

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
