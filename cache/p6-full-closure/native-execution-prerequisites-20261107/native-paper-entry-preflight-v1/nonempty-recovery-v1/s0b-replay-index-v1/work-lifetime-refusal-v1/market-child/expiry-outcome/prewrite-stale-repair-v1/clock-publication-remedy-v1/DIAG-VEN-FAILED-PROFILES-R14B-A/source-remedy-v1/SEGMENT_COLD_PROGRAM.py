
import asyncio
import importlib
import sys
from pathlib import Path

root, temporary, replacement = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path[:0] = [str(root / "src"), str(root)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.ctl.market_source_support import USD, native_world
from tests.unit.ctl.test_risk_instrument_source import _read, _serve
from tests.unit.marketdata.support import run_async
from trader.admin.ctl import market_source as market_module
from trader.admin.ctl import virtual_account as virtual_module
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.settings import build_settings
from trader.risk import inputs as instrument_module
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store import core_database_settings
from trader.store import runtime as store_module
from trader.store.repos import configuration as repository_module
from trader.sys.service import paper_configuration as configuration
from trader_domain.clock import NS_PER_S
from trader_domain import venues as venues_module
from trader_domain.venues import InstrumentKey

assert "trader.sys.service.paper_profiles" not in sys.modules
assert Path(configuration.__file__).resolve() == (
    root / "src/trader/sys/service/paper_configuration.py"
)
targets = {
    "segment_guard": (venues_module, "require_binance_segment", "_native_segment_operations"),
    "segment_pair": (venues_module, "_native_segment_operations", "_native_segment_operations"),
    "accessor": (configuration.NativePaperConfiguration, "bootstrap_profile_data", "_PROFILE_DATA"),
    "startup": (store_module.ExecutionStoreRuntime, "startup_call", "_STARTUP"),
    "generation": (store_module.ExecutionStoreRuntime, "configuration_generation", "_GENERATION"),
    "observe": (store_module.ExecutionStoreRuntime, "observe_configuration", "_OBSERVE"),
    "compiler": (virtual_module._NativePaperConfiguration, "__init__", "_COMPILER"),
    "seed": (virtual_module, "_seed_config", "_SEED"),
    "repository_init": (
        repository_module.NativeConfigurationRepository, "__init__", "_REPOSITORY_INIT"
    ),
    "capture": (repository_module.NativeConfigurationRepository, "capture", "_CAPTURE"),
    "capture_rows": (repository_module.NativeConfigurationRepository, "_capture", "_CAPTURE_ROWS"),
    "hub": (market_module.BinanceMarketSource, "_hub_required", "_HUB"),
    "links": (market_module.BinanceMarketSource, "_check_links", "_LINKS"),
    "risk_links": (market_module.BinanceMarketSource, "_check_risk_client", "_RISK_LINKS"),
    "instrument": (instrument_module.OwnedInstruments, "instrument", "_INSTRUMENT"),
}
owner, name, alias = targets[replacement]
original = getattr(owner, name)
calls = []
original_segment_declaration = venues_module._NATIVE_SEGMENT_SUPPLIER
earlier_segment_origin = virtual_module._PAPER_SEGMENT_EARLY
assert earlier_segment_origin[0][0][0] is earlier_segment_origin[5][2]

def donated(*args, **kwargs):
    calls.append(True)
    raise AssertionError("the pre-import replacement callback executed")

def deadline(clock):
    return clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

def import_consumer():
    assert "trader.sys.service.paper_profiles" not in sys.modules
    module = importlib.import_module("trader.sys.service.paper_profiles")
    assert Path(module.__file__).resolve() == root / "src/trader/sys/service/paper_profiles.py"
    return module

# Original producers are already defined; the consumer is genuinely absent.
setattr(owner, name, donated)
if replacement == 'segment_pair':
    venues_module._NATIVE_SEGMENT_SUPPLIER = (
        donated, donated.__code__, donated.__globals__,
        donated.__closure__, tuple(cell.cell_contents for cell
        in donated.__closure__ or ()), donated.__defaults__,
        donated.__kwdefaults__)
try:
    profiles = import_consumer()
    assert calls == []
    assert (profiles.NativePaperProfileInputs.__dict__['_segment_configuration'][0][0] is earlier_segment_origin if replacement.startswith('segment') else getattr(profiles, alias) is original)
finally:
    setattr(owner, name, original)
    if replacement == 'segment_pair':
        venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration

# These original fixture helpers import the real default service composition.
# Load them only after the one genuine cold import, with producers restored.
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_runtime import (
    _existing_financial_store,
    _functional_native_configuration_settings,
    _started,
)
from trader.sys.service.paper_runtime import NativePaperRuntime

if replacement == "accessor":
    settings, rows = _functional_native_configuration_settings(temporary / "settings")
    rows = (*rows, row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)))
    settings = build_settings(settings.bootstrap, rows)
    with _existing_financial_store(settings, configuration_rows=rows) as (
        store, configured, policy, financial
    ):
        async def scenario():
            runtime = NativePaperRuntime(
                settings, store, configured, financial_policy=policy, financial_source=financial
            )
            try:
                actual = await _started(runtime)
                assert runtime.require_started_repository() is actual
                source = runtime._configuration_load
                assert type(source) is configuration.NativePaperConfiguration
                setattr(owner, name, donated)
                if replacement == 'segment_pair':
                    venues_module._NATIVE_SEGMENT_SUPPLIER = (
                        donated, donated.__code__, donated.__globals__,
                        donated.__closure__, tuple(cell.cell_contents for cell
                        in donated.__closure__ or ()), donated.__defaults__,
                        donated.__kwdefaults__)
                try:
                    assert sys.modules["trader.sys.service.paper_profiles"] is profiles
                    loan = await asyncio.to_thread(
                        profiles.load_native_paper_profile_inputs,
                        settings, store, deadline_ns=deadline(store.clock)
                    )
                    try:
                        await asyncio.to_thread(
                            loan.check_runtime_configuration, source,
                            deadline_ns=deadline(store.clock)
                        )
                    except PaperConfigurationUnavailable as refused:
                        assert str(refused) == "PAPER_PROFILE_ORIGINAL_RUNTIME_LOAD_REQUIRED"
                    else:
                        raise AssertionError("a replaced accessor was authenticated")
                    assert calls == []
                    assert (profiles.NativePaperProfileInputs.__dict__['_segment_configuration'][0][0] is earlier_segment_origin if replacement.startswith('segment') else getattr(profiles, alias) is original)
                finally:
                    setattr(owner, name, original)
                    if replacement == 'segment_pair':
                        venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration
                await asyncio.to_thread(
                    loan.check_runtime_configuration, source, deadline_ns=deadline(store.clock)
                )
            finally:
                setattr(owner, name, original)
                if replacement == 'segment_pair':
                    venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration
                await runtime.close()
        asyncio.run(scenario())
