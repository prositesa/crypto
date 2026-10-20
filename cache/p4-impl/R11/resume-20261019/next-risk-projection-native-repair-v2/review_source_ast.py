"""Read cached/actual source AST only; no product import, mypy or pytest."""
import ast
import hashlib
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda b: hashlib.sha256(b).hexdigest()
old = (ROOT / "src/trader/admin/ctl/virtual_account.py").read_bytes()
new = (HERE / "native.candidate.py").read_bytes()
assert sha(old) == "dedb81f784341fc14e2f5edc7fe157b07f37d7e587d320fc313cf30d4faa2282"
assert sha(new) == "e73c9158c32f878df85d04a89b5310a1dfc673600f2eca2ddef0bf70e82e79a5"
def defs(raw, kinds):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body if isinstance(node, kinds)}
old_fn = defs(old, (ast.FunctionDef, ast.AsyncFunctionDef))
new_fn = defs(new, (ast.FunctionDef, ast.AsyncFunctionDef))
changed = [name for name in old_fn if old_fn[name] != new_fn[name]]
assert changed == ["_original_native_functions"]
assert set(new_fn) - set(old_fn) == {"_original_ordering_fields"}
assert defs(old, (ast.ClassDef,)) == defs(new, (ast.ClassDef,))
receipt = {"schema":"same-r11-native-risk-repair-v2-unchanged-algorithm-ast-v1","actualSha256":sha(old),"candidateSha256":sha(new),"existingTopLevelClassASTExact":True,"changedOldFunctions":changed,"addedFunctions":sorted(set(new_fn)-set(old_fn)),"allOtherOldFunctionASTExact":True,"noProductImportsOrTests":True}
raw = (json.dumps(receipt, indent=2) + "\n").encode()
with (HERE / "native-old-functions-classes-ast-review.json").open("xb") as stream:
    stream.write(raw)
print(json.dumps({"sha256":sha(raw),"receipt":str(HERE / "native-old-functions-classes-ast-review.json")}))
