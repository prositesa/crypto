import json, sys, collections
d = json.load(open(sys.argv[1]))
ins = d["instruments"]
pf = [i for i in ins if i.get("symbol","").startswith("PF_")]
c = collections.Counter(); perm = collections.Counter()
for i in pf:
    for k in (i.get("marginSchedules") or {}): c[k]+=1
    for p in i.get("platformsPermitted") or []: perm[p]+=1
print("PF count", len(pf)); print("marginSchedules keys", dict(c)); print("platformsPermitted", dict(perm))
x = [i for i in ins if i.get("symbol")=="PF_XBTUSD"][0]
print("retail0", x["retailMarginLevels"][0])
for k,v in (x.get("marginSchedules") or {}).items(): print(k, v["retail"][0])
print("keys", sorted(x.keys()))
print("serverTime", d.get("serverTime"))
