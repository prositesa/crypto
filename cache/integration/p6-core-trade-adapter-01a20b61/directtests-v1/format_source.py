"""Format only our two new cache-only test files, using actual repository rules."""

import ast
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1"
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-16732"
for name in ("trade_core_native_controls.py", "test_trade_core_dispatch.py"):
    relative = "tests/unit/service/" + name
    target = ROOT / relative
    source = target.read_bytes()
    command = [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--no-cache", "--fix", "--select", "I,RUF100,PT018", "--stdin-filename", relative, "-"]
    run = subprocess.run(command, cwd=CONTEXT, input=source, capture_output=True, check=True)
    ast.parse(run.stdout)
    run = subprocess.run([str(CANON / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--stdin-filename", relative, "-"], cwd=CONTEXT, input=run.stdout, capture_output=True, check=True)
    ast.parse(run.stdout)
    target.write_bytes(run.stdout)
print("Owned new tests formatted")
