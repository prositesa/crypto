"""Editor: combine merge/*.json (+ RX/DRV rules written from the cards) into canon.json.
Reads only .cache/knowledge files. Writes .cache/knowledge/canon.json."""
import json, re, copy, collections, sys, os

ED = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ED)
from rx_drv import FAMILIES as NEW_FAMILIES  # noqa: E402

K = "C:/Users/NSDAA/CRYPTO/.cache/knowledge/"
M = K + "merge/"
OUT = K + "canon.json"

cards = {}
for i in range(1, 9):
    for c in json.load(open(f"{K}cards-batch-{i}.json", encoding="utf-8")):
        cards[c["id"]] = (i, c)

ss = json.load(open(M + "swing-structure.json", encoding="utf-8"))
vw = json.load(open(M + "volume-wyckoff-vsa.json", encoding="utf-8"))
cq = json.load(open(M + "candles-indicators-quant.json", encoding="utf-8"))

def grade_of(x):
    if isinstance(x, dict):
        x = x.get("grade", "")
    m = re.search(r"strong|moderate|weak", str(x or ""), re.I)
    return m.group(0).lower() if m else "n/a"

def brain_default(verdict):
    return {
        "ADOPT": "Shown as a measurement or guard with its definition; no trading authority by itself.",
        "ALREADY PLANNED": "Shown as the planned feature or guard it maps to.",
        "STRATEGY-LAB CANDIDATE": "Shown only as an untested hypothesis until it passes the Lab; then shown with its measured net result.",
        "KNOWLEDGE ONLY": "Background card: context in discussions, never a trigger.",
        "REJECT": "Shown only as rejected: never cited as support.",
    }[verdict]

# ---------------------------------------------------------------- normalisers
rules = collections.OrderedDict()
WEAK = set()  # (rule_id, card_id) citations that cannot be a primary home

def add(rule):
    assert rule["canonical_id"] not in rules, rule["canonical_id"]
    rules[rule["canonical_id"]] = rule

for r in ss["canonical_rules"]:
    srcs = []
    for s in r["sources"]:
        srcs.append({
            "batch": s["batch"], "id": s["id"].strip(), "pages": s["pages"],
            "batch_verdict": s["batch_verdict"], "evidence": s.get("evidence"),
            "role": ("part: " + s["part"]) if s.get("part") else "merged",
            "card": s["id"].strip() in cards,
            **({"note": "also cited by " + s["also_cited_by"]} if s.get("also_cited_by") else {}),
            **({"item": s["item"]} if s.get("item") else {}),
        })
    add({
        "canonical_id": r["canonical_id"], "name": r["name"], "family": "swing-structure",
        "subfamily": r["subfamily"], "kind": r["kind"], "side": r.get("side", "see definition"),
        "definition": r["definition"], "sources": srcs,
        "arms": [{"arm": a.get("arm"), "source": a.get("source"), "setting": a.get("setting"),
                  "status": a.get("status", "counted arm")} for a in r["arms"]],
        "ledger": {"text": r["ledger"]}, "phase": r["tier"],
        "verdict": r["verdict"], "verdict_reason": r["verdict_reason"],
        "disagreements": [r["disagreement"]] if r.get("disagreement") else [],
        "evidence_quality": {"grade": grade_of(r["evidence_quality"]), "note": r.get("evidence_note")},
        "comparators": r["comparators"], "costs": r["costs"],
        "gate": "GATE_STD (shared.gate)" if r.get("gate") == "GATE_STD" else r.get("gate"),
        "risk_guard": "RISK_STD (shared.risk)" if r.get("risk_guard") == "RISK_STD" else r.get("risk_guard"),
        "brain_card": brain_default(r["verdict"]),
        "cross_refs": [r["cross_family"]] if r.get("cross_family") else [],
        "open_issues": [], "origin": "merge/swing-structure.json",
    })

for r in vw["canonical_rules"]:
    srcs = []
    for s in r["sources"]:
        cr = s.get("cross_ref")
        role = s.get("role", "")
        if cr:
            role = role + " [cross-reference: primary home elsewhere" + (": " + cr if isinstance(cr, str) else "") + "]"
            WEAK.add((r["canonical_id"], s["id"].strip()))
        srcs.append({
            "batch": s["batch"], "id": s["id"].strip(), "pages": s["pages"],
            "batch_verdict": s.get("verdict_in_batch"), "evidence": s.get("evidence_in_batch"),
            "role": role, "card": bool(s.get("card")) and s["id"].strip() in cards,
        })
    led = r["ledger"]
    add({
        "canonical_id": r["canonical_id"], "name": r["name"], "family": "volume-wyckoff-vsa",
        "subfamily": r["subfamily"], "kind": r["kind"], "side": r.get("side"),
        "definition": r["definition"], "sources": srcs,
        "arms": [{"arm": v.get("arm"), "source": v.get("source"), "setting": v.get("setting"),
                  "status": v.get("role", "counted arm")} for v in r["variants"]],
        "ledger": {"text": "%s / sub-ledger %s%s" % (led.get("family_ledger"), led.get("sub_ledger"),
                   (" ; links " + ", ".join(led["triage_links"])) if led.get("triage_links") else ""),
                   "trial_rule": led.get("trial_rule"), "note": led.get("note")},
        "phase": r.get("lab_priority"),
        "verdict": r["verdict"], "verdict_reason": r["verdict_reason"],
        "disagreements": r.get("disagreements") or [],
        "evidence_quality": {"grade": grade_of(r["evidence_quality"]), "note": r["evidence_quality"].get("note")},
        "comparators": r["comparators"], "costs": r["costs"],
        "gate": "GATE_STD (shared.gate)", "risk_guard": r.get("safety"),
        "brain_card": r.get("brains") or brain_default(r["verdict"]),
        "cross_refs": [], "open_issues": [], "origin": "merge/volume-wyckoff-vsa.json",
    })

