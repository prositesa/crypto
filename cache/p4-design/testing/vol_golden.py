"""Scratch: full-precision reference values for the replay goldens (Wilder ATR14, SMA ATR14)."""
import json, sys
from decimal import Decimal as D, Context, ROUND_HALF_EVEN
from pathlib import Path
C = Context(prec=50, rounding=ROUND_HALF_EVEN)
root = Path(sys.argv[1]) / "tests/unit/domain/data"
for name in ("klines_btcusdt_1m.json", "klines_xauusdt_1h.json"):
    d = json.loads((root / name).read_text(encoding="utf-8"))
    rows = d["rows"][:-1]
    trs, prev = [], None
    for r in rows:
        h, l, c = D(r[2]), D(r[3]), D(r[4])
        trs.append(h - l if prev is None else max(h - l, abs(h - prev), abs(l - prev))); prev = c
    n = 14
    w = C.divide(sum(trs[:n]), D(n))
    for tr in trs[n:]:
        w = C.divide(C.add(C.multiply(w, D(n - 1)), tr), D(n))
    sma = C.divide(sum(trs[-n:]), D(n))
    print(name, "bars", len(rows), "first_open", rows[0][0], "last_open", rows[-1][0], "last_close", rows[-1][4])
    print("  wilder", w)
    print("  sma14 ", sma)
    print("  TR first/last", trs[0], trs[-1], "max TR", max(trs))
