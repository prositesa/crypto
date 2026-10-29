"""Merge the rv23 result files into one mutation table (JSON) and print counts."""

import json
import sys
from pathlib import Path

base = Path(sys.argv[1])
out = Path(sys.argv[2])
table = {}
for name, leg in (("results.json", "windows"), ("results_r2.json", "windows"), ("results_pr31.json", "linux-B"), ("results_pr31_r2.json", "linux-B")):
    path = base / name
    if not path.exists():
        continue
    for key, row in json.loads(path.read_text(encoding="utf-8")).items():
        if row.get("status") == "NOT_APPLIED" and key in table:
            continue
        row = dict(row, leg=leg, source=name)
        table[key] = row
counts = {}
for row in table.values():
    counts[row["status"]] = counts.get(row["status"], 0) + 1
out.write_text(json.dumps({"counts": counts, "mutants": table}, indent=1, ensure_ascii=False), encoding="utf-8")
print(counts)
for key, row in table.items():
    if row["status"] != "KILLED":
        print(key, row["status"], row.get("desc", ""))
