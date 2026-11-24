"""Check cache-only resolutions without modifying or importing product source."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-owned-merge-01a20b61/v1"
CONTEXT = CANON / ".claude/worktrees/p6-version-01a20b61"
manifest = json.loads((ROOT / "resolution-manifest.json").read_text(encoding="utf-8"))
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
identity = subprocess.run(["git", "-C", str(CONTEXT), "rev-parse", "HEAD"], capture_output=True, check=True).stdout.decode().strip()
if identity != "2bef18ef11b2427c3e8e84553a976cd298f12029":
    raise RuntimeError("Read-only context changed")
reports = []
for index, path in enumerate(manifest["files"]):
    content = (ROOT / "resolved" / path).read_bytes()
    if hashlib.sha256(content).hexdigest() != manifest["files"][path]["sha256"]:
        raise RuntimeError("Resolution input changed")
    for operation in ("check", "format"):
        argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", path, "-"]
        if operation == "format":
            argv.insert(2, "--check")
        run = subprocess.run(argv, cwd=CONTEXT, input=content, capture_output=True, timeout=60)
        name = f"ruff-{index}-{operation}"
        (OUT / (name + ".stdout.txt")).write_bytes(run.stdout)
        (OUT / (name + ".stderr.txt")).write_bytes(run.stderr)
        reports.append({"name": name, "path": path, "exit": run.returncode})
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for path in manifest["files"]:
    argv += ["--shadow-file", path, str(ROOT / "resolved" / path)]
argv += list(manifest["files"])
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=CONTEXT, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"grade": "STATIC_ONLY_CACHE_SOURCE_NO_RUNTIME", "context": str(CONTEXT), "context_head": identity, "reports": reports, "source_manifest_sha256": hashlib.sha256((ROOT / "resolution-manifest.json").read_bytes()).hexdigest(), "product_tests_run": False, "product_code_imported": False}
(OUT / "results.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for row in reports:
    if row["exit"]:
        for suffix in ("stdout", "stderr"):
            path = OUT / (row["name"] + "." + suffix + ".txt")
            print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-10000:])
if any(row["exit"] for row in reports):
    raise RuntimeError("Static failures preserved; no readiness claim")
