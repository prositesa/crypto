"""Record actual post-claim adoption and the canonical pre-edit source baseline."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*parts):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *parts], cwd=ROOT).decode().strip()


assert git("branch", "--show-current") == "main"
head = git("rev-parse", "HEAD")
assert head == git("rev-parse", "refs/remotes/origin/main")
assert head != "b8f56e197c31c2ea59dd40ce01ce2edd9590ce23"
assert not git("status", "--porcelain", "--untracked-files=all")
scope = json.loads((HERE / "market-source-claim-scope.json").read_bytes())
pins = {
    "market-source-native-api.json": scope["api_sha256"],
    "market-source-native-api.md": scope["md_sha256"],
    "market-source-test-migration-plan.json": scope["plan_sha256"],
    "market-source-native-independent-review.json": scope["peer_sha256"],
}
for path, digest in pins.items():
    assert sha((HERE / path).read_bytes()) == digest, path
peer = json.loads((HERE / "market-source-native-independent-review.json").read_bytes())
assert peer["api"]["json_sha256"] == scope["api_sha256"]
assert peer["api"]["md_sha256"] == scope["md_sha256"]
plan = json.loads((HERE / "market-source-test-migration-plan.json").read_bytes())
assert plan["read_pins"]["market-source-native-api.json"]["sha256"] == scope["api_sha256"]
assert plan["read_pins"]["market-source-native-api.md"]["sha256"] == scope["md_sha256"]
api = json.loads((HERE / "market-source-native-api.json").read_bytes())
for group in (api["hook27_pins"], api["source_pins"]):
    for path, row in group.items():
        assert sha((ROOT / path).read_bytes()) == row["sha256"], path
assert len(scope["source_paths"]) == 15 and len(scope["test_paths"]) == 16
assert len(scope["new_paths"]) == 7
assert all(not (ROOT / path).exists() for path in scope["new_paths"])
tracked = git("ls-files", "-z").split("\0")
tracked = [path for path in tracked if path]
assert len(tracked) == len(set(tracked)) == 926
rows = {path: {"sha256": sha((ROOT / path).read_bytes()), "bytes": (ROOT / path).stat().st_size}
        for path in tracked}
target = HERE / "market-source-root-baseline"
target.mkdir()
for path in scope["source_paths"] + scope["test_paths"]:
    if path in scope["new_paths"]:
        continue
    raw = (ROOT / path).read_bytes()
    dest = target / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(raw)
    assert sha(dest.read_bytes()) == rows[path]["sha256"]
with (target / "tracked-before.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2)
    stream.write("\n")
receipt = {"utc": datetime.now(UTC).isoformat(), "status": "ROOT_ADOPTED_CLAIM_SYNC_COMPLETE_SOURCE_IMPLEMENTATION_AUTHORIZED",
           "claim_head": head, "api_and_reviews": pins, "scope": scope,
           "tracked_count": len(rows), "new_paths_absent": scope["new_paths"],
           "snapshot_tracked_paths": 24, "baseline_sha256": sha((target / "tracked-before.json").read_bytes()),
           "limits": "Native market originals/control ownership only; same repository/root/lock. No full69, temporal certificate, mandatory ENTRY, durability, router deployment or fullR11 acceptance."}
assert not git("status", "--porcelain", "--untracked-files=all")
with (HERE / "market-source-root-adoption.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps({"adopted": True, "head": head, "tracked": len(rows), "source_paths": 15, "test_paths": 16, "baseline": str(target)}))
