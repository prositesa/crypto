"""Retire only the two released, source-pinned Windows static contexts; preserve their untracked helper."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO").resolve(strict=True)
PARENT = CANON / ".cache/integration/frozen"
OUT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/static-context-cleanup-v1"
if OUT.exists():
    raise RuntimeError("Preserve prior static cleanup")
env = dict(os.environ)
env["GIT_OPTIONAL_LOCKS"] = "0"
targets = [("PREP-P6-CORETRADE-C46", "c46a6450e619cc48512f174d34df0f4f75681e34", {}), ("PREP-P6-CORETRADE-16732", "16732e66448214042d1fd4c8aad155b402985760", {"src/trader_domain/trade_page_budget.py": "aa834852e913ed3331323ba461329074aa2a405526580a07c4ac11aac9324a71"})]


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env).stdout


registered = [Path(line[9:]).resolve() for line in git(CANON, "worktree", "list", "--porcelain").decode().splitlines() if line.startswith("worktree ")]
rows = []
saved = {}
for leaf, head, owned in targets:
    target = PARENT / leaf
    if target.is_symlink() or target.is_junction() or target.resolve(strict=True) != target or target.parent.resolve() != PARENT.resolve():
        raise RuntimeError("Static target escaped its explicit owned parent")
    if Path(git(target, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve() != (CANON / ".git").resolve() or git(target, "rev-parse", "HEAD").decode().strip() != head or git(target, "rev-parse", "--abbrev-ref", "HEAD").strip() != b"HEAD":
        raise RuntimeError("Actual static source identity moved")
    if git(target, "diff", "--name-only") or git(target, "diff", "--cached", "--name-only"):
        raise RuntimeError("Preserve modified source")
    untracked = set(git(target, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if untracked != set(owned):
        raise RuntimeError("Preserve unrecognized untracked static work")
    gitdir = Path(git(target, "rev-parse", "--absolute-git-dir").decode().strip())
    markers = gitdir / "receipt-runs"
    if (gitdir / "locked").exists() or (markers.exists() and any(markers.iterdir())):
        raise RuntimeError("Actual source lock/run marker remains")
    if any(other != target and target in other.parents for other in registered) or any(item.parent != target for item in target.rglob(".git")):
        raise RuntimeError("Nested Git work must retain its ancestor")
    for name, digest in owned.items():
        path = target / name
        if path.is_symlink() or path.is_junction() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError("Untracked helper moved")
        saved[leaf + "/" + name] = path.read_bytes()
    rows.append({"path": str(target), "head": head, "owned_untracked": owned, "removed": False})
OUT.mkdir()
archive_path = OUT / "owned-untracked-helper.zip"
with zipfile.ZipFile(archive_path, "x", zipfile.ZIP_DEFLATED) as archive:
    for name, content in saved.items():
        archive.writestr(name, content)
with zipfile.ZipFile(archive_path) as archive:
    if archive.testzip() is not None or set(archive.namelist()) != set(saved) or any(archive.read(name) != content for name, content in saved.items()):
        raise RuntimeError("Owned helper archive is not byte-exact")
proof = {"status": "OWNED_STATIC_CONTEXTS_ARCHIVED_PRE_REMOVE", "product_tests_run": False, "source_refs_preserved": True, "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(), "targets": rows}
(OUT / "before.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
for row in rows:
    target = Path(row["path"])
    for name, digest in row["owned_untracked"].items():
        path = target / name
        if not path.resolve(strict=True).is_relative_to(target) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError("Owned leaf changed before its deletion")
        path.unlink()
    git(CANON, "worktree", "remove", str(target))
    if target.exists():
        raise RuntimeError("Static context removal unproven")
    row["removed"] = True
proof["status"] = "OWNED_STATIC_CONTEXTS_REMOVED_NO_FORCE"
(OUT / "result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
