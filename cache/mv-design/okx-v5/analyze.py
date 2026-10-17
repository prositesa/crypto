import json, sys, collections
from decimal import Decimal as D
d = lambda f: json.load(open(f, encoding="utf-8"))
inst = d("live/instruments_swap.json")["data"]
print("SWAP total", len(inst))
usdt = [i for i in inst if i["instId"].endswith("-USDT-SWAP")]
print("USDT linear", len(usdt), collections.Counter(i["ctType"] for i in usdt), "state", collections.Counter(i["state"] for i in usdt))
print("instCategory", collections.Counter(i.get("instCategory") for i in usdt), "ruleType", collections.Counter(i.get("ruleType") for i in usdt))
print("settleCcy", collections.Counter(i["settleCcy"] for i in usdt))
for k in ["ctMult", "lotSz", "minSz"]:
    print(k, collections.Counter(i[k] for i in usdt).most_common(6))
print("lever", collections.Counter(i["lever"] for i in usdt).most_common(10))
print("floatPxLmtPct", collections.Counter(i.get("floatPxLmtPct") for i in usdt).most_common(6), "maxPxLmtPct", collections.Counter(i.get("maxPxLmtPct") for i in usdt).most_common(6), "initPxLmtPct", collections.Counter(i.get("initPxLmtPct") for i in usdt).most_common(4))
print("ctValCcy==base", sum(1 for i in usdt if i["ctValCcy"]==i["instId"].split("-")[0]), "of", len(usdt))
for s in ["BTC","ETH","SOL","DOGE","PEPE","XAU","TSLA"]:
    for i in usdt:
        if i["instId"]==f"{s}-USDT-SWAP":
            print(s, {k:i.get(k) for k in ["ctVal","ctValCcy","ctMult","lotSz","minSz","tickSz","lever","maxLmtSz","maxMktSz","maxLmtAmt","maxMktAmt","maxStopSz","maxTriggerSz","instCategory","listTime","instIdCode","groupId","floatPxLmtPct","maxPxLmtPct","upcChg"]})
print("keys", sorted(usdt[0].keys()))
print("upcChg nonempty", sum(1 for i in usdt if i.get("upcChg")))
# funding
f = d("live/funding_any.json")["data"]
fu = [x for x in f if x["instId"].endswith("-USDT-SWAP")]
print("funding rows", len(f), "usdt", len(fu))
iv = collections.Counter(round((int(x["nextFundingTime"])-int(x["fundingTime"]))/3600000,2) for x in fu if x["nextFundingTime"] and x["fundingTime"])
print("interval h", iv)
print("fundingTime hours UTC", collections.Counter((int(x["fundingTime"])//3600000)%24 for x in fu).most_common(12))
print("method", collections.Counter(x["method"] for x in fu), "formulaType", collections.Counter(x.get("formulaType") for x in fu), "settState", collections.Counter(x.get("settState") for x in fu))
caps = collections.Counter((x["minFundingRate"], x["maxFundingRate"]) for x in fu)
print("caps", caps.most_common(8))
btc=[x for x in fu if x["instId"]=="BTC-USDT-SWAP"][0]; print("BTC funding", btc)
print("keys", sorted(f[0].keys()))
# tiers
t = d("live/tiers_btc_iso.json")["data"]
bt = [x for x in t if x["instId"] in ("", "BTC-USDT-SWAP") or True]
print("tiers rows", len(t))
for x in t[:6]+t[-2:]:
    print({k:x[k] for k in ["instFamily","instId","tier","minSz","maxSz","mmr","imr","maxLever"]})
# tickers
tk = d("live/tickers_swap.json")["data"]
tku = [x for x in tk if x["instId"].endswith("-USDT-SWAP")]
ct = {i["instId"]: D(i["ctVal"]) for i in usdt if i["ctVal"]}
rows=[]
for x in tku:
    try:
        last=D(x["last"]); bid=D(x["bidPx"]); ask=D(x["askPx"]); mid=(bid+ask)/2
        sp = (ask-bid)/mid*10000 if mid>0 else None
        qv = D(x["volCcy24h"])*last  # volCcy24h is base ccy for derivatives
        rows.append((x["instId"], float(qv), float(sp) if sp is not None else None, D(x["bidSz"])*ct.get(x["instId"],D(0))*bid))
    except Exception as e:
        pass
rows.sort(key=lambda r:-r[1])
import statistics
print("tickers usdt", len(tku), "with data", len(rows))
qvs=[r[1] for r in rows]; sps=[r[2] for r in rows if r[2] is not None]
print("24h quote vol USD: top5", [(r[0], round(r[1]/1e6,1)) for r in rows[:5]])
print("median 24h vol M USD", round(statistics.median(qvs)/1e6,2), "p25", round(sorted(qvs)[len(qvs)//4]/1e6,2), ">=10M", sum(1 for v in qvs if v>=1e7), ">=1M", sum(1 for v in qvs if v>=1e6))
print("spread bps median", round(statistics.median(sps),2), "p75", round(sorted(sps)[3*len(sps)//4],2), "p90", round(sorted(sps)[9*len(sps)//10],2))
print("BTC spread", [r[2] for r in rows if r[0]=="BTC-USDT-SWAP"])
print("tickers ts span", min(int(x["ts"]) for x in tku), max(int(x["ts"]) for x in tku))
pl = d("live/pricelimit_btc.json"); print("pricelimit", pl)
# min notional: minSz*ctVal*last
ml=[]
lastp={x["instId"]:D(x["last"]) for x in tku if x["last"]}
for i in [u for u in usdt if u["ctVal"]]:
    if i["instId"] in lastp and i["state"]=="live":
        ml.append((float(D(i["minSz"])*D(i["ctVal"])*lastp[i["instId"]]), i["instId"]))
ml.sort()
print("min order notional USD: median", round(statistics.median([m for m,_ in ml]),3), "max", ml[-5:], "count>5USD", sum(1 for m,_ in ml if m>5), "count>1USD", sum(1 for m,_ in ml if m>1))
print("BTC min notional", [m for m,s in ml if s=="BTC-USDT-SWAP"], "ETH", [m for m,s in ml if s=="ETH-USDT-SWAP"])
