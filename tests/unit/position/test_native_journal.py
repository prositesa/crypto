"""Normal P11 codec and async-owner controls; no service/native acceptance claim.

The states come from the existing manager's SYNTHETIC known-entry fixture. The
Core owner below is an explicit test composition of the real Writer/AuditLog;
it is not the production P6 retained-owner adapter, which remains to be wired.
"""

import asyncio
import json
import threading
from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.test_manager_recover import (
    REDUCE,
    TIGHTEN_STOP,
    _decided,
    _opened,
    _reduction_trade,
    _TransportError,
)
from tests.unit.position.test_manager_runtime import INTERVAL_NS, _Clock, _management_command
from tests.unit.risk.support import TRADE_ID, make_verdict
from trader.positions.manager import (
    DispatchState,
    ExecutionProgress,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    ManagementJournalWireError,
    NativeManagementJournal,
    management_record_bytes,
    management_record_from_bytes,
)
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import require_full
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, ManualClock, SystemClock
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import IntentEffect, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import FeasibilityAnswer

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def _history() -> tuple[tuple[ManagementRecord, ...], ManagementRecord]:
    manager, _, venue, journal = await _opened(_reduction_trade())
    venue.lose = REDUCE
    with pytest.raises(_TransportError):
        await manager.handle(_decided(0, "102.5", 0))
    pending = manager.snapshot(TRADE_ID)
    assert pending.pending
    assert pending.completed_ids
    await manager.recover(TRADE_ID)
    assert not manager.snapshot(TRADE_ID).pending
    return tuple(deepcopy(journal.writes)), pending


def _saved(writer: WriterConnection, clock: Clock, trade_ref: str) -> bytes | None:
    """Test-only replay of actual Core rows; no materialized state or extra table."""
    audit = AuditLog(writer, clock)
    audit.verify()
    previous: ManagementRecord | None = None
    document: bytes | None = None
    for action, payload in audit.rows_with_prefix("execution.position-management."):
        assert action == MANAGEMENT_STATE_ACTION
        candidate = canonical_bytes(payload)
        record = management_record_from_bytes(candidate)
        if record.trade.trade_ref != trade_ref:
            continue
        assert record.revision == (0 if previous is None else previous.revision + 1)
        assert previous is None or record.trade == previous.trade
        previous, document = record, candidate
    return document


class _CoreOwner:
    """Fixture only: one retained job on the SAME actual Core WriterThread."""

    def __init__(self, writer: WriterThread, clock: Clock) -> None:
        self.writer, self.clock = writer, clock
        self.entered, self.release = threading.Event(), threading.Event()
        self.pause_before_full = self.pause_after_full = False
        self.pause_read = False
        self.deadlines: list[int] = []
        self._job: asyncio.Task[bytes | None] | None = None
        self._key: tuple[object, ...] | None = None

    def _current(self, deadline_ns: int) -> None:
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original journal operation expired")

    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], bytes | None],
        deadline_ns: int,
    ) -> bytes | None:
        self.deadlines.append(deadline_ns)
        if self._job is None:
            self._current(deadline_ns)
            self._key = key
            self._job = asyncio.create_task(self.writer.run(operation))
        elif self._key != key:
            raise RuntimeError("fixture original completion remains uncollected")
        job, captured_key = self._job, self._key
        # An already completed FULL result remains collectable after its horizon.
        remaining = (deadline_ns - self.clock.monotonic_ns()) / NS_PER_S
        if not job.done() and remaining <= 0:
            raise TimeoutError("original journal observation expired")
        try:
            if job.done():
                result = job.result()
            else:
                async with asyncio.timeout(remaining):
                    result = await asyncio.shield(job)
        except (asyncio.CancelledError, TimeoutError):
            raise  # Retain the physical job, original key and result.
        except Exception:
            if self._job is job and self._key == captured_key:
                self._job = self._key = None
            raise
        if self._job is job and self._key == captured_key:
            self._job = self._key = None
        return result

    async def read_state(self, trade_ref: str, *, deadline_ns: int) -> bytes | None:
        def read(writer: WriterConnection) -> bytes | None:
            self._current(deadline_ns)
            if self.pause_read:
                self._pause()
                self._current(deadline_ns)
            return _saved(writer, self.clock, trade_ref)

        return await self._run(("read", trade_ref, deadline_ns), read, deadline_ns)

    def _pause(self) -> None:
        self.entered.set()
        if not self.release.wait(WAIT_S):
            raise TimeoutError("fixture writer pause expired")

    async def write_state(
        self, expected_revision: int | None, document: bytes, *, deadline_ns: int
    ) -> None:
        supplied = management_record_from_bytes(document)

        def write(writer: WriterConnection) -> None:
            require_full(writer)
            self._current(deadline_ns)
            with writer.transaction():
                saved = _saved(writer, self.clock, supplied.trade.trade_ref)
                previous = None if saved is None else management_record_from_bytes(saved)
                actual = None if previous is None else previous.revision
                if actual != expected_revision:
                    raise ManagementJournalConflictError("actual Core journal revision changed")
                if previous is not None and previous.trade != supplied.trade:
                    raise ValueError("frozen normal-entry trade changed")
                if self.pause_before_full:
                    self._pause()
                self._current(deadline_ns)
                AuditLog(writer, self.clock).append_pending(
                    MANAGEMENT_STATE_ACTION,
                    loads_strict(document),
                    AuditContext("SYSTEM", "test.position-management", supplied.trade.entry.book),
                )
            if self.pause_after_full:
                self._pause()

        await self._run(("write", expected_revision, document, deadline_ns), write, deadline_ns)

    async def close(self) -> None:
        self.release.set()
        try:
            if self._job is not None:
                await asyncio.shield(self._job)
        finally:
            await asyncio.to_thread(self.writer.close)


