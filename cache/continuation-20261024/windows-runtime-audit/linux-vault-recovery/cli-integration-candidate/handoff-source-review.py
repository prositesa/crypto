"""Independent read-only CLI15 review; standard-library AST and hashing only."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
SOURCE = HERE / "source"
raw = (HERE / "source-ready.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "93c9e76c6349a0a91cf073963aacba240cf2883cfec9521149a1690999f97a01"
ready = json.loads(raw)


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def tree(relative: str, *, old: bool = False) -> ast.Module:
    return ast.parse((HERE / ("originals" if old else "source") / relative).read_bytes())


def node(module: ast.Module, name: str) -> ast.FunctionDef | ast.ClassDef:
    return next(item for item in module.body if isinstance(item, (ast.FunctionDef, ast.ClassDef)) and item.name == name)


def dump(value: ast.AST) -> str:
    return ast.dump(value, include_attributes=False)


files = []
for item in ready["source"]:
    value = Path(item["candidate_path"]).read_bytes()
    assert sha(value) == item["after_sha256"]
    if item["before_sha256"] is not None:
        assert sha((HERE / "originals" / item["path"]).read_bytes()) == item["before_sha256"]
    files.append({"path": item["path"], "sha256": sha(value), "bytes": len(value)})

commands = "src/trader/admin/vault/commands.py"
old_commands, new_commands = tree(commands, old=True), tree(commands)
old_registry = node(old_commands, "command_registry")
new_registry = node(new_commands, "command_registry")
old_entries = [dump(item) for item in ast.walk(old_registry) if isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id == "Command"]
new_entries = [dump(item) for item in ast.walk(new_registry) if isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id == "Command"]
assert len(old_entries) == len(new_entries) == 9
assert old_entries == new_entries
handler_pins = {}
for name in ready["original_key_secret_handler_ASTs_exact"]:
    previous, current = node(old_commands, name), node(new_commands, name)
    assert dump(previous) == dump(current), name
    handler_pins[name] = sha(dump(current).encode())
protocol_pins = {}
for relative, name in (("src/trader/admin/vault/vault.py", "Vault"), ("src/trader/admin/vault/console.py", "Console")):
    previous, current = node(tree(relative, old=True), name), node(tree(relative), name)
    assert dump(previous) == dump(current)
    protocol_pins[name] = sha(dump(current).encode())
assertion_review = []
for item in ready["old24_assertion_lineage"]:
    if item.get("disposition") != "original_assertions_AST_exact":
        assertion_review.append({**item, "review": "explicit declaration inspected separately; no old native credit inferred"})
        continue
    previous = node(tree(item["path"], old=True), item["test"])
    current = node(tree(item["path"]), item["test"])
    before_assertions = [dump(value) for value in ast.walk(previous) if isinstance(value, ast.Assert)]
    after_assertions = [dump(value) for value in ast.walk(current) if isinstance(value, ast.Assert)]
    assert before_assertions == after_assertions, item["test"]
    assertion_review.append({"path": item["path"], "test": item["test"], "actual_assertion_AST_exact": True, "assertions": len(before_assertions)})

app = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO/src/trader/admin/ctl/app.py")
app_raw = app.read_bytes()
app_tree = ast.parse(app_raw)
app_run = node(app_tree, "run")
production_node = node(tree("src/trader/admin/vault/production.py"), "production_vault")
review = {
    "status": "HOLD_ONE_CONCRETE_MASTER_LIFETIME_FINDING",
    "reviewer": "/root/handoff_audit",
    "author": "/root/mv14c_review",
    "source_ready_sha256": sha(raw),
    "all15_pins_verified": files,
    "issues": [{
        "id": "CLI15-MASTER-CAPTURE",
        "path": "src/trader/admin/vault/production.py",
        "function": "production_vault",
        "line_start": production_node.lineno,
        "line_end": production_node.end_lineno,
        "cause": "finally rereads intake.current/next after derive_intake callbacks. KeyIntake is frozen data, not immutable authority: already approved role-capture control explicitly object.__setattr__ mutates next/problems during derive. Clearing/replacing those fields here leaves the original delivered master unwiped or wipes a substituted key.",
        "minimal_fix": "Capture both original native master references immediately after intake, before registration/derivation. Always wipe those held references in finally and clear all master/intake refs before outward error; do not reinterpret problems or change custody/roles/Masker ABI.",
        "source_oracle": "format-key-candidate/source/tests/unit/vault/test_linux_vault_vectors.py::test_parser_roles_are_captured_before_the_first_derivation",
        "required_control": "Within the factory's approved tests, mutate original intake fields during derivation; assert the two originally delivered master objects are both wiped on success and/or derivation failure. No native proof performed by this reviewer.",
    }],
    "other_reviewed_boundaries": {
        "native_factory": "Real fixed /data/vault + actual euid + native Clock/FileKeys/FileVault; no Windows/fake successful fallback, no env/argv key text and no duplicate crypto/filesystem algorithm.",
        "process_guard": "Both secret-capable roots call native guard before master FIFO intake/derive/generate/FileVault construction/operations. Existing package definition imports are explicitly outside this narrowed guarantee, so no false pre-import hardening credit.",
        "public_cold": "entry.main routes market/risk before _main_private, entry module has only TYPE_CHECKING Vault imports and credentialed dispatcher/settings are function-local; direct market.run_market avoids app import. Key-FD public prefix refuses without consuming/closing caller FD. Cold interpreter tests remain required native evidence.",
        "masker": "Factory registers both native master encodings and create_context supplies same Masker to both emitters and KeyManager observer; default None preserves old context creation. No additional raw master field in ProductionVault.",
        "old_commands": "All9 original Command entries and10 handlers AST-exact; original Vault/Console Protocol AST-exact; old24 assertion lineage checked as declared below, new7 verbs separately registered without private exports.",
        "app_dispatch": "Unchanged actual ctl.app.run uses membership in dynamic command_registry then run_command, so all7 newly registered vault verbs pass its existing generic route; app.py source modification not required.",
        "new_key": "Require interactive console before native generate; exactly one explicit render, finally wipe; handler does no FileVault read/write. Native test patches all owner methods forbidden and independently checks55-character tvk1 envelope/checksum and unchanged directory.",
        "argument_semantics": "Descriptor metadata prefix accepts bounded ASCII signed-C-int range, no reads/close in parser, unknown/duplicate options refuse. Original commands retain usage2 and zero-request/no-private-export controls; seven vault verbs validate counts and managed restore selector domain.",
        "interruption": "Native context changes EOF/KeyboardInterrupt text to unverified outcome/status, not no-change. Before/after actual initialization tests inspect resulting native state; postpublication error tests assert no retry and no invented success/unchanged output. Legacy context text retained.",
    },
    "original9_registry_exact": True,
    "original10_handler_AST_pins": handler_pins,
    "protocol_AST_pins": protocol_pins,
    "old24_assertion_review": assertion_review,
    "actual_app_dispatch": {"path": str(app), "sha256": sha(app_raw), "run_AST_sha256": sha(dump(app_run).encode())},
    "pending_dependency": "Bind final writerV3 producer410ba32f + errors86d558af/format48eda4f4 before ROOT coherent apply/native; previous ABI unchanged, previous writer native0 not acceptance.",
    "actions": {"project_imports_tests_native": 0, "tracked_source_Git_docs": 0},
    "acceptance_limits": "Source peer only; no new pass/collection credit. CLI15 actual WT mypy/native and full L6/--replace/exportcustody/ARM/L7/SI9 remain open. One finding must close before source eligibility.",
}
output = HERE / "handoff-source-review-v1.json"
output.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(output), "sha256": sha(output.read_bytes()), "status": review["status"], "issues": ["CLI15-MASTER-CAPTURE"]}))
