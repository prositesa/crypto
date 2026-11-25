"""Actual owned source static only; no module import or product execution."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
A = Path(__file__).resolve().parent
P = W / "scripts/linux_trade_portal_control.py"
raw = P.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "55847bb45d7cee0fa50a9f073d007a3f87928dd068ab1bd4102df544f6bbe7e2"
compile(ast.parse(raw, filename=str(P)), str(P), "exec")
S = A / "actual-static"
S.mkdir(exist_ok=False)
commands = (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--config", str(W / "pyproject.toml"), str(P)]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(W / "pyproject.toml"), str(P)]),
    ("mypy", [str(C / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(W / "pyproject.toml"), "--cache-dir", str(A / "mypy-cache"), str(P)]),
)
checks = []
for name, argv in commands:
    result = subprocess.run(argv, cwd=W, capture_output=True, check=False)
    (S / f"{name}.stdout.txt").write_bytes(result.stdout)
    (S / f"{name}.stderr.txt").write_bytes(result.stderr)
    checks.append({"tool": name, "argv": argv, "exit": result.returncode})
proof = {"status": "ACTUAL_REAL_PATH_NORMAL_STRICT_STATIC_GREEN" if all(row["exit"] == 0 for row in checks) else "ACTUAL_STATIC_RED_PRESERVED", "source_sha256": hashlib.sha256(raw).hexdigest(), "AST_compile_only": True, "checks": checks, "product_import_tests_runtime_native": False}
assert P.read_bytes() == raw
(A / "ACTUAL-STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
raise SystemExit(0 if all(row["exit"] == 0 for row in checks) else 1)
