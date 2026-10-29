"""PR #31 round 2: the survivors against the reviewer killer tests, and P5 against the agy probe."""

import json
import sys

src = json.load(open(sys.argv[1], encoding="utf-8"))
by_id = {m["id"]: m for m in src}
CAN = ["tests/unit/brain/test_rv23_canary_killers.py"]
REP = ["tests/unit/brain/test_rv23_repair_killers.py"]
PROBE = ["tests/unit/brain/test_rv23_agy_repair.py"]
plan = [
    ("C1-canary-extra", CAN),
    ("C2-canary-ok1", CAN),
    ("C3-canary-echo", CAN),
    ("P1-repair-of-repair", REP),
    ("P3-message-binding", REP),
    ("P5-outcome-ok", PROBE),
]
out = []
for mid, tests in plan:
    row = dict(by_id[mid])
    row["id"] = mid + "-vs-killer"
    row["tests"] = tests
    out.append(row)
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
print(len(out))
