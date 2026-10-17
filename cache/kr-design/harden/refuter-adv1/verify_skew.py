"""Refuter check for ADV-1. Run from .cache/kr-design/quant-xarb: python -I ../harden/refuter-adv1/verify_skew.py
1) splits each venue's slow fetch into pacer wait (reqlog actual send minus t_send) and response time;
2) Binance 'time' vs OKX 'ts' exchange-timestamp skew on the fee-covering b/o observations;
3) fee-covering observations on pairs where both venues pass 5 M USD/24h, by skew."""
import json, math, statistics as st, itertools, collections, sys, os
sys.path.insert(0, os.getcwd()); import coinmap
rows=[json.loads(l) for l in open('snaps.jsonl')]
log=[json.loads(l) for l in open('reqlog.jsonl')]; sent=[r for r in log if 'ms' in r]
U={'okt':'https://www.okx.com/api/v5/market/tickers','by':'https://api.bybit.com/v5/market/tickers','kr':'https://futures.kraken.com/derivatives/api/v3/tickers','bnb':'https://fapi.binance.com/fapi/v1/ticker/bookTicker'}
for k,u in U.items():
    w=[];t=[]
    for r in rows:
        m=r['meta'][k]; s=[x for x in sent if x['url']==u and m[0]-0.05<=x['t']<=m[1]+0.05]
        if s: w.append(s[0]['t']-m[0]); t.append(s[0]['ms']/1000)
    print(k,'pacer wait >5s:',sum(a>5 for a in w),'max %.1f'%max(w),'| response >5s:',sum(a>5 for a in t),'max %.1f'%max(t))
TAKER={'k':5.0,'b':5.0,'y':5.5,'o':5.0}; MK={'k':'kr','b':'bnb','y':'by','o':'okt'}
recv={r['i']:{v:r['meta'][MK[v]][1] for v in MK} for r in rows}
mids=collections.defaultdict(dict); ext=collections.defaultdict(dict)
for r in rows:
    for c,e in r['c'].items():
        q={v:(e[v][0],e[v][1]) for v in 'kbyo' if v in e and e[v][0] and e[v][1] and e[v][1]>=e[v][0]>0}
        if len(q)>=2: mids[c][r['i']]=q
        ext[c][r['i']]={'b':e['b'][2] if 'b' in e else None,'o':int(e['o'][2]) if 'o' in e and e['o'][2] else None}
obs=[]
for c,S in mids.items():
    for a,b in itertools.permutations('kbyo',2):
        lr=[1e4*math.log(((q[a][0]+q[a][1])/2)/((q[b][0]+q[b][1])/2)) for q in S.values() if a in q and b in q]
        if len(lr)<10: continue
        base=st.median(lr)
        if abs(base)>1000: continue
        for i,q in S.items():
            if a in q and b in q:
                g=1e4*math.log(q[a][0]/q[b][1])-base
                obs.append((g,g-2*(TAKER[a]+TAKER[b]),c,a,b,i,abs(recv[i][a]-recv[i][b])))
pos=[o for o in obs if o[1]>0]
print('fee-covering',len(pos),'skew>1s',sum(o[6]>1 for o in pos),'skew>=30s',sum(o[6]>=30 for o in pos),'| all obs skew<=1s',sum(o[6]<=1 for o in obs),'of',len(obs))
eb=[abs(ext[o[2]][o[5]]['b']-ext[o[2]][o[5]]['o'])/1000 for o in pos if {o[3],o[4]}=={'b','o'} and ext[o[2]][o[5]]['b'] and ext[o[2]][o[5]]['o']]
print('b/o fee-covering exchange-ts skew median %.1f s, n %d, >30 s %d'%(st.median(eb),len(eb),sum(e>30 for e in eb)))
kr,bn,by,ok,okv=coinmap.build(); L=coinmap.L
vol={'k':{},'b':{},'y':{},'o':{}}
for x in L('kr_tickers_u.json')['tickers']:
    for c,s in kr.items():
        if s==x['symbol']: vol['k'][c]=float(x.get('volumeQuote') or 0)
b24={x['symbol']:float(x['quoteVolume']) for x in L('bn_24h_u.json')}
for c,s in bn.items(): vol['b'][c]=b24.get(s,0)
byt={x['symbol']:float(x['turnover24h']) for x in L('by_tickers_u.json')['result']['list']}
for c,s in by.items(): vol['y'][c]=byt.get(s,0)
okt={x['instId']:float(x['volCcy24h'])*float(x['last']) for x in L('ok_tickers_u.json')['data']}
for c,s in ok.items(): vol['o'][c]=okt.get(s,0)
fl=[o for o in pos if vol[o[3]].get(o[2],0)>=5e6 and vol[o[4]].get(o[2],0)>=5e6]
print('floor-both fee-covering',len(fl),'skew<=1s',sum(o[6]<=1 for o in fl),'skew<=5s',sum(o[6]<=5 for o in fl))
