"""Static cache verification only; use the immutable delivered consumer and helper."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r2"
CONTEXT = CANON / ".cache/integration/frozen/PREP-P6-CORETRADE-16732"
TARGET = ROOT / "src/trader/sys/service/server.py"
EVENTS = CANON / ".cache/integration/p6-trade-market-01a20b61/delivery-v2/source/src/trader/marketdata/events.py"
HELPER = CONTEXT / "src/trader_domain/trade_page_budget.py"
if HELPER.exists():
    raise RuntimeError("Preserve existing static-context source")
helper = subprocess.run(["git", "-C", str(CANON), "show", "7199ce179dd07f99a7b2a889dd6ae715e57195c7:src/trader_domain/trade_page_budget.py"], check=True, capture_output=True).stdout
HELPER.write_bytes(helper)
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
reports = []
source = TARGET.read_bytes()
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", "src/trader/sys/service/server.py", "-"]
    if operation == "format":
        argv.insert(2, "--check")
    run = subprocess.run(argv, cwd=CONTEXT, input=source, capture_output=True, timeout=60)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--shadow-file", "src/trader/sys/service/server.py", str(TARGET), "--shadow-file", "src/trader/marketdata/events.py", str(EVENTS), "src/trader/sys/service/server.py", "src/trader_domain/trade_page_budget.py"]
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=CONTEXT, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"grade": "STATIC_ONLY_RUNTIME_UNRUN", "reports": reports, "server_sha256": hashlib.sha256(source).hexdigest(), "helper_sha256": hashlib.sha256(helper).hexdigest(), "consumer_head": "16732e66448214042d1fd4c8aad155b402985760", "windows_product_tests_run": False}
(OUT / "results.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
for name in ("ruff-check.stdout.txt", "ruff-check.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt"):
    text = (OUT / name).read_text(encoding="utf-8", errors="replace")
    if text:
        print(name + "\n" + text[-8000:])
