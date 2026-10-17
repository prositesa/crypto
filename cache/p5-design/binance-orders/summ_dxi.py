import json, sys, collections
d = json.load(sys.stdin)
print("rateLimits:", json.dumps(d.get("rateLimits")))
print("top keys:", sorted(d.keys()))
syms = d["symbols"]; print("n", len(syms))
print(collections.Counter((s.get("contractType"), s.get("contractStatus") or s.get("status")) for s in syms))
print("keys:", sorted(syms[0].keys()))
print("orderTypes", collections.Counter(tuple(s.get("orderTypes") or []) for s in syms))
print("tif", collections.Counter(tuple(s.get("timeInForce") or []) for s in syms))
print("filters", collections.Counter(f["filterType"] for s in syms for f in s["filters"]))
for s in syms:
    if s["symbol"] in ("BTCUSD_PERP","BTCUSD_261225"):
        print(s["symbol"], json.dumps({k: s[k] for k in s if k!="filters"}))
        for f in s["filters"]: print("   ", json.dumps(f))
print("quarterlies", sorted(s["symbol"] for s in syms if s["contractType"]!="PERPETUAL")[:40])
