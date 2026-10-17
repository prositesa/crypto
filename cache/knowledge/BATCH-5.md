# Knowledge batch 5: Weis, *Trades About to Happen* (Wyckoff and Weis waves) judged against our bot

- **Date:** 2026-10-15.
- **Source.** David H. Weis, *Trades About to Happen: A Modern Adaptation of the Wyckoff Method*, Wiley Trading, 2013, foreword by Dr. Alexander Elder (ISBN 978-0-470-48780-8).
  - Identity confirmed by all three readers: the title and copyright pages (part 1), the running text and "my own wave chart, called the Weis Wave" (p.128), and the About the Author page (p.199).
  - Private copies are under `.cache/knowledge/sources/batch-5/` as three part files: PDF pages 1-80, 80-160 and 160-222. Each later part repeats the previous part's last page.
  - All 222 PDF pages were read, including every chart figure and caption.
  - Page numbers below are the book's printed numbers. Part 1: printed = PDF page - 18. Part 2: printed = PDF page + 61. Part 3: printed = PDF page + 141.
- **How this was made:**
  - Three readers listed 253 items (69, 108 and 76).
  - A formaliser turned them into 4 primitives and 22 rules (W5-P01 to P04, W5-R01 to R22).
  - A judge and a skeptic each gave verdicts. The skeptic also searched the literature for systematic tests and re-read the pages that carry the weight.
  - This writer reconciled the reviews (section 3) and re-checked p.99 (the S&P upthrust count and the 10-15% size limit) and p.181 (the "17 columns" count and the "all but two counts... unfulfilled" wording). Both match the readers.
- **Card file:** `.cache/knowledge/cards-batch-5.json` holds 48 cards: one per formal rule (26) and 22 item cards. Section 9 lists what has no card and why.
- **Consistency:**
  - TRIAGE.md is unchanged. New family ids are proposed with placeholders only (section 10), because batches 2-4 may already use T163 onwards.
  - BATCH-1.md is respected: its benchmarks, concentration report, freshness checks and the T162 breakout family are used here as baselines.
  - BATCH-2.md (VSA) was not on disk when this was written. The VSA bar rules are meant to share one implementation with W5-P04, W5-R06 and W5-R15 (section 10).
  - Nothing here changes a user-owned limit, raises risk, permits averaging down (M§26) or weakens NO_TRADE on bad data (M§55).
  - Manipulation narratives (the "composite operator", engineered stop runs) are used only to detect and avoid traps.
  - No file outside `.cache/knowledge/` was edited.
- **Copyright:** every summary is in our own words. Quotes are a few words at most. Page numbers let the user check the originals.

---

## 1. Summary

**What the book is.** A practitioner's teaching book on the Wyckoff method by a trader with about 40 years' experience. It covers:
- reading bars (range, close position, volume) in sequence;
- drawing support, resistance, trend and channel lines;
- springs (failed breakdowns), upthrusts (failed breakouts), absorption, shortening of the thrust (SOT), and the change-of-behaviour bar;
- its main contribution: the **Weis wave**, a zig-zag on closes with a fixed reversal size that totals volume and time per price wave;
- point-and-figure and renko charts.

**The honest bottom line.** The book contains **no** trade counts, win rates, costs, out-of-sample tests or failure tallies.
- Every result is a hand-picked chart, annotated afterwards. The author admits drawing lines with hindsight (pp.11-12, 18, 24).
- He says he made no statistical study of a setup he recommends (p.66), and that no precise rule works for spring size (p.74).
- The only counted example in the book argues against the method in uptrends: six of eight S&P upthrusts in 2002-2007 produced only short declines (p.99).
- The skeptic found no peer-reviewed, cost-inclusive, out-of-sample test of Wyckoff springs and upthrusts, Weis waves or VSA. That absence is UNVERIFIED, because paywalled databases were not searched.
- Related research cuts both ways:
  - prices bounce at detected support and resistance more often than chance;
  - but stop orders clustered just beyond those levels make breaks accelerate;
  - in crypto, short-term reversal lives mainly in illiquid coins, while the largest coins show momentum.
- **Evidence grade: LOW as trading evidence, MODERATE as a source of testable hypotheses.**

**What survives costs on Binance futures (hypotheses, not results).**
- The book's intraday tape-reading scale does **not** survive. Its waves were about 2-25 bps of price, while a taker round trip costs about 12 bps on BTC and about 35 bps on a median perpetual at 10k notional. That is 0.4R to over 1R of cost per trade.
- Bar-level setups on 1h and 4h (spring, failed spring/breakdown, breakout test, climax chain) and waves at a coarse scale are the only entry candidates with room for a real edge.
- The most robust value is probably **structure and exits** (change of behaviour, trend-wave shrinkage, climax exits). They add no turnover. They must still beat a plain ATR trail.
- Price structure transfers across venues because arbitrage ties prices. Volume does not transfer in full: Binance is only part of the market. So every volume condition must beat a twin that uses only true range and wave duration.

**What the bot gets from this batch.**
- **5 ADOPT rules, measurement only, no trading authority:**
  1. the Weis wave builder (W5-P01), with the book's own worked example as a golden test;
  2. hour-of-week and same-scale volume normalisation (W5-P02);
  3. frozen, versioned trading ranges that are never redrawn (W5-P03);
  4. shared bar primitives, one implementation with batch-2 VSA (W5-P04);
  5. a venue-independent proxy twin plus a volume integrity gate (W5-R22).
- **Item-level ADOPTs** add a structure-versioning leakage canary (W5P1-09) and a bar-boundary robustness row for every close-based rule in a 24/7 market (W5P1-69).
- **16 STRATEGY-LAB CANDIDATE rules.** Four entries are pre-registered as primary tests: spring, its "follow the break" twin, breakout test, and post-CoB wave entry at a coarse scale. Three exits are primary on fixed entry sets. The rest are counted exploratory trials. None may trade before the full pipeline, a final holdout that includes 2025-10-10, and PAPER.
- **3 rules ALREADY PLANNED** (effort versus result T058/T036; leader context T007/T032; net taker flow T068) and **2 KNOWLEDGE ONLY** (the two-bar grammar; P&F and renko counts).

**Items (253):** ADOPT 22, ALREADY PLANNED 27, STRATEGY-LAB CANDIDATE 142, KNOWLEDGE ONLY 54, REJECT 8. Most lab-candidate items are examples of the 16 lab rules and are tested inside them, not separately.

---

## ملخص للمستخدم

- **الكتاب:** هو كتاب David Weis «Trades About to Happen» (دار Wiley، 2013)، وهو طريقة وايكوف بصياغة حديثة. قرأنا الأجزاء الثلاثة كاملة، كل الصفحات وكل الرسوم.
- **محتواه:** قراءة الشموع والحجم، والـSpring (كسر وهمي للدعم ثم عودة)، والـUpthrust (اختراق وهمي للمقاومة ثم هبوط)، والامتصاص، وقِصَر الدفعة، وموجات Weis التي تجمع الحجم والزمن لكل موجة سعرية.
- **الدليل ضعيف:** لا يقدّم الكتاب أي إحصاءات أو اختبار. كل أمثلته مختارة بعد وقوع الحركة، والمؤلف يعترف بأنه يرسم الخطوط بأثر رجعي. لم نجد أي دراسة علمية تثبت ربح هذه الطريقة بعد الرسوم.
- **ما أضفناه للبوت:**
  - أدوات قياس فقط، لا تفتح صفقات ولا ترفع المخاطرة: بناء موجات Weis بلا نظر إلى المستقبل، ونطاق تداول مجمّد لا يُعاد رسمه، وفحص جودة الحجم يعطي NO_TRADE عند البيانات المعيبة.
  - 16 قاعدة دقيقة تدخل مختبر الاستراتيجيات، أهمها: الـSpring، والكسر الحقيقي للدعم، واختبار الاختراق، والدخول بعد «تغيّر السلوك» على موجات كبيرة، وقواعد خروج من الموجات.
- **التكلفة:** قراءة الشريط بالدقيقة كما في الكتاب لا تصمد أمام رسوم Binance، لأن موجاته صغيرة جداً (2 إلى 25 نقطة أساس فقط). الأمل في فريم الساعة والأربع ساعات، وفي استخدام الموجات للخروج والسياق.
- **الحجم:** حجم Binance جزء من حجم السوق فقط، لذلك يجب أن يتفوق كل شرط حجم على نسخة تعتمد المدى والزمن فقط.
- **قبل أي تداول:** لا تتداول أي قاعدة قبل اجتياز الاختبار التاريخي، ثم الاختبار خارج العينة، ثم فترة محجوزة تشمل انهيار 2025-10-10، ثم التداول الورقي.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة، ولا شيء يضمن الربح.

---

## 2. Verdict counts (final)

| Verdict | Part 1 | Part 2 | Part 3 | Items total | Rules (26) |
|---|---|---|---|---|---|
| ADOPT (measurement, normalisation, structure object, data gate or report row; only adds context or holds a candidate back) | 4 | 5 | 13 | **22** | **5** (P01-P04, R22) |
| ALREADY PLANNED | 8 | 11 | 8 | **27** | **3** (R06, R18, R19) |
| STRATEGY-LAB CANDIDATE (backtest, OOS, final holdout and PAPER before any trade) | 31 | 68 | 43 | **142** | **16** |
| KNOWLEDGE ONLY | 24 | 21 | 9 | **54** | **2** (R13, R20) |
| REJECT | 2 | 3 | 3 | **8** | 0 |
| **Total** | **69** | **108** | **76** | **253** | **26** |

The 142 lab-candidate items are not 142 strategies. Each maps to one of the 16 lab rules (section 5 says which), and its conditions became a parameter, flag or variant of that rule.

## 3. Where the reviews disagreed, and the final call

| Item or rule | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| W5P1-02 foreword: springs work on every timeframe | KNOWLEDGE ONLY | REJECT | **REJECT** | Its only content beyond W5P1-07/08 is an untested fractal claim. Costs do not scale with timeframe. No card |
| W5P1-09 hindsight lines | ADOPT | ALREADY PLANNED | **ADOPT** | LR 6.4 and the batch-1 canary cover features. Versioning range, line and level objects by valid-from bar, with a canary on them, is new |
| W5P1-16 channel overshoot as overbought; W5P1-20 reverse-line overshoot | STRATEGY-LAB | REJECT (the claims) | **STRATEGY-LAB (Tier 3 screen only)** | Both agree the features may be screened in R16. The superiority claims are never cited |
| W5P1-60 true range as a volume proxy | ADOPT | ALREADY PLANNED | **ADOPT** | The twin test it creates (R22) is new to our plan. Both reviewers adopt R22 |
| W5P1-68 part-1 performance evidence | KNOWLEDGE ONLY | REJECT | **REJECT** | Its only possible use is as evidence, and it is anecdotal. It keeps one card, as the "never cite" evidence card |
| W5P2-40 soybean spring gains | KNOWLEDGE ONLY | REJECT | **REJECT** | Gains are measured from final, hindsight starting points after failed attempts |
| W5P2-61 upthrust size limit 10-15% | STRATEGY-LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | A stock rule of thumb. The caps are re-expressed in ATR and range height. The formaliser's 12% daily cap is dropped from R02 |
| W5P3-70 leader chart and follower lag | ALREADY PLANNED | REJECT (as an edge) | **ALREADY PLANNED** | Leader context is T007/T032. The 21-minute lag is a 2012 anecdote and is never cited |
| W5-P04 bar primitives | ADOPT | ALREADY PLANNED | **ADOPT** | MI-F01/F02 do not yet compute CLV, CLV_TR, range classes or inside/outside bars (MARKET_INTELLIGENCE.md lines 211-212). It is a small measurement extension |
| W5-R13 two-bar grammar | STRATEGY-LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | The author says the cases are not templates. Only C4, the key reversal, is tested, as one setting in the batch-3 candlestick family |
| W5-R14 apex sub-rule (W5P1-35, W5P1-36) | STRATEGY-LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | One chart, six conditions. The narrow-range settings stay in the compress_exp/T110 ledger |
| W5-R17 level store | STRATEGY-LAB | ALREADY PLANNED | **STRATEGY-LAB, inside the T083/T029 ledger** | Both require a test against random levels before the brains see it. Axis, crisscross and vertical-zone levels are new types, counted as trials in the existing ledger, not a new family |
| W5-R20 P&F and renko counts (W5P2-95, W5P3-55, W5P3-56) | STRATEGY-LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | No rigorous count test exists, and the book's own record is mixed. Renko and P&F as bar types (W5P3-63) move to T141, ALREADY PLANNED |
| R08 cost floor | 3 x cost_rt | 8 x cost_rt | **8 x** | Keeps cost at or below about 0.125R per trade. The primary test runs at the coarse scale |
| R22 gate | residual z > 6 gates volume | integrity failures only | **Integrity only** | A residual gate would censor the effort-without-result bars that R06 and R15 read |
| R15, R21 event times | at the bar | end of the follow-through window | **End of window** | Otherwise the event uses future bars |
| R10 COUNT_MET exit | kept | removed until counts are measured | **Removed** | Follows the R20 decision |
| Priority order | R01, R02, R04, R15, R08 first | primary: R01, R12, R04, exits R07, R09, R10 | **Skeptic's primary set plus R08 at the coarse scale** | The batch's focus is the Weis wave; one frozen spec at a cost-cleared scale costs one trial. R02 is demoted, since the book's only count shows small payoffs in uptrends |

In the parameter rows (R08 to R10), the Judge column shows the formaliser's specification, which the judge accepted.

---

## 4. The document and its evidence quality

### 4.1 What it is

- **Structure:**
  - Introduction;
  - Ch.1 Where to Find Trades (p.7); Ch.2 Drawing Lines (p.11); Ch.3 The Story of the Lines (p.27); Ch.4 The Logic of Reading Bar Charts (p.47);
  - Ch.5 Springs (p.73); Ch.6 Upthrusts (p.95); Ch.7 Absorption (p.107); Ch.8 Chart Studies (p.117);
  - Ch.9-10 Tape Reading I and II (pp.127, 163), where the Weis wave is built;
  - Ch.11 Point-and-Figure and Renko (p.179); About the Author (p.199); Index (pp.201-204).
- **Data shown.**
  - US stocks, stock-index, bond, currency and commodity futures, and forex, from 1931 to 2012.
  - Bars from one-minute to yearly, from TradeStation and MetaStock, plus hand-drawn charts.
  - Every market shown has sessions, opens, closes, gaps and lunch lulls.
- **Method.** Discretionary. Weis says Wyckoff dropped mechanical methods for judgement, that today's accumulation and distribution schematics were added after Wyckoff's death, and that rigid templates mislead (pp.1-3). Every rule in section 6 is therefore **our formalisation**, not Weis's.

### 4.2 Evidence quality: LOW as trading evidence (about 1 out of 5)

- **No statistics.** There are no trade counts, win rates, expectancy, drawdowns, costs, slippage or out-of-sample tests anywhere in the book.
- **Hindsight.**
  - Lines are placed to "dramatise" failures, read "right to left", with anchors chosen after the fact (pp.11-12, 18, 24).
  - Gains are measured from final entry points after earlier failed attempts (soybeans, p.84).
- **Admitted gaps.**
  - "No statistical study" of the bullish lift-offs he recommends adding to (p.66).
  - No precise size rule for springs or upthrusts (pp.74, 99).
  - SOT guidelines are "not ironclad" (p.174).
  - Absorption is the hardest behaviour to read (p.115).
- **Mixed record where it can be checked.**
  - Six of eight S&P upthrusts in an uptrend gave only short declines (p.99).
  - On one P&F chart, all but two counts were still unfulfilled when written, and one projection missed the low by 8 points (p.181).
- **Strong unquantified claims.** Springs work on every timeframe (p.xii); you can make a living trading them (pp.73, 94); P&F projections have "uncanny accuracy" (p.180); tape study multiplied skill "tenfold" (p.162); the method "works" (p.198). All are REJECTED as evidence.
- **What is solid.**
  - The wave construction is described exactly, with a worked minute-by-minute example (pp.141-143) that we use as a golden test.
  - The author is candid that the method is an art and that turns can come without any signal (p.87).

### 4.3 What the literature says (the skeptic's search)

- **Searched:** arXiv (queries "Wyckoff market" and "volume spread analysis") and web searches for Wyckoff, spring/upthrust, Weis wave and VSA tests.
- **Direct tests: none found** (UNVERIFIED absence).
  - Practitioner sources state that no accepted statistical study exists.
  - Pal 2024 (arXiv 2403.18839) detects Wyckoff phases with neural networks on synthetic data. That is detection accuracy, not predictive or trading evidence, and the "99% accuracy" repeated on blogs traces back to it.
  - Srivastava & Bhattacharya 2018 (arXiv 1812.02527) uses "Wyckoff-like" regimes in a Markov-switching model with no out-of-sample result.
- **Related rigorous evidence, cutting both ways:**
  - Price bounces at statistically detected support and resistance more often than chance (Osler 2000, FRBNY EPR; Garzarelli et al. 2014, Sci. Rep. 4:4487). The bounce probability grows with prior bounces and decays with time (Chung & Bellotti 2021, arXiv 2101.07410). Such levels coincide with order-book depth (Kavajecz & Odders-White 2004, RFS). None of these tests costs.
  - Stop orders cluster just beyond levels and make price accelerate; take-profit orders at round numbers cause reversals (Osler 2003, JF; Osler 2005, JIMF). Fading every breach is therefore not automatically right (TRIAGE T029).
  - Liquidity-driven high-volume moves tend to reverse (Campbell, Grossman & Wang 1993, QJE; Conrad, Hameed & Niden 1994, JF; Llorente et al. 2002, RFS). But abnormal volume also precedes continuation (Gervais, Kaniel & Mingelgrin 2001, JF), and volume added little to automated chart patterns (Lo, Mamaysky & Wang 2000, JF).
  - Trading-range-breakout edges disappeared under data-snooping control (Sullivan, Timmermann & White 1999, JF) and under false-discovery control plus costs (Bajgrowicz & Scaillet 2012, JFE).
  - In crypto:
    - about 15,000 technical rules showed in-sample predictability under multiple-testing control, but none out of sample for Bitcoin (Hudson & Urquhart 2021, Annals of OR 297);
    - short-term reversal is concentrated in illiquid coins, while the largest coins show daily momentum (Zaremba et al. 2021, IRFA 78);
    - reversal returns sit in low-activity pairs (Bianchi, Babiak & Dickerson 2022, JBF 142).
  - P&F trading rules on S&P futures gave mixed results after a bootstrap (Anderson & Faff 2008, IRFA 17).
  - Short candlestick-type patterns showed no value on US stocks (Marshall, Young & Rose 2006, JBF 30).
  - Wash trading averages over 70% of reported volume on unregulated spot exchanges (Cong, Li, Tang & Yang 2023, Management Science). Binance futures volume quality has not been tested directly (UNVERIFIED).

