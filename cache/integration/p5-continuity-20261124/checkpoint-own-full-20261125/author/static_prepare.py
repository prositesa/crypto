"""Two-file CACHE shadow static only; never imports product code."""
from __future__ import annotations

import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
assert ROOT == Path.cwd().resolve()
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
sources = [ROOT / "src/trader/store/repos" / f"{name}.py" for name in ("paper", "paper_protection")]
candidates = [HERE / f"{source.stem}.candidate.py" for source in sources]
held = {path: path.read_bytes() for path in candidates}
results: dict[str, object] = {"status": "CACHE_SHADOW_STATIC_NOT_QUALIFICATION", "pin": "59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99", "files": {}}
for source, candidate in zip(sources, candidates, strict=True):
    data = held[candidate]
    ast.parse(data)
    result: dict[str, object] = {"ast": "PASS", "sha256": hashlib.sha256(data).hexdigest()}
    for name, args in (
        ("ruff", ["check", "--no-cache", "--stdin-filename", str(source), "-"]),
        ("format", ["format", "--no-cache", "--check", "--stdin-filename", str(source), "-"]),
    ):
        proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args], input=data, cwd=ROOT, capture_output=True)
        (OUT / f"{source.stem}.{name}.stdout.txt").write_bytes(proc.stdout)
        (OUT / f"{source.stem}.{name}.stderr.txt").write_bytes(proc.stderr)
        result[name] = proc.returncode
    results["files"][source.stem] = result
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
prefix = "mypy-p5-checkpoint-own-full-"
cache = Path(tempfile.mkdtemp(prefix=prefix, dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith(prefix)
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache)]
args.extend(["--shadow-file", str(ROOT / "src/trader/store/repos/paper_risk.py"), str(HERE / "strict-current-contract-02/paper_risk.actual.py")])
for source, candidate in zip(sources, candidates, strict=True):
    args.extend(["--shadow-file", str(source), str(candidate)])
args.extend(str(source) for source in sources)
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    results["mypy"] = proc.returncode
    results["args"] = args
finally:
    shutil.rmtree(cache)
    results["owned_fresh_cache_removed"] = not cache.exists()
assert all(path.read_bytes() == data for path, data in held.items())
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
print(json.dumps(results, indent=2))
print(proc.stdout.decode(errors="replace"))
print(proc.stderr.decode(errors="replace"))
raise SystemExit(int(results["mypy"] != 0 or any(row[name] != 0 for row in results["files"].values() for name in ("ruff", "format"))))
