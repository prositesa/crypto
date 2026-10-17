import json, statistics
from collections import Counter
fx = json.load(open("rest/fapi_exchangeInfo.json")); dx = json.load(open("rest/dapi_exchangeInfo.json"))
ft = {r["symbol"]: r for r in json.load(open("rest/fapi_24hr.json"))}
dt = {r["symbol"]: r for r in json.load(open("rest/dapi_24hr.json"))}
fs = [s for s in fx["symbols"] if s["status"] == "TRADING"]
ds = [s for s in dx["symbols"] if s.get("contractStatus") == "TRADING"]
print("fapi TRADING", len(fs), "dapi TRADING", len(ds), "total", len(fs)+len(ds))
print("fapi contractType", Counter(s["contractType"] for s in fs))
print("fapi underlyingType", Counter(s.get("underlyingType") for s in fs))
print("fapi quoteAsset", Counter(s["quoteAsset"] for s in fs))
print("dapi contractType", Counter(s["contractType"] for s in ds))
print("rateLimits", fx["rateLimits"])
# volume distribution (quote volume, USD-ish for USDT/USDC)
qv = sorted(((float(ft[s["symbol"]]["quoteVolume"]), s["symbol"]) for s in fs if s["symbol"] in ft), reverse=True)
vals = [v for v,_ in qv]
for th in [1e6, 5e6, 2e7, 1e8, 1e9]:
    print(f"fapi TRADING with 24h quote volume >= {th:,.0f}:", sum(v >= th for v in vals))
print("top 10", [(s, round(v/1e6)) for v,s in qv[:10]])
print("median qv M", round(statistics.median(vals)/1e6,2))
# trade counts per symbol: average trades per second
cnt = sorted(((int(ft[s["symbol"]]["count"])/86400, s["symbol"]) for s in fs if s["symbol"] in ft), reverse=True)
c = [x for x,_ in cnt]
print("trades/s: max", round(c[0],1), cnt[0][1], "p90", round(c[int(0.1*len(c))],2), "median", round(statistics.median(c),2), "sum all", round(sum(c)))
# COIN-M volumes (contracts * contractSize USD)
dv = []
for s in ds:
    r = dt.get(s["symbol"])
    if r: dv.append((float(r["volume"])*float(s["contractSize"]), s["symbol"], int(r["count"])/86400))
dv.sort(reverse=True)
print("dapi top usd vol M", [(s, round(v/1e6), round(t,2)) for v,s,t in dv[:8]], "dapi >=5M:", sum(v>=5e6 for v,_,_ in dv))
# movers by 24h range
mv = []
for s in fs:
    r = ft.get(s["symbol"])
    if not r: continue
    lo, hi, o = float(r["lowPrice"]), float(r["highPrice"]), float(r["openPrice"])
    if lo > 0 and float(r["quoteVolume"]) > 5e6:
        mv.append(((hi-lo)/lo*100, s["symbol"], float(r["priceChangePercent"]), round(float(r["quoteVolume"])/1e6)))
mv.sort(reverse=True)
print("top 24h range (>=5M vol):", mv[:15])
# onboard last 72h
import time
now = fx["serverTime"]
print("listed <72h:", [s["symbol"] for s in fs if now - s["onboardDate"] < 72*3600*1000])
