"""Join the bounded publication audit and recover HF raw bytes without an HF copy."""
import collections
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
audit_path = HERE / "selected-latest-whole-arm9-b8-kcf-learning-worker-v1-audit.json"
manifest_path = HERE / "selected-latest-whole-arm9-b8-kcf-learning-worker-v1-manifest.json"
assert sha(audit_path) == "668f12c22ebcd030e19a653eea80a956bfa39c5b3d2773d9fee9efb6dd5b3a51"
assert sha(manifest_path) == "de8e6d8f71428537cd1a3db01509e7b50ae69e303a423e26f96fd4fb52782550"
audit, manifest = load(audit_path), load(manifest_path)
assert audit["manifest_sha256"] == sha(manifest_path)
assert len(audit["rows"]) == len(manifest["entries"]) == 391
expected = {r["local_path"]: r for r in manifest["entries"]}
assert len(expected) == 391
for row in audit["rows"]:
    original = expected[row["local_path"]]
    assert all(row[key] == original[key] for key in original)
    assert sha(ROOT / row["local_path"]) == row["expected_sha256"] == row["local_sha256"]
    assert row["local_matches_prepared_pin_raw"]
counts = dict(collections.Counter(row["status"] for row in audit["rows"]))
assert counts == audit["counts"] == {"RAW_DIFFERENT": 1, "RAW_EXACT": 390}
assert audit["metadata_errors"] == [] and audit["successfully_hashed_blobs"] == 172
different = [row for row in audit["rows"] if row["status"] != "RAW_EXACT"]
assert len(different) == 1 and different[0]["local_path"] == "docs/HANDOFF.md"
row = different[0]
main = audit["pinned_main"]
assert main == audit["pinned_origin_main"] == "84efdf16ac878e6fa3f432f1a9cece830b5005e2"
assert audit["pinned_sync_state"] == "7d15267ccc34b444b51cd8a7c0d32ba57762b2dc"
raw = (ROOT / "docs/HANDOFF.md").read_bytes()
remote = subprocess.check_output(["git", "--no-optional-locks", "show", main + ":docs/HANDOFF.md"], cwd=ROOT)
assert hashlib.sha256(remote).hexdigest() == row["remote_sha256"]
assert raw.replace(b"\r\n", b"\n") == remote
offsets, start = [], 0
while (position := raw.find(b"\r\n", start)) >= 0:
    offsets.append(position - len(offsets))
    start = position + 2
assert len(offsets) == 29 and all(remote[p:p+1] == b"\n" for p in offsets)
recovered = bytearray(remote)
for position in reversed(offsets):
    recovered[position:position] = b"\r"
assert bytes(recovered) == raw
out = HERE / "selected-latest-publication-root-review-and-HF-recovery-v1.json"
assert not out.exists()
report = {
    "status": "ROOT_SELECTED391_JOIN_AND_EXACT_HF_RAW_RECOVERY_CLOSED",
    "audit_sha256": sha(audit_path), "manifest_sha256": sha(manifest_path),
    "selected391_local_pins_and_row_joins_exact": True,
    "publication_counts_at_pinned_refs": counts,
    "root_requeried_remote391_blobs": False,
    "root_independently_checked_one_HF_blob": True,
    "main": main, "sync_state": audit["pinned_sync_state"],
    "HF_git_locator": main + ":docs/HANDOFF.md", "HF_git_blob_oid": row["remote_entry"]["oid"],
    "canonical_LF_sha256": row["remote_sha256"], "original_raw_sha256": row["local_sha256"],
    "original_raw_bytes": len(raw), "canonical_LF_bytes": len(remote),
    "insert_CR_before_original_canonical_LF_byte_offsets": offsets,
    "reconstruction_verified_raw_exact_in_memory": True,
    "reconstructed_HF_written_or_actual_file_changed": False,
    "selected391_original_raw_bytes_recoverable": True,
    "all391_raw_mirrored_or_fullcache_claim": False,
    "limits": "390 exact published raw byte strings plus one exact GitHF+offset recipe. Scope excludes later B8 runtime/red repair artifacts and these new receipts. This joins the worker's bounded remote audit; it is not a second391-blob remote scan."
}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "selected_recoverable": 391,
                  "raw_published": 390, "HF_offset_recipe_count": len(offsets)}))
