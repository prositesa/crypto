"""CACHE ONLY AST/hash receipt; product and tests are never imported or run."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/fee-model-v1")
current = HERE / "test-candidates/tests/unit/ctl/test_paper_fee_wiring.py"
v1 = HERE / "native-candidate-v1-3635e5a9.py"
v2 = HERE / "native-candidate-v2-3923978c.py"


def sha(data):
    return hashlib.sha256(data).hexdigest()


assert sha(v1.read_bytes()) == "3635e5a955d04a44815fa659a5c48e7e796008fcb85c759b811303d6140a6703"
assert sha(v2.read_bytes()) == "3923978cf8347f7c3cdbb0d4ffaa95bd20db0327afa5579788612031f8646107"
old_tree, tree = ast.parse(v2.read_bytes()), ast.parse(current.read_bytes())
old = {node.name: ast.dump(node) for node in old_tree.body if isinstance(node, ast.FunctionDef)}
observed = {node.name: ast.dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)}
assert all(observed[name] == body for name, body in old.items())
case_counts = {}
for node in tree.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    count = 1
    for decorator in node.decorator_list:
        assert isinstance(decorator, ast.Call)
        assert isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize"
        values = decorator.args[1]
        assert isinstance(values, ast.List)
        count *= len(values.elts)
    case_counts[node.name] = count
assert len(case_counts) == 12 and sum(case_counts.values()) == 20
imports = [ast.unparse(node) for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
assert not any(".cache" in imported for imported in imports)
receipt = {
    "schema": "native-fee-test-candidate-static-review-v1",
    "candidate": str(current),
    "candidate_sha256": sha(current.read_bytes()),
    "candidate_bytes": len(current.read_bytes()),
    "preserved_v1_sha256": sha(v1.read_bytes()),
    "preserved_v2_sha256": sha(v2.read_bytes()),
    "all_v2_original_helpers_and_ten_case_oracles_ast_exact": True,
    "test_case_counts": case_counts,
    "test_functions": len(case_counts),
    "test_cases": sum(case_counts.values()),
    "imports_have_no_cache_dependency": True,
    "original_held_operation_observer": "Actual original method closure, not shared decorator-wrapper code; original native operation runs without replacement or mocked success before the observer mutates the genuine source.",
    "negative_private_mutations": "Actual private load.selection scalar or active prepared_association.binding, with every original field restored in finally. Original-before InvalidCommit; original-return mutation Stale/no publication.",
    "protected_scope": "No native held-account positive claim. Protection proposals are labeled synthetic complete financial graphs, independently evaluated/verified, used only as missing/closed fee cutset negatives. Their runtime coherence has not yet been executed.",
    "execution": "AST/hash only. No product imports, tests/runtime, tracked source edits or acceptance claim.",
}
target = HERE / "native-test-candidate-review-01a15df5.json"
target.write_bytes((json.dumps(receipt, indent=2) + "\n").encode("ascii"))
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "candidate_sha256": receipt["candidate_sha256"], "cases": sum(case_counts.values())}))
