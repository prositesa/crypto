"""VP-07: what the interpreter's SQLite is, and which APIs of it the Store relies on.

research/runtime.md VP-07: ``python -I -c "import sqlite3; print(sqlite3.sqlite_version)"`` is a
fixed release, and ``Connection.setconfig`` and the authorizer API exist in 3.14. ARCHITECTURE.md
AR-RV-01 reads VP-07 as a recorded and graded measurement (AR-D-07) instead of a pass/fail on the
version. ``collect_runtime_facts`` is that measurement; it touches no file (in-memory database
only) and is repeatable.
"""

import sqlite3

from pydantic import BaseModel, ConfigDict

_PROBE_STRICT_TABLE = "CREATE TABLE probe_strict (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT"


class SqliteRuntimeFacts(BaseModel):
    """Measured facts about the SQLite engine behind ``import sqlite3``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version_text: str
    source_id: str
    dbapi_threadsafety: int
    has_setconfig: bool
    has_getconfig: bool
    has_set_authorizer: bool
    defensive_round_trip: bool
    trusted_schema_round_trip: bool
    authorizer_denies: bool
    strict_tables_supported: bool
    compile_options: tuple[str, ...]


def _config_round_trip(conn: sqlite3.Connection, option: int, *, enabled: bool) -> bool:
    """Set a DBCONFIG option and read it back."""
    try:
        conn.setconfig(option, enabled)
        return conn.getconfig(option) is enabled
    except (sqlite3.Error, AttributeError):
        return False


def _deny_everything(*_args: object) -> int:
    """Authorizer callback that refuses every action."""
    return sqlite3.SQLITE_DENY


def _authorizer_denies(conn: sqlite3.Connection) -> bool:
    """True when a callback returning ``SQLITE_DENY`` makes a prepare fail with SQLITE_AUTH."""
    set_authorizer = getattr(conn, "set_authorizer", None)
    if not callable(set_authorizer):
        return False
    set_authorizer(_deny_everything)
    denied = False
    try:
        conn.execute("SELECT 1")
    except sqlite3.DatabaseError as exc:
        denied = exc.sqlite_errorcode == sqlite3.SQLITE_AUTH
    finally:
        set_authorizer(None)
    return denied


def _strict_supported(conn: sqlite3.Connection) -> bool:
    """True when the engine accepts STRICT tables (SQLite 3.37.0, DB-08)."""
    try:
        conn.execute(_PROBE_STRICT_TABLE)
    except sqlite3.Error:
        return False
    return True


def collect_runtime_facts() -> SqliteRuntimeFacts:
    """Measure the engine of this interpreter on a throwaway in-memory database."""
    conn = sqlite3.connect(":memory:", autocommit=True)
    try:
        source_row = conn.execute("SELECT sqlite_source_id()").fetchone()
        options = tuple(str(row[0]) for row in conn.execute("PRAGMA compile_options"))
        return SqliteRuntimeFacts(
            version_text=sqlite3.sqlite_version,
            source_id=str(source_row[0]),
            dbapi_threadsafety=sqlite3.threadsafety,
            has_setconfig=callable(getattr(conn, "setconfig", None)),
            has_getconfig=callable(getattr(conn, "getconfig", None)),
            has_set_authorizer=callable(getattr(conn, "set_authorizer", None)),
            defensive_round_trip=_config_round_trip(
                conn, sqlite3.SQLITE_DBCONFIG_DEFENSIVE, enabled=True
            ),
            trusted_schema_round_trip=_config_round_trip(
                conn, sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, enabled=False
            ),
            authorizer_denies=_authorizer_denies(conn),
            strict_tables_supported=_strict_supported(conn),
            compile_options=options,
        )
    finally:
        conn.close()
