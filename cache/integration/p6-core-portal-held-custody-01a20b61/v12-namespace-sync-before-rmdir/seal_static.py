"""Development-only checked static/pin preparation; never import Linux control subjects."""

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

A = Path(__file__).resolve().parent
C = Path("C:/Users/NSDAA/CRYPTO")
CONFIG = C / ".claude/worktrees/p6-phase-join-01a20b61/pyproject.toml"
BASELINE = A.parent / "v11-namespace-cost-current-geometry"
subject_sha = hashlib.sha256((A / "namespace_mechanics.py").read_bytes()).hexdigest()
for name in ("sync_boundary_selfcheck.py", "namespace_cost_diagnostic.py"):
    path = A / name
    text = path.read_text(encoding="utf-8")
    text, count = re.subn('SUBJECT_SHA = "[a-f0-9]{64}"', f'SUBJECT_SHA = "{subject_sha}"', text)
    assert count == 1
    path.write_text(text, encoding="utf-8", newline="\n")
names = ("namespace_mechanics.py", "namespace_cost_diagnostic.py", "sync_boundary_selfcheck.py", "comparison_entry.py", "run_comparison.py")
paths = [str(A / name) for name in names]
commands = [
    [str(C / ".venv/Scripts/ruff.exe"), "check", "--config", str(CONFIG), "--cache-dir", str(A / "ruff-cache"), *paths],
    [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(CONFIG), "--cache-dir", str(A / "format-cache"), *paths],
    [str(C / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(CONFIG), "--cache-dir", str(A / "mypy-cache"), *paths],
]
records = []
for path in paths:
    ast.parse(Path(path).read_text(encoding="utf-8"))
for command in commands:
    run = subprocess.run(command, check=False, capture_output=True, text=True, cwd=C)
    records.append({"argv": command, "exit": run.returncode, "stdout": run.stdout, "stderr": run.stderr})
    (A / "STATIC-ATTEMPT.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(run.stdout, run.stderr, end="")
    run.check_returncode()
pins = {name: hashlib.sha256((A / name).read_bytes()).hexdigest() for name in names}
(A / "STATIC.json").write_text(json.dumps({"status": "AST_RUFF_FORMAT_NORMAL_STRICT_MYPY5_GREEN", "files": pins, "checks": records, "runtime_by_helper": False}, indent=2) + "\n", encoding="utf-8")
print(json.dumps(pins, sort_keys=True))
