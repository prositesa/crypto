"""Prepare v2 continuation metadata only; no imports, collection or runner execution."""

import ast
import difflib
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
repair_path = HERE / "test-expectation-repair-source-static-packet-linux-01a16039-v1.json"
assert sha(repair_path.read_bytes()) == "509aeb96fa2c671665939fe5b1a5213b3f52b67e6a6168f2f1dced0da22ccf8f"
repair = read(repair_path)
reviews = {"test-repair-source-static-completed-root-review-v1.json": "3fa4c853bf95d8dab0ad25c49ad5df7d7dc50c7a35bd2aa47dddf0a5f0dae1e9",
    "test-repair-source-static-independent-peer-r11-v1.json": "b840ef2cef488855eddcca8c6087ed81d0a1607c733909f96911610f444356d5"}
for name, expected in reviews.items():
    assert sha((HERE / name).read_bytes()) == expected
source = read(HERE / "source-pins-final-v2.json")
old_source = read(HERE / "source-pins-final-v1.json")
assert len(source) == 29 and set(source) == set(old_source)
runtime = HERE / "runtime-source-v2"
assert not runtime.exists()
for relative, expected in source.items():
    raw = (HERE / "source-v2" / relative).read_bytes()
    assert sha(raw) == sha((HERE / "frozen-source-v2" / relative).read_bytes()) == expected
    path = runtime / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
original_conftest = (HERE / "runtime-source-v1/tests/conftest.py").read_bytes()
(runtime / "tests/conftest.py").write_bytes(original_conftest)
runtime_pins = {path.relative_to(runtime).as_posix(): sha(path.read_bytes()) for path in runtime.rglob("*") if path.is_file()}
assert len(runtime_pins) == 30
assert all(not relative.startswith((".git/", ".cache/", ".claude/")) and not Path(relative).name.lower().startswith(".env") for relative in runtime_pins)
write(HERE / "runtime-input-pins-v2.json", runtime_pins)

