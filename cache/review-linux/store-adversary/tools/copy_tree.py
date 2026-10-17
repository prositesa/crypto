"""Copy the project tree into the review work copy (pruned like the gate's snapshot)."""
import shutil
import sys
from pathlib import Path

PRUNED = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis",
          ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}
source = Path(sys.argv[1])
target = Path(sys.argv[2])
if target.exists():
    shutil.rmtree(target)
count = 0
for current, dirs, names in source.walk(top_down=True):
    dirs[:] = sorted(set(dirs) - PRUNED)
    dest = target / current.relative_to(source)
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        p = current / name
        if p.is_file() and not p.is_symlink():
            shutil.copy2(p, dest / name)
            count += 1
print("copied", count)
