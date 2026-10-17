# Consolidated rules: candles, indicators and quant methods

- **Date:** 2026-10-15. **Family:** `candles-indicators-quant`. Full records: `candles-indicators-quant.json` (same folder).
- **Inputs:** BATCH-1 to BATCH-8 reports and card files, and TRIAGE.md. Read-only: nothing else was edited.
- **Counts:** 71 canonical rules (ADOPT 18, ALREADY PLANNED 12, KNOWLEDGE ONLY 4, REJECT 5, STRATEGY-LAB CANDIDATE 32); 201 named variants; 195 cards cited; 76 cards moved to other families; 18 conflicts resolved, 8 unresolved.
- **Costs every trading rule must clear (CM-1):** about 12 bps per round trip on BTC and about 35 bps on the median pair at 10k notional, plus funding. BATCH-3's 15 bps estimate is superseded.
- **Comparators (COMP-STD, CIQ-VAL-02):** cash, buy-and-hold / short-and-hold at matched volatility, matched random entries, T162 Donchian, COMP-TSMOM (sign r_28d and 20/60-bar, beat both), COMP-PMA; plus the rule's own twins.
- **Risk:** no rule raises risk or touches a user-owned limit; every adding or averaging-down spec is a rejected arm or a moved risk card (M§26).

## Canonical rules

