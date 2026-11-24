"""Static preparation only; never execute/import the prepared driver or product."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
COHORT = ROOT / ".claude/worktrees/p6-phase-join-01a20b61"
OUT = Path(__file__).parent
PATH = OUT / "run_approved_native.py"
raw = PATH.read_bytes()
ast.parse(raw)
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
relative = "scripts/p7_approved_native_driver.py"
fixed = subprocess.run([ruff, "check", "--stdin-filename", relative, "--fix", "-"], cwd=COHORT, input=raw, capture_output=True)
assert fixed.returncode in {0, 1}, fixed.stderr
PATH.write_bytes(fixed.stdout)
formatted = subprocess.run([ruff, "format", "--stdin-filename", relative, "-"], cwd=COHORT, input=PATH.read_bytes(), capture_output=True, check=True)
PATH.write_bytes(formatted.stdout)
checked = subprocess.run([ruff, "check", "--output-format", "concise", "--stdin-filename", relative, "-"], cwd=COHORT, input=PATH.read_bytes(), capture_output=True)
typed = subprocess.run([str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(OUT / "mypy-cache"), str(PATH)], cwd=COHORT, capture_output=True)
record = {"AST": "PASS", "Ruff_exit": checked.returncode, "Ruff_stdout": checked.stdout.decode(), "Ruff_stderr": checked.stderr.decode(), "Mypy_exit": typed.returncode, "Mypy_stdout": typed.stdout.decode(), "Mypy_stderr": typed.stderr.decode(), "driver_sha256": hashlib.sha256(PATH.read_bytes()).hexdigest(), "scope": "STATIC_TOOL_CODE_ONLY_NO_DRIVER_EXECUTION_OR_PRODUCT_IMPORTS_TESTS"}
(OUT / "STATIC.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
