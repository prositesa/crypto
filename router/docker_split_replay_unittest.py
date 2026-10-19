"""Offline deployment check, binding staged split-replay bytes to reviewed bytes."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
ROOT = Path(__file__).resolve().parents[2]
RECORDER = ROOT / ".cache/recorder"
RESUME = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019"
TEST = "/repo/.cache/kr-design/harden-scripts/router-resume-20261019/split-replay-work/test_xv_split_replay.py"


def main():
    pairs = [(RECORDER / "xv_split_replay.py", RESUME / "split-replay-work/xv_split_replay.py"),
             (RECORDER / "xv_tops.py", RESUME / "split-work/xv_tops.py"),
             (RECORDER / "xv_replay_frames.json", RESUME / "harness-work/xv_replay_frames.json")]
    for staged, reviewed in pairs:
        try:
            raw = staged.read_bytes()
            assert raw == reviewed.read_bytes(), "bytes differ from reviewed shadow"
        except (OSError, AssertionError) as exc:
            print(f"docker_split_replay_unittest: {staged.name}: {exc}", file=sys.stderr)
            return 1
        print(f"matched {staged.name}: {hashlib.sha256(raw).hexdigest()}", flush=True)
    command = ["docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
               "-v", f"{RECORDER}:/repo/.cache/recorder:ro",
               "-v", f"{RESUME}:/repo/.cache/kr-design/harden-scripts/router-resume-20261019:ro",
               IMAGE, "python", "-I", "-B", TEST]
    try:
        return subprocess.run(command, env=dict(os.environ, MSYS_NO_PATHCONV="1"), timeout=120).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"docker_split_replay_unittest: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
