"""Selected new kernel/frame manifests at one local mirror commit; read-only Git, no filter import."""

import ast
from collections import Counter
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
KERNEL = ROOT / ".cache/si-design/linux-vault-key-20261021/atomic-writer-v1"
STATE_COMMIT = "f5facdb38a8c5a754c17e95f42b4d059b97a3100"
MAIN_TRACKING_OBSERVED = "d98efcac96f769b07a82f6b312f304090ad34d26"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT)
assert git("cat-file", "-t", STATE_COMMIT).strip() == b"commit"
state_metadata = git("show", "-s", "--format=%H%n%cI%n%s", STATE_COMMIT).decode("utf-8").splitlines()
groups = [
    ("kernel_static410", KERNEL, "static-preparation-evidence-pins-01a16039.json", "6843824c9b91826b2c6cd3996b856f7d1e53746993d4df5a9f9c15d08fa9d698", 410, "source-static-preparation-packet-01a16039.json", "2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"),
    ("kernel_runtime_union103", KERNEL, "fresh-runtime-union-evidence-pins-01a16039.json", "184f76e515669d9529459dc4d04f6c0884e6ad9434c7007d797f79d45fe0991e", 103, "fresh-runtime-union-packet-01a16039.json", "fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12"),
    ("kernel_causal10_322", KERNEL, "causal10-completed-evidence-pins-01a16039.json", "9a485c9a0488917325ab90b14e32ff024502e79903c3ee9c2d4492563d517eb3", 322, "causal10-completed-packet-01a16039.json", "bea15bec4e874bcc0aedec72020f193322a4e47f7b0cd0cbfe16ffd997ea0fde"),
    ("frame_static90", HERE, None, None, 90, "packet.json", "9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"),
    ("frame_runtime66", HERE, None, None, 66, "fresh-four-runtime-packet-v1.json", "8bb2798909c44ee3fc10cd8f8fc786be51b97a4cbc69cc80cd591eb1d0604208"),
]
selected = {}
def add(path, expected, group, role):
    assert path.is_relative_to(ROOT / ".cache") and path.is_file()
    assert sha(path.read_bytes()) == expected, str(path)
    relative = "cache/" + path.relative_to(ROOT / ".cache").as_posix()
    if relative in selected:
        assert selected[relative]["sha256"] == expected, (relative, "conflicting manifest hashes")
        selected[relative]["groups"].append(group)
        selected[relative]["roles"].append(role)
    else:
        selected[relative] = {"local_path": path, "sha256": expected, "groups": [group], "roles": [role]}
group_inputs = []
for group, base, manifest_name, manifest_sha, count, packet_name, packet_sha in groups:
    carrier = base / packet_name
    assert sha(carrier.read_bytes()) == packet_sha
    packet = json.loads(carrier.read_bytes())
    add(carrier, packet_sha, group, "packet_carrier")
    if manifest_name:
        path = base / manifest_name
        assert sha(path.read_bytes()) == manifest_sha
        mapping = json.loads(path.read_bytes())
        assert packet["evidence"] == {"path": manifest_name, "sha256": manifest_sha, "entries": count}
        add(path, manifest_sha, group, "manifest_carrier")
    else:
        mapping = packet["evidence_pins"]
    assert len(mapping) == count
    for rel, value in mapping.items():
        if group == "kernel_static410":
            assert type(value) is dict and set(value) == {"sha256", "bytes"}
            assert type(value["bytes"]) is int and value["bytes"] >= 0
            expected = value["sha256"]
        else:
            expected = value
        assert type(rel) is str and type(expected) is str and len(expected) == 64
        path = (base / rel).resolve()
        if group == "kernel_static410":
            assert path.stat().st_size == value["bytes"]
        assert path.is_relative_to(base.resolve())
        add(path, expected, group, "manifest_entry")
    group_inputs.append({"group": group, "packet": carrier.relative_to(ROOT).as_posix(), "packet_sha256": packet_sha, "manifest": manifest_name, "manifest_sha256": manifest_sha, "entries": count})
