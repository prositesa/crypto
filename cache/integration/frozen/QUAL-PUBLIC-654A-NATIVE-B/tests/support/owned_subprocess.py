"""Bounded Linux test commands with actual session custody and private captures.

The unreaped Popen leader reserves its SID until cleanup ends. Membership comes
from the kernel, and signals target held pidfds, including children that create
another process group inside that session. Deliberately detached sessions belong
to their own fixture owners. Permission/refusal errors are never treated as exit.
"""

from __future__ import annotations

import array
import contextlib
import ctypes
import json
import math
import os
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Condition, Lock
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence
    from typing import BinaryIO

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
HANDOFF_TICK_S = 0.001
TIMER_BYTES = 8
# Shared by executable fixture peers and the real critical-signal control. The
# notification callback takes no mutex; a separate wakeup fd prevents lost wakeups.
SIGNAL_NOTIFICATION = """stopped=False
def notify(_number,_frame):
    global stopped
    stopped=True
"""
NONLEADER = """import os,sys
pid=os.fork()
if pid == 0:
    os.execvpe(sys.argv[1],sys.argv[1:],os.environ)
_,status=os.waitpid(pid,0)
raise SystemExit(os.waitstatus_to_exitcode(status))
"""


@contextlib.contextmanager
def _timer(seconds: float, *, interval: float = 0.0) -> Iterator[int]:
    """One relative kernel timer bounds the whole set, without reading a clock."""
    descriptor = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime(descriptor, initial=seconds, interval=interval)
        yield descriptor
    finally:
        os.close(descriptor)


def _ready(descriptor: int) -> bool:
    poller = select.poll()
    poller.register(descriptor, select.POLLIN)
    events = poller.poll(0)
    if any(event & (select.POLLNVAL | select.POLLERR) for _descriptor, event in events):
        raise OSError("owned process/timer descriptor refused")
    return bool(events)


def _wait_ready(descriptors: Sequence[int], timer: int) -> bool:
    # Same exit-readiness contract as linux_gate._wait_gone, retaining the already
    # bound pidfds rather than reopening numeric PIDs after signalling them.
    pending = set(descriptors)
    poller = select.poll()
    poller.register(timer, select.POLLIN)
    for descriptor in pending:
        poller.register(descriptor, select.POLLIN)
    while pending:
        events = poller.poll()
        for descriptor, event in events:
            if event & (select.POLLNVAL | select.POLLERR):
                raise OSError("owned process/timer descriptor refused")
            if descriptor in pending:
                pending.remove(descriptor)
                poller.unregister(descriptor)
        if pending and any(descriptor == timer for descriptor, _event in events):
            return False
    return True


@contextlib.contextmanager
def _session_handles(sid: int) -> Iterator[list[int]]:
    handles: list[int] = []
    try:
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            descriptor = -1
            try:
                if os.getsid(pid) != sid:
                    continue
                descriptor = os.pidfd_open(pid)
            except ProcessLookupError:
                continue
            try:
                # The original leader is still unreaped: its SID cannot be
                # recycled, and an unrelated process cannot join this session.
                if os.getsid(pid) == sid and not _ready(descriptor):
                    handles.append(descriptor)
                    descriptor = -1
            except ProcessLookupError:
                pass
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
        yield handles
    finally:
        for descriptor in handles:
            os.close(descriptor)


def _cleanup_session(sid: int) -> None:
    for signum in (signal.SIGTERM, signal.SIGKILL):
        with _timer(WAIT_S) as timer:
            while not _ready(timer):
                with _session_handles(sid) as handles:
                    if not handles:
                        return
                    for descriptor in handles:
                        with contextlib.suppress(ProcessLookupError):
                            signal.pidfd_send_signal(descriptor, signum)
                    if not _wait_ready(handles, timer):
                        break
    with _session_handles(sid) as handles:
        if handles:
            raise RuntimeError(
                f"owned session {sid} did not retire within functional cleanup waits"
            )


