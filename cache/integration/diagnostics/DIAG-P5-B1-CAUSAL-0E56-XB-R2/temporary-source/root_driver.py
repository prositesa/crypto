"""Root-only thin caller of the existing official five-node DIAG API.

Root prepares a NEW dedicated detached diagnostic worktree before this caller.
This script stages exactly three disclosed untracked observer files, executes no
pre-gate/collection/qualification machinery, and leaves owned evidence for Root's
normal terminal archive/removal. Never point it at an active final freeze.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
HEAD = "0e56c4af5fbeedd84bb8227741dd089840a12eff"
TREE = "00c8f0ce52cf039b480de364abfd1b230cca2dba"
WORKFLOW_PINS = {
    "qualify.py": "53c3dd916d70f6f16006e7e3275bca918d7482663fd1dd863a3702b4c31c73be",
    "run_with_receipt.py": "a64d182f0f8994c3f5c78d376a1b10e7c809155d6ad3bd60118fd8182e7c32be",
}
STAGING = {
    "conftest.py": ("loader_conftest.py", "95eff05fb101348c559a7b3a0299ff6a1ff78e29aee60d3d7d33e74d8cd6d59e"),
    "tests/support/native_b1_causal_plugin.py": ("native_b1_causal_plugin.py", "e485e6e9c16f679c2f8e53ca9848d510328e9dc6af2b24d5a9251adccb63d851"),
    "tests/support/native_b1_guard_capture.py": ("guard_capture.py", "18a364cc16bdd85af2229e3ac12d11f873243a1300868bdeb94a5a7ed5a7a80f"),
}
NODES = (
    "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]",
    "tests/sim/test_campaign_ex.py::test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary",
    "tests/sim/test_campaign_ex.py::test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id",
    "tests/unit/store/test_system_incremental_after_own_full.py::test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes[none]",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_volatile_publication_before_full_is_judged_by_content[probe]",
)


def observer_completeness(output):
    selected = {}
    for line in (output / "diagnostic.stdout.txt").read_text(encoding="utf-8").splitlines():
        _before, marker, value = line.partition("P5-B1-CAUSAL ")
        if not marker:
            continue
        try:
            row = json.loads(value)
        except json.JSONDecodeError:
            continue  # Source/traceback snippets are not emitted observer JSON.
        if type(row) is dict and row.get("schema") == "p5-native-b1-causal-v1" and row.get("stage") == "ORIGINAL_CALL_REPORT" and row.get("nodeid") in NODES:
            selected[row["nodeid"]] = row
    failures = []
    if set(selected) != set(NODES):
        failures.append("missing_original_observer_nodes")
    expected_returns = {"census": ("query.finish", "query.original_clock"), "market": ("market.observation", "market.original_status", "market.view_verdict"), "system": ("system.capture", "runtime.run_system"), "clock": ("clock.probe", "clock.refresh_result")}
    for node, row in selected.items():
        if row.get("observer_errors") or row.get("overflow"):
            failures.append(node + ":observer_fault_or_cap")
        kind = row.get("kind")
        if kind == "guard":
            guard = row.get("guard")
            if type(guard) is not dict or guard.get("observer_faults") or guard.get("overflow") or guard.get("missing_original_returns"):
                failures.append(node + ":guard_observer_missing_or_faulted")
        else:
            counts = row.get("original_return_counts", {})
            required = expected_returns.get(kind)
            phase3 = row.get("reserved_original_guard_snapshots", {}).get("phase3_raise", [])
            if kind == "market" and phase3:
                required = ("market.original_status", "market.view_verdict")
            elif kind == "system" and phase3:
                required = ("market.original_status", "market.view_verdict")
            if required is None or type(counts) is not dict or any(counts.get(role, 0) < 1 for role in required):
                failures.append(node + ":missing_original_target_returns")
    return {"complete_original_nodes": len(selected), "observer_faults": failures, "compatibility": "ORIGINAL_OBSERVER_DATA_COMPLETE" if not failures else "UNKNOWN_OR_BROKEN_OBSERVER", "subject_outcomes": {node: row.get("original_report_outcome") for node, row in selected.items()}, "note": "Original subject0/1 remains honest; unreturned spans stay UNKNOWN and are not fabricated completions"}


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    need(type(value) is dict, "Expected existing diagnostic metadata object")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worktree", type=Path)
    parser.add_argument("label")
    parser.add_argument("--target", required=True, choices=("x86", "test3"))
    parser.add_argument("--x86-report", type=Path)
    args = parser.parse_args()
    packet = Path(__file__).resolve().parent
    workflow = CANON / "_wf/claude-85437152"
    for name, digest in WORKFLOW_PINS.items():
        need(sha(workflow / name) == digest, "Original official workflow changed; preserve and inspect")
    spec = importlib.util.spec_from_file_location("p5_b1_original_diagnostic_workflow", workflow / "qualify.py")
    need(spec is not None and spec.loader is not None, "Original qualifier unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.receipt.valid_label(args.label)
    need(args.label.startswith("DIAG-P5-B1-CAUSAL-"), "Dedicated fresh diagnostic label required")
    name = "P5-B1-CAUSE-0E56C4-R1" if args.target == "x86" else "P5-B1-CAUSE-0E56C4-NATIVE-R1"
    expected_worktree = (CANON / ".cache/integration/diagnostic-worktrees" / name).resolve()
    worktree = args.worktree.resolve(strict=True)
    need(worktree == expected_worktree, "Only Root's separately prepared matching DIAG worktree is allowed")
    before = q.receipt.ident(worktree)
    need(before["head"] == HEAD and before["tree"] == TREE and before["detached"] and not before["status_porcelain"], "Original0e56 clean detached diagnostic source required")
    input_pins = {target: digest for target, (_source, digest) in STAGING.items()}
    if args.target == "test3":
        need(args.x86_report is not None, "First complete the one original five-node x86 observer DIAG")
        evidence = args.x86_report.resolve(strict=True)
        expected_parent = (CANON / ".cache/integration/diagnostics").resolve()
        need(evidence.is_relative_to(expected_parent) and evidence.name == "observer-inputs.json", "Use the original x86 observer-inputs metadata only")
        proof = read_json(evidence)
        original = read_json(evidence.with_name("diagnostic.json"))
        need(proof.get("target") == "x86" and proof.get("head") == HEAD and proof.get("tree") == TREE and type(proof.get("exit")) is int and proof["exit"] in (0, 1) and proof.get("staging_sha256") == input_pins and proof.get("nodes") == list(NODES), "Original x86 source/observer inputs or terminal outcome differ")
        need(proof.get("observer_compatibility", {}).get("compatibility") == "ORIGINAL_OBSERVER_DATA_COMPLETE", "x86 original observer data are missing/faulted; do not spend native")
        need(original.get("target") == "x86" and original.get("head") == HEAD and original.get("head_after") == HEAD and original.get("exit") == proof["exit"], "Official x86 DIAG/source differs from honest original terminal outcome")
        need(observer_completeness(evidence.parent) == proof["observer_compatibility"], "Original x86 observer output changed; preserve and inspect")
    else:
        need(args.x86_report is None, "x86 compatibility is the first operation")
    for target, (source, digest) in STAGING.items():
        need(sha(packet / source) == digest, "Observer bytes changed; do not spend a run")
        need(not q.receipt.present(worktree / target), "Staging path already exists; preserve it")
    for target, (source, _digest) in STAGING.items():
        (worktree / target).write_bytes((packet / source).read_bytes())
    allowed = sorted("?? " + target for target in STAGING)
    staged = q.receipt.ident(worktree)
    need(sorted(staged["status_porcelain"]) == allowed and staged["head"] == HEAD and staged["tree"] == TREE and staged["tracked_index_sha256"] == before["tracked_index_sha256"], "Only the three disclosed observer additions are allowed")
    argv = [str(worktree), args.label, "--leg", "B", "--target", args.target, "--diagnostic", "--show-passing-output"]
    if args.target == "test3":
        argv += ["--router-reason", "Same0e56 final native B1 measured census/Phase3/SYSTEM/guard failures and whole-x86 clock CAS race; missing original predicate operands. One representative5-node passive packet after exact observer x86 compatibility."]
    argv += ["--", *NODES]  # Original tests/ selectors only; no -p or selection-bypass flag.
    code = q.main(argv)
    after = q.receipt.ident(worktree)
    need(after["head"] == HEAD and after["tree"] == TREE and after["tracked_index_sha256"] == before["tracked_index_sha256"] and sorted(after["status_porcelain"]) == allowed, "Original source changed during DIAG; preserve it")
    need(all(sha(worktree / target) == digest for target, (_source, digest) in STAGING.items()), "Staged observer bytes changed; preserve source and evidence")
    output = CANON / ".cache/integration/diagnostics" / args.label
    completeness = observer_completeness(output)
    q.receipt.write_json(output / "observer-inputs.json", {"qualification": "NONE_DIAGNOSTIC_SOURCE_ATTRIBUTION_ONLY", "label": args.label, "target": args.target, "head": HEAD, "tree": TREE, "before": before, "nodes": list(NODES), "staging_sha256": input_pins, "workflow_sha256": WORKFLOW_PINS, "exit": code, "observer_compatibility": completeness, "tracked_source_unchanged": True, "cleanup": "Root preserves actual Source/logs then uses original owned archive/removal after terminal; this caller removes no worktree/owner"})
    return code


if __name__ == "__main__":
    raise SystemExit(main())
