"""Copy the main tree (minus generated and private directories) to the review work copy.

C:/Python314/python.exe -I .cache/review-MV/mut/tools/copy_tree.py

Review of MV0/MV1 (mutation tester). Never writes the real tree. The copy keeps file bytes and
modification times; _wf, .git, caches and .claude are left out (the gate snapshot prunes the same
generated directories; .claude is the user's local settings and is not needed).
"""

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent  # .cache/review-MV/mut
ROOT = BASE.parents[2]  # the main tree
TARGET = BASE / "work"
PRUNED = {
    ".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache",
    "__pycache__", ".mypy_cache", ".ruff_cache", ".claude",
}


def main() -> int:
    assert (ROOT / "pyproject.toml").is_file(), ROOT
    assert TARGET.parent == BASE and ".cache" in TARGET.parts
    if TARGET.exists():
        shutil.rmtree(TARGET)
    files = 0
    for current, dirs, names in ROOT.walk(top_down=True):
        dirs[:] = sorted(set(dirs) - PRUNED)
        destination = TARGET / current.relative_to(ROOT)
        destination.mkdir(parents=True, exist_ok=True)
        for name in names:
            source = current / name
            if source.is_file() and not source.is_symlink():
                shutil.copy2(source, destination / name)
                files += 1
    print(f"copied {files} files from {ROOT} to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
