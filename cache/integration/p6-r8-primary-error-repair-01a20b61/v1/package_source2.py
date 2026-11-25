"""Package immutable CACHE source2 with isolated index/objects; no runtime or source writes."""

import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-r8-primary-error-repair-01a20b61/v1"
T = C / ".cache/integration/p6-r8-primary-error-repair-01a20b61/test-author"
BASE = "65237d7c2fd89e9d0e44608841d4bf913ed35583"
MODULE = "tests/unit/deploy/brain_process_controls.py"
TEST = "tests/unit/deploy/test_brain_process_control_errors.py"
BEFORE_SHA = "e2383b1ee8d35d56fad2090fa39493aaccad16d7b2a69b002084ffe0e9661206"
AFTER = {
    MODULE: "65680aadedf68762d1d36eab67cb7eb10984ae02b16fff1012041239a0ed1795",
    TEST: "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c",
}
ALLOWED = {
    "RootProcessObservation.__exit__", "RootProcessObservation._monitor",
    "RootProcessObservation._kill_group", "RootProcessObservation._capture_orphan",
    "RootProcessObservation._sweep", "RootProcessObservation._reap_call",
    "RootProcessObservation._signal_orphan",
}
NEW_HELPER = "_raise_observation_failures"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(name: str, raw: bytes) -> None:
    path = O / name
    if path.exists():
        raise RuntimeError("Preserve existing package artifact: " + name)
    path.write_bytes(raw)


