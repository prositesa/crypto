"""SB-SI3-CONS: a scratch copy of the whole PR #4 tree with the merged candidate at its tracked
paths, for the focused Windows and Linux runs (scripts/linux_gate.py snapshots the folder it
runs from).

The copy is the COMMITTED tree of the worktree's HEAD (``git archive``, read-only toward git), so
no other lane's uncommitted edit enters it. The candidate's files are laid over it at their
tracked paths, except pyproject.toml (the candidate's copy is the statics configuration; the
whole-tree runs keep HEAD's). A candidate path that already exists in HEAD must be byte-identical
(only the three package __init__ files are expected), otherwise the script stops.
Writes candidate/work/tree-<commit8>/ and candidate/evidence/scratch-tree.json.
Run: C:/Python314/python.exe -I make_scratch_tree.py
"""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO"
WORKTREE = CRYPTO / ".claude" / "worktrees" / "project-status-remaining-dd262f"
TREE = CANDIDATE / "tree"
NOT_OVERLAID = {"pyproject.toml"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(WORKTREE), *args], capture_output=True,
                          check=True).stdout


def main() -> int:
    commit = git("rev-parse", "HEAD").decode().strip()
    branch = git("rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    target = CANDIDATE / "work" / f"tree-{commit[:8]}"
    if target.exists():
        print(f"refusing to overwrite {target}", file=sys.stderr)
        return 2
    archive = git("archive", "--format=tar", commit)
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(target, filter="data")
    tree_pins = json.loads((CANDIDATE / "tree-pins.json").read_bytes())
    overlay: dict[str, dict[str, object]] = {}
    for relative, digest in sorted(tree_pins.items()):
        source = (TREE / relative).read_bytes()
        assert sha(source) == digest, relative
        destination = target / relative
        existing = destination.read_bytes() if destination.is_file() else None
        entry: dict[str, object] = {"sha256": digest,
                                    "in_head": existing is not None,
                                    "head_sha256": None if existing is None else sha(existing)}
        if relative in NOT_OVERLAID:
            entry["overlaid"] = False
            entry["reason"] = "statics configuration only; the whole-tree runs keep HEAD's file"
        elif existing is not None and existing != source:
            print(f"STOP: {relative} differs from HEAD; not overlaid", file=sys.stderr)
            return 1
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source)
            entry["overlaid"] = True
            entry["new_path"] = existing is None
        overlay[relative] = entry
    record = {
        "task": "SB-SI3-CONS scratch whole tree",
        "worktree": str(WORKTREE),
        "branch": branch,
        "commit": commit,
        "archive_sha256": sha(archive),
        "archive_files": sum(1 for m in tarfile.open(fileobj=io.BytesIO(archive)) if m.isfile()),
        "scratch": target.relative_to(CRYPTO).as_posix(),
        "tool_sha256": sha(Path(__file__).read_bytes()),
        "overlay": overlay,
        "new_paths": sorted(p for p, e in overlay.items() if e.get("new_path")),
        "identical_existing_paths": sorted(
            p for p, e in overlay.items() if e.get("overlaid") and not e.get("new_path")),
        "not_overlaid": sorted(NOT_OVERLAID),
    }
    out = CANDIDATE / "evidence" / "scratch-tree.json"
    out.write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps({k: record[k] for k in ("commit", "branch", "scratch", "archive_files")}
                     | {"new": len(record["new_paths"]),
                        "identical": record["identical_existing_paths"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
