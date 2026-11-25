"""Real-path static checks only for the owned R8 before/after source and unchanged oracle."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-r8-primary-01a20b61"
AREA = C / ".cache/integration/p6-r8-primary-error-repair-01a20b61"
PATHS = ("tests/unit/deploy/brain_process_controls.py", "tests/unit/deploy/test_brain_process_control_errors.py")
parser = argparse.ArgumentParser()
parser.add_argument("--stage", required=True, choices=("before", "after"))
parser.add_argument("--head", required=True)
args = parser.parse_args()


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(R), *arguments])


def hashes():
    return {name: hashlib.sha256((R / name).read_bytes()).hexdigest() for name in PATHS}


assert git("rev-parse", "HEAD").decode().strip() == args.head
expected = {PATHS[0]: "e2383b1ee8d35d56fad2090fa39493aaccad16d7b2a69b002084ffe0e9661206" if args.stage == "before" else "65680aadedf68762d1d36eab67cb7eb10984ae02b16fff1012041239a0ed1795",
            PATHS[1]: "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c"}
before = hashes()
assert before == expected
config_sha = hashlib.sha256((R / "pyproject.toml").read_bytes()).hexdigest()
assert config_sha == "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314"
out = AREA / ("actual-" + args.stage + "-v1")
out.mkdir(parents=True, exist_ok=False)
for name in PATHS:
    ast.parse((R / name).read_bytes())
cache_root = C / ".cache/integration/pregate-cache"
cache_root.mkdir(exist_ok=True)
cache = Path(tempfile.mkdtemp(prefix="mypy-r8-primary-" + args.stage + "-", dir=cache_root))
assert cache.resolve().parent == cache_root.resolve()
checks = []
env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "GIT_OPTIONAL_LOCKS": "0"}
commands = [
    ("ruff-real-path2", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *PATHS]),
    ("format-real-path2", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", *PATHS]),
    ("normal-strict-Mypy2", [str(C / ".venv/Scripts/python.exe"), "-m", "mypy", "--strict", "--show-traceback", "--config-file", "pyproject.toml", "--cache-dir", str(cache), *PATHS]),
]
for label, command in commands:
    completed = subprocess.run(command, cwd=R, capture_output=True, env=env)
    (out / (label + ".stdout.txt")).write_bytes(completed.stdout)
    (out / (label + ".stderr.txt")).write_bytes(completed.stderr)
    checks.append({"tool": label, "command": command, "cwd": str(R), "exit": completed.returncode,
                   "stdout": completed.stdout.decode("utf-8"), "stderr": completed.stderr.decode("utf-8")})
after = hashes()
held = before == after and git("rev-parse", "HEAD").decode().strip() == args.head
verdict = held and all(check["exit"] == 0 for check in checks)
result = {"status": "GREEN" if verdict else "RED", "stage": args.stage, "head_at_static": args.head,
          "actual_paths": True, "AST2": "GREEN", "source2_before": before, "source2_after": after,
          "source2_and_head_unchanged": held, "normal_project_config_sha256": config_sha,
          "checks": checks, "temporary_compiler_cache": str(cache), "product_imports_runtime_tests": False,
          "Linux_DIAG_qualification_native_phase": "NOT_RUN_BY_STATIC"}
raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
(out / "STATIC.json").write_bytes(raw)
print(json.dumps({"status": result["status"], "sha256": hashlib.sha256(raw).hexdigest(), "stage": args.stage, "checks": checks}))
raise SystemExit(0 if verdict else 1)
