"""Causal Linux-only controls for exclusive explicit Core initialization.

These tests use real original Store/migration/audit/OS custody. Fatal native
connection or uncertain-close outcomes stay in a bounded original owned child;
no test clears health latches or forces cleanup under a live SQLite borrower.
"""

from __future__ import annotations

import errno
import os
import sqlite3
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.store.support import RecordingWaiter, local_disk_mounts
from trader.admin.ctl.core_init import initialize_core
from trader.store import (
    Store,
    StoreError,
    StoreRefusal,
    WriterLock,
    WriterLockHeldError,
    core_database_settings,
    lock_path_for,
)
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import migrate, observe_schema
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader.store.connection import Params, WriteResult
    from trader_domain.clock import ManualClock


def _deadline(clock: ManualClock) -> int:
    return clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def test_initial_core_uses_original_full_schema_audit_and_physical_close(
    data_dir: Path, clock: ManualClock
) -> None:
    settings = core_database_settings(data_dir)
    mounts = local_disk_mounts(data_dir)
    owner = Store(clock, mounts=mounts)
    horizon = _deadline(clock)
    try:
        result = initialize_core(owner, settings, clock, check=lambda: None, deadline_ns=horizon)
        assert result.schema == observe_schema(result.writer, clock)
        assert result.audit == AuditLog(result.writer, clock).verify()
        assert result.writer.query("PRAGMA synchronous") == [(2,)]
        assert result.writer.lock_still_held()
        assert not result.writer.file_problems()
        with result.writer.existing_core_startup(lambda: None, deadline_ns=horizon):
            actual = AuditLog(result.writer, clock).append(
                "fn23.init.result",
                {"initialized": settings.path.name},
                AuditContext("SYSTEM", "Core"),
            )
            assert AuditLog(result.writer, clock).verify() == actual
    finally:
        owner.close()
    assert result.writer.closed
    assert not owner.existing_core_debt
    with Store(clock, mounts=mounts) as reopened:
        writer = reopened.open_existing_core(
            settings, wait_for_dead_holder=True, check=lambda: None, deadline_ns=_deadline(clock)
        )
        assert AuditLog(writer, clock).verify() == actual
        assert observe_schema(writer, clock) == result.schema


@pytest.mark.parametrize("existing", ["empty", "unversioned", "versioned"])
def test_initial_core_never_opens_or_changes_any_existing_core(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, existing: str
) -> None:
    settings = core_database_settings(data_dir)
    if existing == "versioned":
        with Store(clock, mounts=local_disk_mounts(data_dir)) as seed:
            migrate(seed.open_writer(settings), clock)
    else:
        settings.path.write_bytes(b"" if existing == "empty" else b"existing unversioned content")
    before = {path.name: path.read_bytes() for path in data_dir.iterdir()}
    opened: list[object] = []
    native_open = os.open

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        opened.append(path)
        return native_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", opening)
    with (
        Store(clock, mounts=local_disk_mounts(data_dir)) as owner,
        pytest.raises(StoreError, match="Core already exists"),
    ):
        initialize_core(owner, settings, clock, check=lambda: None, deadline_ns=_deadline(clock))
    assert opened == []
    assert {path.name: path.read_bytes() for path in data_dir.iterdir()} == before
    assert not owner.existing_core_debt


