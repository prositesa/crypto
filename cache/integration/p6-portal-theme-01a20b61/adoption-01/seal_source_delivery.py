"""Seal actual source/static custody for the parent's WIP evidence commit."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
target = ROOT / "SOURCE-DELIVERY.json"
if target.exists():
    raise RuntimeError("Preserve earlier custody result")
adoption_raw = (ROOT / "applied/proof.json").read_bytes()
static_raw = (ROOT / "static-first/proof.json").read_bytes()
adoption = json.loads(adoption_raw)
static = json.loads(static_raw)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")

def git(*arguments):
    return subprocess.run(["git", "-C", str(REPO), *arguments], env=environment, capture_output=True, check=True).stdout

if git("rev-parse", "HEAD").decode().strip() != adoption["claim_head"]:
    raise RuntimeError("Parent carrier moved before custody return")
names = {row["path"] for row in adoption["files"]}
if set(git("diff", "--name-only").decode().splitlines()) != names:
    raise RuntimeError("Actual working delta escaped the six source paths")
if git("diff", "--cached", "--name-only"):
    raise RuntimeError("Preserve an unexpected staged parent change")
for row in adoption["files"]:
    if hashlib.sha256((REPO / row["path"]).read_bytes()).hexdigest() != row["after_sha256"]:
        raise RuntimeError("Actual source moved after strict checks")
for name, digest in adoption["current_held_sources"].items():
    if hashlib.sha256((REPO / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Held source or parent evidence moved")
if not static["same_exact_known_public2_baseline_error"] or static["mypy_accepted"]:
    raise RuntimeError("Strict upstream RED classification was lost")
proof = {
    "status": "SOURCE_CUSTODY_RETURNED_RUFF_FORMAT_GREEN_STRICT_MYPY_KNOWN_RED1_NO_ACCEPTANCE",
    "carrier_head": adoption["claim_head"],
    "source_is_uncommitted_six_file_delta": True,
    "source_paths": sorted(names),
    "adoption_proof_sha256": hashlib.sha256(adoption_raw).hexdigest(),
    "actual_static_proof_sha256": hashlib.sha256(static_raw).hexdigest(),
    "claim_input_sha256": adoption["claim_inputs_sha256"],
    "literal_patch_sha256": adoption["patch_sha256"],
    "inverse_all_six_exact": adoption["all_private_index_inverse_exact"],
    "current_tripwire_held": adoption["current_held_sources"]["tests/architecture/test_tripwires.py"],
    "scope_portal_held": adoption["current_held_sources"]["tests/architecture/rules/scope_portal.py"],
    "javascript_held": adoption["current_held_sources"]["src/trader_dash/static/app.js"],
    "css_prefix_and_dom_controls_held": True,
    "ruff_check_format3_exit": 0,
    "strict_mypy3_exit": 1,
    "strict_error_is_exact_baseline_public2_gap": True,
    "mypy_runtime_ui_or_phase_accepted": False,
    "parent_document_or_git_commit_written": False,
    "product_jobs": 0,
    "native_jobs": 0,
    "windows_product_tests": False,
    "remaining_parent_actions": ["Record source and exact RED1 evidence in HANDOFF/ledger using parent-owned checked WIP commit", "Run the official pre-gate as authorized without suppressions or source-hold bypass", "Retain current Core public2 dependency and unified runtime/UI/role acceptance", "Parent handles final normal sync after its source/evidence commit"],
}
target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_delivery_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "adoption_proof_sha256": proof["adoption_proof_sha256"], "actual_static_proof_sha256": proof["actual_static_proof_sha256"], "status": proof["status"]}))
