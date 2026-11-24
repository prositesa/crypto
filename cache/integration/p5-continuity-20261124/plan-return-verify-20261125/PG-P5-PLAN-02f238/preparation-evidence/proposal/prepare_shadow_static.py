"""CACHE-only proposal static preparation; never edits/imports/executes product source."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/core")
PROPOSAL = ROOT / ".cache/fill-protection-20261124/observer-next-ec2d3c"
CANDIDATE = PROPOSAL / "candidate_test.py"
SUBJECT = ROOT / "tests/unit/service/test_native_paper_fill_protection.py"
OUT = PROPOSAL / sys.argv[1]
OUT.mkdir(exist_ok=False)
results = {"scope": "CACHE_SHADOW_PREPARATION_NOT_SOURCE_QUALIFICATION"}
before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, check=True).stdout
assert before == b""
for label, args, mutate in (
    ("imports", ["check", "--no-cache", "--select", "I", "--fix-only", "--stdin-filename", str(SUBJECT), "-"], True),
    ("format", ["format", "--no-cache", "--stdin-filename", str(SUBJECT), "-"], True),
    ("ruff", ["check", "--no-cache", "--stdin-filename", str(SUBJECT), "-"], False),
    ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(SUBJECT), "-"], False),
):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=CANDIDATE.read_bytes(), cwd=ROOT, capture_output=True)
    (OUT / f"{label}.stdout.txt").write_bytes(proc.stdout)
    (OUT / f"{label}.stderr.txt").write_bytes(proc.stderr)
    results[label] = proc.returncode
    if mutate and proc.returncode == 0:
        CANDIDATE.write_bytes(proc.stdout)
    if proc.returncode:
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(proc.stdout.decode("utf-8", errors="replace"))
        raise SystemExit(proc.returncode)
ast.parse(CANDIDATE.read_text(encoding="utf-8"))
results["ast"] = "PASS"
results["candidate_sha256"] = hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-plan-probe-", dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith("mypy-p5-plan-probe-")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), "--shadow-file", str(SUBJECT), str(CANDIDATE), str(SUBJECT)]
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    (OUT / "mypy.json").write_text(json.dumps({"args": args, "cwd": str(ROOT), "exit": proc.returncode, "scope": results["scope"]}, indent=2) + "\n", encoding="utf-8")
    results["mypy_shadow"] = proc.returncode
finally:
    shutil.rmtree(cache)
after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, check=True).stdout
assert after == before
results["tracked_tree_unchanged"] = True
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
name = "tests/unit/service/test_native_paper_fill_protection.py"
original = (PROPOSAL / "inputs/test_native_paper_fill_protection.py").read_text(encoding="utf-8")
candidate = CANDIDATE.read_text(encoding="utf-8")
(PROPOSAL / "observer.patch").write_text("".join(difflib.unified_diff(original.splitlines(keepends=True), candidate.splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name)), encoding="utf-8")
print(json.dumps(results))
print(proc.stdout.decode("utf-8", errors="replace"))
raise SystemExit(proc.returncode)
