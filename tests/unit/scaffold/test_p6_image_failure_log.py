"""A failing owned CLI must retain its actual public output for diagnosis."""

from __future__ import annotations

import sys
from pathlib import Path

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
timer = control._timer((FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
owner = control._RoleChildren()
daemon = None
daemon_code = ("import signal,sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); "
               "print('API listen on test', flush=True); signal.pause()")
try:
    daemon = probe._Daemon(timer, Path(sys.executable), ('-c', daemon_code),
                           {'PATH': '/usr/bin:/bin'})
    daemon.ready()
    child_code = "import sys; print('PUBLIC-COMMAND-FAILED', flush=True); sys.exit(7)"
    try:
        daemon.command(Path(sys.executable), ('-c', child_code), {'PATH': '/usr/bin:/bin'})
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
        os.close(timer)
"""
compile(_PROGRAM, "<p6-image-failure-log>", "exec")


def test_failed_owned_cli_preserves_its_public_output() -> None:
    completed = run_owned(
        [sys.executable, "-I", "-c", _PROGRAM, str(_ROOT)],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 0, completed.stderr
