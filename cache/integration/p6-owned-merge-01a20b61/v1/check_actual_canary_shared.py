"""Verify the actual resolved shared source without dispatching product tests."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
ROOT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary"
OUT = ROOT / "actual-static"
OUT.mkdir(exist_ok=False)
paths = ["src/trader/store/runtime.py", "src/trader/sys/service/app.py", "tests/unit/service/test_app.py"]
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache"]
    if operation == "format":
        argv += ["--check"]
    run = subprocess.run([*argv, *paths], cwd=REPO, capture_output=True, timeout=60)
    (OUT / ("ruff-" + operation + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / ("ruff-" + operation + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"name": "ruff-" + operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
record = {"status": "ACTUAL_SOURCE_STATIC_ONLY_NO_PRODUCT_TESTS", "reports": reports, "paths": {path: hashlib.sha256((REPO / path).read_bytes()).hexdigest() for path in paths}, "source_merge_uncommitted": True, "docker_native_jobs": 0}
(OUT / "results.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(record))
if any(row["exit"] for row in reports):
    for row in reports:
        if row["exit"]:
            for suffix in ("stdout", "stderr"):
                path = OUT / (row["name"] + "." + suffix + ".txt")
                print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-7000:])
    raise RuntimeError("Actual current static failure preserved; no implicit readiness")
