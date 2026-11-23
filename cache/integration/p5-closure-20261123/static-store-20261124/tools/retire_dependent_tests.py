import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
target = ROOT / "tests/unit/execution/test_reservations_handoff.py"
source = target.read_text(encoding="utf-8")
retire = {
    "test_native_store_binding_cannot_be_constructed_with_a_foreign_seal": "Canceled factory seal authentication; no real Writer, FULL or resource is involved.",
    "test_native_store_binding_detects_reflectively_replaced_operations": "Canceled own-code reflective callback substitution only; adjacent actual FULL/concurrent owner tests remain.",
}
tree = ast.parse(source)
lines = source.splitlines(keepends=True)
inventory = []
for node in sorted((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in retire), key=lambda n: n.lineno, reverse=True):
    first = min([node.lineno, *(n.lineno for n in node.decorator_list)]) - 1
    inventory.append({"path": str(target.relative_to(ROOT)).replace("\\", "/"), "node": node.name, "line": node.lineno, "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest(), "source_sha256": hashlib.sha256("".join(lines[first:node.end_lineno]).encode()).hexdigest(), "reason": retire[node.name], "disposition": "retired"})
    lines[first:node.end_lineno] = []
assert len(inventory) == len(retire)
target.write_text("".join(lines), encoding="utf-8", newline="\n")
target = ROOT / "tests/unit/service/test_runtime_inputs.py"
source = target.read_text(encoding="utf-8")
assert source.count("                assert not projection._issued") == 1
source = source.replace("                assert not projection._issued", "                assert not projection._native_attempts")
assert source.count("                assert not projection._native_results") == 1
source = source.replace("                assert not projection._native_results", "                assert projection.facts(recon_data.read()) is None")
target.write_text(source, encoding="utf-8", newline="\n")
(ROOT / ".cache/static-closure-store/dependent-retired-nodes.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
print(json.dumps(inventory, indent=2))
