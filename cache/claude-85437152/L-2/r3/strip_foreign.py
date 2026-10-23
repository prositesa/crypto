"""Remove from <current> exactly the lines another owner inserted between two mirror commits.

python -I strip_foreign.py <base.md> <head.md> <current.md> <out.md>
Refused unless head == current and every base->head change is a pure insertion.
"""

from __future__ import annotations

import difflib
import hashlib
import sys
from pathlib import Path

base, head, cur = (Path(p).read_text(encoding="utf-8").split("\n") for p in sys.argv[1:4])
if head != cur:
    raise SystemExit("REFUSED: the current file is not the mirrored head")
drop: set[int] = set()
ops = difflib.SequenceMatcher(a=base, b=head, autojunk=False).get_opcodes()
for tag, i1, i2, j1, j2 in ops:
    if tag == "equal":
        continue
    if tag != "insert":
        raise SystemExit(f"REFUSED: base->head has a {tag} at base {i1 + 1}-{i2}")
    drop.update(range(j1, j2))
out = [ln for j, ln in enumerate(cur) if j not in drop]
if out != base:
    raise SystemExit("REFUSED: stripping the insertions does not give the base back")
data = "\n".join(out).encode("utf-8")
Path(sys.argv[4]).write_bytes(data)
digest = hashlib.sha256(data).hexdigest()
print(f"dropped {len(drop)} foreign lines; wrote {sys.argv[4]} sha256 {digest}")