def test_initial_core_exclusive_race_preserves_winning_file_and_old_holder_record(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = core_database_settings(data_dir)
    sidecar = lock_path_for(settings.path)
    old_record = b'{"pid":1,"acquired_ts_utc_ns":0}'
    sidecar.write_bytes(old_record)
    winner = b"concurrent file creation"
    native_open = os.open
    fired = False

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        nonlocal fired
        if flags & os.O_EXCL and Path(path).name == settings.path.name:
            fired = True
            fd = native_open(path, flags, mode, dir_fd=dir_fd)
            try:
                assert os.write(fd, winner) == len(winner)
            finally:
                os.close(fd)
        return native_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", opening)
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(FileExistsError):
            initialize_core(
                owner, settings, clock, check=lambda: None, deadline_ns=_deadline(clock)
            )
    finally:
        owner.close()
    assert fired
    assert settings.path.read_bytes() == winner
    assert sidecar.read_bytes() == old_record
    assert not owner.existing_core_debt
    assert set(data_dir.iterdir()) == {settings.path, sidecar}


def test_initial_core_live_emergency_holder_refuses_before_any_core_descriptor(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = core_database_settings(data_dir)
    holder = WriterLock(settings.path, clock)
    holder.acquire(create_database=False)
    sidecar = holder.path
    old_record = sidecar.read_bytes()
    core_opens: list[object] = []
    native_open = os.open

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        if Path(path).name == settings.path.name:
            core_opens.append(path)
        return native_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", opening)
    owner = Store(clock, mounts=local_disk_mounts(data_dir), lock_waiter=RecordingWaiter())
    try:
        with pytest.raises(WriterLockHeldError):
            initialize_core(
                owner, settings, clock, check=lambda: None, deadline_ns=_deadline(clock)
            )
        assert core_opens == []
        assert sidecar.read_bytes() == old_record
        assert holder.verify_still_held()
        assert not settings.path.exists()
    finally:
        owner.close()
        holder.release()
    assert not owner.existing_core_debt


def test_initial_core_expired_horizon_creates_nothing(data_dir: Path, clock: ManualClock) -> None:
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(TimeoutError):
            initialize_core(
                owner,
                core_database_settings(data_dir),
                clock,
                check=lambda: None,
                deadline_ns=clock.monotonic_ns(),
            )
    finally:
        owner.close()
    assert list(data_dir.iterdir()) == []


def test_initial_core_missing_parent_is_never_provisioned(
    data_dir: Path, clock: ManualClock
) -> None:
    missing = data_dir / "not-provisioned"
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(StoreError) as caught:
            initialize_core(
                owner,
                core_database_settings(missing),
                clock,
                check=lambda: None,
                deadline_ns=_deadline(clock),
            )
        assert caught.value.refusal is StoreRefusal.PATH_INVALID
    finally:
        owner.close()
    assert not missing.exists()
    assert list(data_dir.iterdir()) == []


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_initial_core_preserves_orphan_sqlite_history_without_opening_it(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    settings = core_database_settings(data_dir)
    artifact = settings.path.with_name(settings.path.name + suffix)
    retained = b"retained original SQLite history"
    artifact.write_bytes(retained)
    native_open, native_connect = os.open, sqlite3.connect
    opened: list[object] = []
    sql_opens: list[str] = []

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        opened.append(path)
        return native_open(path, flags, mode, dir_fd=dir_fd)

    def connecting(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        sql_opens.append(database)
        return native_connect(database, uri=uri, timeout=timeout, autocommit=autocommit)

    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(sqlite3, "connect", connecting)
    with (
        Store(clock, mounts=local_disk_mounts(data_dir)) as owner,
        pytest.raises(StoreError, match="SQLite sidecar already exists"),
    ):
        initialize_core(owner, settings, clock, check=lambda: None, deadline_ns=_deadline(clock))
    assert opened == []
    assert sql_opens == []
    assert not owner.existing_core_debt
    assert list(data_dir.iterdir()) == [artifact]
    assert artifact.read_bytes() == retained


def test_initial_core_postcreation_journal_race_preserves_artifact_and_retires_custody(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = core_database_settings(data_dir)
    journal = settings.path.with_name(settings.path.name + "-journal")
    retained = b"rollback history appeared during actual parent fsync"
    native_open, native_close, native_fstat = os.open, os.close, os.fstat
    native_sync, native_connect = os.fsync, sqlite3.connect
    opened_fds: list[int] = []
    held_fds: set[int] = set()
    opened_paths: set[Path] = set()
    sql_opens: list[str] = []
    raced = False

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        opened_fds.append(fd)
        held_fds.add(fd)
        named = Path(path)
        opened_paths.add(named if dir_fd is None else settings.path.parent / named)
        return fd

    def closing(fd: int) -> None:
        native_close(fd)
        held_fds.discard(fd)

    def syncing(fd: int) -> None:
        nonlocal raced
        native_sync(fd)
        if not raced and stat.S_ISDIR(native_fstat(fd).st_mode):
            journal.write_bytes(retained)
            raced = True

    def connecting(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        sql_opens.append(database)
        return native_connect(database, uri=uri, timeout=timeout, autocommit=autocommit)

    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(os, "close", closing)
    monkeypatch.setattr(os, "fsync", syncing)
    monkeypatch.setattr(sqlite3, "connect", connecting)
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(StoreError, match="SQLite sidecar already exists") as caught:
            initialize_core(
                owner, settings, clock, check=lambda: None, deadline_ns=_deadline(clock)
            )
        assert caught.value.refusal is StoreRefusal.PATH_INVALID
    finally:
        owner.close()
    assert raced
    assert sql_opens == []
    assert opened_paths == {settings.path, settings.path.parent, lock_path_for(settings.path)}
    assert not held_fds
    assert not owner.existing_core_debt
    for fd in opened_fds:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
            native_fstat(fd)
        assert retired.value.errno == errno.EBADF
    assert journal.read_bytes() == retained
    assert settings.path.read_bytes() == b""
    assert set(data_dir.iterdir()) == {settings.path, journal, lock_path_for(settings.path)}


def test_initial_core_original_cancellation_retains_created_file_without_sqlite(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = core_database_settings(data_dir)
    native_open = os.open
    created = False
    cancelled = TimeoutError("original initialization lifetime cancelled")

    def opening(
        path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        nonlocal created
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        if flags & os.O_EXCL and Path(path).name == settings.path.name:
            created = True
        return fd

    def current() -> None:
        if created:
            raise cancelled

    monkeypatch.setattr(os, "open", opening)
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(TimeoutError) as caught:
            initialize_core(owner, settings, clock, check=current, deadline_ns=_deadline(clock))
        assert caught.value is cancelled
    finally:
        owner.close()
    assert created
    assert settings.path.read_bytes() == b""
    assert not owner.existing_core_debt
    assert set(data_dir.iterdir()) == {settings.path, lock_path_for(settings.path)}


def test_initial_core_migration_cannot_renew_original_horizon_before_commit(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    allowance = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    horizon = clock.monotonic_ns() + allowance
    native_execute = WriterConnection.execute
    inserted = False

    def executing(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
        nonlocal inserted
        result = native_execute(writer, sql, params)
        if "INSERT INTO schema_migrations" in sql:
            inserted = True
            clock.advance_ns(allowance)
        return result

    monkeypatch.setattr(WriterConnection, "execute", executing)
    settings = core_database_settings(data_dir)
    owner = Store(clock, mounts=local_disk_mounts(data_dir))
    try:
        with pytest.raises(TimeoutError, match=r"original startup deadline|Core startup deadline"):
            initialize_core(owner, settings, clock, check=lambda: None, deadline_ns=horizon)
    finally:
        owner.close()
    assert inserted
    assert settings.path.exists()
    assert not owner.existing_core_debt
    with Store(clock, mounts=local_disk_mounts(data_dir)) as inspection:
        reader = inspection.open_reader(settings)
        assert observe_schema(reader, clock) is None
        assert reader.query("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'") == []


_CHILD = r"""
import errno
import os
import sqlite3
import stat
import sys
from pathlib import Path
root, directory, subject = sys.argv[1:]
sys.path.insert(0, root)
sys.path.insert(0, str(Path(root) / "src"))
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import STEP_1B_NS, local_disk_mounts
from trader.admin.ctl.core_init import initialize_core
from trader.store import (
    Store, StoreError, StoreRefusal, WriterLock, WriterLockHeldError, core_database_settings,
)
from trader_domain.clock import ManualClock, NS_PER_MS

def main():
    data = Path(directory)
    clock = ManualClock(STEP_1B_NS)
    settings = core_database_settings(data)
    native_open, native_close, native_fstat = os.open, os.close, os.fstat
    native_sync, native_write, native_truncate = os.fsync, os.write, os.ftruncate
    native_connect = sqlite3.connect
    creator, parent, connections = None, None, []
    primary, fired, mutations = None, False, []

    def fault(sql=False):
        nonlocal primary, fired
        fired = True
        if sql:
            name = "SQLITE_FULL" if subject == "configure-full" else "SQLITE_IOERR"
            primary = sqlite3.OperationalError("native init " + name)
            primary.sqlite_errorcode = getattr(sqlite3, name)
            primary.sqlite_errorname = name
        else:
            primary = OSError(errno.EIO, "native init " + subject)
        return primary

    def event(label):
        if fired:
            mutations.append(label)

    def opening(path, flags, mode=0o777, *, dir_fd=None):
        nonlocal creator, parent
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        if flags & os.O_DIRECTORY:
            parent = fd
        if flags & os.O_EXCL and Path(path).name == settings.path.name:
            creator = fd
        return fd

    def fstat(fd):
        if not fired and subject == "creator-fstat" and fd == creator:
            raise fault()
        return native_fstat(fd)

    def fsync(fd):
        if not fired and (
            subject == "creator-fsync" and fd == creator
            or subject == "parent-fsync" and fd == parent
        ):
            raise fault()
        event("fsync")
        return native_sync(fd)

    def close(fd):
        if not fired and subject == "parent-close" and fd == parent:
            raise fault()
        return native_close(fd)

    def write(fd, body):
        event("write")
        return native_write(fd, body)

    def truncate(fd, length):
        event("truncate")
        return native_truncate(fd, length)

    class Connection(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if (
                not fired and subject.startswith("configure")
                and sql.startswith("PRAGMA journal_mode")
            ):
                raise fault(sql=True)
            event("sql")
            return super().execute(sql, parameters)
        def close(self):
            event("sqlite-close")
            return super().close()

    def connect(database, **kwargs):
        connection = native_connect(database, factory=Connection, **kwargs)
        connections.append(connection)
        return connection

    def contains(error, target):
        return error is target or isinstance(error, BaseExceptionGroup) and any(
            contains(child, target) for child in error.exceptions
        )

    os.open, os.close, os.fstat = opening, close, fstat
    os.fsync, os.write, os.ftruncate = fsync, write, truncate
    sqlite3.connect = connect
    owner = Store(clock, mounts=local_disk_mounts(data))
    try:
        initialize_core(
            owner, settings, clock, check=lambda: None,
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        )
    except BaseException as error:
        assert fired and contains(error, primary), repr(error)
    else:
        raise AssertionError("native fault did not fire")
    assert settings.path.exists()
    assert mutations == [], mutations
    debt = subject.startswith("configure") or subject == "parent-close"
    assert owner.existing_core_debt is debt
    if subject.startswith("configure"):
        assert len(connections) == 1
        assert native_fstat(creator).st_ino == settings.path.stat().st_ino
    else:
        assert connections == []
    if subject == "parent-close":
        assert stat.S_ISDIR(native_fstat(parent).st_mode)
    try:
        owner.close()
    except BaseException as error:
        assert contains(error, primary), repr(error)
    else:
        raise AssertionError("fatal original error was hidden")
    assert mutations == [], mutations
    assert owner.existing_core_debt is debt
    try:
        owner.open_writer(settings)
    except StoreError as error:
        assert error.refusal is StoreRefusal.STORE_CLOSED
    else:
        raise AssertionError("failed initialization owner remained mutable")
    assert mutations == [], mutations
    if debt:
        probe = WriterLock(settings.path, clock)
        try:
            probe.acquire(create_database=False)
        except WriterLockHeldError:
            pass
        else:
            raise AssertionError("original kernel exclusion was lost")
    assert mutations == [], mutations
    print("INIT_FAULT " + subject)

main()
"""


@pytest.mark.parametrize(
    "subject",
    [
        "creator-fstat",
        "creator-fsync",
        "parent-fsync",
        "parent-close",
        "configure",
        "configure-full",
    ],
)
def test_initial_core_native_fault_preserves_primary_custody_and_stops_writes(
    data_dir: Path, subject: str
) -> None:
    compile(_CHILD, "<initial-core-native-fault>", "exec")
    result = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            _CHILD,
            str(Path(__file__).resolve().parents[3]),
            str(data_dir),
            subject,
        ],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "INIT_FAULT " + subject
