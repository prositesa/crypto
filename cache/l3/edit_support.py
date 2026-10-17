from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store/support.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)


sub('''"""Plain helpers shared by the Store tests (Step 1b): hashing, helper processes and the mount-table
seam of the volume check (``FakeMounts``, Linux port task L2).

Nothing here sleeps to synchronise, and no wait is unbounded: every wait on a helper process or on
one of its pipes ends after ``CHILD_TIMEOUT_S``, so a wedged helper (an antivirus scan, a lock that
never frees) fails the test instead of hanging the run.
"""

import contextlib
import ctypes
import hashlib
import queue
import subprocess
import sys
import threading
from collections.abc import Iterable, Mapping
from ctypes import wintypes
from pathlib import Path
from typing import IO, Final

import pytest

from trader_domain.clock import NS_PER_S
''', '''"""Plain helpers shared by the Store tests (Step 1b): hashing, helper processes, the mount-table
seam of the volume check (``FakeMounts``, Linux port task L2) and a recording ``LockWaiter``.

Nothing here sleeps to synchronise, and no wait is unbounded: every wait on a helper process or on
one of its pipes ends after ``CHILD_TIMEOUT_S``, so a wedged helper (a disk that stalls, a lock
that never frees) fails the test instead of hanging the run. Helper processes are signalled and
awaited through a pidfd (Linux port task L3: ``pidfd_open``, ``pidfd_send_signal`` and ``poll``).
"""

import contextlib
import hashlib
import os
import queue
import select
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import IO, Final

from trader_domain.clock import NS_PER_S
''')

sub('''windows_only = pytest.mark.skipif(
    sys.platform != "win32", reason="the writer lock and volume checks are Windows-only (Step 1b)"
)

''', '')

sub('''PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x00000102
KILLED_EXIT_CODE = 1
READY_FIELDS = 2
''', '''READY_FIELDS = 2
''')

sub('''class ProcessHandle:
    """An open handle on one process. While it is open the pid cannot be reused by a stranger.

    The venv's ``python.exe`` is a launcher that starts the real interpreter as a child, so
    ``Popen.pid`` is not the process that holds the lock, and killing the launcher does not stop
    the interpreter: it keeps the lock and the pipes. The child reports its own pid (``READY``).
    """

    def __init__(self, pid: int) -> None:
        """Open ``pid`` for termination and waiting; raise ``OSError`` when that is not possible."""
        self.pid = pid
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.OpenProcess.restype = wintypes.HANDLE
        self._kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = self._kernel32.OpenProcess(
            PROCESS_TERMINATE | SYNCHRONIZE,
            False,  # noqa: FBT003
            pid,
        )
        if not handle:
            message = f"OpenProcess({pid}) failed: {ctypes.get_last_error()}"
            raise OSError(message)
        self._handle: int | None = handle

    def _open_handle(self) -> int:
        if self._handle is None:
            message = f"the handle of process {self.pid} is closed"
            raise ValueError(message)
        return self._handle

    def has_exited(self, timeout_ms: int = 0) -> bool:
        """True when the process has ended; waits up to ``timeout_ms`` for it (0: just ask)."""
        result = self._kernel32.WaitForSingleObject(self._open_handle(), timeout_ms)
        if result == WAIT_OBJECT_0:
            return True
        if result == WAIT_TIMEOUT:
            return False
        message = f"waiting for process {self.pid} failed: {ctypes.get_last_error()}"
        raise OSError(message)

    def terminate(self) -> None:
        """``TerminateProcess``: no ``finally``, no ``atexit``, no cleanup runs in the process."""
        if not self._kernel32.TerminateProcess(self._open_handle(), KILLED_EXIT_CODE):
            message = f"TerminateProcess({self.pid}) failed: {ctypes.get_last_error()}"
            raise OSError(message)
''', '''class ProcessHandle:
    """A pidfd on one process (pidfd_open(2)). It names that process and no other: once the
    process is gone, a new process that the kernel gives the same pid is never signalled or
    awaited through this handle.

    The helper reports its own pid (``READY <pid>``) and the tests act on that pid, not on
    ``Popen.pid``. On Linux the venv's ``python`` is a symbolic link to the interpreter, so the two
    are the same process today; the helpers do not depend on how the interpreter is started.
    """

    def __init__(self, pid: int) -> None:
        """Open a pidfd on ``pid``; raise ``OSError`` when there is no such process."""
        self.pid = pid
        self._pidfd: int | None = os.pidfd_open(pid)

    def _open_handle(self) -> int:
        if self._pidfd is None:
            message = f"the handle of process {self.pid} is closed"
            raise ValueError(message)
        return self._pidfd

    def has_exited(self, timeout_ms: int = 0) -> bool:
        """True when the process has ended; waits up to ``timeout_ms`` for it (0: just ask).

        A pidfd becomes readable when its process has ended (pidfd_open(2)), and by then the
        kernel has closed every descriptor of the process and released its ``flock`` locks. The
        wait is a ``poll`` with a timeout, not a sleep, and it does not reap the process
        (``Popen.wait`` does, so ``Popen.returncode`` stays the real exit status).
        """
        poller = select.poll()
        poller.register(self._open_handle(), select.POLLIN)
        events = poller.poll(timeout_ms)
        if not events:
            return False
        mask = events[0][1]
        if mask & select.POLLIN:
            return True
        message = f"waiting for process {self.pid} failed: poll answered {mask:#x}"
        raise OSError(message)

    def terminate(self) -> None:
        """SIGKILL through the pidfd: no ``finally``, no ``atexit``, no cleanup runs in the
        process (a process that has already ended answers ``ProcessLookupError``)."""
        signal.pidfd_send_signal(self._open_handle(), signal.SIGKILL)
''')

