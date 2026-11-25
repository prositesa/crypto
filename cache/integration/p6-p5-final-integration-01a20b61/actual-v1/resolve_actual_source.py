"""Resolve only measured current-Root conflict hunks and duplicate methods."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
CACHE = AREA.parent / "v1"
WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ours_only(data: bytes, expected: int) -> bytes:
    result = []
    state = "normal"
    count = 0
    for line in data.splitlines(keepends=True):
        if line.startswith(b"<<<<<<< "):
            assert state == "normal"
            state = "ours"
            count += 1
        elif line.startswith(b"======="):
            assert state == "ours"
            state = "theirs"
        elif line.startswith(b">>>>>>> "):
            assert state == "theirs"
            state = "normal"
        elif state != "theirs":
            result.append(line)
    assert state == "normal" and count == expected, (state, count, expected)
    return b"".join(result)


rows = []
for path, count in (("src/trader/sys/service/server.py", 1), ("tests/unit/service/test_admin_composition.py", 2)):
    data = (WT / path).read_bytes()
    snapshot = AREA / "raw-actual-source" / path
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes(data)
    after = ours_only(data, count)
    expected = subprocess.check_output(["git", "-C", str(WT), "show", f"dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2:{path}"])
    assert after == expected
    ast.parse(after)
    (WT / path).write_bytes(after)
    rows.append({"path": path, "before_sha256": sha(data), "after_sha256": sha(after), "current_Root_byte_exact": True, "choice": "only actual currentRoot conflict hunks"})

path = "tests/unit/service/test_server.py"
data = (WT / path).read_bytes()
assert data == (CACHE / "auto-combined" / path).read_bytes()
snapshot = AREA / "raw-actual-source" / path
snapshot.parent.mkdir(parents=True, exist_ok=True)
snapshot.write_bytes(data)
klass = next(n for n in ast.parse(data).body if isinstance(n, ast.ClassDef) and n.name == "FakePublicHub")
lines = data.decode().splitlines(keepends=True)
removals = []
for name in ("trade_universe", "trade_detail", "borrow_trade_detail"):
    nodes = [n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(nodes) == 2 and ast.dump(nodes[0]) == ast.dump(nodes[1])
    assert nodes[1].end_lineno is not None
    removals.append((nodes[1].lineno - 1, nodes[1].end_lineno))
for start, stop in sorted(removals, reverse=True):
    del lines[start:stop]
after_text = "".join(lines)
while "\n\n\n\n" in after_text:
    after_text = after_text.replace("\n\n\n\n", "\n\n\n")
after = after_text.encode()
assert after == (CACHE / "resolution" / path).read_bytes()
ast.parse(after)
(WT / path).write_bytes(after)
rows.append({"path": path, "before_sha256": sha(data), "after_sha256": sha(after), "current_Root_byte_exact": True, "choice": "remove only second identical bodies3; one copy of P5 methods held"})
record = {"status": "ACTUAL_SOURCE_RESOLUTION3_MATCHES_MEASURED_CACHE",
          "rows": rows, "P5_product_manual_hunks_changed": False,
          "protected11_owner_overlay_applied": False, "runtime_tests_review_acceptance": False}
(AREA / "ACTUAL-SOURCE-RESOLUTION.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
