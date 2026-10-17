import json, collections
D = ".cache/design/dq-rules/"
ei = json.load(open(D+"fapi_exchangeInfo.json", encoding="utf-8"))
bt = {r["symbol"]: r for r in json.load(open(D+"fapi_bookTicker.json", encoding="utf-8"))}
log = [json.loads(l) for l in open(D+"rest_log.jsonl", encoding="utf-8")]
r = [x for x in log if x["path"].startswith("/fapi/v1/ticker/bookTicker")][-1]
t_bt = (r["t0_wall_ns"]+r["t1_wall_ns"])//2//1_000_000 - 129
byut = collections.defaultdict(list)
for s in ei["symbols"]:
    if s["status"]=="TRADING":
        byut[(s["contractType"], s["underlyingType"])].append((t_bt-bt[s["symbol"]]["time"], s["symbol"]))
for k,v in sorted(byut.items()):
    v.sort()
    print(k, len(v), "ages ms min/med/max", v[0][0], v[len(v)//2][0], v[-1][0], "e.g.", [x[1].encode('unicode_escape').decode() for x in v[:3]], "oldest", [(a, x.encode('unicode_escape').decode()) for a,x in v[-2:]])
perp = sorted((t_bt-bt[s["symbol"]]["time"], s["symbol"]) for s in ei["symbols"] if s["status"]=="TRADING" and s["contractType"]=="PERPETUAL")
print([ (a, s.encode('unicode_escape').decode()) for a,s in perp[-8:]])
# non-ascii symbols
print([s["symbol"].encode('unicode_escape').decode() for s in ei["symbols"] if not s["symbol"].isascii()])
# FX / index / premarket symbols
for s in ei["symbols"]:
    if s["underlyingType"] in ("FX","INDEX","PREMARKET","CN_EQUITY","COMMODITY","KR_EQUITY") and s["status"]=="TRADING":
        print(s["underlyingType"], s["symbol"].encode('unicode_escape').decode(), s["contractType"], s["underlyingSubType"])
