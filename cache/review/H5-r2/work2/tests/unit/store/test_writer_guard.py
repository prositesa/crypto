"""The writer connection cannot step around SW-1 (review finding SWSC-08) and the authorizers
refuse ``load_extension`` (F3 item e).

``WriterConnection`` used to be an unrestricted SQL executor: ``ATTACH DATABASE`` opened a second
database file read-write with no writer lock of its own, and ``PRAGMA journal_mode=DELETE`` was
only noticed at the next ``verify_handles``. ``WriterAuthorizer`` refuses those statements at
prepare time; the Store's own ``checkpoint`` lifts the deny-list for one statement.
"""

import sqlite3
from pathlib import Path

import pytest

from tests.unit.store.damage import raw_connection
from tests.unit.store.support import windows_only
from trader.store import (
    CheckpointMode,
    DatabaseSettings,
    InvariantStatus,
    ReadOnlyViolationError,
    Store,
    StoreError,
    StoreRefusal,
    WriterConnection,
)
from trader.store import store as store_module
from trader.store.authorizer import WriterAuthorizer, read_only_authorizer
from trader_domain.clock import ManualClock

SQLITE_OK = sqlite3.SQLITE_OK
SQLITE_DENY = sqlite3.SQLITE_DENY
AFFECTED_RELEASE = "3.50.4"


# -- the decision table of the two authorizers (no database needed) ------------------------


def decide(
    authorizer: WriterAuthorizer,
    action: int,
    arg1: str | None = None,
    arg2: str | None = None,
) -> int:
    """What the writer authorizer answers for one authorizer call."""
    return authorizer(action, arg1, arg2, None, None)


@pytest.mark.parametrize(
    ("action", "arg1", "arg2"),
    [
        (sqlite3.SQLITE_ATTACH, "C:/x/other.db", None),
        (sqlite3.SQLITE_ATTACH, "file:other.db?mode=rwc", None),
        (sqlite3.SQLITE_ATTACH, "file::memory:?cache=shared", None),
        (sqlite3.SQLITE_ATTACH, None, None),
        (sqlite3.SQLITE_DETACH, "o", None),
        (sqlite3.SQLITE_DETACH, "", None),
        (sqlite3.SQLITE_FUNCTION, None, "load_extension"),
        (sqlite3.SQLITE_FUNCTION, None, "LOAD_EXTENSION"),
        (sqlite3.SQLITE_PRAGMA, "journal_mode", "DELETE"),
        (sqlite3.SQLITE_PRAGMA, "JOURNAL_MODE", "wal"),
        (sqlite3.SQLITE_PRAGMA, "locking_mode", "EXCLUSIVE"),
        (sqlite3.SQLITE_PRAGMA, "synchronous", "0"),
        (sqlite3.SQLITE_PRAGMA, "query_only", "1"),
        (sqlite3.SQLITE_PRAGMA, "wal_autocheckpoint", "1"),
        (sqlite3.SQLITE_PRAGMA, "wal_checkpoint", None),
        (sqlite3.SQLITE_PRAGMA, "wal_checkpoint", "TRUNCATE"),
    ],
)
def test_the_writer_authorizer_denies_what_would_step_around_sw1(
    action: int, arg1: str | None, arg2: str | None
) -> None:
    assert decide(WriterAuthorizer(), action, arg1, arg2) == SQLITE_DENY


@pytest.mark.parametrize(
    ("action", "arg1", "arg2"),
    [
        (sqlite3.SQLITE_SELECT, None, None),
        (sqlite3.SQLITE_INSERT, "t", None),
        (sqlite3.SQLITE_UPDATE, "t", "v"),
        (sqlite3.SQLITE_DELETE, "t", None),
        (sqlite3.SQLITE_CREATE_TABLE, "t", None),
        (sqlite3.SQLITE_DROP_TABLE, "t", None),
        (sqlite3.SQLITE_TRANSACTION, "BEGIN", None),
        (sqlite3.SQLITE_FUNCTION, None, "abs"),
        (sqlite3.SQLITE_PRAGMA, "journal_mode", None),  # reading is fine
        (sqlite3.SQLITE_PRAGMA, "locking_mode", None),
        (sqlite3.SQLITE_PRAGMA, "synchronous", None),
        (sqlite3.SQLITE_PRAGMA, "query_only", None),
        (sqlite3.SQLITE_PRAGMA, "wal_autocheckpoint", None),
        (sqlite3.SQLITE_PRAGMA, "foreign_keys", "ON"),  # not on the deny-list (verified later)
        (sqlite3.SQLITE_PRAGMA, "user_version", "3"),
        (sqlite3.SQLITE_PRAGMA, "table_info", "t"),
        (sqlite3.SQLITE_PRAGMA, None, None),
        (sqlite3.SQLITE_ATTACH, "", None),  # the private temporary database VACUUM attaches
        (sqlite3.SQLITE_ATTACH, ":memory:", None),  # names no file
    ],
)
def test_the_writer_authorizer_allows_the_rest(
    action: int, arg1: str | None, arg2: str | None
) -> None:
    assert decide(WriterAuthorizer(), action, arg1, arg2) == SQLITE_OK


