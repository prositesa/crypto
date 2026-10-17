"""The OS-level writer lock (ARCHITECTURE.md AR-D-07 SW-1 and SW-5)."""

import errno
import json
import msvcrt
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule

from tests.unit.store.support import STEP_1B_NS, windows_only
from trader.store import (
    DatabaseSettings,
    HolderInfo,
    Store,
    StoreError,
    StoreRefusal,
    WriterLock,
    WriterLockHeldError,
)
from trader.store.constants import LOCK_REGION_LENGTH, LOCK_REGION_OFFSET
from trader.store.writer_lock import lock_path_for
from trader_domain.clock import ManualClock

pytestmark = windows_only


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """A database path whose lock sidecar the tests use (the database itself is never opened)."""
    return tmp_path / "core.db"


def test_lock_path_is_a_sidecar_of_the_database(db_path: Path) -> None:
    assert lock_path_for(db_path) == db_path.with_name("core.db.writer-lock")


def test_acquire_writes_the_holder_record_and_release_blanks_it(
    db_path: Path, clock: ManualClock
) -> None:
    lock = WriterLock(db_path, clock)
    held_before = lock.held
    result = lock.acquire()
    held_after = lock.held
    assert (held_before, held_after) == (False, True)
    assert result.previous_exit_unclean is False
    assert result.previous_holder is None
    record = json.loads(lock.path.read_text(encoding="utf-8"))
    assert record == {"pid": os.getpid(), "acquired_ts_utc_ns": STEP_1B_NS}
    lock.release()
    assert not lock.held
    assert lock.path.read_bytes() == b""


def test_second_lock_object_is_refused_even_in_the_same_process(
    db_path: Path, clock: ManualClock
) -> None:
    """Win32 byte-range locks belong to the handle, so a second handle cannot take them."""
    first = WriterLock(db_path, clock)
    second = WriterLock(db_path, clock)
    first.acquire()
    try:
        with pytest.raises(WriterLockHeldError) as refused:
            second.acquire()
        assert refused.value.refusal is StoreRefusal.WRITER_LOCK_HELD
        assert refused.value.holder == HolderInfo(pid=os.getpid(), acquired_ts_utc_ns=STEP_1B_NS)
        assert not second.held
    finally:
        first.release()


def test_the_lock_is_free_again_after_release(db_path: Path, clock: ManualClock) -> None:
    first = WriterLock(db_path, clock)
    second = WriterLock(db_path, clock)
    first.acquire()
    first.release()
    result = second.acquire()
    assert result.previous_exit_unclean is False
    second.release()


def test_release_is_idempotent(db_path: Path, clock: ManualClock) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    lock.release()
    lock.release()
    WriterLock(db_path, clock).release()  # never acquired: nothing to do


def test_acquiring_twice_through_one_object_is_refused(db_path: Path, clock: ManualClock) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        with pytest.raises(StoreError) as refused:
            lock.acquire()
        assert refused.value.refusal is StoreRefusal.WRITER_ALREADY_OPEN
    finally:
        lock.release()


def fail_while_holding(lock: WriterLock) -> None:
    """Enter the lock's context and raise inside it."""
    with lock:
        assert lock.held
        message = "boom"
        raise RuntimeError(message)


def test_context_manager_releases_on_error(db_path: Path, clock: ManualClock) -> None:
    with pytest.raises(RuntimeError, match="boom"):
        fail_while_holding(WriterLock(db_path, clock))
    with WriterLock(db_path, clock) as again:
        assert again.held


def test_leftover_record_means_the_previous_holder_did_not_release_cleanly(
    db_path: Path, clock: ManualClock
) -> None:
    """A record in a free lock file is what a killed holder leaves behind."""
    leftover = HolderInfo(pid=4242, acquired_ts_utc_ns=7)
    lock_path_for(db_path).write_text(leftover.model_dump_json(), encoding="utf-8")
    with WriterLock(db_path, clock) as lock:
        assert lock.held
    lock_path_for(db_path).write_text(leftover.model_dump_json(), encoding="utf-8")
    lock = WriterLock(db_path, clock)
    result = lock.acquire()
    try:
        assert result.previous_exit_unclean is True
        assert result.previous_holder == leftover
    finally:
        lock.release()


