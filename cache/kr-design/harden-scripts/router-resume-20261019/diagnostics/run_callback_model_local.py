"""Pinned local Linux execution; all container input mounts are read-only."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

ROOT = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
REL = HERE.relative_to(ROOT).as_posix()
COMMON = ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
          "--mount", f"type=bind,src={ROOT / '.cache/recorder'},dst=/repo/.cache/recorder,readonly",
          "--mount", f"type=bind,src={HERE},dst=/repo/{REL},readonly",
          "--mount", f"type=bind,src={ROOT / '.venv/Lib/site-packages/websockets'},dst=/vendor/websockets,readonly",
          "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/repo",
          "--env", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "python", "-I", "-B"]


def main():
    files = [HERE / n for n in ("websockets_callback_model.py", "test_websockets_callback_model.py")]
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    receipt = {"image": IMAGE, "inputs": before, "runs": []}
    for name, tail in [("focused", [f"/repo/{REL}/test_websockets_callback_model.py", "-v"]),
                       ("full-model", [f"/repo/{REL}/websockets_callback_model.py", "--repeat", "3"])]:
        argv = COMMON + tail
        start = time.time_ns()
        p = subprocess.run(argv, capture_output=True, timeout=60)
        item = {"name": name, "argv": argv, "started_rt_ns": start, "finished_rt_ns": time.time_ns(),
                "exit_code": p.returncode, "stdout": p.stdout.decode("utf-8", errors="replace"),
                "stderr": p.stderr.decode("utf-8", errors="replace")}
        if name == "full-model" and p.returncode == 0:
            item["result"] = json.loads(item.pop("stdout"))
        receipt["runs"].append(item)
        out = HERE / "websockets-callback-local-v2-receipt.json"
        out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"name": name, "exit_code": p.returncode,
                          "elapsed_s": (item["finished_rt_ns"] - start) / 1e9,
                          "receipt": str(out)}), flush=True)
        if p.returncode:
            print(item["stderr"], flush=True)
            return p.returncode
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if before != after:
        raise RuntimeError("diagnostic inputs changed during execution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
