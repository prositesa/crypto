"""Exact two-file D7 Linux focused receipt; not the authoritative whole R10 gate."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
import subprocess

repo = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
expected = {
    "src/trader_domain/risk_replay.py": "fc13032f0bfddbea567b208f9a35401020fd2de23390831e3af2a2c89f4641fb",
    "tests/unit/risk/test_r10_replay_context.py": "5cd1fec1b22447a9cb0c2c771d5b7cc60a6b4a85922442b6dcc3f241ea6b84bf",
}
watched = [
    *expected,
    "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_verify.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_limits.py",
    "src/trader_domain/risk_state.py",
    "src/trader_domain/risk_stats.py",
    "tests/unit/risk/family_support.py",
    "tests/unit/risk/gate_support.py",
]

def hashes():
    return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in watched}

before = hashes()
assert all(before[name] == value for name, value in expected.items()), before
program = (
    "import sys;sys.path[:0]=['/repo','/repo/src'];import pytest;"
    "raise SystemExit(pytest.main(['-q','-p','no:cacheprovider',"
    "'tests/unit/risk/test_r10_replay_context.py',"
    "'--junitxml=/evidence/replay-context-linux-42.xml']))"
)
argv = [
    "docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
    "-e", "HYPOTHESIS_PROFILE=gate", "-v", f"{repo}:/repo:ro",
    "-v", f"{evidence}:/evidence:rw", "-w", "/repo",
    "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
    "/opt/venv/bin/python", "-I", "-B", "-c", program,
]
started = datetime.now(UTC).isoformat()
result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=90, check=False)
after = hashes()
receipt = {
    "scope": "Focused pure D7 contract on pinned Linux; no full R10 acceptance or R11 persistence",
    "started_utc": started,
    "finished_utc": datetime.now(UTC).isoformat(),
    "command": argv,
    "exit_code": result.returncode,
    "hashes_before": before,
    "hashes_after": after,
    "files_unchanged": before == after,
    "stdout": result.stdout,
    "stderr": result.stderr,
}
(evidence / "replay-context-linux-42.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: receipt[key] for key in ("exit_code", "files_unchanged", "stdout", "stderr")}))
raise SystemExit(result.returncode if before == after else 2)
