"""Check every review mutant's anchors occur exactly once in the worktree files."""

import importlib.util
import sys
from pathlib import Path

here = Path(__file__).parent
spec = importlib.util.spec_from_file_location("mr", here / "mutate_review.py")
assert spec is not None and spec.loader is not None
mr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mr)
root = Path(sys.argv[1])
bad = 0
for m in mr.MUTANTS:
    for rel, old, _new in m["edits"]:
        n = (root / rel).read_text(encoding="utf-8").count(old)
        if n != 1:
            bad += 1
            print(m["id"], rel, n, repr(old[:70]))
print("bad", bad, "mutants", len(mr.MUTANTS))
