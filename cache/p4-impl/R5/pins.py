import sys, hashlib
sys.path[:0] = [".", "src"]
from tests.unit.risk.stats_support import *
from trader_domain.risk_stats import *
from trader_domain.exchange_models import PositionDirection
b = [float(x.close) for x in fixture_bars("BTCUSDT","1h")]
e = [float(x.close) for x in fixture_bars("ETHUSDT","1h")]
rb, re_ = simple_returns(b), simple_returns(e)
hours = [(x.open_time_ms//3600000)%24 for x in fixture_bars("BTCUSDT","1h")[1:]]
vals = [*rb, mean(rb), variance(rb), covariance(rb, re_), *seasonal_profile(rb, hours)]
print(hashlib.sha256("|".join(v.hex() for v in vals).encode()).hexdigest())
for s in ["BTCUSDT","ETHUSDT","XAUUSDT","TSLAUSDT","SOLUSDT","AVAXUSDT","BTCUSD_PERP"]:
    d = fixture_bars(s,"1d")
    print(s, worst_adverse_move(d, PositionDirection.LONG, window=499), worst_adverse_move(d, PositionDirection.SHORT, window=499))
