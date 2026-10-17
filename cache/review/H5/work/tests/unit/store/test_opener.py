"""The Store opener: documented pragmas, refusals and cleanup (AR-D-07, GL 1.10, DB-01..10)."""

import sqlite3
from pathlib import Path

import pytest

from tests.unit.store.damage import run_unfenced
from tests.unit.store.support import windows_only
from trader.store import (
    CheckpointMode,
    DatabaseSettings,
    InvariantStatus,
    ReaderConnection,
    SqliteGrade,
    SqliteGradeBlockerError,
    SqlValue,
    Store,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    WriterConnection,
    WriterLock,
    WriterLockHeldError,
    lock_path_for,
)
from trader.store import connection as connection_module
from trader.store import store as store_module
from trader.store import volume as volume_module
from trader.store.constants import DRIVE_FIXED, DRIVE_REMOTE, DRIVE_REMOVABLE, DRIVE_UNKNOWN
from trader_domain.clock import ManualClock

pytestmark = windows_only

CREATE_PARENT_CHILD = (
    "CREATE TABLE parent (id INTEGER PRIMARY KEY) STRICT",
    (
        "CREATE TABLE child (id INTEGER PRIMARY KEY, "
        "parent_id INTEGER NOT NULL REFERENCES parent(id)) STRICT"
    ),
)
SYNCHRONOUS_NORMAL = 1
SYNCHRONOUS_FULL = 2


def insert_then_abort(writer: WriterConnection) -> None:
    """A transaction that raises after its insert."""
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('lost')")
        message = "abort"
        raise RuntimeError(message)


def insert_then_violate_a_constraint(writer: WriterConnection) -> None:
    """A transaction whose second statement fails."""
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('first')")
        writer.execute("INSERT INTO t (v) VALUES (NULL)")


def pragma(handle: WriterConnection | ReaderConnection, name: str) -> SqlValue:
    """Value of ``PRAGMA name`` through a writer or reader handle."""
    return handle.query(f"PRAGMA {name}")[0][0]


# -- documented pragmas ------------------------------------------------------------------


