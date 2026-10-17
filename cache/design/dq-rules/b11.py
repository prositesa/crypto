import json, collections, statistics, time
from decimal import Decimal
D = ".cache/design/dq-rules/"
ei = json.load(open(D+"fapi_exchangeInfo.json", encoding="utf-8"))
syms = {s["symbol"]: s for s in ei["symbols"]}
bt = {r["symbol"]: r for r in json.load(open(D+"fapi_bookTicker.json", encoding="utf-8"))}
pi = {r["symbol"]: r for r in json.load(open(D+"fapi_premiumIndex.json", encoding="utf-8"))}
def filt(s, t): return next(f for f in s["filters"] if f["filterType"]==t)
# tick compliance of REST bookTicker bid/ask, range and percent-price band
tick_bad = []; range_bad = []; pp_bad = []; n=0
for sym, r in bt.items():
    s = syms.get(sym)
    if not s or s["status"]!="TRADING": continue
    pf = filt(s,"PRICE_FILTER"); tick = Decimal(pf["tickSize"]); mn = Decimal(pf["minPrice"]); mx = Decimal(pf["maxPrice"])
    pp = filt(s,"PERCENT_PRICE")
    mark = Decimal(pi[sym]["markPrice"])
    for side in ("bidPrice","askPrice"):
        p = Decimal(r[side]); n += 1
        if tick > 0 and (p - mn) % tick != 0: tick_bad.append((sym.encode('unicode_escape').decode(), side, str(p), str(tick), str(mn)))
        if mn > 0 and p < mn or (mx > 0 and p > mx): range_bad.append((sym, side))
        if not (mark*Decimal(pp["multiplierDown"]) <= p <= mark*Decimal(pp["multiplierUp"])): pp_bad.append((sym.encode('unicode_escape').decode(), side, str(p), str(mark)))
print(f"bookTicker prices checked {n}; off-tick (p-minPrice)%tick!=0: {len(tick_bad)} {tick_bad[:3]}; outside [minPrice,maxPrice]: {len(range_bad)}; outside PERCENT_PRICE band vs mark: {len(pp_bad)} {pp_bad[:3]}")
# also test pure p % tick
tb2 = 0
for sym, r in bt.items():
    s = syms.get(sym)
    if not s or s["status"]!="TRADING": continue
    tick = Decimal(filt(s,"PRICE_FILTER")["tickSize"])
    for side in ("bidPrice","askPrice"):
        if tick>0 and Decimal(r[side]) % tick != 0: tb2 += 1
print("off-tick by p%tick!=0:", tb2)
# mark vs mid deviation bps, mark vs index bps
dev_mid=[]; dev_idx=[]
for sym, r in bt.items():
    s = syms.get(sym)
    if not s or s["status"]!="TRADING": continue
    mid = (Decimal(r["bidPrice"])+Decimal(r["askPrice"]))/2; mark = Decimal(pi[sym]["markPrice"]); idx = Decimal(pi[sym]["indexPrice"])
    if mark>0 and mid>0: dev_mid.append((float(abs(mid-mark)/mark*10000), sym, s["contractType"]))
    if idx>0: dev_idx.append((float(abs(mark-idx)/idx*10000), sym, s["contractType"]))
def q(v, qs=(0.5,0.9,0.99,0.999,1.0)): 
    v=sorted(v); return [round(v[min(len(v)-1,int(x*(len(v)-1)+0.5))],2) for x in qs]
print("|mid-mark| bps  all:", q([a for a,_,_ in dev_mid]), "PERP:", q([a for a,_,c in dev_mid if c=="PERPETUAL"]), "TRADFI:", q([a for a,_,c in dev_mid if c=="TRADIFI_PERPETUAL"]))
print("worst |mid-mark| bps:", [(round(a,1), s.encode('unicode_escape').decode(), c[:6]) for a,s,c in sorted(dev_mid, reverse=True)[:8]])
print("|mark-index| bps all:", q([a for a,_,_ in dev_idx]), "PERP:", q([a for a,_,c in dev_idx if c=="PERPETUAL"]), "TRADFI:", q([a for a,_,c in dev_idx if c=="TRADIFI_PERPETUAL"]))
print("worst |mark-index| bps:", [(round(a,1), s.encode('unicode_escape').decode(), c[:6]) for a,s,c in sorted(dev_idx, reverse=True)[:8]])
# bookTicker time (REST) vs premiumIndex 'time'
# funding: lastFundingRate distribution & nextFundingTime variety
nf = collections.Counter()
for sym, r in pi.items():
    s = syms.get(sym)
    if s and s["status"]=="TRADING":
        nf[(s["contractType"], r["nextFundingTime"])] += 1
for k,v in sorted(nf.items()): print("nextFundingTime", k[0], time.strftime("%m-%d %H:%M", time.gmtime(k[1]/1000)) if k[1] else 0, v)
fr = [abs(float(r["lastFundingRate"])) for s,r in pi.items() if syms.get(s,{}).get("status")=="TRADING" and syms[s]["contractType"]=="PERPETUAL"]
print("abs(lastFundingRate) PERP quantiles", q(fr), "max", max(fr))
# rows in C1 for funding details
recs = [json.loads(l) for l in open(D+"ws_c1.jsonl", encoding="utf-8")]
rows = {}
for m in recs:
    if m.get("kind")=="msg" and m["st"]=="!markPrice@arr@1s":
        for r in m.get("rows", []): rows.setdefault(r["s"], r)
for s, r in rows.items(): print("C1 array row", s.encode('unicode_escape').decode(), "r", r["r"], "T", r["T"], time.strftime("%m-%d %H:%M", time.gmtime(r["T"]/1000)) if r["T"] else "0", "E", r["E"], "st", r.get("st"))
