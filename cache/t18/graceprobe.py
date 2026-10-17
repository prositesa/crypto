import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.test_replay_no_flap import scaled, shipped
from trader_domain.market_quality import InputKind, DataState
from collections import Counter
r = scaled()
c = Counter()
for sec in r.trace.seconds:
    for sym, v in r.trace.symbols[sec].items():
        if v.excluded: continue
        item = next((i for i in v.inputs if i.kind is InputKind.BOOK_TOP), None)
        c[(v.state.value, item.state.value if item else None)] += 1
print(c)
d = r.diagnostics.reconcile
print(d)
