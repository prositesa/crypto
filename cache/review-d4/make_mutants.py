"""Reviewer mutants for the D4 withdrawal (scratch, .cache only).

R1: the Store drops a WARN volume from ``volume_assessments`` (only PASS volumes are reported).
R2: the Store keys ``volume_assessments`` per handle instead of per file (no de-duplication).
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
BASE = Path(sys.argv[2]).resolve()
PRUNED = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis",
          ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}

MUTANTS = {
    "R1": [
        (b"        self._volumes[key] = volume\n",
         b"        if volume.label is None:  # MUTANT R1\n            self._volumes[key] = volume\n"),
        (b"        self._volumes[database.key] = volume\n",
         b"        if volume.label is None:  # MUTANT R1\n"
         b"            self._volumes[database.key] = volume\n"),
    ],
    "R2": [
        (b"        self._volumes[database.key] = volume\n",
         b"        self._volumes[(len(self._volumes), -1)] = volume  # MUTANT R2\n"),
    ],
}


def copy_tree(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    for current, dirs, names in ROOT.walk(top_down=True):
        dirs[:] = sorted(set(dirs) - PRUNED)
        destination = target / current.relative_to(ROOT)
        destination.mkdir(parents=True, exist_ok=True)
        for name in names:
            source = current / name
            if source.is_file() and not source.is_symlink():
                shutil.copy2(source, destination / name)


for name, edits in MUTANTS.items():
    target = BASE / name
    copy_tree(target)
    store = target / "src" / "trader" / "store" / "store.py"
    data = store.read_bytes()
    for old, new in edits:
        assert data.count(old) == 1, f"{name}: mutation site not found"
        data = data.replace(old, new)
    store.write_bytes(data)
    print("mutant", name, "applied to", store)
