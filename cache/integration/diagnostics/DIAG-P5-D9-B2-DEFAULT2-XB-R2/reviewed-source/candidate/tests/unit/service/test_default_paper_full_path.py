"""Actual default PAPER caller and its original durable/restart boundaries."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.p5_b2_default_lifetimes_diag import capture as _capture_lifetime
from tests.support.paper_brain_policy import healthy_external_brain
from tests.unit.binance_read.fake_exchange import Recorded, Reply, json_reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_financial_source import actual_unstarted_public_source
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import DEFAULT_VERSION
from trader.execution.settings_writes import SettingsVerdict
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
)
from trader.sys.service.paper_service import NativePaperService
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_state import StateStatus
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from contextlib import AbstractContextManager
    from pathlib import Path

    from tests.unit.binance_read.rig import LoopbackRig
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.execution.engine import ExecutionReport
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.repos.paper import _NativeFlatHistory
    from trader_domain.exec_machine import OrderRecord


@contextmanager
def _one_listed_contract(rig: LoopbackRig) -> Iterator[None]:
    path = "/fapi/v1/exchangeInfo"
    original = rig.futures.routes[path]
    funding_path = "/fapi/v1/fundingRate"
    previous_funding = rig.futures.routes.get(funding_path)
    original_frame = peer.synthetic_frame
    anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60_000

    def frame(name: str, now_ms: int, counter: int) -> str | None:
        raw = original_frame(name, now_ms, counter)
        if raw is None or name != "!markPrice@arr@1s":
            return raw
        body = json.loads(raw)
        for mark in body["data"]:
            mark["T"], mark["r"] = anchor + peer.HOUR_MS, "0.0001"
        return json.dumps(body)

    def listing(message: Recorded) -> Reply:
        response = original(message)
        body = json.loads(response.body)
        body["symbols"] = [row for row in body["symbols"] if row["symbol"] == "BTCUSDT"]
        assert len(body["symbols"]) == 1
        return json_reply(body)

    rig.futures.route(path, listing)
    rig.futures.respond(
        funding_path,
        [
            {
                "symbol": "BTCUSDT",
                "fundingTime": anchor - peer.HOUR_MS,
                "fundingRate": "0.0001",
                "rateType": "Regular",
            },
            {
                "symbol": "BTCUSDT",
                "fundingTime": anchor,
                "fundingRate": "0.0001",
                "rateType": "Regular",
            },
        ],
    )
    peer.synthetic_frame = frame
    try:
        yield
    finally:
        peer.synthetic_frame = original_frame
        rig.futures.route(path, original)
        if previous_funding is None:
            rig.futures.routes.pop(funding_path)
        else:
            rig.futures.route(funding_path, previous_funding)


@contextmanager
def _actual_primary_peer(
    initial: initial_cases.InitialInputs,
    service: NativePaperService,
    *,
    exchange: actor_cases._DeclaredNativeExchange | None = None,
) -> Iterator[None]:
    runtime = service.runtime
    bundle = service.clock_bundle
    assert runtime is not None
    assert bundle is not None
    financial = service._financial
    assert type(financial) is paper_financial_source.NativePaperFinancialSource
    repository = runtime.require_started_repository()
    paper = runtime._paper
    assert paper is not None
    origin = paper_financial_source._CHECK_SOURCE(financial)
    case = initial_cases.InitialCase(
        runtime,
        repository,
        paper,
        financial,
        bundle,
        service._inputs.wiring,
        service._inputs.public_source,
        origin.funding,
        [True],
        [False],
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    configured = repository.paper_configuration(RiskBook.PAPER)
    assert type(configured) is NativePaperConfigurationOwner
    active = read_cases._Active(case, snapshot, configured)
    with (
        actor_cases._declared_history_peer(initial),
        actor_cases._declared_native_streams(active, initial, exchange=exchange),
        actor_cases._declared_quote_statistics_peer(initial),
    ):
        yield


@asynccontextmanager
async def _default_runtime(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[ProductionExecutionBootstrap, MarketRuntime]]:
    rig, streams, settings, store = initial
    async with healthy_external_brain(
        settings.bootstrap.data_path(), settings, monkeypatch
    ) as ai_health:
        owner = ProductionExecutionBootstrap(settings, store)
        owner.bind_ai_health(ai_health)
        context = owner.runtime(rig.clock)
        with bootstrap_cases._declared_peer_inputs(owner, rig, streams, monkeypatch):
            public = await context.__aenter__()
            primary: BaseException | None = None
            try:
                await public.hub.start()
                yield owner, public
            except BaseException as error:
                primary = error
                raise
            finally:
                try:
                    await context.__aexit__(
                        None if primary is None else type(primary),
                        primary,
                        None if primary is None else primary.__traceback__,
                    )
                except BaseException as cleanup:
                    if primary is not None and cleanup is not primary:
                        raise BaseExceptionGroup(
                            "original scenario and runtime retirement", [primary, cleanup]
                        ) from None
                    raise
        assert owner.workers_retired
        assert owner.disposal_ready


@contextmanager
def _startup_primary_peer(
    owner: ProductionExecutionBootstrap,
    initial: initial_cases.InitialInputs,
    *,
    exchange: actor_cases._DeclaredNativeExchange | None = None,
) -> Iterator[None]:
    """Attach only external peer DATA after actual Service construction."""
    code = NativePaperService.start_execution.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    contexts: list[AbstractContextManager[None]] = []

    def entered(actual: object, _offset: int) -> None:
        if actual is code and not contexts:
            service = owner.paper_service_for_admin()
            assert service is not None
            context = _actual_primary_peer(initial, service, exchange=exchange)
            context.__enter__()
            contexts.append(context)

    monitor.use_tool_id(tool, "default-paper-external-peer")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield
    finally:
        for context in reversed(contexts):
            context.__exit__(None, None, None)
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


async def _restart_same_files(
    initial: initial_cases.InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    before_close: _NativeFlatHistory,
    machine: NativePaperMachineSnapshot,
    *,
    exchange: actor_cases._DeclaredNativeExchange | None = None,
) -> None:
    # Same physical files reopen through original Store, not an injected snapshot.
    rig, streams, settings, store = initial
    await asyncio.to_thread(store.close)
    reopened = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=store.journal_timeout_ms)
    try:
        await asyncio.to_thread(
            reopened.open_writer,
            core_database_settings(
                settings.bootstrap.data_path(),
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ),
            wait_for_dead_holder=True,
        )
        restart_initial = (rig, streams, settings, reopened)
        with _one_listed_contract(rig):
            async with _default_runtime(restart_initial, monkeypatch) as (
                restart,
                _public,
            ):
                with _startup_primary_peer(restart, restart_initial, exchange=exchange):
                    restored = await restart.start_paper()
                    assert restored is not None
                    paper = restored._paper
                    assert paper is not None
                    after = await paper.native_flat_history()
                    service = restart.paper_service_for_admin()
                    assert service is not None
                    financial = service._financial
                    assert financial is not None
                    origin = paper_financial_source._CHECK_SOURCE(financial)
                    restored_history = origin.bound[0].restored_history
                    assert restored_history is not None
                    assert restored_history.financial == before_close.financial
                    assert after.financial is not None
                    current = restored.require_started_repository()
                    restored_machine = current.machine_snapshot()
                    assert restored_machine.orders == machine.orders
                    assert restored_machine.dispatches == machine.dispatches
                    assert restored_machine.dispatch_states == machine.dispatch_states
                    state = current.read(RiskBook.PAPER)
                    assert state is not None
                    assert all(row.status is StateStatus.RESTORED for row in state.states)
    finally:
        await asyncio.to_thread(reopened.close)


async def _actual_ioc_terminal(
    clock: SystemClock,
    service: NativePaperService,
    intent: TradeIntent,
    report: ExecutionReport,
    deadline_ns: int,
) -> OrderRecord:
    # The committed reply is the initial ACK. Actual public-market
    # arrivals drive the original receiver to its durable terminal state.
    execution = service._execution
    assert execution is not None
    runtime = service.runtime
    assert runtime is not None
    runtime.require_started_repository()
    key = DispatchKey(intent.intent_id, DispatchPurpose("PRIMARY"), 0, 0)
    initial_order = execution._records.order(key)
    assert initial_order is not None
    assert initial_order.client_id == report.client_id
    assert initial_order.order_id is not None
    while True:
        assert clock.monotonic_ns() < deadline_ns, (
            "IOC terminal state missed the original first deadline"
        )
        terminal = execution._records.order(key)
        assert terminal is not None
        assert terminal.client_id == initial_order.client_id
        assert terminal.order_id == initial_order.order_id
        assert terminal.cumulative_quantity == 0
        assert terminal.state is not None
        if terminal.state.value == "EXPIRED":
            # Same first deadline; read actual whole-debt closure without driving progress.
            async with asyncio.timeout((deadline_ns - clock.monotonic_ns()) / NS_PER_S):
                debts = await execution._records.pending_primary_effects(deadline_ns=deadline_ns)
            if not debts:
                break
        else:
            assert terminal.state.value == "ACKED"
        await asyncio.sleep(0.01)
    assert terminal.state.value == "EXPIRED"
    return terminal


def _assert_actual_ioc_terminal_saved(history: _NativeFlatHistory, terminal: OrderRecord) -> None:
    (saved,) = history.latest
    assert saved is not None
    actual = tuple(
        order
        for engine in saved.transition.state.engines
        for order in engine.orders
        if order.request.client_id == terminal.client_id
    )
    assert len(actual) == 1
    assert actual[0].order_id == terminal.order_id
    assert actual[0].status.value == "EXPIRED"
    assert not actual[0].fills
    assert not saved.transition.fills
    assert all(not engine.fills for engine in saved.transition.state.engines)


def test_default_paper_ioc_expiry_restores_same_physical_terminal_state(  # noqa: PLR0915 -- One physical IOC/restart oracle reused by two explicit settings cases.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    _production_defaults: bool = False,  # noqa: PT019, PT028 -- Explicit opt-in case; the original collected node keeps its functional defaults.
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One physical IOC/restart lifetime with explicit default-settings assertions.
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(
                tmp_path, rig.clock, production_defaults=_production_defaults
            ) as (settings, store, _core):
                if _production_defaults:
                    journal = next(
                        key
                        for key in PHASE_5_JOURNAL_KEYS
                        if key.name == "exec.journal.db_timeout_ms"
                    )
                    assert settings.get(journal) == 500
                    assert settings.get(EXEC_REPORT_WAIT_MS) == 8000
                    assert settings.version_of(journal) == DEFAULT_VERSION
                    assert settings.version_of(EXEC_REPORT_WAIT_MS) == DEFAULT_VERSION
                    assert store.journal_timeout_ms == 500
                initial, exchange = (
                    (rig, streams, settings, store),
                    actor_cases._declared_native_exchange(rig.futures.server_time_ms()),
                )
                with _one_listed_contract(rig):
                    async with _default_runtime(initial, monkeypatch) as (owner, _public):
                        selector = owner.paper_service_selector()
                        assert selector(owner) is None
                        with _startup_primary_peer(owner, initial, exchange=exchange):
                            runtime = await owner.start_paper()
                            assert runtime is not None
                            service = selector(owner)
                            assert service is not None
                            assert runtime is service.runtime
                            preview = service.preview_inputs
                            assert preview is not None
                            assert service.execution == (True, 0)
                            document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
                            document["created_utc_ns"] = rig.clock.now_utc_ns()
                            # Actual non-marketable IOC expires through the original PaperVenue;
                            # no forced fill, ACK or private recovery mutation is supplied.
                            # 3 USD risk covers the native costs of one 0.001 BTC lot;
                            # the unchanged venue min notional is 50 USD (this lot is 82.76).
                            document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
                            document["time_in_force"] = "IOC"
                            intent = TradeIntent.model_validate_json(
                                canonical_bytes(document), strict=True
                            )
                            settings_deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            settings_result = await owner.prepare_paper_settings(
                                intent, deadline_ns=settings_deadline
                            )
                            assert settings_result.verdict is SettingsVerdict.READY
                            assert settings_result.code is None
                            assert settings_result.leverage is not None
                            assert WriteOperation.LEVERAGE in settings_result.writes
                            # Each distinct public operation gets its own caller horizon.
                            deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            report = await owner.submit_paper(intent, deadline_ns=deadline)
                            assert report.intent_id == intent.intent_id
                            assert report.code is None
                            assert report.order_state is not None
                            assert report.order_state.value == "ACKED"
                            terminal = await _actual_ioc_terminal(
                                rig.clock, service, intent, report, deadline
                            )
                            paper = runtime._paper
                            assert paper is not None
                            before_close = await paper.native_flat_history()
                            assert before_close.financial is not None
                            _assert_actual_ioc_terminal_saved(before_close, terminal)
                            machine = runtime.require_started_repository().machine_snapshot()
                            assert machine.orders
                            assert machine.dispatches
                            same_preview = service.preview_inputs
                            assert same_preview is not None
                            assert preview.risk is same_preview.risk
                            assert owner.inputs is None
                await _restart_same_files(
                    initial, monkeypatch, before_close, machine, exchange=exchange
                )

    run_async(scenario())


def test_default_paper_ioc_production_defaults_restores_same_physical_terminal_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same physical IOC/restart with absent rows and the real Core journal default."""
    with _capture_lifetime("ioc_production_defaults"):
        test_default_paper_ioc_expiry_restores_same_physical_terminal_state(
            tmp_path, monkeypatch, _production_defaults=True
        )


def test_default_start_observers_share_first_deadline_without_renewal(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        async with input_cases._offloop_actual_core(tmp_path, clock) as (settings, store, _core):
            owner = ProductionExecutionBootstrap(settings, store)
            async with actual_unstarted_public_source(clock) as source:
                bootstrap_cases._retain_actual_unstarted_graph(owner, source)
                with bootstrap_cases._readiness_entries() as (entered, calls):
                    observer = asyncio.create_task(owner.start_paper())
                    try:
                        await entered.wait()
                        original_deadline = owner._paper_deadline
                        original_startup = owner._paper_startup
                        assert original_deadline is not None
                        assert original_startup is not None
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await observer
                        assert owner._paper_deadline == original_deadline
                        assert owner._paper_startup is original_startup
                        assert not original_startup.cancelled()
                        assert len(calls) == 1
                    finally:
                        await owner.reap()
                    assert owner._paper_deadline == original_deadline
                    assert owner._paper_startup is original_startup
                    assert owner.workers_retired

    run_async(scenario())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert WriteOperation.LEVERAGE.value == "LEVERAGE"