sub('''    def close(self) -> None:
        """Release the handle; calling it again does nothing."""
        if self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None


def terminate_and_wait(pid: int) -> None:
    """``TerminateProcess`` on ``pid`` and block (at most ``timeout_s()``) until it has ended."""''',
'''    def close(self) -> None:
        """Close the pidfd; calling it again does nothing."""
        if self._pidfd is not None:
            os.close(self._pidfd)
            self._pidfd = None


def terminate_and_wait(pid: int) -> None:
    """SIGKILL ``pid`` and block (at most ``timeout_s()``) until it has ended."""''')

sub('''class PipeReader:
    """Reads the lines of one child pipe on a daemon thread, so that every wait has a deadline.

    ``readline()`` on a pipe cannot be interrupted on Windows (``select`` works on sockets only)
    and never returns while a wedged child keeps the pipe open. A queue read can time out.
    """''', '''class PipeReader:
    """Reads the lines of one child pipe on a daemon thread, so that every wait has a deadline.

    ``readline()`` on a pipe never returns while a wedged child keeps the pipe open and silent. A
    queue read can time out.
    """''')

sub('''    def kill(self) -> None:
        """Terminate the real interpreter the hard way (no cleanup runs in it) and wait for it."""''',
'''    def kill(self) -> None:
        """SIGKILL the real interpreter (no cleanup runs in it), wait for it, then reap it."""''')

sub('''        """Make sure no process, pipe or thread remains. Every wait in it is bounded.

        The real interpreter is stopped through its handle (killing the launcher does not reach
        it). Only once nothing holds the pipes any more do the reader threads end, and only then
        is it safe to close the streams: ``close()`` would block behind a reader still in
        ``readline()``.
        """''', '''        """Make sure no process, pipe or thread remains. Every wait in it is bounded.

        The real interpreter (the pid it reported) is stopped through its pidfd, then the process
        ``Popen`` started is killed if it is still there and reaped. Only once nothing holds the
        pipes any more do the reader threads end, and only then is it safe to close the streams:
        ``close()`` would block behind a reader still in ``readline()``.
        """''')

sub('''def spawn(argv: list[str]) -> Child:
    """Start ``argv`` with all three standard streams piped (UTF-8 text) and wrap it."""
    process = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    return Child(process)
''', '''def spawn(argv: list[str], *, close_fds: bool = True) -> Child:
    """Start ``argv`` with all three standard streams piped (UTF-8 text) and wrap it.

    ``close_fds=False`` starts it the careless way: every INHERITABLE descriptor of this process
    stays open in the child (a descriptor opened ``O_CLOEXEC`` is closed by the ``exec`` anyway).
    """
    process = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        close_fds=close_fds,
    )
    return Child(process)
''')

s += '''

class RecordingWaiter:
    """A ``LockWaiter`` that returns at once and records every pause it was asked for.

    ``on_wait`` (optional) runs inside each pause with the number of pauses so far: a test lets a
    holder go away during the wait that way.
    """

    def __init__(self, on_wait: Callable[[int], None] | None = None) -> None:
        """Record from now on; call ``on_wait`` inside each pause."""
        self.waits: list[int] = []
        self._on_wait = on_wait

    def wait_ns(self, duration_ns: int) -> None:
        """Record ``duration_ns``; no time passes."""
        self.waits.append(duration_ns)
        if self._on_wait is not None:
            self._on_wait(len(self.waits))
'''
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
