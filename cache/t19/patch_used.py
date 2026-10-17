from pathlib import Path

p = Path("tests/unit/config/test_phase3_keys_used.py")
s = p.read_text(encoding="utf-8")
old = '        assert "src/trader_domain/market_quality.py".removeprefix("src/") in READERS[key.name]\n'
new = '        assert "trader_domain/market_quality.py" in READERS[key.name], key.name\n'
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
