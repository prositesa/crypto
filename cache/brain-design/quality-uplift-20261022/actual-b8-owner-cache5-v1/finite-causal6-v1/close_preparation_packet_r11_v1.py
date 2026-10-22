"""Freeze metadata/source-only causal preparation. No imports or executions of product."""
import ast
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
B8 = H.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


assert not (H / "preparation-packet-v1.json").exists()
proof = read(H / "source-preparation-proof-v1.json")
assert proof["status"] == "SIX_ISOLATED_MUTANTS_PREPARED_NOT_EXECUTED"
original = read(B8 / "runtime-input-pins-v1.json")
assert inv(B8 / "runtime-source-v1") == original
immutable_basis = {path: sha(B8 / path) for path in (
    "finite-causal6-preparation-root-grant-v1.json", "finite-causal-plan-independent-r11-v1.json",
    "source-static-preparation-packet-linux-01a16039-v1.json", "source-pins-final-v1.json", "runtime-input-pins-v1.json",
    "runtime-first-RED-completed-packet-linux-01a16039-v1.json", "runtime-first-RED-completed-root-review-v1.json",
    "runtime-first-RED-independent-execution-peer-r11-v1.json",
    "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json",
    "fresh-runtime/epoch-1792657970823371700/amd64-A/stdout.txt",
    "fresh-runtime/epoch-1792657970823371700/amd64-A/report.xml",
    "prepare_finite_causal6_snapshots_r11_v1.py",
)}
grant = read(B8 / "finite-causal6-preparation-root-grant-v1.json")
assert sha(B8 / "finite-causal6-preparation-root-grant-v1.json") == "1408c34d5ce3abdd1f313a1fd12a9ce6e476bee897a806380d9bffa62b37e1a5"
assert grant["runtime_grant"] is False
cases = []
for row in proof["cases"]:
    key = row["id"]
    path = H / "mutants" / key / "case.json"
    assert read(path) == row
    pins = read(H / row["pins_relative"])
    assert inv(H / row["source_relative"]) == pins
    assert len(pins) == 30 and [p for p in original if pins[p] != original[p]] == [row["changed_path"]]
    assert row["exact_one_edit_AST_proof"] and row["whole_module_inverse_AST_exact"] and row["inverse_bytes_exact"]
    cases.append({**row, "case_metadata_sha256": sha(path)})
for filename in ("run_causal6_host_r11_v1.py", "run_causal6_inner_r11_v1.py"):
    ast.parse((H / filename).read_bytes())
host_tree = ast.parse((H / "run_causal6_host_r11_v1.py").read_bytes())
calls = [n for n in ast.walk(host_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
    and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess" and n.func.attr == "run"]
assert len(calls) == 3
assert sorted(next(k.value.value for k in n.keywords if k.arg == "timeout") for n in calls) == [30, 30, 300]
plan = {"status": "PREPARED_ONLY_SIX_ISOLATED_ONE_CASE_AMD_A_JOBS_NO_RUNTIME_RELEASE",
    "architecture": "amd64", "leg": "A", "hard_timeout_seconds": 300, "owned_kill_timeout_seconds": 30,
    "owned_exact_name_query_timeout_seconds": 30, "MAXONE": True,
    "image": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
    "source_input_count_each": 30, "cases": cases, "immutable_basis": immutable_basis,
    "baseline": "Observed original65 RED63PASS2FAIL/195reports; actual selected6 IDs and genuine positive roundtrip2 are among63PASS. No65GREEN, no repeated baseline.",
    "first_oracle_policy": "Target credit requires selected baselinePASS, exact one-case vv/hook/XML, setup+teardownPASS, callFAIL at exact declared class/location/statement. Only actual first failure gets credit. Survivor/otherguard/equivalence is zero; unexpected call failure or infra/metadata/source/absence failure stops. Intended target failure or survivor may proceed to the next independent case only.",
    "security": "Original locked3.14.8/defaultHOME/UIDGID1000/networknone/rootRO/sourceRO/controlRO/capsnone/noNewPrivs/tmpfs512MiB/memory512MiB/isolatedutf8off/fulloriginalconftest+pyproject/hypothesisgate",
    "future_release_required": {"status": "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A",
        "fields": ["host_sha256", "inner_sha256", "plan_sha256", "preparation_packet_sha256", "root_review_path", "root_review_sha256", "actual_guard_path", "actual_guard_sha256"],
        "actual_guard_schema": "b8-owner.actual-guard.v1", "fresh_guard_pinned_now": False,
        "runtime_grant": False},
    "limits": ["No original65/52/139/87 suite or baseline rerun", "No B8v2 source/test or actual files changed",
        "No invented later-assertion credit, financial/nativeClock/READY/STRONG/phase authority", "Root review and separate release mandatory before any container/test runtime"],
}
write(H / "runtime-plan-v1.json", plan)
evidence = inv(H)
assert "preparation-packet-v1.json" not in evidence and "evidence-pins-v1.json" not in evidence
write(H / "evidence-pins-v1.json", evidence)
packet = {"status": "CAUSAL6_SOURCE_AST_SNAPSHOTS_AND_RUNTIME_HARNESS_PREPARED_NOT_EXECUTED",
    "root_preparation_grant_sha256": immutable_basis["finite-causal6-preparation-root-grant-v1.json"],
    "source_proof_sha256": sha(H / "source-preparation-proof-v1.json"),
    "host_sha256": sha(H / "run_causal6_host_r11_v1.py"), "inner_sha256": sha(H / "run_causal6_inner_r11_v1.py"),
    "plan_sha256": sha(H / "runtime-plan-v1.json"), "evidence_pins_file": "evidence-pins-v1.json",
    "evidence_pins_count": len(evidence), "evidence_pins_sha256": sha(H / "evidence-pins-v1.json"),
    "six_snapshots30_each": True, "one_AST_edit_each_and_whole_inverse_exact": True,
    "all_tests_config_fullconftest_and_other29_raw_exact_each": True,
    "selected_original6_actual_PASS_and_roundtrip2_prerequisite_bound": True,
    "baseline_original65_was_RED63PASS2FAIL_notGREEN": True,
    "source29_frozen29_runtime30_originals_still_exact": inv(B8 / "source") == inv(B8 / "frozen-source-v1") == read(B8 / "source-pins-final-v1.json") and inv(B8 / "runtime-source-v1") == original,
    "actual_guard_not_frozen_or_created": True, "product_import_collection_test_or_container_runs": 0,
    "observed_kills_or_survivors": None, "actual_HF_SAME2_git_sync_edits": False,
    "future_root_review_fresh_actual_guard_and_separate_release_required": True,
    "helper_sha256": sha(Path(__file__)),
}
write(H / "preparation-packet-v1.json", packet)
print(json.dumps({"path": str(H / "preparation-packet-v1.json"), "sha256": sha(H / "preparation-packet-v1.json"),
    "evidence_count": len(evidence), "host_sha256": packet["host_sha256"], "inner_sha256": packet["inner_sha256"], "plan_sha256": packet["plan_sha256"], "executed": False}))
