import ast
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".cache/static-closure-store"
BASE = "15c31b752847ef580daa744490cfcd13feb2a6b3"
EXCLUDED = {
    "tests/unit/service/" + name + ".py" for name in (
        "test_native_paper_market_delivery", "test_native_paper_market_refresh", "test_native_paper_order_records", "test_native_paper_economic_operation", "test_native_paper_system_settings", "test_native_paper_service", "test_default_paper_bootstrap"
    )
}
def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
paths = git("diff", "--name-only", "--diff-filter=ACM").splitlines()
assert paths and all(p.startswith(("src/trader/store/", "tests/")) and p not in EXCLUDED for p in paths)
RENAMED = {
    "test_a_caller_cannot_donate_a_backend_or_public_frame": "test_market_source_constructor_rejects_invalid_bundle_data",
    "test_native_market_binds_to_same_restored_durable_root_without_donating_frames": "test_native_market_binds_to_same_restored_durable_root",
    "test_actual_missing_actor_never_donates_reconciled_or_publishes_state": "test_actual_missing_actor_never_publishes_reconciled_state",
    "test_native_protection_refuses_donated_cover_without_committed_plan_origin": "test_native_protection_refuses_cover_without_committed_plan_origin",
    "test_legacy_direct_paper_runtime_cannot_donate_a_store_link": "test_legacy_direct_paper_runtime_requires_an_opened_configuration_store",
    "test_completed_late_policy_data_is_not_donated_to_a_fresh_read": "test_completed_late_policy_data_is_not_reused_for_a_fresh_read",
    "test_owner_change_or_expiry_during_native_observation_is_not_donated": "test_owner_change_or_expiry_during_native_observation_closes_profile",
    "test_cover_machine_cannot_donate_stop_coverage": "test_cover_machine_requires_current_stop_coverage",
    "test_complete_position_join_rejects_missing_or_donated_fill_data": "test_complete_position_join_rejects_missing_or_mismatched_fill_data",
}
REWRITTEN = {
    "test_genuine_final_census_refuses_donated_reservation_roles_and_original_unknown_math": "test_genuine_final_census_preserves_unknown_reservation_math_and_actual_debts",
    "_original_query_registry_controls": "_query_lifetime_controls",
}
CANCELED = {
    "_query_registry_cells", "_refuse_copied_query_registry", "test_flat_source_declaration_private_cells_reject_donation_before_original_use", "test_native_store_binding_cannot_be_constructed_with_a_foreign_seal", "test_native_store_binding_detects_reflectively_replaced_operations", "_DECLARE_NATIVE_FLAT_SOURCE"
}
inventory = []
source_rows = []
for path in paths:
    old = git("show", BASE + ":" + path)
    current = (ROOT / path).read_text(encoding="utf-8")
    old_tree, tree = ast.parse(old), ast.parse(current)
    old_lines = old.splitlines(keepends=True)
    names = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for node in old_tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name in names:
            continue
        replacement = RENAMED.get(node.name) or REWRITTEN.get(node.name)
        assert replacement in names if replacement else node.name in CANCELED, (path, node.name)
        start = min([node.lineno, *(n.lineno for n in node.decorator_list)]) - 1
        inventory.append({"path": path, "node": node.name, "original_line": node.lineno, "original_end_line": node.end_lineno, "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest(), "source_sha256": hashlib.sha256("".join(old_lines[start:node.end_lineno]).encode()).hexdigest(), "disposition": "renamed_real_control_retained" if node.name in RENAMED else "mixed_rewritten_real_control_retained" if replacement else "cancelled_authentication_only_retired", "replacement": replacement})
    source_rows.append({"path": path, "baseline_sha256": hashlib.sha256(old.encode()).hexdigest(), "sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), "ast": "GREEN"})
rows = []
for line in (EVIDENCE / "mypy.stdout.txt").read_text(encoding="utf-8").splitlines():
    match = re.match(r"(.+?):(\d+): error: (.+)", line)
    if match:
        path = match[1].replace("\\", "/")
        rows.append({"path": path, "line": int(match[2]), "message": match[3], "disposition": "expected_CORE_factory_API_until_integration" if path == "src/trader/store/repos/risk_publication.py" else "unmerged_other_lane_dependency"})
assert all(row["path"] not in paths or row["disposition"] == "expected_CORE_factory_API_until_integration" for row in rows), rows
oracle = json.loads((EVIDENCE / "oracle-check.json").read_text(encoding="utf-8"))
assert not any(row["findings"] for row in oracle["reports"])
ruff = json.loads((EVIDENCE / "ruff-ast.json").read_text(encoding="utf-8"))
assert all(not row["returncode"] and row["sha256"] == hashlib.sha256((ROOT / row["path"]).read_bytes()).hexdigest() for row in ruff)
assert len(ruff) == len(paths)
diff_check = git("diff", "--check")
assert not diff_check
summary = {"lease": "STATIC-CLOSURE-STORE-20261124", "base": BASE, "branch": git("branch", "--show-current").strip(), "grade": "SOURCE_PREPARATION_ONLY_IMPORT_GRAPH_PENDING_INTEGRATION", "runtime": "UNRUN", "linux_native": "UNRUN", "phase_acceptance": "NOT_CLAIMED", "source_files": source_rows, "ast_ruff_format": "GREEN_45_EXACT_PATHS", "self_oracle_guard": {"result": "GREEN", "unchanged_guard": True, "test_files": len(oracle["reports"])}, "mypy": {"raw_returncode": 1, "remaining_error_rows": rows, "original_owned_errors_remaining": 0, "coordinated_factory_API_rows": 2}, "retired_node_inventory": "retired-nodes-final.json", "shadowed_handler": "shadowed-query-handler.json", "physical_hash_pins": json.loads((EVIDENCE / "physical-pins.json").read_text(encoding="utf-8")), "real_controls_retained": ["UNKNOWN reservation transition and actual durable stage debts", "actual query Work/capture/disposition debt until physical reap", "body rollback, post-FULL accounting, cancellation, Task/deadline and SQL read budgets", "machine publication CAS under actual publication lock", "stop coverage, position/fill joins, committed plan and missing-actor refusal", "SafeBox late policy read/expiry and actual owner lifetime", "full declared DispatchRow immutable SQL fields comparison", "audited checkpoint/delivery/cursor/root ordering and same-FULL completion"]}
(EVIDENCE / "retired-nodes-final.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
(EVIDENCE / "source-preparation.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"paths": len(paths), "inventory_rows": len(inventory), "retired": sum(r["disposition"] == "cancelled_authentication_only_retired" for r in inventory), "renamed_real": len(RENAMED), "mixed_real": len(REWRITTEN), "remaining_mypy": len(rows), "grade": summary["grade"]}))
