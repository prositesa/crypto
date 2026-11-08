"""Real restored Store/Hub/Clock consumers; no operating-health or ENTRY grant."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.domain.quality_support import make_global
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.service.test_app import settings_at
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.config.settings import Settings
from trader.marketdata.session import MarketHub
from trader.risk.inputs import OperatingReader, RepositoryClock, RiskCollector
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    restore_durable_binance_clock_bundle,
)
from trader.sys.service.operating_reader import NativeOperatingReader
from trader.sys.service.runtime_inputs import RuntimeInputs
from trader_domain.clock import ManualClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.market_quality import GlobalState
from trader_domain.risk_inputs import GlobalQuality


@dataclass(frozen=True)
class _ActualCase:
    settings: Settings
    store: ExecutionStoreRuntime
    bundle: DurableBinanceClockBundle
    source: BinanceMarketSource
    hub: MarketHub
    clock: ManualClock


@contextmanager
def _actual_case(path: Path) -> Iterator[_ActualCase]:
    native_path = path / "native"
    native_path.mkdir(mode=0o700)
    with handoff_rig(native_path) as current:
        model = native_world(bind=False)
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock)
        transport.respond_time()
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        source = build_binance_market_source(bundle)
        parts = replace(
            model.parts,
            clock=clock,
            transport=LoggingTransport(clock, []),
            rest=bundle.metered_rest,
            clock_service=bundle.service,
            source_writer=source.writer,
            waiter=VirtualWaiter(clock),
        )
        hub = MarketHub(parts, model.config)
        source.bind(hub)
        yield _ActualCase(
            settings_at(path / "configuration"), current.runtime, bundle, source, hub, clock
        )


def test_actual_bootstrap_composes_same_native_reader_and_observed_quality(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        owner = ProductionExecutionBootstrap(case.settings, case.store)
        inputs = None
        try:
            inputs = owner._restore_inputs(case.bundle, case.source, case.hub)
            collector = inputs.risk._source
            assert type(collector) is RiskCollector
            reader = collector._operating
            assert type(reader) is NativeOperatingReader
            assert reader.hub is case.hub
            assert reader.clock is case.clock
            assert reader.repository is case.bundle.repository
            assert reader.operating() is None
            # The actual repository starts with unknown exchange-corrected time.
            assert reader.global_quality() is None
            assert asyncio.run(case.bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
            verdict = make_global(now=case.clock.monotonic_ns())
            case.hub._store.publish_verdicts({}, verdict)
            case.clock.advance_ns(250_000_000)
            quality = reader.global_quality()
            corrected = RepositoryClock(case.bundle.repository).now_utc_ns()
            assert corrected is not None
            assert type(quality) is GlobalQuality
            assert quality == GlobalQuality.of(verdict, as_of_utc_ns=corrected - 250_000_000)
            assert quality.state is GlobalState.OK
            assert reader.operating() is None
        finally:
            if inputs is not None:
                asyncio.run(inputs.quiesce())
            asyncio.run(owner.reap())


def test_runtime_refuses_a_donated_reader_before_its_fact_getters(tmp_path: Path) -> None:
    called: list[str] = []

    class Donated:
        @property
        def hub(self) -> object:
            called.append("hub")
            pytest.fail("a foreign reader must not be inspected or called")

    with _actual_case(tmp_path) as case:
        before = case.bundle.repository.financial_snapshot()
        with pytest.raises(TypeError, match="NATIVE_OPERATING_READER_REQUIRED"):
            RuntimeInputs(
                case.settings,
                case.store,
                case.bundle,
                case.source,
                case.hub,
                operating=cast("OperatingReader", Donated()),
            )
        assert called == []
        assert case.bundle.repository.financial_snapshot() == before


@pytest.mark.parametrize("part", ["hub", "clock", "repository", "owned_repository", "owned_clock"])
def test_runtime_refuses_a_native_reader_from_changed_owners(tmp_path: Path, part: str) -> None:
    with _actual_case(tmp_path) as case:
        reader = NativeOperatingReader(case.hub, case.clock, case.bundle.repository)
        foreign = native_world()
        if part == "hub":
            reader.hub = foreign.hub
        elif part == "clock":
            reader.clock = foreign.clock
        elif part == "repository":
            reader.repository = foreign.bundle.repository
        elif part == "owned_repository":
            reader._owned._repository = foreign.bundle.repository
        else:
            reader._owned._clock = foreign.clock
        before = case.bundle.repository.financial_snapshot()
        with pytest.raises(ValueError, match="NATIVE_OPERATING_READER_OWNER_CHANGED"):
            RuntimeInputs(
                case.settings,
                case.store,
                case.bundle,
                case.source,
                case.hub,
                operating=reader,
            )
        assert case.bundle.repository.financial_snapshot() == before
