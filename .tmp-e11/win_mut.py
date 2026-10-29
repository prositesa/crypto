"""Windows pre-check of the store-free E11 mutants on a scratch copy of src (never the tree)."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ROOT / ".tmp-e11" / "wsrc"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
RUNNER = """
import os, sys
sys.path[:0] = [{src!r}, {root!r}]
os.chdir({root!r})
import pytest
raise SystemExit(pytest.main(["-q", "-x", "-p", "no:cacheprovider", *sys.argv[1:]]))
"""

spec = importlib.util.spec_from_file_location("m", ROOT / ".tmp-e11/mut/e11_mutants.py")
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
only = set(sys.argv[1:])
for item in module.MUTANTS:
    if item["id"] not in only:
        continue
    shutil.rmtree(COPY, ignore_errors=True)
    shutil.copytree(ROOT / "src", COPY / "src", ignore=shutil.ignore_patterns("__pycache__"))
    target = COPY / item["file"]
    text = target.read_text(encoding="utf-8")
    assert text.count(item["old"]) == 1
    target.write_text(text.replace(item["old"], item["new"]), encoding="utf-8", newline="\n")
    runner = COPY / "run.py"
    runner.write_text(RUNNER.format(src=str(COPY / "src"), root=str(ROOT)), encoding="utf-8")
    paths = sorted({path for stage in item["stages"] for path in stage if "ownership" not in path})
    done = subprocess.run(
        [PY, "-B", str(runner), *paths], cwd=ROOT, capture_output=True, text=True, check=False
    )
    tail = (done.stdout + done.stderr).strip().splitlines()[-1:]
    verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
    print(item["id"], verdict, done.returncode, tail, flush=True)
shutil.rmtree(COPY, ignore_errors=True)
