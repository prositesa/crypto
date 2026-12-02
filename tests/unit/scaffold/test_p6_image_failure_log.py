"""A failing owned CLI must retain its actual public output for diagnosis."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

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
log_fd = -1
daemon_code = ("import signal,sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); "
               "print('API listen on test', flush=True); signal.pause()")
try:
    daemon = probe._Daemon(timer, Path(sys.executable), ('-c', daemon_code),
                           {'PATH': '/usr/bin:/bin'})
    daemon.ready()
    if mode != 'default':
        log_fd = os.open(sys.argv[3], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    child_code = ("import signal; print('PUBLIC-COMMAND-FAILED', flush=True); signal.pause()"
                  if mode == 'timeout' else
                  "import sys; print('PUBLIC-COMMAND-FAILED', flush=True); sys.exit(7)")
    try:
        options = {} if log_fd < 0 else {'log_fd': log_fd}
        daemon.command(Path(sys.executable), ('-c', child_code),
                       {'PATH': '/usr/bin:/bin'}, **options)
    except probe.ProbeError as error:
        assert getattr(error, 'output', b'') == b'PUBLIC-COMMAND-FAILED\n'
    else:
        raise AssertionError('actual failing command was accepted')
finally:
    cleanup = control._role_containment_timer()
    try:
        owner.retire(cleanup)
    finally:
        os.close(cleanup)
        if daemon is not None:
            daemon.close()
        if log_fd >= 0:
            os.close(log_fd)
        os.close(timer)
if mode != 'default':
    assert Path(sys.argv[3]).read_bytes() == b'PUBLIC-COMMAND-FAILED\n'
"""
compile(_PROGRAM, "<p6-image-failure-log>", "exec")


@pytest.mark.parametrize("mode", ["default", "tee", "timeout"])
def test_failed_owned_cli_preserves_its_public_output(tmp_path: Path, mode: str) -> None:
    completed = run_owned(
        [sys.executable, "-I", "-c", _PROGRAM, str(_ROOT), mode, str(tmp_path / "public.log")],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 0, completed.stderr