def _await_handoff(sid: int) -> bool:
    """Wait for actual detach/exit, with one deadline and a blocking relative tick."""
    with _timer(WAIT_S) as deadline, _timer(HANDOFF_TICK_S, interval=HANDOFF_TICK_S) as tick:
        poller = select.poll()
        poller.register(deadline, select.POLLIN)
        poller.register(tick, select.POLLIN)
        while not _ready(deadline):
            with _session_handles(sid) as handles:
                if not handles:
                    return not _ready(deadline)
            for descriptor, event in poller.poll():
                if event & (select.POLLNVAL | select.POLLERR):
                    raise OSError("owned handoff timer refused")
                if descriptor == deadline:
                    return False
                os.read(tick, TIMER_BYTES)
    return False


def _force_initial_group(process: subprocess.Popen[bytes] | _RemoteProcess) -> None:
    # Only an error fallback. Popen's original leader remains unreaped here, so
    # its initial process group is still owned; refusal is propagated afterwards.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def run_owned(  # noqa: PLR0913 -- Preserve the existing command API while adding optional actual custody.
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    timeout_s: float = WAIT_S,
    encoding: str = "utf-8",
    as_session_leader: bool = True,
    wait_for_handoff: bool = False,
    owner: DescendantOwner | None = None,
) -> subprocess.CompletedProcess[str]:
    """Capture a command, clean its own session, then return or raise TimeoutExpired.

    ``as_session_leader=False`` preserves tests of a command's genuine nonleader
    refusal: a tiny directly waited child runs inside this helper's owned SID.
    The result/exception always reports the original command, never that wrapper.
    Explicit async launch requests may wait for actual SID transfer/child exit
    before normal cleanup. Failure to transfer is a failing, cleaned-up timeout.
    """
    if not command or not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("a nonempty command and finite positive test timeout are required")
    original = list(command)
    argv = original if as_session_leader else [sys.executable, "-I", "-c", NONLEADER, *original]
    # POSIX exec accepts bytes. Encode explicitly rather than using the parent's
    # ASCII fsencode under leg A; this preserves its locale/flags and originalargv.
    encoded_argv = [argument.encode("utf-8") for argument in argv]
    encoded_env = (
        None
        if env is None
        else {key.encode("utf-8"): value.encode("utf-8") for key, value in env.items()}
    )
    encoded_cwd = None if cwd is None else str(cwd).encode("utf-8")
    with tempfile.TemporaryFile(mode="w+b") as output, tempfile.TemporaryFile(mode="w+b") as errors:
        process = (subprocess.Popen if owner is None else owner.popen)(
            encoded_argv,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=errors,
            cwd=encoded_cwd,
            env=encoded_env,
            start_new_session=True,
        )
        try:
            leader = os.pidfd_open(process.pid)
        except BaseException:
            _force_initial_group(process)
            process.wait(timeout=WAIT_S)
            raise
        try:
            timeout: float | None = None
            phase = "terminal wait"
            try:
                with _timer(timeout_s) as timer:
                    ended = _wait_ready([leader], timer)
                if not ended:
                    timeout = timeout_s
                elif wait_for_handoff and not _await_handoff(process.pid):
                    timeout = WAIT_S
                    phase = "session handoff"
            finally:
                try:
                    _cleanup_session(process.pid)
                except BaseException:
                    _force_initial_group(process)
                    raise
                finally:
                    process.wait(timeout=WAIT_S)
        finally:
            os.close(leader)
        output.seek(0)
        errors.seek(0)
        stdout_bytes = output.read()
        stderr_bytes = errors.read()
    if timeout is not None:
        error = subprocess.TimeoutExpired(
            original, timeout, output=stdout_bytes, stderr=stderr_bytes
        )
        error.add_note(f"owned process {phase} exceeded its bound; own-session cleanup completed")
        raise error
    assert process.returncode is not None
    return subprocess.CompletedProcess(
        original, process.returncode, stdout_bytes.decode(encoding), stderr_bytes.decode(encoding)
    )


