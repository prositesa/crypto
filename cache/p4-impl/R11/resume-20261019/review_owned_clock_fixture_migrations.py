"""Independent AST proof of eight configuration-only fixture migrations."""
import ast
import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE / "owned-clock-controller-root-baseline"
NAMES = ("test_memory_store.py", "test_cash_memory.py", "test_memory_publication_capture.py")


class RemoveConfig(ast.NodeTransformer):
    def __init__(self):
        self.calls = 0

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "MemoryRiskRepository":
            self.calls += 1
            configs = [arg for arg in node.keywords if arg.arg == "clock_config"]
            assert len(configs) == 1
            assert ast.dump(configs[0].value) == ast.dump(ast.parse("_clock_config()", mode="eval").body)
            node.keywords.remove(configs[0])
        return node


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


proof = {}
total = 0
for name in NAMES:
    old = (BASE / name).read_bytes()
    new = (ROOT / "tests/unit/risk" / name).read_bytes()
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    original_nodes = {(type(node).__name__, node.name): node for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    transform = RemoveConfig()
    new_tree = transform.visit(copy.deepcopy(new_tree))
    restored_nodes = {(type(node).__name__, node.name): node for node in new_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(dump(restored_nodes[key]) == dump(node) for key, node in original_nodes.items()), name
    expected_new = {("ClassDef", "_NoClockProbe"), ("FunctionDef", "_clock_config")} if name == "test_memory_store.py" else set()
    assert set(restored_nodes)-set(original_nodes) == expected_new
    total += transform.calls
    proof[name] = {"before": sha(old), "after": sha(new), "constructor_calls": transform.calls, "all_preexisting_top_level_functions_and_classes_AST_exact_after_only_config_keyword_removed": True, "preexisting_nodes": len(original_nodes), "only_new_nodes": sorted(expected_new)}
assert total == 8
target = HERE / "owned-clock-root-fixture-review.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump({"utc": datetime.now(UTC).isoformat(), "eight_config_only_calls": total, "files": proof, "economic_fixture_changes": False, "runtime_calls": 0}, stream, indent=2); stream.write("\n")
print(json.dumps({"artifact": str(target), "sha256": sha(target.read_bytes()), "calls": total}))
