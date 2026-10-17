import json, sys, collections
d = json.load(sys.stdin)
syms = d["symbols"]
print("futuresType:", d.get("futuresType"), "exchangeFilters:", d.get("exchangeFilters"))
q = [s for s in syms if s["contractType"] in ("CURRENT_QUARTER","NEXT_QUARTER")]
for s in q: print("DELIVERY", s["symbol"], s["contractType"], s["deliveryDate"], s["status"], s.get("marginAsset"))
tf = [s for s in syms if s["contractType"]=="TRADIFI_PERPETUAL"]
print("TradFi underlyingType counts", collections.Counter(s["underlyingType"] for s in tf))
print("TradFi marginAsset", collections.Counter(s["marginAsset"] for s in tf))
print("TradFi quoteAsset", collections.Counter(s["quoteAsset"] for s in tf))
for s in tf[:1] + [x for x in tf if x["underlyingType"]=="EQUITY"][:1]:
    print("TRADFI", json.dumps({k: s[k] for k in s if k!="filters"}))
    for f in s["filters"]: print("   ", json.dumps(f))
mn = collections.Counter(next(f["notional"] for f in s["filters"] if f["filterType"]=="MIN_NOTIONAL") for s in syms)
print("MIN_NOTIONAL distribution", dict(mn))
mo = collections.Counter(next(f["limit"] for f in s["filters"] if f["filterType"]=="MAX_NUM_ORDERS") for s in syms)
print("MAX_NUM_ORDERS distribution", dict(mo))
pr = collections.Counter(next(f["positionControlSide"] for f in s["filters"] if f["filterType"]=="POSITION_RISK_CONTROL") for s in syms if any(f["filterType"]=="POSITION_RISK_CONTROL" for f in s["filters"]))
print("POSITION_RISK_CONTROL sides", dict(pr))
tp = collections.Counter(s["triggerProtect"] for s in syms); print("triggerProtect", dict(tp.most_common(8)))
mml = collections.Counter(s["maxMoveOrderLimit"] for s in syms); print("maxMoveOrderLimit", dict(mml))
ps = collections.Counter(tuple(s.get("permissionSets") or []) for s in syms); print("permissionSets", dict(ps.most_common(6)))
pend = [s["symbol"] for s in syms if s["status"]=="PENDING_TRADING"]; print("pending", pend)