_OWNER_BOOTSTRAP = """import runpy,sys
sys.path.insert(0,sys.argv.pop(1))
runpy.run_module('tests.support.owned_subprocess',run_name='__main__')
"""
_MESSAGE_BYTES = 1024 * 1024
_MAX_MESSAGE_FDS = 256
_PR_SET_CHILD_SUBREAPER = 36


def _send(channel: socket.socket, row: dict[str, object], fds: Sequence[int] = ()) -> None:
    ancillary = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", fds))] if fds else []
    data = json.dumps(row).encode("utf-8")
    if channel.sendmsg([data], ancillary) != len(data):
        raise OSError("private owner control message was truncated")


def _receive(channel: socket.socket) -> tuple[dict[str, object] | None, list[int]]:
    fds: list[int] = []
    with contextlib.ExitStack() as cleanup:
        data, ancillary, flags, _address = channel.recvmsg(
            _MESSAGE_BYTES,
            socket.CMSG_SPACE(_MAX_MESSAGE_FDS * array.array("i").itemsize),
            socket.MSG_CMSG_CLOEXEC,
        )
        for level, kind, raw in ancillary:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                received = array.array("i")
                received.frombytes(raw)
                fds.extend(received)
                for fd in received:
                    cleanup.callback(os.close, fd)
        if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
            raise ValueError("private owner control or native descriptors were truncated")
        row = None if not data else json.loads(data)
        if row is not None and not isinstance(row, dict):
            raise ValueError("private owner control requires an object")
        cleanup.pop_all()  # Transfer actual fd ownership to the receiver.
    return row, fds


class _RemoteProcess:
    def __init__(self, owner: DescendantOwner, pid: int) -> None:
        self.owner = owner
        self.pid = pid
        self.returncode: int | None = None

    def wait(self, timeout: float | None = None) -> int:
        bound = WAIT_S if timeout is None else timeout
        if not math.isfinite(bound) or bound <= 0:
            raise ValueError("a finite positive root wait is required")
        if self.returncode is None:
            try:
                row, fds = self.owner._request({"op": "wait", "pid": self.pid, "timeout": bound})
                assert not fds
                self.returncode = int(str(row["returncode"]))
            finally:
                # run_owned explicitly waits only after its SID cleanup ends.
                with self.owner.condition:
                    self.owner.active.remove(self.pid)
                    self.owner.condition.notify_all()
        return self.returncode


@contextlib.contextmanager
def _owner_captures() -> Iterator[tuple[BinaryIO, BinaryIO]]:
    with tempfile.TemporaryFile(mode="w+b") as output, tempfile.TemporaryFile(mode="w+b") as errors:
        yield output, errors


@contextlib.contextmanager
def _setup_resources() -> Iterator[contextlib.ExitStack]:
    """Close every acquired resource on setup refusal, retaining both errors."""
    resources = contextlib.ExitStack()
    try:
        yield resources
    except BaseException as original:
        try:
            resources.close()
        except BaseException as cleanup:  # noqa: BLE001 -- Preserve setup and cleanup errors together.
            raise BaseExceptionGroup(
                "resource setup and cleanup failed", [original, cleanup]
            ) from None
        raise
    else:
        resources.pop_all()  # Successful owner now controls normal lifetime.


