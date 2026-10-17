"""60 s: bookTicker and depth20@500ms for 30 symbols spread over the entry-eligible volume ranks."""
import asyncio, json, time
from pathlib import Path
import websockets
fx = json.load(open("rest/fapi_exchangeInfo.json")); ft = {r["symbol"]: r for r in json.load(open("rest/fapi_24hr.json"))}
el = sorted((s["symbol"] for s in fx["symbols"] if s["status"] == "TRADING" and s["symbol"] in ft
             and float(ft[s["symbol"]]["quoteVolume"]) >= 5e6 and s["symbol"].isascii()),
            key=lambda s: -float(ft[s]["quoteVolume"]))
pick = el[::13][:30]
streams = [f"{s.lower()}@bookTicker" for s in pick] + [f"{s.lower()}@depth20@500ms" for s in pick]
Path("cap3").mkdir(exist_ok=True)
async def main():
    dl = time.time() + 60
    async with websockets.connect("wss://fstream.binance.com/public/stream", ping_interval=None, max_size=2**23) as ws:
        await ws.send(json.dumps({"method": "SUBSCRIBE", "params": streams, "id": 1}))
        with open("cap3/public30.jsonl", "w", encoding="utf-8") as fh:
            while (left := dl - time.time()) > 0:
                try: m = await asyncio.wait_for(ws.recv(), timeout=left)
                except asyncio.TimeoutError: break
                fh.write(json.dumps({"rt": time.time() * 1000, "m": m}) + "\n")
asyncio.run(main())
from collections import Counter, defaultdict
cnt = Counter(); size = defaultdict(int)
for l in open("cap3/public30.jsonl", encoding="utf-8"):
    x = json.loads(l); d = json.loads(x["m"]); s = d.get("stream", "_c"); cnt[s] += 1; size[s] += len(x["m"])
bt = sorted(((cnt[f"{s.lower()}@bookTicker"] / 60, s, round(float(ft[s]["quoteVolume"]) / 1e6)) for s in pick), reverse=True)
dp = [cnt[f"{s.lower()}@depth20@500ms"] / 60 for s in pick]
print("bookTicker msgs/s by symbol (rate, symbol, 24h vol M):", [(round(a, 1), b, c) for a, b, c in bt])
print("bookTicker total for 30 symbols: %.0f/s, mean %.1f/s, median %.1f/s" % (sum(a for a, *_ in bt), sum(a for a, *_ in bt) / 30, sorted(a for a, *_ in bt)[15]))
print("depth20@500ms per symbol msgs/s min/median/max: %.2f %.2f %.2f; bytes/msg %.0f" % (min(dp), sorted(dp)[15], max(dp),
      sum(size[k] for k in size if "depth20" in k) / max(1, sum(cnt[k] for k in cnt if "depth20" in k))))