for r in cq["canonical_rules"]:
    srcs = []
    for s in r["sources"]:
        sid = s["id"].strip()
        if s.get("role") == "shared-reference":
            WEAK.add((r["canonical_id"], sid))
        srcs.append({
            "batch": s["batch"], "id": sid, "pages": s["pages"], "batch_verdict": s["batch_verdict"],
            "evidence": s.get("batch_evidence"), "role": s["role"], "card": sid in cards,
            **({"note": s["note"]} if s.get("note") else {}),
        })
    add({
        "canonical_id": r["canonical_id"], "name": r["title"], "family": "candles-indicators-quant",
        "subfamily": r["subfamily"], "kind": r.get("kind", r["subfamily"]), "side": r.get("side", "see definition"),
        "definition": r["definition"], "sources": srcs,
        "arms": [{"arm": v.get("name"), "source": v.get("source"), "setting": v.get("setting"),
                  "status": v.get("status", "counted arm")} for v in r["variants"]],
        "ledger": {"text": r["ledger"] if isinstance(r["ledger"], str) else json.dumps(r["ledger"])},
        "phase": r.get("phase"),
        "verdict": r["verdict"], "verdict_reason": r["verdict_reason"], "disagreements": [],
        "evidence_quality": {"grade": grade_of(r["evidence_quality"]), "note": r["evidence_quality"]},
        "comparators": r["comparators"], "costs": r["costs"],
        "gate": "GATE_STD (shared.gate)", "risk_guard": r.get("risk_guard"),
        "brain_card": brain_default(r["verdict"]),
        "cross_refs": [], "open_issues": r.get("open_issues") or [], "origin": "merge/candles-indicators-quant.json",
    })

# VWV definitions inherit inputs, units and the look-ahead guard from the family conventions; make them explicit
VWV_CONV = vw["shared_conventions"]
for rid, r in rules.items():
    if r["family"] != "volume-wyckoff-vsa":
        continue
    d = r["definition"]
    know = rid.startswith("VWV-K")
    if "inputs" not in d:
        d["inputs"] = ("n/a (knowledge entry; nothing is computed)" if know else
                       "[inherited, shared.conventions] closed klines only (x = true), t = last closed bar; the VWV-P01 bar primitives "
                       "(rV, rS, CL, direction, LV2, taker share, helpers), VWV-P02 waves, SS-01 pivots and SS-22 ranges where the rule names them")
    if "units" not in d:
        d["units"] = "n/a" if know else "[inherited] " + VWV_CONV["units"]
    if "look_ahead_guard" not in d:
        d["look_ahead_guard"] = ("n/a" if know else
                                 "[inherited, VWV-M01] every event is stored as (event, signal_bar, confirm_bar, values) and is visible only when "
                                 "confirm_bar <= t; baselines and percentiles from bars <= t-1; pivots usable k bars after the pivot; entries fill at "
                                 "the next open or as stop-entries after confirmation; NO_TRADE when VWV-P04 flags the volume data")

# moved-out records (a family that moved a card out cannot be its primary home)
MOVED = collections.defaultdict(list)
for fam_prefix, d, mk in (("SS", ss, "moved_to_other_families"), ("VWV", vw, "moved_to_other_families"),
                          ("CIQ", cq, "moved_to_other_family")):
    for m in d[mk]:
        MOVED[m["id"].strip()].append({"from": {"SS": "swing-structure", "VWV": "volume-wyckoff-vsa",
                                                "CIQ": "candles-indicators-quant"}[fam_prefix],
                                       "to": m.get("to_family"), "reason": m.get("reason")})
fam_of_prefix = lambda rid: rid.split("-")[0]
for rid, r in rules.items():
    for s in r["sources"]:
        if any(mv["from"] == r["family"] for mv in MOVED.get(s["id"], [])) and s["id"] not in ("VSA-L02",):
            WEAK.add((rid, s["id"]))

# ------------------------------------------------------- new families RX, DRV
for fam, lst in NEW_FAMILIES.items():
    for nr in lst:
        srcs = []
        for sid, role in nr["sources"]:
            b, c = cards[sid]
            srcs.append({"batch": b, "id": sid, "pages": c["source"]["pages"], "batch_verdict": c["verdict"],
                         "evidence": c["evidence_quality"], "role": role, "card": True,
                         "note": c["title"]})
            if role == "shared-reference":
                WEAK.add((nr["canonical_id"], sid))
        rule = {k: v for k, v in nr.items() if k not in ("sources", "ledger")}
        rule.update({"family": fam, "sources": srcs, "ledger": {"text": nr["ledger"]},
                     "gate": "GATE_STD (shared.gate)" if nr["verdict"] == "STRATEGY-LAB CANDIDATE" else "n/a",
                     "cross_refs": [], "open_issues": [],
                     "origin": "editor (written from the cards; no consolidation existed for this family)"})
        add(rule)

# ------------------------------------------------- editor edits before merging
def src_role(rid, sid, role):
    for s in rules[rid]["sources"]:
        if s["id"] == sid:
            s["role"] = role
            WEAK.discard((rid, sid))
            return
    b, c = cards[sid]
    rules[rid]["sources"].append({"batch": b, "id": sid, "pages": c["source"]["pages"], "batch_verdict": c["verdict"],
                                  "evidence": c["evidence_quality"], "role": role, "card": True,
                                  "note": "added by the editor: " + c["title"]})

