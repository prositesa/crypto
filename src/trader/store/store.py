"""The Store: the only opener of ``core.db`` and ``market.db`` (ARCHITECTURE.md AR-D-07, AR-DB-01).

One ``Store`` per process lives in the composition root. It owns every database handle of that
process and enforces the single-writer invariants:

* SW-1: ``open_writer`` takes the OS-level writer lock of the file first, then opens exactly one
  read-write connection per file. A second writer, in this process or another one, is refused.
  The file is identified by its resolved path and its identity ``(st_dev, st_ino)``, not by the
  spelling of the path: a symbolic link, a ``..`` segment and a file bind mount are refused
  (database_file.py), and a file with a second name (hard link) is refused at open and reported
  VIOLATED by ``verify_handles`` if the link appears while the writer runs. The same goes for the
  ``-wal`` and ``-shm`` files SQLite finds by name beside the database (review finding SA-2): a
  symbolic link, a hard link (a WAL shared with another database), another device or a file bind
  mount there is refused with the writer lock held, before SQLite opens anything, and reported
  VIOLATED when it appears later.
  The writer connection is fenced by ``WriterAuthorizer``: no ATTACH, no ``load_extension``, no
  change of the journal mode, locking mode, ``synchronous``, ``query_only`` or automatic
  checkpoint, no checkpoint except ``WriterConnection.checkpoint``.
* SW-2: ``open_reader`` opens ``mode=ro`` with ``query_only`` and the read-only authorizer; such a
  handle can neither write nor checkpoint.
* SW-3 and SW-4 are enforced by construction (no other opener exists in this package) and by the
  CI test ``tests/unit/store/test_single_writer.py``; a running process cannot re-check them, so
  they are reported ``BUILD_VERIFIED``.
* SW-5: a maintenance tool that wants to write needs the same lock, which it cannot get while
  ``core`` runs.

Before any file is touched the volume is judged from the kernel's mount table (volume.py): a
database off a local disk, or on a block device attached through USB (DB-10; readme-answers "USB
HDD dropped" of 2026-10-15 withdrew decision D4), is refused; one whose block device cannot be
identified is opened with the WARN grade ``VOLUME_DEVICE_UNKNOWN``, which ``volume_assessments``
reports.

``verify_handles`` is the "start-time check of core's own handles" of AR-D-07: it re-checks the
pragmas, the lock and the read-only state of every open handle. ``grade`` turns that, the measured
SQLite release and the number of planned writers into the PASS, WARN or BLOCKER record of
AR-D-07. Both openers re-grade after registering the new handle and refuse (closing it again) when
the grade is BLOCKER, so a process never keeps a handle it should not have.
"""

import os
import sqlite3
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Self

from pydantic import ValidationError

from trader.store.connection import (
    ReaderConnection,
    WriterConnection,
    _ExistingCoreOpen,
    _inspect_existing_core_schema,
)
from trader.store.constants import MIN_STRICT_RELEASE, SINGLE_WRITER_COUNT
from trader.store.database_file import (
    DatabaseFile,
    require_initial_core_path,
    require_initial_core_sidecars_absent,
    resolve_database_file,
    sqlite_sidecar_paths,
)
from trader.store.errors import SqliteGradeBlockerError, StoreError, StoreRefusal
from trader.store.grade import (
    InvariantResult,
    InvariantStatus,
    SqliteGrade,
    SqliteGradeRecord,
    grade_release,
    parse_sqlite_version,
)
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.volume import (
    MountSource,
    SystemMounts,
    VolumeAssessment,
    mount_point_problems,
    require_local_disk,
)
from trader.store.writer_lock import LockWaiter, WriterLock
from trader_domain.clock import Clock

_SW3_EVIDENCE = (
    "the Store opens a database only through open_writer (one lock-guarded connection per file) "
    "or open_reader (read-only); no other read-write opener exists in trader.store; enforced by "
    "tests/unit/store/test_single_writer.py::test_only_the_store_opens_databases"
)
_SW4_EVIDENCE = (
    "trader_shim, trader_harness and trader_lab import no database module; enforced by "
    "tests/unit/store/test_single_writer.py::test_satellite_packages_import_no_database_module"
)


