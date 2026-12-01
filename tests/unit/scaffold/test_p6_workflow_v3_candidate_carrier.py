"""Ephemeral, hash-pinned carrier for private-Git workflow boundary controls."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_FIXTURES = Path(__file__).resolve().parents[2] / "support/p6_workflow_v3_candidate_fixture"
_EXPECTED = {
    "qualify.py": "e31befe4069c5c29c6bd80e1b793143320d9ebf3d1ed55d8cf7dd87651b0d53c",
    "run_with_receipt.py": "26590682d23929983e344128b7267cc5c6f64023b7d0e7b3db2adfa3f2dead15",
    "control_p6_native_workflow.py": (
        "57c261cd3c9168815c15b6d188f07890ee94fc30f8255ed07eba195bec276bbd"
    ),
}


def test_p6_workflow_private_git_receipt_boundary(tmp_path: Path) -> None:
    """Only public candidate bytes and an isolated local gate stub run in this fixture."""
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    for name, expected in _EXPECTED.items():
        source = _FIXTURES / (name + ".txt")
        assert source.is_file()
        assert not source.is_symlink()
        data = source.read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected
        target = candidate / name
        with target.open("xb") as stream:
            stream.write(data)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == expected
    # This local child inherits no user env, credentials or router address.
    completed = subprocess.run(
        [sys.executable, "-I", "-B", str(candidate / "control_p6_native_workflow.py")],
        cwd=candidate,
        env={"PATH": os.defpath, "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Ran 7 tests" in completed.stderr
    for name, expected in _EXPECTED.items():
        assert hashlib.sha256((candidate / name).read_bytes()).hexdigest() == expected