# cross-asset cards homed in CIQ-REG-05 (their recorded home was T007/T032 = CIQ-REG-05)
src_role("CIQ-REG-05", "VSA-X02", "merged (cause filter arm)")
src_role("CIQ-REG-05", "W6-F12", "merged (down-swing resistance arm)")
src_role("CIQ-REG-05", "W5-R18", "merged (leader-wave veto arm)")
rules["CIQ-REG-05"]["arms"] += [
    {"arm": "cause filter", "source": "VSA-X02", "setting": "the symbol spent >= 20 bars in a sideways range before the RS signal", "status": "counted arm (T032)"},
    {"arm": "down-swing resistance and change-of-character flag", "source": "W6-F12", "setting": "symbol falls less than BTC on BTC down-swings; flag when it lags BTC's new high; control for beta; SURVIVORSHIP_RISK", "status": "counted arm (T032)"},
    {"arm": "leader-wave veto", "source": "W5-R18", "setting": "VWV-V02 bearish change of behaviour on BTC, ETH or an equal-weight leader index blocks new alt longs (never closes or reductions); validated against a random veto of the same rate", "status": "counted arm (T007 veto)"},
]
rules["CIQ-REG-05"]["cross_refs"].append("Cross-asset cards VSA-X02, W6-F12 and W5-R18 (moved by volume-wyckoff-vsa to a cross-asset family that was never consolidated) are homed here: their recorded home was T007/T032.")
# speed constraint homed in the cost/fill model
src_role("CIQ-VAL-06", "BUC-40", "merged (latency constraint)")
rules["CIQ-VAL-06"]["arms"].append({"arm": "no speed-dependent strategy", "source": "BUC-40", "setting": "round trip 100-500 ms and AI decisions in seconds: no rule may depend on 1-3 minute speed; breakout tests 1h and slower, 4h and 1d preferred", "status": "constraint"})
# C2: one home ledger per breakout trial, deflation over the union
for rid in ("SS-23", "SS-45"):
    rules[rid]["ledger"]["editor_resolution"] = "C2 resolved: each trial is counted once, in T165, with a paired T162 comparator; DSR/PBO for every breakout-type rule (T162 and T165) are computed over the union of both ledgers."
for rid in ("SS-19", "SS-21"):
    rules[rid]["ledger"]["editor_resolution"] = "C2 resolved: counted once, in T162; deflation over T162 union T165."
rules["VWV-G01"]["cross_refs"].append("The canonical trend state is CIQ-REG-03 (which absorbed SS-02); this gate consumes it, VSA MT stays the default until the T016/CIQ-REG-02 ablation freezes one state.")

# E3: no trigger on a forming pattern without its own level trigger
for a in rules["SS-53"]["arms"]:
    if a["arm"].startswith("tranche A"):
        a["status"] = "rejected as a traded arm: counterfactual log only, never traded (E3)"
rules["SS-53"]["definition"]["editor_resolution_E3"] = ("Tranche A (0.25 size inside the pattern on compression alone, no level trigger) is never traded: "
    "it is logged as a counterfactual. Tranches B and C and the NEXT_OPEN / ENTRY_STOP modes stay counted arms. Early-entry arms of other rules "
    "are allowed only when they carry their own level trigger and are pre-registered (conflict E3).")

# ---------------------------------------------------- merge duplicate rules
ALIAS = collections.OrderedDict([
    ("CIQ-TRD-01", "SS-17"), ("CIQ-TRD-02", "SS-17"), ("CIQ-TRD-03", "SS-18"),
    ("SS-52", "CIQ-IND-02"), ("SS-02", "CIQ-REG-03"), ("SS-51", "CIQ-CND-08"),
])
TEXT_ALIAS = {"CIQ-TRD-01": "SS-17", "CIQ-TRD-02": "SS-17 (T162c arm)", "CIQ-TRD-03": "SS-18",
              "SS-52": "CIQ-IND-02", "SS-02": "CIQ-REG-03", "SS-51": "CIQ-CND-08",
              "VWV-P03": "SS-22", "VWV-Y08": "SS-20"}
ALIAS_RE = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(k) for k in TEXT_ALIAS) + r")(?![0-9])")

absorbed = {a: rules.pop(a) for a in ALIAS}

def retext(obj):
    s = json.dumps(obj, ensure_ascii=False)
    s = ALIAS_RE.sub(lambda m: TEXT_ALIAS[m.group(1)], s)
    return json.loads(s)

for rid in list(rules):
    r = rules[rid]
    keep_id = r["canonical_id"]
    r = retext(r)
    r["canonical_id"] = keep_id
    rules[rid] = r

NEW_ARMS = {  # absorbed arms that are not already present in the survivor
    "CIQ-TRD-01": {"day-count translation", "1h cost-stress"},
    "CIQ-TRD-02": set(), "CIQ-TRD-03": set(), "SS-52": set(), "SS-51": set(),
    "SS-02": {"4-state with tol 0.25 ATR", "3-state", "Williams swing definition", "Dow variant on closes", "two-series confirmation"},
}
for a, sid in ALIAS.items():
    ar, sr = absorbed[a], rules[sid]
    sr.setdefault("aliases", []).append(a)
    sr.setdefault("absorbed", []).append({
        "canonical_id": a, "name": ar["name"], "family": ar["family"], "verdict": ar["verdict"],
        "verdict_reason": ar["verdict_reason"], "definition": ar["definition"], "ledger": ar["ledger"],
        "phase": ar["phase"], "origin": ar["origin"]})
    have = {s["id"] for s in sr["sources"]}
    for s in ar["sources"]:
        if s["id"] not in have:
            s2 = dict(s); s2["role"] = s["role"] + " (via " + a + ")"
            sr["sources"].append(s2); have.add(s["id"])
            if (a, s["id"]) in WEAK:
                WEAK.add((sid, s["id"]))
    for arm in ar["arms"]:
        if arm["arm"] in NEW_ARMS[a]:
            arm2 = dict(arm)
            if a == "SS-02":
                arm2["arm"] = "A4 structure_state: " + arm["arm"]
            arm2["source"] = (arm.get("source") or "") + " (via " + a + ")"
            sr["arms"].append(arm2)
    for c in ar["comparators"]:
        if c not in sr["comparators"]:
            sr["comparators"].append(c)
    sr["disagreements"] = list(sr["disagreements"]) + [
        "Duplicate %s (%s, verdict %s) merged here by the editor (conflict C13)." % (a, ar["family"], ar["verdict"])]

