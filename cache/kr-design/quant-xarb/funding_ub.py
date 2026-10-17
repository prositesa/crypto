import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, itertools, statistics as st
import funding_an as F
for c in F.COINS:
    ev = F.load(c)
    hours = sorted(set.intersection(*[set(ev[v]) for v in F.V]))
    best = []
    for a, b in itertools.combinations(F.V, 2):
        for H in (24, 72, 168):
            m = 0
            for i in range(0, len(hours) - H, 8):
                s = abs(sum(ev[a][x] - ev[b][x] for x in hours[i:i + H])) * 1e4
                m = max(m, s)
            best.append((m, a, b, H))
    best.sort(reverse=True)
    print(c, 'hindsight max |sum diff| bps:', '; '.join(f"{a}-{b} H{H}: {m:.1f}" for m, a, b, H in best[:4]))
