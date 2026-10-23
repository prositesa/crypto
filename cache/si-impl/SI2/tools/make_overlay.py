"""SB-SI2: the scratch overlay tree for the focused runs, and the draft MANIFEST rows.

The overlay is the COMMITTED tree of the worktree's HEAD (``git archive``, read-only toward git),
so no other lane's uncommitted edit enters it, with the SI2 candidate laid over it at its tracked
paths and src/trader_safebox/data/MANIFEST.toml regenerated: HEAD's rows kept byte for byte in
meaning, one row per candidate file added (kind FILE, INVARIANT or PIN from the file's header
line, si-design 4.9), all [[file]] rows sorted by path, the [[lock]] rows unchanged.

Writes (scratch) .cache/claude-85437152/si2/tree-<commit8>/ in the worktree and
(owned) .cache/si-impl/SI2/{manifest-rows.toml, candidate/MANIFEST.toml, evidence/overlay.json}.
A candidate path that already exists in HEAD stops the script (SI2 adds files only).
Run: C:/Python314/python.exe -I make_overlay.py [--refresh] [--commit SHA]
  --refresh re-lays the candidate over an existing overlay of the same commit (after an edit);
  --commit takes another committed base than HEAD (the iteration base stays fixed).
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SI2 = HERE.parent
CANDIDATE = SI2 / "candidate"
# The PR #4 worktree (branch claude/project-status-remaining-dd262f), named explicitly so that the
# copy of this tool under the base checkout's .cache never archives the base checkout's main.
WORKTREE = Path(os.environ.get(
    "SI2_WORKTREE", "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"))
assert (WORKTREE / ".git").is_file(), f"{WORKTREE} is not a linked worktree"
SCRATCH = WORKTREE / ".cache" / "claude-85437152" / "si2"
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
FROZEN = re.compile(r"^# FROZEN: (?:(?P<invariant>invariant)|pin (?P<bound>\S+))$")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(WORKTREE), *args], capture_output=True,
                          check=True).stdout


def candidate_files() -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for path in sorted(CANDIDATE.rglob("*")):
        relative = path.relative_to(CANDIDATE).as_posix()
        if path.is_file() and "__pycache__" not in path.parts and relative.startswith(
                ("src/", "tests/")):
            data = path.read_bytes()
            assert b"\r\n" not in data, f"CRLF in {relative}"
            found[relative] = data
    return found


def kind_of(relative: str, data: bytes) -> tuple[str, str | None]:
    if not relative.endswith(".py"):
        return "FILE", None
    first = data.split(b"\n", 1)[0].decode("utf-8")
    match = FROZEN.fullmatch(first)
    if match is None:
        return "FILE", None
    if match["invariant"]:
        return "INVARIANT", None
    return "PIN", match["bound"]


def row_text(path: str, kind: str, bound: str | None, digest: str) -> str:
    lines = ["[[file]]", f'path = "{path}"', f'kind = "{kind}"']
    if bound is not None:
        lines.append(f'bound = "{bound}"')
    lines.append(f'sha256 = "{digest}"')
    return "\n".join(lines) + "\n"


def merged_manifest(head_manifest: bytes, files: dict[str, bytes]) -> tuple[str, str]:
    text = head_manifest.decode("utf-8")
    document = tomllib.loads(text)
    header = text.split("[[file]]", 1)[0]
    lock_part = "[[lock]]" + text.split("[[lock]]", 1)[1]
    rows = {row["path"]: row_text(row["path"], row["kind"], row.get("bound"), row["sha256"])
            for row in document["file"]}
    new_rows: dict[str, str] = {}
    for relative, data in files.items():
        if relative == MANIFEST:
            continue
        kind, bound = kind_of(relative, data)
        assert relative not in rows, f"{relative} is already a MANIFEST row"
        new_rows[relative] = row_text(relative, kind, bound, sha(data))
    every = {**rows, **new_rows}
    body = "\n".join(every[path] for path in sorted(every))
    full = header + body + "\n" + lock_part
    draft = ("# SB-SI2 draft MANIFEST rows (cache candidate; adoption adds them to "
             "src/trader_safebox/data/MANIFEST.toml in sorted order).\n\n"
             + "\n".join(new_rows[path] for path in sorted(new_rows)))
    return full, draft


def main() -> int:
    arguments = sys.argv[1:]
    refresh = "--refresh" in arguments
    base = arguments[arguments.index("--commit") + 1] if "--commit" in arguments else "HEAD"
    commit = git("rev-parse", base).decode().strip()
    target = SCRATCH / f"tree-{commit[:8]}"
    archive = git("archive", "--format=tar", commit)
    if target.exists() and not refresh:
        print(f"refusing to overwrite {target} (use --refresh)", file=sys.stderr)
        return 2
    if not target.exists():
        target.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(target, filter="data")
    head_manifest = git("show", f"{commit}:{MANIFEST}")
    files = candidate_files()
    for relative, data in files.items():
        in_head = subprocess.run(["git", "-C", str(WORKTREE), "cat-file", "-e",
                                  f"{commit}:{relative}"], capture_output=True, check=False)
        if in_head.returncode == 0:
            print(f"STOP: {relative} exists in HEAD; SI2 adds files only", file=sys.stderr)
            return 1
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    for stale in target.rglob("__pycache__"):
        shutil.rmtree(stale)
    full, draft = merged_manifest(head_manifest, files)
    (target / MANIFEST).write_bytes(full.encode("utf-8"))
    (CANDIDATE / "MANIFEST.toml").write_bytes(full.encode("utf-8"))
    (SI2 / "manifest-rows.toml").write_bytes(draft.encode("utf-8"))
    record = {
        "task": "SB-SI2 scratch overlay",
        "worktree": str(WORKTREE),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD").decode().strip(),
        "head_at_build": git("rev-parse", "HEAD").decode().strip(),
        "commit": commit,
        "archive_sha256": sha(archive),
        "scratch": target.relative_to(WORKTREE).as_posix(),
        "head_manifest_sha256": sha(head_manifest),
        "manifest_sha256": sha(full.encode("utf-8")),
        "tool_sha256": sha(Path(__file__).read_bytes()),
        "candidate": {relative: sha(data) for relative, data in files.items()},
    }
    (SI2 / "evidence").mkdir(exist_ok=True)
    (SI2 / "evidence" / "overlay.json").write_bytes(
        (json.dumps(record, indent=1) + "\n").encode("utf-8"))
    print(json.dumps({k: record[k] for k in ("commit", "scratch", "manifest_sha256")}
                     | {"candidate_files": len(files)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
