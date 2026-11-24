"""Adopt the exact P7 measured artifact-reader correction; run only static tools on Windows."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
PACKAGE = CANON / ".cache/p7-claude-provider/continuation-20261124/native55-execution/repair-atime-b915"
OUT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-atime-adoption-v1"
if OUT.exists():
    raise RuntimeError("Preserve previous atime adoption attempt")
manifest = PACKAGE / "source-package.json"
if hashlib.sha256(manifest.read_bytes()).hexdigest() != "d07a4780c0d18f8493466f81eedae6ece34f3fcef7b6b741438ac289e2b84aa2":
    raise RuntimeError("P7 package changed")
data = json.loads(manifest.read_text(encoding="utf-8"))
patch = PACKAGE / "native55-atime-b915.full-index.patch"
if hashlib.sha256(patch.read_bytes()).hexdigest() != "a5dd99fe048f99914f66d2689d0c43a2a6618f47f39f315846bdbbc36478b090":
    raise RuntimeError("P7 patch changed")


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


if git("rev-parse", "HEAD").decode().strip() != "efe58b28cd24b268353f3b0b92315055dcbb60aa" or git("status", "--porcelain"):
    raise RuntimeError("Only the exact clean new claim may adopt this patch")
for row in data["files"]:
    if hashlib.sha256((REPO / row["path"]).read_bytes()).hexdigest() != row["base_sha256"]:
        raise RuntimeError("Current source moved from the actual P7 base")
git("apply", "--check", "--whitespace=error-all", str(patch))
OUT.mkdir()
git("apply", "--whitespace=error-all", str(patch))
rows = {}
for row in data["files"]:
    target = REPO / row["path"]
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != row["candidate_sha256"]:
        raise RuntimeError("Actual applied bytes differ from the reviewed repair proposal")
    rows[row["path"]] = {"before_sha256": row["base_sha256"], "after_sha256": digest, "p7_byte_exact": True}
expected = set(rows)
actual = set(git("diff", "--name-only").decode().splitlines())
if actual != expected:
    raise RuntimeError("Preserve unexpected source changes")
(OUT / "patch-applied.json").write_bytes((json.dumps({"status": "APPLIED_STATIC_PENDING_RUNTIME_UNRUN", "rows": rows, "patch_sha256": data["patch_sha256"]}, indent=2) + "\n").encode())
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache"]
    if operation == "format":
        argv.append("--check")
    run = subprocess.run([*argv, *rows], cwd=REPO, capture_output=True, timeout=120)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *rows], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"status": "ACTUAL_SOURCE_STATIC_ONLY_RUNTIME_UNRUN", "claim": "efe58b28cd24b268353f3b0b92315055dcbb60aa", "rows": rows, "reports": reports, "real_protection": "All source/wheel ZIP/hash checks and nine stable OS fields held; only read-updated access time excluded", "windows_product_tests_run": False, "p7_execution_owner": True}
(OUT / "result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for file in OUT.glob("*.txt"):
    content = file.read_text(encoding="utf-8", errors="replace")
    if content:
        print(file.name + "\n" + content[-5000:])
raise SystemExit(1 if any(row["exit"] for row in reports) else 0)
