"""Verify the actual source literal and narrowed test-context repairs statically."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "static-repair"
OUT.mkdir(exist_ok=False)
paths = ["tests/architecture/test_tripwires.py", "src/trader_dash/server.py"]
before = {path: (REPO / path).read_bytes() for path in paths}
for node in ast.walk(ast.parse(before[paths[0]])):
    if isinstance(node, ast.Call) and ast.unparse(node.func) == "ast.parse" and node.args:
        argument = node.args[0]
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and argument.value.startswith("async def _wait[T]"):
            ast.parse(argument.value)
reports = []
for label, command in (
    ("ruff-check", [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *paths]),
    ("ruff-format", [str(CANON / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", *paths]),
    ("mypy", [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths]),
):
    environment = dict(os.environ)
    environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
    run = subprocess.run(command, cwd=REPO, env=environment, capture_output=True, timeout=300)
    (OUT / (label + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"operation": label, "exit": run.returncode})
    if run.returncode:
        print(run.stdout.decode("utf-8", errors="replace")[-5000:])
        print(run.stderr.decode("utf-8", errors="replace")[-1000:])
if any((REPO / path).read_bytes() != raw for path, raw in before.items()):
    raise RuntimeError("Source moved during static checks")
proof = {"status": "STATIC_ONLY_NEW_RUNTIME_UNRUN", "files": {path: hashlib.sha256(raw).hexdigest() for path, raw in before.items()}, "reports": reports, "windows_product_tests": False}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    raise RuntimeError("Preserve actual static failure; stop dependent readiness/commit")
