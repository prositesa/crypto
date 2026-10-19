"""Independent root AST/byte and critical-section review; no product import."""
import argparse
import ast
import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE / "owned-clock-controller-root-baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--memory", required=True)
parser.add_argument("--clock-source", required=True)
args = parser.parse_args()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def cls(tree, name):
    return next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)


def fn(owner, name):
    return next(node for node in owner.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def functions(raw):
    result = {}
    lines = raw.splitlines(keepends=True)
    def visit(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    first = min([child.lineno] + [item.lineno for item in child.decorator_list])
                    result[name] = (b"".join(lines[first-1:child.end_lineno]), dump(child))
                visit(child, name + ".")
            else:
                visit(child, prefix)
    visit(ast.parse(raw))
    return result


old = (BASE / "memory_store.py").read_bytes()
new = (ROOT / "src/trader/risk/memory_store.py").read_bytes()
source = (ROOT / "src/trader/risk/clock_source.py").read_bytes()
assert (sha(new), sha(source)) == (args.memory, args.clock_source)
clock = (ROOT / "src/trader_domain/clock.py").read_bytes()
assert clock == (BASE / "clock.py").read_bytes()
assert sha(clock) == "4991e63c6277ee19d5a5f71933912b364fe5d3057e9bfcdad61e5fda6ea5d7a0"
assert len(functions(clock)) == 69
old_funcs, new_funcs = functions(old), functions(new)
changed = {"MemoryRiskRepository.__init__", "MemoryRiskRepository._prepare"}
assert all(new_funcs[name] == value for name, value in old_funcs.items() if name not in changed)
old_tree, tree = ast.parse(old), ast.parse(new)
original_repo, repo = cls(old_tree, "MemoryRiskRepository"), cls(tree, "MemoryRiskRepository")
assert ast.get_source_segment(old.decode(), fn(original_repo, "commit")) == ast.get_source_segment(new.decode(), fn(repo, "commit"))
init = fn(repo, "__init__")
assert [arg.arg for arg in init.args.kwonlyargs] == ["states", "ledgers", "clock_config"]
assert init.args.kw_defaults == [None, None, None]
init.args.kwonlyargs.pop(); init.args.kw_defaults.pop()
copy_line = ast.parse("configured = _copy_clock_config(clock_config)").body[0]
controller_line = ast.parse("self._clock_controller = OwnedClockController(self, configured)").body[0]
assert sum(dump(node) == dump(copy_line) for node in init.body) == 1
assert sum(dump(node) == dump(controller_line) for node in init.body) == 1
init.body = [node for node in init.body if dump(node) not in {dump(copy_line), dump(controller_line)}]
initial = next(node for node in init.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Attribute) and node.targets[0].attr == "_root" and isinstance(node.targets[0].value, ast.Name) and node.targets[0].value.id == "self")
assert isinstance(initial.value, ast.Call) and isinstance(initial.value.func, ast.Name) and initial.value.func.id == "_Root"
expected_leaf = ast.parse("_OwnedClock(configured.source, _new_clock_snapshot(policy=configured.policy, samples=(), invalidated=False))", mode="eval").body
assert len(initial.value.args) == 6 and dump(initial.value.args[-1]) == dump(expected_leaf)
initial.value.args.pop()
assert dump(init) == dump(fn(original_repo, "__init__"))
prepare = fn(repo, "_prepare")
root_call = [node for node in ast.walk(prepare) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_Root"]
assert len(root_call) == 1 and len(root_call[0].args) == 6
assert dump(root_call[0].args[-1]) == dump(ast.parse("base.clock", mode="eval").body)
root_call[0].args.pop()
assert dump(prepare) == dump(fn(original_repo, "_prepare"))
repo.body.remove(fn(repo, "clock_source"))
root = cls(tree, "_Root")
clock_field = [node for node in root.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "clock"]
assert len(clock_field) == 1 and dump(clock_field[0].annotation) == dump(ast.Name(id="_OwnedClock", ctx=ast.Load()))
root.body.remove(clock_field[0])
tree.body = [node for node in tree.body if not isinstance(node, ast.ClassDef) or node.name not in {"_OwnedClock", "OwnedClockController"}]
for node in list(tree.body):
    if isinstance(node, ast.ImportFrom) and node.module in {"trader.risk.clock_source", "trader_domain.clock"}:
        tree.body.remove(node)
    elif isinstance(node, ast.ImportFrom) and node.module == "trader_domain.venues":
        node.names = [item for item in node.names if item.name != "VenueId"]
tree.body[0] = copy.deepcopy(old_tree.body[0])  # Explicitly allowed component-scope module doc update.
assert dump(tree) == dump(old_tree)

actual = ast.parse(new)
controller = cls(actual, "OwnedClockController")
probe = fn(controller, "probe_once")
probe_with = [node for node in probe.body if isinstance(node, ast.With)]
assert len(probe_with) == 1 and not any(isinstance(node, ast.Call) for node in ast.walk(probe_with[0]))
assert dump(probe_with[0].items[0].context_expr) == dump(ast.parse("repository._publication", mode="eval").body)
invalidate = fn(controller, "invalidate")
invalid_with = [node for node in invalidate.body if isinstance(node, ast.With)]
assert len(invalid_with) == 1
calls = [node for node in ast.walk(invalid_with[0]) if isinstance(node, ast.Call)]
assert len(calls) == 1
expected_shell = ast.parse("_Root(latest.head, latest.books, latest.receipts, latest.contexts, latest.records, owned)", mode="eval").body
assert dump(calls[0]) == dump(expected_shell)
assert dump(invalid_with[0].items[0].context_expr) == dump(ast.parse("repository._publication", mode="eval").body)
result = {
    "utc": datetime.now(UTC).isoformat(), "sources": {"src/trader/risk/memory_store.py": sha(new), "src/trader/risk/clock_source.py": sha(source)},
    "whole_clock_bytes_unchanged_all69functions": True,
    "all_old_memory_functions_except_constructor_prepare_bytes_and_AST_exact": True,
    "constructor_AST_exact_after_only_config_copy_required_argument_initial_clock_child_and_controller_removed": True,
    "prepare_AST_exact_after_only_base_clock_argument_removed": True,
    "whole_old_memory_AST_exact_after_only_allowed_additions_and_scope_doc_reversed": True,
    "entire_financial_commit_bytes_exact": True,
    "probe_critical_section_no_calls_all_candidate_and_outcome_construction_before_lock": True,
    "invalidation_critical_section_one_exact_native_fixed6field_Root_shell_only": True,
    "scope": "Source structural review plus root full actual new module/delta read; runtime/tests pending. No actual runtime allwriterclosure/ENTRY/fullR11 acceptance.",
}
target = HERE / "owned-clock-root-source-review.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(target), "sha256": sha(target.read_bytes())}))