def fail_inside_a_store_statement(authorizer: WriterAuthorizer) -> None:
    """Raise while the deny-list is lifted."""
    with authorizer.store_statement():
        message = "boom"
        raise RuntimeError(message)


def test_the_deny_list_is_lifted_for_one_store_statement_only() -> None:
    authorizer = WriterAuthorizer()
    attach = (sqlite3.SQLITE_ATTACH, "x.db", None)
    assert decide(authorizer, *attach) == SQLITE_DENY
    with authorizer.store_statement():
        assert decide(authorizer, *attach) == SQLITE_OK
        assert decide(authorizer, sqlite3.SQLITE_PRAGMA, "wal_checkpoint", "FULL") == SQLITE_OK
    assert decide(authorizer, *attach) == SQLITE_DENY
    with pytest.raises(RuntimeError, match="boom"):
        fail_inside_a_store_statement(authorizer)
    assert decide(authorizer, *attach) == SQLITE_DENY, "an error inside must not leave it lifted"


@pytest.mark.parametrize("function", ["load_extension", "LOAD_EXTENSION", "Load_Extension"])
def test_the_read_only_authorizer_denies_load_extension(function: str) -> None:
    """F3 item e: the decision itself, whatever the engine would do with the call afterwards."""
    assert read_only_authorizer(sqlite3.SQLITE_FUNCTION, None, function, None, None) == SQLITE_DENY
    assert read_only_authorizer(sqlite3.SQLITE_FUNCTION, None, "abs", None, None) == SQLITE_OK
    assert read_only_authorizer(sqlite3.SQLITE_FUNCTION, None, None, None, None) == SQLITE_OK


# -- load_extension on live connections (the engine has it switched on in these tests) -------


