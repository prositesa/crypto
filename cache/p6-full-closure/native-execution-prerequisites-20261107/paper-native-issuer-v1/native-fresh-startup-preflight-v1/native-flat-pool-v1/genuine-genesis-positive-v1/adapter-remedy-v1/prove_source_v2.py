import ast
import copy
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/root-g1-funddiag201"
Q = Path(__file__).parent
GQ = Q.parent
SOURCE = "src/trader_domain/paper_financial.py"
TEST = "tests/unit/paper/test_financial_schema_adapters.py"
sha = lambda data: hashlib.sha256(data).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
before_bytes = (Q / "BEFORE_paper_financial.py").read_bytes()
after_bytes = (W / SOURCE).read_bytes()
before, after = ast.parse(before_bytes.decode("utf-8")), ast.parse(after_bytes.decode("utf-8"))
assert sha(before_bytes) == "c48006bc6d33fe42a66f66b5fad3722091ca0ceab777e584578e986bd3c333e4"
old_nodes = [node for node in before.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
new_nodes = [node for node in after.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
restored = copy.deepcopy(new_nodes[:len(old_nodes)])
changed = next(node for node in restored if isinstance(node, ast.FunctionDef) and node.name == "_codec_typed")
calls = [node for node in ast.walk(changed) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_codec_schema_adapter"]
assert len(calls) == 1
assert dump(calls[0]) == dump(ast.parse("_codec_schema_adapter(annotation)", mode="eval").body)
calls[0].func.id = "TypeAdapter"
assert [dump(node) for node in old_nodes] == [dump(node) for node in restored]

def imports(tree):
    result = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            result.update((node.module, item.name, item.asname) for item in node.names)
        elif isinstance(node, ast.Import):
            result.update((None, item.name, item.asname) for item in node.names)
    return result

added_imports = imports(after) - imports(before)
assert not imports(before) - imports(after)
assert added_imports == {("dataclasses", "MISSING", None), ("enum", "Enum", None), ("types", "FunctionType", None), ("pydantic_core", "PydanticUndefined", None)}

test_tree = ast.parse((W / TEST).read_text(encoding="utf-8"))
test_functions = {node.name: node for node in test_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
original_functions = {node.name: node for node in before.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

class OriginalComparator(ast.NodeTransformer):
    names = {"_before_model": "_codec_model", "_before_typed": "_codec_typed", "_before_data": "_codec_data"}

    def visit_Name(self, node):
        node.id = self.names.get(node.id, node.id)
        return node

    def visit_FunctionDef(self, node):
        node.name = self.names.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "financial":
            return ast.copy_location(ast.Name(id=node.attr, ctx=node.ctx), node)
        return self.generic_visit(node)

comparators = {}
for old, new in OriginalComparator.names.items():
    normalized = OriginalComparator().visit(copy.deepcopy(test_functions[old]))
    assert dump(normalized) == dump(original_functions[new]), (old, new)
    comparators[old] = {"original": new, "normalized_ast_sha256": sha(dump(normalized).encode())}

selectors = []
case_count = 0
for name, node in test_functions.items():
    if not name.startswith("test_"):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            names = ast.literal_eval(decorator.args[0])
            names = names.replace(" ", "").split(",") if isinstance(names, str) else names
            assert "request" not in names
            count *= len(ast.literal_eval(decorator.args[1]))
    case_count += count
    selectors.append({"selector": TEST + "::" + name, "literal_cases": count})
assert case_count == 25

manifest = json.loads((GQ / "funding-pair-schedule-remedy-v1/ISOLATED_CLAIM.json").read_text(encoding="utf-8"))["working_src_sha256"]
actual_files = {path.relative_to(W).as_posix(): sha(path.read_bytes()) for path in (W / "src").rglob("*") if path.is_file() and path.suffix != ".pyc" and "__pycache__" not in path.parts}
assert set(actual_files) == set(manifest)
source_delta = {path: {"before": manifest[path], "after": digest} for path, digest in actual_files.items() if digest != manifest[path]}
assert set(source_delta) == {SOURCE}
g1_test = W / "tests/unit/service/test_native_paper_genesis.py"
if not g1_test.exists():
    # The exact original positive module is recorded in the retained leaf proof.
    leaf = json.loads((GQ / "leafC027-v1/SOURCE_PROOF.json").read_text(encoding="utf-8"))
    g1_candidates = [path for path in (W / "tests/unit/service").glob("*.py") if sha(path.read_bytes()) == "f78e981cd025e8dd2d0e3a8b053437825df79150b331d4cc5d2743ef0067d6dd"]
    assert len(g1_candidates) == 1
    g1_test = g1_candidates[0]
assert sha(g1_test.read_bytes()) == "f78e981cd025e8dd2d0e3a8b053437825df79150b331d4cc5d2743ef0067d6dd"
host = json.loads((Q / "HOST_CONTROLS_7.json").read_text(encoding="utf-8"))
assert len(host["results"]) == 25 and all(row["result"] == "PASS" for row in host["results"])
assert host["source_sha256"] == sha(after_bytes)
assert host["test_sha256"] == sha((W / TEST).read_bytes())
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
out = {
    "utc": datetime.datetime.now(datetime.UTC).isoformat(),
    "owner": "E11/e11_takeover/win-naji SAMEG1 isolated source",
    "claim_head": head,
    "lease_sha256": "cc3c6c48672267d13c8142b4760553d9f1ee5c0484ff20539641e8689f7301f6",
    "grade": "SOURCE_AND_HOST_DATA_ONLY_NATIVE_AFTER_UNRUN",
    "source": {"path": SOURCE, "before_sha256": sha(before_bytes), "after_sha256": sha(after_bytes), "whole_old_module_inverse": "EXACT after only one constructor expression and additive imports/EOF helpers", "old_nodes": len(old_nodes), "new_nodes": len(new_nodes)-len(old_nodes), "added_imports": sorted(added_imports)},
    "unchanged_original_function_ast": {name: sha(dump(node).encode()) for name, node in original_functions.items() if name != "_codec_typed"},
    "747_source_file_inventory": {"count": len(actual_files), "changed": source_delta, "all_other_src_exact201": True},
    "g1_original_test": {"path": g1_test.relative_to(W).as_posix(), "sha256": sha(g1_test.read_bytes()), "schedule_20coarse_9leaf_cap256_4s_oracles": "BYTE_EXACT322"},
    "test": {"path": TEST, "sha256": sha((W / TEST).read_bytes()), "original_comparator_ast": comparators, "literal_cases": case_count, "selectors": selectors},
    "host_controls": {"file": "HOST_CONTROLS_7.json", "sha256": sha((Q / "HOST_CONTROLS_7.json").read_bytes()), "pass": 25, "native_performance_authority": False},
    "retained_failures": ["native LEAF322 RED1 final age4.348s vs4s", "original HOST proxy policy constructs10 vs required1 before source", "initial HOST negative versionTrue oracle corrected to original comparator accepts bytes", "newtest Ruff/mypy preparation failures fixed, never native acceptance"],
    "remaining": "Root integrated source review/current defaultPG/actual Linux+ARM G1 and affected codec/caller/architecture/H1-H5 input qualification; financial/default/fullP5P6 OPEN",
}
(Q / "SOURCE_PROOF_V2_PRECOMMIT.json").write_text(json.dumps(out, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"source":out["source"],"test":out["test"]["sha256"],"cases":case_count,"src_count":len(actual_files),"g1":out["g1_original_test"],"proof_sha256":sha((Q/"SOURCE_PROOF_V2_PRECOMMIT.json").read_bytes())},indent=2))
