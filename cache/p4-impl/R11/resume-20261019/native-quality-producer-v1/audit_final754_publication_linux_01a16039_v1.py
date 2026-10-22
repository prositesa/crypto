"""Once-only selected immutable publication audit; no fetch, sync or ref writes."""
import hashlib
import json
import os
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
N = Path(__file__).resolve().parent
C = ROOT / ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/current-adoption-doc-only-v1"
MANIFEST = N / "selected-completed-final-checkpoint-linux-01a16039-v3-manifest.json"
OUT = N / "selected-final754-publication-independent-audit-linux-01a16039-v1.json"
EVIDENCE = N / "selected-final754-publication-independent-audit-linux-01a16039-v1-evidence.json"
MAIN = "0729a0bf7c3498be3a2df227fe931a7a50222115"
STATE = "4e96ca2297b49c3c2b5bbd1731526cee9a992bb5"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
sha = lambda value: hashlib.sha256(value).hexdigest()
read = lambda path: json.loads(path.read_bytes())
assert not OUT.exists() and not EVIDENCE.exists()
assert sha(MANIFEST.read_bytes()) == "330f6224149f6ac87a70105786d19c9d209c1f066eb09ba02231eec8c92c0553"
sync_path = C / "actual2-final-checkpoint-sync-attempt1.json"
assert sha(sync_path.read_bytes()) == "7db7af447da343c46bf11f366d46d10470d58f8c59f61b6447f288a265880b4f"
sync = read(sync_path)
assert sync["exit"] == 0 and sync["head_before"] == MAIN
manifest = read(MANIFEST)
entries = manifest["entries"]
assert len(entries) == len({(row["ref"], row["remote_path"]) for row in entries}) == 754


def local_exact():
    for row in entries:
        path = Path(row["local_path"])
        path = path if path.is_absolute() else ROOT / path
        assert path.is_file() and sha(path.read_bytes()) == row["expected_sha256"], row["local_path"]
        assert path.stat().st_size == row["bytes"]


def reconstruct(blob, recipe):
    assert sha(blob) == recipe["canonical_LF_sha256"]
    offsets = recipe["CR_before_canonical_LF_offsets"]
    assert len(offsets) == len(set(offsets))
    positions = set(offsets)
    assert all(type(index) is int and 0 <= index < len(blob) and blob[index] == 10 for index in positions)
    raw = b"".join((b"\r" if index in positions else b"") + bytes([value]) for index, value in enumerate(blob))
    assert len(raw) == recipe["raw_bytes"] and sha(raw) == recipe["raw_sha256"]
    return sha(raw), len(raw)


local_exact()
command = ["git", "--no-optional-locks", "ls-remote", "origin", "refs/heads/main", "refs/heads/sync-state"]
preflight_stop_path = N / "audit-final754-publication-history/ref-advanced-stop-v1/stop-receipt.json"
assert sha(preflight_stop_path.read_bytes()) == "4f2d84b1ddb4078cdc8fe6a55f9055bdb1bed2a34b21ba1bc9ba8c9c2038d6fa"
preflight = read(preflight_stop_path)
assert preflight["observed_main"] == preflight["expected_main"] == MAIN
assert preflight["root_announced_state"] == STATE and preflight["cat_file_blob_reads"] == 0
observed_preflight_refs = {"refs/heads/main": preflight["observed_main"], "refs/heads/sync-state": preflight["observed_state"]}
refs = {"refs/heads/main": MAIN, "refs/heads/sync-state": STATE}
ancestor_command = ["git", "--no-optional-locks", "merge-base", "--is-ancestor", STATE, preflight["observed_state"]]
ancestor = subprocess.run(ancestor_command, cwd=ROOT, env=ENV, capture_output=True, timeout=30, check=False)
assert ancestor.returncode in (0, 1, 128)
ancestor_context = {"command": ancestor_command, "exit": ancestor.returncode,
    "published_snapshot_is_ancestor_of_independently_observed_newer_state": ancestor.returncode == 0,
    "stderr_sha256": sha(ancestor.stderr),
    "fallback_if_unavailable": "Root verified publication of immutable4e96 immediately after normalSYNC0; audit is not a latest-pointer claim."}

