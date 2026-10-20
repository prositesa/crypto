"""Cache-only formatting, Ruff and AST validation; no product imports or pytest."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
TARGET = "tests/unit/risk/test_paper_guard_source.py"
CANDIDATE = HERE / "candidate" / TARGET
raw = CANDIDATE.read_bytes()
assert not (ROOT / TARGET).exists()
OUT = HERE / ("statics-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
OUT.mkdir()
(OUT / "candidate.before.py").write_bytes(raw)
steps = []
for phase, args in (("format", ["format"]), ("check", ["check"]), ("format-check", ["format", "--check"])):
    done = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), *args, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", TARGET, "-"], input=raw, cwd=ROOT, capture_output=True, timeout=120)
    (OUT / (phase + ".stdout")).write_bytes(done.stdout)
    (OUT / (phase + ".stderr")).write_bytes(done.stderr)
    steps.append({"phase": phase, "exit": done.returncode})
    assert done.returncode == 0, steps[-1]
    if phase == "format":
        raw = done.stdout
        CANDIDATE.write_bytes(raw)
module = ast.parse(raw)
imports = [item.module for item in ast.walk(module) if isinstance(item, ast.ImportFrom)]
assert "trader.admin.ctl.virtual_account" not in imports
assert "tests.unit.ctl.test_paper_config_wiring" not in imports
assert not (ROOT / TARGET).exists()
receipt = {"schema": "guard-common-cache-static-v1", "at": datetime.now(timezone.utc).isoformat(), "candidate_sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "ruff": steps, "python314ASTParse": True, "noLinuxOnlyNativeTestImport": True, "actualNewTestStillAbsent": True, "productImportsTestsOrCollection": False, "testFunctions": [item.name for item in module.body if isinstance(item, ast.FunctionDef) and item.name.startswith("test_")], "mypy": "DEFERRED until root frozen combined canonical candidate mirror"}
path = OUT / "receipt.json"
path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "candidate_sha256": receipt["candidate_sha256"], "bytes": len(raw)}))
