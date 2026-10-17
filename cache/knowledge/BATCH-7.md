# Knowledge batch 7: The Wyckoff Methodology in Depth (Villahermosa 2019), judged against our bot

- **Date:** 2026-10-15. A private copy of the source is kept under `.cache/knowledge/sources/batch-7/` as three part files.
- **The document:** Rubén Villahermosa Chaves, *The Wyckoff Methodology in Depth: How to Trade Financial Markets Logically* (Trading and Investing Course: Advanced Technical Analysis, Book 1).
  - © 2019, independently published (title page and copyright page, p.1-3, checked by this writer).
  - It is an English translation of a Spanish original: the charts keep Spanish labels such as CAUSA, EFECTO and "Conteo clásico desde LPS".
  - 248 pages in three part files: p.1-90, p.90-180 and p.180-248. Pages 90 and 180 appear twice and were counted once.
- **Page citations.** The book prints no page numbers. Every "p.N" below is the page of the whole book:
  - part 1: p.N = PDF page N;
  - part 2: p.N = part-2 PDF page + 89;
  - part 3: p.N = part-3 PDF page + 179.
- **How this was made:**
  - Three readers read every page, including all figures and captions, and listed 198 items: 73 from part 1, 76 from part 2 and 49 from part 3.
  - A rule writer turned them into 36 formal rules (WYK-F01 to WYK-G04).
  - A judge and a skeptic gave a verdict on every item and rule and re-read the pages that carry the weight. The skeptic also searched for systematic tests.
  - This writer reconciled the 7 points where they disagreed (section 3) and re-checked the source directly (section 4.5).
- **Card file:** `.cache/knowledge/cards-batch-7.json` holds 55 cards: one per formal rule (36) and 19 for items that carry knowledge no rule carries. Section 9 maps the rest.
- **Merge status:** no `BATCH-2.md` (Holmes, VSA), `BATCH-5.md` (Weis) or `BATCH-6.md` (Williams) exists yet; `.cache/knowledge/` holds only `BATCH-1.md`.
  - The "one canonical rule per event" table (section 6.2) is therefore built from this book plus the standard published definitions of those authors.
  - Their page citations are still to come, and the table must be re-checked when those batch files are written.
- **Consistency:**
  - TRIAGE.md (T001-T161) is unchanged. BATCH-1's proposed T162 (Donchian breakout) serves as a baseline here.
  - One new id is proposed: **T163, the Wyckoff structure family**.
  - Nothing here changes a user-owned limit or raises risk. M§26 (no martingale) and M§55 (NO_TRADE on bad data) stay intact.
  - The bot never manipulates a market. Stop-run and trap ideas are used only to detect and avoid other traders' traps.
- **Files written:** only `BATCH-7.md` and `cards-batch-7.json`, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.
- **Copyright:** a third-party work for the user's private use. Everything below is in our own words, with no more than one short quoted phrase per item, and every claim is cited to a page.

---

## 1. Summary

**What the book is.** A clear, well-organised practitioner manual of the Wyckoff method. It covers:
- the three laws (supply and demand, cause and effect, effort and result);
- seven functional events, Phases A-E, and accumulation, distribution, re-accumulation and redistribution;
- a test candle and a "significant bar" as triggers;
- entries in Phases C, D and E, stops and targets;
- seven annotated case studies, one of them BTCUSDT.

As a source for *specifying* the method, it is the best Wyckoff text in our library so far.

**The honest bottom line.** As evidence that Wyckoff trading makes money, it is worth almost nothing.

1. **No quantitative evidence at all.** There is no backtest, sample, win rate, cost figure, or count of failed structures. The support is idealised schematics plus seven charts chosen and labelled after the fact. They come from stocks, FX futures and one single-venue spot BTC chart, roughly 2015-2019.
2. **Almost no numbers.** The only explicit numeric rules are:
   - a test candle's volume must be below that of the two previous candles (p.132);
   - an example AR of 100 points against a 50-point average (p.113);
   - an SOS must reach the range midpoint and an MSOW half the structure (p.161, 164);
   - a significant bar closes in the half of its range that points the way of the move (p.209);
   - a 1:1 range-height target (p.59, 131);
   - at most 1% risk per trade (p.214).
   Every other threshold in our rule set is ours and must be fitted in the Strategy Lab.
3. **Labels that depend on the future.** By the book's own definitions:
   - the Preliminary Support is known only after Phase A ends (p.98-100);
   - the climax only after the Secondary Test (p.103);
   - a "spring" only after the breakout it causes (p.142);
   - the Phase C "last point of support" only after the range breaks (p.201).
   A naive Wyckoff backtest would therefore leak the future. Our state machine uses only *candidate* events confirmed on closed bars.
4. **No outside support found.** The skeptic found no systematic out-of-sample test of Wyckoff schematics, of spring detection, or of point-and-figure (P&F) count targets. Related research is sobering:
   - range breakouts alone have not survived costs and data-snooping control;
   - whether a volume signal predicts continuation or reversal depends on liquidity and on why people trade;
   - stop runs beyond levels often *accelerate* instead of reversing (Osler 2003/2005).
5. **The author's own doubts.** He rejects P&F counts himself (p.59, 221). The one worked P&F example (AAPL, p.57) was drawn after price had already passed both computed targets (re-checked here).
6. **Binance volume is single-venue.** It is usable only as a relative, within-symbol, seasonally normalised feature, and every volume condition must beat a price-only twin.

**What the bot takes:**
- **3 ADOPT items.** They are measurements and a data gate; none opens a trade or raises risk:
  - WYK-F01, swing segmentation: an ATR zigzag whose swings carry their confirmation timestamps;
  - WYK-F03, wave volume (Weis);
  - WYK-G03, a volume-data validity gate.
- **4 rules ALREADY PLANNED:**
  - F02: effort versus result (T058/T036);
  - F08: volume profile and VWAP (T083);
  - X01: stops at the point where the scenario fails, with exchange-side protection on fill (M§24, T031);
  - G04: sizing and the net reward-to-risk floor (Phase 4).
- **29 Strategy Lab rules.** Together they form one look-ahead-free machine:
  - a range detector and the events PS, climax, AR, ST, Phase B tests, spring/UTAD, test, SOS/MSOW and LPS/LPSY;
  - the Phase A-E state machine with failure and back edges (WYK-S12);
  - trigger primitives: the significant bar, reversal of movement and the No Supply/No Demand test bar;
  - seven entries (E01-E07), exits (X02), P&F and cause-and-effect tests (X03, X04), and two gates (G01, G02).
  - Proposed as one family, **T163, Tier 1**, because klines are enough. FORCED_CLIMAX and exact volume profiles need our own recordings (Tier 2).
- **Lab order:**
  1. the S12 engine with its leakage test and funnel report, defaults only;
  2. E04, the break test (BUEC/LPSY), Wyckoff's own favourite;
  3. E02, the spring test;
  4. E01, the type-3 spring;
  5. E05, Phase E continuation;
  6. E03, the in-range entries;
  7. the X02 exit comparison;
  8. then X04, X03, S13 and F07;
  9. E06 and E07 last.
- **Nothing from this book trades** before backtest, out-of-sample tests, crash replay and PAPER.

**Item verdicts (198 items):** ADOPT 10, ALREADY PLANNED 17, STRATEGY-LAB CANDIDATE 135, KNOWLEDGE ONLY 31, REJECT 5. The 135 Lab items are folded into the 29 Lab rules and form one trial ledger; they are not 135 separate tests.

---

## ملخص للمستخدم

- **الكتاب:** «منهجية وايكوف بالتفصيل» لروبن فيلاإرموسا (2019)، 248 صفحة في 3 أجزاء. هو ترجمة إنجليزية من الإسبانية، وفيها أخطاء ترجمة صحّحناها. قرأنا كل الصفحات والرسوم.
- **ما فيه:** يشرح طريقة وايكوف بوضوح وترتيب:
  - القوانين الثلاثة: العرض والطلب، السبب والنتيجة، الجهد والنتيجة.
  - الأحداث: التوقف الأولي، الذروة، الارتداد الآلي، الاختبار الثانوي، النابض أو الاهتزاز، الاختبار، إشارة القوة، آخر نقطة دعم أو عرض.
  - المراحل من A إلى E، ونقاط الدخول، ووقف الخسارة، والأهداف.
- **ما ينقصه:** لا يوجد فيه أي دليل رقمي، فلا اختبار تاريخي ولا نسبة نجاح. أدلته رسوم مثالية و7 أمثلة اختيرت بعد وقوع الحركة.
  - لم نجد أي دراسة منهجية تُثبت نماذج وايكوف أو أهداف «النقطة والرقم».
  - المؤلف نفسه يرفض أهداف «النقطة والرقم»، ومثاله الوحيد عليها رُسم بعد أن تجاوز السعر الهدفين.
- **أسماء تُعرف بعد الحركة:** كثير من الأحداث لا يُعرف اسمها إلا بعد وقوع الحركة؛ «النابض» مثلاً لا يُسمّى إلا بعد الاختراق.
  - لذلك بنينا آلة حالات تعمل على الشموع المغلقة فقط.
  - تسمّي كل حدث «مرشّحاً» حتى يتأكد، ولا تنظر إلى المستقبل أبداً.
- **ما يُعتمد الآن:** 3 أشياء لا تفتح صفقات ولا ترفع المخاطرة:
  1. تقسيم السعر إلى موجات.
  2. حساب حجم كل موجة.
  3. بوابة تمنع التداول عندما تكون بيانات الحجم ناقصة أو شاذة.
- **قواعد الدخول:** القواعد السبع تذهب إلى مختبر الاستراتيجيات كعائلة واحدة مقترحة برقم T163.
  - أولها: الدخول عند إعادة اختبار المقاومة بعد اختراقها.
  - لا تتداول أي قاعدة قبل الاختبار التاريخي، ثم الاختبار خارج العينة، ثم اختبار الانهيارات، ثم التداول الورقي.
- **حجم Binance:** هو حجم منصة واحدة، فيُستخدم نسبياً داخل الرمز نفسه فقط. كل شرط حجم يجب أن يتفوق على نسخة بلا حجم، وإلا يُحذف.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة. البوت لا يتلاعب بالسوق أبداً؛ يكتشف الفخاخ فقط ليتجنبها. لا شيء يضمن الربح.

---

## 2. Verdict counts

### 2.1 Items (198)

| Verdict | Part 1 (p.1-90) | Part 2 (p.90-180) | Part 3 (p.180-248) | Total |
|---|---|---|---|---|
| ADOPT (a measurement or data gate; only lowers risk or holds a candidate back) | 8 | 1 | 1 | **10** |
| ALREADY PLANNED | 7 | 5 | 5 | **17** |
| STRATEGY-LAB CANDIDATE (backtest, OOS, crash replay and PAPER before any trade) | 42 | 65 | 28 | **135** |
| KNOWLEDGE ONLY | 14 | 4 | 13 | **31** |
| REJECT | 2 | 1 | 2 | **5** |
| **Total** | **73** | **76** | **49** | **198** |

### 2.2 Formal rules (36)

| Verdict | Rules | Count |
|---|---|---|
| ADOPT | WYK-F01 swing segmentation, WYK-F03 wave volume, WYK-G03 volume-data gate | **3** |
| ALREADY PLANNED | WYK-F02 effort/result (T058), WYK-F08 volume profile/VWAP (T083), WYK-X01 stops (M§24, T031), WYK-G04 position handling (Phase 4/5) | **4** |
| STRATEGY-LAB CANDIDATE | F04-F07, S01-S13, E01-E07, X02-X04, G01-G02 | **29** |

## 3. Where the judge and the skeptic disagreed (7 points)

| Item | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| WYK-F03 wave volume (Weis) | ADOPT | ALREADY PLANNED | **ADOPT** | Both reviewers put it in the T058 module. But T058 does not name wave volume, the absorption flag or the dominance flip, so these are new measurements. It cannot open a trade. The skeptic's condition stays: it reaches the brains only after its ablation test passes (section 7). |
| WYK-F08 volume profile and VWAP | ALREADY PLANNED | STRATEGY-LAB CANDIDATE | **ALREADY PLANNED** | TRIAGE T083 already makes it a Phase 10 feature and a Phase 15 rule, and changing that would break consistency. The skeptic's points become warnings: the "magnet" claims are not trusted, and the confluence filter is a separate trial inside E04. |
| WMD1-PF-03 range projection; "targets are met because algorithms use the same premises" | STRATEGY-LAB CANDIDATE | REJECT | **REJECT** | Its only testable part, the range-height projection, is already tested through W7P2-35 and X02(b). What is left is a self-fulfilment claim with no data, plus Fibonacci, Elliott and harmonic targets, which are not adopted. |
| WMD1-PF-02 P&F count rules and the AAPL example | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | **STRATEGY-LAB CANDIDATE** | It is the definition X03 needs, and both reviewers keep X03 as a Lab test. The skeptic's hindsight finding was re-checked here and goes into the X03 warnings. |
| W7P2-73 "phases give higher-probability scenarios" | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | WMD1-PHASES, W7P2-74 and B7P3-02..09 already carry the phase definitions into S12. What this item adds is an unsupported probability claim. |
| WMD1-ER-02 "harmony means continuation, divergence means reversal" | ALREADY PLANNED | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | T058/F02 estimates which way the volume signal points; it does not assume it. The literature shows the sign depends on liquidity and on why people trade, so the item as stated must not guide the brains. |
| W7P2-04 Williams: a wide bar on peak volume after a long move reveals the other side | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | An appeal to authority. Its testable part sits inside S03 (close location recorded, not required), which other items already carry. |

---

## 4. The document and its evidence quality

### 4.1 What it is

- **Part 1 (p.1-90):**
  - front matter and contents (p.4-8) and a Wyckoff biography (p.9-10);
  - how price moves: waves, cycle, trends, lines and channels (p.12-32);
  - trading ranges (p.33-35);
  - the idealised accumulation and distribution schematics #1 and #2 (p.36-45);
  - the three laws, including P&F cause counts (p.47-70);
  - the accumulation, re-accumulation, distribution and redistribution processes (p.72-88).
- **Part 2 (p.90-180):**
  - the seven functional events (p.90-92);
  - chapters 14-20: preliminary stop, climax, reaction, test, shake, breakout and confirmation, including the test candle (p.132) and spring types #1-#3 (p.145-147);
  - the start of the phases (p.178-180).
- **Part 3 (p.180-248):**
  - Phases A-E (p.180-190);
  - trading: context, structures, trading areas, primary positions and the summary table (p.191-207);
  - decision-making: the significant bar, reversal of movement, orders, stops, trailing stops, targets, liquidity zones and volume profile (p.208-226);
  - seven case studies (p.227-242), the bibliography (p.243-244) and the author's page (p.246).

**Translation errors that change the meaning of rules (glossary for the brains):**

| Book's term | Read as |
|---|---|
| "bid line" (p.26) | supply line of a downtrend |
| "overbooking" (p.28-29) | oversold |
| "sails" (p.132, 209) | candles |
| "shaft/axis line" (p.25) | polarity line |
| "spin" (p.62) | reversal |
| "next scroll" (p.65) | the bars that follow |
| "Last Point of Support" for redistribution (p.58) | LPSY |
| "offer" (p.144-146) | supply |
| the second "overbought" line on p.31 | the oversold line |

### 4.2 Evidence quality: VERY LOW as trading evidence (about 1 out of 5); good as a specification

- **No statistics.** The book has no win rates, samples, expectancy, out-of-sample results, costs or counts of failed structures (B7P3-49, W7P2-75; checked by the skeptic on p.36, 56-59, 132-133, 227-244).
- **Practitioner bibliography.** It cites only practitioners: Pruden, Weis, Williams, Coulling, Hutson, Forte, O'Brien, Wyckoff Analytics and the 1968 course. No systematic test is cited.
- **Unsupported headline claims:**
  - that more than 100 years of use "have proven" the method (p.36);
  - that every significant trend is preceded by a shake (p.136);
  - that phases give higher-probability scenarios (p.178-179);
  - that targets are met with high probability because algorithms are programmed on the same premises (p.59).
- **Internal contradictions,** each kept as a Lab variant:
  - (a) P&F counts are taught in detail (p.56-59), then called useless (p.59) and dropped (p.221).
  - (b) The P&F text multiplies by the box value, while the chart multiplies by 3, the reversal. The chart calls the from-lows count "conservative" where the text says "moderate".
  - (c) Phase B trading is described (p.122), but primary positions are limited to Phases C-E (p.198).
  - (d) The Creek is the AR high plus Phase B highs on p.38, but only the level set by the AR on p.187.
  - (e) The climax is described by volume forms (p.94-95, 103), yet may come without volume (p.107-108, 181).
  - (f) Volume must come from a centralised market (p.227-228), yet the BTCUSDT case is a single venue (p.235-236).
  - (g) Falling volume on a Phase E push reads bullish in the S&P case (p.230) but cautionary in the BTC case (p.236).
