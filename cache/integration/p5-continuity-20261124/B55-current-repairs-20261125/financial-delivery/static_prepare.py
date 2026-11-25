"""Direct two-test CACHE static against read-only exact current source shadows."""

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
BASE = "002cfda5658c7ac4b1623a4158235f1e00ee79d3"
OUT = HERE / sys.argv[1]
OUT.mkdir(exist_ok=False)
PATHS = tuple(row['path'] for row in json.loads((HERE / 'initial-hashes.json').read_text())['files'])
if len(sys.argv) > 2 and sys.argv[2] == "native-only":
    PATHS = ("src/trader/risk/native_paper.py",)
held = {path: (HERE / f"{Path(path).stem}.candidate.py").read_bytes() for path in PATHS}
result = {"status": "DIRECT_CACHE_STATIC_NOT_RUNTIME_OR_QUALIFICATION", "base": BASE, "files": {}}
for path, data in held.items():
    ast.parse(data)
    row = {"ast": "PASS", "sha256": hashlib.sha256(data).hexdigest()}
    for name, args in (("ruff", ["check", "--no-cache"]),
                       ("format", ["format", "--no-cache", "--check"])):
        proc = subprocess.run(
            ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *args,
             "--stdin-filename", str(ROOT / path), "-"], cwd=ROOT,
            input=data, capture_output=True,
        )
        (OUT / f"{Path(path).stem}.{name}.stdout.txt").write_bytes(proc.stdout)
        (OUT / f"{Path(path).stem}.{name}.stderr.txt").write_bytes(proc.stderr)
        row[name] = proc.returncode
    result["files"][path] = row
# The preserved worker is deliberately old. Shadow only changed Python context
# with pinned current bytes, without applying it to any worktree or source path.
changed = subprocess.run(
    ["git", "diff", "--name-only", "--diff-filter=AM", "HEAD", BASE, "--", "src", "tests"],
    cwd=ROOT, capture_output=True, check=True,
).stdout.decode().splitlines()
contexts = HERE / "contracts"
contexts.mkdir(exist_ok=True)
args = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict",
        "--show-traceback"]
parent = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
prefix = "mypy-p5-B55-financial-"
cache = Path(tempfile.mkdtemp(prefix=prefix, dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith(prefix)
args.extend(["--cache-dir", str(cache)])
shadow_rows = []
for path in changed:
    if not path.endswith(".py") or path in PATHS:
        continue
    data = subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT,
                          check=True, capture_output=True).stdout
    target = contexts / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    args.extend(["--shadow-file", str(ROOT / path), str(target)])
    shadow_rows.append({"path": path, "sha256": hashlib.sha256(data).hexdigest()})
for path in PATHS:
    args.extend(["--shadow-file", str(ROOT / path),
                 str(HERE / f"{Path(path).stem}.candidate.py")])
args.extend(str(ROOT / path) for path in PATHS)
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / "mypy.stdout.txt").write_bytes(proc.stdout)
    (OUT / "mypy.stderr.txt").write_bytes(proc.stderr)
    result.update(mypy=proc.returncode, args=args, read_only_current_shadows=shadow_rows)
finally:
    shutil.rmtree(cache)
    result["owned_fresh_cache_removed"] = not cache.exists()
assert all((HERE / f"{Path(path).stem}.candidate.py").read_bytes() == data
           for path, data in held.items())
(OUT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"mypy": result["mypy"], "files": result["files"],
                  "owned_fresh_cache_removed": result["owned_fresh_cache_removed"]}, indent=2))
for path in PATHS:
    print((OUT / f"{Path(path).stem}.ruff.stdout.txt").read_text())
print(proc.stdout.decode(errors="replace"))
raise SystemExit(int(result["mypy"] != 0 or any(
    row[name] != 0 for row in result["files"].values() for name in ("ruff", "format")
)))
