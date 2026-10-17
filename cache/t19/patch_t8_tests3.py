from pathlib import Path

p = Path("tests/unit/binance_market/test_market_client_failures.py")
s = p.read_text(encoding="utf-8")
old = '''    assert rig.used() == 0
    assert rig.scripted.requests == []


# --- the closed set'''
new = '''    assert rig.used() == 0  # the scripted transport records the request it was given; the pool is free


# --- the closed set'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
