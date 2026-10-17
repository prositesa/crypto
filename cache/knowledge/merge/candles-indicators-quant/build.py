"""Assemble, check and write candles-indicators-quant.json and .md (scratch builder)."""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import CARDS, RULES, USED, FAMILY, KDIR  # noqa: E402
import rules_val  # noqa: E402,F401
import rules_ind  # noqa: E402,F401
import rules_cnd  # noqa: E402,F401
from moved import MOVED  # noqa: E402
from conflicts import RESOLVED, UNRESOLVED  # noqa: E402

OUT = os.path.join(KDIR, "merge")

# ---------------------------------------------------------------- checks
ids = [r["canonical_id"] for r in RULES]
dup = [k for k, v in collections.Counter(ids).items() if v > 1]
assert not dup, dup
moved_ids = {m["id"] for m in MOVED}
assert len(moved_ids) == len(MOVED)

problems = []
for b in (1, 3, 4):
    for cid, (bb, c) in CARDS.items():
        if bb != b:
            continue
        if cid not in USED and cid not in moved_ids:
            problems.append(f"uncovered card {cid} (batch {b})")
for m in MOVED:
    cites = USED.get(m["id"], [])
    for r in RULES:
        for s in r["sources"]:
            if s["id"] == m["id"] and s["role"] in ("primary", "merged"):
                problems.append(f"moved card {m['id']} is a {s['role']} source of {r['canonical_id']}")
    if cites:
        m["still_cited_here_as_shared_reference_by"] = sorted(set(cites))
for r in RULES:
    if not any(s["role"] == "primary" for s in r["sources"]):
        problems.append(f"{r['canonical_id']} has no primary source")
if problems:
    print("\n".join(problems))
    raise SystemExit(1)

# ---------------------------------------------------------------- counts
by_verdict = collections.Counter(r["verdict"] for r in RULES)
by_sub = collections.Counter(r["subfamily"] for r in RULES)
cards_cited = sorted({s["id"] for r in RULES for s in r["sources"] if s["id"] in CARDS})
cards_by_batch = collections.Counter(CARDS[c][0] for c in cards_cited)
moved_by_family = collections.Counter(m["to_family"] for m in MOVED)
arms = sum(len(r["variants"]) for r in RULES)

doc = {
    "meta": {
        "family": FAMILY,
        "date": "2026-10-15",
        "scope": "Candlestick patterns (Nison), indicators and oscillators (Murphy), moving averages, momentum and mean "
                 "reversion, regime and volatility methods, the batch-1 quant methods (Chan front matter, Ratia, Bucek), and "
                 "the validation and testing rules every batch adopted.",
        "inputs": [f"BATCH-{i}.md" for i in range(1, 9)] + [f"cards-batch-{i}.json" for i in range(1, 9)] +
                  [".cache/techniques/TRIAGE.md"],
        "schema": {
            "canonical_id": "CIQ-<area>-<nn>; areas VAL validation, QNT quant method, KNW knowledge, IND indicator, TRD trend "
                            "breakout, MOM momentum, MA moving averages, VOL volatility, REG regime, CYC cycles, OSC "
                            "oscillators, EXIT exits, CND candles",
            "definition": "inputs, units, the code-evaluable rule and its look-ahead guard",
            "sources": "every batch id with pages (book printed pages unless stated), its batch verdict and role "
                       "(primary, merged, arm, rejected-arm, prior, negative-prior, stratum, shared-reference)",
            "ledger + variants": "named author settings as counted arms of one ledger; rejected arms are listed but never run "
                                 "as candidates",
            "verdict": "ADOPT | ALREADY PLANNED | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | REJECT, with verdict_reason "
                       "explaining any disagreement between batches",
            "comparators": "what the rule must beat; COMP-STD is defined in CIQ-VAL-02",
            "costs": "CM-1: about 12 bps BTC and about 35 bps median pair per round trip plus funding",
            "risk_guard": "nothing raises risk or touches a user-owned limit; no martingale or averaging down (M§26)",
        },
        "counts": {
            "canonical_rules": len(RULES),
            "by_verdict": dict(by_verdict),
            "by_subfamily": dict(by_sub),
            "named_variants": arms,
            "cards_cited": len(cards_cited),
            "cards_cited_by_batch": {str(k): v for k, v in sorted(cards_by_batch.items())},
            "moved_to_other_family": len(MOVED),
            "moved_by_family": dict(moved_by_family),
            "conflicts_resolved": len(RESOLVED),
            "conflicts_unresolved": len(UNRESOLVED),
        },
        "coverage_check": "Every card of batches 1, 3 and 4 is either a source of a canonical rule here or in "
                          "moved_to_other_family; batches 2 and 5-8 contribute only the cards cited here.",
        "notes": [
            "Read-only consolidation: no product file, TRIAGE row or batch file was edited; no git command; no download.",
            "No canonical rule raises risk or touches a user-owned limit; every adding or averaging-down specification "
            "found in the sources is a rejected arm or a moved risk card.",
            "The Chan source is front matter only; Chan's mean-reversion, momentum and Kelly chapters were never supplied.",
        ],
    },
    "canonical_rules": RULES,
    "moved_to_other_family": MOVED,
    "conflicts": {"resolved": RESOLVED, "unresolved": UNRESOLVED},
}

