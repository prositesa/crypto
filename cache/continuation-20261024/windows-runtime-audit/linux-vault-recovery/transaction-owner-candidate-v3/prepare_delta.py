"""Exact two-file source-only corrections from ROOT's actual WT type diagnostics."""

import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
V2 = HERE.parent / "transaction-owner-candidate-v2"
FILES = {
    "src/trader/admin/vault/filevault.py": "f63c0ef039e1dce8672eb0dca763001f895fef64b51d14a410ea94c1c61cf2ff",
    "tests/unit/vault/test_file_vault_io.py": "4373ab4ee8e2ebed6e4ef961241114d91d04991302506d3cbab6980bc14d855f",
}
proof = HERE / "proof"
proof.mkdir(exist_ok=True)
patch = []
records = []


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class DeclaredNormalization(ast.NodeTransformer):
    def __init__(self, production: bool) -> None:
        self.production = production
        self.matches = 0

    def visit_Return(self, node: ast.Return) -> ast.AST:
        value = node.value
        if self.production and isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "cast" and len(value.args) == 2 and not value.keywords and isinstance(value.args[0], ast.Constant) and value.args[0].value == "Self" and isinstance(value.args[1], ast.Name) and value.args[1].id == "vault":
            self.matches += 1
            node.value = value.args[1]
        return self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        value = node.value
        if not self.production and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "original" and isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) and value.value.id == "owner" and value.attr == "seal_index_file":
            self.matches += 1
            node.value = ast.Name(id="seal_index_file", ctx=ast.Load())
        return self.generic_visit(node)


for relative, expected in FILES.items():
    original = (V2 / "source" / relative).read_bytes()
    assert sha(original) == expected
    before = original.decode("utf-8")
    if relative.startswith("src/"):
        assert before.count('return cast("Self", vault)') == 2
        after = before.replace('return cast("Self", vault)', "return vault")
        count = 2
    else:
        assert before.count("original = owner.seal_index_file") == 1
        after = before.replace("original = owner.seal_index_file", "original = seal_index_file")
        count = 1
    file = HERE / "source" / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", relative, "-"], input=after.encode(), capture_output=True, cwd=ROOT, check=False)
    (proof / f"{file.stem}-format.stderr").write_bytes(result.stderr)
    assert result.returncode == 0
    assert result.stdout.decode() == after, "No additional formatting changes permitted"
    file.write_bytes(result.stdout)
    lint = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", relative, "-"], input=file.read_bytes(), capture_output=True, cwd=ROOT, check=False)
    (proof / f"{file.stem}-lint.stdout").write_bytes(lint.stdout)
    (proof / f"{file.stem}-lint.stderr").write_bytes(lint.stderr)
    assert lint.returncode == 0
    old_tree, new_tree = ast.parse(original), ast.parse(file.read_bytes())
    normalizer = DeclaredNormalization(relative.startswith("src/"))
    normalized = normalizer.visit(copy.deepcopy(old_tree))
    assert normalizer.matches == count
    assert ast.dump(normalized, include_attributes=False) == ast.dump(new_tree, include_attributes=False)
    compile(new_tree, relative, "exec")
    patch.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="v2/" + relative, tofile="v3/" + relative))
    records.append({"path": relative, "v2_sha256": expected, "sha256": sha(file.read_bytes()), "bytes": len(file.read_bytes()), "declared_AST_changes": count, "all_other_AST_exact": True, "ruff_check": "PASS", "ruff_format": "PASS", "ast_compile_only": "PASS"})

# The test now holds the already-imported original facade function, while the
# producer alias remains the monkeypatch target. Both imports name the same
# exact native module+symbol; no new monkeypatch or callable is introduced.
for relative in FILES:
    tree = ast.parse((HERE / "source" / relative).read_bytes())
    assert any(isinstance(node, ast.ImportFrom) and node.module == "trader.admin.vault.fileformat" and any(alias.name == "seal_index_file" and alias.asname is None for alias in node.names) for node in tree.body)
patch_bytes = "".join(patch).encode()
(proof / "v2-to-v3.patch").write_bytes(patch_bytes)
receipt = {
    "status": "FROZEN_TWO_FILE_TYPE_ONLY_DELTA_PEER_PENDING",
    "candidate_root": str(HERE / "source"),
    "v2_source_ready_sha256": "e4567a8e891632722228958eb5ece5255fa0b7b8e2d87c454c79f9bebd9a454b",
    "ROOT_actual_WT_diagnostics": {"source": "2e89d041", "raw_sha256": "430e65bb4934eaaba40bac25648bcf8d2d061d9a7e553f795c381b2a3bb2432b", "new_errors": 3, "console78_79": "Separate existing baseline, not modified here"},
    "files": records,
    "patch_sha256": sha(patch_bytes),
    "semantics": "Only remove2 redundant cast(Self,vault) wrappers; bind existing imported native seal_index_file in test instead of non-exported owner alias. Keep monkeypatch(owner,seal_index_file) exact. Construction/results/cleanup/assertions/fixtures unchanged.",
    "unchanged_other_two": {"errors.py": "86d558afded7f668ec0f49d782692fe92404e755a27187b89aae5d03a96a09fa", "test_vault_states.py": "624fa8d69796017fbbf0265f0f629d740ca33ed42b06f182c27371d2e0fb24eb"},
    "actions": {"product_imports": 0, "tests_native_mypy_mirror": 0, "tracked_Git_docs": 0},
    "functional_recheck": "No execution claimed; pure cast wrappers and equivalent original callable binding do not change functional bodies. ROOT actualWT typecheck and native adoption remain pending.",
}
(proof / "source-ready.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(proof / "source-ready.json"), "sha256": sha((proof / "source-ready.json").read_bytes()), "files": records}))
