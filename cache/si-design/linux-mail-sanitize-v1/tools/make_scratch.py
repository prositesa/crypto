"""Build a scratch copy of the whole worktree with the cache sources at their tracked paths.

Usage: python -I make_scratch.py SOURCE_DIR TARGET_DIR [PROPOSED_MANIFEST]

SOURCE_DIR is this packet's source/ (src/... and tests/... relative paths). TARGET_DIR must not
exist. The worktree is copied without its generated and private directories (the same names that
scripts/linux_gate.py prunes, plus .claude and the stray temp folders at its root); then every
SOURCE_DIR file is copied over its tracked path. Writes TARGET_DIR/../<name>.pins.json with the
sha256 of every overlaid file, whether it replaced a worktree file, and the worktree HEAD.
With PROPOSED_MANIFEST (manifest-proposed.toml of this packet) the scratch copy's
src/trader_safebox/data/MANIFEST.toml is that proposal, so the frozen boundary test can be run
against the candidate as adoption would list it; the tracked MANIFEST is never written.
Nothing is written to the worktree or to the original checkout.
"""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f")
PRUNED = frozenset(
    {
        ".git",
        ".venv",
        ".cache",
        "_wf",
        ".pytest_cache",
        ".hypothesis",
        ".import_linter_cache",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".claude",
        "pytest-of-NSDAA",
    }
)


def _ignore(directory: str, names: list[str]) -> set[str]:
    top = Path(directory).resolve() == WORKTREE.resolve()
    return {
        name
        for name in names
        if name in PRUNED or (top and name.startswith("tmp") and (Path(directory) / name).is_dir())
    }


def main() -> int:
    source, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if target.exists():
        print(f"refused: {target} exists")
        return 2
    shutil.copytree(WORKTREE, target, ignore=_ignore)
    overlay = {}
    for path in sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        relative = path.relative_to(source).as_posix()
        destination = target / relative
        replaced = destination.exists()
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        overlay[relative] = {
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "replaced_worktree_file": replaced,
        }
    if len(sys.argv) > 3:  # noqa: PLR2004 - the optional third argument
        proposed = Path(sys.argv[3]).resolve()
        manifest = target / "src" / "trader_safebox" / "data" / "MANIFEST.toml"
        shutil.copyfile(proposed, manifest)
        overlay["src/trader_safebox/data/MANIFEST.toml"] = {
            "sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "replaced_worktree_file": True,
            "from": str(proposed),
        }
    head = subprocess.run(
        ["git", "-C", str(WORKTREE), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "-C", str(WORKTREE), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    pyproject = hashlib.sha256((target / "pyproject.toml").read_bytes()).hexdigest()
    pins = {
        "worktree": str(WORKTREE),
        "worktree_head": head,
        "worktree_dirty_entries": dirty,
        "pyproject_sha256": pyproject,
        "linux_gate_sha256": hashlib.sha256(
            (target / "scripts" / "linux_gate.py").read_bytes()
        ).hexdigest(),
        "overlay": overlay,
    }
    pins_path = target.parent / f"{target.name}.pins.json"
    pins_path.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"target": str(target), "overlay_files": len(overlay), "head": head}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
