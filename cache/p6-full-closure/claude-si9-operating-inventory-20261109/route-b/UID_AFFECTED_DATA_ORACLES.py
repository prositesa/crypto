"""Measure concretely affected old DATA oracles, without importing tests/conftest."""
import ast
import runpy
from pathlib import Path
from collections.abc import Callable

state = runpy.run_path(str(Path(__file__).with_name("UID_ROUTE_B_DATA_PREFLIGHT.py")))
h, tree = state["h"], state["tr"]
h["Callable"] = Callable
helpers = {"_replace", "_edit_json", "_add_shell_line", "_late_census", "_fresh_row", "_sha_line", "_strip", "_edit_owned"}
subjects = {"test_native_functions_are_plain_uncollected_pinned_names_without_an_entry", "test_native_functions_load_only_the_closed_namespace_builtins_and_pinned_names", "test_pre_retire_judge_is_green_on_the_complete_route_and_binds_every_input", "test_pre_retire_judge_names_each_damaged_binding_census_or_shell", "test_retire_check_is_separate_from_the_pre_retire_verdict_and_requires_its_evidence"}
constants = {"_SOURCE_JSON", "_BASIS_FINDING", "_SHA_FINDING", "_UID_FINDING", "_NS_FINDING", "_CENSUS_FINDING", "_TAR_FINDING", "_KIT_FINDING", "_OTHER_NS", "_JUDGE_DAMAGE", "_ACTS", "_REQUIRED"}
nodes = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in helpers | subjects:
        node.decorator_list = []
        nodes.append(node)
    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in constants:
        nodes.append(node)
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<affected-original-DATA-oracles>", "exec"), h)
failures = []
for name in sorted(subjects - {"test_pre_retire_judge_names_each_damaged_binding_census_or_shell"}):
    try:
        h[name]()
    except Exception as error:
        failures.append((name, type(error).__name__, str(error)))
for damage in h["_JUDGE_DAMAGE"]:
    try:
        h["test_pre_retire_judge_names_each_damaged_binding_census_or_shell"](damage)
    except Exception as error:
        failures.append((damage, type(error).__name__, str(error)))
print("Affected original DATA failures", failures)
raise SystemExit(bool(failures))