| Id | Rule | Verdict | Evidence | Primary sources | Ledger |
|---|---|---|---|---|---|
| CIQ-VAL-01 | Point-in-time integrity: leakage, staleness and event-time tests | ADOPT | strong | ratia-07 | none |
| CIQ-VAL-02 | Benchmarks and the comparator set every Lab rule must beat | ADOPT | moderate | ratia-08 | none |
| CIQ-VAL-03 | One trial ledger per family, pre-registration and multiple-testing control | ADOPT | strong | ratia-17 | defines the ledgers |
| CIQ-VAL-04 | Walk-forward splits, the shared holdout and regime coverage | AP | strong | ratia-16 | none |
| CIQ-VAL-05 | Sample-size floors, dependence and effective N | AP | strong | CHAN2E-07 | none |
| CIQ-VAL-06 | Cost, fill and funding model for every backtest | AP | strong | CM-1 (BATCH-7 §6.8) | none |
| CIQ-VAL-07 | Robustness checks and mandatory report rows | ADOPT | strong | BUC-05 | none |
| CIQ-VAL-08 | Crash replay and the promotion path | AP | strong | BATCH-1 §7.0 | none |
| CIQ-VAL-09 | Golden tests, objectivity and fully encodable rules | ADOPT | strong | CHAN2E-08 | none |
| CIQ-VAL-10 | The brains' role: metalabeling validated setups, never direction calls | ADOPT | weak | CHAN2E-01 | none |
| CIQ-VAL-11 | Alpha decay and pre-committed retirement | AP | weak | CHAN2E-03 | none |
| CIQ-VAL-12 | Plausibility checklist, simplicity first and crypto data pitfalls | AP | weak | CHAN2E-06 | none |
| CIQ-QNT-01 | Conditional Parameter Optimization: regime-selected parameter sets | LAB | weak | CHAN2E-15 | L-REGIME |
| CIQ-QNT-02 | Kelly sizing input: fractional Kelly on the lower confidence bound only | AP | moderate | CHAN2E-14 | none |
| CIQ-KNW-01 | What the batch-1 theses' indicator tests do and do not show | KO | weak | ratia-01 | none |
| CIQ-KNW-02 | Evidence on classical indicators and chart reading from systematic tests | KO | moderate | M2-77 | none |
| CIQ-IND-00 | Indicator formula registry and pinned constants | AP | strong | BUC-19 | none |
| CIQ-IND-01 | Multi-timeframe confirmation and naming the trend degree in every plan | AP | weak | NIS-X11 | none |
| CIQ-IND-02 | Floor-pivot intraday timing (session pivot points) | KO | weak | B4-R44 | none |
| CIQ-TRD-01 | T162 Donchian / Turtle channel breakout | LAB | weak | BUC-01, BUC-02 | L-T162 |
| CIQ-TRD-02 | T162c: adding to winning trend positions only | LAB | weak | BUC-10 | L-T162 |
| CIQ-TRD-03 | Zweig/Davis percent-reversal trend model | LAB | weak | B4-R50 | L-T162 |
| CIQ-MOM-01 | Time-series momentum (TSMOM) and the COMP-TSMOM comparator | LAB | moderate | B4-R32 | L-TB4b |
| CIQ-MOM-02 | Price relative to its moving average (PMA) and the COMP-PMA comparator | LAB | moderate | B8-R00 | L-TB4b |
| CIQ-MA-01 | Moving-average crossover family (single, double, triple) | LAB | moderate | B4-R28 | L-TB4b |
| CIQ-VOL-01 | Volatility bands: Keltner follow, Bollinger fade in ranges, STARC no-chase | LAB | weak | B4-R30 | L-T162 / L-T110 |
| CIQ-VOL-02 | Volatility compression then expansion breakout | LAB | weak | W5-R14 | L-T110 |
| CIQ-REG-01 | Trend/range regime inputs: ADX/DMI and the efficiency ratio | ADOPT | moderate | B4-R41, B4-R31 | Feature |
| CIQ-REG-02 | Regime gate for trend and mean-reversion rules, and strategy switching | LAB | moderate | B4-R41 | L-REGIME |
| CIQ-REG-03 | Directional trend state and the major-trend label (one state, many registered arms) | ADOPT | moderate | NIS-C01 | L-REGIME |
| CIQ-REG-04 | Universe breadth across the crypto perpetuals | ADOPT | weak | B4-R46 | Feature |
| CIQ-REG-05 | Relative strength against BTC and sector baskets | AP | moderate | B4-R45 | T032 ledger |
| CIQ-REG-06 | Intermarket context from TradFi perpetuals and rates | AP | weak | B4-R53 | T040 feature |
| CIQ-CYC-01 | Cycle-tuned indicator lengths and crest translation (causal only) | LAB | weak | B4-R48 | L-T046 |
| CIQ-CYC-02 | Cycles, seasonals, Fibonacci time counts, lunar and calendar lore | REJECT | strong | B4P5-33 | none |
| CIQ-OSC-00 | Oscillators come second to the trend: the plan validator | ADOPT | moderate | B4-R35 | none |
| CIQ-OSC-01 | Oscillator extremes: re-cross mean reversion in ranges (T069) | LAB | weak | B4-R34, B4-R36 | L-T069 |
| CIQ-OSC-02 | With-trend oscillator signals: RSI midline and CCI breakout | LAB | weak | B4-R34, B4-R36 | L-T069 |
| CIQ-OSC-03 | Divergences and failure swings, built causally | LAB | weak | B4-R33 | L-T069 |
| CIQ-OSC-04 | MACD and PPO only as an ablation against the EMA stack | LAB | weak | B4-R37 | L-TB4b |
| CIQ-EXIT-01 | Indicator-based exit overlays: Parabolic trail, histogram turn, mature-trend divergence | LAB | weak | B4-R41 | T006 exit-variant ledger |
| CIQ-CND-00 | Candle anatomy, size classes and pattern data hygiene | ADOPT | strong | NIS-C00 | Feature |
| CIQ-CND-01 | Descriptive candle and bar flags (context only, never triggers) | ADOPT | weak | NIS-S01, NIS-S02, NIS-S04, NIS-S12 | Feature |
| CIQ-CND-02 | Key reversal / outside reversal bar as one counted candle setting | LAB | weak | W5-R13 | L-CANDLE |
| CIQ-CND-03 | Close-push guard (night and morning attacks): detection only | ADOPT | weak | NIS-C09 | Feature |
| CIQ-CND-04 | Candle context gate and action mapping (with-trend opens, counter-trend reduce only) | ADOPT | moderate | NIS-C01, NIS-C02 | L-CANDLE |
| CIQ-CND-05 | Candle signal timing, entry modes and stops | AP | strong | NIS-C03 | L-CANDLE |
| CIQ-CND-06 | Candle entry vetoes and exit-only targets | ADOPT | moderate | NIS-C07, NIS-M05 | L-CANDLE |
| CIQ-CND-07 | Candle-family test protocol additions | ADOPT | strong | NIS-C04 | L-CANDLE |
| CIQ-CND-08 | 24/7 gap translation and the count-only registry of gap patterns | ADOPT | strong | NIS-C06, NIS-NA01 | Registry |
| CIQ-CND-09 | Counterattack-line substitute (intrabar early-excursion version) | REJECT | strong | NIS-D09 | none |
| CIQ-CND-10 | Separating-lines substitute | REJECT | strong | NIS-D10 | none |
| CIQ-CND-11 | Dumpling-top and frypan-bottom substitute | REJECT | moderate | NIS-T10 | none |
| CIQ-CND-12 | Umbrella line: hammer and hanging man (with the dragonfly arm) | LAB | weak (positive claims); moderate negative prior (BUC-14) | NIS-S07, NIS-S08 | L-CANDLE |
| CIQ-CND-13 | Inverted umbrella: shooting star and inverted hammer (with the gravestone arm) | LAB | weak | NIS-S09, NIS-S10 | L-CANDLE |
| CIQ-CND-14 | Engulfing pattern (bullish and bearish, with three-outside arms) | LAB | weak | NIS-D01, NIS-D02 | L-CANDLE |
| CIQ-CND-15 | Harami and harami cross (with three-inside arms) | LAB | weak | NIS-D06 | L-CANDLE |
| CIQ-CND-16 | Penetration two-bar patterns: dark-cloud cover and piercing (24/7 translations) | LAB | weak | NIS-D03, NIS-D04 | L-CANDLE |
| CIQ-CND-17 | Morning and evening stars (24/7 translations, doji-star classes) | LAB | weak | NIS-T01, NIS-T02 | L-CANDLE |
| CIQ-CND-18 | Three-bar runs: three black crows and three white soldiers | LAB | weak | NIS-T03, NIS-T04 | L-CANDLE |
| CIQ-CND-19 | Advance block and stalled pattern: exit-only overlay on longs | LAB | weak | NIS-T05 | L-CANDLE |
| CIQ-CND-20 | Doji after a tall white candle or at a new high close | LAB | weak | NIS-S03 | L-CANDLE |
| CIQ-CND-21 | Rising and falling three methods | LAB | weak | NIS-T11 | L-CANDLE |
| CIQ-CND-22 | Tower top and tower bottom | LAB | weak | NIS-T09 | L-CANDLE |
| CIQ-CND-23 | Candles at moving averages | LAB | weak | NIS-X06 | L-CANDLE |
| CIQ-CND-24 | Long exit on overbought plus a confirmed bearish candle | LAB | weak | NIS-X09 | L-CANDLE |
| CIQ-CND-25 | Window and impulse-zone proxies (literal windows conditional) | LAB | weak | NIS-W02, NIS-W01 | L-WINDOW |
| CIQ-CND-26 | Oscillator-filtered candle patterns (Morris) | LAB | weak | B4-R39 | L-CANDLE |
| CIQ-CND-27 | Evidence on candlestick patterns | KO | moderate | NIS-EVID-01 | none |
| CIQ-CND-28 | Rejected candle claims | REJECT | weak | NIS1-002 | none |
| CIQ-CND-29 | Named candle patterns are hypotheses until the Lab validates them | ADOPT | strong | NIS-BRAIN-01 | none |