### 4.4 Cost survival on 24/7 Binance futures

Approximate cost of one taker round trip, in units of the initial risk R. ATR levels are typical values, not re-measured here.

| Scale | Typical stop | BTC (about 12 bps round trip) | Median perpetual (about 35 bps at 10k notional) | Verdict |
|---|---|---|---|---|
| The book's intraday waves (bonds 3/32 ≈ 9 bps, S&P 0.50 ≈ 4 bps, Euro 3 pips ≈ 2 bps, copper ≈ 6 bps, 10-cent stock waves ≈ 18-25 bps) | about 1.25 waves | 0.4R to over 1R | well over 1R | **Cannot be copied** |
| 15m bars | about 0.5-0.8% | about 0.15-0.25R | about 0.4-0.7R | Top liquidity tier only |
| 1h bars | about 1-2% | about 0.1R | about 0.2R | Survivable only with a real edge |
| 4h bars | about 2-4% | about 0.05R | about 0.1R | Main candidates |
| 1d bars | about 5-10% | about 0.02-0.05R plus funding | about 0.03-0.05R plus funding | Few events |

- **Single-venue volume.**
  - Binance had about 35% of top-10 derivatives volume in Q1 2026 (CoinGlass) and about 54% of tracked 24 h volume on a May 2026 snapshot (DefiLlama), with spot excluded. Both figures are from the skeptic's search.
  - Whether kline volume includes RPI fills is UNVERIFIED.
  - Price-only structure (ranges, springs, SOT, lines) transfers across venues because arbitrage ties prices; the BTCUSDT index blends 8 venues (T010). Volume-based "effort" is a sample.
  - The taker-side flag in Binance klines and aggTrades is information the book did not have.
- **24/7 market.**
  - There is no natural daily close, no opening range, almost no gaps, and no lunch hour. Thin hours are Asia nights and weekends instead.
  - Rules built on the open, first-hour volume or session gaps are re-expressed (true range, hour-of-week baselines, bar-boundary offset tests) or rejected (`open_loc`, W5P2-84).

---

## 5. Item table (all 253 reader items and all 26 rules)

Page numbers are the book's printed numbers. "Skeptic's warning" is the main reason not to over-trust the item. "R01" etc. means rule W5-R01 in section 6, "P01" means primitive W5-P01. Where an item is fully covered by a rule, its card is the rule's card (section 9).

### 5.1 Part 1: front matter, Introduction, Chapters 1-4 up to p.62 (69 items)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| W5P1-01 | Identity, scope and page mapping (PDF 1, 5-6; p.ix) | KNOWLEDGE ONLY | This header | Part 1: book page = PDF page - 18 | None. No card |
| W5P1-02 | Foreword: trade at the edges of congestion; springs and upthrusts said to work on every timeframe (pp.xi-xii) | REJECT | None | Never cite the every-timeframe claim. Each timeframe is its own trial with its own cost in R | Untested fractal claim; costs do not scale with timeframe. No card |
| W5P1-03 | Skill comes from slow, repeated practice (pp.xii, 2, 4) | ALREADY PLANNED | Point-in-time replay and PAPER (LR 6.2, Phases 12-15) | Replay and paper replace "trained intuition" | Testimony. No card |
| W5P1-04 | The method is discretionary; accumulation/distribution schematics came after Wyckoff (pp.1-3) | ALREADY PLANNED | LR 6.1 closed grammar; brain plan schema | Plans may not use Wyckoff phase labels (Phase A-E, LPS, SOS, schematics) as triggers. A plan cites a W5 rule id or an MI setup id, otherwise NO_TRADE | Every W5 rule is our formalisation, not Weis's rule |
| W5P1-05 | The seven things the method watches (p.4) | KNOWLEDGE ONLY | Brain card (map) | Effort/reward R06; ease and close P04; SOT R05; follow-through R21, R01, R02; vertical zones R04, R17; lines R16 | A programme statement |
| W5P1-06 | Chart reading as a study of force; critical points (pp.4-5) | KNOWLEDGE ONLY | Brain background | No trigger | Rhetoric. No card |
| W5P1-07 | Trades cluster at range edges; follow-through decides breaches (p.7) | KNOWLEDGE ONLY | Brain card; P03 | Range location (outer bands of P03) is context; entries only through W5 rules | "The same on every timeframe" is untested |
| W5P1-08 | Map of action signals around ranges (Figs 1.1-1.2, pp.8-9) | KNOWLEDGE ONLY | Brain card (index) | Spring R01, upthrust R02, test R03, breakout test R04, absorption R11, SOT R05 | One diagram and one chart chosen afterwards |
| W5P1-09 | Lines and ranges are drawn in hindsight (pp.11-12, 18, 24) | ADOPT | Phase 12 leakage canaries (LR 6.4); MI structure objects (P03, R16, R17) | Every range, line and level stores `established_at` and a version and is never redrawn. A canary appends or perturbs future bars and asserts no object established at or before t changes | Measurement only; holds candidates back, never adds risk |
| W5P1-10 | Strong hands: failed breaks of support, lifting supports, closes near highs (pp.11-13) | STRATEGY-LAB CANDIDATE | Phase 15 (R11 conditions 2, 4, 5; R21) | Tested inside R11 and R21 | Two hindsight charts |
| W5P1-11 | Ranges nest inside ranges (pp.12-13) | ADOPT | Phase 10 structure object (P03) | Parent-range link; widths in ATR and percent; context only | None |
| W5P1-12 | Axis line: a level that is both support and resistance (pp.13-14, 27-28) | STRATEGY-LAB CANDIDATE | R17 AXIS, tested in the T083/T029 level ledger | Reaction rate against matched random levels before brains see it | The author says it signals neither buy nor sell |
| W5P1-13 | Three ways a range ends (pp.14-15) | KNOWLEDGE ONLY | Brain card | Mirrored in P03 end conditions and the R14 compression context | None |
| W5P1-14 | Never trade a bare line or level break (pp.11, 15-16, 35) | ALREADY PLANNED | MI-DET02 (close-based, failed on re-entry within confirm_bars) | The same follow-through test is used by R16 LINE_BREAK and R21 | Anecdotal |
| W5P1-15 | Trend-line construction; a line is valid only after the high between its anchors is exceeded (pp.15-17) | STRATEGY-LAB CANDIDATE | Phase 15 Tier 3 (R16); a grammar primitive needs a human-approved release | Lines on confirmed coarse pivots, versioned | Anchor choice is the book's most hindsight-prone step |
| W5P1-16 | Normal channels; a rally above the channel as an overbought reading (pp.17-18, 29) | STRATEGY-LAB CANDIDATE | R16 OB_CHANNEL, Tier 3 screen only | Test against RSI(14) > 70 at equal event counts; at most an exit-tighten input | The "better than mathematical indicators" claim is asserted; never cite it |
| W5P1-17 | Shell Diver: the rally after a demand-line break (p.19) | STRATEGY-LAB CANDIDATE | R16 SHELL_DIVER, Tier 3 | Forward-return test by trend | A teaching metaphor and one chart |
| W5P1-18 | Broadened channels (pp.17, 19-20, 24-25) | KNOWLEDGE ONLY | Brain background | Left out of the first R16 grid | The author concedes it is not quite "legal"; pure curve fitting |
| W5P1-19 | Reverse lines, reverse channels, wedges (pp.20-21) | STRATEGY-LAB CANDIDATE | R16 REVERSE and WEDGE_ACTIVE, Tier 3 | Feature test only | Hand-drawn examples |
| W5P1-20 | Overshoot of a reverse line or channel ends a swing (pp.21-24, 35-36) | STRATEGY-LAB CANDIDATE | R16 REV_OVERSHOOT, Tier 3 screen only | At most an exit-tighten input | "No other break predicts as well" rests on 5-6 hindsight charts; never cite it |
| W5P1-21 | Breadth of reverse-line overshoots (p.21) | STRATEGY-LAB CANDIDATE | R16 BREADTH beside MI-F11 | Test against market drawdown over 1-7 days; if valid, downward-only context | Second-hand mention, no data |
| W5P1-22 | Confluence of lines as a turning zone (pp.23, 29-31, 36) | STRATEGY-LAB CANDIDATE | R17 confluence count, as an ablation inside R01 and R02 | Random-level control | With enough lines some always meet |
| W5P1-23 | False breakouts on either side of a range are low-risk tests (pp.27-28) | STRATEGY-LAB CANDIDATE | R01, R02 | "Low risk" means a near stop, not a high win rate | Osler 2003: stops just beyond levels often make price accelerate |
| W5P1-24 | Overshoot of channel and resistance, no follow-through, weak close (p.29) | STRATEGY-LAB CANDIDATE | R02 with the OB_CHANNEL flag; in CTX UP an exit input only (R10) | | One chart |
| W5P1-25 | Eight-clue ending sequence, soybean oil 2002 (pp.31-32) | KNOWLEDGE ONLY | Brain card (reading example) | Its parts are tested in R02, R04, R05, R11, R14, R16 | One annotated chart |
| W5P1-26 | The higher timeframe sets the bias (pp.32-34, 45-46) | ALREADY PLANNED | MI mtf_alignment; the shared W5 CTX gate | Every W5 entry rule uses CTX (section 6.0) | Weekly and monthly crypto history is short |
| W5P1-27 | Shortening downthrust, narrow stalled bar at support, then a move above its high (pp.34-35) | STRATEGY-LAB CANDIDATE | One R05 counter-trend variant with an R14 narrow-range bar | Stop-entry above the narrow bar's high, counted in the W5 ledger | One yearly cocoa chart |
| W5P1-28 | Semilog distortion: compare ranges in percent or ATR (p.35) | ALREADY PLANNED | MI-F01; P04 | Never compare raw price ranges across price levels | None |
| W5P1-29 | Ice-line break, weak rally, failure (QQQ 2000, pp.37-39) | STRATEGY-LAB CANDIDATE | R15 backbone break; R08 variant C (short); R12 | | One episode |
| W5P1-30 | Low-volume rally retracing under half of a high-volume break (p.37) | STRATEGY-LAB CANDIDATE | R08 variant C; R04 short mirror | | One example |
| W5P1-31 | Major levels keep their memory for years (pp.35-36, 39) | STRATEGY-LAB CANDIDATE | R17 level store, in the T083/T029 ledger | Against matched random levels | Decades-long examples; crypto histories are short |
| W5P1-32 | An apex has no direction of its own (p.39) | KNOWLEDGE ONLY | Brain card; MI compress_exp | Compression gives timing only; direction from trend or internal reading | None |
| W5P1-33 | A gradual advance beats a vertical blow-off (pp.39-41) | STRATEGY-LAB CANDIDATE | R21 trend_quality; R10 VOLUME_CLIMAX | | One monthly silver chart |
| W5P1-34 | Selling climax below a range, lower-volume secondary test, apex (pp.41-43) | STRATEGY-LAB CANDIDATE | R15, then R03 | Crash replays mandatory | Climax-like bars cluster on crash days |
| W5P1-35 | Do not stop-enter the first break out of an apex (pp.43-44) | KNOWLEDGE ONLY | Brain card; R14 reports its results split by apex state (diagnostic, not a trial) | | Author's experience only |
| W5P1-36 | SLB apex entry: effort without result, a demand bar, a low-volume inside drift (pp.43-44) | KNOWLEDGE ONLY | Brain card | Not tested as its own strategy | One chart, six conditions; the author says apexes are rarely this clean |
| W5P1-37 | Minor upthrust inside a narrow range under heavy weekly supply (Home Depot, pp.45-46) | STRATEGY-LAB CANDIDATE | R02 with CTX DOWN; confirmation-volume variant | | One example; the author admits parts looked bullish |
| W5P1-38 | Sequential bar evaluation; the ten two-bar cases are not templates (p.47) | KNOWLEDGE ONLY | R13 card | Framing only | None |
| W5P1-39 | Two-bar case 1: downthrust stalling (p.48) | KNOWLEDGE ONLY | R13 cell C1 | Brain background | Hypothetical bars |
| W5P1-40 | Two-bar case 2: sellers still in control (p.48) | KNOWLEDGE ONLY | R13 cell C2 | Brain background | Hypothetical bars |
| W5P1-41 | Two-bar case 3: narrow bar wholly below the prior low (pp.48-49) | KNOWLEDGE ONLY | R13 cell C3 | Brain background | Its small gap is rare on perpetuals |
| W5P1-42 | Two-bar case 4: key reversal (p.49) | STRATEGY-LAB CANDIDATE | One setting in the batch-3 candlestick/key-reversal family, not a new family | Stop below the reversal bar's low; a close below it invalidates | Batch 1 (BUC-13/14): candle reversals with 1:1 targets failed even without fees |
| W5P1-43 | Two-bar case 5: failed rally; equal closes are not support (p.49) | KNOWLEDGE ONLY | R13 cell C5 | Brain background | Hypothetical bars |
| W5P1-44 | Two-bar case 6: the "hinge" bar (p.49) | KNOWLEDGE ONLY | R13 cell C6; R14 context | Volatility alert, no direction | Hypothetical bars |
| W5P1-45 | Two-bar case 7: gap down judged on true range (p.50) | KNOWLEDGE ONLY | P04 CLV_TR | Only at quarterly rolls, after maintenance, on TradFi perpetuals | Gaps are rare in a 24/7 market |
| W5P1-46 | Two-bar case 8: gap up still bullish on true range (p.50) | KNOWLEDGE ONLY | P04 CLV_TR | As W5P1-45 | As W5P1-45 |
| W5P1-47 | Two-bar case 9: slip-sliding narrow bars (p.50) | KNOWLEDGE ONLY | R06 NO_DEMAND; R13 cell C9 | Brain background | Hypothetical bars |
| W5P1-48 | Two-bar case 10: the most ambiguous case (pp.50-51) | KNOWLEDGE ONLY | R13 cell C10 | Never used alone | Low confidence by the author's own account |
| W5P1-49 | Context changes a bar's meaning; spring-like undercut; measuring SOT (pp.51-52) | STRATEGY-LAB CANDIDATE | R05, R01 | SOT as shrinking extensions of confirmed swings, in ATR | Hypothetical composite chart |
| W5P1-50 | Volume as effort against reward, beyond the textbook formulas (pp.52-53) | KNOWLEDGE ONLY | Brain card | The computed version is R06 with P02 normalisation | Binance volume is one venue's share |
| W5P1-51 | No demand versus no supply: location decides (pp.53-54) | STRATEGY-LAB CANDIDATE | R06 location classes; one implementation with the batch-2 VSA rules | Pre-register the expected sign per cell | Hypothetical chart; flexible location readings are easy to overfit |
| W5P1-52 | Effort without reward (pp.44, 53-54, 57) | ALREADY PLANNED | T058/T036 (R06) | | The same bars can come before breakouts |
| W5P1-53 | Climactic volume can hide buying; a weak close warns of a washout (pp.53-54) | STRATEGY-LAB CANDIDATE | R15: a secondary test is required when the climax bar closes weak | | Hypothetical chart |
| W5P1-54 | SOT on the lowest-volume penetration = a minor spring (pp.54-55) | STRATEGY-LAB CANDIDATE | R01 flag SPR_SOT | | Hypothetical; stop only implied |
| W5P1-55 | An uptrend lives on the absence of downside follow-through (pp.55-56) | STRATEGY-LAB CANDIDATE | R21 FT_YES/FT_NO features | | One S&P sequence |
| W5P1-56 | A narrow range on a push to new highs often leads to weakness (pp.56-57) | STRATEGY-LAB CANDIDATE | R14 NR_NEW_HIGH flag, feeding R02 and long-side tightening | | "Often" is not quantified |
| W5P1-57 | Upthrust or absorption? Act on the break (S&P days 16-19, pp.56-58) | STRATEGY-LAB CANDIDATE | R02 confirmation U4; R11 discriminator | | One 2003 episode |
| W5P1-58 | Price hugging the range low favours a washout or a drop (p.58) | STRATEGY-LAB CANDIDATE | R12 HUGGING; R01 invalidation | | The odds are asserted |
| W5P1-59 | Spring into a prior struggle zone, low-volume test, failure at resistance (pp.58-59) | STRATEGY-LAB CANDIDATE | R01 SPR_ZONE, R03, R02 | | One episode |
| W5P1-60 | True range as a volume proxy (pp.60-61) | ADOPT | R22 twin test; Phase 12/15 report row | Every volume rule runs a TR/duration-only twin; volume is kept only if it adds OOS value | Correlation (Karpoff 1987) is not proof that TR carries the same signal |
| W5P1-61 | Change-of-behaviour bar: the widest down bar since the trend began (pp.58, 60-62) | STRATEGY-LAB CANDIDATE | R07 bar version | Feature and exit input; entries only via R08 | The real trigger came weeks later |
| W5P1-62 | Wyckoff's wave rule: counter-waves lengthen, trend waves shorten (p.62) | STRATEGY-LAB CANDIDATE | R09 | Exit comparison | One quotation applied to one chart |
| W5P1-63 | Intermarket divergence (p.62) | ALREADY PLANNED | T032, T007 (R18 DIVERGENCE) | | One 2004 episode |
| W5P1-64 | Narrow ranges mark final turns; Crabel's link to Wyckoff (p.62) | KNOWLEDGE ONLY | R14 card | Context | None |
| W5P1-65 | Pullbacks into vertical high-volume zones are tests (pp.4, 32, 35) | STRATEGY-LAB CANDIDATE | R04 zone Z; R17 VERTICAL | | Hindsight charts |
| W5P1-66 | Stops at the structural extreme of the setup bar (pp.44, 46, 49, 57-58) | ALREADY PLANNED | M§24; Phase 4 sizing from stop distance; T031 | Stop beyond the extreme plus a buffer, never exactly on it | No sizing guidance in the book |
| W5P1-67 | The market wears out the crowd; conditioned dip-buyers get trapped (pp.37, 39-41) | KNOWLEDGE ONLY | Brain card W5P3-59 (trap detection) | Detect and avoid; never imitate | Narrative |
| W5P1-68 | Part-1 performance evidence is anecdotal and chosen afterwards (pp.xii, 5, 18, 23-24, 29, 34-37, 44, 46, 62) | REJECT | Evidence card only | Never cite any Weis result as evidence; cards say "claim, untested" | Selection, survivorship and look-ahead bias throughout |
| W5P1-69 | Carrying bar rules over to 24/7 Binance (pp.48-50, 60) | ADOPT | Phase 12/15 report (LR 6.2 V4 robustness) | Bar-boundary offset row for every close-based rule; TR and hour-of-week normalisation | None |