@windows_only
def test_the_reader_refuses_load_extension_even_when_the_engine_would_load(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """With extension loading enabled the engine would try to load; the authorizer says no first.

    Without the authorizer's decision the error would be "cannot find the module", not a refusal,
    so this test fails if the deny-list entry is removed.
    """
    with Store(clock) as store:
        store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        raw = reader._connection()
        raw.enable_load_extension(True)  # noqa: FBT003
        with pytest.raises(ReadOnlyViolationError):
            reader.query("SELECT load_extension('no-such-extension')")


@windows_only
def test_the_writer_refuses_load_extension_even_when_the_engine_would_load(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        raw_connection(writer).enable_load_extension(True)  # noqa: FBT003
        with pytest.raises(StoreError) as refused:
            writer.query("SELECT load_extension('no-such-extension')")
        assert refused.value.refusal is StoreRefusal.STATEMENT_REFUSED


# -- SWSC-08 end to end ---------------------------------------------------------------------

WRITER_REFUSALS = [
    "ATTACH DATABASE '{other}' AS o",
    "DETACH DATABASE o",
    "SELECT load_extension('no-such-extension')",
    "PRAGMA journal_mode=DELETE",
    "PRAGMA journal_mode=WAL",
    "PRAGMA main.journal_mode = MEMORY",
    "PRAGMA locking_mode=EXCLUSIVE",
    "PRAGMA synchronous=OFF",
    "PRAGMA synchronous=0",
    "PRAGMA query_only=ON",
    "PRAGMA wal_autocheckpoint=1",
    "PRAGMA wal_checkpoint",
    "PRAGMA wal_checkpoint(PASSIVE)",
    "PRAGMA wal_checkpoint(TRUNCATE)",
    "VACUUM INTO '{other}'",  # reaches the authorizer as an ATTACH of the target (module docs)
]


@windows_only
@pytest.mark.parametrize("statement", WRITER_REFUSALS)
def test_the_writer_refuses_every_statement_that_would_step_around_sw1(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, statement: str
) -> None:
    other = data_dir / "other.db"
    sql = statement.format(other=other.as_posix())
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        with pytest.raises(StoreError) as through_execute:
            writer.execute(sql)
        with pytest.raises(StoreError) as through_query:
            writer.query(sql)
        for refused in (through_execute, through_query):
            assert refused.value.refusal is StoreRefusal.STATEMENT_REFUSED
            assert sql in refused.value.message
        assert not other.exists(), "no second database file may come into being"
        assert writer.pragma_problems() == []
        assert all(row.status is not InvariantStatus.VIOLATED for row in store.verify_handles())
        assert writer.query("PRAGMA journal_mode") == [("wal",)]


@windows_only
def test_the_attach_attempt_of_the_review_leaves_no_second_database(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    """SWSC-08 as reproduced: ATTACH created ``other.db`` read-write with no writer lock."""
    other = data_dir / "other.db"
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(StoreError):
            writer.execute(f"ATTACH DATABASE '{other.as_posix()}' AS o")
        with pytest.raises(sqlite3.OperationalError, match="unknown database"):
            writer.execute("CREATE TABLE o.x (a)")
    assert sorted(entry.name for entry in data_dir.iterdir()) == ["core.db", "core.db.writer-lock"]


@windows_only
def test_executemany_is_fenced_too(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(StoreError) as refused:
            writer.executemany(f"ATTACH DATABASE '{(data_dir / 'o.db').as_posix()}' AS o", [()])
        assert refused.value.refusal is StoreRefusal.STATEMENT_REFUSED


def insert_then_step_around_sw1(writer: WriterConnection) -> None:
    """A transaction whose second statement is refused."""
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('lost')")
        writer.execute("PRAGMA journal_mode=DELETE")


@windows_only
def test_a_refusal_inside_a_transaction_rolls_the_transaction_back(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        with pytest.raises(StoreError):
            insert_then_step_around_sw1(writer)
        assert writer.query("SELECT count(*) FROM t") == [(0,)]
        with writer.transaction():  # and the handle is usable afterwards
            writer.execute("INSERT INTO t (v) VALUES ('kept')")
        assert writer.query("SELECT v FROM t") == [("kept",)]


@windows_only
def test_the_writer_still_does_everything_the_store_needs(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """The deny-list must not get in the way of ordinary work, reads of the guarded pragmas, or
    the Store's own checkpoint (which lifts it for one statement)."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.executemany("INSERT INTO t (v) VALUES (?)", [("a",), ("b",)])
        writer.execute("PRAGMA user_version=3")
        writer.execute("PRAGMA foreign_keys=ON")
        for statement in (
            "CREATE INDEX t_v ON t (v)",
            "CREATE VIEW vw AS SELECT v FROM t",
            "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1; END",
            "ALTER TABLE t ADD COLUMN w TEXT",
            "ANALYZE",
            "PRAGMA optimize",
            "VACUUM",
            "SAVEPOINT s",
            "RELEASE s",
        ):
            writer.execute(statement)
        assert writer.query("PRAGMA integrity_check") == [("ok",)]
        assert writer.query("PRAGMA user_version") == [(3,)]
        for name, expected in (("journal_mode", "wal"), ("locking_mode", "normal")):
            assert writer.query(f"PRAGMA {name}") == [(expected,)]
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("PRAGMA query_only") == [(0,)]
        assert writer.query("PRAGMA wal_autocheckpoint") == [(1000,)]
        for mode in CheckpointMode:
            result = writer.checkpoint(mode)
            assert result.busy == 0
        # The checkpoint lifted the deny-list for its own statement only.
        with pytest.raises(StoreError):
            writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        assert writer.pragma_problems() == []


@windows_only
def test_a_refused_statement_changes_nothing_so_the_grade_stays_warn(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unfenced, the same statement showed up only as a BLOCKER at the next check."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: AFFECTED_RELEASE)
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(StoreError):
            writer.query("PRAGMA journal_mode=DELETE")
        assert store.grade().grade.value == "WARN"


@windows_only
def test_ordinary_sql_errors_are_not_turned_into_refusals(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(sqlite3.OperationalError, match="no such table"):
            writer.query("SELECT * FROM missing")
        with pytest.raises(sqlite3.OperationalError, match="syntax error"):
            writer.execute("SELEC 1")
