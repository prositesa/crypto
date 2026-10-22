"""Static NEWtest2 only; original scanners and metadata-only conftest, no product import."""

import ast
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import types

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
OUT = HERE / "statics-v2"
assert not OUT.exists()
OUT.mkdir()
TARGETS = ["tests/unit/brain/framed_exchange_fixture.py", "tests/unit/brain/test_framed_exchange_boundary.py"]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pins = {p.relative_to(SOURCE).as_posix(): sha(p.read_bytes()) for p in sorted(SOURCE.rglob("*")) if p.is_file()}
rows = []
for idx, rel in enumerate(TARGETS):
    raw = (SOURCE / rel).read_bytes()
    for label, arguments in [("ruff", ["check"]), ("format", ["format", "--check"])]:
        command = [str(ROOT / ".venv/Scripts/ruff.exe"), *arguments, "--no-cache", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", rel, "-"]
        done = subprocess.run(command, input=raw, capture_output=True, cwd=ROOT, timeout=30)
        stem = str(idx) + "-" + label
        (OUT / (stem + ".stdout")).write_bytes(done.stdout)
        (OUT / (stem + ".stderr")).write_bytes(done.stderr)
        rows.append({"path": rel, "tool": label, "command": command, "exit": done.returncode, "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)})
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-m", "mypy", "--strict", "--no-incremental", "--follow-imports=silent", "--cache-dir", str(OUT / "mypy-cache"), *TARGETS]
done = subprocess.run(command, cwd=SOURCE, capture_output=True, timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
(OUT / "mypy.stdout").write_bytes(done.stdout)
(OUT / "mypy.stderr").write_bytes(done.stderr)
rows.append({"tool": "strict-mypy", "command": command, "cwd": str(SOURCE), "exit": done.returncode, "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)})
helpers = json.loads((HERE / "architecture-helper-pins.json").read_bytes())
helper_root = HERE / "architecture-helpers"
for rel, expected in helpers.items():
    assert sha((helper_root / rel).read_bytes()) == expected
assert not any(name.startswith("trader") for name in sys.modules)
assert "tests.conftest" not in sys.modules
sys.path.insert(0, str(helper_root))
metadata = types.ModuleType("tests.conftest")
metadata.PROJECT_ROOT = SOURCE
sys.modules["tests.conftest"] = metadata
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.scope import scan_scope_law

findings = []
for rel in TARGETS:
    raw = (SOURCE / rel).read_bytes()
    tree = ast.parse(raw, filename=rel)
    for scanner in (scan_import_time_state, scan_scope_law):
        findings.extend(dataclasses.asdict(row) for row in scanner(tree, rel))
    findings.extend(dataclasses.asdict(row) for row in scan_suppressions(raw.decode("utf-8"), rel))
assert not any(name.startswith("trader") for name in sys.modules)
for rel, expected in pins.items():
    assert sha((SOURCE / rel).read_bytes()) == expected
assert not any(SOURCE.rglob("*.pyc"))
receipt = {"status": "PASS" if all(r["exit"] == 0 for r in rows) and not findings else "RED_STATIC_ONLY", "source_pins": pins, "helper_sha256": sha(Path(__file__).read_bytes()), "tools": rows, "original_scanner_helper_pins": helpers, "findings": findings, "conftest": "metadata-only ModuleType; PROJECT_ROOT=private source; original conftest never executed", "no_product_runtime_import": True, "pytest_collection_or_execution": False, "architecture_projection_only_not_actual_gate": True, "CFE_S01_actual_adoption": "NONCLEAR; no core namespace opened"}
(OUT / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"status": receipt["status"], "rows": [{"tool": r["tool"], "exit": r["exit"]} for r in rows], "findings": findings, "source_files": len(pins)}))
print(done.stdout.decode("utf-8", errors="backslashreplace"))
print(done.stderr.decode("utf-8", errors="backslashreplace"))
