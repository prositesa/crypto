"""Docs successor keeps the exact tested/reviewed first-slice source unchanged."""
import argparse
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
HEAD = "4f0a2ad67845c909e186c7b7465f6aa985272a13"
parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
if args.repo.resolve() != W.resolve() or args.head != HEAD:
    raise RuntimeError("exact result docs head required")
def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
if git("rev-parse", "HEAD").decode().strip() != HEAD:
    raise RuntimeError("result source HEAD moved")
changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
if changed != {"docs/HANDOFF.md"} or git("ls-files", "--others", "--exclude-standard", "-z"):
    raise RuntimeError("result update must be exact docs-only successor")
print("exact4f source unchanged; scoped97 receipt docs only")
