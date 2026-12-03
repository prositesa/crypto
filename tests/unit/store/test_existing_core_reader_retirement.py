"""UNRUN existing-Core reader custody controls; no PAPER/S11 or whole-phase claim.

Actual original Store/SQLite/Audit owners run in an owned child so fatal raw/FD
debt ends through real kernel process exit, without manual cleanup that conceals
HOLD. Driver seams delegate the original native operation before reporting the
controlled VFS-like failure. A reported raw-close failure is UNKNOWN even when
the delegated close returned; that case asserts retained custody, not a live RO
descriptor. The local MountSource is an explicit unit input, not NVMe evidence.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import sqlite3
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.support.owned_subprocess import run_owned  # noqa: E402
from tests.unit.store.runtime_support import Background  # noqa: E402
from tests.unit.store.support import STEP_1B_NS, local_disk_mounts  # noqa: E402
from trader.store import Store, WriterLock, core_database_settings  # noqa: E402
from trader.store.audit_db import AuditContext, AuditLog  # noqa: E402
from trader.store.migrate import migrate  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader_domain.clock import NS_PER_MS, ManualClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from sqlite3 import _Parameters

    from trader.store.connection import ReaderConnection, Row, WriterConnection
    from trader.store.reader_thread import ReaderThread

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
MARKER = "SELECT 'reader-retirement-boundary'"


def _contains(error: BaseException, expected: BaseException, seen: set[int] | None = None) -> bool:
    if error is expected:
        return True
    visited = set() if seen is None else seen
    if id(error) in visited:
        return False
    visited.add(id(error))
    if isinstance(error, BaseExceptionGroup) and any(
        _contains(child, expected, visited) for child in error.exceptions
    ):
        return True
    return any(
        cause is not None and _contains(cause, expected, visited)
        for cause in (error.__cause__, error.__context__)
    )


class NativeBoundary:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.armed = False
        self.failed = False
        self.entered, self.release = threading.Event(), threading.Event()
        self.violations: list[str] = []
        self.events: list[str] = []
        self.readers: list[ObservedConnection] = []
        self.writers: list[ObservedConnection] = []
        if mode in {"ioerr", "full"}:
            self.fault: BaseException = sqlite3.OperationalError("actual reader boundary failure")
            assert isinstance(self.fault, sqlite3.Error)
            self.fault.sqlite_errorcode = (
                sqlite3.SQLITE_IOERR if mode == "ioerr" else sqlite3.SQLITE_FULL
            )
        else:
            self.fault = OSError(errno.EIO, "actual reader cleanup boundary failure")


class ObservedConnection(sqlite3.Connection):
    boundary: NativeBoundary
    role: str
    marker_seen = False
    native_close_completed = False

    def execute(self, sql: str, parameters: _Parameters = (), /) -> sqlite3.Cursor:
        state = self.boundary
        if state.failed:
            state.violations.append(self.role + ":SQL:" + sql)
            raise AssertionError("native SQL attempted after reported reader storage failure")
        cursor = super().execute(sql, parameters)
        if self.role == "reader" and sql == MARKER:
            self.marker_seen = True
            if state.mode in {"ioerr", "full"}:
                # Actual original execute/close complete before the injected driver result.
                cursor.close()
                state.entered.set()
                if not state.release.wait(WAIT_S):
                    raise TimeoutError("native reader boundary was not released")
                state.failed = True
                state.events.append("reader-storage-failure")
                raise state.fault
        return cursor

    def set_progress_handler(self, handler: Callable[[], int | None] | None, count: int) -> None:
        state = self.boundary
        if state.failed:
            state.violations.append(self.role + ":progress")
            raise AssertionError("progress cleanup attempted after reported storage failure")
        super().set_progress_handler(handler, count)
        if (
            self.role == "reader"
            and self.marker_seen
            and handler is None
            and state.mode == "progress"
        ):
            state.failed = True
            state.events.append("reader-progress-failure")
            raise state.fault

    def close(self) -> None:
        state = self.boundary
        if state.failed:
            state.violations.append(self.role + ":close")
            raise AssertionError("raw close attempted after reported reader storage failure")
        super().close()
        self.native_close_completed = True
        state.events.append(self.role + ":native-close")
        if self.role == "reader" and state.mode == "close":
            state.failed = True
            state.events.append("reader-close-uncertain")
            raise state.fault


def _seed(data: Path, clock: ManualClock) -> None:
    with Store(clock, mounts=local_disk_mounts(data)) as store:
        writer = store.open_writer(core_database_settings(data))
        migrate(writer, clock)
        AuditLog(writer, clock).append(
            "fn23.original_reader_seed", {"value": 37}, AuditContext("SYSTEM", "test.reader.seed")
        )


def _open_owner(data: Path, clock: ManualClock) -> WriterThread:
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

    def check() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original Core startup deadline")

    owner = WriterThread.prepare_existing_core(
        core_database_settings(data),
        clock,
        store_factory=lambda: Store(clock, mounts=local_disk_mounts(data)),
        deadline_ns=deadline,
    )
    owner.start_existing_core(check=check)
    return owner


def _child_read(owner: WriterThread, state: NativeBoundary) -> None:
    def read(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
        check()
        return reader.query(MARKER)

    async def scenario() -> None:
        task = asyncio.create_task(owner.read_snapshot(read, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        if state.mode in {"ioerr", "full"}:
            try:
                assert await asyncio.to_thread(state.entered.wait, WAIT_S)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            finally:
                state.release.set()
        else:
            with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as caught:
                await task
            assert _contains(caught.value, state.fault)

    asyncio.run(scenario())


def _assert_late_read_failure(owner: WriterThread, state: NativeBoundary) -> ReaderThread:
    reader_owner = owner._reader
    assert reader_owner is not None
    job = reader_owner._existing_job
    assert job is not None
    assert job.future is not None
    with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as late:
        job.future.result(timeout=WAIT_S)
    assert _contains(late.value, state.fault)
    assert any(_contains(error, state.fault) for error in job.errors)
    assert job.store is not None
    assert job.store.existing_core_debt
    assert job.reader is not None
    assert job.reader.existing_core_debt
    assert len(state.readers) == 1
    assert state.readers[0].native_close_completed is (state.mode == "close")

    return reader_owner


def _failed_child(data: Path, clock: ManualClock, state: NativeBoundary) -> None:
    owner = _open_owner(data, clock)
    writer = owner.call(lambda original: original)
    operation = writer._existing_core_open
    assert operation is not None
    assert operation.pin_fd is not None
    pin = operation.pin_fd
    pinned = os.fstat(pin)
    pin_identity = pinned.st_dev, pinned.st_ino
    state.armed = True
    _child_read(owner, state)
    reader_owner = _assert_late_read_failure(owner, state)

    def mutate(original: WriterConnection) -> None:
        AuditLog(original, clock).append(
            "fn23.forbidden_after_reader_failure", {"value": 99}, AuditContext("SYSTEM", "test")
        )

    with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as mutation:
        owner.call(mutate)
    assert _contains(mutation.value, state.fault)
    mutable_store = owner._store
    native_store_close = Store.close

    def close_store(original: Store) -> None:
        if original is mutable_store:
            state.violations.append("dependent-writer-Store.close")
        native_store_close(original)

    with (
        patch.object(Store, "close", close_store),
        pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as retirement,
    ):
        owner.close()
    assert _contains(retirement.value, state.fault)
    assert reader_owner.existing_core_debt
    assert owner.existing_core_debt
    assert writer.lock_still_held()
    assert not writer.closed
    after = os.fstat(pin)
    assert (after.st_dev, after.st_ino) == pin_identity
    assert not state.writers[0].native_close_completed
    events = tuple(state.events)
    with (
        patch.object(Store, "close", close_store),
        pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as repeated,
    ):
        owner.close()
    assert repeated.value is retirement.value
    assert tuple(state.events) == events
    assert state.violations == []


def _healthy_child(data: Path, clock: ManualClock, state: NativeBoundary) -> None:
    owner = _open_owner(data, clock)
    state.armed = True
    # A new read has its OWN immutable budget after the startup budget expires.
    clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS + 1)

    async def scenario() -> None:
        assert await owner.read_snapshot(
            lambda reader, _check: AuditLog(reader, clock).payload(1),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == {"value": 37}

    try:
        asyncio.run(scenario())
    finally:
        owner.close()
    assert not owner.existing_core_debt
    assert owner._reader is not None
    assert not owner._reader.existing_core_debt
    assert state.violations == []
    assert all(connection.native_close_completed for connection in state.readers + state.writers)


def _prestart_child(data: Path, clock: ManualClock, state: NativeBoundary) -> None:
    """Queue behind the actual reader worker, then cancel/close before native claim."""
    owner = _open_owner(data, clock)
    reader_owner = owner._reader
    assert reader_owner is not None
    state.armed = True
    entered, release, admitted, closing = (threading.Event() for _ in range(4))

    def hold_worker() -> None:
        entered.set()
        if not release.wait(WAIT_S):
            raise TimeoutError("original reader pool was not released")

    pool = reader_owner._executor
    held = pool.submit(hold_worker)
    assert entered.wait(WAIT_S)
    native_submit, native_shutdown = pool.submit, pool.shutdown

    def submit[T, **P](fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        future = native_submit(fn, *args, **kwargs)
        admitted.set()
        return future

    def shutdown(wait: bool = True, *, cancel_futures: bool = False) -> None:
        closing.set()
        native_shutdown(wait=wait, cancel_futures=cancel_futures)

    async def scenario() -> None:
        with patch.object(pool, "submit", submit), patch.object(pool, "shutdown", shutdown):
            task = asyncio.create_task(
                owner.read_snapshot(
                    lambda reader, _check: reader.query(MARKER),
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            try:
                assert await asyncio.to_thread(admitted.wait, WAIT_S)
                if state.mode == "prestart_cancel":
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                closer = Background(owner.close, name="close-before-reader-claim")
                assert await asyncio.to_thread(closing.wait, WAIT_S)
                job = reader_owner._existing_job
                assert job is not None
                assert job.future is not None
                assert not job.future.done()
                assert job.reader is None
                assert job.store is None
            finally:
                release.set()
            held.result(timeout=WAIT_S)
            closer.result()
            if state.mode == "prestart_close":
                with pytest.raises(TimeoutError, match="ADMIN_READER_UNAVAILABLE"):
                    await task

    asyncio.run(scenario())
    _assert_prestart_retired(owner, reader_owner, data, clock, state)


def _assert_prestart_retired(
    owner: WriterThread,
    reader_owner: ReaderThread,
    data: Path,
    clock: ManualClock,
    state: NativeBoundary,
) -> None:
    job = reader_owner._existing_job
    assert job is not None
    assert job.future is not None
    with pytest.raises(TimeoutError, match="ADMIN_READER_UNAVAILABLE"):
        job.future.result(timeout=WAIT_S)
    assert job.reader is None
    assert job.store is None
    assert not reader_owner.existing_core_debt
    assert not owner.existing_core_debt
    assert state.readers == []
    assert state.violations == []
    lock = WriterLock(core_database_settings(data).path, clock)
    try:
        lock.acquire(create_database=False)
        assert lock.verify_still_held()
    finally:
        lock.release()


def _run_child(data: Path, mode: str) -> None:
    clock = ManualClock(STEP_1B_NS)
    _seed(data, clock)
    state = NativeBoundary(mode)
    native_connect = sqlite3.connect

    def connect(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        connection = native_connect(
            database, uri=uri, timeout=timeout, autocommit=autocommit, factory=ObservedConnection
        )
        assert isinstance(connection, ObservedConnection)
        connection.boundary = state
        connection.role = "reader" if state.armed else "probe"
        if "mode=rw" in database:
            connection.role = "writer"
            state.writers.append(connection)
        elif state.armed:
            state.readers.append(connection)
        return connection

    with (
        patch("trader.store.store.SystemMounts", return_value=local_disk_mounts(data)),
        patch.object(sqlite3, "connect", connect),
    ):
        if mode == "healthy":
            _healthy_child(data, clock, state)
        elif mode in {"prestart_cancel", "prestart_close"}:
            _prestart_child(data, clock, state)
        else:
            _failed_child(data, clock, state)
    sys.stdout.write(json.dumps({"mode": mode, "native_component_assertions": "completed"}) + "\n")
    sys.stdout.flush()
    # Fatal raw custody remains real until kernel exit; no SQLite destructor/manual cleanup.
    os._exit(0)


@pytest.mark.parametrize(
    "mode", ["ioerr", "full", "progress", "close", "healthy", "prestart_cancel", "prestart_close"]
)
def test_actual_existing_core_reader_retirement_prefix(tmp_path: Path, mode: str) -> None:
    data = tmp_path / "data"
    data.mkdir(mode=0o700)
    result = run_owned(
        [
            sys.executable,
            "-X",
            "utf8",
            str(Path(__file__).resolve()),
            "--reader-case",
            mode,
            str(data),
        ],
        cwd=ROOT,
        timeout_s=WAIT_S,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {"mode": mode, "native_component_assertions": "completed"}
    # run_owned actually joined/reaped the child; the original kernel locks may now reacquire.
    clock = ManualClock(STEP_1B_NS)
    with Store(clock, mounts=local_disk_mounts(data)) as reopened:
        writer = reopened.open_writer(core_database_settings(data), wait_for_dead_holder=True)
        migrate(writer, clock)
        audit = AuditLog(writer, clock)
        assert audit.verify().sequence == 1
        assert audit.rows_with_prefix("fn23.") == (("fn23.original_reader_seed", {"value": 37}),)
        assert writer.query("PRAGMA quick_check") == [("ok",)]


if __name__ == "__main__":
    assert len(sys.argv) == 4
    assert sys.argv[1] == "--reader-case"
    _run_child(Path(sys.argv[3]), sys.argv[2])
