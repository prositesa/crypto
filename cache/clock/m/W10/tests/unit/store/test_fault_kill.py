"""Faults: a writer killed without cleanup (AR-D-07 SW-1, DB-01, DB-09).

The helper process (``child_writer.py``) opens ``core.db`` through the Store, commits rows and
leaves one more row in an open transaction. The test kills the real interpreter with
``TerminateProcess``: no ``finally``, no ``atexit``, no WAL checkpoint, no lock release runs in it.
Nothing here sleeps: the parent reads a line from the child and waits on the dead process object.
"""

from pathlib import Path

import pytest

from tests.unit.store.support import Child, sha256_of, start_child, windows_only
from trader.store import (
    DatabaseSettings,
    HolderInfo,
    SqliteGrade,
    Store,
    WriterLockHeldError,
    lock_path_for,
)
from trader_domain.clock import ManualClock

pytestmark = windows_only

COMMITTED = [(f"committed-{index}",) for index in range(3)]
SELECT_ROWS = "SELECT v FROM kv ORDER BY id"


def started(mode: str, data_dir: Path, children: list[Child]) -> tuple[Child, int]:
    """Start a helper process, wait until it is READY, return it with its real pid."""
    child = start_child(mode, data_dir)
    children.append(child)
    return child, child.read_ready()


def test_stale_lock_after_a_killed_writer_does_not_block_the_next_start(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    child, real_pid = started("hold-open-txn", data_dir, children)
    with Store(clock) as store, pytest.raises(WriterLockHeldError):
        store.open_writer(core_settings)  # alive: refused
    child.kill()

    record = lock_path_for(core_settings.path).read_text(encoding="utf-8")
    assert HolderInfo.model_validate_json(record).pid == real_pid  # the stale record is still there

    with Store(clock) as store:
        writer = store.open_writer(core_settings)  # no waiting, no cleanup by hand
        assert writer.previous_exit_unclean is True
        assert writer.lock_acquisition.previous_holder is not None
        assert writer.lock_acquisition.previous_holder.pid == real_pid
        assert store.grade().grade in {SqliteGrade.PASS, SqliteGrade.WARN}
    with Store(clock) as store:  # closed cleanly this time: the record was blanked
        assert store.open_writer(core_settings).previous_exit_unclean is False


def test_committed_rows_survive_a_kill_and_the_uncommitted_row_does_not(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    child, _ = started("hold-open-txn", data_dir, children)
    child.kill()
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert writer.query(SELECT_ROWS) == COMMITTED
        assert writer.query("PRAGMA integrity_check") == [("ok",)]


def test_wal_files_survive_a_kill_and_a_read_only_open_does_not_touch_them(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    """AR-VP-01 on a crash: the committed rows live only in the WAL; a reader must not lose them."""
    child, _ = started("hold-open-txn", data_dir, children)
    wal = core_settings.path.with_name("core.db-wal")
    assert wal.stat().st_size > 0
    child.kill()

    assert wal.is_file(), "the kill must not have removed the WAL"
    before = (sha256_of(core_settings.path), sha256_of(wal))
    with Store(clock) as store:
        reader = store.open_reader(core_settings)  # no writer exists: this is the only handle
        assert reader.query(SELECT_ROWS) == COMMITTED  # recovered from the WAL by a ro handle
        reader.close()
    assert wal.is_file(), "closing the last read-only handle must not delete the WAL"
    assert (sha256_of(core_settings.path), sha256_of(wal)) == before

    with Store(clock) as store:  # the next writer finds everything intact
        writer = store.open_writer(core_settings)
        assert writer.query(SELECT_ROWS) == COMMITTED


def test_repeated_kills_never_lose_a_committed_row(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    rounds = 3
    for round_number in range(1, rounds + 1):
        child, _ = started("hold-open-txn", data_dir, children)
        child.kill()
        with Store(clock) as store:
            rows = store.open_reader(core_settings).query(SELECT_ROWS)
        assert len(rows) == len(COMMITTED) * round_number
        assert ("uncommitted",) not in rows


def test_a_clean_exit_checkpoints_and_removes_the_wal(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    """The contrast to a kill: the last connection to close leaves one file (plus the lock)."""
    child, _ = started("hold", data_dir, children)
    child.release()
    assert child.process.returncode == 0
    assert sorted(entry.name for entry in data_dir.iterdir()) == ["core.db", "core.db.writer-lock"]
    with Store(clock) as store:
        assert store.open_writer(core_settings).query(SELECT_ROWS) == COMMITTED