def test_core_db_opens_with_the_documented_pragmas(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert pragma(writer, "journal_mode") == "wal"
        assert pragma(writer, "synchronous") == SYNCHRONOUS_FULL
        assert pragma(writer, "foreign_keys") == 1
        assert pragma(writer, "busy_timeout") == 5000
        assert pragma(writer, "wal_autocheckpoint") == 1000
        assert pragma(writer, "query_only") == 0
        assert pragma(writer, "locking_mode") == "normal"
        assert writer.pragma_problems() == []


def test_market_db_opens_synchronous_normal(
    clock: ManualClock, market_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(market_settings)
        assert pragma(writer, "synchronous") == SYNCHRONOUS_NORMAL
        assert pragma(writer, "journal_mode") == "wal"


def test_configured_numbers_reach_the_connection(clock: ManualClock, data_dir: Path) -> None:
    settings = DatabaseSettings(
        path=data_dir / "core.db",
        synchronous=SynchronousMode.FULL,
        busy_timeout_ms=1234,
        wal_autocheckpoint_pages=77,
    )
    with Store(clock) as store:
        writer = store.open_writer(settings)
        assert pragma(writer, "busy_timeout") == 1234
        assert pragma(writer, "wal_autocheckpoint") == 77


def test_foreign_keys_are_enforced_before_any_transaction(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        for statement in CREATE_PARENT_CHILD:
            writer.execute(statement)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            writer.execute("INSERT INTO child (id, parent_id) VALUES (1, 99)")


def test_strict_tables_reject_a_wrong_type(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, n INTEGER NOT NULL) STRICT")
        with pytest.raises(sqlite3.IntegrityError, match="cannot store TEXT value in INTEGER"):
            writer.execute("INSERT INTO t (n) VALUES ('not a number')")


def test_defensive_and_untrusted_schema_are_on(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """DB-06: DEFENSIVE is on, so the schema table stays read-only even with writable_schema."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert pragma(writer, "trusted_schema") == 0
        writer.execute("PRAGMA writable_schema=ON")
        with pytest.raises(sqlite3.DatabaseError, match="may not be modified"):
            writer.execute("UPDATE sqlite_master SET name = name")


def test_database_file_is_created_and_wal_is_used(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    assert not core_settings.path.exists()
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        assert core_settings.path.is_file()
        assert core_settings.path.with_name("core.db-wal").is_file()


def test_close_leaves_only_the_database_and_the_blank_lock(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    """Readers close first, the writer last: the last connection removes -wal and -shm."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        writer.execute("INSERT INTO t DEFAULT VALUES")
        store.open_reader(core_settings)
    assert sorted(entry.name for entry in data_dir.iterdir()) == ["core.db", "core.db.writer-lock"]
    assert lock_path_for(core_settings.path).read_bytes() == b""


# -- transactions ------------------------------------------------------------------------


def test_transaction_commits_all_or_rolls_back_all(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        with writer.transaction():
            writer.execute("INSERT INTO t (v) VALUES ('kept')")
        with pytest.raises(RuntimeError, match="abort"):
            insert_then_abort(writer)
        assert writer.query("SELECT v FROM t ORDER BY id") == [("kept",)]


def test_a_failing_statement_inside_a_transaction_rolls_everything_back(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        with pytest.raises(sqlite3.IntegrityError):
            insert_then_violate_a_constraint(writer)
        assert writer.query("SELECT count(*) FROM t") == [(0,)]


def test_nested_transactions_are_refused(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with writer.transaction():
            with pytest.raises(StoreError) as refused, writer.transaction():
                pass
            assert refused.value.refusal is StoreRefusal.TRANSACTION_STATE
        with writer.transaction():
            pass  # the failed nesting left no state behind


def test_checkpoint_is_the_writers_alone(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        writer.execute("INSERT INTO t DEFAULT VALUES")
        result = writer.checkpoint(CheckpointMode.TRUNCATE)
        assert (result.busy, result.wal_frames, result.checkpointed_frames) == (0, 0, 0)
        assert core_settings.path.with_name("core.db-wal").stat().st_size == 0


def test_executemany_and_write_result(clock: ManualClock, core_settings: DatabaseSettings) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        result = writer.execute("INSERT INTO t (v) VALUES (?)", ("a",))
        assert (result.rowcount, result.lastrowid) == (1, 1)
        total = writer.executemany("INSERT INTO t (v) VALUES (?)", [("b",), ("c",)])
        assert total == 2
        assert writer.query("SELECT v FROM t WHERE id > :low ORDER BY id", {"low": 1}) == [
            ("b",),
            ("c",),
        ]


# -- refusals ----------------------------------------------------------------------------


def test_missing_parent_directory_is_refused(clock: ManualClock, data_dir: Path) -> None:
    settings = DatabaseSettings(
        path=data_dir / "no-such-dir" / "core.db",
        synchronous=SynchronousMode.FULL,
    )
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(settings)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert not (data_dir / "no-such-dir").exists()


def test_a_directory_named_like_the_database_is_refused(clock: ManualClock, data_dir: Path) -> None:
    (data_dir / "core.db").mkdir()
    settings = DatabaseSettings(path=data_dir / "core.db", synchronous=SynchronousMode.FULL)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(settings)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID


@pytest.mark.parametrize("kind", [DRIVE_REMOTE, DRIVE_REMOVABLE, DRIVE_UNKNOWN])
def test_database_off_a_local_fixed_disk_is_refused_before_any_file_is_touched(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: int,
) -> None:
    """DB-01, DB-09, DB-10: no network share, no removable media."""
    monkeypatch.setattr(volume_module, "_get_drive_type", lambda _root: kind)
    with Store(clock) as store:
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_settings)
        assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_FIXED
        with pytest.raises(StoreError):
            store.open_reader(core_settings)
    assert list(data_dir.iterdir()) == []


def test_a_fixed_disk_is_accepted(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(volume_module, "_get_drive_type", lambda _root: DRIVE_FIXED)
    with Store(clock) as store:
        assert not store.open_writer(core_settings).closed


@pytest.mark.parametrize(
    ("path", "root"),
    [
        (r"C:\Users\x\core.db", "C:\\"),
        (r"\\?\C:\Users\x\core.db", "C:\\"),
        (r"\\server\share\dir\core.db", "\\\\server\\share\\"),
        (r"\\?\UNC\server\share\dir\core.db", "\\\\server\\share\\"),
    ],
)
def test_volume_root_understands_drive_unc_and_extended_paths(
    monkeypatch: pytest.MonkeyPatch, path: str, root: str
) -> None:
    monkeypatch.setattr("os.path.realpath", str)
    assert volume_module.volume_root_of(Path(path)) == root


def test_unreadable_sqlite_version_is_a_blocker_and_nothing_is_created(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "garbage")
    with Store(clock) as store, pytest.raises(SqliteGradeBlockerError) as refused:
        store.open_writer(core_settings)
    assert refused.value.record.grade is SqliteGrade.BLOCKER
    assert refused.value.refusal is StoreRefusal.SQLITE_GRADE_BLOCKER
    assert list(data_dir.iterdir()) == []


def test_sqlite_without_strict_tables_is_refused(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.36.0")
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.SQLITE_TOO_OLD


def test_affected_release_with_a_second_writer_planned_is_a_blocker_and_leaves_nothing_open(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AR-D-07 / AR-DB-02: several writers turn WARN into BLOCKER; the lock is given back."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.50.4")
    with Store(clock, planned_writers_per_file=2) as store:
        with pytest.raises(SqliteGradeBlockerError) as refused:
            store.open_writer(core_settings)
        assert any("planned" in reason for reason in refused.value.record.reasons)
    with WriterLock(core_settings.path, clock) as lock:  # the refused open released the lock
        assert lock.held


def test_the_same_plan_on_a_fixed_release_is_only_a_pass(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.51.3")
    with Store(clock, planned_writers_per_file=2) as store:
        store.open_writer(core_settings)
        assert store.grade().grade is SqliteGrade.PASS


def test_lost_lock_is_a_blocker_on_an_affected_release_and_tolerated_on_a_fixed_one(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(WriterLock, "verify_still_held", lambda _self: False)
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.50.4")
    with Store(clock) as store, pytest.raises(SqliteGradeBlockerError) as refused:
        store.open_writer(core_settings)
    assert any("SW-1" in reason or "SW-5" in reason for reason in refused.value.record.reasons)
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.51.3")
    with Store(clock) as store:
        store.open_writer(core_settings)  # PASS: invariants are not needed


def test_wal_refused_by_the_file_system_is_refused(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_scalar = connection_module._scalar

    def scalar(conn: sqlite3.Connection, name: str) -> SqlValue:
        if name.startswith("journal_mode="):
            return "delete"  # what SQLite answers when WAL cannot be used
        return real_scalar(conn, name)

    monkeypatch.setattr(connection_module, "_scalar", scalar)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.NOT_WAL
    with WriterLock(core_settings.path, clock) as lock:  # lock given back
        assert lock.held


def test_pragma_drift_is_detected(clock: ManualClock, core_settings: DatabaseSettings) -> None:
    """The start-time check can fail: a pragma changed behind the Store's back is reported."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert writer.pragma_problems() == []
        run_unfenced(writer, "PRAGMA synchronous=OFF")
        writer.execute("PRAGMA foreign_keys=OFF")  # not on the writer's deny-list: allowed
        problems = writer.pragma_problems()
        assert any("synchronous" in item for item in problems)
        assert any("foreign_keys" in item for item in problems)
        sw1 = store.verify_handles()[0]
        assert sw1.invariant_id == "SW-1"
        assert sw1.status is InvariantStatus.VIOLATED
        assert "synchronous" in sw1.evidence


def test_second_writer_in_the_same_store_is_refused(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_settings)
        assert refused.value.refusal is StoreRefusal.WRITER_ALREADY_OPEN


def test_second_store_in_the_same_process_is_refused_by_the_lock(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as first, Store(clock) as second:
        writer = first.open_writer(core_settings)
        with pytest.raises(WriterLockHeldError):
            second.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")  # first still works


def test_closed_store_and_closed_handles_refuse_work(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    store = Store(clock)
    writer = store.open_writer(core_settings)
    reader = store.open_reader(core_settings)
    store.close()
    store.close()  # idempotent
    assert store.closed
    assert writer.closed
    assert reader.closed
    with pytest.raises(StoreError) as closed_store:
        store.open_writer(core_settings)
    assert closed_store.value.refusal is StoreRefusal.STORE_CLOSED
    with pytest.raises(StoreError) as closed_handle:
        writer.query("SELECT 1")
    assert closed_handle.value.refusal is StoreRefusal.HANDLE_CLOSED
    with pytest.raises(StoreError):
        reader.query("SELECT 1")


def test_planned_writers_must_be_positive(clock: ManualClock) -> None:
    with pytest.raises(StoreError) as refused:
        Store(clock, planned_writers_per_file=0)
    assert refused.value.refusal is StoreRefusal.INVALID_ARGUMENT


def test_unclean_previous_exit_is_reported(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    lock_path_for(core_settings.path).write_text(
        '{"pid": 1, "acquired_ts_utc_ns": 2}', encoding="utf-8"
    )
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert writer.previous_exit_unclean is True
        assert writer.lock_acquisition.previous_holder is not None
        assert writer.lock_acquisition.previous_holder.pid == 1
    with Store(clock) as store:
        assert store.open_writer(core_settings).previous_exit_unclean is False
