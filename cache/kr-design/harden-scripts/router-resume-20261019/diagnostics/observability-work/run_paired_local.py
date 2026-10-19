from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import subprocess
import time

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("callback_wrapper", HERE.parent / "run_callback_model_local.py")
wrapper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wrapper)
relative = HERE.relative_to(Path.cwd()).as_posix()
argv = wrapper.COMMON + [f"/repo/{relative}/paired_callback_overhead.py"]
start = time.time_ns()
p = subprocess.run(argv, capture_output=True, timeout=60)
result = {"schema": "binance-observer-local-overhead-receipt-v1", "argv": argv,
          "inputs": {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                     for name in ("xv_tops.py", "paired_callback_overhead.py", "run_paired_local.py")},
          "started_rt_ns": start, "finished_rt_ns": time.time_ns(), "exit_code": p.returncode,
          "stdout": p.stdout.decode("utf-8", errors="replace"), "stderr": p.stderr.decode("utf-8", errors="replace")}
if p.returncode == 0:
    result["remote"] = json.loads(p.stdout)
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
out = HERE / ("paired-local-" + stamp + ".json")
with out.open("x", encoding="utf-8") as handle:
    json.dump(result, handle, indent=2)
    handle.write("\n")
print(json.dumps({"receipt": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                  "exit_code": p.returncode, "stderr": result["stderr"],
                  "summary": result.get("remote", {}).get("summary")}))
raise SystemExit(p.returncode)
