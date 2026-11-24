"""Apply only the released literal tripwire patch and prove its exact inverse."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "adoption"
OUT.mkdir(exist_ok=False)
PATH = "tests/architecture/test_tripwires.py"
CLAIM = "18a31b5fa9c1d6806541859f403e1e45808ecb55"

def git(*args, environment=None):
    run = subprocess.run(["git", "-C", str(REPO), *args], env=environment, capture_output=True, check=True)
    return run.stdout

if git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain", "-z"):
    raise RuntimeError("Preserve current changes: expected the exact clean claimed source")
before = (ROOT / "before" / PATH).read_bytes()
if (REPO / PATH).read_bytes() != before:
    raise RuntimeError("Source moved since bounded release preparation")
scope_name = "tests/architecture/rules/scope_portal.py"
scope_before = (ROOT / "before" / scope_name).read_bytes()
if (REPO / scope_name).read_bytes() != scope_before:
    raise RuntimeError("The unleased scope_portal source changed")
patch = CANON / ".cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.patch"
if hashlib.sha256(patch.read_bytes()).hexdigest() != "f911325c72fa4e41f6b040875c8ee2d5cff3eae8f1d30f2c1ec3934bc7bedc51":
    raise RuntimeError("Expected the exact full released patch")

# A new private index provides a real Git apply/inverse proof without modifying the
# shared index or another owner's paths. No physical source is changed until it passes.
index = OUT / "owned-inverse.index"
if index.exists() or not index.resolve().is_relative_to(ROOT.resolve()):
    raise RuntimeError("Expected a new explicitly owned temporary index")
environment = dict(os.environ)
environment["GIT_INDEX_FILE"] = str(index)
git("read-tree", CLAIM, environment=environment)
before_oid = git("rev-parse", CLAIM + ":" + PATH).decode().strip()
git("apply", "--cached", "--check", "--whitespace=error-all", str(patch), environment=environment)
git("apply", "--cached", "--whitespace=error-all", str(patch), environment=environment)
index_after = git("rev-parse", ":" + PATH, environment=environment).decode().strip()
git("apply", "--cached", "--reverse", "--whitespace=error-all", str(patch), environment=environment)
index_inverse = git("rev-parse", ":" + PATH, environment=environment).decode().strip()
if before_oid != index_inverse:
    raise RuntimeError("Literal patch inverse did not recover the original Git blob")
git("apply", "--check", "--whitespace=error-all", str(patch))
git("apply", "--whitespace=error-all", str(patch))
after = (REPO / PATH).read_bytes()
expected = (CANON / ".cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.py").read_bytes()
if after != expected or hashlib.sha256(after).hexdigest() != "216b15128e91234527aa647f1a8b9bcefbeda4a4d4ad8ea8352ae414c34163f0":
    raise RuntimeError("Preserve applied source: actual bytes differ from the released packet")
git("apply", "--reverse", "--check", "--whitespace=error-all", str(patch))
if git("hash-object", str(REPO / PATH)).decode().strip() != index_after:
    raise RuntimeError("Physical source differs from the literal Git patch result")
if (REPO / scope_name).read_bytes() != scope_before:
    raise RuntimeError("Unleased scope_portal changed during adoption")

def declarations(raw):
    source = raw.decode("utf-8")
    lines = source.splitlines(keepends=True)
    return {
        node.name: {
            "ast": ast.dump(node, include_attributes=False),
            "source": "".join(lines[min([node.lineno, *(row.lineno for row in getattr(node, 'decorator_list', []))]) - 1:node.end_lineno]),
        }
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }

old = declarations(before)
new = declarations(after)
changed = sorted(name for name in old if old[name]["ast"] != new.get(name, {}).get("ast"))
allowed = {"_assert_portal_app_factory_context", "_assert_portal_core_bindings", "_assert_portal_core_exchange", "_assert_portal_core_network_context", "_assert_portal_market_stream", "test_portal_app_framework_imports_cannot_admit_a_changed_context", "test_portal_core_network_grants_are_exact_live_and_context_bounded"}
if set(changed) != allowed or set(old) - set(new):
    raise RuntimeError("Preserve source: delta escaped the released seven Portal declarations")
held = [name for name in old if name not in allowed]
if any(old[name]["source"] != new[name]["source"] for name in held):
    raise RuntimeError("A held declaration changed physical bytes")
proof = {
    "status": "EXACT_RELEASED_TEST_PATCH_ADOPTED_STATIC_PENDING_RUNTIME_UNRUN",
    "claim_head": CLAIM,
    "before_sha256": hashlib.sha256(before).hexdigest(),
    "after_sha256": hashlib.sha256(after).hexdigest(),
    "before_git_blob": before_oid,
    "after_git_blob": index_after,
    "inverse_git_blob": index_inverse,
    "inverse_recovered_original": before_oid == index_inverse,
    "held_declarations_byte_exact": len(held),
    "modified_declarations": changed,
    "added_declarations": sorted(set(new) - set(old)),
    "removed_declarations": [],
    "scope_portal_byte_held_sha256": hashlib.sha256(scope_before).hexdigest(),
    "other_tracked_paths_changed": git("diff", "--name-only").decode().splitlines(),
    "p5_preexisting_prefix_divergence": "Six already divergent declarations recorded in preflight/proof.json are byte-held by this delta; final ordinary source union must preserve current P5 counterparts.",
    "runtime_runs": 0,
}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(OUT / "after-test_tripwires.py").write_bytes(after)
(OUT / "adopted.patch").write_bytes(patch.read_bytes())
print(json.dumps(proof))