### 5.2 Part 2: end of Chapter 4 to the start of Chapter 9, pp.62-142 (108 items)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| W5P2-01 | Selling waves lengthen, buying waves shorten (p.62) | STRATEGY-LAB CANDIDATE | R09 (same rule as W5P1-62) | | Not duplicated |
| W5P2-02 | Intermarket confirmation of an ambiguous bar (p.62) | ALREADY PLANNED | T032, T007 (R18) | | One episode |
| W5P2-03 | Narrow ranges locate the final turn in a range (p.62) | KNOWLEDGE ONLY | R14 card | Context | None |
| W5P2-04 | Crabel two-bar narrow range (pp.63-64) | STRATEGY-LAB CANDIDATE | R14 NR2B, inside the compress_exp/T110 ledger | The pattern's own high and low replace the opening range | Crabel calls his tests rough; no opening range in a 24/7 market |
| W5P2-05 | Crabel three-bar narrow range with the trend (pp.63-65) | STRATEGY-LAB CANDIDATE | R14 NR3B with HTF bias | | Crabel's in-sample opening-range tests |
| W5P2-06 | NR4, ID/NR4, NR7, inside days (pp.64-65, 67) | STRATEGY-LAB CANDIDATE | R14 | Weekend thinness handled by the P02 baseline | Holiday dilution has a weekend analogue |
| W5P2-07 | Contraction and expansion; the Wyckoff "hinge" (pp.63-64, 66, 82) | ALREADY PLANNED | M§33 VOL_COMPRESSION_EXPANSION; MI compress_exp; T110 | R14 adds narrow-range detectors to that ledger | Squeeze rules were unprofitable after costs (Lento et al. 2007) |
| W5P2-08 | The narrow range gives "when", the Wyckoff reading gives "which way" (pp.64-65) | STRATEGY-LAB CANDIDATE | R14 direction rule | | No fixed rules in the book |
| W5P2-09 | Narrowing, low-volume pullback that tests a high-volume breakout (p.65) | STRATEGY-LAB CANDIDATE | R04 core | | US Steel 2003 |
| W5P2-10 | Shallow hold after an ease-of-movement breakout (pp.66-67) | STRATEGY-LAB CANDIDATE | R04 SHALLOW_HOLD flag | | One example |
| W5P2-11 | Potential upthrust negated in an uptrend: add (p.66) | STRATEGY-LAB CANDIDATE | R21 add-on, low priority, under the T162c constraints | Only on a winning position; never adds to a loser | Pyramiding raises open risk; the author made no statistical study (p.66) |
| W5P2-12 | Heaviest down-volume with no downward progress (p.66) | ALREADY PLANNED | T058 (R06 EVR_BAR_HV_NARROW) | | Two-sided evidence |
| W5P2-13 | Trail the stop below the two climax days (pp.67-68) | STRATEGY-LAB CANDIDATE | R10 VOLUME_CLIMAX; tighten-only on top of the fixed stop (T006) | | One example |
| W5P2-14 | Bearish change of behaviour on an inside day plus a failed slight new high (p.68) | STRATEGY-LAB CANDIDATE | R07 bar version; in CTX UP exit or tighten only | | One example |
| W5P2-15 | P&F count anecdote: 43 projected, 40.15 reached (p.68) | KNOWLEDGE ONLY | R20 card | A count is a maximum, not a target | One example |
| W5P2-16 | Framing a trend with SOT lines, a reverse line and threatening bars (p.69) | KNOWLEDGE ONLY | Brain background | Parts in R05, R16, R21 | One chart |
| W5P2-17 | Climactic up-move markers (p.70) | STRATEGY-LAB CANDIDATE | R10; R15 buying climax | | One sugar chart |
| W5P2-18 | Overt bearish change-of-behaviour bar, then the coup de grace (pp.70-71) | STRATEGY-LAB CANDIDATE | R07 bar version, then R12 TOP_FAILED_SPRING | | One sugar chart |
| W5P2-19 | "Finding out expense": hold through a mild contrary bar (p.71) | KNOWLEDGE ONLY | Card W5P3-12 | Exits are stated in the plan in advance | Psychology |
| W5P2-20 | Read price and volume, not indicators (pp.71, 80) | KNOWLEDGE ONLY | Brain background | Our features stay explicit and testable | Opinion. No card |
| W5P2-21 | Spring: definition and "potential spring position" (pp.73-74) | STRATEGY-LAB CANDIDATE | R01 | | "No precise rules will work" for size (p.74) |
| W5P2-22 | Spring odds depend on trend, volatility and preparation (pp.73-74, 87) | STRATEGY-LAB CANDIDATE | R01 CTX gate, ATR targets; range width as a feature | | Asserted, no statistics |
| W5P2-23 | Spring mechanism: operators test support; stop-loss selling dries up (p.74) | KNOWLEDGE ONLY | Card W5P3-59 | forceOrder only as a qualifier (size-biased sample, T011) | The bot never engineers stop runs |
| W5P2-24 | Enter at the danger point, after evidence of failure (pp.74, 94) | STRATEGY-LAB CANDIDATE | R01 entries E1, E2 | | Selected examples |
| W5P2-25 | A penetration that is too deep is not a spring (pp.74-76, 93) | STRATEGY-LAB CANDIDATE | R01 depth cap | | The only number is QQQ's 82% of range height |
| W5P2-26 | High-volume spring that fails once, recovers, then is tested (pp.75-76, 79) | STRATEGY-LAB CANDIDATE | R01 reclaim window J; R03 | | One QQQ episode |
| W5P2-27 | Low-volume spring entered above the prior bar's high (pp.76-77) | STRATEGY-LAB CANDIDATE | R01 class SPR_LV, entry E2 | | "Low volume" on Binance may be volume traded elsewhere |
| W5P2-28 | Failing to rally away from the danger point invites another break (p.77) | STRATEGY-LAB CANDIDATE | R01 N_hug invalidation; R12 | | One chart |
| W5P2-29 | Springs as signals for 1- to 10-day swings (p.77) | KNOWLEDGE ONLY | R01 N_hold search range only | | Anecdotal; not evidence of profit |
| W5P2-30 | Second spring on a test of the first (p.77) | STRATEGY-LAB CANDIDATE | R01 flag SPR_SECOND | | One chart |
| W5P2-31 | Small breakdown on heavy volume that closes off the low (pp.77-78) | STRATEGY-LAB CANDIDATE | R01 class SPR_HV_ABS (shared with batch-2 stopping volume) | | Two-sided volume evidence |
| W5P2-32 | Caterpillar spring with a classic secondary test (pp.78-79) | STRATEGY-LAB CANDIDATE | R01 then R03 | | One example |
| W5P2-33 | The secondary test of a spring as a second entry (pp.78-79) | STRATEGY-LAB CANDIDATE | R03 (entry E3 of the R01 family) | Count springs that never got a test | Survival-conditioning bias |
| W5P2-34 | A secondary test that holds higher: the springboard (pp.79-80) | STRATEGY-LAB CANDIDATE | R03 HIGHER-TEST variant | | One IBM chart |
| W5P2-35 | Measuring the shortening of the thrust (pp.80-81) | STRATEGY-LAB CANDIDATE | R05 | | Ratio statistics fire often by chance |
| W5P2-36 | Lack of follow-through is the common core of springs, upthrusts and SOT (p.81) | KNOWLEDGE ONLY | Brain card; one shared follow-through predicate in code | Used by R01, R02, R05, R16, R21 | None |
| W5P2-37 | Spring after SOT at an oversold point in a down-channel (pp.81-82) | STRATEGY-LAB CANDIDATE | R05 counter-trend case, entered only through R08 (CTX DOWN blocks R01) | | One chart |
| W5P2-38 | A daily spring that also washes out a higher-timeframe low (p.82) | STRATEGY-LAB CANDIDATE | R01 flag SPR_NEST | | Monthly crypto data is INSUFFICIENT |
| W5P2-39 | EWJ monthly spring sequence (pp.82-84) | KNOWLEDGE ONLY | Example only | | Too few monthly crypto bars. No card |
| W5P2-40 | Soybean quarterly spring gains (pp.84-85) | REJECT | None | Never cite as a spring success rate | Gains measured from final starting points after earlier failed attempts; failures not counted |
| W5P2-41 | Terminal shakeout ending a multi-year range (pp.84-86) | KNOWLEDGE ONLY | R01 card (SPR_NEST note) | | Perpetual histories are too short to test |
| W5P2-42 | Three warning features of a potential spring (Dow monthly 1982, pp.85-86) | STRATEGY-LAB CANDIDATE | R15 selling-climax criteria | | One monthly chart |
| W5P2-43 | Springs in uptrends support longs; failed springs in downtrends give shorts (pp.86-87) | STRATEGY-LAB CANDIDATE | R01 trend mode; R12 | Adds only under R21 | Selected charts |
| W5P2-44 | Not every turn is signalled (Deere 2003, p.87) | KNOWLEDGE ONLY | Brain card | The absence of a Wyckoff signal is not evidence against a move | None |
| W5P2-45 | Minor spring in an uptrend with a small bet (p.87) | STRATEGY-LAB CANDIDATE | R01 with CTX UP | "Small" only as a downward-only size factor from the Risk Engine | One example |
| W5P2-46 | Low-volume break followed by a high-volume upward gap (pp.87, 119) | STRATEGY-LAB CANDIDATE | R01 flag SPR_GAP | On perpetuals a fast reclaim stands in for the gap | Two examples |
| W5P2-47 | Low-volume spring into a prior high-volume demand area (p.88) | STRATEGY-LAB CANDIDATE | R01 SPR_LV with SPR_ZONE | | One example |
| W5P2-48 | The "story of the lines": nested ranges in an uptrend (pp.88-89) | KNOWLEDGE ONLY | P03 nesting | | Narrative. No card |
| W5P2-49 | Washout on minuscule volume, then absorption under resistance (p.89) | STRATEGY-LAB CANDIDATE | R01 SPR_LV, then R11 | | One Eurodollar chart |
| W5P2-50 | Upthrust short negated by a high-volume day with no downward progress (p.90) | STRATEGY-LAB CANDIDATE | R02 absorption negation | A long afterwards is a separate intent checked by the Risk Engine | One chart |
| W5P2-51 | Buy pullbacks into the range of the high-volume rally bar (p.90) | STRATEGY-LAB CANDIDATE | R04 variant B2 | | "Springs are less common than double tops" has no data |
| W5P2-52 | A grinding low-volume uptrend is stronger than a high-volume one (p.91) | STRATEGY-LAB CANDIDATE | R21 trend_quality | | One chart |
| W5P2-53 | Failed spring at a top, short on no follow-through (pp.91-93) | STRATEGY-LAB CANDIDATE | R12 TOP_FAILED_SPRING (counted secondary trial) | | One Eurodollar chart |
| W5P2-54 | Repeated failed springs inside a top (pp.93-94) | STRATEGY-LAB CANDIDATE | R12 FAILED_SPRINGS | | One cotton chart |
| W5P2-55 | "You can make a living", "a nice yearly income" (pp.73, 94) | REJECT | None (covered by the W5P1-68 card) | Never cite | Promotional assertion with no data |
| W5P2-56 | Upthrust: definition and prerequisites (pp.95-96) | STRATEGY-LAB CANDIDATE | R02 | | None |
| W5P2-57 | Upthrusts are harder than springs; fading versus buying breakouts depends on regime (pp.95-96) | STRATEGY-LAB CANDIDATE | R02 against a breakout-follow baseline (T029 family) | | Opinion |
| W5P2-58 | Trend filter for upthrusts (pp.96, 105) | STRATEGY-LAB CANDIDATE | R02 CTX gate | | Asserted |
| W5P2-59 | Upthrust anatomy, Silver Wheaton 2011 (pp.96-97) | STRATEGY-LAB CANDIDATE | R02 confirmation U2 with UT_NARROW | | One example |
| W5P2-60 | Upthrust short on an outside downward reversal (pp.97-99) | STRATEGY-LAB CANDIDATE | R02 confirmation U3 | | One example |
| W5P2-61 | Size limit for an upthrust: 10-15% of price at most; 18 cents on $60 too small (p.99) | KNOWLEDGE ONLY | R01/R02 penetration caps, re-expressed in ATR and range height | Never import the percentages | Stock rules of thumb; crypto volatility differs tenfold across pairs |
| W5P2-62 | S&P 2002-2007: six of eight potential upthrusts gave only short declines (pp.99-100) | KNOWLEDGE ONLY | Brain card; supports the R02 CTX gate | A small expected payoff for upthrust shorts in uptrends | n = 8, labelled with hindsight; durations given in days on a monthly chart (as printed) |
| W5P2-63 | Narrow-range breakouts should always be suspected (pp.96, 100) | STRATEGY-LAB CANDIDATE | R02 UT_NARROW; ablation filter on MI brk_vol | | Assertion |
| W5P2-64 | An upthrust is ending action, not a permanent top (pp.100-102) | ALREADY PLANNED | Plan completeness: target, trail and time exit (CHAN2E-09, M§24) | | None |
| W5P2-65 | Closes clustering at a high show inability to advance (pp.100-102) | STRATEGY-LAB CANDIDATE | R02 CLOSE_CLUSTER; R11 mirror | | One copper chart |
| W5P2-66 | Intraday five-minute upthrust around an axis line (pp.102-103) | STRATEGY-LAB CANDIDATE | R02 UT_LOWVOL on 1m-5m, low priority | | Stops small next to Binance costs; R08's 8x cost floor applies |
| W5P2-67 | Abort an upthrust short when selling does not build (pp.103-104) | STRATEGY-LAB CANDIDATE | R02 invalidation | | One chart |
| W5P2-68 | The heaviest volume at an unusual hour (pp.104-105) | STRATEGY-LAB CANDIDATE | R06 VOL_TIME_ANOMALY with the P02 hour-of-week baseline | Crypto has no open: use hour of week and funding times | One hourly chart |
| W5P2-69 | Timeframe sets an upthrust's consequence; repeated failure at resistance means absorption (p.105) | KNOWLEDGE ONLY | Brain background (R02, R11 cards) | | None. No card |
| W5P2-70 | Absorption: definition and six clues (pp.107-108) | STRATEGY-LAB CANDIDATE | R11 | | Hardest behaviour to read (p.115) |
| W5P2-71 | Sellers absorbing at a low; "bag-holding" (pp.108, 110, 113-114) | STRATEGY-LAB CANDIDATE | R12 HUGGING; bag-holding long through R11 and R06 | | Selected charts |
| W5P2-72 | Levitation: absorption without a sideways range (p.108) | STRATEGY-LAB CANDIDATE | R11 LEVITATION context | | Narrative |
| W5P2-73 | Tight four-day absorption resolved by an outside upward reversal (pp.108-109) | STRATEGY-LAB CANDIDATE | R11 trigger (ii) | | +50% in 11 sessions is one example |
| W5P2-74 | Wyckoff's 1931 example: rising supports, closes in the upper half (pp.109-110) | STRATEGY-LAB CANDIDATE | R11 condition 4 | | One chart |
| W5P2-75 | Wide-swing absorption, then bag-holding at support (p.110) | STRATEGY-LAB CANDIDATE | R11/R06 bag-holding long | | One chart |
| W5P2-76 | Battering ram: shallower pullbacks on repeated tests (p.111) | STRATEGY-LAB CANDIDATE | R11 BATTERING-RAM flag; vetoes R02 shorts | | One intraday chart |
| W5P2-77 | Telling an upthrust from absorption (pp.111-113) | STRATEGY-LAB CANDIDATE | R11 discriminator | | "An art, not black-and-white" (author) |
| W5P2-78 | Repeated failed springs near a range bottom (p.113) | STRATEGY-LAB CANDIDATE | R12 FAILED_SPRINGS | | One chart |
| W5P2-79 | Holding inside a big down bar's range, breakdown, retest (pp.114-115) | STRATEGY-LAB CANDIDATE | R12 BIG_BAR_HOLD (counted secondary trial) | | One silver chart |
| W5P2-80 | Absorption is the hardest behaviour to read (p.115) | KNOWLEDGE ONLY | R11 card | Expect low precision | None. No card |
| W5P2-81 | Teaching with unresolved charts (p.117) | ALREADY PLANNED | LR 6.2/6.4: decision at close t, every event counted | Never curate textbook cases | None. No card |
| W5P2-82 | Bullish change-of-behaviour bar, then demand tiring at a new high (p.117) | STRATEGY-LAB CANDIDATE | R07 bullish bar version | | One chart |
| W5P2-83 | The author's favourite: a spring on a pullback that tests a breakout (p.118) | STRATEGY-LAB CANDIDATE | R04 confluence flag with R01 | | One chart |
| W5P2-84 | Reading the open against high, low and close (pp.119-120) | REJECT | Drop `open_loc` from P04 | Keep CLV_TR only for TradFi sessions, quarterly rolls and post-maintenance bars | On 24/7 perpetuals the open is in effect the previous close |
| W5P2-85 | Axis-line trap and failed retests from below (p.120) | STRATEGY-LAB CANDIDATE | R17 AXIS_RETEST_FAIL, in the T083/T029 ledger | | One chart |
| W5P2-86 | Full sequence: buying climax, secondary test, broken backbone, selling climax (pp.121-122) | STRATEGY-LAB CANDIDATE | R15 | | One US Steel chart |
| W5P2-87 | Net up/down volume histogram (pp.121-122) | ALREADY PLANNED | MI-F08, MI-F02; T068 | Net = 2 x takerBuyVol - totalVol; per-wave version is R19 | None |
| W5P2-88 | Crisscross line through a heavily crossed level (p.122) | STRATEGY-LAB CANDIDATE | R17 CRISSCROSS, in the T083/T029 ledger | | One chart |
| W5P2-89 | Weis's one-sided true range as an effort measure (pp.122-123) | ADOPT | MI-F01 extension (P04) | Kept beside Wilder TR; both used in the R22 twin | None |
| W5P2-90 | GBP/JPY daily read with true range only (pp.123-124) | KNOWLEDGE ONLY | Brain background | Its failed-spring short is covered by R12 | "13 wide days, 3 closed higher" is one chart. No card |
| W5P2-91 | Tick volume and cumulative net volume (pp.124-125) | ALREADY PLANNED | MI-F08; T068 (CVD) | Binance gives real size, so tick volume is unnecessary | None |
| W5P2-92 | "Think in waves": the wave as the unit of analysis (pp.127-128, 140) | ADOPT | P01 | | None |
| W5P2-93 | Wyckoff's volume-figure chart (pp.128-130) | KNOWLEDGE ONLY | History; superseded by P01 | | No card |
| W5P2-94 | Tape-level reversal evidence; Wyckoff's stop-and-reverse (pp.130-131) | STRATEGY-LAB CANDIDATE | R08 long mirror | A stop-and-reverse is two separate intents, each checked by the Risk Engine | One 1932 session |
| W5P2-95 | P&F count method (pp.131, 133) | KNOWLEDGE ONLY | R20 card | Profit-management zone only after a hit-rate study | The author: counts are sometimes pinpoint, sometimes badly wrong |
| W5P2-96 | Tape trade management: rising wave volume with a shrinking gain means exit (pp.132-134) | STRATEGY-LAB CANDIDATE | R06 EVR_RISING_EFFORT exit; R10; adds only under R21 | | One 1932 session |
| W5P2-97 | Wyckoff's "normal reaction" retraces under 50% (p.133) | STRATEGY-LAB CANDIDATE | R04 retracement variant; R08 variant C | | One session |
| W5P2-98 | Volume at price (p.133) | ALREADY PLANNED | MI-F02; T083 | Exact from aggTrade, approximate from 1m bars | One-venue volume |
| W5P2-99 | The Wyckoff Wave of market leaders (pp.134, 140) | ALREADY PLANNED | T007, T032 (R18) | | None |
| W5P2-100 | Origin of the Weis wave: a continuous wave filtered by a minimum reversal (pp.134-140) | ADOPT | P01 reversal size R_w | Wave count scales with reversal size (258 waves at 1 tick against 32 at 3 ticks in one session) | None |
| W5P2-101 | Exact wave mechanics from the one-minute tape (pp.141-142) | ADOPT | P01 golden test | | None |
| W5P2-102 | Wave-volume reads on the AT&T chart (pp.135-136) | STRATEGY-LAB CANDIDATE | R06 wave flags, R07, R08 | | One 1932 session |
| W5P2-103 | One-tick bond-tape signals (pp.137-139) | KNOWLEDGE ONLY | Card W5P3-75 (scale versus cost) | The exit idea lives in R06(b) and R09 | Scale far below Binance taker costs |
| W5P2-104 | Three-tick wave-chart top sequence (pp.140-141) | STRATEGY-LAB CANDIDATE | R07 then R08, at a cost-cleared scale | | One session |
| W5P2-105 | Tape reading as intuitive judgement (pp.139-140) | KNOWLEDGE ONLY | Card W5P1-04 | Formalising loses nuance, so validate out of sample | None |
| W5P2-106 | Stop-placement conventions (pp.65-67, 74-79, 90-99, 109-110, 118, 131-134) | ALREADY PLANNED | M§24; Phase 4 sizing; T031 | Exchange-side stops beyond the structural extreme plus a buffer | No money management in the book |
| W5P2-107 | Entry-timing conventions (pp.65-66, 76-79, 87-92, 99, 109, 131) | ALREADY PLANNED | Fast layer (readme "Two speeds"); T012; Phase 5 | Price-capped IOC when the trigger level trades; resting stop-entries PAPER-only (Phase 5 U2) | None |
| W5P2-108 | Data-proxy caveats: tick volume, minute closes, true range (pp.121-124, 136) | ADOPT | R22 data-quality gate | NO_TRADE for volume triggers on integrity failure | None |

