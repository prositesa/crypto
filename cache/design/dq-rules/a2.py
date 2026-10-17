import json, collections, time, statistics
D = ".cache/design/dq-rules/"
log = [json.loads(l) for l in open(D+"rest_log.jsonl", encoding="utf-8")]
ei = json.load(open(D+"dapi_exchangeInfo.json", encoding="utf-8"))
bt = json.load(open(D+"dapi_bookTicker.json", encoding="utf-8"))
pi = json.load(open(D+"dapi_premiumIndex.json", encoding="utf-8"))
print("keys", list(ei.keys()), "rateLimits", ei.get("rateLimits"))
s0 = ei["symbols"][0]
print({k:v for k,v in s0.items() if k not in ("filters","orderTypes","timeInForce","OrderType")})
print("filters", s0["filters"])
syms = {s["symbol"]: s for s in ei["symbols"]}
print(len(syms), collections.Counter((s["contractType"], s.get("contractStatus", s.get("status"))) for s in syms.values()))
print("symbols:", sorted(syms))
print("bookTicker sample", bt[0], len(bt))
print("premiumIndex sample", pi[0], len(pi))
