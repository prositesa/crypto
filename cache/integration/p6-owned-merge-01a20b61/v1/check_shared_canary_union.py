"""Statically check only the cache proposal, shadowing the pending shared conflict files."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
ROOT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary/shared-boundary/proposal-v1"
manifest = json.loads((ROOT / "PROPOSAL.json").read_text(encoding="utf-8"))
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
reports = []
for index, path in enumerate(manifest["rows"]):
    content = (ROOT / "candidate" / path).read_bytes()
    if hashlib.sha256(content).hexdigest() != manifest["rows"][path]["candidate_sha256"]:
        raise RuntimeError("Cache proposal changed")
    for operation in ("check", "format"):
        argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", path, "-"]
        if operation == "format":
            argv.insert(2, "--check")
        run = subprocess.run(argv, cwd=REPO, input=content, capture_output=True, timeout=60)
        name = f"ruff-{index}-{operation}"
        (OUT / (name + ".stdout.txt")).write_bytes(run.stdout)
        (OUT / (name + ".stderr.txt")).write_bytes(run.stderr)
        reports.append({"name": name, "path": path, "exit": run.returncode})
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for path in manifest["rows"]:
    argv += ["--shadow-file", path, str(ROOT / "candidate" / path)]
argv += list(manifest["rows"])
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
record = {"status": "CACHE_STATIC_ONLY_PENDING_ROOT_SOURCE_DECISION", "proposal_sha256": hashlib.sha256((ROOT / "PROPOSAL.json").read_bytes()).hexdigest(), "reports": reports, "source_resolution_applied": False, "product_tests_run": False}
(OUT / "results.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(record))
for row in reports:
    if row["exit"]:
        for suffix in ("stdout", "stderr"):
            path = OUT / (row["name"] + "." + suffix + ".txt")
            print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-9000:])
