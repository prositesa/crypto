"""Direct source-only CACHE shadow static; no product imports or execution."""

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
PATHS = (
    "src/trader/store/repos/paper_risk.py",
    "tests/unit/store/test_publish_validates_once.py",
)
candidates = [HERE / (Path(path).stem + ".candidate.py") for path in PATHS]
held = {path: path.read_bytes() for path in candidates}
result = {
    "status": "CACHE_SHADOW_STATIC_NOT_QUALIFICATION",
    "base": "133d45fe0875ecf1bbc0aec685bcd00c6223d156", "files": {},
}
for path, candidate in zip(PATHS, candidates, strict=True):
    data = held[candidate]
    ast.parse(data)
    checks = {"ast": "PASS", "sha256": hashlib.sha256(data).hexdigest()}
    for name, args in (
        ("ruff", ["check", "--no-cache"]),
        ("format", ["format", "--no-cache", "--check"]),
    ):
        proc = subprocess.run(
            ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args,
             "--stdin-filename", str(ROOT / path), "-"],
            input=data, cwd=ROOT, capture_output=True,
        )
        (OUT / f"{Path(path).stem}.{name}.stdout.txt").write_bytes(proc.stdout)
        (OUT / f"{Path(path).stem}.{name}.stderr.txt").write_bytes(proc.stderr)
        checks[name] = proc.returncode
    result["files"][path] = checks
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
prefix = "mypy-p5-event-boundary-"
cache = Path(tempfile.mkdtemp(prefix=prefix, dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith(prefix)
args = [
    "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict",
    "--show-traceback", "--cache-dir", str(cache),
]
for path in (
    "src/trader/store/repos/paper.py", "src/trader/store/repos/paper_protection.py",
    "src/trader_domain/exec_journal.py", "tests/unit/store/test_e4_paper.py",
):
    args.extend(["--shadow-file", str(ROOT / path), str(HERE / "contracts" / Path(path).name)])
for path, candidate in zip(PATHS, candidates, strict=True):
    args.extend(["--shadow-file", str(ROOT / path), str(candidate)])
args.extend(str(ROOT / path) for path in PATHS)
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    result.update(mypy=proc.returncode, args=args)
finally:
    shutil.rmtree(cache)
    result["owned_fresh_cache_removed"] = not cache.exists()
assert all(path.read_bytes() == data for path, data in held.items())
(OUT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
print(proc.stdout.decode(errors="replace"))
print(proc.stderr.decode(errors="replace"))
raise SystemExit(int(result["mypy"] != 0 or any(
    row[name] != 0 for row in result["files"].values() for name in ("ruff", "format")
)))
