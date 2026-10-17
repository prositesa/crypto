"""Copy the project tree (without generated directories) to a review work copy."""
import shutil
import sys
from pathlib import Path

PRUNE = {".git", ".venv", ".cache", "_wf", "__pycache__", ".pytest_cache", ".mypy_cache",
         ".ruff_cache", ".hypothesis", ".import_linter_cache"}

source, target = Path(sys.argv[1]), Path(sys.argv[2])
if target.exists():
    raise SystemExit(f"{target} exists")

def ignore(directory, names):
    return [n for n in names if n in PRUNE]

shutil.copytree(source, target, ignore=ignore, symlinks=True)
count = sum(1 for p in target.rglob("*") if p.is_file())
longest = max(len(str(p)) for p in target.rglob("*"))
print(f"copied {count} files; longest path {longest}")
