"""Bounded Linux test commands with actual session custody and private captures.

The unreaped Popen leader reserves its SID until cleanup ends. Membership comes
from the kernel, and signals target held pidfds, including children that create
another process group inside that session. Deliberately detached sessions belong
to their own fixture owners. Permission/refusal errors are never treated as exit.
"""

from __future__ import annotations

import contextlib
import math
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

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


def _force_initial_group(process: subprocess.Popen[bytes]) -> None:
    # Only an error fallback. Popen's original leader remains unreaped here, so
    # its initial process group is still owned; refusal is propagated afterwards.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def run_owned(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    timeout_s: float = WAIT_S,
    encoding: str = "utf-8",
    as_session_leader: bool = True,
    wait_for_handoff: bool = False,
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
        process = subprocess.Popen(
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
    return subprocess.CompletedProcess(
        original, process.returncode, stdout_bytes.decode(encoding), stderr_bytes.decode(encoding)
    )
