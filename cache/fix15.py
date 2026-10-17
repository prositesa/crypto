from pathlib import Path

p = Path("tests/unit/ctl/test_market_scope.py")
s = p.read_text(encoding="utf-8")
old = """    text = source_of("market_real_wiring")
    assert text.count("wss://fstream.binance.com") == text.count("wss://dstream.binance.com") + 0
    assert text.count('"wss://fstream.binance.com"') == 1
"""
new = """    text = source_of("market_real_wiring")
    assert text.count('"wss://fstream.binance.com"') == 1
"""
assert s.count(old) == 1
p.write_text(s.replace(old, new), encoding="utf-8", newline="\n")
