"""Workflow-only claim barrier: source still exact published Root before merge."""
import argparse
import json
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument("--repo", type=Path, required=True)
p.add_argument("--head", required=True)
a = p.parse_args()
assert a.head == "dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2"
def git(*args):
    return subprocess.check_output(["git", "-C", str(a.repo), *args])
assert git("rev-parse", "HEAD").decode().strip() == a.head
assert git("branch", "--show-current").decode().strip() == "codex/p6-p5-final-union-01a20b61"
assert git("diff", "--name-only").decode().splitlines() == ["docs/HANDOFF.md"]
assert not git("diff", "--cached", "--name-only").strip()
assert not git("ls-files", "--others", "--exclude-standard").strip()
assert b"P6-P5-COMMITTED-SOURCE-ORDINARY-ASSEMBLY-CLAIM-20261125" in (a.repo / "docs/HANDOFF.md").read_bytes()
print(json.dumps({"claim_barrier": "GREEN", "source_edits_before_claim": False}))
