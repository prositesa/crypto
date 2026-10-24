"""Pin the owned Grok prep slice; stdlib source/static checks only, never auth paths."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-grok-prep"
PATHS = [
    "src/trader_harness/providers/grok/__init__.py",
    "src/trader_harness/providers/grok/prep.py",
    "tests/unit/brain/test_prep_grok.py",
    "tests/architecture/rules/scope_brain.py",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(name: str, value: object) -> None:
    (OUT / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def committed(relative: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(WT), "show", f"HEAD:{relative}"], capture_output=True, check=True
    )
    return result.stdout


pins = {}
for relative in PATHS:
    data = (WT / relative).read_bytes()
    ast.parse(data.decode("utf-8"))
    target = OUT / "frozen" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    pins[relative] = sha(data)

scope = (WT / PATHS[3]).read_text(encoding="utf-8")
old_scope_bytes = committed(PATHS[3])
old_scope = old_scope_bytes.decode("utf-8").replace("\r\n", "\n")
reversed_scope = scope.replace(
    'frozenset(\n    {"trader_harness.providers.chatgpt", "trader_harness.providers.grok"}\n)',
    'frozenset({"trader_harness.providers.chatgpt"})',
).replace(
    "task B6: B13 and B14 add one row per provider; B13 owns the ChatGPT and Grok rows).",
    "task B6: B13 and B14 add one row per provider; this is the ChatGPT row of B13's Codex slice).",
)
assert reversed_scope == old_scope

test_tree = ast.parse((WT / PATHS[2]).read_text(encoding="utf-8"))
test_counts = {}
for node in test_tree.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
            if decorator.func.attr == "parametrize":
                assert isinstance(decorator.args[1], ast.List)
                count *= len(decorator.args[1].elts)
    test_counts[node.name] = count
assert sum(test_counts.values()) == 58

tool_results = []
for name, args in [
    ("ruff", ["ruff", "check", *PATHS]),
    ("format", ["ruff", "format", "--check", *PATHS]),
]:
    command = [sys.executable, "-m", *args]
    result = subprocess.run(command, cwd=WT, text=True, encoding="utf-8", capture_output=True)
    (OUT / f"{name}-final.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    tool_results.append({"name": name, "argv": command, "exit_code": result.returncode})
    assert result.returncode == 0

for relative, expected in pins.items():
    assert sha((WT / relative).read_bytes()) == expected

plan = {
    "status": "PROPOSED_NOT_EXECUTED",
    "new_file_selectors": [PATHS[2]],
    "expected_new_cases_static_count": 58,
    "test_case_counts": test_counts,
    "affected_existing_selectors": [
        "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
        "tests/architecture/test_tripwires.py::test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses",
        "tests/architecture/test_tripwires.py::test_the_early_brain_grants_name_a_file_that_exists_and_the_plan",
        "tests/architecture/test_tripwires.py::test_the_early_brain_adds_exactly_its_pinned_restricted_grants",
        "tests/architecture/test_tripwires.py::test_the_early_brain_packages_are_new_exist_and_name_the_plan",
        "tests/architecture/test_tripwires.py::test_packages_that_a_later_phase_owns_are_empty",
    ],
    "purpose": "new lstat-only prep and exact one-package scope extension; no old Codex cohort replay",
    "actual_pytest_cases_executed": 0,
}
write_json("native-selection.json", plan)
unchanged = {}
for relative in [
    "src/trader_harness/providers/chatgpt/prep.py",
    "src/trader_harness/providers/chatgpt/__init__.py",
    "tests/unit/brain/test_prep_chatgpt.py",
]:
    data = (WT / relative).read_bytes()
    assert data.decode("utf-8").replace("\r\n", "\n") == committed(relative).decode("utf-8").replace("\r\n", "\n")
    unchanged[relative] = sha(data)
write_json("source-review.json", {
    "status": "FROZEN_STATIC_GREEN_NATIVE_PENDING",
    "worktree": str(WT),
    "owned_paths_sha256": pins,
    "same_original_chatgpt_normalized_text_working_sha256": unchanged,
    "scope_original_committed_sha256": sha(old_scope_bytes),
    "scope_reversal_matches_original_text": True,
    "scope_delta": "one Grok package plus owning docstring only; no grants or restricted rows",
    "tools": tool_results,
    "mypy": {
        "exit_code": 0,
        "source_files": 4,
        "raw_tool_output": "Success: no issues found in 4 source files",
        "tool_session_id": 76426,
        "provenance": "actual final command output observed before sealing; source pins unchanged",
    },
    "authorities": [
        {"path": ".cache/brain-design/PLAN.md", "lines": "1233-1241", "scope": "B13 prep, GROK_MEMORY=0, one package"},
        {"path": ".cache/brain-design/provider-status-20261024.md", "lines": "15", "scope": "captured ~/.grok/auth.json mode600; stat only"},
        {"path": ".cache/ai-tools/plan.txt", "lines": "31,469,697", "scope": "GROK_MEMORY=0; .grok directory0700"},
    ],
    "contract": {
        "auth_contents_opened": False,
        "actual_auth_paths_inspected": False,
        "processes_or_environment_reads_in_prep": False,
        "explicit_environment_required": True,
        "unknown_owner_refused": True,
        "new_concurrency_or_cli_flags": False,
        "prep_api": "call_refusal(home: Path, *, uid: int, env: Mapping[str, str]) -> str | None",
        "caller_precondition": "isolated account home and final rendered child environment",
    },
    "native_pytest_executed": False,
    "provider_activation_or_subscription_proved": False,
    "phase_acceptance": False,
})
print(json.dumps({"pins": pins, "new_cases": sum(test_counts.values()), "status": "FROZEN_STATIC_GREEN_NATIVE_PENDING"}))
