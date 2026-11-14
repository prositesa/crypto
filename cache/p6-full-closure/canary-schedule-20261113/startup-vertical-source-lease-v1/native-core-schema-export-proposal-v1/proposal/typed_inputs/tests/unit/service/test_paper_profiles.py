"""Original Core/profile DATA before Risk; no funding or fresh GR1 permission.

The public market fixture uses its genuine parsed native source and ManualClock
for binding DATA only. The pre-Risk Runtime join uses a real SystemClock and
original physical Store. Neither case qualifies production latency or startup.
"""

import asyncio
import copy
import dis
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from importlib import import_module
from inspect import unwrap
from pathlib import Path
from types import CodeType, FunctionType
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import response
from tests.unit.config.support import row
from tests.unit.ctl.market_source_support import USD, NativeWorld, native_world
from tests.unit.ctl.test_risk_instrument_source import _body, _read, _serve
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_runtime import (
    _existing_financial_store,
    _functional_native_configuration_settings,
    _started,
)
from tests.unit.store.runtime_support import Background, HeldWriter, queued_jobs, wait_until
from tests.unit.store.test_native_configuration import _seed_data
from trader.adapters.paper.settings import PaperCapital
from trader.admin.ctl import virtual_account as virtual_module
from trader.config.keys import EXEC_REPORT_WAIT_MS, PAPER_FEE_MAKER_RATE, default_registry
from trader.config.rows import ConfigRow
from trader.config.settings import Settings, build_settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service import paper_financial_source as financial_module
from trader.sys.service import paper_profiles as profile_module
from trader.sys.service.paper_configuration import (
    _SETTINGS_VALUE_IDENTITY,
    NativePaperConfiguration,
)
from trader.sys.service.paper_profiles import (
    NativePaperProfileInputs,
    load_native_paper_profile_inputs,
    native_usdm_paper_profile,
)
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain import venues
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, Clock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.market_ports import MarketRestError
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_records import plain
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import OrderRequest, RespType, StpMode
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs


_KEY = InstrumentKey(USD, "BTCUSDT")
_FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def _deadline(clock: Clock) -> int:
    return clock.monotonic_ns() + _FUNCTIONAL_NS


@contextmanager
def _core(
    directory: Path, clock: Clock, rows: tuple[ConfigRow, ...] = ()
) -> Iterator[tuple[Settings, ExecutionStoreRuntime]]:
    base = settings_at(directory)
    settings = build_settings(base.bootstrap, rows)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(Path(settings.bootstrap.paths.data_dir)),
            wait_for_dead_holder=True,
        )
        if rows:

            def seed(_owner: WriterThread, writer: WriterConnection) -> None:
                for document in rows:
                    _seed_data(writer, document, clock)

            store.startup_call(seed)
        yield settings, store
    finally:
        store.close()


def _public_market(world: NativeWorld) -> None:
    _serve(world)
    _read(world)
    run_async(world.bundle.metered_rest.fetch_server_time())


def test_actual_mixed_core_configuration_uses_original_value_codecs_without_float_hashing(
    tmp_path: Path,
) -> None:
    world = native_world()
    configured = row(PAPER_FEE_MAKER_RATE, '"0.0003"')
    with _core(tmp_path, world.clock, (configured,)) as (settings, store):
        assert {bool, int, float, str, Decimal}.issubset(
            {type(value) for value in settings.values.values()}
        )
        assert any(type(value) is float and value == 0.5 for value in settings.values.values())
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        loan.check_current(deadline_ns=_deadline(world.clock))
        encoded = _SETTINGS_VALUE_IDENTITY(settings)
        envelope = loads_strict(encoded)
        assert isinstance(envelope, dict)
        assert set(envelope) == set(settings.values)
        registry = default_registry()
        for name, record in envelope.items():
            assert isinstance(name, str)
            assert isinstance(record, list)
            assert len(record) == 2
            key = registry.resolve(name)
            assert record[0] == key.type_name
            text = record[1]
            assert isinstance(text, str)
            restored = registry.parse_value(key, text)
            assert type(restored) is type(settings.values[name])
            assert restored == settings.values[name]
        assert envelope[PAPER_FEE_MAKER_RATE.name][1] == '"0.0003"'
        assert encoded == _SETTINGS_VALUE_IDENTITY(settings)
        assert (
            loan.fee_selection(deadline_ns=_deadline(world.clock)).maker_origin.source
            == "CONFIG_ROW"
        )
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()
    with pytest.raises(TypeError, match="float"):
        plain(0.5)
    with pytest.raises(CanonicalJsonError, match="float"):
        canonical_bytes(0.5)


