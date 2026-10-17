"""Probe: which OKX V5 POST paths (official doc copy) escape every scope rule of the tree.

C:/Python314/python.exe -I .cache/review-MV/mut/tools/probe_scope.py

Reads the WORK COPY's tests/architecture/rules (read-only) and the path list extracted from
.cache/mv-design/okx-v5/okx-docs-v5-en.txt ("POST /api/v5/..." lines). Prints, per path, the
rules that flag a snippet ``PATH = '<path>'`` and lists the paths no rule flags.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent / "work"
sys.path.insert(0, str(WORK))

from tests.architecture.rules.scope import scan_scope_law  # noqa: E402
from tests.architecture.rules.sources import rules_of, scan_text  # noqa: E402


def main() -> int:
    paths = [line.strip() for line in (HERE / "okx_post_paths.txt").read_text().splitlines()]
    escaped = []
    for path in paths:
        rules = rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n"))
        if not rules:
            escaped.append(path)
    print(f"{len(paths)} OKX POST paths; {len(escaped)} flagged by NO rule:")
    for path in escaped:
        print("  " + path)
    extra = sys.argv[1:]
    for text in extra:
        print(repr(text), sorted(rules_of(scan_text(scan_scope_law, f"X = {text!r}\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
