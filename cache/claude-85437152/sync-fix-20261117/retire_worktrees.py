"""Retire clean, pushed, unprotected worktrees (user approval 2026-11-17 «اي»).

Input: the clean_pushed_ignored.json list. For each worktree, skipped when it is active (explicit set, path under a
running job, or its index/HEAD touched in the last 6 hours). Otherwise, re-verified immediately before removal:
HEAD unchanged and reachable from origin, `git status --porcelain` empty, no protected blob in HEAD's tree. Every
ignored entry except pure tool caches and `.claude` is zipped to <archive dir>/<name>-<head8>.zip (zip files are
not mirrored by sync); then `git worktree remove --force`. A manifest records path, head, branch, zip and counts.
usage: retire_worktrees.py <clean_pushed_ignored.json> <archive dir> <manifest.json>
"""
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

PROT = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
CACHE = {"__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".hypothesis", ".import_linter_cache"}
ACTIVE = {
    "run-main-base-a", "run-main-base-b", "run-sync-fix-92b4", "run-sync-fix-92b4-b",
    "project-status-remaining-dd262f",
}
env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(*a, cwd=None):
    return subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=cwd, env=env)


def long(p: str) -> str:
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p


def recent(path: str) -> bool:
    gitfile = Path(path) / ".git"
    try:
        text = gitfile.read_text(encoding="utf-8").strip()
        gitdir = Path(text.split(":", 1)[1].strip())
        newest = max((gitdir / n).stat().st_mtime for n in ("HEAD", "index") if (gitdir / n).exists())
        return time.time() - newest < 6 * 3600
    except (OSError, ValueError, IndexError):
        return True


def main() -> None:
    items = json.load(open(sys.argv[1], encoding="utf-8"))
    archive = Path(sys.argv[2])
    archive.mkdir(parents=True, exist_ok=True)
    pushed = set(git("rev-list", "--remotes=origin").stdout.split())
    manifest = {"retired": [], "skipped": []}
    for it in items:
        path, head = it["path"], it["head"]
        name = Path(path).name
        if name in ACTIVE or name.startswith("c85-sweepr-") or recent(path):
            manifest["skipped"].append({"path": path, "reason": "active or touched in the last 6 hours"})
            continue
        now = git("rev-parse", "HEAD", cwd=path).stdout.strip()
        if now != head or now not in pushed:
            manifest["skipped"].append({"path": path, "reason": "HEAD changed or not pushed"})
            continue
        if git("status", "--porcelain", cwd=path).stdout.strip():
            manifest["skipped"].append({"path": path, "reason": "not clean"})
            continue
        if PROT in git("ls-tree", "-r", now).stdout:
            manifest["skipped"].append({"path": path, "reason": "protected blob"})
            continue
        ignored = [l[3:].rstrip("/") for l in git("status", "--porcelain", "--ignored", cwd=path).stdout.splitlines()
                   if l.startswith("!! ")]
        keep = [p for p in ignored if p.split("/")[0] != ".claude" and not (set(p.split("/")) & CACHE)]
        zipped, zpath = 0, None
        if keep:
            zpath = archive / f"{name}-{now[:8]}.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                for rel in keep:
                    src = os.path.join(path, *rel.split("/"))
                    if os.path.isdir(long(src)):
                        for dirpath, dirs, files in os.walk(long(src)):
                            dirs[:] = [d for d in dirs if d not in CACHE]
                            for f in files:
                                full = os.path.join(dirpath, f)
                                arc = os.path.relpath(full, long(path)).replace(os.sep, "/")
                                z.write(full, arc)
                                zipped += 1
                    elif os.path.isfile(long(src)):
                        z.write(long(src), rel)
                        zipped += 1
            with zipfile.ZipFile(zpath) as z:
                if z.testzip() is not None or len(z.namelist()) != zipped:
                    manifest["skipped"].append({"path": path, "reason": "zip verification failed"})
                    continue
        r = git("worktree", "remove", "--force", path)
        if r.returncode != 0:
            manifest["skipped"].append({"path": path, "reason": "remove failed: " + r.stderr.strip()[:200]})
            continue
        manifest["retired"].append({"path": path, "head": now, "branch": it.get("branch", ""),
                                    "zip": str(zpath) if zpath else None, "zipped_files": zipped})
        json.dump(manifest, open(sys.argv[3], "w", encoding="utf-8"), indent=1)
    json.dump(manifest, open(sys.argv[3], "w", encoding="utf-8"), indent=1)
    print("retired", len(manifest["retired"]), "skipped", len(manifest["skipped"]),
          "zipped_files", sum(x["zipped_files"] for x in manifest["retired"]))
    reasons = {}
    for s in manifest["skipped"]:
        reasons[s["reason"][:40]] = reasons.get(s["reason"][:40], 0) + 1
    print(reasons)


if __name__ == "__main__":
    main()
