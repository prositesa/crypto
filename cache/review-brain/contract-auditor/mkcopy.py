import shutil, sys
from pathlib import Path
SRC = Path("C:/Users/NSDAA/CRYPTO-brain")
DST = Path("C:/Users/NSDAA/CRYPTO-brain/.cache/review-brain/contract-auditor/work")
SKIP = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=lambda d, names: [n for n in names if n in SKIP], symlinks=False)
print("copied", sum(1 for _ in DST.rglob("*")))
