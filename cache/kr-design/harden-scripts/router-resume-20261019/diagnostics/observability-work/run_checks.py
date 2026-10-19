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
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
out = HERE / ("checks-" + stamp + ".json")
receipt = {"inputs": {n: hashlib.sha256((HERE / n).read_bytes()).hexdigest()
                      for n in ["xv_tops.py", "test_binance_observations.py", "run_checks.py"]}, "runs": []}
selfcheck = ("import sys,runpy;sys.path.insert(0,'/vendor');"
             f"sys.argv=['xv_tops.py','--selftest'];runpy.run_path('/repo/{relative}/xv_tops.py',run_name='__main__')")
for name, tail in [("focused", [f"/repo/{relative}/test_binance_observations.py", "-v"]),
                   ("source-selftest", ["-c", selfcheck])]:
    argv = wrapper.COMMON + tail
    start = time.time_ns()
    p = subprocess.run(argv, capture_output=True, timeout=60)
    row = {"name": name, "argv": argv, "started_rt_ns": start, "finished_rt_ns": time.time_ns(),
           "exit_code": p.returncode, "stdout": p.stdout.decode("utf-8", errors="replace"),
           "stderr": p.stderr.decode("utf-8", errors="replace")}
    receipt["runs"].append(row)
    out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"name": name, "exit_code": p.returncode, "receipt": str(out),
                      "stdout": row["stdout"], "stderr": row["stderr"]}), flush=True)
    if p.returncode:
        raise SystemExit(p.returncode)
