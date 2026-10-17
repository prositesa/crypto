import sys, time
sys.path.insert(0, '.')
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
w = make_wiring()
t = time.time()
r = run_market_ctl(sys.argv[1:], w)
print("code", r.code, "elapsed", round(time.time() - t, 2))
print(r.stdout)
print("ERR", r.stderr)
print(w.events)
