"""Verify the completed static reference packet and its immutable inputs."""
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    return json.loads((Q / name).read_text(encoding="utf-8"))


report = read("CURRENT_P5_REFERENCE_DISPOSITION_E11.json")
primary = []
for stage in (1, 2, 3):
    manifest = read(f"PRIMARY_MANIFEST_STAGE{stage}.json")
    assert manifest["commit"] == report["upstream_pin"]
    for row in manifest["files"]:
        assert "/" + report["upstream_pin"] + "/" in row["url"]
        if row["http_status"] == 200:
            data = (Q / "primary" / row["path"]).read_bytes()
            assert len(data) == row["bytes"] and sha(data) == row["sha256"], row["path"]
        else:
            assert row["http_status"] == 404
        primary.append(row)

node_manifest = read("SOURCE_NODE_MANIFEST.json")
node_count = 0
test_count = 0
for row in node_manifest["files"]:
    if row["ref"] == report["upstream_pin"]:
        data = (Q / "primary" / row["path"]).read_bytes()
    else:
        data = subprocess.run(["git", "show", f"{row['ref']}:{row['path']}"], cwd=ROOT, check=True, capture_output=True).stdout
    assert sha(data) == row["file_sha256"]
    tree = ast.parse(data.decode("utf-8"))
    for retained in row["nodes"]:
        matching = [n for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                    and n.name == retained["name"] and n.end_lineno == retained["end"]]
        assert len(matching) == 1
        assert sha(ast.dump(matching[0], include_attributes=False).encode("utf-8")) == retained["ast_sha256"]
        node_count += 1
        test_count += retained["name"].startswith("test_")

hist = {
    "kind": "PRESERVED_PREPARATION_VALIDATION_FAILURES_NOT_NATIVE_OR_PRODUCT_RESULTS",
    "events": [
        {"check": "read_nodes literal selector", "path": "hummingbot/connector/exchange_py_base.py", "result": "STOPPED before writing node proof", "wrong_selector": "_update_order_status_lost_order", "actual_source_selector": "_update_lost_orders_status", "correction": "Read actual declaration, then qualified actual body. No product/test change or gate."},
        {"check": "read_nodes literal selector", "path": "src/trader/store/repos/paper_risk.py", "result": "STOPPED before writing node proof", "wrong_selector": "_check_native_configuration", "actual_source_selector": "_configuration_origins", "correction": "Read exact6bbd AST around actual fee check then qualified original method. No product/test change or gate."},
        {"check": "final disposition plan hash", "expected": "a7822fa945defc10a4b8a6ce8653bf116015bf67b6e08937ac04b78a6414800e", "actual": "d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2", "result": "STOPPED before readiness/output", "qualification": "Read new COMPONENT-PHASE-EXIT lines2466-2476; retain actual consumed comparisons and current mandatory evidence, no lease expansion."},
        {"check": "final disposition brain hash", "expected": "6afd80d5ab0d468db7ce5890d9cda389d79ea81260ebac8a8be91eeed37bfdc4", "actual": "0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216", "result": "STOPPED before readiness/output", "qualification": "Read current PORTAL-REACT-TS amendment; P17 UI scope preserves P5/6/B11 existing implementation. No Hummingbot source/lease change."},
    ],
}
(Q / "PREPARATION_CHECK_HISTORY.json").write_bytes((json.dumps(hist, indent=2) + "\n").encode("utf-8"))

scope = {"kind": "FINAL_CURRENT_SCOPE_QUALIFICATION", "previous_qualification_sha256": sha((Q / "PLAN_QUALIFICATION_E11.json").read_bytes()), "inputs": {},
         "current_amendments": report["amendments"], "actual_scope": report["scope"],
         "preserved": "Prior authorization bb6/48, interim a782/b752 and d89/6afd are historical. Current actuald89/0b990 frozen below. No external-component/source owner transfer."}
for path in (".cache/p5-design/PLAN.md", ".cache/brain-design/PLAN.md", "docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md"):
    data = (ROOT / path).read_bytes()
    scope["inputs"][path] = {"sha256": sha(data), "bytes": len(data)}
assert scope["inputs"][".cache/p5-design/PLAN.md"]["sha256"] == report["current_plan_sha256"]
assert scope["inputs"][".cache/brain-design/PLAN.md"]["sha256"] == report["current_brain_plan_sha256"]
(Q / "FINAL_SCOPE_QUALIFICATION_E11.json").write_bytes((json.dumps(scope, indent=2) + "\n").encode("utf-8"))

proof_names = ["REFERENCE_CLAIM_E11.json", "UPSTREAM_COMMIT_RESPONSE.json", "UPSTREAM_PIN.json", "PRIMARY_ROOT_CONTENTS.json", "PRIMARY_SETUP_CONTENTS.json",
               "PRIMARY_MANIFEST_STAGE1.json", "PRIMARY_MANIFEST_STAGE2.json", "PRIMARY_MANIFEST_STAGE3.json", "PLAN_QUALIFICATION_E11.json", "FINAL_SCOPE_QUALIFICATION_E11.json",
               "PREPARATION_CHECK_HISTORY.json", "SOURCE_NODE_MANIFEST.json", "CURRENT_P5_REFERENCE_DISPOSITION_E11.json"]
proof = {"status": "GREEN_STATIC_PACKET_IDENTITY_ONLY", "created_utc": datetime.now(timezone.utc).isoformat(),
         "component_reference_disposition": "REFERENCE_ONLY", "component_reference_initial_delivery": "COMPLETE_PENDING_ROOT_INTEGRATED_REFERENCE_REVIEW_PUBLICATION",
         "native_or_foreign_code_executed": False, "native_tests_or_docker": False, "product_or_dependency_changes": False,
         "phase_5_6_complete": False, "files": {n: sha((Q / n).read_bytes()) for n in proof_names},
         "counts": {"primary_texts_verified": sum(r["http_status"] == 200 for r in primary), "retained_404_paths": sum(r["http_status"] == 404 for r in primary),
                    "immutable_source_files": len(node_manifest["files"]), "qualified_source_nodes": node_count, "original_named_test_bodies": test_count,
                    "cases": len(report["rows"]), "dispositions": dict(Counter(r["disposition"] for r in report["rows"]))},
         "outcome": "Concrete native case/control comparison with useful retained design conclusions delivered. Root owns current HANDOFF/publication and one bounded integrated disposition; existing Source/STREAM/QUERY/SYSTEM/CFG/native/full/ARM/release phase debt remains OPEN.",
         "next": "Root reviews exact report, records Hummingbot P5 REFERENCE_ONLY in current phase checklist/HANDOFF and syncs existing cache. E11 resumes real production prerequisite work when Root assigns/release arrives; no duplicate research/native run."}
target = Q / "SOURCE_PROOF_E11.json"
target.write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print("SOURCE_PROOF_E11.json", sha(target.read_bytes()))
print("REPORT", proof["files"]["CURRENT_P5_REFERENCE_DISPOSITION_E11.json"])
print("NODES", proof["files"]["SOURCE_NODE_MANIFEST.json"])
print(json.dumps(proof["counts"]))
