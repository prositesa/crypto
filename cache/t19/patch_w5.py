from pathlib import Path

p = Path("tests/unit/marketdata/test_subscriptions.py")
s = p.read_text(encoding="utf-8")
old = "# --- names come from the symbol, never from the pair (wire finding W5 of the chunk A review) -------\n"
new = "# --- names come from the symbol, never from the pair (wire finding W5 of the chunk A review) ---\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = '''    """The catalog cannot tell a symbol from a pair: ``btcusd@markPrice@1s`` is a name it builds, the
    exchange acknowledges it and never sends a frame (pair-level mark streams are silent, five
    captures). Every name, and the canary of the COIN-M connections, is built from the symbol."""'''
new = '''    """The catalog cannot tell a symbol from a pair: ``btcusd@markPrice@1s`` is a name it builds,
    the exchange acknowledges it and never sends a frame (pair-level mark streams are silent, five
    captures). Every name, and the canary of the COIN-M connections, is built from the symbol."""'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")

# the catalog docstring
p = Path("src/trader/adapters/binance/stream_names.py")
s = p.read_text(encoding="utf-8")
i = s.index("class BinanceStreamCatalog")
print(s[i:i+1800])
