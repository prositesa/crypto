"""The two kinds of database handle the Store hands out (ARCHITECTURE.md AR-D-07).

``WriterConnection``: the one read-write connection of a database file, bound to its OS-level
writer lock (SW-1) and fenced by ``WriterAuthorizer`` (no ATTACH, no ``load_extension``, no change
of the journal mode, locking mode, ``synchronous``, ``query_only`` or automatic checkpoint, no
checkpoint except ``WriterConnection.checkpoint``). ``ReaderConnection``: ``mode=ro`` plus
``query_only`` plus the deny-by-default authorizer; it cannot write and cannot checkpoint (SW-2).

Both are opened with the documented pragmas (GLOSSARY.md 1.10, research/runtime.md section 9):
WAL, ``synchronous`` per file, foreign keys ON before any transaction, ``busy_timeout``,
``wal_autocheckpoint``; and ``SQLITE_DBCONFIG_DEFENSIVE`` on, ``SQLITE_DBCONFIG_TRUSTED_SCHEMA``
off (DB-06). Every value is read back and compared; any difference refuses the open.

Connections run in autocommit mode (``sqlite3.connect(autocommit=True)``): the module never
opens a transaction on its own. ``WriterConnection.transaction`` issues ``BEGIN IMMEDIATE`` and
``COMMIT`` explicitly. A connection belongs to the thread that created it (``check_same_thread``
stays on): the single writer task owns its thread.
"""

import errno
import os
import sqlite3
import stat
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from threading import Lock
from types import TracebackType
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict

from trader.store.authorizer import SnapshotVacuumAuthorizer, WriterAuthorizer, read_only_authorizer
from trader.store.constants import (
    DATABASE_FILE_MODE,
    FOREIGN_KEYS_ON,
    JOURNAL_MODE_WAL,
    MS_PER_S,
    QUERY_ONLY_OFF,
    QUERY_ONLY_ON,
    SYNCHRONOUS_FULL_CODE,
    SYNCHRONOUS_NORMAL_CODE,
)
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.errors import (
    ReadOnlyViolationError,
    StatementRefusedError,
    StoreError,
    StoreRefusal,
)
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_lock import LockAcquisition, WriterLock
from trader_domain.clock import Clock

if TYPE_CHECKING:
    from trader.store.snapshots import (
        DurabilityFailure,
        OriginalSnapshotFailureOwner,
        SnapshotTarget,
    )

SqlValue = int | float | str | bytes | None
Row = tuple[SqlValue, ...]
Params = Sequence[SqlValue] | Mapping[str, SqlValue]

_SYNCHRONOUS_CODES = {
    SynchronousMode.NORMAL: SYNCHRONOUS_NORMAL_CODE,
    SynchronousMode.FULL: SYNCHRONOUS_FULL_CODE,
}
_LOCKING_MODE_NORMAL = "normal"
_CHECKPOINT_RESULT_COLUMNS = 3


class CheckpointMode(StrEnum):
    """Modes of ``PRAGMA wal_checkpoint``. Only the writer may use them (SW-1, SW-2)."""

    PASSIVE = "PASSIVE"
    FULL = "FULL"
    RESTART = "RESTART"
    TRUNCATE = "TRUNCATE"


class CheckpointResult(BaseModel):
    """The three columns ``PRAGMA wal_checkpoint`` returns."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    busy: int
    wal_frames: int
    checkpointed_frames: int


class WriteResult(BaseModel):
    """Outcome of one write statement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rowcount: int
    lastrowid: int | None


def _database_uri(path: Path, mode: str) -> str:
    """SQLite URI of ``path`` with the given ``mode`` (``rwc`` or ``ro``)."""
    return f"{path.resolve().as_uri()}?mode={mode}"


def _scalar(conn: sqlite3.Connection, pragma: str) -> SqlValue:
    """First column of the first row of ``PRAGMA <pragma>`` (None when no row)."""
    row = conn.execute(f"PRAGMA {pragma}").fetchone()
    if row is None:
        return None
    value: SqlValue = row[0]
    return value


def _require_config_api(conn: sqlite3.Connection) -> None:
    """VP-07: ``setconfig``, ``getconfig`` and ``set_authorizer`` must exist. Fail closed."""
    missing = [
        name
        for name in ("setconfig", "getconfig", "set_authorizer")
        if not callable(getattr(conn, name, None))
    ]
    if missing:
        raise StoreError(
            StoreRefusal.SQLITE_API_MISSING,
            f"sqlite3.Connection lacks {', '.join(missing)}; DB-06 and DB-07 cannot be applied",
        )


def _apply_hardening(conn: sqlite3.Connection) -> None:
    """DEFENSIVE on, TRUSTED_SCHEMA off (research/runtime.md DB-06)."""
    conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)  # noqa: FBT003
    conn.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)  # noqa: FBT003


def _hardening_problems(conn: sqlite3.Connection) -> list[str]:
    """Differences between the wanted DBCONFIG state and the connection's."""
    problems: list[str] = []
    if conn.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE) is not True:
        problems.append("SQLITE_DBCONFIG_DEFENSIVE is not on")
    if conn.getconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA) is not False:
        problems.append("SQLITE_DBCONFIG_TRUSTED_SCHEMA is not off")
    return problems


def _common_problems(conn: sqlite3.Connection, settings: DatabaseSettings) -> list[str]:
    """Pragma differences common to both handle kinds (read-back of what was set)."""
    problems: list[str] = []
    expected: dict[str, SqlValue] = {
        "journal_mode": JOURNAL_MODE_WAL,
        "synchronous": _SYNCHRONOUS_CODES[settings.synchronous],
        "foreign_keys": FOREIGN_KEYS_ON,
        "busy_timeout": settings.busy_timeout_ms,
        "wal_autocheckpoint": settings.wal_autocheckpoint_pages,
        "locking_mode": _LOCKING_MODE_NORMAL,
    }
    for name, wanted in expected.items():
        found = _scalar(conn, name)
        if found != wanted:
            problems.append(f"PRAGMA {name} is {found!r}, expected {wanted!r}")
    problems.extend(_hardening_problems(conn))
    return problems


def _writer_problems(conn: sqlite3.Connection, settings: DatabaseSettings) -> list[str]:
    """Differences between the wanted writer state and the connection's (empty when sound)."""
    problems = _common_problems(conn, settings)
    found = _scalar(conn, "query_only")
    if found != QUERY_ONLY_OFF:
        problems.append(f"PRAGMA query_only is {found!r}, expected {QUERY_ONLY_OFF!r}")
    return problems


def _reader_problems(
    conn: sqlite3.Connection,
    settings: DatabaseSettings,
    *,
    expected_journal_mode: str = JOURNAL_MODE_WAL,
) -> list[str]:
    """Differences between the wanted reader state and the connection's.

    The reader sets no ``synchronous``, ``wal_autocheckpoint`` or journal mode (it cannot
    change them), so only what it controls is compared; the journal mode must read ``wal``.
    """
    problems: list[str] = []
    expected: dict[str, SqlValue] = {
        "journal_mode": expected_journal_mode,
        "foreign_keys": FOREIGN_KEYS_ON,
        "busy_timeout": settings.busy_timeout_ms,
        "query_only": QUERY_ONLY_ON,
    }
    for name, wanted in expected.items():
        found = _scalar(conn, name)
        if found != wanted:
            problems.append(f"PRAGMA {name} is {found!r}, expected {wanted!r}")
    problems.extend(_hardening_problems(conn))
    return problems


def _configure_writer(conn: sqlite3.Connection, settings: DatabaseSettings) -> WriterAuthorizer:
    """Apply and verify the documented pragmas on a fresh read-write connection.

    Returns the authorizer that now fences the connection (installed last: the Store's own
    pragmas above are the only ones that may change the state SW-1 depends on).
    """
    _require_config_api(conn)
    _apply_hardening(conn)
    wal = _scalar(conn, f"journal_mode={JOURNAL_MODE_WAL}")
    if wal != JOURNAL_MODE_WAL:
        raise StoreError(
            StoreRefusal.NOT_WAL,
            f"{settings.path} refused WAL (journal_mode={wal!r}); a local disk is required",
        )
    conn.execute(f"PRAGMA synchronous={settings.synchronous.value}").close()
    conn.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    conn.execute(f"PRAGMA wal_autocheckpoint={settings.wal_autocheckpoint_pages}").close()
    authorizer = WriterAuthorizer()
    conn.set_authorizer(authorizer)
    problems = _writer_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))
    return authorizer


