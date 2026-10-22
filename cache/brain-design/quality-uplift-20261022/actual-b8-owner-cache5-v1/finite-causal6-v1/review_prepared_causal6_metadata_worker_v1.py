"""Independently inspect prepared causal source/metadata; never execute project code."""

import ast
import copy
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
B8 = HERE.parent
OUT = HERE / "preparation-independent-source-harness-review-worker-v1.json"
assert not OUT.exists()
read = lambda path: json.loads(path.read_bytes())
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
astsha = lambda node: sha(dump(node).encode())


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(B8).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


expected = {
    "preparation-packet-v1.json": "71be71105c319454ebb18e3c66e258106d49deb5c307d3189c1da176fec3c10d",
    "source-preparation-proof-v1.json": "87bb0189f01d9fcd5ae9c0ac5fa82bede230d686fd78a3c2d823e14888ee1c8d",
    "run_causal6_host_r11_v1.py": "765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088",
    "run_causal6_inner_r11_v1.py": "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4",
    "runtime-plan-v1.json": "3aedc01d0bf0f58d2cc1dbad38c04f07aee79c73155579405eebe3c315216351",
    "evidence-pins-v1.json": "2287a95bd3267c9e69eadbec37cf0bb1c70a62585ffac22f6bb48619f0db22c7",
}
for name, digest in expected.items():
    assert sha((HERE / name).read_bytes()) == digest
packet = read(HERE / "preparation-packet-v1.json")
plan = read(HERE / "runtime-plan-v1.json")
proof = read(HERE / "source-preparation-proof-v1.json")
evidence = read(HERE / "evidence-pins-v1.json")
assert len(evidence) == packet["evidence_pins_count"] == 203
for name, digest in evidence.items():
    assert sha((HERE / name).read_bytes()) == digest, name
for name, digest in plan["immutable_basis"].items():
    assert sha((B8 / name).read_bytes()) == digest, name
