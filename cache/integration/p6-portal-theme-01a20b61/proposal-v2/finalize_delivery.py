"""Freeze sidecar references and verify the prepared packet at canonical custody."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
target = ROOT / "FINAL-DELIVERY.json"
if target.exists():
    raise RuntimeError("Preserve immutable final delivery")
manifest = json.loads((ROOT / "MANIFEST.json").read_text(encoding="utf-8"))
static = json.loads((ROOT / "STATIC.json").read_text(encoding="utf-8"))
baseline = json.loads((ROOT / "BASELINE-STATIC.json").read_text(encoding="utf-8"))
if any(row["exit"] != 0 for row in static["reports"] if row["tool"].startswith("ruff")):
    raise RuntimeError("Actual variant Ruff/format is not GREEN")
if baseline["baseline_exit"] != 1 or not baseline["same_exact_error"]:
    raise RuntimeError("Inherited Mypy dependency classification not proved")
for row in manifest["files"]:
    raw = (REPO / row["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["before_sha256"]:
        raise RuntimeError("Active before-source moved; refresh owned packet rather than copy stale bytes")
    if hashlib.sha256((ROOT / "prepared" / row["path"]).read_bytes()).hexdigest() != row["after_sha256"]:
        raise RuntimeError("Prepared source bytes moved")
archive = ROOT / "theme-continuity.zip"
if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest["archive_sha256"]:
    raise RuntimeError("Archive bytes differ")
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None or any(saved.read(row["path"]) != (ROOT / "prepared" / row["path"]).read_bytes() for row in manifest["files"]):
        raise RuntimeError("Archive CRC/readback differs")
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
run = subprocess.run(["git", "-C", str(REPO), "apply", "--check", "--whitespace=error-all", str(ROOT / "theme-continuity.patch")], env=environment, capture_output=True, timeout=60)
(ROOT / "apply-check.stdout.txt").write_bytes(run.stdout)
(ROOT / "apply-check.stderr.txt").write_bytes(run.stderr)
if run.returncode:
    raise RuntimeError("Read-only patch check refused")
refs = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in ("MANIFEST.json", "theme-continuity.patch", "theme-continuity.zip", "color-comparison.json", "shade-derivation.json", "STATIC.json", "BASELINE-STATIC.json", "decision.txt")}
proof = {"status": "CACHE_PROPOSAL_DELIVERED_RUFF_GREEN_MYPY_INHERITED_RED1_RUNTIME_UNRUN", "base": manifest["base"], "references_sha256": refs, "source_paths_for_later_claim": manifest["planned_additional_lease_paths"], "source_working_tree_written": False, "actual_patch_check_exit": 0, "archive_crc_readback_verified": True, "same_exact_mypy_dependency_before_after": True, "mypy_graph_accepted": False, "static_claim": "Ruff/format3 GREEN; strict Mypy baseline and variant both RED1 on the same unjoined Core public2 annotation. No lax mode or suppression.", "runtime_or_browser_accepted": False, "parent_adoption_condition": "Finish current B/A boundary; claim/commit/normal sync additional source paths; recheck fresh before pins; adopt exact minimal patch; retain public2 dependency and whole UI/role acceptance obligations.", "sync": "Start normal attempt terminal LOCK_HELD, finish normal attempt37951 ongoing when this immutable delivery was sealed; final result recorded in a separate SYNC.json after terminal."}
target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"final_delivery_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "references": refs, "source_paths": manifest["planned_additional_lease_paths"]}))