def _reader_settings(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    """Apply the original reader hardening and authorizer, without changing journal mode."""
    _require_config_api(conn)
    conn.execute(f"PRAGMA query_only={QUERY_ONLY_ON}").close()
    _apply_hardening(conn)
    conn.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    conn.set_authorizer(read_only_authorizer)


def _configure_reader(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    """Apply and verify the original strict-WAL read-only state."""
    _reader_settings(conn, settings)
    problems = _reader_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))


class _ExistingCoreOpen:
    """Actual new-path SQLite/file/lock custody; errors never imply retirement."""

    def __init__(self, clock: Clock, check: Callable[[], None], deadline_ns: int) -> None:
        if type(deadline_ns) is not int:
            raise StoreError(
                StoreRefusal.INVALID_ARGUMENT, "existing Core absolute deadline required"
            )
        self.clock, self.current, self.deadline_ns = clock, check, deadline_ns
        self.database: DatabaseFile | None = None
        self.pin_fd: int | None = None
        self.pin_close_attempted = False
        self.initial_directory: Path | None = None
        self.initial_directory_key: tuple[int, int] | None = None
        self.initial_directory_fd: int | None = None
        self.initial_directory_close_attempted = False
        self.lock: WriterLock | None = None
        self.raw: sqlite3.Connection | None = None
        self.raw_close_attempted = False
        self.writer: WriterConnection | None = None
        self.borrowers: list[ReaderConnection | WriterConnection] = []
        self.readers: list[ReaderConnection] = []
        self.failed = False
        self.errors: list[BaseException] = []
        self.active = False
        self.progress_installed = False
        self.progress_failed = False
        self.rollback_failed = False
        self.callback_error: BaseException | None = None
        self.close_attempted = False
        self.close_errors: list[BaseException] = []

    def record(self, error: BaseException) -> None:
        self.storage_error(error, set())
        if isinstance(error, BaseExceptionGroup):
            for child in error.exceptions:
                self.record(child)
        elif all(previous is not error for previous in self.errors):
            self.errors.append(error)

    def poison(self, error: BaseException) -> None:
        self.failed = True
        self.record(error)

    def storage_error(self, error: BaseException, seen: set[int]) -> None:
        if id(error) in seen:
            return
        seen.add(id(error))
        if isinstance(error, BaseExceptionGroup):
            for child in error.exceptions:
                self.storage_error(child, seen)
        if isinstance(error, sqlite3.Error):
            code = getattr(error, "sqlite_errorcode", None)
            if type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}:
                self.failed = True
        elif isinstance(error, OSError) and error.errno in {
            errno.EIO,
            errno.ENOSPC,
            errno.EDQUOT,
            errno.EROFS,
        }:
            self.failed = True
        if error.__cause__ is not None:
            self.storage_error(error.__cause__, seen)

    def check(self) -> None:
        if self.failed:
            raise StoreError(
                StoreRefusal.HANDLE_CLOSED, "existing Core stopped after storage failure"
            )
        self.current()
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise TimeoutError("existing Core startup deadline expired")

    def pin(self, database: DatabaseFile) -> None:
        self.check()
        if self.pin_fd is not None:
            self.verify_file()
            return
        self.database = database
        self.pin_fd = os.open(database.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        self.pin_close_attempted = False
        self.verify_file()

    def verify_file(self) -> None:
        database, fd = self.database, self.pin_fd
        if database is None or fd is None:
            raise StoreError(StoreRefusal.PATH_INVALID, "existing Core file custody missing")
        status = os.fstat(fd)
        if (
            not stat.S_ISREG(status.st_mode)
            or status.st_uid != os.geteuid()
            or status.st_nlink != 1
            or (status.st_dev, status.st_ino) != database.key
            or database.problems()
        ):
            raise StoreError(StoreRefusal.PATH_INVALID, "existing Core file identity changed")
        self.verify_initial_directory()

    def create_initial_file(self, path: Path) -> DatabaseFile:
        """Retain the original directory and O_EXCL creator before any fallible inspection.

        The caller already owns the original kernel writer lock. The creator is
        the Core pin until the original SQLite connection has physically retired.
        No existing file is opened, replaced, removed or treated as a new database.
        """
        self.check()
        if self.pin_fd is not None or self.initial_directory_fd is not None:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial Core custody already held")
        self.initial_directory = path.parent
        self.initial_directory_fd = os.open(
            path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        directory = os.fstat(self.initial_directory_fd)
        self.initial_directory_key = (directory.st_dev, directory.st_ino)
        self.verify_initial_directory()
        self.check()
        self.pin_fd = os.open(
            path.name,
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            DATABASE_FILE_MODE,
            dir_fd=self.initial_directory_fd,
        )
        database = resolve_database_file(path, create=False)
        self.database = database
        self.verify_file()
        self.check()
        return database

    def verify_initial_directory(self) -> None:
        """The retained creation directory must still be the original canonical parent."""
        directory, key = self.initial_directory, self.initial_directory_key
        if directory is None or key is None:
            return
        named = directory.lstat()
        if (
            not stat.S_ISDIR(named.st_mode)
            or (named.st_dev, named.st_ino) != key
            or os.path.realpath(directory) != str(directory)
        ):
            raise StoreError(StoreRefusal.PATH_INVALID, "initial Core directory identity changed")
        if self.initial_directory_fd is not None:
            held = os.fstat(self.initial_directory_fd)
            if not stat.S_ISDIR(held.st_mode) or (held.st_dev, held.st_ino) != key:
                raise StoreError(StoreRefusal.PATH_INVALID, "initial Core directory FD changed")

    def flush_initial_file(self) -> None:
        """Flush the owned empty file and both new names before mutable SQLite work."""
        self.check()
        self.verify_file()
        pin, directory = self.pin_fd, self.initial_directory_fd
        if pin is None or directory is None:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial Core descriptors required")
        for fd in (pin, directory):
            self.check()
            try:
                os.fsync(fd)
            except OSError as error:
                self.poison(error)
                raise
        self.check()
        self.verify_file()
        cleanup = self.close_initial_directory()
        if cleanup is not None:
            raise cleanup

    def close_initial_directory(self) -> BaseException | None:
        fd = self.initial_directory_fd
        if fd is None or self.initial_directory_close_attempted:
            return None
        self.initial_directory_close_attempted = True
        try:
            os.close(fd)
        except BaseException as error:  # noqa: BLE001 -- An uncertain close retains actual directory custody.
            self.record(error)
            return error
        else:
            self.initial_directory_fd = None
            return None

    def _progress(self) -> int:
        try:
            self.check()
        except BaseException as error:  # noqa: BLE001 -- Preserve the original callback cancellation outside SQLite.
            self.callback_error = error
            return 1
        return 0

    def attach(self, connection: sqlite3.Connection) -> None:
        if self.raw is not None:
            raise StoreError(
                StoreRefusal.WRITER_ALREADY_OPEN, "existing Core raw connection retained"
            )
        self.raw = connection
        self.raw_close_attempted = False
        if self.active:
            connection.set_progress_handler(self._progress, 1000)
            self.progress_installed = True

    def retire_progress(self) -> None:
        if self.failed:
            return  # Retain the native borrower without another mutable SQLite call.
        if self.raw is not None and self.progress_installed:
            self.progress_installed = False
            try:
                self.raw.set_progress_handler(None, 0)
            except BaseException:
                self.progress_failed = True
                raise

    def operation_error(self, error: BaseException) -> BaseException:
        # A distinct SQL failure is retained and poisoned before any close attempt.
        self.storage_error(error, set())
        callback = self.callback_error if self.active else None
        if callback is not None and callback is not error and isinstance(error, sqlite3.Error):
            code = getattr(error, "sqlite_errorcode", None)
            if type(code) is int and code & 0xFF == sqlite3.SQLITE_INTERRUPT:
                return callback
            return BaseExceptionGroup(
                "existing Core callback and SQLite operation failed", [callback, error]
            )
        return error

    @property
    def terminal(self) -> bool:
        """Actual unusable state; historical propagated errors are not physical debt."""
        return (
            self.failed
            or self.progress_failed
            or self.rollback_failed
            or self.close_attempted
            or bool(self.borrowers)
            or any(reader.existing_core_retirement_failed for reader in self.readers)
            or (self.raw_close_attempted and self.raw is not None)
            or (self.pin_close_attempted and self.pin_fd is not None)
            or (self.initial_directory_close_attempted and self.initial_directory_fd is not None)
        )

    def require_usable(self) -> None:
        """Recheck actual terminal custody without renewing or reusing startup time."""
        if self.terminal:
            self.raise_errors()
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core retains terminal debt")

    @contextmanager
    def startup_scope(self) -> Iterator[None]:
        if self.active or self.terminal:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core startup scope unavailable")
        failures: list[BaseException] = []
        self.active = True
        self.callback_error = None
        try:
            self.check()
            if self.database is not None:
                self.pin(self.database)
            if self.raw is not None:
                self.raw.set_progress_handler(self._progress, 1000)
                self.progress_installed = True
            yield
            self.check()
            self.verify_file()
        except BaseException as error:  # noqa: BLE001 -- Cleanup must retain cancellation and independent SQLite errors.
            primary = self.operation_error(error)
            self.record(primary)
            failures.append(primary)
        finally:
            try:
                self.retire_progress()
            except BaseException as error:  # noqa: BLE001 -- Retain progress-retirement debt with the primary.
                self.record(error)
                failures.append(error)
            self.active = False
            self.callback_error = None
            if self.raw is None and not self.borrowers:
                cleanup = self.close_pin()
                if cleanup is not None:
                    failures.append(cleanup)
                cleanup = self.close_initial_directory()
                if cleanup is not None:
                    failures.append(cleanup)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("existing Core startup and cleanup failed", failures)

    def close_pin(self) -> BaseException | None:
        fd = self.pin_fd
        if fd is None or self.pin_close_attempted:
            return None
        self.pin_close_attempted = True
        try:
            os.close(fd)
        except BaseException as error:  # noqa: BLE001 -- A reported close failure retains this exact descriptor.
            self.record(error)
            return error
        else:
            self.pin_fd = None
            return None

    def close_raw(self) -> BaseException | None:
        connection = self.raw
        if connection is None or self.raw_close_attempted:
            return None
        if any(not reader.closed for reader in self.readers):
            return None
        if self.failed or self.progress_failed or self.rollback_failed:
            return None  # Retain the actual SQLite borrower and its kernel lock.
        self.retire_progress()
        self.raw_close_attempted = True
        try:
            connection.close()
        except BaseException as error:  # noqa: BLE001 -- An uncertain native close is never retried or called retired.
            self.record(error)
            return error
        else:
            self.raw = None
            if self.writer is not None:
                self.writer._conn = None  # noqa: SLF001 -- The same original raw connection has physically closed.
            return None

    @property
    def has_debt(self) -> bool:
        return (
            bool(self.borrowers)
            or any(not reader.closed for reader in self.readers)
            or self.raw is not None
            or self.pin_fd is not None
            or self.initial_directory_fd is not None
            or (self.lock is not None and self.lock.existing_core_debt)
        )

    def _close_owned(self) -> None:
        if not self.borrowers:
            try:
                cleanup = self.close_raw()
                if cleanup is not None:
                    self.close_errors.append(cleanup)
            except BaseException as error:  # noqa: BLE001 -- Keep all actual close/progress failures.
                self.record(error)
                self.close_errors.append(error)
        if self.raw is None and not self.borrowers:
            cleanup = self.close_pin()
            if cleanup is not None:
                self.close_errors.append(cleanup)
            cleanup = self.close_initial_directory()
            if cleanup is not None:
                self.close_errors.append(cleanup)
        if (
            not self.borrowers
            and self.raw is None
            and self.pin_fd is None
            and self.initial_directory_fd is None
            and self.lock is not None
        ):
            try:
                self.lock.release_existing_core(durability_failed=self.failed)
            except BaseException as error:  # noqa: BLE001 -- Preserve sidecar retirement errors with the primary.
                self.record(error)
                self.close_errors.append(error)

    def close(self) -> None:
        if not self.close_attempted:
            self.close_attempted = True
            self._close_owned()
        if self.has_debt and not self.errors:
            self.record(
                StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core retains physical close debt")
            )
        if self.has_debt or self.failed or self.progress_failed or self.rollback_failed:
            self.raise_errors()
        if len(self.close_errors) == 1:
            raise self.close_errors[0]
        if self.close_errors:
            raise BaseExceptionGroup("existing Core retirement failed", self.close_errors)

    def raise_errors(self) -> None:
        if len(self.errors) == 1:
            raise self.errors[0]
        if self.errors:
            raise BaseExceptionGroup("existing Core operation and cleanup failed", self.errors)


def _inspect_existing_core_schema(settings: DatabaseSettings, operation: _ExistingCoreOpen) -> None:
    """Closed read-only probe; normal ReaderConnection remains strict WAL."""
    from trader.store.migrate import observe_schema  # noqa: PLC0415 -- Original migration observer depends on this handle module.

    operation.check()
    operation.verify_file()
    connection = sqlite3.connect(
        _database_uri(settings.path, "ro"),
        uri=True,
        timeout=settings.busy_timeout_ms / MS_PER_S,
        autocommit=True,
    )
    operation.attach(connection)
    _require_config_api(connection)
    connection.execute(f"PRAGMA query_only={QUERY_ONLY_ON}").close()
    _apply_hardening(connection)
    connection.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    connection.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    connection.set_authorizer(read_only_authorizer)
    if (
        _scalar(connection, "journal_mode") not in {"delete", JOURNAL_MODE_WAL}
        or _scalar(connection, "query_only") != QUERY_ONLY_ON
        or _scalar(connection, "foreign_keys") != FOREIGN_KEYS_ON
        or _hardening_problems(connection)
    ):
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, "existing Core read-only probe refused")
    reader = ReaderConnection(settings, connection)
    try:
        fact = observe_schema(reader, operation.clock)
        operation.check()
        operation.verify_file()
        if fact is None:
            raise StoreError(StoreRefusal.DATABASE_MISSING, "existing versioned Core required")
    finally:
        # The attempt owns the same raw connection until a confirmed physical close.
        reader._conn = None  # noqa: SLF001 -- Custody stays with the attempt, never this temporary read wrapper.
    operation.close_raw()
    operation.raise_errors()
    if operation.raw is not None:
        raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core probe retains SQLite debt")


def _wrap_open_error(path: Path, exc: sqlite3.Error) -> StoreError:
    """Translate a SQLite error during open into a refusal."""
    return StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}")


