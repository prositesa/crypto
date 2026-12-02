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
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from threading import Lock, get_ident
from types import TracebackType
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict

from trader.store.authorizer import (
    SnapshotVacuumAuthorizer,
    WriterAuthorizer,
    read_only_authorizer,
)
from trader.store.constants import (
    CORE_DB_FILENAME,
    FOREIGN_KEYS_ON,
    JOURNAL_MODE_WAL,
    MARKET_DB_FILENAME,
    MS_PER_S,
    QUERY_ONLY_OFF,
    QUERY_ONLY_ON,
    SYNCHRONOUS_FULL_CODE,
    SYNCHRONOUS_NORMAL_CODE,
)
from trader.store.database_file import DatabaseFile, sqlite_sidecar_paths
from trader.store.errors import (
    ReadOnlyViolationError,
    StatementRefusedError,
    StoreError,
    StoreRefusal,
)
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_lock import LockAcquisition, WriterLock

if TYPE_CHECKING:
    from trader.store.reader_thread import DurabilitySignal
    from trader.store.snapshots import DurabilityFailure, SnapshotTarget

SqlValue = int | float | str | bytes | None
Row = tuple[SqlValue, ...]
Params = Sequence[SqlValue] | Mapping[str, SqlValue]

_SYNCHRONOUS_CODES = {
    SynchronousMode.NORMAL: SYNCHRONOUS_NORMAL_CODE,
    SynchronousMode.FULL: SYNCHRONOUS_FULL_CODE,
}
_LOCKING_MODE_NORMAL = "normal"
_CHECKPOINT_RESULT_COLUMNS = 3


class _OwnedDurability:
    """The original handle's irreversible observed storage-failure fact."""

    def __init__(self) -> None:
        self._failed = False

    @property
    def failed(self) -> bool:
        return self._failed

    def poison(self) -> None:
        self._failed = True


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


def _configuration_check(check: Callable[[], None] | None) -> None:
    if check is not None:
        check()


def _configure_writer(
    conn: sqlite3.Connection,
    settings: DatabaseSettings,
    *,
    check: Callable[[], None] | None = None,
) -> WriterAuthorizer:
    """Apply and verify the documented pragmas on a fresh read-write connection.

    Returns the authorizer that now fences the connection (installed last: the Store's own
    pragmas above are the only ones that may change the state SW-1 depends on).
    """
    _configuration_check(check)
    _require_config_api(conn)
    _apply_hardening(conn)
    _configuration_check(check)
    wal = _scalar(conn, f"journal_mode={JOURNAL_MODE_WAL}")
    if wal != JOURNAL_MODE_WAL:
        raise StoreError(
            StoreRefusal.NOT_WAL,
            f"{settings.path} refused WAL (journal_mode={wal!r}); a local disk is required",
        )
    for setting in (
        f"synchronous={settings.synchronous.value}",
        f"foreign_keys={FOREIGN_KEYS_ON}",
        f"busy_timeout={settings.busy_timeout_ms}",
        f"wal_autocheckpoint={settings.wal_autocheckpoint_pages}",
    ):
        _configuration_check(check)
        conn.execute(f"PRAGMA {setting}").close()
    authorizer = WriterAuthorizer()
    conn.set_authorizer(authorizer)
    problems = _writer_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))
    _configuration_check(check)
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


def _wrap_open_error(path: Path, exc: sqlite3.Error) -> StoreError:
    """Translate a SQLite error during open into a refusal."""
    return StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}")


def _connect_writer(settings: DatabaseSettings) -> sqlite3.Connection:
    """The original writer opener and its unchanged defaults/error translation."""
    try:
        return sqlite3.connect(
            _database_uri(settings.path, "rwc"),
            uri=True,
            timeout=settings.busy_timeout_ms / MS_PER_S,
            autocommit=True,
        )
    except sqlite3.Error as exc:
        raise _wrap_open_error(settings.path, exc) from exc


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
) -> None:
    """Close the private one-operation connection, preserving body and cleanup errors."""
    failures: list[BaseException] = []
    try:
        conn.set_progress_handler(None, 0)
    except BaseException as error:  # noqa: BLE001 - Both cleanup steps run before any error is raised.
        if durability is not None:
            _poison_snapshot_io(error, durability)
        failures.append(error)
    try:
        conn.close()
    except BaseException as error:  # noqa: BLE001 - Preserve the original operation error too.
        if durability is not None:
            _poison_snapshot_io(error, durability)
        failures.append(error)
    if failures:
        errors = failures if original is None else [original, *failures]
        raise BaseExceptionGroup("snapshot SQLite operation cleanup failed", errors) from None


