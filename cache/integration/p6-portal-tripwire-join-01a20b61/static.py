"""Run development static checks on the actual narrowly adopted test source."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
path = "tests/architecture/test_tripwires.py"
before = (REPO / path).read_bytes()
reports = []
for label, command in (
    ("ruff-check", [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--no-cache", path]),
    ("ruff-format", [str(CANON / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", path]),
    ("mypy", [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", path]),
):
    environment = dict(os.environ)
    environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
    run = subprocess.run(command, cwd=REPO, env=environment, capture_output=True, timeout=300)
    (OUT / (label + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"operation": label, "exit": run.returncode})
    if run.returncode:
        print(run.stdout.decode("utf-8", errors="replace")[-6000:])
        print(run.stderr.decode("utf-8", errors="replace")[-1000:])
if (REPO / path).read_bytes() != before:
    raise RuntimeError("Source changed while actual static checks ran")
proof = {"status": "STATIC_ONLY_RUNTIME_UNRUN", "source_sha256": hashlib.sha256(before).hexdigest(), "reports": reports, "windows_product_tests": False, "linux_jobs": 0}
(OUT / "results.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    raise RuntimeError("Preserve first actual static failure; no ready source commit")
