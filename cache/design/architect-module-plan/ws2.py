import sys, pathlib, asyncio, json, collections
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe, summarize
async def script(p, ws):
    await p.control(ws, "SUBSCRIBE", ["btcusdt@aggTrade", "btcusdt@markPrice@1s", "btcusdt@kline_1m", "btcusdt@forceOrder", "btcusdt@bookTicker", "btcusdt@depth@100ms"], 1)
    await asyncio.sleep(1)
    await p.control(ws, "SUBSCRIBE", ["!markPrice@arr@1s", "!forceOrder@arr", "!miniTicker@arr", "!ticker@arr"], 2)
    await asyncio.sleep(20)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 3)
    await asyncio.sleep(1)
p = Probe("wss://fstream.binance.com/market/ws", "ws2_market_ws", duration=40)
asyncio.run(p.run(script))
print("frame kinds:", dict(summarize(p)))
by = collections.defaultdict(list)
for mono, wall, t in p.frames:
    try: o = json.loads(t)
    except Exception: continue
    key = o.get("e") if isinstance(o, dict) else ("ARRAY:" + (o[0].get("e", "?") if o and isinstance(o[0], dict) else "?"))
    by[key].append((len(t), len(o) if isinstance(o, list) else 1))
for k, v in by.items():
    print(f"{k}: frames {len(v)}, median bytes {sorted(x[0] for x in v)[len(v)//2]}, max bytes {max(x[0] for x in v)}, rows/frame median {sorted(x[1] for x in v)[len(v)//2]}")
for _, _, t in p.frames:
    if '"result"' in t: print("CONTROL:", t[:200])
def first(sub):
    return next((t for _, _, t in p.frames if sub in t), "NONE")[:420]
print("aggTrade:", first('"e":"aggTrade"'))
print("markPrice:", first('"e":"markPriceUpdate"'))
print("kline:", first('"e":"kline"'))
print("forceOrder:", first('"e":"forceOrder"'))
print("array mark (first row):", first('!markPrice')[:10], )
