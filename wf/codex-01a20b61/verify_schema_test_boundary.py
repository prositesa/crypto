"""Check the corrected metadata-only test contract without importing product code."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
OUT = CANON / ".cache/integration/p6-schema-export-01a20b61/boundary-test-static-v1"
OUT.mkdir(exist_ok=False)
path = "tests/unit/service/test_admin_reads.py"
unchanged = subprocess.run(["git", "-C", str(REPO), "diff", "--", "src/"], check=True, capture_output=True).stdout
if unchanged:
    raise RuntimeError("This test-contract correction must preserve all product source")
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache"]
    if operation == "format":
        argv.append("--check")
    run = subprocess.run([*argv, path], cwd=REPO, capture_output=True, timeout=60)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", path], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
result = {"grade": "STATIC_TEST_CONTRACT_ONLY_RUNTIME_UNRUN", "product_source_unchanged": True, "test_sha256": hashlib.sha256((REPO / path).read_bytes()).hexdigest(), "reports": reports, "windows_product_tests_run": False, "initial_ruff_refusal": "PLR0915:56statements>50; retained in original tool output. Removed only redundant aliases/done/cancelled assertions superseded by actual Task.result and repeated third healthy read; no waiver or genuine frontier loss."}
(OUT / "result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result))
for candidate in OUT.glob("*.txt"):
    content = candidate.read_text(encoding="utf-8", errors="replace")
    if content:
        print(candidate.name + "\n" + content[-4000:])
raise SystemExit(1 if any(row["exit"] for row in reports) else 0)
