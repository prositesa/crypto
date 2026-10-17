"""Needed silence_k: per symbol-capture, max gap x mean rate (gap in mean intervals), real-time tops."""
import collections, sys
sys.path.insert(0, ".")
from load import D, files, load
def pct(v, p):
    v = sorted(v); return v[max(0, -(-p * len(v) // 100) - 1)]
rows = []
for p in files():
    name = p.replace(D + "/", "")
    per = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and stream and stream.endswith("@bookTicker") and stream != "!bookTicker":
            per[data["s"]].append((ts / 1e6, data["u"]))
    for sym, r in per.items():
        r.sort(); t = []; last = -1
        for ms, u in r:
            if u > last: t.append(ms); last = u
        if len(t) < 50: continue
        span = (t[-1] - t[0]) / 1000; rate = (len(t) - 1) / span
        gaps = [b - a for a, b in zip(t, t[1:])]
        rows.append((max(gaps) * rate / 1000, max(gaps), rate, name[-28:], sym))
ks = [r[0] for r in rows]
print(f"symbol-captures with >= 50 changes: {len(rows)}; max gap in mean intervals: p50 {pct(ks,50):.1f} p90 {pct(ks,90):.1f} p99 {pct(ks,99):.1f} max {max(ks):.1f}")
print(f"share of symbol-captures whose max gap exceeds 12 mean intervals: {sum(1 for k in ks if k > 12)/len(ks):.0%}")
fast = [r for r in rows if r[2] >= 6]
print(f"symbols at >= 6 changes/s (T_s = the 2000 ms floor): {len(fast)}; max gap p50 {pct([r[1] for r in fast],50):.0f} ms p90 {pct([r[1] for r in fast],90):.0f} ms max {max(r[1] for r in fast):.0f} ms; share with max gap > 2000 ms {sum(1 for r in fast if r[1] > 2000)/len(fast):.0%}")
for r in sorted(rows, reverse=True)[:8]:
    print(f"  k_needed {r[0]:6.1f}  max gap {r[1]:7.0f} ms rate {r[2]:6.2f}/s {r[3]} {r[4]}")
