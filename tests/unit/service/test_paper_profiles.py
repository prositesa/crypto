"""Original Core/profile DATA before Risk; no funding or fresh GR1 permission.

The public market fixture uses its genuine parsed native source and ManualClock
for binding DATA only. The pre-Risk Runtime join uses a real SystemClock and
original physical Store. Neither case qualifies production latency or startup.
"""

import asyncio
import copy
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from types import CodeType, FunctionType, MappingProxyType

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


@contextmanager
def _count_identity_codec_runs() -> Iterator[list[int]]:
    """Fixed-code counts: full codec passes (registry lookups) inside the identity function."""
    monitor = sys.monitoring
    identity = _SETTINGS_VALUE_IDENTITY.__code__
    lookup = default_registry.__code__
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    depth, runs = [0], [0]

    def started(code: CodeType, _offset: int) -> None:
        if code is identity:
            depth[0] += 1
        elif code is lookup and depth[0]:
            runs[0] += 1

    def ended(code: CodeType, _offset: int, _value: object) -> None:
        if code is identity:
            depth[0] -= 1

    monitor.use_tool_id(tool, "paper-settings-identity-count")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.register_callback(tool, monitor.events.PY_RETURN, ended)
        monitor.register_callback(tool, monitor.events.PY_UNWIND, ended)
        monitor.set_events(tool, monitor.events.PY_UNWIND)
        monitor.set_local_events(tool, identity, monitor.events.PY_START | monitor.events.PY_RETURN)
        monitor.set_local_events(tool, lookup, monitor.events.PY_START)
        yield runs
    finally:
        monitor.set_events(tool, 0)
        monitor.set_local_events(tool, identity, 0)
        monitor.set_local_events(tool, lookup, 0)
        for event in (monitor.events.PY_START, monitor.events.PY_RETURN, monitor.events.PY_UNWIND):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_settings_identity_runs_once_per_immutable_snapshot(tmp_path: Path) -> None:
    """SETTINGS-IDENTITY-ONCE-20261122 causal control.

    Measured on the default-service reopen (DIAG-SERVICE4-6843ce8f-B, trader-test): 10 identity
    computations, 5011 ms of the 30000 ms start bound, 7 inside repeated profile-loan checks of
    the same loaded Settings. The loan now reuses the identity it computed at load; a bare
    identity call keeps no process-global cache (review 2026-11-22) and computes each time, and a
    distinct snapshot with the same values computes its own identity, equal bytes.
    """
    world = native_world()
    configured = row(PAPER_FEE_MAKER_RATE, '"0.0003"')
    with _core(tmp_path, world.clock, (configured,)) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        with _count_identity_codec_runs() as runs:
            for _ in range(3):
                loan.check_current(deadline_ns=_deadline(world.clock))
            checks = runs[0]
            first = _SETTINGS_VALUE_IDENTITY(settings)
            second = _SETTINGS_VALUE_IDENTITY(settings)
            own = runs[0] - checks
            copied = Settings(
                settings.bootstrap,
                MappingProxyType(dict(settings.values)),
                MappingProxyType(dict(settings.versions)),
            )
            fresh = _SETTINGS_VALUE_IDENTITY(copied)
        assert checks == 0  # The loan's load already encoded its own Settings snapshot.
        assert own == 2  # No process-global memo: each bare call encodes its Settings.
        assert runs[0] - checks - own == 1
        assert first == second == fresh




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


def test_profile_load_refuses_foreign_store_and_closed_owner(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with _core(tmp_path / "first", clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(clock))
        with pytest.raises(PaperConfigurationUnavailable, match="CORE_OWNER_MISMATCH"):
            load_native_paper_profile_inputs(
                settings_at(tmp_path / "foreign"), store, deadline_ns=_deadline(clock)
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


