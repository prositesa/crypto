import json, glob, bisect
def load(p):
    a = json.load(open(p))
    return [(x["T"], float(x["p"]), float(x["q"]), x["m"]) for x in a]
for p in sorted(glob.glob("rest/agg_*.json")):
    tr = load(p)
    sym = p.split("agg_")[1].split("_")[0]
    t_first, t_last = tr[0][0], tr[-1][0]
    ref_t0 = int(p.split("_")[-1].split(".")[0])
    print(f"\n{sym} window from {ref_t0}: {len(tr)} aggTrades covering {(t_last - t_first)/1000:.1f} s")
    ts = [t for t, *_ in tr]; px = [x for _, x, *_ in tr]
    # onset: first trade whose price differs >= 1% from the median price of the first 20 trades, direction of the biggest excursion
    base = sorted(px[:20])[10]
    mx, mn = max(px), min(px)
    up = mx / base - 1; dn = mn / base - 1
    sign = 1 if abs(up) >= abs(dn) else -1
    ext = mx if sign > 0 else mn
    t_ext = ts[px.index(ext)]
    onset = next((i for i, x in enumerate(px) if sign * (x / base - 1) >= 0.01), None)
    if onset is None:
        print("no 1% move inside the fetched trades"); continue
    t_on = ts[onset]
    total = sign * (ext / base - 1)
    def t_reach(frac):
        thr = base * (1 + sign * frac * total)
        i = next(i for i, x in enumerate(px) if sign * (x - thr) >= 0)
        return (ts[i] - t_on) / 1000
    print(f" base {base:.6g} extreme {ext:.6g} ({sign*total*100:+.2f}% in fetched trades); onset(1%) at +{(t_on - t_first)/1000:.1f}s; "
          f"extreme reached {(t_ext - t_on)/1000:.2f}s after onset; 50% of move at {t_reach(0.5):.2f}s, 80% at {t_reach(0.8):.2f}s")
    # entry if the order reaches the engine D seconds after onset: price = last trade price at or before t_on + D
    for D in (0.3, 0.6, 1.2, 3.0):
        i = bisect.bisect_right(ts, t_on + D * 1000) - 1
        e = px[i]
        left = sign * (ext / e - 1) * 100
        end = px[-1]
        print(f"  order at engine onset+{D}s: price {sign*(e/base-1)*100:+.2f}% from base; remaining to extreme {left:+.2f}%; last fetched trade {sign*(end/e-1)*100:+.2f}% vs entry")
    # how many trades in the first second after onset and the max 1s move
    j = bisect.bisect_right(ts, t_on + 1000)
    print(f"  trades in first second after onset: {j - onset}; notional {sum(x*q for _, x, q, _ in tr[onset:j]):,.0f}")
