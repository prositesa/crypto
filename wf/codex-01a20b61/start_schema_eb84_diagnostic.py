"""Freeze the actual clean released schema source and run its first real Linux readers."""

import json
from pathlib import Path
import subprocess
import sys


CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
HEAD = "eb84a7e03ad94b91bde6a96f8fd16fd2ee231694"
LABEL = "DIAG-P6-SCHEMA-EB84-B"
FROZEN = CANON / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-schema-eb84-01a20b61-never-merge"
selectors = ["tests/unit/service/test_admin_reads.py", "tests/unit/store/test_market_schema.py"]


def git(*args, cwd=CANON):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True).stdout


if git("rev-parse", "HEAD", cwd=SOURCE).decode().strip() != HEAD or git("status", "--porcelain", cwd=SOURCE):
    raise RuntimeError("Source is not the exact committed clean registry join")
if FROZEN.exists() or FROZEN.parent.resolve() != (CANON / ".cache/integration/frozen").resolve():
    raise RuntimeError("Preserve existing or out-of-parent diagnostic path")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
git("worktree", "add", "--detach", str(FROZEN), HEAD)
git("worktree", "lock", "--reason", f"{LABEL} owned P6 diagnostic; archive before removal", str(FROZEN))
if git("status", "--porcelain", cwd=FROZEN) or git("rev-parse", "--abbrev-ref", "HEAD", cwd=FROZEN).strip() != b"HEAD":
    raise RuntimeError("Frozen detached boundary failed; retain preparation")
proof = {"label": LABEL, "source": str(SOURCE), "head": HEAD, "frozen": str(FROZEN), "saved_ref": REF, "selectors": selectors, "grade": "DIAGNOSTIC_NOT_QUALIFYING", "target": "x86", "native_jobs": 0}
out = CANON / ".cache/integration/p6-schema-export-01a20b61/diag-eb84-preparation.json"
if out.exists():
    raise RuntimeError("Preserve original diagnostic preparation")
out.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
run = subprocess.run([sys.executable, "-I", str(CANON / "_wf/claude-85437152/qualify.py"), str(FROZEN), LABEL, "--leg", "B", "--diagnostic", "--", *selectors], cwd=CANON)
raise SystemExit(run.returncode)
