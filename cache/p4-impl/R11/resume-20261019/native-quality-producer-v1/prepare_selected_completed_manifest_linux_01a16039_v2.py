"""Retain immutable selected551 and add only explicitly completed local artifacts."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
N = Path(__file__).resolve().parent
F = ROOT / ".cache/brain-design/quality-uplift-20261022/actual-b8-owner-cache5-v1/finite-causal6-v1"
D = ROOT / ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
KCF = N / "funding-native-provenance-cutset-v1/defining-birth-seal-handoff-addendum-independent-r11-v1.json"
RELEASE_GUARDS = {
    F.parent / "actual-guard-finite-causal5-root-v2.json",
    F.parent / "actual-guard-finite-causal4-root-v3.json",
}
OLD = N / "selected-completed-cohort-b8-causal-scope-linux-01a16039-v1-manifest.json"
OUT = N / "selected-completed-cohort-b8-causal-scope-linux-01a16039-v2-manifest.json"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


assert not OUT.exists()
assert sha(OLD) == "01b57a1e0f315a70c7cdb4551edfb902e060ee68b83e255ecf1c4bab1e9ab756"
previous = read(OLD)
assert len(previous["entries"]) == previous["selected_unique_count"] == 551
rows = {}
for entry in previous["entries"]:
    path = (ROOT / entry["local_path"]).resolve()
    assert path.is_relative_to(ROOT) and sha(path) == entry["expected_sha256"], entry["local_path"]
    assert path.stat().st_size == entry["bytes"]
    assert entry["local_path"] not in rows
    rows[entry["local_path"]] = entry
old_paths = set(rows)
inputs = {}


def add(path, group, expected=None, origin="root-named completed artifact"):
    path = path.resolve()
    assert path.is_relative_to(ROOT) and path.is_file() and not path.is_symlink()
    assert path.is_relative_to(F) or path.is_relative_to(D) or path == KCF.resolve() or path in {p.resolve() for p in RELEASE_GUARDS}, path
    rel = path.relative_to(ROOT).as_posix()
    assert rel.startswith(".cache/") and ".claude" not in path.parts
    digest = sha(path)
    if expected is not None:
        assert digest == expected, rel
    inputs[group] = inputs.get(group, 0) + 1
    if rel in rows:
        row = rows[rel]
        assert row["expected_sha256"] == digest, rel
        if group not in row["groups"]:
            row["groups"].append(group)
        if origin not in row["pin_origins"]:
            row["pin_origins"].append(origin)
    else:
        rows[rel] = {"local_path": rel, "remote_path": "cache/" + rel.removeprefix(".cache/"),
            "ref": "sync-state", "expected_sha256": digest, "bytes": path.stat().st_size,
            "groups": [group], "pin_origins": [origin]}


def files(base, names, group):
    for name in names:
        add(base / name, group)


def pinset(path, expected, count, group):
    assert sha(path) == expected
    pins = read(path)
    assert len(pins) == count
    add(path, group, expected)
    for rel, pin in pins.items():
        add(F / rel, group, pin["sha256"], path.relative_to(ROOT).as_posix() + "::" + rel)


pinset(F / "continuation-v2/evidence-pins-v2.json", "65f69aa03fa8ee476f9f1fb61886fcaf49fb0145c51168fcff7dab6af181e6f4", 40, "causal5_closed_metadata40")
files(F / "continuation-v2", [
    "preparation-packet-v2.json", "preparation-completed-root-source-harness-review-v2.json",
    "source-harness-metadata-independent-peer-linux-01a16039-v1.json",
    "review_source_harness_independent_linux_01a16039_v1.py", "review_preparation_root_v2.py",
    "runtime-root-release-v2.json", "runtime-root-release-v2-attempt2.json", "release_runtime_root_v2.py",
    "finalize_root_release_packet_pin_attempt2.py", "review_preparation_root_pins_STOP_v2.py",
    "completed-execution-auditor-prepared-independent-linux-01a16039-v2.json",
    "prepare_completed_auditor_independent_linux_01a16039_v2.py", "audit_first_terminal_root_v2.py",
    "first-runtime-RED-completed-root-review-v2.json", "completed-execution-independent-peer-linux-01a16039-v2.json",
    "completed-execution-BC02-metadata-diagnosis-independent-peer-linux-01a16039-v2.json",
], "causal5_closed_reviews_release_execution")
files(F, ["audit_causal5_continuation_completed_independent_linux_01a16039_v2.py", "BC02-first-oracle-diagnosis-worker-v2.json"], "causal5_closed_peer_diagnosis")

pinset(F / "continuation-v3/evidence-pins-v3.json", "b2efa58c31415dbc03d8e4a375366b2e30ee23db038b7d1fe4255a4b4991b163", 10, "causal4_closed_metadata10")
files(F / "continuation-v3", [
    "preparation-packet-v3.json", "preparation-completed-root-source-harness-review-v3.json",
    "source-harness-metadata-independent-peer-linux-01a16039-v3.json", "review_preparation_root_v3.py",
    "review_source_harness_independent_linux_01a16039_v3.py", "runtime-root-release-v3.json",
    "release_runtime_root_v3.py", "audit_terminal_root_v3.py", "runtime-completed-root-review-v3.json",
    "prepare_completed_auditor_independent_linux_01a16039_v3.py",
    "completed-execution-auditor-prepared-independent-linux-01a16039-v3.json",
    "completed-execution-independent-peer-linux-01a16039-v3.json",
    "completed-execution-BC06-metadata-diagnosis-independent-peer-linux-01a16039-v3.json",
], "causal4_closed_reviews_release_execution")
files(F, ["audit_causal4_continuation_completed_independent_linux_01a16039_v3.py"], "causal4_completed_auditor")
for relative, terminal_sha, group in [
    ("continuation-runtime-v2/epoch-1792663879690590200", "d302aa4a48af7a8e54f3e7c8666c347c51a8abac538ca3e8f178b9de11a27d0e", "causal5_completed_RED_epoch"),
    ("continuation-runtime-v3/epoch-1792664781161521300", "ea9a6fdb189cff3798fd5967e7391c2167de29766a25ac0a04d3ab373e06d0b8", "causal4_completed_RED_epoch"),
]:
    epoch = F / relative
    assert sha(epoch / "terminal.json") == terminal_sha
    release = read(epoch / "root-release.json")
    guard = Path(release["actual_guard_path"]).resolve()
    assert guard in {p.resolve() for p in RELEASE_GUARDS}
    add(guard, "causal_completed_released_historical_guard_metadata", release["actual_guard_sha256"])
    for path in sorted(epoch.rglob("*")):
        if path.is_file():
            add(path, group)
add(F / "six-once-only-first-oracle-observations-root-v1.json", "six_actual_oracles_official_three_aggregate", "ca75117559c4e24b10f07113cea4c117cd349a4799e9773b2dd71eacad6157f2")

files(D, [
    "scope-stage-runtime-RED-completed-root-review-v1.json", "scope-stage-runtime-completed-independent-execution-peer-r11-v1.json",
    "scope-stage-RED-raw-observation-peer-addendum-r11-v1.json", "scope-stage-runtime-root-release-v1.json",
    "actual-guard-scope-stage-root-v1.json", "scope-stage-independent-execution-auditor-prepared-r11-v1.json",
], "duration_SCOPE_completed_RED_reviews_release")
scope_epoch = D / "scope-stage-runtime/epoch-1792664267269334200"
assert sha(scope_epoch / "terminal.json") == "675b06d07f9c6b66b8ff344e2b8e8076ea6847d203196bfb9e7e29dfbd105e4b"
for path in sorted(scope_epoch.rglob("*")):
    if path.is_file():
        add(path, "duration_SCOPE_completed_RED_epoch")
add(D / "scope-stream-source-complexity-diagnosis-worker-v1.json", "duration_SCOPE_source_only_diagnosis", "792697bc16f4bde9f2408b8746fa61b03337cc257a27d5cb656204ab38a0802d")
add(KCF, "KCF_defining_birth_seal_handoff_addendum", "1a9bed9ec8d4b50c5b47a8f72b22df5314f511dbb8e8021305350f61e8f08f90")

entries = [rows[path] for path in sorted(rows)]
assert all(row["local_path"] != "docs/HANDOFF.md" and "claude-memory/" not in row["local_path"] for row in entries)
assert sum(row["ref"] == "main" for row in entries) == 2
assert sha(OLD) == "01b57a1e0f315a70c7cdb4551edfb902e060ee68b83e255ecf1c4bab1e9ab756"
report = {
    "kind": "SELECTED_COMPLETED_LOCAL_PUBLICATION_PREPARATION_V2",
    "status": "LOCAL_ONLY_FINAL_COMPLETED_PRIVATE_ARTIFACTS_PINNED_PENDING_WHOLE_FINAL_CHECKPOINT_AND_ROOT_NORMAL_SYNC0",
    "selected_unique_count": len(entries), "entries": entries,
    "previous551_manifest_path": OLD.relative_to(ROOT).as_posix(), "previous551_manifest_sha256": sha(OLD),
    "retained_original551_raw_exact": True, "retained_original551_count": 551,
    "added_unique_files": len(set(rows) - old_paths), "new_group_input_counts": inputs,
    "old_manifest_modified_or_old_selection_dropped": False,
    "scope": [
        "Original551 retained by exact local path/raw SHA, with only explicit completed new causal5/causal4 metadata, two terminal epochs and root/peer/diagnoses/aggregate added.",
        "Six distinct actual reached first oracles across three RED epochs; official credits remain only BC03/04/05=3, old01/02/06 official zeros retained. No runtime retry or donation is implied.",
        "Completed duration SCOPE stage RED epoch/root/peer/addendum and source-only complexity diagnosis only. Original46 per ARM leg remain; no partial SCOPE completion credit or patch grant.",
        "Exact single KCF defining-birth-seal handoff addendum only; no broad KCF cache traversal.",
    ],
    "pending_final_checkpoint_marker": {
        "current_HF_selected": False, "current_SAME2_selected": False,
        "ongoing_whole_artifacts_selected_or_read": False,
        "reason": "Root whole remains running/frozen. Only after root terminal and checkpoint announcement may exact completed whole8/current HF/SAME2/raw-HF recovery recipes be added in a new immutable manifest.",
    },
    "pinned_main": None, "pinned_origin_main": None, "pinned_sync_state": None,
    "remote_or_mirror_publication_claim": False, "all_cache_completeness_claim": False,
    "future_remote_audit_gate": "WAIT root normalSYNC exit0 and explicit immutable main/sync-state refpins after final checkpoint; do not sync or inspect refs from this preparation.",
    "operations": "Only explicit completed local paths and old551 raw-hash verification; no product/import/collection/tests/containers/actual-HF-SAME2 writes/Git/sync/remote/router/partial-current-whole reads.",
    "helper_sha256": sha(Path(__file__)),
    "pre_final_local_metadata_draft_preserved": "selected-completed-manifest-v2-history/before-two-released-guard-metadata-pins/; prior729 draft was not published or audited remotely, and two exact completed release guard metadata files complete the final selection.",
}
OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "selected": len(entries), "retained551": True, "new_unique": len(set(rows) - old_paths)}))
