"""Static two-file shadow proof in CACHE only; no product imports/execution."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Successor static cwd differs")
OUT = HERE / "static-successor-01"
OUT.mkdir(exist_ok=False)
PAIRS = (
    (ROOT / "src/trader/sys/service/paper_runtime.py", HERE / "paper_runtime.py"),
    (ROOT / "tests/unit/service/test_native_paper_initial_state.py", HERE / "test_native_paper_initial_state.py"),
)
results = {"scope": "CACHE_SHADOW_STATIC_NOT_SOURCE_QUALIFICATION"}
for source, candidate in PAIRS:
    for label, args in (
        ("ruff", ["check", "--no-cache", "--stdin-filename", str(source), "-"]),
        ("format-check", ["format", "--no-cache", "--check", "--stdin-filename", str(source), "-"]),
    ):
        proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=candidate.read_bytes(), cwd=ROOT, capture_output=True)
        key = candidate.stem + "-" + label
        (OUT / (key + ".stdout.txt")).write_bytes(proc.stdout)
        (OUT / (key + ".stderr.txt")).write_bytes(proc.stderr)
        results[key] = proc.returncode
        if proc.returncode:
            (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(proc.stdout.decode("utf-8", errors="replace"))
            raise SystemExit(proc.returncode)
    ast.parse(candidate.read_bytes())
    results[candidate.stem + "-sha256"] = hashlib.sha256(candidate.read_bytes()).hexdigest()
results["ast"] = "PASS2"
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache = Path(tempfile.mkdtemp(prefix="mypy-p5-retirement-successor-cache-", dir=parent)).resolve()
if cache.parent != parent or not cache.name.startswith("mypy-p5-retirement-successor-cache-"):
    raise RuntimeError("Fresh canonical cache containment failed")
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache)]
for source, candidate in PAIRS:
    args.extend(["--shadow-file", str(source), str(candidate)])
args.extend(str(source) for source, _candidate in PAIRS)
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
