"""Hash-pinned transport for four Grok workflow controllers; never tool adoption."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_FIXTURES = (
    Path(__file__).resolve().parents[2] / "support/grok_private_tree_workflow_candidate_fixture"
)
_EXPECTED: dict[str, str] = {
    "qualify.py": "5ee08454f0cb82a041738004d1575352e7c072b0678276e216048471a1db9d96",
    "run_with_receipt.py": "635ce7ad2ad974bed956a0907785faa24ca7ea89fc74fcbea66f767a41b86530",
    "test_grok_private_tree_workflow.py": (
        "a4e25ae04ecaf21d8c8c6f8ab7908b63552d252194f756af6fa21407194fe403"
    ),
}
_CONTROL_CASES = 12


def test_grok_private_tree_workflow_private_git_receipt_boundary(tmp_path: Path) -> None:
    """Keep exact source bytes and the direct controller's sibling candidate layout."""
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    targets = {
        "qualify.py": candidate / "candidate/qualify.py",
        "run_with_receipt.py": candidate / "candidate/run_with_receipt.py",
        "test_grok_private_tree_workflow.py": candidate / "test_grok_private_tree_workflow.py",
    }
    assert set(targets) == set(_EXPECTED)
    for name, expected in _EXPECTED.items():
        source = _FIXTURES / (name + ".txt")
        assert source.is_file()
        assert not source.is_symlink()
        data = source.read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected
        target = targets[name]
        target.parent.mkdir(mode=0o700, exist_ok=True)
        with target.open("xb") as stream:
            assert stream.write(data) == len(data)
        target.chmod(0o444)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == expected
    environment = {"PATH": os.defpath}
    for name in ("PYTHONUTF8", "LANG", "LC_ALL", "TZ"):
        value = os.environ.get(name)
        if value is not None:
            environment[name] = value
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pytest",
            "-q",
            "--noconftest",
            "-p",
            "no:cacheprovider",
            str(targets["test_grok_private_tree_workflow.py"]),
        ],
        cwd=candidate,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        check=False,
    )
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert f"{_CONTROL_CASES} passed" in completed.stdout
    for name, expected in _EXPECTED.items():
        assert hashlib.sha256(targets[name].read_bytes()).hexdigest() == expected
        assert hashlib.sha256((_FIXTURES / (name + ".txt")).read_bytes()).hexdigest() == expected
