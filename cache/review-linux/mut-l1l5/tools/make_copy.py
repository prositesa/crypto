"""Copy the project tree into .cache/review-linux/mut-l1l5/work (review only; the tree is read).

Pruned like the gate's snapshot: .git .venv .cache _wf and the tool caches. The mutation driver
and its batch files are then placed in work/_wf/mutation (the gate snapshot prunes _wf, so they
stay in /src inside the container and never enter /work).
"""

import shutil
import sys
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
BASE = TREE / ".cache" / "review-linux" / "mut-l1l5"
WORK = BASE / "work"
PRUNED = {
    ".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache",
    "__pycache__", ".mypy_cache", ".ruff_cache",
}


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    files = 0
    for current, dirs, names in TREE.walk(top_down=True):
        dirs[:] = sorted(d for d in dirs if d not in PRUNED)
        target = WORK / current.relative_to(TREE)
        target.mkdir(parents=True, exist_ok=True)
        for name in names:
            source = current / name
            if source.is_symlink() or not source.is_file():
                continue
            shutil.copy2(source, target / name)
            files += 1
    mutation = WORK / "_wf" / "mutation"
    mutation.mkdir(parents=True, exist_ok=True)
    for item in (BASE / "tools").iterdir():
        if item.suffix in {".py", ".json"} and item.name != "make_copy.py":
            shutil.copy2(item, mutation / item.name)
    print(f"copied {files} files into {WORK}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
