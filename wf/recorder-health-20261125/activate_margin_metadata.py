"""Activate exact corrective metadata and invoke the original official deploy.

All four qualifications, merged source and fresh collector custody are required.
The original parsed deploy command runs under the same original shared lock.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/okx-margin-reload-20261125"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def publish(path, body):
    temporary = path.with_name(path.name + ".public-margin-owned-tmp")
    with temporary.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--merged-commit", required=True)
parser.add_argument("--runtime", type=Path, required=True)
args = parser.parse_args()
proof = read(AREA / "metadata-candidate-proof.json")
guard = AREA / "public_release_receipts.candidate.py"
manifest = AREA / "manifest.candidate.json"
assert sha(guard) == proof["candidate_guard_sha256"]
assert sha(manifest) == proof["candidate_manifest_sha256"]
active_guard = CANON / ".cache/sync-router/public_release_receipts.py"
active_manifest = CANON / ".cache/sync-router/manifest.json"
assert sha(active_guard) == proof["original_guard_sha256"]
assert sha(active_manifest) == proof["original_manifest_sha256"]
config = read(AREA / "qualified-release.pending.json")
head = config["qualified_head"]
assert head == proof["head"] == "fcac7539efa78daa45496acdb9ef33e2c3c95783"
assert sha(AREA / "qualified-release.pending.json") == proof["pending_release_sha256"]
assert git("branch", "--show-current") == "main"
assert not git("status", "--porcelain", "--untracked-files=no")
git("merge-base", "--is-ancestor", head, args.merged_commit)
git("merge-base", "--is-ancestor", args.merged_commit, "HEAD")
assert all(path.startswith("docs/") for path in git("diff", "--name-only", head, "HEAD").splitlines())
for entry in config["files"]:
    assert sha(CANON / entry["path"]) == entry["sha256"], entry["path"]
legs = []
for relative in config["qualifications"]:
    result = read(CANON / relative)
    assert result["status"] == "GREEN" and result["head"] == head
    assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert result["worktree_removed"] is True
    assert result["pregate_exit"] == result["gate_exit"] == result["exit"] == 0
    legs.append((result["target"], result["leg"]))
assert len(legs) == 4 and set(legs) == {("x86", "A"), ("x86", "B"), ("test3", "A"), ("test3", "B")}
review_path = CANON / config["review"]["path"]
review = read(review_path)
assert review["head"] == head and review["status"] == "CLOSED0_SOURCE_REVIEW_ONLY" and not review["findings"]
config["review"]["sha256"] = sha(review_path)
config["merged_commit"] = args.merged_commit
config["status"] = "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED"

runtime_body = args.runtime.read_bytes()
runtime = json.loads(runtime_body)
runtime_sha256 = hashlib.sha256(runtime_body).hexdigest()
assert isinstance(runtime["observed_utc"], str)
workers = [worker for worker in runtime["workers"] if worker["argv"][1:] ==
           ["-I", "/data/recorder/public_liquidation_recorder.py", "--root", "/data/tape/public-market"]]
assert len(workers) == 1, "one freshly observed liquidation collector required"
worker = workers[0]
assert any(lock["path"] == "/data/tape/public-market/.liquidations.lock" and lock["flock_write"] for lock in worker["locks"])
parents = [parent for parent in runtime["workers"] if parent["pid"] == worker["ppid"]]
assert len(parents) == 1 and parents[0]["argv"] == ["/bin/sh", "/data/recorder/start-public-market.sh", "run", "liquidations"]
assert worker["ppid"] == worker["pgrp"] == worker["sid"]
assert parents[0]["pid"] == parents[0]["pgrp"] == parents[0]["sid"]
assert any(lock["path"] == "/data/recorder/public-market-run/liquidations.launcher.lock" and lock["flock_write"] for lock in parents[0]["locks"])
pid = str(worker["pid"])
assert pid.isascii() and pid.isdecimal() and 1 < int(pid) < 2**31
document = read(manifest)
collector = next(entry for entry in document["entries"] if entry["name"] == "public_liquidation_recorder")
assert collector["restart"][-1] == "FRESH_LIQUIDATIONS_PID_REQUIRED"
collector["restart"][-1] = pid
assert document["auto_deploy"] is False and len(document["entries"]) == 20
assert proof["selected_deploy_order"] == ["start_public_market", "public_liquidation_recorder"]
assert [entry["name"] for entry in document["entries"] if entry["name"] in proof["selected_deploy_order"]] == proof["selected_deploy_order"]

spec = importlib.util.spec_from_file_location("public_final_sync_metadata", CANON / "scripts/sync_state.py")
assert spec is not None and spec.loader is not None
sync = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sync
spec.loader.exec_module(sync)
host = sync.Host()
context = sync.make_context(CANON, runner=host.runner, environ=host.environ,
                            home=host.home, system=host.system, create=False)
# The normal shared exclusion protects against the actual sync/cache writer.
# A busy lock is a refusal; never break or replace another owner's lock.
with sync.held_lock(context, sync.LOCK_WAIT_S, break_lock=False):
    assert sha(guard) == proof["candidate_guard_sha256"]
    assert sha(manifest) == proof["candidate_manifest_sha256"]
    assert sha(AREA / "qualified-release.pending.json") == proof["pending_release_sha256"]
    assert sha(args.runtime) == runtime_sha256
    assert sha(active_guard) == proof["original_guard_sha256"]
    assert sha(active_manifest) == proof["original_manifest_sha256"]
    backup = AREA / "metadata-before-activation"
    backup.mkdir(exist_ok=True)
    for path, expected in ((active_guard, proof["original_guard_sha256"]),
                           (active_manifest, proof["original_manifest_sha256"])):
        body = path.read_bytes()
        assert hashlib.sha256(body).hexdigest() == expected
        destination = backup / path.name
        if not destination.exists():
            with destination.open("xb") as stream:
                stream.write(body)
        assert sha(destination) == expected
    publish(AREA / "qualified-release.json", (json.dumps(config, indent=2) + "\n").encode())
    # Exercise the complete unchanged archive/review/source guard before activation.
    subprocess.run([sys.executable, "-I", str(guard)], check=True, cwd=CANON, timeout=60)
    assert sha(active_guard) == proof["original_guard_sha256"]
    assert sha(active_manifest) == proof["original_manifest_sha256"]
    assert sha(guard) == proof["candidate_guard_sha256"]
    assert sha(manifest) == proof["candidate_manifest_sha256"]
    assert sha(args.runtime) == runtime_sha256
    publish(active_guard, guard.read_bytes())
    publish(active_manifest, (json.dumps(document, indent=2) + "\n").encode())
    activation = {"format": 1, "qualified_head": head, "merged_commit": args.merged_commit,
                  "guard_sha256": sha(active_guard), "manifest_sha256": sha(active_manifest),
                  "release_sha256": sha(AREA / "qualified-release.json"), "review_sha256": sha(review_path),
                  "runtime_observation": str(args.runtime), "runtime_sha256": runtime_sha256,
                  "liquidations_worker_pid": int(pid), "selected_deploy_order": proof["selected_deploy_order"],
                  "production_changed": False}
    publish(AREA / "metadata-activation.json", (json.dumps(activation, indent=2) + "\n").encode())
    selected = proof["selected_deploy_order"]
    official_args = sync.build_parser().parse_args(["deploy", "--yes", "--only", *selected])
    print("START original official sync_state deploy; selected", selected,
          "fresh collector PID", pid, flush=True)
    code, lines = sync.locked_command(context, official_args, host)
    deployment = {"format": 1, "qualified_head": head, "merged_commit": args.merged_commit,
                  "runtime_observation": str(args.runtime), "runtime_sha256": runtime_sha256,
                  "liquidations_worker_pid": int(pid), "selected_deploy_order": selected,
                  "official_command": ["deploy", "--yes", "--only", *selected],
                  "code": code, "lines": lines, "official_call_returned": True}
    publish(AREA / "deployment-result.json", (json.dumps(deployment, indent=2) + "\n").encode())

for line in lines:
    sync.emit(line)
raise SystemExit(code)
