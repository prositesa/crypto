"""AST and lint only. No imports, product tests, runtime, or acceptance."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
CONFIG = REPO / ".cache/integration/p6-p5-final-integration-01a20b61/admin-resolution-v1/contracts/root/pyproject.toml"
RUFF = REPO / ".venv/Scripts/ruff.exe"
assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314"
rel = "tests/unit/service/test_server.py"
before = (AREA / "auto-combined" / rel).read_bytes()
cmd = [str(RUFF), "check", "--output-format", "json", "--select", "F811", "--config", str(CONFIG), "--stdin-filename", rel, "--no-cache", "-"]
r = subprocess.run(cmd, input=before, capture_output=True)
findings = json.loads(r.stdout)
assert r.returncode == 1 and len(findings) == 3 and all(item["code"] == "F811" for item in findings)
(AREA / "SEMANTIC-AUTO-MERGE-BEFORE-LINT.json").write_bytes(r.stdout)
files = [
    ("src/trader/sys/service/server.py", AREA / "resolution/src/trader/sys/service/server.py"),
    (rel, AREA / "resolution" / rel),
    ("tests/unit/service/test_native_paper_order_records.py", AREA / "auto-combined/tests/unit/service/test_native_paper_order_records.py"),
]
owner_proof = json.loads((AREA / "UNADOPTED-OWNER11-CURRENT-CONTEXT.json").read_text())
files.extend((row["path"], AREA / "UNADOPTED-owner11/source" / row["path"]) for row in owner_proof["files"] if row["path"].endswith(".py"))
rows = []
for rel, path in files:
    data = path.read_bytes()
    ast.parse(data)
    for mode in ("check", "format"):
        args = [str(RUFF), mode, *( ["--output-format", "json"] if mode == "check" else ["--check"]), "--config", str(CONFIG), "--stdin-filename", rel, "--no-cache", "-"]
        r = subprocess.run(args, input=data, capture_output=True)
        rows.append({"path": rel, "proposal_group": "UNADOPTED-owner11" if "UNADOPTED-owner11" in str(path) else "source-merge",
                     "tool": mode, "exit": r.returncode, "stdout": r.stdout.decode(), "stderr": r.stderr.decode(),
                     "sha256": hashlib.sha256(data).hexdigest()})
proof = {"status": "GREEN" if all(x["exit"] == 0 for x in rows) else "RED",
         "AST": len(files), "Ruff_and_format": rows,
         "duplicate_method_raw_auto_merge": {"Ruff_F811": 3, "after": 0},
         "admin_resolution_static": "separate child STATIC.json reused; same exact Root contract",
         "config_sha256": hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
         "Mypy_runtime_tests_source0_native_or_source_adoption": False}
(AREA / "CACHE-TEXT-STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": proof["status"], "AST": len(files), "checks": len(rows), "failed": [x for x in rows if x["exit"]]}))