### 5.3 Part 3: end of Chapter 9 to the index, pp.142-204 (76 items)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| W5P3-01 | Wave bookkeeping with a held-volume buffer (pp.142-143) | ADOPT | P01 state machine | Golden test from the book's minute listing | None |
| W5P3-02 | A wave exists only after its reversal prints (pp.144, 149, 155) | ADOPT | P01; Phase 12 canary keyed on confirmation time | Never timestamp a wave at its extreme bar | The usual repainting-ZigZag bug |
| W5P3-03 | Wave pace: share of minutes that extend or hold the extreme (pp.143-147, 155) | ADOPT | P01 `pace` field | DATA, no threshold until the Lab sets one | One bond session |
| W5P3-04 | Waves carry across session closes (pp.160-161) | ADOPT | P01 continuity rule | Never reset at UTC day boundaries; real gaps make the state INVALID, so NO_TRADE (M§55) | None |
| W5P3-05 | Trend waves shrinking in length, time and volume (p.145) | STRATEGY-LAB CANDIDATE | R09 | | "A guideline, not an ironclad rule" |
| W5P3-06 | Upturn: selling waves shrink, buying waves grow (p.161) | STRATEGY-LAB CANDIDATE | R09 mirror; R08 bottom sequence | | One session |
| W5P3-07 | Change of behaviour: the first counter-wave larger than any since the leg began (pp.146, 161, 164, 167, 175, 177) | STRATEGY-LAB CANDIDATE | R07 | | A record statistic: fires about 1/n by chance |
| W5P3-08 | Tired demand: a short, small, low-volume up-wave to a lower high (pp.146-147) | STRATEGY-LAB CANDIDATE | R08 trigger A precondition | | One session |
| W5P3-09 | Short on the confirming reversal after a weak up-wave (pp.147-148) | STRATEGY-LAB CANDIDATE | R08 trigger A | | One session |
| W5P3-10 | Volume building without progress inside a wave (pp.147-148) | STRATEGY-LAB CANDIDATE | R06 provisional-wave alert (alerts and trailing only) | Never in completed-wave comparisons | One session |
| W5P3-11 | Orders cluster at the prior close, round numbers and session lows (pp.147-148) | ALREADY PLANNED | T029, T031; R17 round-number distance | Our stops sit beyond obvious levels with a buffer | Osler 2003 supports clustering |
| W5P3-12 | "When in doubt, don't get out; adjust the stop" (p.148) | ALREADY PLANNED | T006; tighten-only stop moves | Plans state tightening rules in advance | Advice |
| W5P3-13 | Take profit when a leg has used most of the average daily range (p.148) | STRATEGY-LAB CANDIDATE | R10 ADR_USED (partial exit only) | | Caps the right tail where crypto trends pay |
| W5P3-14 | Judge wave volume only against the same reversal size (pp.148-149) | ADOPT | P02 same-scale percentiles | | None |
| W5P3-15 | Reading the first waves after a climax (pp.149, 151) | STRATEGY-LAB CANDIDATE | R15 wave version; R03 | | One session |
| W5P3-16 | Managing a short after a climactic low: stop at 50% or beyond a shelf (pp.151-152) | STRATEGY-LAB CANDIDATE | R08 variant C stop; R10 | | One session |
| W5P3-17 | Low-volume correction failing below 50% or resistance (pp.152-153) | STRATEGY-LAB CANDIDATE | R08 variant C | | One session |
| W5P3-18 | Lunch lulls; "never sell a dull market" (p.153) | ADOPT | P02 hour-of-week normalisation | | None |
| W5P3-19 | A long, slow wave is drift, not pressure (p.153) | STRATEGY-LAB CANDIDATE | R06 (duration read with pace) | | One wave |
| W5P3-20 | Compare a wave with its own structure, not an earlier climax (p.155) | ADOPT | P02 structure-relative windows | | None |
| W5P3-21 | A slow rally on equal volume is weak (pp.156-157) | STRATEGY-LAB CANDIDATE | R06 EVR_FLAT_WEAK | | One session |
| W5P3-22 | Corrections retest the acceleration zone; old support becomes resistance (pp.157, 159, 170) | STRATEGY-LAB CANDIDATE | R17 VERTICAL zones and prior wave lows, in the T083/T029 ledger | | Selected charts |
| W5P3-23 | Weak rally plus a lower low: expect a test or washout (p.157) | STRATEGY-LAB CANDIDATE | R01/R03 context | | One session |
| W5P3-24 | Effort without result at a low, then SOT, still needs confirmation (pp.158-160) | STRATEGY-LAB CANDIDATE | R05: counter-trend only after a CoB or resistance break (R08) | | One session |
| W5P3-25 | Bottom sequence ending in a springboard (pp.161-162) | STRATEGY-LAB CANDIDATE | R08 variant A2 (long mirror) | | One session |
| W5P3-26 | "Tape study multiplied my skill tenfold" (p.162) | REJECT | None (covered by the W5P1-68 card) | Never cite | Testimony |
| W5P3-27 | Weis wave elements: length, volume, duration (pp.163, 165-166) | ADOPT | P01 wave record | | None |
| W5P3-28 | Wave volume shows what time-bar volume hides (pp.163, 165, 168, 194) | STRATEGY-LAB CANDIDATE | R06 wave flags against batch-2 VSA bar flags, head to head | | No out-of-sample comparison in the book |
| W5P3-29 | Activity (tick) bars instead of time bars (pp.164, 171) | ALREADY PLANNED | T141 (Tier 2, recorded aggTrade) | | A sampling choice, not an edge |
| W5P3-30 | Euro top: heaviest up-wave with SOT, record down-wave, weak retest (p.164) | STRATEGY-LAB CANDIDATE | R08 trigger A (1,100/4,100 = 0.27, inside the q_A range) | | One session at about 2 bps scale |
| W5P3-31 | Climactic speed: an equal-length wave in a fraction of the time (p.165) | STRATEGY-LAB CANDIDATE | R10 SPEED_CLIMAX | | One chart |
| W5P3-32 | Exit longs on three shrinking up-waves (p.165) | STRATEGY-LAB CANDIDATE | R09 SHRINK_ALL | Stop-and-reverse only as two intents | One chart |
| W5P3-33 | Terminal volume spurts inside a wave (pp.165-166) | STRATEGY-LAB CANDIDATE | R10 SINGLE_BAR_SHARE | | One chart |
| W5P3-34 | One wave setting across a family of instruments (p.165) | ADOPT | P01 reversal in ATR or percent with tick and cost floors | | None |
| W5P3-35 | Filter the data so you are not shaken out early (p.166) | KNOWLEDGE ONLY | Card W5P3-12 | Decide on filtered structure; exits follow rules | No card |
| W5P3-36 | Normalise wave volume for duration (p.166) | ADOPT | P02 vol_per_min and vol_norm | | None |
| W5P3-37 | Springboard pullback before markup (pp.161, 166-167, 183, 190) | STRATEGY-LAB CANDIDATE | R08 variant A2 | | Selected charts |
| W5P3-38 | Copper top sequence (pp.166-167) | STRATEGY-LAB CANDIDATE | R07 (DUR mode), then R02 and R08 | | One chart |
| W5P3-39 | Upthrust short entered on the wave reversal (p.168) | STRATEGY-LAB CANDIDATE | R08 trigger A with eps_u; R02 | Must clear the 8x cost floor | The book's 0.75-point risk is about 5 bps of the S&P |
| W5P3-40 | Daily bottom without a test, read from wave volume (pp.168-170) | STRATEGY-LAB CANDIDATE | R04 variant B2 with daily wave volume | | Few daily events |
| W5P3-41 | A one-day dip in a strong markup is a momentum entry (pp.169-170) | STRATEGY-LAB CANDIDATE | R21 persistence feature; R08 variant C | | One chart |
| W5P3-42 | Top found through wave volume (Boeing, p.170) | STRATEGY-LAB CANDIDATE | R07 and R08 A on daily waves | | One chart |
| W5P3-43 | Flat, heavy, long counter-rally: "personification of weakness" (pp.171-172) | STRATEGY-LAB CANDIDATE | R06 EVR_FLAT_WEAK | | One gold chart |
| W5P3-44 | Absorption stays ambiguous until resolved (pp.171-172) | STRATEGY-LAB CANDIDATE | R11 timeout and failure flip | Act only on the resolution | One chart |
| W5P3-45 | SOT defined on bar extremes, three or more pushes (pp.172-173) | STRATEGY-LAB CANDIDATE | R05 | | One chart |
| W5P3-46 | Weis's four SOT guidelines (p.174) | STRATEGY-LAB CANDIDATE | R05 routing and the TREND_TOO_STRONG veto | | The author says they are not ironclad |
| W5P3-47 | Check the higher timeframe before an SOT counter-trend trade (p.174) | STRATEGY-LAB CANDIDATE | R05 HTF check | | Guidance |
| W5P3-48 | Entries after a CoB and a low-pressure pullback (pp.174-175) | STRATEGY-LAB CANDIDATE | R08 after R01, R02 or R04 events | | "Many trades each session" is unquantified |
| W5P3-49 | Patience, no bias, effortless trades (pp.175, 177-178) | ALREADY PLANNED | M§55 NO_TRADE default; deterministic fast layer | | No card |
| W5P3-50 | Specialise in one market (pp.173, 175-176) | KNOWLEDGE ONLY | P01 card | We trade every pair: parameters per liquidity tier, a minimum wave count per symbol | No card |
| W5P3-51 | Newmont intraday SOT sequence (p.175) | STRATEGY-LAB CANDIDATE | R05, R07, R08 | | One session |
| W5P3-52 | S&P intraday bottom: stopping volume, shortened final thrust (p.176) | STRATEGY-LAB CANDIDATE | R05 SOT_LV with R07 | | About 5 bps scale, below Binance costs |
| W5P3-53 | Two wave sizes at once (pp.176-177) | ADOPT | P01 fine and coarse scales | The coarse-scale gate is tested inside R08 | None |
| W5P3-54 | Wyckoff's selection: strongest names, then the largest cause (p.179) | ALREADY PLANNED | MI-F12; M§15 ranking; P03 width and duration as context | | No card |
| W5P3-55 | Choosing the P&F box, reversal and data field (pp.180-183) | KNOWLEDGE ONLY | R20 card; bar types under T141 | | Close-only charts hide wicks, springs and liquidation spikes |
| W5P3-56 | P&F horizontal-count projections (pp.180-187, 190-191, 197) | KNOWLEDGE ONLY | R20 card; optional Tier 3 hit-rate study | Never enters the reward-to-risk prefilter, sizing or exits until measured | The printed "17 columns" (p.181) must be 27 by the book's own arithmetic |
| W5P3-57 | P&F projections have "uncanny accuracy" (pp.180-181, 183) | REJECT | None (covered by the W5P1-68 and R20 cards) | Never cite | Selected hits; the same page says all but two counts on the chart were unfulfilled |
| W5P3-58 | Hecla accumulation narrative (pp.181-185) | KNOWLEDGE ONLY | Brain background | Parts in R01, R03 | One stock. No card |
| W5P3-59 | The "composite operator" as a reading device (pp.184, 186) | KNOWLEDGE ONLY | Brain card (trap detection) | Detect shakeouts and stop runs; never imitate (REJECT-MANIPULATION) | Narrative |
| W5P3-60 | Shrinking down-swings at a low; longest downtime after a climax (pp.185-186) | STRATEGY-LAB CANDIDATE | R07 DUR mode; R05 | | One handmade chart |
| W5P3-61 | Time as a stand-in for volume (pp.186, 192) | ADOPT | R22 duration features and the twin test | | None |
| W5P3-62 | Silver: a bullish absorption reading that failed (pp.186-187) | STRATEGY-LAB CANDIDATE | R11 ABSORPTION_FAILED flip | | One chart |
| W5P3-63 | Renko construction: bricks, reversals, brick time (pp.187-189, 195) | ALREADY PLANNED | T141 bar-type option | A brick is emitted only when it completes | A sampling choice, not an edge |
| W5P3-64 | Renko double top: buyers paying up without progress (pp.189-190) | STRATEGY-LAB CANDIDATE | R19 PAYING_UP_NO_PROGRESS, feature test in the T068 family | | One chart |
| W5P3-65 | Renko accumulation: heavy, slow down-bricks while lows rise (pp.189-190) | STRATEGY-LAB CANDIDATE | R19 HITTING_NO_PROGRESS; R08 springboard | | One chart |
| W5P3-66 | S&P top read on renko, wave and P&F charts (pp.190-193) | STRATEGY-LAB CANDIDATE | R08 trigger B | | One session |
| W5P3-67 | Two entry modes after a CoB (pp.164, 174, 192) | STRATEGY-LAB CANDIDATE | R08 triggers A and B as one-cancels-other | | Synthesis of selected examples |
| W5P3-68 | Night hours distort time-based readings (pp.191-192) | ADOPT | P02 | | None |
| W5P3-69 | Facts, indications, action (pp.192, 198) | ALREADY PLANNED | Conditional plans with code triggers; fast layer | | No card |
| W5P3-70 | Leader wave chart; followers lag (pp.194-195) | ALREADY PLANNED | T007 veto, T032 lead-lag (R18) | | The 21-minute UNP lag is a 2012 anecdote; never cite it as an edge |
| W5P3-71 | One counter-trend brick outweighs a whole trend wave (pp.195, 197) | STRATEGY-LAB CANDIDATE | R07 STRONG (ratio_cob2) | | Two charts |
| W5P3-72 | Large-brick swing trading: exit on climax, re-enter after absorption (pp.195-196) | STRATEGY-LAB CANDIDATE | R10 SINGLE_BAR_SHARE exit; R11 re-entry; low priority | | One chart |
| W5P3-73 | Handmade vertical renko (pp.196-198) | KNOWLEDGE ONLY | R08 A2 covers its entry | | "A work in progress" (author). No card |
| W5P3-74 | "It works and was kept secret" (p.198) | REJECT | None (covered by the W5P1-68 card) | Never cite | Assertion |
| W5P3-75 | Reversal sizes per market and timeframe (pp.142-197) | KNOWLEDGE ONLY | Brain card; P01 calibration notes | Use only as ATR-converted priors | Many book settings sit below the Binance cost floor |
| W5P3-76 | Index pointers (pp.201-204) | KNOWLEDGE ONLY | Coverage check | | No card |

### 5.4 The 26 formal rules

In the "Judge / Skeptic" column: SL = STRATEGY-LAB CANDIDATE, AP = ALREADY PLANNED, KO = KNOWLEDGE ONLY.

