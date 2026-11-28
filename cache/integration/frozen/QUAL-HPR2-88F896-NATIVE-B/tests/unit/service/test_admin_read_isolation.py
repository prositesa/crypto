"""Actual factory/SQLite queue isolation; hooks delay work, never supply financial data.

The runtime's journal_timeout_ms becomes the read's real-time asyncio.timeout in compose_admin.
Functional tests use the patient FUNCTIONAL_JOURNAL_WAIT_MS (tests/support/journal_wait.py: one
loaded FULL COMMIT can take the whole 500 ms). Only tests whose SUBJECT is that read budget (the
real timeout, the clock expiry and the in-history clock check) ask for READ_BUDGET_MS through the
indirect runtime parameter.
"""

import asyncio
from collections.abc import Iterator
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414
from tests.unit.store.support import timeout_s
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_composition import compose_admin
from trader_domain.admin_wire import OrdersListRequest, ReadReply, RefusedReply
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.risk_intent import RiskBook

# The product read budget (exec.journal.db_timeout_ms), only where it IS the test's subject.
READ_BUDGET_MS = 500


@pytest.fixture
def runtime(data_dir: Path, request: pytest.FixtureRequest) -> Iterator[ExecutionStoreRuntime]:
    wait_ms = getattr(request, "param", FUNCTIONAL_JOURNAL_WAIT_MS)
    assert wait_ms in {FUNCTIONAL_JOURNAL_WAIT_MS, READ_BUDGET_MS}
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=wait_ms
    )
    try:
        store.open_writer(core_database_settings(data_dir), wait_for_dead_holder=True)
        DbJournal(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(make_record())
        yield store
    finally:
        store.close()


def orders() -> OrdersListRequest:
    return OrdersListRequest(
        v=1, request_id="isolation", verb="orders.list", book=RiskBook.LIVE, limit=500
    )


async def retired(runtime: ExecutionStoreRuntime) -> None:
    async with asyncio.timeout(timeout_s()):
        while runtime.core_writer._reader._admission.locked():  # noqa: ASYNC110
            await asyncio.sleep(0)


def gate_queries(monkeypatch: pytest.MonkeyPatch) -> tuple[Event, Event, list[type[Any]]]:
    entered, release = Event(), Event()
    handles: list[type[Any]] = []
    for cls in (WriterConnection, ReaderConnection):
        original = cls.query

        def gated(self: Any, sql: str, params: Any = (), *, query: Any = original) -> Any:
            result = query(self, sql, params)
            if "FROM audit_log WHERE seq>" in sql and not entered.is_set():
                handles.append(type(self))
                entered.set()
                assert release.wait(timeout_s())
            return result

        monkeypatch.setattr(cls, "query", gated)
    return entered, release, handles


def test_real_admin_snapshot_does_not_occupy_execution_writer_after_admission(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = compose_admin(runtime)
    entered, release, handles = gate_queries(monkeypatch)

    async def scenario() -> None:
        pending = asyncio.create_task(api.handle(1002, orders()))
        try:
            assert await asyncio.to_thread(entered.wait, timeout_s())
            # Same causal scenario on old source: actual admin read owns WriterThread, so
            # this reserve cannot finish before release (the gate times out and the read
            # fails on WriterConnection). Patient functional wait: one loaded FULL COMMIT
            # alone can outlast the product's 500 ms, which is not this test's subject.
            await asyncio.to_thread(
                DbJournal(runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve,
                make_record(1),
            )
            assert not release.is_set()
            assert handles == [ReaderConnection]
        finally:
            release.set()
            await pending
        await retired(runtime)
        current = await api.handle(1002, orders())
        assert isinstance(current, ReadReply)
        assert len(current.rows) == 2

    asyncio.run(scenario())


@pytest.mark.parametrize("moment", ["before-admission", "inflight"])
def test_equal_reading_foreign_clock_never_replaces_native_read_owner_clock(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    owner = runtime.core_writer
    original = owner.clock
    foreign = ManualClock(original.now_utc_ns(), original.monotonic_ns())
    assert foreign is not original
    assert foreign.monotonic_ns() == original.monotonic_ns()
    api = compose_admin(runtime)
    entered, release, _ = gate_queries(monkeypatch)

    async def scenario() -> None:
        pending: asyncio.Task[Any] | None = None
        try:
            if moment == "inflight":
                pending = asyncio.create_task(api.handle(1002, orders()))
                assert await asyncio.to_thread(entered.wait, timeout_s())
            owner.clock = foreign
            # Both genuine clocks still read equally: identity alone must refuse.
            assert foreign.monotonic_ns() == original.monotonic_ns()
            release.set()
            reply = await api.handle(1002, orders()) if pending is None else await pending
            assert isinstance(reply, RefusedReply)
        finally:
            release.set()
            if pending is not None and not pending.done():
                await pending
            owner.clock = original
        await retired(runtime)
        assert isinstance(await api.handle(1002, orders()), ReadReply)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("finish", "runtime"),
    [
        pytest.param("cancel", FUNCTIONAL_JOURNAL_WAIT_MS, id="cancel"),
        pytest.param("timeout", READ_BUDGET_MS, id="timeout"),
        pytest.param("clock-expiry", READ_BUDGET_MS, id="clock-expiry"),
        pytest.param("close", FUNCTIONAL_JOURNAL_WAIT_MS, id="close"),
    ],
    indirect=["runtime"],
)
def test_active_read_retires_without_late_result_and_writer_stays_usable(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, finish: str
) -> None:
    api = compose_admin(runtime)
    entered, release, handles = gate_queries(monkeypatch)

    async def scenario() -> None:
        pending = asyncio.create_task(api.handle(1002, orders()))
        closing: asyncio.Task[None] | None = None
        try:
            assert await asyncio.to_thread(entered.wait, timeout_s())
            # Single admission, not queued work. Concurrent read is refused immediately.
            assert isinstance(await api.handle(1002, orders()), RefusedReply)
            if finish == "cancel":
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            elif finish == "timeout":
                assert isinstance(await pending, RefusedReply)
            elif finish == "clock-expiry":
                clock = runtime.clock
                assert isinstance(clock, ManualClock)
                clock.advance_ns(runtime.journal_timeout_ms * NS_PER_MS)
            else:
                closing = asyncio.create_task(asyncio.to_thread(runtime.close))
                async with asyncio.timeout(timeout_s()):
                    while not runtime._closed:  # noqa: ASYNC110
                        await asyncio.sleep(0)
            assert handles == [ReaderConnection]
            if finish != "close":
                await asyncio.to_thread(
                    DbJournal(runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve,
                    make_record(2),
                )
        finally:
            release.set()
            if not pending.cancelled():
                result = await pending
                assert isinstance(result, RefusedReply)
            if closing is not None:
                await closing
        if finish != "close":
            # Reap the admitted operation before proving fresh subsequent admission.
            await retired(runtime)
            assert isinstance(await api.handle(1002, orders()), ReadReply)

    asyncio.run(scenario())


@pytest.mark.parametrize("runtime", [pytest.param(READ_BUDGET_MS, id="read-budget")], indirect=True)
def test_reader_full_audit_verification_honours_same_clock_inside_python_history(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader.store import audit_db  # noqa: PLC0415 - scoped real codec instrumentation

    api = compose_admin(runtime)
    original = audit_db._body
    calls = 0

    def advance(value: dict[str, object]) -> Any:
        nonlocal calls
        result = original(value)
        calls += 1
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(runtime.journal_timeout_ms * NS_PER_MS)
        return result

    monkeypatch.setattr(audit_db, "_body", advance)
    reply = asyncio.run(api.handle(1002, orders()))
    assert isinstance(reply, RefusedReply)
    assert calls > 0


def test_readonly_snapshot_keeps_audit_and_rows_together_during_real_commit(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = compose_admin(runtime)
    entered, release, _ = gate_queries(monkeypatch)

    async def scenario() -> None:
        pending = asyncio.create_task(api.handle(1002, orders()))
        try:
            assert await asyncio.to_thread(entered.wait, timeout_s())
            await asyncio.to_thread(
                DbJournal(runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve,
                make_record(3),
            )
        finally:
            release.set()
        first = await pending
        assert isinstance(first, ReadReply)
        assert len(first.rows) == 1
        second = await api.handle(1002, orders())
        assert isinstance(second, ReadReply)
        assert len(second.rows) == 2
        assert (
            runtime.core_writer.call(
                lambda writer: AuditLog(writer, runtime.clock).verify().sequence
            )
            >= 3
        )

    asyncio.run(scenario())


def test_same_clock_rollback_between_admission_and_worker_never_lends_budget(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = runtime.core_writer
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(1000)
    admitted = clock.monotonic_ns()
    api = compose_admin(runtime)
    reader_type = type(owner._reader)
    original_work = reader_type._work
    entered, release = Event(), Event()

    def handoff(self: Any, *args: Any, **kwargs: Any) -> Any:
        entered.set()
        assert release.wait(timeout_s())
        return original_work(self, *args, **kwargs)

    monkeypatch.setattr(reader_type, "_work", handoff)

    async def scenario() -> None:
        pending = asyncio.create_task(api.handle(1002, orders()))
        try:
            assert await asyncio.to_thread(entered.wait, timeout_s())
            assert owner.clock is clock
            # Fault the SAME original ManualClock backing state after real admission.
            # Its public advance API refuses rollback; no Clock or DB is substituted.
            monkeypatch.setattr(clock, "_monotonic_ns", admitted - 900)
            assert clock.monotonic_ns() < admitted
            release.set()
            assert isinstance(await pending, RefusedReply)
        finally:
            release.set()
            if not pending.done():
                await pending
            monkeypatch.setattr(clock, "_monotonic_ns", admitted)
        await retired(runtime)
        assert isinstance(await api.handle(1002, orders()), ReadReply)

    asyncio.run(scenario())