def test_original_core_load_selects_owned_profile_for_original_venue_core(tmp_path: Path) -> None:
    world = native_world()
    _public_market(world)
    configured = row(PAPER_FEE_MAKER_RATE, '"0.0003"')
    with _core(tmp_path, world.clock, (configured,)) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        seed = loan.seed_config(deadline_ns=_deadline(world.clock))
        assert seed.book is RiskBook.PAPER
        assert seed.starting_equity_usd == Decimal(10000)
        assert seed.origin.source == "REGISTRY_DEFAULT"
        assert (
            loan.fee_selection(deadline_ns=_deadline(world.clock)).maker_origin.source
            == "CONFIG_ROW"
        )
        assert loan.risk_selection(deadline_ns=_deadline(world.clock)).book is RiskBook.PAPER
        actual = world.source.reader.capture_risk_listing(USD)
        assert actual is not None
        spec = actual.listing.spec(_KEY.symbol)
        assert spec is not None
        profile = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=NS_PER_S, deadline_ns=_deadline(world.clock)
        )
        assert profile.maker_fee == Decimal("0.0003")
        assert profile.quantity_step == spec.step
        assert profile.maximum_quantity == spec.max_qty
        assert profile.market_quantity_step == spec.market_step
        assert profile.market_minimum_quantity == spec.market_min_qty
        assert profile.market_maximum_quantity == spec.market_max_qty
        assert profile.percent_price_down == spec.percent_price_down
        assert profile.liquidation_fee == spec.liquidation_fee
        assert profile.capabilities.scope.book is RiskBook.PAPER
        assert not profile.capabilities.dead_man
        assert not profile.capabilities.attached_stop
        assert profile.brackets.source.value == "SYNTHETIC_PAPER"
        assert profile.latency_ns == 1_000_000  # Scripted actual public read takes 0.5ms each way.
        # Declared test capital, not a new production allocation/default.
        capital = PaperCapital(
            key=_KEY,
            wallet=seed.starting_equity_usd,
            isolated_collateral=Decimal(1000),
            leverage=1,
        )
        core = VenueCore(
            profile,
            world.clock,
            wallet=capital.wallet,
            isolated_collateral=capital.isolated_collateral,
            leverage=capital.leverage,
        )
        assert core.quantity == 0
        assert core.wallet == Decimal(10000)
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()
        assert world.source.reader.capture_risk_listing(USD) == actual