@pytest.mark.parametrize("garbage", [b"not json", b'{"pid": "x"}', b"\xff\xfe", b"{", b"[]"])
def test_unreadable_leftover_still_counts_as_unclean(
    db_path: Path, clock: ManualClock, garbage: bytes
) -> None:
    lock_path_for(db_path).write_bytes(garbage)
    lock = WriterLock(db_path, clock)
    result = lock.acquire()
    try:
        assert result.previous_exit_unclean is True
        assert result.previous_holder is None
    finally:
        lock.release()


def test_a_stale_record_never_blocks_the_lock(db_path: Path, clock: ManualClock) -> None:
    """The OS decides whether the lock is free, never the record (even one naming a live pid)."""
    lock_path_for(db_path).write_text(
        HolderInfo(pid=os.getpid(), acquired_ts_utc_ns=1).model_dump_json(), encoding="utf-8"
    )
    with WriterLock(db_path, clock) as lock:
        assert lock.held


def test_verify_still_held_tells_held_from_not_held(db_path: Path, clock: ManualClock) -> None:
    lock = WriterLock(db_path, clock)
    assert lock.verify_still_held() is False  # not acquired
    lock.acquire()
    try:
        assert lock.verify_still_held() is True
        # The probe must not disturb the lock: a third party is still refused afterwards.
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path, clock).acquire()
    finally:
        lock.release()
    assert lock.verify_still_held() is False


def test_unwritable_location_is_refused_not_ignored(tmp_path: Path, clock: ManualClock) -> None:
    missing_directory = tmp_path / "does-not-exist" / "core.db"
    with pytest.raises(StoreError) as refused:
        WriterLock(missing_directory, clock).acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED


# -- the probe never reports "held" on a doubt (review findings F3 item a, SWSC-14 W11) ---------


def locking_fails_with(code: int) -> Callable[[int, int, int], None]:
    """A stand-in for ``msvcrt.locking`` that always fails with ``code``."""

    def failing(_fd: int, _mode: int, _nbytes: int) -> None:
        raise OSError(code, os.strerror(code))

    return failing


@pytest.mark.parametrize("code", [errno.EIO, errno.EINVAL, errno.EBADF, errno.ENOENT, errno.ENOMEM])
def test_a_probe_error_that_is_not_contention_does_not_prove_the_lock_is_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Fail closed: when the probe cannot tell, the lock is not reported as held."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        with monkeypatch.context() as patch:
            patch.setattr("trader.store.writer_lock.msvcrt.locking", locking_fails_with(code))
            assert lock.verify_still_held() is False
        assert lock.verify_still_held() is True  # the lock itself was never touched
    finally:
        lock.release()


@pytest.mark.parametrize("code", [errno.EACCES, errno.EDEADLOCK, errno.EAGAIN])
def test_every_contention_error_counts_as_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        with monkeypatch.context() as patch:
            patch.setattr("trader.store.writer_lock.msvcrt.locking", locking_fails_with(code))
            assert lock.verify_still_held() is True
    finally:
        lock.release()


def test_a_probe_that_cannot_open_the_lock_file_does_not_prove_the_lock_is_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:

        def cannot_open(_path: object, _flags: int) -> int:
            raise OSError(errno.EACCES, "simulated")

        with monkeypatch.context() as patch:
            patch.setattr("trader.store.writer_lock.os.open", cannot_open)
            assert lock.verify_still_held() is False
    finally:
        lock.release()


