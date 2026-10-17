"""Scratch sizing for the Phase 12 design (architect). Not product code."""
import json, sys, zlib, lzma, array, datetime as dt
from pathlib import Path
ei = json.load(open(sys.argv[1], encoding="utf-8"))
now = 1792090275998
MONTH = 30.4375 * 86400000
tot = 0.0; per = {}
for s in ei["symbols"]:
    if s["contractType"] not in ("PERPETUAL", "TRADIFI_PERPETUAL"):
        continue
    start = s["onboardDate"]; end = min(s.get("deliveryDate") or now, now)
    m = max(0.0, (end - start) / MONTH)
    tot += m; per[s["contractType"] + ":" + s["status"]] = per.get(s["contractType"] + ":" + s["status"], 0) + m
print("symbol-months in current exchangeInfo (perpetuals):", round(tot), {k: round(v) for k, v in per.items()})
print("1m bars:", round(tot * 43830 / 1e9, 2), "billion")
# compression of BTCUSDT 120d (open, close, volume) as fixed point delta columns
rows = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
n = len(rows)
def col(ix, scale):
    return [int(round(r[ix] * scale)) for r in rows]
cols = [col(1, 10), col(2, 10), col(3, 1000)]
raw = b""; delta = b""
for c in cols:
    raw += array.array("q", c).tobytes()
    d = [c[0]] + [c[i] - c[i - 1] for i in range(1, n)]
    delta += array.array("q", d).tobytes()
for name, blob in (("raw int64", raw), ("delta int64", delta)):
    z = zlib.compress(blob, 6); x = lzma.compress(blob, preset=6)
    print(f"{name}: {len(blob)/n/3:.1f} B/field raw, zlib6 {len(z)/n/3:.2f} B/field, lzma6 {len(x)/n/3:.2f} B/field")
