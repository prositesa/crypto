"""Count messages on the legacy and the routed all-market liquidation streams for N seconds.

Public streams only, no key, 4 connections total (USD-M legacy /ws, USD-M routed /market/ws,
COIN-M legacy /ws, and the USD-M routed /public/ws as a control that should carry no forceOrder).
Prints, per URL: connected or the error, message count, first message keys.
"""

import asyncio
import json
import sys
import time

import websockets

URLS = {
    "cm_routed_market": "wss://dstream.binance.com/market/ws/!forceOrder@arr",
    "um_routed_market": "wss://fstream.binance.com/market/ws/!forceOrder@arr",
    "cm_legacy_ws": "wss://dstream.binance.com/ws/!forceOrder@arr",
}


async def watch(name: str, url: str, seconds: float, out: dict) -> None:
    rec = {"url": url, "connected": False, "count": 0, "error": None, "sample": None, "first_s": None}
    out[name] = rec
    t0 = time.monotonic()
    try:
        async with websockets.connect(url, open_timeout=15, close_timeout=3) as ws:
            rec["connected"] = True
            while time.monotonic() - t0 < seconds:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=max(0.1, seconds - (time.monotonic() - t0)))
                except asyncio.TimeoutError:
                    break
                rec["count"] += 1
                rec.setdefault("syms", []).append([json.loads(msg)["o"]["s"], json.loads(msg)["E"]])
                if rec["sample"] is None:
                    rec["sample"] = json.loads(msg)
                    rec["first_s"] = round(time.monotonic() - t0, 1)
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"{type(exc).__name__}: {exc}"


async def main() -> None:
    seconds = float(sys.argv[2])
    out: dict = {}
    await asyncio.gather(*(watch(n, u, seconds, out) for n, u in URLS.items()))
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for n, r in out.items():
        print(n, "connected" if r["connected"] else "NOT connected", "messages", r["count"], "first after", r["first_s"], "s", r["error"] or "")


if __name__ == "__main__":
    asyncio.run(main())
