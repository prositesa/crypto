"""One-off edit: register the E8 _gate_shape guarded branch site (visible pin change)."""

from pathlib import Path

P = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_727bfb2f-74e-15/tests/architecture/test_venue_static.py")
s = P.read_text(encoding="utf-8")
NUMBER = '        ("src/trader/adapters/binance/trade_face.py", "_number"),\n'
AMEND = '        ("src/trader/adapters/binance/trade_face.py", "_amend_params"),\n'
SHAPE = '        ("src/trader/adapters/binance/trade_face.py", "_gate_shape"),\n'

# 1. GUARDED_BRANCHES itself (first occurrence, 8-space indent inside the frozenset).
pair = NUMBER + AMEND
assert s.count(pair) == 2, s.count(pair)  # GUARDED_BRANCHES and the E1 subtraction
s = s.replace(pair, pair + SHAPE)
# 2. The E2 subtraction (16-space indent).
e2 = (
    '                ("src/trader/adapters/binance/trade_face.py", "_number"),\n'
    '                ("src/trader/adapters/binance/trade_face.py", "_amend_params"),\n'
)
assert s.count(e2) == 1
s = s.replace(
    e2, e2 + '                ("src/trader/adapters/binance/trade_face.py", "_gate_shape"),\n'
)
# 3. The three count pins.
assert s.count("    assert len(GUARDED_BRANCHES) == 19\n") == 2
s = s.replace("    assert len(GUARDED_BRANCHES) == 19\n", "    assert len(GUARDED_BRANCHES) == 20\n")
old = "    assert len(GUARDED_BRANCHES) == 19  # original16 sites + E2 guarded algo query\n"
assert s.count(old) == 1
s = s.replace(
    old,
    "    assert len(GUARDED_BRANCHES) == 20  # original16 sites + E2 algo query + E8 face\n",
)
# 4. The E8 native-guard mutation test covers the new site too.
old = '@pytest.mark.parametrize("function", ["_number", "_amend_params"])\n'
assert s.count(old) == 1
s = s.replace(old, '@pytest.mark.parametrize("function", ["_number", "_amend_params", "_gate_shape"])\n')
P.write_text(s, encoding="utf-8", newline="\n")
print("ok")
