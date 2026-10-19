"""Capture the approved migration using ONLY the existing synchronizer deployment path."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def main():
    receipt_file = HERE / "split-deployment.json"
    assert not receipt_file.exists()
    preflight = subprocess.run([sys.executable, "-I", str(HERE / "record_live_baseline.py"),
                               "immediate-split-preflight"], cwd=REPO, capture_output=True)
    (HERE / "split-preflight.log").write_bytes(preflight.stdout + preflight.stderr)
    assert preflight.returncode == 0, "read-only preflight failed"
    baseline = json.loads((HERE / "immediate-split-preflight-live-baseline.json").read_bytes())
    backup = baseline["unrelated_tape_backup"]
    assert backup["age_s"] > 1800 and backup["ctime_ns"] == 1792412740160924342
    assert backup["sha256"] == "01bee85aa8dc467cb0d2c2942d70046a1934acda8d70a817e034a9ef80a5c2b8"
    command = [sys.executable, "-I", "scripts/sync_state.py", "deploy", "--yes", "--only",
               "restart_recorder", "start_recorder", "xv_tops", "xv_replay", "xv_split_replay"]
    receipt = {"command": command, "cwd": str(REPO), "started_utc": dt.datetime.now(dt.UTC).isoformat(),
               "preflight": "immediate-split-preflight-live-baseline.json"}
    receipt_file.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Deploying reviewed dependent split group through sync_state.py", flush=True)
    with (HERE / "split-deployment.log").open("wb") as output:
        done = subprocess.run(command, cwd=REPO, stdout=output, stderr=subprocess.STDOUT, timeout=1800)
    receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
    receipt_file.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Synchronizer split deployment exit={done.returncode}; see split-deployment.log", flush=True)
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
