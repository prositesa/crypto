"""Adopt the finite additive API only after this session's board claim and sync."""
import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--peer-hash", required=True)
args = parser.parse_args()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT,
                          capture_output=True, check=True, timeout=30).stdout
head = git("rev-parse", "HEAD").decode().strip()
assert head.startswith("2b2d69ce") and git("branch", "--show-current").strip() == b"main"
assert git("rev-parse", "refs/remotes/origin/main").decode().strip() == head
assert not git("status", "--porcelain", "--untracked-files=all").strip()
api = HERE / "runtime-clock-bootstrap-api-v2.json"
assert sha(api.read_bytes()) == "b3ffb7a18c1e54f143594a7d442ee69937f5b4cd54872bac6b026d5eecf9dfa0"
md = HERE / "runtime-clock-bootstrap-api-v2.md"
assert sha(md.read_bytes()) == "aa6cae266ec90e1d2687c149dd5942c31e1eddd689bea3b37769e3bc14f0b2d0"
peer = HERE / "runtime-clock-bootstrap-independent-review.json"
assert sha(peer.read_bytes()) == args.peer_hash
review = json.loads(peer.read_bytes())
assert review["blocking_findings"] == []
data = json.loads(api.read_bytes())
assert len(data["source_pins"]) == 21
for name, row in data["source_pins"].items():
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert sha(path.read_bytes()) == row["sha256"]
new_paths = ["src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py", "tests/unit/ctl/test_clock_service.py"]
assert all(not (ROOT / name).exists() for name in new_paths)
baseline = HERE / "runtime-clock-bootstrap-root-baseline"
baseline.mkdir()
tracked = {}
for name in git("ls-files", "-z").decode().split("\0"):
    if not name:
        continue
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    tracked[name] = sha(path.read_bytes())
assert len(tracked) == 921
with (baseline / "tracked-before.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(tracked, stream, indent=2)
    stream.write("\n")
for name, row in data["source_pins"].items():
    dest = baseline / "sources" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write((ROOT / name).read_bytes())
    assert sha(dest.read_bytes()) == row["sha256"]
evidence = {
    "utc": datetime.now(UTC).isoformat(), "claim_commit": head,
    "api_sha256": sha(api.read_bytes()), "markdown_sha256": sha(md.read_bytes()),
    "peer_sha256": args.peer_hash, "all21_pins_exact": True,
    "tracked_baseline_count": len(tracked),
    "baseline_sha256": sha((baseline / "tracked-before.json").read_bytes()),
    "new_source_paths": new_paths[:2], "new_test_path": new_paths[2],
    "all_existing_source_test_paths_frozen": True,
    "implementation_watch": "Mark actual operation/task immediately after lease acquisition before fallible or callback-capable setup, including refresh_once; incomplete adapter context refuses provider use.",
    "stop_precedence": "Actual stale=>OWNER_CHANGED including last attempt; actual TimeSourceError abort_round=>SOURCE_ABORT before coincident failure limit/count exhaustion; otherwise MAX_CONSECUTIVE_FAILURES=>FAILURE_LIMIT; COMPLETE only ordinary count exhaustion. No added attempts or old counter changes.",
    "limits": "Additive prerequisite only; current runtime hooks unchanged, no current ENTRY or full R11 acceptance"
}
out = HERE / "runtime-clock-bootstrap-root-adoption.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(evidence, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out.read_bytes()), "pins": 21, "baseline": len(tracked)}))
