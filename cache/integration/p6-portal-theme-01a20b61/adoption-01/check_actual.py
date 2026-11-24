"""Check actual adopted consumers strictly; retain the known upstream RED."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
PROPOSAL = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
paths = ["src/trader_dash/assets.py", "src/trader_dash/app.py", "tests/unit/dash/test_http_static.py"]
adoption = json.loads((ROOT / "applied/proof.json").read_text(encoding="utf-8"))
before = {row["path"]: (REPO / row["path"]).read_bytes() for row in adoption["files"]}
for row in adoption["files"]:
    if hashlib.sha256(before[row["path"]]).hexdigest() != row["after_sha256"]:
        raise RuntimeError("Adopted source moved before actual static checks")
reports = []
for label, argv in (
    ("ruff-check", [str(CANON / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *paths]),
    ("ruff-format", [str(CANON / ".venv/Scripts/ruff.exe"), "format", "--check", "--no-cache", *paths]),
    ("mypy", [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths]),
):
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
    run = subprocess.run(argv, cwd=REPO, env=environment, capture_output=True, timeout=300)
    (OUT / (label + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"tool": label, "exit": run.returncode, "argv": argv})
    if run.returncode:
        print(run.stdout.decode("utf-8", errors="replace")[-5000:])
        print(run.stderr.decode("utf-8", errors="replace")[-1000:])
for name, raw in before.items():
    if (REPO / name).read_bytes() != raw:
        raise RuntimeError("Actual source changed during static checks")
for name, digest in adoption["current_held_sources"].items():
    if hashlib.sha256((REPO / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError("A held current guard or parent document changed during checks")
baseline = json.loads((PROPOSAL / "BASELINE-STATIC.json").read_text(encoding="utf-8"))
errors = [line.strip() for line in (OUT / "mypy.stdout.txt").read_text(encoding="utf-8").splitlines() if ": error:" in line]
same_known_error = errors == baseline["baseline_errors"] and len(errors) == 1
proof = {
    "status": "ACTUAL_RUFF_FORMAT3_GREEN_MYPY_RED1_MATCHED_BASELINE_RUNTIME_UNRUN" if same_known_error and reports[0]["exit"] == reports[1]["exit"] == 0 else "ACTUAL_STATIC_FAILURE_UNRESOLVED",
    "claim_head": adoption["claim_head"],
    "reports": reports,
    "mypy_errors": errors,
    "same_exact_known_public2_baseline_error": same_known_error,
    "baseline_proof_sha256": hashlib.sha256((PROPOSAL / "BASELINE-STATIC.json").read_bytes()).hexdigest(),
    "actual_source_files": {name: hashlib.sha256(raw).hexdigest() for name, raw in before.items()},
    "mypy_accepted": False,
    "no_suppression_lax_mode_or_upstream_fix": True,
    "windows_product_tests": False,
    "linux_jobs": 0,
    "native_jobs": 0,
    "parent_documents_or_commit_written": False,
    "remaining": "Parent records WIP source/result, runs official pre-gate as authorized, and retains unjoined Core public2 dependency and actual UI/runtime acceptance.",
}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    sys.exit(1)
