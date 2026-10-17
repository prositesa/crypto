"""Scratch probe (infra-execution reviewer, 2026-10-15): cost of walking the USD-M book.

Public GETs only: 1 x /fapi/v1/ticker/24hr (weight 40) and 3 x /fapi/v1/depth limit=100 (weight 5).
Prints, per symbol, the spread and the average-price slippage versus mid of a marketable buy of
1k, 10k and 50k USDT notional, and the used-weight header after each call.
"""

import json
import statistics
import time
import urllib.request

BASE = "https://fapi.binance.com"


def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "scratch-probe"})
    with urllib.request.urlopen(req, timeout=15) as r:
        w = r.headers.get("X-MBX-USED-WEIGHT-1M")
        return json.loads(r.read()), w


def walk(asks, notional):
    left = notional
    qty = 0.0
    cost = 0.0
    for p, q in asks:
        p = float(p)
        q = float(q)
        take = min(left, p * q)
        qty += take / p
        cost += take
        left -= take
        if left <= 1e-9:
            return cost / qty, True
    return (cost / qty if qty else float("nan")), False


def main():
    t0 = time.time()
    tick, w = get("/fapi/v1/ticker/24hr")
    print("ticker24hr rows", len(tick), "used weight", w)
    rows = [t for t in tick if t["symbol"].endswith("USDT") and "_" not in t["symbol"]]
    rows = [t for t in rows if float(t["quoteVolume"]) > 0]
    rows.sort(key=lambda t: float(t["quoteVolume"]))
    vols = [float(t["quoteVolume"]) for t in rows]
    print("USDT perps with volume", len(rows), "median 24h quote vol %.0f" % statistics.median(vols))
    picks = ["BTCUSDT", rows[len(rows) // 2]["symbol"], rows[len(rows) // 10]["symbol"]]
    for s in picks:
        qv = next(float(t["quoteVolume"]) for t in rows if t["symbol"] == s)
        d, w = get(f"/fapi/v1/depth?symbol={s}&limit=100")
        bid = float(d["bids"][0][0])
        ask = float(d["asks"][0][0])
        mid = (bid + ask) / 2
        spread_bps = (ask - bid) / mid * 1e4
        out = []
        for n in (1_000, 10_000, 50_000):
            avg, full = walk(d["asks"], n)
            out.append("%dk: %.2f bps%s" % (n // 1000, (avg - mid) / mid * 1e4, "" if full else " (book<100 lv)"))
        depth_10bps = sum(float(p) * float(q) for p, q in d["asks"] if float(p) <= mid * 1.001)
        print(
            f"{s}: 24h quote vol {qv:,.0f}; spread {spread_bps:.2f} bps; ask depth within 10 bps "
            f"{depth_10bps:,.0f} USDT; " + "; ".join(out) + f"; used weight {w}"
        )
    print("elapsed %.1f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
