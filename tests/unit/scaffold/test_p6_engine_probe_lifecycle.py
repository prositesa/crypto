"""Real x86 child, pidfd, deadline and pipe controls; no Docker or namespace changes."""

from __future__ import annotations

import errno
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import pytest
from scripts import linux_p6_capabilities as capabilities

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_ROOT = Path(__file__).resolve().parents[3]
_PROGRAM = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_engine_probe as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
mode = sys.argv[2]
timer = control._timer(1 if mode == 'timeout' else (FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
owner = control._RoleChildren()
daemon = None
daemon_code = ("import signal,sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); "
               "print('API listen on test', flush=True); signal.pause()")
try:
    daemon = probe._Daemon(timer, Path(sys.executable), ('-c', daemon_code),
                           {'PATH': '/usr/bin:/bin'})
    daemon.ready()
    child_code = ('import signal; signal.pause()' if mode == 'timeout' else
                  ('raise SystemExit(5)' if mode == 'failure' else "print('ok')"))
    try:
        output = daemon.command(Path(sys.executable), ('-c', child_code), {'PATH': '/usr/bin:/bin'})
    except probe.ProbeError:
        assert mode in ('timeout', 'failure')
    else:
        assert mode == 'complete' and output == b'ok\n'
    if mode != 'timeout':
        daemon.stop()
finally:
    cleanup = control._role_containment_timer()
    try:
        owner.retire(cleanup)
    finally:
        os.close(cleanup)
        if daemon is not None:
            daemon.close()
        os.close(timer)
try:
    os.waitpid(-1, os.WNOHANG)
except ChildProcessError:
    pass
else:
    raise AssertionError('owned child remains')
"""
compile(_PROGRAM, "<p6-engine-owner-control>", "exec")


@pytest.mark.parametrize("mode", ["complete", "failure", "timeout"])
def test_real_owned_daemon_and_client_retire(mode: str) -> None:
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _PROGRAM, str(_ROOT), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise
    assert process.returncode == 0, (stdout, stderr)


def test_unwritable_parent_refuses_cgroup_before_any_child(tmp_path: Path) -> None:
    assert os.geteuid() != 0  # The normal Linux control user cannot bypass mode bits.
    parent = tmp_path / "delegated"
    parent.mkdir(mode=0o500)
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        result = capabilities._mkdir_engine_cgroup(fd, "p6-engine-" + "a" * 32)
        assert result == {"status": "REFUSED", "errno": errno.EACCES}
        assert list(parent.iterdir()) == []
    finally:
        os.close(fd)
        parent.chmod(0o700)
