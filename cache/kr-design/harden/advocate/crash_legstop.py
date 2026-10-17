"""Re-run quant-xarb crash_fade.py two-leg replay (theta 200/400) and add: which venue was dislocated,
the max adverse widening of z between entry and exit, and the result if the plan's 1 % adverse-widening exit
(two_leg.max_adverse_widening 0.01) is applied at 1-minute closes."""
import sys, os, math, statistics as st, collections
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
                stop = min(2 * abs(ze), 1500)
                lv = [s * 1e4 * math.log(P[v][tt] / P[v][e]) for tt in path]
                med = lambda t: st.median(math.log(P[u][t]) for u in S if u != v)
                lh = [-s * 1e4 * (med(tt) - med(e)) for tt in path]
                legstop = min(lv) <= -stop or min(lh) <= -stop
                pnl_path = [s * ((dev[(v, tt)] - base[v]) - ze) for tt in path]
                two = pnl_path[-1] - 2 * TAK[v] - 10
                mae = min(min(pnl_path), 0)
                # with the 1 % adverse-widening exit checked on 1m closes
                capped = None
                for p in pnl_path:
                    if p <= -100: capped = p - 2 * TAK[v] - 10; break
                if capped is None: capped = two
                out.append((v, c, round(ze), round(two), round(mae), round(capped), legstop))
                busy = ex
    n = len(out)
    if not out: continue
    print(f'theta {th}: n={n}; dislocated venue counts', collections.Counter(o[0] for o in out))
    print('  plan replay mean net %.0f bps, worst %d' % (st.mean(o[3] for o in out), min(o[3] for o in out)))
    print('  trades where a leg hit its exchange-side stop min(2x entry dislocation, 15%%) before exit: %d of %d' % (sum(o[6] for o in out), n))
    hit = [o for o in out if o[4] <= -100]
    print('  trades whose z widened adversely by >= 100 bps before exit: %d of %d' % (len(hit), n))
    print('  with the 1 %% widening exit (1m closes): mean net %.0f bps, median %.0f, worst %d, win %.2f' % (
        st.mean(o[5] for o in out), st.median(o[5] for o in out), min(o[5] for o in out), sum(o[5] > 0 for o in out) / n))
    kr = [o for o in out if o[0] == 'kr']
    if kr: print('  Kraken-dislocated only: n %d, replay mean %.0f, with 1%% exit mean %.0f' % (len(kr), st.mean(o[3] for o in kr), st.mean(o[5] for o in kr)))
