"""Freeze the finite CACHE packet and prove its exact one-file boundary."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKER = HERE.parents[1]
if WORKER != Path.cwd().resolve():
    raise RuntimeError("Proposal cwd differs from owned worker")
base = (HERE / "base_test.py").read_bytes()
candidate = (HERE / "candidate_test.py").read_bytes()
before, after = ast.parse(base), ast.parse(candidate)
def definitions(tree: ast.Module) -> dict[str, ast.AST]:
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
originals, revised = definitions(before), definitions(after)
held = {name: ast.dump(node, include_attributes=False) == ast.dump(revised[name], include_attributes=False) for name, node in originals.items() if name != "protection_cause"}
if not all(held.values()):
    raise RuntimeError("An original definition outside the leased observer changed")
def calls(tree: ast.AST) -> dict[str, int]:
    names = ("create_task", "call_later", "sleep", "monotonic_ns", "utc_ns", "read_events", "execute", "decode_decision_context")
    return {name: sum(isinstance(node, ast.Call) and ((isinstance(node.func, ast.Attribute) and node.func.attr == name) or (isinstance(node.func, ast.Name) and node.func.id == name)) for node in ast.walk(tree)) for name in names}
old_calls, new_calls = calls(before), calls(after)
if old_calls != new_calls:
    raise RuntimeError("Control/query invocation AST changed")
path = "tests/unit/service/test_native_paper_fill_protection.py"
patch = "".join(difflib.unified_diff(base.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
(HERE / "observer.patch").write_text(patch, encoding="utf-8", newline="\n")
proof = {
    "kind": "CACHE_ONLY_CONCRETE_PROPOSAL_NOT_SOURCE_AUTHORIZED",
    "base_head": "ca81e128c7c1bef6424b0896d84cce84eaa309b0",
    "base_test_sha256": hashlib.sha256(base).hexdigest(),
    "candidate_test_sha256": hashlib.sha256(candidate).hexdigest(),
    "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "only_proposed_tracked_path": path,
    "all_original_other_top_level_definitions_ast_held": held,
    "original_control_query_calls": old_calls,
    "candidate_control_query_calls": new_calls,
    "caps": {"original_runtime_jobs_total": 4, "direct_writer_run_operations": 4, "decode_records_total": 32, "async_labels": 6, "calls_per_async_label": 2, "retirement_tasks_after_existing_watchdog": 3, "await_frames_per_task": 6},
    "actual_prior_native_slot_proof": {"initial_settings": 2, "total_used": 2, "overflow": 0},
    "routing": "Only earliest actual TRADE reception on the already-observed Runtime repository; original commit/protect invocations confirm PRIMARY, never a repeated business predicate.",
    "timing": "Async wall only; actual Writer thread wall/CPU; hierarchical inclusive, nonadditive; overhead NOT_ISOLATED; call admission+queue+require_full prelude is not pure queue.",
    "decode": "Exact original bytes/anchors refs only during horizon; at most32 samples; grouping/hash only final after horizon, per physical/job scope; raw bytes never emitted and cleared by report.",
    "retirement": "Same existing first-place30s watchdog only: actual Runtime._retirement / producer.pending / binding.economic.operations Task refs, max3; bounded await chain max6, no global scan/cancel/result. Missing refs do not prove retirement; pre-place hang remains UNKNOWN.",
    "unknown": ["original checkpoint entry monotonic (inline Clock expression has no retained now local)", "cost before earliest selected TRADE reception", "pure executor queue", "cost beyond caps", "retirement when no held Task or frame is available"],
    "static": json.loads((HERE / "static-cache-03/results.json").read_text()),
    "mypy_context": "Shadow candidate checked in preserved worker ec2 product context; current ca81 method signatures were read and pinned as CACHE source snapshots. Actual ca81 source/fullPG still required after explicit Source ACK.",
    "product_runtime": "UNRUN_BY_AUTHOR",
    "tracked_status": subprocess.check_output(["git", "status", "--porcelain"], cwd=WORKER, text=True).strip(),
}
if proof["tracked_status"]:
    raise RuntimeError("Tracked source changed during CACHE preparation")
(HERE / "proposal-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({name: proof[name] for name in ("candidate_test_sha256", "patch_sha256", "tracked_status")}, indent=2))