@pytest.mark.parametrize("boundary", ["changed", "closed", "expired", "writer_busy"])
def test_loan_refuses_real_changed_or_unavailable_core(tmp_path: Path, boundary: str) -> None:
    clock = SystemClock()
    with _core(tmp_path, clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        if boundary == "changed":
            document = row(PAPER_FEE_MAKER_RATE, '"0.0003"')
            store.startup_call(lambda _owner, writer: _seed_data(writer, document, clock))
        elif boundary == "closed":
            loan.close()
        elif boundary == "expired":
            with pytest.raises(PaperConfigurationUnavailable, match="GENERATION_UNAVAILABLE"):
                loan.check_current(deadline_ns=clock.monotonic_ns())
            return
        else:
            owner = store.core_writer
            with (
                HeldWriter(owner),
                pytest.raises(PaperConfigurationUnavailable, match="GENERATION_UNAVAILABLE"),
            ):
                loan.check_current(deadline_ns=_deadline(clock))
            loan.check_current(deadline_ns=_deadline(clock))
            return
        expected = "LOAD_LIFETIME_CHANGED" if boundary == "closed" else "GENERATION_UNAVAILABLE"
        with pytest.raises(PaperConfigurationUnavailable, match=expected):
            loan.check_current(deadline_ns=_deadline(clock))


def test_foreign_store_copied_shell_and_constructor_replay_never_make_owned_loan(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with _core(tmp_path / "first", clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        with pytest.raises(PaperConfigurationUnavailable, match="CORE_OWNER_MISMATCH"):
            load_native_paper_profile_inputs(
                settings_at(tmp_path / "foreign"), store, deadline_ns=_deadline(clock)
            )
        for fake in (copy.copy(loan), object.__new__(NativePaperProfileInputs)):
            with pytest.raises(PaperConfigurationUnavailable, match="UNISSUED_SOURCE"):
                fake.check_current(deadline_ns=_deadline(clock))
        with pytest.raises(PaperConfigurationUnavailable, match="ORIGINAL_LOAD_REQUIRED"):
            NativePaperProfileInputs.__init__(
                loan, settings, store, deadline_ns=_deadline(clock), seal=object()
            )
        loan.check_current(deadline_ns=_deadline(clock))
    with pytest.raises(PaperConfigurationUnavailable, match="GENERATION_UNAVAILABLE"):
        loan.check_current(deadline_ns=_deadline(clock))


@pytest.mark.parametrize(
    "boundary", ["foreign_clock", "no_rtt", "stale_rtt", "unsupported", "closed_listing"]
)
def test_profiles_require_actual_bound_market_and_measured_latency(
    tmp_path: Path, boundary: str
) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    if boundary != "no_rtt":
        run_async(world.bundle.metered_rest.fetch_server_time())
    if boundary == "stale_rtt":
        world.clock.advance_ns(2 * NS_PER_S)
    if boundary == "closed_listing":
        historical = world.source.reader.capture_risk_listing(USD)
        world.http.on(
            "/fapi/v1/exchangeInfo", response({"code": -1000, "msg": "fixture"}, status=500)
        )
        with pytest.raises(MarketRestError):
            _read(world)
        assert world.source.reader.capture_risk_listing(USD) == historical
    with _core(tmp_path, world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        source = native_world().source if boundary == "foreign_clock" else world.source
        key = (
            InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
            if boundary == "unsupported"
            else _KEY
        )
        errors = {
            "foreign_clock": (PaperConfigurationUnavailable, "PAPER_PROFILE_FOREIGN_MARKET_OWNER"),
            "unsupported": (
                PaperConfigurationUnavailable,
                "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED",
            ),
            "closed_listing": (
                PaperConfigurationUnavailable,
                "PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE",
            ),
            "no_rtt": (ValueError, "measured REST RTT is missing or stale"),
            "stale_rtt": (ValueError, "measured REST RTT is missing or stale"),
        }
        error_type, message = errors[boundary]
        with pytest.raises(error_type, match=message):
            native_usdm_paper_profile(
                loan, source, key, rtt_max_age_ns=NS_PER_S, deadline_ns=_deadline(world.clock)
            )


def test_replaced_constructor_and_original_core_method_refuse_before_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = SystemClock()
    with _core(tmp_path, clock) as (settings, store):
        invoked: list[bool] = []

        def foreign(*_args: object, **_kwargs: object) -> None:
            invoked.append(True)
            raise AssertionError("foreign callback must never execute")

        with monkeypatch.context() as patch:
            patch.setattr(NativePaperProfileInputs, "__init__", foreign)
            with pytest.raises(PaperConfigurationUnavailable, match="CONSTRUCTOR_CHANGED"):
                load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        with monkeypatch.context() as patch:
            patch.setattr(store, "startup_call", foreign)
            with pytest.raises(PaperConfigurationUnavailable, match="ORIGINAL_CORE_CHANGED"):
                load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        assert invoked == []
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        loan.check_current(deadline_ns=_deadline(clock))


def test_foreign_controller_owner_metadata_cannot_replace_actual_bound_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, foreign = native_world(), native_world()
    _public_market(world)
    _public_market(foreign)
    with _core(tmp_path, world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        actual = world.source._controller
        other = foreign.source._controller
        assert actual is not other
        with monkeypatch.context() as patch:
            # Deliberately donate only matching metadata. The source/Hub Clock,
            # fixed functions and meter stay genuine; no new root was issued.
            patch.setattr(world.source, "_controller", other)
            patch.setattr(other, "_owner", world.source)
            with pytest.raises(PaperConfigurationUnavailable, match="FOREIGN_MARKET_OWNER"):
                native_usdm_paper_profile(
                    loan,
                    world.source,
                    _KEY,
                    rtt_max_age_ns=NS_PER_S,
                    deadline_ns=_deadline(world.clock),
                )
        assert world.source._controller is actual


def test_actual_zero_market_minimum_filter_is_explicitly_unsupported(tmp_path: Path) -> None:
    world = native_world()
    document = _body(USD)
    listing = next(row for row in document["symbols"] if row["symbol"] == _KEY.symbol)
    filters = next(row for row in listing["filters"] if row["filterType"] == "MARKET_LOT_SIZE")
    filters["minQty"] = "0"
    world.http.on("/fapi/v1/exchangeInfo", response(document))
    _read(world)
    run_async(world.bundle.metered_rest.fetch_server_time())
    with _core(tmp_path, world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        with pytest.raises(PaperConfigurationUnavailable, match="MARKET_FILTER_UNAVAILABLE"):
            native_usdm_paper_profile(
                loan,
                world.source,
                _KEY,
                rtt_max_age_ns=NS_PER_S,
                deadline_ns=_deadline(world.clock),
            )


def test_actual_profile_preserves_limit121_and_refuses_market121_before_new_order(
    tmp_path: Path,
) -> None:
    world = native_world()
    _public_market(world)
    with _core(tmp_path, world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        profile = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=NS_PER_S, deadline_ns=_deadline(world.clock)
        )
        assert profile.maximum_quantity == Decimal(1000)
        assert profile.market_maximum_quantity == Decimal(120)
        assert profile.latency_ns == 1_000_000
        quantity = Decimal(121)
        engine = VenueCore(
            profile,
            world.clock,
            wallet=Decimal(10000),
            isolated_collateral=Decimal(1000),
            leverage=1,
        )

        def request(serial: int, *, market: bool) -> OrderRequest:
            dispatch = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PRIMARY, 0, 0)
            return OrderRequest(
                scope=profile.capabilities.scope,
                key=_KEY,
                dispatch_key=dispatch,
                envelope=None,
                client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, _KEY.segment, 0),
                side=Side.BUY,
                stp=StpMode.NONE,
                resp_type=RespType.RESULT,
                order_type=OrderKind.MARKET if market else OrderKind.LIMIT,
                quantity=quantity,
                price=None if market else Decimal(100000),
                tif=None if market else TimeInForce.GTC,
                good_till_date_ms=None,
                reduce_only=False,
            )

        # With no market frame, this witnesses quantity admission only. It
        # neither claims a financial fill nor requires a fabricated book.
        limit = engine.accept(request(1, market=False))
        assert limit.request.quantity == quantity
        assert limit.status is OrderStatus.NEW
        assert limit.fills == ()
        before = engine.export_state()
        with pytest.raises(ValueError, match="quantity violates the explicit native filters"):
            engine.accept(request(2, market=True))
        assert engine.export_state() == before


def test_cancelled_observer_does_not_cancel_actual_read_or_create_financial_effects(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with _core(tmp_path, clock) as (settings, store):
        owner = store.core_writer
        physical: Background[NativePaperProfileInputs] | None = None
        with HeldWriter(owner) as held:
            physical = Background(
                lambda: load_native_paper_profile_inputs(
                    settings, store, deadline_ns=_deadline(clock)
                )
            )
            wait_until(lambda: queued_jobs(owner) == 2)
            waiter_started = threading.Event()

            def observe_result() -> NativePaperProfileInputs:
                assert physical is not None
                waiter_started.set()
                return physical.result()

            async def observer() -> None:
                assert physical is not None
                observed = asyncio.create_task(asyncio.to_thread(observe_result))
                try:
                    assert await asyncio.to_thread(
                        waiter_started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    observed.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observed
                    assert not physical.done.is_set()
                finally:
                    held.release.set()

            asyncio.run(observer())
        loan = physical.result()
        loan.check_current(deadline_ns=_deadline(clock))
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()
        assert store.startup_call(
            lambda _owner, writer: writer.query("SELECT COUNT(*) FROM config")
        ) == [(0,)]


@contextmanager
def _before_original_native_risk() -> Iterator[tuple[threading.Event, threading.Event]]:
    """Pause original code at entry; no method replacement or authority donation."""
    monitor = sys.monitoring
    original = PaperRepository.initialize_native_risk
    code = original.__code__
    untouched = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if untouched[index] is None)
    entered, release = threading.Event(), threading.Event()

    def at_entry(actual: CodeType, _offset: int) -> None:
        assert actual is code
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    monitor.use_tool_id(tool, "paper-profile-before-original-risk")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, at_entry) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield entered, release
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == untouched
        assert PaperRepository.initialize_native_risk is original


def test_real_runtime_original_configuration_matches_loan_before_risk_starts(
    tmp_path: Path,
) -> None:
    settings, rows = _functional_native_configuration_settings(tmp_path / "settings")
    rows = (*rows, row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)))
    settings = build_settings(settings.bootstrap, rows)
    with _existing_financial_store(settings, configuration_rows=rows) as (
        store,
        configured,
        policy,
        financial,
    ):
        assert type(configured.clock) is SystemClock
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(store.clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, configured, financial_policy=policy, financial_source=financial
            )
            with _before_original_native_risk() as (entered, release):
                task = asyncio.create_task(_started(runtime))
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    source = runtime._configuration_load
                    assert type(source) is NativePaperConfiguration
                    assert runtime._startup_result is None
                    with pytest.raises(RuntimeError, match="ORIGINAL_STARTUP_NOT_OBSERVED"):
                        runtime.require_started_repository()
                    await asyncio.to_thread(
                        loan.check_runtime_configuration, source, deadline_ns=_deadline(store.clock)
                    )
                    with pytest.raises(RuntimeError, match="ORIGINAL_STARTUP_NOT_OBSERVED"):
                        source.fee_selection()
                finally:
                    release.set()
                    try:
                        await task
                        source = runtime._configuration_load
                        assert type(source) is NativePaperConfiguration
                        source.close()
                        with pytest.raises(PaperConfigurationUnavailable, match="LIFETIME_CHANGED"):
                            await asyncio.to_thread(
                                loan.check_runtime_configuration,
                                source,
                                deadline_ns=_deadline(store.clock),
                            )
                    finally:
                        await runtime.close()

        asyncio.run(scenario())


_PREIMPORT_ORIGINAL_CONTROL = r"""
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
from trader_domain.venues import InstrumentKey

assert "trader.sys.service.paper_profiles" not in sys.modules
assert Path(configuration.__file__).resolve() == (
    root / "src/trader/sys/service/paper_configuration.py"
)
targets = {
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
try:
    profiles = import_consumer()
    assert calls == []
    assert getattr(profiles, alias) is original
finally:
    setattr(owner, name, original)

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
                    assert getattr(profiles, alias) is original
                finally:
                    setattr(owner, name, original)
                await asyncio.to_thread(
                    loan.check_runtime_configuration, source, deadline_ns=deadline(store.clock)
                )
            finally:
                setattr(owner, name, original)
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
        try:
            assert sys.modules["trader.sys.service.paper_profiles"] is profiles
            market_case = replacement in {"hub", "links", "risk_links", "instrument"}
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
                    "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case
                    else "PAPER_PROFILE_ORIGINAL_CORE_CHANGED"
                )
                assert str(refused) == expected
            else:
                raise AssertionError("a replaced original operation was authenticated")
            assert calls == []
            assert getattr(profiles, alias) is original
        finally:
            setattr(owner, name, original)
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
        store.close()

assert calls == []
print("PROFILE_PREIMPORT_ORIGINAL_AND_HEALTHY_OK")
"""


@pytest.mark.parametrize(
    "replacement",
    [
        "accessor",
        "startup",
        "generation",
        "observe",
        "compiler",
        "seed",
        "repository_init",
        "capture",
        "capture_rows",
        "hub",
        "links",
        "risk_links",
        "instrument",
    ],
)
def test_original_operations_reject_replacement_before_first_consumer_import(
    tmp_path: Path, replacement: str
) -> None:
    """A fresh real import and owner graph, never a reloaded/reset registry shell."""
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _PREIMPORT_ORIGINAL_CONTROL,
            str(root),
            str(tmp_path / "child"),
            replacement,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PROFILE_PREIMPORT_ORIGINAL_AND_HEALTHY_OK"]


def _segment_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("the segment code donor executed")


@pytest.mark.parametrize(
    "fault",
    [
        "getter_alias",
        "getter_code",
        "guard_alias",
        "guard_code",
        "helper_code",
        "helper_defaults",
        "checker_alias",
        "checker_code",
        "primitive_alias",
        "root_record_alias",
    ],
)
def test_owned_profile_loan_checks_new_supplier_before_any_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual owned Core loan; no Source, Writer or permission is donated."""
    world = native_world()
    _serve(world)
    _read(world)
    run_async(world.bundle.metered_rest.fetch_server_time())
    with _core(tmp_path / "core", world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        before = store.startup_call(lambda _owner, writer: store.configuration_generation(writer))
        hits: list[bool] = []

        def donated(*_args: object, **_kwargs: object) -> object:
            hits.append(True)
            raise AssertionError("the original profile supplier donor executed")

        owner = virtual_module if fault.startswith("checker") else venues
        name = (
            "_original_native_functions"
            if fault.startswith("checker")
            else "_native_segment_operations"
            if fault.startswith("getter")
            else "require_binance_segment"
        )
        original = (
            getattr(owner, name)
            if not fault.startswith("helper")
            else NativePaperProfileInputs.segment_operations
        )
        assert isinstance(original, FunctionType)
        with monkeypatch.context() as mutation:
            if fault == "primitive_alias":
                mutation.setattr(virtual_module, "any", donated, raising=False)
            elif fault == "root_record_alias":
                root = virtual_module._PAPER_SEGMENT_ROOT
                clone = (*root,)
                assert clone == root
                assert clone is not root
                mutation.setattr(virtual_module, "_PAPER_SEGMENT_ROOT", clone)
            elif fault.endswith("alias"):
                mutation.setattr(owner, name, donated)
            elif fault == "helper_defaults":
                mutation.setattr(original, "__defaults__", (None,))
            else:
                mutation.setattr(
                    original,
                    "__code__",
                    _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars),
                )
            with pytest.raises(
                PaperConfigurationUnavailable,
                match=r"^(VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED|PAPER_PROFILE_ORIGINAL_SOURCE_REQUIRED)$",
            ):
                native_usdm_paper_profile(
                    loan,
                    world.source,
                    _KEY,
                    rtt_max_age_ns=NS_PER_S,
                    deadline_ns=_deadline(world.clock),
                )
            assert hits == []
            assert (
                store.startup_call(lambda _owner, writer: store.configuration_generation(writer))
                == before
            )
        selected = native_usdm_paper_profile(
            loan,
            world.source,
            _KEY,
            rtt_max_age_ns=NS_PER_S,
            deadline_ns=_deadline(world.clock),
        )
        assert selected.maximum_quantity == 1000
        assert selected.market_maximum_quantity == 120
        assert (
            store.startup_call(lambda _owner, writer: store.configuration_generation(writer))
            == before
        )
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()


def test_original_financial_factory_fences_new_helper_before_argument_interpretation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Original factory custody negative only; invalid DATA never becomes a Source."""
    method = financial_module.NativePaperFinancialSource._segment_guard
    assert isinstance(method, FunctionType)
    original_code = method.__code__
    invalid: Any = None
    with monkeypatch.context() as mutation:
        mutation.setattr(
            method,
            "__code__",
            _segment_code_donor.__code__.replace(co_freevars=original_code.co_freevars),
        )
        with pytest.raises(
            financial_module.NativePaperFinancialUnavailableError,
            match=r"^PAPER_FINANCIAL_CONSTRUCTOR_CHANGED$",
        ):
            financial_module.load_native_flat_financial_source(
                invalid, invalid, invalid, (), deadline_ns=0
            )
    with pytest.raises(
        financial_module.NativePaperFinancialUnavailableError,
        match=r"^PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED$",
    ):
        financial_module.load_native_flat_financial_source(
            invalid, invalid, invalid, (), deadline_ns=0
        )
    assert method.__code__ is original_code


def _segment_preimport_program() -> str:
    """Same real original isolated driver; new hostile pair is never nominated."""
    program = _PREIMPORT_ORIGINAL_CONTROL
    edits = (
        (
            "from trader_domain.venues import InstrumentKey",
            (
                "from trader_domain import venues as venu"
                "es_module\nfrom trader_domain.venues impo"
                "rt InstrumentKey"
            ),
        ),
        (
            "targets = {",
            (
                'targets = {\n    "segment_guard": (venues'
                '_module, "require_binance_segment", "_na'
                'tive_segment_operations"),\n    "segment_'
                'pair": (venues_module, "_native_segment_'
                'operations", "_native_segment_operations'
                '"),'
            ),
        ),
        (
            "calls = []",
            (
                "calls = []\noriginal_segment_declaration "
                "= venues_module._NATIVE_SEGMENT_SUPPLIER"
                "\nearlier_segment_origin = virtual_module"
                "._PAPER_SEGMENT_EARLY\nassert earlier_seg"
                "ment_origin[0][0][0] is earlier_segment_"
                "origin[5][2]"
            ),
        ),
        (
            'replacement in {"hub", "links", "risk_links", "instrument"}',
            (
                'replacement in {"hub", "links", "risk_li'
                'nks", "instrument", "segment_guard", "se'
                'gment_pair"}'
            ),
        ),
        (
            '"PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case',
            (
                '"native configuration invocation changed'
                '" if replacement == "segment_pair" else '
                '"VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRE'
                'D" if replacement == "segment_guard" els'
                'e "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE'
                '_REQUIRED" if market_case'
            ),
        ),
    )
    for original, changed in edits:
        assert program.count(original) == 1
        program = program.replace(original, changed, 1)
    arm = "setattr(owner, name, donated)"
    assert program.count(arm) == 3
    lines = program.splitlines(keepends=True)
    armed = []
    for line in lines:
        armed.append(line)
        if line.strip() == arm:
            prefix = line[: len(line) - len(line.lstrip())]
            armed.extend(
                (
                    prefix + "if replacement == 'segment_pair':\n",
                    prefix + "    venues_module._NATIVE_SEGMENT_SUPPLIER = (\n",
                    prefix + "        donated, donated.__code__, donated.__globals__,\n",
                    prefix + "        donated.__closure__, tuple(cell.cell_contents for cell\n",
                    prefix + "        in donated.__closure__ or ()), donated.__defaults__,\n",
                    prefix + "        donated.__kwdefaults__)\n",
                )
            )
    program = "".join(armed)
    restore = "setattr(owner, name, original)"
    lines = program.splitlines(keepends=True)
    restored = []
    for line in lines:
        restored.append(line)
        if line.strip() == restore:
            prefix = line[: len(line) - len(line.lstrip())]
            restored.extend(
                (
                    prefix + "if replacement == 'segment_pair':\n",
                    prefix
                    + "    venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration\n",
                )
            )
    program = "".join(restored)
    alias_assertion = "assert getattr(profiles, alias) is original"
    assert program.count(alias_assertion) == 3
    return program.replace(
        alias_assertion,
        (
            "assert (profiles.NativePaperProfileInput"
            "s.__dict__['_segment_configuration'][0]["
            "0] is earlier_segment_origin if replacem"
            "ent.startswith('segment') else getattr(p"
            "rofiles, alias) is original)"
        ),
    )


@pytest.mark.parametrize("replacement", ["segment_guard", "segment_pair"])
def test_defining_segment_guard_donor_before_first_profile_import_never_runs(
    tmp_path: Path,
    replacement: str,
) -> None:
    """Real original Core/market driver; do not nominate a replacement as native authority."""
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _segment_preimport_program(),
            str(root),
            str(tmp_path / "child"),
            replacement,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PROFILE_PREIMPORT_ORIGINAL_AND_HEALTHY_OK"]


@contextmanager
def _actual_constructor_enum_truth_observer() -> Iterator[list[int]]:
    """Arm only after original guard returns; no Clock/Source/Writer is replaced."""
    constructor = financial_module.NativePaperFinancialSource.__init__
    guard = financial_module.NativePaperFinancialSource._segment_guard
    assert isinstance(constructor, FunctionType)
    assert isinstance(guard, FunctionType)
    tool = next(value for value in range(6) if sys.monitoring.get_tool(value) is None)
    sys.monitoring.use_tool_id(tool, "native-constructor-enum-truth")
    absent = object()
    original = vars(ContractVenue).get("__bool__", absent)
    counts = [0, 0, 0]

    def donated(_segment: object) -> bool:
        counts[0] += 1
        return True

    def restore() -> None:
        if original is absent:
            if "__bool__" in vars(ContractVenue):
                type.__delattr__(ContractVenue, "__bool__")
        else:
            type.__setattr__(ContractVenue, "__bool__", original)

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code is guard.__code__ and value is ContractVenue.USD_M:
            counts[1] += 1
            type.__setattr__(ContractVenue, "__bool__", donated)
        elif code is constructor.__code__:
            counts[2] += 1
            restore()

    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
    sys.monitoring.set_local_events(tool, guard.__code__, sys.monitoring.events.PY_RETURN)
    sys.monitoring.set_local_events(tool, constructor.__code__, sys.monitoring.events.PY_RETURN)
    try:
        yield counts
    finally:
        restore()
        sys.monitoring.set_local_events(tool, guard.__code__, 0)
        sys.monitoring.set_local_events(tool, constructor.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


@pytest.fixture
def initial_inputs(tmp_path: Path) -> Iterator["InitialInputs"]:
    """Reuse the exact original generator after this module's _core exists."""
    original_inputs = import_module(
        "tests.unit.service.test_native_paper_initial_state"
    ).initial_inputs

    yield from unwrap(original_inputs)(tmp_path)


def test_actual_original_financial_constructor_never_truth_tests_guard_enum(
    initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original complete producer graph; observer grants no native permission."""

    actual_initial_case = import_module(
        "tests.unit.service.test_native_paper_initial_state"
    ).actual_initial_case

    async def scenario() -> None:
        with _actual_constructor_enum_truth_observer() as counts:
            async with actual_initial_case(initial_inputs, monkeypatch) as case:
                assert type(case.financial) is financial_module.NativePaperFinancialSource
                assert counts[1] > 0
                assert counts[2] == 1
                assert counts[0] == 0
                assert case.financial.policy is not None
        assert counts[0] == 0

    asyncio.run(scenario())


def _assert_original_completion_functions(
    fresh: tuple[object, ...], retained: tuple[object, ...]
) -> None:
    assert len(fresh) == len(retained) == 2
    for actual, original in zip(fresh, retained, strict=True):
        assert type(actual) is FunctionType
        assert type(original) is FunctionType
        assert actual.__code__ is original.__code__
        assert actual.__globals__ is original.__globals__


@pytest.mark.parametrize("boundary", ["financial", "profile"])
def test_original_completion_rejects_malformed_helper_before_class_lookup(boundary: str) -> None:
    """Original metadata completion only; no Source/DB/Writer is issued or installed.

    The observer donates after the unchanged original prelude. In particular,
    PFS's earlier method-classification loop is outside this new-read control.
    """
    case: tuple[object, type[object], str, tuple[object, object], type[Exception]]
    if boundary == "financial":
        case = (
            financial_module._make_source_factory,
            financial_module.NativePaperFinancialSource,
            "_segment_guard",
            (financial_module.load_native_flat_financial_source, financial_module._CHECK_SOURCE),
            financial_module.NativePaperFinancialUnavailableError,
        )
    else:
        assert boundary == "profile"
        case = (
            profile_module._make_profile_loader,
            profile_module.NativePaperProfileInputs,
            "segment_operations",
            (profile_module.load_native_paper_profile_inputs, profile_module._CHECK),
            PaperConfigurationUnavailable,
        )
    factory, kind, helper_name, active, error = case
    assert type(factory) is FunctionType
    original = vars(kind)[helper_name]
    donor_calls: list[str] = []
    armed: list[bool] = []

    class Malformed:
        def __getattribute__(self, name: str) -> object:
            if name == "__class__":
                donor_calls.append(name)
                return FunctionType
            return object.__getattribute__(self, name)

    donated = Malformed()
    target_lines = tuple(
        instruction.positions.lineno
        for instruction in dis.get_instructions(factory)
        if instruction.opname == "LOAD_CONST"
        and instruction.argval == "_segment_helper_shape"
        and instruction.positions is not None
        and instruction.positions.lineno is not None
    )
    assert len(target_lines) == 1
    code = factory.__code__

    def line_seen(observed: CodeType, line: int) -> None:
        if observed is code and line == target_lines[0] and not armed:
            assert vars(kind)[helper_name] is original
            armed.append(True)
            type.__setattr__(kind, helper_name, donated)

    tool = next(value for value in range(6) if sys.monitoring.get_tool(value) is None)
    sys.monitoring.use_tool_id(tool, "original-completion-helper-kind")
    sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, line_seen)
    sys.monitoring.set_local_events(tool, code, sys.monitoring.events.LINE)
    try:
        with pytest.raises(error, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            factory()
    finally:
        type.__setattr__(kind, helper_name, original)
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
        sys.monitoring.free_tool_id(tool)
    assert armed == [True]
    assert donor_calls == []
    restored = factory()
    _assert_original_completion_functions(restored, active)
    assert vars(kind)[helper_name] is original
    if boundary == "financial":
        assert active == (
            financial_module.load_native_flat_financial_source,
            financial_module._CHECK_SOURCE,
        )
    else:
        assert active == (profile_module.load_native_paper_profile_inputs, profile_module._CHECK)


__all__ = ["initial_inputs"]
