"""Capture reviewed64/16 comparative diagnostic; installed source stays byte-identical."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
SHA = "426289ea5f3610ad445135f5d87abadb9da993b0367c2ce9800f9b090d5b55f9"


def main():
    raw = (HERE / "diagnostics/binance-yield-work/native_dayfile_burst.py").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SHA
    folder = HERE / "diagnostics/native-dayfile-burst"
    folder.mkdir(exist_ok=False)
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-"])
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    receipt = {"command": argv, "stdin_sha256": SHA, "started_utc": dt.datetime.now(dt.UTC).isoformat()}
    with (folder / "stdout.json").open("wb") as out, (folder / "stderr.log").open("wb") as err:
        done = subprocess.run(argv, input=raw, stdout=out, stderr=err, timeout=180)
    receipt.update(exit=done.returncode, finished_utc=dt.datetime.now(dt.UTC).isoformat())
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if done.returncode == 0:
        result = json.loads((folder / "stdout.json").read_bytes())
        print(json.dumps({"exit": done.returncode, "cases": [{key: row[key] for key in
            ("binance_yield_every", "received", "processed", "sampler_p99_ms", "sampler_max_ms", "delivery_s", "cpu_s", "semantic_top_sha256", "top_rows_readback", "reserve_guard", "task_errors")}
            for row in result["cases"]]}, indent=2))
    else:
        print(f"Native comparative diagnostic exit={done.returncode}; original stderr retained")
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
