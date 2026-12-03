"""UNRUN controls: actual SQLite/Store custody at a typed driver-failure boundary.

The fault is injected at the original sqlite3 driver, after real FULL startup.
This is causal component coverage, not native disk-failure qualification. Fatal
handles remain in an owned child until process exit; the test never clears a
latch, changes a product field, or calls an unsafe second close to clean them.
"""

import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.store.support import local_disk_mounts
from trader.store import Store, core_database_settings
from trader.store.migrate import migrate, observe_schema
from trader_domain.clock import NS_PER_MS, ManualClock

_CHILD = r"""
import os
import sqlite3
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

root, directory, subject, code_name = sys.argv[1:]
sys.path.insert(0, root)
sys.path.insert(0, str(Path(root) / "src"))
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import STEP_1B_NS, local_disk_mounts
from trader.store import Store, WriterLock, WriterLockHeldError, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import migrate, observe_schema
from trader_domain.clock import NS_PER_MS, ManualClock

def main():
    data = Path(directory)
    clock = ManualClock(STEP_1B_NS)
    settings = core_database_settings(data)
    mounts = local_disk_mounts(data)
    action = "fn23.terminal_io.sample"
    prefix = "fn23.terminal_io."
    context = AuditContext("SYSTEM", "test.fn23.fixture")
    read_sql = (
        "SELECT action,payload_json FROM audit_log "
        "WHERE substr(action,1,?)=? ORDER BY seq"
    )
    def control_rows(handle):
        return AuditLog(handle, clock).rows_with_prefix(prefix)
    with Store(clock, mounts=mounts) as seed:
        writer = seed.open_writer(settings)
        migrate(writer, clock)
        audit = AuditLog(writer, clock)
        saved = audit.append(action, {"v": 41}, context)
        assert audit.verify() == saved

    events, connections, core_fds = [], [], []
    native_connect, native_open, native_close = sqlite3.connect, os.open, os.close
    native_sync, native_truncate = os.fsync, os.ftruncate
    armed, fired, primary = False, False, None
    code = getattr(sqlite3, code_name, None)

    def fault(label):
        nonlocal fired, primary
        fired = True
        error = sqlite3.OperationalError(label)
        error.sqlite_errorcode = code
        error.sqlite_errorname = code_name
        primary = error
        return error

    def event(label):
        if fired:
            events.append(label)

    class ObservedCursor(sqlite3.Cursor):
        fault_on_fetch = False
        def fetchall(self):
            if self.fault_on_fetch:
                raise fault("original reader fetch " + code_name)
            event("fetchall")
            return super().fetchall()
        def close(self):
            event("cursor.close")
            return super().close()

    class ObservedConnection(sqlite3.Connection):
        mode = ""
        def execute(self, sql, parameters=()):
            event("SQL:" + sql)
            if armed and not fired:
                if subject in {"commit", "insert"} and self.mode == "rw":
                    if (subject == "commit" and sql == "COMMIT") or (
                        subject == "insert" and sql.startswith("INSERT INTO audit_log")
                    ):
                        raise fault("original writer " + subject + " " + code_name)
                if (subject == "reader-config" and self.mode == "ro"
                        and sql.startswith("PRAGMA query_only=")):
                    raise fault("original reader configuration " + code_name)
            cursor = self.cursor(factory=ObservedCursor)
            cursor.execute(sql, parameters)
            cursor.fault_on_fetch = bool(
                armed and not fired and subject in {"reader-query", "reader-during-commit"}
                and self.mode == "ro"
                and sql == read_sql and parameters == (len(prefix), prefix)
            )
            return cursor
        @property
        def in_transaction(self):
            event("in_transaction")
            return super().in_transaction
        def set_progress_handler(self, callback, n):
            event("set_progress_handler")
            return super().set_progress_handler(callback, n)
        def close(self):
            nonlocal fired, primary
            event("connection.close:" + self.mode)
            if armed and not fired and subject == "reader-close" and self.mode == "ro":
                super().close()
                fired = True
                primary = RuntimeError("actual reader close reported uncertain retirement")
                raise primary
            return super().close()

    def connect(database, *, uri, timeout, autocommit):
        connection = native_connect(database, uri=uri, timeout=timeout,
                                    autocommit=autocommit, factory=ObservedConnection)
        connection.mode = database.rsplit("mode=", 1)[-1]
        connections.append(connection)
        return connection
    def opened(path, flags, mode=0o777, *, dir_fd=None):
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        if Path(path) == settings.path:
            core_fds.append(fd)
        return fd
    def closed(fd):
        event("os.close")
        return native_close(fd)
    def synced(fd):
        event("os.fsync")
        return native_sync(fd)
    def truncated(fd, length):
        event("os.ftruncate")
        return native_truncate(fd, length)

    sqlite3.connect, os.open, os.close = connect, opened, closed
    os.fsync, os.ftruncate = synced, truncated
    owner = Store(clock, mounts=mounts)
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    writer = owner.open_existing_core(settings, wait_for_dead_holder=True,
                                      check=lambda: None, deadline_ns=deadline)
    with writer.existing_core_startup(lambda: None, deadline_ns=deadline), writer.transaction():
        assert observe_schema(writer, clock) is not None
        audit = AuditLog(writer, clock)
        saved = audit.append_pending(action, {"v": 42}, context)
    assert audit.verify() == saved
    expected_rows = ((action, {"v": 41}), (action, {"v": 42}))
    assert control_rows(writer) == expected_rows
    assert writer.query("PRAGMA synchronous") == [(2,)]
    assert len(core_fds) == 1
    pin = core_fds[0]
    before_pin = os.fstat(pin)
    before_file = settings.path.stat()
    reader_store, reader = None, None
    caught = None
    def leaves(error):
        if isinstance(error, BaseExceptionGroup):
            return [leaf for child in error.exceptions for leaf in leaves(child)]
        return [error]
    try:
        if subject == "reader-during-commit":
            reader_open, request_fault = Event(), Event()
            retained = []
            wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            def reader_work():
                read_store = Store(clock, mounts=mounts)
                read = read_store.open_existing_core_reader(settings, writer=writer,
                           check=lambda: None, deadline_ns=deadline)
                retained.append((read_store, read))
                with read.snapshot(lambda: None):
                    assert control_rows(read) == expected_rows
                reader_open.set()
                assert request_fault.wait(wait_s)
                errors = []
                try:
                    with read.snapshot(lambda: None):
                        control_rows(read)
                except BaseException as error:
                    errors.append(error)
                try:
                    read_store.close()
                except BaseException as error:
                    if all(previous is not error for previous in errors):
                        errors.append(error)
                if len(errors) == 1:
                    raise errors[0]
                if errors:
                    raise BaseExceptionGroup("actual read and retirement failed", errors)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(reader_work)
                try:
                    assert reader_open.wait(wait_s)
                    assert len(retained) == 1
                    reader_store, reader = retained[0]
                    with writer.transaction():
                        audit.append_pending(action, {"v": 43}, context)
                        armed = True
                        request_fault.set()
                        try:
                            future.result(timeout=wait_s)
                        except BaseException as read_error:
                            assert primary is not None
                            # Consume the reader outcome in the transaction body;
                            # only the ORIGINAL preCOMMIT recheck can stop COMMIT.
                            assert any(error is primary for error in leaves(read_error))
                        else:
                            raise AssertionError("actual reader fault was lost")
                finally:
                    request_fault.set()
            assert future.done()
            assert len(retained) == 1
            reader_store, reader = retained[0]
        elif subject.startswith("reader-"):
            # Startup's deadline has expired. This reader uses its own actual
            # captured job deadline, never a renewed parent startup allowance.
            clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
            read_deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            reader_store = Store(clock, mounts=mounts)
            armed = subject == "reader-config"
            reader = reader_store.open_existing_core_reader(settings, writer=writer,
                       check=lambda: None, deadline_ns=read_deadline)
            with reader.snapshot(lambda: None):
                assert control_rows(reader) == expected_rows
            armed = True
            if subject == "reader-query":
                with reader.snapshot(lambda: None):
                    control_rows(reader)
            elif subject == "reader-close":
                reader.close()
        else:
            armed = True
            # Fault occurs in the normal poststartup state, OUTSIDE the scope.
            with writer.transaction():
                audit.append_pending(action, {"v": 43}, context)
    except BaseException as error:
        caught = error
    assert fired and primary is not None and caught is not None

    assert any(error is primary for error in leaves(caught))
    if reader_store is not None:
        assert reader_store.existing_core_debt
        try:
            reader_store.close()
        except BaseException as error:
            assert any(item is primary for item in leaves(error))
        else:
            raise AssertionError("actual read borrower was reported retired")
    try:
        owner.close()
    except BaseException as error:
        assert any(item is primary for item in leaves(error))
    else:
        raise AssertionError("actual original raw/pin/kernel custody was reported retired")
    assert owner.existing_core_debt and not writer.closed
    if reader is not None:
        assert reader.existing_core_debt and not reader.closed
    assert os.fstat(pin).st_ino == before_pin.st_ino == before_file.st_ino
    assert os.fstat(pin).st_dev == before_pin.st_dev == before_file.st_dev
    # This snapshot is taken before the independent kernel ownership challenge.
    assert events == [], events
    contender = WriterLock(settings.path, clock)
    try:
        contender.acquire(wait_for_dead_holder=False)
    except WriterLockHeldError:
        pass
    else:
        raise AssertionError("original exclusive kernel lock disappeared")
    print("RETAINED " + subject + " " + code_name, flush=True)

try:
    main()
except BaseException as error:
    traceback.print_exception(error)
    sys.stderr.flush()
    os._exit(1)
os._exit(0)
"""


