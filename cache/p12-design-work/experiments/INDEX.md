# P12-P6: Strategy Lab ExperimentSpec drafts (data only)

> **ملخص للمستخدم.** هذه مسودات بيانات فقط لاختبارات مختبر الاستراتيجيات: ملف لكل اختبار، بترتيب الاختبار المعتمد في الـ CANON (المقارنات الأساسية أولًا: Donchian والزخم والسعر مقابل متوسطه وتقاطع المتوسطات). 111 اختبارًا مرقّمًا و4 اختبارات مرافقة داخل سجلاتها القائمة، وكل بطاقة من بطاقات المختبر الـ 211 مربوطة بمكانها. لا شيء هنا يعمل أو يتداول: كل اختبار يحتاج أولًا أن تُكتب قاعدته كودًا في إصدار يراجعه إنسان، وكلها اليوم ناقصة كلمات في لغة الشروط (الجدول في القسم 5 يبين ما يفتح كل موجة). النتائج حين تأتي افتراضية، وأغلب الطرق متوقع أن تفشل بعد التكاليف. التداول الافتراضي عقود آجلة فقط. وكل اختبار يحمل بروتوكول عائلته كما في الـ CANON (الأطر الزمنية وطريقة عدّ التجارب والمرحلة الأولى قبل الثانية)، والبطاقات الثماني التي لا تُختبر وحدها محفوظة بنصها في ملف ملحق.

- Task: P12-P6 (.cache/ROADMAP.md; .cache/p12-design/PLAN.md 6.0 P6). Drafted 2026-10-23. Schema `p12.experiment_spec_draft/1`.
- Status: DRAFT, data only. Nothing is REGISTERED (the P12 BT8 ExperimentRegistry does that), nothing runs, nothing arms or trades. No tracked file was edited.
- Unit: one draft per canonical Strategy Lab candidate of `.cache/knowledge/canon.json` (the canon merged the 211 STRATEGY-LAB CANDIDATE cards into 111 candidates and counts each trial once, CANON E2/E6); every one of the 211 cards is traced in section 6.
- Queue order: the CANON "Strategy Lab testing order" (CANON.md and canon.json `lab_order`, checked equal by the generator).

## 1. Files and how to regenerate them

- `NNN-<canonical id>.json`: the 111 queued drafts, NNN = queue position.
- `C<n>-<canonical id>.json`: the 4 companions (ALREADY PLANNED rules whose Lab rows run inside their existing ledgers, CANON.md testing order second note).
- `A1-NOT-QUEUED-LAB-CARDS.json`: the 8 STRATEGY-LAB CANDIDATE cards whose canonical home is ADOPT or ALREADY PLANNED without a draft, verbatim with a draft parse status, queue status NOT_QUEUED (section 6).
- `_build/p6_tables.py` (cited tables: TV v1, gap vocabulary, the per-rule parse mapping, roles and hypotheses, shared blocks), `_build/protocols.py` (the layered test protocols of CANON E6, copied verbatim from the canon), `_build/ledger_scopes.py` (deflation scopes per arm), `_build/appendix.py` (the NOT_QUEUED cards), `_build/build_drafts.py` (generator), `_build/index_md.py` (this page), `_build/check_drafts.py` (independent checker).
- Each draft carries `draft_hash_sha256` = SHA-256 of the canonical JSON (`trader_domain.canonical_json`) of the draft without that field.

```
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I .cache/p12-design-work/experiments/_build/build_drafts.py
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I .cache/p12-design-work/experiments/_build/check_drafts.py
```

## 2. Inputs (read only) and their SHA-256

| File | SHA-256 |
|---|---|
| `.cache/knowledge/canon.json` | `0a82611cb55b97639d218fc9949de6fea280392895b1751c4501e38535274275` |
| `.cache/knowledge/CANON.md` | `ae0bc4a5372b05eb8ac91064b4232ff658b5bfaafeb028feee954df4cbba7b88` |
| `.cache/knowledge/cards-batch-1.json` | `f096bf9b15fad08204e472cf7cf6a20a8f0b225c73b0e6ab7a14ec1ebb04780c` |
| `.cache/knowledge/cards-batch-2.json` | `44c778d2eafc8c0444248dc99b2c3c1526171e297bdedd3a82390a3a08fee258` |
| `.cache/knowledge/cards-batch-3.json` | `84850360f86453b749a7310d5d28c35bbacf94b36928b79852f715e414ee40b6` |
| `.cache/knowledge/cards-batch-4.json` | `f6facf5bee9c9494b8eb32fcb6ff5efc73535da61e4b4769b9929d707bf22121` |
| `.cache/knowledge/cards-batch-5.json` | `b465978c2492a83de0cbb5bb7da22e2a039223a76df73d90132b5df0d0bf3280` |
| `.cache/knowledge/cards-batch-6.json` | `f079f6452985c36b11c7fac8edaf8c0a893b2cb10ab286761fe0b0453b0918a8` |
| `.cache/knowledge/cards-batch-7.json` | `60c665b63cf056bae8b02d097f01482e5e2b0e47f61345a337203c3a8246df2e` |
| `.cache/knowledge/cards-batch-8.json` | `143aa509f053cd3734d5421e0ab4f92593a3f04cda4fa4464b483e8938941c8d` |

Plans read: `.cache/p12-design/PLAN.md` (4.2, 4.4, 4.5, 6.0 P6, BT1, BT8, BT12, BT13, BT16, AMENDMENTS 1-2), `.cache/p10-design/PLAN.md` (6.6 TV v1, OP12, AMENDMENTS 1-3), `.cache/kr-design/PLAN.md` (BT-16 four venues), `.cache/fv-design/PLAN.md` (2.4, 8.3; no P12 AMENDMENT FV text exists), `.cache/techniques/TRIAGE.md` (T162-T167 assigned), `docs/spec/readme-answers.md` (rows :143, :154, :155, :166, :174; 2026-10-23).

## 3. The queue (CANON "Strategy Lab testing order")

Within a wave the listed order is the run order. Stages: S1 = descriptive replication or event study first, S2 = tradable backtest, AB = ablation on consumers with twins, FT = feature lift and consumer ablation. Protocol = the family addendum on top of the general CIQ-VAL rules (CANON E6: SS-08, VWV-M02, CIQ-CND-07; CIQ-VAL = general only). Cards = home cards that were STRATEGY-LAB CANDIDATE / all home cards.


**Wave 1: Baselines and comparators (Tier 1, run first; every later rule must beat them)**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `001-SS-17.json` | SS-17 | Donchian channel breakout (T162) - the plain breakout comparator | T162 | weak | BASELINE_COMPARATOR | SS-08 | S2 | CHANNEL_EXIT | 3/6 |
| 2 | `002-CIQ-MOM-01.json` | CIQ-MOM-01 | Time-series momentum (TSMOM) and the COMP-TSMOM comparator | T167 (trend and momentum; was TB4-b) | moderate | BASELINE_COMPARATOR | CIQ-VAL | S2 | N_BAR_RETURN | 1/1 |
| 3 | `003-CIQ-MOM-02.json` | CIQ-MOM-02 | Price relative to its moving average (PMA) and the COMP-PMA comparator | T167 (trend and momentum; was TB4-b) | moderate | BASELINE_COMPARATOR | CIQ-VAL | S2 | MOVING_AVERAGE | 0/1 |
| 4 | `004-CIQ-MA-01.json` | CIQ-MA-01 | Moving-average crossover family (single, double, triple) | T167 (trend and momentum; was TB4-b) | moderate | BASELINE_COMPARATOR | CIQ-VAL | S2 | MOVING_AVERAGE | 1/2 |