else:
    # Genuine original public producer graph and physical Core already exist
    # before mutation. They are DATA, not a donated native financial authority.
    world = native_world()
    _serve(world)
    _read(world)
    run_async(world.bundle.metered_rest.fetch_server_time())
    settings = settings_at(temporary / "settings")
    store = store_module.ExecutionStoreRuntime(
        world.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    key = InstrumentKey(USD, "BTCUSDT")
    try:
        store.open_writer(
            core_database_settings(Path(settings.bootstrap.paths.data_dir)),
            wait_for_dead_holder=True,
        )
        setattr(owner, name, donated)
        if replacement == 'segment_pair':
            venues_module._NATIVE_SEGMENT_SUPPLIER = (
                donated, donated.__code__, donated.__globals__,
                donated.__closure__, tuple(cell.cell_contents for cell
                in donated.__closure__ or ()), donated.__defaults__,
                donated.__kwdefaults__)
        try:
            assert sys.modules["trader.sys.service.paper_profiles"] is profiles
            market_case = replacement in {"hub", "links", "risk_links", "instrument", "segment_guard", "segment_pair"}
            try:
                loan = profiles.load_native_paper_profile_inputs(
                    settings, store, deadline_ns=deadline(world.clock)
                )
                loan.check_current(deadline_ns=deadline(world.clock))
                if market_case:
                    profiles.native_usdm_paper_profile(
                        loan, world.source, key,
                        rtt_max_age_ns=NS_PER_S, deadline_ns=deadline(world.clock)
                    )
            except PaperConfigurationUnavailable as refused:
                expected = (
                    "native configuration invocation changed" if replacement == "segment_pair" else "VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED" if replacement == "segment_guard" else "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case
                    else "PAPER_PROFILE_ORIGINAL_CORE_CHANGED"
                )
                assert str(refused) == expected
            else:
                raise AssertionError("a replaced original operation was authenticated")
            assert calls == []
            assert (profiles.NativePaperProfileInputs.__dict__['_segment_configuration'][0][0] is earlier_segment_origin if replacement.startswith('segment') else getattr(profiles, alias) is original)
        finally:
            setattr(owner, name, original)
            if replacement == 'segment_pair':
                venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration
        healthy = profiles.load_native_paper_profile_inputs(
            settings, store, deadline_ns=deadline(world.clock)
        )
        selected = profiles.native_usdm_paper_profile(
            healthy, world.source, key,
            rtt_max_age_ns=NS_PER_S, deadline_ns=deadline(world.clock)
        )
        assert selected.maximum_quantity == 1000
        assert selected.market_maximum_quantity == 120
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()
    finally:
        setattr(owner, name, original)
        if replacement == 'segment_pair':
            venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration
        store.close()

assert calls == []
print("PROFILE_PREIMPORT_ORIGINAL_AND_HEALTHY_OK")
