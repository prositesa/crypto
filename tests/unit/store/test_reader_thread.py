"""Generic real Store snapshots: ownership, lifecycle and independent writer progress."""

import asyncio
import sqlite3
import threading
import weakref
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Never, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from trader.store import (
    DatabaseSettings,
    ReaderConnection,
    ReadOnlyViolationError,
    Row,
    WriterConnection,
)
from trader.store.journal_db import DbJournal
from trader.store.migrate import MigrationError
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import ManualClock


@pytest.fixture
def owner(core_settings: DatabaseSettings, clock: ManualClock) -> Iterator[WriterThread]:
    current = WriterThread(core_settings, clock)
    try:
        yield current
    finally:
        current.close()


class Gate:
    def __init__(self) -> None:
        self.entered, self.release = threading.Event(), threading.Event()

    def pause(self) -> None:
        self.entered.set()
        assert self.release.wait(5), "test gate not released"

    async def started(self) -> None:
        assert await asyncio.to_thread(self.entered.wait, 5)


def entry_gate(owner: WriterThread, monkeypatch: pytest.MonkeyPatch, gate: Gate) -> None:
    original = owner._reader._work

    def work[T](
        operation: Callable[[ReaderConnection, Callable[[], None]], T],
        deadline: int,
        cancelled: threading.Event,
        admitted: int,
    ) -> tuple[T, Callable[[], None]]:
        gate.pause()
        return original(operation, deadline, cancelled, admitted)

    monkeypatch.setattr(owner._reader, "_work", work)


