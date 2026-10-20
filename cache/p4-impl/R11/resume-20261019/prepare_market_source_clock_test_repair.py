"""Cache-only candidate for the actual old Root-arity regression; do not apply."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
NAME = "tests/unit/risk/test_owned_clock_source.py"
EXPECTED = "d79a829afcc227ed5f581e874dc6b5bc528ca795fc176f8957b6f7fc38c569fd"
before = (ROOT / NAME).read_bytes()
assert hashlib.sha256(before).hexdigest() == EXPECTED
text = before.decode("utf-8")
old = "        assert len(args) == 6\n"
new = "        assert len(args) == 7\n        assert args[6] is latest.market\n"
assert text.count(old) == 1
after = text.replace(old, new).encode("utf-8")
old_tree, new_tree = ast.parse(before), ast.parse(after)
restored = copy.deepcopy(new_tree)
top = next(node for node in restored.body if isinstance(node, ast.FunctionDef) and node.name == "test_invalidation_only_builds_one_latest_native_shell_and_allocation_failure_is_honest")
shell = next(node for node in top.body if isinstance(node, ast.FunctionDef) and node.name == "shell")
old_assert = ast.parse("assert len(args) == 6").body[0]
new_assert = ast.parse("assert len(args) == 7").body[0]
market_assert = ast.parse("assert args[6] is latest.market").body[0]
assert sum(ast.dump(node) == ast.dump(new_assert) for node in shell.body) == 1
assert sum(ast.dump(node) == ast.dump(market_assert) for node in shell.body) == 1
shell.body = [old_assert if ast.dump(node) == ast.dump(new_assert) else node for node in shell.body if ast.dump(node) != ast.dump(market_assert)]
assert ast.dump(old_tree) == ast.dump(restored)
folder = HERE / "market-source-clock-test-repair-candidate"
folder.mkdir(exist_ok=False)
before_path, after_path = folder / "before" / NAME, folder / "candidate" / NAME
for path, raw in ((before_path, before), (after_path, after)):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
patch = "".join(difflib.unified_diff(text.splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="a/" + NAME, tofile="b/" + NAME))
(folder / "candidate.diff").write_text(patch, encoding="utf-8")
receipt = {
    "target": NAME,
    "before_sha256": EXPECTED,
    "candidate_sha256": hashlib.sha256(after).hexdigest(),
    "only_changes": "Root arity6→7 and an additional identity assertion for the exact latest market child. All previous AST is exact after reversing only these two declared changes.",
    "old_module_AST_exact_after_declared_reversal": True,
    "original_assertion_count": sum(isinstance(node, ast.Assert) for node in ast.walk(old_tree)),
    "candidate_assertion_count": sum(isinstance(node, ast.Assert) for node in ast.walk(new_tree)),
    "canonical_unchanged": (ROOT / NAME).read_bytes() == before,
    "applied": False,
    "runtime_tests": False,
    "requires": "After original Linux finishes and root reads full933 evidence: claim/sync/adopt added test path before application.",
}
with (folder / "receipt.json").open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
print(json.dumps(receipt))
