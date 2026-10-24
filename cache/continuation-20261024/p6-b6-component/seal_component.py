"""Seal the released eight-file component without executing any product module/test."""

import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-b6-component"
before = json.loads((OUT / "preimages.json").read_text(encoding="utf-8"))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def defs(tree: ast.Module) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}


def write_json(name: str, value: object) -> None:
    (OUT / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


data = {path: (WT / path).read_bytes() for path in before}
trees = {path: ast.parse(value.decode("utf-8")) for path, value in data.items()}
pins = {path: sha(value) for path, value in data.items()}
for path, value in data.items():
    target = OUT / "frozen" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(value)

changed_tests = {
    "tests/unit/brain/test_prep_grok.py": "test_scope_adds_only_grok_and_keeps_existing_grants_empty",
    "tests/architecture/test_tripwires.py": "test_the_early_brain_packages_are_new_exist_and_name_the_plan",
}
reuse = {}
for path, changed in changed_tests.items():
    old_data = (OUT / "before" / path).read_bytes()
    assert sha(old_data) == before[path]
    old_defs = defs(ast.parse(old_data.decode("utf-8")))
    new_defs = defs(trees[path])
    assert set(old_defs) == set(new_defs)
    assert [name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name])] == [changed]
    reuse[path] = {"old_top_level_functions": len(old_defs), "unchanged": len(old_defs) - 1, "sole_changed_function": changed}
    if "tripwires" in path:
        reversed_node = copy.deepcopy(new_defs[changed])
        matches = []
        for node in ast.walk(reversed_node):
            if isinstance(node, ast.Assert) and isinstance(node.test, ast.Call):
                call = node.test
                if isinstance(call.func, ast.Name) and call.func.id == "_may_hold_code" and len(call.args) == 1:
                    if isinstance(call.args[0], ast.Constant) and call.args[0].value == "trader_harness.supervisor":
                        matches.append(node)
        assert len(matches) == 1
        matches[0].test = ast.UnaryOp(op=ast.Not(), operand=matches[0].test)
        assert dump(reversed_node) == dump(old_defs[changed])

scope_path = "tests/architecture/rules/scope_brain.py"
old_scope = ast.parse((OUT / "before" / scope_path).read_text(encoding="utf-8"))
for name in ("EARLY_BRAIN_GRANTS", "PINNED_BRAIN_RESTRICTED"):
    def assigned(tree: ast.Module) -> ast.AST:
        return next(node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name)
    assert dump(assigned(old_scope)) == dump(assigned(trees[scope_path]))

new_test_paths = ["tests/unit/brain/test_runner.py", "tests/unit/brain/test_env.py"]
counts = {}
for path in new_test_paths:
    for name, node in defs(trees[path]).items():
        if not name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                assert isinstance(decorator.args[1], ast.List)
                count *= len(decorator.args[1].elts)
        counts[f"{path}::{name}"] = count
assert sum(counts.values()) == 63

runner_path = "src/trader_harness/supervisor/runner.py"
port_calls = [node for node in ast.walk(trees[runner_path]) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "execute"]
assert len(port_calls) == 1 and len(port_calls[0].args) == 1 and port_calls[0].keywords == []
imports = set()
for path in (runner_path, "src/trader_harness/supervisor/env.py"):
    for node in ast.walk(trees[path]):
        if isinstance(node, ast.Import):
            imports.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.add(node.module)
assert not imports & {"asyncio", "subprocess", "multiprocessing", "socket", "ssl", "pty", "os"}

