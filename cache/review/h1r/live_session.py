"""H1r LIVE: tradingSession frames on a weekday (one connection, fstream /market/stream, 12 s)."""
import asyncio, json, ssl, time, collections, sys
from websockets.asyncio.client import connect
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
async def main():
    dec = BinanceStreamDecoder(); seen = collections.Counter(); kinds = collections.Counter(); samples = {}
    async with asyncio.timeout(40):
        async with connect("wss://fstream.binance.com/market/stream", ssl=ssl.create_default_context(), proxy=None,
                           ping_interval=None, ping_timeout=None, max_size=4*1024*1024, open_timeout=10, close_timeout=2,
                           user_agent_header="review-probe") as ws:
            await ws.send(json.dumps({"method": "SUBSCRIBE", "params": ["tradingSession"], "id": 1}))
            end = time.monotonic() + 12
            while time.monotonic() < end:
                try:
                    async with asyncio.timeout(max(0.1, end - time.monotonic())):
                        msg = await ws.recv()
                except TimeoutError:
                    break
                doc = json.loads(msg)
                if "stream" not in doc: continue
                d = doc["data"]; r = dec.decode(msg)
                key = (d.get("e"), d.get("S"), type(r).__name__, getattr(getattr(r, "state", None), "session_type", None))
                seen[key] += 1; samples.setdefault(d.get("e"), d)
    for k, v in sorted(seen.items(), key=str): print(v, k)
    for e, d in samples.items(): print(json.dumps(d))
asyncio.run(main())
