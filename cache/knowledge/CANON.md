# Canonical rule set of the knowledge library (batches 1-8)

Written 2026-10-15 by the editor of the knowledge merge. Data: `canon.json` (same folder). Scratch scripts: `merge/editor/`.

## Overview

- **What it is.** One canonical rule per signal or method across the eight batches (Ratia, Chan excerpt, Bucek; Holmes; Nison; Murphy; Weis; Williams; Villahermosa; Bulkowski). It feeds three consumers: the Strategy Lab, the brains' knowledge cards and the Phase 10-11 rule plans.
- **Inputs.** The three family consolidations (swing-structure 54 rules, volume-wyckoff-vsa 54, candles-indicators-quant 71) and the eight card files. Cards that those consolidations had moved to families with no consolidation on disk were written up by the editor as risk-execution RX-01..RX-10 and derivatives-positioning DRV-01..DRV-07.
- **Result.** 190 canonical rules with unique ids: ADOPT 36, ALREADY PLANNED 24, STRATEGY-LAB CANDIDATE 111, KNOWLEDGE ONLY 9, REJECT 10. Six cross-family duplicates were merged into one id each and kept as aliases (table below).
- **Coverage, checked by script** (`merge/editor/check_canon.py`, 0 errors). All 538 cards are accounted for: 537 map to exactly one home rule and 1 is listed as not a rule, with its reason. By batch: B1 64, B2 50, B3 83, B4 86, B5 48, B6 58, B7 55, B8 93. 118 cards are also cited by a second rule, for example a card split across two rules; the home is still single. 57 book item rows and protocol sections are cited with pages.
- **Every rule keeps:** the canonical id and family; an exact definition with inputs, units, the rule and a look-ahead guard (the VWV rules take their inputs, units and guard from the family conventions, now written into each rule); every source with batch, id, pages, batch verdict and role, with the home flag; named author settings as counted arms of one ledger (512 counted arms, 352 of them in Lab candidates); the final verdict with the reason where batches disagreed; the evidence grade; the comparators it must beat; the costs it must clear; the risk guard and the brain-card wording.
- **Costs to clear (CM-1).** About 12 bps per round trip on BTC and about 35 bps on the median pair at 10k notional, plus funding. A rule passes only when the out-of-sample 90% lower bound of net expectancy is above 0 R. A timeframe whose median cost exceeds 0.15 R for a liquidity tier is dropped for that tier.
- **Comparators.** Cash; buy-and-hold and short-and-hold; matched random entries (at least 1,000 seeds); T162 Donchian with identical exits; COMP-TSMOM (sign of r_28d, the 20- and 60-bar return, the 14/28/56/112 ensemble); price versus its moving average. Each rule also has its own twins: a price-only twin for any volume condition, a shuffled-volume placebo, the ungated arm for any gate and a random veto for any veto.
- **Safety.** No rule raises risk, size or leverage or touches a user-owned limit. Every martingale, grid, averaging-down or add-after-a-loss specification in the books is either a rejected arm or a Risk Engine negative test (RX-03). Adds go only to winners, within the original risk budget (RX-04).
- **Design status: not recorded in the product design.** The design already has the raw card library (brain plan AMENDMENT 2 loads `cards-batch-<n>.json`), the readme row, the card count in the P10 plan, and T162 as the first golden family in the P12 and learning plans. It does not yet have `canon.json`, the ledger numbers T163-T167 (TRIAGE.md stops at T161) or the Lab order below. The lead must add those as amendments. This merge edited nothing in src, tests, config, docs or TRIAGE.

## ملخص للمستخدم

- **الحصيلة:** صار البوت يعرف **190 طريقة** جُمعت من 538 بطاقة في الكتب الثمانية. كل بطاقة رُبطت بقاعدة واحدة، إلا بطاقة واحدة تخص البنية التحتية وليست قاعدة.
- **يستخدم من الآن 60 طريقة** كقياسات وفلاتر وحمايات، ولا تفتح أي صفقة بنفسها:
  - القمم والقيعان، والاختراق المؤكد بإغلاق الشمعة، وصندوق النطاق، ومقاييس الشمعة وحجم التداول وموجات Weis، وفحص صحة بيانات الحجم.
  - حالة الاتجاه وقوته (ADX ونسبة الكفاءة)، واتساع السوق، والقوة النسبية مقابل BTC.
  - الحمايات: وقف خسارة على المنصة لا يُوسَّع، وحجم الصفقة من مسافة الوقف، ومنع المضاعفة، واختبارات تمنع استعمال بيانات المستقبل.
- **111 مرشحًا لمختبر الاستراتيجيات، بهذا الترتيب:**
  - 1) المقارنات الأساسية: اختراق Donchian (T162)، والزخم، والسعر مقابل متوسطه، وتقاطع المتوسطات. كل ما بعدها يجب أن يتفوق عليها. 2) اختيار تعريف واحد للاتجاه.
  - 3) الأهم: الرأس والكتفان، والقمة والقاع المزدوجان، والمستطيل، والمثلثات، والأعلام؛ ومن Wyckoff: الـ Spring واختبار ما بعد الاختراق وتغيّر السلوك؛ وأهم الشموع: الابتلاع والنجمة والهارامي والمطرقة والشهاب.
  - 4) إلى 7) بقية النماذج والمؤشرات والمستويات والخطوط. 8) قواعد الفائدة المفتوحة والتمويل بعد 6 إلى 12 شهرًا من تسجيلنا لبياناتها. 9) مؤشر موقوف حتى تتوفر معادلته الموثقة.
- **المرفوض (10):**
  - فيبوناتشي وإليوت وغان: ذاتية، ومع كثرة الخطوط والنسب يوافق بعضها دائمًا بعد الحدث. الدورات والمواسم والقمر: بلا دليل.
  - الفجوات والجزر: لا توجد في سوق يعمل 24 ساعة، وظهور فجوة يعني خطأ في البيانات. ومعها ثلاثة بدائل لشموع لا تحدث حرفيًا عندنا، وادعاءات عن الشموع بلا دليل.
  - ادعاءات الدقة في كتب VSA وWyckoff، وقراءة حجم Binance على أنه أموال "ذكية". والمضاعفة والشبكات وتعديل المتوسط عند الخسارة.
- **بصراحة عن ضعف الأدلة:** من 111 مرشحًا، 100 أدلتها ضعيفة و11 متوسطة، ولا يوجد مرشح دليله قوي. أغلب طرق الرسم البياني مبنية على رسوم مختارة من أسواق الأسهم، بلا تكاليف ولا اختبار خارج العينة.
- نتوقع أن يفشل أغلبها بعد التكاليف (نحو 12 نقطة أساس على BTC و35 على الزوج المتوسط في الصفقة الكاملة)، وأمام Donchian والدخول العشوائي. لا يتداول البوت بشيء قبل أن ينجح في المختبر ثم في التداول الورقي.
- **لا توجد قاعدة ترفع المخاطرة أو تمس حدودك.**
- **هل سُجّل في التصميم؟ لا، ليس بعد.** التصميم يذكر مكتبة البطاقات الخام وT162 فقط. هذا الملف وأرقام T163 إلى T167 وترتيب المختبر تحتاج تعديلًا على الخطط وعلى TRIAGE.
- **قرارات تنتظرك، وأخذتُ فيها الخيار المحافظ:** لا دخول قبل اكتمال النموذج (E3)؛ العينة النهائية للاختبار تبدأ من 2025-10-01 (E8)؛ الإضافات الجديدة على لغة الخطط تحتاج موافقة بشرية (E13).

## Aliases (one id per signal)

| Absorbed id | Canonical id | Note |
|---|---|---|
| CIQ-TRD-01 | SS-17 | T162 Donchian/Turtle, same rule in two families |
| CIQ-TRD-02 | SS-17 | T162c adds to winners: an arm of T162 under RX-04 |
| CIQ-TRD-03 | SS-18 | Zweig/Davis percent reversal, identical |
| SS-52 | CIQ-IND-02 | session pivot points, both KNOWLEDGE ONLY |
| SS-02 | CIQ-REG-03 | swing-structure trend label becomes arm A4 `structure_state` of the one trend state |
| SS-51 | CIQ-CND-08 | gaps: REJECT as signals; the data check and count-only registry are kept as adopted parts |
| VWV-P03 | SS-22 | frozen range (retired by VWV) |
| VWV-Y08 | SS-20 | P&F counts (retired by VWV) |

