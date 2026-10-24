"""Bounded source review of ROOT's six Grok spec/config files; never executes product code."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-spec-config-review"
FILES = [
    "src/trader_domain/brain_specs.py", "src/trader/config/keys.py",
    "tests/unit/brain/test_specs.py", "tests/unit/brain/test_specs_grok.py",
    "tests/unit/config/test_defaults.py", "tests/unit/config/test_loader_fail_closed.py",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def old_file(path: str) -> bytes | None:
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(WT), "show", f"HEAD:{path}"],
        capture_output=True,
    )
    if result.returncode != 0:
        assert path == "tests/unit/brain/test_specs_grok.py"
        return None
    return result.stdout


def functions(tree: ast.Module) -> dict[str, str]:
    return {node.name: dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)}


def assignment(tree: ast.Module, name: str) -> ast.AST:
    return next(
        node.value for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name
    )


def provider_table(node: ast.AST, *, exclude_grok: bool) -> list[tuple[str, str]]:
    assert isinstance(node, ast.Call) and len(node.args) == 1 and isinstance(node.args[0], ast.Dict)
    rows = node.args[0]
    return [
        (dump(key), dump(value)) for key, value in zip(rows.keys, rows.values, strict=True)
        if key is not None and not (exclude_grok and isinstance(key, ast.Attribute) and key.attr == "GROK_CLI")
    ]


data = {path: (WT / path).read_bytes() for path in FILES}
old = {path: old_file(path) for path in FILES}
trees = {path: ast.parse(value.decode("utf-8")) for path, value in data.items()}
function_proof = {}
allowed_changes = {
    "tests/unit/brain/test_specs.py": {"test_the_runner_can_call_claude_gemini_and_chatgpt_now_and_nothing_else"},
    "tests/unit/config/test_loader_fail_closed.py": {"test_reserved_adapters_and_pending_providers_cannot_be_enabled_by_a_row"},
}
for path in FILES:
    if old[path] is None:
        continue
    before = functions(ast.parse(old[path].decode("utf-8")))
    after = functions(trees[path])
    changed = [name for name, value in before.items() if after.get(name) != value]
    assert set(changed) <= allowed_changes.get(path, set()), (path, changed)
    function_proof[path] = {"old_count": len(before), "unchanged": len(before) - len(changed), "changed_or_renamed": changed}

spec_path = FILES[0]
old_spec_tree = ast.parse(old[spec_path].decode("utf-8"))
assert provider_table(assignment(trees[spec_path], "SPECS"), exclude_grok=True) == provider_table(assignment(old_spec_tree, "SPECS"), exclude_grok=True)
keys_path = FILES[1]
old_keys_tree = ast.parse(old[keys_path].decode("utf-8"))
assert provider_table(assignment(trees[keys_path], "_PROVIDER_ENABLE_CHECKS"), exclude_grok=True) == provider_table(assignment(old_keys_tree, "_PROVIDER_ENABLE_CHECKS"), exclude_grok=True)
for name in ("OutputKind", "StatusParser"):
    old_class = next(node for node in old_spec_tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    new_class = copy.deepcopy(next(node for node in trees[spec_path].body if isinstance(node, ast.ClassDef) and node.name == name))
    for node in (old_class, new_class):
        node.body = [
            item for item in node.body
            if not (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant) and isinstance(item.value.value, str))
            and not (isinstance(item, ast.Assign) and any(isinstance(target, ast.Name) and target.id.startswith("GROK_") for target in item.targets))
        ]
    assert dump(old_class) == dump(new_class)
grok = assignment(trees[spec_path], "GROK_SPEC")
assert isinstance(grok, ast.Call)
kw = {item.arg: item.value for item in grok.keywords}
assert ast.literal_eval(kw["env_required"]) == (("GROK_DISABLE_AUTOUPDATER", "1"), ("GROK_MEMORY", "0"))
assert ast.literal_eval(kw["tree_sha256"]) is None
assert ast.literal_eval(kw["login_argv"]) == ("login", "--device-auth")
assert ast.literal_eval(kw["status_argv"]) == ("models",)

parser_paths = ["src/trader_domain/brain_cli.py", "tests/unit/brain/test_cli_parsers_grok.py", "tests/unit/brain/test_cli_parsers.py"]
parser_pins = {path: sha((WT / path).read_bytes()) for path in parser_paths}
capture_paths = [
    ".cache/brain-design/captures/grok/README.md",
    ".cache/brain-design/captures/grok/02c-strict-tools.txt",
    ".cache/brain-design/captures/grok/04-invalid-flag.txt",
    ".cache/brain-design/captures/grok/04b-invalid-value.txt",
    ".cache/brain-design/captures/grok/05-version.txt",
    ".cache/brain-design/captures/grok/s11-signed-out-models.txt",
    ".cache/brain-design/PLAN.md", ".cache/si-design/PLAN.md",
]
capture_pins = {path: sha((ROOT / path).read_bytes()) for path in capture_paths}
for path, value in data.items():
    assert (WT / path).read_bytes() == value, path

OUT.mkdir(parents=True, exist_ok=True)
receipt = {
    "status": "SOURCE_SCOPE_REVIEW_CLOSED_WITH_EXPLICIT_RUNTIME_DEPENDENCIES",
    "findings_in_six_file_delta": [],
    "owned_source_edited_by_reviewer": False,
    "pytest_or_product_imports": 0,
    "source_sha256": {path: sha(value) for path, value in data.items()},
    "old_committed_source_sha256": {path: None if value is None else sha(value) for path, value in old.items()},
    "source_stable_during_review": True,
    "unchanged_old_module_functions": function_proof,
    "unchanged_other_provider_tables_and_enum_members": True,
    "parser_integration_read_only_pins": parser_pins,
    "authority_sha256": capture_pins,
    "verified_contracts": [
        "Grok-only spec append and HUMAN enable admission; all defaults stay false, other API/provider holds unchanged",
        "argv explicitly DERIVED from captured02c recommendation, not falsely verbatimCAPTURED; no guessed hidden flags",
        "constant child env and no API key; exact GROK_MEMORY0/autoupdater1",
        "unproven login hosts/code matcher and tree digest fail closed; no actual subscription claim",
        "captured version/status/argument errors match exact parser dispatch; unknown quota/call auth stayCLI_ERROR",
        "new tests retain literal pins and old source functions except declared provider census/pending-list update",
    ],
    "runtime_dependencies_not_accepted": [
        {"id": "B6-GROK-S09", "status": "OPEN", "detail": "No live tool observer/runner exists. JSON envelope has no observed tool field, so pinned argv alone does not fulfill any-tool-event real stop; do not add RunnerStop just to satisfy fixture. Wire lockdown_ok must derive from actual breach reason/evidence."},
        {"id": "PC2-14", "status": "REQUIRED_AT_ATTESTD_RENDERED_PROMPT_BOUNDARY", "detail": "MAX_ARG_BYTES131071 is the generic OS single-argument ceiling, not the later privileged whole-rendered-prompt limit. SI PLAN791 refuses >=126976bytes (131072-4096); actual max126975, including charter/system prefix and UTF8. No current runner exists; no runtime bypass execution claimed. Keep old global constant/AGY semantics unchanged absent a dedicated claim."},
        {"id": "AMENDMENT6", "status": "REAL_CUSTODY_DEPENDENCY", "detail": "B6 brn runners1131-1139 call attestd1120, never directly spawn decisionCLIs. SAFE_BOX attestd owns immutable launch profiles/hash/charter; IMAGE root helper owns UID/process-group/RSS kill. Current attestd/native helper absent in inspected source."},
        {"id": "B13-ACCEPTANCE", "status": "OPEN", "detail": "Grok corpus/checkpoint/gates and genuine mutation obligations remain; source component review is not providerREADY, phase6complete or account activation."},
    ],
    "full_phase_acceptance": False,
}
target = OUT / "review.json"
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"status": receipt["status"], "receipt_sha256": sha(target.read_bytes()), "findings": []}))
