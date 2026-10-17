"""Render CANON.md from canon.json."""
import json, collections
K = "C:/Users/NSDAA/CRYPTO/.cache/knowledge/"
c = json.load(open(K + "canon.json", encoding="utf-8"))
rules = c["rules"]
by = {r["canonical_id"]: r for r in rules}
n = c["counts"]
V = n["canonical_rules_by_verdict"]
SHORT = {"ADOPT": "ADOPT", "ALREADY PLANNED": "PLANNED", "STRATEGY-LAB CANDIDATE": "LAB", "KNOWLEDGE ONLY": "KNOW", "REJECT": "REJECT"}
FAM_TITLE = collections.OrderedDict([
    ("swing-structure", "Swing structure, levels, lines, breakouts and chart patterns (SS)"),
    ("volume-wyckoff-vsa", "Volume, Wyckoff and VSA (VWV)"),
    ("candles-indicators-quant", "Candles, indicators, regime and validation (CIQ)"),
    ("risk-execution", "Risk and execution guards (RX, written by the editor from the cards)"),
    ("derivatives-positioning", "Open interest, funding, flow and positioning (DRV, written by the editor from the cards)"),
])

def esc(s):
    return str(s).replace("|", "/").replace("\n", " ")

def prim(r):
    ids = [s["id"] for s in r["sources"] if s.get("primary_home")]
    other = len({s["id"] for s in r["sources"]}) - len(ids)
    t = ", ".join(ids) if ids else "(parts only)"
    return t + (" +%d cited" % other if other else "")

L = []
w = L.append
w("# Canonical rule set of the knowledge library (batches 1-8)")
w("")
w("Written 2026-10-15 by the editor of the knowledge merge. Data: `canon.json` (same folder). Scratch scripts: `merge/editor/`.")
w("")
w("## Overview")
w("")
w("- **What it is.** One canonical rule per signal or method across the eight batches (Ratia, Chan excerpt, Bucek; Holmes; Nison; Murphy; Weis; Williams; Villahermosa; Bulkowski). It feeds three consumers: the Strategy Lab, the brains' knowledge cards and the Phase 10-11 rule plans.")
w("- **Inputs.** The three family consolidations (swing-structure 54 rules, volume-wyckoff-vsa 54, candles-indicators-quant 71) and the eight card files. Cards that those consolidations had moved to families with no consolidation on disk were written up by the editor as risk-execution RX-01..RX-10 and derivatives-positioning DRV-01..DRV-07.")
w("- **Result.** %d canonical rules with unique ids: ADOPT %d, ALREADY PLANNED %d, STRATEGY-LAB CANDIDATE %d, KNOWLEDGE ONLY %d, REJECT %d. Six cross-family duplicates were merged into one id each and kept as aliases (table below)."
  % (n["canonical_rules"], V.get("ADOPT", 0), V.get("ALREADY PLANNED", 0), V.get("STRATEGY-LAB CANDIDATE", 0), V.get("KNOWLEDGE ONLY", 0), V.get("REJECT", 0)))
w("- **Coverage, checked by script** (`merge/editor/check_canon.py`, 0 errors). All %d cards are accounted for: %d map to exactly one home rule and %d is listed as not a rule, with its reason. By batch: %s. %d cards are also cited by a second rule, for example a card split across two rules; the home is still single. %d book item rows and protocol sections are cited with pages."
  % (n["cards_total"], n["cards_mapped_to_a_rule"], n["cards_not_a_rule"],
     ", ".join("B%s %s" % kv for kv in n["cards_mapped_by_batch"].items()), n["cards_cited_by_more_than_one_rule"], n["item_rows_and_protocol_sections_cited"]))
w("- **Every rule keeps:** the canonical id and family; an exact definition with inputs, units, the rule and a look-ahead guard (the VWV rules take their inputs, units and guard from the family conventions, now written into each rule); every source with batch, id, pages, batch verdict and role, with the home flag; named author settings as counted arms of one ledger (%d counted arms, %d of them in Lab candidates); the final verdict with the reason where batches disagreed; the evidence grade; the comparators it must beat; the costs it must clear; the risk guard and the brain-card wording."
  % (n["counted_arms_total"], n["counted_arms_in_lab_candidates"]))
