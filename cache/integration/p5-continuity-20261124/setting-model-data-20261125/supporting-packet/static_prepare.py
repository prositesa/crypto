"""Static-only CACHE alternative; no product imports/tests/source edits."""
from __future__ import annotations

import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("CACHE cwd mismatch")
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "src/trader/store/repos/paper_risk.py"
CANDIDATE = HERE / "paper_risk.candidate.py"
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
data = CANDIDATE.read_bytes()
ast.parse(data)
results: dict[str, object] = {"kind": "CACHE_SHADOW_STATIC_NOT_SOURCE_QUALIFICATION", "pin": "f808ca3d8984d5fab41b70da134597673d59ca99", "candidate_sha256": hashlib.sha256(data).hexdigest(), "ast": "PASS"}
for label, args in (("ruff", ["check", "--no-cache", "--stdin-filename", str(SOURCE), "-"]), ("format", ["format", "--no-cache", "--check", "--stdin-filename", str(SOURCE), "-"])):
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], cwd=ROOT, input=data, capture_output=True)
    (OUT / f"{label}.stdout.txt").write_bytes(proc.stdout)
    (OUT / f"{label}.stderr.txt").write_bytes(proc.stderr)
    results[label] = proc.returncode
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-setting-model-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-setting-model-"):
    raise RuntimeError("Owned cache containment failed")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), "--shadow-file", str(SOURCE), str(CANDIDATE), str(SOURCE)]
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    results["mypy"] = proc.returncode
    results["args"] = args
finally:
    shutil.rmtree(cache)
    results["owned_fresh_cache_removed"] = not cache.exists()
assert CANDIDATE.read_bytes() == data
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results, indent=2))
print(proc.stdout.decode(errors="replace"))
print(proc.stderr.decode(errors="replace"))
raise SystemExit(int(any(results[name] != 0 for name in ("ruff", "format", "mypy"))))