def _poison_snapshot_io(error: BaseException, durability: "DurabilitySignal") -> None:
    """Publish a real I/O failure before any private connection cleanup begins."""
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            _poison_snapshot_io(child, durability)
    elif isinstance(error, OSError):
        if error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT}:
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


_NOT_AUTHORIZED = "not authorized"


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


class _MarketMigration:
    """Deadline/health observation for named original FULL recovery operations."""

    def __init__(
        self, conn: sqlite3.Connection, check: Callable[[], None], durability: "DurabilitySignal"
    ) -> None:
        self.conn, self._check, self.durability = conn, check, durability
        self._progress_error: BaseException | None = None
        self._install_attempted = self._retired = False

    def check(self) -> None:
        if self.durability.failed:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "market migration storage failure")
        self._check()

    def _progress(self) -> int:
        try:
            self.check()
        except BaseException as error:  # noqa: BLE001 -- SQLite interrupts; preserve the actual caller error.
            _poison_snapshot_io(error, self.durability)
            if self._progress_error is None:
                self._progress_error = error
            return 1
        return 0

    def install(self) -> None:
        self.check()
        self._install_attempted = True
        # The same original Store progress granularity; no authorizer/SQL permission change.
        self.conn.set_progress_handler(self._progress, 1000)

    def retire(self) -> None:
        if self._install_attempted and not self._retired:
            self._retired = True
            self.conn.set_progress_handler(None, 0)

    def failure(self, error: BaseException) -> BaseException:
        _poison_snapshot_io(error, self.durability)
        callback = self._progress_error
        if callback is None or callback is error:
            return error
        if (
            isinstance(error, sqlite3.Error)
            and _sqlite_error_code(error) == sqlite3.SQLITE_INTERRUPT
        ):
            return callback
        return BaseExceptionGroup(
            "market migration callback and operation failed", [callback, error]
        )


