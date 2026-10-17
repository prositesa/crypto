# Knowledge batch 4: Murphy, Technical Analysis of the Financial Markets (1999), judged against our bot

- **Date:** 2026-10-15. Private copies of the source are kept under `.cache/knowledge/sources/batch-4/` as seven part files.
- **The document:** John J. Murphy, *Technical Analysis of the Financial Markets: A Comprehensive Guide to Trading Methods and Applications*, New York Institute of Finance, 1999, ISBN 0-7352-0066-1.
  - It is the revised edition of Murphy's 1985/86 futures-market book.
  - Contributed chapters: Ch.12 candlesticks (Greg Morris), App. A advanced indicators (T. Aspray), App. B Market Profile (D. Hynes), App. C building a system (F. Schutzman), App. D continuous futures (G. Morris).
  - About 574 PDF pages in seven part files: 1-90, 90-180, 180-270, 270-360, 360-450, 450-540 and 540-574. Each part's first page repeats the previous part's last page; seam pages were counted once.
- **Page citations.** Every "p.N" below is the book's printed page. Printed page = whole-book PDF page − 32 (book p.1 = PDF 33). Front matter uses roman numerals (pp.i-xxxi). Part 7 holds printed pp.508-542.
- **How this was made:**
  - Seven readers read every page, including all figures and captions, and listed 504 items: 61, 78, 85, 76, 82, 87 and 35 per part.
  - A rule writer merged them into 54 formal rules, B4-R00 to B4-R53.
  - A judge gave a verdict on all 504 items and 54 rules. A skeptic gave a verdict on every rule and on 29 claim items, and searched for systematic tests.
  - This writer reconciled the 24 points where they disagreed (section 3) and recounted every verdict from the final tables.
- **Card file:** `.cache/knowledge/cards-batch-4.json` holds 86 cards: one per formal rule (54) and 32 for items whose lesson no rule card carries. Section 9 maps the rest.
- **Consistency with earlier batches:**
  - TRIAGE.md (T001-T161) is unchanged. BATCH-1 proposed T162 (Donchian/Turtle). BATCH-7 proposed T163 (Wyckoff); BATCH-3 proposed T163-T165 (candle family, window zones, measured-move and pattern targets), so T163 is already claimed twice. BATCH-5 used placeholders.
  - Following BATCH-5, this batch proposes **placeholder families TB4-a to TB4-e** (section 6.12), to be numbered by whoever integrates the batches. TB4-a (chart patterns and levels) should merge with BATCH-3's proposed T165.
  - B4-R01 (the swing-pivot engine) is the same primitive as BATCH-7's WYK-F01 and BATCH-5's W5-P01 wave builder (a swing exists only from its confirmation) and merges into them.
  - BATCH-3 (Nison), BATCH-5 (Weis) and BATCH-7 (Wyckoff) exist and were checked for overlaps (section 4.6). BATCH-2 (Holmes VSA), BATCH-6 (Williams) and BATCH-8 (Bulkowski) have no batch file yet; "duplicate of batch 2" points at its source PDFs and at TRIAGE T036, T058 and T068.
  - Nothing here changes a user-owned limit or raises risk. M§26 (no martingale, no averaging down) and M§55 (NO_TRADE on bad data) stay intact.
  - The bot never manipulates a market. Stop-run, round-number and false-breakout ideas are used only to detect and avoid other traders' traps.
- **Files written:** only `BATCH-4.md` and `cards-batch-4.json`, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.
- **Copyright:** a third-party work for the user's private use. Everything below is in our own words, with at most one short quoted phrase per item, and every claim is cited to a page.

---

## 1. Summary

**What the book is.** The standard textbook of classical technical analysis. It covers:
- Dow theory, chart construction, trend, support and resistance, trendlines and channels, retracements and gaps (Ch.1-4);
- reversal and continuation patterns: head and shoulders, double and triple tops and bottoms, triangles, flags, pennants, wedges and rectangles (Ch.5-6);
- volume and open interest in futures, including the four price/OI rules (Ch.7);
- long-term charts, moving averages, Donchian channels and Bollinger Bands (Ch.8-9);
- oscillators: momentum, ROC, CCI, RSI, stochastics, %R and MACD, plus contrary opinion (Ch.10);
- point and figure, candlesticks, Elliott Wave, Fibonacci and time cycles (Ch.11-14);
- trading systems (Parabolic, DMI/ADX), money management and tactics (Ch.15-16);
- intermarket analysis, stock-market breadth and a checklist (Ch.17-19);
- appendices on the Demand Index, Herrick Payoff Index, STARC and Keltner bands, Market Profile, system building and continuous futures.

As a *specification* source it is the broadest in our library: almost every classical tool is defined here.

**The honest bottom line.** As evidence that any of it makes money, it is worth almost nothing.

1. **No statistics at all.** There are no hit rates, samples, costs or out-of-sample tests. Every example is a hand-picked chart, mostly US stocks and futures from 1996-98. The few numbers offered are gross and in-sample: Dow theory "caught 68%" of moves 1920-1975 (pp.31-32), and the Zweig/Davis 4% model showed PF 2.79 on a non-investable index (pp.502-503).
2. **Vague definitions.** "Peaks and troughs", a "significant" penetration, a "prominent" peak and a "decisive" close are never defined as algorithms. We pinned a causal pivot engine (B4-R01) and one breakout-filter grammar (B4-R02). Both store when a pivot was *confirmed*, so nothing looks ahead.
3. **What systematic tests say** (section 4.3):
   - trend following and time-series momentum have the best long-sample support (Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen 2017), and crypto shows time-series momentum too (Liu & Tsyvinski 2021);
   - moving-average and range-breakout rules worked on the DJIA before costs, then failed out of sample after 1986 once data snooping was corrected (Brock, Lakonishok & LeBaron 1992; Sullivan, Timmermann & White 1999; Bajgrowicz & Scaillet 2012);
   - chart patterns carry some information but no proven net profit (Lo, Mamaysky & Wang 2000; Chang & Osler 1999; Savin, Weller & Zvingelis 2007);
   - candlesticks, Bollinger fades and sentiment gauges were weak or negative after costs;
   - crypto rule tests found predictability mostly in early and bubble-period data, and Hudson & Urquhart (2021) found **no** out-of-sample predictability for BTC.
4. **Open interest.** Murphy's OI rules map directly onto Binance futures data. But Binance REST keeps only about 30 days of OI and positioning history, no published crypto test of the price/OI quadrants was found, and every OI rule waits for 6-12 months of our own recorded tape.
5. **Errors in the book.** These include a glossary MACD-histogram sign that is reversed, a Demand Index formula that cannot go negative as printed, a Market Profile rule whose text contradicts its own examples, and a cycle caption with wrong arithmetic (section 4.5).

**What the bot takes:**
- **10 ADOPT rules.** They are measurements, plan checks and gates; none opens a trade or raises risk:
  - B4-R01, the causal swing-pivot engine (merged with WYK-F01);
  - B4-R02, the breakout-filter grammar;
  - B4-R04, open-interest units, as-of joins and exclusions;
  - B4-R05, the trend-state label and degree, plus a plan field that names them;
  - B4-R31, the efficiency ratio as a regime input;
  - B4-R35, a plan validator that keeps oscillators subordinate to the trend;
  - B4-R41, ADX/DMI as regime inputs;
  - B4-R46, universe breadth context across the perpetuals;
  - B4-R51, the liquidity gate and roll masking;
  - B4-R52, Lab robustness report rows.
  - Plan-protocol items are also adopted: name the trend degree and timeframe, never trigger on a "potential" pattern, a trendline break means exit (not reversal), no single-order stop-and-reverse, detect candles from numbers only, and pin the glossary fixes.
- **13 rules ALREADY PLANNED** (cost/fill protocol, volume measures, trap flags, round-number hygiene, candle/VSA bars, CVD, OI quadrants, climax flag, Donchian into T162, money management, relative strength, Market Profile, intermarket context).
- **27 Strategy Lab rules.** Lab order, cheapest and best-evidenced first:
  1. B4-R32 time-series momentum and B4-R28 MA crossovers as the baseline, beside T162 Donchian;
  2. the B4-R41/R31 regime-gate ablation;
  3. B4-R06 two-degree pullback, B4-R50 percent reversal, B4-R30 Keltner breakout;
  4. the pattern detectors B4-R07, R17, R18, R19 and R20, each judged against the step-1 baselines;
  5. B4-R24, the OI crowding gate, in crash replay as soon as the tape allows;
  6. Tier 3: everything else.
- **2 rules KNOWLEDGE ONLY** (gaps on 24/7 data; the session-close pivot tactic) and **2 REJECTED** (Gann angles and speed fans; Elliott counts as a trading or sizing input).
- **Nothing from this book trades** before backtest, out-of-sample tests, crash replay and PAPER.

**Item verdicts (504 items):** ADOPT 71, ALREADY PLANNED 123, STRATEGY-LAB CANDIDATE 170, KNOWLEDGE ONLY 105, REJECT 35. The 170 Lab items are folded into the 27 Lab rules, so they form 27 trial ledgers, not 170 separate tests.

---

## ملخص للمستخدم

- **الكتاب:** «التحليل الفني للأسواق المالية» لجون مورفي (1999)، نحو 574 صفحة في 7 أجزاء. قرأنا كل الصفحات والرسوم.
- **ما فيه:** هو الكتاب المرجعي للتحليل الفني الكلاسيكي:
  - نظرية داو، الاتجاه، الدعم والمقاومة، خطوط الاتجاه والقنوات، الفجوات.
  - النماذج: الرأس والكتفان، القمة والقاع المزدوج والثلاثي، المثلثات، الأعلام، الأوتاد، المستطيلات.
  - الحجم و**الاهتمام المفتوح (Open Interest)**، والمتوسطات المتحركة، وقناة Donchian، وBollinger.
  - المذبذبات: RSI وStochastic وMACD وCCI، ورأي الأغلبية المعاكس.
  - النقطة والرقم، الشموع، Elliott، Fibonacci، الدورات الزمنية، أنظمة التداول، إدارة رأس المال.
- **ما ينقصه:** لا يوجد فيه أي دليل إحصائي. كل أمثلته رسوم مختارة من أسهم وعقود التسعينيات، بلا تكاليف تداول وبلا اختبار على بيانات جديدة.
- **ماذا تقول الدراسات المنهجية:**
  - أقوى ما يصمد هو تتبع الاتجاه والزخم على الفريمات من 4 ساعات إلى الأسبوعي.
  - المتوسطات المتحركة واختراق النطاق نجحت قديماً ثم ضعفت بعد التسعينيات.
  - النماذج السعرية فيها معلومة ضعيفة، ولم يثبت أنها تربح بعد الرسوم.
  - الشموع وBollinger ومؤشرات المزاج ضعيفة أو خاسرة بعد التكاليف.
  - Elliott وأزمنة Fibonacci والدورات والمواسم وزوايا Gann مرفوضة.
- **ما يُعتمد الآن (10 قواعد):** كلها قياسات وفحوص، لا تفتح صفقات ولا ترفع المخاطرة:
  1. محرك لتحديد القمم والقيعان بلا نظر إلى المستقبل.
  2. قاعدة موحّدة لتأكيد الاختراق بإغلاق الشمعة.
  3. قواعد بيانات الاهتمام المفتوح ووحداته.
  4. حالة الاتجاه ودرجته، ويجب أن تذكرها كل خطة.
  5. مؤشر الكفاءة ومؤشر ADX لتحديد حالة السوق.
  6. منع الخطط التي تعاكس الاتجاه بإشارة مذبذب.
  7. اتساع السوق عبر كل العقود.
  8. بوابة السيولة وإخفاء قفزات تبديل العقود.
  9. تقارير متانة إضافية في المختبر.
- **مختبر الاستراتيجيات (27 قاعدة):** أولها الزخم وتقاطع المتوسطات واختراق Donchian، ثم فلتر حالة السوق، ثم الدخول على التراجع، ثم كاشفات النماذج، ثم بوابة الازدحام بالاهتمام المفتوح.
- **الاهتمام المفتوح:** Binance تحفظ 30 يوماً فقط من تاريخه، فيجب أن نسجّله بأنفسنا 6-12 شهراً قبل الحكم على أي قاعدة تعتمد عليه.
- **مرفوض:** زوايا Gann، الاعتماد على عدّ موجات Elliott، أزمنة Fibonacci، الدورات والمواسم والقمر، ونصيحة مورفي بزيادة حجم الصفقات بعد هبوط رصيد الحساب (تشبه المضاعفة بعد الخسارة).
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة. البوت لا يتلاعب بالسوق؛ يكتشف الفخاخ ليتجنبها فقط. لا شيء يضمن الربح.

---

## 2. Verdict counts

### 2.1 Items (504)

| Verdict | P1 (pp.i-58) | P2 (pp.58-148) | P3 (pp.148-238) | P4 (pp.238-328) | P5 (pp.328-418) | P6 (pp.418-508) | P7 (pp.508-542) | Total |
|---|---|---|---|---|---|---|---|---|
| ADOPT (a measurement, gate or plan check; only lowers risk or holds a candidate back) | 14 | 10 | 11 | 8 | 4 | 18 | 6 | **71** |
| ALREADY PLANNED | 15 | 9 | 32 | 2 | 24 | 33 | 8 | **123** |
| STRATEGY-LAB CANDIDATE (backtest, OOS, crash replay and PAPER before any trade) | 10 | 44 | 30 | 41 | 14 | 17 | 14 | **170** |
| KNOWLEDGE ONLY | 21 | 9 | 7 | 20 | 28 | 15 | 5 | **105** |
| REJECT | 1 | 6 | 5 | 5 | 12 | 4 | 2 | **35** |
| **Total** | **61** | **78** | **85** | **76** | **82** | **87** | **35** | **504** |

### 2.2 Formal rules (54)

| Verdict | Rules | Count |
|---|---|---|
| ADOPT | R01 pivots, R02 break grammar, R04 OI conventions, R05 trend state, R31 efficiency ratio, R35 oscillator validator, R41 ADX/DMI inputs, R46 breadth, R51 liquidity and rolls, R52 robustness reports | **10** |
| ALREADY PLANNED | R00 protocol, R03 volume measures, R08 trap flags, R10 round numbers, R15 reversal bars, R22 volume/CVD, R23 OI quadrants, R26 climax flag, R29 Donchian (T162), R42 money management, R45 relative strength, R49 Market Profile, R53 intermarket | **13** |
| STRATEGY-LAB CANDIDATE | R06, R07, R09, R11, R12, R13, R17, R18, R19, R20, R21, R24, R25, R27, R28, R30, R32, R33, R34, R36, R37, R38, R39, R43, R47, R48, R50 | **27** |
| KNOWLEDGE ONLY | R16 gaps, R44 intraday pivot timing | **2** |
| REJECT | R14 Gann and speed fans, R40 Elliott as an input | **2** |

All rule ids below are written B4-Rnn; in tables "R" alone means B4-R.

---

## 3. Where the judge and the skeptic disagreed (24 points)

| Item or rule | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| B4-R00 cost and fill protocol | ALREADY PLANNED | ADOPT | **ALREADY PLANNED** | The protocol already exists: BATCH-1 §7.0, BATCH-7 CM-1 and VP-1, and LR 8.3. The skeptic's fixes join it as rows: a MARK-triggered stop fills at last-price market with cascade slippage; crash days 2022-06 and 2022-11 are added; a TSMOM comparator; the cost share of gross profit; long and short reported apart. |
| B4-R03 volume measures | ADOPT | ALREADY PLANNED | **ALREADY PLANNED** | vr, taker_share and leg (wave) volume are already defined in BATCH-7 WYK-F02/F03 and T058/T068. BATCH-7's 8-week hour-of-week median replaces this rule's 4-week one. The mandatory breakout gate becomes a Lab ablation. |
| B4-R05 trend state | ADOPT | LAB | **ADOPT** (label and plan field); use as a gate is LAB | The UP/DOWN/SIDEWAYS label is already part of WYK-F01 (ADOPT) and cannot raise risk. As a direction gate it must first beat TSMOM sign and the SMA200 side. |
| B4-R08 trap flags | ADOPT | ALREADY PLANNED | **ALREADY PLANNED** | Equal-high/low and sweep flags are T029 Phase 10 features, and the FAILED_BREAK exit is part of B4-R02. The 10-bar entry block must beat a random veto with the same block rate, as T007 does, before it is used. |
| B4-R10 round-number grid | ALREADY PLANNED | ADOPT | **ALREADY PLANNED** | T031 already plans "no stops at obvious levels"; B4-R10 is its concrete grid. |
| B4-R14 speed lines, fans, Gann | LAB | REJECT | **REJECT** | Gann angles are rejected by both. Speed lines have no test at all; a speedline-break exit may run only as one variant inside B4-R11's exit study (which is why item M2-26 keeps LAB). |
| B4-R24 OI crowding gate | ADOPT | LAB | **LAB** (gate); the flags themselves ADOPT | Both say the veto acts only after crash-replay validation. The skeptic adds the basis/funding percentile as an input (BIS WP 1087). The crowding flags (items MUR3-029, MUR3-030) are computed and shown as DATA now. |
| B4-R31 efficiency ratio | ADOPT | ALREADY PLANNED | **ADOPT** | ER is not yet named among T016's inputs; it is a new, cheap measurement that can only gate. KAMA stays under T114. |
| B4-R35 clause (2) | ADOPT | Lab ablation | **ADOPT without clause (2)** | Clause (2), "an overbought reading must not block an early-trend breakout", loosens rather than tightens, so it runs as an ablation. |
| B4-R39 Morris candle filter | LAB | ALREADY PLANNED | **LAB** | Candle definitions belong to the Nison module (batch 3). What is new is Morris's oscillator filter, which needs its own test inside that module. |
| B4-R40 Elliott | KNOWLEDGE ONLY | REJECT | **REJECT** | No trading, sizing or plan-justification use. The one testable rule (5-versus-3 swings, item M4-070) stays at the bottom of the Lab queue. |
| B4-R41 ADX/DMI, Parabolic | ADOPT | ALREADY PLANNED | **ADOPT** (inputs) | New inputs for the T016 engine; T016's own ablation decides which classifier wins. The Parabolic is a Lab exit variant under T006; an always-in SAR is rejected. |
| B4-R46 breadth | ADOPT | LAB | **ADOPT** (features) | Computing breadth only adds context. Like WYK-F01's strength score, it is shown to the brains only after an information test shows value beyond the BTC trend state. Any signal from it is LAB. |
| B4-R47 Demand Index, HPI | LAB | KNOWLEDGE ONLY | **LAB, blocked** | It cannot be built until a verified reference formula exists: the DI as printed cannot go negative and the HPI formula is not in the book. Then lowest priority, and it needs the OI tape. |
| B4-R48 cycle-tuned lengths | LAB | ALREADY PLANNED | **LAB** | T046 keeps causal STFT energy as a candidate; tuning indicator length to a causal dominant period is a related but separate test under the same leakage gate. |
| MUR1-36 Dow "68% of moves" | KO | REJECT | **REJECT** | Its only use would be as performance evidence, and it is gross, unsourced and in-sample (same logic as BATCH-1 CHAN2E-05). |
| M2-50 H&S "most reliable" | KO | REJECT | **REJECT** | Same logic; the systematic tests contradict it. |
| M2-54 false breakout / bull trap | ADOPT | (via R08) | **ALREADY PLANNED** | Kept consistent with B4-R08. |
| MUR3-036 "the commercials are right" | LAB | REJECT | **REJECT** | Binance has no hedger class, and the futures evidence is mixed. The testable proxy lives in B4-R27 through items M4-029 and M4-030. |
| MUR3-081 momentum limits drawn by eye | REJECT | ADOPT | **ADOPT** (as a leakage rule) | Both reject the book's method; the lesson becomes a leakage rule: thresholds come from past windows only. It parallels MUR3-061. |
| M4-054 six P&F chart wins | KO | REJECT | **REJECT** | Hand-picked; usable only as evidence. |
| M4-066 filtered candles "almost always" lead | KO | REJECT | **REJECT** | No evidence; usable only as evidence. |
| M6-83 4% model PF 2.79 | KO | REJECT | **REJECT** | In-sample, no costs, non-investable geometric index. |
| B4P5-56 3:1 reward-to-risk | ADOPT | ALREADY PLANNED | **ALREADY PLANNED** | BATCH-7 WYK-G04 already carries the Phase 4 net R:R floor; the user owns the threshold. |

---

## 4. The document and its evidence quality

### 4.1 What it is

| Chapter | Printed pages | Part file |
|---|---|---|
| Front matter, introduction | i-xxxi | 1 |
| 1 Philosophy; 2 Dow Theory; 3 Chart construction | 1-47 | 1 |
| 4 Basic concepts of trend (S/R 55, trendlines 65, fan 74, channel 80, retracements 85, speedlines 87, reversal days 90, gaps 94) | 49-98 | 1-2 |
| 5 Major reversal patterns (H&S 103, triples 115, doubles 117, saucers and spikes 125) | 99-127 | 2 |
| 6 Continuation patterns (triangles 130, flags 141, wedge 146, rectangle 147, measured move 151, continuation H&S 153) | 129-156 | 2-3 |
| 7 Volume and open interest (OI rules 169-174, climaxes 175, COT 175, put/call 178) | 157-179 | 3 |
| 8 Long-term charts; 9 Moving averages (envelopes 207, Bollinger 209, 4-week rule 215, adaptive MA 222) | 181-223 | 3 |
| 10 Oscillators and contrary opinion (momentum 228, CCI 237, RSI 239, stochastics 246, MACD 252, contrary opinion 257) | 225-263 | 3-4 |
| 11 Point and figure; 12 Candlesticks (Morris) | 265-317 | 4 |
| 13 Elliott Wave and Fibonacci; 14 Time cycles | 319-375 | 4-5 |
| 15 Computers and systems (Parabolic 381, DMI/ADX 384) | 377-391 | 5 |
| 16 Money management and tactics (pivot points 407) | 393-411 | 5 |
| 17 Intermarket; 18 Stock market indicators; 19 Checklist | 413-460 | 5-6 |
| App. A advanced indicators; B Market Profile; C system building; D continuous futures | 463-510 | 6-7 |
| Glossary, bibliography, resources, index | 511-542 | 7 |

### 4.2 Evidence quality: VERY LOW as trading evidence (about 1 out of 5); excellent as a catalogue

- **No statistics anywhere** (M2-77, B4P5-82). Claims backed only by schematics or one chart include:
  - H&S is the most reliable reversal pattern (p.103);
  - flags and pennants are among the most reliable continuation patterns (p.142);
  - triangles break out between 2/3 and 3/4 of the way to the apex (p.133);
  - pullbacks retrace 33-66% (p.85);
  - 45-degree trendlines are sustainable (p.76);
  - breakaway gaps usually stay unfilled (p.94).
- **The few numbers are gross:**
  - Dow theory capturing 67-68% of moves 1920-1975, quoted from Barron's (pp.31-32);
  - the 4% model, 1961-1998, PF 2.79 on 137 trades, no costs, on the Value Line Geometric index (pp.502-503).
- **Authority claims** ("the Bible" of the field, CMT exam use, a Fed citation; pp.xxiii-xxxi, 459-460) are reputation, not tests.
- **Methodology the book itself recommends that we reject:** Schutzman tests on the full sample with no holdout and adds costs at the end (p.498).
- **What it is good for:**
  - an exhaustive vocabulary;
  - definitions that can be turned into code once the vague words are pinned;
  - Murphy's own warnings, which are sound: trade with the trend, oscillators are secondary, a trendline break means exit rather than reverse, wait for a pattern to complete, keep losses small.

