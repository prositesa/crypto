"""Remove the extracted source/ copies of linux-archives evidence folders that their source.zip already holds.

User approval 2026-11-17 («اي», after the measured sync cause). Per folder, ONLY when all of these hold:
  * source.zip and manifest.json exist and sha256(source.zip) == manifest["archive_sha256"] (bit-exact archive);
  * every manifest file is present in source/ (no partial copy);
Then every file in source/ that is NOT a manifest file (run logs, summaries written after extraction) is MOVED to
<folder>/source-extras/<same relative path> (pure tool caches: __pycache__, *.pyc, .pytest_cache, .mypy_cache,
.ruff_cache are dropped), and source/ is removed. Anything else is SKIPPED and recorded. No archive is opened or
decompressed. Writes a JSON report (argv[2]) and prints a summary.
usage: python -I prune_extracted_archives.py <linux-archives dir> <report.json> [--dry-run]
"""

import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path

CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".hypothesis"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_cache(rel: str) -> bool:
    parts = rel.split("/")
    return any(p in CACHE_DIRS for p in parts[:-1]) or rel.endswith((".pyc", ".pyo"))


def on_error(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def main() -> None:
    root, report_path = Path(sys.argv[1]), Path(sys.argv[2])
    dry = "--dry-run" in sys.argv
    report = {"dry_run": dry, "pruned": [], "skipped": [], "moved_extras": 0, "dropped_cache": 0, "removed_files": 0}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        z, m, s = folder / "source.zip", folder / "manifest.json", folder / "source"
        if not (z.is_file() and m.is_file() and s.is_dir()):
            report["skipped"].append({"folder": folder.name, "reason": "missing zip, manifest or source/"})
            continue
        try:
            manifest = json.loads(m.read_text(encoding="utf-8"))
            files = set(manifest["files"])
            expected = manifest["archive_sha256"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report["skipped"].append({"folder": folder.name, "reason": f"manifest unreadable: {type(exc).__name__}"})
            continue
        if sha256(z) != expected:
            report["skipped"].append({"folder": folder.name, "reason": "archive sha256 differs from manifest"})
            continue
        extracted = set()
        for dirpath, _dirs, names in os.walk(s):
            for name in names:
                extracted.add(os.path.relpath(os.path.join(dirpath, name), s).replace(os.sep, "/"))
        missing = files - extracted
        if missing:
            report["skipped"].append({"folder": folder.name, "reason": f"{len(missing)} manifest files missing from source/"})
            continue
        extras = sorted(extracted - files)
        moved = [rel for rel in extras if not is_cache(rel)]
        dropped = len(extras) - len(moved)
        if not dry:
            for rel in moved:
                target = folder / "source-extras" / Path(*rel.split("/"))
                if target.exists():
                    raise SystemExit(f"refusing to overwrite {target}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(s / Path(*rel.split("/"))), str(target))
            shutil.rmtree(s, onerror=on_error)
        report["pruned"].append({"folder": folder.name, "files": len(extracted), "moved_extras": moved, "dropped_cache": dropped})
        report["moved_extras"] += len(moved)
        report["dropped_cache"] += dropped
        report["removed_files"] += len(extracted) - len(moved)
    report_path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"dry_run={dry} pruned={len(report['pruned'])} skipped={len(report['skipped'])} "
          f"removed_files={report['removed_files']} moved_extras={report['moved_extras']} dropped_cache={report['dropped_cache']}")
    for item in report["skipped"]:
        print("SKIP", item["folder"], item["reason"])


if __name__ == "__main__":
    main()
