"""W7: diff-depth capture + REST snapshots (public GET /fapi/v1/depth) on a fixed schedule."""
import asyncio
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wscap  # noqa: E402

SCHEDULE = [
    # (seconds after start, symbol, limit, tag)
    (5.0, "BTCUSDT", 1000, "a"),
    (6.5, "ATOMUSDT", 1000, "a"),
    (8.0, "XAUUSDT", 1000, "a"),
    (9.5, "BTCUSDT_261225", 1000, "a"),
    (62.0, "BTCUSDT", 1000, "b"),
    (63.5, "ATOMUSDT", 1000, "b"),
    (65.0, "XAUUSDT", 1000, "b"),
    (66.5, "BTCUSDT_261225", 1000, "b"),
]


def fetch(sym, limit, tag):
    url = f"https://fapi.binance.com/fapi/v1/depth?symbol={sym}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "design-probe/1.0"})
    t0 = time.time_ns()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            t1 = time.time_ns()
            hdr = {k.lower(): v for k, v in r.headers.items()}
            st = r.status
    except Exception as e:
        t1 = time.time_ns()
        body = repr(e).encode()
        hdr = {}
        st = -1
    rec = {"sym": sym, "limit": limit, "tag": tag, "t0": t0, "t1": t1, "status": st,
           "weight_hdr": hdr.get("x-mbx-used-weight-1m"), "len": len(body), "body": body.decode("utf-8", "replace")}
    with open(f"{HERE}/ob_snap_{sym}_{tag}.json", "w", encoding="utf-8") as f:
        json.dump(rec, f)
    with open(f"{HERE}/budget.log", "a", encoding="utf-8") as bl:
        bl.write(f"REST depth {sym} limit={limit} status={st} used_weight_hdr={rec['weight_hdr']}\n")
    return rec


async def snapper(start_mono):
    loop = asyncio.get_running_loop()
    for at, sym, limit, tag in SCHEDULE:
        d = at - (time.monotonic() - start_mono)
        if d > 0:
            await asyncio.sleep(d)
        rec = await loop.run_in_executor(None, fetch, sym, limit, tag)
        print(f"snapshot {sym} {tag} status={rec['status']} rtt_ms={(rec['t1']-rec['t0'])/1e6:.0f} weight_hdr={rec['weight_hdr']} len={rec['len']}")


async def main():
    start = time.monotonic()
    t = asyncio.create_task(snapper(start))
    await wscap.main(f"{HERE}/w7_orderbook.cfg.json")
    await t


asyncio.run(main())