# survivor-specific edits
r = rules["SS-17"]
r["definition"]["T162c_add_rule"] = absorbed["CIQ-TRD-02"]["definition"]["rule"]
r["definition"]["keltner_note"] = "The Keltner breakout arm is defined in CIQ-VOL-01 and counted once, in T162."
r["cross_refs"].append("Alias of CIQ-TRD-01 (T162 Donchian/Turtle) and CIQ-TRD-02 (T162c adds to winners only, under RX-04).")
r = rules["CIQ-REG-03"]
r["definition"]["structure_state_arm"] = absorbed["SS-02"]["definition"]["rule"]
r["verdict_reason"] += " Editor: SS-02 (swing-structure label with degree alignment, ADOPT) is merged here as arm A4 `structure_state`; one production state is chosen by the T016 / CIQ-REG-02 ablation (conflicts C4/U2)."
r = rules["CIQ-CND-08"]
r["name"] = "Gaps, islands and gap-dependent candle patterns on 24/7 perpetuals: data events and a count-only registry"
r["verdict_reason"] = ("Editor (C13): SS-51 (REJECT) and CIQ-CND-08 (ADOPT) describe the same thing. As a SIGNAL every gap, island and gap-dependent "
                       "candle pattern is REJECT (a kline gap on a continuous perpetual is a data fault, M§55). The data check and the count-only "
                       "registry are kept as an adopted data-quality measurement (adopted_parts) with no trading authority; a pattern may be "
                       "reopened only with >= 300 data-checked events per family x timeframe. Previous: " + r["verdict_reason"])
r["verdict"] = "REJECT"
r["adopted_parts"] = ["gap cause check (data fault -> NO_TRADE and resync, M§55)", "count-only registry in data-quality reports (not shown to the brains)"]
r["brain_card"] = brain_default("REJECT")
rules["CIQ-IND-02"]["cross_refs"].append("Alias of SS-52 (same KNOWLEDGE ONLY verdict).")
rules["SS-18"]["cross_refs"].append("Alias of CIQ-TRD-03 (identical rule).")

# ---------------------------------------------------------- primary homes
MANUAL = {
    "B4-R00": "CIQ-VAL-06", "B4-R16": "CIQ-CND-08", "B4-R29": "SS-17", "B4-R44": "CIQ-IND-02", "B4-R50": "SS-18",
    "B4P5-10": "CIQ-CYC-02", "B8-P01-014": "CIQ-REG-05", "B8-P12-13": "SS-05", "B8-P12-15": "SS-08",
    "B8-R00": "SS-08", "B8-R48": "CIQ-CND-08", "B8-R56": "SS-08", "B8P02-22": "SS-08", "B8P10-62": "CIQ-REG-05",
    "BUC-01": "SS-17", "BUC-02": "SS-17", "BUC-03": "SS-17", "BUC-04": "SS-17", "BUC-10": "SS-17",
    "M2-77": "CIQ-KNW-02", "M4-064": "SS-04", "M6-83": "SS-18", "MUR1-53": "CIQ-IND-01", "NIS-M05": "CIQ-CND-06",
    "W5-P01": "VWV-P02", "W5P1-09": "SS-04", "W5P3-75": "CIQ-VAL-06", "VSA-L02": "VWV-L02",
    "VSA-X02": "CIQ-REG-05", "W6-F12": "CIQ-REG-05", "W5-R18": "CIQ-REG-05", "BUC-40": "CIQ-VAL-06",
    "W6-X02": "RX-08", "WYK-F01": "SS-01", "B4-R05": "CIQ-REG-03",
}
NOT_RULES = {
    "ratia-23": "Infrastructure, not a trading rule: never load raw trade tapes whole on the router; Lab jobs stream klines by symbol and day as low-priority CPU workers (LR-19, Phase 12 router worker design).",
}

def role_rank(role):
    r = (role or "").lower()
    if r.startswith("primary") or r.startswith("canonical"):
        return 0
    if r.startswith("merged") or not any(r.startswith(x) for x in ("part", "arm", "stratum", "prior", "negative", "rejected", "shared")):
        return 1
    if r.startswith("part"):
        return 2
    for i, x in enumerate(("arm", "stratum", "prior", "negative", "rejected")):
        if r.startswith(x):
            return 3 + i
    return 9

order = {rid: i for i, rid in enumerate(rules)}
cites = collections.defaultdict(list)
for rid, r in rules.items():
    for s in r["sources"]:
        if s["id"] in cards:
            cites[s["id"]].append((rid, s))

home, ties = {}, []
for cid in cards:
    if cid in NOT_RULES:
        continue
    if cid in MANUAL:
        home[cid] = MANUAL[cid]
        continue
    cand = [(role_rank(s["role"]), order[rid], rid) for rid, s in cites.get(cid, []) if (rid, cid) not in WEAK]
    if not cand:
        cand = [(9, order[rid], rid) for rid, s in cites.get(cid, [])]
    cand.sort()
    home[cid] = cand[0][2]
    fams = {rules[c[2]]["family"] for c in cand if c[0] == cand[0][0]}
    if len(fams) > 1:
        ties.append((cid, [c[2] for c in cand if c[0] == cand[0][0]]))
if ties:
    print("UNRESOLVED CROSS-FAMILY TIES:", ties)

for rid, r in rules.items():
    for s in r["sources"]:
        s["primary_home"] = bool(s["id"] in cards and home.get(s["id"]) == rid)
    # a card cited twice in one rule keeps one primary flag
    seen = set()
    for s in r["sources"]:
        if s["primary_home"]:
            if s["id"] in seen:
                s["primary_home"] = False
            seen.add(s["id"])