class _MarketStagingOpen:
    """Actual pre-wrapper SQLite/kernel custody of one original staging open."""

    def __init__(self, check: Callable[[], None], durability: "DurabilitySignal") -> None:
        self._check, self.durability = check, durability
        self.native_owner = get_ident()
        self.connection: sqlite3.Connection | None = None
        self.lock: WriterLock | None = None
        self.writer: WriterConnection | None = None
        self.scope: _MarketMigration | None = None
        self.errors: list[BaseException] = []
        self._cleanup_attempted = False

    def check(self) -> None:
        if self.durability.failed:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "market staging open storage failure")
        self._check()

    def record(self, error: BaseException) -> None:
        _poison_snapshot_io(error, self.durability)
        observed = error if self.scope is None else self.scope.failure(error)
        if observed not in self.errors:
            self.errors.append(observed)

    def finish_progress(self) -> None:
        if self.scope is not None:
            self.scope.retire()

    def transfer(self) -> None:
        self.connection = self.lock = self.writer = None

    def cleanup(self) -> None:
        if self._cleanup_attempted:
            return
        self._cleanup_attempted = True
        try:
            self.finish_progress()
        except BaseException as error:  # noqa: BLE001 -- Poison before physical-close decisions.
            self.record(error)
        writer = self.writer
        if writer is not None:
            try:
                writer.close_for_retirement(durability=self.durability)
            except BaseException as error:  # noqa: BLE001 -- Keep open and independent close failures.
                self.record(error)
            if writer.closed and not writer._lock.held:  # noqa: SLF001 -- Original open custody, same handle.
                self.connection = self.lock = None
            return
        self._close_raw_connection()
        self._release_kernel()

    def _close_raw_connection(self) -> None:
        conn = self.connection
        if conn is None or self.durability.failed:
            return
        try:
            conn.close()
        except BaseException as error:  # noqa: BLE001 -- Retain unknown physical SQLite retirement.
            self.record(error)
            try:
                _transaction = conn.in_transaction
            except sqlite3.ProgrammingError:
                self.connection = None
        else:
            self.connection = None

    def _release_kernel(self) -> None:
        lock = self.lock
        if self.connection is not None or lock is None:
            return
        try:
            if self.durability.failed:
                lock.release_after_durability_failure()
            else:
                lock.release()
        except BaseException as error:  # noqa: BLE001 -- Actual kernel-close errors remain visible.
            self.record(error)
        if not lock.held:
            self.lock = None

    @property
    def has_custody(self) -> bool:
        return self.connection is not None or (self.lock is not None and self.lock.held)

    def raise_errors(self) -> None:
        if len(self.errors) == 1:
            raise self.errors[0]
        if self.errors:
            raise BaseExceptionGroup("original market staging open/retirement failed", self.errors)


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
        self._durability_error: sqlite3.Error | None = None
        self._owned_durability = _OwnedDurability()
        self._retirement_signal: DurabilitySignal | None = None
        self._retirement_close_attempted = False
        self._retirement_lock_attempted = False
        self._retirement_errors: list[BaseException] = []
        self._native_owner = get_ident()
        self._market_migration: _MarketMigration | None = None

    def _health_snapshot(self) -> tuple[bool | None, bool | None]:
        """Only this opened connection's observed outcomes; no future-write guarantee.

        A closed handle reports (None, None): unknown, never healthy.
        """
        with self._health_lock:
            if self._conn is None:
                return None, None
            return self._health_integrity, self._health_audit

    def _health_error(self, error: sqlite3.Error) -> None:
        code = getattr(error, "sqlite_errorcode", None)
        if type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}:
            self._durability_error = error
            self._owned_durability.poison()
            if self._market_migration is not None:
                self._market_migration.durability.poison()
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
        conn = _connect_writer(settings)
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
    def _open_market_staging(
        cls,
        settings: DatabaseSettings,
        lock: WriterLock,
        acquisition: LockAcquisition,
        context: _MarketStagingOpen,
    ) -> Self:
        """Same original opener/configuration with custody before the first pragma."""
        context.check()
        conn = context.connection = _connect_writer(settings)
        scope = context.scope = _MarketMigration(conn, context.check, context.durability)
        scope.install()
        authorizer = _configure_writer(conn, settings, check=context.check)
        handle = cls(settings, conn, lock, acquisition, authorizer)
        context.writer = handle
        observer = handle._observe_authorization
        conn.set_authorizer(observer)
        handle._audit_observer = observer
        context.check()
        return handle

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
        if self._retirement_signal is not None:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "original writer is retiring")
        if self._durability_error is not None:
            raise StoreError(
                StoreRefusal.HANDLE_CLOSED, "original writer stopped after a storage failure"
            ) from self._durability_error
        if self._conn is None:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, f"{self._settings.path} is closed")
        if self._market_migration is not None:
            self._market_migration.check()
        return self._conn

    @contextmanager
    def market_migration(
        self, check: Callable[[], None], *, durability: "DurabilitySignal"
    ) -> Iterator[None]:
        """Bound the original FULL market migration without changing its authorizer."""
        conn = self._checked_recovery_connection(MARKET_DB_FILENAME)
        with self._checked_recovery_scope(conn, check, durability) as scope:
            yield
            scope.check()

    @contextmanager
    def core_recovery_metadata(
        self, check: Callable[[], None], *, durability: "DurabilitySignal"
    ) -> Iterator[None]:
        """Bound recovery metadata on the original Core writer, with its SQL permissions.

        The caller uses the existing transaction. It checks before BEGIN/COMMIT;
        a COMMIT that physically completes is retained even if its caller's time
        expires during the commit. Scope retirement never starts another write.
        """
        conn = self._checked_recovery_connection(CORE_DB_FILENAME)
        with self._checked_recovery_scope(conn, check, durability):
            yield

    def _checked_recovery_connection(self, database_name: str) -> sqlite3.Connection:
        conn = self._connection()
        if (
            get_ident() != self._native_owner
            or self.settings.path.name != database_name
            or self.settings.synchronous is not SynchronousMode.FULL
            or self._market_migration is not None
            or self._read_budget_token is not None
            or _in_transaction(conn)
        ):
            raise StoreError(
                StoreRefusal.TRANSACTION_STATE, "original FULL recovery owner required"
            )
        return conn

    def _retain_recovery_failure(
        self, error: BaseException, durability: "DurabilitySignal"
    ) -> None:
        _poison_snapshot_io(error, durability)
        if durability.failed:
            # Preserve the actual one-way failure beyond progress-scope retirement.
            # Ordinary close must not checkpoint this connection afterwards.
            self._owned_durability.poison()
            self._retirement_signal = durability
            if not any(item is error for item in self._retirement_errors):
                self._retirement_errors.append(error)

    @contextmanager
    def _checked_recovery_scope(
        self, conn: sqlite3.Connection, check: Callable[[], None], durability: "DurabilitySignal"
    ) -> Iterator[_MarketMigration]:
        scope = self._market_migration = _MarketMigration(conn, check, durability)
        errors: list[BaseException] = []
        try:
            scope.install()
            yield scope
        except BaseException as error:  # noqa: BLE001 -- Preserve interrupts and physical storage failures.
            failure = scope.failure(error)
            self._retain_recovery_failure(failure, durability)
            errors.append(failure)
        finally:
            try:
                scope.retire()
            except BaseException as error:  # noqa: BLE001 -- Preserve independent progress cleanup failure.
                self._retain_recovery_failure(error, durability)
                errors.append(error)
            finally:
                self._market_migration = None
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("recovery operation and progress retirement failed", errors)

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
            if self._market_migration is not None:
                self._market_migration.check()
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
            if self._market_migration is not None:
                self._market_migration.check()
            conn.execute("COMMIT").close()
            if self._health_audit_pending:
                with self._health_lock:
                    if self._health_integrity is not False and not self._health_chain_failed:
                        self._health_audit = True
        except BaseException as error:
            retained_budget = self._active_read_budget()
            if retained_budget is not None:
                self._restore_read_budget(retained_budget, conn)
            if isinstance(error, sqlite3.Error):
                self._health_error(error)
            if self._health_audit_pending and isinstance(error, (sqlite3.Error, StoreError)):
                with self._health_lock:
                    self._health_audit = False
            self._rollback_transaction(conn, error)
            raise
        finally:
            self._in_transaction = False
            self._health_audit_pending = False

    def _rollback_transaction(self, conn: sqlite3.Connection, original: BaseException) -> None:
        scope = self._market_migration
        if scope is not None:
            _poison_snapshot_io(original, scope.durability)
            if scope.durability.failed:
                # No next application mutation, including ROLLBACK, after real storage failure.
                return
            try:
                # Ordinary cancellation still rolls back through the original transaction,
                # without an expired progress callback interrupting that cleanup.
                scope.retire()
            except BaseException as error:  # noqa: BLE001 -- Latch before any application rollback.
                _poison_snapshot_io(error, scope.durability)
                raise BaseExceptionGroup(
                    "market transaction and progress retirement failed", [original, error]
                ) from None
        try:
            if _in_transaction(conn):
                conn.execute("ROLLBACK").close()
        except sqlite3.Error as rollback_error:
            self._health_error(rollback_error)
            if scope is not None:
                raise BaseExceptionGroup(
                    "market transaction and rollback failed", [original, rollback_error]
                ) from None
            raise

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
        signal = self._retirement_signal
        self.close_for_retirement(durability=self._owned_durability if signal is None else signal)

    def close_for_retirement(self, *, durability: "DurabilitySignal") -> None:
        """Retire this stopped writer once, retaining real failed-close custody.

        SQLite close may checkpoint. A known storage failure therefore retains
        an open connection and its original kernel exclusion without another
        close/checkpoint attempt. If close physically finished before reporting
        failure, only the existing nonmutating kernel release is allowed.
        """
        if get_ident() != self._native_owner:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "writer retirement needs its actual owner")
        previous = self._retirement_signal
        if previous is not None and previous.failed:
            durability.poison()
        self._retirement_signal = durability
        if self._durability_error is not None:
            durability.poison()
            if self._durability_error not in self._retirement_errors:
                self._retirement_errors.append(self._durability_error)
        self._retire_connection_once(durability)
        self._retire_lock_once(durability)
        errors = list(self._retirement_errors)
        if self._conn is not None:
            errors.append(
                StoreError(
                    StoreRefusal.HANDLE_CLOSED, "failed writer retains SQLite and kernel debt"
                )
            )
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("original writer retirement failures", errors)

    def _retire_connection_once(self, durability: "DurabilitySignal") -> None:
        conn = self._conn
        if conn is not None and not self._retirement_close_attempted and not durability.failed:
            self._retirement_close_attempted = True
            try:
                conn.close()
            except BaseException as error:  # noqa: BLE001 -- Latch before any kernel release.
                _poison_snapshot_io(error, durability)
                self._retirement_errors.append(error)
                # This is SQLite metadata, not a query or another close attempt.
                # Retain the actual object if its physical retirement is unknown.
                try:
                    _transaction = conn.in_transaction
                except sqlite3.ProgrammingError:
                    self._conn = None
            else:
                self._conn = None

    def _retire_lock_once(self, durability: "DurabilitySignal") -> None:
        if self._conn is None and not self._retirement_lock_attempted:
            self._retirement_lock_attempted = True
            try:
                if durability.failed:
                    self._lock.release_after_durability_failure()
                else:
                    self._lock.release()
            except BaseException as error:  # noqa: BLE001 -- Keep close and release failures together.
                _poison_snapshot_io(error, durability)
                self._retirement_errors.append(error)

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
        self._expected_journal_mode = JOURNAL_MODE_WAL
        self.audit_prefix_owner: object | None = None

    @classmethod
    def open(cls, settings: DatabaseSettings) -> Self:
        """Open an existing WAL database read-only. A missing file is refused, never created."""
        conn = _connect_read_only(settings)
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
    def open_snapshot_copy(cls, database: DatabaseFile, settings: DatabaseSettings) -> Self:
        """Inspect an immutable detached copy with the original read-only machinery.

        This explicitly named operation is separate from open(), which still requires
        WAL. A live database name or any unretired SQLite sidecar is refused here.
        """
        conn = _connect_read_only(settings, detached_copy=database)
        try:
            mode = _configure_snapshot_copy(conn, database, settings)
            reader = cls(settings, conn)
            reader._expected_journal_mode = mode
        except BaseException as error:
            _retire_snapshot_connection(conn, error)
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
            _poison_snapshot_io(error, durability)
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
                _poison_snapshot_io(error, durability)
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
            _poison_snapshot_io(error, durability)
            original = error
            raise
        finally:
            _retire_snapshot_connection(conn, original, durability=durability)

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
        conn.execute("BEGIN")
        self._abort = check
        try:
            conn.set_progress_handler(progress, 1000)
            yield
        finally:
            try:
                conn.set_progress_handler(None, 0)
            except Exception:
                self.close()
                raise
            finally:
                self._abort = None
                self._progress_error = None
                if not self.closed and _in_transaction(conn):
                    try:
                        conn.execute("ROLLBACK")
                    except Exception as rollback_error:
                        try:
                            self.close()
                        except Exception as close_error:
                            raise rollback_error from close_error
                        raise

    def query(self, sql: str, params: Params = ()) -> list[Row]:
        """Run a read statement and return all rows.

        Raises:
            ReadOnlyViolationError: the statement is denied by the read-only authorizer.
        """
        if self._abort is not None:
            self._abort()
        self._progress_error = None
        conn = self._connection()
        try:
            cursor = conn.execute(sql, params)
        except sqlite3.DatabaseError as exc:
            if self._progress_error is not None:
                raise self._progress_error from None
            if _is_authorization_error(exc):
                raise ReadOnlyViolationError(f"read-only connection refused: {sql!r}") from exc
            raise
        try:
            try:
                rows = [tuple(row) for row in cursor.fetchall()]
            except sqlite3.DatabaseError:
                if self._progress_error is not None:
                    raise self._progress_error from None
                raise
            if self._abort is not None:
                self._abort()
            return rows
        finally:
            cursor.close()

    def close(self) -> None:
        """Close the connection. A read-only connection never checkpoints."""
        conn, self._conn = self._conn, None
        if conn is not None:
            conn.close()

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
