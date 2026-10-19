"""Focused changed-file checks for the approved multiaccount R10 D2 fixture."""
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

repo = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
target = "tests/unit/risk/test_r10_gate_contracts.py"
watched = [
    target, "src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_verify.py",
    "src/trader_domain/risk_inputs.py", "src/trader_domain/risk_book.py",
    "src/trader_domain/risk_ceilings.py", "tests/unit/risk/family_support.py",
    "tests/unit/risk/gate_support.py",
]
def hashes():
    return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in watched}

before = hashes()
commands = [
    [sys.executable, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", target,
     "--junitxml=" + str(evidence / "multiaccount-final-windows.xml")],
    [sys.executable, "-I", "-m", "ruff", "check", target],
    [sys.executable, "-I", "-m", "ruff", "format", "--check", target],
    [sys.executable, "-I", "-m", "mypy", "--strict", target],
]
checks = []
started = datetime.now(UTC).isoformat()
for argv in commands:
    result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=90, check=False)
    checks.append({"command": argv, "exit_code": result.returncode,
                   "stdout": result.stdout, "stderr": result.stderr})
after = hashes()
receipt = dict(scope="Changed R10 D2 fixture file only; no whole R10 acceptance",
               started_utc=started, finished_utc=datetime.now(UTC).isoformat(),
               hashes_before=before, hashes_after=after, files_unchanged=before == after,
               checks=checks)
(evidence / "multiaccount-final-windows.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
print(json.dumps(receipt))
raise SystemExit(0 if before == after and all(row["exit_code"] == 0 for row in checks) else 1)
