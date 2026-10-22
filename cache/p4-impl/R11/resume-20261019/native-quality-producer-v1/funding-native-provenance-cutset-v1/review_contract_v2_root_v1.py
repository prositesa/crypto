"""Read-only contract integrity and pre-grant review; no product execution."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
assert ROOT.name == "CRYPTO"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def check_anchor(tree, row):
    matches = [node for node in ast.walk(tree)
               if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
               and node.lineno == row["line"] and node.end_lineno == row["end_line"]]
    assert len(matches) == 1
    assert hashlib.sha256(ast.dump(matches[0], include_attributes=False).encode()).hexdigest() == row["ast_sha256"]


contract_path = HERE / "contract-worker-v2.json"
assert sha(contract_path) == "0a4546aa38af3c4ca3719af302b8160e5ae342f30d6b15923b148547c8195e1a"
contract = load(contract_path)
for key in ("immutable_v1", "root_pregrant_review"):
    record = contract[key]
    assert sha(ROOT / record["path"]) == record["sha256"]

trees = {}
for name, record in contract["preimage_pins15_reused_raw_exact"].items():
    original, preserved = ROOT / name, ROOT / record["preserved_at"]
    assert sha(original) == sha(preserved) == record["sha256"]
    assert original.stat().st_size == record["bytes"]
    trees[name] = ast.parse(original.read_bytes())
assert len(trees) == 15

old_count = added_count = 0
for key in ("old_anchors76_retained", "additional_AST_anchors"):
    for name, anchors in contract[key].items():
        for anchor in anchors.values():
            check_anchor(trees[name], anchor)
            if key == "old_anchors76_retained":
                old_count += 1
            else:
                added_count += 1
assert old_count == 76

inventory = contract["protected_function_symbol_inventory"]
for row in inventory:
    check_anchor(trees[row["path"]], row)
assert len(inventory) == contract["inventory_counts"]["functions"] == 110
root_count = sum(len(row["referenced_roots"]) for row in inventory)
assert root_count == contract["inventory_counts"]["referenced_root_bindings"] == 486
for name, record in contract["read_only_policy_precedent_support"].items():
    path = ROOT / name
    assert sha(path) == record["sha256"]
    tree = ast.parse(path.read_bytes())
    for row in record["anchors"].values():
        check_anchor(tree, row)

boundaries = contract["finite_boundary_table"]
assert [row["id"] for row in boundaries] == ["B" + str(i).zfill(2) for i in range(1, 17)]
required = {"id", "source_boundary", "protected_next_and_hold_point", "defining_roots_and_storage",
            "callback_boundary", "sent_refund_fault_effect", "cleanup_owner", "meaningful_oracle"}
assert all(set(row) == required and all(type(v) is str and v for v in row.values()) for row in boundaries)
scope = contract["unchanged_proposed_scope_not_grant"]
assert len(scope["production"]) == 16 and len(scope["new_tests"]) == 4

out = HERE / "contract-pregrant-root-review-v2.json"
assert not out.exists()
report = {
    "status": "ROOT_SOURCE_DESIGN_REVIEW_NARROW_REFINEMENT_BEFORE_CANDIDATE_GRANT",
    "contract_sha256": sha(contract_path),
    "original15_preserved15_raw_exact": True,
    "old_AST_anchors": old_count,
    "additional_AST_anchors": added_count,
    "lexical_inventory_functions": len(inventory),
    "lexical_inventory_referenced_roots": root_count,
    "inventory_is_not_transitive_runtime_closure": True,
    "accepted_design_directions": [
        "B01..B16 state each boundary, held next roots, callback, phase/refund, cleanup and causal oracle; this addresses NCR-C02 at design level only.",
        "G2 explicitly covers application globals, builtin shadow absence, module chains, new cells and EXCEPT/FINALLY roots; this addresses NCR-G01 at design level only.",
        "Private same-original monotonic operation may stay inside Clock owner, with one existing read/event and no eligibility probe; this is a proposed lawful direction, not scanner/runtime clearance.",
        "Complete known418/429 effects and original sent/refund/first-fault/cleanup truth remain mandatory after qualification taint."
    ],
    "pregrant_findings": [{
        "id": "NCR-BIRTH03",
        "severity": "SOURCE_SCOPE_AND_THREAT_PREMISE_REQUIRED",
        "location": "B13, G2.functions/G2.unknown, M2 and proposed20",
        "finding": "Defining-birth provenance for untouched application DTOs/helpers is not established by capturing the current imported class/function at a later parser initialization. funding_history.py validators reload application globals; parsing.py and venues.py are also outside proposed20. A class/namespace donation after its defining module executes and before a later consumer imports it is not expressly excluded by M2's loader-before-canonical-source premise.",
        "required": "State the exact trusted initialization boundary. If ordinary post-definition/pre-consumer alias/class donation is inside the promised cutset, identify minimal defining-owner metadata scope and an attack-reached/donor0 oracle. Do not silently broaden20 or count import-time-current aliases as original birth. A bounded refusal path is acceptable but must retain genuine positive acquisition and418/429 effects."
    }],
    "clock_choice_conditions": [
        "Original actual Clock identity/operation remains the source; no raw host reader exported into adapters, read bracket, UTC, probe, renewed deadline or replacement clock.",
        "Qualification taint is latched for this invocation even if a callback restores the namespace before final return; explicitly state detection points and exclude undetectable mutation between instructions.",
        "A fixed safe event read after taint may serve real status/budget/cleanup only; it cannot authorize a native favourable result.",
        "Any source form must pass original CLK/HYG/import/strict checks and disclose any refactored old AST bodies."
    ],
    "implementation_or_runtime_grant": False,
    "actual_KCF01_status": "UNRESOLVED_UNQUALIFIED",
    "actual_source_HF_SAME2_changed": False,
    "performed": "Only local original/cache source, AST, hash and contract reads; no product import/collection/runtime/container/router/model/network calls.",
    "next": "Author feasibility plus independent narrow peer review of NCR-BIRTH03/Clock source form, then root decides an exact cache-only scope. Current whole and ARM9 guards remain held."
}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "old_anchors": old_count,
                  "additional_anchors": added_count, "functions": len(inventory),
                  "referenced_roots": root_count, "candidate_grant": False}))
