"""Real restored Store/Hub/Clock consumers; no operating-health or ENTRY grant."""

import asyncio
import importlib.util
import sys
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
from trader.risk import inputs as risk_input_module
from trader.risk.inputs import OperatingReader, RepositoryClock, RiskCollector
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import operating_reader as operating_module
from trader.sys.service import runtime_inputs as runtime_input_module
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    restore_durable_binance_clock_bundle,
)
from trader.sys.service.operating_reader import NativeOperatingReader
from trader.sys.service.runtime_inputs import RuntimeInputs
from trader_domain.clock import ManualClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.market_quality import GlobalState
from trader_domain.risk_inputs import GlobalQuality, OperatingFacts
from trader_domain.risk_intent import RiskBook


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
            assert reader.operating() == OperatingFacts(
                as_of_utc_ns=corrected,
                ai_available=None,
                db_ok=True,
                audit_ok=True,
                malformed_ai_response=None,
            )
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


def _forbidden_code(self: object) -> None:
    del self
    raise AssertionError("donated code must never execute")


@pytest.mark.parametrize(
    "part",
    [
        "instance_operating",
        "instance_quality",
        "instance_clock",
        "class_operating",
        "class_quality",
        "class_hub_property",
        "class_owned_property",
        "class_clock",
        "reader_code",
        "clock_code",
    ],
)
def test_native_reader_rejects_donated_methods_before_getters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    called: list[str] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        called.append(part)
        pytest.fail("donated reader/clock/property must never execute")

    with _actual_case(tmp_path) as case:
        reader = NativeOperatingReader(case.hub, case.clock, case.bundle.repository)
        targets = {
            "instance_operating": (reader, "operating", donor),
            "instance_quality": (reader, "global_quality", donor),
            "instance_clock": (reader._owned, "now_utc_ns", donor),
            "class_operating": (NativeOperatingReader, "operating", donor),
            "class_quality": (NativeOperatingReader, "global_quality", donor),
            "class_hub_property": (NativeOperatingReader, "hub", property(donor)),
            "class_owned_property": (NativeOperatingReader, "_owned", property(donor)),
            "class_clock": (RepositoryClock, "now_utc_ns", donor),
            "reader_code": (NativeOperatingReader.operating, "__code__", _forbidden_code.__code__),
            "clock_code": (RepositoryClock.now_utc_ns, "__code__", _forbidden_code.__code__),
        }
        before = case.bundle.repository.financial_snapshot()
        with monkeypatch.context() as patch:
            target, name, value = targets[part]
            patch.setattr(target, name, value, raising=False)
            with pytest.raises(ValueError, match="NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED"):
                RuntimeInputs(
                    case.settings,
                    case.store,
                    case.bundle,
                    case.source,
                    case.hub,
                    operating=reader,
                )
            assert called == []
        assert case.bundle.repository.financial_snapshot() == before


@pytest.mark.parametrize("part", ["reader", "clock"])
def test_original_definition_is_checked_even_before_first_consumer_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    called: list[str] = []

    class Donated:
        @property
        def hub(self) -> object:
            called.append(part)
            pytest.fail("a replacement class is not a defining original")

    with _actual_case(tmp_path) as case:
        reader = NativeOperatingReader(case.hub, case.clock, case.bundle.repository)
        target, name = (
            (operating_module, "NativeOperatingReader")
            if part == "reader"
            else (risk_input_module, "RepositoryClock")
        )
        alias = "_native_operating_consumer_probe"
        assert alias not in sys.modules
        with monkeypatch.context() as patch:
            patch.setattr(target, name, Donated)
            spec = importlib.util.spec_from_file_location(alias, runtime_input_module.__file__)
            assert spec is not None
            assert spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            sys.modules[alias] = module
            try:
                spec.loader.exec_module(module)
                with pytest.raises(
                    ValueError, match="NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED"
                ):
                    module.RuntimeInputs(
                        case.settings,
                        case.store,
                        case.bundle,
                        case.source,
                        case.hub,
                        operating=reader,
                    )
                assert called == []
            finally:
                del sys.modules[alias]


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


