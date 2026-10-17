"""H1r LIVE (review scratch): mid of the THROTTLED !bookTicker versus the 1 s mark, universe-wide.

One public connection (dstream /public/stream, which LIVE carries the whole universe on its
universe streams and tolerates either route), SUBSCRIBE once, LIST once, read WINDOW_S seconds,
close. Frames are written as JSON lines (arrival ns, text) for offline analysis; nothing else.
Run: python -I -X utf8 live_dev_ws.py SECONDS SYMBOLS(comma, per-symbol real-time bookTicker)
"""

from __future__ import annotations

import asyncio
import json
import ssl
import sys
import time

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

OUT = "C:/Users/NSDAA/CRYPTO/.cache/review/h1r/live_dev_ws.jsonl"


async def main() -> None:
    window = float(sys.argv[1])
    assert window <= 80
    extra = [f"{s.lower()}@bookTicker" for s in sys.argv[2].split(",") if s]
    names = ["!bookTicker", "!markPrice@arr@1s", *extra]
    url = "wss://dstream.binance.com/public/stream"
    count = 0
    with open(OUT, "w", encoding="utf-8") as out:
        async with asyncio.timeout(window + 20):
            async with connect(
                url,
                ssl=ssl.create_default_context(),
                proxy=None,
                ping_interval=None,
                ping_timeout=None,
                max_size=4 * 1024 * 1024,
                open_timeout=10,
                close_timeout=2,
                user_agent_header="review-probe",
            ) as ws:
                await ws.send(json.dumps({"method": "SUBSCRIBE", "params": names, "id": 1}))
                await asyncio.sleep(0.3)
                await ws.send(json.dumps({"method": "LIST_SUBSCRIPTIONS", "id": 2}))
                end = time.monotonic() + window
                try:
                    while time.monotonic() < end:
                        try:
                            async with asyncio.timeout(max(0.1, end - time.monotonic())):
                                message = await ws.recv()
                        except TimeoutError:
                            break
                        out.write(json.dumps([time.time_ns(), message], ensure_ascii=True) + "\n")
                        count += 1
                except ConnectionClosed as exc:
                    print("closed", exc.rcvd.code if exc.rcvd else None)
    print("frames", count)


if __name__ == "__main__":
    asyncio.run(main())
