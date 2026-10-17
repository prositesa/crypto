import json, collections
ei = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = {s['symbol']: s for s in ei['symbols']}
a = {r['symbol']: r for r in json.load(open('out/30_premIdx_all.json', encoding='utf-8'))}
b = {r['symbol']: r for r in json.load(open('out/35_premIdx_all_r2.json', encoding='utf-8'))}
stat = collections.defaultdict(lambda: [0, 0, 0])
dev = collections.defaultdict(list)
for s, ra in a.items():
    if s not in S or S[s]['status'] != 'TRADING' or s not in b: continue
    k = S[s]['contractType'] + ('/' + S[s]['underlyingType'] if S[s]['contractType'] == 'TRADIFI_PERPETUAL' else '')
    stat[k][0] += 1
    if ra['indexPrice'] == b[s]['indexPrice']: stat[k][1] += 1
    if ra['markPrice'] == b[s]['markPrice']: stat[k][2] += 1
    m, i = float(b[s]['markPrice']), float(b[s]['indexPrice'])
    if i > 0: dev[k].append(abs(m - i) / i)
print("family: n, indexPrice unchanged between 08:05:00 and 08:06:00, markPrice unchanged")
for k, v in sorted(stat.items()): 
    d = sorted(dev[k]); print(f"  {k:28s} n={v[0]:4d} idxSame={v[1]:4d} markSame={v[2]:4d}  |mark-index|/index median={d[len(d)//2]:.5f} max={d[-1]:.5f}")
print("indexPrice == 0 count:", sum(1 for r in b.values() if r['symbol'] in S and S[r['symbol']]['status']=='TRADING' and float(r['indexPrice'])==0))
print("markPrice == 0 count (TRADING):", sum(1 for r in b.values() if r['symbol'] in S and S[r['symbol']]['status']=='TRADING' and float(r['markPrice'])==0))
# SETTLING rows in premium
st = [r for r in b.values() if r['symbol'] in S and S[r['symbol']]['status']=='SETTLING']
print("SETTLING sample:", st[:2])
print("SETTLING nextFundingTime==0:", sum(1 for r in st if r['nextFundingTime']==0), "of", len(st))
