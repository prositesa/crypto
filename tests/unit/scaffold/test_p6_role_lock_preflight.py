"""Real Linux flock controls for the read-only P6 early availability probe."""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
from typing import TYPE_CHECKING

from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_p6_probe_reads_real_flock_and_owner_without_mutating_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gate, "ROUTER_RUNS", str(tmp_path))
    source = gate._p6_role_lock_probe_source()
    compile(source, "<p6-role-lock-probe-control>", "exec")
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME

    def probe() -> str:
        result = run_owned(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            encoding="utf-8",
            timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        )
        result.check_returncode()
        return result.stdout.strip()

    assert probe() == "ROOT-ROLE-LOCK-ABSENT"
    assert not lock_path.exists()
    record = json.dumps(
        {
            "run": "ordinary",
            "pgid": os.getpgrp(),
            "leader_start": gate.process_start(os.getpgrp()) or 1,
        }
    ).encode("ascii")
    lock_path.write_bytes(record)
    assert probe() == "ROOT-ROLE-LOCK-BUSY"
    assert lock_path.read_bytes() == record
    record = json.dumps({"run": "ordinary", "pgid": 2147483647, "leader_start": 1}).encode("ascii")
    lock_path.write_bytes(record)
    assert probe() == "ROOT-ROLE-LOCK-CLEAR"
    with lock_path.open("rb") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert probe() == "ROOT-ROLE-LOCK-BUSY"
    assert lock_path.read_bytes() == record


def _root_role_uncertain(_record: object) -> bool:
    """Child reader seam: pause after the real flock attempt, before owner IO."""
    os.write(1, b"OWNER-READER-ENTERED\n")
    if os.read(0, 1) != b"x":
        raise RuntimeError("owned reader release missing")
    return False


def test_probe_releases_real_flock_before_owner_reader_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import select  # noqa: PLC0415 -- Linux pipe readiness, no timing poll.

    monkeypatch.setattr(gate, "ROUTER_RUNS", str(tmp_path))
    monkeypatch.setattr(gate, "_root_role_uncertain", _root_role_uncertain)
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME
    lock_path.write_bytes(b"{}")
    source = gate._p6_role_lock_probe_source()
    compile(source, "<p6-lock-reader-boundary>", "exec")
    process = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-c", source],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert process.stdin is not None
        assert process.stdout is not None
        readable, _, _ = select.select([process.stdout], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert readable, "actual owner reader did not start"
        assert process.stdout.readline() == b"OWNER-READER-ENTERED\n"
        with lock_path.open("rb") as own:
            fcntl.flock(own.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.write(process.stdin.fileno(), b"x")
            output, error = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert process.returncode == 0, error
        assert output.strip() == b"ROOT-ROLE-LOCK-CLEAR"
        assert lock_path.read_bytes() == b"{}"
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