**Wave 2: Regime and context gate ablation (one trend state chosen, T016)**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 5 | `005-CIQ-REG-02.json` | CIQ-REG-02 | Regime gate for trend and mean-reversion rules, and strategy switching | T016 (regime ablation) | moderate | GATE_OR_FILTER | CIQ-VAL | AB | ADX_ER | 0/1 |
| 6 | `006-VWV-G01.json` | VWV-G01 | Higher-timeframe context gate, bias latch and timeframe alignment grade | T163 (VWV family ledger, sub-ledger VWV-G01) | weak | GATE_OR_FILTER | VWV-M02 | AB | MOVING_AVERAGE, TIMEFRAME_OUTSIDE_TV1, VSA_EVENT, MULTI_STATE_PLAN | 3/4 |

**Wave 3: Primary pre-registered tests with frozen specs and the largest samples**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `007-SS-29.json` | SS-29 | Head and shoulders (top, bottom, complex, continuation) | T165 | moderate | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE, FAILED_BREAK | 3/4 |
| 8 | `008-SS-27.json` | SS-27 | Double tops and double bottoms (Adam/Eve variants) | T165 | moderate | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 4/4 |
| 9 | `009-SS-23.json` | SS-23 | Rectangle / box breakout with a height target | T165 (paired T162 comparator; deflation over T162 + T165) | moderate | ENTRY_RULE | SS-08 | S1+S2 | RANGE_BOX, BREAK_STATE, FAILED_BREAK | 3/3 |
| 10 | `010-SS-40.json` | SS-40 | Triangles (ascending, descending, symmetrical) | T165 | moderate | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 5/8 |
| 11 | `011-SS-45.json` | SS-45 | Flags and pennants (incl. the impulse-flag arm) | T165 (paired T162 comparator; deflation over T162 + T165) | moderate | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 5/6 |
| 12 | `012-VWV-Y01.json` | VWV-Y01 | Wyckoff phase state machine A to E (point-in-time), with event-anchored range, AR, Phase B and nesting | T163 (VWV family ledger, sub-ledger VWV-Y01) | weak | STATE_OR_FEATURE | VWV-M02 | FT | WYCKOFF_STATE, SWING_PIVOT, RANGE_BOX, BAR_PRIMITIVES, WEIS_WAVE, VSA_EVENT, SIG_BAR, ROM | 6/10 |
| 13 | `013-VWV-T01.json` | VWV-T01 | Significant bar (SOS bar / SOW bar) | T163 (VWV family ledger, sub-ledger VWV-T01) | weak | STATE_OR_FEATURE | VWV-M02 | FT | SIG_BAR, BAR_PRIMITIVES, SWING_PIVOT | 1/1 |
| 14 | `014-VWV-T02.json` | VWV-T02 | Reversal of movement (RoM): a close beyond the last significant bar | T163 (VWV family ledger, sub-ledger VWV-T02) | weak | STATE_OR_FEATURE | VWV-M02 | FT | ROM, SIG_BAR, WYCKOFF_STATE | 1/1 |
| 15 | `015-VWV-S01.json` | VWV-S01 | Spring / shake-out: a failed washout of support that closes back above it (long) | T163 (VWV family ledger, sub-ledger VWV-S01) | weak | ENTRY_RULE | VWV-M02 | S2 | RANGE_BOX, VSA_EVENT, BAR_PRIMITIVES, BARS_SINCE, WEIS_WAVE | 5/6 |
| 16 | `016-VWV-S02.json` | VWV-S02 | Failed springs, hugging the low and plain breakdown: follow the break (short) | T163 (VWV family ledger, sub-ledger VWV-S02) | weak | ENTRY_RULE | VWV-M02 | S2 | RANGE_BOX, VSA_EVENT, BAR_PRIMITIVES, BARS_SINCE | 1/1 |
| 17 | `017-VWV-B01.json` | VWV-B01 | Push through resistance on effort, then a low-volume back-up test (BUEC / LPS, absorption, breakout test; short mirror LPSY) | T163 (VWV family ledger, sub-ledger VWV-B01) | weak | ENTRY_RULE | VWV-M02 | S2 | RANGE_BOX, BREAK_STATE, BAR_PRIMITIVES, TEST_BAR, MULTI_STATE_PLAN, BARS_SINCE | 6/7 |
| 18 | `018-VWV-V03.json` | VWV-V03 | Post-CoB entries: low-volume retest or direct break, at a cost-cleared wave scale | T163 (VWV family ledger, sub-ledger VWV-V03) | weak | ENTRY_RULE | VWV-M02 | S2 | WEIS_WAVE, MULTI_STATE_PLAN, BARS_SINCE | 1/1 |
| 19 | `019-VWV-V02.json` | VWV-V02 | Change of behaviour (CoB): the first counter-wave larger than any since the leg began | T163 (VWV family ledger, sub-ledger VWV-V02) | weak | EXIT_OR_TARGET | VWV-M02 | S2 | WEIS_WAVE, SWING_PIVOT | 1/1 |
| 20 | `020-VWV-V04.json` | VWV-V04 | Trend-wave shrinkage exit (Wyckoff wave rule) | T163 (VWV family ledger, sub-ledger VWV-V04) | weak | EXIT_OR_TARGET | VWV-M02 | S2 | WEIS_WAVE | 1/1 |
| 21 | `021-VWV-V05.json` | VWV-V05 | Climax and exhaustion exits (reduce exposure only) | T163 (VWV family ledger, sub-ledger VWV-V05) | weak | EXIT_OR_TARGET | VWV-M02 | S2 | WEIS_WAVE, BAR_PRIMITIVES, MOVING_AVERAGE | 1/1 |
| 22 | `022-CIQ-CND-14.json` | CIQ-CND-14 | Engulfing pattern (bullish and bearish, with three-outside arms) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 2/2 |
| 23 | `023-CIQ-CND-17.json` | CIQ-CND-17 | Morning and evening stars (24/7 translations, doji-star classes) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 2/2 |
| 24 | `024-CIQ-CND-15.json` | CIQ-CND-15 | Harami and harami cross (with three-inside arms) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 1/1 |
| 25 | `025-CIQ-CND-13.json` | CIQ-CND-13 | Inverted umbrella: shooting star and inverted hammer (with the gravestone arm) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 3/3 |
| 26 | `026-CIQ-CND-12.json` | CIQ-CND-12 | Umbrella line: hammer and hanging man (with the dragonfly arm) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 4/6 |