# ------------------------------------------------------------------ ledgers
def proposed_ledger(rid, r):
    t = r["ledger"].get("text", "") or ""
    if rid.startswith("RX-") or rid.startswith("DRV-"):
        m = re.findall(r"T0\d\d|T1\d\d", t)
        return ", ".join(dict.fromkeys(m)) if m else "none"
    if r["verdict"] in ("KNOWLEDGE ONLY", "REJECT"):
        return "none"
    if rid in ("SS-23", "SS-45"):
        return "T165 (paired T162 comparator; deflation over T162 + T165)"
    if rid in ("SS-17", "SS-18", "SS-19", "SS-21"):
        return "T162"
    if "T165" in t or "TB4-a" in t or "TB8-b" in t:
        return "T165"
    if "L-CANDLE" in t:
        return "T166 (was BATCH-3's T163 claim)"
    if "L-WINDOW" in t:
        return "T164 (window and impulse zones; BATCH-3/8 meaning kept)"
    if "L-TB4b" in t:
        return "T167 (trend and momentum; was TB4-b)"
    if "L-REGIME" in t:
        return "T016 (regime ablation)"
    if r["family"] == "volume-wyckoff-vsa":
        if "T058" in t and rid == "VWV-E01":
            return "T058"
        return "T163 (VWV family ledger, sub-ledger %s)" % rid if r["verdict"] == "STRATEGY-LAB CANDIDATE" else "T163 (feature/method of the VWV family)"
    for tid in ("T162", "T069", "T110", "T046", "T029", "T083", "T031", "T032", "T040", "T058", "T068", "T016", "T006", "T081", "T113"):
        if tid in t:
            return tid
    if "TB8-a" in t:
        return "FEAT-SS (detector library, features only, no trials)"
    return "none (method, feature or guard)"

LEDGER_OVERRIDE = {
    "SS-09": "T083 (levels; sweep arms in T029)", "SS-10": "T031 (execution grid; bounce test in T083)",
    "SS-05": "T165 (filter trials)", "SS-08": "applies to T162 and T165 (no trials of its own)",
    "CIQ-VAL-03": "defines the ledgers (no trials of its own)", "CIQ-OSC-00": "T069 (clause 2 only)",
    "CIQ-VOL-01": "T162 (Keltner arm) and T110 (Bollinger fade, squeeze)", "RX-04": "the parent's ledger (T162c in T162)",
    "SS-53": "each consumer's ledger", "SS-20": "T165 (target module; shared with T163)",
}
for rid, r in rules.items():
    r["ledger"]["proposed_triage"] = LEDGER_OVERRIDE.get(rid) or proposed_ledger(rid, r)

# -------------------------------------------------------------- Lab order
WAVES = collections.OrderedDict([
    (1, ("Baselines and comparators (Tier 1, run first; every later rule must beat them)",
         ["SS-17", "CIQ-MOM-01", "CIQ-MOM-02", "CIQ-MA-01"])),
    (2, ("Regime and context gate ablation (one trend state chosen, T016)",
         ["CIQ-REG-02", "VWV-G01"])),
    (3, ("Primary pre-registered tests with frozen specs and the largest samples",
         ["SS-29", "SS-27", "SS-23", "SS-40", "SS-45", "VWV-Y01", "VWV-T01", "VWV-T02", "VWV-S01", "VWV-S02", "VWV-B01",
          "VWV-V03", "VWV-V02", "VWV-V04", "VWV-V05", "CIQ-CND-14", "CIQ-CND-17", "CIQ-CND-15", "CIQ-CND-13", "CIQ-CND-12"])),
    (4, ("Second tier: VSA wave A, trend variants, volatility and range rules",
         ["VWV-S03", "VWV-W02", "VWV-W03", "VWV-W01", "VWV-M03", "SS-18", "SS-21", "SS-26", "CIQ-VOL-01", "CIQ-VOL-02", "SS-24", "SS-53"])),
    (5, ("Third tier: Tier B chart patterns, climaxes and Tier B candles",
         ["SS-25", "SS-28", "SS-30", "SS-31", "SS-32", "SS-33", "SS-34", "SS-35", "SS-36", "SS-41", "SS-44", "SS-46", "SS-47",
          "SS-49", "SS-50", "SS-12", "VWV-W04", "VWV-C02", "VWV-W06", "VWV-C01", "VWV-S07", "VWV-S05", "VWV-S06", "VWV-W05",
          "CIQ-CND-16", "CIQ-CND-18", "CIQ-CND-19", "CIQ-CND-20", "CIQ-CND-21", "CIQ-CND-24", "CIQ-CND-02"])),
    (6, ("Tier C and Tier 3: levels, lines, oscillators, Wyckoff structure entries and context",
         ["SS-09", "SS-13", "SS-14", "SS-15", "SS-19", "SS-39", "SS-42", "SS-43", "SS-48", "VWV-L01", "VWV-L02", "VWV-Y02",
          "VWV-Y03", "VWV-S04", "VWV-V07", "VWV-G02", "VWV-Y05", "VWV-Y04", "VWV-X01", "CIQ-OSC-01", "CIQ-OSC-02",
          "CIQ-OSC-03", "CIQ-OSC-04", "CIQ-EXIT-01", "CIQ-CYC-01", "CIQ-CND-22", "CIQ-CND-23", "CIQ-CND-25", "CIQ-CND-26"])),
    (7, ("Research, templates and add-ons (only after a parent rule passes)",
         ["SS-20", "VWV-G04", "VWV-T03", "VWV-T04", "VWV-Y06", "VWV-Y07", "VWV-V01", "VWV-V06", "CIQ-QNT-01"])),
    (8, ("Recorded-data tests after 6-12 months of our own OI, long/short-ratio and liquidation tapes (shadow first)",
         ["DRV-03", "DRV-04", "DRV-05"])),
    (9, ("Blocked until a verified formula exists", ["DRV-06"])),
])
lab_ids = [rid for rid, r in rules.items() if r["verdict"] == "STRATEGY-LAB CANDIDATE"]
waved = [x for _, (_, ids) in WAVES.items() for x in ids]
missing = sorted(set(lab_ids) - set(waved)); extra = sorted(set(waved) - set(lab_ids))
dups = [x for x, n in collections.Counter(waved).items() if n > 1]
assert not missing and not extra and not dups, (missing, extra, dups)
seq = 0
for w, (title, ids) in WAVES.items():
    for x in ids:
        seq += 1
        rules[x]["lab"] = {"wave": w, "seq": seq}
