"""Copy the scratch tree's mutated files into a second scratch tree with several mutants applied at once.

Usage: combine.py <target-tree> <id> [<id> ...]. The target tree must be a fresh git archive of the head;
every mutant's old text must occur exactly once (checked in order). Prints sha256 before/after per file.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import mutate  # noqa: E402

target = sys.argv[1]
wanted = sys.argv[2:]
by_id = {str(m["id"]): m for m in mutate.MUTANTS}
for ident in wanted:
    m = by_id[ident]
    path = os.path.join(target, str(m["f"]))
    with open(path, "rb") as handle:
        data = handle.read()
    text = data.decode("utf-8")
    count = text.count(str(m["old"]))
    if count != 1:
        raise SystemExit(f"{ident}: old found {count}x")
    with open(path, "wb") as handle:
        handle.write(text.replace(str(m["old"]), str(m["new"])).encode("utf-8"))
    print(ident, m["f"], hashlib.sha256(data).hexdigest()[:12], "->", end=" ")
    with open(path, "rb") as handle:
        print(hashlib.sha256(handle.read()).hexdigest()[:12])
