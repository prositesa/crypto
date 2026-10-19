"""Capture replay-tool-only deploy; no live recorder restart hook is involved."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def main():
    label = sys.argv[1]
    assert label.replace("-", "").isalnum()
    path = HERE / (label + "-deploy.json")
    assert not path.exists()
    command = [sys.executable, "-I", "scripts/sync_state.py", "deploy", "--yes", "--only", "xv_split_replay"]
    receipt = {"command": command, "started_utc": dt.datetime.now(dt.UTC).isoformat()}
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    with (HERE / (label + "-deploy.log")).open("wb") as stream:
        done = subprocess.run(command, cwd=REPO, stdout=stream, stderr=subprocess.STDOUT, timeout=600)
    receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Replay-only deployment exit={done.returncode}; {label}-deploy.log", flush=True)
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