_NOT_AUTHORIZED = "not authorized"


def _connect_read_only(
    settings: DatabaseSettings, *, detached_copy: DatabaseFile | None = None
) -> sqlite3.Connection:
    """The single source-read opener; an explicitly detached copy is immutable."""
    if not settings.path.is_file():
        raise StoreError(
            StoreRefusal.DATABASE_MISSING,
            f"{settings.path} does not exist; only the writer creates a database",
        )
    uri = _database_uri(settings.path, "ro")
    if detached_copy is not None:
        if detached_copy.path != settings.path or detached_copy.problems():
            raise StoreError(StoreRefusal.PATH_INVALID, "detached snapshot identity changed")
        if settings.path.name in {"core.db", "market.db", "paper.db"}:
            raise StoreError(
                StoreRefusal.INVALID_ARGUMENT, "a live database is not a detached copy"
            )
        sidecars = (
            *sqlite_sidecar_paths(settings.path),
            settings.path.with_name(settings.path.name + "-journal"),
        )
        if any(path.exists() for path in sidecars):
            raise StoreError(
                StoreRefusal.PATH_INVALID, "detached snapshot still has SQLite sidecars"
            )
        uri += "&immutable=1"
    try:
        return sqlite3.connect(
            uri, uri=True, timeout=settings.busy_timeout_ms / MS_PER_S, autocommit=True
        )
    except sqlite3.Error as exc:
        raise _wrap_open_error(settings.path, exc) from exc


