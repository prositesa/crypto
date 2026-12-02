"""Real unprivileged oracle failure observation; no native Root/IMAGE acceptance."""

from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

ROOT = Path(__file__).resolve().parents[3]


def test_original_oracle_real_uid_refusal_reports_closed_failure_and_reaps() -> None:
    from tests.support.owned_subprocess import run_owned  # noqa: PLC0415 -- Linux process owner needed only for this genuine own-session test.

    assert os.geteuid() == 1000
    command = r"""import json,os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from scripts import linux_si9_root_control as control
assert os.geteuid() == 1000
before=set(os.listdir('/proc/self/fd'))
timer=control._timer(int(sys.argv[2]))
refusals=0
try:
    try:
        control._role_oracle(Path(sys.argv[1]),timer)
    except control.ControlError as error:
        assert error.args == ('SI9_ROOT_CONTROL_REFUSED',)
        refusals+=1
    else:
        raise AssertionError('actual nonroot oracle unexpectedly succeeded')
    control._role_active(timer)
    saved=os.dup(2)
    try:
        os.close(2)
        try:
            control._role_oracle(Path(sys.argv[1]),timer)
        except control.ControlError as error:
            assert error.args == ('SI9_ROOT_CONTROL_REFUSED',)
            refusals+=1
        else:
            raise AssertionError('diagnostic FD failure changed actual UID refusal')
    finally:
        os.dup2(saved,2)
        os.close(saved)
    control._role_active(timer)
finally:
    os.close(timer)
try:
    os.waitpid(-1,os.WNOHANG)
except ChildProcessError:
    reaped=True
else:
    reaped=False
same_fds=set(os.listdir('/proc/self/fd'))==before
assert reaped and same_fds
print(json.dumps({'actual_uid':os.geteuid(),'primary_refusals':refusals,'all_children_reaped':reaped,'FDs_retired':same_fds}))
"""
    result = run_owned(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            command,
            str(ROOT),
            str(FUNCTIONAL_JOURNAL_WAIT_MS // 1000),
        ],
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "actual_uid": 1000,
        "primary_refusals": 2,
        "all_children_reaped": True,
        "FDs_retired": True,
    }
    prefix = "SBOX_ROLE_ORACLE_DIAGNOSTIC "
    lines = result.stderr.splitlines()
    assert len(lines) == 2
    assert all(line.startswith(prefix) and len(line.encode("ascii")) <= 1024 for line in lines)
    child, parent = [json.loads(line.removeprefix(prefix)) for line in lines]
    tree = ast.parse((ROOT / "tests/unit/deploy/test_safebox_role.py").read_text(encoding="utf-8"))
    native = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_sbox_role"
    )
    uid_assertion = next(
        node
        for node in ast.walk(native)
        if isinstance(node, ast.Assert) and "geteuid" in ast.unparse(node.test)
    )
    assert child == {
        "event": "child_failure",
        "error_class": "AssertionError",
        "source": "tests/unit/deploy/test_safebox_role.py",
        "line": uid_assertion.lineno,
        "errno": None,
        "wait_status": None,
    }
    assert parent == {
        "event": "parent_failure",
        "error_class": "ControlError",
        "source": None,
        "line": None,
        "errno": None,
        "wait_status": 256,
    }
