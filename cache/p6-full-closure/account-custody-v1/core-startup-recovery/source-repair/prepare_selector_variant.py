"""Cache-only AST preparation; never imports tests or runs Git/Docker/pytest."""

import ast
import copy
import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
CACHE = ROOT / ".cache/p6-full-closure"
HERE = CACHE / "account-custody-v1/core-startup-recovery/source-repair"
DEST = HERE / "selector-variant-v1"
ORIGINAL = CACHE / "frozen_native.py"
EXPECTED_ORIGINAL = "367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b"
PROOF = HERE / "source-proof-selectors.json"
TEMP_RESULT = CACHE / "account-custody-v1/core-startup-recovery/temporary-collision/native-baseline-dd7/P6-TEMP-COLLISION-BASELINE-dd7-result.json"
IR15_RESULT = CACHE / "account-custody-v1/core-startup-recovery/native-baseline-4e0/P6-IR15-FACTORY-BASELINE-4e0-result.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def function(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def loader(tree):
    # Execute ONLY the isolated function definition; no frozen_native dispatcher,
    # imports, freeze/run bodies, tests, Git, pytest or Docker are executed.
    scope = {"ast": ast, "re": re}
    unit = ast.Module(body=[copy.deepcopy(function(tree, "preflight"))], type_ignores=[])
    exec(compile(unit, "<isolated-AST-preflight>", "exec"), scope)
    return scope["preflight"]


data = ORIGINAL.read_bytes()
assert digest(data) == EXPECTED_ORIGINAL
assert not DEST.exists(), "Never overwrite earlier evidence"
DEST.mkdir()
(DEST / "frozen_native.original.py").write_bytes(data)
text = data.decode("utf-8")
before = ast.parse(text)
old_function = function(before, "preflight")
old_guard = next(
    n for n in ast.walk(old_function)
    if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "selected"
)
lines = text.splitlines(keepends=True)
old_block = "".join(lines[old_guard.lineno - 1:old_guard.end_lineno])
legacy_body = "".join("    " + line for line in old_block.splitlines(keepends=True)[1:])
extension = '''                else:
                    # Only these two existing functions gain literal auto IDs.
                    # No caller-supplied ID/path may widen this closed table.
                    permitted = {
                        ('tests/unit/brain/test_pack_store.py',
                         'test_production_factory_binds_single_real_pack_owner_and_releases_on_failure'):
                            ('failure', [False, True], ('False',)),
                        ('tests/unit/service/test_brain_account_production.py',
                         'test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners'):
                            ('cut', ['reader', 'publisher', 'settings', 'admin', 'server',
                                     'bind-login', 'bind-call'],
                             ('settings', 'admin', 'server', 'bind-login', 'bind-call')),
                    }
                    contract = permitted.get((selector.split('::', 1)[0], name))
                    assert contract is not None and selected[2] in contract[2], selector
                    decorators = [
                        d for d in matches[0].decorator_list
                        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                        and d.func.attr == 'parametrize'
                    ]
                    assert len(decorators) == 1, selector
                    decorator = decorators[0]
                    assert ast.unparse(decorator.func) == 'pytest.mark.parametrize', selector
                    assert len(decorator.args) == 2 and not decorator.keywords, selector
                    argnames = ast.literal_eval(decorator.args[0])
                    values = ast.literal_eval(decorator.args[1])
                    assert type(argnames) is str and argnames == contract[0], selector
                    assert type(values) is list and len(values) == len(contract[1]), selector
                    assert all(type(actual) is type(expected) and actual == expected
                               for actual, expected in zip(values, contract[1])), selector
                    identities = [str(value) if type(value) is bool else value for value in values]
                    assert all(type(value) is str for value in identities), selector
                    assert len(identities) == len(set(identities)), selector
                    assert identities.count(selected[2]) == 1, selector
'''
replacement = (
    "            if selected:\n"
    "                if selected[2] == '9':\n"
    + legacy_body + extension
)
assert text.count(old_block) == 1
variant_text = text.replace(old_block, replacement, 1)
variant_data = variant_text.encode("utf-8")
variant = DEST / "frozen_native_ir15_selectors.py"
variant.write_bytes(variant_data)
after = ast.parse(variant_text)
new_function = function(after, "preflight")
new_guard = next(
    n for n in ast.walk(new_function)
    if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "selected"
)
assert ast.dump(ast.Module(body=old_guard.body, type_ignores=[]), include_attributes=False) == ast.dump(
    ast.Module(body=new_guard.body[0].body, type_ignores=[]), include_attributes=False
), "Original [9] assertions must remain exact"
normalized_function = copy.deepcopy(new_function)
normalized_guard = next(
    n for n in ast.walk(normalized_function)
    if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "selected"
)
normalized_guard.body = copy.deepcopy(old_guard.body)
assert ast.dump(normalized_function, include_attributes=False) == ast.dump(old_function, include_attributes=False)
normalized_module = copy.deepcopy(after)
normalized_module.body[normalized_module.body.index(function(normalized_module, "preflight"))] = copy.deepcopy(old_function)
assert ast.dump(normalized_module, include_attributes=False) == ast.dump(before, include_attributes=False)
assert lines[:old_function.lineno - 1] == variant_text.splitlines(keepends=True)[:new_function.lineno - 1]
assert lines[old_function.end_lineno:] == variant_text.splitlines(keepends=True)[new_function.end_lineno:]

