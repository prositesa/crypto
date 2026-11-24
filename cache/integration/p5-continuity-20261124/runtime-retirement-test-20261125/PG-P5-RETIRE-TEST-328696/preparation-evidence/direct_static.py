"""Actual source static preparation only, no product imports or test execution."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Owned actual static cwd differs")
PATH = ROOT / "tests/unit/service/test_native_paper_protection.py"
OUT = Path(__file__).resolve().parent / sys.argv[1]
OUT.mkdir(exist_ok=False)
before = PATH.read_bytes()
if hashlib.sha256(before).hexdigest() != "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9":
    raise RuntimeError("Source differs from exact approved observer")
results = {}
for label, args in (
    ("ruff", ["check", "--no-cache", "--stdin-filename", str(PATH), "-"]),
    ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(PATH), "-"]),
):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=before, cwd=ROOT, capture_output=True)
    (OUT / (label + ".stdout.txt")).write_bytes(proc.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(proc.stderr)
    results[label] = proc.returncode
    if proc.returncode:
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(proc.stdout.decode("utf-8", errors="replace"))
        raise SystemExit(proc.returncode)
ast.parse(before)
results["ast"] = "PASS"
results["source_sha256"] = hashlib.sha256(before).hexdigest()
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-retirement-test-actual-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-retirement-test-actual-"):
    raise RuntimeError("Fresh canonical cache containment failed")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), str(PATH)]
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    (OUT / "mypy.json").write_text(json.dumps({"cwd": str(ROOT), "args": args, "exit": proc.returncode}, indent=2) + "\n", encoding="utf-8")
    results["mypy"] = proc.returncode
finally:
    shutil.rmtree(cache)
if PATH.read_bytes() != before:
    raise RuntimeError("Source changed during static prep")
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results))
print(proc.stdout.decode("utf-8", errors="replace"))
print(proc.stderr.decode("utf-8", errors="replace"))
raise SystemExit(proc.returncode)