def _retire_snapshot_connection(
    conn: sqlite3.Connection,
    original: BaseException | None,
    *,
    durability: "DurabilityFailure | None" = None,
    failure_owner: "OriginalSnapshotFailureOwner | None" = None,
) -> None:
    """Close the private one-operation connection, preserving body and cleanup errors."""
    failures: list[BaseException] = []
    if original is not None and failure_owner is not None:
        failure_owner.record_existing_core_failure(original)
    try:
        conn.set_progress_handler(None, 0)
    except BaseException as error:  # noqa: BLE001 - Both cleanup steps run before any error is raised.
        if failure_owner is not None:
            failure_owner.record_existing_core_failure(error)
        if durability is not None:
            _poison_snapshot_io(error, durability)
        failures.append(error)
    try:
        conn.close()
    except BaseException as error:  # noqa: BLE001 - Preserve the original operation error too.
        if failure_owner is not None:
            failure_owner.record_existing_core_failure(error)
        if durability is not None:
            _poison_snapshot_io(error, durability)
        failures.append(error)
    if failures:
        errors = failures if original is None else [original, *failures]
        raise BaseExceptionGroup("snapshot SQLite operation cleanup failed", errors) from None


def _poison_snapshot_io(
    error: BaseException,
    durability: "DurabilityFailure",
    *,
    failure_owner: "OriginalSnapshotFailureOwner | None" = None,
) -> None:
    """Publish a real I/O failure before any private connection cleanup begins."""
    if failure_owner is not None:
        failure_owner.record_existing_core_failure(error)
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            _poison_snapshot_io(child, durability)
    elif isinstance(error, OSError):
        if error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT, errno.EROFS}:
            durability.poison()
    elif isinstance(error, sqlite3.Error):
        code = getattr(error, "sqlite_errorcode", None)
        if type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}:
            durability.poison()
    elif isinstance(error, StoreError) and isinstance(error.__cause__, sqlite3.Error):
        _poison_snapshot_io(error.__cause__, durability)


def _configure_snapshot_copy(
    conn: sqlite3.Connection, database: DatabaseFile, settings: DatabaseSettings
) -> str:
    _reader_settings(conn, settings)
    mode = _scalar(conn, "journal_mode")
    if type(mode) is not str or mode not in {"delete", JOURNAL_MODE_WAL}:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, "detached copy journal mode refused")
    problems = _reader_problems(conn, settings, expected_journal_mode=mode)
    if problems or database.problems():
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, "detached copy reader checks failed")
    return mode


def _configure_snapshot_source(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    _require_config_api(conn)
    _apply_hardening(conn)
    conn.execute("PRAGMA synchronous=FULL").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    if (
        _scalar(conn, "synchronous") != SYNCHRONOUS_FULL_CODE
        or _scalar(conn, "query_only") != QUERY_ONLY_OFF
        or _scalar(conn, "journal_mode") != JOURNAL_MODE_WAL
        or _hardening_problems(conn)
    ):
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, "snapshot source configuration refused")


def _snapshot_target_check(
    target: "SnapshotTarget", check: Callable[[], None], durability: "DurabilityFailure"
) -> None:
    check()
    target.check()
    if durability.failed:
        raise StoreError(StoreRefusal.OPEN_FAILED, "snapshot durability attempt failed")


def _snapshot_source_identity(database: DatabaseFile, settings: DatabaseSettings) -> None:
    if database.path != settings.path or database.problems():
        raise StoreError(StoreRefusal.PATH_INVALID, "snapshot source identity changed")


def _sqlite_error_code(exc: sqlite3.Error) -> int | None:
    """``sqlite_errorcode`` of ``exc``; None for errors raised by Python itself.

    ``ProgrammingError`` for a wrong binding count or for several statements in one string comes
    from the ``sqlite3`` module, not from the engine, and has no ``sqlite_errorcode``.
    """
    code: int | None = getattr(exc, "sqlite_errorcode", None)
    return code


def _is_authorization_error(exc: sqlite3.DatabaseError) -> bool:
    """True when the authorizer refused the statement.

    SQLite reports most refusals as ``SQLITE_AUTH``, but a refused function call comes back as a
    plain ``SQLITE_ERROR`` whose message starts with "not authorized".
    """
    return _sqlite_error_code(exc) == sqlite3.SQLITE_AUTH or _NOT_AUTHORIZED in str(exc)


def _in_transaction(conn: sqlite3.Connection) -> bool:
    """Whether SQLite reports an open transaction (a function: no stale type narrowing)."""
    return conn.in_transaction


@contextmanager
def _writer_refusals(sql: str) -> Iterator[None]:
    """Turn an authorizer refusal of the writer connection into ``StatementRefusedError``."""
    try:
        yield
    except sqlite3.DatabaseError as exc:
        if _is_authorization_error(exc):
            raise StatementRefusedError(f"writer connection refused: {sql!r}") from exc
        raise


_AUDIT_SCHEMA_ACTIONS = frozenset(
    getattr(sqlite3, name)
    for name in (
        "SQLITE_CREATE_INDEX",
        "SQLITE_CREATE_TABLE",
        "SQLITE_CREATE_TRIGGER",
        "SQLITE_CREATE_VIEW",
        "SQLITE_CREATE_VTABLE",
        "SQLITE_DROP_INDEX",
        "SQLITE_DROP_TABLE",
        "SQLITE_DROP_TRIGGER",
        "SQLITE_DROP_VIEW",
        "SQLITE_DROP_VTABLE",
        "SQLITE_ALTER_TABLE",
        "SQLITE_REINDEX",
    )
)
# Authorizer actions of a statement that writes rows of the ``config`` table (trigger bodies
# included: SQLite authorizes them while preparing the outer statement).
_CONFIG_WRITE_ACTIONS = frozenset(
    {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}
)
_CONFIG_TABLE = "config"


