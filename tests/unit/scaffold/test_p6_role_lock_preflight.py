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
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            capture_output=True,
            text=True,
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            check=True,
        )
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
