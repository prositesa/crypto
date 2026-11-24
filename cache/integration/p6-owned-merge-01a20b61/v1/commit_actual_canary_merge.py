"""Commit the actual resolved ordinary merge through the shared checked guard."""

import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
ROOT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary"
report = json.loads((ROOT / "actual-static/results.json").read_text(encoding="utf-8"))
if any(row["exit"] for row in report["reports"]):
    raise RuntimeError("Actual shared-source static failure remains")
for path, digest in report["paths"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Static checked source moved")
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
text = before.decode()
old = "Cache strictMypy3 GREEN and runtime/test style GREEN;3 app line wrapping refusals preserved and same-AST format corrected."
new = "Actual resolved shared3 Ruff/format/strictMypy3 GREEN; prior3 cache app line wrapping refusals preserved and same-AST format corrected."
if text.count(old) != 1:
    raise RuntimeError("Expected current merge evidence anchor")
handoff.write_bytes(text.replace(old, new, 1).encode())
subprocess.run(["git", "-C", str(REPO), "add", "--", "docs/HANDOFF.md"], check=True, capture_output=True)
names = subprocess.run(["git", "-C", str(REPO), "diff", "--cached", "--name-only", "-z"], check=True, capture_output=True).stdout.decode().split("\0")
paths = [path for path in names if path]
subprocess.run(["C:/Python314/python.exe", "-I", str(CANON / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(REPO), "--message", "Merge current CANARY into the isolated Phase 6 carrier", "--push", "codex/p6-phase-join-01a20b61", *paths], check=True, capture_output=True)
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
parents = subprocess.run(["git", "-C", str(REPO), "show", "-s", "--format=%P", "HEAD"], check=True, capture_output=True).stdout.decode().split()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout.decode().splitlines()
if parents != ["332881845fe0ed69e93b2c1ce06f9c9b5101d180", "b7f996ed01e01db708905755690ba29aa445e77b"] or status:
    raise RuntimeError("Ordinary merge parents/clean state not proven")
proof = {"status": "ORDINARY_CANARY_COMPONENT_MERGE_COMMITTED_PUSHED_CLEAN", "head": head, "parents": parents, "staged_paths": len(paths), "actual_shared_static": report, "phase_acceptance": False, "jobs_launched": 0}
(ROOT / "committed.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps({"status": proof["status"], "head": head, "parents": parents, "proof_sha256": hashlib.sha256((ROOT / "committed.json").read_bytes()).hexdigest()}))
