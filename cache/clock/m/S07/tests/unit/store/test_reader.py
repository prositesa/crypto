"""Read-only handles: ``mode=ro`` plus ``query_only`` plus the authorizer (AR-D-07 SW-2)."""

import sqlite3
from pathlib import Path

import pytest

from tests.unit.store.support import sha256_of, windows_only
from trader.store import (
    DatabaseSettings,
    ReaderConnection,
    ReadOnlyViolationError,
    Store,
    StoreError,
    StoreRefusal,
    WriterConnection,
    core_database_settings,
)
from trader_domain.clock import ManualClock

pytestmark = windows_only

# Statements a read-only handle must refuse. Each could write, checkpoint or change state.
REFUSED_STATEMENTS = [
    "INSERT INTO t (v) VALUES ('x')",
    "UPDATE t SET v = 'x'",
    "DELETE FROM t",
    "CREATE TABLE other (id INTEGER PRIMARY KEY)",
    "CREATE TEMP TABLE scratch (id INTEGER PRIMARY KEY)",
    "CREATE INDEX t_v2 ON t (v)",
    "CREATE VIEW vw AS SELECT * FROM t",
    "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1; END",
    "DROP TABLE t",
    "ALTER TABLE t ADD COLUMN w TEXT",
    "REINDEX",
    "REINDEX t",
    "REINDEX t_v",
    "ANALYZE",
    "VACUUM",
    "ATTACH DATABASE ':memory:' AS other",
    "DETACH DATABASE main",
    "PRAGMA wal_checkpoint",
    "PRAGMA wal_checkpoint(PASSIVE)",
    "PRAGMA wal_checkpoint(FULL)",
    "PRAGMA wal_checkpoint(RESTART)",
    "PRAGMA wal_checkpoint(TRUNCATE)",
    "PRAGMA journal_mode=DELETE",
    "PRAGMA journal_mode=OFF",
    "PRAGMA synchronous=OFF",
    "PRAGMA user_version=7",
    "PRAGMA query_only=OFF",
    "PRAGMA writable_schema=ON",
    "PRAGMA wal_autocheckpoint=1",
    "PRAGMA locking_mode=EXCLUSIVE",
    "PRAGMA optimize",
    "SELECT load_extension('nonexistent')",
]

ALLOWED_STATEMENTS = [
    "SELECT v FROM t ORDER BY id",
    "SELECT count(*) FROM t WHERE v LIKE 'a%'",
    "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < 3) SELECT x FROM c",
    "PRAGMA table_info(t)",
    "PRAGMA journal_mode",
    "PRAGMA query_only",
    "PRAGMA user_version",
    "PRAGMA quick_check",
    "PRAGMA foreign_key_list(t)",
    "PRAGMA database_list",
]


@pytest.fixture
def writer_and_reader(
    clock: ManualClock, core_settings: DatabaseSettings
) -> "tuple[Store, WriterConnection, ReaderConnection]":
    """A Store with an open writer holding table ``t(a, b)`` and a reader on the same file."""
    store = Store(clock)
    writer = store.open_writer(core_settings)
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    writer.execute("CREATE INDEX t_v ON t (v)")  # gives REINDEX something to rebuild
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('a')")
        writer.execute("INSERT INTO t (v) VALUES ('b')")
    reader = store.open_reader(core_settings)
    return store, writer, reader


def test_reader_reads_what_the_writer_committed(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
) -> None:
    store, writer, reader = writer_and_reader
    with store:
        assert reader.query("SELECT v FROM t ORDER BY id") == [("a",), ("b",)]
        writer.execute("INSERT INTO t (v) VALUES ('c')")
        assert reader.query("SELECT count(*) FROM t") == [(3,)]  # sees the later commit


def test_reader_does_not_see_uncommitted_rows(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
) -> None:
    store, writer, reader = writer_and_reader
    with store:
        with writer.transaction():
            writer.execute("INSERT INTO t (v) VALUES ('pending')")
            assert reader.query("SELECT count(*) FROM t") == [(2,)]
        assert reader.query("SELECT count(*) FROM t") == [(3,)]


