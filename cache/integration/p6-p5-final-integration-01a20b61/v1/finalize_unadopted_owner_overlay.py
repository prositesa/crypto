"""Finish current-context owner-only proposal, preserving P5's existing key fix."""
from __future__ import annotations

import ast
from collections import Counter
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
OWNER = AREA / "UNADOPTED-owner11"
OLD = REPO / ".cache/integration/p6-current-eleven-assembly-01a20b61/combined-v1"
INFO = json.loads((AREA / "UNADOPTED-OWNER11-APPLICABILITY.json").read_text())
CODE = INFO["context_tree"]
ENV = dict(os.environ, GIT_OBJECT_DIRECTORY=str(AREA / "objects"),
           GIT_ALTERNATE_OBJECT_DIRECTORIES=str(REPO / ".git/objects"),
           GIT_INDEX_FILE=str(AREA / "owner-only.index"), GIT_OPTIONAL_LOCKS="0")


def git(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=REPO, env=ENV, input=data, capture_output=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fn(b: bytes, name: str) -> ast.FunctionDef:
    return next(n for n in ast.parse(b).body if isinstance(n, ast.FunctionDef) and n.name == name)


def replace_fn(b: bytes, name: str, source: bytes) -> bytes:
    original, selected = fn(b, name), fn(source, name)
    lines, source_lines = b.decode().splitlines(keepends=True), source.decode().splitlines(keepends=True)
    assert original.end_lineno is not None and selected.end_lineno is not None
    lines[original.lineno - 1:original.end_lineno] = source_lines[selected.lineno - 1:selected.end_lineno]
    return "".join(lines).encode()


path = "src/trader/sys/service/paper_protection_source.py"
conflict = (OWNER / "CONFLICT-REQUIRES-OWNER" / path).read_bytes()
start = b"<<<<<<< CURRENT-INTEGRATED\n=======\n"
end = b">>>>>>> UNADOPTED-FROZEN-OWNER-PROPOSAL\n"
block = start + b'    original = canonical_bytes(request.model_dump(mode="json"))\n' + end
assert conflict.count(block) == 2
resolved = conflict.replace(block, b"")
assert b"<<<<<<<" not in resolved
current = (OWNER / "merge-inputs" / path / "current").read_bytes()
projection_proof = []
for name in ("protection_algo_data", "protection_order_data"):
    before, after = fn(current, name), fn(resolved, name)
    assert ast.dump(before) == ast.dump(after)
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "dict" for n in ast.walk(after))
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "model_dump" for n in ast.walk(after))
    projection_proof.append({"name": name, "current_P5_function_AST_exact": True,
                             "shallow_dict_request_held": True, "old_unused_original_not_reintroduced": True})
out = OWNER / "source" / path
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(resolved)
ast.parse(resolved)

rows = []
replacements = {}
shared_satisfied_hunks = []
for item in INFO["files"]:
    path = item["path"]
    data = (OWNER / "source" / path).read_bytes()
    current = (OWNER / "merge-inputs" / path / "current").read_bytes()
    old_before_path = OLD / "before" / path
    before, after = old_before_path.read_bytes() if old_before_path.exists() else b"", (OLD / "tree" / path).read_bytes()
    if path == "src/trader/risk/native_paper.py":
        # Both latest P5 and the frozen HYG proposal already added Mapping.
        # A reverse three-way merge must preserve that shared existing import.
        old_import = b"    from collections.abc import Awaitable, Callable\n"
        shared_import = b"    from collections.abc import Awaitable, Callable, Mapping\n"
        assert before.count(old_import) == 1 and current.count(shared_import) == 1 and after.count(shared_import) == 1
        before = before.replace(old_import, shared_import)
        shared_satisfied_hunks.append({"path": path, "hunk": "TYPE_CHECKING Mapping import", "already_currentP5_and_frozen_after": True})
    # Current P5 already supersedes the two old projection hunks. The effective
    # frozen proposal therefore contains HYG-only changes in these functions.
    if path.endswith("paper_protection_source.py"):
        for name in ("protection_algo_data", "protection_order_data"):
            before = replace_fn(before, name, current)
            after = replace_fn(after, name, current)
    inverse_dir = OWNER / "inverse" / path
    inverse_dir.mkdir(parents=True, exist_ok=True)
    for name, content in (("current-overlay", data), ("effective-frozen-before", before), ("effective-frozen-after", after)):
        (inverse_dir / name).write_bytes(content)
    if old_before_path.exists():
        result = git("merge-file", "-p", str(inverse_dir / "current-overlay"), str(inverse_dir / "effective-frozen-after"), str(inverse_dir / "effective-frozen-before"))
        assert result.returncode == 0 and result.stdout == current, (path, "inverse must exactly recover latest candidate", result.returncode)
        inverse = {"exit": 0, "byte_exact_current_candidate": True, "sha256": sha(result.stdout)}
        (inverse_dir / "recovered-current").write_bytes(result.stdout)
    else:
        assert not current
        inverse = {"new_file_not_in_candidate": True}
    if path.endswith(".py"):
        ast.parse(data)
    patch = "".join(difflib.unified_diff(current.decode().splitlines(keepends=True), data.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path)).encode()
    (OWNER / "diffs" / (path.replace("/", "__") + ".resolved.patch")).write_bytes(patch)
    replacements[path] = data
    rows.append({"path": path, "current_candidate_sha256": sha(current) if current else None,
                 "proposed_sha256": sha(data), "inverse": inverse,
                 "status": "UNADOPTED_OWNER_PROPOSAL_ONLY", "AST": "GREEN" if path.endswith(".py") else "UTF8"})

r = git("read-tree", CODE)
assert r.returncode == 0, r.stderr
index_rows = []
for path, data in replacements.items():
    r = git("hash-object", "-w", "--stdin", data=data)
    assert r.returncode == 0
    oid = r.stdout.decode().strip()
    index_rows.append(f"100644 {oid}\t{path}\n")
r = git("update-index", "--index-info", data="".join(index_rows).encode())
assert r.returncode == 0, r.stderr
r = git("write-tree")
assert r.returncode == 0
tree = r.stdout.decode().strip()
patch = git("diff", "--binary", "--full-index", CODE, tree).stdout
(OWNER / "CURRENT-OWNER11-UNADOPTED.patch").write_bytes(patch)
proof = {"status": "UNADOPTED_CACHE_CURRENT_CONTEXT11_READY_NOT_A_SOURCE_LEASE",
         "root_head": INFO["root_head"], "p5_head": INFO["p5_head"],
         "code_context_tree": CODE, "separate_UNADOPTED_owner_overlay_tree": tree,
         "files": rows, "projection_already_satisfied_in_currentP5": projection_proof,
         "shared_already_satisfied_hunks": shared_satisfied_hunks,
         "patch_sha256": sha(patch), "all10_existing_file_inverses_exact": True,
         "root_frozen_originals_preserved": True,
         "tracked_source_refs_WT_or_owner_grant": False,
         "runtime_Mypy_review_source0_qualifying_native_phase": "UNRUN"}
(AREA / "UNADOPTED-OWNER11-CURRENT-CONTEXT.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"UNADOPTED_tree": tree, "patch_sha256": sha(patch), "existing_file_inverses": len(rows) - 1, "projection_hunks": "ALREADY_SATISFIED_IN_P5; not reintroduced"}))
