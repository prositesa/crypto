"""Capture exact source-freeze metadata, not live logs or product execution."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", required=True)
    parser.add_argument("--freeze-sha256", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--root-reported-freeze-awaited-before-host-launch", required=True, action="store_true")
    args = parser.parse_args()
    freeze_path = Path(args.freeze).resolve()
    output = (HERE / args.out).resolve()
    if not freeze_path.is_relative_to(HERE) or not output.is_relative_to(HERE) or output.exists():
        raise ValueError("exact cache freeze and new observation required")
    data = freeze_path.read_bytes()
    stat_before = freeze_path.stat()
    if sha(data) != args.freeze_sha256:
        raise ValueError("root's exact fresh freeze bytes required")
    freeze = json.loads(data)
    pins = freeze["pins"]
    git_prefix = ["git", "-c", "core.fsmonitor=false"]
    def git(*arguments):
        return subprocess.check_output([*git_prefix, *arguments], cwd=ROOT).decode().strip()
    paths = set(filter(None, git("ls-files", "-z").split("\0")))
    observed = {name: sha((ROOT / name).read_bytes()) for name in pins}
    if len(pins) != 966 or paths != set(pins) or observed != pins:
        raise ValueError("all966 tracked original paths/bytes must match fresh freeze")
    head, origin = git("rev-parse", "HEAD"), git("rev-parse", "origin/main")
    if head != origin or head != freeze["head"] or head != freeze["origin"] or git("status", "--porcelain") != freeze["status"]:
        raise ValueError("exact published root/source state required")
    if freeze_path.stat().st_mtime_ns != stat_before.st_mtime_ns or sha(freeze_path.read_bytes()) != args.freeze_sha256:
        raise ValueError("freeze changed during observation")
    seconds, nanos = divmod(stat_before.st_mtime_ns, 1_000_000_000)
    last_write = datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f".{nanos:09d}Z"
    receipt = {
        "schema": "same-r11-stage-a-fullgate-freeze-independent-observation-v1",
        "reviewer": "/root/fee_source_review",
        "scope": "Stdlib read/hash and read-only git only; no test/product imports or execution, live log reads, test rerun or tracked edits.",
        "run": str(ROOT / ".cache/linux-gate/R11-STAGE-A-CONFIG/run-0002"),
        "freeze_path": str(freeze_path), "freeze_sha256": sha(data), "freeze_files": len(pins),
        "freeze_last_write_ns": stat_before.st_mtime_ns, "freeze_last_write_utc": last_write,
        "head": head, "origin": origin, "all966_exact_at_observation": observed == pins and paths == set(pins),
        "gate_source_sha256": pins["scripts/linux_gate.py"],
        "root_reported_freeze_exit0_awaited_before_host_launch": args.root_reported_freeze_awaited_before_host_launch,
        "host_process_barrier_independently_observed": False,
        "root_report_source": "Root coordination message reports explicitly awaiting freeze terminal exit0 before launching gate exec18891; this observer does not independently inspect host process ordering.",
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "boundary": "Filesystem mtime will be compared with raw pre-snapshot software UTC after gate completion under the ordinary shared-host UTC assumption. No Docker daemon timing telemetry or universal concurrent-writer exclusion is claimed.",
    }
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "freeze_sha256": sha(data), "freeze_last_write_ns": stat_before.st_mtime_ns, "all966_exact": True}))


if __name__ == "__main__":
    main()