w("- **Costs to clear (CM-1).** About 12 bps per round trip on BTC and about 35 bps on the median pair at 10k notional, plus funding. A rule passes only when the out-of-sample 90% lower bound of net expectancy is above 0 R. A timeframe whose median cost exceeds 0.15 R for a liquidity tier is dropped for that tier.")
w("- **Comparators.** Cash; buy-and-hold and short-and-hold; matched random entries (at least 1,000 seeds); T162 Donchian with identical exits; COMP-TSMOM (sign of r_28d, the 20- and 60-bar return, the 14/28/56/112 ensemble); price versus its moving average. Each rule also has its own twins: a price-only twin for any volume condition, a shuffled-volume placebo, the ungated arm for any gate and a random veto for any veto.")
w("- **Safety.** No rule raises risk, size or leverage or touches a user-owned limit. Every martingale, grid, averaging-down or add-after-a-loss specification in the books is either a rejected arm or a Risk Engine negative test (RX-03). Adds go only to winners, within the original risk budget (RX-04).")
w("- **Design status: not recorded in the product design.** The design already has the raw card library (brain plan AMENDMENT 2 loads `cards-batch-<n>.json`), the readme row, the card count in the P10 plan, and T162 as the first golden family in the P12 and learning plans. It does not yet have `canon.json`, the ledger numbers T163-T167 (TRIAGE.md stops at T161) or the Lab order below. The lead must add those as amendments. This merge edited nothing in src, tests, config, docs or TRIAGE.")
w("")
w("## ملخص للمستخدم")
w("")
lab_grade = n["strategy_lab_candidates_by_evidence"]
arabic = [
    "- **الحصيلة:** صار البوت يعرف **%d طريقة** جُمعت من %d بطاقة في الكتب الثمانية. كل بطاقة رُبطت بقاعدة واحدة، إلا بطاقة واحدة تخص البنية التحتية وليست قاعدة." % (n["canonical_rules"], n["cards_total"]),
    "- **يستخدم من الآن %d طريقة** كقياسات وفلاتر وحمايات، ولا تفتح أي صفقة بنفسها:" % n["in_use_now_as_measurements_filters_guards"],
    "  - القمم والقيعان، والاختراق المؤكد بإغلاق الشمعة، وصندوق النطاق، ومقاييس الشمعة وحجم التداول وموجات Weis، وفحص صحة بيانات الحجم.",
    "  - حالة الاتجاه وقوته (ADX ونسبة الكفاءة)، واتساع السوق، والقوة النسبية مقابل BTC.",
    "  - الحمايات: وقف خسارة على المنصة لا يُوسَّع، وحجم الصفقة من مسافة الوقف، ومنع المضاعفة، واختبارات تمنع استعمال بيانات المستقبل.",
    "- **%d مرشحًا لمختبر الاستراتيجيات، بهذا الترتيب:**" % n["strategy_lab_candidates"],
    "  - 1) المقارنات الأساسية: اختراق Donchian (T162)، والزخم، والسعر مقابل متوسطه، وتقاطع المتوسطات. كل ما بعدها يجب أن يتفوق عليها. 2) اختيار تعريف واحد للاتجاه.",
    "  - 3) الأهم: الرأس والكتفان، والقمة والقاع المزدوجان، والمستطيل، والمثلثات، والأعلام؛ ومن Wyckoff: الـ Spring واختبار ما بعد الاختراق وتغيّر السلوك؛ وأهم الشموع: الابتلاع والنجمة والهارامي والمطرقة والشهاب.",
    "  - 4) إلى 7) بقية النماذج والمؤشرات والمستويات والخطوط. 8) قواعد الفائدة المفتوحة والتمويل بعد 6 إلى 12 شهرًا من تسجيلنا لبياناتها. 9) مؤشر موقوف حتى تتوفر معادلته الموثقة.",
    "- **المرفوض (%d):**" % V.get("REJECT", 0),
    "  - فيبوناتشي وإليوت وغان: ذاتية، ومع كثرة الخطوط والنسب يوافق بعضها دائمًا بعد الحدث. الدورات والمواسم والقمر: بلا دليل.",
    "  - الفجوات والجزر: لا توجد في سوق يعمل 24 ساعة، وظهور فجوة يعني خطأ في البيانات. ومعها ثلاثة بدائل لشموع لا تحدث حرفيًا عندنا، وادعاءات عن الشموع بلا دليل.",
    "  - ادعاءات الدقة في كتب VSA وWyckoff، وقراءة حجم Binance على أنه أموال \"ذكية\". والمضاعفة والشبكات وتعديل المتوسط عند الخسارة.",
    "- **بصراحة عن ضعف الأدلة:** من %d مرشحًا، %d أدلتها ضعيفة و%d متوسطة، ولا يوجد مرشح دليله قوي. أغلب طرق الرسم البياني مبنية على رسوم مختارة من أسواق الأسهم، بلا تكاليف ولا اختبار خارج العينة." % (n["strategy_lab_candidates"], lab_grade.get("weak", 0), lab_grade.get("moderate", 0)),
    "- نتوقع أن يفشل أغلبها بعد التكاليف (نحو 12 نقطة أساس على BTC و35 على الزوج المتوسط في الصفقة الكاملة)، وأمام Donchian والدخول العشوائي. لا يتداول البوت بشيء قبل أن ينجح في المختبر ثم في التداول الورقي.",
    "- **لا توجد قاعدة ترفع المخاطرة أو تمس حدودك.**",
    "- **هل سُجّل في التصميم؟ لا، ليس بعد.** التصميم يذكر مكتبة البطاقات الخام وT162 فقط. هذا الملف وأرقام T163 إلى T167 وترتيب المختبر تحتاج تعديلًا على الخطط وعلى TRIAGE.",
    "- **قرارات تنتظرك، وأخذتُ فيها الخيار المحافظ:** لا دخول قبل اكتمال النموذج (E3)؛ العينة النهائية للاختبار تبدأ من 2025-10-01 (E8)؛ الإضافات الجديدة على لغة الخطط تحتاج موافقة بشرية (E13).",
]
for line in arabic:
    w(line)
