"""Copy the tree (minus generated directories) and apply mutant M1: accept USB again."""

import shutil
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
TARGET = Path(sys.argv[2]).resolve()
PRUNED = {".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis",
          ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"}

if TARGET.exists():
    shutil.rmtree(TARGET)
for current, dirs, names in ROOT.walk(top_down=True):
    dirs[:] = sorted(set(dirs) - PRUNED)
    destination = TARGET / current.relative_to(ROOT)
    destination.mkdir(parents=True, exist_ok=True)
    for name in names:
        source = current / name
        if source.is_file() and not source.is_symlink():
            shutil.copy2(source, destination / name)

volume = TARGET / "src" / "trader" / "store" / "volume.py"
data = volume.read_bytes()
call = b"    _require_not_usb(path, resolved, entry, device_path)\n"
assert data.count(call) == 1, "mutation site not found"
volume.write_bytes(data.replace(call, b"    # MUTANT M1: the USB refusal is skipped\n"))
print("mutant M1 applied to", volume)
