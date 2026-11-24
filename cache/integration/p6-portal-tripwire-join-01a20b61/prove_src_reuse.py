"""Prove all tracked src bytes/modes are identical for the bounded Green reuse."""

import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OLD = "5284c8f038ff469b2bb88ed15a385cbc4ca0495d"
NEW = "eab8824041f6229f58a12516f8a3b146b465ef70"
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], env=environment, capture_output=True, check=True).stdout

old_tree = git("rev-parse", OLD + ":src").decode().strip()
new_tree = git("rev-parse", NEW + ":src").decode().strip()
if old_tree != new_tree or git("diff", "--raw", OLD, NEW, "--", "src"):
    raise RuntimeError("Do not reuse source evidence after any source bytes or modes changed")
changes = git("diff", "--name-only", OLD, NEW).decode().splitlines()
if set(changes) != {"tests/architecture/test_tripwires.py", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}:
    raise RuntimeError("Strict delta escaped the one test oracle and its evidence")
if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Expected actual clean source before qualification")
proof = {"status": "ALL_SRC_GIT_BYTES_AND_MODES_IDENTICAL_NO_PHASE_PROMOTION", "old_head": OLD, "new_head": NEW, "old_src_tree": old_tree, "new_src_tree": new_tree, "source_tree_equal": True, "changed_paths": changes, "old_b_job": "PRE-P6PORTAL-5284-B", "old_b_job_status_stays": "RED_2903_PASS_1_FAIL", "reuse": "Only unchanged-source/unchanged-test Green evidence; the changed aggregate assertion and its importers require fresh B", "new_a_base": "16732e66448214042d1fd4c8aad155b402985760", "new_a_required": ["tests/architecture/test_tripwires.py", "tests/hardening/h3/test_tripwire_mutations.py", "tests/unit/dash/test_server.py"], "css_source_adopted": False}
target = ROOT / "aggregate-repair/all-src-reuse-proof.json"
if target.exists():
    raise RuntimeError("Preserve prior immutable source reuse proof")
target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
