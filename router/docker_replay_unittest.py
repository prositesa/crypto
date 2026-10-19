"""Dedicated offline test leg for xv_replay.py and its captured-frame bundle; laptop only.

Only the canonical recorder and this resume's evidence folder are mounted, both read-only.
The deployed candidate bytes must equal the independently reviewed/tested report-counter shadow bytes.
No production source is copied or edited. The existing recorder test leg remains independent.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
ROOT = Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name == "sync-router" else Path(__file__).resolve().parents[6]
RECORDER = ROOT / ".cache/recorder"
RESUME = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019"
WORK = RESUME / "diagnostics/report-counter-work/harness"
TEST = "/repo/.cache/kr-design/harden-scripts/router-resume-20261019/diagnostics/report-counter-work/harness/test_xv_replay.py"


def main():
    pairs = [(RECORDER / "xv_replay.py", WORK / "xv_replay.py"),
             (RECORDER / "xv_tops.py", RESUME / "diagnostics/report-counter-work/xv_tops.py"),
             (RECORDER / "xv_replay_frames.json", RESUME / "harness-work/xv_replay_frames.json")]
    for candidate, reviewed in pairs:
        try:
            left, right = candidate.read_bytes(), reviewed.read_bytes()
        except OSError as exc:
            print(f"docker_replay_unittest: {candidate.name}: {exc}", file=sys.stderr)
            return 1
        if left != right:
            print(f"docker_replay_unittest: {candidate.name}: staged bytes differ from reviewed shadow", file=sys.stderr)
            return 1
        print(f"docker_replay_unittest: matched {candidate.name} sha256={hashlib.sha256(left).hexdigest()}", flush=True)
    argv = ["docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
            "-v", f"{RECORDER}:/repo/.cache/recorder:ro",
            "-v", f"{RESUME}:/repo/.cache/kr-design/harden-scripts/router-resume-20261019:ro",
            IMAGE, "python", "-I", "-B", TEST]
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    try:
        return subprocess.run(argv, env=env, timeout=90).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"docker_replay_unittest: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
