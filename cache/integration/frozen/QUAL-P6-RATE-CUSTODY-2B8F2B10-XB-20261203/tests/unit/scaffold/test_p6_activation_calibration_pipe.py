"""Owned pipe, pidfd and deadline controls for activation calibration."""

import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

_ROOT = Path(__file__).resolve().parents[3]
_CHILD = r"""
import fcntl
import json
import os
import select
import signal
import sys

sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_capabilities as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

mode = sys.argv[2]
reader, writer = os.pipe2(os.O_CLOEXEC)
# Reduce capacity to make the large frame necessarily exceed the real pipe capacity.
fcntl.fcntl(writer, fcntl.F_SETPIPE_SZ, probe._PIPE_LIMIT)
capacity = fcntl.fcntl(writer, fcntl.F_GETPIPE_SZ)
raw = json.dumps({"public": "x" * (capacity * 4)}, sort_keys=True,
                 separators=(",", ":")).encode("ascii")
assert len(raw) > capacity >= probe._PIPE_LIMIT
assert len(raw) <= control.ROLE_MANIFEST_LIMIT
pid = os.fork()
if pid == 0:
    try:
        os.close(reader)
        if mode == "eof-before-exit":
            os.close(writer)
            signal.pause()
            os._exit(4)
        probe._activation_pipe_write(writer, raw, control.ROLE_MANIFEST_LIMIT)
        os.close(writer)
        os._exit(0)
    except BaseException:
        os._exit(5)

os.close(writer)
pidfd = os.pidfd_open(pid)
timer = control._timer(1 if mode == "eof-before-exit" else
                       (FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
reaped = False
try:
    if mode == "eof-before-exit":
        try:
            probe._activation_pipe_read(timer, pidfd, reader, control.ROLE_MANIFEST_LIMIT)
        except RuntimeError as error:
            assert str(error) == "activation calibration original deadline expired"
        else:
            raise AssertionError("EOF was incorrectly treated as child exit")
        assert timer in select.select([timer], [], [], 0)[0]
        assert pidfd not in select.select([pidfd], [], [], 0)[0]
        assert os.waitpid(pid, os.WNOHANG) == (0, 0)
    elif mode == "oversize-read":
        try:
            probe._activation_pipe_read(timer, pidfd, reader, probe._PIPE_LIMIT)
        except RuntimeError as error:
            assert str(error) == "activation calibration result oversize"
        else:
            raise AssertionError("oversize result accepted")
    else:
        value = probe._activation_pipe_read(timer, pidfd, reader, control.ROLE_MANIFEST_LIMIT)
        assert value == raw
        assert json.loads(value) == {"public": "x" * (capacity * 4)}
        assert pidfd in select.select([pidfd], [], [], 0)[0]
        observed = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
        assert observed is not None and observed.si_pid == pid and observed.si_status == 0
        assert os.read(reader, 1) == b""
        assert os.waitpid(pid, 0) == (pid, 0)
        reaped = True
        try:
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            pass
        else:
            raise AssertionError("child was not reaped exactly once")
finally:
    if not reaped:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.waitpid(pid, 0)
    os.close(timer)
    os.close(pidfd)
    os.close(reader)
    for fd in (timer, pidfd, reader):
        try:
            os.fstat(fd)
        except OSError as error:
            import errno
            assert error.errno == errno.EBADF
        else:
            raise AssertionError("owned descriptor remained open")
"""


@pytest.mark.parametrize("mode", ["large", "eof-before-exit", "oversize-read"])
def test_owned_activation_pipe_drain_deadline_and_retirement(mode: str) -> None:
    compile(_CHILD, "<activation-pipe-owned-child>", "exec")
    result = run_owned(
        [sys.executable, "-I", "-c", _CHILD, str(_ROOT), mode],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr


def test_activation_write_rejects_oversize_and_preserves_broken_pipe() -> None:
    # Run in an owned subprocess so SIGPIPE and descriptor lifetime remain private.
    source = r"""
import os
import sys
sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_capabilities as probe
reader, writer = os.pipe2(os.O_CLOEXEC)
try:
    try:
        probe._activation_pipe_write(writer, b"x" * 4097, 4096)
    except RuntimeError as error:
        assert str(error) == "activation calibration result oversize"
    else:
        raise AssertionError("oversize write accepted")
    original_write = os.write
    sizes = []
    def short_write(fd, data):
        sizes.append(len(data))
        return original_write(fd, data[:13])
    try:
        os.write = short_write
        payload = b"x" * 200
        probe._activation_pipe_write(writer, payload, 4096)
    finally:
        os.write = original_write
    assert len(sizes) > 1 and max(sizes) <= probe._PIPE_LIMIT
    assert os.read(reader, len(payload)) == payload
    try:
        os.write = lambda _fd, _data: 0
        try:
            probe._activation_pipe_write(writer, b"{}", 4096)
        except RuntimeError as error:
            assert str(error) == "activation calibration result write refused"
        else:
            raise AssertionError("zero-progress write accepted")
    finally:
        os.write = original_write
    os.close(reader)
    reader = -1
    try:
        probe._activation_pipe_write(writer, b"{}", 4096)
    except BrokenPipeError:
        pass
    else:
        raise AssertionError("broken pipe was hidden")
finally:
    if reader >= 0:
        os.close(reader)
    os.close(writer)
"""
    compile(source, "<activation-pipe-errors>", "exec")
    result = run_owned(
        [sys.executable, "-I", "-c", source, str(_ROOT)],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