## Canonical table by family

Verdicts: ADOPT; PLANNED = ALREADY PLANNED; LAB = STRATEGY-LAB CANDIDATE; KNOW = KNOWLEDGE ONLY; REJECT. Wave = position in the Strategy Lab order. Sources = cards whose home is this rule (pages and every other citation are in canon.json).

### Swing structure, levels, lines, breakouts and chart patterns (SS): 51 rules (ADOPT 8, KNOW 2, LAB 37, PLANNED 3, REJECT 1)

| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |
|---|---|---|---|---|---|---|
| SS-01 | Causal swing-pivot engine (zigzag, fractal, percent-reversal, close-wave) | ADOPT | strong | FEAT-SS (detector library, features only, no trials) |  | B4-R01, WYK-F01, B8-R01, B8-P03-74 +2 cited |
| SS-03 | Close-confirmed breakout convention and break states (test, break, failed, premature, busted) | ADOPT | strong | FEAT-SS (detector library, features only, no trials) |  | B4-R02, B8-R03, NIS-C05, NIS-X03, W5P1-14, W5P2-36, M2-55, B8P04-017, B8-P03-83, W7P2-05 |
| SS-04 | Structure-object discipline and detector output contract | ADOPT | strong | FEAT-SS (detector library, features only, no trials) |  | W5P1-09, M4-064, M2-36, B8-R02, MUR3-048 +2 cited |
| SS-05 | Pattern context features (prior trend, size, volume shape, yearly position, NearOpp, Apex%, regime, structure context) | ADOPT | moderate | T165 (filter trials) |  | B8-R05, B8-R54, B8-R08, B8-P12-13, B8-P11-75, B8-P07-062 +1 cited |
| SS-06 | Pattern overlap, conflict resolver and attribution order | ADOPT | moderate | FEAT-SS (detector library, features only, no trials) |  | B8-R57 +1 cited |
| SS-07 | Structure-trade exit and risk template (structural stop, exit-only targets, feasibility gate, time exit) | ADOPT | moderate | FEAT-SS (detector library, features only, no trials) |  | B8-R06, M2-75, B8P02-29, B8-P03-88, B8P08-53, W6P2-48 +2 cited |
| SS-08 | Structure-family Lab harness addendum (RAW/VOL, day counts, Stage 1 replication, acceptance checklist, testing order) | ADOPT | strong | applies to T162 and T165 (no trials of its own) |  | B8-R00, B8-R56, B8-R55, B8-R04, B8-P12-15, B8-P01-007, B8P02-22, B8-P01-058, B8-LIT-01, B8-P12-01 +3 cited |
| SS-09 | Point-in-time level registry (support/resistance memory) and convergence count | LAB | moderate | T083 (levels; sweep arms in T029) | 6 | B4-R09, W5-R17, WYK-F07, NIS-C08, W6-F07, B8-P09-68 +1 cited |
| SS-10 | Round-number grid and distance-to-round-number feature | PLANNED | moderate | T031 (execution grid; bounce test in T083) |  | B4-R10, NIS-X10, B8P08-32, W5P3-11 +1 cited |
| SS-11 | Trap flags: false breakout and stop run (detect and avoid only) | PLANNED | moderate | T029 |  | B4-R08, NIS-X02, NIS-D08 +1 cited |
| SS-12 | Role-reversal retest and throwback re-entry (price-only) | LAB | weak | T165 | 5 | NIS-X01 +3 cited |
| SS-13 | Causal trend lines (construction, validity, bounce, break-exit, fan, acceleration) | LAB | weak | T165 | 6 | B4-R11, NIS-X04, W5-R16, W6A-045, W6-F06 +3 cited |
| SS-14 | Trend channels (parallel line, position zones, overbought line, shortfall, channel break) | LAB | weak | T165 | 6 | B4-R12, W6-F05, VSA-G03 +5 cited |
| SS-15 | Retracement-zone pullback (generic 1/3-2/3 zone; Fibonacci not special) | LAB | weak | T165 | 6 | B4-R13, NIS-X05 |
| SS-16 | Geometric lore: Elliott counts, Fibonacci ratio and time targets, Gann, speed and fan lines, 45-degree lines | REJECT | strong | none |  | B4-R40, B4P5-16, B4-R14, M2-17, WMD1-PF-03 +5 cited |
| SS-17 | Donchian channel breakout (T162) - the plain breakout comparator (aliases: CIQ-TRD-01, CIQ-TRD-02) | LAB | weak | T162 | 1 | BUC-01, BUC-02, BUC-03, BUC-04, BUC-10, B4-R29 +8 cited |
| SS-18 | Percent-reversal (Zweig/Davis) trend model (aliases: CIQ-TRD-03) | LAB | weak | T162 | 4 | B4-R50, M6-83 |
| SS-19 | Point-and-figure signals with percentage boxes | LAB | weak | T162 | 6 | B4-R38, M4-054 |
| SS-20 | Point-and-figure and renko congestion-count targets | LAB | weak | T165 (target module; shared with T163) | 7 | VSA-X03, WYK-X03, W5-R20 +1 cited |
| SS-21 | Two-degree swing pullback entry | LAB | weak | T162 | 4 | B4-R06 |
| SS-22 | Point-in-time trading range / rectangle / box object | ADOPT | moderate | FEAT-SS (detector library, features only, no trials) |  | W5-P03, W5P1-07, W5P1-13 |
| SS-23 | Rectangle / box breakout with a height target | LAB | moderate | T165 (paired T162 comparator; deflation over T162 + T165) | 3 | B4-R18, B8-R32, NIS-M01 |
| SS-24 | Range-edge fade (in-range scalp) | LAB | weak | T069 | 4 | (parts only) +2 cited |
| SS-25 | Partial rise / partial decline (early direction hint inside broadening patterns and rectangles) | LAB | weak | T165 | 5 | B8-R09 |
| SS-26 | Swing failure / 1-2-3 trend change (Dow failure swing) | LAB | weak | T165 | 4 | B4-R07, MUR1-36 +1 cited |
| SS-27 | Double tops and double bottoms (Adam/Eve variants) | LAB | moderate | T165 | 3 | B8-R21, B8-R22, NIS-T07, NIS-T08 +2 cited |
| SS-28 | Triple tops and triple bottoms (three mountains / three rivers) | LAB | weak | T165 | 5 | B8-R23, B8-R24 +3 cited |
| SS-29 | Head and shoulders (top, bottom, complex, continuation) | LAB | moderate | T165 | 3 | B8-R25, B8-R26, B4-R17, M2-50 +1 cited |
| SS-30 | Busted pattern: follow the opposite breakout | LAB | weak | T165 | 5 | B8-R07 +1 cited |
| SS-31 | Three falling peaks / three rising valleys | LAB | weak | T165 | 5 | B8-R44, B8-R45 |
| SS-32 | Bump-and-run reversal (bottom and top, parallel sell lines) | LAB | weak | T165 | 5 | B8-R16, B8-R17 |
| SS-33 | Cup with handle and inverted cup with handle | LAB | weak | T165 | 5 | B8-R18, B8-R19 |
| SS-34 | Rounding bottom (saucer) and rounding top | LAB | weak | T165 | 5 | B8-R38, B8-R39 +1 cited |
| SS-35 | Diamond bottoms and tops | LAB | weak | T165 | 5 | B8-R20 |
| SS-36 | Inverted scallops (ascending-and-inverted, descending-and-inverted) | LAB | weak | T165 | 5 | B8-R41, B8-R43 |
| SS-37 | Plain scallops (ascending, descending): context only | KNOW | weak | none |  | B8-R40, B8-R42 |
| SS-38 | Horn bottoms and tops (weekly): descriptive only | KNOW | weak | none |  | B8-R30 |
| SS-39 | Pipe bottoms and tops (weekly twin spikes) | LAB | weak | T165 | 6 | B8-R31 |
| SS-40 | Triangles (ascending, descending, symmetrical) | LAB | moderate | T165 | 3 | B4-R19, B8-R33, B8-R34, B8-R35, NIS-M04, B8-P09-76, W5P1-32, W5P1-36 |
| SS-41 | Wedges (rising, falling) | LAB | weak | T165 | 5 | B8-R36, B8-R37 +1 cited |
| SS-42 | Broadening top and bottom (megaphone) | LAB | weak | T165 | 6 | B8-R10, B8-R11 +1 cited |
| SS-43 | Right-angled broadening (ascending, descending) | LAB | weak | T165 | 6 | B8-R12, B8-R13 |
| SS-44 | Broadening wedges (ascending, descending) | LAB | weak | T165 | 5 | B8-R14, B8-R15 |
| SS-45 | Flags and pennants (incl. the impulse-flag arm) | LAB | moderate | T165 (paired T162 comparator; deflation over T162 + T165) | 3 | B8-R27, B8-R28, B4-R20, NIS-M03, B8-R50, B8-P11-04 |
| SS-46 | High and tight flag (trap-prone) | LAB | weak | T165 | 5 | B8-R29, B8P05-017 |
| SS-47 | Measured move (AB=CD), up and down, with the counter-trend block | LAB | weak | T165 | 5 | B4-R21, NIS-M02, B8-R46, B8-R47, B8P06-47 +2 cited |
| SS-48 | Shock-bar breakout proxy (event-pattern stand-in) | LAB | weak | T165 | 6 | B8-R49, B8-P11-64 |
| SS-49 | Dead-cat bounce: cooling-off filter, post-bounce short, bounce long | LAB | weak | T165 | 5 | B8-R51 |
| SS-50 | Large one-day jump: profile replication and a day-2 take-profit exit | LAB | moderate | T165 | 5 | B8-R52 |
| SS-53 | Breakout entry timing: next open, resting stop-entry, tranches | LAB | weak | each consumer's ledger | 4 | B4-R43, B8P04-086 |
| SS-54 | Volume-profile, VWAP and Market Profile levels (T083 level sources) | PLANNED | weak | T083 |  | WYK-F08, B4-R49 |

