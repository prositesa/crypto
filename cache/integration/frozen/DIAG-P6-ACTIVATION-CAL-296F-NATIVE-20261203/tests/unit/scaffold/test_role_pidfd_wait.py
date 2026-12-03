"""Real child/pidfd controls for the existing Role subreaper's bounded wait."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_ROOT = Path(__file__).resolve().parents[3]
_PROBE = r"""
import os
import select
import signal
import sys

sys.path.insert(0, sys.argv[1])
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

mode = sys.argv[2]
owner = control._RoleChildren()
timer = -1
cleanup = -1
wake_read, wake_write = os.pipe2(os.O_CLOEXEC)
child = os.fork()
if child == 0:
    os.close(wake_write)
    data = os.read(wake_read, 1)
    os.close(wake_read)
    os._exit(0 if data == b"x" else 7)
os.close(wake_read)

original_select = control.select.select
original_close = os.close
observations = []

def observed(readers, writers, errors, timeout=None):
    if timer in readers and len(readers) > 1:
        held = tuple(fd for fd in readers if fd != timer)
        assert held
        assert all(os.readlink(f"/proc/self/fd/{fd}") == "anon_inode:[pidfd]" for fd in held)
        observations.append((held, timeout))
        if mode == "exit":
            assert os.write(wake_write, b"x") == 1
    return original_select(readers, writers, errors, timeout)

def close_once(fd):
    if mode == "cleanup_error" and observations and fd in observations[0][0]:
        original_close(fd)
        raise OSError(5, "injected pidfd close error")
    original_close(fd)

try:
    timer = control._timer(2 if mode != "exit" else (FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
    control.select.select = observed
    os.close = close_once
    try:
        if mode != "exit":
            try:
                owner._wait_retirement(timer)
            except BaseExceptionGroup as group:
                assert mode == "cleanup_error"
                assert len(group.exceptions) == 2
                assert isinstance(group.exceptions[0], control.ControlError)
                assert isinstance(group.exceptions[1], OSError)
            except control.ControlError as error:
                assert mode == "deadline"
                assert str(error) == "SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED"
            else:
                raise AssertionError("the real immutable timer did not refuse")
            assert os.waitpid(child, os.WNOHANG) == (0, 0)
        else:
            owner._wait_retirement(timer)
            terminal = os.waitid(os.P_PID, child, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            assert terminal is not None and terminal.si_pid == child
            assert original_select([timer], [], [], 0)[0] == []
        assert len(observations) == 1 and observations[0][1] is None
        for fd in observations[0][0]:
            try:
                os.fstat(fd)
            except OSError:
                pass
            else:
                raise AssertionError("the native pidfd was not closed")
    finally:
        control.select.select = original_select
        os.close = original_close
finally:
    try:
        cleanup = control._role_containment_timer()
        owner.retire(cleanup)
        assert not owner.enabled
        try:
            os.waitpid(child, os.WNOHANG)
        except ChildProcessError:
            pass
        else:
            raise AssertionError("the owned child was not reaped")
    finally:
        if cleanup >= 0:
            os.close(cleanup)
        if timer >= 0:
            os.close(timer)
        os.close(wake_write)
"""


@pytest.mark.parametrize("mode", ["exit", "deadline", "cleanup_error"])
def test_role_wait_uses_native_pidfd_and_original_timer(tmp_path: Path, mode: str) -> None:
    del tmp_path  # This control does not use filesystem state or mount anything.
    compile(_PROBE, "<role-owned-pidfd-wait>", "exec")
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _PROBE, str(_ROOT), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        pytest.fail("native pidfd wait did not terminate")
    assert process.returncode == 0, stdout + stderr
