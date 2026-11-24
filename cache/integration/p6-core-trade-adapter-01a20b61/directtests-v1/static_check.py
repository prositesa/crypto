"""Static development checks only, never execute or import product/test bodies."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1"
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-16732"
TARGET = ROOT / "tests/unit/service/trade_core_native_controls.py"
parser = argparse.ArgumentParser()
parser.add_argument("label")
args = parser.parse_args()
OUT = ROOT / args.label
OUT.mkdir(exist_ok=False)
raw = TARGET.read_bytes()
reports = []
for name in ("trade_core_native_controls.py", "test_trade_core_dispatch.py"):
    relative = "tests/unit/service/" + name
    for operation in ("check", "format"):
        command = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", relative, "-"]
        if operation == "format":
            command.insert(2, "--check")
        run = subprocess.run(command, cwd=CONTEXT, input=(ROOT / relative).read_bytes(), capture_output=True, timeout=60)
        (OUT / f"{name}-ruff-{operation}.stdout.txt").write_bytes(run.stdout)
        (OUT / f"{name}-ruff-{operation}.stderr.txt").write_bytes(run.stderr)
        reports.append({"path": relative, "operation": operation, "exit": run.returncode})
        if operation == "check" and run.returncode:
            print(run.stdout.decode("utf-8", errors="replace")[-8000:])

command = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--config-file", str(CONTEXT / "pyproject.toml"),
           "--shadow-file", str(CONTEXT / "src/trader/sys/service/server.py"), str(ROOT.parent / "r3/src/trader/sys/service/server.py"),
           "--shadow-file", str(CONTEXT / "src/trader/marketdata/events.py"), str(CANON / ".cache/integration/p6-trade-market-01a20b61/delivery-v2/source/src/trader/marketdata/events.py"),
           "tests/unit/service/trade_core_native_controls.py", "tests/unit/service/test_trade_core_dispatch.py", "tests/unit/service/test_trade_wire_page_capacity.py"]
environment = dict(os.environ)
environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
environment["MYPYPATH"] = os.pathsep.join((str(CONTEXT / "src"), str(CONTEXT)))
run = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"operation": "mypy", "exit": run.returncode})
print(run.stdout.decode("utf-8", errors="replace")[-6000:])
print(run.stderr.decode("utf-8", errors="replace")[-1000:])
proof = {"status": "STATIC_ONLY_RUNTIME_UNRUN", "source_sha256": hashlib.sha256(raw).hexdigest(), "reports": reports, "product_tests_windows": False}
(OUT / "results.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
