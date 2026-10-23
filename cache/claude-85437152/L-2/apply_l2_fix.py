"""L-2 review fixes, rows only: change only rows that L-2 itself inserted into .cache/ROADMAP.md.

Usage: python -I apply_l2_fix.py <ROADMAP.md> <expected sha256 before> [--dry-run OUT]

Fixes (reviewer findings on SB-L2):
- F1: SI7 moves from 75+3 to 87+1, directly before P5-E16 (#88): P5 AMENDMENT 5 "SI7 and SI8 around E16".
- F3: SI1, SI2 and SI11 get one lane value, the plan's "worktree-eligible", each with its merge point
  (the earliest row whose plan slot needs it: SI5 for SI1 and SI2, SI12 for SI11).
- F11: SI28's lane becomes "main tree", as for the other router rollouts in this list (BR-B12 #58, LX-L11 #42);
  its router leg stays named in the Task cell (gate r).
- F4: BR-AUTH says that it rides BR-B8's change and gate run, so it is not an extra gate slot.
The edit is refused unless the file has the expected hash and every old row occurs exactly once.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

SI7_OLD = (
    "| 75+3 | SI7 | SI | Ceilings, consent, approvals and the notary; P17 FN12's sender is built here (gate a; "
    "SI AMENDMENT FV: the product_switch record) | M | SI6; FV1 before the product_switch record (SI AMENDMENT "
    "FV) | main tree | a pure mail budget policy (mail/core_budget.py) in .cache only, not adopted (HANDOFF "
    'board row "Linux SAFE BOX foundation") |'
)
SI7_NEW = SI7_OLD.replace("| 75+3 | SI7 |", "| 87+1 | SI7 |").replace(
    "| M | SI6; FV1 before the product_switch record (SI AMENDMENT FV) |",
    "| M | SI6; FV1 before the product_switch record (SI AMENDMENT FV); placed around P5-E16 (#88) as P5 "
    "AMENDMENT 5 orders |",
)
SI7_ANCHOR = "| 87 | BT-11 |"

REPLACE: list[tuple[str, str]] = [
    (
        "| 11+2 | SI1 | SI | Guard kernel GR-1, pure, with an independent oracle (gates a, b; SI AMENDMENT FV "
        "seams) | M | SI0 (done); must land before SI6 | worktree (new files only) |  |",
        "| 11+2 | SI1 | SI | Guard kernel GR-1, pure, with an independent oracle (gates a, b; SI AMENDMENT FV "
        "seams) | M | SI0 (done); must land before SI6 | worktree-eligible (new files only), merged by the lead "
        "before SI5 |  |",
    ),
    (
        "| 11+3 | SI2 | SI | Allow-list and canonical request builders for four venues (gate a; SI AMENDMENT FV "
        "seams) | M | SI0 (done) | worktree-eligible |  |",
        "| 11+3 | SI2 | SI | Allow-list and canonical request builders for four venues (gate a; SI AMENDMENT FV "
        "seams) | M | SI0 (done) | worktree-eligible, merged by the lead before SI5 |  |",
    ),
    (
        "| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | worktree-eligible |  |",
        "| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | worktree-eligible, merged by the lead "
        "before SI12 |  |",
    ),
    (
        "| 163+17 | SI28 | SI | Dress rehearsal and router drills, SI28-F and SI28-R (gates a, b, c, r) | M | "
        "SI0-SI27; together with or right after P17 FN35; before the hardening round and GO LIVE | main tree + "
        "router (gate r) |  |",
        "| 163+17 | SI28 | SI | Dress rehearsal and router drills, SI28-F and SI28-R (gates a, b, c, r) | M | "
        "SI0-SI27; together with or right after P17 FN35; before the hardening round and GO LIVE | main tree |  |",
    ),
    (
        "the B2 validator refuses a FINAL answer without it or disagreeing with the plan fields; never touches "
        "CRYPTO-brain | S |",
        "the B2 validator refuses a FINAL answer without it or disagreeing with the plan fields; never touches "
        "CRYPTO-brain; it rides BR-B8's change and gate run, so it adds no gate slot | S |",
    ),
]


def main() -> int:
    path = Path(sys.argv[1])
    expected = sys.argv[2]
    dry_out = Path(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[3] == "--dry-run" else None
    raw = path.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != expected:
        print(f"REFUSED: {path} changed since it was read (sha256 {got}, expected {expected})")
        return 2
    text = raw.decode("utf-8")
    if "\r" in text:
        print("REFUSED: CR found")
        return 3
    for old, _new in [(SI7_OLD, ""), (SI7_ANCHOR, ""), *REPLACE]:
        n = text.count(old)
        if n != 1:
            print(f"REFUSED: {old[:60]!r} found {n} times")
            return 3
    lines = text.split("\n")
    if (
        sum(1 for ln in lines if ln == SI7_OLD) != 1
        or sum(1 for ln in lines if ln.startswith(SI7_ANCHOR)) != 1
    ):
        print("REFUSED: SI7 row or its new anchor is not a whole unique line")
        return 3
    out: list[str] = []
    for ln in lines:
        if ln == SI7_OLD:
            continue
        out.append(ln)
        if ln.startswith(SI7_ANCHOR):
            out.append(SI7_NEW)
    new_text = "\n".join(out)
    for old, new in REPLACE:
        assert new_text.count(old) == 1, old
        new_text = new_text.replace(old, new)
    for ln in new_text.split("\n"):
        if ln.startswith("| ") and ("SI" in ln.split("|")[2] or "BR-AUTH" in ln.split("|")[2]):
            assert ln.count("|") == 9 or not ln.split("|")[1].strip()[:1].isdigit(), ln
    assert len(new_text.split("\n")) == len(lines)
    new_bytes = new_text.encode("utf-8")
    target = dry_out if dry_out is not None else path
    tmp = target.with_name(target.name + ".l2tmp")
    tmp.write_bytes(new_bytes)
    if dry_out is None:
        again = hashlib.sha256(path.read_bytes()).hexdigest()
        if again != expected:
            tmp.unlink()
            print("REFUSED: file changed during the edit")
            return 2
    os.replace(tmp, target)
    print(f"wrote {target}: {len(lines)} lines, sha256 {hashlib.sha256(new_bytes).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