- **What it is good for:**
  - an internally consistent vocabulary;
  - the event order;
  - explicit statements of which labels are retroactive;
  - entry, stop and target locations that can be coded and tested.

### 4.3 Systematic tests: what the skeptic found

The reviewers' sources are listed in section 10; this writer did not re-fetch them.

- **Wyckoff schematics and springs.**
  - No peer-reviewed out-of-sample test was found, only TradingView indicators, vendor education and one self-reported forum post (UNVERIFIED absence).
  - The nearest method precedents:
    - Lo, Mamaysky & Wang 2000 (JF 55(4)): objective kernel detection of chart patterns, with "incremental information" but no trading profit. Rectangles were found roughly 10-14 times more often than in geometric Brownian motion.
    - Savin, Weller & Zvingelis 2007 (JFEc 5(2)): head-and-shoulders patterns had some predictive power, but a stand-alone strategy earned little.
- **P&F cause-count targets.**
  - No published accuracy test was found.
  - Anderson & Faff 2008 (IRFA 17(1)) tested eight P&F *signal* rules on S&P 500 futures, 1990-1998, with mixed bootstrap significance. Counts were not tested.
- **Breakouts.**
  - Brock, Lakonishok & LeBaron 1992: positive on the DJIA, 1897-1986.
  - Sullivan, Timmermann & White 1999: the best rule did not persist after 1986.
  - Bajgrowicz & Scaillet 2012: even low costs erase the performance.
  - Hudson & Urquhart 2021: about 15,000 rules, in-sample predictability in crypto, none out of sample for BTC.
- **Levels and stops.**
  - Osler 2000/2003/2005: reversals at take-profit clusters; price *accelerates* through stop-loss clusters (cascades).
  - Chung & Bellotti 2021 (arXiv, not peer reviewed): support and resistance levels reverse trends above chance, more so with more bounces and less as levels age.
- **Volume.** Campbell, Grossman & Wang 1993; Llorente, Michaely, Saar & Wang 2002; Bianchi, Babiak & Dickerson 2022 (crypto); Balcilar et al. 2017 (BTC). Together they say the sign of a volume signal depends on liquidity, on why people trade and on the market state.
- **Practitioner benchmark** (Bulkowski website, US stocks, not peer reviewed; to be checked against batch 8):
  - rectangle volume trends down in at least 71% of cases, and rectangles with *rising* volume do better;
  - adding the full pattern height works poorly as a target;
  - about 64% of upward rectangle breakouts throw back.
  - This conflicts with the book on two points: falling volume as a sign of accumulation, and the full 1:1 target.

### 4.4 Single-venue crypto volume: verdict

Binance futures volume is internally consistent and leads much of price discovery (TRIAGE T010). Ratios within one symbol on one venue are therefore usable. Five limits apply:

1. **Binance's share drifts.** Its share of crypto derivatives volume changes over time and between trackers: 64.0% in March 2023 (CCData), 29.3% for 2025 (CoinGlass), about 37.6% in mid-2025 (secondary report). This contaminates multi-week trends such as Phase B "drying volume".
2. **Inflated volume.** Wash trading is large on unregulated spot venues (Cong et al. 2023: above 70% on average); evidence specific to Binance futures is UNVERIFIED. Uniform inflation cancels in ratios; inflation that changes over time does not.
3. **Forced flow.** Perpetual "climaxes" are often forced liquidations, or exchange stress as on 2025-10-10, not professional absorption.
4. **No observable "transfer of holdings".** Wyckoff's idea has no direct futures counterpart; the change in open interest is ambiguous about who holds.
5. **Venue-specific flow.** The venue-specific part of signed flow mostly explains price gaps between venues, not returns (Makarov & Schoar 2020).

**Verdict.** Volume is a relative, within-symbol, seasonally normalised feature only, and never absolute evidence of "smart money". Every volume condition must beat its price-only twin and a shuffled-volume placebo, or it is removed (WYK-G03, VP-1).

### 4.5 This writer's re-checks

- **Identity (p.1-3).** Title, author Rubén Villahermosa Chaves, "© Rubén Villahermosa, 2019, Independently published". Confirmed.
- **AAPL P&F example (p.57), rendered at 400 dpi.** The chart header reads AAPL, 16-Aug-2018, close 213.32, StockCharts, traditional scaling, reversal 3.
  - Its computed targets, "30 × 3 = 90" giving 192 (from the LPS at 102) and 177 (from the lows at 87), lie *below* the price shown.
  - So the only worked example was made after both targets had been reached: pure hindsight.
  - The ×3 is the 3-box reversal, while the text (p.58) says to multiply by the box value.
- **Test candle (p.132-133).** "Volume lower than that of the two previous" candles: a down bar in a context of strength (No Supply), a narrow up bar in a context of weakness (No Demand). The secondary test and the generic test are the same action (p.133). Confirmed.
- **Spring types (p.145-147).** #1 is heavy supply with a deep break (Terminal Shakeout when the volume is high) and needs strong demand and a test. #2 is a moderate break that needs tests. #3 is a slight break with falling volume and narrowing ranges, on which longs may be taken directly. Confirmed.
- **Summary table of opportunities (p.207).** Matches B7P3-22.
- **Significant bar and reversal of movement (p.208-212).**
  - The significant bar's four conditions are confirmed: a wider range, higher volume, a close in the half of the range pointing the way of the move, and a close beyond a previous level.
  - So is the two-bar composite.
  - For the reversal of movement, the text asks for a significant bar of opposite intent, while the bullets ask only for a close beyond the anchor bar. F05 keeps both versions.
- **Risk figure.** The 0.5% risk per trade quoted by the rule writer is the Phase 4 plan's *proposed paper value* (`max_risk_per_trade_fraction` 0.005, `.cache/p4-design/PLAN.md:1262`). The user supplies the real numbers before PAPER-to-SHADOW, with no default for LIVE (`docs/spec/user-decisions.md:23`). WYK-G04 is worded accordingly.

---

## 5. Item table (all 198 items)

"Skeptic's warning" is the main reason not to over-trust an item; a dash means none beyond the rule's own warnings. LAB stands for STRATEGY-LAB CANDIDATE, KO for KNOWLEDGE ONLY and AP for ALREADY PLANNED.

### 5.1 Part 1 (73 items, p.1-90)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| WMD1-META-01 | Identity, edition and translation errors (p.1-8, 25-31, 58, 62, 65, 79) | KO | Card (glossary) | Use the glossary in section 4.1 when reading any rule | Identity only; not evidence |
| WMD1-CLAIM-01 | Biography, high returns, "a century of use has proven it" (p.9-10, 36) | REJECT | None; the card warns | Never cite the method's age or popularity as evidence | No records; survivorship |
| WMD1-PRIN-01 | Price moves in nested waves; compare waves (p.12-13) | ADOPT | WYK-F01 (Phase 10 shared swing primitive) | ATR zigzag; a swing is usable from its confirmation bar | Confirmation lags; a confirmed swing is never revised |
| WMD1-PRIN-02 | Price cycle: accumulation, markup, distribution, markdown, re-accumulation, redistribution (p.14-15) | KO | Card | The cycle stage shown to the brains comes only from the S12 state | Narrative |
| WMD1-RULE-01 | Never trade against the cycle stage; "neutral" when no campaign is visible (p.15-16) | LAB | WYK-G01 | Direction mask plus latch; neutral means NO_TRADE for Wyckoff plans | Measure the opportunity cost; it never loosens a limit |
| WMD1-RULE-02 | Every timeframe can be at a different stage (p.16) | LAB | WYK-S12, G01 | One machine per (symbol, timeframe) | Build 15m-1d bars from 1m klines, not new streams |
| WMD1-PSY-01 | Greed, fear, impartiality, capital first (p.16, 19, 28-29) | KO | Background, no card | The Risk Engine already protects capital | "Ignore news" does not switch off T008 |
| WMD1-IND-01 | Trend by swing structure; three nested degrees (p.17-18) | AP | T016 regime engine | Add the F01 swing-structure label as one regime input | — |
| WMD1-SIG-01 | Pivots at support or resistance are the trade locations (p.17) | KO | Background, no card | A location only; triggers come from events | No evidence |
| WMD1-RISK-01 | Choose the horizon in advance; one side only for most traders (p.18-19) | AP | Phase 4 account-mode check (hedge mode refused) | One side per symbol (G04) | — |
| WMD1-IND-02 | Strength judged only against earlier swings (p.20) | ADOPT | F01 strength score | Context only after the F01 information test passes | Never raises size |
| WMD1-IND-03 | Speed (angle) of a swing (p.21) | ADOPT | F01 Spd | As above | No thresholds in the book |
| WMD1-IND-04 | Projection of impulses; shortening of thrust (p.22-23) | ADOPT | F01 L, D and SOT flag | As above | As above |
| WMD1-IND-05 | Depth of pullbacks (p.23-24) | ADOPT | F01 P and G | As above | As above |
| WMD1-IND-06 | Lines: a touch is an alert, more touches mean a more valid line (p.24) | KO | Enforced by F07 being a feature only | A touch or break is never a trigger | — |
| WMD1-IND-07 | Horizontal support, resistance and polarity (p.25) | LAB | F07 polarity levels (Tier 3) | Retest hold rate of broken levels against random levels; touch count and level age as covariates | Price often accelerates through stop clusters (Osler 2003) |
| WMD1-IND-08 | Demand and supply lines; a break proves nothing alone (p.26-27) | LAB | F07 | Lines through the last two confirmed swings only | "Keep redrawing the line" is refitting with hindsight |
| WMD1-RISK-02 | Hold or add while the trend stays inside its lines (p.26) | LAB | E05 adding clause (T162c rules) | Winners only, stops at breakeven or better, the Risk Engine re-approves | Adding to a loser is forbidden (M§26) |
| WMD1-IND-09 | Channels; overbought and oversold lines predict corrections (p.27-29) | LAB | F07 OB/OS flag | Test P(correction ≥ 1 ATR) against random bars | Untested |
| WMD1-IND-10 | Inverted lines for fast early trends (p.29-30) | LAB | F07 | Feature screen, low priority | — |
| WMD1-SIG-02 | Converging lines (wedge) as exhaustion (p.31-32) | LAB | F07 wedge flag | Test against the next swing's reversal | — |
| WMD1-PRIN-03 | Ranges build the cause and give the best reward-to-risk (p.33-34) | KO | Background, no card | — | Not quantified |
| WMD1-RULE-04 | Classify every range; ignore random ranges (p.34, 56) | LAB | S07, G01 | RANGE_UNDETERMINED means NO_TRADE for Wyckoff plans | Never force a schematic onto a range |
| WMD1-RULE-05 | Range bounds; a breakout needs an imbalance (p.34-35) | LAB | S01, S10 | Event-anchored bounds; acceptance checklist | Breakouts alone lose after costs |
| WMD1-PRIN-04 | Cause and effect: a longer range gives a bigger move (p.34, 54-55, 73, 81) | LAB | X04 hypothesis | Rank correlation controlled for range height in ATR | Range duration depends on the outcome and is cut off by early breaks |
| WMD1-SIG-03 | Climactic V-turns with no range (p.56) | LAB | S12 V_REVERSAL state (NO_TRADE) | Measure how often V-turns occur | Liquidation cascades may make them common in crypto |
| WMD1-METH-01 | Schematics are ideals; events and phases are the fixed elements (p.37, 89) | LAB | S12 design | Optional events; structure #2 path | — |
| WMD1-DEF-01 | Creek and ICE (p.38, 42) | LAB | S01 creek_mode | MAX_AB and AR_ONLY variants | The book contradicts itself (p.38 against p.187) |
| WMD1-DEF-02 | Two changes of character per structure (p.38, 42) | LAB | S04/S05 (CHoCH-1), S10 (CHoCH-2) | — | — |
| WMD1-EVT-PS | Preliminary support or supply (p.38, 43, 90) | LAB | S02 | Candidate list; the final label is written at the ST | A hindsight PS label is look-ahead |
| WMD1-EVT-SC | Selling or buying climax (p.39, 43, 69, 90) | LAB | S03 | Forms a, b, c and x | Perpetual climaxes are often forced flow |
| WMD1-EVT-AR | Automatic rally or reaction (p.39, 43, 58) | LAB | S04 | — | The end rule is ours |
| WMD1-EVT-ST | Secondary test (p.39, 43) | LAB | S05 | — | — |
| WMD1-EVT-UA | Phase B upthrust action or upthrust (p.39, 43) | LAB | S06 ST_B_HIGH | Neutral label; no trade | — |
| WMD1-EVT-STSOW | ST as SOW, minor SOW (p.39, 43, 72) | LAB | S06 ST_B_LOW | Lowers the spring reference | — |
| WMD1-EVT-SPRING | Spring, shakeout, UTAD (p.39, 43, 74-75, 82-83) | LAB | S08 | Candidate only; fade against follow (T029) | Stop runs often accelerate; detect only, never create |
| WMD1-EVT-TEST | Test of the spring or UTAD (p.39, 43, 75, 83) | LAB | S09 through F06 | — | — |
| WMD1-EVT-TSO | Terminal shakeout (p.39) | LAB | S08 type 1 | A test is mandatory | — |
| WMD1-EVT-SOS | SOS/JAC and MSOW (p.39-40, 43) | LAB | S10 | — | — |
| WMD1-EVT-LPS | LPS and LPSY (p.39-40, 44, 57-58) | LAB | S11 | The Phase C LPS is labelled only at the JAC | — |
| WMD1-EVT-BUEC | BU or BUEC (p.40-41, 44-45) | LAB | S11, E04 | — | — |
| WMD1-PHASES | Phases A-E and their transitions (p.38-40, 42-44) | LAB | S12 | Transitions with failure and back edges | — |
| WMD1-PAT-ACC1 | Accumulation #1 with a spring (p.38-40) | LAB | S12 path | — | Idealised drawing |
| WMD1-PAT-ACC2 | Accumulation #2 without a spring; BUEC is the only entry (p.40-41) | LAB | S12 structure #2 path; E04 only | — | — |
| WMD1-PAT-DIS1 | Distribution #1 with a UTAD (p.42-44) | LAB | S12 mirror | — | Idealised drawing |
| WMD1-PAT-DIS2 | Distribution #2 without a UTAD; LPSY retest is the only entry (p.44-45) | LAB | S12; E04 short | — | — |
| WMD1-SD-01 | Supply and demand as passive orders; aggressive orders move price (p.47-49) | KO | Card | Background for reading taker flow | — |
| WMD1-SD-02 | Price moves need initiative or stop-loss fills (p.50-51) | AP | T036/T058 taker-buy volume; T011 forceOrder | Use those features | forceOrder is a size-biased sample |
| WMD1-SD-03 | Lack of interest from an order-book imbalance (p.51-52) | AP | T005 | Context only, after spoof filtering | Resting orders can be cancelled and spoofed |
| WMD1-SD-04 | The origin of an order does not matter (p.53) | KO | Merged into the WMD1-SD-01 card | — | — |
| WMD1-PF-01 | P&F mechanics (p.56-57) | LAB | X03 construction | — | The author calls counts useless (p.59, 221) |
| WMD1-PF-02 | P&F count endpoints and targets; AAPL example (p.57-59) | LAB | X03 (lowest priority) | Pre-register one variant; placebo targets | The AAPL chart (16-Aug-2018, close 213.32) is already above both targets: hindsight |
| WMD1-PF-03 | Range height, Fibonacci, Elliott and harmonic targets; "met with high probability" because of algorithms (p.59) | REJECT | None; the range projection is tested through W7P2-35 / X02(b) | — | The self-fulfilment claim has no data |
| WMD1-PRIN-05 | Keep looking for new structures (p.60) | KO | Background, no card | S12 scans every symbol | — |
| WMD1-ER-01 | Effort (volume) against result (price) (p.61) | AP | T058 (F02) | Relative, within-symbol volume | Single venue |
| WMD1-ER-02 | Harmony means continuation, divergence means reversal, result proportional to effort (p.62) | KO | Card; its testable form is F02/T058 | The brains must not reason from it as established | The sign depends on liquidity and on why people trade |
| WMD1-ER-03 | Effort/result table at five scales (p.63) | AP | F02, F03, S10 | — | Thresholds not quantified |
| WMD1-ER-04 | Single candle and following bars (p.64-65) | AP | F02 resolution timestamp | The label is usable only from its resolution bar | — |
| WMD1-ER-05 | Effort/result across whole movements (p.66) | ADOPT | F03 | — | Context only after its test |
| WMD1-ER-06 | Weis waves (p.66-68) | ADOPT | F03 | — | ATR reversal instead of Weis's fixed reversal |
| WMD1-ER-07 | Effort/result at key levels (p.68-69) | LAB | S10 acceptance | — | Volume alone never validates a break |
| WMD1-ER-08 | Climax volume and lack of interest at extremes (p.69-70) | LAB | S03, F06 | — | — |
| WMD1-ACC-01 | Accumulation: holdings move from weak to strong hands (p.72-73) | KO | Rationale for S07/S08, no card | — | Intent cannot be verified |
| WMD1-ACC-02 | Accumulation manoeuvres and trap anatomy (p.74-75) | KO | Card | Do not short a fresh break of support inside a suspected accumulation before acceptance | Detect, never imitate |
| WMD1-ACC-CHAR | Five characteristics of accumulation (p.76) | LAB | S07 features | — | Bulkowski: rectangle volume falls in at least 71% of cases anyway |
| WMD1-REACC-01 | Re-accumulation (p.77-79, 58) | LAB | S13 | — | — |
| WMD1-RISK-03 | Re-accumulation against distribution is the hardest call (p.79, 87) | LAB | S07, G01 | No directional plan until Phase C/D evidence | — |
| WMD1-DIS-01 | Distribution process and manoeuvres (p.80-83) | KO | Merged into the WMD1-ACC-02 card | — | "Media help" is unsupported |
| WMD1-DIS-02 | Testing the path of least resistance (p.83) | KO | Formalised in S09, no card | — | — |
| WMD1-DIS-CHAR | Five characteristics of distribution (p.84-85) | LAB | S07 features | — | — |
| WMD1-REDIS-01 | Redistribution (p.86-88, 58) | LAB | S13 | — | — |
| WMD1-BOT-01 | The reader's draft state machine (p.38-45, 62-70) | LAB | Superseded by S12 | Use S12 | — |
| WMD1-BOT-02 | Binance volume caveats (p.47-53, 61-70) | ADOPT | G03 gate | — | — |

