"""Freeze the bounded OWN3 source packet and retained-source proof, with no test execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

work = Path("C:/Users/NSDAA/.codex/worktrees/p7-claude-provider/CRYPTO")
cache = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase7-claude-continuation")
own = ("src/trader_harness/providers/claude/__init__.py", "src/trader_harness/providers/claude/prep.py", "tests/unit/brain/test_prep_claude.py")
base = "c2a8b716d1e0cde5c7b8cc3293169258353fc599"
def git(*args):
    return subprocess.run(["git", *args], cwd=work, capture_output=True, check=True).stdout
def digest(data):
    return hashlib.sha256(data).hexdigest()
def dump(name, obj):
    (cache / name).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [literal(item) for item in node.elts]
    return None

head = git("rev-parse", "HEAD").decode().strip()
assert head == base
static = json.loads((cache / "static-final-result.json").read_text(encoding="utf-8"))
assert static["status"] == "GREEN"
pins = {name: digest((work / name).read_bytes()) for name in own}
assert static["source_sha256"] == pins
source = ast.parse((work / own[1]).read_text(encoding="utf-8"))
os_attributes = sorted({node.attr for node in ast.walk(source) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os"})
assert os_attributes == ["lstat"]
for node in ast.walk(source):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        assert node.func.id not in {"open", "eval", "exec", "compile", "__import__"}
    if isinstance(node, ast.Attribute):
        assert node.attr not in {"open", "read_text", "read_bytes", "write_text", "write_bytes", "resolve", "environ", "getenv", "putenv", "create_subprocess_exec"}
imports = []
for node in ast.walk(source):
    if isinstance(node, ast.Import):
        imports.extend(alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        imports.append(node.module)
assert imports == ["os", "stat", "collections.abc", "dataclasses", "pathlib", "typing", "trader_domain.brain_specs"]
tests = ast.parse((work / own[2]).read_text(encoding="utf-8"))
planned = []
for node in tests.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    cases = 1
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
            continue
        names = literal(decorator.args[0])
        names = names.split(",") if isinstance(names, str) else names
        assert names is not None and all(name.strip() != "request" for name in names)
        values = decorator.args[1]
        assert isinstance(values, (ast.List, ast.Tuple))
        cases *= len(values.elts)
    planned.append({"test": node.name, "ast_expected_cases": cases})
retained_paths = [
    "src/trader_domain/brain_cli.py",
    "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_outputs.py",
    "src/trader_domain/brain_wire.py",
    "src/trader_harness/supervisor/runner.py",
    "src/trader_harness/supervisor/attest_client.py",
    "src/trader_harness/supervisor/link.py",
    "src/trader_harness/supervisor/env.py",
    "src/trader_harness/providers/chatgpt/prep.py",
    "src/trader_harness/providers/grok/prep.py",
    "src/trader/agent/brain/journal.py",
    "src/trader/agent/brain/providers_state.py",
    "src/trader_safebox/attestd/data/deciders.toml",
]
retained_paths += git("ls-files", "tests/fixtures/brain/claude_cli").decode().splitlines()
retained = []
fixtures = []
for name in retained_paths:
    data = (work / name).read_bytes()
    frozen = git("show", base + ":" + name)
    assert data == frozen, name
    retained.append({"path": name, "sha256": digest(data), "matches_base_blob": True})
    if name.startswith("tests/fixtures/brain/claude_cli/"):
        cell = json.loads(data)
        fixtures.append({"path": name, "scenario": cell["scenario"], "provenance": cell["provenance"], "sha256": digest(data)})
original = (cache / "source-initial" / "test_prep_claude.py").read_text(encoding="utf-8")
def assertions(tree):
    return [ast.dump(node, include_attributes=False) for node in ast.walk(tree) if isinstance(node, ast.Assert)]
initial_asserts = assertions(ast.parse(original))
final_asserts = assertions(tests)
initial_functions = {
    node.name: assertions(node)
    for node in ast.parse(original).body
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
}
final_functions = {
    node.name: assertions(node)
    for node in tests.body
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
}
assert all(final_functions.get(name) == checks for name, checks in initial_functions.items())
frozen = cache / "frozen-ready"
assert not frozen.exists()
for name in own:
    target = frozen / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((work / name).read_bytes())
assert all(digest((frozen / name).read_bytes()) == pins[name] for name in own)
proof = {
    "format": 1, "head": head, "owned_source": pins,
    "retained_count": len(retained), "retained": retained,
    "ast_os_attributes": os_attributes, "prep_imports": imports,
    "initial_assertions_preserved": len(initial_asserts),
    "final_assertion_count": len(final_asserts),
    "planned_test_functions": len(planned),
    "ast_expected_new_cases": sum(item["ast_expected_cases"] for item in planned),
    "planned_cases": planned,
    "native_collection_or_pass_credit": 0,
    "frozen_copy_matches_actual_worktree": True,
}
dump("source-proof.json", proof)
inventory = {
    "format": 1, "phase": "M84 Phase7 Claude provider", "plan_mapping": "B5/B6 plus amendments; B13 itself is Codex/Grok/Copilot",
    "retained_claude_fixture_count": len(fixtures), "retained_fixture_summary": fixtures,
    "first_missing_packet": list(own),
    "pre_call_contract": ["metadata only via lstat", "absolute nontraversing home", "root-or-account-owned nonwritable traversable ancestor directories", "owned0700 account home/config", "regular owned0600/0400 sign-in entry", "explicit HOME/CLAUDE_CONFIG_DIR", "retained B5 static toggles and forbidden env predicate"],
    "remaining_dependencies": [
        "ROOT-only scope_brain EARLY_BRAIN_PACKAGES Claude row and test_prep_grok exact-set update",
        "first native test of only the new test_prep_claude.py plus affected ROOT metadata checks",
        "integrated independent review and whole authoritative gates on exact source before merge",
        "privileged backend invocation under AMENDMENT6: runners brn1131 must not inspect ai1101 credential home",
        "actual file custody/race closure, profile/tree release pins, frozen environment/argv and timeout enforcement remain privileged obligations",
        "production UID/account/context/generation identity and B6/B7/B11/IMAGE release/trust path remain open",
        "portal official sign-in/account metadata/disable-ack integration, runtime launch and required router release remain open",
        "no current router writes while away; no LIVE/paid requests/login/credential content access",
    ],
}
dump("inventory.json", inventory)
ready = {
    "format": 1, "state": "BOUNDED_SOURCE_READY_STATIC_GREEN", "phase_complete": False,
    "branch": "codex/p7-claude-provider", "base_head": head, "worktree": str(work),
    "cache_owner": "C:/Users/NSDAA/CRYPTO", "owned_paths": list(own), "source_sha256": pins,
    "frozen_source": str(frozen), "source_proof_sha256": digest((cache / "source-proof.json").read_bytes()),
    "static_result_sha256": digest((cache / "static-final-result.json").read_bytes()),
    "inventory_sha256": digest((cache / "inventory.json").read_bytes()),
    "native_pytest_provider_calls": 0,
    "original_red_preserved": ["static-initial-mypy.log", "source-initial/test_prep_claude.py", "mypy-fixture-repair-proof.json", "static-before-ruff-repair", "ruff-repair-proof.json"],
    "next": "ROOT validates frozen OWN3; applies its two shared metadata changes; commits source+HANDOFF; runs first new Claude-only native packet; preserves old B5/B6/UID/IMAGE accepted cohorts without replay.",
}
dump("ready.json", ready)
print(json.dumps({"ready_sha256": digest((cache / "ready.json").read_bytes()), "source_proof_sha256": ready["source_proof_sha256"], "static_result_sha256": ready["static_result_sha256"], "inventory_sha256": ready["inventory_sha256"], "retained_source_count": len(retained), "claude_fixtures": len(fixtures), "planned_test_functions": len(planned), "ast_expected_new_cases": proof["ast_expected_new_cases"], "source_sha256": pins}, indent=2))
