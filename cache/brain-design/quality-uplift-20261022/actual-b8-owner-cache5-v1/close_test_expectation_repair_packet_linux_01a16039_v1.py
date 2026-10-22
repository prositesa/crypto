"""Freeze cache1 repair evidence; AST reuse proof, no product import or test execution."""

import ast
import copy
import dataclasses
import hashlib
import json
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
original_pins = read(HERE / "source-pins-final-v1.json")
old_evidence = read(HERE / "evidence-pins-source-static-v1.json")
old_runtime = read(HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
for relative, expected in old_evidence.items():
    assert sha((HERE / relative).read_bytes()) == expected, relative
for section in ("artifacts", "external_basis"):
    for relative, expected in old_runtime[section].items():
        assert sha((HERE / relative).read_bytes()) == expected, relative
for relative, expected in read(HERE / "runtime-input-pins-v1.json").items():
    assert sha((HERE / "runtime-source-v1" / relative).read_bytes()) == expected
target = "tests/unit/brain/test_prompt_binding.py"
static = read(HERE / "test-repair-statics-v1/receipt.json")
assert static["status"] == "SOURCE_STATIC_GREEN_ONE_CHANGED_FILE_ONLY"
new_pins = static["source29_pins"]
assert len(new_pins) == len(original_pins) == 29 and set(new_pins) == set(original_pins)
for relative, expected in original_pins.items():
    assert sha((HERE / "source" / relative).read_bytes()) == sha((HERE / "frozen-source-v1" / relative).read_bytes()) == expected
    assert sha((HERE / "source-v2" / relative).read_bytes()) == new_pins[relative]
    assert relative == target or new_pins[relative] == expected
frozen = HERE / "frozen-source-v2"
assert not frozen.exists()
for relative, expected in new_pins.items():
    path = frozen / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((HERE / "source-v2" / relative).read_bytes())
    assert sha(path.read_bytes()) == expected
write(HERE / "source-pins-final-v2.json", new_pins)
old_tree = ast.parse((HERE / "source" / target).read_bytes())
new_tree = ast.parse((HERE / "source-v2" / target).read_bytes())
new_name = "test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering"
old_functions = {node.name: node for node in old_tree.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in new_tree.body if isinstance(node, ast.FunctionDef)}
assert set(new_functions) - set(old_functions) == {new_name}
changed_name = "test_bad_template_context_is_not_silently_repaired_by_rendering"
exact_functions = []
for name, old in old_functions.items():
    after = new_functions[name]
    assert [ast.dump(node, include_attributes=False) for node in ast.walk(old) if isinstance(node, ast.Assert)] == [ast.dump(node, include_attributes=False) for node in ast.walk(after) if isinstance(node, ast.Assert)]
    assert ast.dump(old.args, include_attributes=False) == ast.dump(after.args, include_attributes=False)
    assert [ast.dump(node, include_attributes=False) for node in old.decorator_list] == [ast.dump(node, include_attributes=False) for node in after.decorator_list]
    if name != changed_name:
        assert ast.dump(old, include_attributes=False) == ast.dump(after, include_attributes=False)
        exact_functions.append(name)
inverse = copy.deepcopy(new_tree)
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.FunctionDef) and node.name == new_name)
    and not (isinstance(node, ast.ImportFrom) and node.module == "trader_domain.brain_ids"
        and len(node.names) == 1 and node.names[0].name == "pack_ref_of" and node.names[0].asname is None)]
find_call = lambda node: next(child for child in ast.walk(node) if isinstance(child, ast.Call)
    and isinstance(child.func, ast.Name) and child.func.id == "refused")
old_call = find_call(old_functions[changed_name])
inverse_function = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == changed_name)
new_call = find_call(inverse_function)
assert ast.dump(new_call.args[1], include_attributes=False) == "Constant(value='INPUT')"
new_call.args[1] = copy.deepcopy(old_call.args[1])
assert ast.dump(inverse, include_attributes=False) == ast.dump(old_tree, include_attributes=False)

