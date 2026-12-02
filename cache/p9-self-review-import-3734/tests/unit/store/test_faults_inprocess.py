"""Faults injected in-process: damaged files, handles broken behind the Store's back, OS errors.

The kill tests (test_fault_kill.py) cover a dead writer. These cover what a live Store must do
when something under it breaks: refuse, give the lock back, report the damage, and still close
everything.
"""

import errno
import fcntl
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.store.support import RecordingWaiter
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    ReaderConnection,
    Store,
    StoreError,
    StoreRefusal,
    WriterLock,
    WriterLockHeldError,
    lock_path_for,
)
from trader.store import connection as connection_module
from trader.store.constants import WRITER_LOCK_ATTEMPTS
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    import sqlite3

FLOCK = "trader.store.writer_lock.fcntl.flock"
NOT_A_DATABASE = b"this is not a SQLite database file, it is 64 bytes of plain text....\n"


def test_a_file_that_is_not_a_database_is_refused_and_the_lock_is_given_back(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    core_settings.path.write_bytes(NOT_A_DATABASE)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert core_settings.path.read_bytes() == NOT_A_DATABASE  # nothing was overwritten
    with WriterLock(core_settings.path, clock) as lock:
        assert lock.held


def test_a_reader_refuses_a_file_that_is_not_a_database(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    core_settings.path.write_bytes(NOT_A_DATABASE)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_reader(core_settings)
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert core_settings.path.read_bytes() == NOT_A_DATABASE


def test_missing_dbconfig_or_authorizer_api_is_refused() -> None:
    """VP-07: without setconfig / getconfig / set_authorizer the hardening cannot be applied."""
    bare = cast("sqlite3.Connection", object())
    with pytest.raises(StoreError) as refused:
        connection_module._require_config_api(bare)
    assert refused.value.refusal is StoreRefusal.SQLITE_API_MISSING
    assert "setconfig" in refused.value.message
    assert "set_authorizer" in refused.value.message


def test_a_connection_closed_behind_the_stores_back_is_reported_not_ignored(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        writer._conn.close()  # type: ignore[union-attr]
        reader._conn.close()  # type: ignore[union-attr]
        report = {row.invariant_id: row for row in store.verify_handles()}
        assert report["SW-1"].status is InvariantStatus.VIOLATED
        assert "cannot be checked" in report["SW-1"].evidence
        assert report["SW-2"].status is InvariantStatus.VIOLATED
        assert "cannot be checked" in report["SW-2"].evidence


def test_store_close_closes_everything_and_raises_the_first_error(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(clock)
    writer = store.open_writer(core_settings)
    reader = store.open_reader(core_settings)

    def broken_close(_self: ReaderConnection) -> None:
        message = "reader close failed"
        raise RuntimeError(message)

    with monkeypatch.context() as patch:
        patch.setattr(ReaderConnection, "close", broken_close)
        with pytest.raises(RuntimeError, match="reader close failed"):
            store.close()
    assert writer.closed, "a failing reader must not keep the writer open"
    assert store.closed
    reader.close()  # the real close, now that the patch is undone
    with WriterLock(core_settings.path, clock) as lock:
        assert lock.held


def test_latest_grade_is_recorded_by_every_open(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        none_yet = store.latest_grade
        store.open_writer(core_settings)
        first = store.latest_grade
        clock.advance_ns(1_000)
        store.open_reader(core_settings)
        second = store.latest_grade
        assert none_yet is None
        assert first is not None
        assert second is not None
        assert second.ts_utc_ns == first.ts_utc_ns + 1_000


# -- the lock under OS errors ---------------------------------------------------------------


@pytest.mark.parametrize(
    "code", [errno.ENOLCK, errno.EINVAL, errno.EOPNOTSUPP], ids=["ENOLCK", "EINVAL", "EOPNOTSUPP"]
)
def test_a_file_system_that_cannot_lock_is_a_refusal_not_a_free_lock(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Where ``flock`` is not available (the Linux successor of the old "platform without the
    lock" refusal): the open is refused with ``OPEN_FAILED``, never treated as a free lock."""

    def cannot_lock(_fd: int, _operation: int) -> None:
        raise OSError(code, "simulated: no flock here")

    lock = WriterLock(db_path_in, clock)
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, cannot_lock)
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert not lock.held
    with WriterLock(db_path_in, clock) as again:  # no leaked descriptor keeps it locked
        assert again.held


def test_an_unexpected_os_error_while_locking_is_a_refusal_not_a_free_lock(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_flock(_fd: int, _operation: int) -> None:
        raise OSError(errno.EIO, "simulated I/O error")

    lock = WriterLock(db_path_in, clock)
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, failing_flock)
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert not lock.held
    with WriterLock(db_path_in, clock) as again:  # no leaked descriptor keeps it locked
        assert again.held


def test_a_failure_while_writing_the_record_gives_the_lock_back(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_take_over(_self: WriterLock, _fd: int) -> None:
        raise OSError(errno.ENOSPC, "simulated disk full")

    lock = WriterLock(db_path_in, clock)
    with monkeypatch.context() as patch:
        patch.setattr(WriterLock, "_take_over_record", failing_take_over)
        with pytest.raises(OSError, match="simulated disk full"):
            lock.acquire()
    assert not lock.held
    with WriterLock(db_path_in, clock) as again:
        assert again.held
    assert lock_path_for(db_path_in).exists()


@pytest.fixture
def db_path_in(tmp_path: Path) -> Path:
    """Database path for lock-only tests."""
    return tmp_path / "core.db"


def test_waiting_is_a_bounded_number_of_attempts_and_giving_up_is_a_held_refusal(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Waiting tries ``WRITER_LOCK_ATTEMPTS`` times with a pause on the injected waiter between
    two tries; when the holder never goes away the lock is refused. Without waiting: one try."""
    operations: list[int] = []

    def always_held(_fd: int, operation: int) -> None:
        operations.append(operation)
        raise OSError(errno.EWOULDBLOCK, "simulated: another description holds it")

    waiter = RecordingWaiter()
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, always_held)
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path_in, clock, waiter).acquire(wait_for_dead_holder=True)
        tries_waiting, pauses_waiting = len(operations), len(waiter.waits)
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path_in, clock, waiter).acquire()
    assert (tries_waiting, pauses_waiting) == (WRITER_LOCK_ATTEMPTS, WRITER_LOCK_ATTEMPTS - 1)
    assert len(operations) == WRITER_LOCK_ATTEMPTS + 1
    assert len(waiter.waits) == WRITER_LOCK_ATTEMPTS - 1
    assert set(operations) == {fcntl.LOCK_EX | fcntl.LOCK_NB}  # never a blocking flock
