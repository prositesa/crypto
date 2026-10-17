from pathlib import Path

p = Path("src/trader/marketdata/supervisor.py")
s = p.read_text(encoding="utf-8")
old = "    LinkCounters,\n)\nfrom trader.marketdata.link import ("
new = "    LinkCounters,\n    SinkFailureHook,\n)\nfrom trader.marketdata.link import ("
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