**Wave 4: Second tier: VSA wave A, trend variants, volatility and range rules**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 27 | `027-VWV-S03.json` | VWV-S03 | No Supply / test bar: a low-volume narrow down bar in a context of strength (long) | T163 (VWV family ledger, sub-ledger VWV-S03) | weak | ENTRY_RULE | VWV-M02 | S1+S2 | TEST_BAR, VSA_EVENT, BAR_PRIMITIVES, BARS_SINCE | 5/5 |
| 28 | `028-VWV-W02.json` | VWV-W02 | No Demand (short) | T163 (VWV family ledger, sub-ledger VWV-W02) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, BARS_SINCE | 2/2 |
| 29 | `029-VWV-W03.json` | VWV-W03 | Supply Coming In: a wide high-volume up bar met by supply (short) | T163 (VWV family ledger, sub-ledger VWV-W03) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, SWING_PIVOT | 1/1 |
| 30 | `030-VWV-W01.json` | VWV-W01 | Upthrust: a failed push above highs or resistance that closes low (short) | T163 (VWV family ledger, sub-ledger VWV-W01) | weak | ENTRY_RULE | VWV-M02 | S1+S2 | VSA_EVENT, BAR_PRIMITIVES | 4/5 |
| 31 | `031-VWV-M03.json` | VWV-M03 | Countermand, expiry, negative action and tested weakness | T163 (VWV family ledger, sub-ledger VWV-M03) | weak | GATE_OR_FILTER | VWV-M02 | S1+AB | VSA_EVENT, BARS_SINCE, MULTI_STATE_PLAN, CROSS_LINEAGE_VETO | 2/3 |
| 32 | `032-SS-18.json` | SS-18 | Percent-reversal (Zweig/Davis) trend model | T162 | weak | ENTRY_RULE | SS-08 | S2 | SWING_PIVOT | 1/2 |
| 33 | `033-SS-21.json` | SS-21 | Two-degree swing pullback entry | T162 | weak | ENTRY_RULE | SS-08 | S2 | SWING_PIVOT, BREAK_STATE | 1/1 |
| 34 | `034-SS-26.json` | SS-26 | Swing failure / 1-2-3 trend change (Dow failure swing) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, BREAK_STATE, FAILED_BREAK | 1/2 |
| 35 | `035-CIQ-VOL-01.json` | CIQ-VOL-01 | Volatility bands: Keltner follow, Bollinger fade in ranges, STARC no-chase | T162 (Keltner arm) and T110 (Bollinger fade, squeeze) | weak | ENTRY_RULE | CIQ-VAL | S2 | VOL_BANDS, MOVING_AVERAGE | 1/2 |
| 36 | `036-CIQ-VOL-02.json` | CIQ-VOL-02 | Volatility compression then expansion breakout | T110 | weak | ENTRY_RULE | CIQ-VAL | S2 | VOL_BANDS, ROLLING_PERCENTILE, BAR_PRIMITIVES | 1/3 |
| 37 | `037-SS-24.json` | SS-24 | Range-edge fade (in-range scalp) | T069 | weak | ENTRY_RULE | SS-08 | S2 | RANGE_BOX, ADX_ER, CANDLE_PATTERN | 0/0 |
| 38 | `038-SS-53.json` | SS-53 | Breakout entry timing: next open, resting stop-entry, tranches | each consumer's ledger | weak | EXECUTION_MODULE | SS-08 | S2 | BREAK_STATE | 2/2 |

