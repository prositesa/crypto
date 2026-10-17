import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, itertools, statistics as st
import funding_an as F
for c in ['INJ', 'TIA', 'BAT', 'NEAR', 'STRK', 'ZEC', 'HYPE', 'CRV']:
    try:
        ev = F.load(c)
    except Exception as e:
        print(c, 'load error', e); continue
    hours = sorted(set.intersection(*[set(ev[v]) for v in F.V]))
    ann = {v: st.mean(ev[v][h] for h in hours) * 24 * 365 * 100 for v in F.V}
    best = []; ntr = {}
    for a, b in itertools.combinations(F.V, 2):
        sd = st.pstdev([ev[a][h] - ev[b][h] for h in hours]) * 8 * 1e4
        for H in (24, 72, 168):
            m = 0
            for i in range(0, len(hours) - H, 8):
                m = max(m, abs(sum(ev[a][x] - ev[b][x] for x in hours[i:i + H])) * 1e4)
            best.append((m, a, b, H))
            # ex-ante rule count (as in funding_an)
            C = 2 * (F.TAKER[a] + F.TAKER[b]) + 2
            pnl = []
            for i, h in enumerate(hours):
                if h % 8 or i < 24 or i + H >= len(hours): continue
                tr = st.mean(ev[a][x] - ev[b][x] for x in hours[i - 24:i])
                if abs(tr) * H * 1e4 * 0.5 >= 3 * C:
                    s = 1 if tr > 0 else -1
                    pnl.append(s * sum(ev[a][x] - ev[b][x] for x in hours[i:i + H]) * 1e4 - C)
            if pnl: ntr[(a, b, H)] = (len(pnl), round(st.mean(pnl), 1))
    best.sort(reverse=True)
    print(f"{c}: {len(hours)} h; APR% " + ' '.join(f"{v} {ann[v]:.1f}" for v in F.V) + '; best hindsight: ' + '; '.join(f"{a}-{b} H{H} {m:.0f}" for m, a, b, H in best[:3]))
    print('    ex-ante carry entries (n, mean net bps):', ntr if ntr else 'none')
