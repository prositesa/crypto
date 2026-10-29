"""Mutation table (markdown) from the results files."""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
rows = []
for name in ("results-trigger.jsonl", "results-trigger-b2.jsonl", "results-scanner.jsonl"):
    path = os.path.join(HERE, name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            rows += [json.loads(line) for line in handle if line.strip()]
seen = {}
for row in rows:
    seen[row["id"]] = row
print("| id | decision checked | file | verdict | first killer (test) | pytest summary |")
print("|---|---|---|---|---|---|")
for row in seen.values():
    killer = (row.get("killed_by") or ["-"])[0]
    more = len(row.get("killed_by") or [])
    summary = (row.get("summary") or [""])[0] if isinstance(row.get("summary"), list) else row.get("summary")
    print(f"| {row['id']} | {row.get('why', '')} | {row.get('file', '')} | {row['verdict']} | "
          f"{killer}{' (+%d)' % (more - 1) if more > 1 else ''} | {summary} |")
killed = sum(1 for r in seen.values() if r["verdict"] == "KILLED")
print(f"\nTotal {len(seen)}: KILLED {killed}, SURVIVED {len(seen) - killed}")
