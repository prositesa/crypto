# Throwaway: incremental per-element raw_decode of the big array inside a document; max single hold and total.
import json, time, re
from pathlib import Path
C=Path("C:/Users/NSDAA/CRYPTO/.cache")
dec=json.JSONDecoder(); WS=re.compile(r'[\s,]*')
def incr(s, key):
    i=s.index('"%s":['%key)+len(key)+4; holds=[]; out=[]
    t0=time.perf_counter()
    while True:
        i=WS.match(s,i).end()
        if s[i]==']': break
        a=time.perf_counter(); o,i=dec.raw_decode(s,i); holds.append(time.perf_counter()-a); out.append(o)
    return (time.perf_counter()-t0)*1e3, max(holds)*1e3, len(out)
def whole(s):
    b=9
    for _ in range(5):
        a=time.perf_counter(); json.loads(s); b=min(b,time.perf_counter()-a)
    return b*1e3
for n,p,k in (("bn_exchangeInfo",C/"p4-design/binance-risk-mechanics/fapi_exchangeInfo.json","symbols"),("kr_instruments",C/"kr-design/harden/exchange-facts/instruments.json","instruments")):
    s=p.read_text(encoding="utf-8")
    print(n, "whole ms", round(whole(s),2), "incr total/maxhold ms, n", [round(x,3) for x in incr(s,k)])
for line in (C/"p10-design/marketdata-feasibility/cap/f_market.jsonl").read_text().splitlines():
    x=json.loads(line); m=x.get("m","")
    if m.startswith('{"stream":"!markPrice@arr@1s"'):
        print("markarr whole ms", round(whole(m),3), "incr", [round(v,4) for v in incr(m,"data")]); break