for rid, r in rules.items():
    r.setdefault("lab", None)

# arm counts
for r in rules.values():
    st = lambda a: (a.get("status") or "").lower()
    r["arm_count"] = sum(1 for a in r["arms"] if not st(a).startswith(("rejected", "superseded")))
    r["arms_total"] = len(r["arms"])

# --------------------------------------------------------------- conflicts
CONFLICTS = [
    {"id": "E1", "topic": "Ledger numbers T163/T164 claimed twice", "from": ["SS C1", "VWV U1", "CIQ unresolved 1"],
     "status": "RESOLVED BY EDITOR (proposal; TRIAGE.md not edited)",
     "resolution": "T162 Donchian/Turtle (BATCH-1, unchanged). T163 = the merged VWV family ledger (BATCH-7's Wyckoff T163 extended with BATCH-2/6's VSA T164 and BATCH-5's TW5-a..e). T164 = window and impulse-zone proxies (BATCH-3 and BATCH-8 meaning kept). T165 = chart patterns (= TB4-a = TB8-b, unchanged). T166 = candles (was BATCH-3's T163 claim). T167 = trend and momentum baselines (was TB4-b). TB8-a stays a feature library with no trials (FEAT-SS). T058 stays effort versus result. The lead must record these in TRIAGE.md."},
    {"id": "E2", "topic": "One ledger for consolidation breakouts (T162 or T165)", "from": ["SS C2"],
     "status": "RESOLVED BY EDITOR",
     "resolution": "Each trial is counted once: rectangle breakout SS-23 and flags SS-45 in T165 with a paired T162 comparator; Zweig SS-18, P&F SS-19, the pullback overlay SS-21 and the Keltner arm (CIQ-VOL-01) in T162. DSR and PBO for every breakout-type rule are computed over the union T162 + T165, which is as conservative as counting twice without double rows."},
    {"id": "E3", "topic": "Entries before a pattern completes", "from": ["SS C3"],
     "status": "DEFAULT TAKEN (conservative; the user may reverse it)",
     "resolution": "No trigger on a forming pattern (M2-55, B8P04-017, W7P2-05). Early entries exist only as pre-registered Lab arms that have their own level trigger (B4-R17 V3 probe, Bulkowski early-entry arms). B4-R43 tranche A (0.25 size inside the pattern on compression alone, no level trigger) is dropped to a counterfactual log, never traded. Needed before the plan validator is written."},
    {"id": "E4", "topic": "One trend state (at least 12 definitions)", "from": ["SS C4", "VWV U2", "CIQ unresolved 2"],
     "status": "RESOLVED (owner and field) / LAB DECIDES (which state)",
     "resolution": "Canonical owner CIQ-REG-03 (absorbs SS-02 as arm A4 `structure_state`). One production state per (symbol, timeframe) is chosen by the T016 / CIQ-REG-02 ablation in Lab wave 2; until then VWV-G01 keeps VSA MT as its default and every family reports with-trend splits under the same frozen state."},
    {"id": "E5", "topic": "TSMOM comparator spec", "from": ["SS C5"],
     "status": "RESOLVED BY EDITOR",
     "resolution": "COMP-TSMOM keeps CIQ-MOM-01's two frozen arms (volatility-scaled sign(r_28d) and the sign of the 20- and 60-bar return) and adds the B4-R32 ensemble 14/28/56/112 as a third reported arm; a candidate must beat all of them (strictest union)."},
    {"id": "E6", "topic": "Cross-family duplicates", "from": ["SS C13", "VWV U5"],
     "status": "RESOLVED BY EDITOR",
     "resolution": "Aliases: CIQ-TRD-01 and CIQ-TRD-02 -> SS-17; CIQ-TRD-03 -> SS-18; SS-52 -> CIQ-IND-02; SS-02 -> CIQ-REG-03; SS-51 -> CIQ-CND-08 (REJECT as signals, data check and count-only registry kept as adopted parts); VWV-P03 -> SS-22 and VWV-Y08 -> SS-20 (already retired by VWV). Validation rules stay layered: CIQ-VAL-01..12 are general; SS-08, VWV-M02 and CIQ-CND-07 are family addenda. Every split card has one primary home in card_map."},
    {"id": "E7", "topic": "Cards moved to families that were never consolidated", "from": ["SS B1"],
     "status": "RESOLVED BY EDITOR",
     "resolution": "The editor wrote risk-execution RX-01..RX-10 and derivatives-positioning DRV-01..DRV-07 from the cards; cross-asset cards went to CIQ-REG-05 (their recorded home T007/T032); BUC-40 to CIQ-VAL-06; ratia-23 is listed as not a rule (infrastructure)."},
    {"id": "E8", "topic": "Walk-forward windows and the shared final holdout", "from": ["CIQ unresolved 3", "CIQ unresolved 4", "VWV-M02"],
     "status": "DEFAULT TAKEN (needs the GOVERN owner's sign-off)",
     "resolution": "One fixed final holdout from 2025-10-01 to the end of data for every family, walk-forward 12 months train / 3 months test. Because the holdout contains 2025-10-10, that crash replay runs only at holdout time for every family."},
    {"id": "E9", "topic": "Minimum PAPER length", "from": ["CIQ unresolved 5"], "status": "RESOLVED (governing rule)",
     "resolution": "LR 8.3 / M§77 governs; no batch value may shorten it."},
    {"id": "E10", "topic": "Price-to-moving-average comparator lookback", "from": ["CIQ unresolved 6"],
     "status": "DEFAULT TAKEN", "resolution": "n = 20 daily bars with arms 50/100/200, frozen before the first Stage-2 pattern run."},
    {"id": "E11", "topic": "Close location on a zero-range bar", "from": ["CIQ unresolved 7"], "status": "RESOLVED",
     "resolution": "VWV-P01 rule canon-wide: ZERO_RANGE gives NULL and any detector window holding it returns NULL (NO_TRADE); 0.5 only for displayed features, labelled IMPUTED."},
    {"id": "E12", "topic": "Relative-volume baseline and other VWV sign-offs", "from": ["CIQ unresolved 8", "VWV R1, R3, R4"],
     "status": "DEFAULT TAKEN (needs sign-off)",
     "resolution": "R1: 30-bar mean with a 12-week hour-of-week factor is canonical (others are arms). R3: W5-P01 (VWV-P02) is the wave-volume builder, ATR zigzag a variant. R4: ANOMALY volume bars block live trading until a REST/aggTrade cross-check confirms the print (M§55 intact)."},
    {"id": "E13", "topic": "Grammar additions need a human-approved release", "from": ["SS C6-C12 note", "VWV conventions", "CIQ-TRD-01 open issue"],
     "status": "OPEN (user/human approval)",
     "resolution": "BREAK_UP/BREAK_DOWN, FAILED_BREAK, channel_exit, vsa_event, sig_bar, rom, test_bar and the VWV-Y01 state predicates are proposed LR 6.1 grammar primitives; no plan may use them until a human-approved release."},
    {"id": "E14", "topic": "Proposed MARKET_INTELLIGENCE detector changes", "from": ["VWV U3"], "status": "OPEN (MI owner; product doc not edited)",
     "resolution": "sweep_rev volume as a classifier, wick penetration with close confirmation, a BREAKOUT_TRAP label and a forward-safe DEMAND/SUPPLY zone tag in MI-F02."},
    {"id": "E15", "topic": "Book contradictions left to data", "from": ["VWV U4, D1-D13"], "status": "LAB DECIDES",
     "resolution": "Each contradiction (stopping-volume context, low-volume breakouts, climax without volume, secondary-test undercut, test close location, spring volume, up-thrust close, close-location rules, falling range volume, projection targets, effort-versus-result sign, Villahermosa's internal contradictions, background window) is a pre-registered pair of counted arms; never settled by fitting."},
]

