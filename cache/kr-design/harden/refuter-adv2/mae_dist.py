"""MAE distribution of the quoted replay (crash_fade.py two-leg, median hedge), theta 200/400,
and which trades carry the positive mean."""
import sys, os, math, statistics as st
sys.path.insert(0, sys.argv[1])
from xv_an import load_series
os.chdir(sys.argv[1])
TAG = sys.argv[2]
COINS = ['BTC','ETH','SOL','XRP','DOGE','LINK','SUI','AVAX']; V = ['kr','bn','by','ok']; TAK = {'kr':5,'bn':5,'by':5.5,'ok':5}
for th in (200, 400):
    out = []
    for c in COINS:
        S = {v: load_series(v, c, TAG) for v in V}
        ts = sorted(set.intersection(*[set(s[0]) for s in S.values()]))
        P = {v: S[v][0] for v in S}
        dev = {(v, t): 1e4 * (math.log(P[v][t]) - st.median(math.log(P[u][t]) for u in S if u != v)) for t in ts for v in S}
        base = {v: st.median(dev[(v, t)] for t in ts[:30]) for v in S}
        for v in S:
            busy = -1
            for t in ts[30:-2]:
                if t <= busy: continue
                z = dev[(v, t)] - base[v]
                if abs(z) < th: continue
                s = 1 if z < 0 else -1
                e = t + 1
                if e not in P[v]: continue
                ex = None; path = []
                for k in range(2, 32):
                    tt = t + k
                    if tt in P[v] and (v, tt) in dev:
                        ex = tt; path.append(tt)
                        if abs(dev[(v, tt)] - base[v]) < th / 3: break
                if ex is None: continue
                ze = dev[(v, e)] - base[v]
                pnl = [s * ((dev[(v, tt)] - base[v]) - ze) for tt in path]
                two = pnl[-1] - 2 * TAK[v] - 10
                mae = min(min(pnl), 0)
                out.append((v, c, round(ze), round(two), round(mae)))
                busy = ex
    n = len(out)
    tot = sum(o[3] for o in out)
    print(f'theta {th}: n={n} total {tot} mean {tot/n:.0f}')
    for lo, hi in ((0, 100), (100, 300), (300, 1000), (1000, 10**6)):
        g = [o for o in out if lo <= -o[4] < hi]
        if g:
            print(f'  MAE in [{lo},{hi}) bps: n {len(g):3d}  sum {sum(o[3] for o in g):+7d}  mean {st.mean(o[3] for o in g):+6.0f}  win {sum(o[3]>0 for o in g)/len(g):.2f}')
    mae_hit = sorted(-o[4] for o in out if o[4] <= -100)
    if mae_hit: print('  MAE of the trades that widened >=100 bps: median %d, p25 %d, p75 %d, max %d' % (st.median(mae_hit), mae_hit[len(mae_hit)//4], mae_hit[3*len(mae_hit)//4], mae_hit[-1]))
    top = sorted(out, key=lambda o: -o[3])[:10]
    print('  top 10 winners (v, coin, z_entry, net, MAE):', top)
    print('  share of total from top 10: %.0f%%' % (100 * sum(o[3] for o in top) / tot))
