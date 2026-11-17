"""Genuine native Service/Hub/primary owner; only external peers supply DATA."""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager, contextmanager, nullcontext
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_service as service_cases
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.session import MarketHub
from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_execution, paper_financial_source
from trader.sys.service.paper_execution import NativePaperExecution, NativePaperExecutionUnavailable
from trader.sys.service.paper_service import NativePaperService
from trader_domain.canonical_json import canonical_bytes
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from threading import Event


@asynccontextmanager
async def _owner_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, declared: bool = False
) -> AsyncIterator[tuple[NativePaperService, NativePaperExecution]]:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        async with (
            input_cases._offloop_actual_core(tmp_path, rig.clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
        ):
            service = NativePaperService(
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(service_cases.BTC,),
            )
            try:
                assert await service.start() is service.runtime
                owner = service._execution
                assert type(owner) is NativePaperExecution
                assert service.preview_inputs is not None
                assert owner.risk is service.preview_inputs.risk
                initial = (rig, streams, settings, store)
                with _genuine_market_peer(initial, service) if declared else nullcontext():
                    yield service, owner
            finally:
                await service.close()


def test_service_constructs_same_preview_primary_without_starting_or_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            runtime = service.runtime
            market = service.market_runtime
            assert runtime is not None
            assert market is not None
            assert not market.hub.running
            assert not owner.started
            assert service.quote_inputs is not None
            assert service.quote_inputs._cache == {}
            before = await runtime._paper.native_flat_history()
            assert await service.start() is runtime
            assert service.execution == (owner._started, owner.pending)
            assert owner.risk is service.preview_inputs.risk
            after = await runtime._paper.native_flat_history()
            assert after.scopes == before.scopes
            assert after.latest == before.latest
            assert after.financial == before.financial
            assert after.risk == before.risk
            assert after.fingerprint == before.fingerprint

    run_async(scenario())


def test_owner_start_uses_actual_native_hub_and_all_selected_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            market = service.market_runtime
            assert market is not None
            assert market.hub.running
            assert owner.started
            assert {key.symbol for key in service.preview_inputs.parts.keys} <= set(
                market.hub.watched
            )
            assert owner._subscription is not None
            assert owner._subscription.symbols == frozenset(
                key.symbol for key in service.preview_inputs.parts.keys
            )
            assert service.execution == (owner._started, owner.pending)
            assert owner._records is owner._engine._orders
            assert owner._records is owner._engine._journal
            assert owner._records is owner._engine._settlement
            assert owner._engine._intake is owner._intake
            assert owner._intake._risk_gate is owner.risk

    run_async(scenario())


def test_cancelled_start_observer_retains_actual_hub_task_until_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await owner._lock.acquire()
            original = owner._hub
            observer = asyncio.create_task(service.start_execution())
            try:
                # The original retained startup is registered before its first await.
                await asyncio.sleep(0)
                assert owner._startup is not None
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert owner._startup is not observer
                assert not owner._startup.cancelled()
                assert original is owner._hub
            finally:
                owner._lock.release()
                await owner.close()
            assert owner._startup.done()
            assert owner.pending == 0

    run_async(scenario())


@pytest.mark.parametrize("damage", ["owner", "hub", "preview"])
def test_foreign_execution_inputs_refuse_before_donated_getter_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[str] = []

            class Donor:
                def __getattr__(self, name: str) -> object:
                    calls.append(name)
                    raise AssertionError("foreign getter executed")

            values = (owner._runtime, owner._preview, owner._bundle, owner._financial, owner._hub)
            supplied = list(values)
            if damage == "owner":
                subject = Donor()
            else:
                subject = owner
                supplied[1 if damage == "preview" else 4] = Donor()
            with pytest.raises(NativePaperExecutionUnavailable):
                paper_execution._require_execution(subject, *supplied)
            assert calls == []
            assert service.execution == (owner._started, owner.pending)
            assert owner.risk is service.preview_inputs.risk

    run_async(scenario())


def test_original_market_call_is_outside_read_scope_and_before_intake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            assert service.preview_inputs._pending == {}
            original = paper_financial_source.NativePaperFinancialSource.observe_flat_market
            assert type(original) is FunctionType
            assert owner._financial is service._financial
            assert owner._repository is owner.risk._repository
            assert owner._plans._owned().risk is owner.risk
            assert owner._plans._owned().source is owner._origin
            snapshot = owner._repository.machine_snapshot()
            assert not snapshot.orders
            assert not snapshot.dispatches
            assert not snapshot.dispatch_states
            assert owner._repository.read(RiskBook.PAPER) is not None
            assert owner._last_market is None

    run_async(scenario())


@contextmanager
def _genuine_market_peer(
    initial: initial_cases.InitialInputs, service: NativePaperService
) -> Iterator[None]:
    runtime, preview, bundle = service.runtime, service.preview_inputs, service.clock_bundle
    assert runtime is not None
    assert preview is not None
    assert bundle is not None
    financial = service._financial
    assert type(financial) is paper_financial_source.NativePaperFinancialSource
    repository = runtime.require_started_repository()
    paper = runtime._paper
    assert type(paper) is PaperRepository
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
    actual = read_cases._Active(case, snapshot, configured)
    with (
        actor_cases._declared_history_peer(initial),
        actor_cases._declared_native_streams(actual, initial),
        actor_cases._declared_quote_statistics_peer(initial),
    ):
        yield


def _actual_new_intent(owner: NativePaperExecution) -> TradeIntent:
    document = plain_object(actor_cases.on_book(actor_cases.entry_case(), RiskBook.PAPER)[0])
    document["created_utc_ns"] = owner._clock.now_utc_ns()
    return TradeIntent.model_validate_json(canonical_bytes(document), strict=True)


def test_real_market_observation_precedes_original_intake_and_keeps_same_financial_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            risk = preview.risk
            await service.start_execution()
            deadline = preview.parts.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            intent = _actual_new_intent(owner)
            result = await service.evaluate(intent, deadline_ns=deadline)
            assert result.answer is not None
            assert owner.risk is risk
            assert owner._last_market is not None
            assert owner._last_market.transition.operation == "MARKET"
            assert preview._pending == {}
            assert owner._repository is runtime.require_started_repository()
            assert owner._financial is service._financial
            assert all(task.done() for task in owner._requests)

    run_async(scenario())


@pytest.mark.parametrize("field", ["_hub", "_preview", "_financial"])
def test_same_issued_owner_replacement_refuses_before_donor_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[str] = []

            class Donor:
                def __getattr__(self, name: str) -> object:
                    calls.append(name)
                    raise AssertionError("damaged original owner used a donor")

            original = vars(owner)[field]
            try:
                vars(owner)[field] = Donor()
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            finally:
                vars(owner)[field] = original
            assert owner.risk is service.preview_inputs.risk

    run_async(scenario())


def test_original_constructor_code_donation_refuses_before_body_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            original = paper_execution.NativePaperExecution.__init__
            original_code = original.__code__
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                globals()["_PAPER_EXECUTION_TEST_CALLS"].append(True)

            with monkeypatch.context() as mutation:
                mutation.setitem(vars(paper_execution), "_PAPER_EXECUTION_TEST_CALLS", calls)
                mutation.setattr(original, "__code__", donor.__code__)
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            assert original.__code__ is original_code
            assert service.execution == (owner._started, owner.pending)

    run_async(scenario())


@contextmanager
def _pause_request_market(owner: NativePaperExecution) -> Iterator[tuple[Event, Event]]:
    import threading  # noqa: PLC0415 -- Test-only physical release events.

    original = PaperRepository._capture_native_work
    code = original.__code__
    origin = paper_financial_source._CHECK_SOURCE(owner._financial)
    economic = origin.bound[0].economic
    assert economic is not None
    entered, release = threading.Event(), threading.Event()
    monitor = sys.monitoring
    originals = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(originals) if name is None)
    local = monitor.get_local_events(tool, code)

    def observe(actual: object, _offset: int) -> None:
        if actual is code and not entered.is_set():
            work = sys._getframe(1).f_locals.get("work")
            pending = economic.market_pending.get(getattr(work, "_task", None))
            if pending is not None and pending.caller in owner._requests:
                entered.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    monitor.use_tool_id(tool, "same-original-request-market-read")
    previous = monitor.register_callback(tool, monitor.events.PY_START, observe)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield entered, release
    finally:
        release.set()
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == originals
        assert PaperRepository._capture_native_work is original


