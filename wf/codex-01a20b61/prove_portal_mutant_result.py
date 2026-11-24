"""Exact source/runtime result doc successor before immutable owned cleanup."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
entry = next((entry for entry in json.loads((O / "source-heads.json").read_bytes()).values() if Path(entry["worktree"]).resolve() == args.repo.resolve()), None)
if entry is None or args.head != entry["head"]:
    raise RuntimeError("exact never-merge mutant result source required")
def git(*args):
    return subprocess.run(["git", "-C", str(args_repo), *args], check=True, capture_output=True).stdout
args_repo = args.repo
if git("rev-parse", "HEAD").decode().strip() != args.head:
    raise RuntimeError("mutant source moved")
changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
if changed != {"docs/HANDOFF.md"} or git("ls-files", "--others", "--exclude-standard", "-z"):
    raise RuntimeError("exact docs-only mutation result successor required")
guard = json.loads((Path(entry["area"]) / "source-guard.json").read_bytes())
for path, digest in guard["source"].items():
    if hashlib.sha256((args.repo / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("immutable actual mutated/held source changed: " + path)
print("exact mutant source17 held; raw-result docs only")
