"""Static only on the real mutation file; no product/module execution."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge"
A = Path(__file__).resolve().parent
P = W / "tests/unit/deploy/brain_process_controls.py"
raw = P.read_bytes()
guard = json.loads((A / "SOURCE-GUARD.json").read_bytes())
assert hashlib.sha256(raw).hexdigest() == guard["mutant_sha256"]
compile(ast.parse(raw), str(P), "exec")
S = A / "actual-static-r2"
S.mkdir(exist_ok=False)
checks = []
for name, argv in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--config", str(W / "pyproject.toml"), str(P)]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(W / "pyproject.toml"), str(P)]),
    ("mypy", [str(C / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(W / "pyproject.toml"), "--cache-dir", str(A / "mypy-cache"), str(P)]),
):
    r = subprocess.run(argv, cwd=W, capture_output=True, check=False)
    (S / f"{name}.stdout.txt").write_bytes(r.stdout)
    (S / f"{name}.stderr.txt").write_bytes(r.stderr)
    checks.append({"tool": name, "argv": argv, "exit": r.returncode})
proof = {"status": "ACTUAL_MUTANT_AST_RUFF_FORMAT_NORMAL_STRICT_MYPY1_GREEN" if all(r["exit"] == 0 for r in checks) else "STATIC_RED_PRESERVED", "source_sha256": hashlib.sha256(raw).hexdigest(), "checks": checks, "module_import_product_tests_or_runtime": False}
assert P.read_bytes() == raw
(A / "ACTUAL-STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
raise SystemExit(0 if all(r["exit"] == 0 for r in checks) else 1)