class DescendantOwner:
    """Private subreaper established before launch; never changes pytest ancestry.

    The broker is the actual Popen parent. Its root remains unreaped until the
    caller explicitly waits after SID cleanup; orphaned setsid descendants stay
    its children even before a worker can send an ownership datagram.
    """

    def __init__(self) -> None:
        self.condition = Condition()
        self.active: set[int] = set()
        self.inflight = 0
        self.closing = False
        self.lock = Lock()
        self.closed = False
        self.resources = contextlib.ExitStack()
        with _setup_resources() as setup:
            setup.callback(self.resources.close)
            self.output, self.errors = self.resources.enter_context(_owner_captures())
            self.channel, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            setup.callback(self.channel.close)
            setup.callback(child.close)
            self.channel.settimeout(WAIT_S)
            try:
                self.process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I",
                        "-X",
                        "utf8",
                        "-c",
                        _OWNER_BOOTSTRAP,
                        str(Path(__file__).resolve().parents[2]),
                        str(child.fileno()),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=self.output,
                    stderr=self.errors,
                    pass_fds=(child.fileno(),),
                    start_new_session=True,
                )
                try:
                    self.descriptor = os.pidfd_open(self.process.pid)
                except BaseException:
                    # No launch operation is possible before READY. The directly
                    # retained Popen child can safely be killed/reaped on setup failure.
                    self.process.kill()
                    self.process.wait(timeout=WAIT_S)
                    raise
            except BaseException:
                self.channel.close()
                self.resources.close()
                raise
            finally:
                child.close()
            try:
                row, fds = _receive(self.channel)
                try:
                    assert row == {"ready": True}
                    assert not fds
                finally:
                    for fd in fds:
                        os.close(fd)
            except BaseException as original:
                try:
                    self.abort()
                except BaseException as cleanup:  # noqa: BLE001 -- Preserve setup and cleanup refusals together.
                    raise BaseExceptionGroup(
                        "owner setup and cleanup failed", [original, cleanup]
                    ) from None
                raise

    def _request(
        self, request: dict[str, object], fds: Sequence[int] = ()
    ) -> tuple[dict[str, object], list[int]]:
        with self.lock:
            if self.closed:
                raise RuntimeError("private descendant owner is closed")
            _send(self.channel, request, fds)
            while True:
                row, received = _receive(self.channel)
                if row is None:
                    raise RuntimeError("private descendant owner closed before its result")
                if received and request["op"] != "snapshot":
                    for fd in received:
                        os.close(fd)
                    raise ValueError("unexpected native descriptors in private owner reply")
                if "phase" in row:
                    assert not received
                    assert row["phase"] in {"TERM", "KILL"}
                    continue  # Each actual cleanup phase has one FUNCTIONAL wait.
                if "error" in row:
                    for fd in received:
                        os.close(fd)
                    raise RuntimeError(str(row["error"]))
                return row, received

    def popen(
        self,
        command: Sequence[bytes],
        *,
        stdin: int,
        stdout: BinaryIO,
        stderr: BinaryIO,
        cwd: bytes | None,
        env: Mapping[bytes, bytes] | None,
        start_new_session: bool,
    ) -> _RemoteProcess:
        assert stdin == subprocess.DEVNULL
        assert start_new_session
        with self.condition:
            if self.closing or self.closed:
                raise RuntimeError("private descendant owner is closing")
            self.inflight += 1
        try:
            row, fds = self._request(
                {
                    "op": "spawn",
                    "argv": [argument.decode("utf-8") for argument in command],
                    "cwd": None if cwd is None else cwd.decode("utf-8"),
                    "env": (
                        None
                        if env is None
                        else {
                            key.decode("utf-8"): value.decode("utf-8") for key, value in env.items()
                        }
                    ),
                },
                [stdout.fileno(), stderr.fileno()],
            )
            assert not fds
            pid = int(str(row["pid"]))
            with self.condition:
                self.active.add(pid)
        except BaseException as original:
            # No root was delivered to the caller, so no caller retains its SID.
            # Closing the private channel also covers cancellation after actual
            # Popen succeeded but before the parent received the spawn reply.
            try:
                self.abort()
            except BaseException as cleanup:  # noqa: BLE001 -- Cancellation cannot hide cleanup failure.
                raise BaseExceptionGroup(
                    "spawn and owner cleanup failed", [original, cleanup]
                ) from None
            raise
        finally:
            with self.condition:
                self.inflight -= 1
                self.condition.notify_all()
        return _RemoteProcess(self, pid)

    def handles(self) -> list[int]:
        """Snapshot actual direct/adopted children as native fds, not PID claims."""
        _row, fds = self._request({"op": "snapshot"})
        return fds

    def stop(self) -> None:
        if not self.closed:
            _row, fds = self._request({"op": "stop"})
            assert not fds

    def _join(self) -> None:
        # EOF can begin either of the broker's two real cleanup phases. Retain
        # its native fd and Popen parent custody until both bounded phases end.
        for _phase in ("TERM", "KILL"):
            with _timer(WAIT_S) as timer:
                if _wait_ready([self.descriptor], timer):
                    break
        else:
            raise RuntimeError("private owner did not finish bounded descendant cleanup")
        code = self.process.wait(timeout=WAIT_S)
        if code:
            self.errors.seek(0)
            raise RuntimeError(self.errors.read().decode("utf-8", errors="replace"))

    def abort(self) -> None:
        """EOF cleanup when no caller still retains a root's SID contract."""
        with self.condition:
            if self.active:
                raise RuntimeError("cannot abandon an active caller's unreaped session root")
            self.closing = True
        if self.closed:
            return
        self.channel.close()
        try:
            self._join()
        finally:
            if _ready(self.descriptor):
                self.closed = True
                os.close(self.descriptor)
                self.resources.close()

    def _await_callers(self) -> None:
        with self.condition:
            if not self.condition.wait_for(lambda: not self.active and not self.inflight, WAIT_S):
                raise RuntimeError("active request did not release its retained session root")

    def _await_spawns(self) -> None:
        with self.condition:
            if not self.condition.wait_for(lambda: not self.inflight, WAIT_S):
                raise RuntimeError("admitted spawn did not finish its bounded handshake")

    def close(self) -> None:
        if self.closed:
            return
        with self.condition:
            self.closing = True
        try:
            self._await_spawns()
            self.stop()
            self._await_callers()
            _row, fds = self._request({"op": "close"})
            assert not fds
        except BaseException as original:
            try:
                self.abort()
            except BaseException as cleanup:  # noqa: BLE001 -- Report original close and cleanup failure.
                raise BaseExceptionGroup(
                    "owner close and cleanup failed", [original, cleanup]
                ) from None
            raise
        else:
            self.abort()


