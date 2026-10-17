import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO"); sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.ctl.test_market_candles import stream_the_minutes
wiring = make_wiring(sessions=True)
wiring.on_beat = stream_the_minutes(wiring)
tf = sys.argv[1]; secs = sys.argv[2]
result = run_market_ctl(["market", "candles", "BTCUSDT", "--tf", tf, "--limit", "10", "--verify", "--seconds", secs], wiring)
print(result.stdout[:2500])
