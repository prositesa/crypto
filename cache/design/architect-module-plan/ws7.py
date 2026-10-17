import sys, pathlib, asyncio, json, collections
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe, summarize
async def script(p, ws):
    await p.control(ws, "SUBSCRIBE", ["btcusd_perp@aggTrade", "btcusd_perp@kline_1m", "ethusd_perp@aggTrade", "ethusd_perp@kline_1m", "btcusd_perp@bookTicker"], 1)
    await asyncio.sleep(30)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 2)
    await asyncio.sleep(1)
p = Probe("wss://dstream.binance.com/market/ws", "ws7_dstream_market_kline_agg", duration=45)
asyncio.run(p.run(script))
print("frame kinds:", dict(summarize(p)))
by = collections.Counter()
for _, _, t in p.frames:
    o = json.loads(t)
    if isinstance(o, dict) and "s" in o: by[(o.get("e"), o["s"])] += 1
print(dict(by))
