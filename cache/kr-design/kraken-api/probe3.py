"""Third set (2026-10-16): keyless public error-shape captures and a short public WebSocket error capture.

REST: 4 GETs, one every 6 s. WS: one public session of about 12 s (invalid product, invalid feed, a book
snapshot plus its first deltas for PF_SOLUSD). No key, no challenge, no signed request.
Run: .venv/Scripts/python.exe -I probe3.py <outdir>
"""
import asyncio
import http.client
import json
import sys
import time
from pathlib import Path

from websockets.asyncio.client import connect

UA = "trader-research/0.1 (keyless docs check)"
CALLS = [
    ("error_orderbook_unknown_symbol", "/derivatives/api/v3/orderbook?symbol=PF_NOSUCHUSD"),
    ("error_funding_hist_not_perp", "/derivatives/api/v3/historical-funding-rates?symbol=FF_XBTUSD_261030"),
    ("error_unknown_path", "/derivatives/api/v3/nosuchpath"),
    ("error_candles_bad_resolution", "/api/charts/v1/trade/PF_XBTUSD/7m"),
]


def rest(out):
    conn = http.client.HTTPSConnection("futures.kraken.com", timeout=30)
    log = []
    for name, path in CALLS:
        conn.request("GET", path, headers={"User-Agent": UA, "Accept": "application/json"})
        r = conn.getresponse()
        body = r.read()
        (out / f"{name}.json").write_bytes(body)
        log.append({"name": name, "url": "https://futures.kraken.com" + path, "status": r.status,
                    "content_type": r.getheader("Content-Type"), "bytes": len(body), "body_head": body[:300].decode("utf-8", "replace")})
        print(name, r.status, body[:200], flush=True)
        time.sleep(6)
    return log


async def ws(out):
    msgs = []
    t0 = time.time()
    async with connect("wss://futures.kraken.com/ws/v1", max_size=2 ** 24) as w:
        for s in ({"event": "subscribe", "feed": "book", "product_ids": ["PF_NOSUCHUSD"]},
                  {"event": "subscribe", "feed": "nosuchfeed", "product_ids": ["PF_XBTUSD"]},
                  {"event": "subscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]}):
            await w.send(json.dumps(s))
        deltas = 0
        while time.time() - t0 < 12:
            try:
                raw = await asyncio.wait_for(w.recv(), timeout=3)
            except asyncio.TimeoutError:
                continue
            m = json.loads(raw)
            if m.get("feed") == "book":
                deltas += 1
                if deltas > 40:
                    continue
            if m.get("feed") == "book_snapshot":
                m = {**m, "bids": m["bids"][:25], "asks": m["asks"][:25], "_trimmed_to_25_levels_from": [len(m["bids"]), len(m["asks"])]}
            msgs.append(m)
        await w.send(json.dumps({"event": "unsubscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]}))
        try:
            msgs.append(json.loads(await asyncio.wait_for(w.recv(), timeout=3)))
        except asyncio.TimeoutError:
            pass
    (out / "ws_errors_and_book_sol.json").write_text(json.dumps(msgs, indent=1), encoding="utf-8")
    print("ws msgs", len(msgs), [m.get("event") or m.get("feed") for m in msgs[:8]])


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    log = rest(out)
    (out / "probe3-log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    asyncio.run(ws(out))


if __name__ == "__main__":
    main()
