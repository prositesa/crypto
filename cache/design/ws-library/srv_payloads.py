"""Subprocess server sending realistic Binance-shaped JSON as fast as the client allows.
argv: mode(book|depth) count compress(0|1) [connections_mode]"""
import asyncio
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from websockets.asyncio.server import serve
import common
TLS = os.environ.get('TLS') == '1'

MODE, COUNT, COMPRESS = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "1"
rng = random.Random(7)


def make_messages(n):
    msgs = []
    price = 64000.0
    uid = 400900217
    for i in range(n):
        price += rng.uniform(-3, 3)
        uid += rng.randint(1, 5)
        if MODE == "book":
            msgs.append(json.dumps({"e": "bookTicker", "u": uid, "s": "BTCUSDT", "b": f"{price:.2f}", "B": f"{rng.uniform(0.001, 40):.3f}",
                                    "a": f"{price + 0.1:.2f}", "A": f"{rng.uniform(0.001, 40):.3f}", "T": 1791619000000 + i, "E": 1791619000001 + i},
                                   separators=(",", ":")))
        else:
            bids = [[f"{price - 0.1 * k:.2f}", f"{rng.uniform(0, 30):.3f}"] for k in range(50)]
            asks = [[f"{price + 0.1 * (k + 1):.2f}", f"{rng.uniform(0, 30):.3f}"] for k in range(50)]
            msgs.append(json.dumps({"e": "depthUpdate", "E": 1791619000000 + i, "T": 1791619000000 + i, "s": "BTCUSDT", "U": uid, "u": uid + 1,
                                    "pu": uid - 1, "b": bids, "a": asks}, separators=(",", ":")))
    return msgs


async def handler(ws):
    msgs = make_messages(COUNT)
    ext = [str(e) for e in ws.protocol.extensions]
    print(json.dumps({"ev": "start", "extensions": ext, "avg_len": sum(map(len, msgs)) // len(msgs)}), flush=True)
    t0 = time.perf_counter()
    for m in msgs:
        await ws.send(m)
    print(json.dumps({"ev": "sent", "s": round(time.perf_counter() - t0, 2)}), flush=True)
    await ws.close()


async def main():
    async with serve(handler, "127.0.0.1", 0, compression="deflate" if COMPRESS else None, ping_interval=None, max_size=None, max_queue=16, ssl=(common.server_ctx() if TLS else None)) as server:
        print(json.dumps({"ev": "port", "port": server.sockets[0].getsockname()[1]}), flush=True)
        await asyncio.sleep(180)


asyncio.run(main())
