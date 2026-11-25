"""Read immutable merged bytes; resolve duplicate identical fixture methods only."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

AREA = Path(__file__).resolve().parent
REL = Path("tests/unit/service/test_server.py")
raw = (AREA / "auto-combined" / REL).read_bytes()
root = (AREA / "root" / REL).read_bytes()
p5 = (AREA / "p5" / REL).read_bytes()
tree = ast.parse(raw)
klass = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == "FakePublicHub")
names = ("trade_universe", "trade_detail", "borrow_trade_detail")
removals = []
proof = []
for name in names:
    copies = [n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(copies) == 2, name
    assert ast.dump(copies[0], include_attributes=False) == ast.dump(copies[1], include_attributes=False), name
    assert copies[1].end_lineno is not None
    removals.append((copies[1].lineno - 1, copies[1].end_lineno))
    proof.append({"method": name, "first_line": copies[0].lineno, "second_line": copies[1].lineno, "body_AST_equal": True})
lines = raw.decode().splitlines(keepends=True)
for start, stop in sorted(removals, reverse=True):
    del lines[start:stop]
candidate = "".join(lines)
# Empty separators belonged to the removed duplicate definitions. No code movement.
while "\n\n\n\n" in candidate:
    candidate = candidate.replace("\n\n\n\n", "\n\n\n")
candidate_bytes = candidate.encode()
assert candidate_bytes == root, "Resolution must be exactly current Root, preserving one copy of each P5 body"
ast.parse(candidate_bytes)
out = AREA / "resolution" / REL
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(candidate_bytes)
digest = lambda b: hashlib.sha256(b).hexdigest()
result = {
    "status": "CACHE_ONLY_SEMANTIC_AUTO_MERGE_DUPLICATE_METHODS_RESOLVED",
    "path": REL.as_posix(),
    "raw_merge_sha256": digest(raw), "root_sha256": digest(root),
    "p5_sha256": digest(p5), "candidate_sha256": digest(candidate_bytes),
    "candidate_exact_currentRoot": True, "proof": proof,
    "why": "Git auto-merged identical protocol methods at two positions; remove second identical bodies only",
    "AST": "GREEN", "runtime_source0_lease_grant": False,
}
(AREA / "SERVER-TEST-SEMANTIC-RESOLUTION.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
