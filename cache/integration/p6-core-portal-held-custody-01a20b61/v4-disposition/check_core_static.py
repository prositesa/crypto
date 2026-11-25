"""Static-only checks for the two owned CACHE workflow files."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
files = [A / "native_prefix_retirement.py", A / "core_selfcheck.py"]
before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
trees = {p.name: ast.parse(p.read_bytes()) for p in files}
original = C / ".cache/integration/frozen/DIAG-P6-CORE-PORTAL-6648-TEST-20261125/scripts/linux_trade_portal_data.py"
old_tree = ast.parse(original.read_bytes())
old_funcs = {n.name: n for n in old_tree.body if isinstance(n, ast.FunctionDef)}
new_funcs = {n.name: n for n in trees[files[0].name].body if isinstance(n, ast.FunctionDef)}
for name in ("canonical", "_record"):
    assert ast.dump(new_funcs[name], include_attributes=False) == ast.dump(old_funcs[name], include_attributes=False)
old_rows = [n for n in ast.walk(old_funcs["_inventory"]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "rows" and n.func.attr == "append"]
new_rows = [n for n in ast.walk(new_funcs["legacy_inventory"]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "rows" and n.func.attr == "append"]
assert len(old_rows) == len(new_rows) == 1 and ast.dump(old_rows[0], include_attributes=False) == ast.dump(new_rows[0], include_attributes=False)
calls = [n for n in ast.walk(trees[files[0].name]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "os"]
assert not {n.func.attr for n in calls} & {"read", "readlink", "utime", "setxattr", "removexattr", "kill", "setuid", "setgid", "setresuid", "setresgid"}
assert all(len(n.args) > 1 and isinstance(n.args[1], ast.Name) and n.args[1].id == "DIR_FLAGS" for n in calls if n.func.attr == "open")
controls = [n.name for n in trees[files[1].name].body if isinstance(n, ast.ClassDef) for n in n.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
commands = [
    ("ruff-core2", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *map(str, files)]),
    ("format-core2", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", *map(str, files)]),
    ("normal-strict-Mypy-core2", [str(C / ".venv/Scripts/python.exe"), "-m", "mypy", "--strict", "--cache-dir", str(A / ".mypy-core-normal-static"), *map(str, files)]),
]
checks = []
for name, command in commands:
    process = subprocess.run(command, cwd=C, capture_output=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (A / (name + ".stdout.txt")).write_bytes(process.stdout)
    (A / (name + ".stderr.txt")).write_bytes(process.stderr)
    checks.append({"name": name, "command": command, "exit": process.returncode,
                   "stdout": process.stdout.decode("utf-8", errors="replace"), "stderr": process.stderr.decode("utf-8", errors="replace")})
held = before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
report = {"status": "GREEN" if held and all(x["exit"] == 0 for x in checks) else "RED", "files": before, "AST2": "GREEN",
          "original_canonical_and_stat_record_AST_exact": True, "original_inventory_six_field_row_AST_exact": True,
          "all_os_open_calls_directory_only_no_payload_or_symlink_target_reads": True, "no_ctime_massage_or_capability_addition": True,
          "controls_declared": controls, "source2_held": held, "checks": checks, "runtime_or_Linux_tests_or_native_SSH": False,
          "test_style": "stdlib unittest for direct standalone workflow run; PT009/PT027/T201 are documented style exceptions, not a product/gate or type waiver"}
raw = (json.dumps(report, indent=2) + "\n").encode()
(A / "CORE_STATIC.json").write_bytes(raw)
print(json.dumps({"status": report["status"], "sha256": hashlib.sha256(raw).hexdigest(), "files": before, "declared_controls": len(controls), "checks": [(x["name"], x["exit"], x["stdout"][-2000:]) for x in checks]}))
raise SystemExit(0 if report["status"] == "GREEN" else 1)
