"""Reviewer check for L-2: python -I check_l2.py <before.md> <after.md> <si-design PLAN.md>."""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

before = Path(sys.argv[1]).read_text(encoding="utf-8").split("\n")
after = Path(sys.argv[2]).read_text(encoding="utf-8").split("\n")
plan = Path(sys.argv[3]).read_text(encoding="utf-8").split("\n")

problems: list[str] = []

# 1. Only insertions, plus exactly one replaced line (the B2 row).
sm = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
replaced = []
inserted = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    if tag == "insert":
        inserted.extend(after[j1:j2])
    elif tag == "replace" and i2 - i1 == 1 and j2 - j1 == 1:
        replaced.append((before[i1], after[j1]))
    else:
        problems.append(f"unexpected {tag} at before {i1}-{i2} after {j1}-{j2}")
if len(replaced) != 1 or not replaced[0][0].startswith("| 2 | BR-B2 |"):
    problems.append(f"replaced lines: {replaced!r}")
else:
    old, new = replaced[0]
    if old.rsplit("|", 2)[0] != new.rsplit("|", 2)[0]:
        problems.append("B2 row changed outside its Status cell")
    if not new.rsplit("|", 2)[1].strip().startswith("done:"):
        problems.append("B2 status is not done")

# 2. Every inserted line is a table row with 8 cells.
for row in inserted:
    if not (row.startswith("| ") and row.endswith(" |") and row.count("|") == 9):
        problems.append(f"inserted line is not an 8-cell row: {row[:80]}")

# 3. Every SI task heading in the plan (sections 6 and 7) has exactly one row with that ID.
heads = []
for ln in plan:
    m = re.match(r"^\*\*(SI\d+A?|SI-V2?|HSI\d|HSI-FIX)\b", ln)
    if m:
        heads.append(m.group(1))
        # "**HSI-FIX (M*), then SI-V2 (V).**" names two tasks in one heading
        heads.extend(re.findall(r"then (SI-V2)\b", ln))
heads = list(dict.fromkeys(heads))
ids = [r.split("|")[2].strip() for r in after if re.match(r"^\| [=0-9+]+ \| ", r)]
for h in heads:
    n = ids.count(h)
    if n != 1:
        problems.append(f"{h}: {n} rows")
if ids.count("BR-AUTH") != 1:
    problems.append("BR-AUTH row count != 1")
extra = [i for i in ids if (i.startswith("SI") or i.startswith("HSI")) and i not in heads]
if extra:
    problems.append(f"rows for ids not in the plan: {extra}")

print(f"plan task ids ({len(heads)}): {' '.join(heads)}")
print(f"inserted rows: {len(inserted)}; replaced lines: {len(replaced)}")
print("PROBLEMS:" if problems else "CHECK PASS", *problems, sep="\n")
raise SystemExit(1 if problems else 0)
