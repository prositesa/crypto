"""Contextually join exact measured controls/extraction into preserved active watch WIP."""
import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
B = C / ".claude/worktrees/p6-default-portal-causal-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
saved = json.loads((C / ".cache/integration/p6-default-portal-ca-01a20b61/final-causal-v1/active-integration-WIP.json").read_bytes())
for path, digest in saved["source"].items():
    if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("preserve active WIP before measured repair adoption: " + path)
module_path = "deploy/router/portal_tls.py"
test_path = "tests/unit/deploy/test_portal_tls.py"
before_module = (W / module_path).read_text(encoding="utf-8")
baseline_module = (B / module_path).read_text(encoding="utf-8")
baseline_tree = ast.parse(baseline_module)
helper = next(node for node in baseline_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_pending_generation")
helper_text = ast.get_source_segment(baseline_module, helper)
if helper_text is None or "def _pending_generation(" in before_module:
    raise RuntimeError("exact new extracted helper required")
start = before_module.index('        pending = pointer(base.read("pending.json", META_LIMIT))\n')
end = before_module.index('        directory = _directory(kernel, ROOT / generation)\n', start)
after_module = before_module[:start] + "        generation = _pending_generation(base, budget)\n" + before_module[end:]
point = "def worker(kernel: NativeKernel, budget: Budget) -> PairInfo:"
after_module = after_module.replace(point, helper_text + "\n\n\n" + point, 1)
inverse = ast.parse(after_module)
new_helper = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "_pending_generation")
inverse.body.remove(new_helper)
worker = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "worker")
lifetime = next(node for node in worker.body if isinstance(node, ast.Try))
at = next(index for index, node in enumerate(lifetime.body) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_pending_generation")
lifetime.body[at:at + 1] = new_helper.body[:-1]
if ast.dump(ast.parse(before_module), include_attributes=False) != ast.dump(inverse, include_attributes=False):
    raise RuntimeError("preserve all active watch/Root guard AST while extracting transaction")
before_test = (W / test_path).read_text(encoding="utf-8")
baseline_test = (B / test_path).read_text(encoding="utf-8")
new_names = {
    "test_native_directory_close_preserves_the_active_observation_primary", "OffsetClock",
    "test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth",
    "test_expired_retirement_keeps_the_actual_unreaped_group_without_new_cleanup_effects",
    "test_interrupted_owned_generation_is_recovered_from_durable_pending_intent",
    "test_unlisted_foreign_generation_stays_held_and_unchanged",
}
after_test = before_test.replace("import selectors\n", "import select\nimport selectors\nimport signal\n", 1)
for node in ast.parse(baseline_test).body:
    if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in new_names:
        if any(isinstance(old, (ast.ClassDef, ast.FunctionDef)) and old.name == node.name for old in ast.parse(before_test).body):
            raise RuntimeError("new causal control already present")
        first = min([node.lineno, *[decorator.lineno for decorator in getattr(node, "decorator_list", ())]])
        lines = baseline_test.splitlines(keepends=True)
        after_test += "\n\n" + "".join(lines[first - 1:node.end_lineno]).rstrip() + "\n"
old_controls = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(before_test).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
joined = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(after_test).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
baseline_controls = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(baseline_test).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
if any(joined.get(name) != value for name, value in old_controls.items()) or any(joined.get(name) != baseline_controls[name] for name in new_names):
    raise RuntimeError("all active24 and measured causal6 AST must remain exact")
patch = ""
for path, before, after in ((module_path, before_module, after_module), (test_path, before_test, after_test)):
    patch += "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
O.mkdir(exist_ok=True)
patch_path = O / "controls-contextual.patch"
if patch_path.exists():
    raise RuntimeError("preserve existing contextual adoption")
patch_path.write_text(patch, encoding="utf-8", newline="\n")
for arguments in (("apply", "--check", str(patch_path)), ("apply", str(patch_path))):
    subprocess.run(["git", "-C", str(W), *arguments], check=True, capture_output=True)
(O / "causal-adoption.json").write_text(json.dumps({"baseline": "cba8d082cc2a13fce11d6e9f2c2032888c88aa06", "baseline_RED_archive_sha256": "d827b624fd6421d093c289e2f3e133e8638b1bb974a70b798eecc67891e83b24", "active24_and_causal6_AST_exact": True, "extraction_inverse_AST_exact": True, "Root_guard_unchanged": True, "patch_sha256": hashlib.sha256(patch_path.read_bytes()).hexdigest(), "runtime": "UNRUN", "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
print("measured causal6 and exact extraction contextually adopted; active24/watch AST held")
