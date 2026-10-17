import io, sys, time, gc
sys.path.insert(0, '.')
from tests.unit.ctl.test_market_real_wiring import *
from tests.unit.ctl.test_market_real_wiring import loopback_wiring
from tests.unit.ctl.test_market_loopback_hub import serve_rest
out, err = io.StringIO(), io.StringIO()
t0 = time.time()
with loopback_rig() as rig:
    serve_rest(rig)
    wiring = loopback_wiring(rig)
    context = MarketContext.create(SystemClock(), out, err)
    code = app.run_market(context, wiring, ["market", "check", "--seconds", "4", "--symbols", "BTCUSDT"])
gc.collect()
print("code", code, "elapsed", round(time.time() - t0, 1))
text = out.getvalue()
print("\n".join(text.splitlines()[:40]))
print(err.getvalue())
