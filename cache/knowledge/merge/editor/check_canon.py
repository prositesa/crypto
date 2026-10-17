"""Independent check of canon.json against the eight card files."""
import json, collections, sys
K = "C:/Users/NSDAA/CRYPTO/.cache/knowledge/"
canon = json.load(open(K + "canon.json", encoding="utf-8"))
cards = {}
for i in range(1, 9):
    for c in json.load(open(f"{K}cards-batch-{i}.json", encoding="utf-8")):
        cards[c["id"]] = i

errors = []
warnings = []
VERDICTS = {"ADOPT", "ALREADY PLANNED", "STRATEGY-LAB CANDIDATE", "KNOWLEDGE ONLY", "REJECT"}
rules = canon["rules"]
ids = [r["canonical_id"] for r in rules]
dup = [x for x, n in collections.Counter(ids).items() if n > 1]
if dup:
    errors.append("duplicate canonical ids: %s" % dup)
for a in canon["aliases"]:
    if a in ids:
        errors.append("alias still present as a rule: " + a)
byid = {r["canonical_id"]: r for r in rules}

# 1. every card exactly once: a home rule or a not-rule reason
primary = collections.defaultdict(list)
for r in rules:
    for s in r["sources"]:
        if s.get("primary_home"):
            primary[s["id"]].append(r["canonical_id"])
not_rules = {n["id"] for n in canon["not_rules"]}
cm = canon["card_map"]
if set(cm) != set(cards):
    errors.append("card_map ids differ from the card files: missing %s extra %s" % (sorted(set(cards) - set(cm))[:10], sorted(set(cm) - set(cards))[:10]))
per_batch = collections.Counter()
for cid in cards:
    e = cm.get(cid, {})
    h, nr = e.get("home"), e.get("not_rule_reason")
    if bool(h) == bool(nr):
        errors.append("card %s: needs exactly one of home / not_rule_reason" % cid)
        continue
    if nr:
        if cid not in not_rules or primary.get(cid):
            errors.append("card %s: not-rule entry inconsistent" % cid)
        continue
    if h not in byid:
        errors.append("card %s: home %s is not a rule" % (cid, h))
    if primary.get(cid) != [h]:
        errors.append("card %s: primary flags %s != home %s" % (cid, primary.get(cid), h))
    per_batch[cards[cid]] += 1
for cid in primary:
    if cid not in cards:
        errors.append("primary flag on a non-card id " + cid)

# 2. rule completeness
lab_waves = {x: w["wave"] for w in canon["lab_order"] for x in w["rules"]}
for r in rules:
    rid = r["canonical_id"]
    if r["verdict"] not in VERDICTS:
        errors.append(rid + ": bad verdict")
    for f in ("name", "family", "definition", "sources", "verdict_reason", "evidence_quality", "risk_guard", "ledger"):
        if not r.get(f):
            errors.append(rid + ": missing " + f)
    d = r["definition"]
    for k in ("inputs", "units", "look_ahead_guard"):
        if not d.get(k):
            errors.append(rid + ": definition lacks " + k)
    if len(d) < 4:
        errors.append(rid + ": definition has no rule body")
    if r["evidence_quality"].get("grade") not in ("strong", "moderate", "weak"):
        errors.append(rid + ": evidence grade " + str(r["evidence_quality"].get("grade")))
    for s in r["sources"]:
        if not s.get("pages"):
            errors.append(rid + ": source without pages " + s["id"])
    if not any(s.get("primary_home") for s in r["sources"]):
        warnings.append(rid + ": no card has its primary home here (built from parts of cards homed elsewhere or from protocol sections)")
    if r["verdict"] == "STRATEGY-LAB CANDIDATE":
        if not r.get("comparators"):
            errors.append(rid + ": LAB without comparators")
        if not r.get("costs"):
            errors.append(rid + ": LAB without costs")
        if rid not in lab_waves or (r.get("lab") or {}).get("wave") != lab_waves[rid]:
            errors.append(rid + ": LAB without a consistent wave")
    elif rid in lab_waves:
        errors.append(rid + ": non-LAB rule in the Lab order")

# 3. summary
verd = collections.Counter(r["verdict"] for r in rules)
fam = collections.Counter(r["family"] for r in rules)
no_primary_rules = [r["canonical_id"] for r in rules if not any(s.get("primary_home") for s in r["sources"])]
print("rules", len(rules), dict(verd))
print("families", dict(fam))
print("cards", len(cards), "mapped", sum(per_batch.values()), "by batch", dict(sorted(per_batch.items())), "not rules", len(not_rules))
print("cards with more than one citing rule", sum(1 for v in cm.values() if v["also_cited_in"]))
print("lab rules in order", len(lab_waves), "waves", collections.Counter(lab_waves.values()))
print("WARNINGS", len(warnings))
for w in warnings:
    print("  ", w)
print("ERRORS", len(errors))
for e in errors[:60]:
    print("  ", e)
sys.exit(1 if errors else 0)
