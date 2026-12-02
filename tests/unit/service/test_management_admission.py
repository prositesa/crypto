"""Actual Core Writer admission and governing-write interleavings.

Trade, Risk and execution values use the existing declared manager DATA fixture.
No PAPER effect, native provider, financial acceptance or NOT_SENT is inferred.
The same actual manager/Writer, original horizon and retained tasks do run.
"""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.position import test_native_journal as journal_cases
from tests.unit.position.test_manager_recover import _decided, _reduction_trade
from tests.unit.position.test_manager_runtime import INTERVAL_NS, _Clock
from tests.unit.risk.support import TRADE_ID
from tests.unit.service.test_management_runtime import (
    WAIT_NS,
    WAIT_S,
    _MeasuredIdentity,
    _rows,
    _runtime,
)
from trader.positions.manager import ExecutionAvailability, ExecutionProgress
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    NativeManagementJournal,
    management_record_bytes,
)
from trader.store.audit_db import AuditContext, AuditLog
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.management_runtime import (
    NativeManagementAdmission,
    NativeManagementJournalOwner,
    NativeManagementRuntime,
    management_record_ref,
)
from trader_domain.clock import ManualClock
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.positions.manager import ManagementRecord
    from trader.store.writer_thread import WriterThread
    from trader_domain.management_command import ManagementRequest
    from trader_domain.risk_ports import GateAnswer


class _AttemptDoneError(RuntimeError):
    """Declared execution failure; the real manager retains its pending command."""


class _AdmissionPort(journal_cases._KnownEntryPort):
    def __init__(self, owner: NativeManagementJournalOwner) -> None:
        super().__init__(NativeManagementJournal(owner), 2 * WAIT_NS)
        self.owner = owner
        self.runtime: NativeManagementRuntime | None = None
        self.admission: NativeManagementAdmission | None = None
        self.caller: asyncio.Task[object] | None = None
        self.command: ManagementRequest | None = None
        self.observer: asyncio.Task[ManagementRecord] | None = None
        self.ready, self.resume = asyncio.Event(), asyncio.Event()
        self.release_on_exit = True

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        runtime = self.runtime
        assert runtime is not None
        assert answer.verdict.intent_id == command.intent.intent_id
        parent = runtime.original_financial_task()

        async def child() -> ExecutionProgress:
            caller = asyncio.current_task()
            assert caller is not None
            self.caller, self.command = caller, command
            head, _document = await self.owner.capture_pending(
                command, journal_deadline_ns=self.deadline_ns
            )
            self.admission = await self.owner.admit_pending(
                command,
                management_record_ref(head),
                runtime=runtime,
                financial_task=parent,
                journal_deadline_ns=self.deadline_ns,
            )
            self.ready.set()
            try:
                await self.resume.wait()
                raise _AttemptDoneError("declared original execution remains unconfirmed")
            finally:
                if self.release_on_exit:
                    self.admission.release()

        retained = asyncio.create_task(child())
        return await asyncio.shield(retained)


