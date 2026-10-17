"""2025-10-10 20:00-24:00 UTC: per-venue deviation from the other venues' median (1m closes); single-leg fade vs two-leg."""
import sys, os, json, math, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xv_an import load_series
COINS = ['BTC','ETH','SOL','XRP','DOGE','LINK','SUI','AVAX']
V = ['kr','bn','by','ok']
TAG = sys.argv[1] if len(sys.argv) > 1 else 'crash'
TAK = {'kr':5,'bn':5,'by':5.5,'ok':5}
res = {th: {'single': [], 'two': []} for th in (50, 100, 200, 400)}
lagstats = []
for c in COINS:
    S = {}
    for v in V:
        try: S[v] = load_series(v, c, TAG)
        except FileNotFoundError: pass
    ts = sorted(set.intersection(*[set(s[0]) for s in S.values()]))
    P = {v: S[v][0] for v in S}; VOL = {v: S[v][1] for v in S}
    dev = {}
    for t in ts:
        for v in S:
            others = [math.log(P[u][t]) for u in S if u != v]
            dev[(v, t)] = 1e4 * (math.log(P[v][t]) - st.median(others))
    # baseline: median deviation over the first 30 minutes (pre-crash)
    base = {v: st.median(dev[(v, t)] for t in ts[:30]) for v in S}
    # which venue reached its minute low first? lead of the low
    lows = {v: min(ts, key=lambda t: S[v][0][t]) for v in S}
    lagstats.append((c, {v: lows[v] - min(lows.values()) for v in S}, {v: round(1e4*math.log(min(P[v][t] for t in ts)/P[v][ts[0]])) for v in S}))
    for th in res:
        for v in S:
            busy = -1
            for i, t in enumerate(ts[30:-2], start=30):
                if t <= busy: continue
                z = dev[(v, t)] - base[v]
                if abs(z) < th: continue
                s = 1 if z < 0 else -1  # v cheap -> buy v
                e = t + 1
                if e not in P[v]: continue
                ex = None
                for k in range(2, 32):
                    tt = t + k
                    if tt in P[v] and (v, tt) in dev:
                        ex = tt
                        if abs(dev[(v, tt)] - base[v]) < th / 3: break
                if ex is None: continue
                single = s * 1e4 * math.log(P[v][ex] / P[v][e]) - 2 * TAK[v]
                two = s * ((dev[(v, ex)] - base[v]) - (dev[(v, e)] - base[v])) - 2 * TAK[v] - 2 * 5  # vs median of others, hedge leg on a 5 bps venue
                res[th]['single'].append((single, c, v)); res[th]['two'].append((two, c, v)); busy = ex
for th, r in res.items():
    for kind in ('single', 'two'):
        xs = [x[0] for x in r[kind]]
        if xs: print(f"theta {th:3d} {kind:6s}: n={len(xs):3d} mean net {st.mean(xs):+8.1f} bps  median {st.median(xs):+8.1f}  win {sum(x>0 for x in xs)/len(xs):.2f}  worst {min(xs):+.0f} best {max(xs):+.0f}")
print('\nminute of each venue low relative to the first venue to bottom; and depth of the low (bps from 20:00 close):')
for c, lag, depth in lagstats: print(' ', c, lag, depth)
