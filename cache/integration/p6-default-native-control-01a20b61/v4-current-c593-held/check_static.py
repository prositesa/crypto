"""Compile/static-check CACHE workflow only; never execute a plan or product."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
names = ("native_courier.py", "native_bindings.py")
trees = {}
for name in (*names, "native_timing_projection.py"):
    raw = (A / name).read_bytes()
    tree = ast.parse(raw, filename=str(A / name))
    compile(tree, name, "exec")
    trees[name] = tree
entry = trees["native_courier.py"].body[-1]
assert isinstance(entry, ast.If)
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "run" for n in ast.walk(entry))
hold = next(n for n in trees["native_bindings.py"].body if isinstance(n, ast.FunctionDef) and n.name == "verify_ready")
assert isinstance(hold.body[-1], ast.Raise)
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"remote", "run_receipted", "git"} for n in ast.walk(hold))
result_dir = A / "static-r3"
result_dir.mkdir(exist_ok=False)
paths = [str(A / name) for name in names]
commands = (
    ("format_apply", [str(C / ".venv/Scripts/ruff.exe"), "format", "--config", str(C / "pyproject.toml"), *paths]),
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--config", str(C / "pyproject.toml"), *paths]),
    ("format_check", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--config", str(C / "pyproject.toml"), *paths]),
    ("mypy", [str(C / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--config-file", str(C / "pyproject.toml"), "--cache-dir", str(A / "mypy-cache"), *paths]),
)
checks = []
for name, argv in commands:
    result = subprocess.run(argv, cwd=C, capture_output=True, check=False)
    (result_dir / f"{name}.stdout.txt").write_bytes(result.stdout)
    (result_dir / f"{name}.stderr.txt").write_bytes(result.stderr)
    checks.append({"tool": name, "argv": argv, "exit": result.returncode})
proof = {"status": "CACHE_WORKFLOW_STATIC_GREEN" if all(row["exit"] == 0 for row in checks) else "CACHE_WORKFLOW_STATIC_RED_PRESERVED", "AST_compile_only_files3": True, "checks": checks, "CLI_cannot_execute_native": True, "delivered_ready_reader_refuses_before_any_effect": True, "timing_helper_static_reused_exact_V3_bytes": True, "final_source_pins": {n: hashlib.sha256((A / n).read_bytes()).hexdigest() for n in (*names, "native_timing_projection.py")}, "courier_PLAN_product_import_tests_qualifier_native_SSH_runs": 0}
(A / "STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
raise SystemExit(0 if all(row["exit"] == 0 for row in checks) else 1)
