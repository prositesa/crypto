import json, glob, bisect, statistics
out = []
for p in sorted(glob.glob("rest/agg2/*.json")):
    rows = json.load(open(p))
    sym, t0 = p.split("\\")[-1].split("/")[-1][:-5].split("_")
    t0 = int(t0)
    ts = [r["T"] for r in rows]; px = [float(r["p"]) for r in rows]; nq = [float(r["p"]) * float(r["q"]) for r in rows]
    i0 = bisect.bisect_left(ts, t0)
    pre = px[max(0, i0 - 200):i0] or px[:50]
    base = statistics.median(pre)
    win = range(i0, len(px))
    up = max(px[i] for i in win) / base - 1; dn = min(px[i] for i in win) / base - 1
    s = 1 if abs(up) >= abs(dn) else -1
    mv = lambda x: s * (x / base - 1) * 100
    k_ext = max(win, key=lambda i: s * px[i])
    total = mv(px[k_ext])
    on = next(i for i in win if mv(px[i]) >= 1.0)
    t_on = ts[on]
    def reach(f):
        return (ts[next(i for i in win if mv(px[i]) >= f * total)] - t_on) / 1000
    def at(t):
        j = bisect.bisect_right(ts, t) - 1
        return px[j] if j >= 0 else px[0]
    cover_end = ts[-1]
    print(f"\n{sym} minute {t0}: {len(rows)} trades, data to +{(cover_end - t0)/1000:.0f}s; move {total:+.1f}% (dir {'UP' if s>0 else 'DOWN'}) "
          f"onset(>=1%) at +{(t_on - t0)/1000:.2f}s; extreme {(ts[k_ext]-t_on)/1000:.2f}s after onset; 50% at {reach(0.5):.2f}s, 80% at {reach(0.8):.2f}s")
    j1 = bisect.bisect_right(ts, t_on + 300)
    print(f"  in the first 0.3 s after onset: price {mv(at(t_on+300)):+.2f}% ({mv(at(t_on+300))/total*100:.0f}% of the whole move), {j1-on} trades, {sum(nq[on:j1]):,.0f} USDT")
    for D in (0.3, 0.6, 1.3, 3.0):
        te = t_on + D * 1000
        e = at(te)
        res = []
        for H in (10, 30, 60):
            if te + H * 1000 <= cover_end:
                res.append(f"+{H}s {s*(at(te+H*1000)/e-1)*100:+.2f}%")
            else:
                res.append(f"+{H}s n/a")
        jj = [i for i in win if te <= ts[i] <= te + 30000]
        mae = min((s * (px[i] / e - 1) * 100 for i in jj), default=float('nan'))
        mfe = max((s * (px[i] / e - 1) * 100 for i in jj), default=float('nan'))
        print(f"  entry at onset+{D}s: {mv(e):+.2f}% from base; after entry {', '.join(res)}; next 30s best {mfe:+.2f}% worst {mae:+.2f}%")