assert sum(r["entries"] for r in group_inputs) == 991
prefixes = ["cache/si-design/linux-vault-key-20261021/atomic-writer-v1", "cache/brain-design/quality-uplift-20261022/canonical-frame-testproof-v1"]
raw_tree = git("ls-tree", "-r", "-z", "--full-tree", STATE_COMMIT, "--", *prefixes)
objects = {}
for record in raw_tree.split(b"\0"):
    if not record:
        continue
    header, path_raw = record.split(b"\t", 1)
    mode, kind, oid = header.decode("ascii").split()
    path = path_raw.decode("utf-8")
    if path in selected:
        objects[path] = {"mode": mode, "kind": kind, "oid": oid}
# Stream blobs by immutable OID; never print, export, or write blob contents.
oid_hashes = {}
process = subprocess.Popen(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
for oid in sorted({row["oid"] for row in objects.values()}):
    process.stdin.write((oid + "\n").encode("ascii"))
    process.stdin.flush()
    fields = process.stdout.readline().decode("ascii").strip().split()
    assert len(fields) == 3 and fields[0] == oid and fields[1] == "blob"
    remaining = int(fields[2])
    size = remaining
    digest = hashlib.sha256()
    while remaining:
        chunk = process.stdout.read(min(remaining, 1024 * 1024))
        assert chunk
        digest.update(chunk)
        remaining -= len(chunk)
    assert process.stdout.read(1) == b"\n"
    oid_hashes[oid] = {"sha256": digest.hexdigest(), "bytes": size}
process.stdin.close()
assert process.wait(timeout=20) == 0
assert process.stderr.read() == b""
# Read only literal name/size filter declarations. Never import or execute synchronizer/filter.
filter_source = (ROOT / "scripts/sync_state.py").read_bytes()
tree = ast.parse(filter_source)
literal_tables = {}
for node in tree.body:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {"SECRET_NAMES", "SECRET_DIRS", "EXCLUDED_DIRS", "EXCLUDED_SUFFIXES"}:
        value = node.value
        if isinstance(value, ast.Call):
            assert isinstance(value.func, ast.Name) and value.func.id == "frozenset"
            value = value.args[0]
        literal_tables[node.target.id] = ast.literal_eval(value)
def name_size_reason(path, size):
    relative = path.relative_to(ROOT / ".cache")
    for part in relative.parts[:-1]:
        if part.lower() in literal_tables["SECRET_DIRS"]:
            return "secret directory (source-declared literal table)", "PATH_POLICY_MATCH_ONLY_NOT_ACTUAL_SKIP_LOG"
        if part.lower() in literal_tables["EXCLUDED_DIRS"]:
            return "excluded directory (source-declared literal table)", "PATH_POLICY_MATCH_ONLY_NOT_ACTUAL_SKIP_LOG"
    if any(fnmatch.fnmatchcase(path.name.lower(), pattern) for pattern in literal_tables["SECRET_NAMES"]):
        return "secret name (source-declared literal table)", "PATH_POLICY_MATCH_ONLY_NOT_ACTUAL_SKIP_LOG"
    if path.name.lower().endswith(literal_tables["EXCLUDED_SUFFIXES"]):
        return "excluded suffix (source-declared literal table)", "PATH_POLICY_MATCH_ONLY_NOT_ACTUAL_SKIP_LOG"
    if size > 25 * 1024 * 1024:
        return "too large > original25MiB", "SIZE_POLICY_MATCH_ONLY_NOT_ACTUAL_SKIP_LOG"
    return "UNKNOWN: no selected actual skip-log/content-scan proof; no content inspected beyond hashing", "UNPROVEN_NO_FILTER_CAUSAL_ATTRIBUTION"
rows = []
for state_path, record in sorted(selected.items()):
    path = record["local_path"]
    size = path.stat().st_size
    assert sha(path.read_bytes()) == record["sha256"]
    remote = objects.get(state_path)
    got = oid_hashes[remote["oid"]] if remote else None
    exact = got is not None and got["sha256"] == record["sha256"]
    if exact:
        classification, reason, reason_basis = "EXACT_AT_PINNED_LOCAL_ORIGIN_SYNC_STATE", None, None
    else:
        classification = "MISSING_AT_PINNED_LOCAL_ORIGIN_SYNC_STATE" if remote is None else "DIFFERING_AT_PINNED_LOCAL_ORIGIN_SYNC_STATE"
        reason, reason_basis = name_size_reason(path, size)
    rows.append({"state_path": state_path, "local_project_path": path.relative_to(ROOT).as_posix(), "groups": sorted(set(record["groups"])), "roles": sorted(set(record["roles"])), "local_sha256": record["sha256"], "local_bytes": size, "present": remote is not None, "blob_oid": None if remote is None else remote["oid"], "mirror_blob_sha256": None if got is None else got["sha256"], "mirror_blob_bytes": None if got is None else got["bytes"], "raw_exact": exact, "classification": classification, "filter_reason": reason, "filter_reason_basis": reason_basis, "last_normal_SYNC_temporal_class": "Presence at pinned mirror proves selected bytes are stored by that commit; exact inclusion time relative to d98 SYNC is not inferred" if exact else "UNKNOWN: d98 commit timestamp is not SYNC completion/creation proof; no mtime-as-creation inference", "debt": None if exact else "Not secure selected-publication-complete; retain local exact bytes, do not bypass filter. Ordinary later sync/read-only selected missing follow-up or approved bounded recovery recipe needed."})
summary = Counter(row["classification"] for row in rows)
out = HERE / "selected-new-kernel-frame-publication-worker-v2.json"
assert not out.exists()
report = {"status": "SELECTED_NEW_CACHE_LOCAL_MIRROR_RAW_AUDIT_ONLY", "scope": "NEW kernel static410/runtimeunion103/causal10manifest322 and frame static90/runtime66 only; manifest carriers recorded separately. Older681 closure not re-executed; frame causal243 and all artifacts beyond these manifests excluded/not expected in this audit.", "pinned_local_origin_sync_state": STATE_COMMIT, "state_commit_metadata": state_metadata, "origin_main_observed_at_start": MAIN_TRACKING_OBSERVED, "ref_observation": "Initial local origin/sync-state was f5fac. Background CRYPTO sync later advanced its tracking ref; per root retain initial immutable f5fac pin, no ref polling/network/fetch/sync/refwrites by this helper.", "last_normal_SYNC_evidence": "Root reports d98 normalSYNC up20/down0/conflict0. Exact completion timestamp unavailable. Commit d98 date is not creation cutoff, and no file mtime is treated as creation proof. Missing timing remains UNKNOWN rather than falsely post-sync/pending.", "manifest_inputs": group_inputs, "manifest_entry_count_before_dedup": 991, "carrier_count_before_dedup": 8, "selected_unique_paths": len(rows), "summary": dict(summary), "originals_local_sha256_all_manifest_pins_exact": True, "raw_blob_hash_method": "git ls-tree immutable selected prefix metadata then streaming git cat-file --batch by blobOID; raw payload hash only, no blob content dump/export/write", "filter_evidence": {"source_path": "scripts/sync_state.py", "source_sha256": sha(filter_source), "executed_or_imported": False, "classification": "Only AST literal basename/directory/suffix tables and original25MiB size. No content filtering or secret/config inspection beyond hashing; matched policy is not asserted to be actual skip cause without log."}, "rows": rows, "constraints": {"no_network_fetch_sync_ref_or_git_object_writes": True, "no_filter_override_or_encoded_blocked_content": True, "no_actual_source_HF_SAME2_memory_or_config_changes": True, "no_whole_cache_completeness_claim": True, "no_global_main_match_claim": True, "actual3_intentionally_dirty_and_uncompared": True, "root_whole_or_VEN_runtime_not_touched": True}, "audit_helper_sha256": sha(Path(__file__).read_bytes())}
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "unique_selected": len(rows), "summary": dict(summary), "not_exact": [{"path": row["state_path"], "reason": row["filter_reason"], "bytes": row["local_bytes"]} for row in rows if not row["raw_exact"]]}))