def measured_sqlite_version() -> str | None:
    """The version of the SQLite library behind ``import sqlite3`` (VP-07), as text."""
    return sqlite3.sqlite_version


def _bound_settings(settings: DatabaseSettings, database: DatabaseFile) -> DatabaseSettings:
    """``settings`` with the canonical path of the file: the one SQLite, the lock and the ``-wal``
    and ``-shm`` names are all derived from (SW-1: one file, one name)."""
    try:
        return DatabaseSettings(
            path=database.path,
            synchronous=settings.synchronous,
            busy_timeout_ms=settings.busy_timeout_ms,
            wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
        )
    except ValidationError as exc:
        raise StoreError(
            StoreRefusal.PATH_INVALID, f"canonical path {database.path} is not usable: {exc}"
        ) from exc


def _require_existing_core_metadata(database: DatabaseFile) -> None:
    named = database.path.lstat()
    if (
        named.st_uid != os.geteuid()
        or (named.st_dev, named.st_ino) != database.key
        or database.problems()
    ):
        raise StoreError(StoreRefusal.PATH_INVALID, "existing Core metadata identity changed")


class Store:
    """Owner of every database handle of one process. Use from the thread that opens handles."""

    def __init__(
        self,
        clock: Clock,
        *,
        planned_writers_per_file: int = SINGLE_WRITER_COUNT,
        mounts: MountSource | None = None,
        lock_waiter: LockWaiter | None = None,
    ) -> None:
        """Create an empty Store.

        ``planned_writers_per_file`` is the design's number of writers or checkpointers per file.
        Anything but one grades BLOCKER on an affected release (AR-D-07, AR-DB-02). ``mounts`` is
        where the volume check reads the mount table (the kernel's when None). ``lock_waiter``
        makes the pause between two attempts of ``open_writer(wait_for_dead_holder=True)`` (the
        writer lock's ``EventLockWaiter`` when None).
        """
        if planned_writers_per_file < 1:
            raise StoreError(
                StoreRefusal.INVALID_ARGUMENT, "planned_writers_per_file must be at least 1"
            )
        self._clock = clock
        self._planned_writers = planned_writers_per_file
        self._mounts: MountSource = SystemMounts() if mounts is None else mounts
        self._lock_waiter = lock_waiter
        self._writers: dict[tuple[int, int], WriterConnection] = {}
        self._readers: list[ReaderConnection] = []
        self._volumes: dict[tuple[int, int], VolumeAssessment] = {}
        self._closed = False
        self._latest_grade: SqliteGradeRecord | None = None
        self._existing_core_open: _ExistingCoreOpen | None = None
        self._existing_core_close_attempted = False
        self._existing_core_reader_owner: _ExistingCoreOpen | None = None
        self._existing_core_reader_close_attempted = False
        self._existing_core_reader_close_errors: list[BaseException] = []

    @property
    def latest_grade(self) -> SqliteGradeRecord | None:
        """The grade computed by the most recent open or ``grade`` call, or None."""
        return self._latest_grade

    @property
    def volume_assessments(self) -> tuple[VolumeAssessment, ...]:
        """The volume grade of each database file this Store opened (the latest one per file).

        A WARN here (``VOLUME_DEVICE_UNKNOWN``) is for the health check; a volume that is not a
        local disk, or one attached through USB, never gets this far (the open is refused).
        """
        return tuple(self._volumes.values())

    @property
    def closed(self) -> bool:
        """True after ``close``."""
        return self._closed

    def open_writer(
        self, settings: DatabaseSettings, *, wait_for_dead_holder: bool = False
    ) -> WriterConnection:
        """Open the one read-write connection of ``settings.path``, creating the file if new.

        The file is created empty first when it is missing (the lock is derived from a file that
        exists), then identified (resolved path, ``st_dev`` and ``st_ino``). Any name of a file
        this Store already holds, and any file with a second name, is refused.

        ``wait_for_dead_holder`` must be True on every restart and emergency path: a writer that
        is still dying (blocked in I/O on the disk) still holds the lock, and only a refusal that
        survives the bounded wait (writer_lock.py) means "another instance is running". Whatever
        ``previous_exit_unclean`` says, recovery after the open runs unconditionally: the flag is
        diagnostic only.

        Raises:
            WriterLockHeldError: another handle holds the writer lock of this file.
            SqliteGradeBlockerError: the grade is BLOCKER (AR-D-07); nothing stays open.
            StoreError: any other refusal (path, volume, pragmas, lock file).
        """
        self._require_open()
        volume = self._precheck(settings)
        database = resolve_database_file(settings.path, create=True)
        key = database.key
        if key in self._writers:
            raise StoreError(
                StoreRefusal.WRITER_ALREADY_OPEN,
                f"{database.path} already has a read-write connection in this Store "
                f"(opened as {settings.path})",
            )
        bound = _bound_settings(settings, database)
        lock = WriterLock(bound.path, self._clock, self._lock_waiter)
        acquisition = lock.acquire(wait_for_dead_holder=wait_for_dead_holder)
        try:
            self._require_no_mounted_sqlite_file(bound.path)
            writer = WriterConnection.open(bound, lock, acquisition)
        except BaseException:
            lock.release()
            raise
        self._writers[key] = writer
        try:
            self._enforce_grade()
        except BaseException:
            del self._writers[key]
            writer.close()
            raise
        self._volumes[key] = volume
        return writer

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection:
        """Open an existing database read-only (``mode=ro``, ``query_only``, authorizer).

        Raises:
            StoreError: the file does not exist, is not WAL, or any other refusal.
            SqliteGradeBlockerError: the grade is BLOCKER; the handle is closed again.
        """
        self._require_open()
        volume = self._precheck(settings)
        database = resolve_database_file(settings.path, create=False)
        self._require_no_mounted_sqlite_file(database.path)
        reader = ReaderConnection.open(_bound_settings(settings, database))
        self._readers.append(reader)
        try:
            self._enforce_grade()
        except BaseException:
            self._readers.remove(reader)
            reader.close()
            raise
        self._volumes[database.key] = volume
        return reader

    def open_existing_core(
        self,
        settings: DatabaseSettings,
        *,
        wait_for_dead_holder: bool,
        check: Callable[[], None],
        deadline_ns: int,
    ) -> WriterConnection:
        """Open a versioned Core without any database-creation fallback.

        Missing Core is resolved before descriptors, lock sidecars or SQLite.
        The original creating opener and explicit commissioning remain unchanged.
        """
        self._require_open()
        if settings.path.name != "core.db" or settings.synchronous is not SynchronousMode.FULL:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "existing FULL Core required")
        check()
        database = resolve_database_file(settings.path, create=False)
        volume = self._precheck(settings)
        if self._existing_core_open is not None or database.key in self._writers:
            raise StoreError(StoreRefusal.WRITER_ALREADY_OPEN, "existing Core already has an owner")
        operation = _ExistingCoreOpen(self._clock, check, deadline_ns)
        self._existing_core_open = operation
        try:
            with operation.startup_scope():
                # Metadata only before kernel exclusion: closing any extra Core
                # FD could release another same-process SQLite owner's locks.
                _require_existing_core_metadata(database)
                operation.check()
                self._require_no_mounted_sqlite_file(database.path)
                bound = _bound_settings(settings, database)
                lock = WriterLock(bound.path, self._clock, self._lock_waiter)
                operation.lock = lock
                acquisition = lock.acquire_existing_core(
                    wait_for_dead_holder=wait_for_dead_holder,
                    check=operation.check,
                    deadline_ns=deadline_ns,
                    failure=operation,
                )
                # The exclusive native sidecar is held before the first Core FD.
                operation.pin(database)
                operation.check()
                operation.verify_file()
                self._require_no_mounted_sqlite_file(database.path)
                _inspect_existing_core_schema(bound, operation)
                operation.check()
                writer = WriterConnection.open_existing_core(
                    bound, lock, acquisition, operation=operation
                )
                self._writers[database.key] = writer
                self._enforce_grade()
                operation.check()
                operation.verify_file()
        except BaseException as error:
            operation.record(error)
            operation.close()
            raise
        else:
            self._volumes[database.key] = volume
            return writer

    def open_initial_core(
        self,
        settings: DatabaseSettings,
        *,
        check: Callable[[], None],
        deadline_ns: int,
    ) -> WriterConnection:
        """Exclusively create one absent FULL Core under the original writer lock.

        Only explicit commissioning calls this fixed operation. Normal startup
        continues to require an already versioned Core. The caller supplies its
        actual immutable horizon; no journal, shutdown or SQLite wait is renewed.
        Failed creation is never retried as opening or overwriting an existing file.
        """
        self._require_open()
        if settings.path.name != "core.db" or settings.synchronous is not SynchronousMode.FULL:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial FULL Core required")
        if self._existing_core_open is not None or self._writers or self._readers:
            raise StoreError(
                StoreRefusal.WRITER_ALREADY_OPEN, "dedicated initial Core owner required"
            )
        operation = _ExistingCoreOpen(self._clock, check, deadline_ns)
        self._existing_core_open = operation
        try:
            operation.check()
            path = require_initial_core_path(settings.path)
            volume = self._precheck(settings)
            self._require_no_mounted_sqlite_file(path)
            with operation.startup_scope():
                lock = WriterLock(path, self._clock, self._lock_waiter)
                operation.lock = lock
                lock.acquire_initial_core(
                    wait_for_dead_holder=True,
                    check=operation.check,
                    deadline_ns=deadline_ns,
                    failure=operation,
                )
                operation.check()
                database = operation.create_initial_file(path)
                bound = _bound_settings(settings, database)
                acquisition = lock.bind_initial_core(database, check=operation.check)
                operation.flush_initial_file()
                self._require_no_mounted_sqlite_file(path)
                require_initial_core_sidecars_absent(path)
                operation.check()
                writer = WriterConnection.open_existing_core(
                    bound, lock, acquisition, operation=operation
                )
                self._writers[database.key] = writer
                self._enforce_grade()
                operation.check()
                operation.verify_file()
        except BaseException as error:
            operation.record(error)
            self._close_existing_core()
            raise
        else:
            self._volumes[database.key] = volume
            return writer

    def open_existing_core_reader(
        self,
        settings: DatabaseSettings,
        *,
        writer: WriterConnection,
        check: Callable[[], None],
        deadline_ns: int,
    ) -> ReaderConnection:
        """An actual original Core writer's read-only borrower, with its own read budget."""
        self._require_open()
        if self._existing_core_open is not None or self._writers or self._readers:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "dedicated Core reader Store required")
        operation = writer._existing_core_open  # noqa: SLF001 -- Original Store/connection custody, never a caller permission flag.
        if operation is None or operation.writer is not writer:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "original existing Core owner required")
        if type(deadline_ns) is not int:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "original read deadline required")

        def read_check() -> None:
            check()
            if self._clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("existing Core read deadline expired")
            if operation.terminal or writer.closed:
                raise StoreError(StoreRefusal.HANDLE_CLOSED, "original Core owner unavailable")

        read_check()
        volume = self._precheck(settings)
        database = resolve_database_file(settings.path, create=False)
        if (
            operation.database is None
            or database != operation.database
            or settings.path.name != "core.db"
            or settings.synchronous is not SynchronousMode.FULL
        ):
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "same original FULL Core required")
        self._existing_core_reader_owner = operation
        try:
            operation.verify_file()
            self._require_no_mounted_sqlite_file(database.path)
            reader = ReaderConnection._open_existing_core(  # noqa: SLF001 -- Fixed original-owner reader, retained before configuration.
                _bound_settings(settings, database), operation, read_check, self._readers.append
            )
            self._enforce_grade()
            read_check()
            operation.verify_file()
        except BaseException as error:
            operation.record(error)
            try:
                self._close_existing_core_readers()
            except BaseException as cleanup:
                if cleanup is error:
                    raise
                raise BaseExceptionGroup(
                    "Core reader open and cleanup failed", [error, cleanup]
                ) from None
            raise
        else:
            self._volumes[database.key] = volume
            return reader

    @property
    def existing_core_debt(self) -> bool:
        """Physical existing-Core custody, including unknown close outcomes."""
        if self._existing_core_reader_owner is not None:
            return any(reader.existing_core_debt for reader in self._readers)
        return self._existing_core_open is not None and self._existing_core_open.has_debt

    def verify_handles(self) -> tuple[InvariantResult, ...]:
        """Re-check SW-1..SW-5 against this process's own open handles."""
        writer_problems, lock_problems = self._writer_problems()
        reader_problems = self._reader_problems()
        return (
            self._result_sw1([*writer_problems, *lock_problems]),
            self._result_sw2(reader_problems),
            InvariantResult(
                invariant_id="SW-3", status=InvariantStatus.BUILD_VERIFIED, evidence=_SW3_EVIDENCE
            ),
            InvariantResult(
                invariant_id="SW-4", status=InvariantStatus.BUILD_VERIFIED, evidence=_SW4_EVIDENCE
            ),
            self._result_sw5(lock_problems),
        )

    def grade(self) -> SqliteGradeRecord:
        """Grade the measured SQLite release against the current handles (AR-D-07)."""
        record = grade_release(
            version_text=measured_sqlite_version(),
            invariants=self.verify_handles(),
            planned_writers_per_file=self._planned_writers,
            ts_utc_ns=self._clock.now_utc_ns(),
        )
        self._latest_grade = record
        return record

    def close(self) -> None:
        """Close every reader, then every writer (the last connection removes the WAL)."""
        if self._existing_core_reader_owner is not None:
            self._close_existing_core_readers()
            return
        if self._existing_core_open is not None:
            self._close_existing_core()
            return
        if self._closed:
            return
        self._closed = True
        first_error: BaseException | None = None
        handles: list[ReaderConnection | WriterConnection] = [
            *self._readers,
            *self._writers.values(),
        ]
        for handle in handles:
            try:
                handle.close()
            except BaseException as exc:  # noqa: BLE001 - close everything, re-raise the first
                if first_error is None:
                    first_error = exc
        self._readers.clear()
        self._writers.clear()
        if first_error is not None:
            raise first_error

    def _close_existing_core_readers(self) -> None:
        operation = self._existing_core_reader_owner
        if operation is None:
            return
        self._closed = True
        errors = self._existing_core_reader_close_errors
        if not self._existing_core_reader_close_attempted:
            self._existing_core_reader_close_attempted = True
            for reader in self._readers:
                try:
                    reader.close()
                except BaseException as error:  # noqa: BLE001 -- Retain every actual read borrower without retiring the parent writer.
                    operation.record(error)
                    errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("Core read borrower retirement failed", errors)
        if self.existing_core_debt:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "Core read borrower retains raw custody")
        self._readers.clear()

    def _close_existing_core(self) -> None:
        operation = self._existing_core_open
        if operation is None:
            return
        self._closed = True
        if not self._existing_core_close_attempted:
            self._existing_core_close_attempted = True
            handles: list[ReaderConnection | WriterConnection] = [
                *self._readers,
                *(writer for writer in self._writers.values() if writer is not operation.writer),
            ]
            for index, handle in enumerate(handles):
                if operation.failed:
                    operation.borrowers.extend(handles[index:])
                    break
                try:
                    handle.close()
                except BaseException as error:  # noqa: BLE001 -- Keep the actual borrower and stop before dependent close.
                    operation.record(error)
                    operation.borrowers.extend(handles[index:])
                    break
        try:
            operation.close()
        finally:
            if not operation.has_debt:
                self._readers.clear()
                self._writers.clear()

    def __enter__(self) -> Self:
        """Context manager entry."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Context manager exit: close."""
        self.close()

    # -- internals ---------------------------------------------------------------------

    def _require_open(self) -> None:
        if self._closed:
            raise StoreError(StoreRefusal.STORE_CLOSED, "the Store is closed")

    def _precheck(self, settings: DatabaseSettings) -> VolumeAssessment:
        """Refusals that need no file handle: release, path, volume. Returns the volume grade."""
        version_text = measured_sqlite_version()
        parsed = parse_sqlite_version(version_text)
        if parsed is None:
            record = grade_release(
                version_text=version_text,
                invariants=(),
                planned_writers_per_file=self._planned_writers,
                ts_utc_ns=self._clock.now_utc_ns(),
            )
            self._latest_grade = record
            raise SqliteGradeBlockerError(f"SQLite version unreadable: {version_text!r}", record)
        if parsed < MIN_STRICT_RELEASE:
            raise StoreError(
                StoreRefusal.SQLITE_TOO_OLD,
                f"SQLite {version_text} is older than {MIN_STRICT_RELEASE}: STRICT tables "
                "(DB-08) are unavailable",
            )
        path = settings.path
        if path.is_dir():
            raise StoreError(StoreRefusal.PATH_INVALID, f"{path} is a directory")
        if not path.parent.is_dir():
            raise StoreError(StoreRefusal.PATH_INVALID, f"directory {path.parent} does not exist")
        return require_local_disk(path, self._mounts)

    def _mounted_sqlite_files(self, database_path: Path) -> list[str]:
        """The ``-wal`` and ``-shm`` names of the database that are mount points of their own."""
        return mount_point_problems(sqlite_sidecar_paths(database_path), self._mounts)

    def _require_no_mounted_sqlite_file(self, database_path: Path) -> None:
        """Refuse a file bind mount on the ``-wal`` or ``-shm`` name (volume.py)."""
        problems = self._mounted_sqlite_files(database_path)
        if problems:
            raise StoreError(StoreRefusal.PATH_INVALID, "; ".join(problems))

    def _enforce_grade(self) -> None:
        record = self.grade()
        if record.grade is SqliteGrade.BLOCKER:
            raise SqliteGradeBlockerError(
                "SQLite grade BLOCKER (AR-D-07): " + "; ".join(record.reasons), record
            )

    def _writer_problems(self) -> tuple[list[str], list[str]]:
        """Problems of the writer handles: (pragma and state problems, lock problems)."""
        problems: list[str] = []
        lock_problems: list[str] = []
        for writer in self._writers.values():
            name = writer.settings.path.name
            try:
                problems.extend(f"{name}: {item}" for item in writer.pragma_problems())
                problems.extend(f"{name}: {item}" for item in writer.file_problems())
                mounted = self._mounted_sqlite_files(writer.settings.path)
                problems.extend(f"{name}: {item}" for item in mounted)
                if not writer.lock_still_held():
                    lock_problems.append(f"{name}: writer lock is no longer held")
            except (sqlite3.Error, StoreError) as exc:
                problems.append(f"{name}: cannot be checked ({exc})")
        return problems, lock_problems

    def _reader_problems(self) -> list[str]:
        """Problems of the reader handles (SW-2)."""
        problems: list[str] = []
        for reader in self._readers:
            name = reader.settings.path.name
            try:
                problems.extend(f"{name}: {item}" for item in reader.pragma_problems())
                if not reader.checkpoint_is_refused():
                    problems.append(f"{name}: wal_checkpoint is not refused")
            except (sqlite3.Error, StoreError) as exc:
                problems.append(f"{name}: cannot be checked ({exc})")
        return problems

    def _result_sw1(self, problems: list[str]) -> InvariantResult:
        if problems:
            return InvariantResult(
                invariant_id="SW-1", status=InvariantStatus.VIOLATED, evidence="; ".join(problems)
            )
        count = len(self._writers)
        return InvariantResult(
            invariant_id="SW-1",
            status=InvariantStatus.VERIFIED,
            evidence=(
                f"{count} read-write connection(s), at most one per file, each bound to its "
                "OS-level writer lock; pragmas read back; each file has exactly one name"
            ),
        )

    def _result_sw2(self, problems: list[str]) -> InvariantResult:
        if problems:
            return InvariantResult(
                invariant_id="SW-2", status=InvariantStatus.VIOLATED, evidence="; ".join(problems)
            )
        count = len(self._readers)
        return InvariantResult(
            invariant_id="SW-2",
            status=InvariantStatus.VERIFIED,
            evidence=(
                f"{count} read-only connection(s): mode=ro, query_only on, authorizer refuses "
                "wal_checkpoint"
            ),
        )

    def _result_sw5(self, lock_problems: list[str]) -> InvariantResult:
        if lock_problems:
            return InvariantResult(
                invariant_id="SW-5",
                status=InvariantStatus.VIOLATED,
                evidence="; ".join(lock_problems),
            )
        return InvariantResult(
            invariant_id="SW-5",
            status=InvariantStatus.VERIFIED,
            evidence=(
                "every writer lock of this process is held; a maintenance tool cannot take it "
                "while core runs"
            ),
        )
