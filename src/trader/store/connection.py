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

import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from threading import Lock
from types import FunctionType, TracebackType
from typing import Self, cast

from pydantic import BaseModel, ConfigDict

from trader.store.authorizer import WriterAuthorizer, read_only_authorizer
from trader.store.constants import (
    FOREIGN_KEYS_ON,
    JOURNAL_MODE_WAL,
    MS_PER_S,
    QUERY_ONLY_OFF,
    QUERY_ONLY_ON,
    SYNCHRONOUS_FULL_CODE,
    SYNCHRONOUS_NORMAL_CODE,
)
from trader.store.errors import (
    ReadOnlyViolationError,
    StatementRefusedError,
    StoreError,
    StoreRefusal,
)
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader.store.writer_lock import LockAcquisition, WriterLock

SqlValue = int | float | str | bytes | None
Row = tuple[SqlValue, ...]
Params = Sequence[SqlValue] | Mapping[str, SqlValue]
_HEALTH_LOCK_TYPE = type(Lock())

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


def _reader_problems(conn: sqlite3.Connection, settings: DatabaseSettings) -> list[str]:
    """Differences between the wanted reader state and the connection's.

    The reader sets no ``synchronous``, ``wal_autocheckpoint`` or journal mode (it cannot
    change them), so only what it controls is compared; the journal mode must read ``wal``.
    """
    problems: list[str] = []
    expected: dict[str, SqlValue] = {
        "journal_mode": JOURNAL_MODE_WAL,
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


def _configure_reader(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    """Apply and verify the read-only state on a fresh ``mode=ro`` connection."""
    _require_config_api(conn)
    conn.execute(f"PRAGMA query_only={QUERY_ONLY_ON}").close()
    _apply_hardening(conn)
    conn.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    conn.set_authorizer(read_only_authorizer)
    problems = _reader_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))