### 5.2 Part 2 (76 items, p.90-180)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| W7P2-01 | Seven functional events (p.90-92) | LAB | S12 core | One mirror parameter for accumulation and distribution | Definitions only |
| W7P2-02 | PS/PSY definition (p.93) | LAB | S02 | Never a trigger | — |
| W7P2-03 | Three chart forms of a stop and of a climax (p.94-95, 103) | LAB | S02, S03 forms a/b/c | Thresholds fitted in the Lab | Idealised drawings |
| W7P2-04 | Williams: a wide trend bar on peak volume after a long move reveals the other side (p.94) | KO | Card; tested inside S03 | Never act on this reading alone | Appeal to authority; a perpetual liquidation bar looks the same |
| W7P2-05 | Who supplies liquidity at stops, climaxes and shakes (p.95-96, 104, 139-140) | AP | T031 (no stops at obvious levels); S10/S11 confirmation | Card: our own breakout entries and obvious stops are that liquidity | — |
| W7P2-06 | After a PS: stop trend-following, take profit (p.97) | LAB | G02 | Measure the value of the block and of PROTECT separately | — |
| W7P2-07 | Potential PS; confirmed only after Phase A (p.98-100) | LAB | S02 | Checked by the truncation test | Look-ahead hazard |
| W7P2-08 | V-shaped reversal without a range (p.93, 99) | LAB | S12 V_REVERSAL | NO_TRADE for the Wyckoff module | — |
| W7P2-09 | A climax needs a reaction and a test; the PS is optional (p.101) | LAB | S03, then S04, then S05 | — | — |
| W7P2-10 | After a climax: a reaction means a range; sideways drift means continuation (p.102) | LAB | S04 invalidation | — | — |
| W7P2-11 | ST volume much lower than the climax (p.102) | LAB | S05 condition 2 | — | Almost automatic after a forced-flow climax; split results |
| W7P2-12 | The climax is not necessarily the range extreme (p.102) | LAB | S01/S06 outer bounds | A penetration is not an invalidation; acceptance is | — |
| W7P2-13 | The climax label is retroactive (p.103) | LAB | S03 candidate, confirmed at the ST | — | — |
| W7P2-14 | Do not enter at the climax; at most scalp to the AR (p.105, 116) | LAB | S03 default; E07(a) off, studied with T056 | — | The worst fills happen there |
| W7P2-15 | Selling climax (p.106-107) | LAB | S03 | — | Check for liquidation cascades |
| W7P2-16 | Selling exhaustion, the author's own proposal (p.107-108) | LAB | S03 form x | Tested separately | Not classical Wyckoff or VSA |
| W7P2-17 | Buying climax as a trap (p.109-110) | LAB | S03 mirror | — | — |
| W7P2-18 | Buying exhaustion (p.110-111) | LAB | S03 form x mirror | — | — |
| W7P2-19 | AR as the first change of character (p.112) | LAB | S04 | — | — |
| W7P2-20 | AR strength against recent swings; the 100-versus-50 example (p.113) | LAB | S04 AR_strength | A quality score, not a gate | A hypothetical example |
| W7P2-21 | A weak AR warns of the opposite reading (p.113-114) | LAB | S04 WEAK_AR, input to S07 | — | A hypothesis |
| W7P2-22 | AR anatomy; no mechanical end rule (p.114) | LAB | S04 condition 2 (ours) | — | The end rule is ours |
| W7P2-23 | The AR sets the opposite bound (p.115) | LAB | S01 inner bounds | — | — |
| W7P2-24 | Trade the AR-to-ST swing on a lower timeframe (p.116) | LAB | E07(b), S13(c), Tier 3 | — | Small sample |
| W7P2-25 | Why the AR happens (p.117-120) | KO | Background, no card | — | — |
| W7P2-26 | The ST ends Phase A (p.121-122) | LAB | S05, S12 | — | — |
| W7P2-27 | Phase B: fade the range edges (p.122) | LAB | E06, off by default | Must beat T069 and the plain box fade | The book contradicts itself (p.198) |
| W7P2-28 | ST quality and location (p.123-124) | LAB | S05 st_pos; u_st ablation | — | Classic and Villahermosa readings differ |
| W7P2-29 | Phase B labels are provisional (p.125, 128) | LAB | S06 neutral labels | — | Never rename past events inside entry features |
| W7P2-30 | UA/UT and minor SOS at the top of the range (p.126-127) | LAB | S06 | — | — |
| W7P2-31 | ST as SOW, minor SOW at the bottom (p.127-128) | LAB | S06 | — | — |
| W7P2-32 | Generic test: low volume when price returns to a former high-volume area (p.129) | LAB | F06 leg validity | — | — |
| W7P2-33 | Test candle: volume below the two previous candles (p.132-133) | LAB | F06 grammar primitive | Gated by location | The volume part alone passes on about one bar in three |
| W7P2-34 | Test after the shake: best reward-to-risk, stop at the extreme, TP1 at the Creek (p.130) | LAB | E02 | — | — |
| W7P2-35 | Test after the break: stop at mid-range, 1:1 projection (p.130-131) | LAB | E04, X02(b) | Scaled-target variants | Bulkowski: the full height works poorly |
| W7P2-36 | Phase E trend test; skip once targets are met (p.131) | LAB | E05 | — | The skip depends on an untested target |
| W7P2-37 | The ST and the generic test are one action (p.133) | LAB | F06 | Location names the event | — |
| W7P2-38 | A shake needs a stopped trend and a built cause (p.134) | LAB | S08, enabled only in B_MATURE | — | — |
| W7P2-39 | A shake is a false break of a liquidity area (p.135-136) | LAB | S08 features | Detect only | — |
| W7P2-40 | "Every significant trend is preceded by a shake" (p.136) | REJECT | None; the base rate is measured in S08 | Never assume a shake | No sample; selection bias |
| W7P2-41 | Spring forms: hammer, two or more candles, minor structure; faster recovery is stronger (p.137-139) | LAB | S08 K scoring; slow springs go to S13 | — | — |
| W7P2-42 | Shakes show high volume because of breakout robots (p.139-140) | LAB | S10 requires acceptance | — | — |
| W7P2-43 | Shake or genuine break: the Phase B test type and re-entry (p.141-142) | LAB | S06 bias_c, S08 | — | — |
| W7P2-44 | A spring is named only if it causes the breakout (p.142) | LAB | S08 SPRING_CANDIDATE | Backtests use candidates only | Look-ahead |
| W7P2-45 | Origin of the term (Evans) (p.143) | KO | Background, no card | — | — |
| W7P2-46 | Holding a long through a support break (p.144) | LAB | S08 invalidation; the hard stop stays | Never widen a stop | — |
| W7P2-47 | Spring #1 / Terminal Shakeout (p.145) | LAB | S08 type 1 | A test is mandatory | — |
| W7P2-48 | Spring #2 (p.146) | LAB | S08 type 2 | Wait for a valid test | — |
| W7P2-49 | Spring #3: buy directly (p.147) | LAB | S08 type 3, feeding E01 | — | Rare, so the sample will be small |
| W7P2-50 | Ordinary shakeout inside an uptrend (p.148) | LAB | E05 trigger (b) | — | — |
| W7P2-51 | Requirements of the spring test (p.149) | LAB | S09, E02 | — | — |
| W7P2-52 | UTAD (p.150) | LAB | S08 mirror | — | — |
| W7P2-53 | Minor UTAD and minor spring (p.151) | LAB | S08 minor form; E03(b) | — | — |
| W7P2-54 | UTAD test; doubt the shake if the test is not weaker (p.152) | LAB | S09 mirror; E02 short | — | — |
| W7P2-55 | Terminal and ordinary upthrusts (p.153) | LAB | S08, E05 | — | — |
| W7P2-56 | The breakout itself is not a trade (p.154, 160) | LAB | S10 arms S11 | — | — |
| W7P2-57 | Second change of character (p.155-156) | LAB | S10 impulse quality | — | — |
| W7P2-58 | A breakout without volume can be valid (p.156-157) | LAB | S10 LOWVOL_BREAK variant | — | VSA disagrees |
| W7P2-59 | Checklist for a genuine breakout (p.157-159) | LAB | S10 acceptance | — | Our parameters |
| W7P2-60 | SOS/JAC conditions and invalidation (p.161-162) | LAB | S10 | — | — |
| W7P2-61 | Minor SOS (p.162) | LAB | S06/S10 | — | — |
| W7P2-62 | SOS bar as a trigger (p.162, 171) | LAB | F04 | — | 24/7 perpetuals have no gaps |
| W7P2-63 | MSOW and minor SOW (p.164-165) | LAB | S10 mirror | — | — |
| W7P2-64 | SOW bar as a short trigger (p.166) | LAB | F04 | — | — |
| W7P2-65 | Confirmation event: LPS/BUEC and LPSY/FTI (p.167-168) | LAB | S11 | — | — |
| W7P2-66 | Impulses against corrections in range and volume (p.169) | ADOPT | F03 | — | Context only after its test |
| W7P2-67 | A high-volume pullback cancels the break (p.169-170) | LAB | S11 cancel condition | Report the outcomes of cancelled candidates | Untested |
| W7P2-68 | Entry at the confirmation: order types and stops (p.170-171) | LAB | E04; Phase 5 algoOrder | — | — |
| W7P2-69 | Quantify the entry trigger (p.171-173) | AP | LR 6.1 plan grammar; T036; F08/T083 | — | — |
| W7P2-70 | Backtest caveats: data, costs, slippage, over-fitting (p.173) | AP | Phase 12 cost model (CM-1) | — | — |
| W7P2-71 | LPS types and entry (p.173-175) | LAB | S11, E03, E04 | Never chase the SOS run | — |
| W7P2-72 | LPSY types and entry (p.176-177) | LAB | S11, E04 short | A high-volume rally means hold off | — |
| W7P2-73 | Phases A-E and their "higher probability" (p.178-179) | KO | Card; the definitions reach S12 through other items | Do not weight Wyckoff plans more because of it | The claim has no support |
| W7P2-74 | Phase A (p.180) | LAB | S12 states A1/A2 | — | — |
| W7P2-75 | Reader's note: no thresholds, retroactive labels (p.90-180) | AP | VP-1 truncation test; G03 | — | — |
| W7P2-76 | Uncertainty; only probabilities (p.149, 160) | AP | Phase 4 sizing (T009, M§44) | — | — |

### 5.3 Part 3 (49 items, p.180-248)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| B7P3-01 | Identity and scope of part 3 (p.180-248) | KO | Merged into the WMD1-META-01 card | — | — |
| B7P3-02 | Phase A event order (p.180-181, 187) | LAB | S12 A1/A2 | — | — |
| B7P3-03 | A climax without climactic volume (p.181, 229, 231, 237) | LAB | S03 form x | — | — |
| B7P3-04 | Phase B builds the cause; duration guideline (p.182-183) | LAB | S06 maturity; X04 urgency flag | — | B's length against C is known only after C |
| B7P3-05 | Phase C; high participation means a longer B or continuation (p.184-185) | LAB | S08, S09 | — | — |
| B7P3-06 | Phase D; three possible outcomes at the Creek (p.186-187, 238) | LAB | S10 | — | — |
| B7P3-07 | Breakout confirmation (p.188, 232, 236, 238, 240) | LAB | S10, S11 | — | — |
| B7P3-08 | Phase E; trade only the confirmed side (p.189-190) | LAB | S12 E state; G01 latch | — | — |
| B7P3-09 | Phase boundaries and retroactive labels (p.180-190, 195, 201, 235-236) | LAB | Card; S12 transitions; VP-1 truncation test | — | — |
| B7P3-10 | Context, then structure, then trading area (p.191, 242) | KO | Card (plan template) | Plans state context, structure and location, in that order | — |
| B7P3-11 | Trade with the larger structure (p.192-193) | LAB | G01 | — | — |
| B7P3-12 | Structures are still valid; V-turns are not the norm (p.194) | REJECT | None; S12 measures how often V-turns occur | — | Asserted only |
| B7P3-13 | Liquidity zones as magnets (p.196-197) | LAB | X02(c); T020 | — | Intent cannot be verified |
| B7P3-14 | Only three trade locations (p.198) | LAB | E01-E05; E06 off | — | — |
| B7P3-15 | Entry into a low-volume shake (p.199-200, 207, 217) | LAB | E01 | — | — |
| B7P3-16 | Entry into the shake test (p.200, 207, 217-218) | LAB | E02 | — | — |
| B7P3-17 | Phase C LPS entry without a shake (p.201, 207) | REJECT | None; E04 covers the form after the break | — | Known only after the break: look-ahead |
| B7P3-18 | Phase D entries inside the range (p.201-203, 207, 218-219) | LAB | E03 | — | — |
| B7P3-19 | Break-test entry, BUEC or FTI (p.203-204, 207, 215, 220) | LAB | E04 | — | — |
| B7P3-20 | Phase E entries (p.204-207) | LAB | E05 | — | — |
| B7P3-21 | Ordinary shakeout or upthrust (p.206-207) | LAB | E05 trigger (b) | — | — |
| B7P3-22 | Summary table of opportunities (p.207) | LAB | plan_type enum limited to E01-E05 | — | — |
| B7P3-23 | Significant bar: four conditions plus the two-bar composite (p.208-210) | LAB | F04 | — | — |
| B7P3-24 | Reversal of movement (p.210-212) | LAB | F05 strict and loose | — | Text and bullets disagree |
| B7P3-25 | Send entry, stop-loss and take-profit together (p.212-213) | AP | M§24, Phase 5 | — | Binance needs separate orders; conditional types go through algoOrder |
| B7P3-26 | Fixed-fraction sizing, at most 1% (p.214) | AP | Phase 4 (RK-L01; paper proposal 0.005) | — | — |
| B7P3-27 | Entry order types; backtest each (p.215-216) | LAB | CM-1 fill variants | — | — |
| B7P3-28 | Stop where the scenario fails: the stop table (p.216-220, 226) | AP | X01, M§24 | The buffer comes from the Lab | — |
| B7P3-29 | Trailing stops: the author avoids them (p.220-221) | AP | T006 | — | — |
| B7P3-30 | The author dropped P&F targets (p.221) | KO | In the X03 card warnings | — | — |
| B7P3-31 | Take profit on a climactic bar (p.222) | LAB | X02(d) | — | — |
| B7P3-32 | Take profit when an opposite Phase A appears (p.223) | LAB | X02(e) | — | — |
| B7P3-33 | Take profit at liquidity zones (p.224-225) | LAB | X02(c) | — | — |
| B7P3-34 | Volume profile and VWAP levels (p.225-226, 232-238) | AP | T083 (F08) | — | The magnet claim is untested |
| B7P3-35 | Confluence entry: LPSY plus a SOW bar rejecting VPOC or VWAP (p.226) | LAB | E04 confluence filter | A separate trial | — |
| B7P3-36 | Structures are references; volume must come from a centralised market (p.227-228) | KO | Case-study card; G03 | — | The BTC case breaks this rule |
| B7P3-37 | Case: S&P 500 weekly re-accumulation (p.229-230) | KO | Case-study card | Illustration only | Never evidence |
| B7P3-38 | Case: GBP/USD 8h (p.231-232) | KO | Case-study card | Illustration only | News gaps do not exist on 24/7 perpetuals |
| B7P3-39 | Case: EUR/USD distribution without a shake (p.233-234) | KO | Case-study card; illustrates S13(d) | Illustration only | Never evidence |
| B7P3-40 | Case: BTCUSDT accumulation (p.235-236) | KO | Card | Illustrates why S08 uses candidates | Single venue; spring against ST-as-SOW needed hindsight |
| B7P3-41 | Case: Inditex 2h distribution (p.237-238) | KO | Case-study card | Illustration only | Never evidence |
| B7P3-42 | Case: Google full cycle (p.239-240) | KO | Case-study card | Its "two refused re-entries" is an S10 variant | Never evidence |
| B7P3-43 | Case: AUD/USD 15m; fractality; sloped structure (p.241-242) | KO | Case-study card | Illustration only | Never evidence |
| B7P3-44 | Volume footprints across the cases (p.229-242) | LAB | S07 features, F03 | Always read with state and location | Falling volume is read both ways |
| B7P3-45 | Weis waves to read a change of character (p.232-238) | ADOPT | F03 dominance flip | — | — |
| B7P3-46 | Sloped ranges (p.241-242) | LAB | S01 CHANNEL variant | — | One case |
| B7P3-47 | The bias lasts until an opposite Phase A appears (p.193, 206-207, 236) | LAB | G01 latch | — | — |
| B7P3-48 | Function over labels, yet quantify (p.185-242) | KO | Merged into the B7P3-10 card | — | — |
| B7P3-49 | No quantified evidence or thresholds in part 3 (p.180-242) | KO | Card (evidence grade) | — | — |

