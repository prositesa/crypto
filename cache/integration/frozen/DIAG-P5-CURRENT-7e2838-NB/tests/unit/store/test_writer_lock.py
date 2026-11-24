"""The OS-level writer lock (ARCHITECTURE.md AR-D-07 SW-1 and SW-5).

On Linux (port task L3) the lock is ``fcntl.flock`` on the sidecar ``<database>.writer-lock``.
Besides the contract of the lock itself, the tests here pin the properties that make ``flock``
the right primitive and that a careless change would lose: the lock belongs to the open file
description (a second handle of the same process is refused, and closing another descriptor of
the sidecar keeps it), the kernel records a FLOCK and not a POSIX record lock, the holder's death
releases it, a program the holder starts inherits nothing of it (``O_CLOEXEC``), and the waiting
mode is a bounded loop on the injected waiter.
"""

import errno
import fcntl
import json
import os
import stat
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule

from tests.unit.store.support import (
    STEP_1B_NS,
    Child,
    RecordingWaiter,
    spawn,
    start_child,
)
from trader.store import (
    CheckpointMode,
    DatabaseSettings,
    HolderInfo,
    InvariantStatus,
    Store,
    StoreError,
    StoreRefusal,
    WriterLock,
    WriterLockHeldError,
)
from trader.store.constants import (
    WRITER_LOCK_ATTEMPTS,
    WRITER_LOCK_FILE_MODE,
    WRITER_LOCK_RETRY_INTERVAL_NS,
)
from trader.store.writer_lock import EventLockWaiter, lock_path_for
from trader_domain.clock import NS_PER_S, ManualClock

FLOCK = "trader.store.writer_lock.fcntl.flock"
# /proc/locks (proc(5)): "1: FLOCK  ADVISORY  WRITE 4242 08:01:1234 0 EOF"; a waiting request
# is listed under its holder with a "->" in front. Zero-based fields of a holder line.
PROC_LOCKS = Path("/proc/locks")
LOCK_KIND_FIELD = 1
LOCK_ACCESS_FIELD = 3
LOCK_FILE_FIELD = 5
LOCK_FIELDS = 8
# A helper that prints READY <pid> and then waits for its stdin to close.
WAITS_FOR_STDIN = "import os, sys; print('READY', os.getpid(), flush=True); sys.stdin.readline()"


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
    """A flock lock belongs to the open file description, so a second open cannot take it."""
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


def test_emergency_acquire_never_creates_a_missing_database(
    db_path: Path, clock: ManualClock
) -> None:
    """P5 E16: ``core --emergency`` takes the same lock without creating or opening core.db."""
    emergency = WriterLock(db_path, clock)
    emergency.acquire(create_database=False)
    try:
        assert not db_path.exists()
        assert emergency.held is True
        assert emergency.database is None
        assert emergency.path == lock_path_for(db_path)
        assert emergency.verify_still_held() is True
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path, clock).acquire()  # core cannot start meanwhile
    finally:
        emergency.release()
    core = WriterLock(db_path, clock)
    core.acquire()
    try:
        assert db_path.exists()  # only the writer creates the database
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path, clock).acquire(create_database=False)
    finally:
        core.release()


def test_emergency_acquire_of_an_existing_database_guards_it_without_opening_it(
    db_path: Path, clock: ManualClock
) -> None:
    db_path.write_bytes(b"x" * 64)
    before = db_path.stat()
    emergency = WriterLock(db_path, clock)
    emergency.acquire(create_database=False)
    try:
        assert emergency.database is not None
        assert emergency.database.path == db_path
    finally:
        emergency.release()
    after = db_path.stat()
    assert (after.st_mtime_ns, after.st_size, after.st_ino) == (
        before.st_mtime_ns,
        before.st_size,
        before.st_ino,
    )


def test_emergency_acquire_still_refuses_a_bad_database_name(
    tmp_path: Path, clock: ManualClock
) -> None:
    target = tmp_path / "real.db"
    target.write_bytes(b"")
    link = tmp_path / "core.db"
    link.symlink_to(target)
    with pytest.raises(StoreError) as refused:
        WriterLock(link, clock).acquire(create_database=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert not lock_path_for(link).exists()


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


# -- the mechanism: flock on the sidecar, never a POSIX record lock (plan L3) ---------------


def kernel_locks_of(path: Path) -> list[tuple[str, str]]:
    """(kind, access) of every lock the kernel lists for the file at ``path`` (/proc/locks)."""
    inode = path.stat().st_ino
    found: list[tuple[str, str]] = []
    for line in PROC_LOCKS.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) != LOCK_FIELDS:
            continue  # a waiting request ("->") or a lease line of another shape
        if int(fields[LOCK_FILE_FIELD].rsplit(":", 1)[1]) == inode:
            found.append((fields[LOCK_KIND_FIELD], fields[LOCK_ACCESS_FIELD]))
    return found