# Of old63 passed IDs, only the purpose specialization belongs to the edited
# function. Its old conditional selected INPUT and its new argument is INPUT.
# This is a source projection proof, NOT a rerun of these63 cases.
old_arg = old_call.args[1]
assert isinstance(old_arg, ast.IfExp) and isinstance(old_arg.test, ast.Compare)
assert ast.dump(old_arg.body, include_attributes=False) == "Constant(value='INPUT')"
assert ast.dump(old_arg.test, include_attributes=False) == "Compare(left=Name(id='field', ctx=Load()), ops=[Eq()], comparators=[Constant(value='purpose')])"
passed_ids = old_runtime["observed"]["collected_unique"]
run_dir = HERE / old_runtime["epoch"] / "amd64-A"
hook = read(run_dir / "proof.json")
old_passed_ids = [row["nodeid"] for row in hook["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"]
assert len(old_passed_ids) == len(set(old_passed_ids)) == 63
affected_old_passed = [node for node in old_passed_ids if changed_name in node]
assert affected_old_passed == [target + "::" + changed_name + "[purpose]"]
fresh_targets = old_runtime["observed"]["failure_ids"] + [target + "::" + new_name]
assert not set(fresh_targets) & set(old_passed_ids)
assert len(set(old_passed_ids) | set(fresh_targets)) == 66
proof = {"status": "V2_WHOLE_AST_INVERSE_EXACT_SOURCE_REUSE_PROOF_ONLY",
    "changed_only": target, "old_test_sha256": original_pins[target], "new_test_sha256": new_pins[target],
    "whole_old_module_AST_inverse_exact": True, "old_assert_AST_all_exact": True,
    "old_function_arguments_decorators_parameter_values_ids_exact": True,
    "all_other_old_functions_AST_exact": exact_functions,
    "only_old_semantic_change": "The refused expected-code argument changes from INPUT-if-purpose-else-CONTEXT to INPUT; both old RED single-field pack mutations are B1-inconsistent pairs.",
    "old_passed_purpose_case_effective_INPUT_exact": True,
    "original63_passed_IDs_source_projection": old_passed_ids,
    "future_exact3_selectors_not_executed": fresh_targets,
    "future_disjoint63_plus3_union66_not_single_run": True,
    "new_only_import": "trader_domain.brain_ids.pack_ref_of", "new_only_function": new_name,
    "production3_and_allother28_bytes_exact": True,
    "v1_static268_raw16_all_source_frozen_runtime_unchanged": True,
    "forecast_only": {"prompt": 22, "output": 44, "total": 66},
    "product_imports_collection_functional": 0}
write(HERE / "test-repair-final-inverse-and-reuse-proof-v1.json", proof)

helpers = read(HERE / "original-architecture-scanner-pins-v1.json")
for relative, expected in helpers.items():
    assert sha((HERE / "original-architecture-helpers" / relative).read_bytes()) == expected
    assert sha((ROOT / relative).read_bytes()) == expected
assert not any(name.startswith("trader") for name in sys.modules)
sys.path.insert(0, str(HERE / "original-architecture-helpers"))
metadata = types.ModuleType("tests.conftest")
metadata.PROJECT_ROOT = HERE / "source-v2"
sys.modules["tests.conftest"] = metadata
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.scope import scan_scope_law

raw = (HERE / "source-v2" / target).read_bytes()
findings = []
for scan in (scan_import_time_state, scan_scope_law):
    findings.extend(dataclasses.asdict(item) for item in scan(ast.parse(raw), target))
findings.extend(dataclasses.asdict(item) for item in scan_suppressions(raw.decode(), target))
assert findings == [] and not any(name.startswith("trader") for name in sys.modules)
write(HERE / "test-repair-original-HYG-scope-projection-v1.json", {"findings": findings,
    "target": target, "original_helpers_raw_exact": helpers, "metadata_only_conftest_for_source_analyzers": True,
    "no_product_import_collection_runtime": True, "actual_CFE_S01_package2_NONCLEAR_unchanged": True})
paths = ["test-expectation-repair-cache1-root-grant-v1.json", "test-repair-draft-inverse-proof-v1.json",
    "test-repair-final-inverse-and-reuse-proof-v1.json", "test-repair-original-HYG-scope-projection-v1.json",
    "source-pins-final-v2.json", "prepare_test_expectation_repair_linux_01a16039_v1.py",
    "run_test_repair_statics_linux_01a16039_v1.py", Path(__file__).name]
for directory in ("source-v2", "frozen-source-v2", "test-repair-history", "test-repair-statics-v1"):
    paths.extend(path.relative_to(HERE).as_posix() for path in (HERE / directory).rglob("*") if path.is_file() and "mypy-cache" not in path.parts)
evidence = {relative: sha((HERE / relative).read_bytes()) for relative in sorted(paths)}
write(HERE / "test-repair-evidence-pins-v1.json", evidence)
basis_names = ["source-static-preparation-packet-linux-01a16039-v1.json", "source-pins-final-v1.json",
    "runtime-first-RED-completed-packet-linux-01a16039-v1.json", "runtime-first-RED-independent-execution-peer-r11-v1.json",
    "runtime-first-RED-completed-root-review-v1.json", "runtime-input-pins-v1.json"]
basis = {name: sha((HERE / name).read_bytes()) for name in basis_names}
packet = {"status": "CACHE1_TEST_EXPECTATION_REPAIR_SOURCE_STATIC_ONLY_PENDING_DUAL_REVIEW",
    "grant_sha256": sha((HERE / "test-expectation-repair-cache1-root-grant-v1.json").read_bytes()),
    "basis": basis, "source_directory": "source-v2", "frozen_directory": "frozen-source-v2",
    "source29_pins": new_pins, "only_changed_file": target,
    "allother28_original_bytes_exact": True, "v1_history_all_registered_pins_unchanged": True,
    "inverse_and_reuse_proof": "test-repair-final-inverse-and-reuse-proof-v1.json",
    "inverse_proof_sha256": sha((HERE / "test-repair-final-inverse-and-reuse-proof-v1.json").read_bytes()),
    "statics_receipt": "test-repair-statics-v1/receipt.json",
    "statics_receipt_sha256": sha((HERE / "test-repair-statics-v1/receipt.json").read_bytes()),
    "Ruff_format_strict_only_changed_file": [0, 0, 0],
    "original_source_analyzers_findings": findings,
    "evidence_pins_file": "test-repair-evidence-pins-v1.json", "evidence_pins_count": len(evidence),
    "evidence_pins_sha256": sha((HERE / "test-repair-evidence-pins-v1.json").read_bytes()),
    "forecast_only_not_collected": {"prompt": 22, "output": 44, "total": 66},
    "prospective_runtime_not_release": {"reuse_original_AMD_A63_not_rerun": old_passed_ids,
        "fresh_AMD_A_exact3": fresh_targets, "future_union": "63old+3fresh disjoint66; never a single66 run",
        "other3_never_started_legs": "one full66 each after separate reviewed harness/root release"},
    "no_product_imports_collection_functional_actual_edits": True,
    "limits": ["CFE-S01 actual package2 remains NONCLEAR", "No production/refusal precedence/parser/policy/risk changes", "Existing RED remains immutable; this packet grants no retry or source adoption"]}
out = HERE / "test-expectation-repair-source-static-packet-linux-01a16039-v1.json"
assert not out.exists()
write(out, packet)
print(json.dumps({"packet_sha256": sha(out.read_bytes()), "test_sha256": new_pins[target], "evidence_count": len(evidence), "static": "0/0/0 one file", "forecast_only": 66}))
