import json, collections, sys
f = json.load(open("fapi_exchangeInfo.json", encoding="utf-8"))
print("fapi top keys:", list(f.keys()))
print("exchangeFilters:", f.get("exchangeFilters"))
print("rateLimits:", f.get("rateLimits"))
print("assets sample:", f["assets"][:3], "n", len(f["assets"]))
syms = f["symbols"]
print("n symbols", len(syms))
ct = collections.Counter((s["contractType"], s["status"], s.get("underlyingType")) for s in syms)
for k,v in sorted(ct.items(), key=lambda x:-x[1]): print(k, v)
qa = collections.Counter((s["quoteAsset"], s["marginAsset"]) for s in syms if s["status"]=="TRADING")
print("quote/margin TRADING", qa)
keys = collections.Counter(k for s in syms for k in s.keys())
print("symbol keys:", dict(keys))
def show(name):
    for s in syms:
        if s["symbol"]==name:
            print(json.dumps(s, indent=1)); return
for n in sys.argv[1:]: show(n)