### 5.4 Formal rules (36)

| Rule | Name | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| WYK-F01 | Swing segmentation (ATR zigzag) and wave comparisons | ADOPT | Phase 10 shared primitive; Phase 12 truncation test | Swings usable from their confirmation bar; k_zz frozen per timeframe before any entry rule is fitted | The strength score and SOT are not signals until their test passes |
| WYK-F02 | Relative volume, spread and close location; bar-level effort/result | AP | T058/T036 module (Phase 10) | Seasonal normalisation fixed on 1h and below; market-relative normaliser added | The sign is estimated, not assumed; the same bars also come before breakouts |
| WYK-F03 | Wave volume (Weis), absorption, dominance flip | ADOPT | T058 module extension (Phase 10) | Confirmed waves only | Must beat the price-only wave features and a shuffled-volume placebo |
| WYK-F04 | Significant bar (SOS/SOW bar) | LAB | Phase 15 grammar primitive | A trigger only inside operative zones | Fills on wide bars are expensive; VSA and momentum twins required |
| WYK-F05 | Reversal of movement | LAB | Phase 15 grammar primitive | Strict and loose versions | Must beat random closes and not just copy the zigzag |
| WYK-F06 | Test bar (No Supply / No Demand) | LAB | Phase 15 grammar primitive | Gated by location | The volume part alone passes on about a third of bars |
| WYK-F07 | Lines, channels, polarity levels | LAB | Phase 15 Tier 3 screen | Drop components with no OOS information | Subjective; stop runs accelerate through levels |
| WYK-F08 | Volume profile and VWAP levels | AP | T083 (Phase 10) | Built from 1m klines now, aggTrade later | The magnet claim is untested |
| WYK-S01 | Range detection (event-anchored; fallback box) | LAB | Phase 15; fallback box as Phase 10 context | FLAT/CHANNEL and MAX_AB/AR_ONLY variants | Synthetic-null and bar-alignment tests |
| WYK-S02 | Preliminary stop candidates | LAB | Phase 15 | Final label only at the ST | — |
| WYK-S03 | Climax candidate | LAB | Phase 15 Tier 1 (FORCED_CLIMAX Tier 2) | Four forms tested separately | Liquidation cascades; multiple testing |
| WYK-S04 | Automatic rally or reaction | LAB | Phase 15 | — | The end rule is ours |
| WYK-S05 | Secondary test; Phase A ends | LAB | Phase 15 | u_st ablation | Split results by FORCED_CLIMAX |
| WYK-S06 | Phase B events and maturity | LAB | Phase 15 | Neutral labels | Counts against the trial budget |
| WYK-S07 | Range character score | LAB | Phase 15 | Filter only; purged and embargoed CV | Falling volume may not mean accumulation |
| WYK-S08 | Spring and UTAD candidate | LAB | Phase 15 Tier 1 | Fade against follow (T029) | 9+ thresholds; stop runs accelerate |
| WYK-S09 | Test of the spring or UTAD | LAB | Phase 15 | — | Low test volume is automatic after forced flow |
| WYK-S10 | SOS/JAC and MSOW; acceptance | LAB | Phase 15 | Donchian (T162) baseline is mandatory | Breakouts alone lose after costs |
| WYK-S11 | Confirmation (BUEC/LPS, FTI/LPSY) | LAB | Phase 15 | Report runaways and cancelled candidates | About a third of breakouts never throw back |
| WYK-S12 | Phase state machine A-E | LAB | Phase 12 engine; Phase 15; PAPER shadow | Defaults first; leakage and funnel tests | No systematic validation exists |
| WYK-S13 | Re-accumulation, redistribution, nesting | LAB | Phase 15 Tier 3 | The parent structure wins | Searching child timeframes multiplies trials |
| WYK-E01 | Type-3 spring / no-volume upthrust | LAB | Phase 15, then PAPER | Priority 4 | Small sample |
| WYK-E02 | Spring test / UTAD test | LAB | Phase 15, then PAPER | Priority 3 | Stop and trigger variants count as trials |
| WYK-E03 | Phase D entries inside the range | LAB | Phase 15 | Priority 6 | Overlaps E04 |
| WYK-E04 | Break test BUEC/LPS, FTI/LPSY | LAB | Phase 15, then PAPER | Priority 2 (first entry) | The full 1:1 target is probably too far |
| WYK-E05 | Phase E continuation | LAB | Phase 15 | Priority 5 | The skip rule depends on an untested target |
| WYK-E06 | Phase B edge fade (off) | LAB | Phase 15 Tier 3 | Off by default | Contradicts the book |
| WYK-E07 | Climax scalp and AR-to-ST trade (off) | LAB | Phase 15 Tier 3, with T056 | Off by default | Worst fills; expect INCONCLUSIVE |
| WYK-X01 | Stop placement and protective orders | AP | Phase 5 (M§24, T031); Phase 15 buffer | Plan template | Stops never widen |
| WYK-X02 | Exit hierarchy | LAB | Phase 11/15 | Entries held fixed while exits are compared | Funding matters on long holds |
| WYK-X03 | P&F count targets (test only) | LAB | Phase 15, lowest priority | One pre-registered variant plus placebo | No accuracy test exists; the author rejects it |
| WYK-X04 | Cause-and-effect hypothesis | LAB | Phase 15 research | Rank correlation with controls | Duration depends on the outcome and is cut off by early breaks |
| WYK-G01 | Context gate and bias latch | LAB | Phase 15 | Ablation | Opportunity cost |
| WYK-G02 | PS/climax warning gate | LAB | Phase 15 | Measure the value of the block and of PROTECT | Never blocks a reduce or close |
| WYK-G03 | Volume-data validity gate | ADOPT | Phase 3 data labels; Phase 10 gating | Plus listing/delisting windows and a market-relative normaliser | Venue-share drift |
| WYK-G04 | Position handling for Wyckoff plans | AP | Phase 4/5 | Plan schema carries entry, stop, target and expected hold | Costs count before the reward-to-risk floor |

---

## 6. The exact rule set for the Strategy Lab

Every number below is ours unless a book page is given. Each rule lists a default and a search range. Defaults come first (section 6.10).

### 6.0 Conventions (apply to every rule)

**Bars and timeframes**
- **Closed bars only.** Every rule reads only closed klines (kline flag `x = true`). t is the last closed bar. An order derived from bar t is placed after t closes.
- **Timeframes.** Structures run on 15m, 1h, 4h and 1d.
  - The higher timeframe (HTF) is one step up: 15m→1h, 1h→4h, 4h→1d, 1d→1w.
  - The child timeframe is one step down, never below 5m: 15m→5m, 1h→15m, 4h→1h, 1d→4h.
  - All bars of 5m and above are built from 1m klines by the market-data (MI) aggregation code; no new streams are added.
  - 4h and 1d bars are aligned to UTC. Every result is re-run with 1-3 h offsets (section 6.9).

**Price measures**
- **ATR_t** = Wilder ATR(14).
- **spread_rel_t** = (H_t − L_t) / ATR_{t−1}, so a bar never normalises itself.
- **CLV_t** = (C_t − L_t)/(H_t − L_t), or 0.5 when H_t = L_t.

**Volume measures**
- **V_t** = quote notional:
  - USD-M and TradFi perpetuals: the quote-asset volume;
  - COIN-M: contracts × contract face value.
- **vr_t, relative volume:**
  - on 1h and below: V_t / median of V at the same hour-of-week over the previous 8 weeks. This is fixed, not searched.
  - above 1h: V_t / median(V_{t−50..t−1}), with N_v = 50 (search 20-200).
- **vr_mkt_t** (feature) = the symbol's vr_t / the vr_t of total Binance USD-M quote volume. It removes venue-wide drift.
- **taker_share_t** = taker-buy quote volume / V_t.

**Trend**
- **TrendDown_t** requires all three:
  - (a) at least 2 descending confirmed swing highs and at least 2 descending confirmed swing lows inside the last L_tr = 100 bars (search 50-300);
  - (b) C_t < EMA50_t and EMA50_t − EMA50_{t−10} < 0;
  - (c) (highest high in the L_tr window − lowest low after it) ≥ m_tr·ATR_t, with m_tr = 8 (search 5-15).
- **TrendUp_t** mirrors it. Otherwise the trend is **NEUTRAL**.

**Levels, acceptance and shared defaults**
- **Acceptance** beyond a level X upward means M_acc = 3 (search 2-6) consecutive closes above X + a_acc·ATR, with a_acc = 0.5 (0.25-1.0). Downward mirrors it.
- **Shared defaults:**
  - re-entry window K = 3 bars (0-8);
  - re-entry tolerance c_re = 0.25·ATR (0-0.5);
  - stop buffer = b_sl·ATR + max(1 tick, current spread), with b_sl = 0.2 (0-0.5);
  - trigger window K_trig = 3 (1-5).

**Event records and parameters**
- **Event records.** Every event is stored as (event, candidate_bar, confirm_bar, values). A feature, plan or backtest sees an event only when confirm_bar ≤ t.
- **Final names.** Names that depend on later price (PS, climax, spring, LPS_C, ACCUMULATION and so on) are written at their confirming bar. They are never back-filled into anything used at an earlier bar.
- **Parameters** are fitted on training windows only and frozen in a versioned set per timeframe.

### 6.1 The state machine (WYK-S12)

One independent machine runs per (symbol, timeframe), with at most one active structure. It updates incrementally once per closed bar, in this order:
1. the WYK-G03 data checks;
2. features F01-F08;
3. the transitions below.

