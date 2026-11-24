"""Format only new direct-test DATA and statically verify the three current proposals."""

import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
manifest = json.loads((ROOT / "preparation.json").read_text(encoding="utf-8"))
OUT = ROOT / "static-first"
OUT.mkdir(exist_ok=False)
test_path = "tests/unit/scaffold/test_linux_gate_precondition.py"
test = ROOT / "candidate" / test_path
before_format = test.read_bytes()
(OUT / "test-before-format.py.txt").write_bytes(before_format)
run = subprocess.run([str(CANON / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--config", str(REPO / "pyproject.toml"), str(test)], cwd=REPO, capture_output=True, check=True, timeout=60)
(OUT / "test-format.stdout.txt").write_bytes(run.stdout)
(OUT / "test-format.stderr.txt").write_bytes(run.stderr)
manifest["rows"][test_path]["candidate_sha256"] = hashlib.sha256(test.read_bytes()).hexdigest()
old = (ROOT / "before" / test_path).read_bytes()
patch = "".join(difflib.unified_diff(old.decode().splitlines(True), test.read_text(encoding="utf-8").splitlines(True), fromfile="a/" + test_path, tofile="b/" + test_path)).encode()
(ROOT / "patches" / (test_path.replace("/", "__") + ".patch")).write_bytes(patch)
manifest["rows"][test_path]["patch_sha256"] = hashlib.sha256(patch).hexdigest()
reports = []
for index, path in enumerate(manifest["rows"]):
    content = (ROOT / "candidate" / path).read_bytes()
    if hashlib.sha256(content).hexdigest() != manifest["rows"][path]["candidate_sha256"]:
        raise RuntimeError("Actual candidate moved")
    for operation in ("check", "format"):
        argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", path, "-"]
        if operation == "format":
            argv.insert(2, "--check")
        run = subprocess.run(argv, cwd=REPO, input=content, capture_output=True, timeout=60)
        name = f"ruff-{index}-{operation}"
        (OUT / (name + ".stdout.txt")).write_bytes(run.stdout)
        (OUT / (name + ".stderr.txt")).write_bytes(run.stderr)
        reports.append({"name": name, "path": path, "exit": run.returncode})
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for path in manifest["rows"]:
    argv += ["--shadow-file", path, str(ROOT / "candidate" / path)]
argv += list(manifest["rows"])
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"status": "STATIC_ONLY_NO_RUNTIME_OR_ADOPTION", "reports": reports, "windows_product_tests_run": False}
(OUT / "results.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    for row in reports:
        if row["exit"]:
            for suffix in ("stdout", "stderr"):
                path = OUT / (row["name"] + "." + suffix + ".txt")
                print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-10000:])
    raise RuntimeError("Static failure preserved; no ready or source write")
manifest["status"] = "CURRENT_SOURCE_CACHE_READY_STATIC_GREEN_ADOPTION_UNRUN"
manifest["static_results_sha256"] = hashlib.sha256((OUT / "results.json").read_bytes()).hexdigest()
(ROOT / "READY.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"ready_sha256": hashlib.sha256((ROOT / "READY.json").read_bytes()).hexdigest()}))
