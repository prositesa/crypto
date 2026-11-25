"""Compile/static only; do not import or invoke the inspector or read active run."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
P = A / "inspect_terminal.py"
compile(ast.parse(P.read_bytes()), str(P), "exec")
checks = []
for name, argv in (
    ("format", [str(C/".venv/Scripts/ruff.exe"), "format", "--config", str(C/"pyproject.toml"), str(P)]),
    ("ruff", [str(C/".venv/Scripts/ruff.exe"), "check", "--config", str(C/"pyproject.toml"), str(P)]),
    ("mypy", [str(C/".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(C/"pyproject.toml"), "--cache-dir", str(A/"mypy-cache"), str(P)]),
):
    result = subprocess.run(argv, cwd=C, capture_output=True, check=False)
    (A / (name+".stdout.txt")).write_bytes(result.stdout)
    (A / (name+".stderr.txt")).write_bytes(result.stderr)
    checks.append({"tool": name, "argv": argv, "exit": result.returncode})
report = {"status": "TOOL_STATIC_GREEN" if all(c["exit"] == 0 for c in checks) else "TOOL_STATIC_RED", "inspector_sha256": hashlib.sha256(P.read_bytes()).hexdigest(), "checks": checks, "AST_compile_only": True, "inspector_or_active_job_read_or_product_runtime_execution": False, "preparation_failure_preserved": "First direct Ruff commands used inherited inaccessible worktree cache; rerun here uses normal canonical cwd/config without rule waiver."}
(A/"STATIC.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
print(json.dumps(report))
raise SystemExit(0 if all(c["exit"] == 0 for c in checks) else 1)
