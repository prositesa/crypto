import io, sys
sys.path.insert(0, '.')
from tests.unit.ctl.test_market_real_wiring import *
from tests.unit.ctl.test_market_real_wiring import serve_the_captured_bodies, loopback_wiring
out, err = io.StringIO(), io.StringIO()
with loopback_rig() as rig:
    serve_the_captured_bodies(rig)
    context = MarketContext.create(SystemClock(), out, err)
    code = app.run_market(context, loopback_wiring(rig), ["market", "universe"])
print(code)
print(out.getvalue())
print(err.getvalue())
