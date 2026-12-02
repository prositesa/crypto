"""UNRUN real original-job/SQLite custody controls at the market-recovery leaf boundary."""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

_CUSTODY_CHILD = r"""
import errno
import os
from pathlib import Path
import sqlite3
import sys
import threading
import traceback

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store, WriterLock, WriterLockHeldError
from trader.store.database_file import resolve_database_file
from trader.store.market_recovery import _staging_directory
from trader.store.market_schema import MarketSchemaOwner, MarketStagingWorkRetainedError
from trader.store.settings import market_database_settings
from trader.store.snapshots import (
    Directory, DurableIO, SnapshotBudget, SnapshotCancelledError
)
from trader_domain.clock import ManualClock, NS_PER_MS

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def error_tree(error):
    stack, seen, result = [error], set(), []
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        result.append(item)
        if isinstance(item, BaseExceptionGroup):
            stack.extend(item.exceptions)
        if item.__cause__ is not None:
            stack.append(item.__cause__)
    return result


def assert_closed(fd):
    try:
        os.fstat(fd)
    except OSError as error:
        assert error.errno == errno.EBADF
    else:
        raise AssertionError("leaf-owned descriptor was not actually retired")


def run():
    mode, root = sys.argv[1], Path(sys.argv[2])
    root.chmod(0o700)
    clock = ManualClock(1_000_000_000, 0)
    settings = market_database_settings(root)
    owner = MarketSchemaOwner(settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    io = DurableIO()
    budget = SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        threading.Event()
    )
    deadline = budget.deadline_ns
    owner.open(wait_for_dead_holder=True)
    owner.prepare_retirement(
        resolve_database_file(settings.path, create=False), budget, durability=io
    )
    source_lock = WriterLock(settings.path, clock)
    source_lock.acquire(create_database=False)
    original_source = settings.path.read_bytes()
    name = ".real-market-custody"
    target_path = root / name / "market.db"
    entered, release = threading.Event(), threading.Event()
    actual_writers, actual_connections, actual_jobs, observations = [], [], [], []
    violations, mutations, close_attempts = [], [], []
    primary, sibling, closed_error = None, RuntimeError("independent propagated failure"), None
    close_debt = RuntimeError("actual staging Store close retains the original live writer")
    storage = sqlite3.OperationalError("actual raw SQLite open then IOERR")
    storage.sqlite_errorcode = sqlite3.SQLITE_IOERR_FSYNC
    original_open = Store.open_market_staging
    original_store_close = Store.close_for_retirement
    original_connect = sqlite3.connect
    original_submit = owner._executor.submit
    original_observe = owner.retire_staging
    original_directory_close = Directory.close

    def opened(store, proposed, check, *, durability):
        writer = original_open(store, proposed, check, durability=durability)
        actual_writers.append(writer)
        if mode in {"writer", "grouped_close", "completed_failure", "completed_success"}:
            entered.set()
            assert release.wait(WAIT)
        return writer

    def retain_close(store, *, durability):
        if store is owner._staging_store:
            close_attempts.append(store)
        if mode == "done_writer_debt" and any(
            writer.settings.path == target_path for writer in store._writers.values()
        ):
            raise close_debt
        return original_store_close(store, durability=durability)

    class RawFailureConnection(sqlite3.Connection):
        failed = False

        def execute(self, sql, parameters=()):
            if self.failed or io.failed:
                violations.append(sql)
                raise AssertionError("application SQL after actual storage failure")
            cursor = super().execute(sql, parameters)
            if sql.startswith("PRAGMA journal_mode="):
                cursor.close()
                self.failed = True
                raise storage
            return cursor

        def close(self):
            if self.failed or io.failed:
                violations.append("SQLite close/checkpoint")
                raise AssertionError("SQLite cleanup after actual storage failure")
            super().close()

    def connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs, factory=RawFailureConnection)
        actual_connections.append(connection)
        return connection

    def observe():
        observations.append(owner._staging_future)
        return original_observe()

    def submit(operation, *args, **kwargs):
        future = original_submit(operation, *args, **kwargs)
        if not actual_jobs:
            if mode != "queued":
                assert entered.wait(WAIT)
            original_result = future.result
            actual_jobs.append((future, original_result))
            first = True

            def result(timeout=None):
                nonlocal first
                if first:
                    first = False
                    try:
                        return original_result(timeout=0)
                    except TimeoutError:
                        if mode in {"completed_failure", "completed_success"}:
                            if mode == "completed_failure":
                                budget.cancellation.set()
                            release.set()
                            try:
                                original_result(timeout=WAIT)
                            except SnapshotCancelledError:
                                assert mode == "completed_failure"
                        raise
                return original_result(timeout=timeout)

            future.result = result
        return future

    Store.open_market_staging = opened
    Store.close_for_retirement = retain_close
    owner.retire_staging = observe
    blocker = None
    if mode == "queued":
        def block():
            entered.set()
            assert release.wait(WAIT)
        blocker = original_submit(block)
        assert entered.wait(WAIT)
        owner._executor.submit = submit
    elif mode in {"writer", "grouped_close", "completed_failure", "completed_success"}:
        owner._executor.submit = submit
    elif mode == "done_raw_debt":
        sqlite3.connect = connect

    # Guard only the leaf's error-exit window: original native provisioning is
    # genuinely allowed to open/migrate before it reports its retained custody.
    original_unlink, original_rmdir, original_fsync = os.unlink, os.rmdir, os.fsync

    def blocked_unlink(*args, **kwargs):
        mutations.append("unlink")
        raise AssertionError("leaf deleted a file under actual original custody")

    def blocked_rmdir(*args, **kwargs):
        mutations.append("rmdir")
        raise AssertionError("leaf removed a directory under actual original custody")

    def blocked_fsync(*args, **kwargs):
        mutations.append("fsync")
        raise AssertionError("leaf synced under actual original custody")

    leaf_fds = []
    prepared_path = None
    outer = None
    with Directory(root, os.getuid()) as parent:
        parent_fd = parent.fd
        try:
            with _staging_directory(parent, name, os.getuid(), io, budget) as prepared:
                leaf_fds.append(prepared.fd)
                prepared_path = prepared.path
                target = market_database_settings(prepared.path)
                try:
                    owner.provision_staging(target, budget, durability=io)
                except MarketStagingWorkRetainedError as retained:
                    primary = retained
                    assert retained.owner is owner
                    assert retained.future is owner._staging_future
                    assert retained.settings.path == target_path
                    if mode not in {"completed_failure", "completed_success"}:
                        os.unlink, os.rmdir, os.fsync = blocked_unlink, blocked_rmdir, blocked_fsync
                    if mode == "grouped_close":
                        closed_error = OSError(errno.EBADF, "reported after actual leaf FD close")

                        def close_directory(directory):
                            original_directory_close(directory)
                            if directory.path == prepared.path:
                                raise closed_error

                        Directory.close = close_directory
                        wrapper = RuntimeError("existing producer wrapped actual staging failure")
                        # The repeated member and explicit cause exercise both
                        # traversal/deduplication and preservation of every error.
                        raise wrapper from BaseExceptionGroup(
                            "producer failures", [retained, sibling, retained]
                        )
                    raise
                else:
                    raise AssertionError("test setup did not produce actual retained custody")
        except BaseException as error:
            outer = error
        finally:
            os.unlink, os.rmdir, os.fsync = original_unlink, original_rmdir, original_fsync
            Directory.close = original_directory_close
        assert outer is not None and primary is not None
        leaves = error_tree(outer)
        assert primary in leaves
        assert observations == [owner._staging_future]
        assert deadline == budget.deadline_ns
        for fd in leaf_fds:
            assert_closed(fd)

        completed_clean = mode in {"completed_failure", "completed_success"}
        if completed_clean:
            assert not prepared_path.exists()
            assert owner._staging_store is None and owner._staging_writer is None
            assert not owner._borrowed_jobs
            assert not io.failed
            if mode == "completed_failure":
                actual_error = owner._staging_future.exception()
                assert isinstance(actual_error, SnapshotCancelledError)
                assert actual_error in leaves
                # Raising the actual late operation error while handling the old
                # custody creates implicit context; it must not cause false HOLD.
                assert actual_error.__context__ is not None
        else:
            assert prepared_path.is_dir()
            assert not mutations
            notes = [note for error in leaves for note in getattr(error, "__notes__", ())]
            assert any("original job/handle custody" in note for note in notes)
            if mode == "queued":
                assert not target_path.exists()
                assert not owner._staging_future.done()
                assert owner._staging_store is None
            elif mode in {"writer", "grouped_close"}:
                assert not owner._staging_future.done()
                assert actual_writers and not actual_writers[0].closed
                assert actual_writers[0]._lock.held
                os.fstat(actual_writers[0]._lock._fd)
            elif mode == "done_writer_debt":
                assert owner._staging_future.done()
                assert owner._staging_store is not None
                assert owner._staging_writer is actual_writers[0]
                assert not actual_writers[0].closed and actual_writers[0]._lock.held
                assert close_debt in leaves
                assert len(close_attempts) == 1
            elif mode == "done_raw_debt":
                assert owner._staging_future.done()
                assert owner._staging_writer is None
                assert owner._staging_store is not None
                debt = owner._staging_store._market_open_debt[0]
                assert debt.connection is actual_connections[0]
                assert debt.lock.held
                os.fstat(debt.lock._fd)
                assert storage in leaves and io.failed
                assert len(close_attempts) == 1
            if mode != "done_raw_debt":
                assert not io.failed  # Cancellation, timeout and live debt are not I/O facts.
            if closed_error is not None:
                assert closed_error in leaves
                assert sibling in leaves
        assert not violations
        assert source_lock.verify_still_held()
        assert settings.path.read_bytes() == original_source
    assert_closed(parent_fd)

    if mode in {"queued", "writer", "grouped_close"}:
        budget.cancellation.set()
        release.set()
        if blocker is not None:
            blocker.result(timeout=WAIT)
        future = owner._staging_future
        try:
            future.result(timeout=WAIT)
        except SnapshotCancelledError as error:
            completed_error = error
        else:
            raise AssertionError("retained original job did not observe original cancellation")
        try:
            original_observe()
        except SnapshotCancelledError as error:
            assert error is completed_error
        else:
            raise AssertionError("actual late failure was lost")
        assert owner._staging_store is None and owner._staging_writer is None
        assert not owner._borrowed_jobs and not io.failed
    if mode not in {"done_writer_debt", "done_raw_debt"}:
        try:
            owner.close()
        except SnapshotCancelledError:
            assert mode != "completed_success"
        assert all(not thread.is_alive() for thread in owner._executor._threads)
        source_lock.release()
    print(mode, flush=True)


try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
else:
    # Known original SQLite/kernel HOLD debt must not be application-cleaned.
    # This bounded child exit retires its kernel leases without another SQL,
    # checkpoint, file deletion, fsync, future retry or renewed deadline.
    os._exit(0)
"""


@pytest.mark.parametrize(
    "mode",
    [
        "queued",
        "writer",
        "grouped_close",
        "done_writer_debt",
        "done_raw_debt",
        "completed_failure",
        "completed_success",
    ],
)
def test_actual_original_staging_custody_precedes_every_leaf_file_cleanup(
    data_dir: Path, mode: str
) -> None:
    compile(_CUSTODY_CHILD, "market-staging-custody-child", "exec")
    result = subprocess.run(
        [sys.executable, "-c", _CUSTODY_CHILD, mode, str(data_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=_WAIT_S,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == mode
