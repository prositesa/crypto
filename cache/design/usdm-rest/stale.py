import json, collections, datetime, statistics
ei = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = {s['symbol']: s for s in ei['symbols']}
bt = json.load(open('out/31_bookTicker_all.json', encoding='utf-8'))
pv = {r['symbol']: r for r in json.load(open('out/32_price_v2_all.json', encoding='utf-8'))}
pi = {r['symbol']: r for r in json.load(open('out/30_premIdx_all.json', encoding='utf-8'))}
t24 = {r['symbol']: r for r in json.load(open('out/33_ticker24_all.json', encoding='utf-8'))}
ref = max(r['time'] for r in bt)
print("ref (max bookTicker time) =", ref)
def age(r): return (ref - r['time']) / 1000
groups = collections.defaultdict(list)
for r in bt:
    s = S.get(r['symbol'])
    groups[(s['contractType'], s['underlyingType']) if s else ('EXPIRED', '')].append((age(r), r['symbol']))
for g, v in sorted(groups.items()):
    a = sorted(x[0] for x in v)
    print(f"{str(g):40s} n={len(a):4d} age s: median={statistics.median(a):8.2f} p90={a[int(len(a)*.9)-1]:10.1f} max={a[-1]:12.1f}  >10min={sum(x>600 for x in a)}  >1h={sum(x>3600 for x in a)}")
print("expired rows:", [r for r in bt if r['symbol'] not in S])
print("expired price v2:", [pv[s] for s in ('BTCUSDT_260925', 'ETHUSDT_260925') if s in pv])
print("expired in 24hr?", 'BTCUSDT_260925' in t24)
# top stale TradFi
tf = sorted(((age(r), r['symbol'], S[r['symbol']]['underlyingType']) for r in bt if r['symbol'] in S and S[r['symbol']]['contractType'] == 'TRADIFI_PERPETUAL'), reverse=True)
print("stalest TradFi:", [(round(a), s, u) for a, s, u in tf[:12]])
perp = sorted(((age(r), r['symbol']) for r in bt if r['symbol'] in S and S[r['symbol']]['contractType'] == 'PERPETUAL'), reverse=True)
print("stalest PERP:", [(round(a), s) for a, s in perp[:8]])
# zero-bid/ask or crossed
bad = [r for r in bt if r['symbol'] in S and (float(r['bidPrice']) == 0 or float(r['askPrice']) == 0 or float(r['bidPrice']) > float(r['askPrice']))]
print("zero/crossed book rows:", len(bad), bad[:3])
# mark price vs last price deviation
# 24hr count==0
zero = [s for s, r in t24.items() if r['count'] == 0]
print("24hr rows with count==0:", len(zero), zero[:10])
# Premium index time distribution
ts = [r['time'] for r in pi.values()]
print("premiumIndex time spread ms:", max(ts) - min(ts))
# nextFundingTime distribution
nf = collections.Counter(r['nextFundingTime'] for r in pi.values())
print("nextFundingTime top:", [(datetime.datetime.fromtimestamp(k/1000, datetime.timezone.utc).strftime('%m-%d %H:%M') if k else 0, v) for k, v in nf.most_common(6)])
# 24hr window length
w = collections.Counter((r['closeTime'] - r['openTime']) // 60000 for r in t24.values())
print("24hr window minutes:", w.most_common(4))
