"""Catch-up delay of !bookTicker: per real-time change, the time until a !bookTicker row with u >= it."""
import bisect, collections, sys
sys.path.insert(0, ".")
from load import D, files, load

def pct(v, p):
    v = sorted(v); return v[max(0, -(-p * len(v) // 100) - 1)]

allc = []
per = []
for p in files():
    name = p.replace(D + "/", "")
    rt = collections.defaultdict(list); th = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if not isinstance(data, dict) or data.get("e") != "bookTicker":
            continue
        (th if stream == "!bookTicker" else rt if stream and stream.endswith("@bookTicker") else {}).setdefault(data["s"], []).append((ts / 1e6, data["u"])) if stream in ("!bookTicker",) or (stream and stream.endswith("@bookTicker")) else None
    for sym in set(rt) & set(th):
        r = sorted(rt[sym]); t = sorted(th[sym])
        if len(t) < 3:
            continue
        end = t[-1][0]
        delays = []
        for (tc, uc) in r:
            if tc < t[0][0] or tc > end:
                continue
            # first throttled row after tc with u >= uc
            i = bisect.bisect_left(t, (tc, -1))
            d = None
            for tt, ut in t[i:]:
                if ut >= uc:
                    d = tt - tc; break
            if d is not None:
                delays.append(d)
        if delays:
            allc.extend(delays)
            per.append((max(delays), pct(delays, 99), pct(delays, 50), len(delays), name[-30:], sym))
for row in sorted(per, reverse=True):
    print(f"max {row[0]/1000:5.1f}s p99 {row[1]/1000:5.1f}s p50 {row[2]/1000:4.1f}s n={row[3]:6d} {row[4]} {row[5]}")
print(f"ALL changes n={len(allc)} p50 {pct(allc,50)/1000:.1f}s p90 {pct(allc,90)/1000:.1f}s p99 {pct(allc,99)/1000:.1f}s max {max(allc)/1000:.1f}s; share > 8 s {sum(1 for x in allc if x > 8000)/len(allc):.2%}; > 5 s {sum(1 for x in allc if x > 5000)/len(allc):.1%}")
print(f"margin of data.verify_grace_throttled_ms 8000 vs max catch-up: {8000/max(allc):.2f}x; plus follow-up slack 1 s and publisher pass")
