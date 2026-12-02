"""Plain helpers shared by the Store tests (Step 1b): hashing, helper processes, the mount-table
seam of the volume check (``FakeMounts``, Linux port task L2) and a recording ``LockWaiter``.

Nothing here sleeps to synchronise, and no wait is unbounded: every wait on a helper process or on
one of its pipes is bounded, so a wedged helper (a disk that stalls, a lock that never frees) fails
the test instead of hanging the run. ``read_line`` can give a measured protocol its own finite wait;
process/pipe retirement and READY keep ``CHILD_TIMEOUT_S``. Helper processes are signalled and
awaited through a pidfd (Linux port task L3: ``pidfd_open``, ``pidfd_send_signal`` and ``poll``).
"""

import contextlib
import hashlib
import math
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

# 2026-10-09T00:00:00Z. Tests never read the host clock (code rule); this is the date of Step 1b.
STEP_1B_NS = 1_791_504_000 * NS_PER_S

CHILD_SCRIPT = Path(__file__).resolve().parent / "child_writer.py"

# The longest any single wait on a helper process or its pipes may last. A helper answers within a
# few seconds (it imports the Store and opens one file); this bound only turns a wedged helper into
# a failed test. It is below pytest's ``faulthandler_timeout`` (120 s, pyproject.toml) so that the
# failure arrives before the traceback dump. Engineering margin, not a document id. Read at call
# time (``timeout_s()``), so a test of the bound itself can shorten it.
CHILD_TIMEOUT_S: Final = 60.0
MS_PER_S: Final = 1000

READY_FIELDS = 2


def timeout_s() -> float:
    """The bound of one wait, in seconds (``CHILD_TIMEOUT_S`` unless a test has shortened it)."""
    return CHILD_TIMEOUT_S


# -- the mount-table seam (src/trader/store/volume.py) ---------------------------------------------

# sysfs device paths as the kernel shows them: a disk on a USB bus, and a disk on a PCI (NVMe or
# SATA) or a virtual (Hyper-V, measured in the gate's runner) bus.
USB_DEVICE_PATH: Final = (
    "/sys/devices/platform/soc/f10f0000.usb3/usb2/2-1/2-1:1.0/host0/target0:0:0/0:0:0:0"
    "/block/sda/sda1"
)
NVME_DEVICE_PATH: Final = (
    "/sys/devices/pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0/nvme0n1/nvme0n1p2"
)
VIRTUAL_DEVICE_PATH: Final = (
    "/sys/devices/LNXSYSTM:00/LNXSYBUS:00/ACPI0004:00/MSFT1000:00/fd1d2cbd/host0"
    "/target0:0:0/0:0:0:3/block/sdd"
)
_ESCAPED: Final = {" ": "\\040", "\t": "\\011", "\n": "\\012", "\\": "\\134"}


def escape_mount_field(text: str) -> str:
    """``text`` the way the kernel writes a path into mountinfo (``mangle``: octal escapes)."""
    return "".join(_ESCAPED.get(char, char) for char in text)


def mount_line(
    mount_point: str,
    file_system: str,
    *,
    device: str = "8:1",
    source: str = "/dev/sda1",
    root: str = "/",
    optional: str = "shared:1",
    mount_id: int = 30,
) -> str:
    """One ``/proc/self/mountinfo`` line in the proc(5) shape (mount point and root escaped)."""
    fields = [
        str(mount_id),
        "1",
        device,
        escape_mount_field(root),
        escape_mount_field(mount_point),
        "rw,relatime",
        *([optional] if optional else []),
        "-",
        file_system,
        escape_mount_field(source),
        "rw",
    ]
    return " ".join(fields)


class FakeMounts:
    """A fixed mount table and fixed sysfs links in place of the kernel's (the volume seam)."""

    def __init__(
        self,
        lines: Iterable[str] | bytes,
        devices: Mapping[str, str] | None = None,
        *,
        unreadable: OSError | None = None,
    ) -> None:
        """``lines`` are mountinfo lines (or the raw table); ``devices`` maps a sysfs link such as
        ``/sys/dev/block/8:1`` to its resolved target; ``unreadable`` is raised on every read."""
        self.table = lines if isinstance(lines, bytes) else "\n".join(lines).encode("utf-8") + b"\n"
        self.devices = dict(devices or {})
        self.unreadable = unreadable
        self.links_asked: list[str] = []

    def read_mount_table(self) -> bytes:
        """The fixed table (or the configured error)."""
        if self.unreadable is not None:
            raise self.unreadable
        return self.table

    def resolve_device_link(self, link: str) -> str | None:
        """The configured target of ``link``; None for a link that does not exist."""
        self.links_asked.append(link)
        return self.devices.get(link)


def local_disk_mounts(
    data_dir: Path,
    file_system: str = "ext4",
    *,
    device_path: str | None = NVME_DEVICE_PATH,
    device: str = "259:2",
    source: str = "/dev/nvme0n1p2",
) -> FakeMounts:
    """A container-like table: the root is an overlay, ``data_dir`` a mount of ``file_system`` on
    the block device ``device`` (its sysfs path ``device_path``, None for no sysfs entry)."""
    lines = [
        mount_line("/", "overlay", device="0:84", source="overlay", mount_id=446),
        mount_line(str(data_dir), file_system, device=device, source=source, mount_id=456),
    ]
    devices = {} if device_path is None else {f"/sys/dev/block/{device}": device_path}
    return FakeMounts(lines, devices)


class ProcessHandle:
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

    def wait(self) -> None:
        """Block until the process has ended, but no longer than ``timeout_s()``."""
        if not self.has_exited(int(timeout_s() * MS_PER_S)):
            message = f"process {self.pid} was still running after {timeout_s()} s"
            raise TimeoutError(message)

    def close(self) -> None:
        """Close the pidfd; calling it again does nothing."""
        if self._pidfd is not None:
            os.close(self._pidfd)
            self._pidfd = None


def terminate_and_wait(pid: int) -> None:
    """SIGKILL ``pid`` and block (at most ``timeout_s()``) until it has ended."""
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

    ``readline()`` on a pipe never returns while a wedged child keeps the pipe open and silent. A
    queue read can time out.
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

    def read_line(self, *, protocol_timeout_s: float | None = None) -> str:
        """Read one protocol line; an explicit wait never extends process/pipe retirement."""
        if protocol_timeout_s is not None and (
            type(protocol_timeout_s) not in (int, float)
            or not math.isfinite(protocol_timeout_s)
            or protocol_timeout_s <= 0
        ):
            raise ValueError("protocol_timeout_s must be finite and positive")
        try:
            line = self._stdout.next_line(
                timeout_s() if protocol_timeout_s is None else protocol_timeout_s
            )
        except TimeoutError:
            message = (
                "child printed nothing within "
                f"{timeout_s() if protocol_timeout_s is None else protocol_timeout_s} s; "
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
        """SIGKILL the real interpreter (no cleanup runs in it), wait for it, then reap it."""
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

        The real interpreter (the pid it reported) is stopped through its pidfd, then the process
        ``Popen`` started is killed if it is still there and reaped. Only once nothing holds the
        pipes any more do the reader threads end, and only then is it safe to close the streams:
        ``close()`` would block behind a reader still in ``readline()``.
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


def spawn(argv: list[str], *, close_fds: bool = True) -> Child:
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


def start_child(mode: str, data_dir: Path) -> Child:
    """Start ``child_writer.py MODE DATA_DIR`` in an isolated interpreter (``-I``)."""
    return spawn([sys.executable, "-I", str(CHILD_SCRIPT), mode, str(data_dir)])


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
