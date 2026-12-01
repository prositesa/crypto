"""Native ownership controls for the P6 capability probe's child lifetime."""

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
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_capabilities as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

mode = sys.argv[2]
path = Path(sys.argv[3])
identity_stat = path.lstat()
identity = (identity_stat.st_dev, identity_stat.st_ino)
child_read, child_write = os.pipe2(os.O_CLOEXEC)
timer = control._timer(1 if mode == "timeout" else (FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
signals = SimpleNamespace(retiring=False)
opened = []
original_pidfd_open = os.pidfd_open

def pidfd_open(pid, *args):
    fd = original_pidfd_open(pid, *args)
    opened.append((pid, fd))
    return fd

os.pidfd_open = pidfd_open

def fixture(_path, _identity):
    os.write(child_write, str(os.getpid()).encode("ascii"))
    if mode == "exception":
        raise RuntimeError("fixture child failure")
    if mode == "oversize":
        return {"fixture": "x" * (probe._PIPE_LIMIT + 1)}
    if mode == "timeout":
        signal.pause()
        raise AssertionError("timed child unexpectedly resumed")
    return {"fixture": "complete"}

probe._child = fixture
before = set(os.listdir("/proc/self/fd"))
try:
    try:
        result = probe._run_owned(control, timer, signals, path, identity)
    except RuntimeError as error:
        assert mode != "complete", repr(error)
        if mode == "timeout":
            assert "deadline" in str(error)
        else:
            assert "child" in str(error)
    else:
        assert mode == "complete" and result == {"fixture": "complete"}

    assert signals.retiring
    assert set(os.listdir("/proc/self/fd")) == before
    os.close(child_write)
    child_write = -1
    child_pid = int(os.read(child_read, 32))
    assert any(pid == child_pid for pid, _fd in opened), opened
    try:
        os.waitpid(child_pid, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise AssertionError("owned child was not reaped")
    try:
        fd = original_pidfd_open(child_pid)
    except ProcessLookupError:
        pass
    else:
        os.close(fd)
        raise AssertionError("owned child remains in the process table")
    if mode == "timeout":
        assert timer in select.select([timer], [], [], 0)[0]
    assert path.is_dir() and (path.lstat().st_dev, path.lstat().st_ino) == identity
finally:
    os.close(timer)
    os.close(child_read)
    if child_write >= 0:
        os.close(child_write)
"""


@pytest.mark.parametrize("mode", ["complete", "exception", "oversize", "timeout"])
def test_owned_native_child_pipe_pidfd_and_retirement(tmp_path: Path, mode: str) -> None:
    # _RoleChildren requires a single-threaded process with no pre-existing children.
    compile(_PROBE, "<p6-owned-child-control>", "exec")
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _PROBE, str(_ROOT), mode, str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        # This session contains only this test's unreaped owner and its fixed child.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        pytest.fail("isolated child ownership control did not terminate")
    assert process.returncode == 0, stdout + stderr
