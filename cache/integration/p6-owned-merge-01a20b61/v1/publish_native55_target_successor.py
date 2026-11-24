"""Preserve immutable publication/review and reconcile the final target and reused job ownership."""

import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
old = ROOT / "source-publication.json"
review = ROOT / "independent-review.json"
observed = ROOT / "p7-owned-results-readonly.json"
head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, capture_output=True).stdout
if head != "9ada5008ac5024f96bc3654c92333e44ee00a881" or status:
    raise RuntimeError("Return custody only at exact clean original source")
if hashlib.sha256(old.read_bytes()).hexdigest() != "ab70e596bc33508a95ebb38a5d8b6120637903544f308424f7f12622c618355c":
    raise RuntimeError("Immutable original publication changed")
result = json.loads(observed.read_text(encoding="utf-8"))
record = {"status": "METADATA_SUCCESSOR_CURRENT_TARGET_TEST_REUSED_P7_TERMINAL_RED_SOURCE_UNCHANGED", "source_head": head, "source_clean": True, "prior_publication_sha256": hashlib.sha256(old.read_bytes()).hexdigest(), "prior_review_sha256": hashlib.sha256(review.read_bytes()).hexdigest(), "same_source_review": "CLOSED0 at9ada remains source-only; the review's then-current target sentence is historical, superseded below", "authority": {"user_decision": "ROUTER-PHASE-DEDICATED-TARGETS-20261124", "root_commit": "55406b7dbb1fd422ad55b7671320e76e5370171a", "canonical": ["AGENTS.md rule6", "docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md"]}, "current_mapping": {"P5": {"target": "test3", "ip": "172.31.0.5"}, "P6": {"target": "test", "ip": "172.31.0.3"}, "P7": {"target": "test2", "ip": "172.31.0.4"}}, "limits": "Explicit phase target only; no borrowing, RouterOS changes or more than2 native jobs without measured capacity probe. Existing historical test2 profile receipts remain their actual observations, never rewritten.", "our_jobs_launched": 0, "our_native_jobs": 0, "tracked_source_or_handoff_edits": False, "qualification_execution_owner": "P7-01a20b62 already ran both exact planned labels on clean immutable9ada/basea47 through official qualifier; do not duplicate or overwrite them", "existing_results": {leg: {key: row[key] for key in ("label", "head", "base", "status", "identity", "archive_sha256", "worktree_removed", "counts")} for leg, row in result["legs"].items()}, "failed_test_count": 4, "wrapper_findings_explanation": "Five findings is one failing step plus four failed tests, not five distinct failed cases", "source_repair": "Root coordinates P6 source ownership and P7 execution before any new writer/run. No source fix made by this read-only reconciliation; no native until required exact x86GREEN.", "observed_results_sha256": hashlib.sha256(observed.read_bytes()).hexdigest(), "publication_replay_warning": "The original unlaunched B/A recipe is now historical because both labels are used and terminal RED. It must never be executed again or relabelled successful."}
target = ROOT / "source-publication-target-successor.json"
if target.exists():
    raise RuntimeError("Preserve existing metadata successor")
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "source_head": head, "our_jobs_launched": 0}))
