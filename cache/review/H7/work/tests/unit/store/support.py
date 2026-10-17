"""Plain helpers shared by the Store tests (Step 1b): hashing and helper processes.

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
from ctypes import wintypes
from pathlib import Path
from typing import IO, Final

import pytest

from trader_domain.clock import NS_PER_S

# 2026-10-09T00:00:00Z. Tests never read the host clock (code rule); this is the date of Step 1b.
STEP_1B_NS = 1_791_504_000 * NS_PER_S

CHILD_SCRIPT = Path(__file__).resolve().parent / "child_writer.py"

windows_only = pytest.mark.skipif(
    sys.platform != "win32", reason="the writer lock and volume checks are Windows-only (Step 1b)"
)

# The longest any single wait on a helper process or its pipes may last. A helper answers within a
# few seconds (it imports the Store and opens one file); this bound only turns a wedged helper into
# a failed test. It is below pytest's ``faulthandler_timeout`` (120 s, pyproject.toml) so that the
# failure arrives before the traceback dump. Engineering margin, not a document id. Read at call
# time (``timeout_s()``), so a test of the bound itself can shorten it.
CHILD_TIMEOUT_S: Final = 60.0
MS_PER_S: Final = 1000

PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x00000102
KILLED_EXIT_CODE = 1
READY_FIELDS = 2


def timeout_s() -> float:
    """The bound of one wait, in seconds (``CHILD_TIMEOUT_S`` unless a test has shortened it)."""
    return CHILD_TIMEOUT_S


class ProcessHandle:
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

    def wait(self) -> None:
        """Block until the process has ended, but no longer than ``timeout_s()``."""
        if not self.has_exited(int(timeout_s() * MS_PER_S)):
            message = f"process {self.pid} was still running after {timeout_s()} s"
            raise TimeoutError(message)

    def close(self) -> None:
        """Release the handle; calling it again does nothing."""
        if self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None


def terminate_and_wait(pid: int) -> None:
    """``TerminateProcess`` on ``pid`` and block (at most ``timeout_s()``) until it has ended."""
    process = ProcessHandle(pid)
    try:
        process.terminate()
        process.wait()
    finally:
        process.close()


def sha256_of(path: Path) -> str:
    """SHA-256 of a whole file, hex."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PipeReader:
    """Reads the lines of one child pipe on a daemon thread, so that every wait has a deadline.

    ``readline()`` on a pipe cannot be interrupted on Windows (``select`` works on sockets only)
    and never returns while a wedged child keeps the pipe open. A queue read can time out.
    """

    def __init__(self, stream: IO[str]) -> None:
        """Start reading ``stream``; it must not be closed before ``wait_for_end`` has returned."""
        self._lines: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._ended = False
        self._thread = threading.Thread(
            target=self._pump, args=(stream,), name="child-pipe-reader", daemon=True
        )
        self._thread.start()

    def _pump(self, stream: IO[str]) -> None:
        try:
            # A pipe that breaks, or text that does not decode, ends the stream for the reader.
            with contextlib.suppress(OSError, ValueError):
                for line in iter(stream.readline, ""):
                    self._lines.put(line)
        finally:
            self._lines.put(None)

    def next_line(self, wait_s: float) -> str | None:
        """The next line; ``None`` at the end of the stream; ``TimeoutError`` after ``wait_s``."""
        if self._ended:
            return None
        try:
            line = self._lines.get(timeout=wait_s)
        except queue.Empty:
            message = f"no line arrived within {wait_s} s"
            raise TimeoutError(message) from None
        self._ended = line is None
        return line

    def wait_for_end(self, wait_s: float) -> None:
        """Block until the stream has ended (no holder of the pipe is left), at most ``wait_s``."""
        self._thread.join(wait_s)
        if self._thread.is_alive():
            message = f"the pipe was still open {wait_s} s after the helper was stopped"
            raise TimeoutError(message)

    def text_so_far(self, wait_s: float) -> str:
        """Everything received up to the end of the stream, waiting at most ``wait_s`` for it."""
        self._thread.join(wait_s)
        parts: list[str] = []
        while True:
            try:
                line = self._lines.get_nowait()
            except queue.Empty:
                return "".join(parts)
            if line is not None:
                parts.append(line)


class Child:
    """A helper process that runs ``child_writer.py`` and talks to it over pipes."""

    def __init__(self, process: "subprocess.Popen[str]") -> None:
        """Wrap a started process (all three pipes) and start reading its output."""
        assert process.stdout is not None
        assert process.stderr is not None
        self.process = process
        self.real_pid = process.pid
        self._real: ProcessHandle | None = None
        self._stdout = PipeReader(process.stdout)
        self._stderr = PipeReader(process.stderr)

    def read_line(self) -> str:
        """Wait for a line of the child; fail with its stderr when it ends or stays silent."""
        try:
            line = self._stdout.next_line(timeout_s())
        except TimeoutError:
            message = (
                f"child printed nothing within {timeout_s()} s; "
                f"stderr so far: {self._stderr.text_so_far(0.0)}"
            )
            raise TimeoutError(message) from None
        text = "" if line is None else line.strip()
        if text:
            return text
        try:
            code: int | None = self.process.wait(timeout=timeout_s())
        except subprocess.TimeoutExpired:
            code = None
        message = (
            f"child ended its output before answering (exit code {code}): "
            f"{self._stderr.text_so_far(timeout_s())}"
        )
        raise AssertionError(message)

    def read_ready(self) -> int:
        """Wait for ``READY <pid>``; return the real interpreter's pid and hold a handle on it."""
        fields = self.read_line().split()
        if len(fields) != READY_FIELDS or fields[0] != "READY":
            message = f"unexpected answer from child: {fields}"
            raise AssertionError(message)
        self.real_pid = int(fields[1])
        self._real = ProcessHandle(self.real_pid)
        return self.real_pid

    def kill(self) -> None:
        """Terminate the real interpreter the hard way (no cleanup runs in it) and wait for it."""
        if self._real is not None:
            self._real.terminate()
            self._real.wait()
        else:
            terminate_and_wait(self.real_pid)
        self.process.wait(timeout=timeout_s())

    def release(self) -> None:
        """Let the child finish normally (it blocks on stdin) and wait for it."""
        if self.process.stdin is not None:
            self.process.stdin.close()
        self.process.wait(timeout=timeout_s())

    def dispose(self) -> None:
        """Make sure no process, pipe or thread remains. Every wait in it is bounded.

        The real interpreter is stopped through its handle (killing the launcher does not reach
        it). Only once nothing holds the pipes any more do the reader threads end, and only then
        is it safe to close the streams: ``close()`` would block behind a reader still in
        ``readline()``.
        """
        if self.process.stdin is not None and not self.process.stdin.closed:
            self.process.stdin.close()  # a helper that waits on stdin ends by itself
        real, self._real = self._real, None  # so that a second call finds nothing left to do
        if real is not None:
            try:
                if not real.has_exited():
                    real.terminate()
                    real.wait()
            finally:
                real.close()
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=timeout_s())
        self._stdout.wait_for_end(timeout_s())
        self._stderr.wait_for_end(timeout_s())
        for stream in (self.process.stdout, self.process.stderr):
            if stream is not None and not stream.closed:
                stream.close()


def spawn(argv: list[str]) -> Child:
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


def start_child(mode: str, data_dir: Path) -> Child:
    """Start ``child_writer.py MODE DATA_DIR`` in an isolated interpreter (``-I``)."""
    return spawn([sys.executable, "-I", str(CHILD_SCRIPT), mode, str(data_dir)])