historical = [
    (N / "cohort-whole-epoch95036-HF-raw-recovery-root-v1.json", "95036b519ccce4138cc5ffbb2607b0bd227012b3"),
    (N / "cohort-final-HF-raw-recovery-root-v1.json", "abac79a1468cd6814b31877ebfc161a104794862"),
]
specs = [(MAIN if row["ref"] == "main" else STATE) + ":" + row["remote_path"] for row in entries]
specs += [commit + ":docs/HANDOFF.md" for _, commit in historical]
assert all("\n" not in spec and "\r" not in spec for spec in specs)
batch_command = ["git", "--no-optional-locks", "cat-file", "--batch"]
process = subprocess.Popen(batch_command, cwd=ROOT, env=ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
results = []
historical_results = []
for index, spec in enumerate(specs):
    process.stdin.write(spec.encode() + b"\n")
    process.stdin.flush()
    header = process.stdout.readline()
    assert header.endswith(b"\n"), "cat-file incomplete header"
    if header.endswith(b" missing\n"):
        result = {"spec": spec, "status": "UNAVAILABLE", "reason": "immutable spec missing"}
        (results if index < 754 else historical_results).append(result)
        continue
    oid, kind, size_text = header.rstrip(b"\n").split(b" ")
    assert kind == b"blob"
    size = int(size_text)
    digest = hashlib.sha256()
    capture_hf = index >= 754 or (entries[index]["ref"] == "main" and entries[index]["remote_path"] == "docs/HANDOFF.md")
    data = [] if capture_hf else None
    remaining = size
    while remaining:
        chunk = process.stdout.read(min(1024 * 1024, remaining))
        assert chunk, "cat-file truncated blob"
        digest.update(chunk)
        if data is not None:
            data.append(chunk)
        remaining -= len(chunk)
    assert process.stdout.read(1) == b"\n"
    actual_sha = digest.hexdigest()
    if index < 754:
        row = entries[index]
        result = {"spec": spec, "local_path": row["local_path"], "remote_path": row["remote_path"],
            "oid": oid.decode(), "remote_bytes": size, "remote_sha256": actual_sha,
            "expected_local_raw_sha256": row["expected_sha256"]}
        if actual_sha == row["expected_sha256"]:
            result["status"] = "RAW_EXACT"
        elif capture_hf and actual_sha == row["remote_expected_canonical_LF_sha256"]:
            recipe_path = ROOT / row["exact_raw_recovery_recipe"]
            assert sha(recipe_path.read_bytes()) == row["exact_raw_recovery_recipe_sha256"]
            raw_sha, raw_size = reconstruct(b"".join(data), read(recipe_path))
            assert raw_sha == row["expected_sha256"] and raw_size == row["bytes"]
            result.update(status="CANONICAL_LF_EXACT_AND_LOCAL_RAW_EXACTLY_RECONSTRUCTABLE",
                raw_recovery_recipe_sha256=sha(recipe_path.read_bytes()), reconstructed_raw_sha256=raw_sha, reconstructed_raw_bytes=raw_size)
        else:
            result["status"] = "RAW_MISMATCH"
        results.append(result)
    else:
        recipe_path, commit = historical[index - 754]
        recipe = read(recipe_path)
        raw_sha, raw_size = reconstruct(b"".join(data), recipe)
        historical_results.append({"spec": spec, "commit": commit, "oid": oid.decode(),
            "canonical_LF_sha256": actual_sha, "recipe_path": recipe_path.relative_to(ROOT).as_posix(),
            "recipe_sha256": sha(recipe_path.read_bytes()), "reconstructed_raw_sha256": raw_sha,
            "reconstructed_raw_bytes": raw_size,
            "recipe_commit_field": recipe.get("main_commit"),
            "join": "Explicit root-announced parent abac plus matching immutable canonical blob" if index == 755 else "Explicit recipe main_commit95036",
            "status": "HISTORICAL_CANONICAL_EXACT_RAW_RECONSTRUCTION_VERIFIED"})
process.stdin.close()
stderr = process.stderr.read()
assert process.wait(timeout=30) == 0
local_exact()
counts = Counter(row["status"] for row in results)
assert len(results) == 754
evidence = {"manifest_sha256": sha(MANIFEST.read_bytes()), "immutable_refs": refs,
    "observed_preflight_refs_context_only": observed_preflight_refs,
    "preflight_STOP_receipt_sha256": sha(preflight_stop_path.read_bytes()), "ancestry_context": ancestor_context,
    "selected_rows": results, "additional_historical_HF_recipe_proofs": historical_results,
    "commands": [command, ancestor_command, batch_command], "cat_file_stderr_sha256": sha(stderr),
    "memory_blob_content_persisted_or_printed": False}
EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
bad = [row for row in results if row["status"] in {"UNAVAILABLE", "RAW_MISMATCH"}]
report = {
    "status": "SELECTED_FINAL754_IMMUTABLE_PUBLICATION_AUDIT_COMPLETE_ALL_AVAILABLE_EXACT_OR_EXACTLY_RECONSTRUCTABLE" if not bad else "SELECTED_PUBLICATION_AUDIT_COMPLETE_WITH_UNAVAILABLE_OR_MISMATCH",
    "manifest_path": MANIFEST.relative_to(ROOT).as_posix(), "manifest_sha256": sha(MANIFEST.read_bytes()),
    "root_normal_SYNC0_receipt_sha256": sha(sync_path.read_bytes()), "root_verified_published_immutable_refs_audited": refs,
    "independently_observed_newer_pointer_context_not_audited_as_latest": observed_preflight_refs,
    "ancestry_context": ancestor_context,
    "selected_count": 754, "counts": dict(counts), "unavailable_or_mismatch": bad,
    "additional_historical_HF_recipe_proofs": historical_results,
    "local_selected_raw_unchanged_before_after": True,
    "evidence_path": EVIDENCE.relative_to(ROOT).as_posix(), "evidence_sha256": sha(EVIDENCE.read_bytes()),
    "current_HF_note": "Remote canonical LF is checked against its exact hash, then exact pre-normalization local raw is reconstructed with recipe3408. It is not called raw-identical remotely.",
    "memory_note": "SAME2 remote mappings are sync-state:claude-memory/name; local and remote memory data were hashed only, without persistent copies or content output.",
    "authority_limits": "Selected publication preservation only. No full-cache completeness, scanner candidate acceptance, six official causal kills, new product/source authority, runtime rerun or readiness/financial claim.",
    "operations": "The single ls-remote preflight stopped before any blobs because a background cache sync advanced state; STOP preserved. Root explicitly authorized audit of its already verified published4e96 snapshot, with one read-only ancestry proof and one streamed cat-file batch over exact754 selected specs plus2 historical HF proofs. No second ls-remote/fetch/checkout/ref/index/config/source/HF/SAME2 mutation/sync/tests/imports/provider/account/model/router actions.",
    "helper_sha256": sha(Path(__file__).read_bytes()),
}
OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "counts": dict(counts), "evidence_sha256": sha(EVIDENCE.read_bytes()), "historical_proofs": len(historical_results)}))
