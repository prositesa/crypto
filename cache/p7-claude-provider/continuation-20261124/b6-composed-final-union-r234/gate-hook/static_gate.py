"""Static analysis only; candidate Python is parsed but never imported or run."""

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHADOW = HERE.parent / "shadow"
PATHS = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_brain_composed.py")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
MYPY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if "--format" in sys.argv:
    for path in PATHS:
        target = HERE / "source" / path
        result = subprocess.run(
            [RUFF, "format", "--no-cache", "--stdin-filename", path, "-"],
            cwd=SHADOW, input=target.read_bytes(), capture_output=True,
        )
        assert result.returncode == 0, result.stderr
        target.write_bytes(result.stdout)

before = {path: sha(HERE / "source" / path) for path in PATHS}
parsed = {path: len(ast.parse((HERE / "source" / path).read_bytes(), filename=path).body) for path in PATHS}
checks = []
for path in PATHS:
    for action in ("check", "format"):
        argv = [RUFF, action, "--no-cache"] + (["--check"] if action == "format" else []) + ["--stdin-filename", path, "-"]
        result = subprocess.run(argv, cwd=SHADOW, input=(HERE / "source" / path).read_bytes(), capture_output=True)
        checks.append({"tool": "ruff-" + action, "path": path, "argv": argv, "cwd": str(SHADOW), "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
argv = [MYPY, "--config-file", "pyproject.toml", "--cache-dir", str(HERE / "mypy-cache")]
for path in PATHS:
    argv += ["--shadow-file", path, str(HERE / "source" / path)]
argv += list(PATHS)
result = subprocess.run(argv, cwd=SHADOW, capture_output=True)
checks.append({"tool": "normal-project-strict-mypy", "argv": argv, "cwd": str(SHADOW), "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
after = {path: sha(HERE / "source" / path) for path in PATHS}
assert before == after
report = {
    "format": "p7.b6.r234.gate-static.v1", "verdict": "GREEN" if all(row["exit"] == 0 for row in checks) else "RED",
    "source": {path: {"sha256": before[path], "bytes": (HERE / "source" / path).stat().st_size, "AST": "PARSED", "top_level_nodes": parsed[path]} for path in PATHS},
    "checks": checks, "source_before_after_held": True, "normal_project_strict_mypy": True,
    "product_imports_or_tests_executed": False, "runtime_executed": False, "review_or_qualification_granted": False,
}
output = HERE / ("STATIC_FIRST.json" if "--first" in sys.argv else "STATIC.json")
assert not output.exists() or output.name == "STATIC.json"
output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