@asynccontextmanager
async def _attempt(
    directory: Path,
) -> AsyncIterator[
    tuple[
        NativeManagementJournalOwner,
        WriterThread,
        ManualClock,
        NativeManagementRuntime,
        _AdmissionPort,
    ]
]:
    clock = ManualClock(1_700_000_000_000_000_000)
    async with _runtime(directory, clock, identity_factory=_MeasuredIdentity) as (
        owner,
        _store,
        writer,
    ):
        port = _AdmissionPort(owner)
        runtime = NativeManagementRuntime(
            journal_owner=owner,
            clock=_Clock(),
            risk=port,
            execution=port,
            stop_interval_ns=INTERVAL_NS,
        )
        port.runtime = runtime
        await runtime.open(_reduction_trade(), journal_deadline_ns=2 * WAIT_NS)
        actual = await writer.run(lambda _handle: _CoreContextIdentityReader().measure())
        horizon = ManagementOperationHorizonV1(
            original_request_ref="core.p11.admission-original",
            issued_utc_ns=clock.now_utc_ns(),
            deadline_utc_ns=clock.now_utc_ns() + WAIT_NS,
            issued_mono_ns=clock.monotonic_ns(),
            deadline_mono_ns=WAIT_NS,
            boot_id=actual.boot_id,
            time_namespace=actual.time_namespace,
        )
        deciding = asyncio.create_task(
            runtime.handle(
                _decided(0, "102.5", 0),
                journal_deadline_ns=2 * WAIT_NS,
                operation_horizon=horizon,
            )
        )
        port.observer = deciding
        ready = asyncio.create_task(port.ready.wait())
        try:
            done, _pending = await asyncio.wait(
                (deciding, ready), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            if deciding in done:
                await deciding  # Surface a real setup error rather than a wait timeout.
            assert ready in done
            await ready
            yield owner, writer, clock, runtime, port
        finally:
            port.resume.set()
            if not ready.done():
                ready.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await ready
            try:
                with pytest.raises(_AttemptDoneError):
                    await deciding
            finally:
                if port.admission is not None:
                    port.admission.release()
                await runtime.close()


def _issued(port: _AdmissionPort) -> tuple[NativeManagementAdmission, asyncio.Task[object]]:
    assert port.admission is not None
    assert port.caller is not None
    return port.admission, port.caller


def test_actual_admission_is_pure_off_loop_and_binds_one_existing_child(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, writer, clock, runtime, port):
            admission, caller = _issued(port)
            rows = await _rows(writer, clock)
            assert owner._admission is admission
            operation = object()  # Explicit physical-operation identity DATA, not a PAPER grant.
            await asyncio.to_thread(admission.require_current, caller=caller)
            await asyncio.to_thread(admission.claim, operation, caller=caller)
            await asyncio.to_thread(admission.claim, operation, caller=caller)
            with pytest.raises(ManagementJournalConflictError, match="ALREADY_CLAIMED"):
                await asyncio.to_thread(admission.claim, object(), caller=caller)
            foreign = asyncio.current_task()
            assert foreign is not None
            assert foreign is not caller
            with pytest.raises(ManagementJournalConflictError, match="ADMISSION_UNAVAILABLE"):
                await asyncio.to_thread(admission.require_current, caller=foreign)
            with pytest.raises(RuntimeError, match="ORIGINAL_CALL_CONTEXT"):
                runtime.original_financial_task()
            assert await _rows(writer, clock) == rows

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "fact",
    [
        "version",
        "quantity",
        "stop",
        "tp",
        "trail",
        "deadline",
        "closed",
        "wind_down",
        "availability",
        "command",
        "completed",
    ],
)
def test_actual_governing_full_revokes_before_a_new_claim(tmp_path: Path, fact: str) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, _writer, _clock, _runtime, port):
            admission, caller = _issued(port)
            record = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert record is not None
            state = record.state
            if fact == "version":
                state = replace(state, state_ver=state.state_ver + 1)
            elif fact == "quantity":
                state = replace(state, quantity=state.quantity - Decimal(1))
            elif fact == "stop":
                state = replace(state, stop=state.stop + Decimal(1))
            elif fact == "tp":
                state = replace(state, tp_filled=state.tp_filled + 1)
            elif fact == "trail":
                state = replace(state, exchange_trail_placed=True)
            elif fact == "deadline":
                state = replace(state, hard_deadline_ns=state.hard_deadline_ns - 1)
            pending, completed = record.pending, record.completed_ids
            assert port.command is not None
            target = next(
                item
                for item in pending
                if item.command.intent.intent_id == port.command.intent.intent_id
            )
            if fact == "command":
                changed_command = replace(
                    target.command, decision_step=target.command.decision_step + 1
                )
                pending = tuple(
                    replace(item, command=changed_command) if item is target else item
                    for item in pending
                )
            elif fact == "completed":
                completed = (*completed, target.command.intent.intent_id)
                pending = tuple(item for item in pending if item is not target)
            changed = replace(
                record,
                revision=record.revision + 1,
                state=state,
                pending=pending,
                completed_ids=completed,
                closed=fact == "closed",
                wind_down=fact == "wind_down",
                availability=ExecutionAvailability.FROZEN
                if fact == "availability"
                else record.availability,
            )
            await owner.write_state(
                record.revision, management_record_bytes(changed), deadline_ns=2 * WAIT_NS
            )
            with pytest.raises(ManagementJournalConflictError, match="ADMISSION_UNAVAILABLE"):
                await asyncio.to_thread(admission.claim, object(), caller=caller)

    asyncio.run(scenario())