class WriterConnection:
    """The single read-write connection of one database file, bound to its writer lock."""

    def __init__(
        self,
        settings: DatabaseSettings,
        conn: sqlite3.Connection,
        lock: WriterLock,
        acquisition: LockAcquisition,
        authorizer: WriterAuthorizer,
    ) -> None:
        """Wrap an already configured connection. Use ``open`` instead of calling this."""
        self._settings = settings
        self._conn: sqlite3.Connection | None = conn
        self._lock = lock
        self._acquisition = acquisition
        self._authorizer = authorizer
        self._in_transaction = False
        self._schema_epoch = 0
        self._config_epoch = 0
        self._config_prepared = False
        self._config_statements: set[str] = set()
        self.audit_prefix_owner: object | None = None
        self._audit_observer: Callable[..., int] | None = None
        self._read_budget_token: object | None = None
        self._read_budget_check: Callable[[], None] | None = None
        self._read_budget_error: BaseException | None = None
        self._health_lock = Lock()
        self._health_integrity: bool | None = None
        self._health_audit: bool | None = None
        self._health_chain_failed = False
        self._health_audit_pending = False
        self._existing_core_open: _ExistingCoreOpen | None = None

    def _health_snapshot(self) -> tuple[bool | None, bool | None]:
        """Only this opened connection's observed outcomes; no future-write guarantee.

        A closed handle reports (None, None): unknown, never healthy.
        """
        with self._health_lock:
            if self._conn is None:
                return None, None
            return self._health_integrity, self._health_audit

    def _health_error(self, error: sqlite3.Error) -> None:
        operation = self._existing_core_open
        if operation is not None:
            operation.storage_error(error, set())
            if operation.failed:
                operation.record(error)
        code = getattr(error, "sqlite_errorcode", None)
        if type(code) is int and code & 0xFF in {sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB}:
            with self._health_lock:
                self._health_integrity = False
                self._health_audit = False

    def _audit_chain_failed(self) -> None:
        # Restrictive only. A later append cannot repair a known broken chain.
        with self._health_lock:
            self._health_chain_failed = True
            self._health_audit = False

    def _quick_check(self) -> None:
        """S1 on the original writer thread, before migrations and exposure."""
        if self.query("PRAGMA quick_check") != [("ok",)]:
            with self._health_lock:
                self._health_integrity = False
            raise StoreError(StoreRefusal.OPEN_FAILED, "native SQLite quick_check refused")
        with self._health_lock:
            # There is no in-process clear of known corruption in this slice.
            if self._health_integrity is not False:
                self._health_integrity = True

    def _append_audit(self, params: Params) -> WriteResult:
        connection = self._connection()
        try:
            result = self.execute(
                "INSERT INTO audit_log(seq,database_name,book,ts_utc_ns,ts_ns,actor,component,user,"
                "ai_provider,ai_model,action,input_ref,decision,risk_result,execution_result,"
                "payload_json,payload_hash,prev_hash,row_hash,risk_record_hash) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                params,
            )
        except (sqlite3.Error, StoreError):
            with self._health_lock:
                self._health_audit = False
            raise
        if connection.in_transaction:
            self._health_audit_pending = True
        else:
            # execute returned from a real SQLite autocommit, not a staging call.
            with self._health_lock:
                if self._health_integrity is not False and not self._health_chain_failed:
                    self._health_audit = True
        return result

    def _health_connection(self) -> sqlite3.Connection:  # SHIM-UNTIL-S17
        """The open SQLite connection; StoreError HANDLE_CLOSED once this handle is closed.

        A shim only. S11 (store/repos/paper_protection.read_check and the name in the
        store/repos/paper.py protection census) and S17 must both stop using it before
        it and its module alias are deleted.
        """
        return self._connection()

    def _observe_authorization(
        self,
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,
        source: str | None,
    ) -> int:
        decision = self._authorizer(action, arg1, arg2, dbname, source)
        if (
            decision == sqlite3.SQLITE_OK
            and action in _CONFIG_WRITE_ACTIONS
            and arg1 is not None
            and arg1.casefold() == _CONFIG_TABLE
        ):
            self._config_prepared = True
        if decision == sqlite3.SQLITE_OK and (
            action in _AUDIT_SCHEMA_ACTIONS
            or (
                action == sqlite3.SQLITE_PRAGMA
                and arg2 is not None
                and arg1 is not None
                and arg1.casefold() in {"schema_version", "writable_schema", "recursive_triggers"}
            )
        ):
            self._schema_epoch += 1
        return decision

    @property
    def audit_observer_owned(self) -> bool:
        observer = self._audit_observer
        return (
            getattr(observer, "__self__", None) is self
            and getattr(observer, "__func__", None) is WriterConnection._observe_authorization
        )

    @property
    def audit_schema_epoch(self) -> int:
        """Native accepted schema operations; diagnostic continuity, never permission."""
        return self._schema_epoch

    @property
    def transaction_active(self) -> bool:
        return self._connection().in_transaction

    @property
    def config_write_epoch(self) -> int:
        """Executions on THIS connection of a statement that writes the ``config`` table.

        Never decreases (a rollback included). Diagnostic continuity, never permission.
        """
        return self._config_epoch

    def _fold_stale_config_flag(self) -> None:
        # A flag raised by an unwrapped path (a PRAGMA, BEGIN/COMMIT, checkpoint) counts once,
        # conservatively, and is never charged to an unrelated SQL text.
        if self._config_prepared:
            self._config_prepared = False
            self._config_epoch += 1

    @contextmanager
    def _config_execution(self, sql: str) -> Iterator[None]:
        """Count every execution of a config-writing statement, cached ones included.

        The authorizer runs only when a statement is prepared, and sqlite3 reuses a prepared
        statement by its exact SQL text; so a text once classified as writing ``config`` counts
        at every later execution too. Only a flag raised during THIS call classifies ``sql``;
        a flag left by any other path counts once at entry and classifies nothing.
        """
        self._fold_stale_config_flag()
        cached = sql in self._config_statements
        try:
            yield
        finally:
            prepared, self._config_prepared = self._config_prepared, False
            if prepared:
                self._config_statements.add(sql)
            if cached or prepared:
                self._config_epoch += 1

    def configuration_mark(self) -> tuple[int, int, int, int]:
        """(data_version, schema_version, audit_schema_epoch, config_write_epoch) of THIS
        connection, read now on its owning thread. DATA only: no rows, values or approval.

        ``PRAGMA data_version`` changes when another connection commits; this connection's own
        commits leave it unchanged, so its config writes count in ``config_write_epoch``.

        Raises:
            StoreError: a PRAGMA answered no single native int (PRAGMA_MISMATCH).
        """
        conn = self._connection()
        self._fold_stale_config_flag()
        data_version = _scalar(conn, "data_version")
        schema_version = _scalar(conn, "schema_version")
        if type(data_version) is not int or type(schema_version) is not int:
            raise StoreError(
                StoreRefusal.PRAGMA_MISMATCH,
                f"{self._settings.path}: data_version/schema_version is not a native int",
            )
        return (data_version, schema_version, self._schema_epoch, self._config_epoch)

    @classmethod
    def open(
        cls, settings: DatabaseSettings, lock: WriterLock, acquisition: LockAcquisition
    ) -> Self:
        """Open ``settings.path`` read-write with the documented pragmas; the lock is held.

        On any failure the SQLite connection is closed again; the lock stays with the caller.
        """
        try:
            conn = sqlite3.connect(
                _database_uri(settings.path, "rwc"),
                uri=True,
                timeout=settings.busy_timeout_ms / MS_PER_S,
                autocommit=True,
            )
        except sqlite3.Error as exc:
            raise _wrap_open_error(settings.path, exc) from exc
        try:
            authorizer = _configure_writer(conn, settings)
        except sqlite3.Error as exc:
            conn.close()
            raise _wrap_open_error(settings.path, exc) from exc
        except BaseException:
            conn.close()
            raise
        try:
            handle = cls(settings, conn, lock, acquisition, authorizer)
            observer = handle._observe_authorization
            conn.set_authorizer(observer)
            handle._audit_observer = observer
        except BaseException:
            conn.close()
            raise
        else:
            return handle

    @classmethod
    def open_existing_core(
        cls,
        settings: DatabaseSettings,
        lock: WriterLock,
        acquisition: LockAcquisition,
        *,
        operation: _ExistingCoreOpen,
    ) -> Self:
        """One fixed rw Core connection after Store inspection or exclusive creation."""
        if settings.path.name != "core.db" or settings.synchronous is not SynchronousMode.FULL:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "existing FULL Core required")
        operation.check()
        operation.verify_file()
        connection = sqlite3.connect(
            _database_uri(settings.path, "rw"),
            uri=True,
            timeout=settings.busy_timeout_ms / MS_PER_S,
            autocommit=True,
        )
        operation.attach(connection)
        authorizer = _configure_writer(connection, settings)
        operation.check()
        operation.verify_file()
        handle = cls(settings, connection, lock, acquisition, authorizer)
        handle._existing_core_open = operation
        operation.writer = handle
        observer = handle._observe_authorization
        connection.set_authorizer(observer)
        handle._audit_observer = observer
        return handle

    @contextmanager
    def existing_core_startup(
        self, check: Callable[[], None], *, deadline_ns: int
    ) -> Iterator[None]:
        """Bound original migrate/audit transactions by the same startup deadline."""
        operation = self._existing_core_open
        if operation is None:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "existing Core handle required")
        if type(deadline_ns) is not int or deadline_ns != operation.deadline_ns:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "original Core deadline required")
        # The callback is caller-owned lifetime/revocation metadata, not authority DATA.
        operation.current = check
        with operation.startup_scope():
            yield

    def record_existing_core_failure(self, error: BaseException) -> None:
        """Retain an actual original-owner error before dependent cleanup; never grant use."""
        operation = self._existing_core_open
        if operation is None:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "existing Core handle required")
        operation.record(error)

    @property
    def settings(self) -> DatabaseSettings:
        """The settings this handle was opened with."""
        return self._settings

    @property
    def previous_exit_unclean(self) -> bool:
        """True when the previous holder of the writer lock did not release it cleanly.

        Diagnostic only: a blank record does not prove a clean exit (a power loss can lose the
        blanking or the writing of the record), so recovery after the open runs unconditionally.
        """
        return self._acquisition.previous_exit_unclean

    @property
    def lock_acquisition(self) -> LockAcquisition:
        """What the lock found when this handle acquired it (previous holder record)."""
        return self._acquisition

    @property
    def closed(self) -> bool:
        """True after ``close``."""
        return self._conn is None

    def _connection(self) -> sqlite3.Connection:
        operation = self._existing_core_open
        if operation is not None:
            operation.require_usable()
            if operation.active:
                operation.check()
        if self._conn is None:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, f"{self._settings.path} is closed")
        return self._conn

    def pragma_problems(self) -> list[str]:
        """Differences between the wanted writer state and the connection's (empty when sound)."""
        return _writer_problems(self._connection(), self._settings)

    def lock_still_held(self) -> bool:
        """True when the OS-level writer lock is still held by this handle (re-probed)."""
        return self._lock.verify_still_held()

    def file_problems(self) -> list[str]:
        """Problems of the database file itself: a second name (hard link), a replaced file."""
        return self._lock.database_problems()

    def check_read_budget(self) -> None:
        """Check the current physical read/decoder lease, without granting any access."""
        if self._read_budget_error is not None:
            raise self._read_budget_error
        check = self._read_budget_check
        if check is not None:
            try:
                check()
            except BaseException as error:
                self._read_budget_error = error
                raise

    def _active_read_budget(self) -> object | None:
        """The token of a read budget still open on this handle (None when none is)."""
        return self._read_budget_token

    def _restore_read_budget(self, token: object, conn: sqlite3.Connection) -> None:
        if self._read_budget_token is not token:
            return
        # Restore these before an enclosing transaction may roll back. Installing
        # the authorizer also invalidates cached statements from the prior policy.
        try:
            conn.set_progress_handler(None, 0)
            conn.set_authorizer(self._audit_observer)
        finally:
            self._read_budget_token = None
            self._read_budget_check = None
            self._read_budget_error = None

    @contextmanager
    def read_budget(self, check: Callable[[], None]) -> Iterator[None]:
        """Bound complete reads on THIS Writer, optionally within its existing FULL.

        No transaction is opened. Every SQL operation is restricted to reads;
        entering/changing/ending a transaction or savepoint inside is forbidden.
        SQL progress and decoder checkpoints share the caller's real deadline.
        """
        conn = self._connection()
        if self._read_budget_token is not None or not self.audit_observer_owned:
            raise StoreError(
                StoreRefusal.TRANSACTION_STATE, "WRITER_READ_BUDGET_OWNERSHIP_REQUIRED"
            )
        check()
        token = object()
        observer = self._audit_observer
        if observer is None:
            raise StoreError(StoreRefusal.TRANSACTION_STATE, "WRITER_READ_BUDGET_OBSERVER_REQUIRED")

        def authorize(
            action: int,
            arg1: str | None,
            arg2: str | None,
            database: str | None,
            source: str | None,
        ) -> int:
            if action in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT):
                return sqlite3.SQLITE_DENY
            if read_only_authorizer(action, arg1, arg2, database, source) != sqlite3.SQLITE_OK:
                return sqlite3.SQLITE_DENY
            return observer(action, arg1, arg2, database, source)

        def progress() -> int:
            try:
                self.check_read_budget()
            except BaseException:  # noqa: BLE001 -- Original exception retained and re-raised outside SQLite.
                return 1
            return 0

        self._read_budget_token = token
        self._read_budget_check = check
        try:
            conn.set_authorizer(authorize)
            conn.set_progress_handler(progress, 1000)
            yield
            self.check_read_budget()
        except sqlite3.Error:
            if self._read_budget_error is not None:
                raise self._read_budget_error from None
            raise
        finally:
            self._restore_read_budget(token, conn)

    def query(self, sql: str, params: Params = ()) -> list[Row]:
        """Run a read statement on the writer connection and return all rows.

        Raises:
            StatementRefusedError: the statement is on the deny-list of ``WriterAuthorizer``.
        """
        self.check_read_budget()
        try:
            with self._config_execution(sql), _writer_refusals(sql):
                cursor = self._connection().execute(sql, params)
            try:
                rows = [tuple(row) for row in cursor.fetchall()]
                self.check_read_budget()
                return rows
            finally:
                cursor.close()
        except sqlite3.Error as error:
            self._health_error(error)
            if self._read_budget_error is not None:
                raise self._read_budget_error from None
            raise

    def execute(self, sql: str, params: Params = ()) -> WriteResult:
        """Run one write statement (autocommit unless inside ``transaction``).

        Raises:
            StatementRefusedError: the statement is on the deny-list of ``WriterAuthorizer``.
        """
        try:
            with self._config_execution(sql), _writer_refusals(sql):
                cursor = self._connection().execute(sql, params)
            try:
                return WriteResult(rowcount=cursor.rowcount, lastrowid=cursor.lastrowid)
            finally:
                cursor.close()
        except sqlite3.Error as error:
            self._health_error(error)
            raise

    def executemany(self, sql: str, seq_of_params: Sequence[Params]) -> int:
        """Run one write statement for every parameter set; returns the total rowcount."""
        try:
            with self._config_execution(sql), _writer_refusals(sql):
                cursor = self._connection().executemany(sql, seq_of_params)
            try:
                return cursor.rowcount
            finally:
                cursor.close()
        except sqlite3.Error as error:
            self._health_error(error)
            raise

    def _existing_core_transaction_error(
        self, conn: sqlite3.Connection, error: BaseException
    ) -> None:
        operation = self._existing_core_open
        if operation is None:
            return
        # COMMIT can fail after startup scopes have ended. Poison BEFORE any
        # native transaction-state read, rollback, checkpoint or mutable close.
        primary = operation.operation_error(error)
        operation.record(primary)
        failures = [primary]
        if operation.active:
            try:
                operation.retire_progress()
            except BaseException as cleanup:  # noqa: BLE001 -- Retain the primary and progress retirement failure.
                operation.record(cleanup)
                failures.append(cleanup)
        if not operation.failed and not operation.progress_failed and not operation.rollback_failed:
            try:
                if _in_transaction(conn):
                    conn.execute("ROLLBACK").close()
            except BaseException as cleanup:  # noqa: BLE001 -- Failed rollback retains actual transaction debt.
                operation.rollback_failed = True
                operation.record(cleanup)
                failures.append(cleanup)
        if len(failures) == 1:
            raise primary
        raise BaseExceptionGroup("existing Core transaction and cleanup failed", failures)

    def _check_existing_core_commit(self) -> None:
        operation = self._existing_core_open
        if operation is not None:
            operation.require_usable()
            if operation.active:
                operation.check()
                operation.verify_file()

    @contextmanager
    def transaction(self) -> Iterator[None]:  # noqa: C901, PLR0912 -- Preserve original health/rollback structure with an explicit leaked read-lease refusal.
        """``BEGIN IMMEDIATE`` ... ``COMMIT``; any exception rolls back and propagates.

        Nesting is refused: one atomic unit per call (AR-DB-01 "one transaction").
        """
        conn = self._connection()
        if self._read_budget_token is not None:
            raise StoreError(
                StoreRefusal.TRANSACTION_STATE, "WRITER_READ_BUDGET_TRANSACTION_REFUSED"
            )
        if self._in_transaction or _in_transaction(conn):
            raise StoreError(StoreRefusal.TRANSACTION_STATE, "a transaction is already open")
        try:
            operation = self._existing_core_open
            if operation is not None:
                operation.require_usable()
            conn.execute("BEGIN IMMEDIATE").close()
        except sqlite3.Error as error:
            self._health_error(error)
            raise
        self._in_transaction = True
        self._health_audit_pending = False
        try:
            yield
            current_budget = self._active_read_budget()
            if current_budget is not None:
                self._restore_read_budget(current_budget, conn)
                raise StoreError(StoreRefusal.TRANSACTION_STATE, "WRITER_READ_BUDGET_NOT_RETIRED")  # noqa: TRY301 -- Original transaction catches and rolls back this leaked-scope refusal.
            self._check_existing_core_commit()
            conn.execute("COMMIT").close()
            if self._health_audit_pending:
                with self._health_lock:
                    if self._health_integrity is not False and not self._health_chain_failed:
                        self._health_audit = True
        except BaseException as error:
            self._existing_core_transaction_error(conn, error)
            retained_budget = self._active_read_budget()
            if retained_budget is not None:
                self._restore_read_budget(retained_budget, conn)
            if isinstance(error, sqlite3.Error):
                self._health_error(error)
            if self._health_audit_pending and isinstance(error, (sqlite3.Error, StoreError)):
                with self._health_lock:
                    self._health_audit = False
            try:
                if _in_transaction(conn):
                    conn.execute("ROLLBACK").close()
            except sqlite3.Error as rollback_error:
                self._health_error(rollback_error)
                raise
            raise
        finally:
            self._in_transaction = False
            self._health_audit_pending = False

    def checkpoint(self, mode: CheckpointMode = CheckpointMode.PASSIVE) -> CheckpointResult:
        """``PRAGMA wal_checkpoint(mode)``. The writer is the only handle that may do this."""
        conn = self._connection()
        with self._authorizer.store_statement():
            row = conn.execute(f"PRAGMA wal_checkpoint({mode.value})").fetchone()
        if row is None or len(row) != _CHECKPOINT_RESULT_COLUMNS:
            raise StoreError(StoreRefusal.OPEN_FAILED, "wal_checkpoint returned no result row")
        return CheckpointResult(
            busy=int(row[0]), wal_frames=int(row[1]), checkpointed_frames=int(row[2])
        )

    def close(self) -> None:
        """Close the connection (the last one checkpoints and removes the WAL), then unlock."""
        if self._existing_core_open is not None:
            self._existing_core_open.close()
            return
        conn, self._conn = self._conn, None
        try:
            if conn is not None:
                conn.close()
        finally:
            self._lock.release()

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