## Moved to other families

| Family | Cards |
|---|---|
| chart-patterns (or swing-structure if the integrator merges them) | NIS-T07, NIS-T08, NIS-M01, NIS-M02, NIS-M03, NIS-M04, B4-R07, B4-R17, B4-R18, B4-R19, B4-R20, B4-R21, B4-R38, M2-36, M2-50, M2-55, M4-054 |
| data-quality-infra | ratia-23, BUC-40 |
| levels-support-resistance (or swing-structure) | NIS-C05, NIS-C08, NIS-D08, NIS-X01, NIS-X02, NIS-X03, NIS-X10, B4-R08, B4-R09, B4-R10, B4-R49 |
| open-interest-positioning-derivatives | B4-R04, B4-R23, B4-R24, B4-R25, B4-R27, B4-R47, B4-R51, MUR3-036 |
| risk-execution | ratia-10, ratia-11, ratia-21, BUC-07, BUC-09, BUC-15, BUC-16, BUC-17, BUC-18, B4-R42, B4-R43, MUR1-07, MUR1-08, B4P5-53, B4P5-59, M6-74 |
| swing-structure | NIS-X04, NIS-X05, B4-R01, B4-R02, B4-R05, B4-R06, B4-R11, B4-R12, B4-R13, B4-R14, B4-R40, MUR1-36, M2-17, M2-75, MUR3-048, B4P5-16 |
| volume-vsa-wyckoff | NIS-V01, NIS-V03, NIS-V04, B4-R03, B4-R22, B4-R26 |