**Wave 5: Third tier: Tier B chart patterns, climaxes and Tier B candles**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 39 | `039-SS-25.json` | SS-25 | Partial rise / partial decline (early direction hint inside broadening patterns and rectangles) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT | 1/1 |
| 40 | `040-SS-28.json` | SS-28 | Triple tops and triple bottoms (three mountains / three rivers) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 41 | `041-SS-30.json` | SS-30 | Busted pattern: follow the opposite breakout | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | PATTERN_EVENT, BREAK_STATE, FAILED_BREAK, BARS_SINCE | 1/1 |
| 42 | `042-SS-31.json` | SS-31 | Three falling peaks / three rising valleys | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 43 | `043-SS-32.json` | SS-32 | Bump-and-run reversal (bottom and top, parallel sell lines) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE, TRENDLINE | 2/2 |
| 44 | `044-SS-33.json` | SS-33 | Cup with handle and inverted cup with handle | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 45 | `045-SS-34.json` | SS-34 | Rounding bottom (saucer) and rounding top | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE, TRENDLINE | 2/2 |
| 46 | `046-SS-35.json` | SS-35 | Diamond bottoms and tops | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 1/1 |
| 47 | `047-SS-36.json` | SS-36 | Inverted scallops (ascending-and-inverted, descending-and-inverted) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 48 | `048-SS-41.json` | SS-41 | Wedges (rising, falling) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 49 | `049-SS-44.json` | SS-44 | Broadening wedges (ascending, descending) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 50 | `050-SS-46.json` | SS-46 | High and tight flag (trap-prone) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE, N_BAR_RETURN, ROLLING_PERCENTILE | 1/2 |
| 51 | `051-SS-47.json` | SS-47 | Measured move (AB=CD), up and down, with the counter-trend block | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT | 4/5 |
| 52 | `052-SS-49.json` | SS-49 | Dead-cat bounce: cooling-off filter, post-bounce short, bounce long | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | N_BAR_RETURN, SWING_PIVOT, TRENDLINE, CROSS_LINEAGE_VETO | 1/1 |
| 53 | `053-SS-50.json` | SS-50 | Large one-day jump: profile replication and a day-2 take-profit exit | T165 | moderate | EXIT_OR_TARGET | SS-08 | S1+S2 | N_BAR_RETURN, BARS_SINCE | 1/1 |
| 54 | `054-SS-12.json` | SS-12 | Role-reversal retest and throwback re-entry (price-only) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | LEVEL_REGISTRY, BREAK_STATE, BARS_SINCE | 0/1 |
| 55 | `055-VWV-W04.json` | VWV-W04 | End of a Rising Market: an ultra-high-volume narrow up bar in fresh high ground (arms a short, long veto) | T163 (VWV family ledger, sub-ledger VWV-W04) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, MULTI_STATE_PLAN, BARS_SINCE | 2/2 |
| 56 | `056-VWV-C02.json` | VWV-C02 | Buying climax (arms a short; supply present) | T163 (VWV family ledger, sub-ledger VWV-C02) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, MULTI_STATE_PLAN | 2/2 |
| 57 | `057-VWV-W06.json` | VWV-W06 | Gotcha bar: the breakdown that activates a climax short | T163 (VWV family ledger, sub-ledger VWV-W06) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, MULTI_STATE_PLAN, BARS_SINCE | 1/1 |
| 58 | `058-VWV-C01.json` | VWV-C01 | Selling climax (arms a long; demand present) | T163 (VWV family ledger, sub-ledger VWV-C01) | weak | ENTRY_RULE | VWV-M02 | S1+S2 | VSA_EVENT, BAR_PRIMITIVES, MULTI_STATE_PLAN | 4/6 |
| 59 | `059-VWV-S07.json` | VWV-S07 | Secondary test and low-volume retest of a climax, spring or high-volume zone (long; includes the higher-low arm) | T163 (VWV family ledger, sub-ledger VWV-S07) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, TEST_BAR, MULTI_STATE_PLAN, BARS_SINCE | 7/7 |
| 60 | `060-VWV-S05.json` | VWV-S05 | Bag holding: a narrow ultra-high-volume down bar after a big fall (long, low priority) | T163 (VWV family ledger, sub-ledger VWV-S05) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, MULTI_STATE_PLAN, TEST_BAR | 2/2 |
| 61 | `061-VWV-S06.json` | VWV-S06 | Bottom reversal and two-bar professional-support forms (long) | T163 (VWV family ledger, sub-ledger VWV-S06) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES | 2/2 |
| 62 | `062-VWV-W05.json` | VWV-W05 | Top two-bar reversal and Top Reversal (short) | T163 (VWV family ledger, sub-ledger VWV-W05) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES | 2/2 |
| 63 | `063-CIQ-CND-16.json` | CIQ-CND-16 | Penetration two-bar patterns: dark-cloud cover and piercing (24/7 translations) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 2/3 |
| 64 | `064-CIQ-CND-18.json` | CIQ-CND-18 | Three-bar runs: three black crows and three white soldiers | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 2/2 |
| 65 | `065-CIQ-CND-19.json` | CIQ-CND-19 | Advance block and stalled pattern: exit-only overlay on longs | T166 (was BATCH-3's T163 claim) | weak | EXIT_OR_TARGET | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 1/1 |
| 66 | `066-CIQ-CND-20.json` | CIQ-CND-20 | Doji after a tall white candle or at a new high close | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 1/1 |
| 67 | `067-CIQ-CND-21.json` | CIQ-CND-21 | Rising and falling three methods | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 1/2 |
| 68 | `068-CIQ-CND-24.json` | CIQ-CND-24 | Long exit on overbought plus a confirmed bearish candle | T166 (was BATCH-3's T163 claim) | weak | EXIT_OR_TARGET | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, OSCILLATOR | 1/1 |
| 69 | `069-CIQ-CND-02.json` | CIQ-CND-02 | Key reversal / outside reversal bar as one counted candle setting | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN | 0/1 |

**Wave 6: Tier C and Tier 3: levels, lines, oscillators, Wyckoff structure entries and context**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 70 | `070-SS-09.json` | SS-09 | Point-in-time level registry (support/resistance memory) and convergence count | T083 (levels; sweep arms in T029) | moderate | STATE_OR_FEATURE | SS-08 | FT | LEVEL_REGISTRY, SWING_PIVOT | 4/6 |
| 71 | `071-SS-13.json` | SS-13 | Causal trend lines (construction, validity, bounce, break-exit, fan, acceleration) | T165 | weak | STATE_OR_FEATURE | SS-08 | FT | TRENDLINE, SWING_PIVOT | 3/5 |
| 72 | `072-SS-14.json` | SS-14 | Trend channels (parallel line, position zones, overbought line, shortfall, channel break) | T165 | weak | STATE_OR_FEATURE | SS-08 | FT | TRENDLINE, SWING_PIVOT | 3/3 |
| 73 | `073-SS-15.json` | SS-15 | Retracement-zone pullback (generic 1/3-2/3 zone; Fibonacci not special) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT | 1/2 |
| 74 | `074-SS-19.json` | SS-19 | Point-and-figure signals with percentage boxes | T162 | weak | ENTRY_RULE | SS-08 | S2 | PNF_RENKO | 1/2 |
| 75 | `075-SS-39.json` | SS-39 | Pipe bottoms and tops (weekly twin spikes) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | TIMEFRAME_OUTSIDE_TV1, PATTERN_EVENT, ROLLING_PERCENTILE | 1/1 |
| 76 | `076-SS-42.json` | SS-42 | Broadening top and bottom (megaphone) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 77 | `077-SS-43.json` | SS-43 | Right-angled broadening (ascending, descending) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | SWING_PIVOT, PATTERN_EVENT, BREAK_STATE | 2/2 |
| 78 | `078-SS-48.json` | SS-48 | Shock-bar breakout proxy (event-pattern stand-in) | T165 | weak | ENTRY_RULE | SS-08 | S1+S2 | BAR_PRIMITIVES, BREAK_STATE, BARS_SINCE | 1/2 |
| 79 | `079-VWV-L01.json` | VWV-L01 | Level approach and absorption state: break, hold or absorb | T163 (VWV family ledger, sub-ledger VWV-L01) | weak | ENTRY_RULE | VWV-M02 | S2 | LEVEL_REGISTRY, SWING_PIVOT, RANGE_BOX, BAR_PRIMITIVES | 3/3 |
| 80 | `080-VWV-L02.json` | VWV-L02 | Trigger numbers (high-volume reversal levels) and the counter-trend short gate | T163 (VWV family ledger, sub-ledger VWV-L02) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES, LEVEL_REGISTRY, MULTI_STATE_PLAN, TRENDLINE, RULE_SIZE_MODIFIER | 1/1 |
| 81 | `081-VWV-Y02.json` | VWV-Y02 | Accumulation and distribution volume clusters and the mushroom roll-over | T163 (VWV family ledger, sub-ledger VWV-Y02) | weak | STATE_OR_FEATURE | VWV-M02 | FT | VSA_EVENT, BAR_PRIMITIVES | 2/2 |
| 82 | `082-VWV-Y03.json` | VWV-Y03 | Range character score: accumulation, distribution or undetermined (filter only) | T163 (VWV family ledger, sub-ledger VWV-Y03) | weak | GATE_OR_FILTER | VWV-M02 | AB | WYCKOFF_STATE, STATISTICAL_MODEL, WEIS_WAVE, SWING_PIVOT | 1/1 |
| 83 | `083-VWV-S04.json` | VWV-S04 | Stopping volume and preliminary-stop candidates (long in context; demand present) | T163 (VWV family ledger, sub-ledger VWV-S04) | weak | ENTRY_RULE | VWV-M02 | S2 | VSA_EVENT, BAR_PRIMITIVES | 3/3 |
| 84 | `084-VWV-V07.json` | VWV-V07 | With-trend volume participation, confirmation and divergence | T163 (VWV family ledger, sub-ledger VWV-V07) | weak | GATE_OR_FILTER | VWV-M02 | AB | BAR_PRIMITIVES, SWING_PIVOT | 1/3 |
| 85 | `085-VWV-G02.json` | VWV-G02 | Background ledger, bar-direction constraint and right place / wrong place | T163 (VWV family ledger, sub-ledger VWV-G02) | weak | GATE_OR_FILTER | VWV-M02 | AB | VSA_EVENT, BAR_PRIMITIVES, BARS_SINCE | 2/2 |
| 86 | `086-VWV-Y05.json` | VWV-Y05 | Phase E trend continuation (pullback with No Supply then a significant bar; child re-accumulation) | T163 (VWV family ledger, sub-ledger VWV-Y05) | weak | ENTRY_RULE | VWV-M02 | S2 | WYCKOFF_STATE, TEST_BAR, SIG_BAR | 1/1 |
| 87 | `087-VWV-Y04.json` | VWV-Y04 | Phase D entries inside the range (minor spring, significant bar, child structure) | T163 (VWV family ledger, sub-ledger VWV-Y04) | weak | ENTRY_RULE | VWV-M02 | S2 | WYCKOFF_STATE, SIG_BAR, SWING_PIVOT | 1/2 |
| 88 | `088-VWV-X01.json` | VWV-X01 | Structural exit hierarchy for VWV plans (targets, time stops, structure failure) | T163 (VWV family ledger, sub-ledger VWV-X01) | weak | EXIT_OR_TARGET | VWV-M02 | S2 | WYCKOFF_STATE, SWING_PIVOT, RANGE_BOX | 1/1 |
| 89 | `089-CIQ-OSC-01.json` | CIQ-OSC-01 | Oscillator extremes: re-cross mean reversion in ranges (T069) | T069 | weak | ENTRY_RULE | CIQ-VAL | S2 | OSCILLATOR, ADX_ER | 2/3 |
| 90 | `090-CIQ-OSC-02.json` | CIQ-OSC-02 | With-trend oscillator signals: RSI midline and CCI breakout | T069 | weak | ENTRY_RULE | CIQ-VAL | S2 | OSCILLATOR | 0/0 |
| 91 | `091-CIQ-OSC-03.json` | CIQ-OSC-03 | Divergences and failure swings, built causally | T069 | weak | ENTRY_RULE | CIQ-VAL | S2 | OSCILLATOR, SWING_PIVOT, BARS_SINCE | 1/1 |
| 92 | `092-CIQ-OSC-04.json` | CIQ-OSC-04 | MACD and PPO only as an ablation against the EMA stack | T167 (trend and momentum; was TB4-b) | weak | ENTRY_RULE | CIQ-VAL | S2 | OSCILLATOR, ROLLING_PERCENTILE, MOVING_AVERAGE | 1/3 |
| 93 | `093-CIQ-EXIT-01.json` | CIQ-EXIT-01 | Indicator-based exit overlays: Parabolic trail, histogram turn, mature-trend divergence | T006 | weak | EXIT_OR_TARGET | CIQ-VAL | S2 | OSCILLATOR | 0/0 |
| 94 | `094-CIQ-CYC-01.json` | CIQ-CYC-01 | Cycle-tuned indicator lengths and crest translation (causal only) | T046 | weak | STATE_OR_FEATURE | CIQ-VAL | FT | CYCLE_ESTIMATOR, OSCILLATOR, MOVING_AVERAGE | 1/1 |
| 95 | `095-CIQ-CND-22.json` | CIQ-CND-22 | Tower top and tower bottom | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, BARS_SINCE | 1/1 |
| 96 | `096-CIQ-CND-23.json` | CIQ-CND-23 | Candles at moving averages | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, MOVING_AVERAGE | 1/1 |
| 97 | `097-CIQ-CND-25.json` | CIQ-CND-25 | Window and impulse-zone proxies (literal windows conditional) | T164 (window and impulse zones; BATCH-3/8 meaning kept) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, LEVEL_REGISTRY | 2/2 |
| 98 | `098-CIQ-CND-26.json` | CIQ-CND-26 | Oscillator-filtered candle patterns (Morris) | T166 (was BATCH-3's T163 claim) | weak | ENTRY_RULE | CIQ-CND-07 | S1+S2 | CANDLE_PATTERN, OSCILLATOR | 1/1 |

**Wave 7: Research, templates and add-ons (only after a parent rule passes)**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 99 | `099-SS-20.json` | SS-20 | Point-and-figure and renko congestion-count targets | T165 (target module; shared with T163) | weak | EXIT_OR_TARGET | SS-08 | S1+S2 | PNF_RENKO | 2/3 |
| 100 | `100-VWV-G04.json` | VWV-G04 | VSA-family entry checklists (long and short) | T163 (VWV family ledger, sub-ledger VWV-G04) | weak | GATE_OR_FILTER | VWV-M02 | AB | VSA_EVENT, TEST_BAR, BAR_PRIMITIVES, BARS_SINCE | 2/2 |
| 101 | `101-VWV-T03.json` | VWV-T03 | Multi-step VSA templates (three-part long, climax-up-thrust-No Demand top, Dayton topping process) | T163 (VWV family ledger, sub-ledger VWV-T03) | weak | ENTRY_RULE | VWV-M02 | S2 | MULTI_STATE_PLAN, VSA_EVENT, TEST_BAR, BARS_SINCE | 1/1 |
| 102 | `102-VWV-T04.json` | VWV-T04 | VSA disagreement as a downward-only size modifier for other strategies | T163 (VWV family ledger, sub-ledger VWV-T04) | weak | SIZE_MODIFIER_DOWNWARD | VWV-M02 | AB | RULE_SIZE_MODIFIER, VSA_EVENT, CROSS_LINEAGE_VETO | 1/1 |
| 103 | `103-VWV-Y06.json` | VWV-Y06 | Off-by-default range trades: Phase B edge fade, climax-to-AR scalp, AR-to-ST counter trade | T163 (VWV family ledger, sub-ledger VWV-Y06) | weak | ENTRY_RULE | VWV-M02 | S2 | WYCKOFF_STATE, ROM | 2/2 |
| 104 | `104-VWV-Y07.json` | VWV-Y07 | Cause and effect: does a bigger cause give a bigger move? (research) | T163 (VWV family ledger, sub-ledger VWV-Y07) | weak | RESEARCH_EVENT_STUDY | VWV-M02 | S1 | WYCKOFF_STATE, PNF_RENKO | 1/1 |
| 105 | `105-VWV-V01.json` | VWV-V01 | Shortening of the thrust (SOT) and swing strength score | T163 (VWV family ledger, sub-ledger VWV-V01) | weak | STATE_OR_FEATURE | VWV-M02 | FT | WEIS_WAVE, SWING_PIVOT | 1/1 |
| 106 | `106-VWV-V06.json` | VWV-V06 | Trend health from failed threats; optional add-on to winners only | T163 (VWV family ledger, sub-ledger VWV-V06) | weak | OVERLAY_ON_A_PASSED_PARENT | VWV-M02 | S2 | BAR_PRIMITIVES, BARS_SINCE | 1/1 |
| 107 | `107-CIQ-QNT-01.json` | CIQ-QNT-01 | Conditional Parameter Optimization: regime-selected parameter sets | T016 (regime ablation) | weak | OVERLAY_ON_A_PASSED_PARENT | CIQ-VAL | S2 | REGIME_PARAM_SETS | 1/1 |

**Wave 8: Recorded-data tests after 6-12 months of our own OI, long/short-ratio and liquidation tapes (shadow first)**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 108 | `108-DRV-03.json` | DRV-03 | Crowding gate (defensive): OI, funding, basis and long/short ratio extremes | T017, T024, T007 | weak | GATE_OR_FILTER | CIQ-VAL | AB | ROLLING_PERCENTILE, CROSS_LINEAGE_VETO | 2/2 |
| 109 | `109-DRV-04.json` | DRV-04 | Open interest built up inside a consolidation grades the breakout (size-down only) | T068, T162 | weak | SIZE_MODIFIER_DOWNWARD | CIQ-VAL | AB | RANGE_BOX, BREAK_STATE, RULE_SIZE_MODIFIER, ROLLING_PERCENTILE | 1/1 |
| 110 | `110-DRV-05.json` | DRV-05 | Positioning contrarian with an open-interest filter (late, low priority) | T017 | weak | ENTRY_RULE | CIQ-VAL | S2 | LONG_SHORT_RATIO, ROLLING_PERCENTILE, SWING_PIVOT | 1/2 |

**Wave 9: Blocked until a verified formula exists**

| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages | Core gaps | Cards |
|---|---|---|---|---|---|---|---|---|---|---|
| 111 | `111-DRV-06.json` | DRV-06 | Demand Index and Herrick Payoff Index (blocked until a verified formula exists) | T068 | weak | BLOCKED | CIQ-VAL | - | FORMULA_UNVERIFIED | 1/1 |

## 4. Companions (not numbered; run inside their existing ledgers)

| Draft | Id | Rule | Where it runs | Runs with wave | Role | Core gaps | Cards |
|---|---|---|---|---|---|---|---|
| `C1-VWV-E01.json` | VWV-E01 | Effort versus result, per bar and per wave (TRIAGE T058) | CANON.md testing order, second note: effort versus result, run with wave 4, inside the existing ledger T058; not numbered in the queue | 4 | STATE_OR_FEATURE | BAR_PRIMITIVES, WEIS_WAVE, BARS_SINCE | 1/8 |
| `C2-SS-10.json` | SS-10 | Round-number grid and distance-to-round-number feature | CANON.md testing order, second note: the round-number bounce test, inside the existing ledger T083 and T029; not numbered in the queue | - | STATE_OR_FEATURE | ROUND_NUMBER_GRID | 0/4 |
| `C3-SS-11.json` | SS-11 | Trap flags: false breakout and stop run (detect and avoid only) | CANON.md testing order, second note: trap flags, fade versus follow on the same events, inside the existing ledger T029; not numbered in the queue | - | GATE_OR_FILTER | SWING_PIVOT, LEVEL_REGISTRY, BREAK_STATE, FAILED_BREAK, ROUND_NUMBER_GRID | 0/3 |
| `C4-SS-54.json` | SS-54 | Volume-profile, VWAP and Market Profile levels (T083 level sources) | CANON.md testing order, second note: the levels revisit test of Phase 15, inside the existing ledger T083; not numbered in the queue | - | STATE_OR_FEATURE | VOLUME_PROFILE | 0/2 |

## 5. Parse status against TV v1 (draft) and what unblocks each wave

DRAFT parse against the TV v1 design text (P10 PLAN 6.6, 34 kinds) and the OP12 RuleSpec exit set. src/trader_domain/plan_vocab.py now exists uncommitted in the worktree (OP6 lane E, 2026-10-23); this parse agrees with its KIND_RULES (the same 34 kinds and codes P1..S12), its BarFrame (1m..1d, no 1w) and its WINDOWS_S (max 14400 s), checked by check_drafts.py while the module imports. rule_specs.py (OP12) is not in the tree yet. Re-run the parse when plan_vocab is merged. SUPPORTED = every primitive the experiment needs maps to a TV v1 kind or a RuleSpec exit; REFUSED = at least one named gap; NOT_APPLICABLE = a harness test with no RuleSpec. New primitives enter only through a human-reviewed code release, never at run time and never by an AI (CANON E13; P10 AMENDMENT 1). Authoritative status: the BT8/BT16 parser.

Result: {'REFUSED': 115} over 115 drafts. No draft is SUPPORTED by the 34 TV v1 kinds alone: every one needs at least one new primitive, so no Strategy Lab card can be backtested through the shared decision path (P12 law S5) until a human-reviewed release adds them (CANON E13). Wave 1 needs: CHANNEL_EXIT, MOVING_AVERAGE, N_BAR_RETURN.

Gaps in the order the queue first needs them as core:

| Gap | First queue # (core) | Drafts needing it (core / arm only) | E13 | Owner | What is missing |
|---|---|---|---|---|---|
| CHANNEL_EXIT | 1 | 1 / 0 | yes | E13 list (CANON.md E13; P10 AMENDMENT 1) | exit on a close beyond the opposite N-bar channel (channel_exit) |
| N_BAR_RETURN | 2 | 4 / 1 | no | CIQ-IND-00 formula registry (ALREADY PLANNED) | return over n closed bars or days; P3 RETURN allows window_s <= 14400 s only |
| MOVING_AVERAGE | 3 | 8 / 4 | no | CIQ-IND-00 formula registry (ALREADY PLANNED) | SMA and EMA values, slopes and crosses |
| ADX_ER | 5 | 3 / 1 | no | CIQ-REG-01 (ADOPT) | raw ADX, DMI and efficiency-ratio thresholds; S3 REGIME_IS gives regime labels only |
| MULTI_STATE_PLAN | 6 | 12 / 4 | yes | E13 list (multi-state plans) | plans with more stages than ARM then TRIGGER (armed event, confirmation, then entry) |
| TIMEFRAME_OUTSIDE_TV1 | 6 | 2 / 8 | no | P10 PLAN 6.6 (tf 1m..1d only) | closed bars outside the TV v1 tf set (1w, 3d, 1M) |
| VSA_EVENT | 6 | 24 / 5 | yes | E13 list; the VWV family rules | named VSA and Wyckoff event predicates and background flags (vsa_event) |
| BREAK_STATE | 7 | 26 / 2 | yes | SS-03 (ADOPT); E13 list | close-confirmed BREAK_UP / BREAK_DOWN of a reference level with the SS-03 filter |
| FAILED_BREAK | 7 | 5 / 1 | yes | SS-03 (ADOPT); E13 list | FAILED_BREAK: a close back through a broken level within N bars (state or exit) |
| PATTERN_EVENT | 7 | 20 / 0 | no | SS-04, SS-06 (ADOPT, FEAT-SS detector library) | chart-pattern detector events with frozen geometry (detector output contract, overlap resolver, line and curve fits) |
| SWING_PIVOT | 7 | 39 / 7 | no | SS-01 (ADOPT, FEAT-SS detector library) | causal confirmed swing pivots (ATR zigzag, fractal, percent reversal) with confirm_time |
| RANGE_BOX | 9 | 9 / 3 | no | SS-22 (ADOPT) | the frozen point-in-time range object (U, Lw, Hgt) as a trigger reference; S6 RANGE_STATE is a state, not the frozen bounds |
| BAR_PRIMITIVES | 12 | 29 / 2 | yes | VWV-P01 (ADOPT); E13 names close location, spread ratio, volume class and LV2 | bar primitives: close location, spread ratio, volume class, LV2, bar direction, ranks |
| ROM | 12 | 3 / 0 | yes | VWV-T02; E13 list | reversal of movement (rom) |
| SIG_BAR | 12 | 5 / 1 | yes | VWV-T01; E13 list | significant bar (sig_bar) |
| WEIS_WAVE | 12 | 9 / 0 | no | VWV-P02 (ADOPT) | Weis wave builder and wave effort (wave volume, length, duration, speed) |
| WYCKOFF_STATE | 12 | 8 / 6 | yes | VWV-Y01; E13 list (VWV-Y01 state predicates) | VWV-Y01 Wyckoff phase-state predicates |
| BARS_SINCE | 15 | 26 / 5 | yes | E13 list | event recency and multi-bar windows (bars_since; confirmation within k bars; expiry) |
| TEST_BAR | 17 | 7 / 1 | yes | VWV-S03; E13 list | No Supply / test bar (test_bar) |
| CANDLE_PATTERN | 22 | 17 / 6 | no | CIQ-CND-00, CIQ-CND-04 (ADOPT) | candle anatomy, size and context classes and named candle-pattern predicates |
| CROSS_LINEAGE_VETO | 31 | 4 / 3 | no | P10 PLAN 6.6 implicit guards G1-G10 | a rule that blocks or tightens other lineages' plans; TV v1 has no lineage-defined guard |
| VOL_BANDS | 35 | 2 / 1 | no | CIQ-IND-00 formula registry (ALREADY PLANNED) | Keltner, Bollinger and STARC bands and the Bollinger bandwidth |
| ROLLING_PERCENTILE | 36 | 7 / 7 | no | CIQ-IND-00 formula registry | thresholds from causal rolling percentiles or ranks; TV v1 values are fixed decimal strings |
| TRENDLINE | 43 | 6 / 16 | no | SS-13, SS-14 (Lab candidates themselves) | causal trend lines, channels and the channel position p from confirmed pivots |
| LEVEL_REGISTRY | 54 | 6 / 5 | no | SS-09 (Lab candidate itself) and the T083 level sources | point-in-time support and resistance levels and zones as trigger references |
| OSCILLATOR | 68 | 8 / 5 | no | CIQ-IND-00 with the CIQ-OSC-00 plan validator (ADOPT) | RSI, stochastic, CCI, ROC, MACD and PPO, Parabolic SAR, DMI |
| PNF_RENKO | 74 | 3 / 0 | no | SS-19, SS-20 | point-and-figure or renko box, column and count state |
| RULE_SIZE_MODIFIER | 80 | 3 / 2 | no | P10 PLAN 6.6b; the M§72 D-08 slot | a code-rule downward size factor; TV v1 size factors come only from the brains' arming |
| STATISTICAL_MODEL | 82 | 1 / 0 | no | VWV-Y03 | a fitted classifier output used as a predicate |
| CYCLE_ESTIMATOR | 94 | 1 / 0 | no | CIQ-CYC-01 | dominant-period estimator for indicator lengths |
| REGIME_PARAM_SETS | 107 | 1 / 0 | no | CIQ-QNT-01 (canon: needs a regime-conditional parameter primitive) | regime-conditional parameter-set lookup |
| LONG_SHORT_RATIO | 110 | 1 / 1 | no | DRV-01, DRV-02 (our own recordings) | account and top-trader long/short ratios |
| FORMULA_UNVERIFIED | 111 | 1 / 0 | no | DRV-06 (BLOCKED) | no verified formula exists, so nothing can be coded |
| ADDS_TO_WINNERS | - | 0 / 6 | no | RX-04 (ALREADY PLANNED); P10 PLAN 6.6 max_entries | more than one entry per plan (TV v1 max_entries = 1); adds only to winners within the original risk budget |
| ROUND_NUMBER_GRID | - | 2 / 1 | no | SS-10 (ALREADY PLANNED, MI-F16) | round-number grid levels and the distance to them |
| VOLUME_PROFILE | - | 1 / 1 | no | SS-54 (ALREADY PLANNED, T083, MI-F02) | volume-profile, VWAP and Market Profile levels |

Cumulative release plan by wave (each row lists only gaps not needed by an earlier wave):

| Wave | Drafts | New core gaps to close before any draft of the wave can run |
|---|---|---|
| 1 | 4 | CHANNEL_EXIT, MOVING_AVERAGE, N_BAR_RETURN |
| 2 | 2 | ADX_ER, MULTI_STATE_PLAN, TIMEFRAME_OUTSIDE_TV1, VSA_EVENT |
| 3 | 20 | BARS_SINCE, BAR_PRIMITIVES, BREAK_STATE, CANDLE_PATTERN, FAILED_BREAK, PATTERN_EVENT, RANGE_BOX, ROM, SIG_BAR, SWING_PIVOT, TEST_BAR, WEIS_WAVE, WYCKOFF_STATE |
| 4 | 12 | CROSS_LINEAGE_VETO, ROLLING_PERCENTILE, VOL_BANDS |
| 5 | 31 | LEVEL_REGISTRY, OSCILLATOR, TRENDLINE |
| 6 | 29 | CYCLE_ESTIMATOR, PNF_RENKO, RULE_SIZE_MODIFIER, STATISTICAL_MODEL |
| 7 | 9 | REGIME_PARAM_SETS |
| 8 | 3 | LONG_SHORT_RATIO |
| 9 | 1 | FORMULA_UNVERIFIED |

## 6. The 211 STRATEGY-LAB CANDIDATE cards

- Cards with batch verdict STRATEGY-LAB CANDIDATE: 211 (batches 1-8).
- Their canonical home verdicts: {'ADOPT': 6, 'ALREADY PLANNED': 3, 'STRATEGY-LAB CANDIDATE': 202}.
- Carried as home cards (with their test_rule) by the queued drafts: 202; by a companion draft: 1 (W6-S15).
- Carried by no draft as a home card (an ADOPT or ALREADY PLANNED home without a Lab row of its own): 8, carried verbatim (test_rule, pages, warnings, canon home and verdict, draft parse status) by `A1-NOT-QUEUED-LAB-CARDS.json` with queue status NOT_QUEUED, below.
- The drafts also carry 66 home cards whose batch verdict was not STRATEGY-LAB CANDIDATE (priors, rejected arms, adopted parts the canon merged in).
- Every cited card row carries its test_rule and pages too, with `hypothesis_row_owner` naming the one file that loads it as a hypothesis row.

| Card | Batch | Canonical home | Home verdict | Home ledger (canon text) | Cited by drafts | Parse |
|---|---|---|---|---|---|---|
| W6-F04 | 6 | CIQ-REG-03 | ADOPT | L-REGIME | `006-VWV-G01.json` | REFUSED |
| WYK-G02 | 7 | VWV-G03 | ADOPT | VWV / sub-ledger VWV-G03 ; links T007, T011, D-08 | - | REFUSED |
| B7P3-09 | 7 | CIQ-VAL-01 | ADOPT | Not a ledger: a CI gate in the Phase 12 backtester. | `012-VWV-Y01.json` | NOT_APPLICABLE |
| B8-R08 | 8 | SS-05 | ADOPT | TB8-a features; filter trials in T165 | `054-SS-12.json` | REFUSED |
| B8-P03-88 | 8 | SS-07 | ADOPT | TB8-a template; exit arms counted in each consumer's ledger | - | REFUSED |
| B8P02-29 | 8 | SS-07 | ADOPT | TB8-a template; exit arms counted in each consumer's ledger | - | REFUSED |
| B8-P01-014 | 8 | CIQ-REG-05 | ALREADY PLANNED | T032 ledger | - | REFUSED |
| B8P10-62 | 8 | CIQ-REG-05 | ALREADY PLANNED | T032 ledger | - | REFUSED |

These cards follow the canon: an ADOPT home makes them a measurement or filter (never a trade by itself); an ALREADY PLANNED home keeps them in that rule's ledger (W6-S15 is carried by companion `C1-VWV-E01.json`). Their trials, if run, count in the home's ledger; none is queued twice.

## 7. Defaults these drafts take (each can be changed by the lead or the user)

1. Product scope: Binance USD-M crypto perpetuals (primary) and COIN-M perpetuals (secondary, VIRTUAL_WALLET in BACKTEST); futures only by default (readme 2026-10-23, FV-L1); a lineage passes only for the products it was tested on (FV 8.3). VWV drafts report and gate COIN-M as its own group and use the VWV-M02 T1/T2 tiers with listing-age floors.
1a. Test protocol: every draft carries the general CIQ-VAL rules plus its family addendum (CANON E6), copied verbatim: SS-08 for swing structure (timeframes 1d primary, 4h secondary, 1h cost-stress only, 1w only for weekly patterns; RAW/VOL and day-count arms; its trial unit), VWV-M02 for volume/Wyckoff/VSA, CIQ-CND-07 for candles (Stage 1 event study before Stage 2; n_eff >= 300 per family x timeframe). Timeframes the rule itself names win over the family default.
2. Dated futures and TradFi perpetuals are excluded from the card universes (same underlyings; session breaks break the 24/7 candle and gap conventions). Each needs its own registration.
3. Window and splits: CANON E8 as taken by P12 AMENDMENT 1: DEV before 2025-10-01, one final holdout from 2025-10-01 looked at once, rolling walk-forward 12 months train / 3 months test inside DEV, CPCV(10, 2) with purge and embargo.
4. Cross-venue confirmation over Bybit, OKX and Kraken (Kraken never confirms alone); CONFIRMED / BINANCE_ONLY / OTHER_VENUE_CANDIDATE as in P12 AMENDMENT 1.
5. On a pass: live at PROBATION (m_state 0.5) only while armed by the brains (P12 AMENDMENT 1, P4 AMENDMENT 3); the canon's 'then PAPER as a Challenger' gate step is superseded (paper and shadow run in parallel).
6. Seeds: `master_seed_hex` = first 16 hex digits of sha256(schema | canonical id); lab_rng streams keyed by (seed, experiment, trial, purpose).
7. Wave 1 grids are written out (`grid.structured`) from the canon arm settings; every other draft keeps the canon arms as text until its ParamSpecs exist.
8. Wave 8 (open interest, funding, long/short): our own recordings, shadow first; the proposed once-only holdout is the newest 3 months of the recorded window.

## 8. Open points for the lead

1. Granularity: P12 BT8 and BT16 item 8 speak of registering "the 211 knowledge-card hypotheses" with a parse status. The canon (2026-10-15, bound into P12 by AMENDMENT 1) merged them into 111 candidates so each trial is counted once. These drafts are one per canonical rule and carry every card; recommended as the BT8 registration unit. P10 OP12 `cards.py` loads LAB cards as hypothesis rows: the 9 LAB cards with a non-Lab canonical home (W6-S15 in companion C1 and the 8 of section 6, carried by `A1-NOT-QUEUED-LAB-CARDS.json` as NOT_QUEUED) should follow that home, or they are queued twice.
2. Walk-forward windows: CANON E8 (12 months / 3 months, every family) against the P12 4.5 class table, which differs for class B (1h: 180/30/30 d) and class D (1d: anchored from 730 d, 180 d test). The drafts follow P12 AMENDMENT 1 (E8); `lab.wf.<class>.*` are human-owned keys. E8 itself still needs the GOVERN owner's sign-off.
3. Wave 8 data: the canon waits for 6-12 months of our own recordings, but the P12 Stage 2 archive already holds 12 months of daily `metrics` (open interest and long/short ratios; columns UNVERIFIED until the BT5 header check). Using it would start wave 8 earlier; the lead decides. The recorded-window holdout (newest 3 months) needs sign-off.
4. The same rule lives in two places: SS-17 and P10 lineage `buc01_turtle20`; SS-24 and `crp4_range_revert` (= SL-C5, BT16 item 6); DRV-03 and `b4r24_crowding`. Their trials must be counted once (one ledger row per (spec_hash, window, universe)).
5. TV v1 has no 1w timeframe: VWV-G01's S4h stack, SS-39 (weekly pipes) and several arms read 1w bars (gap TIMEFRAME_OUTSIDE_TV1). Either append 1w to the tf enum in the E13 release or drop those arms before registration.
6. The parse mapping is the engineer's draft reading; the BT8/BT16 parser against the merged plan_vocab is authoritative. `src/trader_domain/plan_vocab.py` now exists uncommitted in the worktree (OP6 lane E) and agrees with the draft's kinds, codes, BarFrame and WINDOWS_S (checked by `check_drafts.py`); re-run the parse when it is merged. S3 REGIME_IS and S7 COMPRESSION are listed as used where the canon defines its own regime or squeeze; their semantics must be checked against the canon definitions.
7. Nothing needs registering in a tracked file now (data only). When P12 BT1 lands `lab_spec.ExperimentSpec`, a converter maps these fields (section 9); no new module, contract row or architecture rule is implied by these drafts.
8. CPCV: the general CIQ-VAL-03 names CPCV (6 groups, 2 test) for PBO; the drafts follow P12 4.5 (N 10, k 2, with N >= 6 as the fallback floor).
9. Timeframes outside a family addendum: no addendum names timeframes for the trend/momentum, oscillator, band, regime, exit, cycle, quant and derivatives rules (CANON E6); their drafts take the timeframes their own definition or arms name. Drafts naming none (the lead sets them before registration): `035-CIQ-VOL-01.json`, `036-CIQ-VOL-02.json`, `090-CIQ-OSC-02.json`, `091-CIQ-OSC-03.json`, `092-CIQ-OSC-04.json`, `110-DRV-05.json`.
10. Shared conventions: canon `shared.conventions` is the VWV family block. The drafts carry it in `definition_conventions` as INHERITED for VWV and as REFERENCE elsewhere, with the family's own values winning (SS-08 and CIQ-CND-07 timeframes, the CIQ-CND-00 candle buf, the RX-02 structural-stop buffer). Whether stop_entry_delta reaches non-VWV rules is for the lead to confirm.
11. Deflation: the union T162 + T165 (CANON E2, written for breakout-type rules) is applied to every T162 and T165 rule, a superset that never loosens; SS-24's ledger text names 'T029 / T069': the drafts deflate over T069 (proposed) and leave the T029 sharing to the lead.

## 9. Field glossary (maps to P12 4.2 `lab_spec.ExperimentSpec`)

| Field | Content |
|---|---|
| `schema, draft_id, file, status, origin` | header; origin = KNOWLEDGE (P12 BT1 Origin) |
| `queue` | position, wave, order source, preconditions, stages (canon testing order) |
| `rule` | the canonical rule: id, name, family, kind, side, evidence, brain card |
| `hypothesis` | role, H1, H0, verdict values (ExperimentSpec: hypothesis) |
| `rule_spec_ref` | the Phases 10-11 RuleSpec and ParamSpec by hash (pending) |
| `definition` | the canon definition verbatim (inputs, units, rule, look-ahead guard) |
| `definition_conventions` | canon shared.conventions and shared.safety with the family's scope and overrides |
| `test_protocol` | CANON E6 layering: the general CIQ-VAL clauses and the family addendum, verbatim |
| `parse` | draft parse status against TV v1 with the named gaps (BT8 parse status) |
| `grid` | canon arms, structured wave 1 grids with canon quotes, family arms, trial rule and its source (ExperimentSpec: grid) |
| `ledger` | family ledger, deflation scopes per arm with canon quotes, global DSR |
| `universe_rule` | point-in-time product scope, eligibility, tiers, family timeframes, cross-venue |
| `window, split_plan` | DEV, final holdout, walk-forward, CPCV (ExperimentSpec: window, SplitPlan) |
| `costs, comparators` | CM-1 and FM2 STRESS; the rule's comparators and twins |
| `success_keys` | promo.lab.* cited, family requirements, canon gate, FM2, crash suite, cross-venue, capacity |
| `risk_guard` | the rule's guard plus the Phase 4 sizing and no-martingale laws |
| `model_versions, seeds, labels` | bound at registration; lab_rng seed; S8 labels |
| `cards` | home cards with test_rule (hypothesis rows) and cited cards with test_rule, pages and hypothesis_row_owner |
| `canon_notes, provenance` | open issues, disagreements, input hashes, plan citations |
| `draft_hash_sha256` | SHA-256 of the canonical JSON of the draft without this field |
