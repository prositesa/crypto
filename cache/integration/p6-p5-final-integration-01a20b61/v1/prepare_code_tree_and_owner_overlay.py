"""Create isolated Git object/cache proposals, never a ref or actual source write."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
OLD = REPO / ".cache/integration/p6-current-eleven-assembly-01a20b61/combined-v1"
INIT = json.loads((AREA / "INITIAL-MERGE.json").read_text())
ROOT, P5, RAW = (INIT[k] for k in ("root_head", "p5_head", "tentative_tree"))
ENV = dict(os.environ, GIT_OBJECT_DIRECTORY=str(AREA / "objects"),
           GIT_ALTERNATE_OBJECT_DIRECTORIES=str(REPO / ".git/objects"),
           GIT_INDEX_FILE=str(AREA / "cache-only.index"), GIT_OPTIONAL_LOCKS="0")


def git(*args: str, data: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    r = subprocess.run(["git", *args], cwd=REPO, env=ENV, input=data, capture_output=True)
    if check and r.returncode:
        raise RuntimeError((args, r.returncode, r.stderr.decode(errors="replace")))
    return r


def read(tree: str, path: str) -> bytes | None:
    r = git("show", f"{tree}:{path}", check=False)
    return r.stdout if r.returncode == 0 else None


def sha(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def jsonout(name: str, value: object) -> None:
    (AREA / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def store(tree: str, replacements: dict[str, bytes]) -> str:
    git("read-tree", tree)
    rows = []
    for path, content in replacements.items():
        blob = git("hash-object", "-w", "--stdin", data=content).stdout.decode().strip()
        mode_info = git("ls-tree", tree, "--", path).stdout.decode().strip()
        mode = mode_info.split()[0] if mode_info else "100644"
        rows.append(f"{mode} {blob}\t{path}\n")
    git("update-index", "--index-info", data="".join(rows).encode())
    return git("write-tree").stdout.decode().strip()


admin = REPO / ".cache/integration/p6-p5-final-integration-01a20b61/admin-resolution-v1/source/tests/unit/service/test_admin_composition.py"
paths = ("src/trader/sys/service/server.py", "tests/unit/service/test_server.py", "tests/unit/service/test_admin_composition.py")
resolved = {p: (admin if p.endswith("test_admin_composition.py") else AREA / "resolution" / p).read_bytes() for p in paths}
for path, data in resolved.items():
    ast.parse(data)
    assert not any(line.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for line in data.splitlines())
CODE = store(RAW, resolved)
code_patch = git("diff", "--binary", "--full-index", ROOT, CODE, "--", ".", ":(exclude)docs/**").stdout
(AREA / "INTEGRATED-CODE-ONLY.patch").write_bytes(code_patch)
changes = git("diff", "--name-only", ROOT, CODE, "--", ".", ":(exclude)docs/**").stdout.decode().splitlines()
inventory = []
for path in changes:
    current, p5, candidate = (read(t, path) for t in (ROOT, P5, CODE))
    if path.endswith(".py") and candidate is not None:
        ast.parse(candidate)
    inventory.append({"path": path, "root_sha256": sha(current), "p5_sha256": sha(p5),
                      "candidate_sha256": sha(candidate), "candidate_equal_P5": candidate == p5,
                      "candidate_equal_Root": candidate == current})

jsonout("SOURCE-RESOLVED-TREE.json", {
    "status": "CACHE_CODE_RESOLVED_ONLY_DOCS4_STILL_UNRESOLVED_NO_ACTUAL_MERGE",
    "root_head": ROOT, "p5_head": P5, "raw_ordinary_tree": RAW, "code_resolved_tree": CODE,
    "code_resolution_paths": list(paths), "unresolved_docs": [p for p in INIT["conflict_stages"] if p.startswith("docs/")],
    "changed_code_fromRoot": inventory, "code_patch_sha256": sha(code_patch),
    "Git_object_store": "isolatedCACHE", "refs_sharedindex_WT_source_runtime_review_grants": False,
})

# The protected eleven remain a separate proposal. Three-way port only the already
# frozen after-before hunks onto the current candidate; no whole older file copy.
manifest = json.loads((OLD / "MANIFEST.json").read_text(encoding="utf-8-sig"))
assert sha((OLD / "MANIFEST.json").read_bytes()) == "c2243368da32029245508daa48a05ccb734daac93bad98e68b7410f62dcce0e3"
rows = []
overlay: dict[str, bytes] = {}
overlay_dir = AREA / "UNADOPTED-owner11"
for path in manifest["exact11_paths"]:
    old_before = (OLD / "before" / path)
    old_after = (OLD / "tree" / path).read_bytes()
    assert sha(old_after) == manifest["files"][path]["after_sha256"]
    current = read(CODE, path)
    workspace = overlay_dir / "merge-inputs" / path
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "current").write_bytes(current or b"")
    (workspace / "old-before").write_bytes(old_before.read_bytes() if old_before.exists() else b"")
    (workspace / "old-after").write_bytes(old_after)
    if not old_before.exists():
        assert current is None or current == old_after, f"add/add context needs owner decision: {path}"
        merged, rc = old_after, 0
    else:
        assert sha(old_before.read_bytes()) == manifest["files"][path]["before_sha256"]
        result = git("merge-file", "-p", "-L", "CURRENT-INTEGRATED", "-L", "FROZEN-PROPOSAL-BASE", "-L", "UNADOPTED-FROZEN-OWNER-PROPOSAL", str(workspace / "current"), str(workspace / "old-before"), str(workspace / "old-after"), check=False)
        # merge-file returns the number of conflicts (up to 127), not boolean1.
        assert 0 <= result.returncode <= 127, (path, result.returncode, result.stderr)
        merged, rc = result.stdout, result.returncode
    target = overlay_dir / ("source" if rc == 0 else "CONFLICT-REQUIRES-OWNER") / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(merged)
    if rc == 0 and path.endswith(".py"):
        ast.parse(merged)
    if rc == 0:
        overlay[path] = merged
    patch = "".join(difflib.unified_diff((current or b"").decode().splitlines(keepends=True), merged.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path)).encode()
    diff_path = overlay_dir / "diffs" / (path.replace("/", "__") + ".patch")
    diff_path.parent.mkdir(parents=True, exist_ok=True)
    diff_path.write_bytes(patch)
    rows.append({"path": path, "original_before_sha256": manifest["files"][path]["before_sha256"],
                 "frozen_after_sha256": sha(old_after), "current_candidate_sha256": sha(current),
                 "proposed_current_sha256": sha(merged), "three_way_conflicts": rc,
                 "already_exact_frozen_proposal": current == old_after,
                 "candidate_new_proposal_changes": merged != current,
                 "AST": "GREEN" if rc == 0 and path.endswith(".py") else "NOT_CHECKED_CONFLICT" if rc else "UTF8",
                 "lease": "NONE; cache proposal only; no source adoption"})
jsonout("UNADOPTED-OWNER11-APPLICABILITY.json", {
    "status": "CURRENT_CONTEXT_CACHE_PROPOSAL_ONLY_NO_OWNER_LEASE_OR_ADOPTION",
    "root_head": ROOT, "p5_head": P5, "context_tree": CODE,
    "frozen_manifest_sha256": sha((OLD / "MANIFEST.json").read_bytes()),
    "files": rows, "conflicts": [r["path"] for r in rows if r["three_way_conflicts"]],
    "all_original_history_preserved": True,
    "runtime_static_type_review_qualifying_NATIVE_acceptance": "UNRUN",
})
if not any(r["three_way_conflicts"] for r in rows):
    overlay_tree = store(CODE, overlay)
    patch = git("diff", "--binary", "--full-index", CODE, overlay_tree).stdout
    (overlay_dir / "CURRENT-OWNER11-UNADOPTED.patch").write_bytes(patch)
    jsonout("UNADOPTED-OWNER11-TREE.json", {"context_tree": CODE, "UNADOPTED_owner_overlay_tree": overlay_tree,
                                         "patch_sha256": sha(patch), "lease_adoption_source0_or_runtime": False})
print(json.dumps({"code_resolved_tree": CODE, "code_changed_fromRoot": len(changes),
                  "UNADOPTED11_clean_ports": sum(r["three_way_conflicts"] == 0 for r in rows),
                  "owner11_conflicts": [r["path"] for r in rows if r["three_way_conflicts"]]}))