@contextlib.contextmanager
def _direct_children() -> Iterator[dict[int, int]]:
    """Discover candidates in procfs; only the kernel admits an actual child."""
    handles: dict[int, int] = {}
    try:
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                # Discovery includes unrelated/vanished processes. ECHILD
                # rejects that candidate, not an already-owned child. Other
                # errors, including permission refusal, remain failures.
                continue
            # A live child returns None. The single-threaded broker has default
            # SIGCHLD and no concurrent reaper; WNOWAIT also reserves an exited
            # child. Its PID therefore cannot recycle before this native bind.
            handles[pid] = os.pidfd_open(pid)
        yield handles
    finally:
        for fd in handles.values():
            os.close(fd)


def _drain_children(
    roots: dict[int, tuple[subprocess.Popen[bytes], int]],
    *,
    abandon: bool,
    channel: socket.socket | None = None,
) -> None:
    exited_roots: set[int] = set()
    for signum, phase in ((signal.SIGTERM, "TERM"), (signal.SIGKILL, "KILL")):
        if channel is not None:
            _send(channel, {"phase": phase})
        with _timer(WAIT_S) as timer:
            while not _ready(timer):
                with _direct_children() as children:
                    live = [fd for fd in children.values() if not _ready(fd)]
                    for fd in live:
                        with contextlib.suppress(ProcessLookupError):
                            signal.pidfd_send_signal(fd, signum)
                    if not _wait_ready(live, timer):
                        break
                    reaped = 0
                    newly_exited = False
                    for pid, fd in children.items():
                        if not _ready(fd):
                            continue
                        if pid in roots and not abandon:
                            if pid not in exited_roots:
                                exited_roots.add(pid)
                                newly_exited = True
                            continue
                        if pid in roots:
                            process, retained = roots.pop(pid)
                            process.wait(timeout=WAIT_S)
                            os.close(retained)
                        else:
                            os.waitpid(pid, 0)
                        reaped += 1
                    # A retained root can fork after discovery then exit before
                    # the readiness check. Observe its new exit with one fresh
                    # census before concluding that no adopted child is live.
                    # Retained zombies cannot fork and still reserve their SID.
                    if not live and not reaped and not newly_exited:
                        return
    raise RuntimeError("private owner's real children did not retire within cleanup waits")


