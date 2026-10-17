"""Refuter check for ADV-2: arm B as written in PLAN 4.11, on REAL venue pairs (no median hedge).
Entry: |z_ab| >= theta at minute t close (z = ln(Pa/Pb) - pre-crash median of first 30 min), enter at t+1 close.
Exit: |z| <= theta/4, or 30 min, or adverse widening >= W since entry (1m closes; 'ideal' caps at -W).
One bet per coin at a time (largest |z| pair chosen). Costs: 2 x taker on each venue.
Also reports the no-widening-exit result (the replay as quoted) for the same trades."""
import sys, os, math, statistics as st, collections
sys.path.insert(0, sys.argv[1])
from xv_an import load_series
os.chdir(sys.argv[1])
TAG = sys.argv[2]
COINS = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']
V = ['kr', 'bn', 'by', 'ok']
TAK = {'kr': 5, 'bn': 5, 'by': 5.5, 'ok': 5}
PAIRS = [(a, b) for i, a in enumerate(V) for b in V[i + 1:]]
W = 100
for th in (200, 400):
    rows = []
    for c in COINS:
        S = {v: load_series(v, c, TAG)[0] for v in V}
        ts = sorted(set.intersection(*[set(s) for s in S.values()]))
        d = {(a, b, t): 1e4 * math.log(S[a][t] / S[b][t]) for (a, b) in PAIRS for t in ts}
        base = {(a, b): st.median(d[(a, b, t)] for t in ts[:30]) for (a, b) in PAIRS}
        z = lambda a, b, t: d[(a, b, t)] - base[(a, b)]
        busy = -1
        for t in ts[30:-2]:
            if t <= busy: continue
            cand = [(abs(z(a, b, t)), a, b) for (a, b) in PAIRS if abs(z(a, b, t)) >= th]
            if not cand: continue
            _, a, b = max(cand)
            s = -1 if z(a, b, t) > 0 else 1  # a rich -> short a/long b -> gain when z falls
            e = t + 1
            if e not in S[a]: continue
            ze = z(a, b, e)
            path = [t + k for k in range(2, 32) if (t + k) in S[a] and (t + k) in S[b]]
            if not path: continue
            pnl = []
            ex = path[-1]
            for tt in path:
                pnl.append(s * (z(a, b, tt) - ze))
                if abs(z(a, b, tt)) <= th / 4: ex = tt; break
            cost = 2 * TAK[a] + 2 * TAK[b]
            hold = pnl[-1] - cost
            w1m = None; wid = None
            for p in pnl:
                if p <= -W: w1m = p - cost; wid = -W - cost; break
            if w1m is None: w1m = wid = hold
            # leg stop min(2*|entry dislocation|, 15%) on each real leg, 1m closes
            stop = min(2 * abs(ze), 1500)
            la = [s * 1e4 * math.log(S[a][tt] / S[a][e]) for tt in path[:len(pnl)]]  # s=-1: short a
            lb = [-s * 1e4 * math.log(S[b][tt] / S[b][e]) for tt in path[:len(pnl)]]  # s=-1: long b
            legstop = min(la) <= -stop or min(lb) <= -stop
            rows.append((c, a, b, round(ze), round(hold), round(w1m), round(wid), legstop, round(min(min(pnl), 0))))
            busy = ex
    n = len(rows)
    if not n:
        print(f'theta {th}: n=0'); continue
    m = lambda i: st.mean(r[i] for r in rows)
    md = lambda i: st.median(r[i] for r in rows)
    print(f'theta {th}: n={n} pairs', collections.Counter(r[1] + '-' + r[2] for r in rows))
    print('  hold to convergence/30 min (no widening exit): mean %+.0f median %+.0f worst %d win %.2f' % (m(4), md(4), min(r[4] for r in rows), sum(r[4] > 0 for r in rows) / n))
    print('  with 1%% widening exit on 1m closes:          mean %+.0f median %+.0f worst %d win %.2f' % (m(5), md(5), min(r[5] for r in rows), sum(r[5] > 0 for r in rows) / n))
    print('  with 1%% widening exit ideal (-100 exactly):  mean %+.0f median %+.0f worst %d win %.2f' % (m(6), md(6), min(r[6] for r in rows), sum(r[6] > 0 for r in rows) / n))
    print('  widened >= 100 bps adverse before exit: %d of %d; a leg passed its stop: %d of %d' % (sum(r[8] <= -W for r in rows), n, sum(r[7] for r in rows), n))
    kr = [r for r in rows if 'kr' in (r[1], r[2])]
    if kr: print('  pairs with Kraken: n %d, hold mean %+.0f, 1m-exit mean %+.0f, ideal-exit mean %+.0f' % (len(kr), st.mean(r[4] for r in kr), st.mean(r[5] for r in kr), st.mean(r[6] for r in kr)))