@pytest.mark.parametrize(
    "part",
    [
        "instance_operating",
        "instance_quality",
        "class_operating",
        "class_quality",
        "clock_instance",
        "clock_class",
        "class_hub_property",
        "reader_replaced",
        "owner_changed",
    ],
)
def test_actual_collector_rechecks_reader_before_each_later_consumption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    called: list[str] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        called.append(part)
        pytest.fail("a later donated source must not be consumed")

    with _actual_case(tmp_path) as case:
        reader = NativeOperatingReader(case.hub, case.clock, case.bundle.repository)
        inputs = RuntimeInputs(
            case.settings, case.store, case.bundle, case.source, case.hub, operating=reader
        )
        collector = inputs.risk._source
        assert type(collector) is RiskCollector
        # This is the actual global-fact consumption node, not an account census or admission.
        first = asyncio.run(collector._read(RiskBook.LIVE, (), ()))
        assert first.operating is None
        before = case.bundle.repository.financial_snapshot()
        targets = {
            "instance_operating": (reader, "operating", donor),
            "instance_quality": (reader, "global_quality", donor),
            "class_operating": (NativeOperatingReader, "operating", donor),
            "class_quality": (NativeOperatingReader, "global_quality", donor),
            "clock_instance": (reader._owned, "now_utc_ns", donor),
            "clock_class": (RepositoryClock, "now_utc_ns", donor),
            "class_hub_property": (NativeOperatingReader, "hub", property(donor)),
            "reader_replaced": (
                collector,
                "_operating",
                NativeOperatingReader(case.hub, case.clock, case.bundle.repository),
            ),
            "owner_changed": (reader, "repository", native_world().bundle.repository),
        }
        try:
            with monkeypatch.context() as patch:
                target, name, value = targets[part]
                original_namespace = None if isinstance(target, type) else vars(target).copy()
                if original_namespace is None:
                    patch.setattr(target, name, value, raising=False)
                else:
                    patch.setitem(vars(target), name, value)
                with pytest.raises(ValueError, match="NATIVE_OPERATING_"):
                    asyncio.run(collector._read(RiskBook.LIVE, (), ()))
                assert called == []
            if original_namespace is not None:
                assert vars(target).keys() == original_namespace.keys()
                assert all(vars(target)[key] is value for key, value in original_namespace.items())
            restored = asyncio.run(collector._read(RiskBook.LIVE, (), ()))
            assert restored.operating is None
            assert case.bundle.repository.financial_snapshot() == before
        finally:
            asyncio.run(inputs.quiesce())


@pytest.mark.parametrize("operation", ["operating", "global_quality"])
def test_actual_absent_source_stays_unknown_after_a_later_shadow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    called: list[str] = []

    def donor() -> None:
        called.append(operation)
        pytest.fail("the absent producer cannot acquire a favourable implementation")

    with _actual_case(tmp_path) as case:
        inputs = RuntimeInputs(case.settings, case.store, case.bundle, case.source, case.hub)
        collector = inputs.risk._source
        assert type(collector) is RiskCollector
        assert asyncio.run(collector._read(RiskBook.LIVE, (), ())).operating is None
        try:
            with monkeypatch.context() as patch:
                original_namespace = vars(collector._operating).copy()
                patch.setitem(vars(collector._operating), operation, donor)
                with pytest.raises(
                    ValueError, match="NATIVE_OPERATING_ORIGINAL_DEFINITION_REQUIRED"
                ):
                    asyncio.run(collector._read(RiskBook.LIVE, (), ()))
                assert called == []
            assert vars(collector._operating).keys() == original_namespace.keys()
            assert all(
                vars(collector._operating)[key] is value
                for key, value in original_namespace.items()
            )
            assert asyncio.run(collector._read(RiskBook.LIVE, (), ())).operating is None
        finally:
            asyncio.run(inputs.quiesce())
