"""Adopt the released six-file palette delta and prove its real Git inverse."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
PROPOSAL = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
HEAD = "642ebe55f0d17d7c0efd799723084f31f90d700b"
OUT = ROOT / "applied"
OUT.mkdir(exist_ok=False)
BASE_ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args, env=BASE_ENV, input_data=None):
    return subprocess.run(["git", "-C", str(REPO), *args], env=env, input=input_data, capture_output=True, check=True).stdout


claim_raw = (ROOT / "claim-inputs.json").read_bytes()
manifest_raw = (PROPOSAL / "MANIFEST.json").read_bytes()
patch = PROPOSAL / "theme-continuity.patch"
if sha(claim_raw) != "b6984ae5831419fdcd23fc5eda12d007e7f4bd4b824885c1644c95e2c4f32491":
    raise RuntimeError("Preserve changed owner claim input")
if sha(manifest_raw) != "024feef06b8577c11d9615593d40e8ae21feb24108cee03c96f668ab09d5494b" or sha(patch.read_bytes()) != "60f93ccda653a7553762f593717296bc84ab7d7be175eb372f4c208852571bb0":
    raise RuntimeError("Preserve immutable proposal-v2 packet")
claim = json.loads(claim_raw)
manifest = json.loads(manifest_raw)
names = [row["path"] for row in manifest["files"]]
if git("rev-parse", "HEAD").decode().strip() != HEAD:
    raise RuntimeError("Expected the explicitly committed current source claim")
if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Preserve existing tracked changes before exact adoption")
claimed_names = {row["path"] for row in claim["files"]}
if set(names) != claimed_names or len(names) != 6:
    raise RuntimeError("Source delta escaped the six claimed paths")
before = {}
for row in manifest["files"]:
    name = row["path"]
    raw = (REPO / name).read_bytes()
    original_claim = next(item for item in claim["files"] if item["path"] == name)
    if sha(raw) != row["before_sha256"] or sha(raw) != original_claim["sha256"]:
        raise RuntimeError("A fresh source preimage differs; do not copy stale source: " + name)
    before[name] = raw
    saved = OUT / "before" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)

held_names = (
    "src/trader_dash/static/app.js",
    "tests/architecture/test_tripwires.py",
    "tests/architecture/rules/scope_portal.py",
    "src/trader_dash/server.py",
    "docs/HANDOFF.md",
    "docs/spec/mistakes-ledger.md",
)
held = {name: (REPO / name).read_bytes() for name in held_names}
if sha(held["tests/architecture/test_tripwires.py"]) != "34fe8dc9723561a4dc82bda6bcda17a068fb69ce5d54ecfb13480d8f9527ca70":
    raise RuntimeError("Current tripwire guard moved; old proposal held hash is intentionally superseded")
if sha(held["tests/architecture/rules/scope_portal.py"]) != "415a6806171582cdbacc8424472128ed146f34d0b3bcee918b315d2056d14616":
    raise RuntimeError("Current scope guard moved")

private_index = OUT / "owned-inverse.index"
if private_index.exists() or not private_index.resolve().is_relative_to(ROOT.resolve()):
    raise RuntimeError("Expected a new explicitly owned private proof index")
proof_env = dict(BASE_ENV, GIT_INDEX_FILE=str(private_index))
git("read-tree", HEAD, env=proof_env)
before_blobs = {name: git("rev-parse", HEAD + ":" + name).decode().strip() for name in names}
git("apply", "--cached", "--check", "--whitespace=error-all", str(patch), env=proof_env)
git("apply", "--cached", "--whitespace=error-all", str(patch), env=proof_env)
after_blobs = {name: git("rev-parse", ":" + name, env=proof_env).decode().strip() for name in names}
git("apply", "--cached", "--reverse", "--whitespace=error-all", str(patch), env=proof_env)
inverse_blobs = {name: git("rev-parse", ":" + name, env=proof_env).decode().strip() for name in names}
if inverse_blobs != before_blobs:
    raise RuntimeError("Literal six-file patch did not recover original source blobs")
git("diff", "--cached", "--exit-code", HEAD, env=proof_env)
check = git("apply", "--check", "--whitespace=error-all", str(patch))
(OUT / "apply-check.stdout.txt").write_bytes(check)
git("apply", "--whitespace=error-all", str(patch))
files = []
after = {}
for row in manifest["files"]:
    name = row["path"]
    raw = (REPO / name).read_bytes()
    if sha(raw) != row["after_sha256"] or raw != (PROPOSAL / "prepared" / name).read_bytes():
        raise RuntimeError("Preserve actual applied source; it differs from the exact patch result: " + name)
    if git("hash-object", "--stdin", input_data=raw).decode().strip() != after_blobs[name]:
        raise RuntimeError("Physical source differs from the literal private-index result")
    after[name] = raw
    saved = OUT / "after" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    files.append({"path": name, "before_sha256": sha(before[name]), "after_sha256": sha(raw), "before_blob": before_blobs[name], "after_blob": after_blobs[name], "inverse_blob": inverse_blobs[name], "inverse_exact": before_blobs[name] == inverse_blobs[name]})
git("apply", "--reverse", "--check", "--whitespace=error-all", str(patch))
for name, raw in held.items():
    if (REPO / name).read_bytes() != raw:
        raise RuntimeError("A held current source or parent-owned document changed: " + name)
changed = git("diff", "--name-only").decode().splitlines()
if set(changed) != set(names):
    raise RuntimeError("Tracked changes escaped the six owned paths")
css = "src/trader_dash/static/app.css"
marker = b"/* The early read-only Trade workspace, with all fonts and graphics kept local. */"
old_prefix = before[css].split(marker, 1)[0]
new_prefix = after[css].split(marker, 1)[0]
if old_prefix != new_prefix:
    raise RuntimeError("Original root themes or earlier approved design changed")
html = "src/trader_dash/static/index.html"
old_css_sha = sha(before[css]).encode()
new_css_sha = sha(after[css]).encode()
if after[html].replace(new_css_sha, old_css_sha, 1) != before[html]:
    raise RuntimeError("Shell changed beyond its required CSS content-hash href")
proof = {
    "status": "EXACT_SIX_FILE_SOURCE_ADOPTED_STATIC_PENDING_RUNTIME_UNRUN",
    "claim_head": HEAD,
    "claim_inputs_sha256": sha(claim_raw),
    "proposal_manifest_sha256": sha(manifest_raw),
    "patch_sha256": sha(patch.read_bytes()),
    "files": files,
    "all_private_index_inverse_exact": inverse_blobs == before_blobs,
    "current_held_sources": {name: sha(raw) for name, raw in held.items()},
    "current_tripwire_old_proposal_hash_superseded": "Old proposal held adb2dbea intentionally replaced by the current proven34fe8dc9 before this theme delta; current34fe bytes stayed unchanged.",
    "css_prefix_byte_held_sha256": sha(old_prefix),
    "html_controls_and_dom_byte_held_except_required_css_href": True,
    "javascript_byte_held": True,
    "hash_metadata_and_catalog": "Actual CSS, shell and provenance bytes/hash/size plus exact routes changed together; original proposal pin graph retained byte-exact.",
    "tracked_paths_changed": changed,
    "parent_documents_or_commit_written": False,
    "product_tests_run": 0,
    "native_jobs": 0,
    "sync": "Parent-owned start normalSync11023 invoked after committed claim and before edits; parent handles final sync after source/static custody return.",
}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
