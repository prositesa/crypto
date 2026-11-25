"""Existing checked-commit preflight adapter for exact two-source static before/after stages."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-r8-primary-01a20b61"
AREA = C / ".cache/integration/p6-r8-primary-error-repair-01a20b61"
MODULE = "tests/unit/deploy/brain_process_controls.py"
TEST = "tests/unit/deploy/test_brain_process_control_errors.py"
parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
assert args.repo.resolve(strict=True) == R.resolve(strict=True)


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(R), *arguments])


assert git("rev-parse", "HEAD").decode().strip() == args.head
hashes = {path: hashlib.sha256((R / path).read_bytes()).hexdigest() for path in (MODULE, TEST)}
assert hashes[TEST] == "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c"
stages = {"e2383b1ee8d35d56fad2090fa39493aaccad16d7b2a69b002084ffe0e9661206": "before",
          "65680aadedf68762d1d36eab67cb7eb10984ae02b16fff1012041239a0ed1795": "after"}
stage = stages[hashes[MODULE]]
static = json.loads((AREA / ("actual-" + stage + "-v1/STATIC.json")).read_bytes())
assert static["status"] == "GREEN" and static["source2_and_head_unchanged"]
assert static["source2_before"] == static["source2_after"] == hashes
if static["head_at_static"] != args.head:
    assert stage == "after"
    bounded = json.loads((AREA / "actual-bounded-static-v1/PROCESS.json").read_bytes())
    assert bounded["head"] == args.head and bounded["terminal"] and bounded["exit"] == 0
    assert bounded["source_unchanged"] and bounded["tool_unchanged"]
    assert all((R / path).read_bytes() == git("show", args.head + ":" + path) for path in (MODULE, TEST))
assert static["normal_project_config_sha256"] == hashlib.sha256((R / "pyproject.toml").read_bytes()).hexdigest()
allowed = {TEST, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
if stage == "after":
    allowed.add(MODULE)
paths = {line[3:] for line in git("status", "--porcelain", "--untracked-files=all").decode().splitlines()}
assert paths <= allowed
if stage == "before":
    assert (R / MODULE).read_bytes() == git("show", args.head + ":" + MODULE)
print(json.dumps({"status": "ACTUAL_SOURCE2_STATIC_AND_SCOPE_PREFLIGHT_GREEN", "stage": stage, "head": args.head, "source2": hashes}))
