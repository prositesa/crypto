import json, sys, collections
d = json.load(sys.stdin)
print("rateLimits:", json.dumps(d.get("rateLimits")))
print("top keys:", sorted(d.keys()))
syms = d["symbols"]
print("n symbols:", len(syms))
ct = collections.Counter((s.get("contractType"), s.get("status")) for s in syms)
for k, v in sorted(ct.items(), key=lambda x: str(x)): print("contractType/status", k, v)
ut = collections.Counter(s.get("underlyingType") for s in syms); print("underlyingType", dict(ut))
ust = collections.Counter(tuple(s.get("underlyingSubType") or []) for s in syms); print("underlyingSubType", dict(ust.most_common(20)))
print("symbol keys:", sorted(syms[0].keys()))
ot = collections.Counter(tuple(s.get("orderTypes") or []) for s in syms); print("orderTypes", dict(ot))
tif = collections.Counter(tuple(s.get("timeInForce") or []) for s in syms); print("timeInForce", dict(tif))
ft = collections.Counter(f["filterType"] for s in syms for f in s.get("filters", [])); print("filters", dict(ft))
def show(name):
    for s in syms:
        if s["symbol"] == name:
            print(name, json.dumps({k: s[k] for k in s if k not in ("filters",)}))
            for f in s["filters"]: print("   ", json.dumps(f))
for n in sys.argv[1:]: show(n)
# first TradFi-ish symbol
for s in syms:
    if s.get("contractType") not in ("PERPETUAL","CURRENT_QUARTER","NEXT_QUARTER","CURRENT_MONTH","NEXT_MONTH"):
        print("odd contractType sample:", s["symbol"], s.get("contractType"), s.get("status")); break
for s in syms:
    if "TRADIFI" in json.dumps(s.get("underlyingSubType")) or s.get("underlyingType") not in ("COIN","INDEX", None):
        print("non-coin sample:", s["symbol"], s.get("contractType"), s.get("underlyingType"), s.get("underlyingSubType"), s.get("status")); break
