"""Mark price gaps (per symbol and arrays), canary gaps per connection, bar-close delay, throttle interval."""

import collections
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/an")
from load import D, files, load


def pct(v, p):
    v = sorted(v)
    return v[max(0, -(-p * len(v) // 100) - 1)]


print("== A. per-symbol markPrice@1s gap (recv), per file/symbol (series of >= 20 rows)")
worst = []
arr_gaps = []
arr_present = collections.defaultdict(lambda: collections.defaultdict(list))
for p in files():
    name = p.replace(D + "/", "")
    per = collections.defaultdict(list)
    arrays = []
    for ts, stream, data in load(p):
        if not isinstance(data, dict):
            continue
        if data.get("e") == "markPriceUpdate" and stream and stream.endswith("@1s"):
            per[data["s"]].append(ts / 1e6)
        elif data.get("e") == "ARRAY" and data["rows"] and isinstance(data["rows"][0], dict) and data["rows"][0].get("e") == "markPriceUpdate":
            arrays.append((ts / 1e6, {r["s"] for r in data["rows"]}, len(data["rows"])))
    for sym, t in per.items():
        if len(t) >= 20:
            g = [b - a for a, b in zip(t, t[1:])]
            worst.append((max(g), name, sym, len(t), pct(g, 50), pct(g, 99)))
    if len(arrays) >= 20:
        t = [a for a, _, _ in arrays]
        g = [b - a for a, b in zip(t, t[1:])]
        arr_gaps.append((name, len(arrays), min(g), pct(g, 50), pct(g, 99), max(g)))
        # per-symbol presence gap across arrays
        last = {}
        sym_gap = collections.defaultdict(float)
        for ts, syms, _n in arrays:
            for s in syms:
                if s in last:
                    sym_gap[s] = max(sym_gap[s], ts - last[s])
                last[s] = ts
        if sym_gap:
            mg = max(sym_gap.values())
            wsym = max(sym_gap, key=sym_gap.get)
            arr_gaps[-1] = (*arr_gaps[-1], f"per-symbol max gap {mg:.0f} ms ({wsym}); symbols {len(sym_gap)}")
for w in sorted(worst, reverse=True)[:8]:
    print(f"  max gap {w[0]:7.0f} ms  {w[1][-40:]:40s} {w[2]:14s} n={w[3]} p50 {w[4]:.0f} p99 {w[5]:.0f}")
print("  -> data.max_age_ms.mark=4000 margin vs worst per-symbol gap: %.2fx" % (4000 / max(w[0] for w in worst)))
print("== B. mark arrays: gap between consecutive arrays")
for a in arr_gaps:
    print("  ", a)

print("== C. canary candidates: max gap per stream class per file (recv gaps, ms)")
classes = {
    "!bookTicker": lambda s, d: s == "!bookTicker" or (s is None and False),
}
res = []
for p in files():
    name = p.replace(D + "/", "")
    ts_by = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if not isinstance(data, dict):
            continue
        if stream == "!bookTicker":
            ts_by["!bookTicker"].append(ts / 1e6)
        elif data.get("e") == "ARRAY" and data["rows"] and isinstance(data["rows"][0], dict) and data["rows"][0].get("e") == "markPriceUpdate":
            ts_by["!markPrice@arr"].append(ts / 1e6)
        elif data.get("e") == "depthUpdate" and data.get("s") in ("BTCUSD_PERP",):
            ts_by["BTCUSD_PERP@depth"].append(ts / 1e6)
        elif data.get("e") == "markPriceUpdate" and data.get("s") == "BTCUSD_PERP":
            ts_by["BTCUSD_PERP@markPrice"].append(ts / 1e6)
    for k, t in ts_by.items():
        if len(t) >= 50:
            g = [b - a for a, b in zip(t, t[1:])]
            res.append((k, name, len(t), max(g), pct(g, 99)))
for k in ("!bookTicker", "!markPrice@arr", "BTCUSD_PERP@depth", "BTCUSD_PERP@markPrice"):
    rows = sorted((r for r in res if r[0] == k), key=lambda r: -r[3])
    if rows:
        print(f"  {k}: worst max gap {rows[0][3]:.0f} ms ({rows[0][1][-30:]}), n series {len(rows)}; margin 3000/gap = {3000 / rows[0][3]:.2f}x")
        for r in rows[:3]:
            print("     ", r)

print("== D. closed-bar arrival delay: recv - kline close time (T) for x=true")
delays = []
for p in files():
    for ts, stream, data in load(p):
        if isinstance(data, dict) and data.get("e") == "kline" and data["k"].get("x") is True:
            delays.append((ts / 1e6 - data["k"]["T"], data["k"]["i"], data["s"], p.replace(D + "/", "")[-30:]))
if delays:
    d = [x[0] for x in delays]
    print(f"  n={len(d)} min {min(d):.0f} p50 {pct(d, 50):.0f} p95 {pct(d, 95):.0f} p99 {pct(d, 99):.0f} max {max(d):.0f} ms; margin 8000/max = {8000 / max(d):.2f}x")
    for x in sorted(delays, reverse=True)[:5]:
        print("    ", x)
    by = collections.Counter(x[1] for x in delays)
    print("  intervals:", dict(by))

print("== E. !bookTicker per-symbol row spacing (throttle)")
spacing = []
for p in files():
    name = p.replace(D + "/", "")
    if "w3_allbook" not in name and not name.endswith("c2.log") and "ws_c4" not in name:
        pass
    per = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and stream == "!bookTicker":
            per[data["s"]].append((ts / 1e6, data["u"]))
    for sym, rows in per.items():
        rows.sort()
        ids = set()
        t = []
        for ts, u in rows:
            if u in ids:
                continue
            ids.add(u)
            t.append(ts)
        if len(t) >= 8:
            g = [b - a for a, b in zip(t, t[1:])]
            spacing.append((name, sym, len(t), min(g), pct(g, 50), pct(g, 95), max(g)))
if spacing:
    print("  symbols with >= 8 distinct rows:", len(spacing))
    for s in sorted(spacing, key=lambda r: -r[6])[:6]:
        print(f"    max spacing {s[6]:.0f} ms  {s[0][-26:]} {s[1]} n={s[2]} min {s[3]:.0f} p50 {s[4]:.0f} p95 {s[5]:.0f}")
    print("  min spacing overall: %.0f ms" % min(s[3] for s in spacing))
    mx = max(s[6] for s in spacing)
    print("  throttled grace 8000 vs worst spacing of a BUSY symbol (p95 spacing max): %.0f -> %.2fx" % (max(s[5] for s in spacing), 8000 / max(s[5] for s in spacing)))
