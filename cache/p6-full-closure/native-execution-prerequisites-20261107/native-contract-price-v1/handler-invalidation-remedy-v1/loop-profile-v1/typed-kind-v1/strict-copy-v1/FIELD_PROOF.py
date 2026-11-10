import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-checked-market-copy")
q = Path(chr(92) * 2 + "?" + chr(92) + str(Path(__file__).parent))
base = "e7cb9e6e537faa12449c5cb5d932d5880bbf98e0"
source_path = "src/trader_domain/market_source.py"
test_path = "tests/unit/domain/test_checked_market_copy.py"
def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=w)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def named(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
source, tests = (w / source_path).read_bytes(), (w / test_path).read_bytes()
assert sha(source) == "edbc5ce959a335b798d6ceef579b52b4255a0c4c7285b1f0276e17cd307696df"
assert sha(tests) == "92f31e044b80fa6a40f8a72310a705218184456c0226a8a1dddfd0718eadedc0"
old_source, old_tests = git("show", base + ":" + source_path), git("show", base + ":" + test_path)
before, after = named(ast.parse(old_source)), named(ast.parse(source))
changed = [name for name in before if ast.dump(before[name], include_attributes=False) != ast.dump(after[name], include_attributes=False)]
assert changed == ["_checked_market_class_definition", "_require_checked_market_class"], changed
assert before.keys() == after.keys()
# Reuse the original old-algorithm inverse, with the actual unchanged baseline.
baseline = named(ast.parse(git("show", "dae78d57207b5393c4c399166fd5562acdd37f2d:" + source_path)))
held = []
for name, node in baseline.items():
    actual = copy.deepcopy(after[name])
    if name == "_clone":
        assert isinstance(actual.body[1], ast.If)
        assert "OwnedInstrument" in ast.unparse(actual.body[1].test)
        assert "OwnedSchedule" in ast.unparse(actual.body[1].test)
        actual.body.pop(1)
    assert ast.dump(node, include_attributes=False) == ast.dump(actual, include_attributes=False), name
    held.append(name)
old_tree, new_tree = ast.parse(old_tests), ast.parse(tests)
old_named, new_named = named(old_tree), named(new_tree)
assert old_named.keys() == new_named.keys()
for name, node in old_named.items():
    actual = copy.deepcopy(new_named[name])
    if name == "test_cold_definition_drift_refuses_before_first_value_copy_and_restores":
        for deco in actual.decorator_list:
            if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize" and ast.literal_eval(deco.args[0]) == "damage":
                deco.args[1].elts = [n for n in deco.args[1].elts if ast.literal_eval(n) not in {
                    "field_class_slot", "field_class_type", "field_class_getattribute"}]
    assert ast.dump(node, include_attributes=False) == ast.dump(actual, include_attributes=False), name
def cold(tree):
    return next(n.value.value for n in tree.body if isinstance(n, ast.Assign)
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "_COLD_DEFINITION")
class RemoveFieldBranches(ast.NodeTransformer):
    def visit_If(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == "damage" and isinstance(node.test.ops[0], ast.In):
            if ast.literal_eval(node.test.comparators[0]) == ("field_class_slot", "field_class_type", "field_class_getattribute"):
                return node.orelse
        return node
restored_cold = RemoveFieldBranches().visit(ast.parse(cold(new_tree)))
assert ast.dump(restored_cold, include_attributes=False) == ast.dump(ast.parse(cold(old_tree)), include_attributes=False)
selectors = []
for node in new_tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        count = 1
        for deco in node.decorator_list:
            if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
                names = ast.literal_eval(deco.args[0])
                assert "request" not in [v.strip() for v in names.split(",")]
                assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                count *= len(deco.args[1].elts)
        selectors.append({"selector": test_path + "::" + node.name, "cases": count})
assert sum(n["cases"] for n in selectors) == 37
assert sha((q / "FROZEN.json").read_bytes()) == "96154c89cbaa78a417fd05be7d3afe826790d57204ea2162c6f029d3259536f3"
assert sha((q / "RECON_COPY_FIELD_OPEN1.json").read_bytes()) == "46424e17a78283cef401ab3a889b89a9aa4127e2d977154f81cd2ace37dbff55"
old_host = {name: sha((q / name).read_bytes()) for name in ["HOST_BASELINE.json", "HOST_REMEDY.json", "HOST_NEW6_AND_COLD_AST.json"]}
assert json.loads((q / "HOST_BASELINE.json").read_text(encoding="utf-8"))["count"] == 7
assert json.loads((q / "HOST_REMEDY.json").read_text(encoding="utf-8"))["count"] == 7
host = json.loads((q / "FIELD_HOST_NEW6.json").read_text(encoding="utf-8"))
assert host["source_sha256"] == sha(source) and host["test_sha256"] == sha(tests)
assert len(host["checks"]) == 6 and all(x["donor_calls"] == 0 for x in host["checks"])
result = {
    "grade": "FIELD_FIXED_SOURCE_ONLY_NO_NATIVE_OR_SPEED_ACCEPTANCE",
    "base": base, "successor_claim": "8379d1a65",
    "source_sha256": sha(source), "test_sha256": sha(tests),
    "Root_WIP_bytes_preserved_after_HF_only_claim": True,
    "actual_source_functions_changed_vs_e7": changed,
    "all_other_e7_source_functions_classes_exact": True,
    "all_original_baseline_top_nodes_inverse_exact": held,
    "old_test_functions_exact_except_only_three_cold_parameter_additions": True,
    "original_cold_program_inverse_exact_after_removing_only_two_new_Field_branches": True,
    "checker_role": "Existing _make_checked_market_copy remains exacte7: _require_checked_market_class alias+FunctionType+Code/globals/closure/default witnesses checked before require_class(definition). No new helper/registry.",
    "field_order": "Field kind/MRO/raw namespaces captured before spec getters at defining completion; all class surfaces rechecked before Field getattr and fields(kind), including fields() implicit _field_type. Original constructors/generic paths retained.",
    "selectors": selectors, "native_case_count": 37, "native": "ALL_UNRUN",
    "old_host_evidence_reused_not_rerun": old_host,
    "new_HOST_Field6": {"path": "FIELD_HOST_NEW6.json", "sha256": sha((q / "FIELD_HOST_NEW6.json").read_bytes()), "grade": host["grade"]},
    "current_statics": "Root-reported Ruff/format/Mypy2 GREEN on exact handed-off two WIP hashes; UID made NO source/test edit and did not replay these passed checks.",
    "limits": "No PG/native/performance/TCP/ENTRY acceptance; whole current source/dependencies/affected/native/gates/finalphase remain OPEN."
}
(q / "FIELD_FIXED_SOURCE_PROOF.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
(q / "FIELD_FIXED_SOURCE.patch").write_bytes(git("diff", base, "--", source_path, test_path))
print("FIELD_PROOF_OK", sha((q / "FIELD_FIXED_SOURCE_PROOF.json").read_bytes()))
print("OLD", len(held), "TOP NODES HELD; WHOLE37 UNRUN; ONLYNEWFIELD6 HOST qualified")
