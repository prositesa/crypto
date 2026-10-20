"""Mechanically reverse only declared genesis edits, then compare the whole old AST."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
NAME = "src/trader/risk/memory_store.py"
old_bytes = (HERE / "virtual-account-root-baseline/before" / NAME).read_bytes()
current_bytes = (ROOT / NAME).read_bytes()
old = ast.parse(old_bytes)
current = ast.parse(current_bytes)
reversed_tree = copy.deepcopy(current)

def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)

def class_node(tree: ast.Module, name: str) -> ast.ClassDef:
    return next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == name)

def method(kind: ast.ClassDef, name: str) -> ast.FunctionDef:
    return next(x for x in kind.body if isinstance(x, ast.FunctionDef) and x.name == name)

def assigns(node: ast.stmt, name: str) -> bool:
    return isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name

assert hashlib.sha256(old_bytes).hexdigest() == "28d04be6f36e84c85c4f18a85ca3f874a0bcff1a7dcce2bd06e25aa3430d296b"
imports = {"trader.risk.virtual_account", "trader_domain.virtual_account"}
assert len([x for x in reversed_tree.body if isinstance(x, ast.ImportFrom) and x.module in imports]) == 2
reversed_tree.body = [x for x in reversed_tree.body if not (isinstance(x, ast.ImportFrom) and x.module in imports)]
book = class_node(reversed_tree, "_Book")
last = book.body.pop()
assert isinstance(last, ast.AnnAssign) and isinstance(last.target, ast.Name) and last.target.id == "virtual"
assert dump(book) == dump(class_node(old, "_Book"))
assert dump(class_node(current, "_Root")) == dump(class_node(old, "_Root"))
kind = class_node(reversed_tree, "MemoryRiskRepository")
old_kind = class_node(old, "MemoryRiskRepository")
accessor = method(kind, "virtual_account")
kind.body.remove(accessor)
init = method(kind, "__init__")
assert init.args.kwonlyargs[-1].arg == "pending_virtual"
assert dump(init.args.kw_defaults[-1]) == dump(ast.Tuple(elts=[], ctx=ast.Load()))
init.args.kwonlyargs.pop()
init.args.kw_defaults.pop()
body = []
removed = []
for node in init.body:
    text = ast.unparse(node)
    if (
        text.startswith("if hasattr(self, '_root'):")
        or text == "_tuple(pending_virtual)"
        or assigns(node, "declarations")
        or assigns(node, "pending")
        or text.startswith("if len(pending) != len(declarations):")
        or text.startswith("self._virtual_accounts =")
    ):
        removed.append(text)
    else:
        body.append(node)
assert len(removed) == 6
init.body = body
loop = next(x for x in init.body if isinstance(x, ast.For))
old_loop = next(x for x in method(old_kind, "__init__").body if isinstance(x, ast.For))
virtual_assignment = next(x for x in loop.body if assigns(x, "virtual"))
loop.body.remove(virtual_assignment)
branch = next(x for x in loop.body if isinstance(x, ast.If) and ast.unparse(x.test) == "virtual is not None")
assert len(branch.orelse) == 1 and isinstance(branch.orelse[0], ast.If)
original_rejection = branch.orelse[0]
assert ast.unparse(original_rejection.test) == "not scoped"
loop.body[loop.body.index(branch)] = original_rejection
assignment = loop.body[-1]
assert isinstance(assignment, ast.Assign) and isinstance(assignment.value, ast.Call)
assert ast.unparse(assignment.value.func) == "_Book" and ast.unparse(assignment.value.args[-1]) == "virtual"
assignment.value.args.pop()
assert dump(loop) == dump(old_loop)
union_if = next(x for x in init.body if isinstance(x, ast.If) and isinstance(x.test, ast.Compare) and isinstance(x.test.left, ast.BinOp))
union = union_if.test.left
assert isinstance(union, ast.BinOp) and isinstance(union.op, ast.BitOr) and ast.unparse(union.right) == "set(pending)"
union_if.test.left = union.left
assert dump(init) == dump(method(old_kind, "__init__"))
commit = method(kind, "commit")
pending = [x for x in commit.body if isinstance(x, ast.If) and "_PendingVirtual" in ast.unparse(x.test)]
assert len(pending) == 1
commit.body.remove(pending[0])
assert dump(commit) == dump(method(old_kind, "commit"))
prepare = method(kind, "_prepare")
calls = [x for x in ast.walk(prepare) if isinstance(x, ast.Call) and ast.unparse(x.func) == "_Book"]
assert len(calls) == 1 and len(calls[0].args) == 5 and ast.unparse(calls[0].args[-1]) == "book.virtual"
calls[0].args.pop()
assert dump(prepare) == dump(method(old_kind, "_prepare"))
assert dump(reversed_tree) == dump(old)
tail_marker = b"        with self._publication:\n            latest = self._root\n            previous = latest.receipts.get(key)"
old_tail = old_bytes[old_bytes.index(tail_marker):old_bytes.index(b"    @staticmethod\n    def _prepare(")]
new_tail = current_bytes[current_bytes.index(tail_marker):current_bytes.index(b"    @staticmethod\n    def _prepare(")]
assert new_tail == old_tail
result = {"status": "WHOLE_OLD_MEMORY_AST_EXACT_AFTER_ONLY_DECLARED_GENESIS_EDITS",
          "baseline_sha256": hashlib.sha256(old_bytes).hexdigest(),
          "current_sha256": hashlib.sha256(current_bytes).hexdigest(),
          "root7_AST_exact": True, "old_Book_four_fields_exact": True,
          "old_constructor_AST_exact_after_declared_pending_and_reset_guard_reversal": True,
          "commit_AST_exact_after_only_pending_guard_removal": True,
          "prepare_AST_exact_after_only_virtual_child_carry_removal": True,
          "entire_old_module_AST_exact_after_declared_reversal": True,
          "actual_old_financial_publication_and_duplicate_recovery_tail_byte_exact": True,
          "runtime_tests": False, "phase_acceptance": False}
target = HERE / "virtual-account-memory-preservation.json"
with target.open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps(result))
