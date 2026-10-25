"""Bounded source-only peer receipt; imports no candidate modules."""

import ast
import copy
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "transaction-owner-candidate-v2"
V3 = ROOT / "transaction-owner-candidate-v3"
READY_PIN = "19ac8783d1081e7ea52424e592a780930b5aa240549272907bc5314255b8c19e"
PATCH_PIN = "31b52b94a35a85586121897c70ad7c4d512ffadce1c937ab4ba10d797678fbfa"
EXPECTED = {
    "src/trader/admin/vault/filevault.py": (
        "f63c0ef039e1dce8672eb0dca763001f895fef64b51d14a410ea94c1c61cf2ff",
        "410ba32fbfbe8c8c0380f67964afb5adf939933fc4b3c21430922b9be40d180e",
    ),
    "tests/unit/vault/test_file_vault_io.py": (
        "4373ab4ee8e2ebed6e4ef961241114d91d04991302506d3cbab6980bc14d855f",
        "c5668e625c349d8b9760f62c18ddead8a636489726bbfbe32917ab6feef851f8",
    ),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def parsed(base: Path, path: str) -> ast.Module:
    return ast.parse((base / "source" / path).read_text(encoding="utf-8"))


def imports_from(tree: ast.Module, name: str) -> list[str]:
    return [
        node.module or ""
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == name and alias.asname in (None, name)
    ]


ready = V3 / "proof/source-ready.json"
patch = V3 / "proof/v2-to-v3.patch"
assert sha(ready) == READY_PIN
assert sha(patch) == PATCH_PIN
changes = []
trees = {}
files = []
for path, (before_pin, after_pin) in EXPECTED.items():
    assert sha(V2 / "source" / path) == before_pin
    assert sha(V3 / "source" / path) == after_pin
    before = parsed(V2, path)
    after = parsed(V3, path)
    normalized = copy.deepcopy(before)
    if path.endswith("/filevault.py"):
        cls = next(n for n in normalized.body if isinstance(n, ast.ClassDef) and n.name == "FileVault")
        for method_name in ("create", "open"):
            method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method_name)
            returns = [
                node
                for node in ast.walk(method)
                if isinstance(node, ast.Return)
                and isinstance(node.value, ast.Call)
                and dump(node.value) == dump(ast.parse('cast("Self", vault)', mode="eval").body)
            ]
            assert len(returns) == 1
            returns[0].value = ast.Name(id="vault", ctx=ast.Load())
            changes.append({"scope": f"FileVault.{method_name}", "change": 'return cast("Self", vault) -> return vault'})
    else:
        name = "test_rotation_authenticates_its_complete_next_key_candidate_before_publication"
        test = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == name)
        assignments = [
            node for node in test.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "original"
        ]
        assert len(assignments) == 1
        assert dump(assignments[0].value) == dump(ast.parse("owner.seal_index_file", mode="eval").body)
        assignments[0].value = ast.Name(id="seal_index_file", ctx=ast.Load())
        changes.append({"scope": name, "change": "original = owner.seal_index_file -> original = seal_index_file"})
    assert dump(normalized) == dump(after), path
    files.append({"path": path, "v2_sha256": before_pin, "v3_sha256": after_pin, "whole_module_AST_exact_after_only_declared_changes": True})
    trees[path] = after

producer = trees["src/trader/admin/vault/filevault.py"]
tests = trees["tests/unit/vault/test_file_vault_io.py"]
assert imports_from(producer, "seal_index_file") == ["trader.admin.vault.fileformat"]
assert imports_from(tests, "seal_index_file") == ["trader.admin.vault.fileformat"]
test = next(n for n in tests.body if isinstance(n, ast.FunctionDef) and n.name == "test_rotation_authenticates_its_complete_next_key_candidate_before_publication")
calls = [dump(n) for n in ast.walk(test) if isinstance(n, ast.Call)]
assert dump(ast.parse('monkeypatch.setattr(owner, "seal_index_file", substitute)', mode="eval").body) in calls
assert dump(ast.parse('monkeypatch.setattr(owner, "_publish", forbidden)', mode="eval").body) in calls
assert dump(ast.parse('pytest.fail("unauthenticated rotation candidate reached publication")', mode="eval").body) in calls
v2_assertions = [dump(n) for n in ast.walk(parsed(V2, "tests/unit/vault/test_file_vault_io.py")) if isinstance(n, ast.Assert)]
v3_assertions = [dump(n) for n in ast.walk(tests) if isinstance(n, ast.Assert)]
assert v2_assertions == v3_assertions
receipt = {
    "status": "INDEPENDENT_V3_TYPE_ONLY_SOURCE_REVIEW_CLOSED",
    "issues": [],
    "source_ready": {"path": str(ready), "sha256": READY_PIN},
    "patch": {"path": str(patch), "sha256": PATCH_PIN},
    "previous_peer_review": {"path": str(V2 / "proof/kr4-independent-review.json"), "sha256": sha(V2 / "proof/kr4-independent-review.json")},
    "files": files,
    "exact_AST_delta": changes,
    "callable_identity_source_proof": "Both owner and test import seal_index_file without an alias from trader.admin.vault.fileformat. The test saves that original native function before replacing only the owner's binding with substitute. Both fault variants still reach the same original sealer, while owner publication is still intercepted by pytest.fail.",
    "assertions_AST_exact": True,
    "security_and_behavior": "Removing the redundant casts changes neither return value nor construction/cleanup. The test original-binding correction leaves candidate authentication, forbidden-publication control, all numeric/byte assertions, fixture provisioning and the other V2 security fixes unchanged.",
    "actions": {"product_imports": 0, "tests": 0, "mypy": 0, "native": 0, "source_edits": 0, "Git_docs": 0},
    "limits": "Source-only delta review. ROOT owns actual-worktree typecheck/native adoption; no new functional or full-L6 acceptance is claimed. Errors/states retain V2 pins per declared two-file overlay and are not recopied or re-reviewed here.",
}
out = V3 / "proof/kr4-independent-review.json"
out.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"status": receipt["status"], "path": str(out), "sha256": sha(out), "files": len(files), "exact_AST_changes": len(changes), "issues": []}, indent=2))
