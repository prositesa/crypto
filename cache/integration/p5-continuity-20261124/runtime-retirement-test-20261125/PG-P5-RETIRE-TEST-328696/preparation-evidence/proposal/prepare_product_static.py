"""CACHE-only source shadow static, no runtime/product imports or source mutation."""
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
    raise RuntimeError("Retirement static helper cwd differs")
PATH = HERE / "paper_runtime.py"
SOURCE = ROOT / "src/trader/sys/service/paper_runtime.py"
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
results = {"scope": "CACHE_SHADOW_STATIC_NOT_SOURCE_QUALIFICATION"}
for label, args in (
    ("ruff", ["check", "--no-cache", "--stdin-filename", str(SOURCE), "-"]),
    ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(SOURCE), "-"]),
):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=PATH.read_bytes(), cwd=ROOT, capture_output=True)
    (OUT / (label + ".stdout.txt")).write_bytes(proc.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(proc.stderr)
    results[label] = proc.returncode
    if proc.returncode:
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(proc.stdout.decode("utf-8", errors="replace"))
        raise SystemExit(proc.returncode)
ast.parse(PATH.read_bytes())
results["ast"] = "PASS"
results["sha256"] = hashlib.sha256(PATH.read_bytes()).hexdigest()
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-retirement-cache-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-retirement-cache-"):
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
