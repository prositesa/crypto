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
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row, valid_bootstrap
from tests.unit.position import test_native_journal as journal_cases
from tests.unit.risk.support import TRADE_ID
from trader.config import build_settings
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    NativeManagementJournal,
    management_record_bytes,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.management_runtime import NativeManagementJournalOwner
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from trader.store.connection import WriterConnection

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@asynccontextmanager
async def _runtime(
    directory: Path, clock: ManualClock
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
    owner = NativeManagementJournalOwner(settings, store)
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
    ) -> None:
        self.entered, self.release = threading.Event(), threading.Event()
        self.armed = True
        original = WriterThread._work

        def wait() -> None:
            self.entered.set()
            if not self.release.wait(WAIT_S):
                raise TimeoutError("functional Writer pause was not released")

        def controlled[T](actual: WriterThread, operation: Callable[[WriterConnection], T]) -> T:
            pause = actual is writer and self.armed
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
