"""Delay between a book-top change (T) and its delivery, for !bookTicker (throttled) vs <s>@bookTicker."""
import collections, sys
sys.path.insert(0, ".")
from load import D, files, load

def pct(v, p):
    v = sorted(v); return v[max(0, -(-p * len(v) // 100) - 1)]

by = collections.defaultdict(list)
for p in files():
    name = p.replace(D + "/", "")
    for ts, stream, data in load(p):
        if not isinstance(data, dict) or data.get("e") != "bookTicker":
            continue
        T = data.get("T")
        if not isinstance(T, int):
            continue
        d = ts / 1e6 - T
        if stream == "!bookTicker":
            by[("THROTTLED", name)].append(d)
        elif stream and stream.endswith("@bookTicker"):
            by[("REALTIME", name)].append(d)
        elif stream is None:
            by[("RAW(unknown stream)", name)].append(d)
for k in sorted(by):
    v = by[k]
    if len(v) < 50:
        continue
    gt2 = sum(1 for x in v if x > 2000 + 150) / len(v)
    gt8 = sum(1 for x in v if x > 8000 + 150) / len(v)
    print(f"{k[0]:20s} {k[1][-34:]:34s} n={len(v):6d} p50 {pct(v,50):7.0f} p90 {pct(v,90):7.0f} p99 {pct(v,99):7.0f} max {max(v):8.0f}  >2.15s {gt2:6.1%}  >8.15s {gt8:6.2%}")
allt = [x for k, v in by.items() if k[0] == "THROTTLED" for x in v]
if allt:
    print("ALL THROTTLED n=%d p50 %.0f p90 %.0f p95 %.0f p99 %.0f max %.0f; share > 2150 ms %.1f%%; > 8150 ms %.2f%%; mean excess over 2000 ms %.0f ms" % (
        len(allt), pct(allt,50), pct(allt,90), pct(allt,95), pct(allt,99), max(allt),
        100*sum(1 for x in allt if x > 2150)/len(allt), 100*sum(1 for x in allt if x > 8150)/len(allt),
        sum(max(0, x - 2000) for x in allt)/len(allt)))
