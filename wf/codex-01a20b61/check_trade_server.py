"""Static-only check of the held public-server cache; imports no product code."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r1"
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-C46"
TARGET = ROOT / "src/trader/sys/service/server.py"
EVENTS = CANON / ".cache/integration/p6-trade-market-01a20b61/delivery-v2/source/src/trader/marketdata/events.py"
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
original = TARGET.read_bytes()
ruff = CANON / ".venv/Scripts/ruff.exe"
reports = []
for operation in ("check", "format"):
    argv = [str(ruff), operation, "--no-cache", "--stdin-filename", "src/trader/sys/service/server.py", "-"]
    if operation == "format":
        argv.insert(2, "--check")
    result = subprocess.run(argv, cwd=CONTEXT, input=original, capture_output=True, timeout=60)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(result.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(result.stderr)
    reports.append({"name": operation, "exit": result.returncode})
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--shadow-file", "src/trader/sys/service/server.py", str(TARGET), "--shadow-file", "src/trader/marketdata/events.py", str(EVENTS), "src/trader/sys/service/server.py"]
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
result = subprocess.run(argv, cwd=CONTEXT, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(result.stdout)
(OUT / "mypy.stderr.txt").write_bytes(result.stderr)
reports.append({"name": "mypy", "exit": result.returncode})
proof = {"status": "STATIC_ONLY_RUNTIME_UNRUN", "reports": reports, "server_sha256": hashlib.sha256(original).hexdigest(), "windows_product_tests_run": False, "argv": argv}
(OUT / "results.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof["reports"]))
for name in ("ruff-check.stdout.txt", "ruff-check.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt"):
    text = (OUT / name).read_text(encoding="utf-8", errors="replace")
    if text:
        print(name + "\n" + text[-8000:])
