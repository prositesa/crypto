"""Original snapshot-worker component controls; Linux behavior is UNRUN here.

The owned child keeps real fatal raw/FD debt until kernel exit. Native seams first
perform the original operation, then report the controlled VFS-like error. These
controls establish worker/completion/failure lifetimes, not service scheduling,
premigration commissioning, PAPER lifecycle or whole Phase19 acceptance.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import sqlite3
import stat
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
from tests.support.owned_subprocess import DescendantOwner, run_owned  # noqa: E402
from tests.unit.store.support import STEP_1B_NS, local_disk_mounts  # noqa: E402
from trader.store import Store, WriterLock, core_database_settings  # noqa: E402
from trader.store.audit_db import AuditContext, AuditLog  # noqa: E402
from trader.store.migrate import migrate  # noqa: E402
from trader.store.snapshot_owner import SQLiteSnapshotOwner  # noqa: E402
from trader.store.snapshots import (  # noqa: E402
    Directory,
    DurableIO,
    MissingSnapshotHookError,
    SnapshotBudget,
    SnapshotDeadlineError,
    SnapshotDurabilityError,
)
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader_domain.backup_model import (  # noqa: E402
    KIND_DIRECTORIES,
    SNAPSHOT_ROOT,
    PreActivationReason,
    PreActivationRequest,
    SnapshotKind,
    marker_name,
    snapshot_name,
)
from trader_domain.clock import NS_PER_MS, ManualClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from sqlite3 import _Parameters

    from trader.store.connection import WriterConnection
    from trader.store.reader_thread import ReaderThread

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
NOW_MS = 1_700_000_000_000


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


def _seed(data: Path, clock: ManualClock) -> None:
    with Store(clock, mounts=local_disk_mounts(data)) as store:
        writer = store.open_writer(core_database_settings(data))
        migrate(writer, clock)
        AuditLog(writer, clock).append(
            "fn27.worker_seed", {"value": 37}, AuditContext("SYSTEM", "test.snapshot.seed")
        )


def _open(data: Path, clock: ManualClock) -> WriterThread:
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

    def check() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original startup deadline")

    owner = WriterThread.prepare_existing_core(
        core_database_settings(data),
        clock,
        store_factory=lambda: Store(clock, mounts=local_disk_mounts(data)),
        deadline_ns=deadline,
    )
    owner.start_existing_core(check=check)
    return owner


def _budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, threading.Event()
    )


class NativeBoundary:
    def __init__(self) -> None:
        self.failed = False
        self.fault = OSError(errno.EIO, "actual snapshot native boundary failure")
        self.entered, self.release, self.published = (threading.Event() for _ in range(3))
        self.violations: list[str] = []
        self.vacuum_threads: list[int] = []
        self.vacuum_transactions: list[bool] = []
        self.close_threads: list[int] = []


class ObservedConnection(sqlite3.Connection):
    boundary: NativeBoundary

    def execute(self, sql: str, parameters: _Parameters = (), /) -> sqlite3.Cursor:
        state = self.boundary
        if state.failed:
            state.violations.append(sql)
            raise AssertionError("native SQL after reported storage failure")
        if sql.startswith("VACUUM main INTO"):
            state.vacuum_threads.append(threading.get_ident())
            state.vacuum_transactions.append(self.in_transaction)
        return super().execute(sql, parameters)


def _mutate(owner: WriterThread, clock: ManualClock) -> None:
    def operation(writer: WriterConnection) -> None:
        AuditLog(writer, clock).append(
            "fn27.forbidden_after_failure", {"value": 99}, AuditContext("SYSTEM", "test.snapshot")
        )

    owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _healthy(owner: WriterThread, clock: ManualClock, state: NativeBoundary) -> None:
    async def scenario() -> None:
        results = await owner.run_snapshot_due(
            now_utc_ms=NOW_MS, interval_h=1, budget=_budget(clock)
        )
        assert results
        assert (
            await owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=_budget(clock))
            == ()
        )
        request = PreActivationRequest(PreActivationReason.ACTIVATION, NOW_MS + 1)
        result = await owner.snapshot_before_change(
            request=request, created_utc_ms=NOW_MS + 1, budget=_budget(clock)
        )
        reader = owner._reader
        assert reader is not None
        cycle = reader._snapshot_cycle
        assert cycle is not None
        assert cycle.before_change_results == ((request, result),)
        assert await owner.read_snapshot(
            lambda connection, _check: connection.query("PRAGMA quick_check"),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [("ok",)]
        with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
            await owner.read_snapshot(
                lambda connection, _check: connection.query("SELECT 1"),
                timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                not_after_ns=clock.monotonic_ns(),
            )
        expired = SnapshotBudget(clock, clock.monotonic_ns(), threading.Event())
        with pytest.raises(SnapshotDeadlineError):
            await owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=expired)
        assert await owner.read_snapshot(
            lambda connection, _check: connection.query("SELECT 1"),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]

    try:
        asyncio.run(scenario())
    finally:
        owner.close()
    assert state.vacuum_threads
    assert len(set(state.vacuum_threads)) == 1
    assert not any(state.vacuum_transactions)
    assert not owner.existing_core_debt
    assert state.violations == []


def _prestart(owner: WriterThread, clock: ManualClock, backup: Path) -> None:
    reader = owner._reader
    assert reader is not None
    entered, release, admitted = (threading.Event() for _ in range(3))

    def hold() -> None:
        entered.set()
        if not release.wait(WAIT_S):
            raise TimeoutError("original reader worker not released")

    pool = reader._executor
    held = pool.submit(hold)
    assert entered.wait(WAIT_S)
    native_submit = pool.submit

    def submit[T, **P](fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        future = native_submit(fn, *args, **kwargs)
        admitted.set()
        return future

    async def scenario() -> None:
        budget = _budget(clock)
        with patch.object(pool, "submit", submit):
            task = asyncio.create_task(
                owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=budget)
            )
            try:
                assert await asyncio.to_thread(admitted.wait, WAIT_S)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                job = reader._existing_job
                assert job is not None
                assert job.future is not None
                assert not job.future.done()
                assert not (backup / SNAPSHOT_ROOT).exists()
            finally:
                release.set()
            held.result(timeout=WAIT_S)
            with pytest.raises(TimeoutError):
                await asyncio.to_thread(job.future.result, WAIT_S)
            assert job.snapshot_results == ()
            assert budget.cancellation.is_set()
        # A fresh explicit request works; cancellation neither writes nor poisons the owner.
        assert await owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=_budget(clock))

    try:
        asyncio.run(scenario())
    finally:
        release.set()
        owner.close()
    assert not owner.existing_core_debt


def _assert_failure_retained(
    owner: WriterThread, reader: ReaderThread, state: NativeBoundary, clock: ManualClock
) -> None:
    with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as mutation:
        _mutate(owner, clock)
    assert _contains(mutation.value, state.fault)
    assert reader._existing_job is not None
    assert reader._existing_job.future is not None
    assert reader._existing_job.future.done()
    writer = owner._writer
    assert writer is not None
    with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as closed:
        owner.close()
    assert _contains(closed.value, state.fault)
    assert owner.existing_core_debt
    assert writer.lock_still_held()
    assert not writer.closed
    assert state.violations == []


def _early_failure(
    owner: WriterThread, clock: ManualClock, backup: Path, state: NativeBoundary
) -> None:
    reader = owner._reader
    assert reader is not None
    native_sync, native_close = os.fsync, Directory.close

    def sync(fd: int) -> None:
        native_sync(fd)
        if not state.failed and stat.S_ISREG(os.fstat(fd).st_mode):
            state.failed = True
            raise state.fault

    def close(directory: Directory) -> None:
        if state.failed and directory.path.parent == backup / SNAPSHOT_ROOT:
            state.entered.set()
            if not state.release.wait(WAIT_S):
                raise TimeoutError("snapshot cleanup not released")
        native_close(directory)

    async def scenario() -> None:
        with patch.object(os, "fsync", sync), patch.object(Directory, "close", close):
            task = asyncio.create_task(
                owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=_budget(clock))
            )
            try:
                assert await asyncio.to_thread(state.entered.wait, WAIT_S)
                job = reader._existing_job
                assert job is not None
                assert job.future is not None
                assert not job.future.done()
                # Actual native writer SQL must refuse while copy cleanup is still blocked.
                with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as mutation:
                    _mutate(owner, clock)
                assert _contains(mutation.value, state.fault)
                assert state.violations == []
                names = {entry.name for entry in (backup / SNAPSHOT_ROOT).glob("*/*")}
                complete_names = {marker_name(snapshot_name(kind, NOW_MS)) for kind in SnapshotKind}
                assert names.isdisjoint(complete_names)
            finally:
                state.release.set()
            with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as operation:
                await task
            assert _contains(operation.value, state.fault)
            assert job.snapshot_results == ()
            assert reader._snapshot_cycle is not None
            assert reader._snapshot_cycle.durability_failed

    asyncio.run(scenario())
    _assert_failure_retained(owner, reader, state, clock)


def _late_complete(
    owner: WriterThread, clock: ManualClock, backup: Path, state: NativeBoundary
) -> None:
    request = PreActivationRequest(PreActivationReason.MIGRATION, NOW_MS)
    kind = backup / SNAPSHOT_ROOT / KIND_DIRECTORIES[SnapshotKind.PRE_ACTIVATION]
    marker = kind / marker_name(snapshot_name(SnapshotKind.PRE_ACTIVATION, NOW_MS))
    native_sync, native_close = os.fsync, Directory.close

    def sync(fd: int) -> None:
        native_sync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode) and marker.exists():
            held = os.fstat(fd)
            named = kind.stat()
            if (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino):
                state.published.set()

    def close(directory: Directory) -> None:
        native_close(directory)
        if directory.path == kind and state.published.is_set() and not state.failed:
            state.failed = True
            raise state.fault

    async def scenario() -> None:
        with patch.object(os, "fsync", sync), patch.object(Directory, "close", close):
            with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as operation:
                await owner.snapshot_before_change(
                    request=request, created_utc_ms=NOW_MS, budget=_budget(clock)
                )
            assert _contains(operation.value, state.fault)
        reader = owner._reader
        assert reader is not None
        job = reader._existing_job
        assert job is not None
        assert job.snapshot_request is request
        assert len(job.snapshot_results) == 1
        cycle = reader._snapshot_cycle
        assert cycle is not None
        assert cycle.before_change_results == ((request, job.snapshot_results[0]),)
        assert state.published.is_set()
        assert cycle.durability_failed
        _assert_failure_retained(owner, reader, state, clock)

    asyncio.run(scenario())


def _close_retention(
    owner: WriterThread, clock: ManualClock, backup: Path, state: NativeBoundary
) -> None:
    asyncio.run(owner.run_snapshot_due(now_utc_ms=NOW_MS, interval_h=1, budget=_budget(clock)))
    reader = owner._reader
    assert reader is not None
    native_close = Directory.close

    def close(directory: Directory) -> None:
        native_close(directory)
        if directory.path == backup / SNAPSHOT_ROOT:
            state.close_threads.append(threading.get_ident())
            state.failed = True
            raise state.fault

    with patch.object(Directory, "close", close):
        with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as closed:
            owner.close()
        assert _contains(closed.value, state.fault)
        assert reader.existing_core_debt
        assert owner.existing_core_debt
        before = tuple(state.close_threads)
        with pytest.raises((sqlite3.Error, OSError, BaseExceptionGroup)) as repeated:
            owner.close()
        assert repeated.value is closed.value
        assert tuple(state.close_threads) == before
    assert state.close_threads == state.vacuum_threads[:1]
    assert state.violations == []


def _run_child(data: Path, mode: str) -> None:
    clock = ManualClock(STEP_1B_NS)
    _seed(data, clock)
    backup = data / "backups"
    backup.mkdir(mode=0o700)
    state = NativeBoundary()
    native_connect = sqlite3.connect

    def connect(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        connection = native_connect(
            database, uri=uri, timeout=timeout, autocommit=autocommit, factory=ObservedConnection
        )
        assert isinstance(connection, ObservedConnection)
        connection.boundary = state
        return connection

    with (
        patch("trader.store.store.SystemMounts", return_value=local_disk_mounts(data)),
        patch.object(sqlite3, "connect", connect),
    ):
        if mode == "missing_sink":
            legacy = WriterThread(
                core_database_settings(data),
                clock,
                store_factory=lambda: Store(clock, mounts=local_disk_mounts(data)),
            )
            try:
                with pytest.raises(MissingSnapshotHookError):
                    legacy.bind_snapshots(backup, owner_uid=os.getuid())
                assert not (backup / SNAPSHOT_ROOT).exists()
                assert legacy.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
            finally:
                legacy.close()
            owner = None
        else:
            owner = _open(data, clock)
            owner.bind_snapshots(backup, owner_uid=os.getuid())
        if owner is None:
            pass
        elif mode == "healthy":
            _healthy(owner, clock, state)
        elif mode == "prestart_cancel":
            _prestart(owner, clock, backup)
        elif mode == "early_io":
            _early_failure(owner, clock, backup, state)
        elif mode == "late_complete":
            _late_complete(owner, clock, backup, state)
        elif mode == "close_debt":
            _close_retention(owner, clock, backup, state)
        else:
            raise AssertionError(mode)
    sys.stdout.write(json.dumps({"mode": mode, "component": "completed"}) + "\n")
    sys.stdout.flush()
    # Fatal raw custody remains actual until process exit; no debt-clearing manual cleanup.
    os._exit(0)


@pytest.mark.parametrize(
    "mode",
    ["healthy", "prestart_cancel", "early_io", "late_complete", "close_debt", "missing_sink"],
)
def test_original_snapshot_worker(tmp_path: Path, mode: str) -> None:
    data = tmp_path / "data"
    data.mkdir(mode=0o700)
    custody = DescendantOwner()
    try:
        result = run_owned(
            [
                sys.executable,
                "-X",
                "utf8",
                str(Path(__file__).resolve()),
                "--snapshot-case",
                mode,
                str(data),
            ],
            cwd=ROOT,
            timeout_s=WAIT_S,
            encoding="utf-8",
            owner=custody,
        )
    finally:
        custody.close()
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {"mode": mode, "component": "completed"}
    # Kernel process exit releases the real retained locks. The original durable seed survives.
    clock = ManualClock(STEP_1B_NS)
    with Store(clock, mounts=local_disk_mounts(data)) as store:
        writer = store.open_writer(core_database_settings(data), wait_for_dead_holder=True)
        migrate(writer, clock)
        assert AuditLog(writer, clock).verify().sequence == 1
        assert writer.query("PRAGMA quick_check") == [("ok",)]


def test_snapshot_failed_sync_releases_lock_without_mutation(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir(mode=0o700)
    clock = ManualClock(STEP_1B_NS)
    _seed(data, clock)
    settings = core_database_settings(data)
    lock = WriterLock(settings.path, clock)
    lock.acquire(create_database=False)
    diagnostic = lock.path.read_bytes()
    fd = os.open(lock.path, os.O_RDONLY | os.O_CLOEXEC)
    native_sync = os.fsync
    fault = OSError(errno.EIO, "reported native snapshot sync failure")

    def sync(original_fd: int) -> None:
        native_sync(original_fd)
        raise fault

    io = DurableIO()
    try:
        with patch.object(os, "fsync", sync), pytest.raises(SnapshotDurabilityError) as error:
            io.sync(fd)
        assert _contains(error.value, fault)
        assert io.failed
    finally:
        os.close(fd)
    with Store(clock, mounts=local_disk_mounts(data)) as store:
        sqlite_owner = SQLiteSnapshotOwner(store, settings)
        with (
            patch.object(os, "write", side_effect=AssertionError("lock record write after EIO")),
            patch.object(os, "ftruncate", side_effect=AssertionError("lock truncate after EIO")),
            patch.object(os, "fsync", side_effect=AssertionError("lock sync retry after EIO")),
        ):
            sqlite_owner.release_restore_lock(lock, durability_failed=io.failed)
    assert lock.path.read_bytes() == diagnostic
    assert not lock.verify_still_held()
    # Ordinary reacquisition/release remains the original positive path.
    lock.acquire(create_database=False)
    assert lock.verify_still_held()
    lock.release()


if __name__ == "__main__":
    assert len(sys.argv) == 4
    assert sys.argv[1] == "--snapshot-case"
    _run_child(Path(sys.argv[3]), sys.argv[2])
