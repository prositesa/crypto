"""Activate reviewed venues metadata, then call the unchanged official deploy once."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/okx-funding-batch-20261125"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def publish(path, value):
    body = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    temporary = path.with_name(path.name + ".venues-funding-owned-tmp")
    with temporary.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--merged-commit", required=True)
parser.add_argument("--runtime", type=Path, required=True)
parser.add_argument("--ssh-status", type=Path, required=True)
args = parser.parse_args()
proof = read(AREA / "metadata-candidate-proof.json")
guard = AREA / "public_release_receipts.candidate.py"
manifest = AREA / "manifest.candidate.json"
active_guard = CANON / ".cache/sync-router/public_release_receipts.py"
active_manifest = CANON / ".cache/sync-router/manifest.json"
assert sha(guard) == proof["candidate_guard_sha256"]
assert sha(manifest) == proof["candidate_manifest_sha256"]
assert sha(active_guard) == proof["original_guard_sha256"]
assert sha(active_manifest) == proof["original_manifest_sha256"]
config = read(AREA / "qualified-release.pending.json")
assert sha(AREA / "qualified-release.pending.json") == proof["pending_release_sha256"]
head = config["qualified_head"]
assert head == proof["head"] and len(head) == 40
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
assert sha(review_path) == config["review"]["sha256"]
assert review["head"] == head and review["status"] == "CLOSED0_SOURCE_REVIEW_ONLY" and not review["findings"]
config["merged_commit"] = args.merged_commit
config["status"] = "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED"
runtime_body = args.runtime.read_bytes()
runtime_sha = hashlib.sha256(runtime_body).hexdigest()
runtime = json.loads(runtime_body)
status_body = args.ssh_status.read_bytes()
status_sha = hashlib.sha256(status_body).hexdigest()
status = json.loads(status_body)
assert status["code"] == 0 and status["capture_executed"] is True and status["valid_packet"] is True
assert status["output_sha256"] == runtime_sha
assert runtime["kind"] == "VENUES_BOUNDED_READONLY_RUNTIME" and runtime["uid"] == 1000
assert runtime["known_worker_slots"] == 13 and len(runtime["known_worker_preservation"]) == 13
assert all(row["status"] == "PRESERVED" for row in runtime["known_worker_preservation"])
assert not runtime["venues_enabled"]["unknown_tokens"]
assert set(runtime["venues_enabled"]["known_enabled"]) == {"okx", "bybit", "kraken"}
expected_source = {"venues.py": "cb4dd7297ebaee15c5c2765fb2a86e68ee7a339a23b215262c225fd75d83527e",
                   "start-venues.sh": "685b46ca56df8166c77b7b4e7aa51bb86b8e14ab9219072994e1caa88e9cd7ac",
                   "restart-venues.sh": "34b8861e13d8b3a64563f6cb281fb19657a402e416d55ad8c9d6b2201c6f869f"}
assert all(runtime["source"][name]["sha256"] == expected for name, expected in expected_source.items())
owners = runtime["venues_owners"]
assert len(owners) == 2 and {row["path"] for row in owners} == {"/data/archive/.venues-loop.lock", "/data/archive/.venues.lock"}
loop = next(row for row in owners if row["path"] == "/data/archive/.venues-loop.lock")
assert loop["status"] == "POSITIVE_CURRENT_OWNER" and loop["known_full_argv"] is True and loop["standalone_session"] is True
worker = loop["process"]
assert worker["uid"] == 1000 and worker["same_birth_at_recheck"] is True
assert worker["argv"] == ["/data/recorder/venv/bin/python", "-I", "/data/archive/venues.py", "loop"]
assert worker["pid"] == worker["sid"] == worker["pgrp"] and worker["ppid"] == 1
assert any(lock["path"] == loop["path"] and lock["flock_write"] for lock in worker["locks"])
# Work can be idle and retain the loop's PID: do not turn unknown into free/absence.
# The unchanged original restarter performs its own current two-resource holder checks.
work = next(row for row in owners if row["path"] == "/data/archive/.venues.lock")
if work["status"] == "POSITIVE_CURRENT_OWNER":
    assert work["known_full_argv"] is True and work["process"]["uid"] == 1000
    assert work["process"]["same_birth_at_recheck"] is True
    assert all(lock["path"] == work["path"] for lock in work["process"]["locks"])
document = read(manifest)
assert document["auto_deploy"] is False and len(document["entries"]) == 21
selected = proof["selected_deploy_order"]
assert selected == ["venues"]
assert [entry["name"] for entry in document["entries"] if entry["name"] in selected] == selected
spec = importlib.util.spec_from_file_location("venues_funding_original_sync", CANON / "scripts/sync_state.py")
assert spec is not None and spec.loader is not None
sync = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sync
spec.loader.exec_module(sync)
host = sync.Host()
context = sync.make_context(CANON, runner=host.runner, environ=host.environ,
                            home=host.home, system=host.system, create=False)
with sync.held_lock(context, sync.LOCK_WAIT_S, break_lock=False):
    assert sha(guard) == proof["candidate_guard_sha256"]
    assert sha(manifest) == proof["candidate_manifest_sha256"]
    assert sha(AREA / "qualified-release.pending.json") == proof["pending_release_sha256"]
    assert sha(active_guard) == proof["original_guard_sha256"]
    assert sha(active_manifest) == proof["original_manifest_sha256"]
    assert sha(args.runtime) == runtime_sha
    assert sha(args.ssh_status) == status_sha
    assert sha(CANON / ".cache/integration/oi-recovery-20261125/qualified-release.json") == proof["previous_release_sha256"]
    assert 0 <= time.time_ns() // 1_000_000 - runtime["observed_ms"] <= 120_000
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
    publish(AREA / "qualified-release.json", config)
    subprocess.run([sys.executable, "-I", str(guard)], check=True, cwd=CANON, timeout=60)
    assert sha(active_guard) == proof["original_guard_sha256"]
    assert sha(active_manifest) == proof["original_manifest_sha256"]
    assert sha(guard) == proof["candidate_guard_sha256"]
    assert sha(manifest) == proof["candidate_manifest_sha256"]
    publish(active_guard, guard.read_bytes())
    publish(active_manifest, document)
    publish(AREA / "metadata-activation.json", {"head": head, "merged_commit": args.merged_commit,
        "guard_sha256": sha(active_guard), "manifest_sha256": sha(active_manifest),
        "runtime_sha256": runtime_sha, "ssh_status_sha256": status_sha,
        "old_loop_pid": worker["pid"], "work_preflight_status": work["status"], "production_changed": False})
    official_args = sync.build_parser().parse_args(["deploy", "--yes", "--only", *selected])
    print("START original official sync_state deploy; selected", selected,
          "fresh observed loop PID", worker["pid"], flush=True)
    code, lines = sync.locked_command(context, official_args, host)
    publish(AREA / "deployment-result.json", {"head": head, "merged_commit": args.merged_commit,
        "runtime_sha256": runtime_sha, "ssh_status_sha256": status_sha,
        "old_loop_pid": worker["pid"], "selected_deploy_order": selected,
        "official_command": ["deploy", "--yes", "--only", *selected],
        "code": code, "lines": lines, "official_call_returned": True})
for line in lines:
    sync.emit(line)
raise SystemExit(code)
