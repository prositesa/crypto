"""Optional CLI; shared pre-gate should call the pure API with its existing diff."""

from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path


def added_lines(diff: str) -> dict[str, set[int]]:
    result: dict[str, set[int]] = {}
    path: str | None = None
    line = 0
    for row in diff.splitlines():
        if row.startswith("+++ b/"):
            path = row[6:]
            result.setdefault(path, set())
        elif row.startswith("+++ "):
            path = None
        elif row.startswith("@@"):
            match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
            if match is None:
                raise ValueError(f"unrecognized Git hunk: {row}")
            line = int(match[1])
        elif path is not None and row.startswith("+"):
            result[path].add(line)
            line += 1
        elif not row.startswith(("-", "\\")):
            line += 1
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--base", required=True, help="resolved Git commit SHA; compare base to working tree"
    )
    args = parser.parse_args()
    if re.fullmatch(r"[0-9a-fA-F]{40}", args.base) is None:
        parser.error("--base requires an exact 40-character SHA")
    diff = subprocess.run(
        [
            "git",
            "diff",
            "--no-ext-diff",
            "--no-renames",
            "--unified=0",
            args.base,
            "--",
            "src",
            "tests",
        ],
        cwd=args.root,
        check=True,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        timeout=30,
    ).stdout
    spec = importlib.util.spec_from_file_location(
        "strict_projection_guard", Path(__file__).with_name("strict_projection_guard.py")
    )
    assert spec is not None and spec.loader is not None
    guard = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = guard
    spec.loader.exec_module(guard)
    count = 0
    for relative, changed in added_lines(diff).items():
        path = args.root / relative
        if path.suffix != ".py" or not changed:
            continue
        for finding in guard.check_source(
            path.read_text(encoding="utf-8-sig"), relative, changed_lines=changed
        ):
            print(finding)
            count += 1
    print(f"strict projection: {count} net-new/changed findings")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
