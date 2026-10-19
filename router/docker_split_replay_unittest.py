"""Offline deployment check, binding staged split-replay bytes to reviewed bytes."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
ROOT = Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name == "sync-router" else Path(__file__).resolve().parents[6]
RECORDER = ROOT / ".cache/recorder"
RESUME = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019"
TEST = "/repo/.cache/kr-design/harden-scripts/router-resume-20261019/diagnostics/report-counter-work/harness/test_xv_split_replay.py"


def main():
    pairs = [(RECORDER / "xv_split_replay.py", RESUME / "diagnostics/report-counter-work/harness/xv_split_replay.py"),
             (RECORDER / "xv_tops.py", RESUME / "diagnostics/report-counter-work/xv_tops.py"),
             (RECORDER / "xv_replay_frames.json", RESUME / "harness-work/xv_replay_frames.json")]
    for staged, reviewed in pairs:
        try:
            raw = staged.read_bytes()
            assert raw == reviewed.read_bytes(), "bytes differ from reviewed shadow"
        except (OSError, AssertionError) as exc:
            print(f"docker_split_replay_unittest: {staged.name}: {exc}", file=sys.stderr)
            return 1
        print(f"matched {staged.name}: {hashlib.sha256(raw).hexdigest()}", flush=True)
    # Same explicit receive-API test double as the existing replay test suite.
    # These are behavior checks; deployed native checks use installed websockets17.2.
    bootstrap = ("import faulthandler,pathlib,runpy,sys; "
                 "deps=pathlib.Path('/tmp/split-replay-test-deps'); deps.mkdir(); "
                 "stub=pathlib.Path('/repo/.cache/recorder/tests/stub/websockets.py').read_bytes(); "
                 "(deps/'websockets.py').write_bytes(stub+b'\\n__version__ = \\\"17.2\\\"\\n'); "
                 "sys.path.insert(0,str(deps)); faulthandler.dump_traceback_later(90,exit=True); "
                 "sys.argv=[sys.argv[1]]; runpy.run_path(sys.argv[0],run_name='__main__')")
    command = ["docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
               "-v", f"{RECORDER}:/repo/.cache/recorder:ro",
               "-v", f"{RESUME}:/repo/.cache/kr-design/harden-scripts/router-resume-20261019:ro",
               IMAGE, "python", "-I", "-B", "-c", bootstrap, TEST]
    try:
        return subprocess.run(command, env=dict(os.environ, MSYS_NO_PATHCONV="1"), timeout=120).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"docker_split_replay_unittest: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
