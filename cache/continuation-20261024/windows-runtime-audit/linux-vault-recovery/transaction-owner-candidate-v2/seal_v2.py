"""Static-only proof and immutable delivery pins for the three approved repairs."""

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "transaction-owner-candidate"
ROOT = HERE.parents[4]
proof = HERE / "proof"
proof.mkdir(exist_ok=True)
FILES = (
    "src/trader/admin/vault/filevault.py",
    "src/trader/admin/vault/errors.py",
    "tests/unit/vault/test_file_vault_io.py",
    "tests/unit/vault/test_vault_states.py",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(value: ast.AST) -> str:
    return ast.dump(value, include_attributes=False)


def defs(tree: ast.Module) -> dict[str, ast.AST]:
    answer = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if isinstance(node, ast.ClassDef) and node.name == "FileVault":
                for child in node.body:
                    if isinstance(child, ast.FunctionDef):
                        answer[f"FileVault.{child.name}"] = child
            else:
                answer[node.name] = node
    return answer


changed = {
    "_raise_owner", "_prepare_update", "_perform_owner", "_closed_read",
    "FileVault.__init__", "FileVault.create", "FileVault.open", "FileVault.target_name",
    "FileVault.store", "FileVault.fetch", "FileVault.exists", "FileVault.names", "FileVault.delete",
}
added = {"_validate_public_name", "_validated_query", "_validate_rotation_candidate", "_closed_target_name"}
records = []
patches = []
for relative in FILES:
    before = (OLD / relative).read_bytes()
    after = (HERE / "source" / relative).read_bytes()
    before_tree = ast.parse(before)
    after_tree = ast.parse(after)
    compile(after_tree, relative, "exec")
    records.append({"path": relative, "v1_sha256": sha(before), "sha256": sha(after), "bytes": len(after), "ast_compile_only": True})
    patches.extend(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="v1/" + relative, tofile="v2/" + relative))
    if relative.endswith("filevault.py"):
        old_defs, new_defs = defs(before_tree), defs(after_tree)
        actual_changed = {name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name])}
        assert actual_changed == changed, (actual_changed, changed)
        assert new_defs.keys() - old_defs.keys() == added
        restored = copy.deepcopy(after_tree)
        old_top = {node.name: node for node in before_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        restored.body = [node for node in restored.body if not isinstance(node, ast.FunctionDef) or node.name not in added]
        for pos, node in enumerate(restored.body):
            if isinstance(node, ast.FunctionDef) and node.name in changed:
                restored.body[pos] = old_top[node.name]
            elif isinstance(node, ast.ClassDef) and node.name == "FileVault":
                old_methods = {child.name: child for child in old_top["FileVault"].body if isinstance(child, ast.FunctionDef)}
                node.body = [old_methods[child.name] if isinstance(child, ast.FunctionDef) and f"FileVault.{child.name}" in changed else child for child in node.body]
        assert dump(restored) == dump(before_tree)
        retained = json.loads((OLD / "proof/retained32-AST.json").read_text(encoding="utf-8"))
        original = Path(retained["original"])
        assert sha(original.read_bytes()) == retained["original_sha256"]
        original_defs = defs(ast.parse(original.read_bytes()))
        assert all(dump(original_defs[name]) == dump(new_defs[name]) for name in retained["original32_names"])
        kernel_proof = {"original": str(original), "original_sha256": retained["original_sha256"], "original32_names": retained["original32_names"], "all32_AST_exact": True, "all_other_v1_module_AST_exact_after_declared_reversal": True, "changed_definitions": sorted(changed), "new_definitions": sorted(added), "unchanged_definitions": sorted(old_defs.keys() - changed)}
    elif relative.endswith("test_file_vault_io.py"):
        old_defs, new_defs = defs(before_tree), defs(after_tree)
        assert all(dump(node) == dump(new_defs[name]) for name, node in old_defs.items() if name != "world")
        test_proof = {"all_v1_test_functions_AST_exact": True, "only_old_fixture_changed": "world", "fixture_change": "ROOT-approved tmp_path uid1000/mode0700, no ancestor chmod or prod policy change", "old_test_functions": len([name for name in old_defs if name.startswith("test_")]), "new_definitions": sorted(new_defs.keys() - old_defs.keys()), "new_test_source_parameters": {"rotation_candidate": 2, "invalid_public_names": 6, "constructor_refusal": 3, "max_generation_missing_delete": 1}, "actual_collection_performed": False}
    elif relative.endswith("test_vault_states.py"):
        old_defs, new_defs = defs(before_tree), defs(after_tree)
        assert old_defs.keys() == new_defs.keys()
        assert all(dump(node) == dump(new_defs[name]) for name, node in old_defs.items() if name != "state_world")
    else:
        assert after == before, relative

patch = "".join(patches).encode()
(proof / "v1-to-v2.patch").write_bytes(patch)
(proof / "AST-delta.json").write_text(json.dumps({"producer": kernel_proof, "tests": test_proof}, indent=2) + "\n", encoding="utf-8")
selection = {
    "baseline_scope": list(FILES[2:]),
    "approved_delta_controls": [
        "tests/unit/vault/test_file_vault_io.py::test_rotation_authenticates_its_complete_next_key_candidate_before_publication",
        "tests/unit/vault/test_file_vault_io.py::test_invalid_public_names_leave_only_fixed_errors_and_cleared_owner_frames",
        "tests/unit/vault/test_file_vault_io.py::test_constructor_refusal_clears_raw_arguments_before_fixed_public_error",
        "tests/unit/vault/test_file_vault_io.py::test_missing_delete_at_maximum_generation_is_an_entropy_free_noop",
    ],
    "native_runs_performed": 0,
    "prerequisite": "ROOT-coordinated unchanged official Linux gate; normal /scratch uid1000 ancestor and private pytest tmp_path0700; no additional mount or gate change; no Windows producer runtime and no replay of retained1429",
}
(proof / "native-selection.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
static = json.loads((HERE / "static-development/run-1.json").read_text())
assert all(row["lint_exit"] == row["format_exit"] == 0 for row in static)
assert all(next(row for row in static if row["path"] == item["path"])["sha256"] == item["sha256"] for item in records)
receipt = {
    "status": "SOURCE_FROZEN_V2_REQUIRED_THREE_REPAIRS_NATIVE_PENDING",
    "candidate_root": str(HERE / "source"),
    "v1_source_ready_sha256": sha((OLD / "proof/source-ready.json").read_bytes()),
    "files": records,
    "fixed_findings": {"rotation": "authenticate complete candidate under held NEXT before publication, including entry decryptability", "privacy": "closed invalid-name/prefix validation and constructor cleanup; original public error classes/text retained", "delete": "missing delete before generation allocation; actual writes still refuse exhausted generation"},
    "patch_sha256": sha(patch),
    "AST_delta_sha256": sha((proof / "AST-delta.json").read_bytes()),
    "native_selection_sha256": sha((proof / "native-selection.json").read_bytes()),
    "static": {"ruff_check": "4PASS", "ruff_format": "4PASS", "AST_compile": "4PASS", "actual_worktree_mypy": "PENDING_ROOT_COHERENT_APPLY"},
    "runtime_imports": 0,
    "additional_approved_test_fixture_delta": "world/state_world use official private tmp_path and assert uid1000/mode0700; v1/tmpfs provenance preserved in pre-fixture receipt",
    "pytest_executions": 0,
    "native_pass_credit": 0,
    "review": "KR4 independent v2 delta review pending; v1 reviews remain immutable",
    "acceptance": "bounded source component only; fullCRUD/rotation/backup/restore/real5s/crash/canary outcomes unexecuted; CLI/processguard/--replace/exportcustody/fullL6/L7/ARM/SI9 remain OPEN",
    "metadata5": "v1 b2f21d frozen HOLD; installed importlinter external-subpackage issue plus oldfixture overlap; supported seam ROOT-owned",
}
(proof / "source-ready.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(proof / "source-ready.json"), "sha256": sha((proof / "source-ready.json").read_bytes()), "files": records}))
