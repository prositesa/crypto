"""Development-only source/delta proof; no project import or product execution."""

import ast
import difflib
import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = HERE.parent.parent
R23 = CACHE / "b6-security-calls-union-r23"
R4 = CACHE / "b6-special-scenarios-r4"
PATHS = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_brain_composed.py")
BASE = "e191dd12a31089c465ce56c54016e378a58c9b56"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def tree(path):
    return ast.parse(path.read_bytes())


def label(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


def nodes(parsed):
    return {label(n): n for n in parsed.body if label(n) is not None}


allowed = {
    PATHS[0]: {
        "_BRAIN_COMPOSED_REQUIRED_SOURCE", "_BRAIN_COMPOSED_EXPECTATIONS",
        "_brain_composed_observation_refused", "_brain_composed_runner_refused", "_brain_composed_image_exit_refused",
        "_brain_composed_surface_read_refused", "_brain_composed_poison_refused",
        "_brain_composed_target_checks_refused", "_brain_composed_proc_refused", "brain_composed_native_findings",
    },
    PATHS[1]: {"SCENARIOS", "EXPECTED", "_grammar_data", "_security_grammar_data"},
}
preservation = []
for path in PATHS:
    before, after = tree(HERE / "before" / path), tree(HERE / "source" / path)
    a, b = nodes(before), nodes(after)
    missing = sorted(set(a) - set(b))
    changed = sorted(name for name in a.keys() & b.keys() if dump(a[name]) != dump(b[name]))
    assert not missing, (path, missing)
    assert set(changed) <= allowed[path], (path, changed)
    # Hold unnamed imports and other top-level expressions, not only definitions.
    assert [dump(n) for n in before.body if label(n) is None] == [dump(n) for n in after.body if label(n) is None]
    preservation.append({"path": path, "old_named_nodes": len(a), "unchanged_named_nodes": len(a) - len(changed), "changed_nodes": changed, "new_nodes": sorted(set(b) - set(a)), "missing": missing, "unnamed_imports_and_expressions_held": True})

# Independent actual committed e191 fault oracle, not an obsolete packet replacement.
actual = subprocess.run(["git", "-C", str(ROOT), "show", BASE + ":" + PATHS[1]], capture_output=True, check=True).stdout
actual_defs = nodes(ast.parse(actual))
final_tests = nodes(tree(HERE / "source" / PATHS[1]))
for name in ("_descriptor_identity", "test_partial_worker_pipe_acquisition_retires_the_first_owned_pair"):
    assert dump(actual_defs[name]) == dump(final_tests[name]), name

controls = {}
for packet in (R23, R4):
    frozen = nodes(tree(packet / "source" / PATHS[1]))
    required = {name: n for name, n in frozen.items() if name.startswith("test_")}
    for name, node in required.items():
        assert name in final_tests and dump(node) == dump(final_tests[name]), (packet.name, name)
    controls[packet.name] = sorted(required)

gate = nodes(tree(HERE / "source" / PATHS[0]))
special_gate = nodes(tree(R4 / "source" / PATHS[0]))
for name in ("_BRAIN_COMPOSED_EXPECTATIONS", "_brain_composed_status_refused", "_brain_composed_exec_failure_refused", "_brain_composed_memory_refused", "_brain_composed_cancel_refused"):
    assert dump(gate[name]) == dump(special_gate[name]), name
expected = ast.literal_eval(gate["_BRAIN_COMPOSED_EXPECTATIONS"].value)
scenarios = ast.literal_eval(final_tests["SCENARIOS"].value)
assert tuple(expected) == scenarios == tuple(f"S{i:02d}" for i in range(1, 27))
required_source = set(ast.literal_eval(gate["_BRAIN_COMPOSED_REQUIRED_SOURCE"].value.args[0]))
r4_required = set(ast.literal_eval(special_gate["_BRAIN_COMPOSED_REQUIRED_SOURCE"].value.args[0]))
assert required_source == r4_required | {"tests/unit/deploy/brain_security_controls.py", "src/trader_harness/supervisor/attest_output.py", "src/trader_safebox/attestd/reply.py", "src/trader_safebox/data/MANIFEST.toml"}
for source in sorted(required_source):
    assert (HERE.parent / "shadow" / source).is_file(), source

# Static case count only: pytest is not imported and no prepared unit runs here.
def param_count(node):
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return len(node.elts)
    if isinstance(node, ast.Name) and node.id == "SCENARIOS":
        return len(scenarios)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
        return len(range(*(ast.literal_eval(arg) for arg in node.args)))
    raise AssertionError(ast.dump(node))


test_rows = []
for name, node in final_tests.items():
    if not name.startswith("test_"):
        continue
    counts = []
    for deco in node.decorator_list:
        if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
            counts.append(param_count(deco.args[1]))
    test_rows.append({"name": name, "prepared_parameter_cells": math.prod(counts)})
proof = {
    "format": "p7.b6.r234.gate-preservation.v1", "base_git": BASE,
    "R23_manifest_sha256": sha((R23 / "MANIFEST.json").read_bytes()),
    "R4_manifest_sha256": sha((R4 / "MANIFEST.json").read_bytes()),
    "contextual_delta": preservation,
    "actual_e191_descriptor_helper_and_real_pipe_fault_oracle_AST_held": True,
    "all_frozen_R23_R4_negative_and_positive_test_function_AST_held": controls,
    "R4_status_failure_memory_Core_schemas_AST_held": True,
    "unrelated_Gate_selector_fence_Role22_Source17_55_timer180_nodes_held": True,
    "scenario_count": len(scenarios), "required_source": sorted(required_source),
    "test_functions": len(test_rows), "prepared_parameter_cells": sum(row["prepared_parameter_cells"] for row in test_rows), "prepared_tests": test_rows,
    "product_imports_or_tests_executed": False, "runtime_executed": False,
    "review_or_qualification_granted": False, "static_development_proof_is_not_runtime_authority": True,
}
(HERE / "AST_OUTSIDE_DELTA.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")

chunks = []
for path in PATHS:
    before, after = (HERE / "before" / path).read_bytes(), (HERE / "source" / path).read_bytes()
    assert b"\r\n" not in before and b"\r\n" not in after
    delta = "".join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
    chunks.append(f"diff --git a/{path} b/{path}\nindex {blob(before)}..{blob(after)} 100644\n" + delta)
patch = HERE / "B6_R234_GATE_VS_R23.full-index.patch"
patch.write_text("".join(chunks), encoding="utf-8", newline="\n")
apply_root = HERE / "apply-proof-v1"
assert apply_root.resolve().is_relative_to(HERE.resolve())
assert not apply_root.exists(), "Preserve existing proof; choose a new owned proof directory for changed source"
for path in PATHS:
    destination = apply_root / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "before" / path, destination)
prefix = apply_root.relative_to(ROOT).as_posix()
checks = []
for extra in (["--check"], []):
    argv = ["git", "apply", *extra, "--directory=" + prefix, str(patch)]
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
    checks.append({"argv": argv, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
    assert result.returncode == 0, checks[-1]
verified = []
for path in PATHS:
    before, after = (HERE / "before" / path).read_bytes(), (HERE / "source" / path).read_bytes()
    assert (apply_root / path).read_bytes() == after
    verified.append({"path": path, "before_sha256": sha(before), "after_sha256": sha(after), "before_git_blob": blob(before), "after_git_blob": blob(after), "bytes": len(after)})
report = {"format": "p7.b6.r234.gate-patch-proof.v1", "patch": patch.name, "patch_sha256": sha(patch.read_bytes()), "proof_root": str(apply_root), "exact_source_paths": verified, "checks": checks, "byte_verified_after_apply": True, "tracked_source_or_parent_shadow_written": False, "runtime_executed": False, "deletions": False}
(HERE / "PATCH_PROOF.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"AST_preservation": "GREEN", "prepared_cells_not_executed": proof["prepared_parameter_cells"], "test_functions": len(test_rows), "patch": report["patch_sha256"], "paths": verified}, indent=2))
