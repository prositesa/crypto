import sys, pathlib, asyncio, json, collections
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe, summarize
async def script(p, ws):
    await p.control(ws, "SUBSCRIBE", ["xauusdt@bookTicker", "tslausdt@bookTicker", "btcusdt_261225@bookTicker", "btcusdc@bookTicker", "币安人生usdt@bookTicker", "btcusdt@depth@500ms"], 1)
    await asyncio.sleep(8)
    p.mark = len(p.frames)
    await p.control(ws, "SUBSCRIBE", ["!bookTicker"], 2)
    await asyncio.sleep(12)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 3)
    await asyncio.sleep(1)
p = Probe("wss://fstream.binance.com/public/ws", "ws8_public_families", duration=45)
p.mark = 0
asyncio.run(p.run(script))
print("frame kinds:", dict(summarize(p)))
before = collections.Counter(); after = collections.Counter()
for i, (_, _, t) in enumerate(p.frames):
    o = json.loads(t)
    if isinstance(o, dict) and "s" in o:
        (before if i < p.mark else after)[o["s"]] += 1
print("per-symbol frames in the first 8 s (specific streams):", {k.encode('unicode_escape').decode(): v for k, v in before.items()})
print("after !bookTicker: distinct symbols", len(after), "frames", sum(after.values()), "(~", round(sum(after.values())/12), "msg/s )")
for _, _, t in p.frames:
    if '"result"' in t or '"code"' in t: print("CONTROL:", t.encode('ascii','backslashreplace').decode()[:300])
for sym in ("XAUUSDT", "TSLAUSDT", "BTCUSDT_261225", "BTCUSDC"):
    print(sym, "->", next((t for _, _, t in p.frames if f'"s":"{sym}"' in t), "NONE")[:300])
tf = [json.loads(t) for _, _, t in p.frames if '"s":"TSLAUSDT"' in t]
print("TSLA frames:", len(tf), "latest E age vs recv (ms):", None if not tf else None)
