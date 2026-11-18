"""Retire Claude's own wf_*/c85-* worktrees (user approval 2026-11-18 «اي»), including those holding the protected blob.

Skipped: wf_716d3a0b* (Root's named P5 source), active ones (explicit set, c85-sweepr-*, HEAD/index touched in the
last 6 hours), unpushed HEADs. The protected legacy names are never read, zipped or examined: every git query
excludes them by pathspec. Saved before removal into <archive>/<name>-<head8>.zip: modified tracked files (current
bytes), untracked files and ignored files, except tool caches, .claude and the protected names. Then
`git worktree remove --force`. Manifest lists path, head, branch, zip and counts.
usage: retire_my_worktrees.py <archive dir> <manifest.json>
"""
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

PROT_NAMES = ("deploy/router/bootstrap.example.toml", "deploy/router/bootstrap.toml")
EXCL = [f":(exclude){p}" for p in PROT_NAMES]
CACHE = {"__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".hypothesis", ".import_linter_cache"}
ACTIVE = {"run-main-base-a", "run-main-base-b", "run-sync-fix-92b4", "run-sync-fix-92b4-b",
          "project-status-remaining-dd262f"}
env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(*a, cwd=None):
    return subprocess.run(["git", *a], capture_output=True, cwd=cwd, env=env)


def long(p: str) -> str:
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p


def recent(path: str) -> bool:
    try:
        text = (Path(path) / ".git").read_text(encoding="utf-8").strip()
        gitdir = Path(text.split(":", 1)[1].strip())
        newest = max((gitdir / n).stat().st_mtime for n in ("HEAD", "index") if (gitdir / n).exists())
        return time.time() - newest < 6 * 3600
    except (OSError, ValueError, IndexError):
        return True


def names(raw: bytes) -> list[str]:
    return [n.decode("utf-8", "surrogateescape") for n in raw.split(b"\0") if n]


def keep(rel: str) -> bool:
    parts = rel.rstrip("/").split("/")
    return (rel.rstrip("/") not in PROT_NAMES and parts[0] != ".claude" and not (set(parts) & CACHE))


def main() -> None:
    archive = Path(sys.argv[1])
    archive.mkdir(parents=True, exist_ok=True)
    pushed = set(git("rev-list", "--remotes=origin").stdout.decode().split())
    blocks = git("worktree", "list", "--porcelain").stdout.decode("utf-8", "replace").split("\n\n")
    manifest = {"retired": [], "skipped": []}
    for block in blocks:
        rec = dict(line.partition(" ")[::2] for line in block.splitlines() if line)
        path = rec.get("worktree", "")
        name = Path(path).name if path else ""
        if not (name.startswith("wf_") or name.startswith("c85-")):
            continue
        if name.startswith("wf_716d3a0b") or name in ACTIVE or name.startswith("c85-sweepr-"):
            manifest["skipped"].append({"path": path, "reason": "named or active"})
            continue
        if not os.path.isdir(path):
            manifest["skipped"].append({"path": path, "reason": "missing directory"})
            continue
        if recent(path):
            manifest["skipped"].append({"path": path, "reason": "touched in the last 6 hours"})
            continue
        head = git("rev-parse", "HEAD", cwd=path).stdout.decode().strip()
        if head not in pushed:
            manifest["skipped"].append({"path": path, "reason": "HEAD not on origin"})
            continue
        modified = names(git("diff-index", "--name-only", "-z", "HEAD", "--", ".", *EXCL, cwd=path).stdout)
        untracked = names(git("ls-files", "--others", "--exclude-standard", "-z", "--", ".", *EXCL, cwd=path).stdout)
        ignored = names(git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", ".", *EXCL,
                            cwd=path).stdout)
        files = sorted({f for f in (*modified, *untracked, *ignored) if keep(f)})
        zpath, count = None, 0
        if files:
            zpath = archive / f"{name}-{head[:8]}.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                for rel in files:
                    src = long(os.path.join(path, *rel.split("/")))
                    if os.path.isfile(src):
                        z.write(src, rel)
                        count += 1
            with zipfile.ZipFile(zpath) as z:
                if z.testzip() is not None or len(z.namelist()) != count:
                    manifest["skipped"].append({"path": path, "reason": "zip verification failed"})
                    continue
        r = git("worktree", "remove", "--force", path)
        if r.returncode != 0:
            manifest["skipped"].append({"path": path, "reason": "remove failed: " + r.stderr.decode()[:160]})
            continue
        manifest["retired"].append({"path": path, "head": head, "branch": rec.get("branch", ""),
                                    "zip": str(zpath) if zpath else None, "zipped_files": count,
                                    "modified": len([m for m in modified if keep(m)])})
        if len(manifest["retired"]) % 50 == 0:
            json.dump(manifest, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
    json.dump(manifest, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
    reasons = {}
    for s in manifest["skipped"]:
        reasons[s["reason"][:40]] = reasons.get(s["reason"][:40], 0) + 1
    print("retired", len(manifest["retired"]), "zipped_files", sum(x["zipped_files"] for x in manifest["retired"]),
          "with_modified", sum(1 for x in manifest["retired"] if x["modified"]), "skipped", reasons)


if __name__ == "__main__":
    main()
