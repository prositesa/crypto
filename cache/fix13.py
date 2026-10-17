from pathlib import Path

p = Path("tests/unit/ctl/test_market_real_wiring.py")
s = p.read_text(encoding="utf-8")
old = """    # look, sleep, look (early), look, sleep, look (early), look, sleep, look (on time)
    assert clock.reads == 5
    assert clock.readings == [deadline]"""
new = """    # remaining (10 ms), sleep, look (5 ns early), remaining (1 ns), sleep, look (on time)
    assert clock.reads == 4
    assert clock.readings == [deadline]"""
assert s.count(old) == 1
s = s.replace(old, new)
s = s.replace(
    "clock = ScriptedClock([0, deadline - 5, deadline - 1, deadline, deadline])",
    "clock = ScriptedClock([0, deadline - 5, deadline - 1, deadline, deadline])",
)
p.write_text(s, encoding="utf-8", newline="\n")
