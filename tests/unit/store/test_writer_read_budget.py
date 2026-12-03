"""The actual owner bounds first SQL, payload and retirement under one read horizon."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original actual Store fixture.
from trader.store.audit_db import AuditContext, AuditLog, NativeAuditPrefix
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Params, Row
    from trader_domain.clock import ManualClock

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_PHYSICAL_READ = (
    "WITH RECURSIVE owner_original_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM owner_original_read WHERE n<1000000) "
    "SELECT sum(n) FROM owner_original_read"
)


def _check(owner: WriterThread, deadline_ns: int, failure: TimeoutError) -> Callable[[], None]:
    clock = owner.clock

    def check() -> None:
        if owner.closed or owner.clock is not clock:
            raise WriterClosedError("original read owner changed")
        if clock.monotonic_ns() >= deadline_ns:
            raise failure

    return check


def _observe_queries(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, object | None]]:
    """Observe the complete admitted read job, including original owner pre/post SQL."""
    rows: list[tuple[str, object | None]] = []
    phase = threading.local()
    admitted, query = WriterThread._admitted_work, WriterConnection.query

    def actual_job[T](
        current: WriterThread,
        operation: Callable[[WriterConnection], T],
        retired: threading.Event,
        *,
        read_check: Callable[[], None] | None = None,
    ) -> T:
        previous = getattr(phase, "read_job", False)
        phase.read_job = current is owner and read_check is not None
        try:
            if read_check is None:
                return admitted(current, operation, retired)
            return admitted(current, operation, retired, read_check=read_check)
        finally:
            phase.read_job = previous

    def actual_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if getattr(phase, "read_job", False):
            rows.append((sql, writer._active_read_budget()))
        return query(writer, sql, params)

    monkeypatch.setattr(WriterThread, "_admitted_work", actual_job)
    monkeypatch.setattr(WriterConnection, "query", actual_query)
    return rows


def _append(writer: WriterConnection, owner: WriterThread, marker: str) -> int:
    with writer.transaction():
        head = AuditLog(writer, owner.clock).append_pending(
            "UNIT_OWNER_READ_DATA",
            {"marker": marker},
            AuditContext("SYSTEM", "test.owner-read", RiskBook.PAPER),
        )
    return head.sequence


def test_queued_read_expiry_refuses_before_original_owner_first_sql(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        queries = _observe_queries(owner, monkeypatch)
        entered, release = threading.Event(), threading.Event()
        operation_entered = False
        deadline = clock.monotonic_ns() + _WAIT_NS
        expired = TimeoutError("original queued read horizon expired")

        def prior(writer: WriterConnection) -> object:
            writer.query("SELECT 1")
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            return "original preceding job completed"

        def read(writer: WriterConnection) -> object:
            nonlocal operation_entered
            operation_entered = True
            return writer.query("SELECT 2")

        jobs: list[asyncio.Task[object]] = [asyncio.create_task(owner.run(prior))]
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            jobs.append(
                asyncio.create_task(owner.run_read(read, check=_check(owner, deadline, expired)))
            )
            await asyncio.sleep(0)
            clock.advance_ns(deadline - clock.monotonic_ns())
        finally:
            release.set()
            outcomes = await asyncio.gather(*jobs, return_exceptions=True)
        assert outcomes[0] == "original preceding job completed"
        assert outcomes[1] is expired
        assert not operation_entered
        assert queries == []
        assert await owner.run(lambda writer: writer.query("SELECT 1")) == [(1,)]

    asyncio.run(scenario())


def test_owner_read_covers_preamble_payload_retirement_and_restores_legacy_full(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        seed = await owner.run(lambda writer: _append(writer, owner, "before original read"))
        queries = _observe_queries(owner, monkeypatch)
        deadline = clock.monotonic_ns() + _WAIT_NS

        def read(writer: WriterConnection) -> object:
            with pytest.raises(StatementRefusedError):
                writer.execute("DELETE FROM audit_log WHERE 0")
            return AuditLog(writer, clock).payload(seed)

        result = await owner.run_read(
            read, check=_check(owner, deadline, TimeoutError("original whole read expired"))
        )
        assert result == {"marker": "before original read"}
        assert queries
        assert queries[0][0] == "PRAGMA synchronous"
        assert all(token is not None for _sql, token in queries)
        assert any(sql == "PRAGMA data_version" for sql, _token in queries)
        assert any(
            sql == "SELECT row_hash,prev_hash FROM audit_log WHERE seq=?" for sql, _token in queries
        )
        after = await owner.run(lambda writer: _append(writer, owner, "after original read"))
        assert await owner.run(lambda writer: AuditLog(writer, clock).payload(after)) == {
            "marker": "after original read"
        }
        assert await owner.run(lambda writer: writer._active_read_budget()) is None

        # The native publisher catches metadata errors; the original read H still wins.
        published = NativeAuditPrefix.publish
        final_deadline = clock.monotonic_ns() + _WAIT_NS
        original_expiry = TimeoutError("original retirement read horizon expired")
        completed_payload: list[object] = []

        def at_actual_retirement(prefix: NativeAuditPrefix) -> None:
            if prefix is owner._audit_prefix:
                clock.advance_ns(final_deadline - clock.monotonic_ns())
            published(prefix)

        def completed_read(writer: WriterConnection) -> object:
            payload = AuditLog(writer, clock).payload(after)
            completed_payload.append(payload)
            return payload

        with monkeypatch.context() as at_retirement:
            at_retirement.setattr(NativeAuditPrefix, "publish", at_actual_retirement)
            with pytest.raises(TimeoutError) as caught:
                await owner.run_read(
                    completed_read, check=_check(owner, final_deadline, original_expiry)
                )
            assert caught.value is original_expiry
        assert completed_payload == [{"marker": "after original read"}]
        assert await owner.run(lambda writer: writer.query("SELECT 1")) == [(1,)]

    asyncio.run(scenario())


def test_physical_child_sql_expiry_restores_the_original_owner_parent_lease(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        parent_deadline = clock.monotonic_ns() + _WAIT_NS
        child_deadline = clock.monotonic_ns() + _WAIT_NS // 2
        child_expiry = TimeoutError("original narrower read expired inside SQLite")
        child_checks = 0
        reading = False
        completed = False

        def child_check() -> None:
            nonlocal child_checks
            if reading:
                child_checks += 1
                if child_checks == 2:
                    clock.advance_ns(child_deadline - clock.monotonic_ns())
            if clock.monotonic_ns() >= child_deadline:
                raise child_expiry

        def physical_read(writer: WriterConnection) -> None:
            nonlocal reading, completed
            reading = True
            try:
                writer.query(_PHYSICAL_READ)
                completed = True
            finally:
                reading = False

        def read(writer: WriterConnection) -> object:
            parent = writer._active_read_budget()
            assert parent is not None
            with pytest.raises(TimeoutError) as caught, writer.narrow_read_budget(child_check):
                physical_read(writer)
            assert caught.value is child_expiry
            assert not completed
            assert child_checks == 2
            assert clock.monotonic_ns() == child_deadline
            assert clock.monotonic_ns() < parent_deadline
            assert writer._active_read_budget() is parent
            assert writer._read_budget_error is None
            return writer.query("SELECT 1")

        assert await owner.run_read(
            read,
            check=_check(owner, parent_deadline, TimeoutError("original parent read expired")),
        ) == [(1,)]
        assert await owner.run(lambda writer: writer._active_read_budget()) is None

    asyncio.run(scenario())


def test_primary_sql_error_remains_visible_after_native_metadata_deadline(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        await owner.run(lambda writer: _append(writer, owner, "original prefix before SQL failure"))
        deadline = clock.monotonic_ns() + _WAIT_NS
        expiry = TimeoutError("original post-error metadata read horizon expired")
        original_publish = NativeAuditPrefix.publish
        primary: list[sqlite3.Error] = []
        handles: list[WriterConnection] = []
        postlude_errors: list[BaseException | None] = []

        def missing_table(writer: WriterConnection) -> object:
            handles.append(writer)
            try:
                return writer.query("SELECT * FROM original_missing_owner_read_table")
            except sqlite3.Error as error:
                assert clock.monotonic_ns() < deadline
                assert writer._read_budget_error is None
                primary.append(error)
                raise

        def original_retirement(prefix: NativeAuditPrefix) -> None:
            if prefix is owner._audit_prefix:
                assert primary
                clock.advance_ns(deadline - clock.monotonic_ns())
                original_publish(prefix)
                postlude_errors.append(handles[0]._read_budget_error)
            else:
                original_publish(prefix)

        with monkeypatch.context() as retirement:
            retirement.setattr(NativeAuditPrefix, "publish", original_retirement)
            with pytest.raises(BaseExceptionGroup) as caught:
                await owner.run_read(missing_table, check=_check(owner, deadline, expiry))
        assert len(caught.value.exceptions) == 2
        assert primary[0].sqlite_errorcode == 1  # Native SQLITE_ERROR, independent wire value.
        assert caught.value.exceptions[0] is primary[0]
        assert caught.value.exceptions[1] is expiry
        assert postlude_errors == [expiry]
        assert await owner.run(lambda writer: writer._active_read_budget()) is None
        assert owner.observe_configuration(clock.monotonic_ns() + _WAIT_NS) is not None
        sequence = await owner.run(lambda writer: _append(writer, owner, "legacy FULL restored"))
        assert await owner.run(lambda writer: AuditLog(writer, clock).payload(sequence)) == {
            "marker": "legacy FULL restored"
        }

    asyncio.run(scenario())
