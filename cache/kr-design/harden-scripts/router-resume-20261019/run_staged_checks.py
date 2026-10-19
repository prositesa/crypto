"""Capture the exact mandatory deployment wrappers against staged canonical bytes."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RECORDER = REPO / ".cache/recorder"
WRAPPERS = {"recorder-report-counter": "docker_unittest.py", "baseline-report-counter": "docker_replay_unittest.py",
            "split-report-counter": "docker_split_replay_unittest.py",
            "recorder-report-counter-local": "docker_unittest.py", "baseline-report-counter-local": "docker_replay_unittest.py",
            "split-report-counter-local": "docker_split_replay_unittest.py",
            "recorder": "docker_unittest.py", "recorder-binance16": "docker_unittest.py", "baseline": "docker_replay_unittest.py",
            "split": "docker_split_replay_unittest.py"}


def main():
    failed = False
    for label in sys.argv[1:]:
        wrapper = REPO / ".cache/sync-router" / WRAPPERS[label]
        target = HERE / "tests" / ("staged-" + label)
        assert not target.with_suffix(".json").exists(), "keep earlier receipt; choose a new label after source changes"
        receipt = {"started_utc": dt.datetime.now(dt.UTC).isoformat(), "command": [sys.executable, "-I", str(wrapper)],
                   "cwd": str(RECORDER), "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
                   "inputs": {str(p.relative_to(RECORDER)): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sorted(RECORDER.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}}
        with target.with_suffix(".log").open("wb") as output:
            done = subprocess.run(receipt["command"], cwd=RECORDER, stdout=output, stderr=subprocess.STDOUT, timeout=1800)
        receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
        target.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(f"{label} mandatory staged wrapper exit={done.returncode}: {target.with_suffix('.log')}", flush=True)
        failed |= done.returncode != 0
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
