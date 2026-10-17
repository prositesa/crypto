from pathlib import Path

p = Path("tests/unit/config/test_market_data_keys.py")
s = p.read_text(encoding="utf-8")
old = "    # 60 s interval + grace + 4 s round trip + 1 s verdict period must stay below 180 s: 114,999 fits\n"
new = "    # 60 s interval + grace + 4 s round trip + 1 s verdict period stay below 180 s: 114,999 fits\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "# --- the proof cadence (T9 review F5) ---------------------------------------------------------------\n"
new = "# --- the proof cadence (T9 review F5) -------------------------------------------------------\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
