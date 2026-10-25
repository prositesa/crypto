"""Seal a two-file cache overlay without importing product code or tests."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
V1 = BASE.parent
PATHS = (
    "src/trader/admin/vault/production.py",
    "tests/unit/vault/test_linux_cli.py",
)
TEST = "test_derivation_cannot_swap_which_original_masters_are_registered_and_wiped"


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def normalized(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def cases(tree: ast.Module) -> int:
    result = 0
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "parametrize"
            ):
                assert len(decorator.args) >= 2
                values = decorator.args[1]
                assert isinstance(values, (ast.List, ast.Tuple))
                count *= len(values.elts)
        result += count
    return result


receipt = V1 / "source-ready.json"
assert pin(receipt)["sha256"] == "93c9e76c6349a0a91cf073963aacba240cf2883cfec9521149a1690999f97a01"
v1 = json.loads(receipt.read_bytes())
for row in v1["source"]:
    assert pin(V1 / "source" / row["path"])["sha256"] == row["after_sha256"]
ruff = BASE / "statics-stdin/result.json"
static = json.loads(ruff.read_bytes())
assert static["status"] == "GREEN" and not static["diagnostics"]
assert {row["path"] for row in static["records"]} == set(PATHS)
source = []
patch = []
lineage = {}
for logical in PATHS:
    old = V1 / "source" / logical
    original = BASE / "originals" / logical
    candidate = BASE / "source" / logical
    assert original.read_bytes() == old.read_bytes()
    before = original.read_text(encoding="utf-8")
    after = candidate.read_text(encoding="utf-8")
    old_tree = ast.parse(before, filename=logical)
    new_tree = ast.parse(after, filename=logical)
    final = next(row for row in static["records"] if row["path"] == logical)
    assert final["after_sha256"] == pin(candidate)["sha256"]
    assert final["final_check_exit"] == 0
    if logical.startswith("src/"):
        unchanged_old = [node for node in old_tree.body if getattr(node, "name", None) != "production_vault"]
        unchanged_new = [node for node in new_tree.body if getattr(node, "name", None) != "production_vault"]
        assert list(map(normalized, unchanged_old)) == list(map(normalized, unchanged_new))
        old_func = next(node for node in old_tree.body if getattr(node, "name", None) == "production_vault")
        new_func = next(node for node in new_tree.body if getattr(node, "name", None) == "production_vault")
        assert normalized(old_func.args) == normalized(new_func.args)
        assert normalized(old_func.returns) == normalized(new_func.returns)
        lineage[logical] = {
            "only_changed_top_level_definition": "production_vault",
            "signature_AST_exact": True,
            "other_imports_constants_classes_functions_AST_exact": True,
        }
    else:
        assert len(new_tree.body) == len(old_tree.body) + 1
        assert list(map(normalized, old_tree.body)) == list(map(normalized, new_tree.body[:-1]))
        assert isinstance(new_tree.body[-1], ast.FunctionDef) and new_tree.body[-1].name == TEST
        assert cases(new_tree) == cases(old_tree) + 2
        lineage[logical] = {
            "all_v1_module_body_AST_exact_ordered_prefix": True,
            "only_appended_test": TEST,
            "new_parametrized_cases_expected": 2,
            "v1_module_cases_static_expected": cases(old_tree),
            "v2_module_cases_static_expected": cases(new_tree),
        }
    source.append({"logical_path": logical, "v1": pin(original), "candidate": pin(candidate)})
    patch.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/" + logical, tofile="b/" + logical))
patch_path = BASE / "changes.patch"
patch_path.write_bytes("".join(patch).encode())
result = {
    "status": "CACHE_ONLY_V2_TWO_FILE_CUSTODY_REPAIR_FROZEN_RUFF_GREEN_NATIVE0",
    "author": "/root/mv14c_review",
    "v1_frozen_receipt": pin(receipt),
    "v1_all_15_source_files_unchanged": True,
    "v1_patch": pin(V1 / "implementation.patch"),
    "source": source,
    "patch": pin(patch_path),
    "lineage": lineage,
    "fix": "Capture original native current/next master refs once immediately after read_key_intake, register those refs with the same native Masker, and wipe those exact refs in finally regardless of derivation callback role mutation. Existing derive_intake call and returned derived-key bundle remain unchanged; captured refs are deleted before return/refusal.",
    "causal_controls": {
        "selector": "tests/unit/vault/test_linux_cli.py::" + TEST,
        "param_ids": ["returned", "refused"],
        "native_keys_and_masker": True,
        "derivation": "Calls the actual native derive_intake, then clears current and replaces next via object.__setattr__. Both successful composition and sanitized refusal must wipe ORIGINAL current+next and preserve their registrations in the original same native Masker. Replacement is neither original owned master nor registered by composition.",
        "v1_would_fail": "The original next remains unwiped while v1 wipes the replacement; both new cases assert original next is wiped and replacement is not.",
        "execution": "NOT_RUN",
    },
    "Ruff": pin(ruff),
    "Ruff_method": "Only cached text via --stdin-filename logical path, --no-cache, actual worktree cwd; no synthetic source mirror.",
    "mypy": "NOT_RUN_ROOT_ACTUAL_WORKTREE_ONLY",
    "project_imports": 0,
    "tests_executed": 0,
    "native_cases_executed": 0,
    "new_expected_cases_static_only": 2,
    "scope": "Only the two overlay files. Apply over frozen v1; preserve v1 receipts, all remaining13 source bytes and all legacy assertion ASTs. Parent owns tracked source/Git/checkpoint/native and backend-version binding.",
}
path = BASE / "source-ready.json"
path.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"receipt": pin(path), "patch": pin(patch_path), "source": source, "lineage": lineage}, indent=2))
