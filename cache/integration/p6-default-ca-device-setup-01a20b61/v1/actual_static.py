"""Actual released paths, normal project static tools; no product execution."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
packet = json.loads((A / "SOURCE_PACKET.json").read_bytes())
claim = json.loads((A / "ACTUAL_CLAIM.json").read_bytes())
paths = [r["path"] for r in packet["rows"]]
assert json.loads((A / "CLAIM-SYNC.json").read_bytes())["terminal"]

def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def funcs(raw):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(raw).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

assert git("rev-parse", "HEAD").decode().strip() == claim["head"]
hashes = {name: sha((R / name).read_bytes()) for name in paths}
assert hashes == {r["path"]: r["after_sha256"] for r in packet["rows"]}
for name in paths:
    ast.parse((R / name).read_bytes())
before = git("show", packet["source_base"] + ":" + paths[0])
after = (R / paths[0]).read_bytes()
old, new = funcs(before), funcs(after)
assert all(old[n] == new[n] for n in old if n != "run_controls")
old_run = next(n for n in ast.parse(before).body if isinstance(n, ast.FunctionDef) and n.name == "run_controls")
new_run = next(n for n in ast.parse(after).body if isinstance(n, ast.FunctionDef) and n.name == "run_controls")
call = lambda node: [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_initialize_portal_devices"]
assert not call(old_run) and len(call(new_run)) == 1
init = call(new_run)[0]
issuer_birth = [n for n in ast.walk(new_run) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_launch" and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == "issuer"]
assert init.lineno < min(n.lineno for n in issuer_birth)
graph_before = git("show", packet["source_base"] + ":" + paths[1])
graph_after = (R / paths[1]).read_bytes()
assert graph_after.replace(b"open_portal_devices", b"create_portal_devices") == graph_before
config_sha = sha((R / "pyproject.toml").read_bytes())
cache_root = C / ".cache/integration/pregate-cache"
cache_root.mkdir(exist_ok=True)
mypy_cache = Path(tempfile.mkdtemp(prefix="mypy-default-ca-setup-", dir=cache_root))
commands = [
    ("ruff-real-path5", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *paths]),
    ("format-real-path5", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", *paths]),
    ("normal-strict-Mypy5", [str(C / ".venv/Scripts/python.exe"), "-m", "mypy", "--strict", "--show-traceback", "--config-file", "pyproject.toml", "--cache-dir", str(mypy_cache), *paths]),
]
checks = []
for name, command in commands:
    done = subprocess.run(command, cwd=R, capture_output=True,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "GIT_OPTIONAL_LOCKS": "0"})
    (A / (name + ".stdout.txt")).write_bytes(done.stdout)
    (A / (name + ".stderr.txt")).write_bytes(done.stderr)
    checks.append({"name": name, "command": command, "exit": done.returncode,
                   "stdout": done.stdout.decode("utf-8", errors="replace"), "stderr": done.stderr.decode("utf-8", errors="replace")})
held = hashes == {name: sha((R / name).read_bytes()) for name in paths}
held = held and config_sha == sha((R / "pyproject.toml").read_bytes()) and git("rev-parse", "HEAD").decode().strip() == claim["head"]
report = {"status": "GREEN" if held and all(c["exit"] == 0 for c in checks) else "RED", "head_at_static": claim["head"],
          "paths": hashes, "AST5": "GREEN", "actual_paths": True, "normal_config_sha256": config_sha, "checks": checks,
          "source_and_head_held": held, "source_wiring": {"old_initializer_calls": 0, "new_initializer_calls": 1,
          "new_initializer_precedes_both_issuer_births": True, "all_old_default_defs_except_run_controls_AST_held": True,
          "Graph_inverse_exact": True},
          "ordinary_lifecycle_test_is_not_native_causal_regression": "The new test may pass with old fixture too; it proves actual DeviceCustody semantics. The separate source-wiring proof is what establishes the missing setup correction. No native child cause promoted.",
          "product_tests_runtime_native": False}
(A / "ACTUAL_STATIC.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": report["status"], "checks": [(c["name"], c["exit"], c["stdout"][-4000:]) for c in checks], "source_and_head_held": held}))
raise SystemExit(0 if report["status"] == "GREEN" else 1)
