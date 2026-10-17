import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, coinmap
kr, bn, by, ok, okv = coinmap.build()
L=coinmap.L
kt={x['symbol']:x for x in L('kr_tickers_u.json')['tickers']}
b24={x['symbol']:x for x in L('bn_24h_u.json')}
byt={x['symbol']:x for x in L('by_tickers_u.json')['result']['list']}
okt={x['instId']:x for x in L('ok_tickers_u.json')['data']}
common = sorted(set(kr)&set(bn)&set(by)&set(ok))
rows=[]
for c in common:
    k=kt.get(kr[c])
    if not k: continue
    kv=float(k.get('volumeQuote') or 0)
    bv=float(b24[bn[c]]['quoteVolume']) if bn[c] in b24 else 0
    yv=float(byt[by[c]]['turnover24h']) if by[c] in byt else 0
    o=okt.get(ok[c]); ov=float(o['volCcy24h'])*float(o['last']) if o else 0
    ks=(k['ask']-k['bid'])/((k['ask']+k['bid'])/2)*1e4 if k.get('bid') and k.get('ask') else float('nan')
    rows.append((kv,c,bv,yv,ov,ks))
rows.sort(reverse=True)
print('coin  kraken24hUSD  binance  bybit  okx  kraken_spread_bps')
for r in rows[:45]:
    print(f"{r[1]:8s} {r[0]/1e6:9.1f}M {r[2]/1e6:9.1f}M {r[3]/1e6:8.1f}M {r[4]/1e6:8.1f}M  {r[5]:.2f}")
import statistics
print('kraken vol median over common', statistics.median(r[0] for r in rows)/1e6, 'M; count>5M', sum(r[0]>5e6 for r in rows), 'count>1M', sum(r[0]>1e6 for r in rows))
print('all PF kraken total vol', sum(float(x.get('volumeQuote') or 0) for s,x in kt.items() if s.startswith('PF_'))/1e9, 'B')