| Rule | Name | Final verdict | Judge / Skeptic | Where it fits | How to use (detail in section 6) | Skeptic's warning |
|---|---|---|---|---|---|---|
| W5-P01 | Weis wave builder | ADOPT | ADOPT / ADOPT | Phase 10 MI feature; Phase 12 primitive | Golden replay, leakage canary and property tests before shipping | No edge claim; never import the book's tick settings |
| W5-P02 | Normalised effort and time | ADOPT | ADOPT / ADOPT | Phase 10, reusing the T008 hour-of-week profile | 30 same-scale waves or UNAVAILABLE | A 4-week baseline lags regime shifts |
| W5-P03 | Point-in-time trading range | ADOPT | ADOPT / ADOPT | Phase 10 structure object; Phase 12 primitive | Defaults frozen for the primary tests | Seven parameters: the biggest specification-search risk |
| W5-P04 | Bar primitives shared with batch-2 VSA | ADOPT | ADOPT / ALREADY PLANNED | MI-F01/F02 extension | One implementation for VSA and W5; no `open_loc` | Close-location rules must survive UTC offsets |
| W5-R01 | Spring | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 1; T029 fade arm; MI sweep_rev | Primary pre-registered test | Stop clusters often accelerate price; survivorship |
| W5-R02 | Upthrust | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 1, secondary | Only CTX DOWN or FLAT | Few events in bull regimes; short squeezes |
| W5-R03 | Secondary test entry | STRATEGY-LAB CANDIDATE | SL / SL | Entry E3 of the R01 family | Same event set as R01 | Survival-conditioning bias |
| W5-R04 | Breakout test | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 1, primary | Baselines: breakout close, T162 | Waiting misses runaway breakouts |
| W5-R05 | Shortening of the thrust | STRATEGY-LAB CANDIDATE | SL / SL | Phase 10 feature; Phase 15 exit and gate | Simulated-zig-zag null | Loose definition; volume cannot falsify it |
| W5-R06 | Effort versus result | ALREADY PLANNED | AP / AP | T058/T036 | Pre-registered signs, volume shuffle, TR twin | Two-sided evidence; single venue |
| W5-R07 | Change of behaviour | STRATEGY-LAB CANDIDATE | SL / SL | Phase 10 feature; Phase 15 exit | Permutation null | Record statistic: frequent false CoBs |
| W5-R08 | Post-CoB entries | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 1 at coarse scale, then Tier 2 | Stop at least 8 x cost; primary at coarse scale | The book's scale cannot survive costs |
| W5-R09 | Trend-wave shrinkage exit | STRATEGY-LAB CANDIDATE | SL / SL | Phase 11/15 exit comparison | Fixed entry sets | Can cut the large winners |
| W5-R10 | Climax and exhaustion exits | STRATEGY-LAB CANDIDATE | SL / SL | Phase 11/15 exit add-ons | Partial exits; crash replays; no COUNT_MET | Caps the right tail |
| W5-R11 | Absorption state | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15, low priority | State study first | Low precision expected |
| W5-R12 | Failed springs and hugging the low | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 1, T029 follow arm, primary | Plain breakdown baseline | Short squeezes in thin alts |
| W5-R13 | Two-bar grammar | KNOWLEDGE ONLY | SL / KO | Brain background; C4 in the candlestick family | No own family | Any edge may be the UTC cut |
| W5-R14 | Narrow-range compression | STRATEGY-LAB CANDIDATE (apex sub-rule KNOWLEDGE ONLY) | SL / SL (apex KO) | compress_exp/T110 ledger | Extra settings, not a family | Squeezes unprofitable after costs historically |
| W5-R15 | Climax chain | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 event study first | Event time t+3 | Survivorship; liquidation-driven bars |
| W5-R16 | Point-in-time lines and channels | STRATEGY-LAB CANDIDATE | SL / SL | Phase 15 Tier 3 screen | No broadened channels; leakage test | Multiple-testing explosion |
| W5-R17 | Horizontal level store | STRATEGY-LAB CANDIDATE | SL / AP | T083/T029 level ledger | Against random levels | Effects small and decaying; costs untested |
| W5-R18 | Leader wave context | ALREADY PLANNED | AP / AP | T007 veto, T032 | Random-veto test | Lags likely arbitraged |
| W5-R19 | Net taker flow per wave | ALREADY PLANNED | AP / AP | T068, MI-F08 | Redundancy check | Value at wave level UNVERIFIED |
| W5-R20 | P&F and renko counts | KNOWLEDGE ONLY | SL / KO | Brain background; optional Tier 3 study | Never in rr prefilter or exits until measured | Count start chosen with hindsight |
| W5-R21 | Trend health and add-on | STRATEGY-LAB CANDIDATE | SL / SL | Phase 10 feature; Phase 15 low priority | Add-on under T162c only | Event known only after k_ft bars |
| W5-R22 | Venue-independent proxies and integrity gate | ADOPT | ADOPT / ADOPT (corrected) | Phase 3/10 data quality; Phase 12/15 twin | Gate on integrity only | A residual gate would censor effort-without-result bars |

---

## 6. The exact rule set for the Strategy Lab

Every entry rule here is a **STRATEGY-LAB CANDIDATE**. None may trade before the full pipeline (leakage, walk-forward, out-of-sample, crash replay, final holdout, PAPER). The primitives and the data gate are ADOPT as measurement only: they carry no trading authority and cannot raise size. Sizing always comes from the Phase 4 chain under the user's hard limits, never from these rules.

### 6.0 Shared definitions and the LAB-W5 protocol

**Notation.**
- Bars are closed klines. `t` is the decision bar; nothing from a bar is used before it closes (the kline `x` flag).
- `A` = Wilder ATR(14) of the setup timeframe through bar t-1.
- `tick` = the symbol's tickSize.
- `cost_rt` = 2 x taker fee + 2 x the slippage bucket, both from configuration. Reference values from the TRIAGE probes: about 12 bps for BTCUSDT and about 35 bps for the median perpetual at 10k notional.
- `RV_t`, `vol_pct_bar`, `rng_pct`, `CLV`, `CLV_TR` come from P02 and P04.
- "Confirmed" pivot or wave means confirmed by P01, never the raw extreme.

**Higher-timeframe context (CTX).** One layer above the setup timeframe (4h and 1d for intraday setups, 1w for 1d setups).
- UP if the MI TfState `trend_state` is UP on 4h and not DOWN on 1d.
- DOWN if 4h is DOWN and 1d is not UP.
- FLAT otherwise.
- Lab proxy until MI ships: on each HTF, UP if close > EMA50 > EMA200, DOWN if close < EMA50 < EMA200, else FLAT.
- Hard gates from the book: long springs only when CTX is UP or FLAT; upthrust shorts only when CTX is DOWN or FLAT; counter-trend SOT trades blocked by TREND_TOO_STRONG and by an HTF range breakout in the trend direction within the last 5 HTF bars (pp.73-74, 86-87, 96, 105, 174).

**Event time.** Every event is time-stamped when it becomes known, never at its extreme:
- a wave at its confirming bar;
- a spring at the reclaim close r;
- a selling climax at the end of its follow-through window (t+3);
- a threat outcome (R21) at the end of its k_ft window.
- A canary that appends or perturbs future bars must leave every past event unchanged.

**LAB-W5 protocol (every test plan below refers to it).**
1. **Data.**
   - Tier 1 (no download needed): `/fapi/v1/klines` 1m from listing (it includes taker-buy volume), plus 15m-1d; `continuousKlines` for quarterlies; `dapi` klines for COIN-M; markPriceKlines for the MARK_PRICE variants; fundingRate history.
   - Tier 2: tick, volume and renko bars and exact net flow from recorded aggTrade (D19 extension) or data.binance.vision dumps after the user approves them file by file (Q6, Q7).
2. **Universe.**
   - Every TRADING USD-M perpetual with at least 180 days of history, in liquidity tiers (terciles of 30-day median quote volume).
   - BTCUSD_PERP and ETHUSD_PERP on COIN-M.
   - TradFi perpetuals as a separate group with tradingSchedule masks.
   - Quarterlies per contract, reset at each roll, with the PLAN D-05 48 h delivery cutoff.
   - Delisted perpetuals included (dumps, with approval). Otherwise every result carries SURVIVORSHIP_RISK, which matters most for the buy-the-washout and buy-the-climax rules.
3. **Splits.**
   - Walk-forward with 12-month train and 3-month test folds, plus CPCV, PBO, and a deflated Sharpe that counts every W5 trial in one ledger.
   - **Final holdout:** 2025-10-01 to the end of data (about 12.5 months, so it contains the 2025-10-10 crash). No W5 variant sees it until the primary specs are frozen. The 2025-10-10 replay is run only at holdout time; the 2020-03-12 and 2021-05-19 replays are used during development.
4. **Fills.**
   - A signal at a bar close fills at the next 1m open plus slippage.
   - 1m wave triggers also get a 0.3-0.5 s delay variant on aggTrades where they exist.
   - A stop fills at the worse of its price and the first 1m bar that trades through it, with 2x slippage.
   - Stop triggers are tested on both MARK_PRICE and CONTRACT_PRICE, and the penetration that defines a spring or upthrust is measured on the same price series as the stop.