# ---------------------------------------------------------------- counts
by_fam = collections.OrderedDict()
for r in rules.values():
    by_fam.setdefault(r["family"], collections.Counter())[r["verdict"]] += 1
verd = collections.Counter(r["verdict"] for r in rules.values())
card_map = collections.OrderedDict()
for cid, (b, c) in cards.items():
    also = sorted({rid for rid, s in cites.get(cid, []) if rid != home.get(cid)}, key=lambda x: order[x])
    card_map[cid] = {"batch": b, "title": c["title"], "batch_verdict": c["verdict"],
                     "home": home.get(cid), "also_cited_in": also,
                     "moved_by": MOVED.get(cid, []),
                     **({"not_rule_reason": NOT_RULES[cid]} if cid in NOT_RULES else {})}
items = collections.defaultdict(list)
for rid, r in rules.items():
    for s in r["sources"]:
        if s["id"] not in cards:
            items[s["id"]].append(rid)
for a, ar in absorbed.items():
    pass
mapped_by_batch = collections.Counter(cards[c][0] for c, v in card_map.items() if v["home"])
lab_by_grade = collections.Counter(rules[x]["evidence_quality"]["grade"] for x in lab_ids)

counts = {
    "cards_total": len(cards),
    "cards_by_batch": dict(sorted(collections.Counter(b for b, _ in cards.values()).items())),
    "cards_mapped_to_a_rule": sum(1 for v in card_map.values() if v["home"]),
    "cards_mapped_by_batch": dict(sorted(mapped_by_batch.items())),
    "cards_not_a_rule": sum(1 for v in card_map.values() if v.get("not_rule_reason")),
    "cards_cited_by_more_than_one_rule": sum(1 for v in card_map.values() if v["also_cited_in"]),
    "item_rows_and_protocol_sections_cited": len(items),
    "canonical_rules": len(rules),
    "canonical_rules_by_verdict": dict(verd),
    "canonical_rules_by_family": {f: {"total": sum(c.values()), **dict(c)} for f, c in by_fam.items()},
    "aliases_absorbed": len(ALIAS),
    "in_use_now_as_measurements_filters_guards": verd["ADOPT"] + verd["ALREADY PLANNED"],
    "strategy_lab_candidates": verd["STRATEGY-LAB CANDIDATE"],
    "strategy_lab_candidates_by_evidence": dict(lab_by_grade),
    "counted_arms_total": sum(r["arm_count"] for r in rules.values()),
    "counted_arms_in_lab_candidates": sum(rules[x]["arm_count"] for x in lab_ids),
    "conflicts": {"total": len(CONFLICTS), "by_status": dict(collections.Counter(c["status"].split(" (")[0] for c in CONFLICTS))},
    "merge_inputs": {"swing-structure": len(ss["canonical_rules"]), "volume-wyckoff-vsa": len(vw["canonical_rules"]),
                     "candles-indicators-quant": len(cq["canonical_rules"]), "editor RX": len(NEW_FAMILIES["risk-execution"]),
                     "editor DRV": len(NEW_FAMILIES["derivatives-positioning"])},
}

