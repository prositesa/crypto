"""Run deployed two-process replay on arm64, preserving the full original receipt."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    label = sys.argv[1]
    if not label.replace("-", "").isalnum():
        raise ValueError("invalid label")
    folder = HERE / "arm64-split-replay" / label
    folder.mkdir(parents=True, exist_ok=False)
    command = "/data/recorder/venv/bin/python -I -B /data/recorder/xv_split_replay.py"
    argv = ["ssh", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"),
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "--", "trader@172.31.0.2", command]
    receipt = {"command": argv, "started_utc": dt.datetime.now(dt.UTC).isoformat()}
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Running actual arm64 simultaneous split replay: original aggregate720000 frames /120s", flush=True)
    with (folder / "stdout.json").open("wb") as out, (folder / "stderr.log").open("wb") as err:
        try:
            done = subprocess.run(argv, stdout=out, stderr=err, timeout=240)
            receipt["exit"] = done.returncode
        except subprocess.TimeoutExpired:
            receipt["exit"] = "TIMEOUT"
    receipt["finished_utc"] = dt.datetime.now(dt.UTC).isoformat()
    try:
        result = json.loads((folder / "stdout.json").read_bytes())
        (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        receipt["native120s_scoped_pass"] = (receipt["exit"] == 0 and result["pipeline_pass"]
            and set(result["workers"]) == {"kraken-btc-eth", "kraken-other"}
            and all(r["full_duration_arm64"] for r in result["workers"].values()))
        print(json.dumps({"exit": receipt["exit"], "pipeline_pass": result["pipeline_pass"],
            "aggregate_received": result["aggregate_received"], "aggregate_cpu_cores": result["aggregate_cpu_cores"],
            "problems": result["problems"], "workers": {name: {key: row.get(key) for key in
            ("received", "frames_required", "elapsed_s", "cpu_cores", "loop_p99_ms", "problems", "full_duration_arm64")}
            for name, row in result["workers"].items()}}, indent=2), flush=True)
    except (ValueError, KeyError, TypeError) as exc:
        receipt["parse_error"] = type(exc).__name__
        receipt["native120s_scoped_pass"] = False
    receipt["rc_kr4_acceptance"] = "INCOMPLETE:24h LIVE and scoped transport/storage/cascade exclusions remain"
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0 if receipt["native120s_scoped_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
