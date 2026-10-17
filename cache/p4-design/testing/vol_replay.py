"""Scratch: realised-volatility figures on the Phase 3 captured klines (read-only)."""
import json, math, sys
from decimal import Decimal as D, getcontext
from pathlib import Path
getcontext().prec = 40
root = Path(sys.argv[1])

def rows(name):
    data = json.loads((root / "tests/unit/domain/data" / name).read_text(encoding="utf-8"))
    return data["interval"], data["rows"]

def closed(rs):
    return rs[:-1]  # the last row is the forming bar (README)

def atr(rs, n):
    trs = []
    prev = None
    for r in rs:
        h, l, c = D(r[2]), D(r[3]), D(r[4])
        tr = h - l if prev is None else max(h - l, abs(h - prev), abs(l - prev))
        trs.append(tr); prev = c
    # Wilder
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a, D(rs[-1][4])

def ewma_vol(rs, lam):
    closes = [float(r[4]) for r in rs]
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    var = rets[0] ** 2
    for x in rets[1:]:
        var = lam * var + (1 - lam) * x * x
    sd = math.sqrt(sum(x * x for x in rets) / len(rets))
    zeros = sum(1 for x in rets if x == 0.0)
    return math.sqrt(var), sd, len(rets), zeros, min(rets), max(rets)

for name in ("klines_btcusdt_1m.json", "klines_xauusdt_1h.json", "klines_netusdt_1m_flat.json",
             "klines_usdbrlusdt_1m_flat.json", "klines_btcusd_perp_1m_coinm.json"):
    interval, rs = rows(name)
    c = closed(rs)
    print(name, interval, "rows", len(rs), "closed", len(c))
    if len(c) >= 15:
        a, last = atr(c, 14)
        print("  ATR14", a.quantize(D("0.0001")), "close", last, "ATR/close bps", (a / last * 10000).quantize(D("0.01")))
    if len(c) >= 3:
        ew, sd, n, zeros, lo, hi = ewma_vol(c, 0.94)
        print(f"  ewma94 {ew:.6e} sd {sd:.6e} n {n} zero-returns {zeros} min {lo:.3e} max {hi:.3e}")