### Volume, Wyckoff and VSA (VWV): 54 rules (ADOPT 7, KNOW 3, LAB 41, PLANNED 1, REJECT 2)

| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |
|---|---|---|---|---|---|---|
| VWV-P01 | Bar primitives: relative volume, relative spread, close location, direction, LV2, taker share and helpers | ADOPT | moderate | T163 (feature/method of the VWV family) |  | VSA-P0, W6-F01, W6-F02, W6-F03, W5-P04, B4-R03, NIS-V01 +6 cited |
| VWV-P02 | Weis wave builder and wave effort (wave volume, absorption flag, dominance flip) | ADOPT | strong | T163 (feature/method of the VWV family) |  | W5-P01, W5-P02, WYK-F03 +1 cited |
| VWV-P04 | Volume-data validity gate and volume labels | ADOPT | strong | T163 (feature/method of the VWV family) |  | VSA-D01, WYK-G03, W5-R22, W6-X04, W6A-055, HS1-R06 +1 cited |
| VWV-P05 | Support runs and reaction-low structure | ADOPT | moderate | T163 (feature/method of the VWV family) |  | W6-F11 |
| VWV-M01 | Event-time stamping, arming and fill against confirmation | ADOPT | strong | T163 (feature/method of the VWV family) |  | VSA-M01, W5P2-107 +3 cited |
| VWV-M02 | Family test protocol: twins, placebo, base rates, holdout and one ledger | ADOPT | strong | T163 (feature/method of the VWV family) |  | (parts only) +8 cited |
| VWV-M03 | Countermand, expiry, negative action and tested weakness | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-M03) | 4 | VSA-M02, W6-S04, HS1-C12 |
| VWV-G01 | Higher-timeframe context gate, bias latch and timeframe alignment grade | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-G01) | 2 | VSA-G01, WYK-G01, W6-K05, W5P1-26 +1 cited |
| VWV-G02 | Background ledger, bar-direction constraint and right place / wrong place | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-G02) | 6 | VSA-G02, W6-F08 +1 cited |
| VWV-G03 | Supply-present and demand-present flags: opposite-side veto, shadow-first | ADOPT | weak | T163 (feature/method of the VWV family) |  | W6-K03, WYK-G02, B4-R26, W6P2-43 |
| VWV-G04 | VSA-family entry checklists (long and short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-G04) | 7 | W6-K01, W6-K02 |
| VWV-E01 | Effort versus result, per bar and per wave (TRIAGE T058) | PLANNED | weak | T058 |  | VSA-W09, W6-S14, W5-R06, WYK-F02, W6-S15, NIS-V03, WMD1-ER-02, W5P1-50 +2 cited |
| VWV-W01 | Upthrust: a failed push above highs or resistance that closes low (short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W01) | 4 | VSA-W01, VSA-W02, W6-S05, W5-R02, W5P2-62 +6 cited |
| VWV-W02 | No Demand (short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W02) | 4 | VSA-W05, W6-S01 +1 cited |
| VWV-W03 | Supply Coming In: a wide high-volume up bar met by supply (short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W03) | 4 | VSA-W06 +1 cited |
| VWV-W04 | End of a Rising Market: an ultra-high-volume narrow up bar in fresh high ground (arms a short, long veto) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W04) | 5 | VSA-W04, W6-S06 |
| VWV-W05 | Top two-bar reversal and Top Reversal (short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W05) | 5 | VSA-W07, W6-S10 +2 cited |
| VWV-W06 | Gotcha bar: the breakdown that activates a climax short | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-W06) | 5 | VSA-W08 |
| VWV-C01 | Selling climax (arms a long; demand present) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-C01) | 5 | VSA-S05, W6-S08, WYK-S03, W5-R15, W6A-019, W7P2-04 +1 cited |
| VWV-C02 | Buying climax (arms a short; supply present) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-C02) | 5 | VSA-W03, W6-S07 +3 cited |
| VWV-S01 | Spring / shake-out: a failed washout of support that closes back above it (long) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S01) | 3 | W5-R01, VSA-S01, W6-S09, WYK-S08, WYK-E01, W7P2-40 +7 cited |
| VWV-S02 | Failed springs, hugging the low and plain breakdown: follow the break (short) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S02) | 3 | W5-R12 +2 cited |
| VWV-S03 | No Supply / test bar: a low-volume narrow down bar in a context of strength (long) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S03) | 4 | VSA-S02, VSA-S03, W6-S02, W6-S03, WYK-F06 |
| VWV-S04 | Stopping volume and preliminary-stop candidates (long in context; demand present) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S04) | 6 | VSA-S04, W6-S12, WYK-S02 +1 cited |
| VWV-S05 | Bag holding: a narrow ultra-high-volume down bar after a big fall (long, low priority) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S05) | 5 | VSA-S07, W6-S13 |
| VWV-S06 | Bottom reversal and two-bar professional-support forms (long) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S06) | 5 | VSA-S08, W6-S11 +1 cited |
| VWV-S07 | Secondary test and low-volume retest of a climax, spring or high-volume zone (long; includes the higher-low arm) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-S07) | 5 | W5-R03, WYK-S05, WYK-S09, WYK-E02, VSA-S06, W6-S16, VSA-S10 |
| VWV-B01 | Push through resistance on effort, then a low-volume back-up test (BUEC / LPS, absorption, breakout test; short mirror LPSY) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-B01) | 3 | W5-R04, WYK-S10, WYK-S11, WYK-E04, VSA-S09, W6-S17, NIS-V04 +3 cited |
| VWV-L01 | Level approach and absorption state: break, hold or absorb | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-L01) | 6 | VSA-L01, W5-R11, W6-S19 |
| VWV-L02 | Trigger numbers (high-volume reversal levels) and the counter-trend short gate | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-L02) | 6 | VSA-L02 |
| VWV-V01 | Shortening of the thrust (SOT) and swing strength score | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V01) | 7 | W5-R05 +1 cited |
| VWV-V02 | Change of behaviour (CoB): the first counter-wave larger than any since the leg began | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V02) | 3 | W5-R07 +1 cited |
| VWV-V03 | Post-CoB entries: low-volume retest or direct break, at a cost-cleared wave scale | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V03) | 3 | W5-R08 |
| VWV-V04 | Trend-wave shrinkage exit (Wyckoff wave rule) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V04) | 3 | W5-R09 |
| VWV-V05 | Climax and exhaustion exits (reduce exposure only) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V05) | 3 | W5-R10 +2 cited |
| VWV-V06 | Trend health from failed threats; optional add-on to winners only | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V06) | 7 | W5-R21 |
| VWV-V07 | With-trend volume participation, confirmation and divergence | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-V07) | 6 | W6-F10, B4-R22, W6A-012 |
| VWV-Y01 | Wyckoff phase state machine A to E (point-in-time), with event-anchored range, AR, Phase B and nesting | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y01) | 3 | WYK-S12, WYK-S01, WYK-S04, WYK-S06, WYK-S13, W6-K04, W5P1-04, W7P2-73, WMD1-PRIN-02, W6A-032 +3 cited |
| VWV-Y02 | Accumulation and distribution volume clusters and the mushroom roll-over | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y02) | 6 | VSA-Z01, W6-S18 |
| VWV-Y03 | Range character score: accumulation, distribution or undetermined (filter only) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y03) | 6 | WYK-S07 |
| VWV-Y04 | Phase D entries inside the range (minor spring, significant bar, child structure) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y04) | 6 | WYK-E03, B7P3-17 |
| VWV-Y05 | Phase E trend continuation (pullback with No Supply then a significant bar; child re-accumulation) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y05) | 6 | WYK-E05 |
| VWV-Y06 | Off-by-default range trades: Phase B edge fade, climax-to-AR scalp, AR-to-ST counter trade | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y06) | 7 | WYK-E06, WYK-E07 |
| VWV-Y07 | Cause and effect: does a bigger cause give a bigger move? (research) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-Y07) | 7 | WYK-X04 +1 cited |
| VWV-T01 | Significant bar (SOS bar / SOW bar) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-T01) | 3 | WYK-F04 |
| VWV-T02 | Reversal of movement (RoM): a close beyond the last significant bar | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-T02) | 3 | WYK-F05 |
| VWV-T03 | Multi-step VSA templates (three-part long, climax-up-thrust-No Demand top, Dayton topping process) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-T03) | 7 | VSA-T01 |
| VWV-T04 | VSA disagreement as a downward-only size modifier for other strategies | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-T04) | 7 | VSA-X01 |
| VWV-X01 | Structural exit hierarchy for VWV plans (targets, time stops, structure failure) | LAB | weak | T163 (VWV family ledger, sub-ledger VWV-X01) | 6 | WYK-X02 +2 cited |
| VWV-K01 | Performance, accuracy, certainty and universality claims of the VSA and Wyckoff books: never cite | REJECT | strong | none |  | HS1-C01, HS1-P16, H3-C01, HS1-C05, W5P1-68, W6A-070, W6A-046, WMD1-CLAIM-01, B7P3-12 +2 cited |
| VWV-K02 | Evidence grade of the family: very low as trading evidence, fair to good as a specification | KNOW | strong | none |  | W6P2-00, B7P3-49, B7P3-36, B7P3-40, H3-C07, W6A-073, WMD1-META-01, W5P2-44, H3-R03 +1 cited |
| VWV-K03 | Binance volume is not "professional" or "smart-money" activity, and a perpetual has no float | REJECT | moderate | none |  | HS1-C03, H3-P11 +1 cited |
| VWV-K04 | Manipulation, composite-operator and trap narratives: detect, never imitate | KNOW | weak | none |  | H3-P09, W5P3-59, WMD1-ACC-02, W6A-029, HS1-C11 |
| VWV-K05 | Discretionary reading aids: two-bar grammar, reading examples, supply and demand as resting orders, discussion checklists | KNOW | weak | none |  | W5P1-05, W5P1-25, WMD1-SD-01, B7P3-10, H2-P15, W6A-060, W6P2-34, W6A-034 +5 cited |

