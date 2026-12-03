"""Recovery H reaches original pre-callback work; all behavior is UNRUN on Windows."""

from __future__ import annotations

import asyncio
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_portal_recovery import _publish
from tests.unit.store.test_reader_horizon import LONG_READ, install_probe, one
from tests.unit.store.test_reader_thread import owner as owner  # noqa: PLC0414 -- Original WriterThread fixture.
from trader.store import reader_thread
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.connection import ReaderConnection
from trader.store.migrate import observe_schema
from trader.store.repos.portal_recovery import PortalRecoveryRepository, RecoveryReadQuery
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader.store.audit_db import AuditHead
    from trader.store.migrate import SchemaFact
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock, ManualClock

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000


def test_recovery_original_h_interrupts_real_schema_sql_before_callback(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish(owner)
        horizon = clock.monotonic_ns() + 1
        probe = install_probe(monkeypatch, clock, 1)
        original = observe_schema
        handles: list[ReaderConnection] = []

        def observed(reader: ReaderConnection, source_clock: Clock) -> SchemaFact | None:
            fact = original(reader, source_clock)
            handles.append(reader)
            reader.query(LONG_READ)
            return fact

        monkeypatch.setattr(reader_thread, "observe_schema", observed)
        repository = PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
            await repository.read(RecoveryReadQuery(), deadline_ns=horizon)
        # Without H forwarding the SQL finishes before the Repository notices expiry.
        # A refusal only after completion must not satisfy the physical-progress oracle.
        assert not probe.completed
        assert 0 < probe.ticks < 2048
        assert len(handles) == 1
        assert handles[0].closed

    asyncio.run(scenario())


@pytest.mark.parametrize("late_failure", [False, True])
def test_recovery_h_retains_same_reader_through_cancel_and_late_error(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, late_failure: bool
) -> None:
    async def scenario() -> None:
        _publish(owner)
        entered, release = Event(), Event()
        original = AuditLog.verify_new
        failure = AuditIntegrityError("original late audit failure DATA")
        handles: list[ReaderConnection] = []

        def held(audit: AuditLog) -> AuditHead:
            head = original(audit)
            if isinstance(audit.handle, ReaderConnection):
                handles.append(audit.handle)
                entered.set()
                assert release.wait(_WAIT_S), "original native audit hold was not released"
                if late_failure:
                    raise failure
            return head

        repository = PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        with monkeypatch.context() as patch:
            patch.setattr(AuditLog, "verify_new", held)
            pending = asyncio.create_task(
                repository.read(
                    RecoveryReadQuery(),
                    deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
                )
            )
            try:
                assert await asyncio.to_thread(entered.wait, _WAIT_S)
                pending.cancel("original caller cancellation")
                turn = asyncio.Event()
                asyncio.get_running_loop().call_soon(turn.set)
                await turn.wait()
                assert not pending.done()
                assert len(handles) == 1
                assert not bool(handles[0].closed)
                with pytest.raises(TimeoutError, match="ADMIN_READER_UNAVAILABLE"):
                    await owner.read_snapshot(one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
                release.set()
                if late_failure:
                    with pytest.raises(BaseExceptionGroup) as grouped:
                        await pending
                    cancelled, observed = grouped.value.exceptions
                    assert isinstance(cancelled, asyncio.CancelledError)
                    assert cancelled.args == ("original caller cancellation",)
                    assert observed is failure
                else:
                    with pytest.raises(asyncio.CancelledError) as cancelled_error:
                        await pending
                    assert cancelled_error.value.args == ("original caller cancellation",)
                # Awaiting the retained native future includes its original outer cleanup.
                assert handles[0].closed
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
        assert await owner.read_snapshot(one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(41,)]
        assert (
            await repository.read(
                RecoveryReadQuery(),
                deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
        ).rows

    asyncio.run(scenario())
