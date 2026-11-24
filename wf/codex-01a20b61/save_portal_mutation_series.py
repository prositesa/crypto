"""Immutable terminal union of exactly three semantic mutants; no source change."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
GUARD = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1/source-guard.json"
target = O / "MUTATION-SERIES-TERMINAL.json"
if target.exists():
    raise RuntimeError("preserve immutable previous terminal report")
guard = json.loads(GUARD.read_bytes())
for path, digest in guard["source"].items():
    if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("original candidate source changed: " + path)
if subprocess.run(["git", "-C", str(W), "status", "--porcelain"], check=True, capture_output=True).stdout:
    raise RuntimeError("original candidate must remain clean")
entries = json.loads((O / "source-heads.json").read_bytes())
cases = {}
causal = healthy = 0
for kind in ("primary", "birth", "intent"):
    area = O / kind
    result = json.loads((area / "RESULT.json").read_bytes())
    cleanup = json.loads((area / "CLEANUP.json").read_bytes())
    if result["status"] != "GENUINE_SEMANTIC_MUTANT_KILLED" or not cleanup["owned_source_worktree_removed"] or Path(entries[kind]["worktree"]).exists():
        raise RuntimeError("every mutant source must be archived and ordinarily removed")
    archive = area / "SOURCE-AND-RESULT-RECEIPT.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != cleanup["source_receipt_sha256"]:
        raise RuntimeError("saved source/result receipt changed")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != 27:
            raise RuntimeError("saved source/result byte receipt CRC refused")
    report = result["raw_report_all_findings"]
    causal += report["outcomes"]["failed"]
    healthy += report["outcomes"]["passed"]
    cases[kind] = {"result": result, "cleanup": cleanup, "result_sha256": hashlib.sha256((area / "RESULT.json").read_bytes()).hexdigest()}
result = {"status": "THREE_GENUINE_SEMANTIC_MUTANTS_KILLED", "cases": cases,
    "total_causal_failures": causal, "total_healthy_positives": healthy,
    "all_raw_findings_preserved": True, "tests_other_Source17_API_UID_guards_held": True,
    "baseline32_reused_archive_sha256": "a992d26153d7209238afd93aefe5bd7c63b10621d9e051ede27e503af53a3bab",
    "source17_review_sha256": "3649c497f32614e210e0e31423023659e0a1684d19eb14a759860779ff7e1834",
    "released_clean_original_checkpoint": "bfb50030cd9d9be839b297a290f0f688fdcbca4b",
    "source17_source_unchanged_from": "7012e6137ef057a649a981dd97112153398c6283",
    "additional_reused_mutants": ["original Source43 six", "native Kernel close-all3RED1healthy archive41a53655; exact producer/test inputs held"],
    "owned_mutant_Docker_native_jobs": [0, 0], "all_mutant_freezes_and_source_worktrees_removed": True,
    "all_never_merge_branches_preserved": True,
    "native_default_whole_qualification": "OPEN", "production_operation_and_retirement_budgets": None,
    "remaining": ["Current Root coherent carrier + returned helper/P5 H3 source owner resolution before tool-selected full B/requiredA.", "Actual native real Root0/1010/1002 default CA/watch/FD7/profile and timing; current fixture2 is CACHE-only unreviewed/unrun.", "Original complete IMAGE/default/confirmation/SF1/PAPER/restart/release/phase exit evidence remains with Root; no component acceptance upgrade."]}
if (causal, healthy) != (6, 6):
    raise RuntimeError("exact finite three-mutant outcome required")
target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": result["status"], "causal": causal, "healthy": healthy, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "Docker_native": [0, 0]}))
