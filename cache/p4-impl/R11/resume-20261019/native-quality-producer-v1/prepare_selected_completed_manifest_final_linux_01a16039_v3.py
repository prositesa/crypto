"""Final LOCAL selected pins after root checkpoint; remote audit remains gated."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
N = Path(__file__).resolve().parent
C = ROOT / ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/current-adoption-doc-only-v1"
D = ROOT / ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
G = ROOT / ".cache/linux-gate/R11-RECORDED-COHORT-CANONICAL/run-0001"
S = D / "scope-stream-cache2-v1"
OLD = N / "selected-completed-cohort-b8-causal-scope-linux-01a16039-v2-manifest.json"
OUT = N / "selected-completed-final-checkpoint-linux-01a16039-v3-manifest.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
assert not OUT.exists()
assert sha(OLD) == "a8a519bef512c68eb66aa3dad7b7a3026e8c0aebf3dc15e8fefaa7c916d13b59"
previous = read(OLD)
assert previous["selected_unique_count"] == len(previous["entries"]) == 731
rows = {}
for row in previous["entries"]:
    path = ROOT / row["local_path"]
    assert sha(path) == row["expected_sha256"] and path.stat().st_size == row["bytes"]
    rows[row["local_path"]] = row
old_paths = set(rows)


def add(path, group, expected=None):
    path = path.resolve()
    assert path.is_relative_to(ROOT) and path.is_file() and not path.is_symlink()
    rel = path.relative_to(ROOT).as_posix()
    assert rel.startswith(".cache/") and ".claude" not in path.parts
    digest = sha(path)
    if expected:
        assert digest == expected, rel
    if rel not in rows:
        rows[rel] = {"local_path": rel, "remote_path": "cache/" + rel.removeprefix(".cache/"), "ref": "sync-state",
            "expected_sha256": digest, "bytes": path.stat().st_size, "groups": [group],
            "pin_origins": ["root-announced completed final checkpoint"]}
    elif group not in rows[rel]["groups"]:
        assert rows[rel]["expected_sha256"] == digest
        rows[rel]["groups"].append(group)


for name in ["actual2-whole-before-root-v1.json", "actual2-whole-host-result-root-v1.json", "actual2-whole-host.stdout.txt", "actual2-whole-host.stderr.txt"]:
    add(C / name, "completed_whole_immutable8")
for name in ["summary.json", "pytest-A.log", "pytest-B.log", "tools.log"]:
    add(G / name, "completed_whole_immutable8")
add(C / "actual2-whole-completed-root-audit-v1.json", "completed_whole_dual_review", "c4b6b56df75a731bdd837c5f58f58a94d714173ae37a1d5c3383c57ae3631896")
add(C / "whole-independent-completed-peer-r11-v1.json", "completed_whole_dual_review", "5f3c84b0bf47c833b4d228aa0f3cd41f5dfd9b8aec1af5a237e2cac272993787")
add(C / "whole-and-parallel-final-checkpoint-root-v1.json", "final_checkpoint_pair", "2b4819857035d6fa73ba39052485c29f87104ec7f4d153d484d5bcd5e894f7b1")
stop_checkpoint_path = C / "final-scanner-STOP-checkpoint-root-v1.json"
add(stop_checkpoint_path, "final_checkpoint_pair", "a54f5262bc0ff84f7a88093eb41beff73a6aa5a59d5bbdfb7e137099728b5477")
for name in ["cohort-whole-epoch95036-HF-raw-recovery-root-v1.json", "cohort-final-HF-raw-recovery-root-v1.json", "cohort-final-STOP-HF-raw-recovery-root-v1.json"]:
    add(N / name, "exact_HF_raw_recovery_recipes3")
assert sha(N / "cohort-final-STOP-HF-raw-recovery-root-v1.json") == "3408ea18fbdc58e7defb105a27af8d86f1912d8da50c35b23343f721ee1ca7ef"

add(S / "source-static-PREP-packet-worker-v1.json", "scanner_STOP_explicit_packet_report_currentpreimages2", "32096a000bc161d1446443735b6efd3da8defa0774a19b5af4809791d9a5d455")
add(S / "source-countermodel-and-preimage-review-worker-v1.json", "scanner_STOP_explicit_packet_report_currentpreimages2", "7d8d9dbe999574c852a2c5be88415c2e5335f56112244c565de7812219885829")
add(S / "preparation-evidence-pins-worker-v1.json", "scanner_STOP_explicit_packet_report_currentpreimages2", "86dccfa35afb3f51e1e8a7aa7822c72cf52a97969f04fed54da2ed1c92f136ae")
pins = read(S / "preparation-evidence-pins-worker-v1.json")["pins"]
current2 = [pin for pin in pins if "/preimages/current/" in pin["path"]]
assert len(current2) == 2
for pin in current2:
    add(ROOT / pin["path"], "scanner_STOP_explicit_packet_report_currentpreimages2", pin["sha256"])

stop_checkpoint = read(stop_checkpoint_path)
final_pins = stop_checkpoint["HF_SAME2_after_pins"]
memory_dir = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
expected_paths = {ROOT / "docs/HANDOFF.md", memory_dir / "MEMORY.md", memory_dir / "project_ai-trader-desktop.md"}
assert {Path(path) for path in final_pins} == expected_paths
for offered, digest in final_pins.items():
    path = Path(offered)
    assert sha(path) == digest
    is_hf = path == ROOT / "docs/HANDOFF.md"
    rel = "docs/HANDOFF.md" if is_hf else str(path)
    row = {"local_path": rel, "remote_path": "docs/HANDOFF.md" if is_hf else "claude-memory/" + path.name,
        "ref": "main" if is_hf else "sync-state", "expected_sha256": digest,
        "bytes": path.stat().st_size, "groups": ["final_current_HF_SAME2_hash_only"],
        "pin_origins": ["final-scanner-STOP-checkpoint-root-v1.json::HF_SAME2_after_pins"],
        "local_memory_content_copied": False}
    if is_hf:
        recipe_path = N / "cohort-final-STOP-HF-raw-recovery-root-v1.json"
        recipe = read(recipe_path)
        raw = path.read_bytes()
        canonical = raw.replace(b"\r\n", b"\n")
        assert hashlib.sha256(canonical).hexdigest() == recipe["canonical_LF_sha256"]
        offsets = set(recipe["CR_before_canonical_LF_offsets"])
        assert all(canonical[index] == 10 for index in offsets)
        restored = b"".join((b"\r" if index in offsets else b"") + bytes([value]) for index, value in enumerate(canonical))
        assert restored == raw and recipe["raw_sha256"] == digest and recipe["raw_bytes"] == len(raw)
        row["remote_expected_canonical_LF_sha256"] = recipe["canonical_LF_sha256"]
        row["exact_raw_recovery_recipe"] = recipe_path.relative_to(ROOT).as_posix()
        row["exact_raw_recovery_recipe_sha256"] = sha(recipe_path)
    assert rel not in rows
    rows[rel] = row

assert sha(OLD) == "a8a519bef512c68eb66aa3dad7b7a3026e8c0aebf3dc15e8fefaa7c916d13b59"
entries = [rows[path] for path in sorted(rows)]
assert len(entries) == 754
report = {
    "status": "FINAL_LOCAL_SELECTED_PINS_PREPARED_WAIT_ROOT_NORMAL_SYNC0_AND_IMMUTABLE_REF_PINS",
    "selected_unique_count": len(entries), "entries": entries,
    "previous731_manifest_path": OLD.relative_to(ROOT).as_posix(), "previous731_manifest_sha256": sha(OLD),
    "retained731_raw_exact": True, "new_unique": len(set(rows) - old_paths),
    "root_announced_final_main": "0729a0bf7c3498be3a2df227fe931a7a50222115",
    "root_announced_final_parent": "abac79a1468cd6814b31877ebfc161a104794862",
    "main_ref_verified_or_sync_state_ref_pinned_here": False,
    "scope": "731 retained + exact completed whole8 + dualreviews2 + checkpoints2 + current HF/SAME2 hash-only3 + rawHFrecipes3 + scanner STOP packet/report/manifest/currentpreimages2=5. No private duplicate preimages or scanner candidate claim.",
    "whole_result_scope": "Original whole dual closed GREEN with pre-existing known failure/collection/skip debt retained; no tests rerun by this preparation.",
    "scanner_scope": "STOP/unaccepted countermodel/no candidate/no statics/no runtime; only explicit current preimages2 selected. Evidence manifest references additional historical files without selecting them implicitly.",
    "HF_remote_comparison": "Current main HF may be canonical LF. Match remote canonical SHA and reconstruct exact local raw via the selected final STOP recipe; never call unequal raw bytes equal without that proof. Historical two recipes remain separately pinned.",
    "memory_mapping": "Existing SAME2 files hashed in place; only absolute local path/hash and sync-state:claude-memory/name mapping recorded. No memory copy or alternate memory created.",
    "remote_audit_gate": "Do not inspect/fetch/compare remote yet. Root must announce normalSYNC exit0 and exact main/sync-state refs; audit matching published immutable refs once, preserve missing/mismatch and no filter bypass.",
    "pinned_sync_state": None, "remote_publication_verified": False, "all_cache_completeness_claim": False,
    "operations": "Only bounded completed local artifact hashes and final declared HF/SAME2 hashes/recipe verification. No product/import/collection/runtime/actual/HF/SAME2 writes/Git/sync/network/router or partial whole reads.",
    "helper_sha256": sha(Path(__file__)),
}
OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "selected": len(entries), "retained731": True, "new_unique": len(set(rows) - old_paths)}))
