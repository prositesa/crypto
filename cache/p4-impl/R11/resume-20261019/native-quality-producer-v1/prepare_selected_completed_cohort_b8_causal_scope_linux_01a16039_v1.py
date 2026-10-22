"""Prepare an explicitly bounded LOCAL manifest; no publication or runtime audit."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
N = ROOT / ".cache/p4-impl/R11/resume-20261019/native-quality-producer-v1"
Q = ROOT / ".cache/brain-design/quality-uplift-20261022"
C = Q / "original-record-cohort-v1/current-adoption-doc-only-v1"
B = Q / "actual-b8-owner-cache5-v1"
F = B / "finite-causal6-v1"
D = ROOT / ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
G = ROOT / ".cache/linux-gate/R11-RECORDED-COHORT-FOCUS-B/run-0001"
OUT = N / "selected-completed-cohort-b8-causal-scope-linux-01a16039-v1-manifest.json"
ACTUAL2 = {
    "src/trader_domain/brain_calibration_cohort.py": "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399",
    "tests/unit/brain/test_calibration_cohort.py": "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177",
}
EXTERNAL7 = {
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/packet.json",
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/root-review-01a16039.json",
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/base-pins.json",
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/current-adoption-doc-only-root-grant-v1.json",
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/source/src/trader_domain/brain_calibration_cohort.py",
    ".cache/brain-design/quality-uplift-20261022/original-record-cohort-v1/source/tests/unit/brain/test_calibration_cohort.py",
    ".cache/p4-impl/R11/resume-20261019/native-quality-producer-v1/conditional-cohort-adoption-current-closure-worker-v1.json",
}
rows: dict[str, dict[str, object]] = {}
input_counts: Counter[str] = Counter()


def load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def add(path: Path, group: str, expected: str | None = None, origin: str = "explicit completed selection") -> None:
    path = path.resolve()
    rel = local(path)
    assert rel in ACTUAL2 or rel in EXTERNAL7 or any(path.is_relative_to(base) for base in (C, B, D, G)), rel
    assert not any(part in {".git", ".claude", "claude-memory"} for part in path.parts), rel
    assert path.is_file() and not path.is_symlink(), rel
    assert "actual2-whole-" not in path.name and "whole-host" not in path.name, rel
    value = sha(path)
    if expected is not None:
        assert value == expected, (rel, value, expected)
    input_counts[group] += 1
    kind = "main" if rel in ACTUAL2 else "sync-state"
    remote = rel if kind == "main" else rel.removeprefix(".cache/")
    remote = remote if kind == "main" else "cache/" + remote
    old = rows.get(rel)
    if old is None:
        rows[rel] = {
            "local_path": rel,
            "remote_path": remote,
            "ref": kind,
            "expected_sha256": value,
            "bytes": path.stat().st_size,
            "groups": [group],
            "pin_origins": [origin],
        }
    else:
        assert old["expected_sha256"] == value, rel
        if group not in old["groups"]:
            old["groups"].append(group)
        if origin not in old["pin_origins"]:
            old["pin_origins"].append(origin)


def files(base: Path, names: list[str], group: str) -> None:
    for name in names:
        add(base / name, group)


def pinset(base: Path, name: str, group: str, count: int) -> None:
    path = base / name
    pins = load(path)
    assert isinstance(pins, dict) and len(pins) == count, (name, len(pins))
    add(path, group)
    for rel, pin in pins.items():
        expected = pin if isinstance(pin, str) else pin["sha256"]
        add(base / rel.replace("\\", "/"), group, expected, f"{local(path)}::{rel}")


def snapshot(base: Path, pins_path: Path, count: int, group: str) -> None:
    pins = load(pins_path)
    assert isinstance(pins, dict) and len(pins) == count
    add(pins_path, group)
    for rel, value in pins.items():
        add(base / rel, group, value, f"{local(pins_path)}::{rel}")


assert not OUT.exists()
prior_path = N / "selected-latest-whole-arm9-b8-kcf-learning-worker-v1-manifest.json"
prior_audit = N / "selected-latest-whole-arm9-b8-kcf-learning-worker-v1-audit.json"
assert sha(prior_path) == "de8e6d8f71428537cd1a3db01509e7b50ae69e303a423e26f96fd4fb52782550"
assert sha(prior_audit) == "668f12c22ebcd030e19a653eea80a956bfa39c5b3d2773d9fee9efb6dd5b3a51"
prior = load(prior_path)
assert prior["selected_unique_count"] == len(prior["entries"]) == 391
prior_rows = {row["local_path"]: row for row in prior["entries"]}

# The only current actual source read here is hash-only for these two closed files.
for rel, expected in ACTUAL2.items():
    add(ROOT / rel, "cohort_current_actual2", expected)

pinset(C, "evidence-pins.json", "cohort_closed_source_static52", 52)
files(C, ["source-static-packet.json", "source-static-completed-root-review-v1.json", "source-static-independent-peer-r11-v1.json"], "cohort_closed_source_static_pair")
packet = load(C / "source-static-packet.json")
assert {pin["path"] for pin in packet["external_pins"].values()} == EXTERNAL7
for pin in packet["external_pins"].values():
    add(ROOT / pin["path"], "cohort_named_external7", pin["sha256"], "source-static-packet.external_pins")
files(C, [
    "actual2-pre-adoption-root-claim-v1.json", "actual2-focus-before-root-v1.json",
    "actual2-focus-host-result-root-v1.json", "actual2-focus-host.stdout.txt", "actual2-focus-host.stderr.txt",
    "actual2-focus-completed-root-review-v1.json", "actual-focused-independent-completed-peer-r11-v1.json",
    "actual2-focus-checkpoint-and-whole-claim-root-v1.json", "actual2-focus-checkpoint-sync-attempt1.json",
    "actual2-focus-checkpoint-sync-attempt1.stdout.txt", "actual2-focus-checkpoint-sync-attempt1.stderr.txt",
    "adopt_and_run_actual2_focus_root_v1.py", "audit_actual2_focus_completed_root_v1.py",
    "audit_normal_completed_independent_r11_v1.py", "checkpoint_actual2_focus_whole_claim_root_v1.py",
    "sync_actual2_focus_checkpoint_root_v1.py",
], "cohort_closed_focus_checkpoint_sync")
files(G, ["pytest-B.log", "summary.json"], "cohort_closed_focus_raw2")

pinset(B, "continuation-harness-evidence-pins-v2.json", "B8_continuation_metadata51", 51)
pinset(B, "test-repair-evidence-pins-v1.json", "B8_test_repair76", 76)
snapshot(B / "source-v2", B / "source-pins-final-v2.json", 29, "B8_source_v2_29")
snapshot(B / "frozen-source-v2", B / "source-pins-final-v2.json", 29, "B8_frozen_v2_29")
snapshot(B / "runtime-source-v2", B / "runtime-input-pins-v2.json", 30, "B8_runtime_v2_30")
files(B, [
    "runtime-continuation-harness-preparation-v2.json", "runtime-continuation-harness-completed-root-metadata-review-v2.json",
    "runtime-continuation-harness-independent-metadata-review-worker-v1.json", "runtime-continuation-root-release-v2.json",
    "actual-guard-continuation-root-v2.json", "runtime-continuation-completed-root-review-v2.json",
    "continuation-runtime-completed-independent-peer-r11-v2.json", "audit_continuation_completed_independent_r11_v2.py",
    "audit_continuation_terminal_root_v2.py", "test-expectation-repair-source-static-packet-linux-01a16039-v1.json",
    "test-repair-source-static-completed-root-review-v1.json", "test-repair-source-static-independent-peer-r11-v1.json",
], "B8_closed_continuation_reviews_release")
continuation = B / "continuation-runtime-v2/epoch-1792662468954753300"
assert sha(continuation / "terminal.json") == "5a2423162bca9fb3a37ef7e14a540d98829b2f00d7656d280aabd447f23e9832"
for path in sorted(continuation.rglob("*")):
    if path.is_file():
        add(path, "B8_closed_continuation_epoch")

# Original RED is an explicit retained baseline; no earlier source tree is silently imported.
oldred = load(B / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
for key in ("artifacts", "external_basis"):
    assert key in oldred, sorted(oldred)
    for rel, pin in oldred[key].items():
        expected = pin if isinstance(pin, str) else pin["sha256"]
        add(B / rel, "B8_original_failed65_named_basis", expected, f"original RED packet::{key}")
files(B, ["runtime-first-RED-completed-packet-linux-01a16039-v1.json", "runtime-first-RED-completed-root-review-v1.json", "runtime-first-RED-independent-execution-peer-r11-v1.json"], "B8_original_failed65_closed_reviews")

pinset(F, "evidence-pins-v1.json", "finite6_original_preparation203", 203)
files(F, [
    "preparation-packet-v1.json", "preparation-completed-root-source-harness-review-v1.json",
    "preparation-independent-source-harness-review-worker-v1.json", "runtime-root-release-v1.json",
    "first-runtime-RED-completed-root-review-v1.json", "completed-execution-independent-peer-linux-01a16039-v1.json",
    "completed-execution-metadata-diagnosis-independent-peer-linux-01a16039-v1.json",
    "audit_completed_execution_linux_01a16039_v1.py", "independent-execution-auditor-prepared-linux-01a16039-v1.json",
    "BC01-first-oracle-diagnosis-worker-v1.json", "diagnose_BC01_first_oracle_worker_v1.py",
    "audit_first_terminal_root_v1.py",
], "finite6_first_RED_closed_reviews_diagnosis")
add(B / "actual-guard-finite-causal6-root-v1.json", "finite6_completed_historical_guard")
finite_epoch = F / "runtime/epoch-1792662809654163700"
assert sha(finite_epoch / "terminal.json") == "07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2"
for path in sorted(finite_epoch.rglob("*")):
    if path.is_file():
        add(path, "finite6_first_RED_completed_epoch")

pinset(D, "scope-stage-preparation-evidence-pins-linux-v1.json", "duration_SCOPE_stage_prep20", 20)
files(D, ["scope-stage-preparation-packet-linux-v1.json", "scope-stage-independent-source-harness-review-worker-v1.json", "scope-stage-completed-root-metadata-review-v1.json"], "duration_SCOPE_stage_closed_metadata_pair")

# Root-announced anchors constrain selection; no arbitrary package recursion.
anchors = {
    C / "source-static-completed-root-review-v1.json": "44f8", C / "source-static-independent-peer-r11-v1.json": "ad42",
    C / "actual2-focus-before-root-v1.json": "0e73", C / "actual2-focus-host-result-root-v1.json": "b890",
    C / "actual2-focus-completed-root-review-v1.json": "d761", C / "actual-focused-independent-completed-peer-r11-v1.json": "624b",
    C / "actual2-focus-checkpoint-and-whole-claim-root-v1.json": "c4ca", C / "actual2-focus-checkpoint-sync-attempt1.json": "2987",
    B / "runtime-continuation-completed-root-review-v2.json": "113f", B / "continuation-runtime-completed-independent-peer-r11-v2.json": "25ef",
    F / "first-runtime-RED-completed-root-review-v1.json": "5484", F / "completed-execution-independent-peer-linux-01a16039-v1.json": "829a",
    F / "completed-execution-metadata-diagnosis-independent-peer-linux-01a16039-v1.json": "448e",
    D / "scope-stage-preparation-packet-linux-v1.json": "0bd3", D / "scope-stage-independent-source-harness-review-worker-v1.json": "664f",
    D / "scope-stage-completed-root-metadata-review-v1.json": "e6eb1cf4a0d95beb67363d73ac96c5015e05a98a06957dcdbbfd0f9b7a093026",
}
for path, prefix in anchors.items():
    assert sha(path).startswith(prefix), local(path)
    assert local(path) in rows

overlap = [rel for rel in rows if rel in prior_rows and rows[rel]["expected_sha256"] == prior_rows[rel]["expected_sha256"]]
changed = [rel for rel in rows if rel in prior_rows and rows[rel]["expected_sha256"] != prior_rows[rel]["expected_sha256"]]
entries = [rows[key] for key in sorted(rows)]
group_counts = Counter(group for row in entries for group in row["groups"])
assert all(row["ref"] == "sync-state" or row["local_path"] in ACTUAL2 for row in entries)
report = {
    "kind": "SELECTED_COMPLETED_LOCAL_PUBLICATION_PREPARATION",
    "status": "LOCAL_RAW_PINS_READY_ONLY_FUTURE_POST_CHECKPOINT_NORMAL_SYNC_AUDIT_PENDING",
    "author": "/root/linux_mail_review / SAME R11 /01a16039",
    "selected_unique_count": len(entries),
    "group_input_counts": dict(input_counts),
    "group_unique_counts": dict(group_counts),
    "entries": entries,
    "prior391_comparison_only_no_automatic_import": {
        "path": local(prior_path), "sha256": sha(prior_path), "audit_path": local(prior_audit), "audit_sha256": sha(prior_audit),
        "previous_count": 391, "same_path_and_raw_hash_overlap": len(overlap), "same_path_different_raw_hash": changed,
        "new_selected_paths_not_in_prior": len(entries) - len(overlap) - len(changed),
        "old_rows_imported_solely_due_to_prior_membership": 0,
    },
    "root_announced_closed_anchor_pins": {local(path): sha(path) for path in anchors},
    "scope": [
        "Current actual cohort2 69c/2d5 hash-only plus named closed source/static52+external7/focus78/checkpoint/normal-sync receipt.",
        "B8 v2 source29/frozen29/runtime30, exact continuation metadata and completed 201 fresh cases /603 phase reports; AMD-A original63+fresh3 is cross-epoch union66, never one66 run.",
        "Finite6 first RED: original203 preparation basis plus completed BC01 raw and independent diagnosis. Original STOP/zero remains; five cases not run. No pending continuation added.",
        "Duration two-SCOPE stage preparation20 plus closed metadata pair. No stage runtime or source981 snapshot content imported; registered historical pin manifests remain references only.",
        "Dedup by exact local path+raw hash; equal bytes at distinct mirror paths remain distinct required publication targets.",
    ],
    "excluded_pending_checkpoint_marker": {
        "current_HANDOFF_selected": False, "current_SAME2_selected": False,
        "reason": "Actual whole is still frozen/running. Root will create final HF/SAME2 checkpoint separately; historical completed freeze/guard JSON may contain prior hash-only pins without selecting those mutable files.",
        "ongoing_whole_files_selected_or_read": False,
        "unreleased_finite_continuation_or_duration_stage_runtime_selected": False,
        "all_cache_completeness_or_remote_publication_claim": False,
    },
    "pinned_main": None, "pinned_origin_main": None, "pinned_sync_state": None,
    "future_audit_contract": "Only after root announces completed normalSYNC exit0 and exact main/sync-state refpins: compare these raw local pins to those immutable refs. No remote/mirror/Git lookup was done here. Preserve missing/mismatch; no filter bypass or automatic newline equivalence.",
    "operations": "Explicit closed local metadata/source2 hash-only/selected raw hashes only. No actual/HF/SAME2 writes, Git/sync/ref/network/router/provider/model/account/product import/collection/runtime or partial whole reads.",
    "preparation_helper_sha256": sha(Path(__file__)),
    "preparation_metadata_STOP_preserved": {
        "path": local(N / "selected-completed-cohort-b8-causal-scope-preparation-history/stop-v1/stop-receipt.json"),
        "reason": "Initial strict path allowlist stopped at the first explicitly pinned external cohort basis. Extended only exact seven named paths, without arbitrary cache traversal.",
        "manifest_or_runtime_had_executed": False,
    },
}
OUT.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": local(OUT), "sha256": sha(OUT), "selected": len(entries), "prior391_same_raw_overlap": len(overlap), "different_prior_paths": changed}))
