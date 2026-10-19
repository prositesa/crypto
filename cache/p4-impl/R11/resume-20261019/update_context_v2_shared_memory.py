"""Use existing updater on the SAME two Claude notes; preserve untouched bytes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import re

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
UPDATER = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="context-v2")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.label):
        raise ValueError("invalid receipt label")
    target = HERE / ("shared-memory-inplace-" + args.label + ".json")
    if target.exists():
        raise FileExistsError("receipt already exists; no memory file changed")
    scope = runpy.run_path(str(UPDATER), run_name="r11_shared_memory_updater")
    note = scope["NOTE"].encode("utf-8")
    header = note.splitlines()[0]
    rows = []
    for name, marker in (
        ("MEMORY.md", b"LATEST 2026-10-19 (USER-REQUESTED PAUSE during R10):"),
        ("project_ai-trader-desktop.md", b"## Current R10 paused checkpoint"),
    ):
        path = scope["MEMORY"] / name
        assert path.is_file() and not path.is_symlink() and not path.is_junction()
        before = path.read_bytes()
        start = before.index(header)
        end = before.index(marker, start)
        expected = before[:start] + note + before[end:]
        scope["update"](path, marker.decode("ascii"))
        after = path.read_bytes()
        assert after == expected
        assert after[:start] == before[:start]
        assert after[start + len(note):] == before[end:]
        rows.append({"path": str(path), "sha256_before": digest(before),
                     "sha256_after": digest(after), "bytes_before": len(before),
                     "bytes_after": len(after), "untouched_prefix_bytes": start,
                     "untouched_suffix_bytes": len(before) - end,
                     "outside_updated_region_exact": True})
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"schema": "same-shared-memory-inplace-v1",
                   "utc": datetime.now(timezone.utc).isoformat(),
                   "updater_sha256": digest(UPDATER.read_bytes()),
                   "same_existing_files_only": True, "results": rows}, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(target), "same_files": len(rows),
                      "untouched_bytes_exact": True}))


if __name__ == "__main__":
    main()
