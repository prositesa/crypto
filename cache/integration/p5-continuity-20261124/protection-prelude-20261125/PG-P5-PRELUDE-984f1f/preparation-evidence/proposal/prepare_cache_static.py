"""Static-only CACHE candidate prep; no product imports/tests or tracked edits."""
from __future__ import annotations

import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WORKER = Path(__file__).resolve().parents[2]
if WORKER != Path.cwd().resolve():
    raise RuntimeError("CACHE static helper cwd differs from its owned worker")
HERE = Path(__file__).resolve().parent
PATH = HERE / "candidate_test.py"
SOURCE = WORKER / "tests/unit/service/test_native_paper_fill_protection.py"
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
results: dict[str, object] = {"kind": "CACHE_SHADOW_STATIC_NOT_SOURCE_QUALIFICATION", "source_pin": "ca81e128c7c1bef6424b0896d84cce84eaa309b0"}
for label, args, mutate in (
    ("imports", ["check", "--no-cache", "--select", "I", "--fix-only", "--stdin-filename", str(SOURCE), "-"], True),
    ("format", ["format", "--no-cache", "--stdin-filename", str(SOURCE), "-"], True),
    ("ruff", ["check", "--no-cache", "--stdin-filename", str(SOURCE), "-"], False),
    ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(SOURCE), "-"], False),
):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=PATH.read_bytes(), cwd=WORKER, capture_output=True)
    (OUT / (label + ".stdout.txt")).write_bytes(proc.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(proc.stderr)
    results[label] = proc.returncode
    if proc.returncode:
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(proc.stdout.decode("utf-8", errors="replace"))
        raise SystemExit(proc.returncode)
    if mutate:
        PATH.write_bytes(proc.stdout)
ast.parse(PATH.read_text(encoding="utf-8"))
results["ast"] = "PASS"
results["candidate_sha256"] = hashlib.sha256(PATH.read_bytes()).hexdigest()
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-prelude-cache-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-prelude-cache-"):
    raise RuntimeError("Fresh cache containment failed")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), "--shadow-file", str(SOURCE), str(PATH), str(SOURCE)]
try:
    proc = subprocess.run(args, cwd=WORKER, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    (OUT / "mypy.json").write_text(json.dumps({"cwd": str(WORKER), "args": args, "exit": proc.returncode}, indent=2) + "\n", encoding="utf-8")
    results["mypy"] = proc.returncode
finally:
    shutil.rmtree(cache)
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results))
print(proc.stdout.decode("utf-8", errors="replace"))
print(proc.stderr.decode("utf-8", errors="replace"))
raise SystemExit(proc.returncode)
