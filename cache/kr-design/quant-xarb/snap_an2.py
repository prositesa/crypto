"""Executable cross-venue gaps relative to each pair's own median ratio (not FX parity); map hazards excluded."""
import json, math, statistics as st, itertools, collections
rows = [json.loads(l) for l in open('snaps.jsonl')]
TAKER = {'k': 5.0, 'b': 5.0, 'y': 5.5, 'o': 5.0}
mids = collections.defaultdict(dict)   # (coin) -> i -> {v: (bid, ask)}
for r in rows:
    for c, e in r['c'].items():
        q = {}
        for v in 'kbyo':
            if v in e and e[v][0] and e[v][1] and e[v][1] >= e[v][0] > 0: q[v] = (e[v][0], e[v][1])
        if len(q) >= 2: mids[c][r['i']] = q
hazard = set(); obs = []
for c, S in mids.items():
    for a, b in itertools.permutations('kbyo', 2):
        lr = [1e4 * math.log(((q[a][0] + q[a][1]) / 2) / ((q[b][0] + q[b][1]) / 2)) for q in S.values() if a in q and b in q]
        if len(lr) < 10: continue
        base = st.median(lr)
        if abs(base) > 1000: hazard.add((c, a, b, round(base))); continue
        for i, q in S.items():
            if a in q and b in q:
                g = 1e4 * math.log(q[a][0] / q[b][1]) - base  # sell a at bid, buy b at ask, relative to baseline
                obs.append((g, g - 2 * (TAKER[a] + TAKER[b]), c, a, b, i))
print('map hazards (|median ratio| > 10%):', sorted(hazard))
print('observations', len(obs), 'snapshots', len({o[5] for o in obs}))
for th in (0, 5, 10, 20):
    print(f'  executable gap vs baseline > {th} bps (before fees):', sum(o[0] > th for o in obs), '; net of 4 takers > 0:', sum(o[1] > 0 for o in obs) if th == 0 else '')
top = sorted(obs, reverse=True)[:12]
for o in top: print('   ', round(o[0], 1), round(o[1], 1), o[2:])
print('coins with gap > 10 bps before fees:', collections.Counter(o[2] for o in obs if o[0] > 10).most_common(12))
# persistence: same (coin,a,b) at the next snapshot index
idx = {(o[2], o[3], o[4], o[5]): o for o in obs}
sn = sorted({o[5] for o in obs})
nxt = {sn[j]: sn[j + 1] for j in range(len(sn) - 1)}
pos = [o for o in obs if o[1] > 0]
pers = []
for o in pos:
    j = nxt.get(o[5])
    if j is None: continue
    n = idx.get((o[2], o[3], o[4], j))
    if n: pers.append((o[1], n[1], n[0], o[2], o[3], o[4], o[5]))
print('net-positive observations with a next snapshot:', len(pers), '; still net-positive at next snapshot:', sum(p[1] > 0 for p in pers),
      '; next gap before fees mean %.1f bps (was %.1f)' % (st.mean(p[2] for p in pers), st.mean(p[0] + 20 for p in pers)))
# liquidity floor filter (5M USD 24h on BOTH venues) from the universe snapshot
import sys, os; sys.path.insert(0, os.getcwd()); import coinmap
kr, bn, by, ok, okv = coinmap.build(); L = coinmap.L
vol = {'k': {}, 'b': {}, 'y': {}, 'o': {}}
for x in L('kr_tickers_u.json')['tickers']:
    for c, s in kr.items():
        if s == x['symbol']: vol['k'][c] = float(x.get('volumeQuote') or 0)
b24 = {x['symbol']: float(x['quoteVolume']) for x in L('bn_24h_u.json')}
for c, s in bn.items(): vol['b'][c] = b24.get(s, 0)
byt = {x['symbol']: float(x['turnover24h']) for x in L('by_tickers_u.json')['result']['list']}
for c, s in by.items(): vol['y'][c] = byt.get(s, 0)
okt = {x['instId']: float(x['volCcy24h']) * float(x['last']) for x in L('ok_tickers_u.json')['data']}
for c, s in ok.items(): vol['o'][c] = okt.get(s, 0)
liq = [o for o in pos if vol[o[3]].get(o[2], 0) >= 5e6 and vol[o[4]].get(o[2], 0) >= 5e6]
print('net-positive observations where both venues pass the 5M USD/24h floor:', len(liq), collections.Counter((o[2], o[3], o[4]) for o in liq).most_common(10))
print('kraken coins passing 5M floor:', sorted(c for c, v in vol['k'].items() if v >= 5e6))
