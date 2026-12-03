"""Concrete ENTRY receiver settles original Core FULL and physical SQL budgets."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.store.test_learn_entry import horizon, originals, repository, retain, rows
from trader.learn.record.entry import EntryUsedReceiver
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.store.audit_db import AuditHead
    from trader.store.connection import Params, Row
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]

_WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_PHYSICAL_READ = (
    "WITH RECURSIVE original_entry_used_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_entry_used_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_entry_used_read"
)


def test_receiver_awaits_original_store_and_preserves_original_partial_operands(
    owner: WriterThread,
) -> None:
    actual = originals()
    receiver = EntryUsedReceiver(repository(owner))

    async def case() -> None:
        saved = await receiver.retain(
            intent=actual.intent,
            verdict=actual.verdict,
            approval=actual.approval,
            risk_record=actual.risk_record,
            dispatch=actual.dispatch,
            origin_json=actual.origin_json,
            deadline_ns=horizon(owner),
        )
        assert saved.risk_record_hash == actual.risk_record.record_hash
        assert saved.projection.approved_risk_fraction == actual.verdict.max_loss_fraction
        assert saved.projection.m_learn is None
        assert saved.projection.missing
        assert tuple(len(table) for table in rows(owner)) == (1, 0, 0)

    asyncio.run(case())


def test_cancelled_observer_settles_actual_full_crossing_its_original_horizon(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = originals()
    repo, deadline = repository(owner), horizon(owner)
    entered, release = Event(), Event()
    native_transaction = WriterConnection.transaction

    @contextmanager
    def hold_before_original_commit(writer: WriterConnection) -> Iterator[None]:
        with native_transaction(writer):
            yield
            if writer.query("SELECT seq FROM audit_log WHERE action='LEARN_ENTRY_USED_RETAINED'"):
                entered.set()
                if not release.wait(_WAIT_SECONDS):
                    raise TimeoutError("test original ENTRY commit barrier")

    monkeypatch.setattr(WriterConnection, "transaction", hold_before_original_commit)

    async def case() -> None:
        async with asyncio.timeout(_WAIT_SECONDS):
            task = asyncio.create_task(retain(repo, actual, deadline_ns=deadline))
            try:
                assert await asyncio.to_thread(entered.wait, _WAIT_SECONDS)
                clock = owner.clock
                assert isinstance(clock, ManualClock)
                clock.advance_ns(deadline - clock.monotonic_ns())
                task.cancel("original observer cancelled after repository final check")
                cancellation_delivered = asyncio.Event()
                asyncio.get_running_loop().call_soon(cancellation_delivered.set)
                await cancellation_delivered.wait()
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
            # The original physical transaction is now completed; replay is a
            # native persisted read, not a Future.done or callback success claim.
            recovered = await retain(repo, actual, deadline_ns=deadline)
            assert recovered.risk_record_hash == actual.risk_record.record_hash
            assert tuple(len(table) for table in rows(owner)) == (1, 0, 0)

    asyncio.run(case())


@dataclass(slots=True)
class _SqlProgress:
    active: bool = False
    entered: int = 0
    checks: int = 0
    completed: bool = False
    error: BaseException | None = None


def test_native_read_narrows_existing_parent_lease_and_interrupts_actual_sql(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(owner)
    saved = asyncio.run(retain(repo, originals(), deadline_ns=horizon(owner)))
    before = rows(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    original_mono = clock.monotonic_ns
    original_query = WriterConnection.query
    parent_h = horizon(owner)
    child_h = original_mono() + (parent_h - original_mono()) // 2
    probe = _SqlProgress()

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT action,input_ref,row_hash,ts_utc_ns,payload_hash"):
            probe.entered += 1
            probe.active = True
            try:
                original_query(writer, _PHYSICAL_READ)
                probe.completed = True
                if original_mono() < child_h:
                    clock.advance_ns(child_h - original_mono())
            except BaseException as error:
                probe.error = error
                raise
            finally:
                probe.active = False
        return original_query(writer, sql, params)

    def at_progress() -> int:
        if probe.active:
            probe.checks += 1
            if probe.checks == 2:
                clock.advance_ns(child_h - original_mono())
        return original_mono()

    def parent_check() -> None:
        if original_mono() >= parent_h:
            raise TimeoutError("original ENTRY parent deadline")

    monkeypatch.setattr(WriterConnection, "query", query)
    monkeypatch.setattr(clock, "monotonic_ns", at_progress)

    def read(writer: WriterConnection) -> None:
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            with pytest.raises(
                TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"
            ) as caught:
                repo.read_pending(writer, audit_sequence=saved.audit_sequence, deadline_ns=child_h)
            assert caught.value is probe.error
            assert writer._active_read_budget() is token
            assert writer.query("SELECT 1") == [(1,)]
        assert writer._active_read_budget() is None

    owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert probe.entered == 1
    assert probe.checks == 2
    assert not probe.completed
    assert rows(owner) == before


def test_expired_completed_replay_checks_actual_parent_between_audit_row_decodes(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = originals()
    repo, original_h = repository(owner), horizon(owner)
    asyncio.run(retain(repo, actual, deadline_ns=original_h))

    def append_unrelated(writer: WriterConnection) -> None:
        for ordinal in range(3):
            AuditLog(writer, owner.clock).append(
                "ENTRY_REPLAY_UNRELATED_DATA",
                {"ordinal": ordinal},
                AuditContext("SYSTEM", "entry.replay.unit"),
            )

    owner.call(append_unrelated, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = rows(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(original_h - clock.monotonic_ns())
    parent_h = horizon(owner)
    parent_error = TimeoutError("original ENTRY replay parent deadline")
    native_checked_row = AuditLog._checked_row
    checked_rows = 0

    def checked_row(audit: AuditLog, expected: AuditHead, values: tuple[object, ...]) -> AuditHead:
        nonlocal checked_rows
        checked = native_checked_row(audit, expected, values)
        checked_rows += 1
        if checked_rows == 1:
            clock.advance_ns(parent_h - clock.monotonic_ns())
        return checked

    def parent_check() -> None:
        if clock.monotonic_ns() >= parent_h:
            raise parent_error

    # Setup publications and their native prefix hooks finished before this
    # observer is armed. It wraps the original decode, never supplies a row.
    monkeypatch.setattr(AuditLog, "_checked_row", checked_row)

    def completed_in_parent(writer: WriterConnection) -> None:
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            assert token is not None
            with pytest.raises(TimeoutError) as caught:
                repo.retain_pending(
                    writer,
                    intent=actual.intent,
                    verdict=actual.verdict,
                    approval=actual.approval,
                    risk_record=actual.risk_record,
                    dispatch=actual.dispatch,
                    origin_json=actual.origin_json,
                    deadline_ns=original_h,
                )
            assert caught.value is parent_error
            assert checked_rows == 1
            assert writer._active_read_budget() is token
            # The parent's original failure remains sticky until its own
            # lease closes; the replay cannot clear or renew it.
            with pytest.raises(TimeoutError) as sticky:
                writer.check_read_budget()
            assert sticky.value is parent_error

    def replay(writer: WriterConnection) -> None:
        with writer.transaction():
            with pytest.raises(TimeoutError) as context_exit:
                completed_in_parent(writer)
            assert context_exit.value is parent_error
            assert writer._active_read_budget() is None
            assert writer.audit_observer_owned
            assert writer.query("SELECT 1") == [(1,)]
        assert not writer.transaction_active

    owner.call(replay, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert checked_rows == 1
    assert rows(owner) == before