The first matching row wins, so there is **at most one transition per bar** (a writer's pin, for determinism).

**Writing conventions**
- A structure stores `prior` = the trend sign before its Phase A (−1 after TrendDown, +1 after TrendUp). Once Phase C or D shows the way out, it also stores `dir` = +1 (bullish) or −1 (bearish).
- Rows are written for the bullish case (shake = spring, break = above the Creek). The bearish mirror swaps:
  - highs and lows;
  - Creek and ICE;
  - spring and UTAD;
  - SOS and MSOW;
  - LPS and LPSY;
  - No Supply and No Demand.

**States:** TREND(±1), NEUTRAL, A1 (climax candidate), A2 (AR confirmed), B, B_MATURE, C_SHAKE(dir), D(dir), D_ACCEPTED(dir), E(dir), E_UNCONFIRMED(dir), V_REVERSAL, RANGE_UNDETERMINED, and FROZEN (data hold).

| # | From | To | Condition (closed bars only) | Rule |
|---|---|---|---|---|
| 1 | any | FROZEN | A G03 check fails. No transitions run, and Wyckoff plans are NO_TRADE. After a REST backfill reconciles the data, the machine replays from the last good state. | G03 |
| 2 | NEUTRAL, TREND | TREND(±) or NEUTRAL | The trend test in 6.0, evaluated only when no structure is active | 6.0 |
| 3 | TREND(prior) | A1 | Climax candidate (SC when prior = −1, BC when prior = +1) | S03 |
| 4 | A1 | A1 (new candidate) | A lower low that qualifies again replaces the candidate; the old one becomes a PS candidate | S03 |
| 5 | A1 | A2 | AR confirmed | S04 |
| 6 | A1 | TREND(prior) | T_ar expires while the furthest move from the climax extreme is below m_tr·ATR (sideways drift means continuation), or acceptance beyond the climax extreme | S04 |
| 7 | A1 | V_REVERSAL | T_ar expires while the move from the climax extreme is at least m_tr·ATR with no AR end (a one-way V-turn; writer's pin) | S04 |
| 8 | A2 | B | ST confirmed. Phase A is complete, the range is frozen (S01), and the PS, climax and AR labels become final | S05 |
| 9 | A2 | TREND(prior) | Acceptance beyond the climax extreme (ST failure) | S05 |
| 10 | A2 | V_REVERSAL or RANGE_UNDETERMINED | T_st expires with no ST: V_REVERSAL if ARlen ≥ m_tr·ATR, otherwise RANGE_UNDETERMINED (writer's pin) | S05 |
| 11 | B | B_MATURE | Maturity | S06 |
| 12 | B, B_MATURE | D_ACCEPTED(dir of break) | A break of either bound that passes S10 from an LPS_C origin (or LPSY_C for a downward break): the structure #2 path with no shake | S10 |
| 13 | B, B_MATURE | TREND(dir of break) | Acceptance beyond a bound that does not pass S10. No Wyckoff entry comes from this structure | S06 |
| 14 | B_MATURE | C_SHAKE(+1) | Spring candidate (C_SHAKE(−1) for a UTAD candidate) | S08 |
| 15 | C_SHAKE | D(dir) | Test confirmed, or a type-3 shake followed by a SIG in dir within K_trig | S09 |
| 16 | C_SHAKE | B_MATURE | Candidate fails without acceptance; or n_test_max poor tests; or no qualifying test within T_test after a high-participation shake (an extended Phase B) | S08, S09 |
| 17 | C_SHAKE(+1) | TREND(−1) | Acceptance below S_ref (a genuine breakdown) | S08 |
| 18 | D(+1) | D_ACCEPTED(+1) | JAC plus acceptance | S10 |
| 19 | D(+1) | TREND(−1) | Acceptance below S_ref | S09, S10 |
| 20 | D(+1) | B_MATURE | A close below ORIGIN without acceptance below S_ref, or a break above the Creek that fails (relabelled UT). An opposite Phase C becomes possible | S10 |
| 21 | D_ACCEPTED(+1) | E(+1) | Confirmation (BUEC/LPS) | S11 |
| 22 | D_ACCEPTED(+1) | E_UNCONFIRMED(+1) | Runaway with no qualifying pullback | S11 |
| 23 | D_ACCEPTED(+1) | B_MATURE | Re-entry accepted: M_acc closes below Creek − c_re·ATR (relabelled UT) | S10 |
| 24 | E(dir), E_UNCONFIRMED(dir) | A1 | A climax candidate that stops the dir move (a BC after a bullish E). The new structure has prior = dir and resolves as DISTRIBUTION or RE-ACCUMULATION. Old positions exit when its A2 confirms (X02e) | S03, S13 |
| 25 | E(dir) | V_REVERSAL | The trend test turns opposite to dir with no climax candidate (a reversal with no Phase A; writer's pin) | 6.0 |
| 26 | V_REVERSAL, RANGE_UNDETERMINED | TREND or NEUTRAL | The trend test in 6.0. Both states are NO_TRADE for Wyckoff plans | 6.0 |

**Resolution labels,** written only when E or E_UNCONFIRMED is entered:

| prior | dir | Label |
|---|---|---|
| −1 | +1 | ACCUMULATION |
| −1 | −1 | REDISTRIBUTION |
| +1 | −1 | DISTRIBUTION |
| +1 | +1 | RE-ACCUMULATION |

**Further notes**
- Optional events (PS, spring, BUEC) may be missing (p.37, 89).
- Phase durations (A, B, C) are stored for X04.
- The machine is deterministic for a frozen, versioned parameter set.

### 6.2 One canonical rule per event, and where the authors differ

The VSA and Weis columns give standard published definitions. Their page citations come when BATCH-2, -5 and -6 are written; until then they are UNVERIFIED against those files.

| Event | Canonical rule | Villahermosa (this book) | VSA: Williams (batch 6), Holmes (batch 2) | Weis (batch 5) | Our resolution |
|---|---|---|---|---|---|
| Preliminary stop | S02 | Three chart forms; confirmed only after Phase A (p.94-100) | Early "stopping volume" | — | Real-time candidate list; label written at the ST |
| Climax | S03 | Volume forms a, b, c, plus a no-volume "exhaustion" (p.94-95, 103, 107-108) | Selling or buying climax and stopping volume need ultra-high volume | — | Keep all forms; form x tested separately against a price-only twin |
| Automatic rally | S04 | No mechanical end rule (p.114) | — | A wave reversal | End = reversal of movement or zigzag confirmation |
| Secondary test | S05 | A slight undercut of the SC is allowed and scored as weakness (p.123-124) | Classic: the ST holds above the SC | — | u_st = 0 (classic) against 0.5 (Villahermosa) |
| Phase B tests | S06 | UA/UT and ST-as-SOW/mSOW, with neutral real-time labels (p.125-128) | Upthrust bar | — | Neutral labels; bias_c prior |
| Spring, shakeout, UTAD | S08 | Types #1-#3 by supply; minor and ordinary forms (p.137-153) | Shakeout bar: a wide down bar closing high on high volume | Springs as tests of the lows | Types by penetration depth and volume; ordinary shakeout with any volume |
| Test | F06 | Volume below the two previous candles; a narrow down bar (p.132) | No Supply / No Demand: narrow spread, volume below the two previous bars; Williams' "test" probe closing high on low volume | — | One primitive; Williams' probe as variant (b′) |
| SOS/JAC, MSOW | S10 | A low-volume breakout can be valid (p.156-157) | An up-move on low volume is suspect (no demand) | Breakouts judged by wave volume | LOWVOL_BREAK tested both ways |
| LPS/BUEC, LPSY/FTI | S11 | Narrow, overlapping, low-volume pullback; high volume cancels (p.167-177) | Test after the breakout (No Supply) | Shortening of thrust on pullbacks | — |
| SOS/SOW bar | F04 | Four conditions, including a close beyond a prior level (p.209) | Wide-spread bar closing at its high on high volume | — | Conditions 1-3 form the VSA twin in the ablation |
| Effort and result | F02, F03 | Five scales (p.63) | The core of VSA | Waves sized by a fixed price reversal | ATR-sized reversal (k_zz) so one setting works across all symbols |

### 6.3 Features and trigger primitives

**WYK-F01: swing segmentation** (ADOPT; p.12-13, 17-18, 20-24)
- **Zigzag ZZ(k_zz).** Track the running extreme since the last confirmed swing.
  - A swing high at bar j (H_j = running max) is **confirmed** at the first later close t with L_t ≤ H_j − k_zz·ATR_t. Swing lows mirror this.
  - k_zz = 2.0 (search 1.0-3.5). It is chosen per timeframe on training windows and frozen before any E rule is fitted.
- **Timestamps.** Each swing stores (extreme bar j, confirmation bar t). Consumers use it only from t, and it is never revised after t.
- **Minor pivots.** A fractal with p bars on each side (p = 3, search 2-5), confirmed at j + p. F04 uses p = 2.
- **Per confirmed swing i:**
  - Len_i = |X_i − X_{i−1}| / ATR at the swing start;
  - Dur_i in bars;
  - Spd_i = Len_i/Dur_i.
- **Uptrend measures** (mirror for downtrends):
  - projection L_i = high_i − the origin low of impulse i;
  - D_i = high_i − high_{i−1};
  - depth P_i = high_i − the next low;
  - G_i = low_i − low_{i−1}.
- **Strength score S_i ∈ [−4, +4],** computed at each confirmation: +1 for each of L_i > L_{i−1}, D_i > D_{i−1}, Spd_i > Spd_{i−1} and P_i < P_{i−1}; −1 for each strict reverse; 0 for ties.
- **SOT** (shortening of thrust): D_i < D_{i−1} < D_{i−2} over three consecutive same-direction impulses.
- **Trend label,** from the last two confirmed swing highs and lows: UP for higher highs and higher lows, DOWN for lower highs and lower lows, otherwise SIDEWAYS.
- **Test.**
  - Truncation invariance.
  - OOS per timeframe: do S_i and SOT predict the sign and ATR-length of the next same-direction swing better than the base rate, a reordered-swing null and a stationary block-bootstrap null? Report AUC or rank correlation with a block-bootstrap CI.

**WYK-F02: effort against result per bar** (ALREADY PLANNED, T058/T036; p.61-65, 69-70)
- **Bar class at close t:**
  - HARMONY if (vr ≥ v_hi and spread_rel ≥ s_hi) or (vr ≤ v_lo and spread_rel ≤ s_lo);
  - DIVERGENCE-EFFORT if vr ≥ v_hi and spread_rel ≤ s_lo;
  - DIVERGENCE-EASE if vr ≤ v_lo and spread_rel ≥ s_hi;
  - otherwise NONE.
  - Defaults: v_hi 1.5 (1.2-3.0), v_lo 0.7 (0.5-0.9), s_hi 1.2 (1.0-2.0), s_lo 0.8 (0.5-0.9).
- **Following-bar resolution** (p.65), for a bar with vr ≥ v_hi and candle direction d:
  - HARMONIC at the first close in t+1..t+N_f that lies beyond the bar's extreme in direction d;
  - DIVERGENT, at bar t+N_f only, if no such close occurred and some close fell back past the bar's midpoint;
  - otherwise UNRESOLVED.
  - N_f = 2 (1-5). The label does not exist before its resolution bar.
- **Test** (T058): forward net returns at 1, 3 and 10 bars, and the probability of continuation.
  - Split by class × location (range edge, trend extreme, mid-range) × liquidity bucket × regime, against matched random bars.
  - The sign is estimated, not assumed.
  - Report how often each class precedes reversals and how often it precedes breakouts.

**WYK-F03: wave volume** (ADOPT, an extension of the T058 module; p.66-68, 169, 232-238)
- **Per confirmed wave w:**
  - WV_w = sum of V from the bar after the previous extreme through the extreme bar;
  - WVbar_w = WV_w/Dur_w;
  - WVr_w = WV_w / median WV of the last 10 waves.
  - A wave still in progress is never compared.
- **Advance harmony:** WV(up_i) > WV(down_i) and WV(up_i) ≥ WV(up_{i−1}).
- **Advance divergence:** (a) high_i > high_{i−1} and WV(up_i) < WV(up_{i−1}); or (b) WV(down_i) > WV(up_i). Declines mirror this.
- **Leg version,** for legs the zigzag has not confirmed: mean V of impulse bars against mean V of pullback bars.
- **Absorption flag:** WVr_w ≥ 1.5 and Len_w ≤ 0.5 × the median Len of the last 10 waves.
- **Dominance flip:** the sign of ΣWV(up) − ΣWV(down) over the last 4 confirmed waves changes.
- **Test:** the gain in AUC or likelihood ratio over the F01 price-only wave features and over a shuffled-volume placebo (one-day blocks), with a block-bootstrap CI; plus k_zz sensitivity.

**WYK-F04: significant bar (SIG)** (LAB; p.162, 166, 208-210, 215)
- **Bullish SIG at close t** needs all four conditions:
  1. range_t > max(range_{t−1..t−n_sig}) with n_sig = 3 (2-10), and spread_rel_t ≥ s_sig = 1.0 (0.8-2.0);
  2. V_t > max(V_{t−1}, V_{t−2}) and vr_t ≥ v_sig = 1.2 (1.0-2.0);
  3. C_t > O_t and CLV_t ≥ c_sig = 0.5 (0.5-0.8);
  4. commitment: some confirmed fractal pivot high P (p = 2, confirmed before t) satisfies L_t ≤ P ≤ H_t and C_t > P. With no such pivot, condition 4 fails.
- **Bearish SIG** mirrors it.
- **Two-bar composite,** tested only when bar t alone fails:
  - O = O_{t−1}, H = max of the two highs, L = min of the two lows, C = C_t, V = V_{t−1} + V_t;
  - compared against the previous n_sig non-overlapping two-bar composites under the same four conditions;
  - the trigger timestamp is t.
- **Gaps** are never used on 24/7 perpetuals. On TradFi perpetuals only, an open beyond the prior close by at least 0.5·ATR after a session break may replace condition 1, as a separate trial.
- **Use.** A trigger only inside the operative zone named by the calling rule (after a shake, after a break, in a trend); a feature elsewhere.
- **Test:**
  - event study inside against outside the zones;
  - ablation of conditions 1-3 (the VSA twin) against 1-4, composite on and off, c_sig 0.5 against 0.67;
  - a generic momentum bar (range ≥ k·ATR, close in the top third, no volume) as the price-only twin; drop condition 2 if it adds nothing;
  - fills on SIG bars use size-aware slippage.

**WYK-F05: reversal of movement (RoM)** (LAB; p.210-212)
- **Anchor A** in an up-move = the most recent bullish SIG. Each new bullish SIG replaces it.
- **RoM-L** (loose) at close t: C_t < L_A.
- **RoM-S** (strict): C_t < L_A and bar t is a bearish SIG, with its condition 4 replaced by the break of the anchor.
- **After a reversal,** the new anchor is bar t if it is a SIG; otherwise there is none until the next SIG.
  - There is no anchor before the first SIG of a leg.
  - The anchor is cleared when the state machine leaves the leg.
- **Down-moves** mirror it: a close above H of the last bearish SIG.
- **Uses:** the end of the AR, of the ST leg and of test legs (p.212); a trigger in E04, E06 and E07.
- **Test:** P(the next zigzag swing confirms in the reversal direction within N bars) for RoM-L, RoM-S and random closes.
  - Also report the lead over zigzag confirmation and the false-signal rate.
  - Pick the version per timeframe on training data; the choice counts as a trial.

**WYK-F06: test bar, No Supply / No Demand** (LAB; p.129-133, 149)
- **No Supply at close t,** in a context of strength (after a spring, after a bullish Creek break, or in an uptrend):
  - (a) V_t < V_{t−1} and V_t < V_{t−2} (the book's rule);
  - (b) a down bar: C_t < O_t or C_t < C_{t−1};
  - (c) spread_rel_t ≤ s_test = 0.8 (0.5-1.0);
  - (d) the location named by the calling rule;
  - optional (e): vr_t ≤ v_test = 0.8.
  - Variant (b′), Williams' test form: a down-probe into a prior supply area that closes with CLV ≥ 0.6 on volume below each of the two previous bars.
- **No Demand** mirrors it in a weak context: an up bar, narrow, with volume below each of the two previous bars.
- **Confirmation:** C_{t+1} > H_t, or a bullish SIG within K_trig bars. Otherwise the test expires.
- **Validity of a test leg** (p.129, 133): a pullback into a former high-volume area is VALID if the mean V of the leg is below the mean V of the reference event and ranges have narrowed. Otherwise it is INVALID: wait for further tests.
- **Invalidation:** any close below the reference low of the calling rule.
- **Test:**
  - Report the unconditional share of bars that qualify. When volumes are exchangeable, condition (a) alone passes on about one bar in three.
  - Report the lift over random bars in the same location and state.
  - Ablation: (a) alone; (a)+(b)+(c); with and without (e).
  - If the lift is the same in neutral locations, record it as a generic VSA effect, not a Wyckoff one.

**WYK-F07: lines and channels** (LAB, Tier 3; p.24-32)
- **Demand line:** through the last two confirmed swing lows with low2 > low1. The supply line mirrors it.
- **Overbought line:** parallel to the demand line, through the highest confirmed swing high between its two lows. OB_t = C_t above that line. The oversold line mirrors it.
- **Line break:** C_t < demand line(t) − 0.25·ATR. An alert only.
- **Inverted lines:** two impulse highs with no confirmed swing low between them. Draw a line through the two highs, and a parallel through the lowest low between them; the parallel is the expected pullback zone.
- **Wedge flag:** the slope of the line through the last two swing highs is below the demand-line slope, and the last high is below the overbought line. Mirror for downtrends.
- **Polarity levels:**
  - support = at least 2 confirmed swing lows within 0.5·ATR of each other; resistance mirrors it;
  - the role flips after an S10-style acceptance;
  - touch count and level age are covariates.
- Lines are recomputed only at swing confirmations. Features only.
- **Test:** P(a correction of at least 1 ATR within N bars | OB) against matched random bars; the wedge flag against the next swing's reversal; the hold rate of broken levels on retest against random levels. Drop every component that shows no OOS information.

**WYK-F08: volume profile and VWAP levels** (ALREADY PLANNED, T083; p.171-173, 225-226)
- **Session:**
  - crypto perpetuals use the UTC day;
  - TradFi perpetuals use the underlying session from `/fapi/v1/tradingSchedule`.
- **Profile** from closed 1m klines:
  - each bar's volume is spread evenly over [L, H] into bins of 0.05·ATR(14) of the trading timeframe (search 0.02-0.2), with tickSize as the floor;
  - VPOC = the bin with the most volume;
  - value area = the smallest contiguous set of bins holding 70% of volume (a convention, not from the book).
- **Profile types:**
  - session;
  - range (from the structure's climax bar to t);
  - composite (N sessions).
  - A **naked VPOC** is a prior session's VPOC that no later bar's [L, H] has touched.
- **VWAP** = Σ(typical price × V)/ΣV. It resets at the session start, on Monday 00:00 UTC (weekly) and on the 1st of the month 00:00 UTC (monthly).
- **Features:**
  - signed distance from the close to each level, in ATR;
  - a touched-and-rejected flag: the bar's extreme comes within 0.1·ATR of a level and it closes back on the near side.
- **Data.** Built from bars up to t only. Exact profiles come later from aggTrade (D19 extension).
- **Test** (T083):
  - revisit rates of naked VPOCs and VWAPs against random levels at the same distance and volatility;
  - the E04 confluence filter on and off, as its own trial.

### 6.4 Structure events

**WYK-S01: trading range** (LAB; p.25, 33-35, 38, 42, 56, 102, 115, 187, 241-242)
- **Primary range, anchored on events.** It exists only from ST confirmation (S05).
  - **Inner bounds.** After a downtrend, TOP_INNER = AR_HIGH and BOTTOM_INNER = SC_LOW. After an uptrend, TOP_INNER = BC_HIGH and BOTTOM_INNER = AR_LOW.
  - **Outer bounds.** TOP_OUTER = the maximum of the Phase A/B event highs and every confirmed swing high inside Phase B, including upthrust excursion highs that re-entered. BOTTOM_OUTER mirrors it with lows, including ST-as-SOW and mSOW lows.
  - **Breakout levels.**
    - CREEK = TOP_OUTER (creek_mode MAX_AB, the default, p.38). The variant AR_ONLY uses the AR high (p.187).
    - ICE = BOTTOM_OUTER; its AR_ONLY variant uses the AR low.
  - **Size.** Hgt = TOP_OUTER − BOTTOM_OUTER; mid = (TOP_OUTER + BOTTOM_OUTER)/2.
  - **Validity.** h_min·ATR ≤ Hgt ≤ h_max·ATR, with h_min = 3 (2-6) and h_max = 25 (15-40). Outside that band the range is downgraded to RANGE_UNDETERMINED.
  - **Bound updates** happen only (i) when an excursion beyond a bound re-enters within K bars (S06, S08), which moves the outer bound at the re-entry bar, or (ii) on a CHANNEL refit at a new swing confirmation. Never from future bars.
- **Sloped variant** (range_mode CHANNEL):
  - least-squares lines through at least 2 Phase A/B swing highs and at least 2 swing lows;
  - the bounds are the line values at t;
  - slope_mid in ATR per bar is a feature, and a positive slope suggests strength in the background.
- **Fallback box,** for context only:
  - Donchian box over N_box = 48 bars (24-150).
  - Active when all hold:
    - (top − bottom) ≤ w_box·ATR, with w_box = 8 (5-12);
    - Kaufman efficiency ER = |C_t − C_{t−N_box}| / Σ|C_i − C_{i−1}| ≤ 0.30 (0.2-0.4);
    - at least 2 confirmed swing highs within 0.5·ATR of the top, and at least 2 confirmed swing lows within 0.5·ATR of the bottom.
  - Class RANGE_UNDETERMINED. It never enables a Wyckoff entry; it feeds the brains (after the leakage test) and S07.
- **End.** Acceptance beyond a bound ends the range and hands over to S10 or the trend states.
- **Test:**
  - truncation invariance of the bounds;
  - a funnel per symbol-year (count, duration, height, exit up/down/timeout);
  - how often ranges appear in GARCH and block-bootstrapped synthetic series;
  - ablations FLAT against CHANNEL and MAX_AB against AR_ONLY, judged through the E rules' net R.

**WYK-S02: preliminary stop candidates** (LAB; p.38, 43, 93-100)
- **Context:** TrendDown_t for a PS, TrendUp_t for a PSY.
- **Candidate at close t:**
  - one of the S03 forms (a), (b) or (c), with the volume threshold relaxed to v_ps = 1.5 (1.2-2.5); the spread and wick thresholds are as in S03;
  - followed within 5 bars by a visible halt: a bullish RoM-L or a confirmed swing low. The halt bar is the confirm_bar.
- **Stored** in a list PSC as (bar, low, vr).
- **Real-time features:** n_ps = number of candidates in the current leg; ps_vol_slope = the OLS slope of vr across them.
- **Final PS label** = the last candidate before the SC, written only at the ST confirmation bar.
- **Warning lapse:** no climax candidate within T_ps = 50 bars (20-100), and a new extreme at least 3·ATR beyond the candidate.
- **Use:** the first candidate arms G02.
- **Test:**
  - P(AR within 50 bars | candidate) against random bars in the same trend state;
  - the value of G02;
  - the label-visibility check in the truncation test.

**WYK-S03: climax candidate, SC or BC** (LAB; p.39, 69, 94-111, 181, 229, 231, 237)
- **Context:** TrendDown_t and L_t = the lowest low of the last L_ext = 50 bars (20-200).
- **Forms at close t:**
  - (b) **wide bar:** spread_rel_t ≥ s_clx = 2.0 (1.5-3.5) and vr_t ≥ v_clx = 2.5 (1.8-5.0);
  - (c) **wick bar:** vr_t ≥ v_clx and (min(O,C) − L)/(H − L) ≥ w_clx = 0.5 (0.4-0.7);
  - (a) **cluster:** at least n_cl = 3 (2-5) consecutive bars, each with vr ≥ v_cl = 1.8 (1.3-3.0) and spread_rel ≤ 1.2, ending at the leg low;
  - (x) **exhaustion** (the author's own proposal): at least 2 PS candidates with descending lows and ps_vol_slope < 0, then a final-low bar with vr ≤ 1.2 and spread_rel ≤ 1.2. It must clear a stronger AR (r_ar + 0.5).
- **Close location** is recorded but not required (p.94).
- **SC_LOW** = the lowest low from the first candidate bar until AR confirmation.
- **FORCED_CLIMAX** (a feature, never a veto): liq_share = forced notional in the climax bars / V ≥ 0.2 (0.1-0.4). Computed only from our own forceOrder recording, which is a size-biased lower bound.
- **BC** mirrors it: upper wick, highest high, TrendUp.
- **Label** CLIMAX_CANDIDATE until S05 confirms. The confirmation timestamp is the ST bar.
- **Default policy:** no position on a climax candidate (p.105).
- **Invalidation:** S04 failure, or acceptance below SC_LOW before the AR.
- **Test:**
  - P(AR within T_ar) and P(Phase A completes), per form, against a price-only twin (a new extreme without the form);
  - the FORCED_CLIMAX split;
  - deflated statistics for the multi-form search;
  - fills on climax bars at ×10 slippage in the crash replay.

**WYK-S04: automatic rally or reaction (AR)** (LAB; p.39, 102, 112-120, 181, 187, 212)
- After a climax candidate with extreme bar c:
- **AR confirmed** at the first close t ≤ c + T_ar, with T_ar = 40 (15-80), at which both hold:
  1. ARlen = max H since c − SC_LOW ≥ k_ar·ATR_c, with k_ar = 3.0 (2-6), AND ARlen ≥ r_ar × the mean length of the last 3 counter-trend swings of the prior trend, with r_ar = 1.5 (1.0-2.5; the book's example ratio is 2, p.113);
  2. the leg has ended: a bearish RoM-L, or a confirmed swing high. The book offers no mechanical end (p.114); this is our resolution.
- **AR_HIGH** = the highest high between c and t.
- **Features:**
  - AR_strength = ARlen / mean counter-swing length;
  - WEAK_AR if AR_strength < 1.5, or the overlap ratio > 0.6 (the share of bars overlapping more than 50% of the previous bar's range), or the max vr in the leg < 1.0.
  - A weak AR followed by an ST below SC_LOW shifts the S07 prior toward continuation.
- **CHoCH-1** is marked at AR confirmation.
- **Invalidation:** rows 6 and 7 of the state table.
- **Test:**
  - P(ST confirmed | AR) and P(the range resolves up | AR_strength quintile, WEAK_AR), against a price-only twin;
  - a sensitivity grid over k_ar, r_ar and T_ar on training windows.

**WYK-S05: secondary test (ST), end of Phase A** (LAB; p.39, 102, 121-124, 180-181)
- Let a = the AR confirmation bar and Hgt0 = AR_HIGH − SC_LOW.
- **ST zone** Z = [SC_LOW − u_st·ATR, SC_LOW + z_st·Hgt0], with u_st = 0.5 (0-1.0) and z_st = 0.5 (0.33-0.67).
- **ST confirmed** at close t when all hold:
  1. the leg low L* lies in Z;
  2. the max V of bars within 0.25·Hgt0 of L* < q_st × V_SC, where V_SC = the max V of the climax bars and q_st = 0.7 (0.4-0.9);
  3. the mean spread_rel of the leg's last 3 bars < 0.75 (0.5-1.0) × the mean spread_rel of the climax bars. The book ranks volume first, then range (p.124);
  4. the leg has ended: a bullish RoM-L, a confirmed swing low, or a confirmed No Supply.
- **Features:**
  - st_pos = (L* − SC_LOW)/Hgt0: at least 0.5 is an "ST of strength", below 0 is an "ST of weakness" (p.123-124);
  - vol_ratio_ST = V_ST/V_SC.
- **On confirmation:** Phase A is complete, the range freezes (S01), and the PS, climax and AR labels become final.
- **Author difference:** classic sources need L* ≥ SC_LOW (u_st = 0).
- **Invalidation:** see rows 9-10 of the state table. T_st = 60 (30-120).
- **Test:**
  - P(the range resolves up | st_pos bucket, vol_ratio bucket) against a price-only twin;
  - u_st 0 against 0.5;
  - every result split by FORCED_CLIMAX, because condition 2 is almost automatic after forced flow.

**WYK-S06: Phase B events and maturity** (LAB; p.39, 125-128, 141-142, 162, 165, 182-183)
- **ST_B_HIGH:** a bar with H > TOP_OUTER and a close back at or below TOP_OUTER within K bars of the first breaking bar.
  - Record pen = (max H − TOP_OUTER)/ATR and the break's vr.
  - The excursion high becomes the new TOP_OUTER.
  - The real-time label stays neutral; the book calls it a UA or a UT depending on what follows.
- **mSOS:** closes stay above TOP_OUTER for at least J_ms = 3 bars (2-8), then re-enter.
- **ST_B_LOW** mirrors ST_B_HIGH at BOTTOM_OUTER (ST-as-SOW or mSOW). The excursion low becomes the new BOTTOM_OUTER, which is the spring reference.
- **In-range strength or weakness move:** a leg that reaches at least mid, with mean spread_rel ≥ 1.0 and WV(this leg) > WV(the previous opposite leg), without breaking the bound. Up = mSOS move, down = mSOW move.
- **Maturity:** B_MATURE when bars_in_B ≥ max(min_B, ratio_B × bars_in_A), with min_B = 20 (10-80) and ratio_B = 1.0 (0-2.0).
- **Phase C prior bias_c:**
  - +1 per ST_B_HIGH or mSOS;
  - −1 per ST_B_LOW with vr ≥ 1.5, or per mSOW move;
  - a positive value makes a downside break more likely a spring (p.141-142).
- Past Phase B events are never renamed after the outcome.
- **Test:** does bias_c predict shake against genuine break at the first Phase C break? Logistic model against a price-only version, block-bootstrap CI; the effect of ratio_B on the E rules.

**WYK-S07: range character score** (LAB; p.76, 79, 84-85, 87, 113-114, 229-238)
- **Features,** using only the bars inside the range so far:
  - f1: the slope of log V per 100 bars;
  - f2: the slope of ATR/C;
  - f3: mean vr of bars within 0.25·ATR of TOP_INNER / mean vr of all range bars;
  - f4: the bottom mirror of f3;
  - f5: the up/down mean spread_rel ratio and ΣWV(up waves)/ΣWV(down waves);
  - f6: +1 if the last two confirmed swing highs and lows both rise, −1 if both fall;
  - f7: counts of re-entered excursions at the top and at the bottom;
  - f8: slope_mid;
  - f9: the sign of the prior trend.
- **Score:** p_up = a logistic model fitted on training windows only.
  - Training label = the realised exit direction (acceptance out of the range by at least 1·Hgt within T_out bars).
  - The label looks ahead, so cross-validation is **purged and embargoed by at least T_out**.
- **Class** RANGE_UNDETERMINED when |p_up − 0.5| < 0.1 (0.05-0.2).
- **Use:** a filter only, never an entry.
- **Sign of f1:** the data sets it, not the book. Bulkowski reports falling volume in most rectangles and better results when it rises.
- **Test:** walk-forward Brier score, AUC and calibration against the prior-trend-only model and against price-only features; volume-feature ablation; the improvement in E01-E05 net R as a filter.

**WYK-S08: Phase C shake candidate, spring or UTAD** (LAB; p.39, 74-75, 82-83, 134-153, 184-185, 199, 207, 217)
- **Enabled** only in B_MATURE (p.134).
- **Reference** S_ref = BOTTOM_OUTER, frozen at the break bar (variant SC_ONLY).
- **Break:** the first bar b with L_b < S_ref − a0·ATR, where a0 = 0.05 filters noise.
- **Spring candidate,** confirmed at the first close t ≤ b + K (K = 3, search 0-8) with C_t > S_ref:
  - pen = (S_ref − low_s)/ATR_{b−1} ≤ a_max = 1.5 (0.75-3.0), where low_s = min L over b..t;
  - type 1 may reach a_tso = 3.0;
  - K = 0 is the one-candle hammer form (p.137).
- **Types** by depth pen and supply vs = max vr over b..t (p.145-147):
  - **Type 3:** pen ≤ a3 = 0.3 (0.1-0.5), vs ≤ v3 = 1.0 (0.7-1.3) and mean spread_rel(b..t) ≤ 1.0;
  - **Type 1 / Terminal Shakeout:** pen > a1 = 0.8 (0.5-1.5) and vs ≥ v1 = 2.0 (1.5-3.0);
  - **Type 2:** every other qualifying case.
  - Early demand clue for type 1: after the break, vr stays ≥ 1.5 while spread_rel falls on two consecutive bars.
- **Slow spring:** re-entry after K but within K_slow = max(6, 3K) bars, with no acceptance in between. It is flagged and scored lower. Longer stays are left to the child-timeframe machine (S13).
- **Minor spring** (p.151): a break of an internal confirmed pivot low P with S_ref < P ≤ S_ref + 0.33·Hgt, and re-entry above P within K bars, with the same typing.
- **Features:** K used, pen, vs, CLV of the re-entry bar, bias_c, p_up.
- **Labels:**
  - SPRING_CANDIDATE{type} in real time. "Spring" becomes final only when S10 confirms the JAC (p.142). Backtests use the candidate only.
  - **UTAD** mirrors all of this at TOP_OUTER. The book gives UTADs moderate or strong volume (p.150); the "upthrust without volume" mirrors type 3 (p.207).
  - **Minor UTAD** (= LPSY) uses internal pivot highs.
- **Invalidation:**
  - **genuine breakdown:** M_acc closes below S_ref − a_acc·ATR, or pen > a_max (outside type 1) with no re-entry within K_slow; the state goes to TREND(−1);
  - **high participation** (vs ≥ v1): a test is mandatory; with none within T_test, return to B_MATURE.
- This rule only **detects** other traders' stop runs; the bot never causes one (TRIAGE rule 1, T029).
- **Test:**
  - base rates: P(upside break within T | candidate), against P(| a range-low touch without a break) and P(| a break accepted below then reclaimed later), per type, K and timeframe;
  - T029 fade against follow after range-edge breaks;
  - a price-only twin (types by pen alone);
  - pre-registered defaults, deflated statistics and PBO;
  - stress slippage (×2, ×10 in the crash replay).

**WYK-S09: test of the spring or UTAD** (LAB; p.75, 83, 130, 132-133, 147, 149, 152, 200, 218)
- After a type-1 or type-2 spring candidate confirmed at t_s, look within T_test = 20 bars (5-40) for a test leg whose low L_T satisfies all three:
  1. L_T > low_s (strict, p.149);
  2. L_T ≤ S_ref + z_t·Hgt, with z_t = 0.33 (0.2-0.5);
  3. the bar at L_T, or the leg's last bar, is a No Supply bar (F06) with V < q_t × V_shake_max, q_t = 0.6 (0.4-0.9), and spread_rel ≤ s_test.
- **Test confirmed** at the bar that confirms the No Supply bar. The state moves from C to D.
- **Poor test:** a leg reaching the zone with mean V ≥ V_shake_max or spread_rel ≥ 1.2. Count it and keep waiting, up to n_test_max = 3 legs; never enter on a poor test.
- **Type 3:** the test is optional. C moves to D on a bullish SIG within K_trig bars of the re-entry (p.147).
- **UTAD test** mirrors it (p.152): high < UTAD high, a No Demand bar, V < the UTAD volume. If the test high is at or above the UTAD high, or its volume is higher, doubt the shake.
- **Invalidation:** a close below low_s (or above the UTAD high) fails the candidate: back to B_MATURE without acceptance, or to the trend state with acceptance. After n_test_max poor tests, back to B_MATURE.
- **Test:** P(JAC within T) when the test is confirmed, against a candidate with no confirmed test and against a poor test; a price-only twin of condition 3.

**WYK-S10: sign of strength (SOS/JAC) and major sign of weakness (MSOW)** (LAB; p.39-40, 154-166, 186-188, 201, 240)
- **ORIGIN** = the Phase C low: low_s, L_T, or for structure #2 the lowest confirmed swing low in the last third of Phase B that lies above S_ref. That swing is labelled LPS_C at the JAC bar only, because the book says it is known only after the break (p.201).
- **In-range SOS** (Phase D, mSOS if it does not break):
  - an up-leg from ORIGIN reaching at least mid (p.161);
  - mean spread_rel ≥ e_sos = 1.0 (0.8-1.5);
  - overlap ratio ≤ 0.5;
  - WV(leg) > WV(the preceding down leg);
  - every pullback holds above ORIGIN (p.162).
- **JAC / major SOS** at close t: C_t > CREEK + b_brk·ATR, with b_brk = 0.1 (0-0.5), and the bar or its two-bar composite is a bullish SIG.
- **LOWVOL_BREAK:** passes SIG conditions 1, 3 and 4 but fails condition 2. Villahermosa accepts it (p.156-157); VSA calls it suspect. Both versions are tested.
- **Acceptance** within M_hold = 5 bars (3-12) after t requires both:
  - no close below CREEK − c_re·ATR;
  - max H since t ≥ CREEK + max(d_atr·ATR, d_rng·Hgt), with d_atr = 1.0 (0.5-3.0) and d_rng = 0.25 (0.1-0.5).
  - The acceptance timestamp is the first bar at which both hold. The state becomes D_ACCEPTED and the spring label becomes final.
  - Variant: up to two refused re-entry probes (lows below CREEK whose closes stay above CREEK − c_re·ATR), from the single Google case (p.240). Report results with and without it.
- **MSOW** mirrors it: from the Phase C high, a down-leg covering at least 50% of the structure (p.164) that closes below ICE − b_brk·ATR on a bearish SIG; rebounds stay below the UTAD high; same acceptance test.
- **The breakout bar is never an entry** (p.154, 160); it arms S11.
- **Invalidation:** a close below ORIGIN, or M_acc closes below CREEK − c_re·ATR after the break. The move is relabelled UT and the state returns to B_MATURE (p.161, 186-187).
- **Test:**
  - P(acceptance | JAC) and P(reaching CREEK + 1·Hgt before re-entry | acceptance);
  - LOWVOL_BREAK against volume breaks;
  - a price-only twin;
  - a **mandatory baseline: the T162 Donchian breakout with the identical acceptance rule.** The Wyckoff preconditions must add value over it.

**WYK-S11: confirmation event, BUEC/LPS and FTI/LPSY** (LAB; p.40-41, 44-45, 157-159, 167-177, 188, 203-204, 232-242)
- In D_ACCEPTED, after the breakout leg's high Hb, a pullback leg is a **confirmation candidate** when all hold:
  1. its low Lp lies in [CREEK − c_re·ATR, CREEK + z_bu·(Hb − CREEK)], with z_bu = 0.5 (0.3-0.8);
  2. it is corrective: mean V of the pullback bars < q_bu × mean V of the breakout leg, with q_bu = 0.7 (0.5-0.9); mean spread_rel ≤ 1.0; and overlap ratio ≥ 0.5;
  3. no close below CREEK − c_re·ATR.
- **BUEC confirmed** at the trigger: a bullish SIG, a bullish RoM-L or a confirmed No Supply. The state moves to E, and **LPS = Lp** (the end column for X03).
- **Alternative form** (p.232, 241-242): a child-timeframe re-accumulation whose spring low lies inside the zone of condition 1 and whose child state reaches D.
- **Runaway:** price exceeds CREEK + d_run·Hgt, with d_run = 1.0 (0.5-1.5), with no qualifying pullback. The state becomes E_UNCONFIRMED: no BUEC entry, only E05 later.
- **FTI/LPSY** mirrors it: a narrow rally toward the broken ICE, preferably on low volume, failing below ICE + c_re·ATR.
- **Cancel** (p.169-170): any pullback bar with spread_rel ≥ 1.5 and vr ≥ 1.5 that closes against the break, or a pullback mean V ≥ the breakout-leg mean V.
  - Abort this candidate and flag a possible UT; up to 3 candidates are allowed.
  - A re-entry accepted per S10 returns the state to B_MATURE.
- **Test:**
  - P(reaching CREEK + 1·Hgt before closing below CREEK − c_re·ATR) when BUEC is confirmed, against pullbacks that failed condition 2 and against runaways;
  - how often runaways happen (missed trades);
  - the outcomes of cancelled candidates.

**WYK-S12: master state machine.** Section 6.1. Test (in order):
1. the 1,000-point truncation-invariance test;
2. a funnel report (counts and conditional probabilities of every transition per symbol-year and timeframe);
3. how often full A-to-E structures and springs appear in GARCH and stationary block-bootstrapped series of price and volume together;
4. bar-alignment invariance on 4h and 1d;
5. survivorship labelling (section 6.9);
6. outcome per resolution label against matched random entries;
7. one-at-a-time parameter extremes;
8. crash replay;
9. a PAPER shadow on live klines for at least 3 months before any plan reads it.

**WYK-S13: re-accumulation, redistribution and nesting** (LAB, Tier 3; p.14-15, 58, 77-79, 86-88, 116, 137-139, 192-193, 232-234, 241-242)
- **Re-accumulation** is an S12 structure with prior = +1 that resolves upward. **Redistribution** has prior = −1 and resolves downward. It is the same machine with the direction flipped.
- **Nesting.** A child-timeframe structure inside a parent event zone is mapped to that parent event, timestamped at the child's confirmation bar:
  - (a) a child accumulation reaching D inside the parent BUEC zone = the parent's BUEC;
  - (b) a child accumulation inside the parent's spring window = the parent's slow spring, confirmed;
  - (c) a child distribution at the parent AR top while the parent is in A2 = the AR-to-ST opportunity (E07b);
  - (d) a child structure's Phase C at a parent extreme inside a parent Phase B = the parent's Phase C.
- **The parent wins.** The mapping lapses if the parent state changes before the child confirms.
- **Test:** the reliability of parent events confirmed through child structures against same-timeframe confirmations. Every child-timeframe check counts as a trial.

### 6.5 Entries (each with confirmation and invalidation)

**Common to all entries:**
- G01 and G03 must pass.
- The plan carries entry, stop, target and expected hold (G04).
- Protective orders are sent on fill (X01).
- Stop-entry orders are conditional orders on Binance (`/fapi/v1/algoOrder`, T006). Phase 5 must support them; the COIN-M path is UNVERIFIED.
- Every E rule is tested under CM-1 and VP-1 and compared with its price-only twin and random entries matched on symbol, hour, volatility and holding time.

**WYK-E01: direct long on a type-3 spring; direct short on an upthrust without volume** (p.147, 199-200, 207, 215, 217)
- **Preconditions:** C_SHAKE with SPRING_CANDIDATE type 3. Optional filter: p_up ≥ 0.5 (a variant).
- **Confirmation** at the re-entry close t, all of:
  - C_t > S_ref;
  - CLV_t ≥ 0.5;
  - either C_t > O_t, or the lowest shake bar has a lower wick of at least 0.5 of its range.
- **Entry:** a buy-stop at H_t + 1 tick, valid K_fill = 2 bars. Variants: market at the next open; a limit at (S_ref + low_s)/2.
- **Stop:** low_s − buffer.
- **Targets:** X02 (TP1 = CREEK − 0.1·ATR, runner).
- **Filter:** net R:R to TP1 under CM-1 ≥ rr_min = 2.0 (1.0-3.0).
- **Invalidation:**
  - before the fill: a close below low_s, or K_fill expiry;
  - after the fill: the stop; an S12 failure transition (exit at the next open); or a time stop if no close above mid within T_d = 30 bars (10-60).
- **Short mirror** at TOP_OUTER: a sell-stop below the re-entry bar's low, with the stop above the upthrust high + buffer.
- **Benchmarks:** a price-only twin; random entries at range-low touches in B_MATURE; the T029 generic false-break fade.

**WYK-E02: spring test (types 1 and 2) long; UTAD test short** (p.130, 149, 152, 200, 207, 215, 217-218)
- **Preconditions:** S09 TEST CONFIRMED.
- **Confirmation:** the bar that confirms No Supply (close above the test bar's high), or a bullish SIG within 3 bars of the test bar (p.218).
- **Entry:** a buy-stop at the trigger high + 1 tick, valid 2 bars. Variants: market; a limit at 50% of the trigger bar.
- **Stop:**
  - WIDE (default) = low_s − buffer;
  - TIGHT = min(trigger low, L_T) − buffer.
- **Targets:** X02, TP1 = CREEK. rr_min as in E01.
- **Short mirror:**
  - a UTAD test with high < the UTAD high, a No Demand bar, volume < the UTAD's, and a bearish SIG trigger;
  - stop above the UTAD high (wide) or above the SOW bar (tight).
  - The book prefers waiting for this test to shorting the UTAD bar itself (p.152).
- **Invalidation:**
  - before the fill: a close below low_s;
  - after the fill: the stop, an S12 failure, or T_d.
- **Extra comparisons:** WIDE against TIGHT; SIG trigger against close-above-test; E02 against E01 on the same structures.

**WYK-E03: Phase D entries inside the range** (p.201-203, 207, 218-219)
- **Preconditions:** state D, with price still below CREEK.
- **Triggers, the first of:**
  - (a) a bullish SIG whose commitment level is an internal confirmed pivot below CREEK. Buy-stop at the SIG high; stop = min(SIG low, last confirmed swing low) − buffer.
  - (b) a minor spring in the middle third of the range, above the test low. Entry as in E01/E02; stop below the minor-spring low.
  - (c) a child-timeframe re-accumulation reaching child D or E inside the range. Entry on the child's E04 trigger; stop below the child structure's low.
- **Targets:** TP1 = CREEK; runner TP_proj.
- **Filter:** RR_net to TP_proj ≥ rr_min and RR_net to CREEK ≥ 1.0.
- **Invalidation:** a close below ORIGIN; the stop; S12 failures.
- **Short mirror** in a distribution Phase D.
- **Reporting:** count each move once when pooling with E04.

**WYK-E04: break test, BUEC/LPS long and FTI/LPSY short** (highest priority; p.40-41, 44-45, 59, 130-131, 170-171, 203-204, 207, 215, 220, 226)
- **Preconditions:** an S11 confirmation trigger in D_ACCEPTED, or its distribution mirror under a broken ICE. This is the **only** entry for structure #2.
- **Confirmation:**
  - long: the S11 trigger bar (a bullish SIG, a bullish RoM-L or a confirmed No Supply);
  - short: a bearish SIG closing below the low of the last bullish SIG (p.215), or a confirmed No Demand.
- **Entry:** a buy-stop at the trigger high + 1 tick. Variants: market, limit.
- **Stop** (p.220):
  - long: min(trigger low, Lp, CREEK) − buffer. Variant SL_MID = mid (p.130-131);
  - short: max(trigger high, LPSY high, ICE) + buffer.
- **Target:**
  - pre-registered: the book's TP_proj = CREEK + 1.0·Hgt;
  - scaled variants h_proj ∈ {0.5, 0.65, 0.8} (Bulkowski's warning);
  - liquidity targets (X02c) and P&F targets (X03) as separate trials.
- **Confluence variant** (p.226): the trigger bar's extreme comes within 0.1·ATR of the range VPOC, the session VWAP or the weekly VWAP, and the stop also lies beyond that level. A separate trial.
- **Invalidation:**
  - before the fill: an S11 cancel, or a close below CREEK − c_re·ATR;
  - after the fill: the stop, S12 re-entry acceptance, or an X02 exit.
- **Baseline:** "Donchian breakout, then first pullback" (T162 family) with identical stops and targets.

**WYK-E05: Phase E continuation** (p.131, 148, 153, 204-207)
- **Preconditions:**
  - state E or E_UNCONFIRMED, with the G01 latch in the trade direction;
  - the high since the breakout < TP_proj, because the book postpones entries once targets are covered (p.131). Tested with this condition on and off.
- **Triggers:**
  - (a) a pullback containing at least one No Supply bar, followed by a bullish SIG. Buy-stop at the SIG high; stop = pullback low − buffer.
  - (b) **ordinary shakeout:** a break of the pullback's last confirmed swing low by more than 0.05·ATR, a close back above it within K bars, and pen ≤ a_os = 1.0 (0.3-1.5). Volume is free per the book; a low-volume version is a separate trial. Entry and stop as in E01, below the shake low.
  - (c) a child-timeframe re-accumulation reaching child D or E.
- **Adding:**
  - each fill is a separate position under the Risk Engine's per-symbol cap;
  - allowed only while every open position on the symbol has its stop at or beyond breakeven plus fees;
  - never averaging down (M§26);
  - tested only after the no-add version passes (the BATCH-1 T162c rules).
- **Invalidation:** an opposite Phase A on the trading timeframe (S03 + S04 confirmed) exits everything (X02e); the stop; the time stop.
- **Short mirror** in a bearish E.

**WYK-E06: Phase B edge fade** (default OFF; p.122, 198)
- **Preconditions:** state B or B_MATURE, no C_SHAKE candidate active, and range class not UNDETERMINED (a variant drops this filter).
- **Zone:** within 0.2·Hgt of BOTTOM_INNER (long) or TOP_INNER (short).
- **Trigger:** a RoM-L toward the other edge, or a child reversal structure reaching child D.
- **Entry:** a stop order at the trigger bar's extreme.
- **Stop:** beyond the lowest low in the zone − buffer.
- **Target:** mid (variant: the opposite inner bound − 0.1·Hgt).
- **Cancelled** by any S08 candidate or acceptance beyond a bound.
- **To be kept,** it must beat the same fade on fallback Donchian boxes and the T069 z-score reversion after costs out of sample.

**WYK-E07: climax-to-AR scalp and AR-to-ST counter trade** (default OFF; p.105, 116)
- **(a) Climax scalp:**
  - trigger: within 3 bars of the climax extreme, a bullish RoM-L;
  - entry: a buy-stop at the RoM bar's high;
  - stop: SC_LOW − buffer;
  - exit fully at the AR end (a bearish RoM-L) or at SC_LOW + 0.5·k_ar·ATR, whichever comes first. Never held into Phase B.
  - **Studied together with T056.**
- **(b) AR-to-ST:**
  - in state A2, a child-timeframe distribution reaching child D at the AR top;
  - short with the child's E04 trigger;
  - stop = AR_HIGH + buffer;
  - target = the top of the ST zone.
- **Test:** CM-1 with at least ×2 slippage (×10 in the crash replay) and a FORCED_CLIMAX split. A small sample is reported as INCONCLUSIVE, never tuned.

### 6.6 Management

**WYK-X01: stop placement and protective orders** (ALREADY PLANNED; p.95-96, 139-140, 170-171, 212-213, 216-220, 226)
- **Placement.** The stop goes where reaching it means the scenario has failed: beyond the trigger bar's far side AND the structural level, plus the buffer.

| Entry | Stop |
|---|---|
| E01 spring | low_s − buffer |
| E01 upthrust | high_u + buffer |
| E02 | WIDE low_s − buffer, or TIGHT min(trigger low, L_T) − buffer (mirror for the UTAD test) |
| E03 | below the minor structure's or minor spring's low |
| E04 BUEC | min(trigger low, Lp, CREEK) − buffer |
| E04 FTI | max(trigger high, LPSY high, ICE) + buffer |
| E05 | below the pullback or shake low |
| E06, E07 | as stated in those rules |

- **Confluence variant:** the stop also lies beyond the rejected VPOC or VWAP.
- **Orders:**
  - entry, an exchange-side STOP_MARKET (reduceOnly/closePosition) and the take-profit are all defined before entry;
  - the protective orders go out immediately on fill, so a dropped home link never leaves an unprotected position;
  - stops are only ever tightened;
  - no stop sits exactly at an obvious level without the buffer (T031).

**WYK-X02: exit hierarchy** (LAB; p.59, 130-131, 196-197, 220-226)
- Evaluated at each close; the first exit hit wins. Inside a bar, the stop is assumed first (CM-1).
  - (a) **TP1** for Phase C and in-range Phase D entries: CREEK − 0.1·ATR (p.130). Close a fraction f1 = 0.5 (0.3-1.0) and move the stop to breakeven plus fees (a tightening).
  - (b) **TP_proj** = CREEK + h_proj·Hgt: h_proj = 1.0 pre-registered, scaled variants 0.5-0.8.
  - (c) **Liquidity target:** the nearest untouched confirmed swing high on the HTF (fractal p = 3) above entry + 1R. It replaces TP_proj when nearer. A zone is "touched" at the first bar that covers it; new pivots join only once confirmed.
  - (d) **Climactic exit** (p.222): a bar meeting S03 form b or c in the trade direction at a new L_ext-bar extreme exits the rest at the next open (variant: reduce by half).
  - (e) **Opposite Phase A** (p.223): an opposite climax candidate followed by AR confirmation on the trading timeframe; exit at the next open.
  - (f) **Structure failure** per S12; exit at the next open even if the stop was not hit.
  - (g) **Time stop:** T_max = max(50, 2 × structure length in bars), search 1-4×.
- **Trailing stop:** OFF by default (p.220-221). The variant trails behind confirmed swing lows, or uses an additive TRAILING_STOP_MARKET that never replaces the fixed stop (T006).
- **Test:** with entries held fixed, compare (a)+(b), (a)+(c), (b) alone, X03 targets, the trailing variants and a time-only exit, out of sample with funding included. Report net R, MFE capture and holding time.

**WYK-X03: P&F cause-count targets** (LAB, lowest priority; p.56-59, 221)
- **Chart:** P&F built from closed bars, high-low method.
- **Pre-registered variant,** chosen before any result is seen: box = 1% of price at the range start, reversal r = 3, multiplier m = 3 (the chart's arithmetic, p.57). Everything else is a sensitivity run:
  - box 0.5-3% or 0.5·ATR;
  - m = 1 (the text);
  - the endpoint choices.
- **Count:** N_col = columns from the column holding the LPS (S11 Lp) back to the column of the PS if one was labelled at ST confirmation, otherwise the SC (p.57-58).
- **Targets (long):**
  - CLASSIC = Lp + N_col·box·m;
  - MODERATE = low_s (or SC_LOW) + N_col·box·m;
  - CONSERVATIVE = separate counts per phase segment, each added to Lp.
  - Distribution targets are **subtracted** (the text says "added").
  - Re-accumulation counts LPS → automatic reaction; redistribution counts LPSY → automatic rally.
- **Use:** only for E04 and E05, because the LPS does not exist yet when E01-E03 enter.
- **Test:** P(target before stop) and net R against TP_proj (scaled), against random placebo targets drawn from the same distance distribution, and against a fixed 2R, with deflated statistics. Keep it only if it beats both TP_proj and the placebo out of sample.

**WYK-X04: cause and effect** (LAB research; p.34, 54-55, 73, 81, 182-183)
- **Cause metrics,** all known at the acceptance bar: dur_A, dur_B, dur_C, dur_total, Hgt/ATR, N_col, vs, and urgency = 1 if dur_B < max(dur_A, dur_C).
- **Effect:** the maximum favourable excursion from CREEK, in ATR and %, until an opposite Phase A or T_eff = 3 × dur_total bars. Research only.
- **Hypothesis:** Spearman rho(effect, cause) > 0.
- **Test:** block-bootstrap CI and walk-forward sign stability, controlling for Hgt/ATR, the volatility regime and the BTC trend. Measure only from the acceptance bar.
  - If it holds, cause metrics may scale h_proj.
  - If not, it is REJECTED for target sizing.

### 6.7 Gates

**WYK-G01: context gate and bias latch** (LAB; p.15-16, 34, 56, 79, 189-193, 206-207, 236)
- **HTF state** from S12 on HTF(T):
  - TREND_UP or a bullish D_ACCEPTED, E or E_UNCONFIRMED: Wyckoff plans on T may go **long only**;
  - mirror for shorts;
  - A1, A2, B, B_MATURE or C_SHAKE: only the direction of the trading-timeframe structure's resolution is allowed;
  - NEUTRAL, RANGE_UNDETERMINED or V_REVERSAL: the trading timeframe decides alone.
  - On a conflict the HTF wins.
- **Latch.** After E in one direction, only that direction is allowed until an opposite Phase A completes (A2) on the same timeframe.
- **NO_TRADE** for Wyckoff plans when the trading-timeframe state is NEUTRAL, RANGE_UNDETERMINED or V_REVERSAL, or before Phase C/D evidence.
- For other plan families it is a feature only. It never loosens a Risk Engine limit.
- **Test:** ablation (no gate, HTF only, latch only, both) and the opportunity cost of removed trades.

**WYK-G02: PS/climax warning gate** (LAB; p.97, 105)
- **Trigger:** a PS or climax candidate in TREND_DOWN.
- **Block:** new Wyckoff-family shorts on that symbol, on the same and lower timeframes, until the climax hypothesis is cancelled or the structure resolves bearish.
- **PROTECT signal** for open shorts: take partial profit f_p = 0.5 (0-1), or tighten the stop to the last confirmed swing high + buffer.
- Mirror in TREND_UP.
- It never blocks a reduce, a close or a tightening stop.
- **Test:** the counterfactual net R of blocked entries, and PROTECT on against off.

**WYK-G03: volume-data validity gate** (ADOPT; p.47-53, 61, 227-228, 235-236)
- **NO_TRADE** for every rule that uses volume (F02-F06, S03-S11, E01-E07) when any of these hold:
  1. a gap in kline open times inside the longest lookback, or a stream reconnect not yet reconciled by a REST backfill;
  2. zero-volume bars make up more than 2% of the last N_v bars;
  3. V_t > 50 × median with spread_rel < 1 (a possible bad print, flagged ANOMALY until reviewed);
  4. fewer than max(N_v, L_tr) + 200 bars since listing;
  5. the symbol is not TRADING, or is inside a maintenance window;
  6. on TradFi perpetuals, bars outside the underlying session (per `tradingSchedule`) are excluded from the medians and from event detection;
  7. on quarterly delivery contracts, the final 172,800 s before delivery (PLAN D-05) are excluded, and no structure carries across a contract roll;
  8. **(added)** the first 7 days after listing, and the time after a delisting announcement.
- **Features, not blocks:** FORCED_CLIMAX, taker_share extremes, vr_mkt, and flags for known fee or promotion changes (dates UNVERIFIED).
- **Recovery:** the gate clears automatically when the checks pass again, and S12 replays from the last good state.

**WYK-G04: position handling** (ALREADY PLANNED; p.18-19, 26, 212-214)
- **Size** = risk_budget / |entry − SL|.
- **risk_budget** = equity × min(the user-owned `max_risk_per_trade_fraction` RK-L01, 0.01 from the book) × the Risk Engine's downward-only multipliers.
  - RK-L01's proposed paper value is 0.005 (`.cache/p4-design/PLAN.md:1262`). The user sets the real values before PAPER-to-SHADOW (`docs/spec/user-decisions.md:23`).
  - The book's 1% can only lower the risk, never raise it.
- **Net R:R** = (|TP − entry| − c)/(|entry − SL| + c), where c is the CM-1 round-trip cost per unit, including expected funding over the expected hold. Reject the plan if it is below rr_min = 1.5 (1.0-3.0).
- **Further rules:**
  - no averaging down;
  - one side per symbol (hedge mode is refused);
  - entry, stop and target are declared in the plan, so the Risk Engine can veto.

### 6.8 Cost model CM-1

- **Fees:**
  - the taker fee from `commissionRate` on every taker fill (market, stop-entry, stop-loss). The regular-tier example is 0.05%; the account's tier is UNVERIFIED (T039);
  - the maker fee only on limit fills, and a limit counts as filled only if price trades through it by at least 1 tick.
- **Slippage:**
  - the T012 book-walk model;
  - without book history, by bucket: BTC/ETH 1 bp; top-50 5 bps; median perpetual 12 bps; tail 30+ bps;
  - size-aware or stress slippage on SIG, shake and climax bars.
- **Stops:** filled at the worse of the stop price and the next bar's open, plus 2× slippage (10× in the crash replay).
- **Funding:**
  - at every funding timestamp held, P&L −= side × notional × the historical fundingRate (COIN-M in coin, converted at mark);
  - quarterly contracts have no funding and close at the D-05 cutoff.
- **Latency:** orders are placed at bar close + 1 s (the router's round trip is about 0.29 s, plus processing). A stop-entry whose trigger has already been crossed fills at the next price plus slippage.
- **Inside one bar,** the stop is assumed first. An entry and stop in the same bar count as stopped if the bar's range reaches the stop after the trigger.

### 6.9 Validation protocol VP-1 (with the skeptic's corrections)

1. **Point-in-time engine.** The truncation-invariance leakage test is mandatory: state and features at t, computed from data[:t], must equal those computed from the full series at 1,000 random (symbol, t) points. Only candidate states feed entries; a final name never does (PS, climax, spring, LPS_C, ACCUMULATION; p.98-103, 142, 201, 235-236).
2. **Universe:**
   - all USD-M perpetuals with at least 18 months of klines;
   - COIN-M and TradFi perpetuals reported separately. TradFi perpetuals are INSUFFICIENT DATA for 4h/1d structures for now.
   - **Survivorship:** delisted symbols are missing from the live universe (T050). Their data.binance.vision files need the user's approval file by file; until then, accumulation-long results are labelled as biased upward.
3. **Walk-forward:** rolling, 12 months train and 3 months test in 3-month steps. The last 9-12 months are held out untouched.
4. **Statistics:**
   - net R expectancy with a block bootstrap by calendar week across symbols, because symbols co-move with BTC;
   - deflated Sharpe and PBO (CSCV) over the whole trial count;
   - at least 200 OOS trades per rule and timeframe, otherwise INCONCLUSIVE, with no further tuning.
5. **Twins and placebos:**
   - a price-only twin with every volume condition removed;
   - a shuffled-volume twin (one-day blocks permuted within the symbol);
   - random entries matched on symbol, hour, volatility and holding time;
   - the T162 Donchian baseline with identical stops and targets;
   - the BATCH-1 benchmarks (cash, buy-and-hold, short-and-hold).
6. **Synthetic null:** run S01/S12 on GARCH and stationary block-bootstrapped series of price and volume together, and report how often full structures and springs appear by chance. Not GBM, which has no volatility clustering.
7. **Bar alignment:** rebuild 4h and 1d bars with 1-3 h offsets; results that move are fragile.
8. **Base rates:** report the unconditional frequency of every primitive (SIG, No Supply, spring candidate) and its lift over random bars in the same location and state.
9. **Purging:** purge and embargo overlapping labels (S07, X04).
10. **Splits:** by year 2019-2026 (the years of venue-share drift), by regime (BTC trend and volatility), by liquidity bucket and by family (USD-M, COIN-M, TradFi).
11. **Crash replay:** 2020-03-12, 2021-05-19 and 2025-10-10 (T079, T011).
12. **Reports:** a funnel for every state transition, plus the BATCH-1 profit-concentration report.
13. **PAPER:** a shadow run before any live use. The Risk Engine and the user's limits are unchanged.

### 6.10 Parameter discipline, Lab order and the proposed TRIAGE id

- **Parameter discipline.** The rules carry about 60 parameters.
  1. Run S12 with defaults only first: funnel and leakage tests, no tuning.
  2. Then pre-register a grid of at most 6 searched parameters per stage.
  3. Every run, variant and child-timeframe check goes into **one Wyckoff family ledger**, with deflated Sharpe and PBO computed over it.
  4. k_zz is frozen before any E rule is fitted.
  5. Self-adjustment (the learning plan) may tune only pre-registered parameters, and only through the Lab and PAPER gates, never a hard limit.
- **Lab order:**
  1. S12 engine with the leakage test and funnel;
  2. E04;
  3. E02;
  4. E01;
  5. E05;
  6. E03;
  7. the X02 exit comparison;
  8. X04, X03, S13 and F07;
  9. E06 and E07 last (E07(a) inside the T056 study).
- **Proposed TRIAGE id: T163, the Wyckoff structure family.** It covers the S12 engine, entries E01-E05 and exits X02.
  - Tier 1, because klines, continuousKlines and fundingRate are enough.
  - FORCED_CLIMAX and exact aggTrade profiles are Tier 2 (they need our own recordings or Q6 dumps).
  - Renumber at the cross-batch merge if an earlier batch claims T163.
- **New grammar primitives** for LR 6.1: `sig_bar`, `rom`, `test_bar`, plus state predicates on S12. Adding them is a human-approved software release.
- **Data:**
  - build 15m-1d bars from 1m klines instead of adding about 3,300 streams;
  - a full 1m backfill for every symbol (for F08) needs recorded data or Q6 approvals, because of request-weight cost.

---

## 7. Features the brains get

Nothing below can open a trade or raise size. Each feature reaches the brains' prompt only after the test named in the table. Until then it is computed and stored, so the tests can use live recordings, but it is not shown.

| Feature | Rule | Label in the prompt | Shown to the brains when | Never used for |
|---|---|---|---|---|
| Confirmed swing points with both timestamps; HH/HL trend label | F01 | DATA | After the Phase 12 truncation test | A trigger; size |
| Swing strength score, shortening-of-thrust flag | F01 | HEURISTIC | After the F01 information test passes | A trigger; size |
| Bar effort/result class with its resolution bar; vr, vr_mkt, taker_share | F02 (T058) | DATA (class), HEURISTIC (meaning) | On the T058 schedule; the sign comes from T058's estimate | Assuming continuation or reversal |
| Wave volume, absorption flag, dominance flip | F03 | HEURISTIC | After the F03 ablation passes | A trigger; size |
| Volume-validity flags, FORCED_CLIMAX | G03, S03 | DATA | Immediately (Phase 3/10 gate) | Anything except blocking or flagging |
| VPOC, naked VPOC, value area, session/weekly/monthly VWAP | F08 (T083) | DATA (levels) | On the T083 schedule | Assuming that levels "attract" price |
| Fallback range box (RANGE_UNDETERMINED) | S01 | DATA | After the leakage test | A Wyckoff entry |
| Wyckoff state per symbol and timeframe, the event list with confirm bars, range bounds, Creek/ICE | S12, S01-S11 | HEURISTIC | After the leakage test and funnel report pass | A trigger, until an E rule passes LAB_to_PAPER |
| HTF bias latch; PS/climax warning | G01, G02 | HEURISTIC | With S12 | Loosening any limit |

**The brains' role with Wyckoff setups** follows the metalabeling framing adopted in BATCH-1 (CHAN2E-01):
- The brains decide whether to take, skip or shrink the next trade of a **named, validated** setup (for example T163-E04 on 4h). They never call schematics themselves.
- A plan that names a Wyckoff pattern with no validated rule behind it becomes NO_TRADE.
- **Plan template** (B7P3-10), written in this order:
  1. context (HTF state);
  2. structure (state and events);
  3. location (zone);
  4. trigger (rule id);
  5. entry, stop and target;
  6. invalidation;
  7. expected hold.
- **Background cards** in `cards-batch-7.json` give the glossary, the trap anatomy, the retroactive-label lesson and the evidence grade.

---

## 8. What must not be trusted

1. **"A century of use has proven it"** (p.36) and the biography's return claims: no records, survivorship.
2. **"Every significant trend is preceded by a shake"** (p.136): no sample, selection bias.
3. **"Phases give higher-probability scenarios"** (p.178-179) and "V-turns are not the norm" (p.194): asserted only. V-turns may be common in liquidation-driven crypto.
4. **Climax volume read as professional buying** (p.94, Williams): perpetual climaxes are often forced liquidations or exchange stress.
5. **"Harmony means continuation, divergence means reversal"** as a universal rule (p.62): the sign depends on liquidity and trader motive.
6. **"Falling range volume means accumulation"** (p.76): practitioner data suggest most rectangles show falling volume anyway, and rising volume does better.
7. **The full 1:1 range projection as a sure target** (p.59, 131): the measure rule works better scaled down (Bulkowski, to be checked in batch 8).
8. **P&F cause counts:**
   - there is no accuracy test;
   - the author rejects them;
   - the only example was drawn after the targets were passed (re-checked);
   - box, reversal, multiplier and endpoint choices create a garden of forking paths.
9. **"Targets are met because algorithms use the same premises"** (p.59): no data.
10. **VPOC and VWAP "magnets"** and liquidity zones as places big traders "must" visit: untested, and intent cannot be verified.
11. **"Wyckoff's favourite entry"** as a sign of quality: an anecdote. It is tested first only because the most structure is visible to its left.
12. **Every threshold in the WYK rules:** the book has none. All are ours and must be fitted.
13. **Any final label** (PS, climax, spring, LPS of Phase C, ACCUMULATION) **used as an input at an earlier bar:** look-ahead, as the book's own BTC case shows (p.235-236).
14. **The case studies** (p.229-242) as evidence: seven hand-picked charts from stocks, FX and one spot BTC chart, none on 24/7 perpetuals with funding and liquidations.
15. **Binance volume as absolute "smart money" evidence:** a single venue, with a drifting share and possible inflation. Use it only relative and within-symbol, and only where it beats a price-only twin.
16. **Anything from this book as a reason to raise size or loosen a limit.** Nothing here may do either.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-7.json`, 55 cards, valid JSON.
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on every STRATEGY-LAB CANDIDATE card.
- **What `evidence_quality` grades:** how well the card's own main claim is supported.
  - **strong:** a direct reading of the text, arithmetic, or an established method;
  - **moderate:** a sound argument with some outside support;
  - **weak:** assertion, anecdote or hindsight charts.
  - No card is evidence of profit on Binance futures.
- **Cards per verdict:** ADOPT 3, ALREADY PLANNED 6, STRATEGY-LAB CANDIDATE 30, KNOWLEDGE ONLY 11, REJECT 5.
- **Rule cards (36):** WYK-F01 to F08, S01 to S13, E01 to E07, X01 to X04, G01 to G04. Each item whose "Where it fits" column names a rule is covered by that rule's card.
- **Item cards (19):**
  - WMD1-META-01 (also covers B7P3-01);
  - WMD1-CLAIM-01;
  - WMD1-PRIN-02;
  - WMD1-SD-01 (also covers SD-04);
  - WMD1-SD-02;
  - WMD1-ACC-02 (also covers DIS-01);
  - WMD1-ER-02;
  - WMD1-PF-03;
  - W7P2-04;
  - W7P2-05;
  - W7P2-40;
  - W7P2-73;
  - B7P3-09;
  - B7P3-10 (also covers B7P3-48);
  - B7P3-12;
  - B7P3-17;
  - B7P3-36 (covers the case studies B7P3-36 to -43 except -40);
  - B7P3-40;
  - B7P3-49 (also covers W7P2-75).
- **Background-only items with no card:** WMD1-PSY-01, WMD1-SIG-01, WMD1-PRIN-03, WMD1-PRIN-05, WMD1-ACC-01, WMD1-DIS-02, W7P2-25, W7P2-45. Their content is either common knowledge or already inside a rule card.

## 10. Notes, corrections and requests

- **Corrections.**
  - The reviewers' "0.5% risk per trade" is the Phase 4 plan's *proposed paper* value. G04 now names RK-L01 and the user's own numbers.
  - Three state-machine choices were pinned by this writer for determinism (marked "writer's pin" in 6.1):
    - at most one transition per bar;
    - how V_REVERSAL is told apart from a sideways drift on the AR and ST timeouts;
    - how E ends when the trend reverses without a Phase A.
- **Merge pending.**
  - When BATCH-2 (Holmes), BATCH-5 (Weis) and BATCH-6 (Williams) are written, re-check the table in 6.2 with page citations, and settle the five author differences: climax without volume, ST undercut, low-volume breakout, shakeout volume, and fixed against ATR wave reversal.
  - Batch 8 (Bulkowski) should check the rectangle volume trend and the measure-rule hit rates (sections 4.3, 8).
  - The user plans one merged canonical rule set after the last batch; this file is written to slot into it.
- **Prerequisites before any E rule can be simulated:**
  - Phase 5 support for conditional stop-entry orders (`/fapi/v1/algoOrder`);
  - the new grammar primitives (human-approved release);
  - our own forceOrder and aggTrade recordings for the Tier 2 parts (D19 extension);
  - Q6 approvals for any data.binance.vision file.
- **Reviewers' outside sources,** listed by the skeptic and not re-fetched by this writer:
  - Lo, Mamaysky & Wang, NBER w7613;
  - Savin, Weller & Zvingelis 2007;
  - Anderson & Faff 2008 (Western Sydney University repository);
  - Sullivan, Timmermann & White 1999;
  - Bajgrowicz & Scaillet 2012;
  - Hudson & Urquhart 2021;
  - Osler, NY Fed Staff Reports 125 and 150;
  - Chung & Bellotti, arXiv 2101.07410;
  - Campbell, Grossman & Wang 1993;
  - Llorente et al., NBER w8312;
  - Bianchi, Babiak & Dickerson 2022;
  - Balcilar et al. 2017;
  - Makarov & Schoar 2020;
  - Cong et al., NBER w30783;
  - Bulkowski's rectangle-bottom and measure-rule pages (thepatternsite.com);
  - CCData Exchange Review March 2023;
  - CoinGlass 2025 data via Cointelegraph.
  - The skeptic reports that one WebFetch of the NBER w7613 PDF left a copy in that session's tool-results folder, outside the project.
- **Files.** Only `BATCH-7.md` and `cards-batch-7.json` were written, both under `.cache/knowledge/`. One page image was rendered into the session scratchpad for the AAPL check. No product file was edited, no git command changed anything, and nothing was downloaded.
