import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".cache/static-closure-store"
cache_root = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
cache_root.mkdir(parents=True, exist_ok=True)
cache = Path(tempfile.mkdtemp(prefix="mypy-static-store-", dir=cache_root)).resolve()
assert cache.parent == cache_root and cache.name.startswith("mypy-static-store-")
paths = subprocess.run(["git", "diff", "--name-only", "--diff-filter=ACM"], cwd=ROOT, capture_output=True, text=True, check=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout.splitlines()
paths = [p for p in paths if p.endswith(".py")]
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(cache), *paths]
result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
(EVIDENCE / "mypy.stdout.txt").write_text(result.stdout, encoding="utf-8")
(EVIDENCE / "mypy.stderr.txt").write_text(result.stderr, encoding="utf-8")
process = {"argv": argv, "cwd": str(ROOT), "returncode": result.returncode, "runtime": "UNRUN", "cache": str(cache)}
try:
    assert cache.resolve().parent == cache_root and cache.name.startswith("mypy-static-store-")
    shutil.rmtree(cache)
    process["owned_cache_cleanup"] = "REMOVED_AFTER_TERMINAL"
except OSError as exc:
    process["owned_cache_cleanup"] = repr(exc)
(EVIDENCE / "mypy.process.json").write_text(json.dumps(process, indent=2) + "\n", encoding="utf-8")
print(result.stdout)
print(result.stderr)
print(json.dumps(process))