5. **Costs.**
   - The configured taker fee per side (default 0.05% USD-M; the account's real rate comes from commissionRate).
   - Slippage = half-spread + book-walk bucket by tier.
   - Funding = notional x fundingRate at each funding time held, signed by side, reported separately from price P&L.
   - Maker entries only with a conservative queue model (price must trade through by one tick) plus adverse-selection markouts.
6. **Baselines.**
   - Matched random entries (same side, stop and target geometry, symbol mix, hour-of-week mix, holding time).
   - The simpler MI setup the rule refines.
   - The opposite trade on the same events (fade against follow, as in T029).
   - The batch-1 benchmarks: cash, buy-and-hold and short-and-hold at matched volatility.
7. **Ablations.** HTF gate on and off; each class and flag; volume removed (the TR and duration twin from R22).
8. **Report.**
   - Cost per trade in R, by timeframe and liquidity tier, next to gross R.
   - Beta-adjusted R (net of BTC over the holding period).
   - The batch-1 concentration report (best month, top 1/3/5 trades removed).
   - Bar-boundary offset stability for every close-based rule: 4h bars at UTC offsets 0-3 h; 1d bars cut at 00:00, 08:00 and 16:00.
   - For pullback and test entries, the denominator includes the setups that never triggered and those that failed.
   - Record-type and ratio statistics (CoB, SOT, shrinkage) carry explicit nulls: permutation of wave order within the leg, and zig-zags simulated on block-bootstrapped returns of matched volatility.
9. **Pass.** All of these are required:
   - the LR 8.3 LAB_to_PAPER keys;
   - OOS expectancy 90% lower confidence bound > 0 R after all costs;
   - at least 200 pooled OOS trades **and** at least 50 distinct event days (date-block bootstrap, because signals across symbols on one day are one market event); otherwise INSUFFICIENT DATA (M§41);
   - positive in at least 60% of folds;
   - better than every baseline after the deflated-Sharpe correction;
   - stable under one-step parameter changes and bar-boundary offsets;
   - no CONCENTRATED flag;
   - no LIQUIDATION_PATH in the crash replays;
   - positive on the final holdout.
   - Then PAPER as a Challenger (M§37). An exploratory winner (section 6.0.1) also needs a fresh holdout before promotion.

#### 6.0.1 Pre-registration and priority

| Priority | Rules | Status |
|---|---|---|
| **Primary** (pre-registered, frozen defaults, Tier 1) | Entries: R01 spring (E2, all classes pooled, 1h and 4h, CTX gate); R12 failed spring / plain breakdown (the follow twin of R01, same events); R04 breakout test; R08 post-CoB entry at the coarse scale (triggers A+B one-cancels-other). Exits, compared on fixed entry sets: R07 (STRONG bearish CoB exit), R09, R10 | Each is one frozen spec. Defaults are written down before the first run |
| **Secondary** (exploratory, every variant counted in the W5 ledger) | R02 upthrust; R03 test entries; R05 counter-trend use; R11 absorption triggers; R14 narrow-range settings (inside the compress_exp/T110 ledger); R15 climax chain; R01 classes, flags, E1/E3, 15m (top tier only) and 1d | Need a fresh holdout if they win |
| **Tier 3 / low** | R16 line screen; R17 levels (inside the T083/T029 ledger); R21 add-on (after a base passes); R20 optional count hit-rate study | Features first |
| **Not tested as strategies** | R13 (only C4 goes into the batch-3 candlestick family); the R14 apex sub-rule | Knowledge only |

The skeptic's primary list did not include R08. This writer added it at the coarse scale only, because it is the book's central method and one frozen spec costs one trial.

---

### 6.1 W5-P01 Weis wave builder (ADOPT, measurement primitive)

- **Input.** For each closed base bar t: close `c_t` (last-trade price), volume `v_t` (base and quote), taker-buy volume `tb_t`, open time.
  - Base bars: 1m klines.
  - Variants: 3m or 5m closes; Tier 2 tick or volume bars from aggTrade (T141).
- **Reversal size.** `R_w = max(k_R x ATR_d, m_tick x tick, m_cost x c_t x cost_rt)`, computed when wave w starts and frozen for that wave.
  - `ATR_d` = Wilder ATR(14) on 1d klines through the last completed UTC day. The day boundary is used only for this scale; waves never reset at day boundaries.
  - Defaults: k_R 0.08 (log grid 0.03, 0.05, 0.08, 0.12, 0.18, 0.25); m_tick 3; m_cost 2 (search 1-4).
  - Lab variant: `k_b x ATR14` of the base bars through t-1, with k_b in 0.5-4.
  - Coarse scale: `R_c = c_mult x R_w`, c_mult 2.5 (search 2-4).
  - The cost floor binds on most alts: with cost_rt about 35 bps, m_cost 2 gives R_w of at least 70 bps.
- **State** per symbol and scale: direction d, extreme close E at bar e, previous extreme E0 at bar e0, confirmed volume Vc, held volume Vp. Taker-buy volume is tracked the same way.
- **Update on each closed bar t**, written for d = up (down is the mirror):
  1. If `c_t >= E`: set E = c_t, e = t, `Vc += Vp + v_t`, Vp = 0. An equal close counts as holding the extreme (p.143).
  2. Else if `E - c_t >= R_w`: emit the completed up-wave {start e0+1, end e, confirm t, from E0 to E, volume Vc}. Start a down-wave with E0 = E, e0 = e, E = c_t, e = t, `Vc = Vp + v_t`, Vp = 0, and a new R.
  3. Else: `Vp += v_t`.
  - So volume from bars that neither extend nor reverse is held and joins whichever wave the market moves next: the current wave if it extends, the new wave if price reverses by R (verified on pp.142-143).
- **Initialisation.** The direction is unknown until the first move of at least R from the first close. That first wave is discarded.
- **Wave record.**
  - Identity: dir, R_id, scale.
  - Length: `len_px = |E - E0|`, `len_pct`, `len_atr = len_px / ATR_d`, `len_R`.
  - Time: `dur_bars = e - e0`, `dur_min`, `active_min` (bars with v > 0).
  - Volume: vol (base and quote), `tb_share = sum tb / sum v`, `net = 2 x tb_share - 1`, `vol_per_min`.
  - Pace: the share of bars in (e0, e] that set or held the extreme (pp.143-147).
  - Speed: `len_atr / dur_min`.
  - `hl_ext`: max(high) over (e0, e] for up-waves, min(low) for down-waves. It keeps the wick extreme that closes-only waves miss, and SOT and springs use it.
  - `ER = len_atr / vol_norm` (vol_norm from P02).
- **No look-ahead.**
  - A completed wave and all its fields exist only from the close of its confirm bar. The extreme bar e is never an event time.
  - The running wave is a separate PROVISIONAL record (E, e, Vc+Vp, duration so far). It may feed alerts and trailing logic, never a completed-wave comparison (pp.144, 149, 155).
- **Continuity.**
  - Waves run through UTC day boundaries and funding times (pp.160-161).
  - Any missing base bar, stream gap, maintenance window or failed backfill makes the state INVALID. The builder re-initialises after the gap, and every dependent rule returns NO_TRADE until two new waves confirm on each scale (M§55).
  - Quarterlies reset at each roll. COIN-M contract volume is converted to base asset with the contract size, for cross-checks only.
- **Acceptance tests before shipping.**
  1. **Golden replay** of the book's three-tick bond minute listing (pp.141-143): running totals 170, 178, 201, 228, and a new up-wave starting with volume 7.
  2. **Leakage canary:** append or perturb future bars; no completed wave with confirm <= t may change.
  3. **Property tests:** directions alternate; len >= R_w at confirmation; total volume = sum of wave volumes + held volume; equal closes hold the extreme.
- **Calibration.** Set k_R per liquidity tier on TRAIN from a target number of waves per day and the cost floor. Wave count scales with the reversal (258 waves at 1 tick against 32 at 3 ticks in one session, pp.136-140). Never import the book's settings: they were about 2-25 bps of price (W5P3-75).

### 6.2 W5-P02 Normalised effort and time (ADOPT)

- **Wave effort.** `vol_norm(w)` = the sum over the wave's bars of `v_i / base_v(how(i))`.
  - `base_v(h)` = median 1m volume for hour-of-week h over the previous W weeks, excluding the current week (W 4, report sensitivity over 2-8). Reuse the T008 / PLAN R5 seasonal profile rather than building a second one.
  - With fewer than 3 weeks of history, use the rolling 1440-bar median and label the feature APPROXIMATE.
  - Funding-settlement minutes get their own baseline, so they are not absorbed into base_v.
- **VOL_TIME_ANOMALY.** An hour's volume >= 3 x base_v of that hour (search 2-5). This is the 24/7 version of the "heaviest volume at an unusual hour" reading (pp.104-105).
- **Percentiles.** `vol_pct`, `len_pct`, `dur_pct`, `speed_pct` = percentile ranks among the last N_w completed waves with the same direction, symbol, scale and R_id (N_w 100, search 50-300).
  - At least 30 such waves are required, otherwise UNAVAILABLE.
  - Wave volume is never compared across reversal sizes (pp.148-149).
  - Waves of different duration are compared through vol_norm and vol_per_min, never raw volume alone (p.166).
- **Structure-relative versions** use only waves since anchor A, the last confirmed coarse pivot (p.155). CoB and springboard logic use these.
- **Bar level.**
  - `RV_t = v_t / base_v(how(t))` for bars shorter than 4h.
  - `RV_t = v_t / median(v over t-20..t-1)` for 4h and 1d.
  - `vol_pct_bar` = percentile of RV_t over the last N_b bars (N_b 20, search 10-100).
- **No leakage.** Every baseline uses only data from before the bar or wave being measured.
- **Check.** After normalisation, vol_pct by hour-of-week should be roughly flat, so night and weekend waves are not systematically labelled low effort.

### 6.3 W5-P03 Point-in-time trading range (ADOPT)

- **Pivots.** From the coarse wave series of the setup timeframe, or a zig-zag of setup-timeframe closes with `R_set = k_set x ATR14_set` (k_set 1.5). The pivot price is min(low) or max(high) over the bars (e0, confirm], so it is known at confirmation.
- **Candidate.** At each pivot confirmation t, take the last K confirmed pivots (K 5): S = lowest pivot low, Rz = highest pivot high, H = Rz - S.
- **Established when all hold:**
  - 1.5 A <= H <= h_max x A (h_max 6);
  - the span from the first of the K pivots to t is at least L_min bars (L_min 20);
  - at least 2 pivot lows lie within tol x H above S, and at least 2 pivot highs within tol x H below Rz (tol 0.25);
  - the Kaufman efficiency ratio of closes over the span is <= er_max (0.35).
- **Frozen.** After establishment S and Rz never move.
  - The range lasts while closes stay within [S - 0.25 A, Rz + 0.25 A].
  - It ends on acceptance outside (m_acc = 3 consecutive closes beyond a bound by more than 0.25 A), or after T_max = 300 bars with no pivot inside.
  - New pivots inside the bounds extend it in time only.
  - A deeper excursion is first evaluated as a spring or upthrust (R01, R02). Any redraw comes after resolution, as a new range object.
- **Nesting and versioning.** Each range stores its parent range from the next higher setup timeframe, and is versioned by (symbol, timeframe, R_id, pivot ids, established_at). It is never redrawn retroactively (W5P1-09).
- **Primary-test defaults are frozen:** K 5, h_max 6, L_min 20, tol 0.25, er_max 0.35, m_acc 3. Any other setting is a new trial. If R01 or R02 results appear under one range setting only, treat them as overfit.
- **Variants (counted).** S as the median of touching lows; the MI RANGE regime band for comparison.

### 6.4 W5-P04 Bar primitives (ADOPT; one implementation for W5 and the batch-2 VSA rules)

For each closed bar t:
- **Ranges.** `rng = H - L`. `TR = max(H, C_{t-1}) - min(L, C_{t-1})` (Wilder). Weis's one-sided TR: `TRu = H - C_{t-1}` in an up context, `TRd = C_{t-1} - L` in a down context (p.122).
- **Close location.** `CLV = (C - L) / rng`, or 0.5 when rng = 0. `CLV_TR = (C - min(L, C_{t-1})) / TR`, used whenever |O - C_{t-1}| > 0.1 A: quarterly rolls, after maintenance, and TradFi perpetuals when the underlying market is closed (p.50).
- **Classes.**
  - `rng_pct` = percentile of TR among the previous N_b bars (N_b 20): NARROW if <= 0.2, WIDE if >= 0.8.
  - Close: LOW if CLV <= 0.33, HIGH if >= 0.67, MID otherwise.
  - OUTSIDE bar: H > H_{t-1} and L < L_{t-1}. INSIDE bar: H <= H_{t-1} and L >= L_{t-1}.
  - Up or down bar by C against C_{t-1}.
- **Flow.** `net_t = 2 x tb_t / v_t - 1` (taker imbalance from the kline field).
- **Units.** Every distance is in ATR or percent units, never raw price (p.35).
- **Not included:** `open_loc` (REJECT, W5P2-84).
- **Merge with batch 2.** BATCH-2.md was not on disk when this was written. The batch-2 VSA bar rules (no demand, no supply, stopping volume, test, climax, upthrust bar) should be expressed with these primitives and with R06 and R15, not implemented a second time.

### 6.5 W5-R01 Spring (long) — PRIMARY

- **Context.** An established range (P03) on the setup timeframe with frozen S, Rz, H. CTX must be UP or FLAT. In CTX DOWN the event is recorded and only R12 may use it.
- **Episode.** Starts at the first bar p with `L_p < S - pen_min x A` (pen_min 0.05). P = lowest low of the episode so far; depth D = S - P.
- **Abort (a breakdown, not a spring)** if any of these hold:
  - D > min(pen_H x H, pen_A x A) (pen_H 0.35, pen_A 1.5; the QQQ break of 82% of range height was too deep, pp.74-75);
  - m_acc = 3 consecutive closes < S - 0.25 A;
  - bar p has both the highest TR and the highest RV of the last 100 bars.
- **Confirmed** at the first bar r with p <= r <= p + J and `C_r > S` (J 3). Event time = close of r.
- **Class**, from the episode's highest-RV bar (one classifier, not a requirement):
  - SPR_LV: vol_pct_bar <= 0.5 (no supply; pp.76-77, 88-89).
  - SPR_HV_ABS: vol_pct_bar >= 0.8 and that bar's CLV >= 0.5 (heavy effort, little downward result; pp.77-78).
  - SPR_HV_WEAK: vol_pct_bar >= 0.8 and CLV < 0.33. Traded only through the test (R03).
  - SPR_MID: otherwise.
- **Flags (features, secondary analysis only):**
  - SPR_GAP: a reclaim bar with RV >= p80 and CLV >= 0.8 after a low-volume penetration (pp.87, 119).
  - SPR_SOT: an extension below the prior swing low smaller than earlier pushes, on the lowest volume of all support penetrations in the decline (pp.54-55).
  - SPR_ZONE: P inside a prior vertical zone or on an axis or crisscross level (R17; pp.58-59, 88).
  - SPR_NEST: P also undercuts a higher-timeframe pivot low (p.82).
  - SPR_SECOND: a tiny second penetration of an earlier spring low (p.77).
- **Entry.** Primary is **E2**: a buy-stop at max(H_r, H_{r-1}) + 1 tick, valid for 3 bars, cancelled on any close < P (p.76). Secondary: E1 at the close of r (filled at the next open in tests); E3 = R03.
- **Stop.** P - max(0.1 A, 2 ticks, spread), as an exchange-side STOP_MARKET. Both trigger types are tested, with penetration measured on the matching price series.
- **Targets.**
  - T1 = Rz - 0.1 A with a partial exit of 0.5.
  - The rest trails under each newly confirmed fine-wave low (pp.132-134).
  - Time exit after 10 bars if T1 is not reached (the book's 1-10 day swing remark, p.77, sets only this search range: 3-20).
- **Pre-trade check.** (T1 - entry - cost) / (entry - stop + cost) >= 1.5 with cost = entry x cost_rt, otherwise NO_TRADE.
- **Invalidation.**
  - Any close below P, or the stop.
  - Failure to rally away: within 5 bars after entry, at least 2 up-attempts close with CLV <= 0.33 and no close exceeds S + 0.25 H. Then exit at the next close (pp.58, 77).
- **Primary test.** 1h and 4h, all classes pooled, E2, CTX gate on, defaults above.
- **Secondary (counted).** 15m on the top liquidity tier only (cost is 0.4R or more on median perpetuals); 1d pooled; E1, E3, classes, flags.
- **Baselines.**
  - (a) Matched random entries.
  - (b) The current MI sweep_rev setup, which requires a volume spike.
  - (c) Following the breakdown on the same events (R12 plain variant), because stop clusters below support often make price accelerate (Osler 2003, 2005; T029).
- **Ablations.** Each class and flag; HTF gate off; the TR-only twin (R22).
- **Context from the literature (skeptic).** No systematic test of Wyckoff springs was found. Detected support levels bounce more often than chance (Osler 2000; Garzarelli et al. 2014; Chung & Bellotti 2021), but stop clusters drive breaks (Osler 2003). In crypto, daily reversal concentrates in illiquid coins while large coins show momentum (Zaremba et al. 2021). Report results by liquidity tier and as beta-adjusted R.

### 6.6 W5-R02 Upthrust (short) — secondary

- **The mirror of R01** at the frozen range top Rz, with these differences.
- **Gate.** Short only when CTX is DOWN or FLAT. In CTX UP an upthrust is only an exit or tighten signal for longs: of eight S&P upthrusts in the 2002-2007 uptrend, six gave short declines with no lasting effect (p.99).
- **Penetration.** `H_p > Rz + 0.1 A` (an 18-cent poke on a $60 stock is a double top, p.99). Cap min(0.35 H, 1.5 A). The book's 10-15% of price limit is not imported (W5P2-61).
- **Breakout-bar flags:**
  - UT_NARROW: rng_pct <= 0.4 and CLV <= 0.5 (pp.96, 100).
  - UT_EFFORT: vol_pct_bar >= 0.8 and CLV <= 0.5.
  - UT_LOWVOL: vol_pct_bar <= 0.4 (the intraday stop-run type, pp.102-103).
  - CLOSE_CLUSTER: standard deviation of the last 4 closes <= 0.3 A at or above Rz with no net progress (pp.100-102).
- **Confirmation (variants, counted):**
  - U1: the first close back below Rz within 3 bars.
  - **U2 (default):** a close < min(L_breakout, L_{breakout-1}) within 2 bars (pp.96-97).
  - U3: an outside-down bar with CLV <= 0.33 and C < min(L over t-4..t-1) (pp.97-99).
  - U4: the first failed bar f after the high (H_f <= H_{f-1} and L_f < L_{f-1}), then a sell-stop at L_f - 1 tick valid for 3 bars (pp.56-58).
- **Entry.** At the confirming close (next open in tests), or at the U4 stop.
- **Stop.** The highest high since the breakout + max(0.1 A, 2 ticks).
- **Exits.** T1 = S + 0.1 A; trail to the high of each new confirming down bar or each confirmed fine-wave high; time exit after 10 bars. Every short has an exit, since an upthrust is ending action, not a permanent top (pp.100-102).
- **Invalidation.**
  - A close above the upthrust high.
  - Absorption negation: within 2 bars, ranges narrow, no lower low, CLV >= 0.5 and vol_pct_bar >= 0.9 at a prior absorption area. Exit, or stop to break-even (pp.90, 103-104).
  - The R11 battering-ram flag vetoes the short.
- **Test.** LAB-W5 plus a breakout-follow baseline (buy a close above Rz, stop below Rz), because fading versus following depends on the regime (pp.95-96). Report funding separately. Expect INSUFFICIENT DATA: 2019-2026 is mostly bull regimes.

### 6.7 W5-R03 Secondary test (entry E3 of the R01 family, and of R15) — secondary

- **Reference event X.** A confirmed spring (R01) with low P_x, reference bar RV_x and TR_x; or a selling climax (R15). The mirror applies to upthrusts and buying climaxes.
- **Automatic reaction first.** A confirmed fine up-wave, or a rise of at least 1.0 A from P_x, must occur before a test can count.
- **Test conditions.** The next confirmed fine down-wave (wave version) or bar (bar version) with L_t in [P_x - 0.25 A, P_x + 1.0 A], and:
  - wave version: vol_norm <= 0.6 x the vol_norm of the wave that contained X;
  - bar version: RV_test <= 0.7 x RV_x and TR_test <= TR_x;
  - the lowest test bar closes with CLV >= 0.4 (pp.75-79).
- **Higher-test variant** (IBM, pp.79-80): at least 3 bars hold with lows above P_x and CLV >= 0.5. The trigger is a close above the holding area's high.
- **Entry.** At the test wave's confirmation, or a buy-stop above the test bar's high valid for 2 bars.
- **Stop.** min(L_t, P_x) - max(0.1 A, 2 ticks). Targets and time exit as R01.
- **Invalidation.** A close below P_x - 0.25 A. No test within 20 bars: the setup expires. Test volume above the limit means supply is still present.
- **Report.** Net expectancy **per spring event**, with springs that never got a test and tests that failed in the denominator. Record the test frequency by spring class: the author says high-volume springs are tested more often (pp.78-79).

### 6.8 W5-R04 Breakout test (both sides) — PRIMARY

- **Breakout event B.** A close above Rz (a frozen range top or the last confirmed coarse swing high) by at least 0.25 A, on a bar with rng_pct >= 0.8, vol_pct_bar >= 0.8 and CLV >= 0.6 (demand overcame supply, p.65).
- **Vertical zone Z** = [min L, max H] of the breakout bars (up to 3 consecutive bars meeting the conditions).
- **Pullback.** Valid while every close >= Rz - 0.25 A and every low >= min L of Z. Variant: retracement <= 50% of the breakout leg (the "normal reaction", p.133).
- **Trigger at bar t** when:
  - the last 3 bars each have TR_i <= 1.1 x TR_{i-1} and RV_i <= RV_{i-1};
  - the mean RV of the pullback is <= 0.6 x the RV of the breakout bars.
- **Flags (secondary):**
  - an NR7 or 3-bar narrow range at t (R14; p.65);
  - a spring of the pullback support on volume below every earlier penetration of that line (the author's favourite setup, p.118);
  - SHALLOW_HOLD: 2-3 narrow bars near the high with clustered closes (pp.66-67).
- **Entry.** The next open after t (primary), or a buy-stop above H_t valid for 2 bars.
- **Stop.** min L of Z - max(0.1 A, 2 ticks).
- **Exits.** Trail under confirmed fine-wave lows; time exit after 10 bars; the R10 climax exits.
- **Variant B2** (uptrends without springs, pp.90, 168-170): after a high-volume up bar off a swing low (vol_pct_bar >= 0.9), a limit buy in the lower half of that bar, stop below its low, valid for 5 bars.
- **Short mirror.** A breakdown, then a low-volume narrowing rally into the breakdown zone (pp.8-9, 114-115).
- **Invalidation.** A close below Rz - 0.5 A or below min L of Z: the breakout failed and becomes an R02 candidate. Down-bar volume rising during the pullback. No trigger within 15 bars.
- **Baselines.** Entry at the close of B with the same stop; T162 Donchian (batch 1); MI brk_vol and reclaim_rej; matched random. The denominator includes breakouts that never pulled back, because waiting can raise the win rate while lowering total R.
- **Literature.** Breakout edges did not survive data-snooping and costs in equities (Sullivan, Timmermann & White 1999; Bajgrowicz & Scaillet 2012). For Bitcoin there was no OOS predictability (Hudson & Urquhart 2021).

### 6.9 W5-R05 Shortening of the thrust (feature, exit tightening, counter-trend gate) — secondary

- **Pushes.** Confirmed fine waves in the trend direction inside the current coarse leg, which starts at anchor A (the last confirmed coarse pivot of the opposite type).
- **Push extreme.** X_i = hl_ext of push i (bar highs for up pushes, bar lows for down pushes). The book judges SOT on bar extremes, not wave turning points (pp.172-174).
- **Progress.** d_i = X_i - X_{i-1} (mirror for down).
- **SOT_up fires** at the confirmation of push n when n >= 3, d_n > 0, and d_n <= k_sot x d_{n-1} (k_sot 0.5, search 0.3-0.8).
  - STRICT variant: also d_{n-1} <= d_{n-2} (pp.80-81).
  - The default checks only the last step, because the book labels non-monotone series as SOT (p.69).
- **Volume class of push n.** SOT_LV if vol_pct <= 0.3; SOT_HV if vol_pct >= 0.7. The expected sign of each is pre-registered before any run: SOT_LV means tired trend side; SOT_HV means the other side is absorbing.
- **Routing (p.174):**
  - If n >= 5 and SOT was already flagged at n-1: TREND_TOO_STRONG, which vetoes counter-trend entries.
  - If n = 2 and d_2 <= k_sot x d_1: not SOT; route to R01 or R02.
- **Use.**
  1. Tighten with-trend stops to beyond the last confirmed counter-wave extreme.
  2. Counter-trend entries only through R08, with the HTF check and no TREND_TOO_STRONG.
- **Invalidation.** A further push with d_{n+1} >= d_{n-1} (the thrust re-expanded). A counter-trend position after SOT is exited if the response wave is weak: vol_pct <= 0.3 and no break of the last push's origin (pp.158-160).
- **Test.** Forward returns over the next 1, 3 and 10 fine waves and 4 h and 24 h, against all push confirmations and against the simulated-zig-zag null, split by trend regime. Then the tighten rule against an unchanged ATR trail: does it cut giveback without cutting expectancy?

### 6.10 W5-R06 Effort versus result (ALREADY PLANNED: T058/T036 module, extended)

- **Wave level**, for each completed wave w against the last N_w same-direction waves (or the waves since anchor A). `ER_w = len_atr_w / vol_norm_w`.
  - (a) EVR_EFFORT_NO_RESULT: vol_pct >= 0.8 and either len_pct <= 0.3 or the extension beyond the previous same-direction extreme is <= 0.25 R_w. Bearish on an up-wave, bullish on a down-wave (pp.130-136, 158-159, 193).
  - (b) EVR_RISING_EFFORT: volume above the previous same-direction wave while the length is shorter. An exit signal (pp.133-134).
  - (c) EVR_FLAT_WEAK: a counter-trend wave with dur_pct >= 0.8, vol_pct >= 0.7 and an angle (len_atr / dur_min) at or below its 30th percentile. Read as continuation of the prior trend (pp.167, 171-172, 186-187).
  - (d) EVR_EASE: len_pct >= 0.7 with vol_pct <= 0.3 (p.108).
- **Bar level**, shared with T058 and the batch-2 VSA rules:
  - EVR_BAR_HV_NARROW: vol_pct_bar >= 0.9 and rng_pct <= 0.3.
  - EVR_BAR_HV_OPPCLOSE: vol_pct_bar >= 0.9 on a down bar with CLV >= 0.6, or on an up bar with CLV <= 0.4.
- **Location decides the reading** (pp.53-54). LOC is one of: RANGE_TOP, RANGE_BOTTOM (outer 0.2 H of P03); RETEST_OF_CLIMAX (within 1 A of an R15 climax extreme); MID_TREND.
  - A low-volume narrow bar with CLV <= 0.33 is NO_DEMAND in MID_TREND during a decline or on a rally attempt.
  - The same bar is NO_SUPPLY at RETEST_OF_CLIMAX, or at RANGE_BOTTOM after a spring.
- **Provisional alert.** Volume building without progress inside the running wave (pp.147-148): alerts and trailing only.
- **Status.** Every flag is a feature labelled DATA (single-venue volume). None is an entry on its own.
- **Test.**
  - Pre-register the expected sign for every flag x location x trend cell.
  - Forward returns over the next 1, 3 and 10 waves and 1, 4 and 24 h, net of a round-trip cost.
  - Controls: unconditional; volume shuffled within hour-of-week.
  - Report reversal and continuation rates both (T058: the same bars can come before breakouts).
  - TR and duration twin (R22).
  - Head to head: wave-level flags against the batch-2 bar flags (W5P3-28).
  - Promotion only as an input to R07, R08 or R15, or to the opportunity score after M§72 calibration.

### 6.11 W5-R07 Change of behaviour (state; feature and exit) — PRIMARY as an exit

- **Anchor A.** The last confirmed coarse pivot opposite the current leg. Variants: the last R04 breakout bar; the last R15 climax extreme.
- **Bearish CoB** fires at the confirmation of fine down-wave w inside the up-leg, before any confirmed coarse lower low, when at least n_min = 3 down-waves exist since A and:
  - **VOL mode (default):** vol_norm_w > the maximum vol_norm of the down-waves in (A, w);
  - DUR mode: dur_min_w > the maximum of those waves;
  - LEN mode: len_atr_w > the maximum of those waves;
  - ANY / TWO modes: at least one / two of the three (pp.146, 164, 167, 175, 177).
  - DUR and LEN are the venue-independent twins of VOL.
- **Strength.** ratio_cob = vol_w / the preceding up-wave's volume; ratio_cob2 = vol_w / the sum of the 2 preceding up-waves. STRONG if ratio_cob2 >= 1 (pp.195, 197).
- **Bar version** (1h, 4h, 1d; pp.58, 60-62, 70): a down bar with TR >= the max TR of all down bars since A, CLV <= 0.33, and C <= min(C over t-3..t-1). Flag OUTSIDE if it is also an outside bar.
- **Bullish CoB** is the mirror (pp.117, 161, 177). Bar version: an outside up reversal with CLV >= 0.8, the strongest close in 8 bars, RV >= p80.
- **State.** COB_BEAR stores H_top (highest high since A), L_c (low of wave w), vol_c, dur_c. It stays active until:
  - negated: an up-wave makes a new high above H_top with vol_norm > vol_c;
  - or the next coarse pivot confirms;
  - or T_cob = 20 fine waves pass.
- **Test.**
  - Feature first: the probability that the leg has ended (no new high above H_top within 20 fine waves) after COB_BEAR against other down-waves, and against a permutation null that shuffles wave order within the leg. If wave sizes were exchangeable, the n-th wave would be the largest by chance with probability 1/n.
  - **Primary exit spec:** exit longs on a STRONG COB_BEAR, against an ATR trail on the same entries.
  - The anchor rule and mode are pre-registered (default: coarse pivot, VOL). Other modes are counted trials. Entries use the CoB only through R08.

### 6.12 W5-R08 Post-CoB entries — PRIMARY at the coarse scale

- **Scale (skeptic correction).**
  - Primary: the trigger scale is the P01 coarse scale R_c, and the structure (gate) scale is 2.5 x R_c.
  - A variant is rejected outright if its median stop is below **8 x cost_rt x price**, which keeps cost at or below about 0.125R.
  - Weis's own waves (2-25 bps) cannot be copied.
  - Tier 2 tick-bar versions run only after Tier 1 passes.
- **Precondition.** COB_BEAR active (R07), with H_top, L_c, vol_c, dur_c. Distances below are in units of R (the trigger scale's reversal size).
- **Trigger A, low-volume retest** (the author's usual entry, pp.164, 174):
  - the next completed up-wave u has H_u <= H_top + eps_u x R (eps_u 0; 0.25 is the upthrust variant, p.168);
  - vol_norm_u <= q_A x vol_c (q_A 0.5, search 0.25-0.8; the Euro example was 1,100 against 4,100, p.164);
  - fires at u's confirmation.
  - Variant A2 (springboard mirror): u is also the smallest wave of the structure, with len_pct and vol_pct both <= 0.2 among waves since A (pp.161, 166-167).
- **Trigger B, direct break** (pp.192, 195-196): before A fires, a close below L_c - 1 tick within N_B = 2 x dur_c base bars of the CoB confirmation. A and B are one-cancels-other.
- **Variant C, continuation retest** (pp.37, 151-153): after a with-trend wave with vol_pct >= 0.8, a counter-wave retracing less than 50% of it with vol_norm <= 0.5 x its volume. Enter with the trend at the counter-wave's confirmation.
- **Entry.** A price-capped marketable IOC at the trigger close (T012).
- **Stop.** A: H_u + 0.25 R. B: H_top + 0.25 R. C: beyond the 50% level + 0.25 R (pp.151-152).
- **Exits.**
  - T1 = 1.0 x (H_top - L_c) beyond the entry (search 0.5-2), or the next R17 level if closer.
  - Trail beyond confirmed trigger-scale wave highs; R09 and R10 exits; time exit after 20 trigger-scale waves.
- **Gates.**
  - The structure scale must agree, by its leg direction or its own CoB (two wave sizes, pp.176-177).
  - No short while the HTF state is a strong uptrend, unless price is at an HTF range top.
- **Long side.** The exact mirror after COB_BULL. The bottom sequence is: shrinking down-waves, a down-wave with no new low, the largest up-wave, then the smallest pullback (pp.161-162, 166-167, 176-177, 189-190, 196-198).
- **Cost check.** (T1 - cost) / (risk + cost) >= 1.5.
- **Cancel** the pending plan if u makes a new high above H_top on vol_norm > vol_c, if COB_BEAR expires, or if nothing fires within 15 x dur_c base bars. After entry, exit on the stop or on an opposite CoB.
- **Test.**
  - Primary = A+B OCO with the defaults. A alone, B alone, A2 and C are counted secondary trials.
  - B must also beat a plain breakdown entry. C overlaps R04 and is counted once.
  - Include the 0.3-0.5 s latency variant.
  - Report by liquidity tier with the TR/duration-only twin, to measure what Binance-only volume adds.

### 6.13 W5-R09 Trend-wave shrinkage exit — PRIMARY as an exit

- At the confirmation of trend-direction wave n, compare it with wave n-1:
  - s_len: len_n < 0.7 x len_{n-1};
  - s_dur: dur_n < 0.7 x dur_{n-1};
  - s_vol: vol_norm_n < 0.7 x vol_norm_{n-1} (each ratio searchable 0.5-0.9).
- **SHRINK_ALL** (all three hold): take profit on with-trend positions (pp.62, 145, 165). Examples: AUD 36 then 6 minutes, 21 then 5 pips, 2,038 then 1,305 contracts (p.165).
- **SHRINK_2** (two of three): tighten the stop to beyond the last confirmed counter-wave extreme.
- **Counter-wave growth.** A counter-wave whose length and duration both exceed the max of the previous 3 counter-waves is treated like a CoB (R07).
- **Exception (p.145).** When trend waves shrink on falling volume but no counter-wave carries EVR_EFFORT_NO_RESULT or a CoB: tighten only, never reverse.
- **Test.** On fixed entry sets (R01, R04, R08 and a generic trend entry), compare the SHRINK_ALL exit, the SHRINK_2 tighten, an ATR trail and a time exit.
  - Report expectancy, giveback (MFE minus realised), holding time, funding paid, and the share of R from the top 5 trades. Trend profits come from a few large winners, which early exits can cut.
  - Report SHRINK_ALL's base rate under shuffled wave sizes.

### 6.14 W5-R10 Climax and exhaustion exits — PRIMARY as exits

These rules only reduce exposure, and they are evaluated at wave confirmation or bar close:
1. **SPEED_CLIMAX.** A trend wave with speed >= 3 x the median speed of the previous 5 same-direction waves, at push n >= 3 (p.165). Tighten the stop to within 0.25 A of the last close, or take a partial profit.
2. **VOLUME_CLIMAX.** A bar with vol_pct_bar = 1.0 over the last 120 bars and rng_pct >= 0.8, while price is above the active channel's upper line (R16) or at least 2.5 A above EMA20. The EMA version is primary until R16 is validated. If the next bar's RV is higher still, trail the stop below the two bars' low (pp.67-68, 70).
3. **SINGLE_BAR_SHARE.** At a wave's end, one bar holds at least 25% of the wave's volume (pp.195-196). Exit on the first counter bar.
4. **ADR_USED.** Open profit >= 0.8 x ATR_1d within one rolling 24 h (p.148). Partial exit of 0.5 only.
- **Removed:** COUNT_MET (P&F counts are unmeasured; R20).
- **Test.** Each add-on against the base exit on the same entry sets. Report expectancy, CVaR of trade R, results with the top trades removed, funding and turnover. Crash replays are mandatory, because climaxes cluster on crash days.

### 6.15 W5-R11 Absorption state under resistance (long) — secondary, low priority

- **State conditions**, evaluated at each close over a box of the last N_box bars (12, minimum 3):
  1. PRESSING: the box's highest high is in [Rz - 0.5 A, Rz + 0.25 A] and the last 3 highs are within 0.5 A of Rz.
  2. RISING SUPPORTS: at least 2 consecutive higher confirmed fine-wave lows in the box.
  3. SHALLOW: Rz minus the box minimum low is <= 0.382 x the preceding up-leg.
  4. CLOSES CLUSTERED HIGH: standard deviation of the last 4 closes <= 0.3 A, each CLV >= 0.5 (pp.109-110).
  5. FAILED THREATS >= 1: a bar with rng_pct >= 0.8 and CLV <= 0.33 (or an outside-down bar) not followed within 2 bars by a lower low (pp.107-108).
  6. The mean RV of up bars >= the mean RV of down bars.
- **Discriminator (pp.111-113).** If the two highest-RV bars in the box are down bars AND the last two up bars' gains were erased within 1 bar, the state is UPTHRUST_RISK instead (an input to R02).
- **Battering-ram flag (p.111).** At least 3 tests of Rz with rising, shallower pullback lows. It vetoes R02 shorts.
- **Resolution triggers (long):**
  - (i) a close > Rz + 0.1 A: buy at the next open, stop below the box's last higher low;
  - (ii) an outside-up bar with the highest close of the move: buy, stop below its low (pp.108-109);
  - (iii) a spring of the box low (R01).
- **Timeout.** No resolution within 2 x N_box bars: the state expires.
- **Failure flip (pp.186-187).** A close below the box minimum low sets ABSORPTION_FAILED, a bearish feature.
- **Levitation context (p.108).** A steady slope with ATR percentile <= 0.3 and pullbacks <= 0.5 A. It ends on a bar with rng_pct >= 0.9 and vol_pct_bar >= 0.9.
- **Test.**
  - State study first: how often absorption boxes resolve up, resolve down or time out, against matched boxes near resistance.
  - Only if the state shows lift, test triggers (i)-(iii). Trigger (i) must beat the R04 and T162 breakout baselines.
  - Expect low precision: the author calls absorption the hardest behaviour to read (p.115).

### 6.16 W5-R12 Failed springs, hugging the low, plain breakdown (short) — PRIMARY (the follow twin of R01)

- **Context.** An established range (P03) or CTX DOWN, with support S.
- **(a) HUGGING.** In the last 7 bars at least 5 closes are <= S + 0.2 H, no close is >= S + 0.5 H, and rally attempts close with CLV <= 0.5 (pp.58, 77, 108).
- **(b) FAILED_SPRINGS.** At least 2 R01 events (including those recorded in CTX DOWN) at the same S (within 0.25 A) in the last 50 bars, with:
  - declining post-spring rally highs;
  - the last rally's mean vol_pct_bar <= 0.4 and rng_pct <= 0.4 (no demand; pp.93-94, 113).
- **Trigger** when (a) or (b) holds: a close < min(S, the lowest spring-attempt low) - 0.1 A. Short at that close (next open in tests).
- **Stop.** The highest high since the last spring attempt + max(0.1 A, 2 ticks).
- **Exits.** T1 = S - 0.5 H (search 0.5-1 H); trail beyond confirmed fine-wave highs; time exit after 10 bars.
- **Plain variant (the primary twin of R01).** The same trigger without the (a)/(b) filter, on the same range events that R01 sees. It tests "follow the break" against "fade the break".
- **Counted secondary variants:**
  - BIG_BAR_HOLD (pp.114-115): a reference down bar with rng_pct >= 0.9 and vol_pct_bar >= 0.9; at least 5 following bars inside its range; any spring-like bar erased by the next bar; the last 3 bars NARROW. Short on a close below the reference low.
  - TOP_FAILED_SPRING (pp.91-93): a recovery bar Rb with CLV >= 0.8, then a bar with no higher high and C <= min(L over t-3..t-1). Short, stop above H_Rb.
  - R15's backbone-break short duplicates this rule and is counted once.
- **Invalidation.** A close back above S + 0.25 H. A bullish CoB (R07) before the trigger cancels it.
- **Test.** LAB-W5 against the plain variant, to see whether the hugging and failed-spring filters add value. Report CTX DOWN and CTX FLAT separately. Thin-alt short squeezes are a known risk; report results by tier.

### 6.17 W5-R13 Two-bar grammar (KNOWLEDGE ONLY)

- A categorical description of each closed bar against its predecessor: range class, CLV_TR class, the signs of H, L and C changes (a tie when <= 0.1 A), gap class (|O_b - C_a| > 0.1 A), and the trend state.
- The ten named cases of Fig 4.1 (pp.47-51) are brain background: C1 stalling downthrust; C2 sellers in control; C3 bar wholly below the prior low; C4 key reversal; C5 failed rally; C6 hinge; C7/C8 gap cases on true range; C9 no demand; C10 ambiguous.
- The author warns they are not templates (p.47), and context reverses them (pp.51-52).
- **Only C4** (L_b < L_a and C_b > H_a; stop below L_b) is tested, as one setting in the batch-3 candlestick/key-reversal family, never as its own family.
- An optional pooled conditional-return screen with Benjamini-Hochberg control is allowed if cheap, with the UTC-offset test mandatory.

### 6.18 W5-R14 Narrow-range compression (settings inside the compress_exp / T110 ledger) — secondary

- **Patterns at bar t** (pp.62-67):
  - NR4: TR_t < TR of each of the previous 3 bars.
  - NR7: the same against the previous 6 bars.
  - ID: inside bar. ID_NR4: both.
  - NR2B: two-bar range = smallest of the last 20 such windows.
  - NR3B: the three-bar version.
- **Direction.**
  - BIAS = the HTF trend sign (Crabel found the trend decides whether a 3-bar narrow-range move persists 2-5 bars).
  - Plus the internal reading: closes clustered with CLV >= 0.5 and rising lows give a long bias; rallies closing poorly give a short bias.
- **Entry.** Stop orders at H_t + 0.1 A (long) and L_t - 0.1 A (short), valid 1 bar (search 1-3). With a BIAS, only that side; without one, an OCO pair. Crypto has no opening range, so the pattern's own high and low replace Crabel's offset.
- **Stop.** The opposite end of the pattern.
- **Exit.** The expansion bar's close (trend-day variant) or after 2-5 bars (swing variant).
- **NR_NEW_HIGH flag** (pp.56-57, 96, 100): a new 20-bar high on a bar with rng_pct <= 0.3 and CLV <= 0.6 right after a WIDE up bar. It is a feature for R02 and for long-side tightening.
- **Apex.** The SLB apex entry (pp.43-44) is KNOWLEDGE ONLY: one chart, six conditions. Results are reported split by apex state (at least 3 confirmed coarse waves of shrinking len_atr) as a diagnostic.
- **Test.** 1h, 4h, 1d with UTC-offset robustness; baselines MI compress_exp and random stop-entries at the same distance and holding time. The evidence is practitioner work (Crabel 1990, "rough" formats). Squeeze-type rules were unprofitable after costs (Lento et al. 2007, T110).

### 6.19 W5-R15 Climax chain: selling or buying climax, automatic reaction, secondary test, backbone break — secondary

- **Selling climax (SC) at bar t:**
  - L_t = the lowest low of the last 50 bars;
  - RV_t is the maximum of the last 100 bars, or vol_pct_bar >= 0.95;
  - rng_pct >= 0.9;
  - no close below L_t - 0.5 A within the next 3 bars.
  - **The event time is t+3**, the end of the follow-through window.
- **Automatic rally (AR).** Within 1-10 bars, a rise of at least 1.5 A from L_t, or a confirmed coarse up-wave. H_AR is its high.
- **Secondary test (ST).** The next return with L_ST in [L_t - 0.25 A, L_t + 1.5 A], RV_ST <= 0.6 x RV_t and CLV >= 0.4 (pp.41-43). If the SC bar closed with CLV <= 0.33, the ST is required (pp.53-54).
- **Long trigger.** A close above the ST bar's high, or R08 trigger A after a COB_BULL. Stop below min(L_t, L_ST) - buffer; T1 = H_AR.
- **Buying climax (BC)** mirror (pp.121-122): a new 50-bar high with the highest RV and TR, an automatic reaction down, an up-test on RV <= 0.6 x the BC bar.
  - Backbone-break short: a close below min(L_ST, L_AR) on a bar with rng_pct >= 0.8 and vol_pct_bar >= 0.8, stop above H_ST. This is counted once together with R12.
- **Batch-2 merge.** These are the bars batch 2 (VSA) calls selling/buying climax and stopping volume: one implementation, two names.
- **Invalidation.** SC: a close below L_t - 0.25 A before the trigger, or ST volume above 0.6 x the SC volume. BC: a new high above the BC high.
- **Test.**
  - Event study first: forward returns after SC and BC with and without an ST.
  - Then LAB-W5 on 1h, 4h, 1d and on coarse 1m waves.
  - Survivorship is critical: coins that crashed and never recovered were delisted, which flatters buy-the-climax rules.
  - forceOrder only as a qualifier: it is a size-biased sample (T011).

### 6.20 W5-R16 Point-in-time lines and channels (Tier 3 feature screen)

- All lines use confirmed coarse pivots and store their anchors and valid-from bar.
- **Line types.**
  - DEMAND line: through two confirmed swing lows P1 < P2 with no bar low between them below the segment. VALID only from the first close above the highest high between P1 and P2 (p.16). SUPPLY line: the mirror.
  - NORMAL CHANNEL: a parallel through the highest high between the anchors.
  - REVERSE UP-LINE: through two rising swing highs, with a parallel through the lowest low between them (p.20). Down versions are mirrors.
  - WEDGE_ACTIVE: a demand line and a reverse up-line both rising, the lower one steeper, meeting within 3 x the anchor span.
  - Broadened channels are excluded from the first grid.
- **Features at each close:**
  - signed distance in A to each valid line;
  - OB_CHANNEL: C > supply parallel + 0.1 A;
  - REV_OVERSHOOT: H above the reverse up-channel's upper line;
  - LINE_BREAK: a close beyond a line by at least 0.25 A AND follow-through (the next bar extends at least 0.25 A further) AND a break bar with rng_pct >= 0.7 and CLV in the break direction;
  - SHELL_DIVER: after a demand-line break, the next confirmed up-wave fails below both the prior high and the supply parallel (bearish), or makes a new high (resumes);
  - BREADTH: the share of the universe with REV_OVERSHOOT on the same bar, as regime context only.
- **Expiry.** A line expires on a close beyond it with follow-through, or after 3 x span bars without a touch. It is never redrawn; a new line is a new object.
- **Test.**
  - Conditional forward returns by trend for OB_CHANNEL, REV_OVERSHOOT, SHELL_DIVER and confirmed against unconfirmed LINE_BREAK.
  - OB_CHANNEL against RSI(14) > 70 with equal event counts.
  - BREADTH against market returns and drawdowns over the next 1-7 days.
  - The leakage test is essential.
  - No other rule depends on lines until a screen passes.

### 6.21 W5-R17 Horizontal level store (tested inside the T083/T029 level ledger)

- **Store.** Per symbol and timeframe, every confirmed coarse pivot and every frozen range bound, with timestamps.
- **Level types.**
  - AXIS: touched at least once from above as support and once from below as resistance (pivot within 0.2 A; pp.13-14, 27-28).
  - CRISSCROSS: crossed by at least 3 alternating closes within 50 bars (pp.58-59, 122).
  - ICE LINE: range support after price closed below it (pp.37-39).
  - VERTICAL zone: [min L, max H] of trend bars or a wave with speed_pct >= 0.8 and vol_pct >= 0.8 (pp.4, 32, 88, 157).
- **Features.**
  - Distance in A to the nearest level of each type.
  - Confluence: the number of distinct levels and R16 lines within 0.3 A of price (pp.23, 29-31).
  - AXIS_RETEST_FAIL: after a close below an axis, a retest from below closing with CLV < 0.5 at or under it (p.120).
  - Distance to the nearest round number (Osler 2003; pp.147-148).
- **Use.** Location context for R01, R02, R04 and R12, and target levels for plans. Our own stops go beyond these levels with a buffer, never on them (T031).
- **Retirement.** After a close beyond a level by at least 1 A with follow-through and no retest within 100 bars, the level leaves the active set but stays in the store.
- **Test.** Reaction rate (a reversal within 0.5 A, or slowing with smaller wave lengths) at each level type against matched random levels, by timeframe. Confluence as an ablation in R01 and R02. All of it counts in the T083/T029 ledger.

### 6.22 W5-R18 Leader wave context (ALREADY PLANNED: T007, T032)

- Run P01 and R07 on BTCUSDT, ETHUSDT and an equal-weight index of the top-N perpetuals by quote volume (the analogue of Wyckoff's leader wave chart, pp.134, 194-195).
- **Features for every other symbol:**
  - LEADER_COB_BEAR / LEADER_COB_BULL: an R07 event on a leader within its last 3 waves;
  - LEADER_R08 fired;
  - DIVERGENCE: some leaders print their largest down-wave or bar in 100 bars while others make a marginal new high that fails (p.62).
  - Also perpetual against quarterly, and USD-M against COIN-M.
- **Use.** A downward-only veto first: block new alt longs while LEADER_COB_BEAR is active; never block a reduce or close. Test it as a second T007 trigger against a random veto of equal rate.
- **Lead-lag** only through T032 with its multiple-testing controls, after costs and a 0.3-0.5 s delay. The book's 21-minute UNP lag is a 2012 anecdote.

### 6.23 W5-R19 Net taker flow per wave (ALREADY PLANNED: T068, MI-F08)

- **Per wave.** `net_w = (2 x sum tb - sum v) / sum v` from the kline taker-buy field; exact per trade from the aggTrade `m` flag in Tier 2.
- **Flags.**
  - PAYING_UP_NO_PROGRESS: an up-wave with net_w >= +0.2 and len_pct <= 0.3. Aggressive buyers absorbed: bearish (pp.189-190).
  - HITTING_NO_PROGRESS: a down-wave with net_w <= -0.2 and len_pct <= 0.3. Bullish (pp.189-190).
  - NET_EXTREME: |net| in the symbol's top decile (pp.121-122).
  - Cumulative net volume inside the wave (pp.124-125; T068 CVD).
  - Volume at price inside a range, exact from stored aggTrade, else approximate (MI-F02; p.133).
- **Test.** Feature value as R06. Before any use, check redundancy against R06, T036 and T068 (partial correlation and incremental OOS value). Aggressor imbalance mostly decays within seconds (TRIAGE), so its value at wave level is UNVERIFIED.

### 6.24 W5-R20 Point-and-figure and renko counts (KNOWLEDGE ONLY)

- **Transforms** (bar types under T141):
  - P&F from closes: box b = 0.5 x ATR14 of the source timeframe, frozen per chart version; reversal r of 1-3 boxes.
  - Renko: brick s = 0.5 x ATR. A continuation needs a full s; a reversal needs 2s. A brick is emitted only when it completes (pp.187-189).
- **Counts.** Target = congestion line +/- columns x b x r (pp.131, 180-187); renko count = waves x brick + line (p.190).
- **Restriction.** Counts never enter the reward-to-risk prefilter, sizing, plan targets or R10 until an optional Tier 3 study has measured their hit rate against matched random targets at the same distance.
- **Book record.** The book's own record is mixed: on the S&P 4x3 chart "all but two counts" were unfulfilled when written, and the printed "17 columns" must be 27 (1484 - 1160 = 324 = 27 x 12; p.181).

### 6.25 W5-R21 Trend health from failed threats; optional add-on — Tier 3 / low

- **Threat bar** in an up context: a down bar with rng_pct >= 0.8, or an outside-down bar, or CLV <= 0.2 with vol_pct_bar >= 0.7.
- **Follow-through.** Within k_ft = 2 bars, a close below L_threat or below C_threat - 0.25 A gives FT_YES (a warning); otherwise FT_NO (demand dominant; pp.55-56, 69). **The event time is the end of the k_ft window.**
- **Features.** failed_threats_20 (count of FT_NO in the last 20 bars); last_threat_outcome; trend_quality = slope in A per bar / mean vol_pct_bar over the leg (steady low-volume advances are stronger, pp.91, 108). Mirror for down contexts. Any R16/R17 break counts only with FT_YES.
- **Add-on** (p.66), tested only after a base entry passes, under the batch-1 T162c constraints:
  - Trigger: a potential upthrust bar (high above the prior 4 highs, CLV <= 0.33, close about unchanged) negated by the next bar (opens within 0.25 A of the upthrust high or above, rng_pct >= 0.8, CLV >= 0.7).
  - Then a buy-stop above the prior bar's high, stop below the prior close.
  - Only while the whole position is in profit, with Risk Engine re-approval of the whole position and tighten-only stops. Never on a losing position (no martingale).
- **Test.** FT_YES against FT_NO forward returns first. The add-on must beat the no-add parent without worse CVaR.

### 6.26 W5-R22 Venue-independent proxies and the volume integrity gate (ADOPT; skeptic-corrected)

- **Venue-independent features.** Weis TR (P04), wave duration, pace and speed (P01), minutes per P&F column or renko brick. The author uses true range and time as volume substitutes (pp.60-61, 122-124, 186).
- **Twin test.** Every volume-based W5 rule runs a TR/duration-only twin in the Lab, and the volume component is kept only if it adds OOS value. Binance volume is one venue's share: about 35% of top-10 derivatives volume in Q1 2026 (CoinGlass) and about 54% on a May 2026 snapshot (DefiLlama), both from the skeptic's search.
- **Integrity gate (returns NO_TRADE for volume-based triggers; never blocks REDUCE or CLOSE):**
  - stream gaps, missing bars, maintenance windows;
  - v = 0 while TR > 0;
  - kline volume disagreeing with the aggTrade sum beyond `data.candle_vol_tol_frac` where aggTrade is recorded (MI-Q05).
- **Statistical outliers are flagged and logged only.** The formaliser's proposed residual test (|z| > 6 on log v against log TR) would censor exactly the high-volume, low-range bars that R06 and R15 are built to read, and a genuine liquidation burst is not bad data.
- **Test.** Replay known bad-data incidents; measure the false-positive rate on clean data.

---

## 7. The features the brains get

**Rules for the brains.**
- Every W5 feature is labelled DATA, or APPROXIMATE where its baseline is short, and carries its method_id and `as_of`.
- No W5 feature may raise size or confidence (M§44, M§72). Brains may use them only to explain, skip or shrink.
- Until a W5 rule passes LAB_to_PAPER, a brain plan may not use it as a trigger. It may cite it as context, and the Lab may run it in shadow.
- A plan that names a Wyckoff phase label (Phase A-E, LPS, SOS, "accumulation schematic") instead of a W5 rule id or MI setup id gets no trigger and becomes NO_TRADE (W5P1-04).
- When P01 is INVALID or R22 flags VOLUME_SUSPECT, the volume-based features are UNAVAILABLE. They are not filled in.

| Feature (rule) | What the brain sees | When it becomes available |
|---|---|---|
| Wave summary (P01, P02) | Per symbol and per scale: the last 6 completed waves (direction, length in ATR, duration, vol_pct, speed_pct, pace, net taker share), the provisional wave clearly marked PROVISIONAL, and the builder state (OK / INVALID) | Phase 10, once the golden replay, leakage canary and property tests pass |
| Trading range (P03) | Frozen S and Rz, height in ATR, age, price location band (bottom / middle / top), parent range | Phase 10 |
| Bar primitives (P04) | TR, CLV, CLV_TR, range and close class, inside/outside, taker imbalance | Phase 10 |
| Data gate (R22) | VOLUME_SUSPECT on or off; whether the TR/duration twin is in use | Phase 3/10 |
| Effort versus result (R06, T058/T036) | EVR flags with their location class (no demand / no supply / effort without result / flat weak rally / ease) | Phase 10 as DATA. Weight in the opportunity score only after the Phase 15 feature test and M§72 calibration |
| Leader context (R18, T007) | LEADER_COB_BEAR/BULL, DIVERGENCE | Phase 10. The downward-only veto acts only after its random-veto test |
| Net taker flow per wave (R19, T068) | net_w, PAYING_UP_NO_PROGRESS, HITTING_NO_PROGRESS | Phase 10 as DATA, after the redundancy check |
| SOT (R05) | SOT_LV / SOT_HV, push count, TREND_TOO_STRONG | After its Phase 15 feature test |
| Change of behaviour (R07) | COB_BEAR / COB_BULL state with H_top, L_c and STRONG | After its Phase 15 feature test |
| Absorption (R11), hugging and failed springs (R12) | Absorption state, UPTHRUST_RISK, ABSORPTION_FAILED, HUGGING, FAILED_SPRINGS | After the state-level study |
| Trend health (R21) | failed_threats_20, last threat outcome, trend_quality | After its feature test |
| Levels (R17) | Distance in ATR to axis, crisscross, ice-line, vertical zone and round-number levels; confluence count | After the T083/T029 test against random levels |
| Lines (R16) | Distances to valid lines, OB_CHANNEL, REV_OVERSHOOT, SHELL_DIVER, BREADTH | Only if the Tier 3 screen passes |
| Knowledge cards | The 48 cards in `cards-batch-5.json` | Phases 9-10 |

**Background the brains must keep.** The card summaries carry these points:
- The patterns are neither necessary nor sufficient: turns can come with no signal (p.87).
- Location changes the meaning of the same bar (pp.53-54).
- Upthrusts in uptrends rarely pay (p.99).
- An absorption reading must be followed by progress, or it flips bearish (pp.186-187).
- The book's intraday scale cannot survive our costs.

---

## 8. What must not be trusted

1. **Any result printed in the book as evidence of profit.** Examples: SLB 25 to 44, Home Depot to 35, cocoa +200%, QQQ -35%, the soybean spring gains, the S&P sell-offs, the P&F hits. Each is one chart chosen afterwards, with no failures counted.
2. **The author's claims** that springs work on every timeframe, that you can make a living trading them, that projections have "uncanny accuracy", that tape study multiplied skill tenfold, and that the method "works". All are untested.
3. **Lines, ranges and channels as drawn in the book.** The anchors were chosen with hindsight. Our point-in-time versions will look worse, and only they count.
4. **"A channel overshoot beats mathematical overbought indicators"** and **"no other trend-line break predicts as well"** (pp.18, 24, 29). These are assertions. Test them, never cite them.
5. **The book's absolute parameters**, such as 3-tick waves, 10-cent waves, a 10-15% upthrust limit or 300-pip days. They come from other markets and scales. Many sit below Binance's cost floor. Convert them to ATR units and fit them on TRAIN.
6. **"Low risk" at the danger point.** A near stop is not a high win rate. Stop clusters just beyond levels often accelerate price (Osler 2003), and on perpetuals wicks are often liquidations.
7. **Single-venue volume as "the market's" effort.** Binance volume is a large but partial sample. A volume condition counts only if it beats the TR/duration twin.
8. **Anything that depends on the open, the daily close, gaps, first-hour volume or lunch lulls**, unless re-expressed for a 24/7 market and stable across bar-boundary offsets.
9. **The 21-minute follower lag (UNP behind the S&P, p.195)** as a tradable edge. On Binance any alt lag is likely seconds and arbitraged.
10. **P&F counts as targets.** They enter no prefilter, sizing or exit until their hit rate is measured. Note the misprinted "17 columns" (it must be 27).
11. **Schematic Wyckoff phase labels as triggers.** The author himself warns against "cookie print" thinking (pp.1-3).
12. **The "composite operator" story** as anything but a reason to detect traps. The bot never places orders meant to move price or trigger other traders' stops.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-5.json`, 48 cards, valid JSON.
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on the 16 lab-candidate rule cards.
- **What `evidence_quality` grades:** how well the card's own main claim is supported.
  - **strong:** a direct reading of the book's definitions or worked example, arithmetic, or a data-hygiene fact.
  - **moderate:** a sound argument, or partial academic support.
  - **weak:** anecdote or assertion.
  - No card is evidence of profit on Binance futures.
- **Cards per verdict:** ADOPT 7, ALREADY PLANNED 10, STRATEGY-LAB CANDIDATE 16, KNOWLEDGE ONLY 14, REJECT 1.
  - Rule cards (26): ADOPT 5, ALREADY PLANNED 3, STRATEGY-LAB CANDIDATE 16, KNOWLEDGE ONLY 2.
  - Item cards (22): ADOPT 2 (W5P1-09, W5P1-69); ALREADY PLANNED 7 (W5P1-04, W5P1-14, W5P1-26, W5P2-106, W5P2-107, W5P3-11, W5P3-12); KNOWLEDGE ONLY 12 (W5P1-05, -07, -13, -25, -32, -36, -50, W5P2-36, -44, -62, W5P3-59, -75); REJECT 1 (W5P1-68, the "never cite" evidence card).
- **Items without their own card (231):**
  - Each of the 142 lab-candidate items is covered by its rule's card, which lists its conditions as flags, variants or parameters.
  - The 20 ADOPT items not carded are covered by the P01, P02, P03, P04 and R22 cards.
  - The 20 ALREADY PLANNED items not carded are standard in the spec or covered by another card.
  - The 42 KNOWLEDGE ONLY items not carded are covered by the R13, R14, R20, W5P1-04, W5P3-12, W5P3-59 and W5P3-75 cards, or are background with nothing for the brains (W5P1-01, -06, W5P2-20, -39, -48, -69, -80, -90, -93, W5P3-50, -58, -73, -76).
  - The 7 REJECT items besides W5P1-68 are covered by that card (claims) or by the P04 card (`open_loc`).

---

## 10. Notes and requests

- **Batch-2 merge.** BATCH-2.md (Holmes 2011, VSA) was not on disk when this was written.
  - W5-P04 (bar primitives), W5-R06 (effort versus result) and W5-R15 (climax chain) are written to be the single implementation of the VSA bar rules: no demand, no supply, stopping volume, test, climax, upthrust bar.
  - The batch-2 writer should reference these ids rather than define the bars again. Its names map one to one.
  - Weis adds three things to VSA:
    1. location decides the reading (pp.53-54);
    2. effort is summed per wave, not per time bar (pp.163-165);
    3. the sequence "change of behaviour, then a low-volume retest, then entry" (R07, R08).
- **Proposed TRIAGE families.** Placeholders only, to be numbered by whoever integrates batches 2-8, since T163 onwards may already be taken:
  - **TW5-a** spring / upthrust / failed-spring family (R01, R02, R03, R12). It extends T029 and refines MI sweep_rev and failed_brk.
  - **TW5-b** Weis-wave change-of-behaviour entries (R07, R08), related to MI mss.
  - **TW5-c** breakout test (R04). It refines MI reclaim_rej and brk_vol, with T162 as baseline.
  - **TW5-d** climax chain (R15), merged with the batch-2 VSA climax.
  - **TW5-e** absorption state (R11).
  - Settings added to existing ledgers rather than new families: narrow-range patterns (R14) into T110/compress_exp; level types (R17) into T083/T029; wave and renko bars into T141; leader CoB into T007/T032; per-wave flow into T068. R09 and R10 are an exit-module comparison, not a family.
- **Two proposals for the MARKET_INTELLIGENCE.md owner.** Not edited; product docs are read-only for this task.
  - (a) `sweep_rev` requires a volume spike, but the book documents low-volume springs as valid and often strong (pp.76-77, 87-89). Penetration volume should be a classifier (SPR_LV, SPR_HV_ABS, SPR_HV_WEAK), with each class counted as a trial.
  - (b) MI-DET02 is rightly close-based. Springs and upthrusts are wick events, so the W5 episode uses lows and highs for the penetration and closes for the confirmation (reclaim C > S).
- **Data needs.**
  - Tier 1 rules run on klines that are already available, with no download.
  - Tier 2 (tick or volume-bar waves, exact per-trade flow, the 0.3-0.5 s latency replay) needs recorded aggTrade or data.binance.vision dumps, which need the user's approval file by file (Q6, Q7).
  - Delisted perpetuals for the survivorship check also need approved dumps.
- **Small-sample warning.** 1d and 1w versions (terminal shakeouts, monthly springs, multi-year levels) will mostly be INSUFFICIENT DATA, because perpetual histories start in 2019 or later.
- **Files.** Only `BATCH-5.md` and `cards-batch-5.json` were written, both under `.cache/knowledge/`. Working drafts were kept in the session scratchpad. No git command was run, nothing was downloaded, and no product file was touched.
