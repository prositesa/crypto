"""Simulate the Phase 5/6 final train with `git merge-tree --write-tree` only (no checkout, no worktree).

Starting from origin/main, merge each leaf PR head in the given order; a clean merge is committed as an ordinary
two-parent merge object (not pushed, no branch moved except refs/heads/claude/train56-sim); a conflicting leaf is
skipped and its conflicted paths are recorded. Writes JSON to argv[2].
"""
import json
import subprocess
import sys

order = sys.argv[1].split(",")
heads = {}
for line in open(sys.argv[3], encoding="utf-8"):
    n, branch, head = line.split()
    heads[n] = (branch, head)


def git(*a, check=True):
    r = subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode not in (0, 1):
        raise SystemExit(f"git {' '.join(a)} failed: {r.stderr[:400]}")
    return r


carrier = git("rev-parse", "origin/main").stdout.strip()
result = {"base": carrier, "merged": [], "conflicts": [], "already": []}
env_ident = ["-c", "user.name=albalawin-stack", "-c", "user.email=albalawin-stack@users.noreply.github.com"]
for n in order:
    branch, head = heads[n]
    if git("merge-base", "--is-ancestor", head, carrier, check=False).returncode == 0:
        result["already"].append(n)
        continue
    r = git("merge-tree", "--write-tree", "--name-only", "--messages", carrier, head, check=False)
    lines = r.stdout.splitlines()
    tree = lines[0].strip() if lines else ""
    if r.returncode == 0:
        msg = f"train56-sim: merge PR{n} {branch} {head[:10]}"
        c = subprocess.run(["git", *env_ident, "commit-tree", tree, "-p", carrier, "-p", head, "-m", msg],
                           capture_output=True, text=True, encoding="utf-8")
        carrier = c.stdout.strip()
        result["merged"].append({"pr": n, "commit": carrier})
    else:
        files = []
        for l in lines[1:]:
            if not l.strip():
                break
            files.append(l.strip())
        result["conflicts"].append({"pr": n, "branch": branch, "files": files[:60], "count": len(files)})
result["carrier"] = carrier
git("update-ref", "refs/heads/claude/train56-sim", carrier)
json.dump(result, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
print("merged", len(result["merged"]), "conflicts", len(result["conflicts"]), "already", len(result["already"]))
for c in result["conflicts"]:
    print(f"#{c['pr']} {c['count']} conflicted:", " ".join(c["files"][:8])[:300])
