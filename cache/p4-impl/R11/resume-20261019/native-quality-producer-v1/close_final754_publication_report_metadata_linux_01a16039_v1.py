"""Close only final report metadata from completed immutable audit evidence."""
import hashlib
import json
from collections import Counter
from pathlib import Path

N = Path(__file__).resolve().parent
ROOT = N.parents[4]
E = N / "selected-final754-publication-independent-audit-linux-01a16039-v1-evidence.json"
O = N / "selected-final754-publication-independent-audit-linux-01a16039-v1.json"
S = N / "audit-final754-publication-history/report-helper-hash-type-stop-v2/stop-receipt.json"
H = N / "audit-final754-publication-history/report-helper-hash-type-stop-v2/audit_final754_publication_linux_01a16039_v1.py"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert not O.exists()
assert sha(E) == "83dbbb86a80fac6956abdc13bfc04eda1f1bc029b389082729aed37f681a6207"
e = json.loads(E.read_bytes())
s = json.loads(S.read_bytes())
assert s["helper_used_sha256"] == sha(H) == "6123f04cc38de249938bc618b925f567cb68089a5451bd56826b45c42dcbfe30"
fixed = N / "audit_final754_publication_linux_01a16039_v1.py"
assert fixed.read_bytes().replace(b'sha(Path(__file__).read_bytes())', b'sha(Path(__file__))') == H.read_bytes()
assert e["manifest_sha256"] == "330f6224149f6ac87a70105786d19c9d209c1f066eb09ba02231eec8c92c0553"
assert e["immutable_refs"] == {"refs/heads/main": "0729a0bf7c3498be3a2df227fe931a7a50222115", "refs/heads/sync-state": "4e96ca2297b49c3c2b5bbd1731526cee9a992bb5"}
assert len(e["selected_rows"]) == 754
counts = Counter(row["status"] for row in e["selected_rows"])
assert counts == {"RAW_EXACT": 753, "CANONICAL_LF_EXACT_AND_LOCAL_RAW_EXACTLY_RECONSTRUCTABLE": 1}
assert len(e["additional_historical_HF_recipe_proofs"]) == 2
assert all(row["status"] == "HISTORICAL_CANONICAL_EXACT_RAW_RECONSTRUCTION_VERIFIED" for row in e["additional_historical_HF_recipe_proofs"])
assert e["ancestry_context"]["exit"] == 0
report = {
    "status": "SELECTED_FINAL754_PUBLISHED_IMMUTABLE_SNAPSHOT_ALL_EXACT_OR_EXACTLY_RAW_RECONSTRUCTABLE",
    "selected_manifest_path": ".cache/p4-impl/R11/resume-20261019/native-quality-producer-v1/selected-completed-final-checkpoint-linux-01a16039-v3-manifest.json",
    "selected_manifest_sha256": e["manifest_sha256"],
    "root_normal_SYNC0_receipt_sha256": "7db7af447da343c46bf11f366d46d10470d58f8c59f61b6447f288a265880b4f",
    "published_immutable_refs_audited": e["immutable_refs"],
    "independent_preflight_newer_refs_context_only": e["observed_preflight_refs_context_only"],
    "published_state4e96_is_ancestor_of_observed_state8a32": True,
    "ancestry_context": e["ancestry_context"],
    "selected_count": 754, "raw_exact": 753, "canonical_only_without_raw_proof": 0,
    "canonical_LF_exact_and_raw_exactly_reconstructable": 1, "unavailable": 0, "raw_mismatch": 0,
    "current_HF": "Remote main canonical LF matches a66f3659...; selected recipe3408 reconstructs exact local raw SHA4ec212cb... and raw481340 bytes. Remote HF is not called raw-identical.",
    "historical_HF_proofs_additional_to754": e["additional_historical_HF_recipe_proofs"],
    "SAME2": "Both existing memory files match sync-state:claude-memory/name raw hashes; contents were not copied to evidence, alternate memory or tool output.",
    "local754_raw_unchanged_before_after": True,
    "evidence_path": E.relative_to(ROOT).as_posix(), "evidence_sha256": sha(E),
    "preserved_metadata_STOPS": [
        {"path": "audit-final754-publication-history/ref-advanced-stop-v1/stop-receipt.json", "sha256": e["preflight_STOP_receipt_sha256"], "blob_reads": 0,
         "resolution": "Root explicitly authorized its already verified published4e96 snapshot; fresh pointer8a32 is context, not a latest-state claim or reason to stop background sync."},
        {"path": S.relative_to(N).as_posix(), "sha256": sha(S),
         "resolution": "All754+2 blob reads and local after-checks had completed before final report helper-hash TypeError. Only report metadata was repaired from exact evidence; no second blob batch or network query."},
    ],
    "actual_audit_helper_used_sha256": sha(H), "metadata_corrected_helper_sha256_not_rerun": sha(fixed),
    "operations": "One ls-remote preflight; one read-only ancestor query; one cat-file batch for754 selected blobs plus2 historical HF proof blobs. No fetch, sync, refs/index/config/source/HF/SAME2 mutations, product import, collection, tests, containers, account/provider/model/router actions. This closing helper performs JSON/hash/metadata operations only.",
    "limits": "Publication of this selected754 snapshot only; not latest/full-cache completeness, scanner candidate acceptance, six official causal kills, source/readiness/Clock/financial authority. Official causal credits remain three and scanner remains STOP.",
    "closing_helper_sha256": sha(Path(__file__)),
}
O.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(O), "sha256": sha(O), "raw_exact": 753, "raw_reconstructable": 1, "unavailable": 0, "mismatch": 0, "evidence_sha256": sha(E)}))