def _spawn_root(
    row: dict[str, object],
    fds: list[int],
    roots: dict[int, tuple[subprocess.Popen[bytes], int]],
    channel: socket.socket,
) -> None:
    assert len(fds) == 2
    argv = row["argv"]
    env = row["env"]
    assert isinstance(argv, list)
    assert env is None or isinstance(env, dict)
    process = subprocess.Popen(
        [str(arg).encode("utf-8") for arg in argv],
        cwd=None if row["cwd"] is None else str(row["cwd"]).encode("utf-8"),
        env=(
            None
            if env is None
            else {str(k).encode("utf-8"): str(v).encode("utf-8") for k, v in env.items()}
        ),
        stdin=subprocess.DEVNULL,
        stdout=fds[0],
        stderr=fds[1],
        start_new_session=True,
    )
    roots[process.pid] = (process, os.pidfd_open(process.pid))
    _send(channel, {"pid": process.pid})


def _owner_dispatch(
    row: dict[str, object],
    fds: list[int],
    roots: dict[int, tuple[subprocess.Popen[bytes], int]],
    channel: socket.socket,
) -> bool:
    operation = row["op"]
    if operation == "spawn":
        _spawn_root(row, fds, roots, channel)
    elif operation == "wait":
        pid = int(str(row["pid"]))
        process, native = roots[pid]
        with _timer(float(str(row["timeout"]))) as timer:
            if not _wait_ready([native], timer):
                raise RuntimeError("remote root wait exceeded its functional bound")
        code = process.wait(timeout=WAIT_S)
        os.close(native)
        del roots[pid]
        _send(channel, {"returncode": code})
    elif operation == "snapshot":
        with _direct_children() as children:
            _send(channel, {"children": len(children)}, list(children.values()))
    elif operation in {"stop", "close"}:
        if operation == "close" and roots:
            raise RuntimeError("cannot reap a retained caller's session root")
        _drain_children(roots, abandon=False, channel=channel)
        _send(channel, {"remaining": 0})
        return operation == "close"
    else:
        raise ValueError("unknown private owner operation")
    return False


def _owner_main(descriptor: int) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    library.prctl.argtypes = [ctypes.c_int, *([ctypes.c_ulong] * 4)]
    library.prctl.restype = ctypes.c_int
    if library.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    roots: dict[int, tuple[subprocess.Popen[bytes], int]] = {}
    with socket.socket(fileno=descriptor) as channel:
        try:
            _send(channel, {"ready": True})
            while True:
                row, fds = _receive(channel)
                try:
                    if row is None:
                        break
                    if _owner_dispatch(row, fds, roots, channel):
                        break
                finally:
                    for fd in fds:
                        os.close(fd)
        except BaseException as original:
            try:
                _drain_children(roots, abandon=True)
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve the actual broker and cleanup failures.
                raise BaseExceptionGroup(
                    "owner operation and cleanup failed", [original, cleanup]
                ) from None
            raise
        else:
            _drain_children(roots, abandon=True)


if __name__ == "__main__":
    _owner_main(int(sys.argv[-1]))
