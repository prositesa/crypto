"""Find cards with competing primary homes after removing shared refs, cross refs and moved-out claims."""
import json, collections
K = "C:/Users/NSDAA/CRYPTO/.cache/knowledge/"
M = K + "merge/"
cards = {}
for i in range(1, 9):
    for c in json.load(open(f"{K}cards-batch-{i}.json", encoding="utf-8")):
        cards[c["id"]] = (i, c)
ss = json.load(open(M + "swing-structure.json", encoding="utf-8"))
vw = json.load(open(M + "volume-wyckoff-vsa.json", encoding="utf-8"))
cq = json.load(open(M + "candles-indicators-quant.json", encoding="utf-8"))
FILES = (("SS", ss, "moved_to_other_families"), ("VWV", vw, "moved_to_other_families"), ("CIQ", cq, "moved_to_other_family"))

movedout = collections.defaultdict(set)  # card -> families that moved it out
for fam, d, mk in FILES:
    for m in d[mk]:
        movedout[m["id"].strip()].add(fam)

cand = collections.defaultdict(list)
weak = collections.defaultdict(list)
for fam, d, mk in FILES:
    for r in d["canonical_rules"]:
        for s in r["sources"]:
            sid = s["id"].strip()
            if sid not in cards:
                continue
            role = s.get("role", "")
            tag = (fam, r["canonical_id"], role[:50], str(s.get("cross_ref") or "")[:60], s.get("part", "")[:50] if s.get("part") else "")
            isweak = (fam == "CIQ" and role in ("shared-reference",)) or (fam == "VWV" and s.get("cross_ref")) or (fam in movedout[sid])
            (weak if isweak else cand)[sid].append(tag)

fams = {c: sorted(set(t[0] for t in v)) for c, v in cand.items()}
multi = {c: f for c, f in fams.items() if len(f) > 1}
none = [c for c in cards if c not in cand and c in weak]
print("cards with a strong claim:", len(cand))
print("cards with only weak claims:", len(none), none)
print("cards with strong claims in >1 family:", len(multi))
for c, f in sorted(multi.items()):
    print(" ", c, "B%d" % cards[c][0], cards[c][1]["verdict"], "|", cards[c][1]["title"][:70])
    for t in cand[c]:
        print("      ", t)

print("\n=== within-family multiplicity (strong claims) ===")
for fam in ("SS", "VWV", "CIQ"):
    n = 0
    for c, v in cand.items():
        rs = [t for t in v if t[0] == fam]
        if len(set(t[1] for t in rs)) > 1:
            n += 1
            if fam != "CIQ":
                print(fam, c, [(t[1], t[2][:25], t[4][:30]) for t in rs])
    print(fam, "cards in >1 rule:", n)
