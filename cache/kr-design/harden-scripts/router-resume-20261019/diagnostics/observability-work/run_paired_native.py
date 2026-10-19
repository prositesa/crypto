"""Reviewed-source AB/BA callback model through stdin; no remote files or sockets."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import shlex
import subprocess
import time

HERE = Path(__file__).resolve().parent
PINS = {"xv_tops.py": "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d",
        "paired_callback_overhead.py": "24acd225fbfced08afbc58fb8a1bc66c74df360d9e7862306e65d31304a69bbe",
        "websockets_callback_model.py": "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    inputs = {}
    for name, expected in PINS.items():
        path = HERE.parent / name if name == "websockets_callback_model.py" else HERE / name
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("reviewed input bytes changed: " + name)
        inputs[name] = raw
    payload = ("EMBEDDED_MODEL = " + repr(inputs["websockets_callback_model.py"]) + "\n"
               "EMBEDDED_CANDIDATE = " + repr(inputs["xv_tops.py"]) + "\n"
               "exec(compile(" + repr(inputs["paired_callback_overhead.py"]) + ", '<paired model>', 'exec'))\n").encode()
    compile(payload, "<reviewed stdin bootstrap>", "exec")
    meta = {"inputs": PINS, "stdin_sha256": hashlib.sha256(payload).hexdigest(), "stdin_bytes": len(payload),
            "helper_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    if args.prepare_only:
        print(json.dumps(meta))
        return 0
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2",
            shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-", "--layout", "router"])]
    start = time.time_ns()
    try:
        proc = subprocess.run(argv, input=payload, capture_output=True, timeout=60)
        exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code, stdout, stderr = None, exc.stdout or b"", exc.stderr or b""
    result = dict(meta, schema="binance-observer-native-overhead-receipt-v1", argv=argv,
                  started_rt_ns=start, finished_rt_ns=time.time_ns(), ssh_exit_code=exit_code,
                  stdout=stdout.decode("utf-8", errors="replace"), stderr=stderr.decode("utf-8", errors="replace"))
    if exit_code == 0:
        try:
            result["remote"] = json.loads(stdout)
        except ValueError as exc:
            result["parse_error"] = str(exc)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = HERE / ("paired-native-" + stamp + ".json")
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"receipt": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                      "ssh_exit_code": exit_code, "stderr": result["stderr"],
                      "machine": result.get("remote", {}).get("machine"),
                      "summary": result.get("remote", {}).get("summary")}))
    return 0 if exit_code == 0 and result.get("remote") else 1


if __name__ == "__main__":
    raise SystemExit(main())