proof = json.loads(PROOF.read_text(encoding="utf-8"))
temp_result = json.loads(TEMP_RESULT.read_text(encoding="utf-8"))
ir15_result = json.loads(IR15_RESULT.read_text(encoding="utf-8"))
temp_report = temp_result["summary"]["steps"]["pytest-B"]["report"]
assert temp_report["outcomes"] == {"failed": 1, "passed": 1}
assert len(temp_report["failures"]) == 1
temp_selector = temp_report["failures"][0]["id"]
assert temp_selector == "tests/unit/service/test_brain_context_temporary.py::test_fresh_login_publication_preserves_unknown_colliding_private_temporary"
assert ir15_result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 7}
rows = proof["original_failed_recovery_selectors"] + proof["actually_affected_old_factory_selectors"]
selectors = [temp_selector]
origins = [{"selector": temp_selector, "origin": str(TEMP_RESULT), "cases": 1}]
source_pins = {}
for row in rows:
    relative, name = row["selector"].split("::")
    source = (WORK / relative).read_bytes()
    source_pins[relative] = digest(source)
    test = function(ast.parse(source.decode("utf-8")), name)
    assert digest(ast.dump(test, include_attributes=False).encode("utf-8")) == row["function_AST_sha256"]
    for selector in row["nodeids"]:
        selectors.append(selector)
        origins.append({
            "selector": selector,
            "origin": str(PROOF),
            "reason": row["reason"],
            "function_AST_sha256": row["function_AST_sha256"],
            "cases": 1 if selector.endswith("]") else row["literal_cases"],
        })
source_pins[temp_selector.split("::")[0]] = digest((WORK / temp_selector.split("::")[0]).read_bytes())
assert len(selectors) == len(set(selectors)) == 18
assert sum(row["cases"] for row in origins) == 30
assert all("test_native_noreplace_collision" not in selector for selector in selectors)
new_preflight, old_preflight = loader(after), loader(before)
new_preflight(WORK, selectors)
status9 = "tests/unit/deploy/test_brain_spawn_helper.py::test_v1_exit_preserves_raw_status_and_requires_complete_cleanup[9]"
old_preflight(WORK, [status9])
new_preflight(WORK, [status9])
negative = [
    selectors[4].split("[")[0] + "[True]",
    "tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[0]",
    "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[reader]",
    "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[publisher]",
    "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[settings-extra]",
    status9[:-3] + "[7]",
]
for selector in negative:
    try:
        new_preflight(WORK, [selector])
    except AssertionError:
        pass
    else:
        raise AssertionError(("Unexpected widened selector", selector))
original_refusals = []
for selector in selectors:
    if not selector.endswith("]"):
        continue
    try:
        old_preflight(WORK, [selector])
    except AssertionError:
        original_refusals.append(selector)
    else:
        raise AssertionError(("Original preflight unexpectedly allowed narrowed parameter ID", selector))
assert len(original_refusals) == 6

write_json(DEST / "selectors-30.json", selectors)
(DEST / "selectors-30.txt").write_text("\n".join(selectors) + "\n", encoding="utf-8")
diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), variant_text.splitlines(keepends=True), fromfile="frozen_native.original.py", tofile=variant.name))
(DEST / "preflight-only.diff").write_text(diff, encoding="utf-8")
receipt = {
    "state": "CACHE_ONLY_AST_READY_NO_NATIVE_NO_GIT",
    "original_path": str(ORIGINAL), "before_sha256": digest(data),
    "variant_path": str(variant), "after_sha256": digest(variant_data),
    "selector_proof_path": str(PROOF), "selector_proof_sha256": digest(PROOF.read_bytes()),
    "selector_file": str(DEST / "selectors-30.json"), "selector_arguments": len(selectors),
    "expected_cases": {"failed_temporary": 1, "IR15": 7, "affected_old_factory": 22, "total": 30},
    "origins": origins, "source_pins": source_pins,
    "TEMP_baseline_sha256": digest(TEMP_RESULT.read_bytes()),
    "IR15_baseline_sha256": digest(IR15_RESULT.read_bytes()),
    "original_9_control_passes_both_preflights": True,
    "original_9_assertions_AST_exact": True,
    "only_selected_parameter_branch_AST_changed": True,
    "module_AST_exact_after_restoring_preflight": True,
    "bytes_outside_preflight_exact": True,
    "original_failed_new_parameter_controls": original_refusals,
    "negative_parameter_controls_refused": negative,
    "all_30_actual_AST_selectors_pass": True,
    "reserved_request_absent": True, "pytest_test_imports": 0,
    "source_ZIP_image_strict_run_logic_AST_unchanged": True,
    "freeze_output_run_and_module_dispatcher_AST_unchanged": True,
    "successful_native_NOREPLACE_test_excluded": True,
    "native_runs": 0, "Git_commands": 0, "source_test_HANDOFF_MF_edits": 0,
    "diff_path": str(DEST / "preflight-only.diff"),
}
write_json(DEST / "READY.json", receipt)
assert ORIGINAL.read_bytes() == data
print(json.dumps({"variant": str(variant), "variant_sha256": digest(variant_data), "READY_sha256": digest((DEST / "READY.json").read_bytes()), "selectors": len(selectors), "cases": 30}, indent=2))
