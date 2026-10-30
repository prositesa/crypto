"""Cache-only source/static proof; never imports tests or executes native tests."""

from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE = Path(__file__).resolve().parent
OWNERSHIP = CACHE.parent / "old-input-repair-ownership.json"
FILES = {
    "tests/unit/deploy/test_brain_image.py": {
        "test_brain_service_table_uses_only_trusted_entries_and_real_uid_domains",
        "test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe",
    },
    "tests/unit/deploy/test_brain_runtime_policy.py": {
        "test_root_composer_publication_fences_listener_and_any_service_construction",
    },
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(name: str, value: object) -> None:
    (CACHE / name).write_text(
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def function(tree: ast.Module, name: str) -> ast.FunctionDef:
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(found) == 1, name
    return found[0]


def reserved_parameters(tree: ast.Module) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if not (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr == "parametrize"
            ):
                continue
            first = ast.literal_eval(dec.args[0])
            parameters = first.split(",") if isinstance(first, str) else first
            assert all(isinstance(n, str) for n in parameters)
            assert "request" not in {n.strip() for n in parameters}, node.name
            names.extend(n.strip() for n in parameters)
    return names


before_pins = json.loads((CACHE / "source-before.json").read_text(encoding="utf-8"))
ownership = json.loads(OWNERSHIP.read_text(encoding="utf-8"))
assert set(ownership["test_files_only"]) == set(FILES)
assert set(ownership["exact_functions"]) == set.union(*FILES.values())
inputs = {}
ast_proof = {}
unmodified_pins = {}
for relative, expected in before_pins.items():
    data = (ROOT / relative).read_bytes()
    inputs[relative] = sha(data)
    if relative not in FILES:
        assert sha(data) == expected, (relative, "READONLY dependency drift")
        unmodified_pins[relative] = expected

for relative, allowed in FILES.items():
    old = (CACHE / "preimages" / relative).read_bytes()
    new = (ROOT / relative).read_bytes()
    assert sha(old) == before_pins[relative]
    assert b"\r" not in new and new.endswith(b"\n"), (relative, "UTF8+LF")
    old_text, new_text = old.decode("utf-8"), new.decode("utf-8")
    old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    old_functions = {
        n.name: dump(n)
        for n in old_tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    new_functions = {
        n.name: dump(n)
        for n in new_tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    assert old_functions.keys() == new_functions.keys()
    changed = {n for n in old_functions if old_functions[n] != new_functions[n]}
    assert changed == allowed, (relative, changed, allowed)
    masked = copy.deepcopy(new_tree)
    for index, node in enumerate(masked.body):
        if isinstance(node, ast.FunctionDef) and node.name in allowed:
            old_node = function(old_tree, node.name)
            assert dump(node.args) == dump(old_node.args), (relative, node.name, "signature")
            assert [dump(d) for d in node.decorator_list] == [
                dump(d) for d in old_node.decorator_list
            ], (relative, node.name, "decorators/parameters")
            masked.body[index] = copy.deepcopy(old_node)
    assert dump(masked) == dump(old_tree), (relative, "module AST outside lease")
    (CACHE / (Path(relative).stem + ".diff")).write_text(
        "".join(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile="preimage/" + relative,
                tofile="repaired/" + relative,
            )
        ),
        encoding="utf-8",
        newline="\n",
    )
    ast_proof[relative] = {
        "before_sha256": sha(old),
        "after_sha256": sha(new),
        "whole_module_ast_unchanged_outside_exact_leased_functions": True,
        "changed_functions": sorted(changed),
        "unchanged_top_level_functions_and_classes": sorted(old_functions.keys() - changed),
        "same_signatures_decorators_parameters": True,
        "literal_parameter_names_no_reserved_request": reserved_parameters(new_tree),
        "utf8_lf": True,
    }

# The role/UID test changes only the closed helper argv's two added literals.
relative = "tests/unit/deploy/test_brain_image.py"
name = "test_brain_service_table_uses_only_trusted_entries_and_real_uid_domains"
old_node = function(ast.parse((CACHE / "preimages" / relative).read_text(encoding="utf-8")), name)
new_node = copy.deepcopy(function(ast.parse((ROOT / relative).read_text(encoding="utf-8")), name))
helper = [
    n for n in ast.walk(new_node)
    if isinstance(n, ast.Assert)
    and isinstance(n.test, ast.Compare)
    and isinstance(n.test.left, ast.Attribute)
    and isinstance(n.test.left.value, ast.Name)
    and n.test.left.value.id == "helper"
    and n.test.left.attr == "argv"
]
assert len(helper) == 1
words = helper[0].test.comparators[0]
assert isinstance(words, ast.Tuple)
assert [ast.literal_eval(n) for n in words.elts[-2:]] == ["--ready-fd", "4"]
del words.elts[-2:]
assert dump(old_node) == dump(new_node)

# Every original FD3 safety assertion remains exactly present in the new body.
name = "test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe"
old_node = function(ast.parse((CACHE / "preimages" / relative).read_text(encoding="utf-8")), name)
new_node = function(ast.parse((ROOT / relative).read_text(encoding="utf-8")), name)
new_asserts = {dump(n) for n in ast.walk(new_node) if isinstance(n, ast.Assert)}
old_asserts = {dump(n) for n in ast.walk(old_node) if isinstance(n, ast.Assert)}
assert old_asserts <= new_asserts
assert dump(function(ast.Module(body=old_node.body, type_ignores=[]), "forbidden_key")) == dump(
    function(ast.Module(body=new_node.body, type_ignores=[]), "forbidden_key")
)
assert not any(
    isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "__new__"
    for n in ast.walk(new_node)
)

selectors = ownership["failed_ids"]
assert len(selectors) == 4
selector_proof = []
for selector in selectors:
    relative, bare = selector.split("::")
    name, bracket, suffix = bare.partition("[")
    node = function(ast.parse((ROOT / relative).read_text(encoding="utf-8")), name)
    assert name in FILES[relative]
    if bracket:
        values = [
            ast.literal_eval(d.args[1]) for d in node.decorator_list
            if isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and d.func.attr == "parametrize"
        ]
        assert values == [[False, True]]
        assert suffix in {"False]", "True]"}
    selector_proof.append({"selector": selector, "origin": "actual e524 firstnative failure", "line": node.lineno})

save("source-proof-selectors.json", {
    "state": "STATIC_SOURCE_PROOF",
    "ownership_sha256": sha(OWNERSHIP.read_bytes()),
    "inputs": inputs,
    "readonly_dependency_pins_unchanged": unmodified_pins,
    "ast": ast_proof,
    "role_test_exact_only_delta": ["--ready-fd", "4"],
    "fd3_original_assertions_and_forbidden_key_trap_preserved": True,
    "composer_delta": "Expected typed policy/listener refusal preserves exact Deploy-only SSH with helper_cleanup_timeout_ms=None. All brain services forbidden; publish/load/listener ordering and keys/three directories cleanup retained. No exception masking or budget fallback in test.",
    "selectors": selector_proof,
    "native_case_count": 4,
    "not_replayed": "old39/new52/ARCH3; no native test or import executed",
})

checks = [
    ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", *FILES],
    ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", *FILES],
    ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--cache-dir", str(CACHE / "mypy"), *FILES],
]
results = []
for index, command in enumerate(checks):
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    raw_name = f"static-{index + 1}.log"
    (CACHE / raw_name).write_bytes(result.stdout)
    results.append({"command": command, "exit_code": result.returncode, "raw": raw_name, "raw_sha256": sha(result.stdout)})
    save("static-results.json", results)
    if result.returncode:
        raise SystemExit(result.returncode)

assert inputs == {relative: sha((ROOT / relative).read_bytes()) for relative in inputs}, "source changed during static proof"
save("READY.json", {
    "state": "FROZEN_READY_FOR_ROOT_FAILED4_NATIVE_ONLY",
    "source": inputs,
    "ownership_sha256": sha(OWNERSHIP.read_bytes()),
    "source_proof_sha256": sha((CACHE / "source-proof-selectors.json").read_bytes()),
    "static_results_sha256": sha((CACHE / "static-results.json").read_bytes()),
    "cache_static_validator_sha256": sha(Path(__file__).read_bytes()),
    "selectors": selectors,
    "actual_preimage_failure": "e524 old43: 4FAIL39PASS raw229798291653fd2e71e36031bf68681e3754a0b4fceccc24aa92eee11b8a3696 retained; no acceptance upgraded",
    "bound": "Three existing function bodies in two claimed test files only. No production/old39/new52/MF/grants/docs/Git/native/Docker/router changes.",
    "limits": "Ordinary-UID native file/process mechanics under declared DATA path/custody profile and consumer-only privilege shim; not actual Root/1120/cross-mount/P0 readiness proof. ROOT owns native Root6 and failed4 firstrepair.",
})
print(json.dumps({"state": "READY", "ready_sha256": sha((CACHE / "READY.json").read_bytes()), "source": {relative: inputs[relative] for relative in FILES}}, sort_keys=True))
