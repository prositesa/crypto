"""Run INSIDE the runner container: hunt a failing example of one Hypothesis property test.

Usage: /opt/venv/bin/python -I /src/_wf/mutation/repro.py <node id> <profile> <attempts>

Runs the node under the given Hypothesis profile up to <attempts> times (fresh random draws each
time; the profile's database, if any, lives in /work/.cache) and prints the whole pytest output of
the first failing run, then stops. Prints REPRO-PASS when no attempt failed.
"""

import subprocess
import sys
import time

VENV_PYTHON = "/opt/venv/bin/python"


def main() -> int:
    node, profile, attempts = sys.argv[1], sys.argv[2], int(sys.argv[3])
    env = {
        "PATH": "/opt/venv/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/home/tester",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "HYPOTHESIS_PROFILE": profile,
    }
    for attempt in range(attempts):
        start = time.monotonic()
        done = subprocess.run(
            [VENV_PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=long",
             "--basetemp=/scratch/bt", "-o", "verbosity_assertions=2", node],
            cwd="/work", env=env, capture_output=True, text=True, check=False,
        )  # fmt: skip
        seconds = round(time.monotonic() - start, 1)
        print(f"ATTEMPT {attempt} exit {done.returncode} {seconds} s", flush=True)
        if done.returncode != 0:
            print("REPRO-FAIL-OUTPUT-BEGIN", flush=True)
            print(done.stdout[-20000:], flush=True)
            print(done.stderr[-4000:], flush=True)
            print("REPRO-FAIL-OUTPUT-END", flush=True)
            return 0
    print("REPRO-PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
