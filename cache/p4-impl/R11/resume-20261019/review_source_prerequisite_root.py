"""Root exact source delta/AST proof; product modules are never imported."""
import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE / "source-prerequisite-root-baseline"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def funcs(raw):
    result = {}
    lines = raw.splitlines(keepends=True)
    def walk(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    first = min([child.lineno] + [item.lineno for item in child.decorator_list])
                    result[name] = (b"".join(lines[first-1:child.end_lineno]), ast.dump(child, include_attributes=False))
                walk(child, name + ".")
            else:
                walk(child, prefix)
    walk(ast.parse(raw))
    return result


clock_path = ROOT / "src/trader_domain/clock.py"
memory_path = ROOT / "src/trader/risk/memory_store.py"
old_clock, clock = (BASE / "clock.py").read_bytes(), clock_path.read_bytes()
old_memory, memory = (BASE / "memory_store.py").read_bytes(), memory_path.read_bytes()
old_funcs, new_funcs = funcs(old_clock), funcs(clock)
assert len(old_funcs) == 67
assert set(new_funcs) - set(old_funcs) == {"ClockOffsetEstimator.probe_once", "ClockOffsetEstimator.probe_once_async"}
assert all(new_funcs[name] == value for name, value in old_funcs.items())
tree = ast.parse(clock)
estimator = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ClockOffsetEstimator")
estimator.body = [node for node in estimator.body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name not in {"probe_once", "probe_once_async"}]
assert ast.dump(tree, include_attributes=False) == ast.dump(ast.parse(old_clock), include_attributes=False)
expected_probe = ast.parse("def probe_once(self, source: TimeSource) -> OffsetSample:\n start = self._probe_start()\n server_time_ms = source.server_time_ms()\n return self._probe_finish(start, server_time_ms)\nasync def probe_once_async(self, source: AsyncTimeSource) -> OffsetSample:\n start = self._probe_start()\n server_time_ms = await source.server_time_ms()\n return self._probe_finish(start, server_time_ms)\n")
actual_clock = ast.parse(clock)
estimator = next(node for node in actual_clock.body if isinstance(node, ast.ClassDef) and node.name == "ClockOffsetEstimator")
for expected in expected_probe.body:
    actual = next(node for node in estimator.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == expected.name)
    assert isinstance(actual.body[0], ast.Expr) and isinstance(actual.body[0].value, ast.Constant) and isinstance(actual.body[0].value.value, str)
    actual.body.pop(0)
    assert ast.dump(actual, include_attributes=False) == ast.dump(expected, include_attributes=False)

tree = ast.parse(memory)
repo = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MemoryRiskRepository")
capture = next(node for node in repo.body if isinstance(node, ast.FunctionDef) and node.name == "_capture_root")
expected = ast.parse("def _capture_root(self) -> _Root:\n with self._publication:\n  return self._root\n").body[0]
assert isinstance(capture.body[0], ast.Expr) and isinstance(capture.body[0].value, ast.Constant)
capture.body.pop(0)
assert ast.dump(capture, include_attributes=False) == ast.dump(expected, include_attributes=False)
repo.body.remove(capture)
for name in ("read", "lookup", "load_context", "commit"):
    method = next(node for node in repo.body if isinstance(node, ast.FunctionDef) and node.name == name)
    if name in {"lookup", "load_context"}:
        at = next(i for i, node in enumerate(method.body) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "_capture_root")
        method.body.pop(at)
        following = method.body[at]
        if name == "lookup":
            assert isinstance(following, ast.Assign) and isinstance(following.value, ast.Call)
            assert ast.dump(following.value.args[0]) == ast.dump(ast.Name(id="root", ctx=ast.Load()))
            following.value.args[0] = ast.Attribute(value=ast.Name(id="self", ctx=ast.Load()), attr="_root", ctx=ast.Load())
        else:
            assert isinstance(following, ast.Assign) and isinstance(following.value, ast.Call)
            owner = following.value.func.value
            assert isinstance(owner, ast.Attribute) and owner.attr == "contexts" and isinstance(owner.value, ast.Name) and owner.value.id == "root"
            owner.value = ast.Attribute(value=ast.Name(id="self", ctx=ast.Load()), attr="_root", ctx=ast.Load())
    else:
        assignment = next(node for node in method.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "_capture_root")
        assignment.value = ast.Attribute(value=ast.Name(id="self", ctx=ast.Load()), attr="_root", ctx=ast.Load())
assert ast.dump(tree, include_attributes=False) == ast.dump(ast.parse(old_memory), include_attributes=False)
old_m, new_m = funcs(old_memory), funcs(memory)
changed = {"MemoryRiskRepository." + name for name in ("read", "lookup", "load_context", "commit")}
assert set(new_m)-set(old_m) == {"MemoryRiskRepository._capture_root"}
assert all(new_m[name] == value for name, value in old_m.items() if name not in changed)
old_commit = next(node for node in ast.walk(ast.parse(old_memory)) if isinstance(node, ast.FunctionDef) and node.name == "commit")
new_commit = next(node for node in ast.walk(ast.parse(memory)) if isinstance(node, ast.FunctionDef) and node.name == "commit")
old_with = next(node for node in old_commit.body if isinstance(node, ast.With))
new_with = next(node for node in new_commit.body if isinstance(node, ast.With))
assert ast.get_source_segment(old_memory.decode(), old_with) == ast.get_source_segment(memory.decode(), new_with)
result = {
    "utc": datetime.now(UTC).isoformat(), "scope": "Root source-only exact delta review; no runtime/imports",
    "clock": {"before": sha(old_clock), "after": sha(clock), "all67_preexisting_function_bytes_and_AST_exact": True, "whole_module_AST_exact_after_only_two_new_methods_removed": True, "new_probe_bodies_exact_API": True},
    "repository": {"before": sha(old_memory), "after": sha(memory), "whole_module_AST_exact_after_only_capture_addition_and_four_callsites_reversed": True, "all_other_function_bytes_and_AST_exact": True, "final_CAS_with_block_bytes_exact": True, "same_existing_real_lock": True},
    "phase_acceptance": False, "source_owner_entry_authority": False,
}
target = HERE / "source-prerequisite-root-source-review.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(target), "sha256": sha(target.read_bytes()), "sources": [sha(clock), sha(memory)]}))
