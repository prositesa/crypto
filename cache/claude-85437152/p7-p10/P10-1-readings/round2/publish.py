"""Append LR-10 to the P10 plan (append-only, checked) and place the round-2 evidence."""

import hashlib
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = r"C:\Users\NSDAA\CRYPTO\.cache\p10-design\PLAN.md"
SLICE = r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\P10-1-readings"
ROUND2 = os.path.join(SLICE, "round2")
EXPECT_BYTES = 207_346
EXPECT_SHA = "f9ed28c55a69ea5ec868f38dfd810faa5202091e475eb359a464af863c74e5d1"
FIRST_PREFIX_BYTES = 181_861
FIRST_PREFIX_SHA = "65b1c5214f4ce4c6b66ef340c76892e3b0509ad5d603cc5274bd0ee7e193551d"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


with open(PLAN, "rb") as handle:
    before = handle.read()
assert len(before) == EXPECT_BYTES and sha(before) == EXPECT_SHA, (len(before), sha(before))
assert before.endswith(b"\n")
with open(os.path.join(HERE, "lr10.txt"), "rb") as handle:
    add = handle.read()
add.decode("ascii")
with open(PLAN, "ab") as handle:
    handle.write(add)
with open(PLAN, "rb") as handle:
    after = handle.read()
assert after[: len(before)] == before
assert sha(after[:FIRST_PREFIX_BYTES]) == FIRST_PREFIX_SHA

old_order = os.path.join(SLICE, "op-order.md")
with open(old_order, "rb") as handle:
    order_before = handle.read()
os.makedirs(ROUND2, exist_ok=True)
with open(os.path.join(ROUND2, "op-order.round1.md"), "wb") as handle:
    handle.write(order_before)
shutil.copyfile(os.path.join(HERE, "op-order.md"), old_order)
with open(old_order, "rb") as handle:
    order_after = handle.read()

for name in ("drive.py", "lr10.txt", "results.jsonl", "publish.py"):
    shutil.copyfile(os.path.join(HERE, name), os.path.join(ROUND2, name))
probes = os.path.join(HERE, "tree", "tests", "unit", "trigger", "probes_r2")
shutil.copytree(probes, os.path.join(ROUND2, "probes_r2"), dirs_exist_ok=True)

record = {
    "slice": "P10-1-readings",
    "round": 2,
    "date": "2026-10-29",
    "author": "Claude 85437152 (workflow subagent, worktree wf_2d4b76c0-7a4-11)",
    "plan_path": PLAN,
    "plan_before_bytes": len(before),
    "plan_before_sha256": sha(before),
    "plan_after_bytes": len(after),
    "plan_after_sha256": sha(after),
    "plan_prefix_sha256_after": sha(after[: len(before)]),
    "prefix_unchanged": after[: len(before)] == before,
    "first_prefix_181861_sha256_after": sha(after[:FIRST_PREFIX_BYTES]),
    "appended_bytes": len(add),
    "appended_sha256": sha(add),
    "plan_lines_before": before.count(b"\n"),
    "plan_lines_after": after.count(b"\n"),
    "op_order_round1_sha256": sha(order_before),
    "op_order_round2_bytes": len(order_after),
    "op_order_round2_sha256": sha(order_after),
    "code_facts_read_on": "origin/main 08b9fcd365200cdc1d2fdc8d655af76ad4d2ce2c (src/tests = 449b605f0)",
}
with open(os.path.join(ROUND2, "append-check-r2.json"), "w", encoding="utf-8") as handle:
    json.dump(record, handle, indent=1)
print(json.dumps(record, indent=1))
