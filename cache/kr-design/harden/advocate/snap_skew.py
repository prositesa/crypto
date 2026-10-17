"""Re-run quant-xarb snap_an2 gap logic and attach the receive-time skew between the two venues of each observation."""
import json, math, statistics as st, itertools, collections, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
TAKER = {'k': 5.0, 'b': 5.0, 'y': 5.5, 'o': 5.0}
MK = {'k': 'kr', 'b': 'bnb', 'y': 'by', 'o': 'okt'}
recv = {r['i']: {v: r['meta'][MK[v]][1] for v in MK if MK[v] in r['meta']} for r in rows}
send = {r['i']: {v: r['meta'][MK[v]][0] for v in MK if MK[v] in r['meta']} for r in rows}
# exchange timestamps where present: binance e['b'][2] ms, okx e['o'][2] ms
mids = collections.defaultdict(dict); exts = collections.defaultdict(dict)
for r in rows:
    for c, e in r['c'].items():
        q = {}
        for v in 'kbyo':
            if v in e and e[v][0] and e[v][1] and e[v][1] >= e[v][0] > 0: q[v] = (e[v][0], e[v][1])
        if len(q) >= 2: mids[c][r['i']] = q
        exts[c][r['i']] = {'b': e['b'][2] if 'b' in e else None, 'o': int(e['o'][2]) if 'o' in e and e['o'][2] else None}
obs = []
for c, S in mids.items():
    for a, b in itertools.permutations('kbyo', 2):
        lr = [1e4 * math.log(((q[a][0] + q[a][1]) / 2) / ((q[b][0] + q[b][1]) / 2)) for q in S.values() if a in q and b in q]
        if len(lr) < 10: continue
        base = st.median(lr)
        if abs(base) > 1000: continue
        for i, q in S.items():
            if a in q and b in q:
                g = 1e4 * math.log(q[a][0] / q[b][1]) - base
                sk = abs(recv[i][a] - recv[i][b])
                obs.append((g, g - 2 * (TAKER[a] + TAKER[b]), c, a, b, i, sk))
pos = [o for o in obs if o[1] > 0]
print('observations', len(obs), 'net-positive', len(pos))
for lim in (0.5, 1.0, 2.0, 5.0):
    print(f'  net-positive with venue receive skew <= {lim}s:', sum(o[6] <= lim for o in pos), ' (all obs with skew<=lim:', sum(o[6] <= lim for o in obs), ')')
print('skew of net-positive: median %.2f p90 %.2f' % (st.median(o[6] for o in pos), sorted(o[6] for o in pos)[int(.9 * len(pos))]))
print('net-positive involving kraken:', sum('k' in (o[3], o[4]) for o in pos))
print('by pair:', collections.Counter((o[3], o[4]) for o in pos).most_common(12))
print('by coin:', collections.Counter(o[2] for o in pos).most_common(15))
print('snapshot indices spanned by net-positive:', len({o[5] for o in pos}), 'of', len(rows))
print('--- net-positive with skew <= 5 s:')
for o in sorted(pos, key=lambda o: o[6]):
    if o[6] <= 5: print('   gap %.1f net %.1f coin %s sell %s buy %s snap %d skew %.2fs' % (o[0], o[1], o[2], o[3], o[4], o[5], o[6]))
floor = {'BTC','ETH','ZEC','SOL','XRP','NEAR','HYPE','DOGE','STRK','LINK','BNB','TAO','ADA'}
print('net-positive on floor coins:', sum(o[2] in floor for o in pos), '; of them skew<=1s:', sum(o[2] in floor and o[6] <= 1 for o in pos))