def test_a_probe_that_fails_after_it_got_the_lock_still_reports_it_lost(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The probe took the byte (ours was gone) and then could not unlock: False, and not held."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    os.lseek(held_fd, LOCK_REGION_OFFSET, os.SEEK_SET)
    msvcrt.locking(held_fd, msvcrt.LK_UNLCK, LOCK_REGION_LENGTH)  # ours is gone
    real_locking = msvcrt.locking

    def locks_then_cannot_unlock(fd: int, mode: int, nbytes: int) -> None:
        if mode == msvcrt.LK_UNLCK:
            raise OSError(errno.EIO, "simulated")
        real_locking(fd, mode, nbytes)

    try:
        with monkeypatch.context() as patch:
            patch.setattr("trader.store.writer_lock.msvcrt.locking", locks_then_cannot_unlock)
            assert lock.verify_still_held() is False
        # The probe handle was closed, which gives its byte lock back.
        other = WriterLock(db_path, clock)
        other.acquire()
        other.release()
    finally:
        lock.release()


# -- restarts and the diagnostic record (review finding SWSC-15) -----------------------------


def test_the_diagnostic_record_is_flushed_when_the_lock_is_taken(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Best effort against a power loss: ``previous_exit_unclean`` reads the record next time."""
    flushed: list[int] = []
    real_fsync = os.fsync

    def recording_fsync(fd: int) -> None:
        flushed.append(fd)
        real_fsync(fd)

    lock = WriterLock(db_path, clock)
    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.os.fsync", recording_fsync)
        lock.acquire()
    try:
        assert flushed == [lock._fd]
    finally:
        lock.release()


def test_a_record_that_cannot_be_flushed_gives_the_lock_back(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_fsync(_fd: int) -> None:
        raise OSError(errno.EIO, "simulated")

    lock = WriterLock(db_path, clock)
    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.os.fsync", failing_fsync)
        with pytest.raises(OSError, match="simulated"):
            lock.acquire()
    assert not lock.held
    with WriterLock(db_path, clock) as again:
        assert again.held


def test_a_restart_path_asks_for_the_waiting_lock_mode(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``open_writer(wait_for_dead_holder=True)`` is LK_LOCK, the default never waits."""
    modes: list[int] = []

    def gives_up(_fd: int, mode: int, _nbytes: int) -> None:
        modes.append(mode)
        raise OSError(errno.EDEADLOCK, "simulated: the C runtime gave up after its retries")

    with Store(clock) as store, monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.msvcrt.locking", gives_up)
        with pytest.raises(WriterLockHeldError):
            store.open_writer(core_settings, wait_for_dead_holder=True)
        with pytest.raises(WriterLockHeldError):
            store.open_writer(core_settings)
    assert modes == [msvcrt.LK_LOCK, msvcrt.LK_NBLCK]


class WriterLockModel(RuleBasedStateMachine):
    """Random acquire/release sequences over a few lock objects on two files.

    Model: a file is held by at most one object; an acquire succeeds exactly when the file is
    free in the model. The OS, not the model, is asked on every step.
    """

    def __init__(self) -> None:
        super().__init__()
        self.directory = tempfile.TemporaryDirectory(prefix="store-lock-model-")
        self.clock = ManualClock(STEP_1B_NS)
        base = Path(self.directory.name)
        self.paths = [base / "core.db", base / "market.db"]
        self.locks: list[tuple[int, WriterLock]] = []
        self.holder_of: dict[int, int | None] = {0: None, 1: None}

    @initialize(count=st.integers(min_value=2, max_value=5))
    def make_locks(self, count: int) -> None:
        for index in range(count):
            file_index = index % len(self.paths)
            self.locks.append((file_index, WriterLock(self.paths[file_index], self.clock)))

    @rule(data=st.data())
    def acquire(self, data: st.DataObject) -> None:
        position = data.draw(st.integers(min_value=0, max_value=len(self.locks) - 1))
        file_index, lock = self.locks[position]
        if lock.held:
            with pytest.raises(StoreError):
                lock.acquire()
            return
        if self.holder_of[file_index] is None:
            lock.acquire()
            self.holder_of[file_index] = position
        else:
            with pytest.raises(WriterLockHeldError):
                lock.acquire()

    @rule(data=st.data())
    def release(self, data: st.DataObject) -> None:
        position = data.draw(st.integers(min_value=0, max_value=len(self.locks) - 1))
        file_index, lock = self.locks[position]
        lock.release()
        if self.holder_of[file_index] == position:
            self.holder_of[file_index] = None

    @precondition(lambda self: bool(self.locks))
    @invariant()
    def at_most_one_holder_per_file(self) -> None:
        for file_index in range(len(self.paths)):
            holders = [
                position
                for position, (index, lock) in enumerate(self.locks)
                if index == file_index and lock.held
            ]
            assert len(holders) <= 1
            assert holders == (
                [] if self.holder_of[file_index] is None else [self.holder_of[file_index]]
            )

    def teardown(self) -> None:
        for _, lock in self.locks:
            lock.release()
        self.directory.cleanup()


TestWriterLockModel = WriterLockModel.TestCase
TestWriterLockModel.settings = hypothesis_settings(max_examples=25, stateful_step_count=30)
