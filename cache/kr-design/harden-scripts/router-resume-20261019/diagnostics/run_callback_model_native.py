"""Reviewed callback model through SSH stdin; no remote artifact is created."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import shlex
import subprocess
import time

HERE = Path(__file__).resolve().parent
SCRIPT_SHA = "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855"


def main():
    script = HERE / "websockets_callback_model.py"
    code = script.read_bytes()
    if hashlib.sha256(code).hexdigest() != SCRIPT_SHA:
        raise ValueError("reviewed diagnostic bytes changed")
    helpers = {}
    for name in ("websockets_callback_model.py", "test_websockets_callback_model.py",
                 "run_callback_model_local.py", "run_callback_model_native.py",
                 "websockets17-module-pins.json", "websockets-callback-local-v2-receipt.json"):
        raw = (HERE / name).read_bytes()
        helpers[name] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = HERE / f"websockets-callback-native-{stamp}.json"
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-",
                          "--layout", "router", "--repeat", "3"])
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"),
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
            "--", "trader@172.31.0.2", command]
    start = time.time_ns()
    try:
        proc = subprocess.run(argv, input=code, capture_output=True, timeout=60)
        exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code, stdout, stderr = None, exc.stdout or b"", exc.stderr or b""
    result = {"schema": "websockets-callback-native-receipt-v1", "argv": argv,
              "helpers": helpers, "stdin_sha256": SCRIPT_SHA, "started_rt_ns": start,
              "finished_rt_ns": time.time_ns(), "ssh_exit_code": exit_code,
              "stdout": stdout.decode("utf-8", errors="replace"),
              "stderr": stderr.decode("utf-8", errors="replace"),
              "scope": "Actual ARM parser/Assembler model only; no live chunks, TLS/full pipeline or causality evidence."}
    if exit_code == 0:
        try:
            result["remote"] = json.loads(stdout)
        except ValueError as exc:
            result["parse_error"] = str(exc)
    with destination.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    summary = {"receipt": str(destination), "receipt_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
               "ssh_exit_code": exit_code, "stderr": result["stderr"]}
    remote = result.get("remote")
    if remote:
        summary.update({"machine": remote["machine"], "probe_cpu_s": remote["probe_cpu_s"],
                        "source_sha256": remote["source_sha256"], "frame_bundle_sha256": remote["frame_bundle_sha256"],
                        "cases": [{"chunk_bytes": c["model_chunk_bytes"],
                                   "statistics_ms": c["statistics_ms"],
                                   "frames_each": [t["frames_received"] for t in c["trials"]],
                                   "max_queue": max(t["max_queued_frames_after_callback"] for t in c["trials"])}
                                  for c in remote["cases"]]})
    print(json.dumps(summary, separators=(",", ":")))
    return 0 if exit_code == 0 and remote else 1


if __name__ == "__main__":
    raise SystemExit(main())
