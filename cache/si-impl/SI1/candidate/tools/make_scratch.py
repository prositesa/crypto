"""SB-SI1: build (or refresh) the scratch overlay tree and the draft MANIFEST.

1. The draft MANIFEST: HEAD's src/trader_safebox/data/MANIFEST.toml with one row per new
   safe-box file of the candidate (sha256 of the candidate bytes; kind INVARIANT for
   tests/safebox/frozen/test_guard_properties.py, FILE otherwise), every [[file]] row sorted by
   path, the header and the [[lock]] rows unchanged. Written to candidate/tree/... (so the
   candidate is complete) and to candidate/manifest-rows.toml (the new rows alone).
2. The scratch tree: the COMMITTED tree of the worktree's HEAD (git archive, read-only toward
   git: no other lane's uncommitted edit enters it) with the candidate laid over it at its
   tracked paths. A candidate path that already exists in HEAD must be byte-identical, except the
   MANIFEST, which the draft replaces. Re-running refreshes the overlay of the same commit.

Writes <worktree>/.cache/claude-85437152/SI1/scratch-<commit8>/ and candidate/evidence/
scratch-tree.json. Run: C:/Python314/python.exe -I make_scratch.py
"""

import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
TREE = CANDIDATE / "tree"
WORKTREE = CANDIDATE.parents[3]
assert WORKTREE.name == "project-status-remaining-dd262f", WORKTREE
SCRATCH_ROOT = WORKTREE / ".cache" / "claude-85437152" / "SI1"
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
INVARIANT = {"tests/safebox/frozen/test_guard_properties.py"}
SAFEBOX_TREES = ("src/trader_safebox/", "tests/safebox/", "tests/invariants/")
ROW = re.compile(r'\[\[file\]\]\npath = "(?P<path>[^"]+)"\nkind = "(?P<kind>[A-Z]+)"\n'
                 r'(?:bound = "[^"]+"\n)?sha256 = "(?P<sha>[0-9a-f]{64})"\n')


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(WORKTREE), *args], capture_output=True,
                          check=True).stdout


def candidate_files() -> dict[str, bytes]:
    files = {}
    for path in sorted(TREE.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files[path.relative_to(TREE).as_posix()] = path.read_bytes()
    files.pop(MANIFEST, None)
    return files


def draft_manifest(head_manifest: str, files: dict[str, bytes]) -> tuple[str, str]:
    first = head_manifest.index("[[file]]")
    lock = head_manifest.index("[[lock]]")
    header, rows_text, locks = head_manifest[:first], head_manifest[first:lock], head_manifest[lock:]
    rows = {m["path"]: m.group(0) for m in ROW.finditer(rows_text)}
    assert "".join(rows.values()).replace("\n", "") == rows_text.replace("\n", ""), "unparsed row"
    new_rows = []
    for path, data in files.items():
        if not path.startswith(SAFEBOX_TREES):
            continue
        assert path not in rows, f"{path} already in MANIFEST"
        kind = "INVARIANT" if path in INVARIANT else "FILE"
        row = f'[[file]]\npath = "{path}"\nkind = "{kind}"\nsha256 = "{sha(data)}"\n'
        rows[path] = row
        new_rows.append(row)
    body = "\n".join(rows[path] for path in sorted(rows))
    return header + body + "\n" + locks, "\n".join(new_rows)


def main() -> int:
    commit = git("rev-parse", "HEAD").decode().strip()
    files = candidate_files()
    head_manifest = git("show", f"{commit}:{MANIFEST}").decode("utf-8")
    manifest, rows = draft_manifest(head_manifest, files)
    (TREE / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (TREE / MANIFEST).write_bytes(manifest.encode("utf-8"))
    (CANDIDATE / "manifest-rows.toml").write_bytes(rows.encode("utf-8"))
    files[MANIFEST] = manifest.encode("utf-8")
    target = SCRATCH_ROOT / f"scratch-{commit[:8]}"
    archive = git("archive", "--format=tar", commit)
    if not target.exists():
        target.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(target, filter="data")
    overlay = {}
    for relative, data in sorted(files.items()):
        head = subprocess.run(["git", "-C", str(WORKTREE), "cat-file", "-e",
                               f"{commit}:{relative}"], capture_output=True, check=False)
        in_head = head.returncode == 0
        if in_head and relative != MANIFEST:
            head_bytes = git("show", f"{commit}:{relative}")
            if head_bytes != data:
                print(f"STOP: {relative} differs from HEAD", file=sys.stderr)
                return 1
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        overlay[relative] = {"sha256": sha(data), "in_head": in_head}
    record = {
        "task": "SB-SI1 scratch overlay tree",
        "worktree": str(WORKTREE),
        "commit": commit,
        "archive_sha256": sha(archive),
        "scratch": str(target),
        "tool_sha256": sha(Path(__file__).read_bytes()),
        "overlay": overlay,
        "replaced_in_head": [p for p, e in overlay.items() if e["in_head"]],
    }
    evidence = CANDIDATE / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / "scratch-tree.json").write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps({"commit": commit, "scratch": str(target), "files": len(overlay),
                      "replaced": record["replaced_in_head"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
