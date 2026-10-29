"""Build the broad Linux path list: whole folders PR31's tests live in (and the static scans),
plus every other test file in the import closure of the modules PR31 changes.

Usage: python broad_paths.py closure.out  -> prints the paths, one per line.
"""

import json
import sys

WHOLE = (
    "tests/unit/brain",
    "tests/unit/config",
    "tests/unit/ctl",
    "tests/unit/service",
    "tests/architecture",
    "tests/integration/brain",
    "tests/integration/service",
    "tests/unit/marketcheck",
    "tests/unit/boundary",
    "tests/unit/scaffold",
)
with open(sys.argv[1], encoding="utf-8") as handle:
    closure: dict[str, list[str]] = json.loads(handle.read().splitlines()[-1])
extra = sorted(f for f in closure if not f.startswith(tuple(w + "/" for w in WHOLE)))
for path in (*WHOLE, *extra):
    print(path)
print(f"# whole folders {len(WHOLE)}, extra closure files {len(extra)}", file=sys.stderr)
