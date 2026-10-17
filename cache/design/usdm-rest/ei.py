import json, collections, sys
d = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
print("top keys", list(d.keys()))
print("rateLimits", d['rateLimits'])
print("exchangeFilters", d['exchangeFilters'], "timezone", d['timezone'], "serverTime", d['serverTime'])
print("assets count", len(d['assets']), d['assets'][:3])
S = d['symbols']
print("symbols", len(S))
c = collections.Counter((s['contractType'], s['status']) for s in S)
for k, v in sorted(c.items()): print("  ", k, v)
print("symbol key set union:", sorted(set().union(*[set(s.keys()) for s in S])))
kc = collections.Counter(tuple(sorted(s.keys())) for s in S)
print("distinct key-sets", len(kc))
for ks, n in kc.items(): print(n, [k for k in ks])[:0] if False else None
