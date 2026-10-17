import sys
sys.path.insert(0, ".")
from tests.unit.marketdata.candlekit import *
from trader_domain.candles import Timeframe

rig = make_rig()
start = START_MS - START_MS % MINUTE  # 08:10:00
# history: 1m bars before start
rig.history(Timeframe.M1, start - 100 * MINUTE, 100)
print("1m count", rig.store.count(SYMBOL, Timeframe.M1))
# live: 20 minutes, skipping minute 5
rig.run_minutes(start, 20, skip=[start + 5 * MINUTE])
print("1m count", rig.store.count(SYMBOL, Timeframe.M1), rig.store.coverage(SYMBOL, Timeframe.M1))
print("5m", [c.open_time_ms for c in rig.store.closed(SYMBOL, Timeframe.M5)])
print(rig.store.counters)
tasks = rig.polled()
print(tasks)
for t in tasks:
    rig.store.complete(t, rig.exchange.page_for(t))
print(rig.store.coverage(SYMBOL, Timeframe.M1))
print("5m", [c.open_time_ms for c in rig.store.closed(SYMBOL, Timeframe.M5)])
print(rig.store.counters)
