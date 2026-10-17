import sys, collections
sys.path.insert(0, '.')
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
w = make_wiring()
r = run_market_ctl(sys.argv[1:], w)
c = collections.Counter(call.name for call in w.rig.rest.calls)
print(r.code, sum(c.values()), dict(c))
print(r.stdout.splitlines()[0])
if w.exchange:
    print("klines calls", len(w.exchange.calls), "weight", sum(x.weight for x in w.exchange.calls))