class ReaderConnection:
    """A ``mode=ro`` connection with ``query_only`` and the read-only authorizer (SW-2)."""

    def __init__(self, settings: DatabaseSettings, conn: sqlite3.Connection) -> None:
        """Wrap an already configured connection. Use ``open`` instead of calling this."""
        self._settings = settings
        self._conn: sqlite3.Connection | None = conn
        self._abort: Callable[[], None] | None = None
        self._progress_error: Exception | None = None
        self.audit_prefix_owner: object | None = None
        self._existing_core_open: _ExistingCoreOpen | None = None
        self._existing_core_check: Callable[[], None] | None = None
        self._existing_core_progress_error: BaseException | None = None
        self._existing_core_cleanup_failed = False
        self._existing_core_close_attempted = False
        self._existing_core_errors: list[BaseException] = []
        self._existing_core_cursors: list[sqlite3.Cursor] = []
        self._expected_journal_mode = JOURNAL_MODE_WAL
        self._snapshot_failure_owner: OriginalSnapshotFailureOwner | None = None

    @classmethod
    def _open_existing_core(
        cls,
        settings: DatabaseSettings,
        operation: _ExistingCoreOpen,
        check: Callable[[], None],
        retain: Callable[[Self], None],
    ) -> Self:
        """Fixed original-owner reader; retain the raw handle before configuration."""
        check()
        conn = sqlite3.connect(
            _database_uri(settings.path, "ro"),
            uri=True,
            timeout=settings.busy_timeout_ms / MS_PER_S,
            autocommit=True,
        )
        handle = cls(settings, conn)
        handle._existing_core_open = operation
        handle._existing_core_check = check
        operation.readers.append(handle)
        retain(handle)
        try:
            _configure_reader(conn, settings)
            check()
            operation.verify_file()
        except BaseException as error:
            handle._record_existing_core_error(error)
            raise
        return handle

    @property
    def existing_core_debt(self) -> bool:
        """Only this bound reader's actual raw/cursor custody, never the writer's."""
        return self._existing_core_open is not None and (
            self._conn is not None or bool(self._existing_core_cursors)
        )

    @property
    def existing_core_retirement_failed(self) -> bool:
        """An actual failed cleanup or unconfirmed raw close, not ordinary history."""
        return self._conn is not None and (
            self._existing_core_cleanup_failed or self._existing_core_close_attempted
        )

    def _record_existing_core_error(self, error: BaseException) -> BaseException:
        operation = self._existing_core_open
        if operation is None:
            return error
        operation.record(error)  # Irreversible storage latch BEFORE any native cleanup.
        callback = self._existing_core_progress_error
        if callback is not None and callback is not error and isinstance(error, sqlite3.Error):
            code = _sqlite_error_code(error)
            if type(code) is int and code & 0xFF == sqlite3.SQLITE_INTERRUPT:
                error = callback
            else:
                error = BaseExceptionGroup("reader callback and SQLite failed", [callback, error])
            operation.record(error)
        if all(previous is not error for previous in self._existing_core_errors):
            self._existing_core_errors.append(error)
        return error

    def _existing_core_blocked(self) -> bool:
        operation = self._existing_core_open
        return operation is not None and (
            operation.failed
            or self._existing_core_cleanup_failed
            or self._existing_core_close_attempted
        )

    def _check_existing_core(self) -> None:
        if self._existing_core_blocked():
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core reader retains debt")
        if self._existing_core_check is not None:
            self._existing_core_check()

    def _raise_existing_core_errors(self) -> None:
        if len(self._existing_core_errors) == 1:
            raise self._existing_core_errors[0]
        if self._existing_core_errors:
            raise BaseExceptionGroup("existing Core reader failed", self._existing_core_errors)
        raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core reader retains raw custody")

    @classmethod
    def open(cls, settings: DatabaseSettings) -> Self:
        """Open an existing WAL database read-only. A missing file is refused, never created."""
        if not settings.path.is_file():
            raise StoreError(
                StoreRefusal.DATABASE_MISSING,
                f"{settings.path} does not exist; only the writer creates a database",
            )
        try:
            conn = sqlite3.connect(
                _database_uri(settings.path, "ro"),
                uri=True,
                timeout=settings.busy_timeout_ms / MS_PER_S,
                autocommit=True,
            )
        except sqlite3.Error as exc:
            raise _wrap_open_error(settings.path, exc) from exc
        try:
            _configure_reader(conn, settings)
        except sqlite3.Error as exc:
            conn.close()
            raise _wrap_open_error(settings.path, exc) from exc
        except BaseException:
            conn.close()
            raise
        return cls(settings, conn)

    @classmethod
    def open_snapshot_copy(
        cls,
        database: DatabaseFile,
        settings: DatabaseSettings,
        *,
        failure_owner: "OriginalSnapshotFailureOwner | None" = None,
    ) -> Self:
        """Inspect an immutable detached copy with the original read-only machinery.

        This explicitly named operation is separate from open(), which still requires
        WAL. A live database name or any unretired SQLite sidecar is refused here.
        """
        conn = _connect_read_only(settings, detached_copy=database)
        try:
            mode = _configure_snapshot_copy(conn, database, settings)
            reader = cls(settings, conn)
            reader._expected_journal_mode = mode
            reader._snapshot_failure_owner = failure_owner
        except BaseException as error:
            _retire_snapshot_connection(conn, error, failure_owner=failure_owner)
            raise
        return reader

    @staticmethod
    def vacuum_snapshot(
        database: DatabaseFile,
        settings: DatabaseSettings,
        target: "SnapshotTarget",
        check: Callable[[], None],
        *,
        durability: "DurabilityFailure",
        failure_owner: "OriginalSnapshotFailureOwner | None" = None,
    ) -> None:
        """Run only VACUUM main INTO on a fresh, private mode=ro source connection.

        query_only remains enabled on every ordinary reader. This private operation
        needs SQLite's internal target writes, so its separate source connection
        instead has one exact-target authorizer and never escapes to a caller.
        """
        _snapshot_target_check(target, check, durability)
        _snapshot_source_identity(database, settings)
        if target.check().st_size != 0 or target.key == database.key:
            raise StoreError(
                StoreRefusal.INVALID_ARGUMENT, "snapshot target must be a distinct empty file"
            )
        try:
            conn = _connect_read_only(settings)
        except StoreError as error:
            _poison_snapshot_io(error, durability, failure_owner=failure_owner)
            if isinstance(error.__cause__, sqlite3.Error):
                raise error.__cause__ from error
            raise
        original: BaseException | None = None
        callback_error: BaseException | None = None

        def progress() -> int:
            nonlocal callback_error
            try:
                _snapshot_target_check(target, check, durability)
            except BaseException as error:  # noqa: BLE001 - SQLite interrupts; the exact original is re-raised below.
                callback_error = error
                return 1
            return 0

        try:
            _configure_snapshot_source(conn, settings)
            _snapshot_target_check(target, check, durability)
            conn.set_authorizer(SnapshotVacuumAuthorizer(str(target.path)))
            # Reuse the original reader's progress granularity, not a new time budget.
            conn.set_progress_handler(progress, 1000)
            try:
                conn.execute("VACUUM main INTO ?", (str(target.path),)).close()
            except sqlite3.Error as error:
                _poison_snapshot_io(error, durability, failure_owner=failure_owner)
                if callback_error is not None:
                    if _sqlite_error_code(error) == sqlite3.SQLITE_INTERRUPT:
                        raise callback_error from None
                    raise BaseExceptionGroup(
                        "snapshot callback and SQLite operation failed", [callback_error, error]
                    ) from None
                raise
            _snapshot_target_check(target, check, durability)
            _snapshot_source_identity(database, settings)
        except BaseException as error:
            _poison_snapshot_io(error, durability, failure_owner=failure_owner)
            original = error
            raise
        finally:
            _retire_snapshot_connection(
                conn, original, durability=durability, failure_owner=failure_owner
            )

    @property
    def snapshot_active(self) -> bool:
        return self._abort is not None and self._connection().in_transaction

    @property
    def settings(self) -> DatabaseSettings:
        """The settings this handle was opened with."""
        return self._settings

    @property
    def closed(self) -> bool:
        """True after ``close``."""
        return self._conn is None

    def _connection(self) -> sqlite3.Connection:
        if self._existing_core_blocked():
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "existing Core reader retains debt")
        if self._conn is None:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, f"{self._settings.path} is closed")
        return self._conn

    def pragma_problems(self) -> list[str]:
        """Differences between the wanted reader state and the connection's (empty when sound)."""
        return _reader_problems(
            self._connection(), self._settings, expected_journal_mode=self._expected_journal_mode
        )

    def checkpoint_is_refused(self) -> bool:
        """Probe: ``wal_checkpoint`` must be rejected by the authorizer before the engine acts."""
        conn = self._connection()
        try:
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchall()
        except sqlite3.DatabaseError as exc:
            return _sqlite_error_code(exc) == sqlite3.SQLITE_AUTH
        return False

    @contextmanager
    def snapshot(self, check: Callable[[], None]) -> Iterator[None]:
        """One cancellable read transaction; rollback bypasses the expired read check."""
        if self._existing_core_open is not None:
            with self._existing_core_snapshot(check):
                yield
            return
        conn = self._connection()
        if self._abort is not None or _in_transaction(conn):
            raise ValueError("READER_SNAPSHOT_NESTED")

        def progress() -> int:
            try:
                check()
            except Exception as error:  # noqa: BLE001 - re-raised unchanged by query
                self._progress_error = error
                return 1
            return 0

        check()
        try:
            conn.execute("BEGIN")
        except BaseException as error:
            self._record_snapshot_failure(error)
            raise
        self._abort = check
        try:
            conn.set_progress_handler(progress, 1000)
            yield
        except BaseException as error:
            self._record_snapshot_failure(error)
            raise
        finally:
            try:
                conn.set_progress_handler(None, 0)
            except Exception as error:
                self._record_snapshot_failure(error)
                self.close()
                raise
            finally:
                self._abort = None
                self._progress_error = None
                if not self.closed and _in_transaction(conn):
                    try:
                        conn.execute("ROLLBACK")
                    except Exception as rollback_error:
                        self._record_snapshot_failure(rollback_error)
                        try:
                            self.close()
                        except Exception as close_error:
                            raise rollback_error from close_error
                        raise

    @contextmanager
    def _existing_core_snapshot(self, check: Callable[[], None]) -> Iterator[None]:
        conn = self._connection()
        if self._abort is not None or _in_transaction(conn):
            raise ValueError("READER_SNAPSHOT_NESTED")
        failures: list[BaseException] = []
        progress_installed = False

        def progress() -> int:
            try:
                self._check_existing_core()
                check()
            except BaseException as error:  # noqa: BLE001 -- Preserve the original callback, including cancellation.
                self._existing_core_progress_error = error
                return 1
            return 0

        try:
            self._check_existing_core()
            check()
            conn.execute("BEGIN").close()
            self._abort = check
            progress_installed = True
            conn.set_progress_handler(progress, 1000)
            yield
        except BaseException as error:  # noqa: BLE001 -- Poison actual native failure before any cleanup.
            failures.append(self._record_existing_core_error(error))
        finally:
            self._cleanup_existing_core_snapshot(
                conn, failures, progress_installed=progress_installed
            )
            self._abort = None
            self._existing_core_progress_error = None
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("existing Core reader snapshot failed", failures)

    def _cleanup_existing_core_snapshot(
        self, conn: sqlite3.Connection, failures: list[BaseException], *, progress_installed: bool
    ) -> None:
        if self._existing_core_blocked():
            return
        try:
            if progress_installed:
                conn.set_progress_handler(None, 0)
            if _in_transaction(conn):
                conn.execute("ROLLBACK").close()
        except BaseException as error:  # noqa: BLE001 -- An uncertain progress/rollback cleanup retains the raw handle.
            self._existing_core_cleanup_failed = True
            failures.append(self._record_existing_core_error(error))

    def _record_snapshot_failure(self, error: BaseException) -> None:
        if self._snapshot_failure_owner is not None:
            self._snapshot_failure_owner.record_existing_core_failure(error)

    def query(self, sql: str, params: Params = ()) -> list[Row]:
        """Run a read statement and return all rows.

        Raises:
            ReadOnlyViolationError: the statement is denied by the read-only authorizer.
        """
        if self._existing_core_open is not None:
            return self._query_existing_core(sql, params)
        if self._abort is not None:
            self._abort()
        self._progress_error = None
        conn = self._connection()
        try:
            cursor = conn.execute(sql, params)
        except sqlite3.DatabaseError as exc:
            self._record_snapshot_failure(exc)
            if self._progress_error is not None:
                raise self._progress_error from None
            if _is_authorization_error(exc):
                raise ReadOnlyViolationError(f"read-only connection refused: {sql!r}") from exc
            raise
        try:
            try:
                rows = [tuple(row) for row in cursor.fetchall()]
            except sqlite3.DatabaseError as error:
                self._record_snapshot_failure(error)
                if self._progress_error is not None:
                    raise self._progress_error from None
                raise
            if self._abort is not None:
                self._abort()
            return rows
        finally:
            try:
                cursor.close()
            except BaseException as error:
                self._record_snapshot_failure(error)
                raise

    def _query_existing_core(self, sql: str, params: Params) -> list[Row]:
        conn = self._connection()
        self._check_existing_core()
        if self._abort is not None:
            self._abort()
        self._existing_core_progress_error = None
        cursor: sqlite3.Cursor | None = None
        failures: list[BaseException] = []
        rows: list[Row] = []
        try:
            cursor = conn.execute(sql, params)
            self._existing_core_cursors.append(cursor)
            rows = [tuple(row) for row in cursor.fetchall()]
            self._check_existing_core()
            if self._abort is not None:
                self._abort()
        except BaseException as error:  # noqa: BLE001 -- Record native failure before cursor/progress/transaction cleanup.
            primary = self._record_existing_core_error(error)
            if isinstance(primary, sqlite3.DatabaseError) and _is_authorization_error(primary):
                primary = ReadOnlyViolationError(f"read-only connection refused: {sql!r}")
                primary.__cause__ = error
            failures.append(primary)
        finally:
            if cursor is not None and not self._existing_core_blocked():
                try:
                    cursor.close()
                except BaseException as error:  # noqa: BLE001 -- Keep uncertain cursor and raw ownership; no retry.
                    self._existing_core_cleanup_failed = True
                    failures.append(self._record_existing_core_error(error))
                else:
                    self._existing_core_cursors.remove(cursor)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("existing Core reader query and cleanup failed", failures)
        return rows

    def close(self) -> None:
        """Close the connection. A read-only connection never checkpoints."""
        if self._existing_core_open is not None:
            self._close_existing_core()
            return
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except BaseException as error:
                self._record_snapshot_failure(error)
                raise

    def _close_existing_core(self) -> None:
        conn = self._conn
        if conn is None:
            return
        if self._existing_core_blocked():
            self._raise_existing_core_errors()
        self._existing_core_close_attempted = True
        try:
            conn.close()
        except BaseException as error:
            self._record_existing_core_error(error)
            raise
        else:
            self._conn = None
            self._existing_core_cursors.clear()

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


# SHIM-UNTIL-S17: store/repos/paper_protection.py imports this name and store/repos/paper.py
# names it in its protection census; S11 and S17 must both drop it before it is deleted.
_NATIVE_STORE_HEALTH_CONNECTION = WriterConnection._health_connection  # noqa: SLF001 -- Shim export.