def test_snapshot_isolation_and_the_writer_is_never_blocked_by_a_reader(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
) -> None:
    """DB-01: readers and the writer do not block each other."""
    store, writer, reader = writer_and_reader
    with store:
        reader.query("BEGIN")
        assert reader.query("SELECT count(*) FROM t") == [(2,)]
        writer.execute("INSERT INTO t (v) VALUES ('later')")  # commits while the snapshot is open
        assert reader.query("SELECT count(*) FROM t") == [(2,)]  # the snapshot did not move
        reader.query("COMMIT")
        assert reader.query("SELECT count(*) FROM t") == [(3,)]


@pytest.mark.parametrize("statement", REFUSED_STATEMENTS)
def test_reader_refuses_everything_that_could_write_or_checkpoint(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]", statement: str
) -> None:
    store, _writer, reader = writer_and_reader
    with store, pytest.raises(ReadOnlyViolationError) as refused:
        reader.query(statement)
    assert refused.value.refusal is StoreRefusal.READ_ONLY_VIOLATION


@pytest.mark.parametrize("statement", ALLOWED_STATEMENTS)
def test_reader_allows_plain_reads(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]", statement: str
) -> None:
    store, _writer, reader = writer_and_reader
    with store:
        reader.query(statement)


def test_refused_statements_leave_the_database_files_untouched(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
    core_settings: DatabaseSettings,
) -> None:
    store, _writer, reader = writer_and_reader
    main = core_settings.path
    wal = main.with_name("core.db-wal")
    with store:
        before = (sha256_of(main), sha256_of(wal))
        for statement in REFUSED_STATEMENTS:
            with pytest.raises(ReadOnlyViolationError):
                reader.query(statement)
        assert (sha256_of(main), sha256_of(wal)) == before


def test_reader_verification_reports_a_healthy_state_and_can_fail(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
    core_settings: DatabaseSettings,
) -> None:
    store, _writer, reader = writer_and_reader
    with store:
        assert reader.pragma_problems() == []
        assert reader.checkpoint_is_refused() is True
    # A handle built without the authorizer is detected by the same checks.
    raw = sqlite3.connect(
        core_settings.path.resolve().as_uri() + "?mode=ro", uri=True, autocommit=True
    )
    try:
        raw.execute("PRAGMA query_only=ON").close()
        naked = ReaderConnection(core_settings, raw)
        assert naked.checkpoint_is_refused() is False
        assert (
            any("busy_timeout" in item for item in naked.pragma_problems())
            or any("journal_mode" in item for item in naked.pragma_problems())
            or any("DEFENSIVE" in item for item in naked.pragma_problems())
        )
    finally:
        raw.close()


def test_missing_database_is_refused_and_not_created(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    """Only the writer creates a database file (SW-1)."""
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_reader(core_settings)
    assert refused.value.refusal is StoreRefusal.DATABASE_MISSING
    assert list(data_dir.iterdir()) == []


def test_reader_refuses_a_database_that_is_not_in_wal_mode(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    conn = sqlite3.connect(core_settings.path, autocommit=True)
    try:
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT").close()
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    finally:
        conn.close()
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_reader(core_settings)
    assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH


def test_a_reader_without_any_writer_in_the_store_is_fine(
    clock: ManualClock, data_dir: Path
) -> None:
    """The core read pool and tools can open a database that another process writes."""
    settings = core_database_settings(data_dir)
    with Store(clock) as owner:
        writer = owner.open_writer(settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        writer.execute("INSERT INTO t DEFAULT VALUES")
        with Store(clock) as other:
            reader = other.open_reader(settings)
            assert reader.query("SELECT count(*) FROM t") == [(1,)]
            assert other.grade().invariants[1].status.value == "VERIFIED"


def test_reader_is_read_only_at_the_file_level_without_authorizer_and_query_only(
    writer_and_reader: "tuple[Store, WriterConnection, ReaderConnection]",
    core_settings: DatabaseSettings,
) -> None:
    """The first layer alone (``mode=ro``) already stops writes: strip the other two and try."""
    store, _writer, reader = writer_and_reader
    with store:
        raw = reader._connection()  # the sqlite3 connection behind the handle
        raw.set_authorizer(None)
        raw.execute("PRAGMA query_only=OFF").close()
        assert raw.execute("PRAGMA query_only").fetchone() == (0,)
        main = core_settings.path
        before = (sha256_of(main), sha256_of(main.with_name("core.db-wal")))
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            raw.execute("INSERT INTO t (v) VALUES ('x')")
        assert (sha256_of(main), sha256_of(main.with_name("core.db-wal"))) == before