def test_real_market_observer_cancel_keeps_worker_and_close_until_original_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                deadline = (
                    preview.parts.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                intent = _actual_new_intent(owner)
                observer = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                closing = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert owner.pending == 1
                    closing = asyncio.create_task(owner.close())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    assert service.market_runtime is not None
                finally:
                    release.set()
                    if closing is not None:
                        await closing
                assert owner.pending == 0

    run_async(scenario())


@contextmanager
def _original_watch_calls() -> Iterator[list[tuple[str, ...]]]:
    code = MarketHub.watch.__code__
    monitor = sys.monitoring
    original_tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(original_tools) if name is None)
    observed: list[tuple[str, ...]] = []

    def entered(actual: object, _offset: int) -> None:
        if actual is code:
            frame = sys._getframe(1)
            symbols = frame.f_locals.get("symbols")
            if type(symbols) is tuple and all(type(value) is str for value in symbols):
                observed.append(symbols)

    monitor.use_tool_id(tool, "actual-paper-watch-all-selected")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield observed
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == original_tools


def test_all_selected_keys_reach_original_watch_without_reference_pair_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            with _original_watch_calls() as calls:
                await service.start_execution()
            expected = tuple(key.symbol for key in preview.parts.keys)
            assert calls == [expected]
            assert service.execution == (owner._started, owner.pending)

    run_async(scenario())