## Unresolved conflicts

1. **Ledger id collisions T163 and T164.** BATCH-3 proposes T163 (candles) and T164 (window zones); BATCH-7 proposes T163 (Wyckoff); BATCH-2 and BATCH-6 use T164 (VSA); BATCH-8 still calls the window ledger 'T164'. Needs: The TRIAGE integrator assigns numbers. This file uses placeholders L-CANDLE and L-WINDOW.
2. **One canonical trend/regime state.** At least twelve definitions: NIS-C01 CTX/MAJ/RANGE (ER20 < 0.30), B4-R05 pivots, B4-R41/R31 ADX and ER10, B4-R35 RANGE (ADX < 20 falling, ER <= 0.15), B4-R34 SMA200, B4-R39 SMA10, VSA-G01 EMA20/50 and EMA8/21, LAB-W5 EMA50 > EMA200, BATCH-7 pivots + EMA50 slope + 8 ATR range, B8-R02 trend_N vs sig sqrt(N), B8-R05 BTC SMA200, B4-R28 SMA40w. Needs: The T016 / CIQ-REG-02 ablation must pick the production state; until then 'with-trend' splits are not comparable across families.
3. **Walk-forward windows and the shared final holdout.** NIS-C04 18m/6m with the last 12 months held out; VP-1 / LP / B4-R00 12m/3m with the last 9-12 months; LAB-W5 12m/3m with a fixed holdout from 2025-10-01. Needs: One shared fixed-date holdout decided by the LR owner (GOVERN); recommended 2025-10-01 to end of data.
4. **Timing of the 2025-10-10 crash replay.** LAB-W5 runs it only at holdout time; BATCH-1, VP-1 and B8-R00 list it among development replays. Needs: If the shared holdout contains 2025-10-10, every family defers that replay to holdout time.
5. **PAPER minimum length.** NIS-C04: at least 60 days or 100 signals; B4-R00: the formaliser's 8 weeks or 30 trades as a floor inside PAPER. Needs: The LR 8.3 / M§77 owner's value governs; neither batch value may shorten it.
6. **Price-to-MA comparator lookback.** B8-R00 names the comparator (Detzel et al. 2021) but fixes neither n nor scaling. Needs: Freeze n before the first Stage-2 pattern run; this merge proposes n = 20 daily bars with arms 50/100/200.
7. **Zero-range bar close location (cross-family).** VSA-P0: CLV = NULL and the window returns NULL; BATCH-7: CLV = 0.5; NIS-C00 requires R > 0 for a doji. Needs: One convention from the volume-family owner; candle rules treat the bar as void meanwhile.
8. **Relative-volume baseline (cross-family).** NIS-C00 20-bar median (8-week hour-of-week below 1h); VSA-P0 / BATCH-6 30-bar mean with a 12-week hour-of-week factor; B4-R03 / BATCH-7 8-week hour-of-week median, 50-bar median above 1h. Needs: The volume family freezes one baseline; candle volume strata and the hammer V02 switch consume it.