### 4.3 Systematic tests: what the skeptic found

Bibliographic details and headline results below were checked by the skeptic in this session from abstracts or secondary summaries. Items marked UNVERIFIED were not, and must be checked before quoting.

- **Moving averages and range breakouts.**
  - Brock, Lakonishok & LeBaron 1992 (J. Finance): MA and trading-range-break rules informative on the DJIA 1897-1986, before costs.
  - Sullivan, Timmermann & White 1999 (J. Finance 54): after a data-snooping correction, the best rule was not significant in 1987-96.
  - Bajgrowicz & Scaillet 2012 (JFE 106(3)): DJIA 1897-2011; the best rules could not be chosen ex ante, and low costs erased the gains.
  - Park & Irwin 2007 (J. Economic Surveys 21(4)): 95 modern studies, 56 positive, 20 negative, 19 mixed, with data-snooping, ex-post selection and cost problems; futures and FX profits mostly before the early 1990s.
  - Neely, Weller & Ulrich 2009 (JFQA 44(2)): FX filter and MA profits gone by the early 1990s.
  - Lukac, Brorsen & Irwin 1988 (Applied Economics 20): 12 futures systems 1978-84; 7 significant gross, 4 net of costs and risk. Channel-specific results UNVERIFIED.
- **Chart patterns.**
  - Lo, Mamaysky & Wang 2000 (J. Finance): kernel-detected patterns carry incremental information, more on Nasdaq, 1962-1996; no net profit shown; volume conditioning added little. Their extrema use windows that include later prices, so copying the method as it stands would leak the future.
  - Chang & Osler 1999 (Economic Journal 109): H&S in FX paid only for DM and yen and was beaten by simple MA and filter rules.
  - Savin, Weller & Zvingelis 2007 (J. Financial Econometrics 5(2)): little stand-alone H&S profit; 5-7% a year risk-adjusted excess return, partly explained by momentum.
  - Leigh, Paz & Purvis 2002 (bull flag) and Anderson & Faff 2008 (P&F parameters): UNVERIFIED.
- **Indicators and sentiment.**
  - Marshall, Young & Rose 2006 (J. Banking & Finance 30(8)): candlesticks of no value.
  - Lento, Gradojevic & Wright 2007: Bollinger rules did not consistently beat buy-and-hold after costs; following the breakout did better than fading it (already TRIAGE T110).
  - Brown & Cliff 2004 (ARMS and sentiment barely predict near-term returns), Chong & Ng 2008 (RSI-50 and MACD on FT30): UNVERIFIED.
  - Sanders, Boris & Manfredo 2004 (Energy Economics 26(3)): COT positions follow returns rather than lead them. Wang 2003 (Applied Financial Economics 13(12)): large speculators act as a continuation signal, hedgers as a contrary one, small traders hardly forecast.
- **Levels.** Osler 2000 (FRBNY EPR): published FX support and resistance predicted intraday trend interruptions better than chance. Osler 2003 (J. Finance): stops cluster just beyond round numbers, and price accelerates through stop clusters. Urquhart 2017 (Economics Letters 159): Bitcoin prices cluster at round numbers, with no return pattern after them. A 2022 Expert Systems with Applications study (authors not captured): Fibonacci zones behaved like non-Fibonacci zones.
- **Dow theory.** Brown, Goetzmann & Kumar 1998 (J. Finance 53(4)): Hamilton's 1902-1929 calls earned positive risk-adjusted returns, largely by lowering volatility; old data, no realistic costs.
- **Trend following.** Moskowitz, Ooi & Pedersen 2012 (58 futures); Hurst, Ooi & Pedersen 2017 (a century of trend following).
- **Crypto.**
  - Liu & Tsyvinski 2021 (RFS 34): strong time-series momentum (the exact horizon should be checked against their tables). Liu, Tsyvinski & Wu 2022: cross-sectional momentum factor (UNVERIFIED here).
  - Detzel et al. 2021 (Financial Management 50(1)): price-to-MA ratios predict daily BTC returns in and out of sample.
  - Corbet et al. 2019 (FRL 31): MA rules supported on high-frequency BTC.
  - Grobys, Ahmed & Sapkota 2020 (FRL 32): SMA20 rules profitable over 2016-2018, about 8.76% a year excess excluding BTC, in a bubble-heavy sample.
  - Gerritsen et al. 2020 (FRL 34): range breakout forecast daily BTC 2010-2019, mainly in strong trends.
  - Hudson & Urquhart 2021 (Annals of OR 297): about 15,000 rules, predictability in every class, but **no** BTC predictability out of sample.
  - Schmeling, Schrimpf & Todorov, BIS WP 1087 (2023): high crypto carry (futures basis) predicts crashes.
  - Zarattini, Pagani & Barbon 2025 (working paper): a Donchian ensemble on the top-20 coins with net Sharpe above 1.5; spot-based, funding probably not modelled (UNVERIFIED).
  - No peer-reviewed crypto study of price/OI quadrants or of funding-based contrarian rules turned up. That is an evidence gap, not a negative result.
- **What probably survives costs on Binance futures:** volatility-scaled trend following and time-series momentum on liquid perpetuals at 4h to weekly horizons; regime gates and equal-R sizing as risk reducers. Everything at 15m and below is cost-dominated.

### 4.4 Translating Murphy to Binance futures

