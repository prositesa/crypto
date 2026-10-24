"""Independent bounded static source review; imports only the standard library."""

import ast
import copy
import hashlib
import json
from pathlib import Path

PROOF = Path(__file__).resolve().parent
ROOT = PROOF.parents[5]
CANDIDATE = PROOF.parent / "source"
receipt_path = PROOF / "source-ready.json"
receipt_raw = receipt_path.read_bytes()
assert hashlib.sha256(receipt_raw).hexdigest() == "356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1"
receipt = json.loads(receipt_raw)
symbol = json.loads((PROOF / "symbol-map.json").read_bytes())
original_root = ROOT / ".cache/si-impl/SI3/candidate/tree/src/trader_safebox/vault"


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def named(tree: ast.Module) -> dict[str, ast.AST]:
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            result[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node
        elif isinstance(node, ast.TypeAlias) and isinstance(node.name, ast.Name):
            result[node.name.id] = node
    return result


class Adapt(ast.NodeTransformer):
    def __init__(self, part: str) -> None:
        self.part = part
        self.mapping = symbol["parts"][part]["symbol_map"]
        self.aliases = symbol["parts"][part]["module_aliases"]

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id=self.mapping.get(node.id, node.id), ctx=node.ctx), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if isinstance(node.value, ast.Name) and node.value.id in self.aliases:
            other = self.aliases[node.value.id]
            return ast.copy_location(ast.Name(id=symbol["parts"][other]["symbol_map"].get(node.attr, node.attr), ctx=node.ctx), node)
        return self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node.name = self.mapping.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        node.name = self.mapping.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, str):
            node.value = node.value.replace("trader_safebox.vault", "trader.admin.vault")
        return node


files = []
for relative, pin in receipt["files"].items():
    raw = (CANDIDATE / relative).read_bytes()
    assert len(raw) == pin["bytes"]
    assert sha(raw) == pin["sha256"], relative
    files.append({"path": relative, "sha256": sha(raw), "bytes": len(raw)})
target_raw = (CANDIDATE / "src/trader/admin/vault/fileformat.py").read_bytes()
target_tree = ast.parse(target_raw)
target_nodes = named(target_tree)
parts = {}
for name, spec in symbol["parts"].items():
    raw = (original_root / f"{name}.py").read_bytes()
    assert sha(raw) == spec["source_sha256"], name
    parts[name] = named(ast.parse(raw))
mapped = []
mismatches = []
for entry in receipt["inverse_AST"]["parts"]:
    original = parts[entry["part"]][entry["original_name"]]
    expected = Adapt(entry["part"]).visit(copy.deepcopy(original))
    actual = target_nodes[entry["target_name"]]
    same = dump(expected) == dump(actual)
    mapped.append({"part": entry["part"], "original": entry["original_name"], "target": entry["target_name"], "exact_after_declared_mapping": same})
    if not same:
        mismatches.append({"part": entry["part"], "name": entry["original_name"], "expected": dump(expected), "actual": dump(actual)})

key_raw = (CANDIDATE / "src/trader/admin/vault/vaultkey.py").read_bytes()
old_key = (original_root / "vaultkey.py").read_bytes()
assert sha(old_key) == symbol["vaultkey_source_sha256"]
old_tree, new_tree = ast.parse(old_key), ast.parse(key_raw)
old_tree.body = old_tree.body[1:]
new_tree.body = new_tree.body[1:]
for node in ast.walk(old_tree):
    if isinstance(node, ast.ImportFrom) and node.module:
        node.module = node.module.replace("trader_safebox.vault", "trader.admin.vault")
key_exact = dump(old_tree) == dump(new_tree)

result = {"status": "INTERMEDIATE_STATIC_PIN_MAPPING_CHECK", "source_ready_sha256": sha(receipt_raw), "files": files, "mapped_nodes": len(mapped), "mapped": mapped, "mismatches": mismatches, "vaultkey_all_AST_except_module_doc_namespace_exact": key_exact, "runtime_imports_tests_native": 0}
(PROOF / "handoff-integrity-intermediate.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(files), "mapped_nodes": len(mapped), "mismatches": [{"part": row["part"], "name": row["name"]} for row in mismatches], "vaultkey_exact": key_exact}))
