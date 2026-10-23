"""Build the scratch overlay that tests the DQ-FINITE6-MATCHER cache sources (revision r2).

The overlay is a code-only copy of the worktree with each cache source placed at a tracked-style
path, so the project's pytest, ruff and mypy configuration and scripts/linux_gate.py apply to it
unchanged. The worktree itself is only read. The target must not exist yet. Revision r2 maps the
r2 harness and builder; the archive tamper check is r1's, unchanged.

Usage: python -I build_overlay.py WORKTREE SOURCES TARGET INVENTORY_JSON
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

EXCLUDED_TOP: Final = frozenset(
    {
        ".git",
        ".cache",
        ".venv",
        "_wf",
        ".claude",
        ".hypothesis",
        ".import_linter_cache",
        "pytest-of-NSDAA",
    }
)
EXCLUDED_ANYWHERE: Final = frozenset({"__pycache__"})
MAPPING: Final = {
    "native_variant_matcher.py": "tools/native_variant_matcher.py",
    "test_native_variant_matcher.py": "tests/unit/finite6_cache/test_native_variant_matcher.py",
    "test_native_variant_archive.py": "tests/unit/finite6_cache/test_native_variant_archive.py",
    "r2/build_overlay.py": "tools/finite6_build_overlay.py",
    "r2/mutation_harness.py": "tools/finite6_mutation_harness.py",
    "r1/archive_tamper_check.py": "tools/finite6_archive_tamper_check.py",
}
EMPTY_INIT: Final = "tests/unit/finite6_cache/__init__.py"
ARGUMENTS: Final = 4


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ignore_for(top: Path) -> Callable[[str, list[str]], set[str]]:
    def ignore(directory: str, names: list[str]) -> set[str]:
        skipped = {name for name in names if name in EXCLUDED_ANYWHERE}
        if Path(directory).resolve() == top:
            skipped |= {n for n in names if n in EXCLUDED_TOP or n.startswith("tmp")}
        return skipped

    return ignore


def build(worktree: Path, sources: Path, target: Path) -> dict[str, object]:
    """Copy the worktree code into ``target`` and map the cache sources; return the inventory."""
    if target.exists():
        message = "overlay target already exists"
        raise FileExistsError(message)
    top = worktree.resolve()
    shutil.copytree(top, target, ignore=_ignore_for(top))
    mapped: dict[str, str] = {}
    for source, placed in MAPPING.items():
        destination = target / placed
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sources / source, destination)
        mapped[placed] = _sha256(destination)
    (target / EMPTY_INIT).write_bytes(b"")
    mapped[EMPTY_INIT] = _sha256(target / EMPTY_INIT)
    files = sorted(path for path in target.rglob("*") if path.is_file())
    listing = "\n".join(f"{p.relative_to(target).as_posix()} {_sha256(p)}" for p in files)
    return {
        "mapped": dict(sorted(mapped.items())),
        "overlay_files": len(files),
        "inventory_digest_sha256": hashlib.sha256(listing.encode()).hexdigest(),
        "excluded_top": [*sorted(EXCLUDED_TOP), "tmp*"],
        "excluded_anywhere": sorted(EXCLUDED_ANYWHERE),
    }


def main(argv: Sequence[str]) -> int:
    """Build the overlay and write its inventory JSON."""
    if len(argv) != ARGUMENTS:
        print(__doc__)
        return 2
    worktree, sources, target, inventory = (Path(value) for value in argv)
    document = build(worktree, sources, target)
    inventory.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: document[key] for key in ("overlay_files", "mapped")}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