def test_the_kernel_records_one_exclusive_flock_on_the_sidecar(
    db_path: Path, clock: ManualClock
) -> None:
    """Not a POSIX record lock (``lockf``, ``F_SETLK``): those belong to the process."""
    with WriterLock(db_path, clock) as lock:
        assert kernel_locks_of(lock.path) == [("FLOCK", "WRITE")]
    assert kernel_locks_of(lock_path_for(db_path)) == []


def test_closing_another_descriptor_of_the_sidecar_keeps_the_lock(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    """The probe of ``verify_still_held`` opens and closes the sidecar on every start check. With a
    POSIX record lock that close would drop the lock of the whole process; another process must
    still be refused afterwards."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert writer.lock_still_held()  # one probe opened and closed the sidecar
        sidecar = lock_path_for(core_settings.path)
        os.close(os.open(sidecar, os.O_RDONLY | os.O_CLOEXEC))  # and one more descriptor
        child = start_child("try-open", data_dir)
        children.append(child)
        assert child.read_line() == "REFUSED WRITER_LOCK_HELD"
        child.release()
        assert writer.lock_still_held()


def test_the_lock_is_released_when_the_holder_is_killed(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, children: list[Child]
) -> None:
    """SIGKILL: no cleanup runs in the holder, the kernel frees the lock as part of its death."""
    child = start_child("hold", data_dir)
    children.append(child)
    real_pid = child.read_ready()
    with pytest.raises(WriterLockHeldError):
        WriterLock(core_settings.path, clock).acquire()
    child.kill()
    lock = WriterLock(core_settings.path, clock)
    result = lock.acquire()  # at once: no waiting mode, no cleanup by hand
    try:
        assert result.previous_exit_unclean is True
        assert result.previous_holder is not None
        assert result.previous_holder.pid == real_pid
    finally:
        lock.release()


def test_a_program_started_by_the_holder_inherits_nothing_of_the_lock(
    db_path: Path, clock: ManualClock, children: list[Child]
) -> None:
    """``O_CLOEXEC``: a child started with every inheritable descriptor must not keep the lock
    once the holder's descriptor is gone (closed without an unlock, as the holder's death does)."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    inheritable = os.get_inheritable(held_fd)
    child = spawn([sys.executable, "-I", "-c", WAITS_FOR_STDIN], close_fds=False)
    children.append(child)
    child.read_ready()  # the child has run its exec: it holds whatever it inherited
    lock._fd = None
    os.close(held_fd)  # the holder "dies": its descriptor is closed and nothing unlocks
    with WriterLock(db_path, clock) as again:
        assert again.held
    assert inheritable is False


