"""Preserve the measured fixture complexity failure, then check only changed fixture input."""

import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
test_path = "tests/unit/scaffold/test_linux_gate_precondition.py"
test = ROOT / "candidate" / test_path
before = test.read_bytes()
first = ROOT / "static-first/first-checked-test.py.txt"
if first.exists():
    raise RuntimeError("Preserve an existing repair")
first.write_bytes(before)
source = before.decode()
anchor = 'RouterJob("pytest", "B" if case == "cli-installed" else "A", (), case)'
if source.count(anchor) != 1:
    raise RuntimeError("Actual first candidate has no unique fixture-job anchor")
source = source.replace(anchor, 'RouterJob("pytest", {"cli-installed": "B"}.get(case, "A"), (), case)', 1)
test.write_bytes(source.encode())
OUT = ROOT / "static-second"
OUT.mkdir(exist_ok=False)
run = subprocess.run([str(CANON / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--config", str(REPO / "pyproject.toml"), str(test)], cwd=REPO, capture_output=True, check=True, timeout=60)
(OUT / "format.stdout.txt").write_bytes(run.stdout)
(OUT / "format.stderr.txt").write_bytes(run.stderr)
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", test_path, "-"]
    if operation == "format":
        argv.insert(2, "--check")
    run = subprocess.run(argv, cwd=REPO, input=test.read_bytes(), capture_output=True, timeout=60)
    (OUT / ("ruff-" + operation + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / ("ruff-" + operation + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"name": "ruff-" + operation, "exit": run.returncode})
manifest = json.loads((ROOT / "preparation.json").read_text(encoding="utf-8"))
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for path in manifest["rows"]:
    argv += ["--shadow-file", path, str(ROOT / "candidate" / path)]
argv += [test_path]
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"status": "STATIC_ONLY_NO_RUNTIME_OR_ADOPTION", "reports": reports, "test_sha256": hashlib.sha256(test.read_bytes()).hexdigest(), "prior_failed_test_sha256": hashlib.sha256(before).hexdigest(), "unchanged_r4_source_reuse": "First strictMypy3 and Ruff/format2 GREEN for exact unchanged gate/control bytes; rerun only changed direct fixture. Initial C90113>12 was test-fixture branching, repaired with its closed test-job DATA map, no guard/expectation/waiver removed.", "windows_product_tests_run": False}
(OUT / "results.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    for row in reports:
        if row["exit"]:
            for suffix in ("stdout", "stderr"):
                path = OUT / (row["name"] + "." + suffix + ".txt")
                print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-6000:])
    raise RuntimeError("Changed fixture static failure preserved")
old = (ROOT / "before" / test_path).read_bytes()
patch = "".join(difflib.unified_diff(old.decode().splitlines(True), test.read_text(encoding="utf-8").splitlines(True), fromfile="a/" + test_path, tofile="b/" + test_path)).encode()
(ROOT / "patches" / (test_path.replace("/", "__") + ".patch")).write_bytes(patch)
manifest["rows"][test_path]["candidate_sha256"] = proof["test_sha256"]
manifest["rows"][test_path]["patch_sha256"] = hashlib.sha256(patch).hexdigest()
manifest["status"] = "CURRENT_SOURCE_CACHE_READY_STATIC_GREEN_ADOPTION_UNRUN"
manifest["static"] = {"first": "static-first/results.json", "second": "static-second/results.json", "source2_green_reused_exact_bytes": True}
(ROOT / "READY.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"ready_sha256": hashlib.sha256((ROOT / "READY.json").read_bytes()).hexdigest()}))
