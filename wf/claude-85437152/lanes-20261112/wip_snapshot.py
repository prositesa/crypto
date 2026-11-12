"""Copy the unpushed work of every running or cut-off lane agent into the lane record (read-only over their worktrees).

For each agent that LANES_STATE.json lists as RUNNING_OR_CUT with an existing worktree, writes under <out>/wip/<lane>/:
  <label>.json   head, branch, status, which commits are not on any remote, untracked files, sizes
  <label>.patch  commits not on any remote (format-patch) + uncommitted tracked changes (diff HEAD) + untracked files
Never writes inside a worktree: every git call runs with GIT_OPTIONAL_LOCKS=0 and only reads.
Prints: agents_seen agents_with_unpushed_work total_patch_bytes
"""

import json
import os
import re
import shutil
import subprocess
import sys

out_dir = sys.argv[1]
state = json.load(open(os.path.join(out_dir, "LANES_STATE.json"), encoding="utf-8"))
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
MAX_FILE = 400_000
MAX_UNTRACKED = 60  # per agent; the rest is listed, not copied
SKIP_PARTS = (".bt-", "pytest-of-", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules", ".tox")


def skipped(rel):
    return any(part.startswith(SKIP_PARTS) or part in SKIP_PARTS for part in rel.replace("\\", "/").split("/"))
wip_root = os.path.join(out_dir, "wip")
fresh = wip_root + ".new"
shutil.rmtree(fresh, ignore_errors=True)
os.makedirs(fresh, exist_ok=True)


def git(wt, *args):
    r = subprocess.run(["git", "-C", wt, *args], capture_output=True, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


seen = with_work = total = 0
for lane, data in state["lanes"].items():
    for agent in data["agents"]:
        wt = agent.get("worktree")
        if agent.get("state") == "DONE" or not wt or not os.path.isdir(wt):
            continue
        seen += 1
        label = re.sub(r"[^A-Za-z0-9._-]+", "_", str(agent.get("label")))
        meta = {"label": agent.get("label"), "worktree": wt}
        parts = []
        rc, head, _ = git(wt, "rev-parse", "HEAD")
        meta["head"] = head.strip() if rc == 0 else None
        meta["branch"] = git(wt, "branch", "--show-current")[1].strip()
        meta["status"] = git(wt, "status", "--porcelain", "--untracked-files=all")[1].splitlines()[:200]
        rc, unpushed, _ = git(wt, "rev-list", "--reverse", "HEAD", "--not", "--remotes")
        commits = unpushed.split()
        meta["unpushed_commits"] = commits
        if commits:
            rc, base, _ = git(wt, "rev-parse", commits[0] + "^")
            if rc == 0:
                parts.append(git(wt, "format-patch", "--stdout", f"{base.strip()}..HEAD")[1])
        diff = git(wt, "diff", "HEAD")[1]
        if diff.strip():
            parts.append("# ---- uncommitted tracked changes (git diff HEAD) ----\n" + diff)
        listed = git(wt, "ls-files", "--others", "--exclude-standard")[1].splitlines()
        junk = [rel for rel in listed if skipped(rel)]
        untracked = [rel for rel in listed if not skipped(rel)]
        meta["untracked"] = untracked[:200]
        meta["untracked_skipped_test_artifacts"] = len(junk)
        if junk:
            meta["test_artifacts_inside_worktree"] = sorted({rel.split("/")[0] for rel in junk})[:20]
        for rel in untracked[:MAX_UNTRACKED]:
            path = os.path.join(wt, rel)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if size > MAX_FILE:
                parts.append(f"# ---- untracked {rel}: {size} bytes, too large, not copied ----\n")
                continue
            body = git(wt, "diff", "--no-index", "--", os.devnull, rel)[1]
            parts.append(body)
        if not parts:
            continue
        with_work += 1
        folder = os.path.join(fresh, lane)
        os.makedirs(folder, exist_ok=True)
        patch = "".join(p if p.endswith("\n") else p + "\n" for p in parts)
        open(os.path.join(folder, label + ".patch"), "w", encoding="utf-8", newline="\n").write(patch)
        meta["patch_bytes"] = len(patch.encode("utf-8"))
        total += meta["patch_bytes"]
        json.dump(meta, open(os.path.join(folder, label + ".json"), "w", encoding="utf-8", newline="\n"),
                  ensure_ascii=False, indent=1)
shutil.rmtree(wip_root, ignore_errors=True)
os.replace(fresh, wip_root)
print(seen, with_work, total)
