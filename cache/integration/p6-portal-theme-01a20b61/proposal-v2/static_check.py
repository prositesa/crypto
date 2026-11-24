"""Static source-consumer checks only, with cache variants as shadow files."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/proposal-v2"
OUT = ROOT / "static"
OUT.mkdir(exist_ok=False)
paths = ("src/trader_dash/assets.py", "src/trader_dash/app.py", "tests/unit/dash/test_http_static.py")
reports = []
for name in paths:
    source = (ROOT / "prepared" / name).read_bytes()
    for operation in ("check", "format"):
        argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", name, "-"]
        if operation == "format":
            argv.insert(2, "--check")
        run = subprocess.run(argv, cwd=REPO, input=source, capture_output=True, timeout=60)
        stem = name.replace("/", "__") + "-" + operation
        (OUT / (stem + ".stdout.txt")).write_bytes(run.stdout)
        (OUT / (stem + ".stderr.txt")).write_bytes(run.stderr)
        reports.append({"path": name, "tool": "ruff-" + operation, "exit": run.returncode})
        if run.returncode:
            print(run.stdout.decode("utf-8", errors="replace")[-3000:])
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for name in paths:
    argv.extend(["--shadow-file", name, str(ROOT / "prepared" / name)])
argv.extend(paths)
environment = dict(os.environ)
environment["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=REPO, env=environment, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"tool": "strict-mypy-shadow3", "exit": run.returncode})
if run.returncode:
    print(run.stdout.decode("utf-8", errors="replace")[-5000:])
proof = {"status": "STATIC_SHADOW_ONLY_RUNTIME_UNRUN", "base": "5284c8f038ff469b2bb88ed15a385cbc4ca0495d", "manifest_sha256": hashlib.sha256((ROOT / "MANIFEST.json").read_bytes()).hexdigest(), "reports": reports, "windows_product_tests": False, "linux_jobs": 0, "browser_render": False}
(ROOT / "STATIC.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    raise RuntimeError("Preserve static failure; no ready source adoption implied")
