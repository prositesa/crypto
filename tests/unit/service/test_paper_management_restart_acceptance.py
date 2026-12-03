"""One original native PAPER order/FULL/physical-close/reopen acceptance path.

The existing original-AI scenario supplies declared offline provider and public
market DATA. It still executes its actual Service, PRIMARY, first-fill binding,
Risk, Core Pending and ordinary SYSTEM close. Observers below forward the same
calls and read verified persisted rows; no decision, receipt or fill is supplied.
The restart opens the same files and Settings without seeding either database.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as public_peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecEngine
from trader.execution.protection import ProtectionStatus
from trader.positions.native_journal import management_record_bytes, management_record_from_bytes
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.repos.position_management import rows_with_heads
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.management_runtime import NativeManagementRuntime, management_record_ref
from trader.sys.service.paper_protection_records import management_risk_receipt
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.guard_wire import GateOrigin
from trader_domain.manage_vocab import ManageAction

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.config.settings import Settings
    from trader.positions.manager import ManagementRecord
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_protection import ProtectionJournalData

crossing_peer = origin_cases.crossing_peer
__all__ = ["crossing_peer"]


@dataclass(frozen=True, slots=True)
class _CompletedPaper:
    settings: Settings
    execution: NativePaperExecution
    manager: NativeManagementRuntime
    store: ExecutionStoreRuntime
    core: WriterThread
    paper: WriterThread
    record: ManagementRecord
    native: ProtectionJournalData
    saved: PaperSaved
    history: tuple[tuple[AuditHead, str, bytes], ...]
    files: tuple[tuple[str, int, int], ...]


def _database_identity(settings: Settings) -> tuple[tuple[str, int, int], ...]:
    directory = settings.bootstrap.data_path()
    files = (
        core_database_settings(directory).path,
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
    )
    return tuple((str(path), path.stat().st_dev, path.stat().st_ino) for path in files)


async def _paper_saved(owner: NativePaperExecution, record: DispatchRecord) -> PaperSaved:
    paper = owner._runtime._paper
    assert type(paper) is PaperRepository

    def read(writer: WriterConnection) -> PaperSaved:
        assert not writer.transaction_active
        AuditLog(writer, paper.owner.clock).verify()
        saved = paper.latest(record.scope)
        assert saved is not None
        return saved

    return await paper.owner.run(read)


async def _core_history(
    owner: NativePaperExecution,
) -> tuple[tuple[AuditHead, str, bytes], ...]:
    store = owner._origin.store
    return await store.core_writer.run(
        lambda writer: rows_with_heads(writer, store.clock, prefix="execution.position-management.")
    )


def _assert_physical_flat(saved: PaperSaved, dispatch: DispatchRecord) -> None:
    (engine,) = saved.transition.state.engines
    assert engine.quantity == 0, "persisted native position must be flat after actual close fills"
    (closed,) = tuple(row for row in engine.orders if row.request.client_id == dispatch.client_id)
    assert closed.ownership is Ownership.OWN
    assert closed.request.reduce_only
    assert closed.status is OrderStatus.FILLED
    assert closed.fills, "ACK is not evidence of an executed close"
    assert closed.executed_quantity == dispatch.quantity
    assert all(fill in engine.fills for fill in closed.fills)
    assert all(
        row.status
        in {
            OrderStatus.FILLED,
            OrderStatus.CANCELED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED,
            OrderStatus.EXPIRED_IN_MATCH,
        }
        for row in engine.orders
        if row.ownership is Ownership.OWN
    ), "flat may not retain a working owned entry or take-profit"
    assert engine.algos, "the original first fill must have created its actual protective stop"
    assert all(
        row.status
        in {AlgoStatus.CANCELED, AlgoStatus.FINISHED, AlgoStatus.REJECTED, AlgoStatus.EXPIRED}
        for row in engine.algos
    ), "the original owned stop must be settled after the close"


def _assert_original_pending(
    actual: ProtectionJournalData, history: tuple[tuple[AuditHead, str, bytes], ...]
) -> None:
    command = actual.management_command
    assert command is not None
    matching = tuple(
        (head, document, management_record_from_bytes(document))
        for head, _action, document in history
        if management_record_ref(head) == actual.core_record_ref
    )
    assert len(matching) == 1
    (_head, document, pending_record) = matching[0]
    assert sha256(document).hexdigest() == actual.core_record_sha256
    assert pending_record.revision == actual.core_record_revision
    assert pending_record.pending
    (original_pending,) = tuple(
        pending
        for pending in pending_record.pending
        if pending.command.intent.intent_id == command.intent.intent_id
    )
    assert original_pending.command == command
    assert command.operation_horizon is not None


@contextmanager
def _observe_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[list[_CompletedPaper]]:
    original_snapshot = NativeManagementRuntime.snapshot_async
    original_tx1 = origin_cases._actual_management_tx1
    snapshots: list[tuple[NativeManagementRuntime, ManagementRecord]] = []
    completed: list[_CompletedPaper] = []

    async def snapshot(
        self: NativeManagementRuntime, trade_ref: str, *, journal_deadline_ns: int
    ) -> ManagementRecord:
        actual = await original_snapshot(self, trade_ref, journal_deadline_ns=journal_deadline_ns)
        if actual.closed:
            snapshots.append((self, actual))
        return actual

    async def tx1(owner: NativePaperExecution, dispatch: DispatchRecord) -> ProtectionJournalData:
        actual = await original_tx1(owner, dispatch)
        manager = owner._management
        assert manager is not None
        final = next(record for current, record in reversed(snapshots) if current is manager)
        command = actual.management_command
        check = actual.management_risk_check
        assert command is not None
        assert check is not None
        assert actual.core_record_ref is not None
        assert command.step.action is ManageAction.CLOSE
        assert command.intent.intent_id in final.completed_ids
        assert final.closed
        assert not final.pending
        assert final.remaining_quantity == 0
        assert dispatch.origin is GateOrigin.SYSTEM
        assert dispatch.safety_exit is False
        assert dispatch.key.purpose is DispatchPurpose.MANAGEMENT_CLOSE
        protection = owner._runtime.require_native_protection()
        (cover,) = tuple(
            cover
            for cover in protection._owner.desk.covers()
            if cover.trade.trade_id == final.trade.trade_ref
        )
        assert cover.status is ProtectionStatus.FLAT
        assert cover.trade.open_quantity == 0
        assert cover.close_owed is None
        assert not cover.cancels_owed
        saved = await _paper_saved(owner, dispatch)
        _assert_physical_flat(saved, dispatch)
        history = await _core_history(owner)
        assert history
        assert history[-1][2] == management_record_bytes(final)
        _assert_original_pending(actual, history)
        paper = owner._runtime._paper
        assert type(paper) is PaperRepository
        store = owner._origin.store
        completed.append(
            _CompletedPaper(
                owner._runtime._settings,
                owner,
                manager,
                store,
                store.core_writer,
                paper.owner,
                final,
                actual,
                saved,
                history,
                _database_identity(owner._runtime._settings),
            )
        )
        return actual

    with monkeypatch.context() as patch:
        patch.setattr(NativeManagementRuntime, "snapshot_async", snapshot)
        patch.setattr(origin_cases, "_actual_management_tx1", tx1)
        yield completed


@contextmanager
def _observe_restart_system_calls() -> Iterator[list[ExecEngine]]:
    monitor = sys.monitoring
    tool = next(index for index in range(6) if monitor.get_tool(index) is None)
    code = ExecEngine.submit_system.__code__
    original_events = monitor.get_local_events(tool, code)
    calls: list[ExecEngine] = []

    def starting(_code: object, _offset: int) -> None:
        current = sys._getframe(1).f_locals["self"]
        assert isinstance(current, ExecEngine)
        calls.append(current)

    monitor.use_tool_id(tool, "original-paper-restart-no-system-resend")
    original = monitor.register_callback(tool, monitor.events.PY_START, starting)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, original_events)
        monitor.register_callback(tool, monitor.events.PY_START, original)
        monitor.free_tool_id(tool)


async def _recover_same_result(
    initial: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    completed: _CompletedPaper,
) -> None:
    async with execution_cases._reopened_recovery_service(initial, monkeypatch) as service:
        assert await service.start() is service.runtime
        owner = service._execution
        assert owner is not None
        assert owner is not completed.execution
        manager = service._management
        assert manager is not None
        assert manager is not completed.manager
        assert manager is owner._management
        assert manager._owner._store is initial[3]
        assert manager._manager._risk is owner.risk
        identity = manager._owner._identity
        assert identity is not None
        measured = await asyncio.to_thread(identity.measure)
        command = completed.native.management_command
        assert command is not None
        horizon = command.operation_horizon
        assert horizon is not None
        assert (measured.boot_id, measured.time_namespace) == (
            horizon.boot_id,
            horizon.time_namespace,
        )
        # This is a fresh DB observation bound. The saved financial horizon is
        # recovered unchanged and is never replaced by this read deadline.
        deadline = initial[3].clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        recovered = await manager.recover(
            completed.record.trade.trade_ref, journal_deadline_ns=deadline
        )
        assert recovered == completed.record
        assert recovered.closed
        assert not recovered.pending
        assert recovered.remaining_quantity == 0
        assert not manager._manager._attempts
        assert not manager._owner.uncollected
        assert await _core_history(owner) == completed.history
        dispatch = completed.native.record
        protection = owner._runtime.require_native_protection()
        assert protection._owner.records.record(dispatch.key) == dispatch
        assert protection._owner.records.dispatch_state(dispatch.key) == "OUTCOME"
        receipt = management_risk_receipt(owner._repository, command)
        assert receipt.records[-1] == completed.native.management_risk_check
        saved = await _paper_saved(owner, dispatch)
        _assert_physical_flat(saved, dispatch)
        (before,) = completed.saved.transition.state.engines
        (after,) = saved.transition.state.engines
        assert after.profile == before.profile
        assert after.orders == before.orders
        assert after.algos == before.algos
        assert after.fills == before.fills
        assert after.serial == before.serial
        assert _database_identity(completed.settings) == completed.files


def test_original_ai_paper_close_full_survives_same_file_service_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    with _observe_completion(monkeypatch) as completions:
        origin_cases._run_original_ai_management(tmp_path, monkeypatch, crossing_peer, capfd)
    (completed,) = completions
    assert completed.execution._closed
    assert completed.execution._closing is not None
    assert completed.execution._closing.done()
    assert not completed.execution._requests
    assert completed.manager.release_ready
    assert completed.execution._runtime._job.physical_reaped
    assert completed.store.health_snapshot() is None
    assert completed.core.closed
    assert completed.paper.closed
    assert _database_identity(completed.settings) == completed.files
    directory = completed.settings.bootstrap.data_path()
    with loopback_rig() as rig, public_peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            store.open_writer(
                core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            assert store.core_writer is not completed.core
            assert _database_identity(completed.settings) == completed.files
            with _observe_restart_system_calls() as sends:
                asyncio.run(
                    _recover_same_result(
                        (rig, streams, completed.settings, store), monkeypatch, completed
                    )
                )
            assert not sends, "a completed same-file recovery must not call ordinary SYSTEM again"
        finally:
            store.close()
        assert store.health_snapshot() is None
