"""CACHE-only regression shadow static against unchanged old product."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Regression static helper cwd differs")
PATH = HERE / "test_native_paper_protection.py"
SOURCE = ROOT / "tests/unit/service/test_native_paper_protection.py"
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
results = {"scope": "CACHE_SHADOW_STATIC_OLD_PRODUCT_NOT_SOURCE_QUALIFICATION"}
for label, args, mutate in (
    ("imports", ["check", "--no-cache", "--select", "I", "--fix-only", "--stdin-filename", str(SOURCE), "-"], True),
    ("format", ["format", "--no-cache", "--stdin-filename", str(SOURCE), "-"], True),
    ("ruff", ["check", "--no-cache", "--stdin-filename", str(SOURCE), "-"], False),
    ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(SOURCE), "-"], False),
):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=PATH.read_bytes(), cwd=ROOT, capture_output=True)
    (OUT / (label + ".stdout.txt")).write_bytes(proc.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(proc.stderr)
    results[label] = proc.returncode
    if proc.returncode:
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(proc.stdout.decode("utf-8", errors="replace"))
        raise SystemExit(proc.returncode)
    if mutate:
        PATH.write_bytes(proc.stdout)
ast.parse(PATH.read_bytes())
results["ast"] = "PASS"
results["sha256"] = hashlib.sha256(PATH.read_bytes()).hexdigest()
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-retirement-test-cache-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-retirement-test-cache-"):
    raise RuntimeError("Fresh canonical cache containment failed")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), "--shadow-file", str(SOURCE), str(PATH), str(SOURCE)]
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    (OUT / "mypy.json").write_text(json.dumps({"args": args, "cwd": str(ROOT), "exit": proc.returncode}, indent=2) + "\n", encoding="utf-8")
    results["mypy"] = proc.returncode
finally:
    shutil.rmtree(cache)
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results))
print(proc.stdout.decode("utf-8", errors="replace"))
raise SystemExit(proc.returncode)
