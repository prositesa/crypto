"""Short read-only capture of public Binance futures streams (no key, nothing sent but SUBSCRIBE).

Phase 10-11 market-data feasibility study, 2026-10-15. Writes raw frames (with local receive time)
as JSONL under ./cap/ and prints a per-stream summary. Four connections, one SUBSCRIBE each.
"""

import asyncio
import json
import sys
import time
from pathlib import Path

import websockets

OUT = Path(__file__).with_name("cap")
OUT.mkdir(exist_ok=True)
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 75.0

CONNS = {
    # name: (url, streams to SUBSCRIBE or None for a raw /ws url)
    "f_market": (
        "wss://fstream.binance.com/market/stream",
        [
            "!miniTicker@arr",
            "!ticker@arr",
            "!forceOrder@arr",
            "!markPrice@arr@1s",
            "btcusdt@aggTrade",
            "solusdt@aggTrade",
            "dogeusdt@aggTrade",
            "btcusdt@kline_1m",
        ],
    ),
    "f_public": (
        "wss://fstream.binance.com/public/stream",
        [
            "!bookTicker",
            "btcusdt@bookTicker",
            "solusdt@bookTicker",
            "dogeusdt@bookTicker",
            "btcusdt@depth20@100ms",
            "dogeusdt@depth20@100ms",
            "btcusdt@depth@100ms",
        ],
    ),
    "f_legacy_force": ("wss://fstream.binance.com/ws/!forceOrder@arr", None),
    "d_market": (
        "wss://dstream.binance.com/market/stream",
        ["!miniTicker@arr", "!forceOrder@arr", "!bookTicker"],
    ),
}


async def run(name: str, url: str, streams: list[str] | None, deadline: float) -> None:
    path = OUT / f"{name}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        try:
            async with websockets.connect(
                url, open_timeout=20, close_timeout=5, max_size=2**23, ping_interval=None
            ) as ws:
                t_open = time.time()
                fh.write(json.dumps({"rt": t_open * 1000, "event": "open"}) + "\n")
                if streams:
                    await ws.send(json.dumps({"method": "SUBSCRIBE", "params": streams, "id": 1}))
                    t_sub = time.time()
                    fh.write(json.dumps({"rt": t_sub * 1000, "event": "subscribe_sent"}) + "\n")
                while True:
                    left = deadline - time.time()
                    if left <= 0:
                        break
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=left)
                    except asyncio.TimeoutError:
                        break
                    rt = time.time() * 1000
                    fh.write(json.dumps({"rt": rt, "n": len(msg), "m": msg}) + "\n")
        except Exception as exc:  # noqa: BLE001 - a capture script reports and stops
            fh.write(json.dumps({"rt": time.time() * 1000, "event": "error", "e": repr(exc)}) + "\n")


async def main() -> None:
    deadline = time.time() + SECONDS
    await asyncio.gather(*(run(n, u, s, deadline) for n, (u, s) in CONNS.items()))


asyncio.run(main())
