from pathlib import Path

p = Path("src/trader/adapters/binance/market_endpoints.py")
s = p.read_text(encoding="utf-8")
old = """Lanes. Every row built here is in lane DATA. The three rows shared with the Phase 2 table
(``server_time``, ``exchange_info`` and ``book_ticker``) are the SAME objects and keep the lane RECON
of that table. ``WeightBudget.admit`` tells only PROTECT from the other lanes today, so the word has
no effect; the day the budget gets a quota per lane, the market client needs DATA copies of those
three rows (T8 review F6)."""
new = """Lanes. Every row built here is in lane DATA. The three rows shared with the Phase 2 table
(``server_time``, ``exchange_info`` and ``book_ticker``) are the SAME objects and keep the lane
RECON of that table. ``WeightBudget.admit`` tells only PROTECT from the other lanes today, so the
word has no effect; the day the budget gets a quota per lane, the market client needs DATA copies
of those three rows (T8 review F6)."""
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
