"""Run corrected metadata/retirement and retained financial-integrity controls on Linux."""

import json
from pathlib import Path
import subprocess
import sys


CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
HEAD = "cbc015c4f7696af22d1f382f0e68a3956cf8d83a"
LABEL = "DIAG-P6-SCHEMA-CBC-B"
FROZEN = CANON / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-schema-cbc-01a20b61-never-merge"
selectors = [
    "tests/unit/service/test_admin_reads.py::test_release_schema_reports_metadata_without_claiming_order_effect_integrity",
    "tests/unit/service/test_admin_reads.py::test_cancelled_release_schema_read_retires_original_worker_and_recaptures_fresh_metadata",
    "tests/unit/service/test_admin_reads.py::test_only_an_integrity_failure_reaches_the_integrity_observer",
    "tests/unit/service/test_admin_reads.py::test_failing_integrity_observer_never_leaks_past_unavailable",
]


def git(*args, cwd=CANON):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True).stdout


if git("rev-parse", "HEAD", cwd=SOURCE).decode().strip() != HEAD or git("status", "--porcelain", cwd=SOURCE):
    raise RuntimeError("The corrected test source must be exact and clean")
if FROZEN.exists() or FROZEN.parent.resolve() != (CANON / ".cache/integration/frozen").resolve():
    raise RuntimeError("Preserve prior or out-of-parent frozen source")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
git("worktree", "add", "--detach", str(FROZEN), HEAD)
reason = f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal"
git("worktree", "lock", "--reason", reason, str(FROZEN))
if git("status", "--porcelain", cwd=FROZEN) or git("rev-parse", "--abbrev-ref", "HEAD", cwd=FROZEN).strip() != b"HEAD":
    raise RuntimeError("Frozen source boundary failed")
proof = {"label": LABEL, "head": HEAD, "frozen": str(FROZEN), "saved_ref": REF, "owned_lock_reason": reason, "selectors": selectors, "target": "x86", "grade": "DIAGNOSTIC_NOT_QUALIFYING", "native_jobs": 0}
out = CANON / ".cache/integration/p6-schema-export-01a20b61/diag-cbc-preparation.json"
if out.exists():
    raise RuntimeError("Preserve original corrected test preparation")
out.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
run = subprocess.run([sys.executable, "-I", str(CANON / "_wf/claude-85437152/qualify.py"), str(FROZEN), LABEL, "--leg", "B", "--diagnostic", "--", *selectors], cwd=CANON)
raise SystemExit(run.returncode)
