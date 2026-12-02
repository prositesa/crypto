"""Ephemeral hash-pinned transport for private-Git workflow controls; never product packaging."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_FIXTURES = Path(__file__).resolve().parents[2] / "support/grok_public_workflow_candidate_fixture"
_EXPECTED: dict[str, str] = {
    "qualify.py": "97d4ffc0e02a10c97c2af5f6705a4ab22d65caa0e93be9c62ec335fe46954ec4",
    "run_with_receipt.py": "836fc8112087af5232e0b485f468c4e3b31bbf9e465b9e753ed3df5351153390",
    "test_grok_public_input_workflow.py": (
        "0cde84dbc0168c0aec3c28499704d9608fefa5e9d67efc01724a5f73dcb18f52"
    ),
}
_CONTROL_CASES = 243


def test_grok_public_workflow_private_git_receipt_boundary(tmp_path: Path) -> None:
    """Copy only explicit public fixtures; the child uses local stubs and private Git."""
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    targets = {
        "qualify.py": candidate / "after/qualify.py",
        "run_with_receipt.py": candidate / "after/run_with_receipt.py",
        "test_grok_public_input_workflow.py": candidate
        / "direct-controls/test_grok_public_input_workflow.py",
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
            str(targets["test_grok_public_input_workflow.py"]),
        ],
        cwd=candidate,
        env=environment,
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
