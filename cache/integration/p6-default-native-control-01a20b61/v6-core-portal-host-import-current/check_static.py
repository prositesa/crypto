"""Static workflow validation only; no courier or product import/execution."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
names = ("native_courier.py", "native_bindings.py", "component_ready.py", "run_current_diagnostic.py")
for name in (*names, "native_timing_projection.py"):
    compile(ast.parse((A / name).read_bytes()), name, "exec")
S = A / "static-final-r2"
S.mkdir(exist_ok=False)
paths = [str(A / name) for name in names]
checks = []
for name, argv in (
    ("format_apply", [str(C / ".venv/Scripts/ruff.exe"), "format", "--config", str(C / "pyproject.toml"), *paths]),
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--config", str(C / "pyproject.toml"), *paths]),
    ("format_check", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(C / "pyproject.toml"), *paths]),
    ("mypy", [str(C / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(C / "pyproject.toml"), "--cache-dir", str(A / "mypy-cache"), *paths]),
):
    result = subprocess.run(argv, cwd=C, capture_output=True, check=False)
    (S / (name + ".stdout.txt")).write_bytes(result.stdout)
    (S / (name + ".stderr.txt")).write_bytes(result.stderr)
    checks.append({"tool": name, "argv": argv, "exit": result.returncode})
value = {"status": "CACHE_STATIC_GREEN" if all(c["exit"] == 0 for c in checks) else "STATIC_RED_PRESERVED", "AST_compile_only_files": 5, "checks": checks, "files": {n: hashlib.sha256((A / n).read_bytes()).hexdigest() for n in names}, "product_import_PLAN_test_SSH_native_runs": 0}
(A / "STATIC.json").write_text(json.dumps(value, indent=2)+"\n", encoding="utf-8")
print(json.dumps(value))
raise SystemExit(0 if all(c["exit"] == 0 for c in checks) else 1)