def save_json(name: str, value: object) -> None:
    save(name, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


commands: list[dict[str, object]] = []
objects = O / "package-owned-objects-v2"
objects.mkdir(exist_ok=False)
base_environment = {
    **os.environ,
    "GIT_OBJECT_DIRECTORY": str(objects),
    "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(C / ".git/objects"),
    "GIT_OPTIONAL_LOCKS": "0",
}


def git(index: Path, *arguments: str, input_bytes: bytes | None = None) -> bytes:
    assert index.parent == O and index.name.startswith("package-")
    env = {**base_environment, "GIT_INDEX_FILE": str(index)}
    result = subprocess.run(["git", "-C", str(C), *arguments], env=env,
                            input=input_bytes, capture_output=True)
    commands.append({"index": str(index), "object_directory": str(objects),
                     "arguments": list(arguments), "exit": result.returncode,
                     "stderr": result.stderr.decode("utf-8", errors="replace")})
    if result.returncode:
        save_json("PACKAGE-FIRST-REFUSAL.json", {"last_command": commands[-1], "stdout": result.stdout.decode("utf-8", errors="replace")})
        raise RuntimeError("Git packaging step refused")
    return result.stdout


index = O / "package-source2-v2.index"
git(index, "read-tree", BASE)
before = git(index, "show", ":" + MODULE)
assert sha(before) == BEFORE_SHA
assert before == (O / "before" / MODULE).read_bytes()
assert not git(index, "ls-files", "--", TEST)
source = {path: (O / "source" / path).read_bytes() for path in AFTER}
assert {path: sha(raw) for path, raw in source.items()} == AFTER


def definitions(tree: ast.Module) -> dict[str, ast.AST]:
    result = {}

    def visit(body: list[ast.stmt], prefix: str = "") -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                key = prefix + node.name
                assert key not in result
                result[key] = node
                visit(node.body, key + ".")
    visit(tree.body)
    return result


old_text, new_text = before.decode(), source[MODULE].decode()
old_tree, new_tree = ast.parse(before), ast.parse(source[MODULE])
old_defs, new_defs = definitions(old_tree), definitions(new_tree)
assert set(new_defs) - set(old_defs) == {NEW_HELPER}
assert not set(old_defs) - set(new_defs)
changed_defs = {name for name in old_defs if ast.dump(old_defs[name]) != ast.dump(new_defs[name])}
# The enclosing class changes only because these seven method bodies change.
assert changed_defs == ALLOWED | {"RootProcessObservation"}
unchanged = {}
signatures = {}
for name, old in old_defs.items():
    new = new_defs[name]
    if isinstance(old, (ast.FunctionDef, ast.AsyncFunctionDef)):
        assert isinstance(new, type(old))
        old_signature = ast.dump(ast.FunctionDef(name=old.name, args=old.args, body=[],
                                                decorator_list=old.decorator_list, returns=old.returns,
                                                type_comment=old.type_comment, type_params=old.type_params))
        new_signature = ast.dump(ast.FunctionDef(name=new.name, args=new.args, body=[],
                                                decorator_list=new.decorator_list, returns=new.returns,
                                                type_comment=new.type_comment, type_params=new.type_params))
        assert old_signature == new_signature
        signatures[name] = sha(old_signature.encode())
    if name not in ALLOWED and name != "RootProcessObservation":
        old_segment, new_segment = ast.get_source_segment(old_text, old), ast.get_source_segment(new_text, new)
        assert old_segment is not None and new_segment == old_segment
        unchanged[name] = {"AST_sha256": sha(ast.dump(old).encode()), "source_bytes_sha256": sha(old_segment.encode())}
assert ast.dump(old_defs["RootProcessObservation.__init__"]) == ast.dump(new_defs["RootProcessObservation.__init__"])
old_assertions = Counter(ast.dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert))
new_assertions = Counter(ast.dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert))
assert old_assertions == new_assertions
old_top = [ast.dump(node) for node in old_tree.body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
new_top = [ast.dump(node) for node in new_tree.body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
assert old_top == new_top
critical_names = {
    "_identity", "self.clock.monotonic_ns", "os.pidfd_open", "os.close", "select.select",
    "self.monitor", "self.kill_group", "self._capture_orphan", "self.sweep",
    "self.kernel._orphans", "original", "self.signal_orphan", "setattr",
}
critical = {}
for name in sorted(ALLOWED):
    ordered = []
    for tree in (old_defs[name], new_defs[name]):
        calls = sorted((node for node in ast.walk(tree) if isinstance(node, ast.Call)
                        and ast.unparse(node.func) in critical_names), key=lambda node: (node.lineno, node.col_offset))
        ordered.append([ast.dump(node) for node in calls])
    assert ordered[0] == ordered[1]
    critical[name] = {"source_ordered_call_AST_sha256": sha(json.dumps(ordered[0]).encode()),
                      "calls": [ast.unparse(node) for node in sorted(
                          (node for node in ast.walk(old_defs[name]) if isinstance(node, ast.Call)
                           and ast.unparse(node.func) in critical_names), key=lambda node: (node.lineno, node.col_offset))],
                      "Clock_calls": sum(isinstance(node, ast.Call) and ast.unparse(node.func) == "self.clock.monotonic_ns" for node in ast.walk(old_defs[name])),
                      "before_after_order_count_and_arguments_equal": True}
helper = ast.get_source_segment(new_text, new_defs[NEW_HELPER])
assert helper is not None and new_text.count(helper + "\n\n\n") == 1
inverse = new_text.replace(helper + "\n\n\n", "", 1)
for name in sorted(ALLOWED):
    old_segment = ast.get_source_segment(old_text, old_defs[name])
    new_segment = ast.get_source_segment(new_text, new_defs[name])
    assert old_segment is not None and new_segment is not None and inverse.count(new_segment) == 1
    inverse = inverse.replace(new_segment, old_segment, 1)
assert inverse.encode() == before
helper_node = new_defs[NEW_HELPER]
assert isinstance(helper_node, ast.FunctionDef)
assert ast.unparse(helper_node.body[0]) == "if not failures:\n    return"

test_tree = ast.parse(source[TEST])
test_functions = [node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
assert len(test_functions) == 6 and NEW_HELPER.encode() not in source[TEST]
cases = 0
for node in test_functions:
    parameters = [decorator for decorator in node.decorator_list if isinstance(decorator, ast.Call)
                  and ast.unparse(decorator.func) == "pytest.mark.parametrize"]
    assert len(parameters) <= 1
    if parameters:
        rows = parameters[0].args[1]
        assert isinstance(rows, (ast.List, ast.Tuple))
        cases += len(rows.elts)
    else:
        cases += 1
assert cases == 11
source_guard = {
    "format": "p6.r8.primary-error.source2.guard.v1", "base_head": BASE,
    "baseline_module_sha256": BEFORE_SHA, "source2": AFTER,
    "changed_method_bodies_only": sorted(ALLOWED), "new_private_helper": NEW_HELPER,
    "all_old_module_assertion_ASTs_held": sum(old_assertions.values()),
    "all_old_API_signatures_held": signatures, "unchanged_definitions_byte_and_AST_pins": unchanged,
    "top_level_constants_imports_and_other_statements_AST_held": True,
    "original_Root_constructor_UID_checks_byte_and_AST_held": True,
    "whole_module_inverse_after_removing_helper_and_restoring_seven_methods_byte_exact": True,
    "critical_call_order_and_arguments": critical,
    "successful_path_limit": "Static source proof: original calls retain order/count/args. New failure lists stay empty on success and private helper immediately returns. This is not runtime timing evidence.",
    "test_existing_API_only": True, "test_functions": 6, "test_cases": 11,
    "runtime_product_imports_tests_or_native": False,
}
save_json("SOURCE-GUARD.json", source_guard)

for path, raw in source.items():
    blob = git(index, "hash-object", "-w", "--stdin", input_bytes=raw).decode().strip()
    git(index, "update-index", "--add", "--cacheinfo", "100644," + blob + "," + path)

patches = {"TEST_ONLY": [TEST], "MODULE_ONLY": [MODULE], "SOURCE2": [MODULE, TEST]}
checks = {}
for label, paths in patches.items():
    patch = git(index, "diff", "--cached", "--binary", "--full-index", "--no-ext-diff", BASE, "--", *paths)
    assert patch
    filename = label + ".full-index.patch"
    save(filename, patch)
    check_index = O / ("package-check-v2-" + label + ".index")
    git(check_index, "read-tree", BASE)
    git(check_index, "apply", "--cached", "--check", "--whitespace=error-all", str(O / filename))
    git(check_index, "apply", "--cached", "--whitespace=error-all", str(O / filename))
    assert set(git(check_index, "diff", "--cached", "--name-only", BASE).decode().splitlines()) == set(paths)
    for path in paths:
        assert git(check_index, "show", ":" + path) == source[path]
    if label == "TEST_ONLY":
        assert git(check_index, "show", ":" + MODULE) == before
    tree_before = git(check_index, "write-tree").decode().strip()
    git(check_index, "apply", "--cached", "--reverse", "--check", str(O / filename))
    tree_after = git(check_index, "write-tree").decode().strip()
    assert tree_after == tree_before
    checks[label] = {"forward_check": 0, "forward_apply_owned_index_only": 0,
                     "affected_index_bytes_exact": True, "inverse_CHECK_ONLY": 0,
                     "inverse_check_did_not_mutate_index_tree": tree_before,
                     "reverse_apply_or_filesystem_deletion": False,
                     "patch_sha256": sha(patch), "paths": paths}
save_json("PATCH-CHECKS.json", {"status": "GREEN", "checks": checks, "commands": commands,
                                "all_indices_and_new_objects_owned_in_CACHE": True,
                                "shared_index_refs_WT_or_tracked_source_writes": False})

module_static = json.loads((O / "STATIC-MODULE-v1.json").read_bytes())
combined_static = json.loads((O / "STATIC-COMBINED-MYPY.json").read_bytes())
baseline_static = json.loads((T / "STATIC-FINAL-v2.json").read_bytes())
design = json.loads((T / "DESIGN.json").read_bytes())
assert module_static["status"] == combined_static["status"] == baseline_static["status"] == "GREEN"
assert module_static["source_sha256"] == AFTER[MODULE]
assert combined_static["source2_before"] == combined_static["source2_after"] == AFTER
assert baseline_static["source_sha256"] == AFTER[TEST] and baseline_static["original_module_sha256"] == BEFORE_SHA
assert combined_static["normal_source_config_sha256"] == baseline_static["config_sha256"] == "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314"
assert design["functions_count"] == 6 and design["parameterized_cases"] == 11 and not design["runtime"]["tests_executed"]
save("TEST-STATIC-BASELINE.json", (T / "STATIC-FINAL-v2.json").read_bytes())
save("CONTROL-DESIGN.json", (T / "DESIGN.json").read_bytes())
artifact_names = ["SOURCE-GUARD.json", "PATCH-CHECKS.json", "TEST_ONLY.full-index.patch",
                  "MODULE_ONLY.full-index.patch", "SOURCE2.full-index.patch", "STATIC-MODULE-v1.json",
                  "STATIC-COMBINED-MYPY.json", "TYPE-CONTEXT.json", "TEST-STATIC-BASELINE.json", "CONTROL-DESIGN.json"]
manifest = {
    "format": "p6.r8.primary-error.cache-source2-package.v1", "status": "CACHE_SOURCE_AND_STATIC_ONLY_NOT_RUNTIME_ACCEPTANCE",
    "base_head": BASE, "base_tree": git(index, "rev-parse", BASE + "^{tree}").decode().strip(),
    "source2": {path: {"before_sha256": BEFORE_SHA if path == MODULE else None,
                        "after_sha256": AFTER[path], "new_file": path == TEST, "bytes": len(source[path])} for path in source},
    "source_guard_sha256": sha((O / "SOURCE-GUARD.json").read_bytes()),
    "artifacts": {name: {"sha256": sha((O / name).read_bytes()), "bytes": (O / name).stat().st_size} for name in artifact_names},
    "static": {"module_AST_Ruff_format": "GREEN", "combined_normal_strict_Mypy2": "GREEN",
               "unchanged_baseline_module_plus_same_test_normal_strict_Mypy2": "GREEN",
               "actual_Root_config_sha256": "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314",
               "type_annotation_stub_or_config_waiver": False},
    "controls": {"functions": 6, "cases": 11, "expected_before_UNRUN": {"failed": 6, "passed": 5},
                 "expected_after_UNRUN": {"passed": 11}, "same_existing_API_no_new_helper_import": True,
                 "native_UID1101_temp_pidfd_and_post_reap_debt": design["native_UID1101_debt"]},
    "no_runtime_Product_import_or_tests_Windows_Linux_Docker_SSH_native": True,
    "no_tracked_source_WT_shared_index_refs_or_source_ownership_changes": True,
    "pending": ["Parent actual-source bounded claim/adoption and original frozen Linux before RED then after GREEN",
                "SAME integrated reviewer extends RSS+R8+actual primary-error repair after exact source",
                "Native UID1101 branches, full qualifying B/A, whole phase and release/deploy remain separate"],
}
save_json("MANIFEST.json", manifest)
payload = {"source/" + path: raw for path, raw in source.items()}
payload["before/" + MODULE] = before
for name in [*artifact_names, "MANIFEST.json"]:
    payload[name] = (O / name).read_bytes()
archive = O / "PRIMARY-ERROR-REPAIR-SOURCE2.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, raw in payload.items():
        zipped.writestr(name, raw)
with zipfile.ZipFile(archive) as zipped:
    assert len(zipped.namelist()) == len(set(zipped.namelist())) == len(payload) and zipped.testzip() is None
    assert all(zipped.read(name) == raw for name, raw in payload.items())
assert {path: sha((O / "source" / path).read_bytes()) for path in AFTER} == AFTER
delivery = {"status": manifest["status"], "base_head": BASE, "source2": AFTER,
            "manifest_sha256": sha((O / "MANIFEST.json").read_bytes()),
            "source_guard_sha256": sha((O / "SOURCE-GUARD.json").read_bytes()),
            "archive": str(archive), "archive_sha256": sha(archive.read_bytes()),
            "archive_members_unique_CRC_byteverified": len(payload),
            "patches": {label: checks[label]["patch_sha256"] for label in patches},
            "old_module_assertions_preserved": sum(old_assertions.values()),
            "runtime_or_actual_source_qualification": False,
            "source_or_ownership_edit_by_packager": False}
save_json("DELIVERY.json", delivery)
print(json.dumps(delivery))
print("DELIVERY_SHA256 " + sha((O / "DELIVERY.json").read_bytes()))
