"""Start only an ordinary noncommitting owned component merge and preserve actual stages."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
ROOT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1"
OWNED = {"src/trader/sys/service/brain_current_status.py", "src/trader/sys/service/brain_status_current.py", "tests/architecture/rules/scope_portal.py", "tests/unit/dash/test_core.py"}
parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=("canary", "version", "portal"))
parser.add_argument("target")
args = parser.parse_args()
if not re.fullmatch(r"[0-9a-f]{40}", args.target):
    raise RuntimeError("Exact named target commit required")
OUT = ROOT / args.stage
if OUT.exists():
    raise RuntimeError("Preserve existing component-merge evidence")


def git(*argv, check=True):
    return subprocess.run(["git", "-C", str(REPO), *argv], check=check, capture_output=True, timeout=120)


if git("status", "--porcelain").stdout:
    raise RuntimeError("Preserve existing carrier changes before a new component merge")
before_head = git("rev-parse", "HEAD").stdout.decode().strip()
before_tree = git("rev-parse", "HEAD^{tree}").stdout.decode().strip()
bases = git("merge-base", "--all", "HEAD", args.target).stdout.decode().splitlines()
OUT.mkdir(parents=True)
preview = git("merge-tree", "--write-tree", "--messages", "HEAD", args.target, check=False)
(OUT / "merge-tree.stdout.txt").write_bytes(preview.stdout)
(OUT / "merge-tree.stderr.txt").write_bytes(preview.stderr)
if preview.returncode not in {0, 1}:
    raise RuntimeError("Preserve actual merge-tree refusal")
run = git("merge", "--no-ff", "--no-commit", args.target, check=False)
(OUT / "merge.stdout.txt").write_bytes(run.stdout)
(OUT / "merge.stderr.txt").write_bytes(run.stderr)
if run.returncode not in {0, 1}:
    raise RuntimeError("Preserve actual ordinary merge refusal")
unmerged_raw = git("ls-files", "--unmerged", "-z").stdout
(OUT / "unmerged-index.bin").write_bytes(unmerged_raw)
rows = {}
for entry in unmerged_raw.split(b"\0"):
    if not entry:
        continue
    metadata, path_bytes = entry.split(b"\t", 1)
    mode, blob, stage = metadata.decode().split()
    path = path_bytes.decode()
    row = {"mode": mode, "blob": blob}
    if path in OWNED or path.startswith("docs/"):
        content = git("cat-file", "blob", blob).stdout
        target = OUT / "stages" / stage / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        row.update(sha256=hashlib.sha256(content).hexdigest(), bytes=len(content))
    else:
        row["custody"] = "UNREAD_OUTSIDE_BOUNDED_RESOLUTION_SCOPE"
    rows.setdefault(path, {})[stage] = row


def tree_rows(raw):
    result = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        metadata, path = entry.split(b"\t", 1)
        result[path.decode()] = metadata.decode().split()[2]
    return result


before = tree_rows(git("ls-tree", "-r", "-z", "HEAD").stdout)
index = {}
for entry in git("ls-files", "--stage", "-z").stdout.split(b"\0"):
    if entry:
        metadata, path = entry.split(b"\t", 1)
        _mode, blob, stage = metadata.decode().split()
        if stage == "0":
            index[path.decode()] = blob
protected = []
for path, blob in before.items():
    basename = Path(path).name
    financial = path.startswith(("src/trader/exec/", "src/trader/execution/", "src/trader/risk/")) or (path.startswith("src/trader/sys/service/") and basename.startswith(("paper", "oms", "financial", "operating", "recovery")))
    held_public = path in {"src/trader/sys/service/server.py", "src/trader/sys/service/execution_bootstrap.py"}
    if financial or held_public:
        protected.append({"path": path, "before_blob": blob, "index_blob": index.get(path), "held": index.get(path) == blob, "unmerged": path in rows})
record = {"status": "ORDINARY_COMPONENT_MERGE_UNCOMMITTED", "stage": args.stage, "before_head": before_head, "before_tree": before_tree, "target": args.target, "merge_base_commits": bases, "merge_tree_preview": preview.stdout.decode().splitlines()[0], "git_merge_exit": run.returncode, "unmerged": rows, "outside_bounded_conflicts": [path for path in rows if path not in OWNED and not path.startswith("docs/")], "protected_index_blob_holds": protected, "protected_changes": [row for row in protected if not row["held"]], "protected_scope_limit": "Git/index blob equality only; not broad filesystem/secret inventory or runtime acceptance. Held public server/bootstrap changes are not resolved by this task.", "jobs_launched": 0}
(OUT / "begin.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"stage": args.stage, "before": before_head, "target": args.target, "base_count": len(bases), "unmerged_paths": list(rows), "outside_bounded": record["outside_bounded_conflicts"], "protected_changes": record["protected_changes"]}))