def test_real_events_remain_dirty_while_original_market_lock_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            await owner._lock.acquire()
            try:
                before = owner._dirty
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while owner._dirty <= before:
                        await owner._wake.wait()
                        owner._wake.clear()
                assert owner._observed_dirty < owner._dirty
                assert owner._last_market is not None
                assert owner._market is not None
                assert not owner._market.done()
                assert service.preview_inputs._pending == {}
            finally:
                owner._lock.release()

    run_async(scenario())


async def _service_ingress(
    service: NativePaperService, operation: str, intent: TradeIntent, deadline: int
) -> None:
    if operation == "state":
        _ = service.execution
    elif operation == "start":
        await service.start_execution()
    elif operation == "submit":
        await service.submit(intent, deadline_ns=deadline)
    elif operation == "evaluate":
        await service.evaluate(intent, deadline_ns=deadline)
    else:
        await service.prepare_settings(intent, deadline_ns=deadline)


@pytest.mark.parametrize("operation", ["state", "start", "submit", "evaluate", "settings"])
def test_service_ingress_refuses_owner_helper_donation_before_any_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                calls.append(True)

            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with monkeypatch.context() as mutation:
                mutation.setattr(paper_execution, "_owner_current", donor)
                with pytest.raises(InvalidCommit):
                    await _service_ingress(service, operation, intent, deadline)
                assert calls == []
            assert service.execution == (False, 0)
            assert service.preview_inputs.risk is owner.risk

    run_async(scenario())


def test_empty_original_selection_refuses_before_hub_start_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            parts = service.preview_inputs.parts
            original = parts.keys
            try:
                object.__setattr__(parts, "keys", ())
                with pytest.raises(NativePaperExecutionUnavailable):
                    paper_execution._construct_execution(
                        owner._runtime, owner._preview, owner._bundle, owner._financial, owner._hub
                    )
                assert not owner._hub.running
            finally:
                object.__setattr__(parts, "keys", original)
            assert service.execution == (False, 0)

    run_async(scenario())


@pytest.mark.parametrize("replacement", ["subset", "empty"])
def test_all_selected_membership_changes_refuse_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            original = owner._keys
            owner._keys = original[:-1] if replacement == "subset" else ()
            try:
                with pytest.raises(NativePaperExecutionUnavailable):
                    await service.start_execution()
                assert not owner._hub.running
                assert owner._last_market is None
            finally:
                owner._keys = original
            assert service.execution == (False, 0)

    run_async(scenario())


def test_actual_service_primary_submit_has_original_answer_and_unchanged_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            report = await service.submit(intent, deadline_ns=deadline)
            held = owner._intake.latest(intent)
            assert held is not None
            assert held.intent is intent
            assert held.answer is not None
            assert held.answer.approval is not None
            held.answer.approval.verify()
            assert report.intent_id == intent.intent_id
            assert report.code is None
            assert owner._engine._plans is owner._plans
            assert owner._plans._owned().risk is service.preview_inputs.risk
            assert not owner._requests
            assert service.preview_inputs._pending == {}

    run_async(scenario())


def test_original_settings_preparation_uses_same_retained_intake_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            outcome = await service.prepare_settings(intent, deadline_ns=deadline)
            held = owner._intake.latest(intent)
            assert held is not None
            assert held.answer is not None
            assert held.answer.approval is not None
            held.answer.approval.verify()
            assert outcome.verdict is SettingsVerdict.READY
            assert owner._settings._owners.records is owner._records
            assert owner._settings._owners.planning.risk is service.preview_inputs.risk
            assert not owner._requests
            assert service.preview_inputs._pending == {}

    run_async(scenario())


@contextmanager
def _donate_after_original_market(
    owner: NativePaperExecution, monkeypatch: pytest.MonkeyPatch, donor: object
) -> Iterator[list[bool]]:
    original = paper_financial_source.NativePaperFinancialSource.observe_flat_market
    code = original.__code__
    monitor = sys.monitoring
    originals = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(originals) if name is None)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, _value: object) -> None:
        if actual is code and not seen and asyncio.current_task() in owner._requests:
            assert sys._getframe(1).f_locals.get("self") is owner._financial
            monkeypatch.setattr(paper_execution, "_owner_current", donor)
            seen.append(True)

    monitor.use_tool_id(tool, "original-market-helper-donation")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == originals


def test_actual_market_return_refuses_changed_owner_helper_before_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                calls.append(True)

            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with (
                monkeypatch.context() as mutation,
                _donate_after_original_market(owner, mutation, donor) as seen,
            ):
                with pytest.raises(NativePaperExecutionUnavailable):
                    await service.evaluate(intent, deadline_ns=deadline)
                assert seen == [True]
                assert calls == []
            assert service.execution == (True, 0)
            assert owner._intake.latest(intent) is None
            assert service.preview_inputs._pending == {}

    run_async(scenario())
