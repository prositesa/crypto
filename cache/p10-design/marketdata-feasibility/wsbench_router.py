"""Loopback cost of RECEIVING one WebSocket message with the pinned websockets 17.2 (client side CPU).

A server process replays captured frames on 127.0.0.1 as fast as it can; the client process measures
its own CPU time per received message, with and without permessage-deflate. No network beyond
loopback. Usage: wsbench.py (runs both modes)."""

import asyncio
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import websockets

HERE = Path(__file__).parent


def load(kind: str) -> list[str]:
    out = []
    files = {"bookTicker": "f_public", "kline": "f_market", "depth20": "f_public", "tickerarr": "f_market"}
    for line in (HERE / "cap" / f"{files[kind]}.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if "m" not in x:
            continue
        s = json.loads(x["m"]).get("stream", "")
        if (kind == "bookTicker" and s.endswith("@bookTicker") and not s.startswith("!")) or (
            kind == "kline" and "@kline" in s) or (kind == "depth20" and "@depth20" in s) or (
            kind == "tickerarr" and s == "!ticker@arr"):
            out.append(x["m"])
    return out


def server(port_q: mp.Queue, kind: str, n: int, compress: bool) -> None:
    msgs = load(kind)

    async def handler(ws):
        for i in range(n):
            await ws.send(msgs[i % len(msgs)])
        await ws.close()

    async def main():
        async with websockets.serve(handler, "127.0.0.1", 0,
                                    compression="deflate" if compress else None) as srv:
            port_q.put(srv.sockets[0].getsockname()[1])
            await asyncio.sleep(120)

    asyncio.run(main())


async def client(port: int, compress: bool) -> tuple[int, float, float]:
    count = 0
    async with websockets.connect(f"ws://127.0.0.1:{port}", max_size=2**23, ping_interval=None,
                                  compression="deflate" if compress else None) as ws:
        c0, w0 = time.process_time(), time.perf_counter()
        try:
            async for _ in ws:
                count += 1
        except websockets.ConnectionClosed:
            pass
        return count, time.process_time() - c0, time.perf_counter() - w0


if __name__ == "__main__":
    results = {}
    for kind, n in (("bookTicker", 60000), ("kline", 60000), ("depth20", 30000), ("tickerarr", 2000)):
        for compress in (False, True):
            q: mp.Queue = mp.Queue()
            p = mp.Process(target=server, args=(q, kind, n, compress), daemon=True)
            p.start()
            port = q.get(timeout=30)
            count, cpu, wall = asyncio.run(client(port, compress))
            p.terminate()
            results[f"{kind}{'+deflate' if compress else ''}"] = {
                "msgs": count, "client_cpu_us_per_msg": round(cpu / max(1, count) * 1e6, 1),
                "wall_us_per_msg": round(wall / max(1, count) * 1e6, 1)}
            print(kind, compress, results[f"{kind}{'+deflate' if compress else ''}"], flush=True)
    (HERE / ("wsbench_" + sys.argv[1] + ".json" if len(sys.argv) > 1 else "wsbench.json")).write_text(json.dumps(results, indent=1))
