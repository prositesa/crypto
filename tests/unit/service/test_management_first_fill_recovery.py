"""Actual default-manager CLOSE recovery after PAPER filled before Core completion.

The original scripted invalidation is DATA. Risk answers, the execution outcome,
the native fill, the existing Core FULL and its saved profile are produced by
their actual owners. No second manager, profile or financial port is constructed.
This does not establish an honest REDUCE review producer or phase acceptance.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import ExitStack, asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_management_first_fill_binding as binding_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.events import MarketEventKind
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagementEvent,
    ManagementRecord,
)
from trader.positions.native_journal import management_record_from_bytes
from trader.store.repos.position_management import rows_with_heads
from trader.sys.service import paper_financial_source
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader.sys.service.paper_service import NativePaperService
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.manage_vocab import (
    EvidenceKind,
    InvalidationReading,
    ManageAction,
    ManageFacts,
    Truth,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from pathlib import Path

    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.config.settings import Settings
    from trader.execution.intake import IntakeResult, OccupiedInstruments
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.management_command import ManagementRequest
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer

crossing_peer = origin_cases.crossing_peer


class _BeforeCoreCloseCompletionError(RuntimeError):
    """One deliberate crash seam after a real native fill, before Core FULL."""


@dataclass
class _Close:
    physical: asyncio.Event = field(default_factory=asyncio.Event)
    commands: list[ManagementRequest] = field(default_factory=list)
    pending_full: list[ManagementRecord] = field(default_factory=list)
    after_effect: list[ManagementRecord] = field(default_factory=list)
    interrupted: bool = False


@dataclass(frozen=True)
class _Managed:
    service: NativePaperService
    owner: NativePaperExecution
    runtime: NativeManagementRuntime
    opened: ManagementRecord
    entry: TradeIntent


@asynccontextmanager
async def _actual_managed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> AsyncIterator[_Managed]:
    script = origin_cases._ScriptedAgent.original()
    retained: list[tuple[origin_cases._ScriptedAgent, BookBrainAuthorities, str]] = []
    with ExitStack() as journals, monkeypatch.context() as patch:

        def service_with_original_authority(
            settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
        ) -> NativePaperService:
            authorities, decision_id, published, _pack = journals.enter_context(
                origin_cases._published_scripted_authorities(
                    tmp_path / "scripted-orders", store.clock, script
                )
            )
            book = authorities.for_book(RiskBook.PAPER)
            retained.append((published, book, decision_id))
            return NativePaperService(settings, store, authorities=book, **kwargs)

        patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
        async with execution_cases._owner_case(
            tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
        ) as (service, owner):
            await service.start_execution()
            published, book, decision_id = retained[0]
            entry = published.intent(book._owner, decision_id, created_ns=owner._clock.now_utc_ns())
            assert entry.origin is IntentOrigin.AI
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            assert (await service.prepare_settings(entry, deadline_ns=deadline)).verdict is (
                SettingsVerdict.READY
            )
            with binding_cases._observe_original_binding(owner) as observed:
                submitted = await service.submit_tool(entry, deadline_ns=deadline)
                assert submitted.report.status is ExecStatus.RECORDED
                await origin_cases._cross_actual_entry(owner, crossing_peer)
                await asyncio.wait_for(
                    observed.opened.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                )
            (opened,) = observed.records
            runtime = owner._management
            assert runtime is not None
            assert runtime is opened.runtime
            assert runtime is service._management
            assert (await _core_latest(owner, opened.record.trade.trade_ref)) == opened.record
            yield _Managed(service, owner, runtime, opened.record, entry)


@dataclass
class _MarketSignals:
    threshold: int
    event_counter: int
    market: asyncio.Event = field(default_factory=asyncio.Event)
    busy: asyncio.Event = field(default_factory=asyncio.Event)
    acknowledged: asyncio.Event = field(default_factory=asyncio.Event)
    evaluated: asyncio.Event = field(default_factory=asyncio.Event)
    seen_generation: int = -1
    busy_generation: int = -1
    observe_start: int | None = None
    observations: list[tuple[object, int, int]] = field(default_factory=list)
    evaluation_task: object = None
    evaluation_ack: int | None = None
    expected_ack: int | None = None


@contextmanager
def _observe_actual_market(  # noqa: C901, PLR0915 -- One local-events/four-callback lifetime restores all original monitor state.
    owner: NativePaperExecution,
) -> Iterator[_MarketSignals]:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    cls = type(owner)
    reading, observing = cls._read_events.__code__, cls._observe_market.__code__
    evaluating, binding = cls._evaluate.__code__, cls._bind_management.__code__
    market = cls._market_events.__code__
    codes = (reading, observing, evaluating, binding, market)
    local = tuple((code, monitor.get_local_events(tool, code)) for code in codes)
    state = _MarketSignals(owner._dirty + 1, owner._dirty)

    def line(actual: object, _line: int) -> None:
        frame = sys._getframe(1)
        if frame.f_locals.get("self") is not owner:
            return
        if actual is reading and owner._dirty > state.event_counter:
            state.event_counter = owner._dirty
            event = frame.f_locals.get("event")
            if (
                getattr(event, "kind", None) in {MarketEventKind.MARK, MarketEventKind.TOP}
                and owner._dirty >= state.threshold
            ):
                state.seen_generation = owner._dirty
                state.market.set()
        elif actual is market and owner._observed_dirty >= state.threshold:
            state.acknowledged.set()

    def starting(actual: object, _offset: int) -> None:
        if actual is observing and sys._getframe(1).f_locals.get("self") is owner:
            state.observe_start = owner._dirty

    def returned(actual: object, _offset: int, _result: object) -> None:
        if sys._getframe(1).f_locals.get("self") is not owner:
            return
        if actual is observing:
            assert state.observe_start is not None
            state.observations.append((asyncio.current_task(), state.observe_start, owner._dirty))
        elif actual is evaluating and asyncio.current_task() is state.evaluation_task:
            state.evaluation_ack = owner._observed_dirty
            state.evaluated.set()

    def unwound(actual: object, _offset: int, error: BaseException) -> None:
        if (
            actual is binding
            and sys._getframe(1).f_locals.get("self") is owner
            and asyncio.current_task() is owner._market
            and isinstance(error, RuntimeError)
            and str(error)
            in {
                "MANAGEMENT_JOURNAL_COMPLETION_UNCOLLECTED",
                "MANAGEMENT_RUNTIME_COMPLETION_UNCOLLECTED",
            }
            and owner._dirty >= state.threshold
        ):
            state.busy_generation = owner._dirty
            state.busy.set()

    callbacks: dict[int, Callable[..., object]] = {
        monitor.events.LINE: line,
        monitor.events.PY_START: starting,
        monitor.events.PY_RETURN: returned,
        monitor.events.PY_UNWIND: unwound,
    }
    monitor.use_tool_id(tool, "actual-management-market-delivery")
    previous = {
        event: monitor.register_callback(tool, event, callback)
        for event, callback in callbacks.items()
    }
    try:
        monitor.set_local_events(tool, reading, monitor.events.LINE)
        monitor.set_local_events(tool, market, monitor.events.LINE)
        monitor.set_local_events(
            tool, observing, monitor.events.PY_START | monitor.events.PY_RETURN
        )
        monitor.set_local_events(tool, evaluating, monitor.events.PY_RETURN)
        monitor.set_local_events(tool, binding, monitor.events.PY_UNWIND)
        yield state
    finally:
        for code, events in local:
            monitor.set_local_events(tool, code, events)
        for event, callback in previous.items():
            monitor.register_callback(tool, event, callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _core_latest(owner: NativePaperExecution, trade_ref: str) -> ManagementRecord:
    def read(writer: WriterConnection) -> ManagementRecord:
        found = tuple(
            record
            for _head, _action, raw in rows_with_heads(
                writer, owner._clock, prefix="execution.position-management."
            )
            if (record := management_record_from_bytes(raw)).trade.trade_ref == trade_ref
        )
        assert found
        return found[-1]

    return cast("ManagementRecord", await owner._origin.core.run(read))


async def _issue_original_horizon(
    owner: NativePaperExecution, runtime: NativeManagementRuntime
) -> ManagementOperationHorizonV1:
    def issue(_writer: WriterConnection) -> ManagementOperationHorizonV1:
        core = runtime._owner
        assert core._identity is not None
        measured = core._identity.measure()
        issued_utc, issued_mono = core._clock.now_utc_ns(), core._clock.monotonic_ns()
        duration = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        return ManagementOperationHorizonV1(
            original_request_ref="p11-first-fill-recovery-close",
            issued_utc_ns=issued_utc,
            deadline_utc_ns=issued_utc + duration,
            issued_mono_ns=issued_mono,
            deadline_mono_ns=issued_mono + duration,
            boot_id=measured.boot_id,
            time_namespace=measured.time_namespace,
        )

    return cast("ManagementOperationHorizonV1", await owner._origin.core.run(issue))


def _close_event(owner: NativePaperExecution, opened: ManagementRecord) -> ManagementEvent:
    observed = owner._hub.view.symbol(opened.trade.entry.symbol)
    assert observed is not None
    assert observed.mark is not None
    return ManagementEvent(
        trade_ref=opened.trade.trade_ref,
        sequence=0,
        event_ref="p11-original-invalidation-close-recovery",
        kind=EventKind.POSITION_UPDATED,
        expected_state_ver=opened.state.state_ver,
        facts=ManageFacts(
            now_ns=owner._bundle.exchange_time.corrected_utc_ns(),
            mark=observed.mark.mark,
            atr=Decimal(100),
            spread=Decimal("0.0001"),
            cost_rt=Decimal("0.0012"),
            bar_closed=False,
            invalidation=(InvalidationReading(truth=Truth.TRUE, evidence=EvidenceKind.DATA),),
            funding=None,
            session_close_ns=None,
            session_close_weekend=False,
            btc_shock_down=False,
            cluster_longs=1,
            cluster_cap_drift=False,
            liquidation=None,
            entry_working=False,
        ),
        availability=ExecutionAvailability.ACTIVE,
    )


@contextmanager
def _observe_physical_close(owner: NativePaperExecution, closed: _Close) -> Iterator[None]:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    code = paper_financial_source.NativePaperFinancialSource._observe_reception.__code__
    local = monitor.get_local_events(tool, code)

    def returned(actual: object, _offset: int, _result: object) -> None:
        if actual is not code or not closed.commands:
            return
        frame = sys._getframe(1)
        if frame.f_locals.get("self") is not owner._financial:
            return
        event = frame.f_locals.get("event")
        command = closed.commands[0]
        record = owner._runtime.require_native_protection()._owner.records.record(
            DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
        )
        if (
            record is not None
            and isinstance(event, OrderEvent)
            and event.client_id == record.client_id
            and event.execution_type == "TRADE"
            and event.status is OrderStatus.FILLED
            and event.cumulative_quantity == command.step.quantity
        ):
            closed.physical.set()

    monitor.use_tool_id(tool, "actual-first-fill-close-recovery")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def _record_close(
    owner: NativePaperExecution,
    runtime: NativeManagementRuntime,
    opened: ManagementRecord,
    patch: pytest.MonkeyPatch,
) -> _Close:
    closed = _Close()
    execution = runtime._manager._execution
    assert type(execution) is NativePaperManagementExecution
    original_submit, original_write = execution.submit, runtime._owner.write_state

    async def submit(command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        assert command.step.action is ManageAction.CLOSE
        closed.commands.append(command)
        result = await original_submit(command, answer)
        if result.state is DispatchState.COMPLETED:
            closed.physical.set()
        return result

    async def write(expected: int | None, document: bytes, *, deadline_ns: int) -> None:
        candidate = management_record_from_bytes(document)
        if (
            candidate.trade.trade_ref == opened.trade.trade_ref
            and candidate.closed
            and not closed.after_effect
        ):
            (command,) = closed.commands
            physical = await execution.status(command)
            assert physical.state is DispatchState.COMPLETED
            assert physical.cumulative_filled == command.step.quantity
            prior = await _core_latest(owner, opened.trade.trade_ref)
            assert any(p.command == command for p in prior.pending)
            closed.after_effect.append(prior)
            closed.physical.set()
            if runtime._key is not None and runtime._key[0] == "handle" and not closed.interrupted:
                closed.interrupted = True
                raise _BeforeCoreCloseCompletionError(
                    "actual native CLOSE before Core completion FULL"
                )
        await original_write(expected, document, deadline_ns=deadline_ns)
        if candidate.trade.trade_ref == opened.trade.trade_ref and candidate.pending:
            closed.pending_full.append(candidate)

    patch.setattr(execution, "submit", submit)
    patch.setattr(runtime._owner, "write_state", write)
    return closed


async def _assert_actual_filled_close(
    owner: NativePaperExecution, command: ManagementRequest, *, deadline_ns: int
) -> None:
    protection = owner._runtime.require_native_protection()
    native = protection._owner
    bound = paper_financial_source._CHECK_SOURCE(native.binding.source).bound[0]
    paper = paper_financial_source._paper(bound)
    method = paper_financial_source._economic_store_method(paper, "_read_native_management_status")
    key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
    operation_id = native.binding.economic.venue._dispatch_id(key)
    _state, _sequence, record, saved = cast(
        "tuple[str | None, int, DispatchRecord | None, PaperSaved | None]",
        await paper.owner.run(
            lambda writer: method(paper, writer, command, operation_id, deadline_ns=deadline_ns)
        ),
    )
    assert record is not None
    assert saved is not None
    (order,) = (
        row.normal
        for row in saved.transition.orders
        if row.normal is not None and row.normal.client_id == record.client_id
    )
    assert order.status is OrderStatus.FILLED
    assert order.reduce_only
    assert order.executed_quantity == command.step.quantity


def test_actual_filled_close_recovers_pending_core_without_current_open_cover(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _actual_managed(tmp_path, monkeypatch, crossing_peer) as actual:
            owner, runtime, opened = actual.owner, actual.runtime, actual.opened
            horizon = await _issue_original_horizon(owner, runtime)
            event = _close_event(owner, opened)
            with monkeypatch.context() as patch:
                closed = _record_close(owner, runtime, opened, patch)
                handle_deadline = (
                    owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                with _observe_physical_close(owner, closed):
                    try:
                        finished = await runtime.handle(
                            event, journal_deadline_ns=handle_deadline, operation_horizon=horizon
                        )
                    except _BeforeCoreCloseCompletionError:
                        assert closed.interrupted
                        assert closed.after_effect
                    else:
                        assert not finished.closed
                        assert finished.pending
                    assert closed.pending_full
                    (command,) = closed.commands
                    assert command.step.action is ManageAction.CLOSE
                    assert command.operation_horizon == horizon
                    await asyncio.wait_for(
                        closed.physical.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    read_deadline = (
                        owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    )
                    await _assert_actual_filled_close(owner, command, deadline_ns=read_deadline)
                    # This real retained public call must recover the original
                    # command before it applies NEW-entry/current-cover gates.
                    await actual.service.evaluate(actual.entry, deadline_ns=read_deadline)
                restored = await _core_latest(owner, opened.trade.trade_ref)
                assert restored.closed, "ACTUAL_FILLED_CLOSE_CORE_RECOVERY_WAS_SKIPPED"
                assert restored.remaining_quantity == 0
                assert not restored.pending
                assert command.intent.intent_id in restored.completed_ids
                assert restored.trade == opened.trade
                assert restored.state.hard_deadline_ns == opened.state.hard_deadline_ns
                assert len(closed.commands) == 1, (
                    "completed native CLOSE must not be submitted again"
                )
                assert closed.after_effect

    asyncio.run(scenario())


def test_foreign_completed_core_read_is_retained_and_market_busy_is_not_acknowledged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _actual_managed(tmp_path, monkeypatch, crossing_peer) as actual:
            owner, core = actual.owner, actual.runtime._owner
            returned, release = asyncio.Event(), asyncio.Event()
            original_run = core._writer.run
            foreign: asyncio.Task[bytes | None] | None = None
            forwarded: list[object] = []

            async def hold_result[T](operation: Callable[[WriterConnection], T]) -> T:
                result = await original_run(operation)
                if (
                    foreign is not None
                    and core._caller is foreign
                    and asyncio.current_task() is core._job
                    and not returned.is_set()
                ):
                    # The actual callback and physical Writer operation already
                    # returned. Only its original result delivery is held here.
                    forwarded.append(result)
                    returned.set()
                    await release.wait()
                return result

            with monkeypatch.context() as patch, _observe_actual_market(owner) as observed:
                patch.setattr(core._writer, "run", hold_result)
                foreign = asyncio.create_task(
                    core.read_state(
                        actual.opened.trade.trade_ref,
                        deadline_ns=owner._clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                )
                try:
                    await asyncio.wait_for(
                        returned.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    physical = core._job
                    assert physical is not None
                    assert core._caller is foreign
                    observed.threshold = owner._dirty + 1
                    observed.market.clear()
                    observed.busy.clear()
                    await asyncio.wait_for(
                        observed.market.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    await asyncio.wait_for(
                        observed.busy.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    assert observed.seen_generation >= observed.threshold
                    assert observed.busy_generation >= observed.threshold
                    assert owner._market is not None
                    assert not owner._market.done(), (
                        "foreign Core BUSY killed the actual MARKET task"
                    )
                    assert owner._observed_dirty < observed.threshold
                    assert core._job is physical
                    assert core._caller is foreign
                    assert not foreign.done()
                finally:
                    release.set()
                    value = await asyncio.shield(foreign)
                assert value is forwarded[0]
                assert value is not None
                assert management_record_from_bytes(value).trade == actual.opened.trade
                await asyncio.wait_for(
                    observed.acknowledged.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                )

    asyncio.run(scenario())


def test_mark_after_actual_intake_is_redelivered_before_market_ack(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _actual_managed(tmp_path, monkeypatch, crossing_peer) as actual:
            owner = actual.owner
            release_market = asyncio.Event()
            original_acquire, original_evaluate = owner._lock.acquire, owner._intake.evaluate

            async def acquire() -> bool:
                if asyncio.current_task() is owner._market:
                    # Gate the original MARKET caller before it owns the lock;
                    # the real feed reader remains free to deliver MARK/TOP.
                    await release_market.wait()
                return await original_acquire()

            with monkeypatch.context() as patch, _observe_actual_market(owner) as observed:

                async def evaluate(
                    intent: TradeIntent, occupied: OccupiedInstruments
                ) -> IntakeResult:
                    result = await original_evaluate(intent, occupied)
                    task = asyncio.current_task()
                    prior = tuple(row for row in observed.observations if row[0] is task)
                    assert prior
                    observed.evaluation_task = task
                    observed.expected_ack = prior[-1][1]
                    observed.threshold = owner._dirty + 1
                    observed.market.clear()
                    await asyncio.wait_for(
                        observed.market.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                    return result

                patch.setattr(owner._lock, "acquire", acquire)
                patch.setattr(owner._intake, "evaluate", evaluate)
                try:
                    await actual.service.evaluate(
                        actual.entry,
                        deadline_ns=owner._clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                    assert observed.evaluated.is_set()
                    assert observed.expected_ack is not None
                    assert observed.evaluation_ack == observed.expected_ack, (
                        "INTAKE ACK included a later MARK/TOP not consumed by its observation"
                    )
                    assert observed.seen_generation > observed.evaluation_ack
                finally:
                    release_market.set()
                await asyncio.wait_for(
                    observed.acknowledged.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                )

    asyncio.run(scenario())