def _wrap_open_error(path: Path, exc: sqlite3.Error) -> StoreError:
    """Translate a SQLite error during open into a refusal."""
    return StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}")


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

    def _health_snapshot(self) -> tuple[bool | None, bool | None]:  # noqa: PLR0911 -- Keep each original-source refusal before the scalar value.
        """Only this opened connection's observed outcomes; no future-write guarantee."""
        if type(self) is not WriterConnection:
            return None, None
        if any(
            method.__code__ is not code or method.__globals__ is not globals_
            for method, code, globals_ in _NATIVE_STORE_IO_CODES
        ):
            return None, None
        if _NATIVE_STORE_HEALTH_CONNECTION is not _NATIVE_STORE_HEALTH_CONNECTION_DEFINITION[0]:
            return None, None
        try:
            _NATIVE_STORE_HEALTH_CONNECTION(self)
        except StoreError:
            return None, None
        namespace = object.__getattribute__(self, "__dict__")
        lock = namespace.get("_health_lock")
        if type(lock) is not _HEALTH_LOCK_TYPE:
            return None, None
        with lock:
            if type(namespace.get("_conn")) is not sqlite3.Connection:
                return None, None
            integrity, audit = namespace.get("_health_integrity"), namespace.get("_health_audit")
            if type(integrity) not in (bool, type(None)) or type(audit) not in (bool, type(None)):
                return None, None
            return integrity, audit

    def _health_error(self, error: sqlite3.Error) -> None:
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
        if _NATIVE_STORE_HEALTH_CONNECTION is not _NATIVE_STORE_HEALTH_CONNECTION_DEFINITION[0]:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health receiver changed")
        _NATIVE_STORE_HEALTH_CONNECTION(self)
        if _NATIVE_STORE_QUERY(self, "PRAGMA quick_check") != [("ok",)]:
            with self._health_lock:
                self._health_integrity = False
            raise StoreError(StoreRefusal.OPEN_FAILED, "native SQLite quick_check refused")
        with self._health_lock:
            # There is no in-process clear of known corruption in this slice.
            if self._health_integrity is not False:
                self._health_integrity = True

    def _append_audit(self, params: Params) -> WriteResult:
        if _NATIVE_STORE_HEALTH_CONNECTION is not _NATIVE_STORE_HEALTH_CONNECTION_DEFINITION[0]:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health receiver changed")
        connection = _NATIVE_STORE_HEALTH_CONNECTION(self)
        try:
            result = _NATIVE_STORE_EXECUTE(
                self,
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

    def _health_connection(self) -> sqlite3.Connection:
        """Authenticate the native fixed SQL receiver before original method binding."""
        if type(self) is not WriterConnection:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health connection required")
        namespace = object.__getattribute__(self, "__dict__")
        definitions, mro = _NATIVE_STORE_HEALTH_DEFINITION
        current_mro = type.__getattribute__(WriterConnection, "__mro__")
        if (
            len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or any(
                name in namespace or vars(WriterConnection).get(name) is not method
                for name, method in definitions
            )
            or any(
                current is not definition[0]
                for current, definition in (
                    (_NATIVE_STORE_QUERY, _NATIVE_STORE_QUERY_DEFINITION),
                    (_NATIVE_STORE_EXECUTE, _NATIVE_STORE_EXECUTE_DEFINITION),
                    (_NATIVE_STORE_CONNECTION_HEALTH, _NATIVE_STORE_CONNECTION_HEALTH_DEFINITION),
                    (_NATIVE_STORE_QUICK_CHECK, _NATIVE_STORE_QUICK_CHECK_DEFINITION),
                    (_NATIVE_STORE_APPEND_AUDIT, _NATIVE_STORE_APPEND_AUDIT_DEFINITION),
                    (_NATIVE_STORE_HEALTH_ERROR, _NATIVE_STORE_HEALTH_ERROR_DEFINITION),
                    (_NATIVE_STORE_CHAIN_FAILURE, _NATIVE_STORE_CHAIN_FAILURE_DEFINITION),
                )
            )
            or any(
                method.__code__ is not code or method.__globals__ is not globals_
                for method, code, globals_ in _NATIVE_STORE_IO_CODES
            )
            or vars(_NATIVE_STORE_READ_BUDGET_WRAPPER).get("__wrapped__")
            is not _NATIVE_STORE_READ_BUDGET_BODY
            or any(
                cell.cell_contents is not original
                for cell, original in zip(
                    _NATIVE_STORE_READ_BUDGET_WRAPPER.__closure__ or (),
                    _NATIVE_STORE_READ_BUDGET_CLOSURE,
                    strict=True,
                )
            )
            or vars(_NATIVE_STORE_TRANSACTION_WRAPPER).get("__wrapped__")
            is not _NATIVE_STORE_TRANSACTION_BODY
            or any(
                cell.cell_contents is not original
                for cell, original in zip(
                    _NATIVE_STORE_TRANSACTION_WRAPPER.__closure__ or (),
                    _NATIVE_STORE_TRANSACTION_CLOSURE,
                    strict=True,
                )
            )
        ):
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health connection changed")
        connection = namespace.get("_conn")
        if type(connection) is not sqlite3.Connection:
            raise StoreError(StoreRefusal.HANDLE_CLOSED, "native health connection required")
        return connection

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
            _NATIVE_STORE_HEALTH_ERROR(self, error)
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
            _NATIVE_STORE_HEALTH_ERROR(self, error)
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
            _NATIVE_STORE_HEALTH_ERROR(self, error)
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
            conn.execute("BEGIN IMMEDIATE").close()
        except sqlite3.Error as error:
            _NATIVE_STORE_HEALTH_ERROR(self, error)
            raise
        self._in_transaction = True
        self._health_audit_pending = False
        try:
            yield
            current_budget: object | None = object.__getattribute__(self, "_read_budget_token")
            if current_budget is not None:
                self._restore_read_budget(current_budget, conn)
                raise StoreError(StoreRefusal.TRANSACTION_STATE, "WRITER_READ_BUDGET_NOT_RETIRED")  # noqa: TRY301 -- Original transaction catches and rolls back this leaked-scope refusal.
            conn.execute("COMMIT").close()
            if self._health_audit_pending and type(conn) is sqlite3.Connection:
                with self._health_lock:
                    if self._health_integrity is not False and not self._health_chain_failed:
                        self._health_audit = True
        except BaseException as error:
            retained_budget: object | None = object.__getattribute__(self, "_read_budget_token")
            if retained_budget is not None:
                self._restore_read_budget(retained_budget, conn)
            if isinstance(error, sqlite3.Error):
                _NATIVE_STORE_HEALTH_ERROR(self, error)
            if self._health_audit_pending and isinstance(error, (sqlite3.Error, StoreError)):
                with self._health_lock:
                    self._health_audit = False
            try:
                if _in_transaction(conn):
                    conn.execute("ROLLBACK").close()
            except sqlite3.Error as rollback_error:
                _NATIVE_STORE_HEALTH_ERROR(self, rollback_error)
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
        return _reader_problems(self._connection(), self._settings)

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


# Defining-module originals. Outcomes come only from actual fixed SQL/COMMIT.
_NATIVE_STORE_EXECUTE = WriterConnection.execute
_NATIVE_STORE_QUERY = WriterConnection.query
_NATIVE_STORE_HEALTH_ERROR = WriterConnection._health_error  # noqa: SLF001 -- Defining-module original only.
_NATIVE_STORE_APPEND_AUDIT = WriterConnection._append_audit  # noqa: SLF001
_NATIVE_STORE_CHAIN_FAILURE = WriterConnection._audit_chain_failed  # noqa: SLF001
_NATIVE_STORE_QUICK_CHECK = WriterConnection._quick_check  # noqa: SLF001
_NATIVE_STORE_CONNECTION_HEALTH = WriterConnection._health_snapshot  # noqa: SLF001
_NATIVE_STORE_HEALTH_CONNECTION = WriterConnection._health_connection  # noqa: SLF001
_NATIVE_STORE_HEALTH_DEFINITION = (
    tuple(
        (name, vars(WriterConnection).get(name))
        for name in (
            "_connection",
            "transaction",
            "read_budget",
            "check_read_budget",
            "_restore_read_budget",
            "__getattribute__",
            "__getattr__",
        )
    ),
    WriterConnection.__mro__,
)
_NATIVE_STORE_TRANSACTION_WRAPPER = cast("FunctionType", WriterConnection.transaction)
_NATIVE_STORE_TRANSACTION_BODY = cast(
    "FunctionType", vars(_NATIVE_STORE_TRANSACTION_WRAPPER)["__wrapped__"]
)
_NATIVE_STORE_TRANSACTION_CLOSURE = tuple(
    cell.cell_contents for cell in _NATIVE_STORE_TRANSACTION_WRAPPER.__closure__ or ()
)
_NATIVE_STORE_READ_BUDGET_WRAPPER = cast("FunctionType", WriterConnection.read_budget)
_NATIVE_STORE_READ_BUDGET_BODY = cast(
    "FunctionType", vars(_NATIVE_STORE_READ_BUDGET_WRAPPER)["__wrapped__"]
)
_NATIVE_STORE_READ_BUDGET_CLOSURE = tuple(
    cell.cell_contents for cell in _NATIVE_STORE_READ_BUDGET_WRAPPER.__closure__ or ()
)
_NATIVE_STORE_IO_CODES = tuple(
    (method, method.__code__, method.__globals__)
    for method in (
        WriterConnection._connection,  # noqa: SLF001 -- Actual original finite native I/O/health functions, before consumers.
        WriterConnection.query,
        WriterConnection.read_budget,
        WriterConnection.check_read_budget,
        WriterConnection._restore_read_budget,  # noqa: SLF001 -- Original bounded reader cleanup.
        _NATIVE_STORE_READ_BUDGET_BODY,
        WriterConnection.execute,
        WriterConnection.executemany,
        WriterConnection.transaction,
        _NATIVE_STORE_TRANSACTION_BODY,
        _NATIVE_STORE_HEALTH_CONNECTION,
        _NATIVE_STORE_CONNECTION_HEALTH,
        _NATIVE_STORE_QUICK_CHECK,
        _NATIVE_STORE_APPEND_AUDIT,
        _NATIVE_STORE_HEALTH_ERROR,
        _NATIVE_STORE_CHAIN_FAILURE,
    )
)
_NATIVE_STORE_CONNECTION_HEALTH_DEFINITION = (
    _NATIVE_STORE_CONNECTION_HEALTH,
    _NATIVE_STORE_CONNECTION_HEALTH.__code__,
    _NATIVE_STORE_CONNECTION_HEALTH.__globals__,
)
_NATIVE_STORE_QUERY_DEFINITION = (
    _NATIVE_STORE_QUERY,
    _NATIVE_STORE_QUERY.__code__,
    _NATIVE_STORE_QUERY.__globals__,
)
_NATIVE_STORE_EXECUTE_DEFINITION = (
    _NATIVE_STORE_EXECUTE,
    _NATIVE_STORE_EXECUTE.__code__,
    _NATIVE_STORE_EXECUTE.__globals__,
)
_NATIVE_STORE_QUICK_CHECK_DEFINITION = (
    _NATIVE_STORE_QUICK_CHECK,
    _NATIVE_STORE_QUICK_CHECK.__code__,
    _NATIVE_STORE_QUICK_CHECK.__globals__,
)
_NATIVE_STORE_APPEND_AUDIT_DEFINITION = (
    _NATIVE_STORE_APPEND_AUDIT,
    _NATIVE_STORE_APPEND_AUDIT.__code__,
    _NATIVE_STORE_APPEND_AUDIT.__globals__,
)
_NATIVE_STORE_HEALTH_CONNECTION_DEFINITION = (
    _NATIVE_STORE_HEALTH_CONNECTION,
    _NATIVE_STORE_HEALTH_CONNECTION.__code__,
    _NATIVE_STORE_HEALTH_CONNECTION.__globals__,
)
_NATIVE_STORE_HEALTH_ERROR_DEFINITION = (
    _NATIVE_STORE_HEALTH_ERROR,
    _NATIVE_STORE_HEALTH_ERROR.__code__,
    _NATIVE_STORE_HEALTH_ERROR.__globals__,
)
_NATIVE_STORE_CHAIN_FAILURE_DEFINITION = (
    _NATIVE_STORE_CHAIN_FAILURE,
    _NATIVE_STORE_CHAIN_FAILURE.__code__,
    _NATIVE_STORE_CHAIN_FAILURE.__globals__,
)
