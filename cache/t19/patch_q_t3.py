from pathlib import Path

p = Path("tests/unit/domain/test_market_quality_hardening.py")
s = p.read_text(encoding="utf-8")
old = "def critical_inputs(*, state: DataState = DataState.FRESH) -> list:\n"
new = "def critical_inputs(*, state: DataState = DataState.FRESH) -> list[InputVerdict]:\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "    DataState,\n    InputKind,\n    LagStats,"
new = "    DataState,\n    InputKind,\n    InputVerdict,\n    LagStats,"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
