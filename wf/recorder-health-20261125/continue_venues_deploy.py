"""Continue the observed r16 install failure through the original locked dispatcher.

No activation, metadata promotion, forced hash, custom restart or data mutation is
performed here. The original engine rechecks the selected qualified entry.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/okx-funding-batch-20261125"
PINS = {
    CANON / ".cache/sync-router/public_release_receipts.py": "87b441af6ebd1d10871da2e8418c1a9669d2426fe9fd57f7dce6fb78b184ea17",
    CANON / ".cache/sync-router/manifest.json": "58a1dd18fdf832f552604e0b13f69b4e728c37321cb389b70c8db03830231211",
    AREA / "qualified-release.json": "4e7886543961df10e063a357210bf35eade15a09702db77cdd482a47779a35a4",
    AREA / "official-deploy-r16-deployment-result.json": "efe0c293ca12a7bc41cf7a3428c7adc0f45ae85e6fcb2284679808dd4143e8a1",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("label")
parser.add_argument("--runtime", type=Path, required=True)
parser.add_argument("--ssh-status", type=Path, required=True)
args = parser.parse_args()
assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,79}", args.label)
result_path = AREA / (args.label + "-deployment-result.json")
assert not result_path.exists()
runtime_body = args.runtime.read_bytes()
status_body = args.ssh_status.read_bytes()
runtime_sha = hashlib.sha256(runtime_body).hexdigest()
status_sha = hashlib.sha256(status_body).hexdigest()
runtime, status = json.loads(runtime_body), json.loads(status_body)
assert status["code"] == 0 and status["capture_executed"] is True and status["valid_packet"] is True
assert status["output_sha256"] == runtime_sha
assert runtime["kind"] == "VENUES_BOUNDED_READONLY_RUNTIME" and runtime["uid"] == 1000
assert runtime["known_worker_slots"] == 13 and len(runtime["known_worker_preservation"]) == 13
assert all(row["status"] == "PRESERVED" for row in runtime["known_worker_preservation"])
assert not runtime["venues_enabled"]["unknown_tokens"]
assert set(runtime["venues_enabled"]["known_enabled"]) == {"okx", "bybit", "kraken"}
source = {"venues.py": "cb4dd7297ebaee15c5c2765fb2a86e68ee7a339a23b215262c225fd75d83527e",
          "start-venues.sh": "685b46ca56df8166c77b7b4e7aa51bb86b8e14ab9219072994e1caa88e9cd7ac",
          "restart-venues.sh": "34b8861e13d8b3a64563f6cb281fb19657a402e416d55ad8c9d6b2201c6f869f"}
assert all(runtime["source"][name]["sha256"] == expected for name, expected in source.items())
owners = runtime["venues_owners"]
assert len(owners) == 2 and {row["path"] for row in owners} == {"/data/archive/.venues-loop.lock", "/data/archive/.venues.lock"}
loop = next(row for row in owners if row["path"] == "/data/archive/.venues-loop.lock")
assert loop["status"] == "POSITIVE_CURRENT_OWNER" and loop["known_full_argv"] is True and loop["standalone_session"] is True
worker = loop["process"]
assert worker["uid"] == 1000 and worker["same_birth_at_recheck"] is True and worker["ppid"] == 1
assert worker["argv"] == ["/data/recorder/venv/bin/python", "-I", "/data/archive/venues.py", "loop"]
assert worker["pid"] == worker["sid"] == worker["pgrp"]
assert any(row["path"] == loop["path"] and row["flock_write"] for row in worker["locks"])
# Idle work is not called free. The unchanged restarter rechecks real resource holders.
work = next(row for row in owners if row["path"] == "/data/archive/.venues.lock")
if work["status"] == "POSITIVE_CURRENT_OWNER":
    assert work["known_full_argv"] is True and work["process"]["uid"] == 1000
    assert work["process"]["same_birth_at_recheck"] is True

spec = importlib.util.spec_from_file_location("venues_continue_original_sync", CANON / "scripts/sync_state.py")
assert spec is not None and spec.loader is not None
sync = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sync
spec.loader.exec_module(sync)
host = sync.Host()
context = sync.make_context(CANON, runner=host.runner, environ=host.environ,
                            home=host.home, system=host.system, create=False)
with sync.held_lock(context, sync.LOCK_WAIT_S, break_lock=False):
    assert all(sha(path) == expected for path, expected in PINS.items())
    assert sha(args.runtime) == runtime_sha and sha(args.ssh_status) == status_sha
    assert 0 <= time.time_ns() // 1_000_000 - runtime["observed_ms"] <= 120_000
    previous = json.loads((AREA / "official-deploy-r16-deployment-result.json").read_bytes())
    assert previous["code"] == 1 and previous["official_call_returned"] is True
    assert any(line.startswith("venues: install failed:") for line in previous["lines"])
    original_args = sync.build_parser().parse_args(["deploy", "--yes", "--only", "venues"])
    print("START original official deployment continuation; selected venues; observed loop", worker["pid"], flush=True)
    code, lines = sync.locked_command(context, original_args, host)
    result = {"head": "4344ad828cddda6e42608fc4c7492efad494cfdf",
              "merged_commit": "06c8843f86eea5faaaa8defa3f8185dd6c1112e4",
              "runtime_sha256": runtime_sha, "ssh_status_sha256": status_sha,
              "old_loop_pid": worker["pid"], "selected_deploy_order": ["venues"],
              "official_command": ["deploy", "--yes", "--only", "venues"],
              "resumes_actual_failed_result_sha256": PINS[AREA / "official-deploy-r16-deployment-result.json"],
              "code": code, "lines": lines, "official_call_returned": True}
    with result_path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
for line in lines:
    sync.emit(line)
raise SystemExit(code)
