"""Simultaneous top-of-book across 4 venues: USD-adjusted mid deviations, executable cross-venue gaps, basis."""
import sys, os, json, math, statistics as st, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
rows = [json.loads(l) for l in open('snaps.jsonl')]
STUDY = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']
TAKER = {'k': 5.0, 'b': 5.0, 'y': 5.5, 'o': 5.0}
fx = None; fxs = []
recs = {c: [] for c in STUDY}
allgap = []
spreads = {c: {v: [] for v in 'kbyo'} for c in STUDY}
basis_k = []  # kraken index / binance index (USD per USDT seen by index providers)
for r in rows:
    if 'fx' in r:
        b, a = r['fx'].get('USDTZUSD', [None, None])
        if b and a: fx = (b + a) / 2; fxs.append(fx)
    if fx is None: continue
    for c, e in r['c'].items():
        if not all(v in e for v in 'kbyo'): continue
        q = {}
        ok = True
        for v in 'kbyo':
            bid, ask = e[v][0], e[v][1]
            if not bid or not ask or ask <= bid * 0.5: ok = False; break
            conv = 1.0 if v == 'k' else fx  # convert USDT prices to USD
            q[v] = (bid * conv, ask * conv)
        if not ok: continue
        mids = {v: (q[v][0] + q[v][1]) / 2 for v in q}
        med = st.median(mids.values())
        dev = {v: 1e4 * math.log(mids[v] / med) for v in mids}
        # best executable gap: sell at bid on A, buy at ask on B
        best = max(((1e4 * math.log(q[a][0] / q[b][1]), a, b) for a, b in itertools.permutations('kbyo', 2)))
        allgap.append((best[0] - 2 * (TAKER[best[1]] + TAKER[best[2]]), c, best[1], best[2], r['i']))
        if c in STUDY:
            recs[c].append(dev)
            for v in 'kbyo': spreads[c][v].append(1e4 * (q[v][1] - q[v][0]) / mids[v])
        if c == 'BTC' and 'bf' in e and 'k' in e:
            basis_k.append(e['k'][3] / e['bf'][1])
print('snapshots used', len({x[4] for x in allgap}), 'USDT/USD mid range', round(min(fxs), 5), round(max(fxs), 5))
print('BTC Kraken index / Binance index: mean', round(st.mean(basis_k), 5), '(implied USDT/USD)')
print('\nStudy coins: venue mid minus 4-venue median, USD-adjusted (bps): mean / sd / max|.|; and median quoted spread (bps)')
for c in STUDY:
    L = recs[c]
    if not L: continue
    line = f"{c:5s}"
    for v in 'kbyo':
        xs = [d[v] for d in L]
        line += f"  {v}: {st.mean(xs):+5.1f}/{st.pstdev(xs):4.1f}/{max(abs(x) for x in xs):4.1f} sp {st.median(spreads[c][v]):4.2f}"
    print(line)
g = sorted(allgap, reverse=True)
print('\nAll common coins x snapshots:', len(allgap), 'observations; executable gap minus 4 taker fees > 0:', sum(x[0] > 0 for x in allgap),
      '; > 10 bps:', sum(x[0] > 10 for x in allgap))
print('top 15 (net of 4 takers, bps, coin, sell-venue, buy-venue, snapshot):')
for x in g[:15]: print('  ', round(x[0], 1), x[1:])
import collections
print('coins among positive-net observations:', collections.Counter(x[1] for x in allgap if x[0] > 0).most_common(15))
print('venue pairs among positive:', collections.Counter((x[2], x[3]) for x in allgap if x[0] > 0).most_common(8))
