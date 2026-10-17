import sys, json
from datetime import datetime
sys.path[:0] = [".", "src"]
from tests.unit.risk.stats_support import *
from trader_domain.risk_stats import *
from trader_domain.candles import CandleKind, Timeframe
for name in ["klines_btcusdt_1m.json","klines_xauusdt_1h.json","klines_netusdt_1m_flat.json","klines_usdbrlusdt_1m_flat.json","klines_premium_xauusdt_1h.json"]:
    d = json.loads((DOMAIN_DATA/name).read_text(encoding="utf-8"))
    now = int(datetime.fromisoformat(d["fetched_utc"].replace("Z","+00:00")).timestamp()*1000)
    tf = Timeframe(d["interval"]); kind = CandleKind(d["kind"])
    bars = tuple(make_bar(d["symbol"], tf, r[0], r[1:5], closed=r[6] <= now, kind=kind) for r in d["rows"] if r[6] <= now)
    print(name, len(d["rows"]), len(bars), wilder_atr(bars, timeframe=tf, clock=BarClock(now,0)))
    later = BarClock(now + tf.milliseconds, 0)
    allb = tuple(make_bar(d["symbol"], tf, r[0], r[1:5], kind=kind) for r in d["rows"])
    print("  incl forming", wilder_atr(allb, timeframe=tf, clock=later))