baseline_packet = read(HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
assert sha((HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json").read_bytes()) == "29283db950a9cbe05ef5d8f55ebf42285919b7e63da4332b4ab1a24e1decec43"
baseline = HERE / baseline_packet["epoch"] / "amd64-A"
baseline_proof = read(baseline / "proof.json")
old_ids = baseline_proof["collected_unique_nodeids"]
old63 = repair["prospective_runtime_not_release"]["reuse_original_AMD_A63_not_rerun"]
assert old63 == [row["nodeid"] for row in baseline_proof["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"]
assert len(old_ids) == 65 and len(old63) == 63
fresh3 = repair["prospective_runtime_not_release"]["fresh_AMD_A_exact3"]
assert len(fresh3) == 3 and fresh3[:2] == baseline_packet["observed"]["failure_ids"]
module = "tests/unit/brain/test_prompt_binding.py"
old_prompt_ids = [node for node in old_ids if node.startswith(module + "::")]
other_ids = [node for node in old_ids if not node.startswith(module + "::")]
assert len(old_prompt_ids) == 21 and len(other_ids) == 44
full66 = old_prompt_ids + [fresh3[2]] + other_ids
assert len(full66) == len(set(full66)) == 66
assert not set(old63) & set(fresh3) and set(old63) | set(fresh3) == set(full66)

def counts(nodes):
    return (dict(Counter(node.split("[", 1)[0] for node in nodes)),
        dict(Counter(node.split("::", 1)[0] for node in nodes)))

modules = [module, "tests/unit/brain/test_output_check_owner.py"]
legs = []
for architecture, leg in (("amd64", "A"), ("amd64", "B"), ("arm64", "A"), ("arm64", "B")):
    ids = fresh3 if (architecture, leg) == ("amd64", "A") else full66
    family_counts, module_counts = counts(ids)
    legs.append({"architecture": architecture, "leg": leg,
        "cohort": "REPAIRED3" if len(ids) == 3 else "FULL66",
        "selectors": fresh3 if len(ids) == 3 else modules,
        "expected_cases": len(ids), "expected_nodeids": ids,
        "expected_family_case_counts_from_AST_and_prior_actual_IDs": family_counts,
        "expected_module_case_counts_from_AST_and_prior_actual_IDs": module_counts,
        "hard_timeout_seconds": 300})
oldplan = read(HERE / "runtime-plan-v1.json")
reuse_artifacts = {path.relative_to(HERE).as_posix(): sha(path.read_bytes()) for path in baseline.rglob("*") if path.is_file()}
plan = {"status": "PREPARED_V2_CONTINUATION_METADATA_ONLY_NO_EXECUTION_OR_ACTUAL_GUARD_FREEZE",
    "runtime_input_files": 30, "candidate_source_files": 29,
    "runtime_input_pins_sha256": sha((HERE / "runtime-input-pins-v2.json").read_bytes()),
    "source29_pins_sha256": sha((HERE / "source-pins-final-v2.json").read_bytes()),
    "original_full_conftest_sha256": sha(original_conftest), "original_config_sha256": source["pyproject.toml"],
    "images": oldplan["images"], "environment": oldplan["environment"], "legs": legs,
    "full66_expected_nodeids_prospective": full66,
    "reused_AMD_A63": {"status": "Completed passing cases inside original overall RED, not overall GREEN baseline",
        "ids": old63, "artifact_pins": reuse_artifacts,
        "receipt_path": (baseline / "receipt.json").relative_to(HERE).as_posix(),
        "proof_path": (baseline / "proof.json").relative_to(HERE).as_posix(),
        "old_source29_pins_path": "source-pins-final-v1.json",
        "old_source29_pins_sha256": sha((HERE / "source-pins-final-v1.json").read_bytes()),
        "source_projection_proof_path": "test-repair-final-inverse-and-reuse-proof-v1.json",
        "source_projection_proof_sha256": sha((HERE / "test-repair-final-inverse-and-reuse-proof-v1.json").read_bytes()),
        "closed_RED_packet_path": "runtime-first-RED-completed-packet-linux-01a16039-v1.json",
        "closed_RED_packet_sha256": sha((HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json").read_bytes()),
        "closed_RED_root_path": "runtime-first-RED-completed-root-review-v1.json",
        "closed_RED_root_sha256": sha((HERE / "runtime-first-RED-completed-root-review-v1.json").read_bytes()),
        "closed_RED_execution_peer_path": "runtime-first-RED-independent-execution-peer-r11-v1.json",
        "closed_RED_execution_peer_sha256": sha((HERE / "runtime-first-RED-independent-execution-peer-r11-v1.json").read_bytes())},
    "union_contract": "If repaired3 all complete, combine only original completed63 passing IDs with disjoint fresh3 => AMD-A66 across epochs. Never single66 AMD-A run. Other3 legs full66 once each; no old63 baseline repeat.",
    "root_and_cutdir": "Original full conftest and config at /tmp/source; rootdir/confcutdir=/tmp/source; no stubs or fake product clock",
    "security": oldplan["security"], "stop": oldplan["stop"],
    "actual_guard": "Root must create a fresh b8-owner.actual-guard.v1 after its next checkpoint. No current HEAD/guard/SAME2 frozen by preparation.",
    "actual_CFE_S01": "Package remains NONCLEAR; private fake journal/clock/link and no actual phase opening or durable B7 authority",
    "source_or_runtime_execution_during_preparation": 0}
write(HERE / "runtime-plan-v2.json", plan)

oldhost_path = HERE / "run_b8_owner_host_linux_01a16039_v1.py"
oldinner_path = HERE / "run_b8_owner_inner_linux_01a16039_v1.py"
oldhost, oldinner = oldhost_path.read_text(encoding="utf-8"), oldinner_path.read_text(encoding="utf-8")
assert sha(oldhost_path.read_bytes()) == "9f1337ca161d748dcc101e4c6de4863ea421ceeb75c7a25e3aab7741507aed8a"
assert sha(oldinner_path.read_bytes()) == "99526d9b003c29fa89dd837f9336e07e3c4ff219ae39d53dee2d62383fa75f27"
replacements = []

def replace(text, old, new, label, count=None):
    found = text.count(old)
    assert found > 0 and (count is None or found == count), (label, found, count)
    replacements.append({"label": label, "occurrences": found, "old_sha256": sha(old.encode()), "new_sha256": sha(new.encode())})
    return text.replace(old, new)

host = oldhost
for old, new in {"run_b8_owner_inner_linux_01a16039_v1.py": "run_b8_owner_continuation_inner_linux_01a16039_v2.py",
    "runtime-plan-v1.json": "runtime-plan-v2.json", "runtime-input-pins-v1.json": "runtime-input-pins-v2.json",
    "source-static-preparation-packet-linux-01a16039-v1.json": "test-expectation-repair-source-static-packet-linux-01a16039-v1.json",
    "runtime-source-v1": "runtime-source-v2", 'HERE / "source" / relative': 'HERE / "source-v2" / relative',
    "frozen-source-v1": "frozen-source-v2", "source-pins-final-v1.json": "source-pins-final-v2.json",
    "fresh-runtime": "continuation-runtime-v2", "ROOT_RELEASE_B8_OWNER_NEW_MODULES_FOUR_FRESH": "ROOT_RELEASE_B8_OWNER_V2_CONTINUATION_THREE_PLUS_THREE_FULL"}.items():
    host = replace(host, old, new, "host " + old)
host = replace(host, '== plan["AST_forecast_cases_not_precollected"]', '== group["expected_cases"]', "host group casecount", 1)
host = replace(host, '== plan["expected_family_case_counts_from_AST"]', '== group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]', "host group families", 1)
host = replace(host, '== plan["expected_module_case_counts_from_AST"]', '== group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]', "host group modules", 1)
host = replace(host, 'and vv == proof["collected_unique_nodeids"] == xml_ids', 'and vv == proof["collected_unique_nodeids"] == xml_ids == group["expected_nodeids"]\n            and proof["cohort"] == group["cohort"]', "host exact perleg IDs", 1)
reuse_function = '''\n\ndef check_reused63(plan):
    reuse = plan["reused_AMD_A63"]
    for relative, expected in reuse["artifact_pins"].items():
        assert sha(HERE / relative) == expected
    for label in ("old_source29_pins", "source_projection_proof", "closed_RED_packet", "closed_RED_root", "closed_RED_execution_peer"):
        assert sha(HERE / reuse[label + "_path"]) == reuse[label + "_sha256"]
    for relative, expected in read(HERE / reuse["old_source29_pins_path"]).items():
        assert sha(HERE / "source" / relative) == sha(HERE / "frozen-source-v1" / relative) == expected
    original = read(HERE / reuse["proof_path"])
    passed = [row["nodeid"] for row in original["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"]
    assert passed == reuse["ids"] and len(passed) == len(set(passed)) == 63
    assert original["pytest_exit"] == 1 and len(original["collected_unique_nodeids"]) == 65
    assert all(row["outcome"] == "passed" for row in original["phase_reports"] if row["when"] != "call")
    projection = read(HERE / reuse["source_projection_proof_path"])
    assert projection["original63_passed_IDs_source_projection"] == passed
    assert projection["old_passed_purpose_case_effective_INPUT_exact"] is True
    return passed
'''
host = replace(host, '\n\nparser = argparse.ArgumentParser()', reuse_function + '\n\nparser = argparse.ArgumentParser()', "host add checked reuse", 1)
host = replace(host, 'plan = read(HERE / "runtime-plan-v2.json")', 'plan = read(HERE / "runtime-plan-v2.json")\nreused63 = check_reused63(plan)', "host reuse before launch", 1)
host = replace(host, '    check_actual(guard)\n    assert inventory(HERE / "runtime-source-v2") == pins', '    check_actual(guard)\n    assert check_reused63(plan) == reused63\n    assert inventory(HERE / "runtime-source-v2") == pins', "host reuse guards each leg", 1)
host = replace(host, 'all_absent = bool(rows)', '''union = None
if complete:
    assert check_reused63(plan) == reused63
    fresh3_ids = read(outbase / "amd64-A/proof.json")["collected_unique_nodeids"]
    assert len(fresh3_ids) == 3 and not set(fresh3_ids) & set(reused63)
    assert set(fresh3_ids) | set(reused63) == set(plan["full66_expected_nodeids_prospective"])
    union = {"old_completed_passing_cases_from_RED": 63, "fresh_repaired_cases": 3,
        "disjoint_total": 66, "single66_run": False,
        "reuse_projection_proof_sha256": plan["reused_AMD_A63"]["source_projection_proof_sha256"]}
all_absent = bool(rows)''', "host explicit union only after allgreen", 1)
host = replace(host, '"actual_adoption_or_phase_acceptance": False}', '"actual_adoption_or_phase_acceptance": False, "AMD_A_cross_epoch_union": union, "no_single66_AMD_A_claim": True}', "host terminal union", 1)

inner = oldinner
inner = replace(inner, 'pins = json.loads(Path("/control/runtime-input-pins.json").read_bytes())', 'pins = json.loads(Path("/control/runtime-input-pins.json").read_bytes())\ngroup = next(item for item in plan["legs"] if item["architecture"] == architecture and item["leg"] == leg)', "inner group", 1)
inner = replace(inner, '*plan["selectors"]', '*group["selectors"]', "inner selectors", 1)
inner = replace(inner, '== plan["AST_forecast_cases_not_precollected"]', '== group["expected_cases"]\n    and reports.ids == group["expected_nodeids"]', "inner count and exact IDs", 1)
inner = replace(inner, '== plan["expected_family_case_counts_from_AST"]', '== group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]', "inner families", 1)
inner = replace(inner, '== plan["expected_module_case_counts_from_AST"]', '== group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]', "inner modules", 1)
inner = replace(inner, 'result = {"leg": leg, "architecture": architecture,', 'result = {"leg": leg, "architecture": architecture, "cohort": group["cohort"],', "inner cohort", 1)
host_path = HERE / "run_b8_owner_continuation_host_linux_01a16039_v2.py"
inner_path = HERE / "run_b8_owner_continuation_inner_linux_01a16039_v2.py"
assert not host_path.exists() and not inner_path.exists()
host_path.write_bytes(host.encode())
inner_path.write_bytes(inner.encode())
ast.parse(host, filename=host_path.name)
ast.parse(inner, filename=inner_path.name)

diffs = {}
for name, before, after in (("host-v1-to-continuation-v2.diff", oldhost, host),
    ("inner-v1-to-continuation-v2.diff", oldinner, inner),
    ("test-v1-to-repair-v2.diff", (HERE / "source" / module).read_text(encoding="utf-8"), (HERE / "source-v2" / module).read_text(encoding="utf-8"))):
    raw = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="original", tofile="continuation")).encode()
    (HERE / name).write_bytes(raw)
    diffs[name] = sha(raw)
oldhost_tree, host_tree = ast.parse(oldhost), ast.parse(host)
oldinner_tree, inner_tree = ast.parse(oldinner), ast.parse(inner)
for name in ("write", "git", "check_actual"):
    old = next(node for node in oldhost_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    new = next(node for node in host_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
old_class = next(node for node in oldinner_tree.body if isinstance(node, ast.ClassDef) and node.name == "Reports")
new_class = next(node for node in inner_tree.body if isinstance(node, ast.ClassDef) and node.name == "Reports")
assert ast.dump(old_class, include_attributes=False) == ast.dump(new_class, include_attributes=False)
write(HERE / "continuation-harness-diff-proof-v2.json", {"replacements": replacements, "diffs": diffs,
    "host_write_git_actual_guard_functions_AST_exact": True, "inner_Reports_class_AST_exact": True,
    "hard300_security_mounts_owned_cleanup_statements_preserved": True,
    "changed_inputs": "Only source-v2 newtest99ec; allother28 plus original conftest exact. No v1/source/static/runtime file changed.",
    "full66_ID_order_from_prior_actual65_plus_appended_new_prompt_test": True,
    "product_imports_collection_functional_during_preparation": 0})
template = {"status": "TEMPLATE_NOT_A_RELEASE_NO_EXECUTION",
    "host_sha256": sha(host_path.read_bytes()), "inner_sha256": sha(inner_path.read_bytes()),
    "plan_sha256": sha((HERE / "runtime-plan-v2.json").read_bytes()),
    "runtime_input_pins_sha256": sha((HERE / "runtime-input-pins-v2.json").read_bytes()),
    "source_static_packet_sha256": sha(repair_path.read_bytes()),
    "root_source_static_review_path": str(HERE / "test-repair-source-static-completed-root-review-v1.json"),
    "root_source_static_review_sha256": reviews["test-repair-source-static-completed-root-review-v1.json"],
    "independent_source_static_review_path": str(HERE / "test-repair-source-static-independent-peer-r11-v1.json"),
    "independent_source_static_review_sha256": reviews["test-repair-source-static-independent-peer-r11-v1.json"],
    "actual_guard_path": "ROOT_MUST_CREATE_FRESH_AFTER_NEXT_CHECKPOINT",
    "actual_guard_sha256": "ROOT_MUST_PIN_FRESH_GUARD"}
write(HERE / "runtime-release-field-template-v2.json", template)
prep = {"status": "V2_CONTINUATION_HARNESS_METADATA_ONLY_NOT_EXECUTED",
    "host": host_path.name, "host_sha256": template["host_sha256"], "inner": inner_path.name,
    "inner_sha256": template["inner_sha256"], "plan_sha256": template["plan_sha256"],
    "runtime_input_pins_sha256": template["runtime_input_pins_sha256"], "runtime_source30_files": len(runtime_pins),
    "source29_v2_rawexact": True, "source_static_packet_sha256": template["source_static_packet_sha256"],
    "source_static_root_and_peer_closed": reviews,
    "fresh_AMD_A_only3": fresh3, "reuse_old63_only_after_projection": old63,
    "other3_full66_once_each": True, "not_a_single66_AMD_A_run": True,
    "actual_guard_HEAD_SAME2_not_frozen_here": True,
    "limits": "Original full conftest/config; source30; four fresh sequential/MAXONE/hard300; no v1/source changes; no original52/139/87 suites. CFE-S01 actual package remains NONCLEAR.",
    "diffs": diffs, "diff_proof_sha256": sha((HERE / "continuation-harness-diff-proof-v2.json").read_bytes()),
    "no_product_imports_collection_or_execution": True,
    "helper_sha256": sha(Path(__file__).read_bytes())}
write(HERE / "runtime-continuation-harness-preparation-v2.json", prep)
assert sha(oldhost_path.read_bytes()) == "9f1337ca161d748dcc101e4c6de4863ea421ceeb75c7a25e3aab7741507aed8a"
assert sha(oldinner_path.read_bytes()) == "99526d9b003c29fa89dd837f9336e07e3c4ff219ae39d53dee2d62383fa75f27"
for relative, expected in old_source.items():
    assert sha((HERE / "source" / relative).read_bytes()) == sha((HERE / "frozen-source-v1" / relative).read_bytes()) == expected
for relative, expected in source.items():
    assert sha((HERE / "source-v2" / relative).read_bytes()) == sha((HERE / "frozen-source-v2" / relative).read_bytes()) == expected
print(json.dumps({"preparation_sha256": sha((HERE / "runtime-continuation-harness-preparation-v2.json").read_bytes()),
    "host_sha256": template["host_sha256"], "inner_sha256": template["inner_sha256"],
    "plan_sha256": template["plan_sha256"], "runtime30_pins_sha256": template["runtime_input_pins_sha256"], "runtime": 0}))
