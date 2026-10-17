import sys, pathlib, asyncio, json
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe, summarize
async def script(p, ws):
    await p.control(ws, "SUBSCRIBE", ["btcusdt@bookTicker"], 1)
    await asyncio.sleep(5)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 2)
    await p.control(ws, "SUBSCRIBE", ["btcusdt@nonsense"], 3)
    await p.control(ws, "SUBSCRIBE", ["btcusdt@aggTrade"], 4)
    await p.control(ws, "SUBSCRIBE", ["btcusdt@depth@100ms"], 5)
    await asyncio.sleep(8)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 6)
    await p.control(ws, "UNSUBSCRIBE", ["btcusdt@bookTicker"], 7)
    await asyncio.sleep(3)
    await p.control(ws, "LIST_SUBSCRIPTIONS", None, 8)
    await asyncio.sleep(1)
p = Probe("wss://fstream.binance.com/public/ws", "ws1_public_ws", duration=40)
asyncio.run(p.run(script))
print("frame kinds:", dict(summarize(p)))
for i, (_, _, t) in enumerate(p.frames):
    if '"result"' in t or '"code"' in t or '"error"' in t:
        print("CONTROL REPLY:", t[:300])
print("first bookTicker frame:", next((t for _, _, t in p.frames if '"e":"bookTicker"' in t), None))
print("first depth frame:", (next((t for _, _, t in p.frames if 'depthUpdate' in t), "NONE"))[:400])