def test_mark_and_unrelated_audit_do_not_revoke_actual_admission(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, writer, clock, _runtime, port):
            admission, caller = _issued(port)
            record = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert record is not None
            changed = replace(
                record,
                revision=record.revision + 1,
                event_sequence=record.event_sequence + 1,
                event_ref="mark:actual-new-extremes",
                last_clock_ns=record.last_clock_ns + 1,
                state=replace(record.state, best_mark=record.state.best_mark + Decimal(1)),
            )
            await owner.write_state(
                record.revision, management_record_bytes(changed), deadline_ns=2 * WAIT_NS
            )
            await writer.run(
                lambda handle: AuditLog(handle, clock).append(
                    "fixture.unrelated.receipt",
                    {"label": "later"},
                    AuditContext("SYSTEM", "test.admission"),
                )
            )
            await asyncio.to_thread(admission.claim, object(), caller=caller)

    asyncio.run(scenario())


def test_revoke_precedes_full_visibility_and_survives_known_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, _writer, _clock, _runtime, port):
            admission, caller = _issued(port)
            record = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert record is not None
            changed = replace(
                record, revision=record.revision + 1, availability=ExecutionAvailability.FROZEN
            )
            entered, resume = threading.Event(), threading.Event()

            def fail_after_revoke(_actual: AuditLog, *args: object, **_kwargs: object) -> object:
                assert args[0] == MANAGEMENT_STATE_ACTION
                entered.set()
                assert resume.wait(WAIT_S)
                raise OSError("declared actual FULL rollback")

            with monkeypatch.context() as patch:
                patch.setattr(AuditLog, "append_pending", fail_after_revoke)
                updating = asyncio.create_task(
                    owner.write_state(
                        record.revision, management_record_bytes(changed), deadline_ns=2 * WAIT_NS
                    )
                )
                try:
                    assert await asyncio.to_thread(entered.wait, WAIT_S)
                    with pytest.raises(
                        ManagementJournalConflictError, match="ADMISSION_UNAVAILABLE"
                    ):
                        await asyncio.to_thread(admission.claim, object(), caller=caller)
                finally:
                    resume.set()
                with pytest.raises(OSError, match="actual FULL rollback"):
                    await updating
            latest = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert latest == record  # The real transaction rolled back; no fate/ACK was invented.
            with pytest.raises(ManagementJournalConflictError, match="ADMISSION_UNAVAILABLE"):
                admission.require_current(caller=caller)

    asyncio.run(scenario())


def test_original_mono_cap_is_not_renewed_by_utc_steps_or_claim(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, _writer, clock, _runtime, port):
            admission, caller = _issued(port)
            assert port.command is not None
            original = port.command.operation_horizon
            assert original is not None
            clock.step_utc_ns(10 * WAIT_NS)
            admission.require_current(caller=caller)
            clock.step_utc_ns(-20 * WAIT_NS)
            admission.require_current(caller=caller)
            admission.claim(object(), caller=caller)
            clock.advance_ns(WAIT_NS)
            with pytest.raises(ManagementJournalConflictError, match="ORIGINAL_HORIZON"):
                admission.require_current(caller=caller)
            assert port.command.operation_horizon == original
            saved = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert saved is not None
            assert any(item.command == port.command for item in saved.pending)

    asyncio.run(scenario())


def test_claimed_attempt_requires_original_physical_cleanup_without_fate_change(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with _attempt(tmp_path) as (owner, _writer, _clock, runtime, port):
            admission, caller = _issued(port)
            port.release_on_exit = False
            operation = object()  # Declared existing-attempt identity; no physical effect model.
            await asyncio.to_thread(admission.claim, operation, caller=caller)
            observer = port.observer
            assert observer is not None
            port.resume.set()
            with pytest.raises(_AttemptDoneError):
                await observer
            # Loading the actual original row is still independent of admission.
            saved = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert saved is not None
            assert any(item.command == port.command for item in saved.pending)
            await runtime.close()
            assert not owner.release_ready
            with pytest.raises(ManagementJournalConflictError, match="ADMISSION_UNAVAILABLE"):
                admission.require_current(caller=caller)
            admission.release()  # The physical owner's terminal cleanup; no ACK/NOT_SENT write.
            assert owner.release_ready

    asyncio.run(scenario())