def one(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
    check()
    return reader.query("SELECT 41")


def drained(owner: WriterThread) -> None:
    lock = owner._reader._admission
    assert lock.acquire(timeout=5)
    lock.release()


def test_actual_snapshot_does_not_occupy_dbjournal_500_or_queue_other_reads(
    owner: WriterThread,
) -> None:
    gate, handles = Gate(), []

    def held(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        handles.append(reader)
        assert threading.get_ident() != owner._owner
        assert reader.pragma_problems() == []
        assert reader.checkpoint_is_refused()
        assert reader.query("SELECT COUNT(*) FROM dispatch") == [(0,)]
        gate.pause()
        check()
        return reader.query("SELECT COUNT(*) FROM dispatch")

    async def scenario() -> None:
        pending = asyncio.create_task(owner.read_snapshot(held, timeout_ms=500))
        try:
            await gate.started()
            with pytest.raises(TimeoutError, match="ADMIN_READER_UNAVAILABLE"):
                await owner.read_snapshot(one, timeout_ms=500)
            # Patient functional writer wait: on a loaded volume one FULL COMMIT alone can
            # outlast 500 ms. The reserve still completes while the snapshot is held, which a
            # snapshot owning the writer could never allow (it waits for the gate release).
            journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            record = make_record(7)
            await asyncio.to_thread(journal.reserve, record)
            assert tuple(journal.load_keys()) == (record.key,)
            assert not gate.release.is_set()
            assert not pending.done()
        finally:
            gate.release.set()
        assert await pending == [(0,)]
        assert handles[0].closed
        assert await owner.read_snapshot(
            lambda reader, _: reader.query("SELECT COUNT(*) FROM dispatch"), timeout_ms=500
        ) == [(1,)]

    asyncio.run(scenario())


@pytest.mark.parametrize("phase", ["before", "inflight"])
def test_cancellation_retains_admission_until_real_worker_cleanup(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    gate, handles = Gate(), []
    if phase == "before":
        entry_gate(owner, monkeypatch, gate)

    def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        handles.append(reader)
        if phase == "inflight":
            gate.pause()
        return one(reader, check)

    async def scenario() -> None:
        task = asyncio.create_task(owner.read_snapshot(operation, timeout_ms=500))
        try:
            await gate.started()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(TimeoutError, match="UNAVAILABLE"):
                await owner.read_snapshot(one, timeout_ms=500)
        finally:
            gate.release.set()
            await asyncio.gather(task, return_exceptions=True)
        await asyncio.to_thread(drained, owner)
        assert bool(handles) is (phase == "inflight")
        assert all(reader.closed for reader in handles)
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


class EqualClock(ManualClock):
    def __hash__(self) -> Never:
        raise TypeError("unhashable equal clock")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ManualClock)


@pytest.mark.parametrize("phase", ["entry", "inflight"])
@pytest.mark.parametrize(
    "fault", ["rollback", "clock", "writer", "store", "database", "settings", "schema"]
)
def test_admission_clock_and_exact_owner_generation_are_fenced(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, fault: str, phase: str
) -> None:
    gate = Gate()
    clock.advance_ns(2_000_000)
    if phase == "entry":
        entry_gate(owner, monkeypatch, gate)

    def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        if phase == "inflight":
            gate.pause()
        return one(reader, check)

    async def scenario() -> None:
        task = asyncio.create_task(owner.read_snapshot(operation, timeout_ms=500))
        try:
            await gate.started()
            with monkeypatch.context() as change:
                if fault == "rollback":
                    change.setattr(clock, "_monotonic_ns", 1_000_000)
                else:
                    field = {"clock": "clock", "settings": "settings", "schema": "schema"}.get(
                        fault, "_" + fault
                    )
                    value: object = object()
                    if fault == "clock":
                        value = EqualClock(clock.now_utc_ns(), clock.monotonic_ns())
                        assert value == clock
                    elif fault == "settings":
                        value = owner.settings.model_copy(
                            update={"busy_timeout_ms": owner.settings.busy_timeout_ms + 1}
                        )
                    elif fault == "schema":
                        value = replace(owner.schema, version=owner.schema.version + 1)
                    change.setattr(owner, field, value)
                gate.release.set()
                with pytest.raises(TimeoutError):
                    await task
        finally:
            gate.release.set()
            await asyncio.gather(task, return_exceptions=True)
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["file", "schema"])
def test_actual_file_or_schema_change_refuses_then_recovers(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    gate = Gate()
    entry_gate(owner, monkeypatch, gate)
    path, moved = owner.settings.path, owner.settings.path.with_suffix(".held")

    async def scenario() -> None:
        task = asyncio.create_task(owner.read_snapshot(one, timeout_ms=500))
        try:
            await gate.started()
            if fault == "file":
                path.rename(moved)
            else:
                owner.call(
                    lambda writer: writer.execute("CREATE TABLE reader_probe(n INTEGER) STRICT")
                )
            gate.release.set()
            with pytest.raises((ValueError, MigrationError)):
                await task
        finally:
            gate.release.set()
            await asyncio.gather(task, return_exceptions=True)
            if moved.exists():
                moved.rename(path)
            if fault == "schema":
                owner.call(lambda writer: writer.execute("DROP TABLE IF EXISTS reader_probe"))
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["sql", "readonly", "submit", "deadline"])
def test_operation_or_submit_errors_release_real_resources_and_recover(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    handles: list[ReaderConnection] = []

    def operation(reader: ReaderConnection, _check: Callable[[], None]) -> list[Row]:
        handles.append(reader)
        if fault == "deadline":
            clock.advance_ns(500_000_000)
            return [(99,)]
        return reader.query(
            "SELECT * FROM absent_reader_table"
            if fault == "sql"
            else "DELETE FROM schema_migrations"
        )

    def unavailable(*_args: object, **_kwargs: object) -> Never:
        raise RuntimeError("actual submission refused")

    async def scenario() -> None:
        with monkeypatch.context() as change:
            if fault == "submit":
                change.setattr(owner._reader._executor, "submit", unavailable)
            expected = {
                "sql": sqlite3.OperationalError,
                "readonly": ReadOnlyViolationError,
                "submit": RuntimeError,
                "deadline": TimeoutError,
            }[fault]
            with pytest.raises(expected) as raised:
                await owner.read_snapshot(operation, timeout_ms=500)
            assert type(raised.value) is expected
        assert bool(handles) is (fault != "submit")
        assert all(reader.closed for reader in handles)
        assert owner._reader._active is None
        if fault == "submit":
            with pytest.raises(TimeoutError, match="UNAVAILABLE"):
                await owner.read_snapshot(one, timeout_ms=500)
            journal, record = (
                DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                make_record(12),
            )
            await asyncio.to_thread(journal.reserve, record)
            assert tuple(journal.load_keys()) == (record.key,)
            owner.close()
            reopened = WriterThread(owner.settings, clock)
            try:
                assert await reopened.read_snapshot(one, timeout_ms=500) == [(41,)]
            finally:
                reopened.close()
        else:
            assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


@pytest.mark.parametrize("budget", [True, 0, -1, 1.0])
def test_invalid_caller_budget_never_enters_callback(owner: WriterThread, budget: object) -> None:
    async def scenario() -> None:
        with pytest.raises(TimeoutError, match="BUDGET_REFUSED"):
            await owner.read_snapshot(one, timeout_ms=cast("int", budget))
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


def test_reader_callback_cannot_close_either_owner_or_join_itself(owner: WriterThread) -> None:
    def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        with pytest.raises(WriterClosedError, match="CANNOT_JOIN"):
            owner.close()
        with pytest.raises(RuntimeError, match="CANNOT_JOIN_OWN_READER"):
            owner._reader.close()
        assert not owner._closed
        assert not owner._reader._closed
        assert owner.call(lambda writer: writer.query("SELECT 7")) == [(7,)]
        return one(reader, check)

    async def scenario() -> None:
        assert await owner.read_snapshot(operation, timeout_ms=500) == [(41,)]
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


def database_fds(prefix: str) -> list[str]:
    targets: list[str] = []
    for fd in Path("/proc/self/fd").iterdir():
        try:
            target = str(fd.readlink())
        except FileNotFoundError:
            continue  # a concurrently closed descriptor is no longer owned
        if target.startswith(prefix):
            targets.append(target)
    return targets


def test_close_cancels_then_joins_real_reader_and_writer_and_releases_database_fds(
    owner: WriterThread,
) -> None:
    gate = Gate()
    threads = [owner.call(lambda _: threading.current_thread())]

    def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        threads.append(threading.current_thread())
        gate.pause()
        return one(reader, check)

    async def scenario() -> None:
        task = asyncio.create_task(owner.read_snapshot(operation, timeout_ms=500))
        closing: asyncio.Task[None] | None = None
        try:
            await gate.started()
            active = owner._reader._active
            assert active is not None
            closing = asyncio.create_task(asyncio.to_thread(owner.close))
            assert await asyncio.to_thread(active.wait, 5)
            assert not closing.done()
        finally:
            gate.release.set()
            with pytest.raises(TimeoutError):
                await task
            if closing is not None:
                await closing
        assert len(threads) == 2
        assert all(not thread.is_alive() for thread in threads)
        assert await asyncio.to_thread(database_fds, str(owner.settings.path)) == []
        with pytest.raises(WriterClosedError):
            await owner.read_snapshot(one, timeout_ms=500)

    asyncio.run(scenario())


def test_reader_construction_failure_closes_real_writer_and_lock(
    core_settings: DatabaseSettings, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(*_args: object, **_kwargs: object) -> Never:
        raise RuntimeError("reader construction refused")

    with monkeypatch.context() as change:
        change.setattr(WriterThread, "_make_reader", unavailable)
        with pytest.raises(RuntimeError, match="reader construction refused"):
            WriterThread(core_settings, clock)
    recovered = WriterThread(core_settings, clock)
    try:
        assert recovered.call(lambda writer: writer.query("SELECT 8")) == [(8,)]
    finally:
        recovered.close()


def refusing_owned_start(
    executor: ThreadPoolExecutor, attempted: list[threading.Thread]
) -> Callable[[threading.Thread], None]:
    actual_start = threading.Thread.start

    def refuse_owned_start(thread: threading.Thread) -> None:
        args = getattr(thread, "_args", ())
        if args and isinstance(args[0], weakref.ReferenceType) and args[0]() is executor:
            assert executor._work_queue.qsize() > 0
            attempted.append(thread)
            raise RuntimeError("native reader thread start refused")
        actual_start(thread)

    return refuse_owned_start


@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_native_thread_start_failure_after_enqueue_retires_only_reader_until_owner_reopen(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, cleanup_failure: bool
) -> None:
    executor = owner._reader._executor
    writer_thread = owner.call(lambda _: threading.current_thread())
    attempted: list[threading.Thread] = []
    calls: list[str] = []

    def refuse_cleanup(*_args: object, **_kwargs: object) -> Never:
        raise OSError("reader cleanup refused")

    def orphan(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        calls.append("failed-submit-callback")
        return one(reader, check)

    async def scenario() -> None:
        with monkeypatch.context() as change:
            change.setattr(threading.Thread, "start", refusing_owned_start(executor, attempted))
            assert await asyncio.to_thread(lambda: 7) == 7
            if cleanup_failure:
                change.setattr(executor, "shutdown", refuse_cleanup)
            with pytest.raises(RuntimeError, match="native reader thread start refused") as error:
                await owner.read_snapshot(orphan, timeout_ms=500)
            if cleanup_failure:
                assert isinstance(error.value.__cause__, OSError)
        assert len(attempted) == 1
        assert calls == []
        queued = executor._work_queue.qsize()
        for _ in range(3):
            with pytest.raises(TimeoutError, match="UNAVAILABLE"):
                await owner.read_snapshot(orphan, timeout_ms=500)
            assert executor._work_queue.qsize() == queued
            assert owner._reader._executor is executor
        assert calls == []
        assert owner._reader._active is None
        assert not owner._reader._admission.locked()
        journal, record = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), make_record(13)
        await asyncio.to_thread(journal.reserve, record)
        assert tuple(journal.load_keys()) == (record.key,)
        owner.close()
        assert not writer_thread.is_alive()
        assert all(not thread.is_alive() for thread in attempted)
        assert calls == []
        assert await asyncio.to_thread(database_fds, str(owner.settings.path)) == []
        reopened = WriterThread(owner.settings, owner.clock)
        try:
            assert reopened._reader._executor is not executor
            assert await reopened.read_snapshot(
                lambda reader, _: reader.query("SELECT COUNT(*) FROM dispatch"), timeout_ms=500
            ) == [(1,)]
        finally:
            reopened.close()

    asyncio.run(scenario())


def test_held_financial_writer_does_not_consume_reader_budget_waiting_for_metadata(
    owner: WriterThread,
) -> None:
    from trader.store.audit_db import AuditContext, AuditLog  # noqa: PLC0415 - actual audit path

    expected = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "ONE", {}, AuditContext("SYSTEM", "test.metadata-busy")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    gate = Gate()

    async def scenario() -> None:
        blocked = asyncio.create_task(owner.run(lambda _writer: gate.pause()))
        try:
            await gate.started()
            actual = await owner.read_snapshot(
                lambda reader, check: AuditLog(reader, owner.clock, abort_check=check).verify_new(),
                timeout_ms=500,
            )
            assert actual == expected
            assert not gate.release.is_set()
            assert not blocked.done()
            assert owner._audit_future is None
        finally:
            gate.release.set()
            await blocked
        assert await owner.read_snapshot(one, timeout_ms=500) == [(41,)]

    asyncio.run(scenario())


def test_running_old_metadata_cannot_attest_a_later_snapshot(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader.store import audit_db  # noqa: PLC0415 - transparent native codec instrumentation
    from trader.store.audit_db import AuditContext, AuditLog  # noqa: PLC0415
    from trader_domain.risk_records import JsonObject  # noqa: PLC0415

    for action in ("ONE", "TWO", "THREE"):

        def append_row(writer: WriterConnection, name: str = action) -> None:
            AuditLog(writer, owner.clock).append(
                name, {}, AuditContext("SYSTEM", "test.started-metadata")
            )

        owner.call(append_row, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    gate = Gate()
    prefix = owner._audit_prefix
    original_observe, original_body = prefix.observe, audit_db._body
    checked: list[object] = []

    def held() -> object | None:
        gate.pause()  # The actual metadata worker has already marked itself started.
        return original_observe()

    def counted(values: dict[str, object]) -> JsonObject:
        checked.append(values["seq"])
        return original_body(values)

    monkeypatch.setattr(prefix, "observe", held)
    monkeypatch.setattr(audit_db, "_body", counted)

    async def read_head() -> object:
        return await owner.read_snapshot(
            lambda reader, check: AuditLog(reader, owner.clock, abort_check=check).verify_new(),
            timeout_ms=500,
        )

    async def scenario() -> None:
        first = asyncio.create_task(read_head())
        retained = None
        try:
            await gate.started()
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            await asyncio.to_thread(drained, owner)
            retained = owner._audit_future
            assert retained is not None
            assert not retained.done()
            # Independent original full verification remains usable. A running
            # observation from the old snapshot supplies no freshness authority.
            assert await read_head() is not None
            assert len(checked) == 3
            assert owner._audit_future is retained
            assert not retained.done()
        finally:
            gate.release.set()
            if not first.done():
                first.cancel()
            await asyncio.gather(first, return_exceptions=True)
            await asyncio.to_thread(drained, owner)
        assert retained is not None
        assert await asyncio.to_thread(retained.result, 5) is None
        monkeypatch.setattr(prefix, "observe", original_observe)
        checked.clear()
        assert await read_head() is not None
        assert len(checked) == 1

    asyncio.run(scenario())


def test_prestart_metadata_pause_coalesces_canceled_readers_into_one_owned_future(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATA scheduler pause before the real metadata observer's first instruction."""
    from trader.store.audit_db import AuditContext, AuditLog  # noqa: PLC0415

    expected = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "ONE", {}, AuditContext("SYSTEM", "test.metadata-coalesce")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    gate, requested = Gate(), threading.Event()
    original_worker, original_request = owner._observe_audit_prefix, owner.observe_audit_prefix

    def prestart(started: threading.Event) -> object | None:
        gate.pause()
        return original_worker(started)

    def notified(deadline_ns: int, *, not_before_ns: int) -> object | None:
        requested.set()
        return original_request(deadline_ns, not_before_ns=not_before_ns)

    monkeypatch.setattr(owner, "_observe_audit_prefix", prestart)
    monkeypatch.setattr(owner, "observe_audit_prefix", notified)

    async def scenario() -> None:
        retained = None
        tasks: list[asyncio.Task[object]] = []
        try:
            for _index in range(3):
                requested.clear()
                task = asyncio.create_task(
                    owner.read_snapshot(
                        lambda reader, check: AuditLog(
                            reader, owner.clock, abort_check=check
                        ).verify_new(),
                        timeout_ms=20,
                    )
                )
                tasks.append(task)
                assert await asyncio.to_thread(requested.wait, 5)
                await gate.started()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                await asyncio.to_thread(drained, owner)
                if retained is None:
                    retained = owner._audit_future
                assert retained is not None
                assert owner._audit_future is retained
                assert not retained.done()
        finally:
            gate.release.set()
            for pending in tasks:
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.to_thread(drained, owner)
        assert retained is not None
        assert await asyncio.to_thread(retained.result, 5) is None
        monkeypatch.setattr(owner, "_observe_audit_prefix", original_worker)
        actual = await owner.read_snapshot(
            lambda reader, check: AuditLog(reader, owner.clock, abort_check=check).verify_new(),
            timeout_ms=500,
        )
        assert actual == expected
        current = owner._audit_future
        assert current is not None
        assert current is not retained
        assert current.done()

    asyncio.run(scenario())
