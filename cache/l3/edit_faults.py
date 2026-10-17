from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store/test_faults_inprocess.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)


sub('''import errno
import msvcrt
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.store.support import windows_only
from trader.store import (''', '''import errno
import fcntl
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.store.support import RecordingWaiter
from trader.store import (''')

sub('''from trader.store import connection as connection_module
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    import sqlite3

pytestmark = windows_only

''', '''from trader.store import connection as connection_module
from trader.store.constants import WRITER_LOCK_ATTEMPTS
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    import sqlite3

FLOCK = "trader.store.writer_lock.fcntl.flock"
''')

sub('''def test_lock_is_refused_on_a_platform_without_it(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = WriterLock(db_path_in, clock)
    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.sys.platform", "linux")
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.PLATFORM_UNSUPPORTED
    assert not lock.held


def test_an_unexpected_os_error_while_locking_is_a_refusal_not_a_free_lock(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_locking(_fd: int, _mode: int, _nbytes: int) -> None:
        raise OSError(errno.EIO, "simulated I/O error")

    lock = WriterLock(db_path_in, clock)
    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.msvcrt.locking", failing_locking)
        with pytest.raises(StoreError) as refused:
            lock.acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED
    assert not lock.held
    with WriterLock(db_path_in, clock) as again:  # no leaked handle keeps it locked
        assert again.held
''', '''@pytest.mark.parametrize(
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
''')

sub('''def test_waiting_uses_the_blocking_crt_mode_and_giving_up_is_a_held_refusal(
    db_path_in: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Waiting asks for LK_LOCK; when the C runtime gives up (EDEADLOCK) the lock is refused."""
    modes: list[int] = []

    def gives_up(_fd: int, mode: int, _nbytes: int) -> None:
        modes.append(mode)
        raise OSError(errno.EDEADLOCK, "simulated: the C runtime gave up after its retries")

    with monkeypatch.context() as patch:
        patch.setattr("trader.store.writer_lock.msvcrt.locking", gives_up)
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path_in, clock).acquire(wait_for_dead_holder=True)
        with pytest.raises(WriterLockHeldError):
            WriterLock(db_path_in, clock).acquire()
    assert modes == [msvcrt.LK_LOCK, msvcrt.LK_NBLCK]
''', '''def test_waiting_is_a_bounded_number_of_attempts_and_giving_up_is_a_held_refusal(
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
''')
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store/test_fail_closed_paths.py")
s = p.read_text(encoding="utf-8")
sub('''import msvcrt
import os
from pathlib import Path

import pytest

from tests.unit.store.damage import run_unfenced
from tests.unit.store.support import windows_only
from trader.store import (''', '''import fcntl
from pathlib import Path

import pytest

from tests.unit.store.damage import run_unfenced
from trader.store import (''')
sub('''from trader.store import store as store_module
from trader.store.constants import LOCK_REGION_LENGTH, LOCK_REGION_OFFSET
from trader_domain.clock import ManualClock

pytestmark = windows_only

''', '''from trader.store import store as store_module
from trader_domain.clock import ManualClock

''')
sub('''    # Take the OS lock away behind the object's back (what a lost lock looks like to the object).
    os.lseek(held_fd, LOCK_REGION_OFFSET, os.SEEK_SET)
    msvcrt.locking(held_fd, msvcrt.LK_UNLCK, LOCK_REGION_LENGTH)
''', '''    # Take the OS lock away behind the object's back (what a lost lock looks like to the object).
    fcntl.flock(held_fd, fcntl.LOCK_UN)
''')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
