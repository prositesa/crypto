"""Read-only native installed-source hash inventory, through reviewed stdin."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

HERE = Path(__file__).resolve().parent
EXPECTED = "f67d2ed11390275d5db0672cec856d77dd6821f25a26d23a149f367cd26e7179"
code = (HERE / "websockets_module_inventory.py").read_bytes()
if hashlib.sha256(code).hexdigest() != EXPECTED:
    raise ValueError("reviewed module-inventory code changed")
argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2",
        shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-"])]
start = time.time_ns()
proc = subprocess.run(argv, input=code, capture_output=True, timeout=30)
receipt = {"schema": "websockets17-native-module-inventory-receipt-v1", "argv": argv,
           "stdin_sha256": EXPECTED, "helper_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "started_rt_ns": start, "finished_rt_ns": time.time_ns(), "ssh_exit_code": proc.returncode,
           "stdout": proc.stdout.decode("utf-8", errors="replace"),
           "stderr": proc.stderr.decode("utf-8", errors="replace")}
if proc.returncode == 0:
    receipt["remote"] = json.loads(proc.stdout)
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
out = HERE / f"websockets-module-native-{stamp}.json"
with out.open("x", encoding="utf-8") as handle:
    json.dump(receipt, handle, indent=2)
    handle.write("\n")
remote = receipt.get("remote", {})
print(json.dumps({"receipt": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                  "ssh_exit_code": proc.returncode, "modules": len(remote.get("modules", {})),
                  "all_raw_equal": remote.get("all_raw_equal"), "all_lf_equal": remote.get("all_lf_equal"),
                  "total_bytes_read": remote.get("total_bytes_read"), "stderr": receipt["stderr"]}))
raise SystemExit(proc.returncode)
