"""Derive the current DIAG courier from the existing V3/V4 without importing it."""

import ast
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
OLD = C / ".cache/integration/p6-default-native-control-01a20b61/v3-native-courier"
A = Path(__file__).resolve().parent
s = (OLD / "native_courier.py").read_text(encoding="utf-8")
s = s.replace("4c2399027f0b965601146b8a547e6bbeddbb40fd", "e6da23e7697c4a26d212c474536696e50880c976")
s = s.replace(".claude/worktrees/p6-phase-join-01a20b61", ".claude/worktrees/p6-public-okx-main-01a20b61")
s = s.replace("v3-native-courier", "v5-independent-e6da-diag")
s = s.replace("actual4c23 contextual review and exact-head full B/required A receipts/archives", "actual scoped review, bounded preGate and current component x86 evidence")
s = s.replace("context review and B/A receipts exist.", "context review and component x86 evidence exist.")
s = s.replace('        path = _one_summary(frozen, label)', '        if code or receipt.get("exit") != 0:\n            raise RuntimeError("Original receipt/Gate failed; preserve original raw receipt and stdout")\n        path = _one_summary(frozen, label)', 1)
(A / "native_courier.py").write_text(s, encoding="utf-8")
(A / "native_timing_projection.py").write_bytes((OLD / "native_timing_projection.py").read_bytes())
v4 = OLD.parent / "v4-current-c593-held"
b = (v4 / "native_bindings.py").read_text(encoding="utf-8")
b = b.replace("c5933442f8b356c61652927e8dc1d6df5204de99", "e6da23e7697c4a26d212c474536696e50880c976")
t = ast.parse(b)
n = next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == "verify_ready")
lines = b.splitlines(keepends=True)
b = "".join(lines[:n.lineno - 1] + lines[n.end_lineno:])
b = b.replace('{"before", "after"}', '{"before", "during", "after"}')
b = b.replace("Only the original before/after read is supported", "Only the original before/during/after reads are supported")
(A / "native_bindings.py").write_text(b, encoding="utf-8")
