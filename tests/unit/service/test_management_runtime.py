"""Production Core journal owner with actual Writer/FULL and scripted trade DATA.

The supplied known-entry records are existing synthetic manager fixtures. Writer
pauses are test transport/observer controls, never production callbacks or proof
of native PAPER execution, provider access, or phase acceptance.
"""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row, valid_bootstrap
from tests.unit.position import test_native_journal as journal_cases
from tests.unit.position.test_manager_recover import (
    _decided,
    _reduction_trade,
    _TransportError,
)
from tests.unit.position.test_manager_runtime import (
    INTERVAL_NS,
    _Clock,
    _event,
    _management_command,
    _trade,
)
from tests.unit.risk.support import TRADE_ID
from trader.config import build_settings
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
)
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    NativeManagementJournal,
    management_record_bytes,
    management_record_from_bytes,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.management_runtime import (
    NativeManagementJournalOwner,
    NativeManagementRuntime,
    management_record_ref,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from trader.positions.manager import ManagementRecord
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentity, ContextIdentityReader
    from trader_domain.management_command import ManagementRequest
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@asynccontextmanager
async def _runtime(
    directory: Path,
    clock: ManualClock,
    *,
    identity_factory: Callable[[WriterThread], ContextIdentityReader] | None = None,
) -> AsyncIterator[tuple[NativeManagementJournalOwner, ExecutionStoreRuntime, WriterThread]]:
    await asyncio.to_thread(directory.mkdir, mode=0o700, exist_ok=True)
    (key,) = (key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    settings = build_settings(valid_bootstrap(), (row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),))
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    await asyncio.to_thread(
        store.open_writer,
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        wait_for_dead_holder=True,
    )
    snapshot = store.health_snapshot()
    assert snapshot is not None
    writer = snapshot[1]
    owner = NativeManagementJournalOwner(
        settings, store, identity=None if identity_factory is None else identity_factory(writer)
    )
    try:
        yield owner, store, writer
    finally:
        try:
            await owner.close()
        finally:
            await asyncio.to_thread(store.close)


class _Pause:
    """Pause one original Writer callback before work or after its actual FULL."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        writer: WriterThread,
        where: Literal["before", "after"],
        *,
        skip: int = 0,
    ) -> None:
        self.entered, self.release = threading.Event(), threading.Event()
        self.armed = True
        self.skip = skip
        original = WriterThread._work

        def wait() -> None:
            self.entered.set()
            if not self.release.wait(WAIT_S):
                raise TimeoutError("functional Writer pause was not released")

        def controlled[T](actual: WriterThread, operation: Callable[[WriterConnection], T]) -> T:
            pause = actual is writer and self.armed
            if pause and self.skip:
                self.skip -= 1
                pause = False
            if pause:
                self.armed = False
            if pause and where == "before":
                wait()
            result = original(actual, operation)
            if pause and where == "after":
                wait()
            return result

        monkeypatch.setattr(WriterThread, "_work", controlled)

    async def started(self) -> None:
        assert await asyncio.to_thread(self.entered.wait, WAIT_S)


async def _rows(writer: WriterThread, clock: ManualClock) -> tuple[tuple[str, object], ...]:
    return await writer.run(
        lambda handle: AuditLog(handle, clock).rows_with_prefix("execution.position-management.")
    )


def test_same_core_full_cas_frozen_trade_and_restart(tmp_path: Path) -> None:
    async def scenario() -> None:
        history, _pending = await journal_cases._history()
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, store, writer):
            journal = NativeManagementJournal(owner)
            assert await journal.load_async(TRADE_ID, deadline_ns=WAIT_NS) is None
            for record in history:
                await journal.commit_async(
                    None if record.revision == 0 else record.revision - 1,
                    record,
                    deadline_ns=WAIT_NS,
                )
            before = await writer.run(lambda handle: AuditLog(handle, clock).verify())
            with pytest.raises(ManagementJournalConflictError):
                await owner.write_state(
                    None, management_record_bytes(history[0]), deadline_ns=WAIT_NS
                )
            latest = history[-1]
            changed = replace(
                latest,
                revision=latest.revision + 1,
                trade=replace(latest.trade, fill_ns=latest.trade.fill_ns + 1),
            )
            with pytest.raises(ValueError, match="frozen normal-entry trade changed"):
                await owner.write_state(
                    latest.revision, management_record_bytes(changed), deadline_ns=WAIT_NS
                )
            assert await writer.run(lambda handle: AuditLog(handle, clock).verify()) == before
            assert len(await _rows(writer, clock)) == len(history)
            await owner.close()
            assert owner.release_ready
            assert not writer.closed
            assert store.health_snapshot() is not None
            assert await writer.run(lambda _handle: "borrowed writer still usable") == (
                "borrowed writer still usable"
            )
        async with _runtime(tmp_path, clock) as (owner, _store, _writer):
            restored = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=WAIT_NS
            )
            assert restored == history[-1]
            assert restored is not history[-1]

    asyncio.run(scenario())


@pytest.mark.parametrize("where", ["before", "after"])
def test_cancelled_observer_keeps_full_and_original_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: Literal["before", "after"]
) -> None:
    async def scenario() -> None:
        history, _pending = await journal_cases._history()
        document = management_record_bytes(history[0])
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            pause = _Pause(monkeypatch, writer, where)
            observer = asyncio.create_task(owner.write_state(None, document, deadline_ns=WAIT_NS))
            try:
                await pause.started()
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                retained_before_release = owner.uncollected
                assert retained_before_release
                assert owner.pending
                with pytest.raises(RuntimeError, match="COMPLETION_UNCOLLECTED"):
                    await owner.read_state(TRADE_ID, deadline_ns=WAIT_NS)
                clock.advance_ns(WAIT_NS + 1)
                with pytest.raises(TimeoutError, match="OBSERVATION_EXPIRED"):
                    await owner.write_state(None, document, deadline_ns=WAIT_NS)
                retained_after_timeout = owner.uncollected
                assert retained_after_timeout
                original_job = owner._job
                assert original_job is not None
                pause.release.set()
                # Physical result becomes ready; this does not retire the owner key.
                await asyncio.wait_for(asyncio.shield(original_job), WAIT_S)
                retained_after_full = owner.uncollected
                assert retained_after_full
                await owner.write_state(None, document, deadline_ns=WAIT_NS)
                assert not owner.uncollected
                restored = await owner.read_state(
                    TRADE_ID, deadline_ns=clock.monotonic_ns() + WAIT_NS
                )
                assert restored == document
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                if not observer.done():
                    await observer

    asyncio.run(scenario())


def test_same_operation_observers_share_one_physical_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        history, _pending = await journal_cases._history()
        document = management_record_bytes(history[0])
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            pause = _Pause(monkeypatch, writer, "before")
            first = asyncio.create_task(owner.write_state(None, document, deadline_ns=WAIT_NS))
            second: asyncio.Task[None] | None = None
            try:
                await pause.started()
                retained = owner._job
                second = asyncio.create_task(owner.write_state(None, document, deadline_ns=WAIT_NS))
                # An event-loop turn admits the second observer while native work is paused.
                await asyncio.sleep(0)
                assert owner._job is retained
                assert not second.done()
                pause.release.set()
                await asyncio.gather(first, second)
                assert not owner.uncollected
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                await asyncio.gather(first, *(item for item in (second,) if item is not None))

    asyncio.run(scenario())


class _CallbackError(RuntimeError):
    pass


def test_retained_callback_error_is_visible_and_full_rolls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        history, _pending = await journal_cases._history()
        document = management_record_bytes(history[0])
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            original = AuditLog.append_pending

            def fail_after_insert(self: AuditLog, *args: object, **kwargs: object) -> object:
                if args and args[0] == MANAGEMENT_STATE_ACTION:
                    # The original actual INSERT runs inside the original FULL transaction.
                    result = original(self, *args, **kwargs)  # type: ignore[arg-type]
                    assert result.sequence > 0
                    raise _CallbackError("original callback failure after audit insert")
                return original(self, *args, **kwargs)  # type: ignore[arg-type]

            monkeypatch.setattr(AuditLog, "append_pending", fail_after_insert)
            before = await writer.run(lambda handle: AuditLog(handle, clock).verify())
            with pytest.raises(_CallbackError, match="after audit insert"):
                await owner.write_state(None, document, deadline_ns=WAIT_NS)
            assert not owner.uncollected
            assert await writer.run(lambda handle: AuditLog(handle, clock).verify()) == before
            assert await _rows(writer, clock) == ()
            assert await owner.read_state(TRADE_ID, deadline_ns=WAIT_NS) is None

    asyncio.run(scenario())


def test_cancelled_close_keeps_original_cleanup_and_borrowed_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        history, _pending = await journal_cases._history()
        document = management_record_bytes(history[0])
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, store, writer):
            pause = _Pause(monkeypatch, writer, "before")
            observer = asyncio.create_task(owner.write_state(None, document, deadline_ns=WAIT_NS))
            try:
                await pause.started()
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                closer = asyncio.create_task(owner.close())
                await asyncio.sleep(0)
                cleanup = owner._cleanup
                assert cleanup is not None
                closer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closer
                assert not cleanup.cancelled()
                released_before_native = owner.release_ready
                assert not released_before_native
                with pytest.raises(RuntimeError, match="JOURNAL_CLOSED"):
                    await owner.read_state(TRADE_ID, deadline_ns=WAIT_NS)
                pause.release.set()
                await owner.close()
                assert owner._cleanup is cleanup
                assert owner.release_ready
                assert not writer.closed
                assert store.health_snapshot() is not None
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                if not observer.done():
                    await observer

    asyncio.run(scenario())


def _logical(
    owner: NativeManagementJournalOwner, deadline_ns: int = WAIT_NS
) -> tuple[NativeManagementRuntime, journal_cases._KnownEntryPort]:
    # Risk/venue are declared business DATA fixtures; manager/journal/Writer run.
    port = journal_cases._KnownEntryPort(NativeManagementJournal(owner), deadline_ns)
    runtime = NativeManagementRuntime(
        journal_owner=owner,
        clock=_Clock(),
        risk=port,
        execution=port,
        stop_interval_ns=INTERVAL_NS,
    )
    return runtime, port


def _finished(job: asyncio.Task[object]) -> asyncio.Event:
    event = asyncio.Event()
    job.add_done_callback(lambda _job: event.set())
    return event


def _expire_first_write_observation(
    monkeypatch: pytest.MonkeyPatch,
    owner: NativeManagementJournalOwner,
    clock: ManualClock,
) -> None:
    """Script Core mono crossing the unchanged bound after write admission.

    Initial reads use the functional wait. The actual source's own observation
    check then raises; neither its Writer callback nor its result is replaced.
    No small wall-clock wait or guessed product budget drives this fault.
    """
    original = owner._remaining
    expired = False

    def observe(deadline_ns: int) -> float:
        nonlocal expired
        if not expired and owner._key is not None and owner._key[0] == "write":
            expired = True
            clock.advance_ns(deadline_ns - clock.monotonic_ns())
        return original(deadline_ns)

    monkeypatch.setattr(owner, "_remaining", observe)


@pytest.mark.parametrize("during_read", [False, True])
def test_logical_open_survives_public_cancel_and_collects_original_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, during_read: bool
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, _port = _logical(owner)
            pause = _Pause(
                monkeypatch,
                writer,
                "before" if during_read else "after",
                skip=0 if during_read else 1,
            )
            opening = asyncio.create_task(
                runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
            )
            try:
                await pause.started()
                original = runtime._job
                assert original is not None
                finished = _finished(original)
                opening.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await opening
                assert not original.cancelled()
                assert runtime.pending
                with pytest.raises(RuntimeError, match="RUNTIME_COMPLETION_UNCOLLECTED"):
                    await runtime.recover(TRADE_ID, journal_deadline_ns=WAIT_NS)
                with pytest.raises(RuntimeError, match="OWNED_ELSEWHERE"):
                    await owner.drain_original()
                if not during_read:
                    # FULL is already committed. Its result survives the original DB bound.
                    clock.advance_ns(WAIT_NS)
                pause.release.set()
                await asyncio.wait_for(finished.wait(), WAIT_S)
                assert runtime._job is original
                with pytest.raises(RuntimeError, match="RUNTIME_COMPLETION_UNCOLLECTED"):
                    await runtime.recover(TRADE_ID, journal_deadline_ns=WAIT_NS)
                opened = await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                assert opened.trade == _reduction_trade()
                assert opened.revision == 0
                assert not runtime.uncollected
                fresh_bound = clock.monotonic_ns() + WAIT_NS
                recovered = await runtime.recover(TRADE_ID, journal_deadline_ns=fresh_bound)
                assert recovered == opened
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                await asyncio.gather(opening, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("physical_fails", [False, True])
def test_logical_timeout_drains_original_full_before_fresh_call(  # noqa: PLR0915
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, physical_fails: bool
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep both actual outcomes and recovery in one lifetime.
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, _port = _logical(owner)
            pause = _Pause(monkeypatch, writer, "before", skip=1)
            _expire_first_write_observation(monkeypatch, owner, clock)
            original_append = AuditLog.append_pending
            fail_once = physical_fails

            def append(self: AuditLog, *args: object, **kwargs: object) -> object:
                nonlocal fail_once
                result = original_append(self, *args, **kwargs)  # type: ignore[arg-type]
                if args and args[0] == MANAGEMENT_STATE_ACTION and fail_once:
                    fail_once = False
                    raise _CallbackError("physical original FULL failed after INSERT")
                return result

            monkeypatch.setattr(AuditLog, "append_pending", append)
            opening = asyncio.create_task(
                runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
            )
            try:
                await pause.started()
                original = runtime._job
                assert original is not None
                finished = _finished(original)
                # The manager coroutine has timed out, but the logical Task owns its
                # original callback until that actual callback's outcome is known.
                assert clock.monotonic_ns() == WAIT_NS
                assert runtime.pending
                assert owner.pending
                opening.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await opening
                with pytest.raises(RuntimeError, match="RUNTIME_COMPLETION_UNCOLLECTED"):
                    await runtime.recover(TRADE_ID, journal_deadline_ns=2 * WAIT_NS)
                with pytest.raises(TimeoutError, match="OBSERVATION_EXPIRED"):
                    await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                pause.release.set()
                await asyncio.wait_for(finished.wait(), WAIT_S)
                assert not owner.uncollected
                if physical_fails:
                    with pytest.raises(ExceptionGroup) as failure:
                        await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                    assert len(failure.value.exceptions) == 2
                    assert type(failure.value.exceptions[0]) is TimeoutError
                    assert type(failure.value.exceptions[1]) is _CallbackError
                    assert await _rows(writer, clock) == ()
                    fresh = await runtime.open(_reduction_trade(), journal_deadline_ns=2 * WAIT_NS)
                else:
                    with pytest.raises(TimeoutError, match="OBSERVATION_EXPIRED"):
                        await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                    assert len(await _rows(writer, clock)) == 1
                    fresh = await runtime.recover(TRADE_ID, journal_deadline_ns=2 * WAIT_NS)
                assert fresh.trade == _reduction_trade()
                assert fresh.revision == 0
                assert not runtime.uncollected
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                await asyncio.gather(opening, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


def test_logical_old_observer_does_not_retire_a_later_active_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, _port = _logical(owner)
            pause = _Pause(monkeypatch, writer, "after", skip=1)
            order: list[str] = []
            second_started = asyncio.Event()

            async def first_observer() -> ManagementRecord:
                await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                order.append("A collected original")
                pause.entered.clear()
                pause.release.clear()
                pause.armed = True
                order.append("A started recovery")
                return await runtime.recover(TRADE_ID, journal_deadline_ns=WAIT_NS)

            async def second_observer() -> ManagementRecord:
                second_started.set()
                result = await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                order.append("B collected original")
                return result

            first = asyncio.create_task(first_observer())
            second: asyncio.Task[ManagementRecord] | None = None
            try:
                await pause.started()
                second = asyncio.create_task(second_observer())
                await second_started.wait()
                pause.release.set()
                opened = await second
                assert order == [
                    "A collected original",
                    "A started recovery",
                    "B collected original",
                ]
                await pause.started()
                assert runtime.pending
                with pytest.raises(RuntimeError, match="RUNTIME_COMPLETION_UNCOLLECTED"):
                    await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                pause.release.set()
                assert await first == opened
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                await asyncio.gather(
                    first, *(item for item in (second,) if item is not None), return_exceptions=True
                )
                await runtime.close()

    asyncio.run(scenario())


def test_logical_handle_preserves_original_horizon_and_recovery_status_command(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, port = _logical(owner)
            horizon = ManagementOperationHorizonV1(
                original_request_ref="core.p11.original-call",
                issued_utc_ns=clock.now_utc_ns(),
                deadline_utc_ns=clock.now_utc_ns() + WAIT_NS,
                issued_mono_ns=clock.monotonic_ns(),
                deadline_mono_ns=WAIT_NS,
                boot_id="00000000-0000-0000-0000-000000000001",
                time_namespace="kernel-global",
            )
            try:
                await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                event = _decided(0, "102.5", 0)
                assert horizon.original_request_ref != event.event_ref
                port.lose_reduce = True
                with pytest.raises(_TransportError):
                    await runtime.handle(
                        event, journal_deadline_ns=WAIT_NS, operation_horizon=horizon
                    )
                assert port.submits
                assert all(command.operation_horizon == horizon for command in port.submits)
                saved = tuple(port.submits)
                recovered = await runtime.recover(TRADE_ID, journal_deadline_ns=WAIT_NS)
                assert tuple(port.submits) == saved
                assert port.status_commands
                assert all(command.operation_horizon == horizon for command in port.status_commands)
                assert not recovered.pending
                assert recovered.state.quantity == 7
                assert await _rows(writer, clock)
            finally:
                await runtime.close()

    asyncio.run(scenario())


def test_logical_cancelled_close_waits_manager_then_owner_without_closing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, store, writer):
            runtime, _port = _logical(owner)
            pause = _Pause(monkeypatch, writer, "after", skip=1)
            opening = asyncio.create_task(
                runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
            )
            try:
                await pause.started()
                opening.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await opening
                closer = asyncio.create_task(runtime.close())
                await asyncio.sleep(0)
                retained_cleanup = runtime._cleanup
                assert retained_cleanup is not None
                closer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closer
                assert not retained_cleanup.cancelled()
                released_before_full = runtime.release_ready
                assert not released_before_full
                owner_released_before_full = owner.release_ready
                assert not owner_released_before_full
                with pytest.raises(RuntimeError, match="RUNTIME_CLOSED"):
                    await runtime.recover(TRADE_ID, journal_deadline_ns=WAIT_NS)
                pause.release.set()
                await runtime.close()
                assert runtime._cleanup is retained_cleanup
                assert runtime.release_ready
                assert owner.release_ready
                assert not writer.closed
                assert store.health_snapshot() is not None
                assert len(await _rows(writer, clock)) == 1
            finally:
                pause.release.set()
                await asyncio.gather(opening, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


class _MeasuredIdentity:
    """Actual Linux reader; overrides only model negative identity-boundary DATA."""

    def __init__(self, writer: WriterThread) -> None:
        self.writer = writer
        self.producer = _CoreContextIdentityReader()
        self.returned: list[ContextIdentity] = []
        self.override: ContextIdentity | None = None

    def measure(self) -> ContextIdentity:
        assert threading.get_ident() == self.writer._owner
        native = self.writer._writer
        assert native is not None
        assert not native._connection().in_transaction
        measured = self.producer.measure()
        supplied = measured if self.override is None else self.override
        self.returned.append(supplied)
        return supplied


@asynccontextmanager
async def _pending_source(
    directory: Path, *, with_reader: bool = True, with_horizon: bool = True
) -> AsyncIterator[
    tuple[
        NativeManagementJournalOwner,
        WriterThread,
        ManualClock,
        NativeManagementRuntime,
        ManagementRecord,
        ManagementRequest,
        _MeasuredIdentity | None,
    ]
]:
    clock = ManualClock(1_700_000_000_000_000_000)
    readers: list[_MeasuredIdentity] = []

    def reader(writer: WriterThread) -> ContextIdentityReader:
        measured = _MeasuredIdentity(writer)
        readers.append(measured)
        return measured

    async with _runtime(directory, clock, identity_factory=reader if with_reader else None) as (
        owner,
        _store,
        writer,
    ):
        runtime, port = _logical(owner, 2 * WAIT_NS)
        # Original call DATA is issued once before handle's first journal I/O.
        actual = await writer.run(lambda _handle: _CoreContextIdentityReader().measure())
        horizon = ManagementOperationHorizonV1(
            original_request_ref="core.p11.capture-original",
            issued_utc_ns=clock.now_utc_ns(),
            deadline_utc_ns=clock.now_utc_ns() + WAIT_NS,
            issued_mono_ns=clock.monotonic_ns(),
            deadline_mono_ns=WAIT_NS,
            boot_id=actual.boot_id,
            time_namespace=actual.time_namespace,
        )
        try:
            await runtime.open(_reduction_trade(), journal_deadline_ns=2 * WAIT_NS)
            port.lose_reduce = True
            with pytest.raises(_TransportError):
                await runtime.handle(
                    _decided(0, "102.5", 0),
                    journal_deadline_ns=2 * WAIT_NS,
                    operation_horizon=horizon if with_horizon else None,
                )
            record = await NativeManagementJournal(owner).load_async(
                TRADE_ID, deadline_ns=2 * WAIT_NS
            )
            assert record is not None
            (pending,) = record.pending
            yield (
                owner,
                writer,
                clock,
                runtime,
                record,
                _management_command(pending),
                readers[0] if readers else None,
            )
        finally:
            await runtime.close()


def test_capture_uses_actual_row_and_recheck_ignores_mark_and_global_head(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with _pending_source(tmp_path) as (
            owner,
            writer,
            clock,
            _runtime,
            record,
            command,
            reader,
        ):
            assert reader is not None
            head, original = await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)
            assert management_record_from_bytes(original) == record
            reference = management_record_ref(head)
            assert reference == f"core.db:{head.sequence}:{head.row_hash}"
            changed = replace(
                record,
                revision=record.revision + 1,
                event_sequence=record.event_sequence + 1,
                event_ref="mark:new-extremes",
                last_clock_ns=record.last_clock_ns + 1,
                state=replace(
                    record.state,
                    best_mark=record.state.best_mark + Decimal(1),
                    best_at_ns=record.state.best_at_ns + 1,
                    worst_mark=record.state.worst_mark - Decimal(1),
                    worst_at_ns=record.state.worst_at_ns + 1,
                ),
            )
            await owner.write_state(
                record.revision, management_record_bytes(changed), deadline_ns=2 * WAIT_NS
            )
            latest = await writer.run(
                lambda handle: AuditLog(handle, clock).append(
                    "fixture.unrelated.receipt",
                    {"label": "later"},
                    AuditContext("SYSTEM", "test.capture"),
                )
            )
            assert latest != head
            await owner.recheck_pending(command, reference, journal_deadline_ns=2 * WAIT_NS)
            assert len(reader.returned) == 2
            assert management_record_from_bytes(original) == record
            with pytest.raises(ManagementJournalConflictError, match="ORIGINAL_ROW_UNAVAILABLE"):
                await owner.recheck_pending(
                    command, management_record_ref(latest), journal_deadline_ns=2 * WAIT_NS
                )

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
    ],
)
def test_recheck_refuses_changed_semantic_facts_even_without_mark_revision_rule(
    tmp_path: Path, fact: str
) -> None:
    async def scenario() -> None:
        async with _pending_source(tmp_path) as (
            owner,
            _writer,
            _clock,
            _runtime,
            record,
            command,
            _reader,
        ):
            head, _original = await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)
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
            changed = replace(
                record,
                revision=record.revision + 1,
                state=state,
                closed=fact == "closed",
                wind_down=fact == "wind_down",
                availability=ExecutionAvailability.FROZEN
                if fact == "availability"
                else record.availability,
            )
            await owner.write_state(
                record.revision, management_record_bytes(changed), deadline_ns=2 * WAIT_NS
            )
            with pytest.raises(ManagementJournalConflictError):
                await owner.recheck_pending(
                    command, management_record_ref(head), journal_deadline_ns=2 * WAIT_NS
                )

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "fault", ["missing-reader", "legacy-horizon", "boot", "namespace", "expired"]
)
def test_capture_holds_missing_or_retired_actual_clock_domain(tmp_path: Path, fault: str) -> None:
    async def scenario() -> None:
        async with _pending_source(
            tmp_path, with_reader=fault != "missing-reader", with_horizon=fault != "legacy-horizon"
        ) as (owner, _writer, clock, _runtime, _record, command, reader):
            if fault in {"boot", "namespace"}:
                assert reader is not None
                actual = await owner._writer.run(lambda _handle: reader.producer.measure())
                if fault == "boot":
                    alternate = "00000000-0000-0000-0000-000000000000"
                    if actual.boot_id == alternate:
                        alternate = "00000000-0000-0000-0000-000000000001"
                    reader.override = replace(actual, boot_id=alternate)
                else:
                    alternate = (
                        "kernel-global" if actual.time_namespace != "kernel-global" else "time:[1]"
                    )
                    reader.override = replace(actual, time_namespace=alternate)
            if fault == "expired":
                clock.advance_ns(WAIT_NS)
            expected = RuntimeError if fault == "missing-reader" else ManagementJournalConflictError
            with pytest.raises(expected):
                await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)

    asyncio.run(scenario())


@pytest.mark.parametrize("recheck", [False, True])
def test_cancelled_capture_collects_data_late_but_recheck_rejects_late_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recheck: bool
) -> None:
    async def scenario() -> None:
        async with _pending_source(tmp_path) as (
            owner,
            writer,
            clock,
            _runtime,
            _record,
            command,
            reader,
        ):
            assert reader is not None
            head, document = await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)
            reference = management_record_ref(head)
            before = len(reader.returned)
            pause = _Pause(monkeypatch, writer, "after")

            async def invoke() -> tuple[AuditHead, bytes] | None:
                if recheck:
                    await owner.recheck_pending(command, reference, journal_deadline_ns=2 * WAIT_NS)
                    return None
                return await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)

            first = asyncio.create_task(invoke())
            try:
                await pause.started()
                job = owner._job
                assert job is not None
                completed = asyncio.Event()
                job.add_done_callback(lambda _job: completed.set())
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first
                clock.advance_ns(WAIT_NS)
                pause.release.set()
                await asyncio.wait_for(completed.wait(), WAIT_S)
                if recheck:
                    with pytest.raises(
                        ManagementJournalConflictError, match="ORIGINAL_HORIZON_UNAVAILABLE"
                    ):
                        await invoke()
                else:
                    assert await invoke() == (head, document)
                assert len(reader.returned) == before + 1
                assert not owner.uncollected
            finally:
                pause.release.set()
                await asyncio.gather(first, return_exceptions=True)

    asyncio.run(scenario())


def test_completed_command_is_resolved_before_expiry_refusal(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with _pending_source(tmp_path) as (
            owner,
            _writer,
            clock,
            runtime,
            _record,
            command,
            _reader,
        ):
            head, _document = await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)
            resolved = await runtime.recover(TRADE_ID, journal_deadline_ns=2 * WAIT_NS)
            assert command.intent.intent_id in resolved.completed_ids
            clock.advance_ns(WAIT_NS)
            with pytest.raises(ManagementJournalConflictError, match="ALREADY_COMPLETED"):
                await owner.recheck_pending(
                    command, management_record_ref(head), journal_deadline_ns=2 * WAIT_NS
                )

    asyncio.run(scenario())


def test_old_recheck_observer_cannot_retire_later_capture_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _pending_source(tmp_path) as (
            owner,
            writer,
            _clock,
            _runtime,
            _record,
            command,
            _reader,
        ):
            captured = await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)
            reference = management_record_ref(captured[0])
            pause = _Pause(monkeypatch, writer, "after")
            order: list[str] = []
            second_started = asyncio.Event()

            async def first_observer() -> tuple[AuditHead, bytes]:
                await owner.recheck_pending(command, reference, journal_deadline_ns=2 * WAIT_NS)
                order.append("A collected recheck")
                pause.entered.clear()
                pause.release.clear()
                pause.armed = True
                order.append("A started capture")
                return await owner.capture_pending(command, journal_deadline_ns=2 * WAIT_NS)

            async def second_observer() -> None:
                second_started.set()
                await owner.recheck_pending(command, reference, journal_deadline_ns=2 * WAIT_NS)
                order.append("B collected recheck")

            first = asyncio.create_task(first_observer())
            second: asyncio.Task[None] | None = None
            try:
                await pause.started()
                original = owner._job
                second = asyncio.create_task(second_observer())
                await second_started.wait()
                pause.release.set()
                await second
                assert order == ["A collected recheck", "A started capture", "B collected recheck"]
                await pause.started()
                active_capture = owner._job
                assert active_capture is not None
                assert active_capture is not original
                with pytest.raises(RuntimeError, match="JOURNAL_COMPLETION_UNCOLLECTED"):
                    await owner.read_state(TRADE_ID, deadline_ns=2 * WAIT_NS)
                pause.release.set()
                assert await first == captured
            finally:
                pause.release.set()
                await asyncio.gather(
                    first, *(item for item in (second,) if item is not None), return_exceptions=True
                )

    asyncio.run(scenario())


class _PausedKnownEntryRisk(journal_cases._KnownEntryPort):
    def __init__(self, journal: NativeManagementJournal, deadline_ns: int) -> None:
        super().__init__(journal, deadline_ns)
        self.entered = asyncio.Event()
        self.resume = asyncio.Event()

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await super().evaluate(intent)
        self.entered.set()
        await self.resume.wait()
        return answer


def test_runtime_applies_owned_fill_while_financial_call_waits_risk(tmp_path: Path) -> None:
    """Actual manager/Writer; Risk and the owned fill payload are declared DATA."""

    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            port = _PausedKnownEntryRisk(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            deciding = asyncio.create_task(runtime.handle(_event(), journal_deadline_ns=WAIT_NS))
            try:
                await asyncio.wait_for(port.entered.wait(), WAIT_S)
                assert runtime.pending
                assert not owner.uncollected
                observed = await runtime.filled(
                    TRADE_ID,
                    sequence=1,
                    event_ref="owned.fill:during-risk",
                    quantity=Decimal(3),
                    journal_deadline_ns=WAIT_NS,
                )
                assert observed.state.quantity == Decimal(7)
                assert not deciding.done()
                port.resume.set()
                result = await deciding
                assert result == observed
                assert port.submits == []
                assert await _rows(writer, clock)
            finally:
                port.resume.set()
                await deciding
                await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("observation", ["progress", "guard-missing", "guard-frozen"])
def test_native_observation_api_commits_while_same_manager_waits_risk(
    tmp_path: Path, observation: str
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            port = _PausedKnownEntryRisk(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            deciding = asyncio.create_task(runtime.handle(_event(), journal_deadline_ns=WAIT_NS))
            try:
                await asyncio.wait_for(port.entered.wait(), WAIT_S)
                saved = await runtime.snapshot_async(TRADE_ID, journal_deadline_ns=WAIT_NS)
                assert saved.pending
                if observation == "progress":
                    command = _management_command(saved.pending[0])
                    changed = await runtime.progress(
                        TRADE_ID,
                        ExecutionProgress(
                            intent_id=command.intent.intent_id,
                            sequence=0,
                            state=DispatchState.COMPLETED,
                            confirmed_stop=command.step.stop,
                        ),
                        journal_deadline_ns=WAIT_NS,
                    )
                    assert command.intent.intent_id in changed.completed_ids
                else:
                    event = _event(sequence=1, kind=EventKind.PROTECTION_MISSING)
                    if observation == "guard-frozen":
                        event = replace(
                            _event(sequence=1), availability=ExecutionAvailability.FROZEN
                        )
                    changed = await runtime.observe_guard(event, journal_deadline_ns=WAIT_NS)
                    assert changed.availability is (
                        ExecutionAvailability.FROZEN
                        if observation == "guard-frozen"
                        else ExecutionAvailability.EMERGENCY
                    )
                assert (
                    await runtime.snapshot_async(TRADE_ID, journal_deadline_ns=WAIT_NS) == changed
                )
                assert not deciding.done()
                port.resume.set()
                assert await deciding == changed
                assert port.submits == []
                assert await _rows(writer, clock)
            finally:
                port.resume.set()
                await deciding
                await runtime.close()

    asyncio.run(scenario())


def test_guard_observation_refuses_dispatching_branch_without_writing(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, port = _logical(owner)
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            try:
                before = await _rows(writer, clock)
                with pytest.raises(ValueError, match="OBSERVATION_MAY_DISPATCH"):
                    await runtime.observe_guard(_event(), journal_deadline_ns=WAIT_NS)
                assert await _rows(writer, clock) == before
                assert port.submits == []
            finally:
                await runtime.close()

    asyncio.run(scenario())


def test_observation_cancel_keeps_fill_and_foreign_busy_does_not_drain_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            port = _PausedKnownEntryRisk(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            deciding = asyncio.create_task(runtime.handle(_event(), journal_deadline_ns=WAIT_NS))
            observing: asyncio.Task[ManagementRecord] | None = None
            pause: _Pause | None = None
            try:
                await asyncio.wait_for(port.entered.wait(), WAIT_S)
                pause = _Pause(monkeypatch, writer, "after", skip=1)

                async def fill() -> ManagementRecord:
                    return await runtime.filled(
                        TRADE_ID,
                        sequence=1,
                        event_ref="owned.fill:retained",
                        quantity=Decimal(3),
                        journal_deadline_ns=WAIT_NS,
                    )

                observing = asyncio.create_task(fill())
                await pause.started()
                physical = owner._job
                logical = runtime._observation_job
                assert physical is not None
                assert logical is not None
                observing.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observing
                with pytest.raises(RuntimeError, match="OBSERVATION_COMPLETION_UNCOLLECTED"):
                    await runtime.snapshot_async(TRADE_ID, journal_deadline_ns=WAIT_NS)
                port.resume.set()
                with pytest.raises(RuntimeError, match="JOURNAL_COMPLETION_UNCOLLECTED") as busy:
                    await deciding
                assert type(busy.value) is RuntimeError
                assert owner._job is physical
                assert runtime._observation_job is logical
                pause.release.set()
                changed = await fill()
                assert changed.state.quantity == Decimal(7)
                assert (
                    await runtime.snapshot_async(TRADE_ID, journal_deadline_ns=WAIT_NS) == changed
                )
                assert port.submits == []
            finally:
                if pause is not None:
                    pause.release.set()
                port.resume.set()
                await asyncio.gather(
                    deciding,
                    *(item for item in (observing,) if item is not None),
                    return_exceptions=True,
                )
                await runtime.close()

    asyncio.run(scenario())


def test_old_observation_collector_keeps_later_snapshot_owned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, writer):
            runtime, _port = _logical(owner)
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            pause = _Pause(monkeypatch, writer, "after", skip=1)
            order: list[str] = []
            entered = asyncio.Event()

            async def fill() -> ManagementRecord:
                return await runtime.filled(
                    TRADE_ID,
                    sequence=1,
                    event_ref="owned.fill:A-B",
                    quantity=Decimal(3),
                    journal_deadline_ns=WAIT_NS,
                )

            async def first_observer() -> ManagementRecord:
                await fill()
                order.append("A collected fill")
                pause.entered.clear()
                pause.release.clear()
                pause.armed = True
                order.append("A started snapshot")
                return await runtime.snapshot_async(TRADE_ID, journal_deadline_ns=WAIT_NS)

            async def second_observer() -> ManagementRecord:
                entered.set()
                result = await fill()
                order.append("B collected fill")
                return result

            first = asyncio.create_task(first_observer())
            second: asyncio.Task[ManagementRecord] | None = None
            try:
                await pause.started()
                second = asyncio.create_task(second_observer())
                await entered.wait()
                pause.release.set()
                changed = await second
                assert order == ["A collected fill", "A started snapshot", "B collected fill"]
                await pause.started()
                assert runtime._observation_job is not None
                with pytest.raises(RuntimeError, match="OBSERVATION_COMPLETION_UNCOLLECTED"):
                    await fill()
                pause.release.set()
                assert await first == changed
            finally:
                pause.release.set()
                await asyncio.gather(
                    first, *(item for item in (second,) if item is not None), return_exceptions=True
                )
                await runtime.close()

    asyncio.run(scenario())


class _ContextPort(_PausedKnownEntryRisk):
    def __init__(self, journal: NativeManagementJournal, deadline_ns: int) -> None:
        super().__init__(journal, deadline_ns)
        self.runtime: NativeManagementRuntime | None = None
        self.seen: list[tuple[str, int]] = []

    async def _context(self, phase: str) -> None:
        runtime = self.runtime
        assert runtime is not None
        self.seen.append((phase, runtime.original_journal_deadline_ns()))

        async def child() -> int:
            return runtime.original_journal_deadline_ns()

        with pytest.raises(RuntimeError, match="ORIGINAL_CALL_CONTEXT_UNAVAILABLE"):
            await asyncio.create_task(child())

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await super().evaluate(intent)
        await self._context("risk")
        return answer

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        await self._context("submit")
        return await super().submit(command, answer)

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        await self._context("status")
        return await super().status(command)


def test_original_call_bound_is_visible_only_to_actual_financial_port_task(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, _store, _writer):
            port = _ContextPort(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            port.runtime = runtime
            port.resume.set()
            try:
                with pytest.raises(RuntimeError, match="ORIGINAL_CALL_CONTEXT_UNAVAILABLE"):
                    runtime.original_journal_deadline_ns()
                await runtime.open(_reduction_trade(), journal_deadline_ns=WAIT_NS)
                port.lose_reduce = True
                with pytest.raises(_TransportError):
                    await runtime.handle(_decided(0, "102.5", 0), journal_deadline_ns=WAIT_NS)
                assert port.seen
                assert all(bound == WAIT_NS for _phase, bound in port.seen)
                clock.advance_ns(WAIT_NS // 2)
                port.deadline_ns = 2 * WAIT_NS
                await runtime.recover(TRADE_ID, journal_deadline_ns=2 * WAIT_NS)
                assert port.seen[-1] == ("status", 2 * WAIT_NS)
                with pytest.raises(RuntimeError, match="ORIGINAL_CALL_CONTEXT_UNAVAILABLE"):
                    runtime.original_journal_deadline_ns()
            finally:
                await runtime.close()

    asyncio.run(scenario())


def test_retained_financial_context_survives_time_cancel_and_close(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, store, writer):
            port = _ContextPort(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            port.runtime = runtime
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            deciding = asyncio.create_task(runtime.handle(_event(), journal_deadline_ns=WAIT_NS))
            closer: asyncio.Task[None] | None = None
            try:
                await asyncio.wait_for(port.entered.wait(), WAIT_S)
                deciding.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await deciding
                clock.advance_ns(WAIT_NS // 2)
                closer = asyncio.create_task(runtime.close())
                await asyncio.sleep(0)
                cleanup = runtime._cleanup
                assert cleanup is not None
                closer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closer
                port.resume.set()
                await runtime.close()
                assert runtime._cleanup is cleanup
                assert runtime.release_ready
                assert owner.release_ready
                assert port.seen
                assert all(bound == WAIT_NS for _phase, bound in port.seen)
                assert not writer.closed
                assert store.health_snapshot() is not None
            finally:
                port.resume.set()
                await asyncio.gather(
                    deciding,
                    *(item for item in (closer,) if item is not None),
                    return_exceptions=True,
                )
                await runtime.close()

    asyncio.run(scenario())


class _FailingPausedRisk(_PausedKnownEntryRisk):
    def __init__(self, journal: NativeManagementJournal, deadline_ns: int) -> None:
        super().__init__(journal, deadline_ns)
        self.failure: _CallbackError | None = None

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        result = await super().evaluate(intent)
        if self.failure is not None:
            raise self.failure
        return result


@pytest.mark.parametrize("outcome", ["success", "distinct-errors", "same-error"])
def test_close_retains_both_actual_calls_and_preserves_independent_errors(  # noqa: PLR0915
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One physical shutdown and its original error outcomes.
        clock = ManualClock(1_700_000_000_000_000_000)
        async with _runtime(tmp_path, clock) as (owner, store, writer):
            port = _FailingPausedRisk(NativeManagementJournal(owner), WAIT_NS)
            runtime = NativeManagementRuntime(
                journal_owner=owner,
                clock=_Clock(),
                risk=port,
                execution=port,
                stop_interval_ns=INTERVAL_NS,
            )
            await runtime.open(_trade(), journal_deadline_ns=WAIT_NS)
            deciding = asyncio.create_task(runtime.handle(_event(), journal_deadline_ns=WAIT_NS))
            observing: asyncio.Task[ManagementRecord] | None = None
            pause: _Pause | None = None
            try:
                await asyncio.wait_for(port.entered.wait(), WAIT_S)
                risk_error = _CallbackError("original Risk call failed")
                write_error = (
                    risk_error
                    if outcome == "same-error"
                    else _CallbackError("actual observation FULL failed")
                )
                if outcome != "success":
                    port.failure = risk_error
                    original = AuditLog.append_pending

                    def fail(self: AuditLog, *args: object, **kwargs: object) -> object:
                        result = original(self, *args, **kwargs)  # type: ignore[arg-type]
                        if args and args[0] == MANAGEMENT_STATE_ACTION:
                            raise write_error
                        return result

                    monkeypatch.setattr(AuditLog, "append_pending", fail)
                pause = _Pause(monkeypatch, writer, "before", skip=1)
                observing = asyncio.create_task(
                    runtime.filled(
                        TRADE_ID,
                        sequence=1,
                        event_ref="owned.fill:shutdown",
                        quantity=Decimal(3),
                        journal_deadline_ns=WAIT_NS,
                    )
                )
                await pause.started()
                observation_job = runtime._observation_job
                assert observation_job is not None
                finished_observation = _finished(observation_job)
                deciding.cancel()
                observing.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await deciding
                with pytest.raises(asyncio.CancelledError):
                    await observing
                closer = asyncio.create_task(runtime.close())
                await asyncio.sleep(0)
                cleanup = runtime._cleanup
                assert cleanup is not None
                closer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closer
                assert not cleanup.cancelled()
                assert not cleanup.done()
                pause.release.set()
                await asyncio.wait_for(finished_observation.wait(), WAIT_S)
                assert not cleanup.done()
                released_before_financial = owner.release_ready
                assert not released_before_financial
                port.resume.set()
                if outcome == "success":
                    await runtime.close()
                elif outcome == "same-error":
                    with pytest.raises(_CallbackError) as shared:
                        await runtime.close()
                    assert shared.value is risk_error
                else:
                    with pytest.raises(ExceptionGroup) as independent:
                        await runtime.close()
                    assert len(independent.value.exceptions) == 2
                    assert independent.value.exceptions[0] is risk_error
                    assert independent.value.exceptions[1] is write_error
                assert runtime._cleanup is cleanup
                assert runtime.release_ready
                assert owner.release_ready
                assert not writer.closed
                assert store.health_snapshot() is not None
                verified = await writer.run(lambda handle: AuditLog(handle, clock).verify())
                assert verified.sequence > 0
            finally:
                if pause is not None:
                    pause.release.set()
                port.resume.set()
                await asyncio.gather(
                    deciding,
                    *(item for item in (observing,) if item is not None),
                    return_exceptions=True,
                )
                if not runtime.release_ready:
                    await runtime.close()

    asyncio.run(scenario())