def test_the_sidecar_is_opened_close_on_exec_without_following_links_and_owner_only(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[tuple[str, int, int]] = []
    real_open = os.open

    def recording_open(path: str | os.PathLike[str], flags: int, mode: int = 0o777) -> int:
        opened.append((os.fspath(path), flags, mode))
        return real_open(path, flags, mode)

    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.os.open", recording_open)
        lock = WriterLock(db_path, clock)
        lock.acquire()
    try:
        sidecar = str(lock.path)
        flags, mode = next((f, m) for p, f, m in opened if p == sidecar)
        required = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
        assert flags & required == required
        assert mode == WRITER_LOCK_FILE_MODE
        assert WRITER_LOCK_FILE_MODE & (stat.S_IRWXG | stat.S_IRWXO) == 0  # owner only
        assert stat.S_IMODE(lock.path.stat().st_mode) & ~WRITER_LOCK_FILE_MODE == 0
    finally:
        lock.release()


def test_a_symbolic_link_on_the_sidecar_name_is_refused_and_its_target_left_alone(
    db_path: Path, clock: ManualClock
) -> None:
    target = db_path.with_name("elsewhere")
    target.write_bytes(b"not ours")
    lock_path_for(db_path).symlink_to(target)
    lock = WriterLock(db_path, clock)
    with pytest.raises(StoreError) as refused:
        lock.acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert not lock.held
    assert target.read_bytes() == b"not ours"


def test_a_hard_link_of_another_file_on_the_sidecar_name_is_refused_and_that_file_kept(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review finding SA-1: ``O_NOFOLLOW`` stops a symbolic link only. A hard link of another file
    planted on the sidecar name (directory write access is all it takes) opens as a regular file,
    and taking the lock used to truncate it and write the record into it. Refused before it is
    locked, read or truncated, in both acquire modes: ``flock`` is never called on it."""
    other = db_path.with_name("market.db")
    other.write_bytes(b"SQLite format 3\x00" + bytes(range(256)) * 16)
    before = other.read_bytes()
    os.link(other, lock_path_for(db_path))
    locked: list[int] = []
    real_flock = fcntl.flock

    def recording_flock(fd: int, operation: int) -> None:
        locked.append(fd)
        real_flock(fd, operation)

    waiter = RecordingWaiter()
    lock = WriterLock(db_path, clock, waiter)
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, recording_flock)
        for wait in (False, True):
            with pytest.raises(StoreError) as refused:
                lock.acquire(wait_for_dead_holder=wait)
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
            assert refused.value.message == (
                f"lock file {lock_path_for(db_path)} has 2 names (a hard link): it may be another "
                "file under a second name, so it is never locked, read or truncated as a lock "
                "file (SW-1)"
            )
    assert locked == []
    assert not lock.held
    assert waiter.waits == []
    assert other.read_bytes() == before
    assert kernel_locks_of(other) == []


def test_a_live_database_linked_onto_another_sidecar_name_keeps_every_row(
    clock: ManualClock, core_settings: DatabaseSettings, market_settings: DatabaseSettings
) -> None:
    """SA-1 as reproduced (P1): a live, checkpointed ``market.db`` hard-linked onto the sidecar
    name of ``core.db``; ``open_writer(core)`` used to leave ``market.db`` empty."""
    sidecar = lock_path_for(core_settings.path)
    with Store(clock) as store:
        market = store.open_writer(market_settings)
        market.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        market.executemany("INSERT INTO t (v) VALUES (?)", [(f"row-{i}",) for i in range(50)])
        market.checkpoint(CheckpointMode.TRUNCATE)
        before = market_settings.path.read_bytes()
        os.link(market_settings.path, sidecar)
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_settings)
        assert refused.value.refusal is StoreRefusal.PATH_INVALID
        assert "hard link" in refused.value.message
        assert market_settings.path.read_bytes() == before
        assert market.query("SELECT count(*) FROM t") == [(50,)]
    assert market_settings.path.read_bytes() == before
    sidecar.unlink()
    with Store(clock) as again:
        assert again.open_writer(market_settings).query("SELECT count(*) FROM t") == [(50,)]


def test_a_hard_link_made_while_the_sidecar_is_being_locked_is_refused(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Race: the name was one file with one name when opened and has two once locked. Nothing
    is written, nothing stays held."""
    real_flock = fcntl.flock
    sidecar = lock_path_for(db_path)
    second_name = db_path.with_name("second-name")

    def link_then_lock(fd: int, operation: int) -> None:
        if not second_name.exists():
            os.link(sidecar, second_name)
        real_flock(fd, operation)

    lock = WriterLock(db_path, clock)
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, link_then_lock)
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "while it was being locked" in refused.value.message
    assert not lock.held
    assert second_name.read_bytes() == b""  # no record was written through either name
    second_name.unlink()
    with WriterLock(db_path, clock) as again:
        assert again.held


def test_a_hard_link_to_the_held_sidecar_means_the_lock_no_longer_guards(
    db_path: Path, clock: ManualClock
) -> None:
    """A link made later: the probe answers False and the problems name it; release then leaves
    the file alone (a file with another name is never truncated)."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    second_name = db_path.with_name("second-name")
    try:
        os.link(lock.path, second_name)
        assert lock.verify_still_held() is False
        assert any("has 2 names (a hard link)" in item for item in lock.database_problems())
        second_name.unlink()
        assert lock.verify_still_held() is True
        assert lock.database_problems() == []
        os.link(lock.path, second_name)
        record = lock.path.read_bytes()
    finally:
        lock.release()
    assert record
    assert second_name.read_bytes() == record


def test_a_hard_link_to_the_sidecar_of_a_running_writer_violates_sw1_and_sw5(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        second_name = core_settings.path.with_name("second-name")
        os.link(lock_path_for(core_settings.path), second_name)
        sw1, _, _, _, sw5 = store.verify_handles()
        assert (sw1.status, sw5.status) == (InvariantStatus.VIOLATED, InvariantStatus.VIOLATED)
        assert "writer lock is no longer held" in sw5.evidence
        assert "core.db.writer-lock has 2 names" in sw1.evidence
        second_name.unlink()
        sw1, _, _, _, sw5 = store.verify_handles()
        assert (sw1.status, sw5.status) == (InvariantStatus.VERIFIED, InvariantStatus.VERIFIED)


def test_a_sidecar_that_is_not_a_regular_file_is_refused(db_path: Path, clock: ManualClock) -> None:
    os.mkfifo(lock_path_for(db_path))
    lock = WriterLock(db_path, clock)
    with pytest.raises(StoreError) as refused:
        lock.acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "not a regular file" in refused.value.message
    assert not lock.held


def test_a_sidecar_replaced_while_it_is_being_locked_is_refused(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock would sit on a file that nobody else opens: refused, nothing stays held."""
    real_flock = fcntl.flock
    sidecar = lock_path_for(db_path)

    def replace_then_lock(fd: int, operation: int) -> None:
        stranger = db_path.with_name("stranger")
        stranger.write_bytes(b"")
        stranger.replace(sidecar)
        real_flock(fd, operation)

    lock = WriterLock(db_path, clock)
    with monkeypatch.context() as patch:
        patch.setattr(FLOCK, replace_then_lock)
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "replaced" in refused.value.message
    assert not lock.held
    with WriterLock(db_path, clock) as again:
        assert again.held


def test_a_sidecar_replaced_under_a_held_lock_is_reported_lost(
    db_path: Path, clock: ManualClock
) -> None:
    """Whoever opens the name now locks another file, so a second writer gets in: the first lock
    no longer guards the database, even while the replacement is locked by that second writer."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        replacement = db_path.with_name("replacement")
        replacement.write_bytes(b"")
        replacement.replace(lock.path)
        second = WriterLock(db_path, clock)
        second.acquire()  # the name leads to an unlocked file: the second writer is let in
        try:
            assert lock.verify_still_held() is False
        finally:
            second.release()
        assert lock.verify_still_held() is False
        assert kernel_locks_of(lock.path) == []  # the check only looked: nothing was locked
    finally:
        lock.release()


# -- the probe never reports "held" on a doubt (review findings F3 item a, SWSC-14 W11) ---------


def flock_fails_with(code: int) -> Callable[[int, int], None]:
    """A stand-in for ``fcntl.flock`` that always fails with ``code``."""

    def failing(_fd: int, _operation: int) -> None:
        raise OSError(code, os.strerror(code))

    return failing


NOT_CONTENTION = [
    errno.EIO, errno.EINVAL, errno.EBADF, errno.ENOENT, errno.ENOMEM, errno.ENOLCK, errno.EACCES,
    errno.EDEADLK,
]  # fmt: skip
CONTENTION = sorted({errno.EWOULDBLOCK, errno.EAGAIN})  # one number on Linux


@pytest.mark.parametrize("code", NOT_CONTENTION, ids=[errno.errorcode[c] for c in NOT_CONTENTION])
def test_a_probe_error_that_is_not_contention_does_not_prove_the_lock_is_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Fail closed: when the probe cannot tell, the lock is not reported as held."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        with monkeypatch.context() as patch:
            patch.setattr(FLOCK, flock_fails_with(code))
            assert lock.verify_still_held() is False
        assert lock.verify_still_held() is True  # the lock itself was never touched
    finally:
        lock.release()


@pytest.mark.parametrize("code", CONTENTION, ids=[errno.errorcode[c] for c in CONTENTION])
def test_every_contention_error_counts_as_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:
        with monkeypatch.context() as patch:
            patch.setattr(FLOCK, flock_fails_with(code))
            assert lock.verify_still_held() is True
    finally:
        lock.release()


def test_a_probe_that_cannot_open_the_lock_file_does_not_prove_the_lock_is_held(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = WriterLock(db_path, clock)
    lock.acquire()
    try:

        def cannot_open(_path: object, _flags: int, _mode: int = 0o777) -> int:
            raise OSError(errno.EACCES, "simulated")

        with monkeypatch.context() as patch:
            patch.setattr("trader.store.writer_lock.os.open", cannot_open)
            assert lock.verify_still_held() is False
    finally:
        lock.release()


def test_a_probe_that_fails_after_it_got_the_lock_still_reports_it_lost(
    db_path: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The probe took the lock (ours was gone) and then could not unlock: False, and not held."""
    lock = WriterLock(db_path, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    fcntl.flock(held_fd, fcntl.LOCK_UN)  # ours is gone
    real_flock = fcntl.flock

    def locks_then_cannot_unlock(fd: int, operation: int) -> None:
        if operation == fcntl.LOCK_UN:
            raise OSError(errno.EIO, "simulated")
        real_flock(fd, operation)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(FLOCK, locks_then_cannot_unlock)
            assert lock.verify_still_held() is False
        # The probe descriptor was closed, which gives its lock back.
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


def test_a_waiting_acquire_tries_ten_times_one_second_apart_and_then_refuses(
    db_path: Path, clock: ManualClock
) -> None:
    """Bounded: a live holder ends the wait in ``WriterLockHeldError``, never in a hang."""
    holder = WriterLock(db_path, clock)
    holder.acquire()
    waiter = RecordingWaiter()
    try:
        with pytest.raises(WriterLockHeldError) as refused:
            WriterLock(db_path, clock, waiter).acquire(wait_for_dead_holder=True)
        assert refused.value.holder is not None
    finally:
        holder.release()
    assert WRITER_LOCK_ATTEMPTS == 10
    assert WRITER_LOCK_RETRY_INTERVAL_NS == NS_PER_S
    assert waiter.waits == [WRITER_LOCK_RETRY_INTERVAL_NS] * (WRITER_LOCK_ATTEMPTS - 1)


def test_a_holder_that_ends_during_the_wait_hands_the_lock_over(
    db_path: Path, clock: ManualClock
) -> None:
    holder = WriterLock(db_path, clock)
    holder.acquire()
    pauses_before_the_holder_ends = 3

    def end_the_holder(pauses: int) -> None:
        if pauses == pauses_before_the_holder_ends:
            holder.release()

    waiter = RecordingWaiter(end_the_holder)
    lock = WriterLock(db_path, clock, waiter)
    result = lock.acquire(wait_for_dead_holder=True)
    try:
        assert lock.held
        assert result.previous_exit_unclean is False  # the holder released cleanly
    finally:
        lock.release()
    assert len(waiter.waits) == pauses_before_the_holder_ends


def test_without_the_waiting_mode_there_is_one_attempt_and_no_pause(
    db_path: Path, clock: ManualClock
) -> None:
    holder = WriterLock(db_path, clock)
    holder.acquire()
    waiter = RecordingWaiter()
    try:
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path, clock, waiter).acquire()
    finally:
        holder.release()
    assert waiter.waits == []


def test_a_restart_path_asks_for_the_waiting_lock_mode(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """``open_writer(wait_for_dead_holder=True)`` waits on the Store's waiter; the default never
    waits."""
    waiter = RecordingWaiter()
    holder = WriterLock(core_settings.path, clock)
    holder.acquire()
    try:
        with Store(clock, lock_waiter=waiter) as store:
            with pytest.raises(WriterLockHeldError):
                store.open_writer(core_settings, wait_for_dead_holder=True)
            assert len(waiter.waits) == WRITER_LOCK_ATTEMPTS - 1
            with pytest.raises(WriterLockHeldError):
                store.open_writer(core_settings)
            assert len(waiter.waits) == WRITER_LOCK_ATTEMPTS - 1
    finally:
        holder.release()


def test_the_real_waiter_waits_on_an_event_for_the_asked_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No ``time.sleep``: a timed wait on an event that nobody sets."""
    timeouts: list[float | None] = []

    class RecordingEvent:
        def wait(self, timeout: float | None = None) -> bool:
            timeouts.append(timeout)
            return False

    monkeypatch.setattr("trader.store.writer_lock.threading.Event", RecordingEvent)
    EventLockWaiter().wait_ns(WRITER_LOCK_RETRY_INTERVAL_NS)
    assert timeouts == [1.0]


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
