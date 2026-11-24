"""One immutable scoped custody receipt; whole/native/default acceptance stays open."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
P = O / "SOURCE17-TERMINAL-RECEIPT.json"
if P.exists():
    raise RuntimeError("preserve immutable terminal custody receipt")
def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
HEAD = "c0268d1d7b272a3bfeb156214218916845b94ddb"
if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain") or git("rev-parse", "refs/remotes/origin/codex/p6-default-portal-ca-01a20b61").decode().strip() != HEAD:
    raise RuntimeError("exact clean pushed Source17 documentation successor required")
guard_path = O / "final-repair-v1/source-guard.json"
guard = json.loads(guard_path.read_bytes())
for path, digest in guard["source"].items():
    if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest or (W / path).read_bytes() != git("show", "7012e6137ef057a649a981dd97112153398c6283:" + path):
        raise RuntimeError("held source17 changed: " + path)
review = O / "final-repair-v1/independent-review.json"
series = O / "mutants-701-v1/MUTATION-SERIES-TERMINAL.json"
for path, digest in ((review, "3649c497f32614e210e0e31423023659e0a1684d19eb14a759860779ff7e1834"), (series, "3745efbc888873841c8cefc261651526493ac4983884f461df67e7ed95367248")):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise RuntimeError("saved exact review/result changed")
result = {"status": "SCOPED_SOURCE17_CUSTODY_RELEASED_SOURCE_CLOSED0_NOT_PHASE_ACCEPTANCE",
    "source_head": "7012e6137ef057a649a981dd97112153398c6283", "clean_pushed_docs_head": HEAD,
    "branch": "codex/p6-default-portal-ca-01a20b61", "released_adoption_head": "bfb50030cd9d9be839b297a290f0f688fdcbca4b",
    "source17": guard["source"], "source_guard_sha256": hashlib.sha256(guard_path.read_bytes()).hexdigest(),
    "source_archive_sha256": "6013940ea69d6c3811a0920eb3edd6b267c3d640bb3ddcc6e53f54cdf0c8336a", "source_archive_byte_CRC_members": 27,
    "source_patch_sha256": "e039b3a38db2f648fba7539d44c2e2b59ba3bec4b71da572e18c9f6b1ca12797",
    "static14": guard["static14"], "manifest_rows_exact": 342, "source_review": "SOURCE_CLOSED0",
    "source_review_sha256": hashlib.sha256(review.read_bytes()).hexdigest(),
    "actual_scoped_Linux": {"passed": 32, "failed": 0, "skipped": 0, "deselected": 0, "seconds": 0.86, "archive_sha256": "a992d26153d7209238afd93aefe5bd7c63b10621d9e051ede27e503af53a3bab", "grade": "X86_DIAG_NOT_QUALIFYING"},
    "first_causal_CBA": {"failed": 5, "passed": 20, "archive_sha256": "d827b624fd6421d093c289e2f3e133e8638b1bb974a70b798eecc67891e83b24", "source_archive_sha256": "b087fe504ec55e6e894ce8f038b27205f5e04be4689f8fbf7797fce33625da21", "owned_source_worktree_removed": True},
    "three_semantic_mutants": {"killed": 3, "causal_failures": 6, "healthy_positives": 6, "terminal_sha256": hashlib.sha256(series.read_bytes()).hexdigest(), "all_raw_findings_preserved": True, "all_freezes_and_owned_source_worktrees_removed": True, "all_branches_NEVER_MERGE_preserved": True},
    "kernel_cleanup_evidence_reused": {"four_positive_archive": "7a6a58ef003689fd5306aea11cb1ba34cb8d65ab641add0319f81e20f5313bca", "close_all_mutant_three_RED_one_healthy": "41a5365540871091d56396e88320b7fdc0d85a230b1f18586b24af0bff17a923", "actual_native_producer_test_inputs_held": True},
    "first8_and_helper_reviews_reused": ["9bb2444d", "7b42995e"], "prior_source43_six_mutants_reused": True,
    "kernel_sha256": guard["kernel_sha256"], "IMAGE_relay_ONErow_truepins_Mode0555_builder4_held": True,
    "custody": "Root authorized ordinary exact adoption only; later measured Source17 repair/timing deltas remain this owner on isolated branch.",
    "CACHE_native_fixture_only": {"issuer_sha256": "e94ecd00f3eae8a9507d7b5fb7b74b2c73b0f64b2173c2cb0038009d863624bf", "inputs_v2_sha256": "1e591460870b33419c4e46f76fa617a22616333103602c7961128bc90e9c37d9", "static": "GREEN", "review": "UNREVIEWED", "runtime": "UNRUN", "tracked_source_lease": "NONE"},
    "normal_sync": {"causal74087": "terminal exit0/up19/down0/conflicts0/108851deletionsREFUSED/49358skipped/routerdrift5 preserved", "mutant8142": "terminal LOCK_HELD", "finish63270": "terminal LOCK_HELD", "override_or_allow_deletions": False},
    "owned_Docker_native_jobs": [0, 0], "active_source_worktree_retained": str(W),
    "whole_current_B_required_A": "PENDING_ROOT_COHERENT_COHORT_AND_REAL_P5_H3_SOURCE_OWNER_RESOLUTION; THIS_OWNER_SOLE_EXECUTOR_WHEN_DELIVERED",
    "native_default_timing_original_IMAGE_SF1_PAPER_phase_release_deploy": "OPEN", "production_operation_retirement_budgets": None}
P.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(P), "sha256": hashlib.sha256(P.read_bytes()).hexdigest(), "status": result["status"], "head": HEAD, "Docker_native": [0, 0]}))
