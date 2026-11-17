"""Actual default PAPER caller and its original durable/restart boundaries."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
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
from trader.execution.settings_writes import SettingsVerdict
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source, paper_service
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    _paper_service_operations,
)
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_state import StateStatus
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from contextlib import AbstractContextManager
    from pathlib import Path

    from tests.unit.binance_read.rig import LoopbackRig
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.repos.paper import _NativeFlatHistory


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
    initial: initial_cases.InitialInputs, service: NativePaperService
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
        actor_cases._declared_native_streams(active, initial),
        actor_cases._declared_quote_statistics_peer(initial),
    ):
        yield


@asynccontextmanager
async def _default_runtime(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[ProductionExecutionBootstrap, MarketRuntime]]:
    rig, streams, settings, store = initial
    owner = ProductionExecutionBootstrap(settings, store)
    context = owner.runtime(rig.clock)
    with bootstrap_cases._declared_peer_inputs(owner, rig, streams, monkeypatch):
        public = await context.__aenter__()
        try:
            await public.hub.start()
            yield owner, public
        finally:
            await context.__aexit__(None, None, None)
    assert owner.workers_retired
    assert owner.disposal_ready


@contextmanager
def _startup_primary_peer(
    owner: ProductionExecutionBootstrap,
    initial: initial_cases.InitialInputs,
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
            context = _actual_primary_peer(initial, service)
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
) -> None:
    # Same physical files reopen through original Store, not an injected snapshot.
    rig, streams, settings, store = initial
    await asyncio.to_thread(store.close)
    reopened = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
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
                with _startup_primary_peer(restart, restart_initial):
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


def test_default_paper_ioc_expiry_restores_same_physical_terminal_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _core,
            ):
                initial = (rig, streams, settings, store)
                with _one_listed_contract(rig):
                    async with _default_runtime(initial, monkeypatch) as (owner, _public):
                        selector = owner.paper_service_selector()
                        assert selector(owner) is None
                        with _startup_primary_peer(owner, initial):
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
                            document["time_in_force"] = "IOC"
                            intent = TradeIntent.model_validate_json(
                                canonical_bytes(document), strict=True
                            )
                            deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            settings_result = await owner.prepare_paper_settings(
                                intent, deadline_ns=deadline
                            )
                            assert settings_result.verdict is SettingsVerdict.READY
                            assert settings_result.code is None
                            assert settings_result.leverage is not None
                            assert WriteOperation.LEVERAGE in settings_result.writes
                            report = await owner.submit_paper(intent, deadline_ns=deadline)
                            assert report.intent_id == intent.intent_id
                            assert report.code is None
                            assert report.order_state is not None
                            assert report.order_state.value == "EXPIRED"
                            paper = runtime._paper
                            assert paper is not None
                            before_close = await paper.native_flat_history()
                            assert before_close.financial is not None
                            machine = runtime.require_started_repository().machine_snapshot()
                            assert machine.orders
                            assert machine.dispatches
                            same_preview = service.preview_inputs
                            assert same_preview is not None
                            assert preview.risk is same_preview.risk
                            assert owner.inputs is None
                await _restart_same_files(initial, monkeypatch, before_close, machine)

    run_async(scenario())


def test_original_child_selector_refuses_foreign_slot_without_adopting_it(tmp_path: Path) -> None:
    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams():
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _core,
            ):
                owner = ProductionExecutionBootstrap(settings, store)
                selector = owner.paper_service_selector()
                assert selector(owner) is None
                async with actual_unstarted_public_source(rig.clock) as source:
                    operations = _paper_service_operations()
                    parts = operations.construct_parts(
                        settings=source._bundle._settings,
                        transport=source._bundle._transport,
                        clock=rig.clock,
                        budgets=source._bundle._budgets,
                    )
                    actual = operations.construct_child(
                        owner,
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=owner._public,
                        keys=(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),),
                    )
                    owner._paper_service = actual
                    foreign = NativePaperService(
                        settings,
                        store,
                        public_source=source,
                        public_parts=parts,
                        wiring=owner._public,
                        keys=(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),),
                    )
                    try:
                        # Coherent former mirror/list/role nominees cannot replace issuedchild.
                        owner._paper_service = foreign
                        owner._paper_ready_runtime = foreign.runtime
                        vars(owner)["_paper_select"] = lambda: foreign
                        vars(owner)["_paper_child_roles"] = ()
                        assert selector(owner) is actual
                        with pytest.raises(
                            RuntimeInputsUnavailableError, match="PAPER_ORIGINAL_CHILD_CHANGED"
                        ):
                            owner.paper_service_for_admin()
                    finally:
                        owner._paper_service = actual
                        owner._paper_ready_runtime = None
                        vars(owner).pop("_paper_select", None)
                        vars(owner).pop("_paper_child_roles", None)
                        await foreign.close()
                        await owner.reap()
                    assert selector(owner) is actual

    run_async(scenario())


@pytest.mark.parametrize("damage", ["selector-alias", "selector-code"])
def test_original_birth_selector_refuses_mutable_callback_before_delegate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        with loopback_rig() as rig:
            assert isinstance(rig.clock, SystemClock)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _core,
            ):
                owner = ProductionExecutionBootstrap(settings, store)
                selector = owner.paper_service_selector()
                assert selector(owner) is None
                calls: list[bool] = []
                try:
                    with monkeypatch.context() as mutation:
                        if damage == "selector-alias":

                            def donor(_parent: object) -> None:
                                calls.append(True)

                            mutation.setattr(paper_service, "_service_child", donor)
                        else:
                            changed = selector.__code__.replace(co_name="donated_selector")
                            mutation.setattr(selector, "__code__", changed)
                        with pytest.raises(
                            ValueError, match="PAPER_SERVICE_ORIGINAL_DEFINING_OPERATION_REQUIRED"
                        ):
                            owner.paper_service_for_admin()
                        assert calls == []
                    assert selector(owner) is None
                finally:
                    await owner.reap()

    run_async(scenario())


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