selection = {
    "status": "FROZEN_NATIVE_PENDING_NOT_EXECUTED",
    "selectors": [
        *new_test_paths,
        "tests/unit/brain/test_prep_grok.py::test_scope_adds_only_grok_and_keeps_existing_grants_empty",
        "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
        "tests/architecture/test_tripwires.py::test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses",
        "tests/architecture/test_tripwires.py::test_the_early_brain_grants_name_a_file_that_exists_and_the_plan",
        "tests/architecture/test_tripwires.py::test_the_early_brain_adds_exactly_its_pinned_restricted_grants",
        "tests/architecture/test_tripwires.py::test_the_early_brain_packages_are_new_exist_and_name_the_plan",
        "tests/architecture/test_tripwires.py::test_packages_that_a_later_phase_owns_are_empty",
    ],
    "expected_cases_static_only": 70,
    "new_component_cases": 63,
    "changed_or_input_affected_existing_cases": 7,
    "new_test_case_counts": counts,
    "no_wholesale_old145_or_corpus97_replay": True,
}
write_json("native-selection.json", selection)
write_json("static-observed.json", {
    "status": "PASS_ON_FINAL_EIGHT_PINS",
    "provenance": "actual tool responses observed, not runtime pytest output",
    "ruff_check": {"exit":0,"chunk":"b0e22c","stdout":"All checks passed!"},
    "ruff_format": {"exit":0,"chunk":"b0e22c","stdout":"8 files left unchanged","equivalent_to_check":True},
    "mypy": {"exit":0,"chunk":"e0b254","stdout":"Success: no issues found in 8 source files"},
    "initial_lint": "too-many-returns and import/cast style corrected by helper extraction; no functional pytest run claimed",
    "source_sha256":pins,
})
api = {
    "RunnerScope": "frozen(spec:ProviderSpec,account_id:AccountId,account_home:Path)",
    "CallPort.execute": "async(BrainCallRequest)->BrainCallResult; no env/argv/profile/attestation overrides",
    "BrainRunner.run": "async(request:BrainCallRequest,*,run_dir:Path)->BrainCallResult|AdmissionRefusal",
    "AdmissionRefusal": "frozen(reason:existingBrainReason,detail_code:str), no output/exception text/fabricated CLI metadata",
    "build_env": "(spec,account_home,run_dir,*,api_timeout_ms=None)->freshdict; pure preflight, actual privileged profile remains authoritative",
}
for path, value in data.items():
    assert (WT / path).read_bytes() == value
receipt = {
    "status": "FROZEN_STATIC_EIGHT_GREEN_NATIVE_PENDING",
    "source_sha256": pins,
    "preimage_manifest_sha256": sha((OUT / "preimages.json").read_bytes()),
    "source_stable_during_seal": True,
    "api":api,
    "existing_ast_reuse":reuse,
    "tripwire_reversal_exact_one_registration_assertion":True,
    "all_grants_and_restricted_rows_unchanged":True,
    "execution_call_sites":1,
    "execution_request_only_no_keyword_overrides":True,
    "source_no_process_network_environment_or_authfile_io":True,
    "actual_pytest_executed":0,
    "native_plan_sha256":sha((OUT / "native-selection.json").read_bytes()),
    "boundaries": [
        "No concrete backend/attestation/peer protocol or authentication is implemented. Missing backend is a real typed refusal, not a simulated success.",
        "Profile tree pin text is a local preflight requirement, not an actual verified executable tree; backend must independently pin/verify it.",
        "Known system+user UTF8 lower bound is checked at PC2-14 boundary; actual charter-prefixed rendered argument remains attestd's obligation.",
        "One in-flight call per coordinator instance is not global SlotPool/resource enforcement.",
        "Original raw call results still require core B2 validation and SI6A authority. No watcher/Grok tool-event/S09 evidence is fabricated.",
        "Ordinary cancellation propagates into the port; real backend owns physical process cancellation/cleanup.",
    ],
    "full_B6_or_phase6_or_S09_acceptance":False,
    "tracked_source_paths_owned":8,
    "git_or_index_mutations_by_agent":False,
}
write_json("source-ready.json",receipt)
print(json.dumps({"status":receipt["status"],"receipt_sha256":sha((OUT / "source-ready.json").read_bytes()),"native_plan_sha256":receipt["native_plan_sha256"],"cases":70,"pins":pins}))
