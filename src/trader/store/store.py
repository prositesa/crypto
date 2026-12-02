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

import sqlite3
from pathlib import Path
from threading import get_ident
from types import TracebackType
from typing import TYPE_CHECKING, Self

from pydantic import ValidationError

from trader.store.connection import (
    ReaderConnection,
    WriterConnection,
    _MarketStagingOpen,
    _OwnedDurability,
    _poison_snapshot_io,
)
from trader.store.constants import MARKET_DB_FILENAME, MIN_STRICT_RELEASE, SINGLE_WRITER_COUNT
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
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

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.reader_thread import DurabilitySignal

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
        self._handle_owners: dict[ReaderConnection | WriterConnection, int] = {}
        self._owned_durability = _OwnedDurability()
        self._retirement_signal: DurabilitySignal | None = None
        self._retirement_errors: list[BaseException] = []
        self._retirement_readers: set[ReaderConnection] = set()
        self._retirement_writers: set[WriterConnection] = set()
        self._retirement_reader_debt: list[tuple[ReaderConnection, sqlite3.Connection]] = []
        self._market_open: _MarketStagingOpen | None = None
        self._market_open_debt: list[_MarketStagingOpen] = []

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
        staging = self._market_open
        if staging is not None:
            staging.check()
        volume = self._precheck(settings)
        if staging is not None:
            staging.check()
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
        if staging is not None:
            staging.lock = lock
            staging.check()
        acquisition = lock.acquire(wait_for_dead_holder=wait_for_dead_holder)
        try:
            self._require_no_mounted_sqlite_file(bound.path)
            if staging is None:
                writer = WriterConnection.open(bound, lock, acquisition)
            else:
                writer = WriterConnection._open_market_staging(bound, lock, acquisition, staging)  # noqa: SLF001 -- The original Store owns this staging-only opener.
        except BaseException:
            if staging is None:
                lock.release()
            raise
        self._handle_owners[writer] = get_ident()
        self._writers[key] = writer
        try:
            if staging is not None:
                staging.check()
            self._enforce_grade()
        except BaseException:
            if staging is None:
                del self._writers[key]
                writer.close()
            raise
        self._volumes[key] = volume
        return writer

    def open_market_staging(
        self,
        settings: DatabaseSettings,
        check: "Callable[[], None]",
        *,
        durability: "DurabilitySignal",
    ) -> WriterConnection:
        """The original opener, FULL market only, with pre-wrapper failure custody."""
        self._require_open()
        if (
            settings.path.name != MARKET_DB_FILENAME
            or settings.synchronous is not SynchronousMode.FULL
            or self._market_open is not None
            or self._writers
            or self._readers
        ):
            raise StoreError(
                StoreRefusal.INVALID_ARGUMENT, "empty original FULL market Store required"
            )
        context = self._market_open = _MarketStagingOpen(check, durability)
        self._retirement_signal = durability
        try:
            writer = self.open_writer(settings)
            context.finish_progress()
            context.check()
        except BaseException as error:
            context.record(error)
            context.cleanup()
            if context.has_custody:
                self._market_open_debt.append(context)
            context.raise_errors()
            raise
        else:
            context.transfer()
            return writer
        finally:
            self._market_open = None

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection:
        """Open an existing database read-only (``mode=ro``, ``query_only``, authorizer).

        Raises:
            StoreError: the file does not exist, is not WAL, or any other refusal.
            SqliteGradeBlockerError: the grade is BLOCKER; the handle is closed again.
        """
        self._require_open()
        volume = self._precheck(settings, for_write=False)
        database = resolve_database_file(settings.path, create=False)
        self._require_no_mounted_sqlite_file(database.path)
        reader = ReaderConnection.open(_bound_settings(settings, database))
        self._handle_owners[reader] = get_ident()
        self._readers.append(reader)
        try:
            self._enforce_grade()
        except BaseException:
            self._readers.remove(reader)
            reader.close()
            raise
        self._volumes[database.key] = volume
        return reader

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
        signal = self._retirement_signal
        self.close_for_retirement(durability=self._owned_durability if signal is None else signal)

    def close_for_retirement(self, *, durability: "DurabilitySignal") -> None:
        """Once-only original handle retirement after the actual owner's jobs joined.

        This is not a timeout or a readiness flag. The worker that opened this
        Store owns every close. Failed reader objects/connections and writer
        leases remain retained as real debt; later calls never retry a close.
        """
        self._require_retirement_owner()
        previous = self._retirement_signal
        if previous is not None and previous.failed:
            durability.poison()
        self._retirement_signal = durability
        self._closed = True
        for context in self._market_open_debt:
            for error in context.errors:
                _poison_snapshot_io(error, durability)
                if error not in self._retirement_errors:
                    self._retirement_errors.append(error)
        self._retire_readers(durability)
        self._retire_writers(durability)
        errors = list(self._retirement_errors)
        if self._readers or self._writers or self._market_open_debt:
            errors.append(
                StoreError(StoreRefusal.HANDLE_CLOSED, "original Store retains close debt")
            )
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("original Store retirement failures", errors)

    def _require_retirement_owner(self) -> None:
        # Empty Store construction has no native-thread authority: production
        # hands that empty container to the original WriterThread factory.
        handles: list[ReaderConnection | WriterConnection] = [
            *self._readers,
            *self._writers.values(),
        ]
        live = {handle for handle in handles if not handle.closed}
        for reader, connection in self._retirement_reader_debt:
            try:
                _transaction = connection.in_transaction
            except sqlite3.ProgrammingError:
                continue  # Actual SQLite metadata confirms this object physically closed.
            live.add(reader)
        current = get_ident()
        if any(self._handle_owners.get(handle) != current for handle in live) or any(
            context.has_custody and context.native_owner != current
            for context in self._market_open_debt
        ):
            raise StoreError(
                StoreRefusal.HANDLE_CLOSED, "Store retirement needs actual handle owners"
            )

    def _retire_readers(self, durability: "DurabilitySignal") -> None:
        for reader in tuple(self._readers):
            if reader in self._retirement_readers:
                continue
            self._retirement_readers.add(reader)
            # Keep the actual SQLite object if legacy Reader.close reports an
            # error after clearing its wrapper. Read-only close cannot checkpoint.
            connection = reader._connection() if not reader.closed else None  # noqa: SLF001 -- Store owns this reader.
            try:
                reader.close()
            except BaseException as error:  # noqa: BLE001 -- Poison before any writer close begins.
                _poison_snapshot_io(error, durability)
                self._retirement_errors.append(error)
                if connection is not None:
                    self._retirement_reader_debt.append((reader, connection))
            else:
                self._readers.remove(reader)

    def _retire_writers(self, durability: "DurabilitySignal") -> None:
        for key, writer in tuple(self._writers.items()):
            if writer in self._retirement_writers:
                continue
            self._retirement_writers.add(writer)
            try:
                writer.close_for_retirement(durability=durability)
            except BaseException as error:  # noqa: BLE001 -- Each original lease keeps its actual errors/debt.
                _poison_snapshot_io(error, durability)
                if error not in self._retirement_errors:
                    self._retirement_errors.append(error)
            else:
                del self._writers[key]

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

    def _precheck(self, settings: DatabaseSettings, *, for_write: bool = True) -> VolumeAssessment:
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
        return require_local_disk(path, self._mounts, for_write=for_write)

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