assert sha((B8 / "finite-causal6-preparation-root-grant-v1.json").read_bytes()) == "1408c34d5ce3abdd1f313a1fd12a9ce6e476bee897a806380d9bffa62b37e1a5"
baseline = read(B8 / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json")
assert sha((B8 / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json").read_bytes()) == proof["baseline_proof_sha256"]
assert baseline["pytest_exit"] == 1
assert len(baseline["collected_unique_nodeids"]) == len(set(baseline["collected_unique_nodeids"])) == 65
assert len(baseline["phase_reports"]) == 195
passes = [r["nodeid"] for r in baseline["phase_reports"] if r["when"] == "call" and r["outcome"] == "passed"]
failures = [r["nodeid"] for r in baseline["phase_reports"] if r["when"] == "call" and r["outcome"] == "failed"]
assert len(passes) == 63 and len(failures) == 2
for node in proof["baseline_positive_roundtrip_actual_ids"]:
    assert node in passes
    assert [r["outcome"] for r in baseline["phase_reports"] if r["nodeid"] == node] == ["passed"] * 3
original_pins = read(B8 / "runtime-input-pins-v1.json")
original29 = read(B8 / "source-pins-final-v1.json")
assert len(original_pins) == 30 and len(original29) == 29
for directory, pins in (("runtime-source-v1", original_pins), ("source", original29), ("frozen-source-v1", original29)):
    actual = {p.relative_to(B8 / directory).as_posix(): sha(p.read_bytes())
              for p in sorted((B8 / directory).rglob("*")) if p.is_file()}
    assert actual == pins
assert [c["id"] for c in plan["cases"]] == ["BC01", "BC02", "BC03", "BC04", "BC05", "BC06"]
assert plan["architecture"] == "amd64" and plan["leg"] == "A"
assert plan["hard_timeout_seconds"] == 300
assert plan["owned_kill_timeout_seconds"] == plan["owned_exact_name_query_timeout_seconds"] == 30
assert plan["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert plan["MAXONE"] is True


def locate(tree: ast.AST, route: list[list[object]]) -> tuple[ast.AST, object, str, object, list[ast.AST]]:
    current = tree
    chain = [current]
    for field, index in route:
        parent = current
        value = getattr(parent, field)
        current = value if index is None else value[index]
        chain.append(current)
    return current, parent, field, index, chain


case_rows = []
for case in plan["cases"]:
    case_dir = HERE / "mutants" / case["id"]
    details = read(case_dir / "case.json")
    assert {k: v for k, v in case.items() if k != "case_metadata_sha256"} == details
    assert sha((case_dir / "case.json").read_bytes()) == case["case_metadata_sha256"]
    pins = read(HERE / case["pins_relative"])
    assert sha((HERE / case["pins_relative"]).read_bytes()) == case["pins_sha256"]
    actual = {p.relative_to(case_dir / "source").as_posix(): sha(p.read_bytes())
              for p in sorted((case_dir / "source").rglob("*")) if p.is_file()}
    assert actual == pins and len(pins) == 30
    assert [p for p in original_pins if original_pins[p] != pins[p]] == [case["changed_path"]]
    assert original_pins[case["changed_path"]] == case["old_sha256"]
    assert pins[case["changed_path"]] == case["new_sha256"]
    original_raw = (B8 / "runtime-source-v1" / case["changed_path"]).read_bytes()
    mutant_raw = (case_dir / "source" / case["changed_path"]).read_bytes()
    old_tree, new_tree = ast.parse(original_raw), ast.parse(mutant_raw)
    old_node, _, _, _, old_chain = locate(old_tree, case["AST_path"])
    assert astsha(old_node) == case["original_node_AST_sha256"]
    containing = [n for n in old_chain if isinstance(n, ast.FunctionDef)]
    assert astsha(containing[-1]) == case["original_function_AST_sha256"]
    inverse = copy.deepcopy(new_tree)
    new_node, parent, field, index, _ = locate(inverse, case["AST_path"])
    if case["id"] == "BC03":
        getattr(parent, field).insert(index, copy.deepcopy(old_node))
        lines = original_raw.splitlines(keepends=True)
        assert old_node.lineno == old_node.end_lineno
        assert b"".join(lines[:old_node.lineno - 1] + lines[old_node.end_lineno:]) == mutant_raw
        new_segment = "<single assignment removed>"
    else:
        if index is None:
            setattr(parent, field, copy.deepcopy(old_node))
        else:
            getattr(parent, field)[index] = copy.deepcopy(old_node)
        text = original_raw.decode("utf-8")
        new_segment = ast.get_source_segment(mutant_raw.decode("utf-8"), new_node)
        assert type(new_segment) is str
        lines = original_raw.splitlines(keepends=True)
        start = sum(map(len, lines[:old_node.lineno - 1])) + old_node.col_offset
        end = sum(map(len, lines[:old_node.end_lineno - 1])) + old_node.end_col_offset
        assert original_raw[:start] + new_segment.encode("utf-8") + original_raw[end:] == mutant_raw
    assert dump(inverse) == dump(old_tree)
    test_path, name = case["nodeid"].split("::", 1)
    name = name.split("[", 1)[0]
    test_raw = (B8 / "runtime-source-v1" / test_path).read_bytes()
    test_tree = ast.parse(test_raw)
    selected = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert astsha(selected) == case["selected_test_AST_sha256"]
    assert case["nodeid"] in passes
    assert [r["outcome"] for r in baseline["phase_reports"] if r["nodeid"] == case["nodeid"]] == ["passed"] * 3
    assert case["later_assertions_credit"] is False and case["kill_or_survival_observed"] is None
    assert case["first_oracle_rules"]["source_location_fragment"]
    if case["id"] in ("BC01", "BC03", "BC06"):
        line = int(case["first_oracle_rules"]["source_location_fragment"].split(":")[1])
        assert test_raw.decode().splitlines()[line - 1].strip() == case["first_oracle_rules"]["statement_fragment"]
    else:
        refused = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
        assert refused.lineno == 206
        assert test_raw.decode().splitlines()[206].strip() == case["first_oracle_rules"]["statement_fragment"]
        assert case["first_oracle_rules"]["required_message_fragment"] == "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
    case_rows.append({"id": case["id"], "selected_original_PASS_nodeid": case["nodeid"],
        "case_metadata": pin(case_dir / "case.json"), "one_source_file_changed": case["changed_path"],
        "new_source_sha256": case["new_sha256"], "one_exact_AST_route": case["AST_path"],
        "whole_inverse_AST_and_inverse_exact_bytes": True, "all_other29_raw_exact": True,
        "mutant_fragment": new_segment, "first_oracle_rules": case["first_oracle_rules"],
        "claimed_runtime_kills": None})

host = (HERE / "run_causal6_host_r11_v1.py").read_text(encoding="utf-8")
inner = (HERE / "run_causal6_inner_r11_v1.py").read_text(encoding="utf-8")
ast.parse(host)
ast.parse(inner)
required_host = [
    'release["status"] == "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A"',
    'timeout=300', 'timeout=30', 'name=^/',
    'proof["collected_unique_nodeids"] == [case["nodeid"]]',
    'proof["collection_errors"] == proof["deselected"] == []',
    'phases[0]["outcome"] == phases[2]["outcome"] == "passed"',
    'xml_ids == [case["nodeid"]]',
    'vv == [(case["nodeid"], "FAILED")]',
    'all(fragment in first_oracle for fragment in expected.values())',
    'classification = "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"',
    'classification = "SURVIVOR_EQUIVALENCE_OR_OTHER_GUARD_ZERO_KILL"',
    'if not may_continue:\n        kill = False',
    'if not may_continue:\n        break',
    '"later_assertions_credit": False',
]
assert all(fragment in host for fragment in required_host)
assert all(fragment in inner for fragment in (
    'sys.flags.isolated and sys.dont_write_bytecode and sys.flags.utf8_mode == 0',
    'len(pins) == 30 and inventory(snapshot) == pins',
    '"--rootdir=/tmp/source"', '"--confcutdir=/tmp/source"',
    'Path(conftest.__file__).resolve() == root / "tests/conftest.py"',
    'settings.default.max_examples == 500', 'inventory(snapshot) == pins',
    '"first_oracle_credit_not_classified_by_inner": True',
))
report = {
    "status": "CLEAR_FINITE_CAUSAL6_PREPARATION_SOURCE_HARNESS_METADATA_ONLY_NO_EXECUTION_RELEASE",
    "author": "worker_failure_review / SAME R11 /01a16039 / different peer from source author r11",
    "preparation_packet": pin(HERE / "preparation-packet-v1.json"),
    "evidence_manifest": pin(HERE / "evidence-pins-v1.json"),
    "raw_evidence_pins203_checked": True,
    "host": pin(HERE / "run_causal6_host_r11_v1.py"),
    "inner": pin(HERE / "run_causal6_inner_r11_v1.py"),
    "runtime_plan": pin(HERE / "runtime-plan-v1.json"),
    "source_proof": pin(HERE / "source-preparation-proof-v1.json"),
    "immutable_basis": [pin(B8 / name) for name in sorted(plan["immutable_basis"])],
    "cases": case_rows,
    "baseline": {
        "original_leg_status": "RED65=63PASS+2FAIL/195reports; not GREEN65",
        "selected6_actual_PASS_three_phases_each": True,
        "genuine_positive_roundtrip2_actual_PASS_three_phases_each": True,
        "original29_frozen29_runtime30_raw_exact": True,
        "future_baseline_rerun_scheduled_or_required_by_this_review": False,
        "inherited_fresh_baseline_prose_interpretation": "Existing closed fresh original executions supply the baseline; explicit root grant/basis overrides any generic 'must PASS' recipe wording. No new baseline is to be run.",
    },
    "oracle_scope_source_review": {
        "BC01": "Only fullpack renderer input is resealed without SelfReview; original market/fullpack prerequisites precede the intended core-text inequality. Refusal/constructor failure would be unexpected zero-kill stop; later frame assertions get no credit.",
        "BC02": "Pending guard removed, seen-ID guard retained; genuinely distinct nested ID is selected. Intended first failure is refused helper's missing exception, not later sent/events assertions or same-ID behavior.",
        "BC03": "Only post-BEGIN budget reapplication assignment is removed; earlier supplied budget remains. Parsed prerequisite precedes exact5NS assertion. No actual Clock ownership or limit change is implied.",
        "BC04": "Only <=0 becomes<0 after real handoff; canonical received101<=deadline200 remains valid and independent chronology guard does not preempt the intended missing local-timeout refusal.",
        "BC05": "Only outer ordinary exception return preserves already validated answer. Completed-sink injection is chosen; begin/finish variants could be other-guard survivors and receive no donated claim.",
        "BC06": "Only active-control suppression condition removed. Same SystemExit class with distinct cleanup object isolates identity assertion, rather than unexpected control class or process termination.",
    },
    "harness_review": [
        "Exactly one original selected nodeid per fresh AMD-A job. Hook order setup/call/teardown exact; setup and teardown must PASS, vv and XML bind the same one ID; no collection errors, skips, deselection or XML error credit.",
        "Functional kill requires pytest exit1/callFAIL and all declared class/location/statement/message fragments in that one call longrepr. Unmatched call failures stop with zero kill; actual longrepr remains available for root+different-peer terminal review.",
        "Passing selected mutant is explicitly survivor/equivalence/other-guard with zero kill. Intended first failure or survivor may proceed; infrastructure/source/guard/metadata/timeout/owned-absence uncertainty stops and clears kill credit.",
        "Raw stdout/stderr/XML/proof plus owned kill/query receipts retained; no later assertion credit or automatic source repair/retry. Overall all-six-classified is not six kills.",
        "Locked b04 image/Python3.14.8/UIDGID1000/defaultHOME/AMD-A UTF8=0/LC_ALL=C/Hypothesisgate500 retained; full original config and conftest, private30 readonly, no network/account/root repo mounts/caps, no new privileges.",
        "Sequential fresh names, runtime timeout300 and owned kill/query30 each. Cleanup can extend host completion by up to60; no total300 receipt promise. Failure to confirm absence prevents continuation/slot-free claim.",
        "Fresh actual guard and separate exact root runtime release remain mandatory. No current HEAD/SAME2/source freeze is asserted or read by this review. MAXONE across other harnesses is root scheduling responsibility.",
    ],
    "findings": [],
    "limitations": [
        "Source/AST/hash/metadata review only; zero observed new mutant kills/survivors or product imports, collection, static reruns or runtime.",
        "Exact declared traceback fragments classify only this trusted finite fixture and are not a general untrusted traceback authenticity proof. Actual first oracle must still be checked on the completed raw by root and different peer.",
        "No original65/other baseline rerun, actual B8/package/CFE-S01/phase/UTC/provider/financial authority, actual files/HANDOFF/SAME2/Git/sync/router change.",
    ],
}
for name, digest in evidence.items():
    assert sha((HERE / name).read_bytes()) == digest
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": sha(OUT.read_bytes()), "cases": len(case_rows)}))