shared = {
    "cost_model": vw["cost_model"],
    "costs_must_clear": "net expectancy > 0 R at the OOS 90% lower bound after CM-1 (about 12 bps round trip on BTC, about 35 bps on the median pair at 10k notional) plus funding; a timeframe whose median cost exceeds 0.15 R for a liquidity tier is dropped for that tier",
    "fills": ss["shared_frame"]["FILLS"],
    "gate": ss["shared_frame"]["GATE_STD"],
    "risk": ss["shared_frame"]["RISK_STD"],
    "comparators": {
        "COMP-STD (CIQ-VAL-02)": rules["CIQ-VAL-02"]["definition"]["rule"],
        "pattern comparators (SS)": ss["shared_frame"]["STD_PATTERN_COMPARATORS"],
        "volume twins and placebos (VWV)": vw["comparator_definitions"],
        "COMP-TSMOM (E5)": "volatility-scaled sign(r_28d); sign of the 20- and 60-bar return; B4-R32 ensemble 14/28/56/112 daily bars; a candidate must beat each",
        "COMP-PMA (E10)": "price above/below its 20-day SMA (arms 50/100/200)",
    },
    "conventions": vw["shared_conventions"],
    "safety": "No canonical rule raises risk, size or leverage or touches a user-owned limit; every adding or averaging-down specification in the sources is a rejected arm or a Risk Engine negative test (RX-03); adds only to winners within the original budget (RX-04); nothing trades before backtest, OOS, crash replay, final holdout and PAPER (LAB_to_PAPER, M§77).",
}

design_status = {
    "recorded_in_product_design": False,
    "what_the_design_already_has": [
        ".cache/brain-design/PLAN.md AMENDMENT 2: the knowledge library loads the raw cards-batch-<n>.json files (not this canon)",
        "docs/spec/readme-answers.md row 'The bot learns from documents he gives' (the library idea and verdict classes)",
        ".cache/p10-design/PLAN.md C-11: the raw card count (538)",
        ".cache/p12-design/PLAN.md and .cache/learning-design/PLAN.md: T162 Donchian as the first golden family / Tier 1 hypothesis",
    ],
    "not_yet_recorded": [
        "canon.json / CANON.md as the source the brains, the Strategy Lab and the Phase 10-11 rule plans read",
        "the ledger numbers T163-T167 (TRIAGE.md stops at T161)",
        "the Strategy Lab order (waves 1-9) and the open decisions E3, E8, E12, E13, E14",
    ],
    "needed": "an amendment by the lead to brain PLAN AMENDMENT 2 (load canon.json; cite canonical ids), the P10 and P12 plans (rule plans and Lab order), and TRIAGE.md (T162-T167). Nothing in src, tests, config, docs or TRIAGE was edited by this merge.",
}

canon = {
    "meta": {
        "title": "Canonical rule set of the knowledge library (batches 1-8)",
        "written": "2026-10-15", "editor": "knowledge merge, editor role",
        "inputs": ["merge/swing-structure.json", "merge/volume-wyckoff-vsa.json", "merge/candles-indicators-quant.json",
                   "cards-batch-1.json .. cards-batch-8.json", "editor/rx_drv.py (RX and DRV written from the cards)"],
        "id_scheme": "Family-prefixed ids are kept for traceability: SS swing-structure, VWV volume-wyckoff-vsa, CIQ candles-indicators-quant, RX risk-execution, DRV derivatives-positioning. Absorbed duplicates live on as aliases.",
        "verdicts": ["ADOPT", "ALREADY PLANNED", "STRATEGY-LAB CANDIDATE", "KNOWLEDGE ONLY", "REJECT"],
        "scratch": "C:/Users/NSDAA/CRYPTO/.cache/knowledge/merge/editor/",
    },
    "design_status": design_status,
    "counts": counts,
    "shared": shared,
    "ledgers_proposed": {
        "T162": "Donchian/Turtle trend breakout (SS-17), with Zweig SS-18, P&F SS-19, pullback overlay SS-21, Keltner arm of CIQ-VOL-01",
        "T163": "VWV family (Wyckoff + VSA), one sub-ledger per VWV rule; T058 stays effort versus result",
        "T164": "window and impulse-zone proxies (CIQ-CND-25)",
        "T165": "chart patterns (SS-12..SS-50 pattern rules; rectangles and flags with a paired T162 comparator)",
        "T166": "candlestick patterns (CIQ-CND-*)",
        "T167": "trend and momentum baselines (CIQ-MOM-01, CIQ-MOM-02, CIQ-MA-01, CIQ-OSC-04)",
        "existing": "T006, T007, T008, T011, T016, T017, T024, T029, T031, T032, T040, T046, T058, T068, T069, T083, T110 as named in each rule",
        "status": "proposal; TRIAGE.md is not edited by this merge",
    },
    "lab_order": [{"wave": w, "title": t, "rules": ids} for w, (t, ids) in WAVES.items()],
    "lab_order_notes": [
        "Before wave 1: freeze the measurements and the harness (CIQ-VAL-01..09, SS-01, SS-03, SS-04, SS-08, SS-22, VWV-P01, VWV-P02, VWV-P04, VWV-M01, VWV-M02, CIQ-CND-00, CIQ-IND-00, CIQ-REG-01, CIQ-REG-03, DRV-01, DRV-07) with defaults only.",
        "Already-planned rules with their own Lab rows run inside their existing ledgers: VWV-E01 in T058 (wave 4), SS-10 bounce test, SS-11 trap flags, SS-54 levels revisit.",
        "Within a wave the listed order is the run order; Stage 1 (descriptive replication) precedes Stage 2 (tradable backtest) for every chart pattern.",
        "SS-17's T162c add arm runs only after a T162 variant passes LAB_to_PAPER (RX-04).",
    ],
    "conflicts": CONFLICTS,
    "conflicts_source_registers": {"swing-structure": ss["conflicts"], "volume-wyckoff-vsa": vw["conflicts"],
                                   "candles-indicators-quant": cq["conflicts"]},
    "aliases": dict(ALIAS, **{"VWV-P03": "SS-22", "VWV-Y08": "SS-20"}),
    "rules": list(rules.values()),
    "not_rules": [{"id": c, "batch": cards[c][0], "title": cards[c][1]["title"], "reason": r} for c, r in NOT_RULES.items()],
    "card_map": card_map,
    "item_rows_cited": dict(sorted(items.items())),
}
json.dump(canon, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", OUT, os.path.getsize(OUT), "bytes")
print(json.dumps(counts, ensure_ascii=False, indent=1))