### Candles, indicators, regime and validation (CIQ): 68 rules (ADOPT 17, KNOW 4, LAB 29, PLANNED 12, REJECT 6)

| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |
|---|---|---|---|---|---|---|
| CIQ-VAL-01 | Point-in-time integrity: leakage, staleness and event-time tests | ADOPT | strong | none (method, feature or guard) |  | ratia-07, BUC-20, MUR3-061, MUR3-081, B7P3-09 +7 cited |
| CIQ-VAL-02 | Benchmarks and the comparator set every Lab rule must beat | ADOPT | moderate | none (method, feature or guard) |  | ratia-08 +9 cited |
| CIQ-VAL-03 | One trial ledger per family, pre-registration and multiple-testing control | ADOPT | strong | defines the ledgers (no trials of its own) |  | ratia-17, ratia-20, W6P2-53 +10 cited |
| CIQ-VAL-04 | Walk-forward splits, the shared holdout and regime coverage | PLANNED | strong | none (method, feature or guard) |  | ratia-16, M6-77, BUC-36 +6 cited |
| CIQ-VAL-05 | Sample-size floors, dependence and effective N | PLANNED | strong | none (method, feature or guard) |  | CHAN2E-07, BUC-26 +6 cited |
| CIQ-VAL-06 | Cost, fill and funding model for every backtest | PLANNED | strong | none (method, feature or guard) |  | ratia-12, BUC-06, B4-R00, W5P3-75, B4-R52, BUC-40 +7 cited |
| CIQ-VAL-07 | Robustness checks and mandatory report rows | ADOPT | strong | none (method, feature or guard) |  | BUC-05, BUC-22, ratia-14, ratia-15, ratia-18, W5P1-69, CHAN2E-11 +12 cited |
| CIQ-VAL-08 | Crash replay and the promotion path | PLANNED | strong | none (method, feature or guard) |  | (parts only) +7 cited |
| CIQ-VAL-09 | Golden tests, objectivity and fully encodable rules | ADOPT | strong | none (method, feature or guard) |  | CHAN2E-08, ratia-19, CHAN2E-09, BUC-30 +3 cited |
| CIQ-VAL-10 | The brains' role: metalabeling validated setups, never direction calls | ADOPT | weak | none (method, feature or guard) |  | CHAN2E-01, CHAN2E-02, M6-38, B4P5-39 +1 cited |
| CIQ-VAL-11 | Alpha decay and pre-committed retirement | PLANNED | weak | none (method, feature or guard) |  | CHAN2E-03, CHAN2E-04 |
| CIQ-VAL-12 | Plausibility checklist, simplicity first and crypto data pitfalls | PLANNED | weak | none (method, feature or guard) |  | CHAN2E-06, CHAN2E-12, CHAN2E-16 +2 cited |
| CIQ-QNT-01 | Conditional Parameter Optimization: regime-selected parameter sets | LAB | weak | T016 (regime ablation) | 7 | CHAN2E-15 |
| CIQ-QNT-02 | Kelly sizing input: fractional Kelly on the lower confidence bound only | PLANNED | moderate | none (method, feature or guard) |  | CHAN2E-14 |
| CIQ-KNW-01 | What the batch-1 theses' indicator tests do and do not show | KNOW | weak | none |  | ratia-01, ratia-09, ratia-13, ratia-24, BUC-12, BUC-24, BUC-25, CHAN2E-17 |
| CIQ-KNW-02 | Evidence on classical indicators and chart reading from systematic tests | KNOW | moderate | none |  | M2-77, MUR1-20, M6-43, MUR1-00 +1 cited |
| CIQ-IND-00 | Indicator formula registry and pinned constants | PLANNED | strong | none (method, feature or guard) |  | BUC-19, BUC-08, M7-32 +4 cited |
| CIQ-IND-01 | Multi-timeframe confirmation and naming the trend degree in every plan | PLANNED | weak | none (method, feature or guard) |  | NIS-X11, MUR1-53 +2 cited |
| CIQ-IND-02 | Floor-pivot intraday timing (session pivot points) (aliases: SS-52) | KNOW | weak | none |  | B4-R44 |
| CIQ-MOM-01 | Time-series momentum (TSMOM) and the COMP-TSMOM comparator | LAB | moderate | T167 (trend and momentum; was TB4-b) | 1 | B4-R32 +2 cited |
| CIQ-MOM-02 | Price relative to its moving average (PMA) and the COMP-PMA comparator | LAB | moderate | T167 (trend and momentum; was TB4-b) | 1 | ratia-03 +3 cited |
| CIQ-MA-01 | Moving-average crossover family (single, double, triple) | LAB | moderate | T167 (trend and momentum; was TB4-b) | 1 | B4-R28, ratia-06 +4 cited |
| CIQ-VOL-01 | Volatility bands: Keltner follow, Bollinger fade in ranges, STARC no-chase | LAB | weak | T162 (Keltner arm) and T110 (Bollinger fade, squeeze) | 4 | B4-R30, ratia-02 +1 cited |
| CIQ-VOL-02 | Volatility compression then expansion breakout | LAB | weak | T110 | 4 | W5-R14, NIS-T12, NIS-X12 +2 cited |
| CIQ-REG-01 | Trend/range regime inputs: ADX/DMI and the efficiency ratio | ADOPT | moderate | T016 (regime ablation) |  | B4-R41, B4-R31 |
| CIQ-REG-02 | Regime gate for trend and mean-reversion rules, and strategy switching | LAB | moderate | T016 (regime ablation) | 2 | BUC-37 +2 cited |
| CIQ-REG-03 | Directional trend state and the major-trend label (one state, many registered arms) (aliases: SS-02) | ADOPT | moderate | T016 (regime ablation) |  | NIS-C01, B4-R05, W6-F04 +10 cited |
| CIQ-REG-04 | Universe breadth across the crypto perpetuals | ADOPT | weak | T016 (regime ablation) |  | B4-R46 |
| CIQ-REG-05 | Relative strength against BTC and sector baskets | PLANNED | moderate | T032 |  | B4-R45, VSA-X02, W6-F12, B8P10-62, B8-P01-014, W5-R18 |
| CIQ-REG-06 | Intermarket context from TradFi perpetuals and rates | PLANNED | weak | T040 |  | B4-R53 |
| CIQ-CYC-01 | Cycle-tuned indicator lengths and crest translation (causal only) | LAB | weak | T046 | 6 | B4-R48 |
| CIQ-CYC-02 | Cycles, seasonals, Fibonacci time counts, lunar and calendar lore | REJECT | strong | none |  | B4P5-33, B4P5-10, W6P2-40 |
| CIQ-OSC-00 | Oscillators come second to the trend: the plan validator | ADOPT | moderate | T069 (clause 2 only) |  | B4-R35, B4P5-48, NIS-X07, BUC-11 |
| CIQ-OSC-01 | Oscillator extremes: re-cross mean reversion in ranges (T069) | LAB | weak | T069 | 6 | B4-R34, B4-R36, ratia-05 +1 cited |
| CIQ-OSC-02 | With-trend oscillator signals: RSI midline and CCI breakout | LAB | weak | T069 | 6 | (parts only) +2 cited |
| CIQ-OSC-03 | Divergences and failure swings, built causally | LAB | weak | T069 | 6 | B4-R33 +2 cited |
| CIQ-OSC-04 | MACD and PPO only as an ablation against the EMA stack | LAB | weak | T167 (trend and momentum; was TB4-b) | 6 | B4-R37, ratia-04, NIS-X08 |
| CIQ-EXIT-01 | Indicator-based exit overlays: Parabolic trail, histogram turn, mature-trend divergence | LAB | weak | T006 | 6 | (parts only) +4 cited |
| CIQ-CND-00 | Candle anatomy, size classes and pattern data hygiene | ADOPT | strong | none (method, feature or guard) |  | NIS-C00, NIS-S11 +5 cited |
| CIQ-CND-01 | Descriptive candle and bar flags (context only, never triggers) | ADOPT | weak | none (method, feature or guard) |  | NIS-S01, NIS-S02, NIS-S04, NIS-S12, NIS-F01, NIS-F02, NIS-D07, NIS-D11, NIS-D12, B4-R15, B8-R53 +1 cited |
| CIQ-CND-02 | Key reversal / outside reversal bar as one counted candle setting | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | W5-R13 +3 cited |
| CIQ-CND-03 | Close-push guard (night and morning attacks): detection only | ADOPT | weak | none (method, feature or guard) |  | NIS-C09 |
| CIQ-CND-04 | Candle context gate and action mapping (with-trend opens, counter-trend reduce only) | ADOPT | moderate | T166 (was BATCH-3's T163 claim) |  | NIS-C02, NIS-CAUT-01 +2 cited |
| CIQ-CND-05 | Candle signal timing, entry modes and stops | PLANNED | strong | T166 (was BATCH-3's T163 claim) |  | NIS-C03 |
| CIQ-CND-06 | Candle entry vetoes and exit-only targets | ADOPT | moderate | T166 (was BATCH-3's T163 claim) |  | NIS-C07, NIS-M05 +1 cited |
| CIQ-CND-07 | Candle-family test protocol additions | ADOPT | strong | T166 (was BATCH-3's T163 claim) |  | NIS-C04 |
| CIQ-CND-08 | Gaps, islands and gap-dependent candle patterns on 24/7 perpetuals: data events and a count-only registry (aliases: SS-51) | REJECT | strong | none |  | NIS-C06, NIS-NA01, B4-R16, B8-R48, NIS-T06 +4 cited |
| CIQ-CND-09 | Counterattack-line substitute (intrabar early-excursion version) | REJECT | strong | none |  | NIS-D09 |
| CIQ-CND-10 | Separating-lines substitute | REJECT | strong | none |  | NIS-D10 |
| CIQ-CND-11 | Dumpling-top and frypan-bottom substitute | REJECT | moderate | none |  | NIS-T10 |
| CIQ-CND-12 | Umbrella line: hammer and hanging man (with the dragonfly arm) | LAB | weak | T166 (was BATCH-3's T163 claim) | 3 | NIS-S07, NIS-S08, NIS-S06, NIS-V02, BUC-13, BUC-14 +1 cited |
| CIQ-CND-13 | Inverted umbrella: shooting star and inverted hammer (with the gravestone arm) | LAB | weak | T166 (was BATCH-3's T163 claim) | 3 | NIS-S09, NIS-S10, NIS-S05 +1 cited |
| CIQ-CND-14 | Engulfing pattern (bullish and bearish, with three-outside arms) | LAB | weak | T166 (was BATCH-3's T163 claim) | 3 | NIS-D01, NIS-D02 +1 cited |
| CIQ-CND-15 | Harami and harami cross (with three-inside arms) | LAB | weak | T166 (was BATCH-3's T163 claim) | 3 | NIS-D06 +1 cited |
| CIQ-CND-16 | Penetration two-bar patterns: dark-cloud cover and piercing (24/7 translations) | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-D03, NIS-D04, NIS-D05 |
| CIQ-CND-17 | Morning and evening stars (24/7 translations, doji-star classes) | LAB | weak | T166 (was BATCH-3's T163 claim) | 3 | NIS-T01, NIS-T02 |
| CIQ-CND-18 | Three-bar runs: three black crows and three white soldiers | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-T03, NIS-T04 |
| CIQ-CND-19 | Advance block and stalled pattern: exit-only overlay on longs | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-T05 |
| CIQ-CND-20 | Doji after a tall white candle or at a new high close | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-S03 |
| CIQ-CND-21 | Rising and falling three methods | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-T11, B3P2-43 |
| CIQ-CND-22 | Tower top and tower bottom | LAB | weak | T166 (was BATCH-3's T163 claim) | 6 | NIS-T09 |
| CIQ-CND-23 | Candles at moving averages | LAB | weak | T166 (was BATCH-3's T163 claim) | 6 | NIS-X06 |
| CIQ-CND-24 | Long exit on overbought plus a confirmed bearish candle | LAB | weak | T166 (was BATCH-3's T163 claim) | 5 | NIS-X09 |
| CIQ-CND-25 | Window and impulse-zone proxies (literal windows conditional) | LAB | weak | T164 (window and impulse zones; BATCH-3/8 meaning kept) | 6 | NIS-W02, NIS-W01 +1 cited |
| CIQ-CND-26 | Oscillator-filtered candle patterns (Morris) | LAB | weak | T166 (was BATCH-3's T163 claim) | 6 | B4-R39 +1 cited |
| CIQ-CND-27 | Evidence on candlestick patterns | KNOW | moderate | none |  | NIS-EVID-01, NIS-LIT-01, NIS-LIT-02, NIS-LIT-03 +1 cited |
| CIQ-CND-28 | Rejected candle claims | REJECT | weak | none |  | NIS1-002, NIS1-021, NIS1-057, B3P2-14, M4-066 |
| CIQ-CND-29 | Named candle patterns are hypotheses until the Lab validates them | ADOPT | strong | none (method, feature or guard) |  | NIS-BRAIN-01 +1 cited |

### Risk and execution guards (RX, written by the editor from the cards): 10 rules (ADOPT 2, PLANNED 7, REJECT 1)

| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |
|---|---|---|---|---|---|---|
| RX-01 | Size from the stop: risk budget divided by stop distance (linear and inverse contracts) | PLANNED | strong | none |  | BUC-09, B4-R42, WYK-G04, MUR1-08, H2-K01 |
| RX-02 | Structural stop beyond the invalidation extreme, exchange-side, sent on fill, never widened | PLANNED | moderate | none |  | W5P2-106, WYK-X01, W6-X01, VSA-K01, ratia-11, W5P3-12 |
| RX-03 | Martingale, zone-recovery hedges, grids and averaging down: rejected, kept as Risk Engine negative tests | REJECT | strong | none |  | BUC-15, BUC-17, B4P5-59, B8-P01-012, B8-P01-023, B8-P07-037, ratia-10, BUC-16, BUC-18 |
| RX-04 | Adds only to winners, as pre-written plan steps, within the original risk budget | PLANNED | moderate | the parent's ledger (T162c in T162) |  | W6-X05 +2 cited |
| RX-05 | Drawdown in R from Monte Carlo: a report row against the user's limits (never changes them) | PLANNED | moderate | none |  | BUC-07, B4P5-53 |
| RX-06 | Exit discipline: horizon and invalidation locked at entry, resting orders, no hoping after a failed breakout, give-back control | ADOPT | moderate | none |  | B8P02-37, B8-P11-41, B8-P07-107, B8-P07-108 |
| RX-07 | No single-order stop-and-reverse: flatten, confirm, then a new plan | ADOPT | moderate | none |  | M6-74 |
| RX-08 | Entries at pre-set levels, no chasing: price-capped stop-style entries | PLANNED | moderate | none |  | W6-X02 |
| RX-09 | Event, narrative and thin-liquidity stand-aside: downward-only multiplier, news never a trigger | PLANNED | moderate | T008 |  | VSA-N01, W6-X03, B8P10-64, MUR1-07, ratia-21 |
| RX-10 | Process principles: paper first, a stop on every trade, NO_TRADE is valid, trade frequency is never a goal | PLANNED | moderate | none |  | B8-P01-008, B8-P11-59 |

### Open interest, funding, flow and positioning (DRV, written by the editor from the cards): 7 rules (ADOPT 2, LAB 4, PLANNED 1)

| Id | Rule | Verdict | Evidence | Ledger | Wave | Sources (home) |
|---|---|---|---|---|---|---|
| DRV-01 | Open-interest data conventions: base units, as-of joins, exclusions, ranked changes | ADOPT | strong | T068 |  | B4-R04 |
| DRV-02 | Flow decomposition: price/OI quadrants, delta-OI, liquidations, taker share and net taker flow per wave | PLANNED | weak | T068, T011 |  | B4-R23, W6-F09, WMD1-SD-02, W5-R19 |
| DRV-03 | Crowding gate (defensive): OI, funding, basis and long/short ratio extremes | LAB | weak | T017, T024, T007 | 8 | B4-R24, VSA-X04 |
| DRV-04 | Open interest built up inside a consolidation grades the breakout (size-down only) | LAB | weak | T068, T162 | 8 | B4-R25 |
| DRV-05 | Positioning contrarian with an open-interest filter (late, low priority) | LAB | weak | T017 | 8 | B4-R27, MUR3-036 |
| DRV-06 | Demand Index and Herrick Payoff Index (blocked until a verified formula exists) | LAB | weak | T068 | 9 | B4-R47 |
| DRV-07 | Liquidity gate, rolled series, roll masking and basis | ADOPT | strong | none |  | B4-R51 |

## Strategy Lab testing order

- Before wave 1: freeze the measurements and the harness (CIQ-VAL-01..09, SS-01, SS-03, SS-04, SS-08, SS-22, VWV-P01, VWV-P02, VWV-P04, VWV-M01, VWV-M02, CIQ-CND-00, CIQ-IND-00, CIQ-REG-01, CIQ-REG-03, DRV-01, DRV-07) with defaults only.
- Already-planned rules with their own Lab rows run inside their existing ledgers: VWV-E01 in T058 (wave 4), SS-10 bounce test, SS-11 trap flags, SS-54 levels revisit.
- Within a wave the listed order is the run order; Stage 1 (descriptive replication) precedes Stage 2 (tradable backtest) for every chart pattern.
- SS-17's T162c add arm runs only after a T162 variant passes LAB_to_PAPER (RX-04).

**Wave 1: Baselines and comparators (Tier 1, run first; every later rule must beat them)**

1. SS-17: Donchian channel breakout (T162) - the plain breakout comparator (weak evidence; T162)
2. CIQ-MOM-01: Time-series momentum (TSMOM) and the COMP-TSMOM comparator (moderate evidence; T167 (trend and momentum; was TB4-b))
3. CIQ-MOM-02: Price relative to its moving average (PMA) and the COMP-PMA comparator (moderate evidence; T167 (trend and momentum; was TB4-b))
4. CIQ-MA-01: Moving-average crossover family (single, double, triple) (moderate evidence; T167 (trend and momentum; was TB4-b))

**Wave 2: Regime and context gate ablation (one trend state chosen, T016)**

5. CIQ-REG-02: Regime gate for trend and mean-reversion rules, and strategy switching (moderate evidence; T016 (regime ablation))
6. VWV-G01: Higher-timeframe context gate, bias latch and timeframe alignment grade (weak evidence; T163 (VWV family ledger, sub-ledger VWV-G01))

**Wave 3: Primary pre-registered tests with frozen specs and the largest samples**

7. SS-29: Head and shoulders (top, bottom, complex, continuation) (moderate evidence; T165)
8. SS-27: Double tops and double bottoms (Adam/Eve variants) (moderate evidence; T165)
9. SS-23: Rectangle / box breakout with a height target (moderate evidence; T165 (paired T162 comparator; deflation over T162 + T165))
10. SS-40: Triangles (ascending, descending, symmetrical) (moderate evidence; T165)
11. SS-45: Flags and pennants (incl. the impulse-flag arm) (moderate evidence; T165 (paired T162 comparator; deflation over T162 + T165))
12. VWV-Y01: Wyckoff phase state machine A to E (point-in-time), with event-anchored range, AR, Phase B and nesting (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y01))
13. VWV-T01: Significant bar (SOS bar / SOW bar) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-T01))
14. VWV-T02: Reversal of movement (RoM): a close beyond the last significant bar (weak evidence; T163 (VWV family ledger, sub-ledger VWV-T02))
15. VWV-S01: Spring / shake-out: a failed washout of support that closes back above it (long) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S01))
16. VWV-S02: Failed springs, hugging the low and plain breakdown: follow the break (short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S02))
17. VWV-B01: Push through resistance on effort, then a low-volume back-up test (BUEC / LPS, absorption, breakout test; short mirror LPSY) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-B01))
18. VWV-V03: Post-CoB entries: low-volume retest or direct break, at a cost-cleared wave scale (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V03))
19. VWV-V02: Change of behaviour (CoB): the first counter-wave larger than any since the leg began (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V02))
20. VWV-V04: Trend-wave shrinkage exit (Wyckoff wave rule) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V04))
21. VWV-V05: Climax and exhaustion exits (reduce exposure only) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V05))
22. CIQ-CND-14: Engulfing pattern (bullish and bearish, with three-outside arms) (weak evidence; T166 (was BATCH-3's T163 claim))
23. CIQ-CND-17: Morning and evening stars (24/7 translations, doji-star classes) (weak evidence; T166 (was BATCH-3's T163 claim))
24. CIQ-CND-15: Harami and harami cross (with three-inside arms) (weak evidence; T166 (was BATCH-3's T163 claim))
25. CIQ-CND-13: Inverted umbrella: shooting star and inverted hammer (with the gravestone arm) (weak evidence; T166 (was BATCH-3's T163 claim))
26. CIQ-CND-12: Umbrella line: hammer and hanging man (with the dragonfly arm) (weak evidence; T166 (was BATCH-3's T163 claim))

**Wave 4: Second tier: VSA wave A, trend variants, volatility and range rules**

27. VWV-S03: No Supply / test bar: a low-volume narrow down bar in a context of strength (long) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S03))
28. VWV-W02: No Demand (short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W02))
29. VWV-W03: Supply Coming In: a wide high-volume up bar met by supply (short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W03))
30. VWV-W01: Upthrust: a failed push above highs or resistance that closes low (short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W01))
31. VWV-M03: Countermand, expiry, negative action and tested weakness (weak evidence; T163 (VWV family ledger, sub-ledger VWV-M03))
32. SS-18: Percent-reversal (Zweig/Davis) trend model (weak evidence; T162)
33. SS-21: Two-degree swing pullback entry (weak evidence; T162)
34. SS-26: Swing failure / 1-2-3 trend change (Dow failure swing) (weak evidence; T165)
35. CIQ-VOL-01: Volatility bands: Keltner follow, Bollinger fade in ranges, STARC no-chase (weak evidence; T162 (Keltner arm) and T110 (Bollinger fade, squeeze))
36. CIQ-VOL-02: Volatility compression then expansion breakout (weak evidence; T110)
37. SS-24: Range-edge fade (in-range scalp) (weak evidence; T069)
38. SS-53: Breakout entry timing: next open, resting stop-entry, tranches (weak evidence; each consumer's ledger)

**Wave 5: Third tier: Tier B chart patterns, climaxes and Tier B candles**

39. SS-25: Partial rise / partial decline (early direction hint inside broadening patterns and rectangles) (weak evidence; T165)
40. SS-28: Triple tops and triple bottoms (three mountains / three rivers) (weak evidence; T165)
41. SS-30: Busted pattern: follow the opposite breakout (weak evidence; T165)
42. SS-31: Three falling peaks / three rising valleys (weak evidence; T165)
43. SS-32: Bump-and-run reversal (bottom and top, parallel sell lines) (weak evidence; T165)
44. SS-33: Cup with handle and inverted cup with handle (weak evidence; T165)
45. SS-34: Rounding bottom (saucer) and rounding top (weak evidence; T165)
46. SS-35: Diamond bottoms and tops (weak evidence; T165)
47. SS-36: Inverted scallops (ascending-and-inverted, descending-and-inverted) (weak evidence; T165)
48. SS-41: Wedges (rising, falling) (weak evidence; T165)
49. SS-44: Broadening wedges (ascending, descending) (weak evidence; T165)
50. SS-46: High and tight flag (trap-prone) (weak evidence; T165)
51. SS-47: Measured move (AB=CD), up and down, with the counter-trend block (weak evidence; T165)
52. SS-49: Dead-cat bounce: cooling-off filter, post-bounce short, bounce long (weak evidence; T165)
53. SS-50: Large one-day jump: profile replication and a day-2 take-profit exit (moderate evidence; T165)
54. SS-12: Role-reversal retest and throwback re-entry (price-only) (weak evidence; T165)
55. VWV-W04: End of a Rising Market: an ultra-high-volume narrow up bar in fresh high ground (arms a short, long veto) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W04))
56. VWV-C02: Buying climax (arms a short; supply present) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-C02))
57. VWV-W06: Gotcha bar: the breakdown that activates a climax short (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W06))
58. VWV-C01: Selling climax (arms a long; demand present) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-C01))
59. VWV-S07: Secondary test and low-volume retest of a climax, spring or high-volume zone (long; includes the higher-low arm) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S07))
60. VWV-S05: Bag holding: a narrow ultra-high-volume down bar after a big fall (long, low priority) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S05))
61. VWV-S06: Bottom reversal and two-bar professional-support forms (long) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S06))
62. VWV-W05: Top two-bar reversal and Top Reversal (short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-W05))
63. CIQ-CND-16: Penetration two-bar patterns: dark-cloud cover and piercing (24/7 translations) (weak evidence; T166 (was BATCH-3's T163 claim))
64. CIQ-CND-18: Three-bar runs: three black crows and three white soldiers (weak evidence; T166 (was BATCH-3's T163 claim))
65. CIQ-CND-19: Advance block and stalled pattern: exit-only overlay on longs (weak evidence; T166 (was BATCH-3's T163 claim))
66. CIQ-CND-20: Doji after a tall white candle or at a new high close (weak evidence; T166 (was BATCH-3's T163 claim))
67. CIQ-CND-21: Rising and falling three methods (weak evidence; T166 (was BATCH-3's T163 claim))
68. CIQ-CND-24: Long exit on overbought plus a confirmed bearish candle (weak evidence; T166 (was BATCH-3's T163 claim))
69. CIQ-CND-02: Key reversal / outside reversal bar as one counted candle setting (weak evidence; T166 (was BATCH-3's T163 claim))

**Wave 6: Tier C and Tier 3: levels, lines, oscillators, Wyckoff structure entries and context**

70. SS-09: Point-in-time level registry (support/resistance memory) and convergence count (moderate evidence; T083 (levels; sweep arms in T029))
71. SS-13: Causal trend lines (construction, validity, bounce, break-exit, fan, acceleration) (weak evidence; T165)
72. SS-14: Trend channels (parallel line, position zones, overbought line, shortfall, channel break) (weak evidence; T165)
73. SS-15: Retracement-zone pullback (generic 1/3-2/3 zone; Fibonacci not special) (weak evidence; T165)
74. SS-19: Point-and-figure signals with percentage boxes (weak evidence; T162)
75. SS-39: Pipe bottoms and tops (weekly twin spikes) (weak evidence; T165)
76. SS-42: Broadening top and bottom (megaphone) (weak evidence; T165)
77. SS-43: Right-angled broadening (ascending, descending) (weak evidence; T165)
78. SS-48: Shock-bar breakout proxy (event-pattern stand-in) (weak evidence; T165)
79. VWV-L01: Level approach and absorption state: break, hold or absorb (weak evidence; T163 (VWV family ledger, sub-ledger VWV-L01))
80. VWV-L02: Trigger numbers (high-volume reversal levels) and the counter-trend short gate (weak evidence; T163 (VWV family ledger, sub-ledger VWV-L02))
81. VWV-Y02: Accumulation and distribution volume clusters and the mushroom roll-over (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y02))
82. VWV-Y03: Range character score: accumulation, distribution or undetermined (filter only) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y03))
83. VWV-S04: Stopping volume and preliminary-stop candidates (long in context; demand present) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-S04))
84. VWV-V07: With-trend volume participation, confirmation and divergence (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V07))
85. VWV-G02: Background ledger, bar-direction constraint and right place / wrong place (weak evidence; T163 (VWV family ledger, sub-ledger VWV-G02))
86. VWV-Y05: Phase E trend continuation (pullback with No Supply then a significant bar; child re-accumulation) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y05))
87. VWV-Y04: Phase D entries inside the range (minor spring, significant bar, child structure) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y04))
88. VWV-X01: Structural exit hierarchy for VWV plans (targets, time stops, structure failure) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-X01))
89. CIQ-OSC-01: Oscillator extremes: re-cross mean reversion in ranges (T069) (weak evidence; T069)
90. CIQ-OSC-02: With-trend oscillator signals: RSI midline and CCI breakout (weak evidence; T069)
91. CIQ-OSC-03: Divergences and failure swings, built causally (weak evidence; T069)
92. CIQ-OSC-04: MACD and PPO only as an ablation against the EMA stack (weak evidence; T167 (trend and momentum; was TB4-b))
93. CIQ-EXIT-01: Indicator-based exit overlays: Parabolic trail, histogram turn, mature-trend divergence (weak evidence; T006)
94. CIQ-CYC-01: Cycle-tuned indicator lengths and crest translation (causal only) (weak evidence; T046)
95. CIQ-CND-22: Tower top and tower bottom (weak evidence; T166 (was BATCH-3's T163 claim))
96. CIQ-CND-23: Candles at moving averages (weak evidence; T166 (was BATCH-3's T163 claim))
97. CIQ-CND-25: Window and impulse-zone proxies (literal windows conditional) (weak evidence; T164 (window and impulse zones; BATCH-3/8 meaning kept))
98. CIQ-CND-26: Oscillator-filtered candle patterns (Morris) (weak evidence; T166 (was BATCH-3's T163 claim))

**Wave 7: Research, templates and add-ons (only after a parent rule passes)**

99. SS-20: Point-and-figure and renko congestion-count targets (weak evidence; T165 (target module; shared with T163))
100. VWV-G04: VSA-family entry checklists (long and short) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-G04))
101. VWV-T03: Multi-step VSA templates (three-part long, climax-up-thrust-No Demand top, Dayton topping process) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-T03))
102. VWV-T04: VSA disagreement as a downward-only size modifier for other strategies (weak evidence; T163 (VWV family ledger, sub-ledger VWV-T04))
103. VWV-Y06: Off-by-default range trades: Phase B edge fade, climax-to-AR scalp, AR-to-ST counter trade (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y06))
104. VWV-Y07: Cause and effect: does a bigger cause give a bigger move? (research) (weak evidence; T163 (VWV family ledger, sub-ledger VWV-Y07))
105. VWV-V01: Shortening of the thrust (SOT) and swing strength score (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V01))
106. VWV-V06: Trend health from failed threats; optional add-on to winners only (weak evidence; T163 (VWV family ledger, sub-ledger VWV-V06))
107. CIQ-QNT-01: Conditional Parameter Optimization: regime-selected parameter sets (weak evidence; T016 (regime ablation))

**Wave 8: Recorded-data tests after 6-12 months of our own OI, long/short-ratio and liquidation tapes (shadow first)**

108. DRV-03: Crowding gate (defensive): OI, funding, basis and long/short ratio extremes (weak evidence; T017, T024, T007)
109. DRV-04: Open interest built up inside a consolidation grades the breakout (size-down only) (weak evidence; T068, T162)
110. DRV-05: Positioning contrarian with an open-interest filter (late, low priority) (weak evidence; T017)

**Wave 9: Blocked until a verified formula exists**

111. DRV-06: Demand Index and Herrick Payoff Index (blocked until a verified formula exists) (weak evidence; T068)

## Conflicts and decisions

| Id | Topic | Status | Resolution |
|---|---|---|---|
| E1 | Ledger numbers T163/T164 claimed twice | RESOLVED BY EDITOR (proposal; TRIAGE.md not edited) | T162 Donchian/Turtle (BATCH-1, unchanged). T163 = the merged VWV family ledger (BATCH-7's Wyckoff T163 extended with BATCH-2/6's VSA T164 and BATCH-5's TW5-a..e). T164 = window and impulse-zone proxies (BATCH-3 and BATCH-8 meaning kept). T165 = chart patterns (= TB4-a = TB8-b, unchanged). T166 = candles (was BATCH-3's T163 claim). T167 = trend and momentum baselines (was TB4-b). TB8-a stays a feature library with no trials (FEAT-SS). T058 stays effort versus result. The lead must record these in TRIAGE.md. |
| E2 | One ledger for consolidation breakouts (T162 or T165) | RESOLVED BY EDITOR | Each trial is counted once: rectangle breakout SS-23 and flags SS-45 in T165 with a paired T162 comparator; Zweig SS-18, P&F SS-19, the pullback overlay SS-21 and the Keltner arm (CIQ-VOL-01) in T162. DSR and PBO for every breakout-type rule are computed over the union T162 + T165, which is as conservative as counting twice without double rows. |
| E3 | Entries before a pattern completes | DEFAULT TAKEN (conservative; the user may reverse it) | No trigger on a forming pattern (M2-55, B8P04-017, W7P2-05). Early entries exist only as pre-registered Lab arms that have their own level trigger (B4-R17 V3 probe, Bulkowski early-entry arms). B4-R43 tranche A (0.25 size inside the pattern on compression alone, no level trigger) is dropped to a counterfactual log, never traded. Needed before the plan validator is written. |
| E4 | One trend state (at least 12 definitions) | RESOLVED (owner and field) / LAB DECIDES (which state) | Canonical owner CIQ-REG-03 (absorbs SS-02 as arm A4 `structure_state`). One production state per (symbol, timeframe) is chosen by the T016 / CIQ-REG-02 ablation in Lab wave 2; until then VWV-G01 keeps VSA MT as its default and every family reports with-trend splits under the same frozen state. |
| E5 | TSMOM comparator spec | RESOLVED BY EDITOR | COMP-TSMOM keeps CIQ-MOM-01's two frozen arms (volatility-scaled sign(r_28d) and the sign of the 20- and 60-bar return) and adds the B4-R32 ensemble 14/28/56/112 as a third reported arm; a candidate must beat all of them (strictest union). |
| E6 | Cross-family duplicates | RESOLVED BY EDITOR | Aliases: CIQ-TRD-01 and CIQ-TRD-02 -> SS-17; CIQ-TRD-03 -> SS-18; SS-52 -> CIQ-IND-02; SS-02 -> CIQ-REG-03; SS-51 -> CIQ-CND-08 (REJECT as signals, data check and count-only registry kept as adopted parts); VWV-P03 -> SS-22 and VWV-Y08 -> SS-20 (already retired by VWV). Validation rules stay layered: CIQ-VAL-01..12 are general; SS-08, VWV-M02 and CIQ-CND-07 are family addenda. Every split card has one primary home in card_map. |
| E7 | Cards moved to families that were never consolidated | RESOLVED BY EDITOR | The editor wrote risk-execution RX-01..RX-10 and derivatives-positioning DRV-01..DRV-07 from the cards; cross-asset cards went to CIQ-REG-05 (their recorded home T007/T032); BUC-40 to CIQ-VAL-06; ratia-23 is listed as not a rule (infrastructure). |
| E8 | Walk-forward windows and the shared final holdout | DEFAULT TAKEN (needs the GOVERN owner's sign-off) | One fixed final holdout from 2025-10-01 to the end of data for every family, walk-forward 12 months train / 3 months test. Because the holdout contains 2025-10-10, that crash replay runs only at holdout time for every family. |
| E9 | Minimum PAPER length | RESOLVED (governing rule) | LR 8.3 / M§77 governs; no batch value may shorten it. |
| E10 | Price-to-moving-average comparator lookback | DEFAULT TAKEN | n = 20 daily bars with arms 50/100/200, frozen before the first Stage-2 pattern run. |
| E11 | Close location on a zero-range bar | RESOLVED | VWV-P01 rule canon-wide: ZERO_RANGE gives NULL and any detector window holding it returns NULL (NO_TRADE); 0.5 only for displayed features, labelled IMPUTED. |
| E12 | Relative-volume baseline and other VWV sign-offs | DEFAULT TAKEN (needs sign-off) | R1: 30-bar mean with a 12-week hour-of-week factor is canonical (others are arms). R3: W5-P01 (VWV-P02) is the wave-volume builder, ATR zigzag a variant. R4: ANOMALY volume bars block live trading until a REST/aggTrade cross-check confirms the print (M§55 intact). |
| E13 | Grammar additions need a human-approved release | OPEN (user/human approval) | BREAK_UP/BREAK_DOWN, FAILED_BREAK, channel_exit, vsa_event, sig_bar, rom, test_bar and the VWV-Y01 state predicates are proposed LR 6.1 grammar primitives; no plan may use them until a human-approved release. |
| E14 | Proposed MARKET_INTELLIGENCE detector changes | OPEN (MI owner; product doc not edited) | sweep_rev volume as a classifier, wick penetration with close confirmation, a BREAKOUT_TRAP label and a forward-safe DEMAND/SUPPLY zone tag in MI-F02. |
| E15 | Book contradictions left to data | LAB DECIDES | Each contradiction (stopping-volume context, low-volume breakouts, climax without volume, secondary-test undercut, test close location, spring volume, up-thrust close, close-location rules, falling range volume, projection targets, effort-versus-result sign, Villahermosa's internal contradictions, background window) is a pre-registered pair of counted arms; never settled by fitting. |

## Proposed ledger numbers (TRIAGE.md not edited)

- **T162:** Donchian/Turtle trend breakout (SS-17), with Zweig SS-18, P&F SS-19, pullback overlay SS-21, Keltner arm of CIQ-VOL-01
- **T163:** VWV family (Wyckoff + VSA), one sub-ledger per VWV rule; T058 stays effort versus result
- **T164:** window and impulse-zone proxies (CIQ-CND-25)
- **T165:** chart patterns (SS-12..SS-50 pattern rules; rectangles and flags with a paired T162 comparator)
- **T166:** candlestick patterns (CIQ-CND-*)
- **T167:** trend and momentum baselines (CIQ-MOM-01, CIQ-MOM-02, CIQ-MA-01, CIQ-OSC-04)
- **existing:** T006, T007, T008, T011, T016, T017, T024, T029, T031, T032, T040, T046, T058, T068, T069, T083, T110 as named in each rule
- **status:** proposal; TRIAGE.md is not edited by this merge

## Not a rule

- ratia-23 (batch 1, "Never load raw trade tapes whole on the router"): Infrastructure, not a trading rule: never load raw trade tapes whole on the router; Lab jobs stream klines by symbol and day as low-priority CPU workers (LR-19, Phase 12 router worker design).
