"""Survey: which card ids each merge file homes, cites, or moves."""
import json, collections, sys
K = "C:/Users/NSDAA/CRYPTO/.cache/knowledge/"
M = K + "merge/"

cards = {}
for i in range(1, 9):
    for c in json.load(open(f"{K}cards-batch-{i}.json", encoding="utf-8")):
        cards[c["id"]] = (i, c)

ss = json.load(open(M + "swing-structure.json", encoding="utf-8"))
vw = json.load(open(M + "volume-wyckoff-vsa.json", encoding="utf-8"))
cq = json.load(open(M + "candles-indicators-quant.json", encoding="utf-8"))

def norm(i):
    return i.strip()

cite = collections.defaultdict(list)   # card -> [(family, rule, role)]
moved = collections.defaultdict(list)  # card -> [(family_from, to, reason)]
noncard = collections.defaultdict(list)

for fam, d, mkey in (("SS", ss, "moved_to_other_families"), ("VWV", vw, "moved_to_other_families"), ("CIQ", cq, "moved_to_other_family")):
    for r in d["canonical_rules"]:
        for s in r["sources"]:
            sid = norm(s["id"])
            role = s.get("role") or s.get("part") or ""
            if sid in cards:
                cite[sid].append((fam, r["canonical_id"], role, s.get("primary")))
            else:
                noncard[sid].append((fam, r["canonical_id"]))
    for m in d[mkey]:
        sid = norm(m["id"])
        moved[sid].append((fam, m.get("to_family"), m.get("reason", "")[:80], m.get("primary")))

uncovered = [c for c in cards if c not in cite and c not in moved]
only_moved = [c for c in cards if c not in cite and c in moved]
print("cards", len(cards))
print("cited in some rule", len([c for c in cards if c in cite]))
print("only moved (no rule anywhere)", len(only_moved))
print("uncovered", len(uncovered))
by_b = collections.Counter(cards[c][0] for c in uncovered)
print("uncovered by batch", dict(by_b))
print("UNCOVERED:", uncovered)
print()
print("ONLY MOVED, by destination:")
dest = collections.defaultdict(list)
for c in only_moved:
    dest[tuple(sorted(set(m[1] for m in moved[c])))].append(c)
for k, v in dest.items():
    print(" ", k, len(v), v)
print()
print("non-card source ids:", len(noncard))
print(sorted(noncard)[:200])
multi = {c: v for c, v in cite.items() if len(set((x[0], x[1]) for x in v)) > 1}
print("cards cited in >1 rule:", len(multi))
fams = collections.Counter(tuple(sorted(set(x[0] for x in v))) for v in multi.values())
print(fams)
json.dump({"cite": cite, "moved": moved, "noncard": noncard}, open(M + "editor/survey.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
