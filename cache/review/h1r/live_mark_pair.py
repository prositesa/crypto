"""H1r LIVE (review scratch): E of BTCUSD_PERP in the mark ARRAY versus the per-symbol mark stream.
One connection (dstream /public/stream carries both), SUBSCRIBE once, 30 s, close."""
import asyncio, json, ssl, time
from websockets.asyncio.client import connect
async def main():
    rows = []
    async with asyncio.timeout(50):
        async with connect("wss://dstream.binance.com/public/stream", ssl=ssl.create_default_context(), proxy=None,
                           ping_interval=None, ping_timeout=None, max_size=4*1024*1024, open_timeout=10, close_timeout=2,
                           user_agent_header="review-probe") as ws:
            await ws.send(json.dumps({"method": "SUBSCRIBE", "params": ["!markPrice@arr@1s", "btcusd_perp@markPrice@1s", "ethusd_perp@markPrice@1s"], "id": 1}))
            end = time.monotonic() + 30
            while time.monotonic() < end:
                try:
                    async with asyncio.timeout(max(0.1, end - time.monotonic())):
                        msg = await ws.recv()
                except TimeoutError:
                    break
                t = time.time_ns() // 1_000_000
                doc = json.loads(msg)
                s = doc.get("stream")
                if s is None:
                    continue
                data = doc["data"]
                if isinstance(data, list):
                    for r in data:
                        if r["s"] in ("BTCUSD_PERP", "ETHUSD_PERP"):
                            rows.append((t, "arr", r["s"], r["E"], r["p"]))
                else:
                    rows.append((t, "sym", data["s"], data["E"], data["p"]))
    last = {}
    regress = 0
    for t, kind, s, e, p in rows:
        prev = last.get(s)
        flag = ""
        if prev is not None and e < prev[1]:
            regress += 1
            flag = f"  <-- REGRESSION (held E {prev[1]} from {prev[0]})"
        if prev is None or e >= prev[1]:
            last[s] = (kind, e)
        if s == "BTCUSD_PERP":
            print(t % 100000, kind, s, e, p, flag)
    print("regressions (both symbols):", regress, "rows", len(rows))
asyncio.run(main())