@pytest.mark.parametrize(
    "subject", ["commit", "insert", "reader-query", "reader-config", "reader-during-commit"]
)
@pytest.mark.parametrize("code_name", ["SQLITE_IOERR", "SQLITE_FULL"])
def test_existing_core_fatal_driver_error_retains_actual_raw_pin_and_kernel_custody(
    data_dir: Path, subject: str, code_name: str
) -> None:
    compile(_CHILD, "<existing-core-terminal-io>", "exec")
    result = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            _CHILD,
            str(Path(__file__).resolve().parents[3]),
            str(data_dir),
            subject,
            code_name,
        ],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"RETAINED {subject} {code_name}"


def test_existing_core_uncertain_reader_close_retains_actual_parent_custody(
    data_dir: Path,
) -> None:
    compile(_CHILD, "<existing-core-terminal-io>", "exec")
    result = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            _CHILD,
            str(Path(__file__).resolve().parents[3]),
            str(data_dir),
            "reader-close",
            "NO_STORAGE_CODE",
        ],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "RETAINED reader-close NO_STORAGE_CODE"


def test_existing_core_reader_ordinary_cancellation_rolls_back_and_allows_healthy_reuse(
    data_dir: Path, clock: ManualClock
) -> None:
    mounts = local_disk_mounts(data_dir)
    settings = core_database_settings(data_dir)
    with Store(clock, mounts=mounts) as seed:
        migrate(seed.open_writer(settings), clock)
    allowance = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    with Store(clock, mounts=mounts) as owner:
        writer = owner.open_existing_core(
            settings,
            wait_for_dead_holder=True,
            check=lambda: None,
            deadline_ns=clock.monotonic_ns() + allowance,
        )
        clock.advance_ns(allowance)
        cancelled = False
        cancellation = TimeoutError("original read cancelled")

        def check() -> None:
            if cancelled:
                raise cancellation

        with Store(clock, mounts=mounts) as readers:
            reader = readers.open_existing_core_reader(
                settings,
                writer=writer,
                check=check,
                deadline_ns=clock.monotonic_ns() + allowance,
            )

            def cancelled_snapshot() -> None:
                nonlocal cancelled
                with reader.snapshot(check):
                    assert observe_schema(reader, clock) is not None
                    cancelled = True
                    reader.query("SELECT 1")

            with pytest.raises(TimeoutError) as caught:
                cancelled_snapshot()
            assert caught.value is cancellation
            cancelled = False
            with reader.snapshot(check):
                assert observe_schema(reader, clock) is not None
                assert reader.query("SELECT 1") == [(1,)]
        assert not readers.existing_core_debt
        assert reader.closed
        assert writer.query("SELECT 2") == [(2,)]
    assert not owner.existing_core_debt
    assert writer.closed
