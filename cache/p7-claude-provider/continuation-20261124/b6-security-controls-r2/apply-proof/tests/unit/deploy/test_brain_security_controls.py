# ruff: noqa: INP001
"""Causal B6 security observers; ordinary Linux controls, not native composed acceptance."""

import os
import signal
import subprocess
import sys

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy import brain_security_controls as controls

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux proc OPEN controls")


def test_self_proc_open_grants_never_trigger_a_content_read() -> None:
    """A clean-env owned child changes real dumpable state; it never reads proc contents."""
    from pathlib import Path  # noqa: PLC0415 -- Actual source-only child input path.

    source = Path(__file__).resolve().parents[3]
    script = """
import ctypes,json,os,sys
sys.path[:0]=[sys.argv[1],sys.argv[1]+'/src']
from tests.unit.deploy import brain_security_controls as controls
lib=ctypes.CDLL(None,use_errno=True)
assert lib.prctl(4,1,0,0,0)==0
assert lib.prctl(3,0,0,0,0)==1
result=controls.proc_open_attempts(os.getpid())
assert all(row['opened'] is True for row in result['attempts'])
assert all(row['errno'] is None for row in result['attempts'])
assert all(row['bytes_read']==0 for row in result['attempts'])
try:
 controls.require_proc_denial(result)
except AssertionError:
 print('PUBLIC_OPEN_ONLY_CONTROL')
else:
 raise AssertionError('granted OPEN was accepted as denial')
"""
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", script, str(source)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        start_new_session=True,
    )
    timeout = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    try:
        stdout, stderr = child.communicate(timeout=timeout)
        assert child.returncode == 0, stderr.decode("utf-8")
        assert stdout.strip() == b"PUBLIC_OPEN_ONLY_CONTROL"
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=timeout)


def test_poison_name_table_covers_fixed_names_and_prefix_suffix_rules() -> None:
    names = controls.poison_names()
    assert len(names) == 34
    assert "GH_TOKEN" in names
    assert "ANTHROPIC_P7_B6_CANARY" in names
    assert "P7_B6_CANARY_API_KEY" in names
    assert "TRADER_VAULT_KEYP7_B6_CANARY" in names
    assert "http_proxy" in names
