import sys
sys.path.insert(0, '.')
from tests.unit.ctl.test_market_commands import _full_universe_wiring
from tests.unit.ctl.market_support import run_market_ctl
w = _full_universe_wiring()
r = run_market_ctl(["market", "universe"], w)
print(r.code)
print(r.stdout)
