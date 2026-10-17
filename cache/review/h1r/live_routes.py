"""H1r LIVE probe (review scratch, not product code): routes per cell, acknowledgement-silence and
error-reply fatality on the public Binance Futures streams.

Rules kept (task G7 and the H1 role): public streams only, combined form /public/stream and
/market/stream, never /private, never a listenKey; control frames SUBSCRIBE, UNSUBSCRIBE and
LIST_SUBSCRIPTIONS only, spaced 0.30 s (under 4 per second); ONE connection at a time, each closed
after at most WINDOW_S + a few seconds (well under 90 s); no REST call at all.

Every name that the hub of Phase 3 would build for BTCUSDT and BTCUSD_PERP is subscribed on every
(host, route) cell, plus names the plan says are acknowledged and silent. For each cell the frames
per stream name are counted. The last session sends ONE SUBSCRIBE with an empty name (error code 2
expected) and records whether and when the server closes the connection.

Run: python -I -X utf8 live_routes.py  (writes live_routes_out.json next to this file)
"""

from __future__ import annotations

import asyncio
import json
import ssl
import sys
import time
from collections import Counter

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

WINDOW_S = 22.0
SPACING_S = 0.30
OUT = "C:/Users/NSDAA/CRYPTO/.cache/review/h1r/live_routes_out.json"

USDM = [
    "!bookTicker",
    "btcusdt@bookTicker",
    "btcusdt@depth@100ms",
    "!markPrice@arr@1s",
    "tradingSession",
    "btcusdt@kline_1m",
    "btcusdt@markPrice@1s",
]
COINM = [
    "btcusd_perp@bookTicker",
    "btcusd_perp@depth@100ms",
    "btcusd_perp@markPrice@1s",
    "btcusd_perp@kline_1m",
]
SILENT = [
    "btcusdt@depth@250ms",  # the 250 ms suffix (plan: acknowledged and silent)
    "BTCUSDT@bookTicker",  # upper case
    "btcusd@markPrice@1s",  # pair-level mark price (W5)
    "btcusdt@kline_1s",  # 1 s klines
    "nosuchsymbolusdt@bookTicker",  # invalid symbol
]

CELLS = [
    ("fstream.binance.com", "public", USDM + COINM),
    ("fstream.binance.com", "market", USDM + COINM),
    ("dstream.binance.com", "public", ["!bookTicker", "!markPrice@arr@1s", "tradingSession", *COINM]),
    ("dstream.binance.com", "market", ["!bookTicker", "!markPrice@arr@1s", "tradingSession", *COINM]),
]


def chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


async def session(host: str, route: str, names: list[str], *, error_probe: bool = False) -> dict:
    url = f"wss://{host}/{route}/stream"
    assert "/private" not in url and route in ("public", "market")
    started = time.monotonic()
    result: dict = {"url": url, "names": names, "replies": [], "sent": []}
    counts: Counter[str] = Counter()
    first_at: dict[str, float] = {}
    ctx = ssl.create_default_context()
    try:
        async with asyncio.timeout(WINDOW_S + 20):
            async with connect(
                url,
                ssl=ctx,
                proxy=None,
                ping_interval=None,
                ping_timeout=None,
                max_size=4 * 1024 * 1024,
                open_timeout=10,
                close_timeout=2,
                user_agent_header="review-probe",
            ) as ws:
                result["open_s"] = round(time.monotonic() - started, 3)
                req_id = 0
                frames: list[tuple[str, list[str]]] = []
                if error_probe:
                    frames.append(("SUBSCRIBE", ["btcusdt@bookTicker"]))
                else:
                    for part in chunks(names, 50):
                        frames.append(("SUBSCRIBE", part))
                    frames.append(("SUBSCRIBE", SILENT))
                    frames.append(("LIST_SUBSCRIPTIONS", []))

                async def reader() -> None:
                    async for message in ws:
                        now = round(time.monotonic() - started, 3)
                        if isinstance(message, bytes):
                            counts["<binary>"] += 1
                            continue
                        doc = json.loads(message)
                        if "stream" in doc:
                            name = doc["stream"]
                            counts[name] += 1
                            first_at.setdefault(name, now)
                        else:
                            result["replies"].append({"t": now, "doc": doc})

                task = asyncio.create_task(reader())
                for method, params in frames:
                    req_id += 1
                    body: dict = {"method": method, "id": req_id}
                    if method != "LIST_SUBSCRIPTIONS":
                        body["params"] = params
                    await ws.send(json.dumps(body))
                    result["sent"].append({"t": round(time.monotonic() - started, 3), "doc": body})
                    await asyncio.sleep(SPACING_S)
                if error_probe:
                    await asyncio.sleep(3.0)
                    before = sum(counts.values())
                    req_id += 1
                    body = {"method": "SUBSCRIBE", "params": [""], "id": req_id}
                    await ws.send(json.dumps(body))
                    sent_at = time.monotonic()
                    result["sent"].append({"t": round(sent_at - started, 3), "doc": body})
                    result["frames_before_error"] = before
                    try:
                        await asyncio.wait_for(asyncio.shield(task), timeout=12.0)
                        result["closed_after_error_s"] = round(time.monotonic() - sent_at, 3)
                    except ConnectionClosed as exc:
                        result["closed_after_error_s"] = round(time.monotonic() - sent_at, 3)
                        result["error_close"] = [exc.rcvd.code if exc.rcvd else None, exc.rcvd.reason if exc.rcvd else None]
                    except TimeoutError:
                        result["closed_after_error_s"] = None
                    result["frames_after_error"] = sum(counts.values()) - before
                else:
                    await asyncio.sleep(WINDOW_S)
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, ConnectionClosed):
                    pass
                result["close_code_local"] = ws.close_code
    except ConnectionClosed as exc:
        result["closed_exc"] = [exc.rcvd.code if exc.rcvd else None, exc.rcvd.reason if exc.rcvd else None]
    except (OSError, TimeoutError) as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:200]
    result["counts"] = dict(counts)
    result["first_at"] = first_at
    result["duration_s"] = round(time.monotonic() - started, 3)
    return result


async def main() -> None:
    out = []
    if len(sys.argv) > 1:
        which = sys.argv[1]
        if which == "error":
            out.append(await session("fstream.binance.com", "public", [], error_probe=True))
        else:
            host, route, names = CELLS[int(which)]
            out.append(await session(host, route, names))
        with open(OUT.replace(".json", f"_{which}.json"), "w", encoding="utf-8") as handle:
            json.dump(out, handle, ensure_ascii=True, indent=1)
        print(json.dumps(out, ensure_ascii=True)[:3000])
        return
    for host, route, names in CELLS:
        res = await session(host, route, names)
        print(res["url"], "counts:", json.dumps(res["counts"], ensure_ascii=True), file=sys.stderr)
        out.append(res)
        await asyncio.sleep(1.0)
    res = await session("fstream.binance.com", "public", [], error_probe=True)
    out.append(res)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(out, handle, ensure_ascii=True, indent=1)


if __name__ == "__main__":
    asyncio.run(main())
