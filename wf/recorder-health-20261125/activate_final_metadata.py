"""Activate exact reviewed metadata after all four qualifications and merge.

This changes local deployment metadata only. The official sync-state deploy
remains the only path that copies or restarts anything on the router.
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
AREA = CANON / ".cache/integration/public-data-final-20261125"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def publish(path, body):
    temporary = path.with_name(path.name + ".public-final-owned-tmp")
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

runtime = read(args.runtime)
workers = [worker for worker in runtime["workers"] if
           worker["argv"][1:4] == ["-I", "/data/recorder/public_market_history.py", "loop"]]
assert len(workers) == 1, "one freshly observed archive worker required"
worker = workers[0]
assert any(lock["path"] == "/data/archive/manifests/public-history/history.lock" and lock["flock_write"] for lock in worker["locks"])
parents = [parent for parent in runtime["workers"] if parent["pid"] == worker["ppid"]]
assert len(parents) == 1 and parents[0]["argv"] == ["/bin/sh", "/data/recorder/start-public-market.sh", "run", "archive"]
assert worker["ppid"] == worker["pgrp"] == worker["sid"]
assert any(lock["path"] == "/data/recorder/public-market-run/archive.launcher.lock" and lock["flock_write"] for lock in parents[0]["locks"])
pid = str(worker["pid"])
assert pid.isascii() and pid.isdecimal() and 1 < int(pid) < 2**31
document = read(manifest)
history = next(entry for entry in document["entries"] if entry["name"] == "public_market_history")
assert history["restart"][-1] == "FRESH_ARCHIVE_PID_REQUIRED"
history["restart"][-1] = pid
assert document["auto_deploy"] is False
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
    publish(active_guard, guard.read_bytes())
    publish(active_manifest, (json.dumps(document, indent=2) + "\n").encode())
    activation = {"format": 1, "qualified_head": head, "merged_commit": args.merged_commit,
                  "guard_sha256": sha(active_guard), "manifest_sha256": sha(active_manifest),
                  "release_sha256": sha(AREA / "qualified-release.json"), "review_sha256": sha(review_path),
                  "runtime_observation": str(args.runtime), "runtime_sha256": sha(args.runtime),
                  "archive_worker_pid": int(pid), "selected_deploy_order": proof["selected_deploy_order"],
                  "production_changed": False}
    publish(AREA / "metadata-activation.json", (json.dumps(activation, indent=2) + "\n").encode())
    print("Local exact merged metadata activated; production unchanged; fresh bound PID", pid)