## Resolved conflicts (short)

- **Hammer / shooting-star verdict:** Both hold at specification level: Bucek's 1:1-target spec is a rejected arm and BUC-14 is the negative prior; Nison's definitions stay low-priority Lab candidates.
- **RSI:** RSI is a planned context feature; the RANGE-only re-cross rule is a Lab arm in T069; Ratia's coded averaging-down form is a rejected arm.
- **MACD:** No standalone MACD trigger; MACD enters only if its ablation beats the MI-F01 EMA stack (BATCH-1 §6).
- **Bollinger:** Ratia's every-bar fade is a rejected arm; the fade runs only in RANGE with one entry and a stop; the squeeze is a compression arm.
- **Moving-average crossovers:** The rejected and invalid items are broken specifications, not evidence about the family; MAs are tested only as the Tier 1 trend baseline and comparator.
- **Compression family verdict:** The home (compress_exp / T110 / M§33) is planned; every new arm is a counted Lab trial.
- **Bar-reversal detectors:** Flags ADOPT as features; only Weis's C4 key reversal is a tradable Lab setting.
- **Gaps and gap patterns:** Count-only registry and data check ADOPT; every gap pattern REJECT as a trading rule; reopen floor is the stricter >= 300 data-checked events.
- **Oscillator context verdict:** Compatible: the validator only blocks, so ADOPT; clause 2 (EARLY_TREND) stays a Lab ablation.
- **Cost hurdle:** CM-1 governs (used by batches 2, 4, 5, 6, 7, 8 and the TRIAGE probes); BATCH-3's figure omits book-walk impact and is superseded.
- **Stop-fill slippage multiplier:** 2x is the shared default so comparators stay comparable; 3x runs as a stress arm for every family.
- **Fill latency:** CM-1 default (the later fill); 100-500 ms as a sensitivity arm.
- **Zero-volume bar:** Stricter rule for new entries: the bar voids every window that touches it and blocks new entries on that symbol and timeframe until the window refills; thin symbols stay an MI-F14 admission matter.
- **Crash-replay dates:** Union of all five (stricter).
- **TSMOM comparator specification:** Both are frozen comparator arms and a candidate must beat both.
- **Sample-size floors:** Compatible floors; each applies where it fits and the gate uses the most conservative effective N.
- **Day-count translation:** Consistent (different source units); both translations are pre-registered and counted.
- **Candle test order:** Settled in BATCH-3: Tier B for D03/D04 and T11, Tier C for W02.

## ملخص للمستخدم

- جمعتُ قواعد الشموع اليابانية والمؤشرات والمتوسطات والزخم وحالة السوق وطرق الاختبار من الدفعات الثماني في 71 قاعدة موحّدة، لكل إشارة قاعدة واحدة بتعريف رقمي لا ينظر إلى المستقبل، ومصادرها وصفحاتها في كل دفعة.
- الأحكام: 18 معتمدة (قياسات وفحوص فقط)، 12 مخطط لها، 32 مرشحة للمختبر، 4 معرفة فقط، 5 مرفوضة.
- كل قاعدة تداول يجب أن تتغلب على اختراق Donchian وقاعدة الزخم وقاعدة السعر مقابل المتوسط والدخول العشوائي، وأن تغطي التكاليف: نحو 12 نقطة أساس للصفقة الكاملة على BTC ونحو 35 على الزوج المتوسط، مع التمويل.
- بقيت 8 تعارضات تحتاج قراراً من صاحب الوثائق أو نتيجة المختبر، أهمها: تعارض أرقام العائلات T163 وT164، وتعريف واحد لاتجاه السوق، وفترة الاختبار النهائية المشتركة.
- لا شيء هنا يرفع المخاطرة أو يغيّر حدودك، ولا مضاعفة بعد الخسارة ولا إضافة إلى صفقة خاسرة.