async def _core(
    directory: Path, *, clock: Clock | None = None
) -> tuple[NativeManagementJournal, _CoreOwner]:
    clock = SystemClock() if clock is None else clock
    writer = await asyncio.to_thread(
        WriterThread,
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        clock,
    )
    owner = _CoreOwner(writer, clock)
    return NativeManagementJournal(owner), owner


def _deadline(owner: _CoreOwner) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


class _KnownEntryPort:
    """Declared Risk/execution fixture; reads actual FULL state before each submit.

    Its venue-effect book is SYNTHETIC and survives only this test's manager/Core
    restart. It establishes neither a real Risk verdict nor production E2 recovery.
    """

    def __init__(self, journal: NativeManagementJournal, deadline_ns: int) -> None:
        self.journal, self.deadline_ns = journal, deadline_ns
        self.position = _reduction_trade().profile.quantity
        self.lose_reduce = False
        self.submits: list[ManagementRequest] = []
        self.queries: list[str] = []
        self.status_commands: list[ManagementRequest] = []
        self.refired: list[str] = []
        self.book: dict[str, ExecutionProgress] = {}

    async def _record(self) -> ManagementRecord:
        saved = await self.journal.load_async(TRADE_ID, deadline_ns=self.deadline_ns)
        assert saved is not None
        return saved

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        saved = await self._record()
        assert intent.intent_id in {item.command.intent.intent_id for item in saved.pending}
        verdict = make_verdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=IntentEffect.RISK_REDUCING,
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            reservation_id=None,
        )
        return GateAnswer(verdict=verdict, approval=None)

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        return await self.evaluate(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        assert prior.verdict.intent_id == intent.intent_id
        return await self.evaluate(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        return FeasibilityAnswer.of((await self.evaluate(intent)).verdict)

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        saved = await self._record()
        pending = next(
            item
            for item in saved.pending
            if item.command.intent.intent_id == command.intent.intent_id
        )
        assert pending.command == command
        assert command.state_ver == saved.state.state_ver
        assert answer.verdict.intent_id == command.intent.intent_id
        assert command.step.action in {TIGHTEN_STOP, REDUCE}
        self.submits.append(command)
        intent_id = command.intent.intent_id
        if intent_id in self.book:
            self.refired.append(intent_id)
            return self.book[intent_id]
        filled = Decimal(0)
        if command.step.action is REDUCE:
            assert command.step.quantity is not None
            assert command.step.quantity <= self.position
            filled = command.step.quantity
            self.position -= filled
        outcome = ExecutionProgress(
            intent_id=intent_id,
            sequence=0,
            state=DispatchState.COMPLETED,
            cumulative_filled=filled,
            confirmed_stop=command.step.stop if command.step.action is TIGHTEN_STOP else None,
        )
        self.book[intent_id] = outcome
        if command.step.action is REDUCE and self.lose_reduce:
            self.lose_reduce = False
            raise _TransportError(dispatched=True)
        return outcome

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        self.queries.append(intent_id)
        self.status_commands.append(command)
        found = self.book.get(intent_id)
        if found is None:
            return ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)
        return replace(found, sequence=1)


def _manager(journal: NativeManagementJournal, port: _KnownEntryPort) -> PositionManager:
    return PositionManager(
        clock=_Clock(), risk=port, execution=port, journal=journal, stop_interval_ns=INTERVAL_NS
    )


def test_normal_codec_retains_supplied_profile_pending_and_completed_results() -> None:
    assert MANAGEMENT_STATE_ACTION == "execution.position-management.state.v1"
    history, pending = asyncio.run(_history())
    for record in (history[0], pending, history[-1]):
        document = management_record_bytes(record)
        restored = management_record_from_bytes(document)
        assert restored == record
        assert restored is not record
        assert restored.trade == _reduction_trade()
        assert management_record_bytes(restored) == document
        assert b'"v":1' in document


def test_legacy_none_horizon_keeps_exact_old_journal_wire() -> None:
    """Only the new absent horizon is omitted; the old wire's other nulls remain."""
    history, pending = asyncio.run(_history())
    for record in (history[0], pending):
        # Build the previous wire independently of the versioned codec: the
        # actual old record shape, with ONLY the new command field removed.
        legacy = TypeAdapter(ManagementRecord).dump_python(record, mode="json")
        for item in legacy["pending"]:
            assert item["command"].pop("operation_horizon", None) is None
        old_document = canonical_bytes({"v": 1, "record": legacy})
        assert management_record_bytes(record) == old_document
        restored = management_record_from_bytes(old_document)
        assert restored == record
        assert all(item.command.operation_horizon is None for item in restored.pending)
        if record.pending:
            (saved,) = legacy["pending"]
            assert saved["command"]["step"]["stop"] is None
            assert saved["command"]["step"]["activate_price"] is None
            assert saved["command"]["step"]["callback_rate"] is None
        else:
            assert legacy["decision"] is None
            assert legacy["last_stop_move_ns"] is None


@pytest.mark.parametrize(
    "fault", ["duplicate", "version_bool", "revision_text", "money_number", "extra"]
)
def test_external_journal_wire_refuses_ambiguous_or_coerced_fields(fault: str) -> None:
    history, _ = asyncio.run(_history())
    document = management_record_bytes(history[0])
    wire = json.loads(document)
    if fault == "duplicate":
        document = b'{"v":1,' + document[1:]
    else:
        if fault == "version_bool":
            wire["v"] = True
        elif fault == "revision_text":
            wire["record"]["revision"] = "0"
        elif fault == "money_number":
            wire["record"]["trade"]["profile"]["entry_price"] = 100
        else:
            wire["record"]["trade"]["profile"]["unknown_field"] = "refuse"
        document = canonical_bytes(wire)
    with pytest.raises(ManagementJournalWireError):
        management_record_from_bytes(document)


def test_same_core_full_cas_and_reopen_restore_exact_supplied_normal_states(tmp_path: Path) -> None:
    async def scenario() -> None:
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        try:
            for record in history:
                await journal.commit_async(
                    None if record.revision == 0 else record.revision - 1,
                    record,
                    deadline_ns=_deadline(owner),
                )
            before = await owner.writer.run(lambda writer: AuditLog(writer, owner.clock).head())
            with pytest.raises(ManagementJournalConflictError):
                await journal.commit_async(0, history[1], deadline_ns=_deadline(owner))
            after = await owner.writer.run(lambda writer: AuditLog(writer, owner.clock).verify())
            assert after == before
        finally:
            await owner.close()
        reopened, current = await _core(tmp_path)
        try:
            restored = await reopened.load_async(TRADE_ID, deadline_ns=_deadline(current))
            assert restored == history[-1]
            assert restored is not None
            assert not restored.pending
            assert restored.completed_ids == history[-1].completed_ids
        finally:
            await current.close()

    asyncio.run(scenario())


def test_manager_async_journal_requires_original_bound_and_async_snapshot(tmp_path: Path) -> None:
    async def scenario() -> None:
        journal, owner = await _core(tmp_path)
        deadline = _deadline(owner)
        port = _KnownEntryPort(journal, deadline)
        manager = _manager(journal, port)
        try:
            with pytest.raises(ValueError, match="requires original journal_deadline_ns"):
                await manager.open(_reduction_trade())
            assert owner.deadlines == []
            with pytest.raises(TypeError, match="requires snapshot_async"):
                manager.snapshot(TRADE_ID)
            opened = await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
            current = await manager.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            assert current == opened
            assert current.trade == _reduction_trade()
            assert current.revision == 0
            assert owner.deadlines
            assert set(owner.deadlines) == {deadline}
        finally:
            await owner.close()

    asyncio.run(scenario())


def test_manager_lost_response_reopens_same_core_and_reads_pending_before_retry(
    tmp_path: Path,
) -> None:
    """Actual manager/journal/Core restart; Risk and venue effects remain declared fixtures."""

    async def scenario() -> None:
        journal, owner = await _core(tmp_path)
        deadline = _deadline(owner)
        port = _KnownEntryPort(journal, deadline)
        manager = _manager(journal, port)
        try:
            await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
            port.lose_reduce = True
            with pytest.raises(_TransportError):
                await manager.handle(_decided(0, "102.5", 0), journal_deadline_ns=deadline)
            stranded = await manager.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            (pending,) = stranded.pending
            assert _management_command(pending).step.action is REDUCE
            assert pending.state is DispatchState.PREPARED
            assert stranded.completed_ids
            assert stranded.state.quantity == Decimal(10)
            assert port.position == Decimal(7)
            assert len(port.submits) == 2
        finally:
            await owner.close()

        reopened, current = await _core(tmp_path)
        deadline = _deadline(current)
        port.journal, port.deadline_ns = reopened, deadline
        resumed = _manager(reopened, port)
        try:
            restored = await resumed.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            assert restored == stranded
            result = await resumed.recover(TRADE_ID, journal_deadline_ns=deadline)
            assert port.queries == [pending.command.intent.intent_id]
            assert port.status_commands == [pending.command]
            assert pending.command.operation_horizon is None
            assert len(port.submits) == 2
            assert not port.refired
            assert not result.pending
            assert result.completed_ids == (
                *stranded.completed_ids,
                pending.command.intent.intent_id,
            )
            assert result.state.quantity == Decimal(7)
            assert result.state.stop == Decimal("100.27")
            assert result.trade == _reduction_trade()
            assert await reopened.load_async(TRADE_ID, deadline_ns=deadline) == result
            await current.writer.run(lambda writer: AuditLog(writer, current.clock).verify())
        finally:
            await current.close()

    asyncio.run(scenario())


def test_original_horizon_survives_full_requeue_and_reopened_status_without_registry(
    tmp_path: Path,
) -> None:
    """Caller-supplied metadata survives; these declared fixtures grant no send authority."""

    async def scenario() -> None:
        journal, owner = await _core(tmp_path)
        deadline = _deadline(owner)
        issued_mono_ns = owner.clock.monotonic_ns()
        operation_horizon = ManagementOperationHorizonV1(
            original_request_ref="core:original-management-call",
            issued_utc_ns=_Clock().now,
            deadline_utc_ns=_Clock().now + NS_PER_S,
            issued_mono_ns=issued_mono_ns,
            deadline_mono_ns=issued_mono_ns + NS_PER_S,
            boot_id="00000000-0000-0000-0000-000000000123",
            time_namespace="kernel-global",
        )
        event = _decided(0, "102.5", 0)
        assert operation_horizon.original_request_ref != event.event_ref
        port = _KnownEntryPort(journal, deadline)
        manager = _manager(journal, port)
        try:
            # Supply the original Core metadata before the first manager I/O.
            await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
            port.lose_reduce = True
            with pytest.raises(_TransportError):
                await manager.handle(
                    event, operation_horizon=operation_horizon, journal_deadline_ns=deadline
                )
            stranded = await manager.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            (saved,) = stranded.pending
            states = await owner.writer.run(
                lambda writer: [
                    management_record_from_bytes(canonical_bytes(payload))
                    for action, payload in AuditLog(writer, owner.clock).rows_with_prefix(
                        "execution.position-management."
                    )
                    if action == MANAGEMENT_STATE_ACTION
                ]
            )
            commands = {
                item.command.intent.intent_id: _management_command(item)
                for state in states
                for item in state.pending
            }
            reductions = [command for command in commands.values() if command.step.action is REDUCE]
            original, successor = reductions
            assert original.intent.intent_id != successor.intent.intent_id
            assert successor == saved.command
            assert successor.event_ref == original.event_ref == event.event_ref
            assert successor.decision_step == original.decision_step
            assert all(
                command.operation_horizon == operation_horizon for command in commands.values()
            )
        finally:
            await owner.close()

        reopened, current = await _core(tmp_path)
        deadline = _deadline(current)
        status_port = _KnownEntryPort(reopened, deadline)
        # This is only the synthetic venue's effect book, without the old
        # manager, submitted-command list or a command/horizon registry.
        status_port.book = dict(port.book)
        status_port.position = port.position
        resumed = _manager(reopened, status_port)
        try:
            restored = await resumed.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            assert restored == stranded
            assert restored.pending[0].command.operation_horizon == operation_horizon
            result = await resumed.recover(TRADE_ID, journal_deadline_ns=deadline)
            assert status_port.status_commands == [saved.command]
            assert status_port.queries == [saved.command.intent.intent_id]
            assert not status_port.submits
            assert not result.pending
            assert result.state.quantity == Decimal(7)
            assert result.trade == _reduction_trade()
        finally:
            await current.close()

    asyncio.run(scenario())


def test_manager_recover_retains_collected_full_result_at_original_journal_deadline(
    tmp_path: Path,
) -> None:
    """Real FULL finishes before its reply; an expired follow-up read cannot erase that result."""

    async def scenario() -> None:
        clock = ManualClock(start_utc_ns=_Clock().now)
        journal, owner = await _core(tmp_path, clock=clock)
        deadline = _deadline(owner)
        port = _KnownEntryPort(journal, deadline)
        manager = _manager(journal, port)
        recovering: asyncio.Task[ManagementRecord] | None = None
        try:
            await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
            port.lose_reduce = True
            with pytest.raises(_TransportError):
                await manager.handle(_decided(0, "102.5", 0), journal_deadline_ns=deadline)
            stranded = await manager.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            (pending,) = stranded.pending
            assert _management_command(pending).step.action is REDUCE
            assert pending.command.intent.intent_id in port.book
            original_submits = tuple(port.submits)
            owner.pause_after_full = True
            recovering = asyncio.create_task(
                manager.recover(TRADE_ID, journal_deadline_ns=deadline)
            )
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            assert not recovering.done()
            original_key = owner._key
            assert original_key is not None
            document = original_key[2]
            assert type(document) is bytes
            committed = management_record_from_bytes(document)
            assert committed.revision == stranded.revision + 1
            assert not committed.pending
            assert committed.state.quantity == Decimal(7)
            calls_at_full = len(owner.deadlines)
            # The actual transaction has exited before this Writer pause. The
            # asyncio observation timeout still has its original functional wall
            # budget; advance only the injected native DB clock, then release.
            clock.advance_ns(deadline - clock.monotonic_ns())
            assert clock.monotonic_ns() == deadline
            owner.release.set()
            result = await recovering
            assert result == committed
            assert len(owner.deadlines) == calls_at_full, "recover read again after its final FULL"
            assert set(owner.deadlines) == {deadline}
            assert tuple(port.submits) == original_submits
            assert port.queries == [pending.command.intent.intent_id]
            assert owner._job is None
            actual = await owner.writer.run(lambda writer: _saved(writer, clock, TRADE_ID))
            assert actual == document
        finally:
            owner.release.set()
            if recovering is not None:
                await asyncio.gather(recovering, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())


class _PauseAfterRead:
    """Fixture suspension after a real Writer read releases its physical owner."""

    def __init__(self, original: _CoreOwner) -> None:
        self.original = original
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.pause_once = True

    async def read_state(self, trade_ref: str, *, deadline_ns: int) -> bytes | None:
        document = await self.original.read_state(trade_ref, deadline_ns=deadline_ns)
        if self.pause_once:
            self.pause_once = False
            self.entered.set()
            remaining = (deadline_ns - self.original.clock.monotonic_ns()) / NS_PER_S
            async with asyncio.timeout(remaining):
                await self.release.wait()
            self.original._current(deadline_ns)
        return document

    async def write_state(
        self, expected_revision: int | None, document: bytes, *, deadline_ns: int
    ) -> None:
        await self.original.write_state(expected_revision, document, deadline_ns=deadline_ns)


def test_manager_stale_read_cannot_overwrite_a_real_concurrent_fill_commit(tmp_path: Path) -> None:
    async def scenario() -> None:
        journal, owner = await _core(tmp_path)
        deadline = _deadline(owner)
        port = _KnownEntryPort(journal, deadline)
        current = _manager(journal, port)
        suspended_owner = _PauseAfterRead(owner)
        suspended = _manager(NativeManagementJournal(suspended_owner), port)
        handle: asyncio.Task[ManagementRecord] | None = None
        try:
            await current.open(_reduction_trade(), journal_deadline_ns=deadline)
            handle = asyncio.create_task(
                suspended.handle(_decided(0, "102.5", 0), journal_deadline_ns=deadline)
            )
            async with asyncio.timeout(WAIT_S):
                await suspended_owner.entered.wait()
            assert not handle.done()
            filled = await current.filled(
                TRADE_ID,
                sequence=1,
                event_ref="actual-journal:concurrent-fill",
                quantity=Decimal(1),
                journal_deadline_ns=deadline,
            )
            suspended_owner.release.set()
            with pytest.raises(ManagementJournalConflictError):
                await handle
            restored = await current.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            assert restored == filled
            assert restored.state.quantity == Decimal(9)
            assert restored.state.state_ver == 1
            assert restored.event_sequence == 1
            assert not restored.pending
            assert not port.submits
        finally:
            suspended_owner.release.set()
            if handle is not None:
                await asyncio.gather(handle, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("during_read", [False, True])
def test_cancelled_manager_open_retains_original_real_writer_result(
    tmp_path: Path, during_read: bool
) -> None:
    """A direct retry cannot drain another key's retained FULL as a new read.

    Explicit original-owner collection below is fixture lifecycle work. The
    production service must retain/shield the logical manager operation; this
    caller control does not establish that composition or add another queue.
    """

    async def scenario() -> None:
        journal, owner = await _core(tmp_path)
        deadline = _deadline(owner)
        port = _KnownEntryPort(journal, deadline)
        manager = _manager(journal, port)
        owner.pause_read, owner.pause_after_full = during_read, not during_read
        opening = asyncio.create_task(
            manager.open(_reduction_trade(), journal_deadline_ns=deadline)
        )
        try:
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            assert not opening.done(), "Core blocked until its actual journal Writer returned"
            opening.cancel()
            with pytest.raises(asyncio.CancelledError):
                await opening
            assert owner._job is not None
            assert not owner._job.done()
            original_job = owner._job
            original_key = owner._key
            if not during_read:
                with pytest.raises(RuntimeError, match="original completion remains uncollected"):
                    await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
                assert owner._job is original_job
                assert owner._key == original_key
                assert not original_job.done()
            owner.release.set()
            if during_read:
                assert await journal.load_async(TRADE_ID, deadline_ns=deadline) is None
            else:
                assert original_key is not None
                document = original_key[2]
                assert type(document) is bytes
                supplied = management_record_from_bytes(document)
                await journal.commit_async(None, supplied, deadline_ns=deadline)
            owner.pause_read = owner.pause_after_full = False
            opened = await manager.open(_reduction_trade(), journal_deadline_ns=deadline)
            restored = await manager.snapshot_async(TRADE_ID, journal_deadline_ns=deadline)
            assert restored == opened
            assert restored.trade == _reduction_trade()
            assert restored.revision == 0
            assert owner.deadlines
            assert set(owner.deadlines) == {deadline}
            rows = await owner.writer.run(
                lambda writer: AuditLog(writer, owner.clock).rows_with_prefix(
                    "execution.position-management."
                )
            )
            assert [action for action, _ in rows] == [MANAGEMENT_STATE_ACTION]
        finally:
            owner.release.set()
            await asyncio.gather(opening, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("after_full", [False, True])
def test_paused_real_writer_keeps_core_responsive_and_cancelled_commit_owned(
    tmp_path: Path, after_full: bool
) -> None:
    async def scenario() -> None:
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        owner.pause_before_full, owner.pause_after_full = not after_full, after_full
        deadline = _deadline(owner)
        commit = asyncio.create_task(journal.commit_async(None, history[0], deadline_ns=deadline))
        try:
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            # This is reached while the actual Writer job remains paused.
            assert not commit.done(), "Core blocked until the actual Writer returned"
            commit.cancel()
            with pytest.raises(asyncio.CancelledError):
                await commit
            assert owner._job is not None
            assert not owner._job.done()
            owner.release.set()
            await journal.commit_async(None, history[0], deadline_ns=deadline)
            assert owner.deadlines == [deadline, deadline]
            restored = await journal.load_async(TRADE_ID, deadline_ns=deadline)
            assert restored == history[0]
            count = await owner.writer.run(
                lambda writer: len(
                    [
                        payload
                        for action, payload in AuditLog(writer, owner.clock).rows_with_prefix(
                            "execution.position-management."
                        )
                        if action == MANAGEMENT_STATE_ACTION
                    ]
                )
            )
            assert count == 1
        finally:
            owner.release.set()
            await asyncio.gather(commit, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("old_fails", [False, True])
def test_late_second_observer_cannot_release_a_new_paused_writer_job(  # noqa: PLR0915 -- Keep the complete two-observer/next-physical-job chronology together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old_fails: bool
) -> None:
    """A/B collect one real job; A admits C before B observes the old result.

    The first registered observer continues directly into C before the second
    observer resumes. The independent read must refuse while C's real Writer is
    paused, proving its physical ownership survived B's success/error cleanup.
    """

    async def scenario() -> None:  # noqa: PLR0915 -- One causally ordered Writer completion, two observers and its successor.
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        owner.pause_before_full = True
        pause = owner._pause
        fail_next = old_fails

        def paused_writer() -> None:
            nonlocal fail_next
            pause()
            if fail_next:
                fail_next = False
                raise OSError("fixture old Writer outcome")

        monkeypatch.setattr(owner, "_pause", paused_writer)
        deadline = _deadline(owner)
        order: list[str] = []
        second_started, read_started = asyncio.Event(), asyncio.Event()
        successor = history[0] if old_fails else history[1]

        async def collect_old() -> None:
            if old_fails:
                with pytest.raises(OSError, match="fixture old Writer outcome"):
                    await journal.commit_async(None, history[0], deadline_ns=deadline)
            else:
                await journal.commit_async(None, history[0], deadline_ns=deadline)

        async def first_observer() -> None:
            await collect_old()
            order.append("A collected old")
            owner.entered.clear()
            owner.release.clear()
            order.append("A started C")
            await journal.commit_async(None if old_fails else 0, successor, deadline_ns=deadline)

        async def second_observer() -> None:
            second_started.set()
            await collect_old()
            order.append("B collected old")

        async def different_read() -> ManagementRecord | None:
            read_started.set()
            return await journal.load_async(TRADE_ID, deadline_ns=deadline)

        observers: list[asyncio.Task[object]] = []
        first = asyncio.create_task(first_observer())
        observers.append(first)
        try:
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            second = asyncio.create_task(second_observer())
            observers.append(second)
            await second_started.wait()
            # Both observers now await the same paused physical job, in A/B order.
            owner.release.set()
            await second
            assert order == ["A collected old", "A started C", "B collected old"]
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            assert not first.done()
            independent = asyncio.create_task(different_read())
            observers.append(independent)
            await read_started.wait()
            assert independent.done(), "late old observer released the still-paused C job"
            with pytest.raises(RuntimeError, match="original completion remains uncollected"):
                await independent
            owner.release.set()
            await first
            restored = await journal.load_async(TRADE_ID, deadline_ns=deadline)
            assert restored == successor
            count = await owner.writer.run(
                lambda writer: len(
                    [
                        payload
                        for action, payload in AuditLog(writer, owner.clock).rows_with_prefix(
                            "execution.position-management."
                        )
                        if action == MANAGEMENT_STATE_ACTION
                    ]
                )
            )
            assert count == (1 if old_fails else 2)
        finally:
            owner.release.set()
            await asyncio.gather(*observers, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())