1. **24/7 trading.** There are no sessions, weekends or holidays.
   - The "close" is a UTC kline convention (1d opens at 00:00 UTC; 1w on Monday 00:00 UTC).
   - Murphy's trading-day counts become calendar bars: ×1.4 on daily bars (20 trading days ≈ 28 daily bars). Both versions are pre-registered and both count as trials.
   - Gap-based patterns (dark cloud, piercing line, gapped stars, islands, the key reversal's "opens at a new high") almost never form, because each kline opens at the previous close.
   - A gap in klines is usually a data fault (maintenance, outage, roll), which means NO_TRADE and a resync, never a signal.
2. **Volume** is Binance's own, one venue's share of crypto volume. It is used only relative to the same symbol's history and season (BATCH-7 WYK-G03). Binance adds what Murphy lacked: taker-buy volume and the aggTrade aggressor flag.
3. **Open interest.**
   - Binance publishes current OI and bucketed history (openInterestHist, 5m-1d, about 30 days), plus long/short ratios, taker ratios, funding, basis and the forceOrder liquidation stream.
   - Flow rules use base-asset units; notional rises with price even when positions do not change. COIN-M OI is in contracts and must be converted.
   - Liquidations reduce OI mechanically, so a fall in OI is not always voluntary closing. forceOrder is a size-biased sample (T011).
   - Murphy's "total OI" becomes a fixed choice made before any test: perpetual plus quarterlies (AGG), or the perpetual alone.
4. **Expiring contracts.** Quarterly and COIN-M delivery contracts need per-contract series, ratio back-adjusted continuous series and masked roll bars. The OI drain into delivery is not directional (B4-R51, PLAN D-05).
5. **History is short.** Binance futures history starts in 2019-09, so monthly-chart analysis and multi-year patterns have tiny samples.

### 4.5 Errors in the book that code must not copy

| Where | Error | Fix |
|---|---|---|
| Glossary p.515-516 | MACD histogram given as signal minus MACD | HIST = MACD − signal |
| Glossary p.514 | Fibonacci ratio printed as "1.62 percent"; 38% called the "inverse" of 62%; sequence starts 1, 2 | 1.618; 0.382 = 1 − 0.618; the sequence starts 1, 1, 2 |
| Glossary p.518 | RSI "prices" above 70 or below 30 | RSI values |
| Glossary p.515 | Key reversal in a downtrend omits the new-low condition | Require the new low |
| p.237-238 | CCI said to move in a "constant range" | CCI is unbounded |
| p.249-250 | %R treated as a separate oscillator | Inverted %R equals fast %K; never count it as independent confirmation |
| p.473 | The Demand Index as printed is always positive and at most 1 | A sign must be reconstructed and verified against a reference implementation |
| p.488-489 | Market Profile TPO imbalance: text and both worked examples disagree | Excluded until a convention is tested |
| p.270-273 | Figure caption says Deutsche mark; text says Swiss franc | Cosmetic |
| Fig 13.28, p.339 | Claims 1987 was 13 years after 1982 | It was 5 |
| Intro p.xxvii (PDF 27) | Different typeface and two inserted hyperlinks, one labelled "Copy Trading", impossible in 1999 | Altered by whoever distributed the file; untrusted, not followed, nothing operative there |

### 4.6 Duplicates of earlier batches and of TRIAGE

| Topic in Murphy | Duplicates | Our handling |
|---|---|---|
| Candlesticks (Ch.12, Morris) | BATCH-3 (Nison; candle family proposed there as T163) | Nison definitions win where they differ; only Morris's oscillator filter and 10-MA trend test are new (B4-R39). BATCH-3 already treats oscillator states as arming a setup, never triggering (NIS-X07) |
| Measured-move, box, flag and triangle targets | BATCH-3 M01-M04 (proposed T165 there) | B4-R18 to R21 targets share one definition with them; TB4-a merges with that ledger |
| Reversal day, climaxes, effort versus result, upthrust, false breakouts | Holmes VSA, batch 2; T036, T058; BATCH-7 WYK-F02/F03; BATCH-5 W5-P04 bar primitives, TW5-a/TW5-d | B4-R08, R15, R22, R26 fold into those modules |
| Swing detection | BATCH-7 WYK-F01; BATCH-5 W5-P01 | B4-R01 merges into them |
| Trading-range object | BATCH-5 W5-P03 (frozen, never redrawn); BATCH-7 WYK-S01 | B4-R18 uses the same point-in-time range object |
| Rectangles, accumulation and distribution phases, P&F counts | BATCH-7 (Wyckoff) | Pattern rules here; Wyckoff structure stays T163 |
| Price/OI quadrants, CVD | T068 | B4-R23 |
| Bollinger | T110 | B4-R30 |
| Market Profile, level strength | T083; BATCH-7 WYK-F08 | B4-R49, R09 |
| Compression then breakout | M§33, T110 | B4-R19, R20, R30 squeeze |
| Donchian 4-week rule, Turtle exits | BATCH-1 T162 | B4-R29 joins the single T162 ledger |
| MACD | BATCH-1 ratia-04 | Added only if an ablation beats the MI-F01 EMA stack (B4-R37) |
| RSI extremes, z-score fades | BATCH-1, T069 | Inside the T069 ledger (B4-R34, R36) |
| Sector rotation, ratio RS, lead-lag | T032 | B4-R45 |
| Intermarket context | T040 | B4-R53 |
| FFT cycles | T046 | Rejected; causal parts in B4-R48 |
| Bulkowski pattern statistics | batch 8 (no file yet) | Use later as priors for B4-R07 and R17-R20 tolerances, never as evidence (curated and survivor-biased) |

---

## 5. Item table (all 504 items) and rule table (54 rules)

"Skeptic's warning" is the main reason not to over-trust an item; a dash means none beyond the rule's own warnings. Verdicts: ADOPT; AP = ALREADY PLANNED; LAB = STRATEGY-LAB CANDIDATE; KO = KNOWLEDGE ONLY; REJECT. "R" means B4-R.

### 5.1 Part 1 (61 items, pp.i-58)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| MUR1-00 | Source check, page mapping, altered intro page (pp.i-iv, xxvii) | KO | Provenance (card) | Cite printed pages; book p = PDF − 32 | p.xxvii carries anachronistic "Copy Trading" links: untrusted, never followed |
| MUR1-01 | Book map with section pages (pp.vii-xxii) | KO | Section 4.1 | Cross-reference only | — |
| MUR1-02 | Reputation claims: "Bible", CMT exam, Fed citation, contributors (pp.xxiii-xxxi) | KO | Evidence card (M2-77) | Never cite reputation as evidence | Says nothing about net profit |
| MUR1-03 | TA studies price, volume and open interest (pp.1-2) | AP | Phase 3/10 (M§12, M§49, T068) | OI is first-class; start our own OI tape now (Q7) | — |
| MUR1-04 | Market action discounts everything (pp.2-3) | KO | Card MUR1-07 | A validated price condition needs no story; a bullish story in a falling market is a warning | One venue in a fragmented market does not absorb news instantly |
| MUR1-05 | Prices trend; a trend in motion tends to continue (pp.3-4) | KO | Brain card; testable form is R32 | "Signs of reversal" must be coded exits (R05, R11) | One chosen S&P chart; the real support is the TSMOM literature |
| MUR1-06 | History repeats (pp.4-5) | KO | Phase 12/15 walk-forward (T113) | Never assume persistence; OOS and regime splits decide | Crypto structure shifts |
| MUR1-07 | Price leads known fundamentals (pp.5-6) | KO | Card MUR1-07 | News is risk context (T008); rumours never trigger (T013) | Anecdotal |
| MUR1-08 | Right on direction, wrong on timing loses under leverage (pp.6-7, 13-14) | AP | Phase 4 R4/R6 | Size from the stop; liquidation price beyond the stop plus buffer | — |
| MUR1-09 | Watch every market; rotate to the trending ones (pp.7-8) | AP | M§15 ranking; T016, T032 | Trend plans only in a TREND regime (R41, R31), inside the R7 cluster caps | — |
| MUR1-10 | Same principles on every medium and timeframe (pp.8-10) | KO | Phase 15 per-timeframe validation | Validate each rule per timeframe; 15m and below are cost-stress variants | Costs rise as bars shorten (BATCH-1 found costs erased a 1h edge) |
| MUR1-11 | Commodity, bond and dollar trends as economic gauges (pp.10, 32) | AP | T040, R53 | Context feature only | — |
| MUR1-12 | Chartist versus statistical technician (pp.10-12) | AP | LR 6.1 grammar (CHAN2E-09) | Brains interpret; every trigger is code | — |
| MUR1-13 | Futures specs, expiry, continuation data (pp.12-13) | AP | Phase 3; D-05; T084 | Per-contract and rolled series per R51 | — |
| MUR1-14 | MA lengths: 50/200 stocks, under 40 futures, 4-9-18 (pp.14-15) | LAB | R28 grid | Pre-declared grid points plus ×1.4 translations; each is a trial | Popular round lengths draw crowded orders |
| MUR1-15 | Stocks vs futures: breadth, sentiment, truncated patterns (pp.14-15) | ADOPT | R46 breadth; R27 positioning (LAB) | Breadth as context; detectors tolerate truncated patterns | Crypto names are highly correlated |
| MUR1-16 | Self-fulfilling-prophecy criticism and reply (pp.15-18) | KO | Feeds R08, R10 | Obvious levels are where stop runs happen: detect and avoid | The "never quantified" claim is outdated (Lo et al. 2000); Osler 2003 gives the order-clustering mechanism |
| MUR1-17 | Ways to enter the same signal: anticipate, break, pullback (p.17) | LAB | R43 | Test each entry style separately | — |
| MUR1-18 | Crowding by computerised trend money (pp.17-18) | KO | Brain card via R08/R10 | Expect slippage and spikes at popular triggers | Unquantified |
| MUR1-19 | Using past data is time-series analysis (pp.18-19) | KO | Brain background | The risks are overfitting and regime change, handled by the Lab gates | — |
| MUR1-20 | Rebuttal of random walk theory (pp.19-21) | KO | Card MUR1-20 | Cite TSMOM studies, not charts | Roberts 1959: random walks draw chart-like patterns; track records are survivor-biased |
| MUR1-21 | Universal principles; sector rotation (pp.21-22) | AP | T032, R45 | Sectors from underlyingSubType; RS against BTC | — |
| MUR1-22 | Dow theory history and sources (pp.23-24, 33) | KO | Background | None | — |
| MUR1-23 | Dow: the averages discount everything (pp.24-25) | KO | Brain card | Shock reaction is the T007 BTC veto, not a forecast | — |
| MUR1-24 | Dow trend defined on closing rally highs and lows (p.25) | ADOPT | R05 on R01 pivots | Declare Dow (closes) and Ch.4 (highs/lows) variants | — |
| MUR1-25 | Three trend degrees and their durations (pp.25-26) | ADOPT | R01, R05 | Degree by ZigZag k (1.5, 3, 6 ATR), not by calendar | Stock calendar durations do not carry over |
| MUR1-26 | Corrections retrace 1/3 to 2/3, most often 1/2 (p.26) | LAB | R13 | Measure the depth distribution; test against a random-depth null | No statistics; five levels inside 1/3-2/3 cover most pullbacks |
| MUR1-27 | Three phases of a major trend (pp.26-27) | KO | Brain card; duplicates Wyckoff (BATCH-7) | Distribution proxies (funding, OI surge, retail L/S, climax volume) are context only | Not codable |
| MUR1-28 | Averages must confirm each other (pp.27-29) | ADOPT | R05 two-series confirmation | BTC/ETH or coin/basket must both break; trading on it is LAB (M7-26) | BTC and ETH co-move, so confirmation adds little |
| MUR1-29 | Volume must confirm the trend (p.27) | AP | T058, T068, R22 | Volume can only lower confidence | One venue |
| MUR1-30 | A trend holds until definite reversal signals (p.28) | AP | Plan invalidation (CHAN2E-09) | Close trends only on coded triggers or stops | — |
| MUR1-31 | Dow failure swing top (pp.29-30) | LAB | R07 | Pivots A, B, C with C < A − tol; sell on BREAK_DOWN(B) | Schematic only |
| MUR1-32 | Nonfailure swing: S1 or S2 (p.30) | LAB | R07 | S1 and S2 are two trials | — |
| MUR1-33 | Failure and nonfailure swing bottoms (pp.30-31) | LAB | R07 | Volume gate mandatory at bottoms | — |
| MUR1-34 | Only closing prices count (p.30) | AP | Closed-bar rule (BATCH-1 ratia-07) | Klines with x = true only; exchange stops still fire intrabar | — |
| MUR1-35 | Dow "lines" are rectangles (p.31) | LAB | R18 | Rectangle rule | — |
| MUR1-36 | Dow misses 20-25%, caught 68% of moves 1920-75 (pp.31-32) | REJECT | Card | Never a performance prior; expect late entries | Gross Barron's figure, no costs or drawdown; Brown, Goetzmann & Kumar 1998 is the rigorous retest |
| MUR1-37 | Trade the intermediate trend, time on minor swings (pp.32, 54) | LAB | R06 | Intermediate UP permits longs; minor swing triggers | — |
| MUR1-38 | Bar, line and P&F charts (pp.36-38) | KO | Background | None | — |
| MUR1-39 | Candlestick construction (pp.37-39) | KO | Nison module (batch 3) | Pin body and shadow formulas once | Duplicate |
| MUR1-40 | Arithmetic vs log scale (pp.39-41) | ADOPT | Card MUR3-048; R11, R12 | Log price for long-span geometry and targets | Pre-register log or linear |
| MUR1-41 | Daily bar construction; 24/7 differences (pp.40-41) | AP | M§55 data quality | Missing bars are data faults, not holidays | — |
| MUR1-42 | Volume definition (pp.41-42) | AP | Phase 3/10 (T058, T036) | Use taker-buy share (R03) | — |
| MUR1-43 | Open interest definition (pp.42-43) | AP | T068, Q7; R04 units | Base units for flow, notional for liquidity | — |
| MUR1-44 | Use total volume and OI across contracts (pp.43-44) | ADOPT | R04 | Fix AGG or PERP_ONLY before tests; delivery OI drain is non-directional | — |
| MUR1-45 | Volume/OI reporting lag: timestamp what was known (p.44) | ADOPT | R04; Phase 12 leakage | Store receive time; use a bucket only after it ends | Verify whether openInterestHist stamps start or end |
| MUR1-46 | Trade only the most liquid (highest-OI) contract (p.44) | ADOPT | R51 gate | Below OI_min or V_min means NO_TRADE | OI_min and V_min are user-owned |
| MUR1-47 | Weekly, monthly, intraday bars; use the longer view (pp.45-46) | AP | Phases 9-10 top-down | 1w/1d, then 4h/1h, then 15m/5m | Few monthly bars since 2019-09 |
| MUR1-48 | A chart is only as good as the skill applied (pp.46-47) | KO | Brain card | Features need validated rules | — |
| MUR1-49 | Trend = direction of zigzag peaks and troughs (pp.49-51) | ADOPT | R05 | UP/DOWN/SIDEWAYS/MIXED with tol = 0.25 ATR | — |
| MUR1-50 | Markets move sideways at least a third of the time (p.51) | KO | T016 measurement | Measure the range share per symbol and timeframe | Unmeasured estimate |
| MUR1-51 | Trend tools fail in ranges; stand aside (p.52) | AP | M§14, T016; R41, R31 | Trend plans NO_TRADE in RANGE | — |
| MUR1-52 | Three nested trend degrees (pp.52-54) | ADOPT | R05 alignment score | A = sum of state signs over three degrees | — |
| MUR1-53 | Always name the trend degree (p.54) | ADOPT | Plan schema (card) | Every trend trigger names degree and timeframe; else rejected | — |
| MUR1-54 | Support and resistance definitions (pp.55-56) | ADOPT | R09 level registry | Clustered confirmed pivots as zones; entries only via Lab | — |
| MUR1-55 | Uptrend continuation test and early warning (pp.56-57) | ADOPT | R05 transitions | WARNING and REVERSAL_LIKELY may only tighten or block adds | — |
| MUR1-56 | Double top/bottom as S/R swing (pp.57-58) | LAB | R07 | Double variant | Lo et al. 2000: no net profit |
| MUR1-57 | S/R role reversal (start of section, p.57) | LAB | R09 | Retest entry | — |
| MUR1-58 | Comfortable in the minority (p.6) | KO | Card MUR1-07 | Validation and limits justify action, not conviction | — |
| MUR1-59 | Swing detection without look-ahead (reader's method) | ADOPT | R01 | ZigZag, fractal and percent modes with confirm_time | — |
| MUR1-60 | Outside evidence pointers (reader) | KO | Card M2-77 | Verify each citation before quoting | — |

### 5.2 Part 2 (78 items, pp.58-148)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| M2-01 | Swing bottom: higher low, then break of the middle peak (p.58) | LAB | R07 | L5 > L3, then BREAK_UP(H4); stop below L5 | Duplicates MUR1-33 |
| M2-02 | S/R role reversal after a significant penetration (pp.58-63) | LAB | R09 | Retest of the flipped level within 20 bars; placebo levels mandatory | Osler 2000 is FX and intraday |
| M2-03 | Why S/R works: regret of four trader groups (pp.59-61) | KO | Brain card via R09 | Hypothesis: a support break with a forceOrder burst makes stronger resistance | forceOrder is size-biased (T011) |
| M2-04 | Level strength: time, volume, recency, distance (pp.60, 63) | AP | T083; R09 strength formula | Weights fitted on training data only | Venue-relative volume |
| M2-05 | Significant penetration ≈ 3% major, 1% short-term (pp.63-64) | ADOPT | R02 | max(p%, k·ATR), tuned per timeframe | A fixed % is noise on alts and huge on BTC 5m |
| M2-06 | Round numbers: orders and stops placed away from them (pp.64-65) | AP | T031; R10 grid | Offset stops and limits; cut size to keep risk fixed | Avoidance only |
| M2-07 | Causal trendline: a low counts only after price leaves it (pp.65-67) | ADOPT | R01, R11 | Pivots used from confirm_time; line valid on the third touch | — |
| M2-08 | Buy dips to a valid line; exit everything on a break (pp.67-69) | LAB | R11 | Bounce entry in UP; a break means exit and block, not short | No published test of trendline rules found |
| M2-09 | Line significance: duration and touches (p.69) | LAB | R11 features | High-touch vs low-touch break performance after costs | Assertion |
| M2-10 | Draw lines over full bar ranges (pp.69-70) | LAB | R11 variant | Wick- and body-anchored variants; declare MARK or CONTRACT price | Liquidation wicks distort anchors |
| M2-11 | Intraday pierce that closes back is not a break (pp.70-71) | ADOPT | R02 | Keep the old line, add a tentative one, no signal | — |
| M2-12 | Break filters: close, 3%/1%, two-day, Friday close (pp.71-72) | ADOPT | R02 (LR 6.1 grammar, human-approved release) | BREAK_UP/DOWN grammar; weekly on the closed 1w kline | Count the filter grid as trials for every consumer |
| M2-13 | Broken trendlines flip roles (pp.72-73) | LAB | R09/R11 | Retest of broken lines against placebo lines | — |
| M2-14 | Trendline-break objective (pp.72-74) | LAB | R11 target variant | Context target; hit rate before stop | Unproven |
| M2-15 | Fan principle: third-line break is the signal (pp.74-76) | LAB | R11 exit variant | Re-anchor from the trend origin; third vs first line | One chart |
| M2-16 | "The importance of the number three" (p.76) | REJECT | None | Do not encode | Numerology |
| M2-17 | 45-degree trendline rule (pp.76-77) | REJECT | Card | Use slope per bar / ATR as a feature if needed | Depends on chart scale |
| M2-18 | Redraw lines for slowing or accelerating trends (pp.77-79) | LAB | R11 | Fix the re-anchoring rule in advance; count it as a trial | Redrawing after the fact is the main overfitting risk |
| M2-19 | Different lines for different degrees (pp.79-80) | ADOPT | R01/R05 multi-degree pivots | Every signal names its degree | — |
| M2-20 | Trend channel construction and use (pp.80-82) | LAB | R12 | Partial take-profit at the channel line; no counter-trend shorts | — |
| M2-21 | Channel-line break means acceleration (p.82) | LAB | R12 + R42 | Adds to winners only, within caps | Never add to a loser (M§26) |
| M2-22 | Shortfall from one channel side warns of the other (p.83) | LAB | R12 | Shortfall ≥ 0.25 scored by AUC; tighten only | — |
| M2-23 | Redraw channels after overshoot or shortfall (pp.83-84) | LAB | R12 | Pre-registered redraw; counts as a trial | — |
| M2-24 | Channel-width objective; base line outranks channel line (p.85) | LAB | R12 | Break ± width; measure hit rate | — |
| M2-25 | Retracements 33/50/66, Fibonacci 38/62 (pp.85-87) | LAB | R13 | One generic zone; Fibonacci levels vs ±5% neighbours and random depths | 2022 ESWA study: Fibonacci zones no different |
| M2-26 | Speed resistance lines (pp.87-89) | LAB | R11 exit study only (R14 rejected) | One speedline-break exit variant, if the trial budget allows | No test of any kind |
| M2-27 | Gann angles and Fibonacci fans (p.90) | REJECT | None | — | Scale-dependent; one of nine lines always fits; Murphy calls them controversial |
| M2-28 | Internal trendlines (pp.90-91) | REJECT | None | — | Subjective; invites hindsight fitting |
| M2-29 | Reversal day, outside day, selling climax (pp.90-93) | AP | T036/T058 module; R15 | Exit or context only | Duplicates Nison and VSA; Marshall et al. 2006 |
| M2-30 | Weekly and monthly reversals outrank daily (p.93) | AP | R15 | Closed 1w/1M bars; context flag | Tiny samples |
| M2-31 | Gaps: definition; "gaps always fill" is a myth (p.94) | KO | R16; M§55 | Classify the cause first; data faults mean NO_TRADE | Rare on 24/7 perps |
| M2-32 | Breakaway gap (pp.94-95) | KO | R16 | Promote to the Lab only with 30+ real events per timeframe | Rare |
| M2-33 | Runaway (measuring) gap and doubling target (pp.95-96) | KO | R16 | Context only | Target unproven |
| M2-34 | Exhaustion gap, known only after it fails (pp.96-97) | KO | R16 | Never a live label | — |
| M2-35 | Island reversal (p.97) | KO | R16 | Context only | Duplicates Nison |
| M2-36 | What every pattern detector must output (pp.99-101) | ADOPT | Phase 10 pattern-object schema (card) | type, degree, state, pivots, levels, targets, volume flags | — |
| M2-37 | Six preliminaries of reversal patterns (pp.101-103) | ADOPT | Detector contract (card M2-36) | Prior-trend gate; height/ATR and width features; max target 100% | — |
| M2-38 | Tops form faster than bottoms (pp.102-103) | KO | Lab measurement | Separate top and bottom parameters; measure per symbol | Equity-era claim; crypto squeezes too |
| M2-39 | Volume confirms patterns, more on the upside (p.103) | LAB | R03 gate ablation | With vs without the gate; bootstrap the difference | Lo et al. 2000: volume added little |
| M2-40 | H&S top structure (pp.103-106) | LAB | R17 | Pivots A-E with tolerances and a prior-uptrend gate | — |
| M2-41 | H&S neckline completion and return move (pp.106-107) | LAB | R17 V1/V2 | Break entry vs return-move entry | — |
| M2-42 | H&S volume sequence (pp.107-108) | LAB | R17 | Confidence weights at tops, not gates | — |
| M2-43 | H&S objective, minimum and maximum (pp.108-109) | LAB | R17 | Nearer of two targets, capped at trend origin | Untested |
| M2-44 | Adjust targets to nearby levels (pp.109-110) | LAB | R09/R17 TP ladder | Place TP just in front of the level | — |
| M2-45 | Inverse H&S; volume required (pp.110-112) | LAB | R17 | RV ≥ 1.5 on the neckline break | — |
| M2-46 | Neckline slope and its lag (p.112) | LAB | R17 | Horizontal-break variant declared separately | — |
| M2-47 | Complex H&S and symmetry (p.113) | LAB | R17 | Two pivots per shoulder within 1 ATR | — |
| M2-48 | Probe in the right shoulder, add on the break (pp.113-114) | LAB | R17 V3 / R43 | Probe 0.33 size; add only if the probe is in profit | Never add to a losing probe (M§26) |
| M2-49 | Failed H&S: exit fast on a neckline recross (pp.113-115) | AP | Phase 11 invalidation | Decisive recross means immediate exit | Trading the failure is a separate hypothesis |
| M2-50 | H&S "most reliable" reversal pattern (pp.103, 115) | REJECT | Card | The brains must not call H&S reliable | Chang & Osler 1999; Savin et al. 2007; Lo et al. 2000 |
| M2-51 | Triple top and bottom (pp.115-117) | LAB | R18 | Conservative and aggressive break variants; RV at bottoms | — |
| M2-52 | Double top (M) and bottom (W) (pp.117-120) | LAB | R07 | Peaks within 1.5% or 1 ATR, ≥ 20 daily bars apart, trigger on B break | No net profit shown |
| M2-53 | Double-top measuring rule (pp.120-121) | LAB | R07 | Height from B; registry-adjusted; cap 100% | — |
| M2-54 | Second peak slightly higher: filters and the bull trap (pp.121-123) | AP | T029 flags; R08 | Low-volume break then close back below blocks breakout entries | Avoidance only; fading the trap is T029's own test |
| M2-55 | "Double top" is overused; wait for completion (pp.122-124) | ADOPT | Plan validator (card) | No trigger on a "potential" pattern; default prior is continuation | — |
| M2-56 | At least a month between the peaks (p.125) | LAB | R07 parameter | Search 10-60 bars per timeframe | — |
| M2-57 | Saucer (rounding) bottom (pp.125-126) | REJECT | None | — | No trigger or target; history too short |
| M2-58 | Spike (V) reversals give little warning (pp.125-127) | AP | Exchange-side stops (M§24); T011 | Climax bar as an exit; never front-run cascades | — |
| M2-59 | Continuation patterns are tendencies (pp.129-130) | AP | M§44, T009 calibration | Brains never treat a pattern as certain | — |
| M2-60 | Triangle family and definitions (pp.130-132) | LAB | R19 | Classify by normalised slopes | — |
| M2-61 | Symmetrical triangle needs four causal pivots (pp.132-133) | LAB | R19 | Detection time = confirm time of the 4th pivot | — |
| M2-62 | Triangle breakout window 2/3-3/4 to the apex (pp.133-134) | LAB | R19 plan expiry | STALE after 0.75W; [0.5W, 0.75W] as a variant | One chart |
| M2-63 | Triangle breakout, return move, apex as level (p.133) | LAB | R19 | Stop back inside by the filter | — |
| M2-64 | Volume contracts in patterns, expands on breaks (pp.134-135, 140) | LAB | R19/R20; M§33, T110 | One shared compression module | — |
| M2-65 | Symmetrical triangle measuring (p.135) | LAB | R19 | Base height from the breakout | — |
| M2-66 | Ascending triangle is bullish (pp.136-138) | LAB | R19 | Long only; RV ≥ 1.5 on the break | — |
| M2-67 | Descending triangle is bearish (pp.138-139) | LAB | R19 | Short only | — |
| M2-68 | Triangle duration 1-3 months; shorter is a pennant (p.140) | LAB | R19/R20 | 20-65 daily bars; per timeframe in bars | — |
| M2-69 | Broadening formation (megaphone top) (pp.140-141) | LAB | R19 Tier 3 | Short on BREAK_DOWN of the second trough | Murphy: hard to trade |
| M2-70 | Flags and pennants (pp.141-145) | LAB | R20 | Exact pole and pause detector | Leigh et al. 2002 UNVERIFIED |
| M2-71 | Half-mast objective (pp.143-144) | LAB | R20 | Pole projected from the flag break | Untested |
| M2-72 | Wedges: rising bearish, falling bullish (pp.146-148) | LAB | R19 | Lower-line break short; upper-line break long with RV | — |
| M2-73 | Rectangle (start of section) (pp.147-148) | LAB | R18 | OCO breakout branches | Brock et al. relative decayed |
| M2-74 | Pick the tool that fits the situation (pp.79, 98) | AP | T113 trial counting | Log every tool and parameter tried | Choosing tools after seeing data is snooping |
| M2-75 | Major trendline break means exit, not reverse (pp.102, 106) | ADOPT | Plan grammar (card) | Break = close or reduce; opposite entry needs a completed reversal pattern | — |
| M2-76 | Crypto adaptation notes (reader) | ADOPT | R00, R01, R03, R04 | UTC closes, relative volume, causal pivots, bar durations | — |
| M2-77 | No quantitative evidence in pp.58-148; pointers (reader) | KO | Card M2-77 | Every "reliable" claim stays a hypothesis | — |
| M2-78 | Overlaps with earlier batches (reader) | KO | Section 4.6 | Merge duplicates into existing modules | — |

### 5.3 Part 3 (85 items, pp.148-238)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| MUR3-F00 | Reader's causal coding conventions (pivots, breakouts, volume, OI) | ADOPT | R00, R01, R03, R04 | Confirm-time pivots, closed-bar breaks, base-unit OI as-of bar close | Hour-of-week medians need 8-12 weeks (BATCH-7 uses 8), not 4 |
| MUR3-001 | Rising wedge bearish, falling bullish (figure only) (p.148) | LAB | R19 | Same wedge rule | Duplicates M2-72 |
| MUR3-002 | Rectangle definition and completion (pp.148-151) | LAB | R18 | ≥ 2 highs and ≥ 2 lows within 0.5 ATR; width ≥ 2 ATR; OCO branches | — |
| MUR3-003 | A rectangle can turn into a triple top/bottom (pp.149-150) | LAB | R18 | Keep both branches; measure continuation share in crypto | — |
| MUR3-004 | Volume inside a rectangle hints at the breakout side (pp.150-151) | LAB | R18 feature | Up-leg / down-leg volume ratio or net taker flow | — |
| MUR3-005 | Trade the range swings; reverse on the break (pp.150-151) | LAB | R18 fade (T029/T069 ledger) | Fade only in RANGE, hard stop; a reversal is a new trade | No averaging down (M§26) |
| MUR3-006 | Trend systems do badly in sideways markets (pp.151, 214, 216, 223) | AP | T016 | Trend plans NO_TRADE in RANGE | "A third to a half of the time" is unmeasured |
| MUR3-007 | Rectangle target = height from the breakout (p.151) | LAB | R18 | R:R gate input; hit rate before stop | Bulkowski: full height works poorly (batch 8) |
| MUR3-008 | Boundary flips role; return moves (p.151) | LAB | R09 | Retest entry at the old boundary ± 0.25 ATR | — |
| MUR3-009 | Measured move: second leg equals the first (pp.151-153) | LAB | R21 | r in [0.33, 0.50]; valid from confirm(C) | One chart |
| MUR3-010 | Continuation head and shoulders (pp.153-155) | LAB | R17 | Neckline break in the trend direction | — |
| MUR3-011 | Confirmation: most signals should agree (p.155) | AP | T059 calibrated score | Count agreement across distinct data sources, not transforms of closes | — |
| MUR3-012 | Divergence as an early warning (pp.155-156) | LAB | R33 | Signal at confirm time of the second pivot; warning use first | Many oscillators × lookbacks = heavy snooping |
| MUR3-013 | Price, volume, OI; total figures (pp.156-159) | AP | M§12, M§49, T068 | Fix AGG or PERP_ONLY (R04) | One venue |
| MUR3-014 | Reporting lag and aggregation (pp.159, 167-168) | ADOPT | R04; Phase 3 recorder | As-of joins; record a 5m tape now | REST history about 30 days |
| MUR3-015 | OI definition and how trades change it (pp.159-160) | AP | T068, T011 | Tag forced closes (LIQ bars) | — |
| MUR3-016 | Price/volume/OI strong-weak table (pp.160-161) | AP | T068, R23 | Context and downward-only size modifier | Predictive value UNVERIFIED |
| MUR3-017 | Volume should expand with the trend (pp.162-164) | AP | T058/T068, R22 | Prefer taker-buy share over up-close volume | — |
| MUR3-018 | A real breakout comes with heavier volume (pp.162, 164) | LAB | R03 gate ablation | RV ≥ 1.5 and taker share ≥ 55% within 1-3 bars, with vs without | Lo et al. 2000: volume conditioning added little |
| MUR3-019 | Volume divergence at new highs (pp.163-164) | AP | T058; R22 | Tighten exits or cut size only | — |
| MUR3-020 | Volume in reversal/continuation patterns (pp.163-164) | LAB | R17/R19 features | Leg volume per pivot | — |
| MUR3-021 | "Volume precedes price" (pp.164-165, 174) | KO | Brain card via R22 | Test whether divergence predicts reversal or only volatility | Belief only (Karpoff 1987 mixed) |
| MUR3-022 | On Balance Volume (pp.165-169) | AP | T068 (CVD supersedes OBV); R22 | Use OBV/CVD slope or divergence, never the level | No rigorous test |
| MUR3-023 | OBV variants, money flow (pp.166-167) | AP | T068, T036 | aggTrade aggressor flag gives exact signed volume | — |
| MUR3-024 | Limit days and abnormal bars distort volume rules (p.168) | AP | M§55 labels | Exclude cascade, outage and maintenance bars | — |
| MUR3-025 | OI rule 1: uptrend with rising OI is bullish (pp.169-171) | AP | T068, R23 | TREND_CONFIRMED_LONG context | — |
| MUR3-026 | OI rule 2: rising price, falling OI = short covering (pp.170-171) | AP | T068, R23 | Do not chase late longs (hypothesis) | Liquidations also cut OI |
| MUR3-027 | OI rule 3: downtrend with rising OI is bearish (pp.161, 170-172) | AP | T068, R23 | Require taker-sell share or falling funding | OI counts both sides: could be longs averaging down |
| MUR3-028 | OI rule 4: falling price and OI = long liquidation (pp.170-171) | AP | T068, R23 | "Complete" = OI drawdown ≥ q80 + liquidation burst + confirmed low | "Fallen enough" undefined in the book |
| MUR3-029 | OI flattening late in a trend warns of a turn (pp.172, 175) | ADOPT | Feature now; R24 gate is LAB | Tighten the trail, no adds | Gate acts only after crash replay |
| MUR3-030 | High OI at a top plus a sudden drop forces liquidation (pp.172-175) | ADOPT | Feature now; R24 gate is LAB (T011, T020) | Crowded-long flag shown as DATA | A short entry from it is a separate hypothesis |
| MUR3-031 | OI built up during a range intensifies the breakout (pp.173-175) | LAB | R25 | Grade breakouts; size may only be reduced | Worked example only |
| MUR3-032 | Rising OI confirms pattern completion (pp.174-175) | LAB | R25 | OI change over the break bar + 3 bars > 0 | — |
| MUR3-033 | OI can dip at the start of a new trend (p.174) | ADOPT | R04/R25 convention | Never require rising OI on the breakout bar itself | — |
| MUR3-034 | Blowoff tops and selling climaxes (pp.175-176) | AP | T011, T056, T058; R26 | No new longs, tighter stops on the flag | Duplicates the VSA climax |
| MUR3-035 | COT report and trader groups (pp.175-176) | KO | Brain card | Binance proxies go to R27; CME COT would need a source decision | No Binance COT |
| MUR3-036 | "Side with the commercials" (pp.176-179) | REJECT | Card; proxy test in R27 | Do not map top-trader ratios onto "commercials" | Binance has no hedger class; Sanders et al. 2004, Wang 2003 mixed |
| MUR3-037 | Options OI and put/call ratios (pp.177-179) | REJECT | None (options out of scope, T061, Q3) | Use funding and ratios instead | — |
| MUR3-038 | Long-term charts give perspective (pp.181-182) | AP | Phases 9-10 | Monthly bars are few (perps from 2019-09) | — |
| MUR3-039 | Continuation charts for expiring futures (pp.182-183) | AP | T084; D-05; R51 | Point-in-time back-adjustment; mask roll bars | — |
| MUR3-040 | Constant-maturity "Perpetual Contract" series (p.184) | AP | Phase 12 funding cash flows | Synthetic series are features, never fill prices | — |
| MUR3-041 | Long trends contradict the random walk (pp.184-185) | KO | Card MUR1-20 | Background only | Chart examples; perp history is short |
| MUR3-042 | Long-term patterns read like daily ones (pp.185, 192) | KO | Higher-timeframe context | Detectors on closed 1w/1M as context only | Tiny samples |
| MUR3-043 | Weekly and monthly reversals (p.185) | AP | R15 | Context only | — |
| MUR3-044 | Analyse top-down (pp.185-186) | AP | Phases 9-10 | HTF levels from closed bars, then triggers | — |
| MUR3-045 | No inflation adjustment needed (pp.186-187) | REJECT | None | — | Irrelevant to USDT-quoted futures |
| MUR3-046 | Long-term charts for analysis, not timing (p.188) | AP | Phases 9-10; R35 | HTF gives permission, LTF gives trigger and stop | — |
| MUR3-047 | Long-term S/R memory examples (pp.189-193) | LAB | R09 | Cluster weekly/monthly pivots; test against placebo levels | Hand-picked, survivorship |
| MUR3-048 | Log vs linear scale changes trendline signals (pp.193-194) | ADOPT | Card; R11, R12 | Log price by default; linear as a declared variant | — |
| MUR3-049 | Simple MA: definition, purpose, lag (pp.195-197) | AP | MI-F01 | Translate day counts on purpose (×1.4) | — |
| MUR3-050 | Which price to average; high/low MA band (p.198) | LAB | R28 variant | No signal while close is inside the band | — |
| MUR3-051 | Simple and linearly weighted MAs (p.199) | KO | Formula reference | Only inside a declared variant | No evidence LWMA is better |
| MUR3-052 | Exponential MA (pp.199-200, 221) | AP | MI-F01 (BUC-19) | alpha = 2/(n+1), SMA seed, warm-up ≥ 3-5n | — |
| MUR3-053 | Single MA crossover (pp.201-202) | LAB | R28 | Next-bar fill; slope-confirmation variant | Short n is cost-dominated |
| MUR3-054 | Long MAs win in trends, short ones at reversals (pp.202-203) | KO | CHAN2E-15 (Tier 3) | Only through Conditional Parameter Optimization | — |
| MUR3-055 | Double crossover (pp.203-205) | LAB | R28 | Sign change of MA_s − MA_l with a 0.1 ATR band | Sullivan et al. 1999 |
| MUR3-056 | Triple 4/9/18 crossover (pp.204-207) | LAB | R28 | Alert may only cut opposite exposure | — |
| MUR3-057 | Fixed-% MA envelopes (pp.207-208) | REJECT | None (ATR/sigma bands in R30) | — | Unscaled across symbols |
| MUR3-058 | Bollinger Bands (pp.209-210) | AP | T110 | Features; fade touches only in RANGE | Lento et al. 2007: unprofitable after costs |
| MUR3-059 | Bollinger Bands as targets (p.210) | LAB | R30 (T110 ledger) | Lower touch then mid-cross targets the upper band | — |
| MUR3-060 | Band width: squeeze and expansion (p.211) | AP | T110, M§33 | BW ≤ q10 over 180 bars; also a volatility-sizing input | Predicts volatility, not direction |
| MUR3-061 | A centred MA looks into the future (p.211) | ADOPT | Card; Phase 12 leakage gate (T064) | Reject centred or two-sided filters as features | — |
| MUR3-062 | MA lengths from cycles and Fibonacci numbers (pp.212-213, 218-219) | REJECT | None | Lengths from walk-forward with deflated Sharpe | Numerology |
| MUR3-063 | Weekly MAs track the primary trend (pp.213, 221) | LAB | R28 filter | Long only above SMA40w (280 daily bars) | — |
| MUR3-064 | MA pros and cons; ADX regime switch (p.214) | AP | T016; R41 | Switch only among validated strategies | — |
| MUR3-065 | MAs can smooth OI, volume, OBV (pp.214-215) | ADOPT | R04 convention | OI trend = sign of the EMA slope over several bars | — |
| MUR3-066 | Donchian 4-week rule (pp.215-216, 219-220) | AP | T162 (R29) | Add N = 28 calendar bars and the continuous mode to the T162 ledger | Cited studies are pre-1990; Park & Irwin 2007 found later decay |
| MUR3-067 | Non-continuous 4-week rule (Turtle-like) (p.217) | AP | T162 | 14/7 exits as ledger variants | — |
| MUR3-068 | Weekly breakouts as filters for MA signals (p.217) | LAB | R29 filter (T162 ledger) | Take an MA cross only if price clears the prior 14-bar high within 5 bars | — |
| MUR3-069 | Channel-based initial and trailing stops (pp.218-219) | AP | T162 | 14-bar low − 0.25 ATR; trail to the 7-bar low; never widen | — |
| MUR3-070 | To optimise or not; one parameter set for generalists (pp.220-221) | AP | T113, LR 8.3 | Shared parameters by default across all pairs | — |
| MUR3-071 | Common MA settings (pp.221-222) | LAB | R28 grid | Small grid declared in advance | — |
| MUR3-072 | Kaufman adaptive MA and efficiency ratio (p.222) | ADOPT | R31 (T016 input); KAMA under T114 | ER_10; thresholds fitted on training data | — |
| MUR3-073 | What oscillators are for (pp.223, 225-226) | AP | T016; R35 | Oscillator plans belong to RANGE, or serve as exits | — |
| MUR3-074 | Oscillators come second to the trend (p.226) | ADOPT | R35 validator | Overbought after a fresh breakout never triggers a counter-trend short | — |
| MUR3-075 | General oscillator rules (pp.226-227) | LAB | R33/R34/R36 | Causal extremes; midpoint crosses with the trend only | — |
| MUR3-076 | Momentum M = V − Vx (pp.228-229) | LAB | R32 | Log ROC; zero cross with a trend filter | — |
| MUR3-077 | Momentum shows acceleration (p.230) | LAB | R32 feature | M_t and its change | Base effect when old prices leave the window |
| MUR3-078 | The momentum line leads price (pp.230-233) | KO | Brain card | Measure lead time and false-alarm rate first | Partly mechanical |
| MUR3-079 | Zero-line crosses only with the trend (pp.231-232) | LAB | R32 | ROC_40 crosses 0 while close > rising SMA80 | — |
| MUR3-080 | Trendlines on momentum break first (p.231) | LAB | R33 | Causal lines through indicator pivots; warning use | — |
| MUR3-081 | Momentum limits drawn by eye (pp.232-233) | ADOPT | Card; Phase 12 leakage gate | Every threshold from past windows or training folds only | The book's method itself looks ahead |
| MUR3-082 | Rate of change (p.234) | AP | MI features | Log returns across symbols | — |
| MUR3-083 | Oscillator from the difference of two MAs (pp.234-237) | LAB | R32 pullback variant | D nears 0 without crossing, then turns: long; stop MA50 − 0.5 ATR | — |
| MUR3-084 | Commodity Channel Index (pp.237-238) | LAB | R36 | Pre-declare OB/OS or breakout variant; never switch after results | CCI is unbounded |

### 5.4 Part 4 (76 items, pp.238-328)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| M4-000 | Identity and coverage of part 4 (pp.238-328) | KO | Provenance | — | — |
| M4-001 | CCI as overbought/oversold, ±100, n = 20 (pp.238-239) | LAB | R36 variant A (T069 family) | Fade on the first close back inside ±100; RANGE only | z-score family; fails in trends |
| M4-002 | Lambert's original CCI: buy above +100 (p.238) | LAB | R36 variant B | Exit on a cross below 0 (our choice, labelled) | Opposite of M4-001; declare one per test |
| M4-003 | Why RSI exists; "relative strength" misnomer (pp.239-240) | KO | Feature naming | Keep RSI and ratio RS (R45) separate | — |
| M4-004 | RSI formula, 14 periods, length effects (pp.240-242) | AP | MI-F01 (Wilder RSI pinned) | RSI_SMA only as a declared variant; guard zero averages | Wilder vs simple averaging give different values |
| M4-005 | RSI 70/30, shifted to 80 in bulls and 20 in bears (pp.241-242) | LAB | R34 | Regime from the 1d close vs SMA200/280 | — |
| M4-006 | RSI failure swings (pp.242-243) | LAB | R34(b) | 5-point RSI zigzag; trigger on the middle trough or peak break | Two charts, no statistics |
| M4-007 | RSI divergence in the extreme zones (p.244) | LAB | R33 | Dated at confirmation, never at the pivot bar | — |
| M4-008 | Trendlines and MAs on RSI (p.244) | LAB | R33 Tier 3 | Lines through confirmed RSI pivots only | — |
| M4-009 | Overbought can stay overbought (pp.244-245) | ADOPT | R35 validator | OB/OS may gate or rank, never trigger alone | — |
| M4-010 | Two-step danger-zone protocol (p.245) | LAB | R34(d) | Stage 1 defensive on existing positions only; stage 2 is the trigger | — |
| M4-011 | RSI 50 midline (p.245) | LAB | R34(c) | Cross of 50 with the trend only | Chong & Ng 2008 is one market, UNVERIFIED |
| M4-012 | Re-cross of 30/70 as the trigger (pp.245-246) | LAB | R34(a), T069 ledger | RANGE regime only | BATCH-1: RSI 30/70 lost (weak theses) |
| M4-013 | Stochastics %K, fast and slow %D (pp.246-247) | LAB | R36 | HH = LL means NO_SIGNAL | — |
| M4-014 | Stochastic divergence with a K/D trigger (pp.247-248) | LAB | R36/R33 | Setup expires after 10 bars | — |
| M4-015 | Weekly sets direction, daily sets timing (pp.247, 256-257) | ADOPT | R35(5) | HTF state from its last closed bar; a forming bar is look-ahead | — |
| M4-016 | RSI and stochastics both extreme (pp.247, 249) | KO | Brain card via R36 | Weak extra evidence | Highly correlated; not independent |
| M4-017 | Williams %R (pp.249-250) | REJECT | None (dedupe in R36) | — | Inverted %R equals fast %K |
| M4-018 | Oscillator length = half the dominant cycle (p.250) | LAB | R48 under T046 | Causal P_dom on a trailing window | Trading-day mapping does not carry over |
| M4-019 | Trend first: oscillator signals only with the trend (p.251) | ADOPT | R35(1) | Counter-trend signals act as exits only | — |
| M4-020 | Oscillator role depends on regime (pp.251-252) | ADOPT | R35(2)-(4) | Clause (2) runs as an ablation (section 3) | — |
| M4-021 | MACD 12/26/9 crossovers (pp.252-253) | LAB | R37 ablation vs MI-F01 EMA stack | HIST = MACD − SIG; sign change at the close | MA-crossover evidence (Sullivan et al. 1999) |
| M4-022 | MACD zero line, distance as OB/OS (pp.253-254) | LAB | R37 | PPO extremes at rolling q10/q90 | — |
| M4-023 | MACD divergences and trendlines (p.254) | LAB | R33 | Trigger on a MACD/signal cross after the divergence | — |
| M4-024 | MACD histogram turns: early warning, best for exits (pp.255-257) | LAB | R37(c), Phase 11 | Tighten or take partial profit; never a counter-trend entry | One weekly chart |
| M4-025 | Never use divergence or histogram turns to fade the trend (pp.251, 255) | ADOPT | R35(1) | Reject such entries unless the exact rule passed the Lab | — |
| M4-026 | Principle of contrary opinion (pp.257-258) | KO | Brain card | Sentiment is context that needs price confirmation | — |
| M4-027 | Bullish Consensus 75/25 (p.258) | LAB | R27 input | S = 100·r/(1 + r) from the account ratio; percentile thresholds | Advisory polls are not crowd positions |
| M4-028 | Contrary opinion measures buying power left (p.259) | KO | Brain card | Funding + OI + lopsided L/S as the perp analogue | Unverified predictive value |
| M4-029 | Strong vs weak hands arithmetic (p.259) | LAB | R27 weak-longs flag | r_g ≥ q95 and r_top < r_g | — |
| M4-030 | Consensus 90/20 extremes; wait for a turn (p.260) | LAB | R27 | Never act on the level alone | — |
| M4-031 | OI filter for contrarian trades (p.260) | LAB | R27 mandatory condition | No contrarian entry while OI still rises | Missing OI = NO_TRADE |
| M4-032 | COT check: hedgers below 50% of OI (p.260) | REJECT | None (data unavailable) | Do not invent a substitute | — |
| M4-033 | Reaction to news at sentiment extremes (pp.260-261) | KO | Card MUR1-07 (T013) | Price response in a window after the event is a warning flag only | — |
| M4-034 | Contrary opinion needs price confirmation (p.261) | LAB | R27 | Break of the last minor swing or a divergence | — |
| M4-035 | Barron's sentiment polls, II 55/35 (pp.261-262) | REJECT | None | — | Stock polls; no allowed source |
| M4-036 | % of issues above 10/30-week MAs (pp.262-263) | ADOPT | R46 | k = 70 and 210 days on a point-in-time universe | Signals only via the Lab |
| M4-037 | P&F: pure price, time ignored (pp.265-267) | LAB | R38 Tier 3 | Build from 1m klines or aggTrade | — |
| M4-038 | Basic P&F buy and sell signals (pp.267-268, 279) | LAB | R38 | Trigger prices known in advance | — |
| M4-039 | Box and reversal size set sensitivity (pp.268-270) | LAB | R38 | Count every (p, r) as a trial | Anderson & Faff 2008: parameter-sensitive (UNVERIFIED) |
| M4-040 | Building the 1-box chart (pp.270-273) | LAB | R38 engine | Timestamp every box | — |
| M4-041 | Horizontal count (pp.274-275) | LAB | R38 | Context target; hit rate before stop | No accuracy test (BATCH-7 X03) |
| M4-042 | P&F reversal patterns (pp.275-277) | LAB | R38 Tier 3 | Fulcrum with our D and M parameters | Rare |
| M4-043 | 3-box chart from highs and lows (pp.277-279) | LAB | R38 engine | 1m data resolves intrabar order | — |
| M4-044 | Chartcraft order rules (p.279) | LAB | R38 | Bull/bear state with trailing levels | Flatten before reversing (M6-74) |
| M4-045 | Simple signals B-1/S-1, B-2/S-2 (pp.280-281) | LAB | R38 | The main candidates | — |
| M4-046 | Complex signals B-3 to B-5 (pp.280-281) | LAB | R38 Tier 3 | Separate hypotheses | Tiny samples |
| M4-047 | P&F trendline breakouts B-6 to B-8 (pp.280-281) | LAB | R38 Tier 3 | B-7 channel anchor UNSTATED | — |
| M4-048 | Fast markets: rely on simple signals (p.282) | KO | Brain card | Prefer simple P&F signals | — |
| M4-049 | 45-degree P&F lines (pp.282-286) | LAB | R38 filter | Exact in box units | — |
| M4-050 | Horizontal and vertical P&F objectives (p.286) | LAB | R38 | Context targets in log space | — |
| M4-051 | P&F tactics 1-6 (pp.286-287) | LAB | R38 | Each variant a separate template and trial | — |
| M4-052 | Trail stops under the last O column (p.287) | LAB | R38, Phase 11 | Added to the fixed stop (T006); adds only on winners | — |
| M4-053 | Pole rule after 10+ boxes (p.288) | LAB | R38 | Stop at the 3-box reversal point | Squeeze poles fill with slippage |
| M4-054 | Six P&F chart wins (pp.288-291) | REJECT | Card | Not evidence | Hand-picked; no losers, costs or slippage counted |
| M4-055 | Log P&F with a volatility box (pp.292-294) | LAB | R38 | Box from trailing volatility, frozen per fold | — |
| M4-056 | P&F moving averages (pp.294-296) | KO | Reference | Completed columns only, if ever used | Murphy: no help in ranges |
| M4-057 | P&F breadth and RS indicators (p.292) | KO | Later part of R46 | Bullish percent once R38 exists | — |
| M4-058 | Candle basics per Morris (pp.297-301) | KO | Nison module | Numeric thresholds are defaults to tune | Duplicates Nison |
| M4-059 | Reversal patterns need a prior trend (10-period MA) (pp.301-302) | LAB | R39 | Evaluate on bars before the pattern | — |
| M4-060 | Dark cloud cover (p.302) | KO | Nison module | Relaxed versions get separate IDs | Gap condition almost never fires on 24/7 klines |
| M4-061 | Piercing line (pp.302-303) | KO | Nison module | As M4-060 | As M4-060 |
| M4-062 | Evening and morning star (pp.303-304) | KO | Nison module | Strict and relaxed IDs | Strict stars nearly absent on 24/7 data |
| M4-063 | Rising and falling three methods (pp.304-305) | KO | Nison module | Strict and flexible IDs | Duplicate |
| M4-064 | Detect candles from numbers, not pixels (p.306) | ADOPT | Card; Phase 10 detection | Never inferred by brains from chart images | — |
| M4-065 | Morris oscillator presignal filter (pp.306-307) | LAB | R39 | Bullish only with slow D < 20; bearish only with D > 80 | Marshall et al. 2006: candlesticks unprofitable |
| M4-066 | Filtered candles "almost always" signal earlier (p.308) | REJECT | Card | Measure lead time vs an MA baseline if R39 runs | No evidence |
| M4-067 | Morris candle library and its discrepancies (pp.309-317) | KO | Nison module | Follow Nison where they differ | Misprints flagged |
| M4-068 | Elliott history; pattern > ratio > time (pp.319-320) | KO | Background | — | — |
| M4-069 | Basic Elliott cycle 5-3 and degrees (pp.320-323) | KO | R40 (rejected as input) | — | Subjective counts |
| M4-070 | A correction never unfolds in five waves (p.323) | LAB | Lowest Lab priority | 5- vs 3-swing counter-trend legs with a fixed zigzag; report k sensitivity | — |
| M4-071 | Elliott and Dow (p.324) | KO | Background | — | — |
| M4-072 | Zig-zag correction 5-3-5 (pp.324-326) | KO | R40 context | — | — |
| M4-073 | Flat corrections 3-3-5 (pp.326-328) | KO | R40 context | — | — |
| M4-074 | One causal pivot detector for all swing rules (reader) | ADOPT | R01; Phase 12 leakage | Signals dated at confirmation | — |
| M4-075 | Data guards and 24/7 translation for Ch.10-11 tools (reader) | AP | M§55; ratia-07 checks | Kline continuity check; one named price series per plan | — |

### 5.5 Part 5 (82 items, pp.328-418)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| B4P5-01 | Scope and page mapping of part 5 | KO | Provenance | — | — |
| B4P5-02 | Elliott irregular flats (figures) (pp.328-329) | KO | R40 context | — | — |
| B4P5-03 | Elliott triangle as wave 4 or b (pp.329-331) | KO | R40 context; triangles tested in R19 | Do not label wave 4 | Subjective |
| B4P5-04 | Rule of alternation (pp.331-332) | KO | Brain card | Narrative only | Subjective label, no evidence |
| B4P5-05 | Elliott channels (pp.332-334) | KO | R12/R40 context | Never an entry | — |
| B4P5-06 | Previous fourth wave as bear-market floor (pp.334, 341) | KO | Brain card | Never sets stops or size | Depends on subjective degree |
| B4P5-07 | Fibonacci sequence properties (pp.334-335) | KO | Brain card | — | True arithmetic; market respect unproven |
| B4P5-08 | Fibonacci wave-ratio targets, eight rules (pp.335-336) | KO | R40 context | Context or tightening at confluence only | With eight ratios one always fits |
| B4P5-09 | Fibonacci retracements 38.2/50/61.8 (pp.336-338) | LAB | R13 | Exact levels vs ±5% neighbours and random depths | 2022 ESWA: no Fibonacci effect |
| B4P5-10 | Fibonacci time targets (pp.338-339) | REJECT | Card | — | Chance covers about 77% of turns with 8 anchors; Fig 13.28 arithmetic wrong |
| B4P5-11 | Time relationships can always be found afterwards (p.340) | AP | T113 discipline | Fixed anchors, counted variants, random-anchor null | — |
| B4P5-12 | Confluence of form, ratio and time (p.338) | KO | Brain context | At most a reason to tighten, with non-Elliott confirmation | — |
| B4P5-13 | Elliott in stocks vs commodities (p.340) | KO | Brain card | Overlap tests on closes or mark price | — |
| B4P5-14 | Elliott works best on widely followed markets (pp.340-341) | KO | R40 | BTC/ETH only, if ever | — |
| B4P5-15 | Elliott summary rules (pp.341-342) | KO | R40 | Hard rules may only invalidate a count | — |
| B4P5-16 | Do not force counts; combine with other tools (p.342) | ADOPT | Plan validator (card) | Ambiguous count means ELLIOTT = NONE; never the sole basis | — |
| B4P5-17 | Time as the missing dimension; time windows (pp.343-344) | REJECT | None (T046) | Never suppress exits on cycle timing | — |
| B4P5-18 | Dewey's cycles across unrelated series (pp.344-348) | REJECT | Card B4P5-33 | — | Slutsky-Yule pseudo-cycles; multiple comparisons |
| B4P5-19 | Cycle anatomy (Hurst) (pp.348-351) | KO | Reference; causal troughs via R01 | Store trough time and confirm time | — |
| B4P5-20 | Principle of summation (pp.351-352) | REJECT | None (T046) | — | Premise of spectral forecasting, rejected |
| B4P5-21 | Principle of harmonicity (pp.352, 354) | KO | R48 | Pre-registered grid P, P/2, 2P if ever tested | — |
| B4P5-22 | Principle of synchronicity (pp.353-354) | AP | R7 cluster cap; T007 | Not a timing signal | — |
| B4P5-23 | Principle of proportionality (p.353) | KO | Brain card | Random-walk range grows with √time, not linearly | — |
| B4P5-24 | Nominal cycle model (pp.353-355) | REJECT | None | Lengths from walk-forward | Contradicted by the book's own examples |
| B4P5-25 | Cycles explain patterns (Hurst) (pp.355-358) | KO | Brain card | — | Sums of sines can draw any shape |
| B4P5-26 | Dominant cycles; top-down cycle analysis (pp.358-359) | KO | Brain card | — | Fixed calendar cycles not assumed |
| B4P5-27 | Kondratieff long wave (pp.359-360) | REJECT | None | — | A handful of observations |
| B4P5-28 | Trade trading-cycle troughs with the primary cycle (p.361) | LAB | R06 | Higher-degree UP, confirmed minor low, break of minor high | — |
| B4P5-29 | The next longer cycle sets the trend (p.361) | ADOPT | Plan validator (card B4P5-48) | Counter-trend plans need their own validated rule and smaller risk | Never block protective exits |
| B4P5-30 | 28-day cycle, lunar rule, the 4-week rule (p.362) | AP | T162 (R29) | Channel from the previous N bars only, close-based | Lunar rule rejected: small effects, not tradable |
| B4P5-31 | Left and right translation (pp.362-364) | LAB | R48 Tier 3 | r from completed cycles between confirmed troughs | — |
| B4P5-32 | Visual cycle fitting, cycle arcs (pp.363-368) | REJECT | None | — | In-sample curve fitting with free period and phase |
| B4P5-33 | Seasonal cycles in commodities, currencies, bonds (pp.369-372) | REJECT | Card | Only the hour-of-week profile (T008) survives as a size reducer | In-sample 15-year averages |
| B4P5-34 | Stock-market calendar seasonality (p.373) | REJECT | Card B4P5-33 | — | Data-mined almanac |
| B4P5-35 | January Barometer (p.373) | REJECT | Card B4P5-33 | — | One observation a year |
| B4P5-36 | Four-year presidential cycle (p.373) | REJECT | Card B4P5-33 | Never a trigger or size input; halving-cycle narratives too | 3-4 observations |
| B4P5-37 | Tune lengths to the dominant cycle (p.374) | LAB | R48 (T046 gate) | Must beat fixed defaults OOS | — |
| B4P5-38 | MESA; cycle mode vs trend mode (pp.374-375) | AP | T016; T046/T064 | Causal candidates only | — |
| B4P5-39 | The computer is only a tool (pp.377-378, 390-391) | KO | Brain card | Impressive AI output is not competence | — |
| B4P5-40 | Too many indicators; use the basics (pp.379-381) | AP | T113, T059 | Count trials; keep the core small | — |
| B4P5-41 | Wilder's Parabolic SAR (pp.381-384) | LAB | R41 exit variant (T006) | Added to the fixed stop on closes or mark price | Always-in SAR rejected |
| B4P5-42 | Markets trend only about 30% of the time (p.384) | KO | T016 measurement | Measure per symbol and timeframe | Wilder's guess |
| B4P5-43 | ADX trend-strength filter, 20 and 40 (pp.384-387, 390) | ADOPT | R41 (T016 input) | TREND if ≥ 20 and rising; WEAKENING on a turn down from > 40 | Thresholds checked OOS per timeframe |
| B4P5-44 | DMI crossover (p.385) | LAB | R41 | Paired with the ADX regime | — |
| B4P5-45 | DMI as a filter on the Parabolic (pp.385-386, 390) | LAB | R41 | Flips taken only when the DI order agrees and ADX rises | — |
| B4P5-46 | Advantages of mechanical systems (p.387) | KO | Brain card | — | — |
| B4P5-47 | Systems cannot switch themselves off or anticipate reversals (p.388) | AP | T016 NO_TRADE; R00 regime splits | Report range-period drawdown separately | — |
| B4P5-48 | Mechanical trend signal as a discipline filter (p.389) | ADOPT | Plan validator (card) | Veto counter-trend entries without a validated counter-trend rule | — |
| B4P5-49 | System signals as screening alerts (p.389) | AP | M§15 | Data-quality and liquidity filters first | — |
| B4P5-50 | Expert tools, building and optimising systems (pp.389-390) | KO | Brain card | Detectors causal; optimisation walk-forward | — |
| B4P5-51 | Forecasting, timing, money management (pp.393-394) | AP | Architecture | Brains, fast layer, Risk Engine | — |
| B4P5-52 | Money management is about survival (pp.394-395) | KO | Brain card | — | — |
| B4P5-53 | Four futures money-management guidelines (pp.395-396) | AP | Phase 4 R6/R7 (card) | Cap risk to stop and notional, not margin | Murphy's 50%/5%/10-15% numbers rejected for leveraged crypto |
| B4P5-54 | Diversification depends on correlation (pp.396-397) | AP | T093, R7 | Effective N ≈ 1.18 for four crypto longs | — |
| B4P5-55 | Protective stops; distance trades noise for loss (p.397) | AP | M§24, T006, R6 | Structure plus ATR buffer; size = budget / distance | — |
| B4P5-56 | Reward-to-risk at least 3:1 (pp.397-398, 408) | AP | Phase 4 net R:R floor (BATCH-7 G04) | Calibrated targets, costs included; user owns RR_min | "Best traders win 40%" has no source |
| B4P5-57 | Let profits run, cut losses short (pp.398, 408) | AP | T006; M§26 | — | — |
| B4P5-58 | Trending units vs trading units (pp.398-399) | LAB | Phase 11/15 exit design | Partial TP on trading units, wide trail on trending units | Check min notional; re-entry needs a fresh check |
| B4P5-59 | Add size after an equity dip (p.399) | REJECT | Card; Phase 4 negative test | Keep only: do not scale up after a hot streak | Martingale-like; conflicts with M§26, T081, T139 |
| B4P5-60 | Tactics combine technicals, money management, orders (p.400) | KO | LR 6.1 vocabulary | — | — |
| B4P5-61 | Breakout entry: anticipate, break or pullback (pp.400-401) | LAB | R43 | 0.25/0.5/0.25 tranches within the risk cap | — |
| B4P5-62 | Tight trendline break as a trigger (pp.401-402) | LAB | R11/R13 | Close beyond a line through confirmed pullback highs | — |
| B4P5-63 | S/R for entries, adds and stops (p.401) | LAB | R09 | Stop below the breakout level or nearest support | — |
| B4P5-64 | 40-60% retracement zone (p.402) | LAB | R13 | Random-depth null | — |
| B4P5-65 | Gaps as timing levels (p.402) | KO | R16 | Artifact gaps mean NO_TRADE | Rare on Binance |
| B4P5-66 | Confluence entry with a tight counter-trendline break (p.402) | LAB | R13 | HTF UP + zone + one more confluence + line break | — |
| B4P5-67 | Stops from chart levels and money management (p.403) | AP | PLAN R6 | Never move the stop to fit a size | — |
| B4P5-68 | Order types and trade-offs (pp.403-405) | AP | Phase 5 (T012, T094, T006 algoOrder, T039) | Price-capped IOC; reduce-only STOP_MARKET; declare workingType | — |
| B4P5-69 | Top-down chart sequence; intraday only for timing (pp.405-407, 409) | AP | Phases 9-10 | — | — |
| B4P5-70 | Intraday 14-bar stochastic signals (pp.406-407) | LAB | R36 | Only inside an already decided direction | Hand-picked examples |
| B4P5-71 | Murphy's intraday pivot-point timing (pp.407-408) | KO | R44 | Revisit after a year of TradFi-perp history | Session-based |
| B4P5-72 | Pyramiding rules (p.408) | AP | Phase 4 re-approval (T162c, RK-55) | Each add smaller, winners only | — |
| B4P5-73 | Never meet a margin call; close losers first (pp.408-409) | AP | Phase 4 | De-risk losers first unless correlation logic says otherwise | — |
| B4P5-74 | Summary trading rules (pp.408-409) | AP | Phases 4-11 | — | — |
| B4P5-75 | Decide away from the market; ignore media; keep it simple (p.409) | AP | Phases 9-10; T013 | Prefer fewer, robust features | — |
| B4P5-76 | Stocks, asset allocation, managed futures (pp.409-411) | KO | Brain card | Real diversification on Binance is scarce | — |
| B4P5-77 | Market Profile introduced (p.411) | AP | T083, R49 | — | — |
| B4P5-78 | All markets are linked; futures lead (pp.413-415) | AP | T040 | Context only | — |
| B4P5-79 | Program trading: premium, fair value, convergence (pp.415-416) | AP | T041 | Cash-and-carry needs spot, out of scope (T024, Q2) | — |
| B4P5-80 | Bonds lead stocks; deflation decoupling (pp.416-417) | AP | T040 | Disable when the measured correlation flips | — |
| B4P5-81 | Commodities vs bonds; the dollar drives commodities (p.418) | KO | R53 context | — | — |
| B4P5-82 | Notes for the skeptic (reader) | KO | Card M2-77 | Verify Lukac 1988's period and Hudson & Urquhart's venue | — |

### 5.6 Part 6 (87 items, pp.418-508)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| M6-01 | Bonds and commodities trend oppositely (p.418) | KO | R53 context | — | Visual only |
| M6-02 | Dollar vs commodities and gold; gold leads (pp.419-420) | KO | R53 | XAUUSDT as context only | No dollar index on Binance |
| M6-03 | Intermarket ripple chain (pp.420, 430, 460) | KO | Brain card | — | — |
| M6-04 | Sector rotation keyed to bonds vs commodities (pp.421-422, 424) | AP | T032 | Causal validation | — |
| M6-05 | Related equity groups lead their futures (pp.421-422) | AP | T032 lead-lag | FDR control over many pairs | No lag length given |
| M6-06 | Strong dollar favours small caps (p.422) | KO | Brain card | — | Equity-only |
| M6-07 | Relative-strength ratio line (pp.423-424) | AP | T032, R45 | Ratio trades need Phase 5 two-leg execution | — |
| M6-08 | Rotate into groups whose RS turns up (pp.424-425) | AP | R45 | RS crosses its SMA20; window chosen on training data | One example |
| M6-09 | RS within a group; RS breakout (p.426) | AP | R45 | RS closes above its own ceiling | — |
| M6-10 | Top-down market approach (pp.427, 433) | AP | M§14, M§15 | — | — |
| M6-11 | Intermarket relations change with the regime (pp.427-428) | AP | Q10; T078 | Re-estimate per regime; never hedge credit | — |
| M6-12 | Weight relations by measured correlation (pp.428-429) | AP | T007 | Past data only | Rolling correlation is unstable |
| M6-13 | Intermarket filter on a system (Ruggiero) (p.429) | AP | T007 pattern | Downward-only gate | No results given |
| M6-14 | Neural networks for intermarket (VantagePoint) (pp.429-430) | REJECT | None | Any ML model goes through the Lab | Vendor claim |
| M6-15 | Support break on a fund chart (pp.430-431) | KO | R18 illustration | — | One example |
| M6-16 | Breadth data set (pp.433-435) | ADOPT | R46 | Point-in-time TRADING USD-M perps | Include later-delisted symbols |
| M6-17 | Headline up while breadth is down (pp.434-435) | ADOPT | R46 narrow-rally flag | BTC up while the equal-weight basket falls | One day shown |
| M6-18 | Advance-decline line (p.436) | ADOPT | R46 | Normalised net advances | — |
| M6-19 | AD divergence (p.437) | LAB | R46/R33 | Causal swings matched within a window | No systematic test known |
| M6-20 | Daily AD divergence needs weekly confirmation (p.437) | LAB | R46 | Two severity levels | — |
| M6-21 | AD ratio for a growing universe (pp.437-438) | ADOPT | R46 | 1000·(A − D)/(A + D); guard D = 0 | — |
| M6-22 | McClellan Oscillator (pp.438-439) | ADOPT | R46 | EMA 0.10 − EMA 0.05 of normalised NA; refit thresholds | NYSE ±100 does not transfer |
| M6-23 | McClellan Summation Index (pp.439-440) | ADOPT | R46 | Cumulative oscillator | — |
| M6-24 | New highs vs new lows, 10-day averages (pp.440-441) | ADOPT | R46 | 90-day window; NL-above-NH cross is a Lab signal | Young listings bias it |
| M6-25 | New High-New Low index (pp.441-442) | ADOPT | R46 | Daily and cumulative forms | — |
| M6-26 | Upside vs downside volume (pp.443-444) | ADOPT | R46 | Quote volume; distinct from per-symbol CVD | — |
| M6-27 | Arms Index (TRIN) (pp.444-445) | ADOPT | R46 | Context; contrarian spikes only via the Lab | Brown & Cliff 2004: little predictive power (UNVERIFIED) |
| M6-28 | TRIN with TICK intraday (p.444) | LAB | R46 Tier 3 | From the all-market ticker | "Trending" undefined |
| M6-29 | Smoothed Arms thresholds and crossovers (pp.445-446) | LAB | R46 Tier 3 | Refit thresholds; test both cross directions | Direction unspecified |
| M6-30 | Open Arms (components averaged first) (p.446) | ADOPT | R46 | Average components, then take the ratio | — |
| M6-31 | Equivolume: breakouts need wide boxes (pp.447-448) | AP | R03, T058 | — | Duplicates VSA |
| M6-32 | CandlePower display (pp.448-449) | REJECT | None | — | A display format |
| M6-33 | Breakouts confirmed by broader averages (pp.449-450) | LAB | R05 confirmation as a filter | Window W pre-declared | — |
| M6-34 | Tech leadership ratio (p.450) | AP | T032, R45 | Alt-basket/BTC as a risk-appetite feature | — |
| M6-35 | Small caps lagging large caps (pp.450-451) | AP | T032, R45 | Warning flag only | — |
| M6-36 | Dow confirmation; agreement across averages (p.452) | ADOPT | R05 agreement count | Feature only | Crypto lines are correlated; the count overstates evidence |
| M6-37 | Combine techniques by situation (pp.453-454) | AP | M§16 debate; T059 ablation | — | More factors, more false discoveries |
| M6-38 | 23-point technical checklist (pp.454-455) | ADOPT | Card; brains' analysis template | Each item maps to a feature; unvalidated ones are context only | — |
| M6-39 | Eight pre-trade plan questions (p.455) | AP | Plan completeness (CHAN2E-09, BUC-30) | Eight fields required; Risk Engine clips size | — |
| M6-40 | Knowledge, discipline, patience (p.455) | KO | Brain card | — | — |
| M6-41 | Coordinate technical and fundamental analysis (pp.455-456) | ADOPT | Plan validator (card B4P5-48) | Theses against the trend need explicit criteria or smaller size | — |
| M6-42 | TA under other names (pp.456-460) | KO | Background | — | Opinion |
| M6-43 | Fed research cited as validation (pp.459-460) | KO | Card | Background on why old FX evidence does not transfer | Chang & Osler 1999 narrow; Neely et al. 2009 decay |
| M6-44 | Independent testing first (p.463) | AP | Phase 15 | — | — |
| M6-45 | Demand Index (pp.463-464, 473) | LAB | R47 (blocked) | Build only after a verified reference formula | As printed it cannot go negative |
| M6-46 | Demand Index divergence + zero cross (pp.464-465) | LAB | R47 | Weekly bars | One market |
| M6-47 | Indicator trendline breaks before price (pp.465-466) | LAB | R33/R47 | Early entry one bar after the indicator break | One stock |
| M6-48 | Herrick Payoff Index with OI (p.466) | LAB | R47 (blocked) | Needs the OI tape and a verified formula | Formula not in the book |
| M6-49 | HPI zero crosses; weekly cuts whipsaws (pp.466-467) | LAB | R47 | Persistence of ≥ 2 closes | — |
| M6-50 | HPI divergences (pp.467-468) | LAB | R47 | Causal pivots | One market |
| M6-51 | True Range and ATR (p.469) | AP | MI-F01 (BUC-08) | Wilder smoothing pinned | — |
| M6-52 | STARC bands as a no-chase filter (pp.469-470) | LAB | R30 ablation | No new long at or above STARC+ | One market, one year |
| M6-53 | Keltner channel breakout (Raschke) (pp.470-471) | LAB | R30 | Compare with T162 | One example |
| M6-54 | Keltner breakout then pullback to EMA20 (pp.471-472) | LAB | R30 | Stop at EMA20 − 1 ATR | One example |
| M6-55 | ATR bands are tools, not systems (p.472) | KO | Brain card | — | — |
| M6-56 | Market Profile as a price distribution (pp.475-478) | AP | T083 | — | Academic support UNVERIFIED |
| M6-57 | TPO construction (pp.478-479) | AP | R49 | Session = UTC day, declared | — |
| M6-58 | Auction principles (pp.479-480) | KO | Brain card | — | — |
| M6-59 | Balance and imbalance cycle (p.481) | AP | T016, T112 | — | — |
| M6-60 | Two timeframes; initial balance (pp.481-482) | LAB | R49 | Test 00:00 vs 13:30 UTC anchors | Crypto has no open |
| M6-61 | Accepted vs rejected prices (p.482) | AP | T083 | — | — |
| M6-62 | Initiating vs responsive activity (p.483) | AP | T083 + T036 | Aggressor volume against the prior value area | — |
| M6-63 | Day types (pp.484-485) | AP | R49 | Labelled after the session only | — |
| M6-64 | Extremes and single prints (pp.486-487) | AP | R49 | Revisit hypothesis goes to the Lab | — |
| M6-65 | Range extension direction (p.488) | AP | R49 | — | — |
| M6-66 | Value area, POC, TPO imbalance (pp.488-489) | AP | R49 | Exclude the TPO-imbalance rule | Text and examples contradict |
| M6-67 | Value-area migration (p.489) | AP | R49 | Define overlap cases | — |
| M6-68 | Composite profile balance, then break (pp.483, 489-491) | LAB | R49 | abs(skew) ≤ 0.2 counts as balanced | One example |
| M6-69 | Market Profile advantages (pp.490-491) | KO | Brain card | — | Assertions |
| M6-70 | System goal: a robust concept; objective rules (pp.493, 497) | AP | LR 6.1; R52 objectivity check | — | — |
| M6-71 | Why mechanical (pp.494, 502) | KO | Brain card | — | — |
| M6-72 | Five-step system-building plan (pp.494-500) | AP | Phase 12 visual check (ratia-07) | — | — |
| M6-73 | Concept design principles (p.495) | KO | Brain card | Rationale, simplicity, positive expectancy | — |
| M6-74 | Exits matter most; no automatic reversal (p.496) | ADOPT | Phase 5/11 order policy (card) | Flatten, confirm, then treat any opposite entry as a new plan | — |
| M6-75 | Three system families (pp.496-497) | KO | Brain card | Counter-trend templates need an exchange stop, no averaging down | H&S "highly reliable" unsupported |
| M6-76 | Futures test data: continuous then actual contracts (p.498) | AP | T084; R51 | Perpetual returns include funding | — |
| M6-77 | Full-sample testing; costs added at the end (p.498) | REJECT | Card | Keep only the robustness checks (M6-78) | Costs can flip the sign on short horizons |
| M6-78 | Robustness across parameters, periods, markets (pp.498, 500) | ADOPT | R52 report rows | ±20% plateau; 3 of 4 sub-periods; ≥ 60% of symbols | Making them gates is a GOVERN change (LR 9); correlated symbols weaken the cross-symbol check |
| M6-79 | Fewer than 5% of ideas test profitably (p.500) | KO | Brain card via R52 | Supports trial counting | Anecdotal |
| M6-80 | Equity curve, drawdown, profit factor, average trade (pp.500-501) | ADOPT | R52 report rows | All drawdowns from the high-water mark | — |
| M6-81 | Money management and diversification (p.501) | AP | Phase 4 | Crypto diversification is limited (T093) | — |
| M6-82 | Zweig/Davis 4% model, exact code (p.499) | LAB | R50; pivot mode C in R01 | Next-open fills | — |
| M6-83 | 4% model 36-year summary, PF 2.79 (pp.502-503) | REJECT | Card | Not a prior | In-sample, no costs, non-investable geometric index |
| M6-84 | Nearest contract; roll on volume erosion (pp.505-506) | AP | D-05; R51 | Roll when OI and volume migrate | — |
| M6-85 | Next-1, Next-2 and Gann contracts (pp.506-507) | AP | T041 continuousKlines | — | — |
| M6-86 | Continuous contracts for long backtests (p.507) | ADOPT | R51 | Ratio back-adjust; roll gaps never trigger breakouts | — |
| M6-87 | Constant-forward continuous contract (p.508) | AP | T041 | Never a fill price | — |

### 5.7 Part 7 (35 items, pp.508-542)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| M7-01 | Constant-forward continuous contract (CSI Perpetual Contract) (pp.508-510) | AP | T041, T084; R51 | Flag interpolation weight outside [0, 1]; never fill on it; mask roll bars | Synthetic prices never traded |
| M7-02 | Term-structure slope as an expectations gauge (p.509) | AP | T041 | Point-in-time annualised basis; contango-percentile hypotheses to Phase 15 | — |
| M7-03 | Advance-decline line and divergence (p.511) | ADOPT | R46 | Ratio form | Crypto breadth is one factor |
| M7-04 | Arms Index with 1.20/0.70 thresholds (pp.511-512) | ADOPT | R46 | Refit thresholds as percentiles | NYSE-calibrated |
| M7-05 | McClellan Oscillator and Summation Index (p.516) | ADOPT | R46 | Warm-up ≥ 3/alpha bars | — |
| M7-06 | Bollinger Bands 20/2 (p.512) | AP | T110 | Fix population SD in code | Lento et al. 2007 |
| M7-07 | Fixed-% MA envelopes (p.513) | REJECT | None | Use ATR or SD bands | Unscaled |
| M7-08 | MACD 12/26/9 and histogram (pp.515-516) | LAB | R37 | HIST = MACD − signal | Glossary sign reversed |
| M7-09 | Momentum and ROC, 10 periods (pp.516, 518) | LAB | R32 | Log ROC across symbols | — |
| M7-10 | RSI 70/30 plus divergence (p.518) | LAB | R34 | Named RSI variant | — |
| M7-11 | Stochastics 14/3, crosses inside 80/20 (p.519) | LAB | R36 | Guard HH = LL | — |
| M7-12 | MA rules: single close cross, two-MA crossover (pp.514-521) | LAB | R28 | Regime-filtered | — |
| M7-13 | On-balance volume (p.517) | AP | T068 (CVD) | — | — |
| M7-14 | Open interest: rising OI supports the trend (p.517) | AP | T068, Q7; R04 | Sample at bar close; exclude mechanical moves | Predictive value UNVERIFIED |
| M7-15 | Confirmation vs divergence; volume with the trend (pp.512-513, 521) | LAB | R33/R22 | Signal at P2's confirmation | — |
| M7-16 | Head and shoulders, top and inverse (pp.514-515) | LAB | R17 | — | — |
| M7-17 | Double and triple tops and bottoms (pp.513, 520) | LAB | R07/R18 | — | — |
| M7-18 | Triangles (pp.512-513, 520) | LAB | R19 | — | — |
| M7-19 | Flags and pennants (pp.514, 517) | LAB | R20 | Durations in bars per timeframe | — |
| M7-20 | Gaps: exact definition and three types (pp.512, 514, 519) | KO | R16 | Exhaustion gaps are never live labels | Rare on 24/7 data |
| M7-21 | Island reversal (p.515) | KO | R16 | — | — |
| M7-22 | Key reversal day and weekly reversal (pp.515, 521) | AP | R15 | New n-bar high + close below the prior close | Duplicates Nison and VSA |
| M7-23 | Trend by peaks and troughs; three degrees (p.520) | ADOPT | R05 | Calibrated degrees, not stock calendar durations | — |
| M7-24 | Trendlines and channel lines (pp.512-513, 520-521) | LAB | R11/R12 | — | — |
| M7-25 | S/R, retracements, Fibonacci ratios (pp.514, 518-519) | LAB | R09/R13 | Random-level null | — |
| M7-26 | Dow signal: both averages beyond their prior swing (p.513) | LAB | R05 confirmation used as an entry | Enter when BTC and ETH (or BTC and the basket) both close beyond their last swing | BTC and ETH co-move |
| M7-27 | Elliott wave definition (p.513) | KO | R40 | — | — |
| M7-28 | Sentiment and OB/OS as contrary indicators (pp.517-519) | LAB | R27 | Rolling percentiles; price trigger required | — |
| M7-29 | Ratio (RS) analysis and intermarket (pp.515, 518) | AP | T032, T040 | — | — |
| M7-30 | Chart construction; what TA studies (pp.512-521) | AP | Phase 3 klines | Closed bars only | — |
| M7-31 | Swing pivots without look-ahead (missing from the book) | ADOPT | R01 | Test that moving confirm_time earlier changes results | — |
| M7-32 | Glossary errors code must not copy (pp.514-519) | ADOPT | Card; Phase 10 method_id pins | Section 4.5 fixes | — |
| M7-33 | Bibliography and original sources (pp.523-526) | KO | Card M2-77 | Lukac et al. 1990 and Neely 1997 as pointers | — |
| M7-34 | Selected resources, 1999 vendors (pp.527-529) | REJECT | None | Data comes from Binance only | — |
| M7-35 | Index as a coverage checklist (pp.531-542) | KO | Section 4.1 | Cross-check coverage | Offset checked only for this part |

### 5.8 Formal rules (54)

| Rule | Name | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| B4-R00 | Shared evaluation and cost protocol | AP | BATCH-1 §7.0, BATCH-7 CM-1/VP-1, LR 8.3, T113 | Add the rows in section 6.0 | Use lab.ref_risk_fraction, not a fixed 0.5%; the paper minimum does not replace LR 8.3 or M§77 |
| B4-R01 | Causal swing-pivot engine | ADOPT | Phase 10 shared module = BATCH-7 WYK-F01 | Pivots used only from confirm_time | Published kernel extrema leak the future if copied |
| B4-R02 | Breakout-filter grammar | ADOPT | LR 6.1 grammar (human-approved release) | BREAK_UP/DOWN, FAILED_BREAK | The filter grid counts as trials for every consumer |
| B4-R03 | Volume measures (RV, taker share, leg volume) | AP | T058/T068, BATCH-7 WYK-F02/F03 | 8-week hour-of-week median; gate is a Lab ablation | One venue; wash trading on thin pairs |
| B4-R04 | Open-interest series conventions | ADOPT | Phase 3 recorder (Q7); Phase 10 | Base units for flow; AGG or PERP_ONLY fixed in advance | No OI verdict before 6-12 months of tape |
| B4-R05 | Trend state, degree alignment, two-series confirmation | ADOPT (label); gate use LAB | Phase 10 (T016 input); plan schema | Shown as DATA; as a gate it must beat TSMOM sign and SMA200 side | Dow evidence is old and gross |
| B4-R06 | Two-degree pullback entry | LAB | Phase 15 Tier 2; T162-family entry overlay | Against direct entry at the trend signal | Misses one-way trends that never pull back |
| B4-R07 | Dow swings and double tops/bottoms | LAB | TB4-a (proposed) | Completed B-level break only | Lo et al. 2000: no net profit |
| B4-R08 | False-breakout and stop-run flags | AP | T029, T031 | Entry block validated against a random veto | Avoidance only; fade is T029's own test |
| B4-R09 | S/R registry, strength, role-reversal retest | LAB | T083 registry; TB4-a entry | Against breakout entry and placebo levels | Osler: price accelerates through stop clusters |
| B4-R10 | Round-number grid for order and stop placement | AP | T031, Phase 5 | Offsets never widen risk | Never an entry signal (Urquhart 2017) |
| B4-R11 | Trendlines: bounce entry, break exit, fan | LAB | TB4-a; Phase 11 exit study | Break = exit and block, never a short | No rigorous published test |
| B4-R12 | Trend channel take-profit, acceleration, shortfall | LAB | TB4-a Tier 3; Phase 11 | Only if R11's construction survives | — |
| B4-R13 | Retracement zones and confluence pullback | LAB | TB4-a | One generic zone vs random depths | Fibonacci levels no different (2022 ESWA) |
| B4-R14 | Speed lines, Fibonacci fans, Gann angles | REJECT | None | One speedline exit variant may run inside R11 | Scale-dependent; one line always fits |
| B4-R15 | Reversal, outside and climax bars | AP | Nison/VSA module (T036/T058) | Exit or context only | Marshall et al. 2006 |
| B4-R16 | Gaps and island reversals on 24/7 data | KO | M§55 cause classifier | Count real events first | Roll and outage gaps never signal |
| B4-R17 | Head and shoulders, complex and continuation | LAB | TB4-a | V1, V2, V3 against R32 and R28 baselines | H&S looks largely like a momentum proxy (Savin et al. 2007) |
| B4-R18 | Rectangle, triple top/bottom, range fade | LAB | T162 ledger (breakout); T029/T069 (fade) | Report pre- and post-2021 separately | BLL effect decayed; Hudson & Urquhart: none OOS for BTC |
| B4-R19 | Triangles, wedges, broadening top | LAB | TB4-a | Per type; volume and time-window ablations | Small samples per type |
| B4-R20 | Flags and pennants | LAB | T162 ledger variant | Must beat Donchian | Half-mast target untested |
| B4-R21 | Measured move (AB=CD) | LAB | TB4-a Tier 3 | Target placement study | No support |
| B4-R22 | Volume confirmation, divergence, OBV/CVD | AP | T058, T068 | Tighten or reduce only | Never an entry |
| B4-R23 | Price/OI quadrants | AP | T068 | Context and downward-only size multiplier | No crypto test found |
| B4-R24 | OI crowding gate | LAB (gate); flags ADOPT | TB4-c (proposed); Phase 4 follow-on | Add basis/funding percentile; crash replay; random-veto control | Gate acts only after validation |
| B4-R25 | OI build-up grading and grace window | LAB | T068 family, after the tape | Size may only be reduced | Worked example only |
| B4-R26 | Blowoff and selling-climax flag | AP | T011, T056, T058 | No new entries in the flagged direction | q99 thresholds unstable on short history |
| B4-R27 | Positioning contrarian with an OI filter | LAB | TB4-d (proposed), after 12 months of ratios | Must beat R32 on the same dates | Evidence cuts against fading the crowd |
| B4-R28 | MA crossovers: single, double, triple | LAB | TB4-b (proposed) baseline family | One shared parameter set; flatten before reversing | Post-1986 decay; crypto effect in bubble data |
| B4-R29 | Donchian 4-week channel, Turtle-style | AP | T162 ledger | Add N = 28 and continuous/non-continuous variants | Pre-1990 evidence; longs pay funding |
| B4-R30 | Bollinger, STARC, Keltner | LAB | T162 (Keltner), T110 (Bollinger), R30 STARC ablation | Fade and follow on the same data | Fixed-% envelopes rejected |
| B4-R31 | Efficiency ratio and KAMA | ADOPT | T016 input; KAMA under T114 | ER thresholds fitted on training data | KAMA must beat a causal EMA |
| B4-R32 | Momentum/ROC zero cross, MA-difference pullback | LAB | TB4-b (proposed), Tier 1 | Volatility-scaled sign(r_n), ensemble over n | Momentum crashes; funding on longs |
| B4-R33 | Oscillator divergence (generic, causal) | LAB | T069 ledger; Phase 11 exit study first | Signal at P2's confirm time | Log every oscillator × lookback |
| B4-R34 | RSI variants | LAB | T069 ledger | Named variant; RANGE for re-crosses | Mean reversion fails in trends |
| B4-R35 | Oscillator subordination and MTF validator | ADOPT (without clause 2) | Phases 9-10 plan validator | Clause (2) is a Lab ablation | Never blocks protective exits |
| B4-R36 | Stochastics and CCI (%R removed) | LAB | T069 ledger | One CCI variant per test | — |
| B4-R37 | MACD | LAB | Ablation vs the MI-F01 EMA stack | Histogram turn as an exit variant | MACD is an EMA crossover |
| B4-R38 | Point and figure engine | LAB | T162-family variant, Tier 3 | Simple signals only; must beat Donchian | Parameter-sensitive |
| B4-R39 | Morris oscillator-filtered candles | LAB | Nison candle module (BATCH-3) | Filtered vs unfiltered ablation | Candlesticks unprofitable (Marshall et al. 2006); BATCH-3 cites a study where indicator filters did not improve candle patterns |
| B4-R40 | Elliott and Fibonacci ratios | REJECT | None (M4-070 test only) | Brains never justify plans with wave counts | No out-of-sample support |
| B4-R41 | ADX/DMI regime inputs, DMI cross, Parabolic exit | ADOPT (inputs) | T016 inputs; T006 exit variant | Trend plans NO_TRADE in RANGE after the gate passes ablation | Always-in SAR rejected |
| B4-R42 | Money management mapped to the Risk Engine | AP | Phase 4 (R6, R7, T081, T139, RK-54/55) | Structure stops, equal R, winners-only adds | Murphy's 5% and "add after a dip" rejected |
| B4-R43 | Breakout entry tranches | LAB | Execution study, Tier 3 | Per-tranche fill rate and expectancy | — |
| B4-R44 | Intraday pivot timing (TradFi perps) | KO | Brain card | Revisit after a year of TradFi history | No meaning on 24/7 crypto |
| B4-R45 | RS ratio lines, rotation, lead-lag | AP | T032 | RS-turn and RS-breakout as declared variants | Many pairs, many false discoveries |
| B4-R46 | Universe breadth | ADOPT (features) | Phase 10 context | Shown to brains after an information test vs the BTC trend state | Exclude TradFi perps; one-factor market |
| B4-R47 | Demand Index and Herrick Payoff Index | LAB (blocked) | T068 family, lowest priority | Verified formula + OI tape first | DI as printed is wrong; HPI formula absent |
| B4-R48 | Cycle-tuned lengths and translation | LAB | T046 gate, Tier 3 | Against fixed defaults OOS | Fibonacci time, lunar, seasonals rejected |
| B4-R49 | Market Profile features | AP | T083 | UTC-day session; post-session day types | TPO imbalance excluded |
| B4-R50 | Zweig/Davis percent-reversal model | LAB | T162 ledger variant | Daily variant across the universe | Book result in-sample and gross |
| B4-R51 | Liquidity gate, continuous series, roll masking, basis | ADOPT | Phase 3/4/10 (T041, D-05) | OI_min and V_min user-owned | Never fill on synthetic prices |
| B4-R52 | Lab robustness gates from Appendix C | ADOPT (report rows) | Phase 12/15 (T113) | Gate status needs GOVERN (LR 9) | PF must not replace DSR/PBO |
| B4-R53 | Intermarket macro context via TradFi perps | AP | T040 | Weight only stable correlations; off on a sign flip | Short TradFi history |

---

## 6. The exact rule set for the Strategy Lab

Every number below is ours unless a book page is given; the book itself gives almost none. Each searched parameter lists a default and a search range. Defaults run first, then a pre-registered grid. Every variant counts as a trial in its family ledger (section 6.11).

### 6.0 Conventions and the shared protocol (B4-R00, ALREADY PLANNED)

The protocol is BATCH-1 §7.0 plus BATCH-7 CM-1 and VP-1. This batch adds only the rows marked **new**.

**Bars and data**
- Closed klines only (flag `x = true`). Bars of 5m and above are built from 1m klines by the MI aggregation code. 1d bars open at 00:00 UTC; 1w bars on Monday 00:00 UTC.
- Test timeframes: 15m, 1h, 4h, 1d. 1w and 1M are context only, because futures history starts in 2019-09.
- Universe: point-in-time USD-M perpetuals first; COIN-M and quarterlies only where a rule says so; TradFi perpetuals INSUFFICIENT DATA for now. Results carry SURVIVORSHIP_RISK until delisted symbols are covered (T050).
- A missing kline, a zero-trade bar, a roll jump or a maintenance gap marks the bar BAD. That symbol is NO_TRADE until every lookback window has refilled (M§55).
- **Day-count translation (new):** Murphy's trading-day counts become calendar bars, ×1.4 on daily bars (20 trading days ≈ 28 daily bars). Both the literal and translated versions are pre-registered, and both count as trials.

**Fills and costs** (CM-1)
- A signal at the close of bar t fills at the open of t+1, plus latency (bar close + 1 s; the router round trip is about 0.29 s).
- A stop-entry fills at the worse of its trigger and the next price.
- Fees: taker from `commissionRate` on every taker fill; maker only when price trades through the limit by at least 1 tick.
- Slippage: the T012 book-walk model, or by bucket (BTC/ETH 1 bp, top-50 5 bps, median perpetual 12 bps, tail 30+ bps); doubled on crash days.
- Funding at every funding timestamp held, at the symbol's actual interval and historical rate, signed by side.
- **Protective stops (new detail):** an exchange-side reduce-only STOP_MARKET triggered on MARK price fills as a market order on LAST price. Model the fill at the worse of the trigger and the next last-price trade, plus 2× slippage (10× in crash replay, cascade-style). When a stop and a target fall in the same bar, the stop counts first.
- Margin ISOLATED; leverage chosen so the liquidation price lies beyond the stop plus a buffer; a mark-price touch of liquidation is a full loss.
- **Sizing:** only through the Phase 4 chain with `lab.ref_risk_fraction`; results reported in R. The formaliser's fixed 0.5% is not used.

**Validation** (VP-1 and LR 8.3)
- Walk-forward: VP-1's rolling 12 months train, 3 months test, last 9-12 months held out, on 4h and 1d. On 1h and 15m, shorter declared windows (6m/1m and 2m/2w).
- CPCV with PBO; deflated Sharpe over the whole family ledger; leakage gate (perturb bars after t; nothing at or before t may change).
- Crash replay: 2020-03-12, 2021-05-19, 2025-10-10, and **new** 2022-06 and 2022-11.
- Comparators: cash, buy-and-hold and short-and-hold at matched volatility (BATCH-1), random entries matched on side mix, holding time and stop distribution (1,000 seeds), the T162 Donchian baseline, and **new** volatility-scaled TSMOM sign(r_28d).
- Report rows: trades, hit rate, net average R, PF, the 95% lower bound of expectancy, intraday max DD%, CVaR95, the BATCH-1 profit-concentration report, splits by regime (ADX/ER), by tier (BTC/ETH, top-20 by OI, rest) and by year. **New:** cost share of gross profit; long and short reported apart (funding is mostly positive, so long-biased rules pay a structural cost); pre-2021 and post-2021 sub-periods reported apart.
- Promotion: the LR 8.3 LAB_to_PAPER keys (at least 200 pooled trades, 365 days and 3 regimes; DSR ≥ 0.95; PBO ≤ 0.20; zero leakage flags; OOS expectancy lower bound ≥ 0 under stressed costs), then PAPER, then M§77. The formaliser's "8 weeks or 30 paper trades" is a minimum inside PAPER, not a replacement.

### 6.1 Infrastructure

**B4-R01: causal swing-pivot engine** (ADOPT; merges into BATCH-7 WYK-F01; pp.25, 29-31, 49-58, 65-67, 499)
- **Mode A, ZigZag-ATR (default; the WYK-F01 primitive).** In an up leg track the running maximum H_j. The swing high is confirmed at the first later bar t with L_t ≤ H_j − k·ATR14_t; then the leg turns down and the rule mirrors.
  - `confirm_price` is declared: the bar low/high (WYK-F01 default) or the close (Dow-style variant).
  - Base swing k = 2.0 (search 1.0-3.5), as in WYK-F01. Degree ladder for B4-R05: minor k = 1.5, intermediate 3, major 6 (search {1, 1.5, 2, 3, 4, 6, 9}).
- **Mode B, fractal N.** Bar i is a swing high if H_i > max(H_{i−N..i−1}) and H_i ≥ max(H_{i+1..i+N}); confirmed at i+N. N = 3 (search 2, 3, 5, 8).
- **Mode C, percent reversal** (Zweig/Davis, p.499): confirmed when the close comes back p% from the running extreme; p fixed or c·σ.
- **Record per pivot:** type, price, pivot_time, confirm_time, degree, ATR at confirmation, prominence = distance to the adjacent opposite pivot / ATR ("prominent" means ≥ 2 ATR).
- **Use:** a consumer reads a pivot only on bars at or after its confirm_time; signals are timestamped at confirmation, never at the pivot bar. Indicator pivots (RSI, OBV, CVD) use the same engine on the indicator series, e.g. a 5-point RSI zigzag.
- **Test:** moving confirm_time one bar earlier must change downstream backtests; if nothing changes, look-ahead is hiding somewhere. Plus WYK-F01's truncation-invariance test.

**B4-R02: breakout-filter grammar** (ADOPT; pp.30, 63-64, 70-72, 121-123)
- BREAK_UP(L, t) holds when close_t > L_t + f_t, with f_t = max(p·L_t, k·ATR14_t).
  - p = 1% for short-term levels and 3% for major ones (search 0, 0.5, 1, 2, 3%); k = 0.25 (search 0, 0.1, 0.25, 0.5, 1).
  - TIME variant (Murphy's two-day rule): close_t > L_t and close_{t−1} > L_{t−1}.
  - INTRABAR variant: a stop-entry at L, filled with path order taken from 1m data, never inferred from the bar's high and low.
- BREAK_DOWN mirrors it. Weekly signals use the closed Binance 1w kline only.
- A pierce that closes back on the original side is NOT a break: keep the old line, add a tentative redrawn one, give no signal (p.70-71).
- FAILED_BREAK: a close back through L by the same filter within m bars (m = 3, search 1-5). Action: exit the breakout trade; the level is flagged for B4-R08.
- Tuned once on training data per timeframe and shared by every consumer. The grid (about 50 settings) counts as trials against every consumer rule. Report whipsaw rate against entry lag.

**B4-R03: volume measures** (ALREADY PLANNED; definitions are BATCH-7 WYK-F02/F03 and T058)
- vr_t = V_t / median of V at the same hour-of-week over the previous 8 weeks on 1h and below; above 1h, V_t / median(V_{t−50..t−1}) (search 20-200). V is quote notional.
- taker_share_t = taker-buy quote volume / V_t. Leg or wave volume as in WYK-F03.
- **Breakout volume gate (Lab ablation only):** vr ≥ 1.5 (search 1.0-3.0) and taker_share ≥ 0.55 in the break direction (search 0.50-0.65), on the breakout bar or within the next 2 bars. Variant A: mandatory on upside breaks (Murphy, pp.103, 110-112). Variant B: no gate. Bootstrap the difference in net expectancy.
- Symbol-relative only; never compare raw volume across symbols.

**B4-R04: open-interest conventions** (ADOPT; pp.42-44, 157-161, 167-168, 517)
- OI_base = sumOpenInterest in base units on USD-M. COIN-M: contracts × face value in USD / mark price.
- Flow rules use base units; notional (OI_base × mark) is for liquidity gates and cross-symbol ranking only.
- Per underlying, either AGG (perpetual plus quarterlies, Murphy's "total OI") or PERP_ONLY, fixed before any test.
- dOI_W = OI_t / OI_{t−W} − 1, ranked against its trailing 90-day distribution of same-length changes: q ≥ 0.7 RISING, q ≤ 0.3 FALLING, else FLAT (search 0.6/0.4 to 0.8/0.2). OI trend = sign of an EMA slope over several bars (p.214-215), never a single snapshot.
- **As-of:** a sample joins a bar only if its receive time is at or before the bar close. An openInterestHist bucket is usable only after it ends; verify against live polls whether its stamp marks the start or the end.
- **Exclusions:** delivery contracts in their final 14 days (drain, not direction); the first 14 days after a listing; bars whose forceOrder notional exceeds q99 (tag LIQ: the fall in OI was forced).
- A gap or stale poll in the OI tape means NO_TRADE for every OI rule.
- Prerequisite: our own 5m OI, ratio, taker-ratio and forceOrder recording (Q7, D19 extension); no OI rule gets a verdict before 6-12 months exist.

**B4-R05: trend state, degree alignment, two-series confirmation** (ADOPT as a label and plan field; as a gate, LAB; pp.25-29, 49-54)
- From the last two confirmed swing highs H1, H2 and lows L1, L2 at degree d: UP if H2 > H1 + tol and L2 > L1 + tol; DOWN mirrors it; RANGE if both differences are within tol; otherwise MIXED. tol = 0.25 ATR (search 0-0.5). Dow variant on closes.
- Alignment A = sum of the state signs over the minor, intermediate and major degrees (−3..+3). Agreement count across BTC, ETH, the equal-weight basket and breadth lines is an extra feature (M6-36).
- Two-series confirmation: a change to UP counts only when both series (BTC and ETH, or a coin and its basket) BREAK_UP their own last intermediate swing high within W bars (W = 5 daily bars, search 1-20). If only one breaks, the old state stands.
- Plan protocol: every trend-referencing trigger names its degree and timeframe; a plan without them is rejected (MUR1-53).
- As a direction gate it must beat two cheaper filters out of sample first: volatility-scaled TSMOM sign(r_28d) and the side of SMA200.

### 6.2 Trend family (Tier 1-2): TB4-b (proposed) and the T162 ledger

**B4-R32: time-series momentum** (LAB, Tier 1; pp.228-237)
- ROC_n = ln(C_t / C_{t−n}). Identity: raw momentum C_t − C_{t−n} > 0 exactly when SMA_n is rising.
- Core rule: position = volatility-scaled sign(ROC_n), with an ensemble over n ∈ {14, 28, 56, 112} daily bars (equivalent bars on 4h); flat when the regime gate says RANGE (ablation).
- Murphy's variant (Fig 10.2b): long when ROC_40 crosses above 0 while close > SMA80 and SMA80 is rising; short mirrors.
- MA-difference pullback: D = (MA10 − MA50)/MA50. In UP, D falls to |D| ≤ 0.1·σ_D without crossing 0, then D_t > D_{t−1}: long next open, stop MA50 − 0.5 ATR. A sign change of D is a reversal exit.
- Extremes from causal rolling percentiles (q05/q95 over 250 bars) or z = ROC/σ, never limits drawn by eye.
- Warnings: momentum crashes at reversals; longs pay funding.

**B4-R28: moving-average crossovers** (LAB, Tier 1 baseline; pp.14-15, 195-207, 213, 220-222)
- EMA alpha = 2/(n+1), SMA seed, warm-up ≥ 3n bars.
- SINGLE: long when C_t > MA_n and C_{t−1} ≤ MA_{n,t−1}; confirmation variant requires MA_n rising. Neutral-band variant: no signal while the close is between MA(high) and MA(low).
- DOUBLE: sign change of MA_s − MA_l, acting only when the gap exceeds 0.1 ATR (search 0-0.5).
- TRIPLE 4/9/18: UP_ALIGNED (4 > 9 > 18), DOWN_ALIGNED, MIXED. An alert (the 4 crossing both others) may only cut opposite exposure; entry when the 9 crosses the 18.
- Pre-declared grid on 1d: (5,20), (10,40), (10,50), (20,50), (50,200), plus translations (7,28), (14,56), (70,280). Weekly filter variant: long only while the weekly close > SMA40w (280 daily bars).
- Exits: the opposite cross or a 2 ATR structure stop. Never reverse in one order: flatten first.
- One shared parameter set across symbols (Murphy's generalist advice, p.221).

**B4-R29: Donchian 4-week rule** (ALREADY PLANNED: additions to the T162 ledger; pp.215-220, 362)
- upper_t = max(H over the prior N completed bars), bar t excluded. N = 28 daily bars (4 calendar weeks; search 14, 20, 28, 55); weekly variant = 4 completed Binance weeks.
- CONTINUOUS: long on close_t > upper_t (variant: stop-entry at upper); short mirrors; a reversal is an exit followed by a separate entry.
- NON-CONTINUOUS (Turtle-like): enter on the 28-bar break, exit on the opposite 7- or 14-bar break, then flat.
- Initial stop = 14-bar low − 0.25 ATR; after +3 ATR trail to the 7-bar low; never widen. A RANGE-regime variant lengthens N to 56.
- FILTER use: take a B4-R28 cross only if price clears the prior 14-bar high within 5 bars.
- An ensemble over lookbacks (as in Zarattini et al. 2025) is preferred to picking one N.

**B4-R50: Zweig/Davis percent-reversal model** (LAB, T162 ledger; code on p.499)
- Start: LC = HC = close, trend = 0.
- If trend = +1 and (HC − C)/HC ≥ p: SELL, trend = −1, LC = C. If trend = −1 and (C − LC)/LC ≥ p: BUY, trend = +1, HC = C. From trend = 0, the first p move sets the state with no order.
- Every bar: LC = min(LC, C), HC = max(HC, C). No pyramiding.
- Original p = 4% on weekly closes, always in the market. Crypto: weekly p ∈ {8, 12, 16, 20}% or c·σ_week; a long/flat variant; a daily variant across the universe for enough trades. Fill at the next open (the original fills on the close).

**B4-R30: volatility bands** (LAB; pp.207-211, 469-472)
- Fixed-percent envelopes are rejected; use σ or ATR bands.
- KELTNER (Raschke): mid = EMA20, bands = mid ± 2·ATR10. LONG state from a close above the upper band until a close below the lower band (short mirrors). Pullback entry in the long state: low ≤ EMA20 and close > EMA20; stop EMA20 − 1 ATR. Joins the T162 family; compare with Donchian.
- BOLLINGER (T110 ledger): SMA20 ± 2 population σ; BW = 4σ/SMA. SQUEEZE: BW ≤ q10 of the trailing 180 bars; trigger = first close outside a band after a squeeze, direction from the break. TARGET rule: after a lower-band touch, a close above the mid band targets the moving upper band; in UP, a close below the mid band is a warning. Fade only in RANGE.
- STARC: SMA6 ± 2·ATR15, as an ablation on every breakout rule: no new long when close ≥ STARC+, no new short when close ≤ STARC−.
- The same band structure reads as a fade (Bollinger, STARC) or a follow (Keltner): both run on the same data.

**B4-R06: two-degree pullback entry** (LAB, Tier 2; an entry overlay inside the trend ledgers; pp.32, 54, 361, 408-409)
- LONG when all hold: (1) the intermediate-degree state is UP (B4-R05, from closed higher bars); (2) a minor pullback forms a confirmed minor swing low Lm above the last intermediate swing low Li; (3) BREAK_UP of the last minor swing high.
- Stop Lm − 0.25 ATR. Initial target = the last intermediate high; then trail under each new confirmed minor low. Exit on a close below Li or when the intermediate state turns DOWN. SHORT mirrors.
- Search k_minor ∈ {1, 1.5, 2} and k_int ∈ {3, 4, 6}.
- Test as an entry-timing overlay on the TSMOM/Donchian direction against entering at the trend signal with the same exits; report the cost of trends missed because they never pulled back.

**Regime gate ablation (B4-R41 and B4-R31 inputs)**
- Wilder (RMA, α = 1/14): +DM, −DM, TR; +DI, −DI; DX = 100·|+DI − −DI|/(+DI + −DI); ADX = RMA14(DX).
  - TREND if ADX ≥ 20 and ADX_t > ADX_{t−3}; RANGE if ADX < 20 and falling; WEAKENING after a confirmed ADX peak above 40.
- ER_10 = |C_t − C_{t−10}| / Σ|C_i − C_{i−1}| over 10 bars; TREND if ER ≥ 0.3, RANGE if ER ≤ 0.15 (fitted on training data). KAMA (Kaufman): SC = (ER·(2/3 − 2/31) + 2/31)², KAMA_t = KAMA_{t−1} + SC·(C_t − KAMA_{t−1}); it must beat a causal EMA (T114).
- DMI cross: long when +DI crosses above −DI at the close, paired with the ADX regime.
- Parabolic (Wilder 1978 defaults: AF 0.02, step 0.02, max 0.20; SAR may not pass the prior two lows or highs), on closes or mark price, used only as a trailing exit added to the fixed stop (T006). Fast-trigger-plus-gate variant: Parabolic flips taken only when the DI order agrees and ADX rises. An always-in-the-market SAR is rejected.
- Ablation: B4-R28, R29, R30 and R32 with and without the gate; NO_TRADE for trend plans in RANGE only after the gate passes. Measure the share of time in TREND per symbol and timeframe (replacing Wilder's 30% and Murphy's one-third guesses).

### 6.3 Pattern family (TB4-a, proposed)

**Shared detector contract** (items M2-36, M2-37, ADOPT). Every detector outputs: type, degree, state (forming, complete, failed, stale), pivots with confirm times, breakout level, invalidation level, minimum target, maximum target (a 100% retracement of the prior trend), and volume flags. Preconditions:
- a prior trend: net move into the first pivot ≥ 3 ATR, or the higher-degree state in that direction; a look-alike with no prior trend is ignored;
- size features: height/ATR and width in bars;
- separate parameters for tops and bottoms (crypto has both cascades and squeezes; M2-38);
- detection uses B4-R01 pivots only, and the trigger is always a completed break (M2-55): no plan may fire on a "potential" pattern.

**B4-R07: Dow swings and double tops/bottoms** (LAB; pp.29-31, 57-58, 117-125)
- TOP: confirmed swing high A, swing low B, swing high C.
  - Failure swing (C < A − tol): SELL on BREAK_DOWN(B).
  - Nonfailure (C ≥ A): S1 = BREAK_DOWN(B); S2 = wait for a lower swing high E < C and a swing low D, then BREAK_DOWN(D).
- DOUBLE TOP adds: |A − C| ≤ max(1.5% of mean(A, C), 1 ATR) (Lo-Mamaysky-Wang used 1.5%); tC − tA ≥ 20 daily bars (28 crypto days; search 10-60 bars per timeframe); A − B ≥ 2 ATR; the prior-trend gate.
- Stop C + 0.25 ATR. Target_min = B − (max(A, C) − B), or the first leg A−B projected from B; adjusted to the nearest registry level (B4-R09); capped at a 100% retracement.
- BOTTOM mirrors it (B1 and B2 variants); the B4-R03 volume gate is mandatory at bottoms in variant A.
- Invalidation: FAILED_BREAK of B within 3 bars, or the stop.
- Lighter leg volume on the second peak is a confidence feature only.

**B4-R17: head and shoulders** (LAB; pp.103-115, 153-155)
- Confirmed pivots A (peak), B, C (peak), D, E (peak), with: the prior-uptrend gate; C > max(A, E) + 0.5 ATR; |A − E| ≤ max(1.5% of mean(A, E), 1 ATR); D < A; E retraces 0.33-1.0 of C−D (book: typically 0.5-0.67); symmetry (tE − tC)/(tC − tA) in [0.5, 2]. COMPLEX form: two pivots per shoulder within 1 ATR.
- Neckline N(t) = B + (D − B)(t − tB)/(tD − tB).
- V1: SHORT on BREAK_DOWN(N(t)) after E is confirmed and within 1.5·(tE − tA) bars, else STALE. Stop E + 0.25 ATR.
- V2, return move: after the break, price rallies into N(t) ± 0.25 ATR or to D with vr < 1, then a bearish close. Stop N + 1 ATR.
- V3, bottom anticipation: a 0.33-size probe on the break of a tight down-line over the D−E decline, stop below E; add only on the neckline break while the probe is in profit (never add to a losing probe).
- Target = the nearer of N(t_break) − (C − N(tC)) and C − 2(C − D), adjusted to registry levels; maximum = the origin of the prior trend.
- Volume: optional at tops (LV_C/LV_A < 1, LV_E lowest, as weights); at INVERSE patterns vr ≥ 1.5 on the break is mandatory.
- CONTINUATION H&S: the same shape inverted against the prior trend; enter on the neckline break in the trend direction; stop beyond the right shoulder.
- Invalidation: a decisive close back through the neckline means a failed H&S: exit at once. Trading the failure the other way is a separate hypothesis.
- Must beat the B4-R32 and B4-R28 baselines on the same symbols and dates (Savin et al. 2007 found H&S partly a momentum proxy).

**B4-R18: rectangle, triple top/bottom, range fade** (LAB; pp.31, 115-117, 147-151)
- RANGE: ≥ 2 confirmed highs with spread ≤ 0.5 ATR and ≥ 2 confirmed lows with spread ≤ 0.5 ATR, alternating; width U − Lw ≥ 2 ATR; duration 20-65 daily bars (searched in bars per timeframe).
- TRIPLE TOP = such a range after an uptrend with three tops; complete only on BREAK_DOWN(the lowest intervening trough) (conservative) or the nearest one (aggressive).
- BREAKOUT (T162 ledger): OCO branches BREAK_UP(U) with the volume gate, or BREAK_DOWN(Lw). The prior trend sets only the prior probability. Stop: back inside by the filter, or mid-range. Target U + (U − Lw), mirrored for down; return-move entry per B4-R09.
- FADE (T029/T069 ledger), only in RANGE (ADX < 20 and falling, ER ≤ 0.15): buy within 0.15 × width of Lw on a bottom-reversal bar, stop Lw − 0.5 ATR, target mid or U − 0.1 × width. A breakout exits the fade at its stop; any reversal is a new trade; no averaging down.
- Feature: leg-volume ratio R = LV(up legs)/LV(down legs) or signed taker flow; R ≥ 1.2 favours an upside break.
- Report pre-2021 and post-2021 separately (crypto evidence is concentrated early).

**B4-R19: triangles, wedges, broadening top** (LAB; pp.130-141, 146-148, 329-331)
- Fit the upper line through ≥ 2 confirmed highs and the lower line through ≥ 2 confirmed lows (≥ 4 alternating pivots; residuals ≤ 0.3 ATR). Detection time = confirm time of the 4th pivot.
- Normalised slopes s_u, s_l (per bar, over ATR); flat means |s| ≤ 0.02.
  - SYMMETRICAL: s_u < −0.02 and s_l > 0.02. ASCENDING: flat top, rising lows. DESCENDING: falling highs, flat bottom.
  - RISING WEDGE: s_l > s_u > 0. FALLING WEDGE: s_u < s_l < 0. BROADENING: s_u > 0 and s_l < 0, with rising vr.
- W = t_apex − t_base. Valid break window [t_base + 0.67W, t_base + 0.75W] (book, p.133); declared variant [0.5W, 0.75W]. Past 0.75W the pattern is STALE and the plan expires.
- Duration 20-65 daily bars; shorter goes to B4-R20.
- Direction: symmetrical takes the prior-trend side (both-sides variant); ascending long only; descending short only; rising wedge short; falling wedge long; broadening short on BREAK_DOWN of its second trough.
- Trigger: B4-R02 break of the line; upside breaks need vr ≥ 1.5; a falling volume slope inside the pattern is a feature. Stop back inside by the filter or beyond the last opposite pivot. Target = base height from the breakout. The broken line and the apex act as levels on a return move.

**B4-R20: flags and pennants** (LAB, T162 ledger variant; pp.141-145)
- POLE: net move ≥ 4 ATR (search 3-6) within ≤ 10 bars (search 5-15); efficiency |net| / Σ|ΔC| ≥ 0.6; mean vr over the pole ≥ 1.5.
- PAUSE: 5-15 bars after an up pole, 5-10 after a down pole; mean vr ≤ 0.7 × the pole's; retracement ≤ 0.5 of the pole (our parameter). FLAG = a parallel regression channel sloping against the pole; PENNANT = converging, near-horizontal lines.
- TRIGGER: B4-R02 break on the pole's side with vr ≥ 1.3 (mandatory upward). Stop = the far pause extreme − 0.25 ATR. Target = flag breakout price + the move from the original breakout point to the flag start.
- No breakout within 15 bars voids it; a close back inside means exit. Must beat plain Donchian, since both carry momentum exposure.

**B4-R21: measured move (AB=CD)** (LAB, Tier 3; pp.151-153)
- Confirmed A (low), B (high), C (low) with r = (B − C)/(B − A) in [0.33, 0.50] (search [0.25, 0.62]); valid from confirm_time(C).
- Entry at the next open, or on BREAK_UP of the first minor high after C. Target D = C + (B − A) (book) or C × (B/A) (log variant). Stop C − 0.25 ATR; take profit at D − 0.1 ATR. Mirror for declines.
- Test as target placement: hit rate of D before the stop against random targets with the same distance distribution.

### 6.4 Levels and lines (TB4-a, proposed)

**B4-R09: support/resistance registry and role-reversal retest** (LAB; registry is T083; pp.55-64, 72-73, 151, 401)
- LEVELS: confirmed pivots of intermediate degree or higher, clustered within 0.5 ATR.
- STRENGTH = w1·log(bars spent within ±0.5 ATR) + w2·volume traded there (aggTrade profile, or klines as an approximation) + w3·touches + w4·(maximum excursion away / ATR) − decay with a 90-day half-life. These are Murphy's four factors (pp.60, 63); weights fitted on training data.
- ROLE FLIP: after BREAK_UP(R), R becomes support; after BREAK_DOWN(S), S becomes resistance; broken trendlines flip the same way and stay in the registry with their break time.
- RETEST LONG: within 20 bars of the flip, low_t ≤ R + 0.25 ATR and close_t > R (vr_t < 1 preferred): buy at the next open. Stop R − max(0.5 ATR, 1% of R). Target the next stronger level or the measured target. SHORT mirrors.
- Invalidation: a close back through the flipped level by the filter.
- Must beat immediate breakout entry and placebo levels placed at random with the same distance distribution (Osler 2003: price often accelerates through stop clusters instead of bouncing).

**B4-R11: trendlines** (LAB; pp.39-40, 65-80, 102, 106, 193-194, 401-402)
- UP LINE through the two most recent confirmed rising swing lows (bar lows), valid only if no close falls below it between the anchors. Log price when the span exceeds 50 bars or 30%. Tentative at 2 points; VALID after a 3rd touch (a later confirmed low within 0.25 ATR, then a close back above).
- Features: touch count, span in bars, slope_norm = rise per bar / ATR (replaces the scale-dependent "45 degrees").
- BOUNCE LONG (higher-degree UP): low_t ≤ line_t + 0.25 ATR and close_t > line_t; stop on BREAK_DOWN(line) or line − 1 ATR.
- A BREAK means EXIT longs and block new ones; it is never a short trigger on its own (M2-75). A short needs a completed reversal pattern.
- FAN: after each valid break, re-anchor from the trend origin through the next confirmed reaction pivot; the third line's break is the exit or reversal signal. Every re-anchoring rule is fixed in advance and counts as a trial.
- Break objective (context only): D = max(high − line) over the segment; target = line at the break − D.
- Exit study: trendline break and third fan-line break against an ATR trail on identical entries; one speedline-break variant may be added if the budget allows (R14 is otherwise rejected).

**B4-R12: trend channel** (LAB, Tier 3; pp.80-85, 332-334)
- CHANNEL LINE: parallel to a valid up line through the highest high between its anchors; confirmed once a later confirmed peak within 0.25 ATR of it turns down and price then returns to the base line.
- Uses: (a) partial take-profit on the trading units at channel − 0.1 ATR; (b) BREAK_UP(channel) = acceleration: permits adds to winning positions only (B4-R42) and triggers a re-anchor; (c) shortfall s = (channel_t − peak)/width at each confirmed peak; s ≥ 0.25 tightens the stop to the last minor low and halves the trading units; (d) a channel breakout targets one width from the break.
- No counter-trend shorts at the channel line by default.

**B4-R13: retracement zone and confluence pullback** (LAB; pp.26, 85-87, 336-338, 402)
- Leg from confirmed intermediate low L to H (H confirmed once the pullback exceeds k·ATR). r_t = (H − close_t)/(H − L).
- One generic zone, [0.33, 0.667], with the tactical sub-zone [0.40, 0.60]. Fibonacci levels are not separate signals; they are tested only as "exact level vs ±5% neighbours".
- LONG (higher-degree UP): r enters the zone. Confluence C = count of {registry level, up trendline, real unfilled gap edge, EMA20} within 0.5 ATR. Trigger: close above a tight down-line through the pullback's confirmed minor highs, or close > previous high. Stop = min(0.667 level, confluence level) − 0.25 ATR. Target H; H + 0.618(H − L) is context only. SHORT mirrors.
- Invalidation: a close with r > 0.687 (expect a full retracement).
- Null: the same trigger at random depths in [0.2, 0.8]. Report the pullback-depth distribution per timeframe.

**B4-R14: speed lines, Fibonacci fans, Gann angles** (REJECT). No rule. See B4-R11 for the one permitted speedline exit variant.

### 6.5 Volume and open interest

**B4-R22: volume confirmation and divergence** (ALREADY PLANNED, T058/T068): VCR = LV(with-trend leg)/LV(prior counter-trend leg); confirmed if VCR ≥ 1.1 and leg taker share ≥ 0.52; divergence warning when a new higher high's up-leg LV ≤ 0.8 × the prior up-leg's, or down-leg LV > up-leg LV; heavy down bar = range ≥ 2 ATR, vr ≥ 2, close in the lowest 25%. CVD (cumulative 2·takerBuy − volume) is preferred to OBV. Uses: confidence weight, tighten, reduce. Never an entry.

**B4-R23: price/OI quadrants** (ALREADY PLANNED, T068; pp.159-174)
- Window W = the current swing leg, or N bars (24 on 1h, 6 on 4h, 5 on 1d). Inputs: price change sign, OI class (B4-R04), vr.
- (up, OI RISING) = TREND_CONFIRMED_LONG. (up, OI FALLING) = SHORT_COVERING: do not chase. (down, OI RISING) = TREND_CONFIRMED_SHORT, but only if taker share < 0.48 or funding is falling (OI counts both sides). (down, OI FALLING) = LONG_LIQUIDATION, turning bullish only when complete: OI drawdown from the leg peak ≥ q80 of past leg drawdowns, a long-liquidation forceOrder burst, then a confirmed swing low.
- LIQ bars count as forced. Use: context and a downward-only size multiplier. Test each quadrant net of costs after 6-12 months of tape.

**B4-R24: OI crowding gate** (LAB as a gate; the flags themselves ADOPT; pp.125-127, 172-175)
- (a) FLATTENING: in a trend leg whose OI rise is ≥ q80, OI slope ≤ 0 over M bars (12 on 1h, 5 on 1d) while price makes a new high. Action: tighten the trail to the last minor low; no adds.
- (b) CROWDED LONG: OI_base ≥ trailing 90-day q90 AND 8h-normalised funding ≥ q80 AND **(new, skeptic)** annualised basis ≥ q80 AND close < the lowest low of the trailing 30 days. Action once validated: block new longs for 72 h and tighten stops. CROWDED SHORT mirrors (funding ≤ q20, close > 30-day high).
- Until validated: computed and shown as DATA only. "Cut long exposure to 50%" acts on open positions and stays a dashboard flag until crash replay supports it.
- Validation: crash replay plus a random veto with the same block rate; adopt only if drawdown and CVaR fall without cutting expectancy. A short entry from (b) is a separate hypothesis.

**B4-R25: OI build-up grading** (LAB, after the tape; pp.173-175)
- For a range, triangle or flag: B = OI_base(breakout bar)/OI_base(pattern start) − 1, ranked q_B.
- Confirmation: OI change over the breakout bar plus the next 3 bars > 0. Never require it on the breakout bar itself (the wrong side covering can dip OI first).
- Use: scale the target by (1 + 0.5·1{q_B ≥ 0.8}); size may only be reduced, when q_B ≤ 0.2. Test: breakout MFE/MAE and target hit rate by q_B tercile.

**B4-R26: blowoff and selling-climax flag** (ALREADY PLANNED: T011, T056, T058; pp.125-127, 175-176): BLOWOFF = an UP leg of ≥ 20 bars, 3-bar return ≥ trailing 1-year q99 (or ≥ 3σ), vr ≥ 2.5, OI_base falling over the final leg (short covering); a funding spike is optional. Action: no new longs, tighter stops. A reversal short is a Lab candidate only after a confirmed swing high and a close below the climax bar's midpoint. SELLING CLIMAX mirrors (long-liquidation burst, a bottom-reversal bar).

**B4-R27: positioning contrarian** (LAB, TB4-d proposed; after ≥ 12 months of recorded ratios; pp.175-179, 257-263)
- S = 100·r_g/(1 + r_g) with r_g = globalLongShortAccountRatio; r_top = topLongShortPositionRatio; taker ratio; funding f.
- CROWD-LONG EXTREME: S ≥ trailing 90-day q95 AND f ≥ q90 AND r_top < r_g (large accounts less long than the crowd: Murphy's weak hands, p.259).
- A contrarian SHORT needs all four: the extreme; sentiment turned (S down ≥ 1 sd from its peak); OI high (q ≥ 0.8) but no longer rising (24 h change ≤ +0.5%; p.260); price confirmation (BREAK_DOWN of the last minor low, or a bearish divergence per B4-R33). Never on the level alone. CROWD-SHORT mirrors.
- News flag (context only, T013): a bullish-labelled event while S is extreme with a 4 h return ≤ 0 is a bearish warning.
- The COT rule "hedgers below 50% of OI" has no Binance data and gets no substitute. Must beat B4-R32 on the same dates.

**B4-R47: Demand Index and Herrick Payoff Index** (LAB, blocked; pp.463-468, 473)
- Blocked until a verified reference formula exists. The DI as printed (p.473) cannot go negative; a candidate sign reconstruction is DI = +(1 − SP/BP) if BP > SP, else −(1 − BP/SP). The HPI is not defined in the book; the commonly published form is UNVERIFIED.
- Then: zero-line crosses held for ≥ 2 closes on 1d or 1w only; divergences via B4-R33; BTC and ETH only (weekly bars give few events); OI in base units (B4-R04).

### 6.6 Oscillators (T069 ledger) and their validator

**B4-R35: oscillator subordination and multi-timeframe validator** (ADOPT without clause 2; pp.223-227, 247, 251-257, 389, 455-456)
1. Reject any plan whose entry is an overbought/oversold reading, a divergence or a histogram turn AGAINST the higher-timeframe trend (major-degree B4-R05 state, or the 1d SMA200 side), unless that exact counter-trend rule has passed the Lab on its own.
2. *(Lab ablation, not adopted)* EARLY_TREND: within 20 bars of a confirmed breakout with ADX rising from below 20, an overbought/oversold reading must not block a with-trend breakout entry.
3. MATURE_TREND (≥ 60 bars since the breakout, or price ≥ 3 ATR from SMA50): a divergence may tighten stops or exit.
4. RANGE (ADX < 20 and falling, ER ≤ 0.15): overbought/oversold re-cross signals are allowed both ways.
5. MTF: act on a lower-timeframe oscillator signal only if the higher-timeframe state from its LAST CLOSED bar agrees. A forming higher bar is look-ahead.
- Protective exits are never blocked.

**B4-R33: divergence, generic and causal** (LAB; exit study first)
- For X in {RSI14, slow D14, PPO, CCI20, CVD, DI, HPI}. BEARISH: confirmed price highs P1 < P2 (B4-R01, k = 1.5 or fractal N = 3) with X(P2) < X(P1) − δ, X read at the pivot bar or its extreme within ±2 bars; 5 ≤ tP2 − tP1 ≤ 60 bars; X(P1) in its extreme zone (RSI ≥ 70, D ≥ 80, PPO ≥ q90, CCI ≥ 100).
- SIGNAL TIME = confirm_time(P2). It is a setup only; triggers within 10 bars: X breaks its middle trough, or a with-direction cross (K < D, MACD < signal).
- Allowed actions per B4-R35. Bullish mirrors. Every oscillator × lookback combination is a logged trial.

**B4-R34: RSI** (LAB, T069 ledger; pp.239-246)
- The plan names RSI_WILDER (RMA, α = 1/14, warm-up 150 bars; MI-F01 default) or RSI_SMA (the book's simple averages). down_avg = 0 gives 100; both zero means NO_TRADE.
- Thresholds: 70/30; in a bull regime (1d close > SMA200, or SMA280 translated) overbought = 80; in a bear regime oversold = 20.
- (a) RE-CROSS: buy when RSI_{t−1} < OS and RSI_t ≥ OS; sell when RSI falls back below OB. RANGE regime only.
- (b) FAILURE SWING top: RSI swing high H1 > 70 (5-point RSI zigzag), swing low L1, the next RSI peak < H1, then SELL when RSI < L1. Bottom mirrors below 30.
- (c) MIDLINE: a cross of 50 in the trend direction; pullback lows holding ≥ 50 are a health feature.
- (d) TWO-STEP: stage 1 (lower second RSI peak while price makes a higher high) allows defensive action on existing positions only; stage 2 is the failure-swing trigger.
- Stop at structure + 0.25 ATR. Lengths 14 (also 9, 5, 7, 21, 28, declared) or P_dom/2 (B4-R48).

**B4-R36: stochastics and CCI** (LAB, T069 ledger; pp.237-239, 246-250, 406-407)
- %K_raw = 100(C − LL14)/(HH14 − LL14); HH = LL gives NO_SIGNAL. Fast D = SMA3(%K_raw). Slow K = SMA3(%K_raw); slow D = SMA3(slow K).
- (a) SIMPLE: buy when slow K crosses above slow D with both below 20; sell with both above 80. (b) DIVERGENCE on slow D with a K/D trigger; setup expires after 10 bars. (c) Intraday timing variant only inside an already decided direction.
- Williams %R is removed: inverted %R equals fast %K.
- CCI20 = (TP − SMA20(TP))/(0.015·MD20), TP = (H + L + C)/3; unbounded. Two mutually exclusive, pre-declared variants: OB/OS (short on the first close back below +100) and Lambert's breakout (long on a cross above +100; exit on a cross below 0, our choice).

**B4-R37: MACD** (LAB, ablation against the MI-F01 EMA stack; pp.252-257)
- MACD = EMA12 − EMA26; SIG = EMA9(MACD); HIST = MACD − SIG (the glossary's sign is wrong). Warm-up ≥ 90 bars. PPO = 100·MACD/EMA26, extremes at rolling q10/q90 over 365 days.
- (a) HIST sign change; a buy cross with PPO ≤ q10 is rated best quality. (b) Zero-line cross (the EMA12/26 cross). (c) HISTOGRAM TURN: HIST > 0 and falling for two bars after a confirmed HIST peak = WEAKENING: tighten or take partial profit on existing longs; never an entry against the trend.
- Weekly MACD state as a filter only through B4-R35(5).

**B4-R39: Morris candle filter** (LAB inside the Nison module; pp.297-317)
- Definitions from the Nison extraction. New here: (1) trend precondition on the bars before the pattern: uptrend if C > SMA10 and SMA10 rose over 3 bars; (2) a bullish reversal pattern counts only if slow D14 < 20 on its last bar (alternatives: RSI < 30, CCI < −100); a bearish one only if D > 80; continuation patterns unfiltered; (3) gap-based patterns barely occur on 24/7 klines, so relaxed versions get separate IDs; (4) numeric OHLC detection only.
- Test: filtered vs unfiltered; lead time against an MA-cross baseline.

### 6.7 Other rule families

**B4-R38: point and figure** (LAB, Tier 3, T162-family variant; pp.265-296)
- BOX b = ln(1 + p) with p = c·σ_daily (trailing 365 days, frozen per walk-forward fold); search p ∈ {1, 2, 3, 4}% for majors. Reversal r = 3 (also 1, 2).
- Per bar, extension before reversal (Cohen); at most one of the two per bar; 1m data reduces the ambiguity.
- Signals: B-1 (an X column ≥ prior X top + 1 box), S-1 mirror; B-2/S-2 add a rising bottom or declining top. The trigger price is known in advance, a clean conditional-plan trigger. Complex signals (B-3 to B-8) are separate, rare hypotheses.
- 45-degree filter in box units: longs only above SL(j) = bottom(lowest O) − b + (j − j0)·b; shorts only below the mirror line.
- Stops below the last O column − 1 box, trailing. POLE: after ≥ 10 boxes with no reversal, stop at the 3-box reversal point; re-enter on the next 3-box reversal in the trend direction. Flatten before any reversal (no single-order stop-and-reverse).
- Counts are context only. Must beat Donchian.

**B4-R48: cycle-tuned lengths and crest translation** (LAB, Tier 3, T046 leakage gate; pp.250, 338-375)
- P_dom estimated causally on a trailing window of 3× the maximum period (autocorrelation periodogram re-estimated each bar; Hilbert/MESA as a variant). Oscillator length = round(P_dom/2); MA pair (P_dom, P_dom/2).
- Translation for a completed cycle between confirmed troughs: r = (t_crest − t_trough1)/(t_trough2 − t_trough1); r > 0.5 is right-translated (bullish). Live form: price still makes new cycle highs after 0.5 × the expected period.
- Must beat fixed defaults out of sample. Rejected parts: Fibonacci time counts, lunar rules, Kondratieff, almanac and presidential seasonals, fitted cycle arcs.

**B4-R40: Elliott and Fibonacci ratios** (REJECT as an input). The single test kept (item M4-070, lowest priority): with a fixed zigzag (k = 3 ATR, frozen per fold), does a counter-trend leg of 5 swings continue in its own direction more often than a 3-swing leg? Report sensitivity to k. Brains may never justify a plan with a wave count (B4P5-16).

**B4-R15: reversal, outside and climax bars** (ALREADY PLANNED, Nison/VSA module): TOP_REV_t = H_t ≥ max(H_{t−10..t−1}) and C_t < C_{t−1} (replaces "opens at a new high", which 24/7 klines cannot show); OUTSIDE_t = H_t > H_{t−1} and L_t < L_{t−1}; strong if range/ATR ≥ 1.5 and vr ≥ 2. Weekly and monthly versions on closed 1w/1M bars outrank daily ones. Exit or context only.

**B4-R16: gaps and islands** (KNOWLEDGE ONLY): gap_up_t = L_t > H_{t−1}; classify the cause first (data fault → NO_TRADE and resync). Count real gap events per timeframe; only with ≥ 30 would breakaway and island rules be promoted to the Lab.

**B4-R44: intraday pivot timing** (KNOWLEDGE ONLY): session-based (pp.407-408); revisit on TradFi perpetuals after a year of history.

**B4-R43: breakout entry tranches** (LAB, Tier 3; pp.17, 113-114, 400-401): tranche A (0.25 of size) inside the pattern near the breakout side once compression is present (falling volume slope, BW ≤ q20), invalid at the pattern's far side; tranche B (0.5) on BREAK_UP(L) with the R02 and R03 filters; tranche C (0.25) a limit at L + 0.1 ATR on a retest within 10 bars, then cancelled. Total risk of filled tranches within the cap. Report fill rate, expectancy and missed-move cost per tranche against all-in at B.

### 6.8 Breadth, relative strength, intermarket, Market Profile

**B4-R46: universe breadth** (ADOPT as features; pp.262-263, 433-452, 511-516)
- Universe: point-in-time TRADING USD-M crypto perpetuals with full lookback; **TradFi perpetuals excluded**.
- NA = 1000·(A − D)/(A + D), an advance meaning close > previous close. AD = cumulative NA. McClellan MO = EMA(α 0.10) − EMA(α 0.05) of NA; SI = cumulative MO; warm-up ≥ 3/α bars; NYSE thresholds refitted as percentiles.
- NH/NL over 90 days (record the young-listing bias); SMA10(NL) crossing above SMA10(NH) is a Lab signal.
- B_k = % of symbols with close > SMA_k, k = 70 and 210 days; B rising back above 30 or falling back below 70 are Lab signals.
- TRIN = (A/D)/(AV/DV) on quote volume; Open Arms10 = (SMA10 A / SMA10 D)/(SMA10 AV / SMA10 DV); any zero component gives NO_SIGNAL.
- Narrow-rally flag: BTC up while the equal-weight basket and most alts are down.
- Shown to the brains only after an information test shows value beyond the BTC trend state (crypto breadth is close to one factor).

**B4-R45: relative strength and rotation** (ALREADY PLANNED, T032): RS = ln(C_A/C_B) at the same timestamp; TURN = RS crosses its SMA20 on 1d (search 10-50) or breaks a trendline through confirmed RS pivots; RS BREAKOUT = RS above its last confirmed RS swing high. Weekly sector ranking against BTC (sectors from underlyingSubType); FDR control on lead-lag. Ratio trades need Phase 5 two-leg execution and pay funding on both legs.

**B4-R53: intermarket context** (ALREADY PLANNED, T040): rolling 60-day correlation of BTC with XAUUSDT, oil, SPYUSDT, QQQUSDT, IWMUSDT, TBTUSDT and daily FRED rates, from past data only; weight a relation only when |ρ| ≥ 0.3 holds over the last 3 windows; switch it off when the sign flips. Never counted as a hedge (Q10).

**B4-R49: Market Profile** (ALREADY PLANNED, T083; pp.475-491): UTC-day session (13:30 UTC anchor as a declared variant); rows at max(tick, 0.1 ATR of 30m bars); POC; value area grown outward by the larger adjacent row pair to 70%; IB = first two 30m periods; day types labelled after the session (NORMAL ≤ 1.15 IB; NORMAL VARIATION ≤ 2 IB one-sided; TREND > 2 IB one-sided with the close in the outer 10%; NEUTRAL both sides); single prints (≥ 2 rows = genuine extreme); VA migration; initiating vs responsive taker volume. The TPO-imbalance rule is excluded. Composite balance (abs(skew) ≤ 0.2), then a POC retest and a VA break, is a Lab idea.

### 6.9 Risk, execution and data

**B4-R42: money management in the Risk Engine** (ALREADY PLANNED; pp.6-7, 393-399, 403, 408-409, 455)
- Q = RiskBudget/|entry − stop|, the stop at a structural pivot + 0.25-0.5 ATR; never move the stop to fit a size.
- Net R:R gate on the rule's *measured* target, costs included, against the user-owned floor (BATCH-7 WYK-G04).
- Trading units take profit at objective 1 or resistance; trending units trail wide (B4P5-58 is a Lab exit design).
- Pyramiding only on open profit, each add no larger than the last, combined stop at or beyond breakeven but not inside 1 ATR of noise, total risk within the cap, cluster cap on correlation-adjusted exposure.
- Never add to losers and never add collateral to rescue a position; reduce losers first.
- Plans carry Murphy's eight fields (horizon, side, size, risk, target, entry, order type, stop).
- REJECTED: Murphy's 5%-per-market risk and "add size after an equity dip" (p.399; a Phase 4 negative test).

**B4-R10: round-number grid** (ALREADY PLANNED, T031; pp.64-65): grid = multiples of 10^floor(log10 P) × {1, 0.5, 0.25} (plus 0.1 for majors). No resting stop within eps = max(2 ticks, 0.1 ATR) beyond a grid level; move it further by eps + 0.25 ATR and shrink size so risk is unchanged. Buy limits just above a level, sell limits just below; take-profits just in front. Grid levels feed the B4-R08 STOP_RUN flag. Never an entry signal.

**B4-R08: trap flags** (ALREADY PLANNED, T029/T031; pp.15-18, 121-123): FALSE_BREAK_UP = a close above a confirmed peak or registry level with vr < 1 or failing B4-R02, then within 3 bars (search 1-6) a close back below with vr > 1. STOP_RUN = an intrabar pierce of an equal-high cluster (≥ 2 confirmed highs within 0.25 ATR) or a grid level by ≥ 0.2 ATR, closing back inside within 1-3 bars with vr ≥ 1.5. The FAILED_BREAK exit applies at once; the 10-bar entry block applies only after it beats a random veto with the same block rate. Avoidance only; any fade is T029's own test.

**B4-R51: liquidity gate, series and basis** (ADOPT; pp.12-13, 43-44, 182-184, 415-416, 498, 505-510)
- Per underlying, trade the instrument with the highest OI notional, provided OI_notional ≥ OI_min and 24 h quote volume ≥ V_min (both new, user-owned limits); otherwise NO_TRADE.
- Quarterlies inside 48 h of delivery (D-05) are NO_TRADE unless the plan says otherwise; the OI drain into delivery is not directional.
- Series: per-contract klines plus a ratio back-adjusted continuous series (roll 48 h before delivery, or when NEXT_QUARTER OI exceeds CURRENT). continuousKlines are treated as an unadjusted splice; pattern and breakout code masks roll bars.
- Constant maturity: w = (t + T − T_near)/(T_far − T_near); F_cm = (1 − w)·F_near + w·F_far; flag w outside [0, 1]; never fill on it.
- Basis: basis_ann = (F_q/index − 1)·365/days_to_expiry, plus the premium index and funding, as regime and crowding features (T041). Perpetual backtests include funding cash flows.

### 6.10 Validation reports (B4-R52, ADOPT as report rows)

- PLATEAU: at every ±20% neighbour of each parameter, net expectancy keeps its sign and stays ≥ 50% of the chosen point's.
- SUB-PERIODS: positive net expectancy in ≥ 3 of 4 equal disjoint sub-periods.
- CROSS-SYMBOL: positive in ≥ 60% of eligible symbols, reported with the effective N.
- OBJECTIVITY: two independent implementations give identical signals (Schutzman's "10 people" test, p.497). VISUAL AUDIT: signals plotted on price.
- STATISTICS: PF (Murphy cites 2.0 for long-term systems; 1.5 proposed as a report threshold), average trade > 2× round-trip cost, intraday max DD%.
- These are report rows. Turning PF ≥ 1.5 or the robustness checks into promotion gates is a GOVERN change (LR 9); PF never replaces DSR or PBO.
- No single-order stop-and-reverse anywhere: flatten, confirm, then evaluate any opposite entry as a new plan (M6-74).
- REJECTED practice: testing on the full sample with no holdout, and adding costs at the end (p.498).

### 6.11 Lab order and parameter discipline

- **Ledgers.** One trial ledger per family: TB4-b trend/momentum (R32, R28, R37 ablation), T162 channel breakout (R29, R18 breakout, R20, R30 Keltner, R38, R50, R06 overlay), TB4-a chart patterns and levels (R07, R09, R11-R13, R17, R19, R21, R43), T069 oscillators (R33, R34, R36, R18 fade), T068 OI (R23, R25, R47), TB4-c crowding gate (R24), TB4-d positioning (R27), T046 (R48), Nison module (R39). The B4-R02 filter grid and both day-count translations count in every consumer's ledger. Deflated Sharpe and PBO are computed over each whole ledger.
- **Order:**
  1. R32 TSMOM and R28 MA baselines, beside T162 with the R29 variants;
  2. the R41/R31 regime-gate ablation;
  3. R06 pullback overlay, R50, R30 Keltner;
  4. pattern detectors R07, R17, R18, R19, R20, each against the step-1 baselines (only after R01 and R02 exist);
  5. R24 crowding gate in crash replay as soon as the OI tape allows; then R23, R25, R27;
  6. Tier 3: R09, R11, R12, R13, R21, R33, R34, R36, R37, R38, R39, R43, R47, R48, and the M4-070 Elliott test last.
- **Defaults first:** each rule runs with defaults for its funnel and leakage report before any grid. At most 6 searched parameters per rule; pivot k frozen per timeframe before any entry rule is fitted.
- **Self-adjustment** (the learning plan) may tune only pre-registered parameters, and only through the Lab and PAPER gates, never a hard limit.

### 6.12 Proposed TRIAGE families (placeholders)

| Id | Name | Rules | Tier | Data |
|---|---|---|---|---|
| TB4-a | Classical chart-pattern and level family | R07, R09, R11, R12, R13, R17, R19, R21 | 2 (Tier 3 for R12, R21) | Klines |
| TB4-b | Time-series momentum and moving-average trend family | R32, R28 (R37 as an ablation) | 1 | Klines, fundingRate |
| TB4-c | Open-interest and basis crowding gate (defensive) | R24 | 2 (needs our OI tape) | OI tape, funding, basis, forceOrder |
| TB4-d | Positioning contrarian with an OI filter | R27 | 3 (needs ≥ 12 months of ratios) | Long/short ratios, taker ratio, funding, OI |
| TB4-e | Universe breadth context | R46 | Feature (Phase 10) | Klines of all perpetuals |

These are placeholders, as in BATCH-5, because T163 is already claimed by both BATCH-3 and BATCH-7 and BATCH-3 also uses T164-T165. Whoever integrates batches 1-8 assigns the numbers. TB4-a should merge with BATCH-3's proposed T165 (measured-move targets and chart-pattern breakouts); TB4-b sits beside T162 as the second Tier 1 trend family. No row of TRIAGE.md was edited.

---

## 7. Features the brains get

Nothing below can open a trade or raise size. Each feature reaches the brains' prompt only when the table says. Until then it is computed and stored, so the tests can use live recordings, but it is not shown. DATA means a measured fact; HEURISTIC means a label whose meaning is not yet validated.

| Feature | Rule | Label in the prompt | Shown to the brains when | Never used for |
|---|---|---|---|---|
| Confirmed swing pivots with pivot and confirm times; degree ladder | R01 (WYK-F01) | DATA | After the leakage and truncation tests | A trigger; size |
| Trend state per degree, alignment score, two-series confirmation | R05 | DATA | After the leakage test | A direction gate, until its ablation passes |
| Level status: BREAK, FAILED_BREAK; false-break and stop-run flags | R02, R08 | DATA | With the R02 grammar release | Fading a trap; creating one |
| vr, taker share, leg volume, CVD, volume-divergence flags | R03, R22 | DATA (values), HEURISTIC (meaning) | On the T058 schedule | Entries; assuming continuation or reversal |
| OI class (base units), price/OI quadrant, OI build-up | R04, R23, R25 | DATA (class), HEURISTIC (quadrant meaning) | Once the tape covers the lookback; quadrant meaning after its Phase 15 test | Raising size |
| Crowding flags (OI flattening, crowded long/short) | R24 | DATA | As soon as the tape and basis feed exist | Blocking or cutting positions until crash replay validates the gate |
| Funding, annualised basis, constant-maturity basis, long/short and taker ratios | R27, R51 | DATA | As recorded | Contrarian entries until R27 passes |
| ADX/DMI regime, efficiency ratio, share of time in trend | R41, R31 | DATA | Immediately | Loosening any limit |
| Registry levels with strength; distance to the round-number grid | R09, R10 | DATA (levels) | On the T083 schedule | Assuming levels "attract" price |
| Pattern objects per the detector contract (type, state, levels, targets) | R07, R17-R21 | HEURISTIC | After the leakage test and funnel report | A trigger, until a rule passes LAB_to_PAPER |
| Retracement ratio of the current pullback; confluence count | R13 | DATA | Immediately | Treating Fibonacci levels as special |
| RSI (named variant), slow stochastic, CCI, PPO, MACD histogram state | R34, R36, R37 | DATA | Immediately | Counter-trend entries (R35) |
| Universe breadth: normalised AD, McClellan, NH-NL, % above MA70/210, TRIN, narrow-rally flag | R46 | HEURISTIC | After the information test against the BTC trend state | Per-symbol triggers |
| Market Profile: POC, value area, IB, day type (post-session), single prints | R49 | DATA | On the T083 schedule | Assuming magnets |
| RS ranks, sector RS against BTC | R45 | DATA | On the T032 schedule | Two-leg trades before Phase 5 legging |
| Intermarket correlations (TradFi perps, FRED rates) | R53 | HEURISTIC | Behind the stability gate | A hedge credit (Q10) |

**The brains' role** follows the metalabeling framing adopted in BATCH-1 (CHAN2E-01): they decide whether to take, skip or shrink the next trade of a **named, validated** setup (for example B4-R32 from family TB4-b on 4h). They never call chart patterns, waves or cycles themselves.

**Plan protocol adopted from this book** (each item has a card):
1. Every trend-referencing trigger names its degree and timeframe (MUR1-53).
2. No trigger on a "potential" pattern; the trigger references the completion level (M2-55).
3. A trendline break means exit or reduce, not reverse; an opposite entry needs a completed reversal pattern (M2-75).
4. No single-order stop-and-reverse: flatten, confirm, then treat the opposite entry as a new plan (M6-74).
5. No counter-trend oscillator, divergence or histogram entry without its own validated rule (B4-R35, B4P5-48).
6. Patterns are detected from numeric OHLC only, never from chart images (M4-064).
7. Elliott may never be the sole basis of a plan; an ambiguous count means ELLIOTT = NONE (B4P5-16).
8. Indicator constants and signs follow section 4.5, not the glossary (M7-32).
9. Analysis follows the M6-38 checklist as a template, where every item maps to a feature and unvalidated items are context only.

---

## 8. What must not be trusted

1. **Dow theory "caught 68% of moves" (pp.31-32)** and the 4% model's PF 2.79 (pp.502-503): gross, in-sample, no costs; the 4% model ran on a non-investable geometric index.
2. **"Most reliable" claims:** H&S (p.103), flags and pennants (p.142), Murphy's ranking of P&F formations (pp.280-281). Systematic tests found information but no proven net profit, and H&S looks largely like a momentum proxy.
3. **Every numeric threshold in the patterns:** the 3%/1% filter, the two-day rule, the 2/3-3/4 triangle window, 33-66% retracements, "a month between peaks", 1-3 week flags. They are rules of thumb; ours are fitted per timeframe.
4. **Volume "essential at bottoms" as a hard gate** (pp.103, 110-112): an ablation decides; Binance volume is one venue.
5. **The price/OI quadrant rules as established** (pp.169-174): one chart each; no crypto test found; OI counts both sides and liquidations cut it mechanically.
6. **"Side with the commercials"** (pp.176-179): Binance has no hedger class, and COT evidence is mixed.
7. **NYSE breadth thresholds** (TRIN 1.20/0.70, McClellan ±100, Investors Intelligence 55/35): calibrated to another market.
8. **Fibonacci levels as special, Fibonacci time counts, Gann angles and fans, 45-degree lines, Elliott counts, cycles, lunar rules, seasonals, the presidential and halving cycles:** no out-of-sample support; most fit anything in hindsight.
9. **Momentum limits drawn by eye, centred moving averages, and any whole-sample threshold:** look-ahead.
10. **Murphy's money-management numbers** (50% committed, 5% risk per market, 10-15% margin; pp.395-396) and **"add size after an equity dip"** (p.399): unsafe for leveraged crypto; the second escalates like a martingale.
11. **Schutzman's testing practice** (no holdout, costs added at the end; p.498).
12. **The Fed research cited as general validation** (pp.459-460): narrow FX results that later decayed.
13. **Morris's claim that filtered candles almost always signal first** (p.308), and the six P&F chart wins (pp.288-291): no evidence; hand-picked.
14. **The glossary's formulas** where section 4.5 corrects them, and the Demand Index as printed.
15. **Introduction page xxvii:** altered by whoever distributed the file; its links were not followed.
16. **Anything in this book as a reason to raise size or loosen a limit.** Nothing here may do either.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-4.json`, 86 cards, valid JSON.
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on every STRATEGY-LAB CANDIDATE card.
- **What `evidence_quality` grades:** how well the card's own main claim is supported.
  - **strong:** arithmetic, a direct reading of the text, or a well-established method (for example a leakage rule);
  - **moderate:** a sound argument with some systematic outside support (for example trend following, round-number clustering);
  - **weak:** assertion, anecdote or hand-picked charts.
  - No card is evidence of profit on Binance futures.
- **Cards per verdict:** ADOPT 23, ALREADY PLANNED 15, STRATEGY-LAB CANDIDATE 27, KNOWLEDGE ONLY 8, REJECT 13.
- **Rule cards (54):** B4-R00 to B4-R53. Every item whose "Where it fits" column names a B4 rule is covered by that rule's card.
- **Item cards (32):**
  - plan protocol and leakage (ADOPT): MUR1-53, M2-36 (also M2-37), M2-55, M2-75, MUR3-048 (also MUR1-40), MUR3-061, MUR3-081, M4-064, B4P5-16, B4P5-48 (also B4P5-29, M6-41), M6-38, M6-74, M7-32;
  - risk lessons (ALREADY PLANNED): MUR1-08, B4P5-53;
  - knowledge: MUR1-00 (also MUR1-01), MUR1-07 (also MUR1-04, MUR1-58, M4-033), MUR1-20 (also MUR3-041), M2-77 (also MUR1-02, MUR1-60, B4P5-82, M7-33), B4P5-39, M6-43;
  - claims and practices not to repeat (REJECT): MUR1-36, M2-17 (also M2-16, M2-28), M2-50, MUR3-036 (also M4-032), M4-054, M4-066, B4P5-10 (also B4P5-11), B4P5-33 (also B4P5-18, -20, -24, -27, -32, -34, -35, -36), B4P5-59, M6-77, M6-83.
- **Items with no card of their own:** those placed only in an existing module (T058, T068, T083, T110, T032, T040, T041, T162, the Nison module, MI-F01, Phase 4/5) or marked background. Their lesson already lives in that module's own record or is common knowledge.

## 10. Notes, corrections and requests

- **Corrections made while writing** (from the skeptic, checked here):
  - Hudson & Urquhart 2021 is more negative for BTC than "robustness mixed": no BTC predictability out of sample.
  - Grobys, Ahmed & Sapkota 2020 reports SMA20 profitability (about 8.76% a year excluding BTC) in a bubble-heavy 2016-2018 sample, not "weak outside bubbles" as the rule writer had it.
  - Two 5% losses make a 9.75% drawdown, which does not trip a 10% latch; it takes three (or two plus costs). Ten 5% losses cost 40.1%.
  - A run of ≥ 10 losses at a 60% loss rate has probability 0.205 in 100 trades and 0.380 in 200 (exact recursion, recomputed here).
  - Fibonacci time windows: ±1 bar at five counts covers 15 of the first 89 bars (16.9%); with 8 independent anchors a random turn lands in some window with probability 0.77 (recomputed here).
  - The BIS crypto-carry paper is Schmeling, Schrimpf & Todorov, WP 1087.
- **Consistency pins made by this writer:**
  - B4-R01 merges into BATCH-7 WYK-F01: one primitive, with `confirm_price` (bar extreme or close) and the degree ladder as declared options.
  - Relative volume uses BATCH-7's 8-week hour-of-week median, not 4 weeks.
  - The cost and fill model is BATCH-7 CM-1; the validation protocol is VP-1 plus LR 8.3.
  - Families are placeholders TB4-a to TB4-e (BATCH-5's convention), because T163 is claimed by both BATCH-3 and BATCH-7 and BATCH-3 also uses T164-T165.
- **Prerequisites before Lab runs:**
  - the B4-R02 grammar (BREAK_UP/DOWN, FAILED_BREAK) and BATCH-1's `channel_exit` as a human-approved LR 6.1 release;
  - the shared pivot engine (WYK-F01 with the B4-R01 modes) and its leakage test;
  - our own 5m recording of openInterest, long/short and taker ratios and forceOrder (Q7, D19 extension), running 6-12 months before any OI or positioning verdict;
  - Phase 5 support for conditional stop-entry orders (`/fapi/v1/algoOrder`);
  - a verified reference formula for the Demand Index and HPI before B4-R47;
  - user-set values for the new limits OI_min and V_min (B4-R51) and the R:R floor.
- **Merge pending:**
  - When BATCH-2 (Holmes VSA), BATCH-6 (Williams) and BATCH-8 (Bulkowski) are written, re-check section 4.6; use Bulkowski's statistics only as priors for B4-R07 and R17-R20 tolerances.
  - At integration: one swing primitive (WYK-F01, W5-P01, B4-R01); one range object (W5-P03, WYK-S01, B4-R18); one target definition (BATCH-3 M01-M04 with B4-R18 to R21); and one T163 for either the candle family (BATCH-3) or Wyckoff (BATCH-7), not both.
- **UNVERIFIED citations** to check before quoting: Chong & Ng 2008; Leigh, Paz & Purvis 2002; Anderson & Faff 2008; Brown & Cliff 2004; Liu, Tsyvinski & Wu 2022; the exact horizon in Liu & Tsyvinski 2021; Karpoff 1987; Roberts 1959; Dichev & Janes 2003 and other lunar studies; the BitMEX "funding positive about 92%" figure; the channel-specific result in Lukac et al. 1988; the stock-bond correlation sign changes; Zarattini et al. 2025's funding treatment.
- **Files.** Only `BATCH-4.md` and `cards-batch-4.json` were written, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.

