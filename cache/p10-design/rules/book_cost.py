"""Round-trip cost of a 10,000 USDT taker order for each sampled symbol (one depth snapshot each, keyless).

GET /fapi/v1/depth?limit=50 (weight 2) per symbol, one request every 2.6 s. Cost = 2 x 5 bps taker fee
(paper default; real tier UNVERIFIED) + the walk from mid to the volume-weighted fill price on each side.
A side whose 50 levels cannot fill the notional is marked None (too thin for 10k at this instant).
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE / "sample"
NOTIONALS = (1_000.0, 10_000.0)
FEE_BPS = 5.0


def get(params):
    time.sleep(2.6)
    url = "https://fapi.binance.com/fapi/v1/depth?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "p10-rules-design/1"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https host
        return json.loads(r.read())


def walk(levels, notional):
    got, cost = 0.0, 0.0
    for p, q in levels:
        p, q = float(p), float(q)
        take = min(q, (notional - cost) / p)
        got += take
        cost += take * p
        if cost >= notional - 1e-9:
            return cost / got
    return None


def main():
    chosen = json.loads((S / "chosen.json").read_text())
    out, detail = {}, {}
    for tier, sym, _ in chosen:
        book = get({"symbol": sym, "limit": 50})
        bid, ask = float(book["bids"][0][0]), float(book["asks"][0][0])
        mid = (bid + ask) / 2
        row = {"spread_bps": (ask - bid) / mid * 1e4}
        for n in NOTIONALS:
            pb, ps = walk(book["asks"], n), walk(book["bids"], n)
            row[f"rt_{int(n)}"] = None if pb is None or ps is None else 2 * FEE_BPS + (pb - mid) / mid * 1e4 + (mid - ps) / mid * 1e4
        detail[sym] = row
        out[sym] = row["rt_10000"]
        print(tier, sym, {k: (round(v, 1) if v is not None else None) for k, v in row.items()}, flush=True)
    (S / "book_cost.json").write_text(json.dumps(out))
    (S / "book_cost_detail.json").write_text(json.dumps(detail))


if __name__ == "__main__":
    main()
