"""Contextual source/AST adoption only; never executes product or test code."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-fixture3-01a20b61")
AREA = Path(__file__).parent
BASE = "425dcc978fb5b434aceaeda9d15409821548ad0c"
P5 = "f5fe5c5c4e0e32f77ef6fc6920062ee44cdccdee"
RELATIVE = "tests/unit/risk/test_paper_guard_source.py"
EXPECTED_BEFORE = "241f3acaf292f3808a621306f7761e4be74a5b97873bfbba618b096849f0a587"
EXPECTED_AFTER = "974422ef013e3f871e444353c98abab3e13cbce47b3b186f11e888ecbc7b991e"
REMOVED = "test_direct_guard_registration_rejects_fake_bound_graph_before_any_callback"
GENERIC = "test_generic_pending_genesis_public_dto_and_hash_never_register_guard_authority"
REPR = "test_private_diagnostic_metadata_repr_never_traverses_opaque_payload"


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def definitions(tree: ast.Module) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}


before = git("show", f"{BASE}:{RELATIVE}")
candidate = git("show", f"{P5}:{RELATIVE}")
assert digest(before) == EXPECTED_BEFORE and digest(candidate) == EXPECTED_AFTER
current = (ROOT / RELATIVE).read_bytes()
assert current in (before, candidate), "Unrecognized contextual source; preserve and report before writing"
old, new = ast.parse(before), ast.parse(candidate)
old_defs, new_defs = definitions(old), definitions(new)
assert (len(old_defs), len(new_defs)) == (40, 39)
assert old_defs.keys() - new_defs.keys() == {REMOVED}
assert new_defs.keys() - old_defs.keys() == set()
changed = {name for name in new_defs if dump(old_defs[name]) != dump(new_defs[name])}
assert changed == {GENERIC, REPR}
body_held = [name for name in new_defs if [dump(node) for node in old_defs[name].body] == [dump(node) for node in new_defs[name].body]]
assert len(body_held) == 38 and REPR in body_held
full_held = [name for name in new_defs if dump(old_defs[name]) == dump(new_defs[name])]
assert len(full_held) == 37
for tree in (old, new):
    defs = definitions(tree)
    assert "test_public_view_copy_detaches_coordinates_and_refuses_missing_original_slots" in defs
old_asserts = [dump(node) for name, definition in old_defs.items() if name != REMOVED for node in ast.walk(definition) if isinstance(node, ast.Assert)]
new_asserts = [dump(node) for definition in new_defs.values() for node in ast.walk(definition) if isinstance(node, ast.Assert)]
assert old_asserts == new_asserts
repr_old, repr_new = old_defs[REPR], new_defs[REPR]
assert len(repr_old.decorator_list) == len(repr_new.decorator_list) == 1
repr_call = repr_new.decorator_list[0]
assert isinstance(repr_call, ast.Call)
assert dump(repr_call.args[1]) == dump(ast.parse("[guard._PreparedAssociation]", mode="eval").body)
ids = next(keyword.value for keyword in repr_call.keywords if keyword.arg == "ids")
assert ast.literal_eval(ids) == ("guard-association",)
old_body = [dump(node) for node in old_defs[GENERIC].body]
new_body = [dump(node) for node in new_defs[GENERIC].body]
old_constructor = ast.parse("with pytest.raises(TypeError):\n    guard.PaperGuardOwner(world.repo, RiskBook.PAPER)").body
new_constructor = ast.parse('unregistered = guard.PaperGuardOwner(world.repo, RiskBook.PAPER)\nwith pytest.raises(guard.PaperGuardUnavailable, match="no registration"):\n    unregistered.capture()').body
needle_old, needle_new = [dump(node) for node in old_constructor], [dump(node) for node in new_constructor]
index_old = next(index for index in range(len(old_body)) if old_body[index:index + len(needle_old)] == needle_old)
index_new = next(index for index in range(len(new_body)) if new_body[index:index + len(needle_new)] == needle_new)
assert old_body[:index_old] + old_body[index_old + len(needle_old):] == new_body[:index_new] + new_body[index_new + len(needle_new):]
dependency_rows = {}
for relative in ("src/trader/risk/paper_guard.py", "tests/unit/ctl/virtual_account_support.py", "tests/unit/risk/test_paper_config_source.py"):
    current_raw = (ROOT / relative).read_bytes()
    released_raw = git("show", f"{P5}:{relative}")
    assert current_raw == released_raw, relative
    dependency_rows[relative] = {"current_and_P5_sha256": digest(current_raw), "status": "BYTE_IDENTICAL"}
retired_names = {"_NativeIdentityLink", "_NativeStorage", "_NativeBinding", "_NativeCompositionSeal", "_NativeGuardCompositionSeal"}
assert not {node.attr for node in ast.walk(new) if isinstance(node, ast.Attribute)} & retired_names
proof = {
    "kind": "STATIC_SOURCE_AST_ONLY_NO_PRODUCT_EXECUTION",
    "base": BASE,
    "released_P5_head": P5,
    "path": RELATIVE,
    "before_sha256": digest(before),
    "after_sha256": digest(candidate),
    "definitions": {"before": len(old_defs), "after": len(new_defs), "removed_only": REMOVED, "full_AST_held": len(full_held), "other_definition_bodies_held": len(body_held), "repr_body_AST": "EXACT", "repr_decorator": "only retained guard._PreparedAssociation; three retired subjects removed"},
    "retained_assertions_AST_held": len(new_asserts),
    "generic_regression_delta": "only obsolete constructor TypeError to actual unregistered.capture missing-registration refusal; all other statements exact",
    "dependencies": dependency_rows,
    "contextual_paper_config_difference": "P5 _match_record reuses validated activation; not adopted; actual guard/helper contract bytes identical",
    "product_files_written": [],
    "P5_bounded_evidence_reused": {"B": "71 PASS / 2.30s / no skips", "A": [], "archive_sha256": "6694fc1f2ded8e4b18319807a7792ca612220d096a909a776b930c1704d577b4"},
    "fixture3_evidence_reused": {"B": "467 PASS / 1 known H3 reference RED", "archive_sha256": "b873cb6d557ad669cb424a68711b3ffbb88f964ac4788e3ad5a9d45d277c133a"},
    "status": "GREEN_STATIC_ONLY_LOCAL_LINUX_PENDING",
}
(AREA / "before.py").write_bytes(before)
(AREA / "released_P5.py").write_bytes(candidate)
(ROOT / RELATIVE).write_bytes(candidate)
assert (ROOT / RELATIVE).read_bytes() == candidate
output = AREA / "SOURCE_GUARD.json"
output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_guard": str(output), "sha256": digest(output.read_bytes()), "status": proof["status"]}))
