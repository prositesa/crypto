"""Publish immutable held courier metadata; no plan/product/native execution."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
OLD = A.parent / "v3-native-courier"
HEAD = "c5933442f8b356c61652927e8dc1d6df5204de99"
assert subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip() == HEAD
assert not subprocess.check_output(["git", "-C", str(W), "status", "--porcelain"])
static = json.loads((A / "STATIC.json").read_bytes())
assert static["status"] == "CACHE_WORKFLOW_STATIC_GREEN"
for name, pin in static["final_source_pins"].items():
    assert hashlib.sha256((A / name).read_bytes()).hexdigest() == pin
old_tree = ast.parse((OLD / "native_courier.py").read_bytes())
new_tree = ast.parse((A / "native_courier.py").read_bytes())
held = []
for name in ("run", "fixed_arguments", "_one_summary", "_json", "_write"):
    before = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    after = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)
    held.append(name)
assert (OLD / "native_timing_projection.py").read_bytes() == (A / "native_timing_projection.py").read_bytes()
payload = json.loads((A / "PAYLOAD-REFERENCE-CURRENT.json").read_bytes())
assert "current3" not in payload
assert len(payload["original27"]) == 27 and len(payload["current170_three"]) == 3
assert len(set(payload["original27"]) | set(payload["current170_three"])) == 30
original_payload = json.loads((OLD.parent / "v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json").read_bytes())
assert payload["original27"] == original_payload["original27"]
review_path = C / ".cache/integration/p6-p5-final-integration-01a20b61/actual-v1/independent-context-review-c5933442.json"
review_raw = review_path.read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == "85860e4da35a17abff45a3796133b8e802f0545482200f9d53d1313f00ab973b"
review = json.loads(review_raw)
review_ref = {"path": str(review_path), "sha256": hashlib.sha256(review_raw).hexdigest(), "original_status_verbatim": review["status"], "original_scope_verbatim": review["scope"], "original_findings": review["findings"], "new_authority_grant_or_status_normalization": False, "whole_source_B_A_native_accepted": False}
(A / "ACTUAL-REVIEW-REFERENCE.json").write_text(json.dumps(review_ref, indent=2) + "\n", encoding="utf-8")
contracts_path = A / "ORIGINAL-CONTRACTS.json"
contracts = json.loads(contracts_path.read_bytes())
contracts["review_producer"] = review_ref
contracts["current_holds"] = [reason for reason in contracts["current_holds"] if not reason.startswith("SAME review new3literal pending")]
contracts["preparation_refusals_preserved"] = "Metadata R1 used the wrong replacement-group key; corrected before manifest. Workflow staticR1/R2 lint refusals and finalR3 logs retained; no source/native body was executed."
contracts_path.write_text(json.dumps(contracts, indent=2) + "\n", encoding="utf-8")
source_delivery = C / ".cache/integration/p6-default-bootstrap-pins-01a20b61/v1/SOURCE_DELIVERY.json"
(A / "SOURCE-RETURN-REFERENCE.json").write_text(json.dumps({"path": str(source_delivery), "sha256": hashlib.sha256(source_delivery.read_bytes()).hexdigest(), "helper_custody": "RETURN RootP6 at c593; no child source writer"}, indent=2) + "\n", encoding="utf-8")
members = {p.relative_to(A).as_posix(): p.read_bytes() for p in A.rglob("*") if p.is_file() and "mypy-cache" not in p.parts and p.name not in {"MANIFEST.json", "COURIER-CACHE.zip"}}
archive = A / "COURIER-CACHE.zip"
with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
    for name, raw in sorted(members.items()):
        z.writestr(name, raw)
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == len(members)
    assert z.testzip() is None
    assert all(z.read(name) == raw for name, raw in members.items())
manifest = {"status": "CACHE_COURIER_CURRENT_C593_STATIC_GREEN_DEFAULT_HOLD_NOT_EXECUTED", "source_head": HEAD, "source_tree": subprocess.check_output(["git", "-C", str(W), "show", "-s", "--format=%T", "HEAD"]).decode().strip(), "source_worktree": str(W), "case": "core-trade-portal", "target": "test", "target_ip": "172.31.0.3", "same_original_outer_seconds": 180, "no_execute_CLI": True, "delivered_ready_reader": "native_bindings.verify_ready always raises current HOLD before any observer/directory/freeze/SSH", "original_V3_AST_held_functions": held, "old_original_timing_helper_bytes_held": True, "terminal_adapter": "Original Gate trade-portal findings forwarded, raw verdict/findings/namespace/source/receipt relations preserved; no copied native grammar", "load_adapter": "Existing fixed RouterLink/centralClock cat /proc/loadavg /proc/meminfo before/after on test only,15s outside product horizon, original error+cause preserved", "review_reference": review_ref, "full_qualifying_B_required_A": "UNBOUND; no current receipt exists and component99/scoped reviews do not grant native execution", "build_reused": {"build_source": "5f0516f2bd49c1e775f061e79847f0d28a5b5899", "wheel_sha256": "67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647", "parent_applicability174_sha256": "b4f1c399c0c19cd56c8db192497d947557ba6deda541aad87e9aeaedcdbf208f", "new_build_or_174_audit": False}, "original27_preserved_current3_moved_by_source_owner": True, "files": {name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)} for name, raw in sorted(members.items())}, "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "CRC_unique_members_and_all_bytes_verified": len(members), "driver_PLAN_product_import_tests_qualification_SSH_native_deploy_runs": 0, "production_budgets": None, "installed_image_default_PAPER_phase_or_release_accepted": False, "tracked_source_custody": "helper1 returned; CACHE-only now"}
(A / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": manifest["status"], "manifest": str(A / "MANIFEST.json"), "manifest_sha256": hashlib.sha256((A / "MANIFEST.json").read_bytes()).hexdigest(), "archive_sha256": manifest["archive_sha256"], "CRC_members": len(members), "driver_sha256": static["final_source_pins"]["native_courier.py"], "bindings_sha256": static["final_source_pins"]["native_bindings.py"]}))
