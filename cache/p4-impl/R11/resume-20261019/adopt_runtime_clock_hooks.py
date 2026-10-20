"""Freeze original inputs and adopt exact finite hooks after claim commit/sync."""
import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--claim", required=True)
args = parser.parse_args()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*parts):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *parts], cwd=ROOT,
                          capture_output=True, check=True, timeout=30).stdout
head = git("rev-parse", "HEAD").decode().strip()
assert head == args.claim and git("branch", "--show-current").strip() == b"main"
assert git("rev-parse", "refs/remotes/origin/main").decode().strip() == head
assert not git("status", "--porcelain", "--untracked-files=all").strip()
scope = json.loads((HERE / "runtime-clock-hooks-claim-scope.json").read_bytes())
for name, key in (("runtime-clock-hooks-api.json", "api_sha256"),
                  ("runtime-clock-hooks-api.md", "md_sha256"),
                  ("runtime-clock-hooks-test-migration-plan.json", "plan_sha256"),
                  ("runtime-clock-hooks-independent-review.json", "peer_sha256")):
    assert sha((HERE / name).read_bytes()) == scope[key], name
api = json.loads((HERE / "runtime-clock-hooks-api.json").read_bytes())
for name, row in api["source_pins"].items():
    assert sha((ROOT / name).read_bytes()) == row["sha256"], name
baseline = HERE / "runtime-clock-hooks-root-baseline"
baseline.mkdir()
tracked = {}
for name in git("ls-files", "-z").decode().split("\0"):
    if not name:
        continue
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    tracked[name] = sha(path.read_bytes())
assert len(tracked) == 924
with (baseline / "tracked-before.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(tracked, stream, indent=2)
    stream.write("\n")
originals = set(api["source_pins"]) | set(scope["source_paths"]) | set(scope["test_paths"])
for name in sorted(originals):
    path = ROOT / name
    if not path.exists():
        assert name in scope["test_paths"][-2:]
        continue
    dest = baseline / "sources" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(path.read_bytes())
    assert sha(dest.read_bytes()) == sha(path.read_bytes())
evidence = {**scope, "utc": datetime.now(UTC).isoformat(), "claim_commit": head,
            "all30_pins_exact": True, "tracked_baseline_count": len(tracked),
            "baseline_sha256": sha((baseline / "tracked-before.json").read_bytes()),
            "root_full_read": "Full initial API/MD; complete owner-first, config-policy and literal-reader amendments; full final test plan and final independent review. Actual original config runtime/source validation read.",
            "authorization": "Implement exactly11source/16test paths after actual claim and normal sync. All other product paths frozen. Root checks only after source+test freeze.",
            "limits": "Actual-hook migration only; no governing all-source/qualityUTC/full69/prelude/currentENTRY/fullR11 acceptance or router deploy."}
out = HERE / "runtime-clock-hooks-root-adoption.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(evidence, stream, indent=2)
    stream.write("\n")
print(json.dumps({"adoption": str(out), "sha256": sha(out.read_bytes()), "baseline": len(tracked)}))
