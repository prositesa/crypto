import json, glob
ft = json.load(open("rest/fapi_24hr.json"))
print("24hr closeTime max", max(r["closeTime"] for r in ft))
ev = []
for p in glob.glob("rest/k_*.json"):
    sym = p.split("k_")[1].split("_")[0]
    ks = json.load(open(p))
    print(sym, "bars", len(ks), "first", ks[0][0], "last", ks[-1][0])
    for i in range(1, len(ks)):
        o, h, l, c, qv = float(ks[i][1]), float(ks[i][2]), float(ks[i][3]), float(ks[i][4]), float(ks[i][7])
        pc = float(ks[i-1][4])
        up = h / pc - 1; dn = l / pc - 1
        mv = up if abs(up) > abs(dn) else dn
        # path after: close 1, 5, 15 minutes later relative to the extreme
        ext = h if mv > 0 else l
        later = [float(ks[min(i+j, len(ks)-1)][4]) for j in (1, 5, 15)]
        ev.append((abs(mv), sym, ks[i][0], round(mv*100, 2), round(c/pc*100-100, 2), [round(x/pc*100-100, 2) for x in later], round(qv/1e6, 2)))
ev.sort(reverse=True)
for e in ev[:20]:
    print(e[1:])
# distribution: how many 1-minute bars with |move| >= 2%, 5%
import collections
for th in (0.02, 0.05, 0.1):
    print(th, collections.Counter(s for a, s, *_ in ev if a >= th))