w("")
w("## Aliases (one id per signal)")
w("")
w("| Absorbed id | Canonical id | Note |")
w("|---|---|---|")
alias_note = {
    "CIQ-TRD-01": "T162 Donchian/Turtle, same rule in two families",
    "CIQ-TRD-02": "T162c adds to winners: an arm of T162 under RX-04",
    "CIQ-TRD-03": "Zweig/Davis percent reversal, identical",
    "SS-52": "session pivot points, both KNOWLEDGE ONLY",
    "SS-02": "swing-structure trend label becomes arm A4 `structure_state` of the one trend state",
    "SS-51": "gaps: REJECT as signals; the data check and count-only registry are kept as adopted parts",
    "VWV-P03": "frozen range (retired by VWV)", "VWV-Y08": "P&F counts (retired by VWV)",
}
for a, s in c["aliases"].items():
    w("| %s | %s | %s |" % (a, s, alias_note.get(a, "")))
w("")
w("## Canonical table by family")
w("")
w("Verdicts: ADOPT; PLANNED = ALREADY PLANNED; LAB = STRATEGY-LAB CANDIDATE; KNOW = KNOWLEDGE ONLY; REJECT. Wave = position in the Strategy Lab order. Sources = cards whose home is this rule (pages and every other citation are in canon.json).")
for fam, title in FAM_TITLE.items():
    fr = [r for r in rules if r["family"] == fam]
    cnt = collections.Counter(SHORT[r["verdict"]] for r in fr)
    w("")
    w("### %s: %d rules (%s)" % (title, len(fr), ", ".join("%s %d" % kv for kv in sorted(cnt.items()))))
    w("")
    w("| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |")
    w("|---|---|---|---|---|---|---|")
    for r in fr:
        wave = str(r["lab"]["wave"]) if r.get("lab") else ""
        name = r["name"] + ((" (aliases: " + ", ".join(r["aliases"]) + ")") if r.get("aliases") else "")
        w("| %s | %s | %s | %s | %s | %s | %s |" % (r["canonical_id"], esc(name), SHORT[r["verdict"]], r["evidence_quality"]["grade"],
                                                 esc(r["ledger"]["proposed_triage"]), wave, esc(prim(r))))
w("")
w("## Strategy Lab testing order")
w("")
for note in c["lab_order_notes"]:
    w("- " + note)
w("")
for wv in c["lab_order"]:
    w("**Wave %d: %s**" % (wv["wave"], wv["title"]))
    w("")
    for rid in wv["rules"]:
        r = by[rid]
        w("%d. %s: %s (%s evidence; %s)" % (r["lab"]["seq"], rid, esc(r["name"]), r["evidence_quality"]["grade"], esc(r["ledger"]["proposed_triage"])))
    w("")
w("## Conflicts and decisions")
w("")
w("| Id | Topic | Status | Resolution |")
w("|---|---|---|---|")
for k in c["conflicts"]:
    w("| %s | %s | %s | %s |" % (k["id"], esc(k["topic"]), esc(k["status"]), esc(k["resolution"])))
w("")
w("## Proposed ledger numbers (TRIAGE.md not edited)")
w("")
for k, v in c["ledgers_proposed"].items():
    w("- **%s:** %s" % (k, v))
w("")
w("## Not a rule")
w("")
for x in c["not_rules"]:
    w("- %s (batch %d, \"%s\"): %s" % (x["id"], x["batch"], x["title"], x["reason"]))
w("")
open(K + "CANON.md", "w", encoding="utf-8").write("\n".join(L))
print("CANON.md lines", len(L))
