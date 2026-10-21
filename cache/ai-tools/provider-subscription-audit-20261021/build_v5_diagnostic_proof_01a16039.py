"""Read-only AST/pin proof for the cache-only diagnostic candidate; no candidate import."""
import ast
import copy
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
old = root / "candidates-v4f"
new = root / "candidates-v5-diagnostic"
out = root / "v5-diagnostic-ast-preservation-01a16039.json"
assert not out.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
parse = lambda p: ast.parse(p.read_text(encoding="utf-8"))
old_source, new_source = parse(old / "install_verified_dsh.py"), parse(new / "install_verified_dsh.py")
old_test, new_test = parse(old / "test_install_verified_dsh.py"), parse(new / "test_install_verified_dsh.py")
named = lambda tree: {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
old_defs, new_defs = named(old_source), named(new_source)
changed = sorted(name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name]))
added = sorted(set(new_defs) - set(old_defs))
assert changed == ["Deadline", "child_run", "main", "run_staged_job", "smoke", "start_staged_job"]
assert added == ["attach_child_diagnostic", "diagnostic_usage", "previous_regular_bytes", "recovery_preconditions", "safe_child_diagnostic", "safe_error_class"]
assert set(old_defs) <= set(new_defs)
old_classes, new_classes = named(old_test), named(new_test)
original_test_names = sorted(
    f"{cls.name}.{method.name}"
    for cls in old_test.body if isinstance(cls, ast.ClassDef)
    for method in cls.body if isinstance(method, ast.FunctionDef) and method.name.startswith("test_")
)
assert len(original_test_names) == 58
for name in original_test_names:
    clsname, methodname = name.split(".")
    find = lambda cls: next(m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == methodname)
    assert dump(find(old_classes[clsname])) == dump(find(new_classes[clsname])), name
normalized_test = copy.deepcopy(new_test)
normalized_test.body = [n for n in normalized_test.body if not (
    isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in ("seed_previous_v1", "RecoveryDiagnosticTests", "ProbeDiagnosticTests")
)]
setup = next(m for m in named(normalized_test)["AsyncJobTests"].body if isinstance(m, ast.FunctionDef) and m.name == "setUp")
seed = [s for s in setup.body if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Name) and s.value.func.id == "seed_previous_v1"]
assert len(seed) == 1
setup.body.remove(seed[0])
assert dump(normalized_test) == dump(old_test), "Only the documented fixture seeding call may change the original whole test module"
asserts = lambda tree: [dump(n) for n in ast.walk(tree) if isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert"))]
assert asserts(normalized_test) == asserts(old_test)
new_names = sorted(
    f"{cls.name}.{method.name}"
    for cls in new_test.body if isinstance(cls, ast.ClassDef)
    for method in cls.body if isinstance(method, ast.FunctionDef) and method.name.startswith("test_")
    if f"{cls.name}.{method.name}" not in original_test_names
)
assert len(new_names) == 18

# Full source outside six changed old definitions, six added helpers and fixed
# namespace/previous-record constants is exactly the old AST.
namespace = {"WORKER_NAME", "JOB_NAME", "JOB_OWNER"}
previous_names = {"OLD_WORKER_NAME", "OLD_JOB_NAME", "OLD_JOB_ID", "OLD_SOURCE_SHA", "OLD_SOURCE_SIZE", "OLD_RECORDS"}
old_assigns = {n.targets[0].id: n for n in old_source.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
normalized_source = copy.deepcopy(new_source)
body = []
for node in normalized_source.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        if node.name in added:
            continue
        if node.name in changed:
            node = copy.deepcopy(old_defs[node.name])
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        name = node.targets[0].id
        if name in previous_names:
            continue
        if name in namespace:
            node = copy.deepcopy(old_assigns[name])
    body.append(node)
normalized_source.body = body
assert dump(normalized_source) == dump(old_source)

# The exact launcher/Popen configuration, pipe caps, timeout raises and cleanup
# syscalls remain literal old AST subtrees. The new handling adds metadata only.
old_child, new_child = old_defs["child_run"], new_defs["child_run"]
old_calls = [n for n in ast.walk(old_child) if isinstance(n, ast.Call)]
new_call_dumps = [dump(n) for n in ast.walk(new_child) if isinstance(n, ast.Call)]
calls = []
for call in old_calls:
    value = dump(call)
    assert value in new_call_dumps, ast.unparse(call)
    calls.append(ast.unparse(call))
old_smoke, new_smoke = old_defs["smoke"], new_defs["smoke"]
old_loop = next(n for n in old_smoke.body if isinstance(n, ast.For) and isinstance(n.iter, ast.Tuple))
new_loop = next(n for n in new_smoke.body if isinstance(n, ast.For) and isinstance(n.iter, ast.Tuple))
assert dump(old_loop.iter) == dump(new_loop.iter)
old_guards = [dump(n) for n in old_loop.body if isinstance(n, ast.If)]
new_guards = [dump(n) for n in new_loop.body if isinstance(n, ast.If)]
assert all(n in new_guards for n in old_guards)

result = {
    "status": "PASS_AST_SCOPE_AND_ORIGINAL_ASSERTIONS_PRESERVED",
    "no_candidate_import_or_execution": True,
    "baseline_source_sha256": sha(old / "install_verified_dsh.py"),
    "baseline_tests_sha256": sha(old / "test_install_verified_dsh.py"),
    "candidate_pins": {p.name: sha(p) for p in new.iterdir() if p.is_file()},
    "changed_original_source_definitions": changed,
    "added_source_helpers": added,
    "changed_namespaces": sorted(namespace),
    "added_previous_record_constants": sorted(previous_names),
    "all_other_source_AST_exact": True,
    "original58_test_methods_AST_exact": original_test_names,
    "original_whole_test_module_AST_exact_after_explicit_normalization": True,
    "normalization": "Remove new fixture helper + two new test classes; remove ONE seed_previous_v1(self.home) call from original AsyncJobTests.setUp. This is a required synthetic historical-v1 fixture addition, not an unchanged original setup claim.",
    "original_assertion_calls_and_assert_statements_AST_exact": len(asserts(old_test)),
    "new18_test_methods": new_names,
    "every_original_child_run_call_AST_present": calls,
    "smoke_exact_version_help_arguments_caps_and_output_acceptance_guards": True,
    "limits": {"install": 900, "verification": 90, "version": 15, "help": 20, "cleanup_wait": 2, "own_lock_wait": 5, "per_stream": 16384, "overflow_byte": 1, "job_metadata": 32768},
    "scope_limit": "This proves AST preservation boundaries and selected original child subtrees, not semantic equivalence of the six explicitly changed definitions. Independent full-source review and actual CLI evidence remain required.",
}
out.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"path": str(out), "sha256": sha(out), "original_tests": len(original_test_names), "new_tests": len(new_names)}, indent=2))
