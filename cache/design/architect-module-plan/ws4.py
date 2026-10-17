import sys, pathlib, asyncio, json, collections
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe, summarize
async def script(p, ws):
    await p.control(ws, "SUBSCRIBE", ["btcusd_perp@bookTicker", "btcusd_perp@depth@100ms", "btcusd_perp@aggTrade", "btcusd_perp@markPrice@1s", "btcusd_perp@kline_1m"], 1)
    await asyncio.sleep(12)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 2)
    await asyncio.sleep(1)
p = Probe(sys.argv[1], sys.argv[2], duration=40)
asyncio.run(p.run(script))
print("frame kinds:", dict(summarize(p)))
for _, _, t in p.frames:
    if '"result"' in t or '"code"' in t: print("CONTROL:", t[:300])
for sub in ('"e":"bookTicker"', '"e":"depthUpdate"', '"e":"aggTrade"', '"e":"markPriceUpdate"', '"e":"kline"'):
    print(sub, "->", next((t for _, _, t in p.frames if sub in t), "NONE")[:380])
