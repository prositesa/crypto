"""Appendix A defaults against the captured distributions (H4): margins = default / worst observed."""
import collections, glob, json, os, sys
sys.path.insert(0, ".")
from load import D, files, load

def pct(v, p):
    v = sorted(v); return v[max(0, -(-p * len(v) // 100) - 1)]

canary = collections.defaultdict(list)   # link -> [(max gap ms, file)]
mark_sym = []                             # per-symbol mark gap (arrays and single)
bar = []                                  # closed bar arrival - close time
lag = collections.defaultdict(list)       # file -> recv - E (ms) of data frames with E
for p in files():
    name = p.replace(D + "/", "")
    series = collections.defaultdict(list)
    msym = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if not isinstance(data, dict):
            continue
        ms = ts / 1e6
        e = data.get("e")
        if stream == "!bookTicker":
            series["fstream/public !bookTicker"].append(ms)
        if e == "ARRAY" and stream and not stream.endswith("@1s"):
            continue
        if e == "ARRAY" and data["rows"] and isinstance(data["rows"][0], dict) and data["rows"][0].get("e") == "markPriceUpdate":
            series["fstream/market !markPrice@arr"].append(ms)
            for r in data["rows"]:
                if "s" in r: msym[r["s"]].append(ms)
            E = data["rows"][0].get("E")
            if isinstance(E, int): lag[name].append(ms - E)
            continue
        if e == "depthUpdate" and data.get("s") == "BTCUSD_PERP" and "dstream" in (stream or name) or (e == "depthUpdate" and data.get("s") == "BTCUSD_PERP" and name.endswith("c3.log")):
            series["dstream/public btcusd_perp@depth"].append(ms)
        if e == "markPriceUpdate" and data.get("s") and stream and stream.endswith("@1s"):
            msym[data["s"]].append(ms)
            if data.get("s") == "BTCUSD_PERP":
                series["dstream/market btcusd_perp@markPrice@1s"].append(ms)
        if e == "kline" and data.get("k", {}).get("x") is True:
            bar.append((ms - data["k"]["T"], data["k"]["i"], data["s"], name[-26:]))
        E = data.get("E")
        if isinstance(E, int) and e in ("bookTicker", "depthUpdate", "markPriceUpdate"):
            lag[name].append(ms - E)
    for link, t in series.items():
        t.sort()
        if len(t) >= 20:
            g = [b - a for a, b in zip(t, t[1:])]
            canary[link].append((max(g), pct(g, 99), len(t), name[-30:]))
    for sym, t in msym.items():
        t.sort()
        if len(t) >= 20:
            g = [b - a for a, b in zip(t, t[1:])]
            mark_sym.append((max(g), sym, name[-30:], len(t)))

print("== data.conn_silence_ms 3000 vs canary gaps")
for link, rows in sorted(canary.items()):
    w = max(rows)
    print(f"  {link:40s} worst max gap {w[0]:6.0f} ms (p99 {w[1]:.0f}) in {w[3]}; series {len(rows)}; margin {3000 / w[0]:.2f}x")
print("== data.max_age_ms.mark 4000 vs per-symbol mark gaps")
w = sorted(mark_sym, reverse=True)[:3]
print(f"  symbol series {len(mark_sym)}; worst {w[0][0]:.0f} ms {w[0][1]} {w[0][2]}; margin {4000 / w[0][0]:.2f}x; next {[(round(x[0]), x[1]) for x in w[1:]]}")
print("== data.max_age_ms.bar_close 8000 vs closed-bar arrival (recv - close T)")
d = [x[0] for x in bar]
print(f"  n {len(d)} p50 {pct(d,50):.0f} p99 {pct(d,99):.0f} max {max(d):.0f} ms; margin {8000 / max(d):.2f}x; worst {sorted(bar, reverse=True)[:2]}")
print("== MD-05 lag (recv - E, PC clock; true lag = this + offset, offset -90..-149 ms) + uncertainty 147 vs data.lag_warn_ms 1500")
allv = []
for name, v in lag.items():
    if len(v) >= 50:
        allv.extend(v)
p95s = sorted(((pct(v, 95), name) for name, v in lag.items() if len(v) >= 200), reverse=True)
print(f"  frames {len(allv)}; p50 {pct(allv,50):.0f} p95 {pct(allv,95):.0f} p99 {pct(allv,99):.0f} max {max(allv):.0f}; worst capture p95 {p95s[0][0]:.0f} ({p95s[0][1][-28:]}); p95+147 margin vs 1500: {1500 / (p95s[0][0] + 147):.2f}x, vs 3000: {3000 / (p95s[0][0] + 147):.2f}x")
print("== MD-06 excess of the 30 s median over its minimum (within a capture) vs data.lag_excess_warn_ms 800")
worst_ex = []
for name, v in lag.items():
    pass
# recompute per capture with timestamps
ex = []
for p in files():
    name = p.replace(D + "/", "")
    pts = []
    for ts, stream, data in load(p):
        if isinstance(data, dict) and isinstance(data.get("E"), int) and data.get("e") in ("bookTicker", "depthUpdate", "markPriceUpdate"):
            pts.append((ts / 1e6, ts / 1e6 - data["E"]))
    if len(pts) < 500:
        continue
    pts.sort()
    t0, t1 = pts[0][0], pts[-1][0]
    meds = []
    t = t0 + 30000
    while t <= t1:
        win = [l for a, l in pts if t - 30000 <= a <= t]
        if len(win) >= 5:
            meds.append(pct(win, 50))
        t += 1000
    if meds:
        ex.append((max(m - min(meds[: i + 1]) for i, m in enumerate(meds)), name[-30:]))
ex.sort(reverse=True)
print(f"  captures {len(ex)}; worst excess {ex[0][0]:.0f} ms ({ex[0][1]}); margin {800 / max(ex[0][0], 1):.1f}x (captures are 60-90 s, the baseline span is 600 s: UNVERIFIED for longer spans)")
print("== MD-07 REST round trip vs data.rest_rtt_warn_ms 1000 / fail 4000")
rt = collections.defaultdict(list)
for f in glob.glob(D + "/**/*.jsonl", recursive=True):
    if "rest" not in os.path.basename(f) and os.path.basename(f) != "log.jsonl":
        continue
    with open(f, encoding="utf-8") as fh:
        for line in fh:
            try: r = json.loads(line)
            except ValueError: continue
            if not isinstance(r, dict): continue
            host = r.get("host"); ms = r.get("rtt_ms", r.get("ms"))
            size = r.get("bytes", r.get("wire"))
            if host and isinstance(ms, (int, float)) and (size is None or size <= 65536) and r.get("status") == 200:
                h = "dapi" if "d" == host[:1] else "fapi"
                rt[h].append(ms)
for h, v in sorted(rt.items()):
    print(f"  {h}: n {len(v)} p50 {pct(v,50):.0f} p90 {pct(v,90):.0f} max {max(v):.0f} ms; warn margin vs p50 {1000/pct(v,50):.2f}x; live 2026-10-11 dapi median 1637 ms -> {1000/1637:.2f}x")