with open(os.path.join(OUT, "candles-indicators-quant.json"), "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=1)
    f.write("\n")

# ---------------------------------------------------------------- markdown
def src_ids(r, roles=None):
    out = []
    for s in r["sources"]:
        if roles and s["role"] not in roles:
            continue
        out.append(s["id"])
    return ", ".join(out)


SHORT = {"ADOPT": "ADOPT", "ALREADY PLANNED": "AP", "STRATEGY-LAB CANDIDATE": "LAB", "KNOWLEDGE ONLY": "KO",
         "REJECT": "REJECT"}
lines = []
A = lines.append
A("# Consolidated rules: candles, indicators and quant methods")
A("")
A(f"- **Date:** 2026-10-15. **Family:** `{FAMILY}`. Full records: `candles-indicators-quant.json` (same folder).")
A("- **Inputs:** BATCH-1 to BATCH-8 reports and card files, and TRIAGE.md. Read-only: nothing else was edited.")
A(f"- **Counts:** {len(RULES)} canonical rules ("
  + ", ".join(f"{k} {v}" for k, v in sorted(by_verdict.items())) + f"); {arms} named variants; "
  f"{len(cards_cited)} cards cited; {len(MOVED)} cards moved to other families; {len(RESOLVED)} conflicts resolved, "
  f"{len(UNRESOLVED)} unresolved.")
A("- **Costs every trading rule must clear (CM-1):** about 12 bps per round trip on BTC and about 35 bps on the median "
  "pair at 10k notional, plus funding. BATCH-3's 15 bps estimate is superseded.")
A("- **Comparators (COMP-STD, CIQ-VAL-02):** cash, buy-and-hold / short-and-hold at matched volatility, matched random "
  "entries, T162 Donchian, COMP-TSMOM (sign r_28d and 20/60-bar, beat both), COMP-PMA; plus the rule's own twins.")
A("- **Risk:** no rule raises risk or touches a user-owned limit; every adding or averaging-down spec is a rejected arm "
  "or a moved risk card (M§26).")
A("")
A("## Canonical rules")
A("")
A("| Id | Rule | Verdict | Evidence | Primary sources | Ledger |")
A("|---|---|---|---|---|---|")
for r in RULES:
    led = r["ledger"]
    if led.startswith(("Not a ledger", "None")):
        led = "none"
    elif led.startswith("Defines the ledgers"):
        led = "defines the ledgers"
    else:
        import re
        toks = list(dict.fromkeys(re.findall(r"L-[A-Za-z0-9]+", led.split(" (")[0])))
        led = " / ".join(toks) if toks else led.split(" (")[0].split(";")[0].rstrip(".")
    A(f"| {r['canonical_id']} | {r['title']} | {SHORT[r['verdict']]} | {r['evidence_quality']} | "
      f"{src_ids(r, ('primary',))} | {led} |")
A("")
A("## Moved to other families")
A("")
A("| Family | Cards |")
A("|---|---|")
grp = collections.defaultdict(list)
for m in MOVED:
    grp[m["to_family"]].append(m["id"])
for fam in sorted(grp):
    A(f"| {fam} | {', '.join(grp[fam])} |")
A("")
A("## Unresolved conflicts")
A("")
for i, u in enumerate(UNRESOLVED, 1):
    A(f"{i}. **{u['topic']}.** {u['positions']} Needs: {u['needs']}")
A("")
A("## Resolved conflicts (short)")
A("")
for c in RESOLVED:
    A(f"- **{c['topic']}:** {c['resolution']}")
A("")
A("## ملخص للمستخدم")
A("")
A(f"- جمعتُ قواعد الشموع اليابانية والمؤشرات والمتوسطات والزخم وحالة السوق وطرق الاختبار من الدفعات الثماني في {len(RULES)} "
  "قاعدة موحّدة، لكل إشارة قاعدة واحدة بتعريف رقمي لا ينظر إلى المستقبل، ومصادرها وصفحاتها في كل دفعة.")
A(f"- الأحكام: {by_verdict.get('ADOPT', 0)} معتمدة (قياسات وفحوص فقط)، {by_verdict.get('ALREADY PLANNED', 0)} مخطط لها، "
  f"{by_verdict.get('STRATEGY-LAB CANDIDATE', 0)} مرشحة للمختبر، {by_verdict.get('KNOWLEDGE ONLY', 0)} معرفة فقط، "
  f"{by_verdict.get('REJECT', 0)} مرفوضة.")
A("- كل قاعدة تداول يجب أن تتغلب على اختراق Donchian وقاعدة الزخم وقاعدة السعر مقابل المتوسط والدخول العشوائي، "
  "وأن تغطي التكاليف: نحو 12 نقطة أساس للصفقة الكاملة على BTC ونحو 35 على الزوج المتوسط، مع التمويل.")
A(f"- بقيت {len(UNRESOLVED)} تعارضات تحتاج قراراً من صاحب الوثائق أو نتيجة المختبر، أهمها: تعارض أرقام العائلات T163 وT164، "
  "وتعريف واحد لاتجاه السوق، وفترة الاختبار النهائية المشتركة.")
A("- لا شيء هنا يرفع المخاطرة أو يغيّر حدودك، ولا مضاعفة بعد الخسارة ولا إضافة إلى صفقة خاسرة.")
A("")

with open(os.path.join(OUT, "candles-indicators-quant.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(json.dumps(doc["meta"]["counts"], ensure_ascii=False, indent=1))
