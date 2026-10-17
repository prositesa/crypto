import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, coinmap, itertools, statistics as st
kr, bn, by, ok, okv = coinmap.build()
L = coinmap.L
fi = {x['symbol']: x['fundingIntervalHours'] for x in L('bn_fundinginfo.json')}
byi = {x['symbol']: int(x['fundingInterval']) / 60 for x in L('by_instr_u.json')['result']['list']}
kt = {x['symbol']: x for x in L('kr_tickers_u.json')['tickers']}
b24 = {x['symbol']: float(x['quoteVolume']) for x in L('bn_24h_u.json')}
rows = [json.loads(l) for l in open('snaps.jsonl')]
rows = [r for r in rows if any('bf' in e for e in r['c'].values())]
last = rows[-1]
out = []
for c, e in last['c'].items():
    if not all(k in e for k in ('k', 'bf', 'y', 'of')): continue
    f = {}
    f['kr'] = e['k'][4] * 8 * 1e4 if e['k'][4] is not None else None
    f['bn'] = e['bf'][2] / fi.get(bn[c], 8) * 8 * 1e4
    f['by'] = e['y'][4] / byi.get(by[c], 8) * 8 * 1e4
    iv = (int(e['of'][2]) - int(e['of'][1])) / 3.6e6
    f['ok'] = e['of'][0] / iv * 8 * 1e4
    if None in f.values(): continue
    pairs = [(abs(f[a] - f[b]), a, b) for a, b in itertools.combinations(f, 2)]
    m = max(pairs)
    kv = float(kt[kr[c]].get('volumeQuote') or 0)
    out.append((m[0], c, m[1], m[2], f, kv, b24.get(bn[c], 0)))
out.sort(reverse=True)
print('snapshot', last['i'], 'coins', len(out))
print('max pairwise |funding diff| bps per 8h (normalized), top 25:')
for m, c, a, b, f, kv, bv in out[:25]:
    print(f"{c:9s} {m:7.1f}  {a}-{b}  " + ' '.join(f"{k}:{v:+.1f}" for k, v in f.items()) + f"  krvol {kv/1e6:.1f}M bnvol {bv/1e6:.0f}M")
ds = [o[0] for o in out]
print('median max-diff', st.median(ds), 'count>=5', sum(d >= 5 for d in ds), '>=10', sum(d >= 10 for d in ds), '>=25', sum(d >= 25 for d in ds))
# kraken minus mean(others)
kd = [o[4]['kr'] - st.mean([o[4]['bn'], o[4]['by'], o[4]['ok']]) for o in out]
print('kraken minus others mean bps/8h: median', round(st.median(kd), 2), 'mean', round(st.mean(kd), 2))
json.dump([[o[1], o[0], o[2], o[3], o[4], o[5]] for o in out], open('fund_universe_last.json', 'w'))
