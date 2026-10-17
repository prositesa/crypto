# Knowledge batch 1: three trading texts judged against our bot

- **Date:** 2026-10-15. Private copies of the sources are kept under `.cache/knowledge/sources/batch-1/`:
  1. **Ratia 2023.** Kristian Ratia, *Technical Analysis in Cryptocurrency Trading: A Historical and Analytical Investigation*, bachelor-level thesis, Oulu University of Applied Sciences. 93 PDF pages, all read.
  2. **Chan 2021.** Ernest P. Chan, *Quantitative Trading*, 2nd edition, Wiley. A 25-page excerpt covering the front matter and printed page 1 only. All 25 pages read.
  3. **Buček 2022.** Ondřej Buček, *Analyzing trading strategies for cryptocurrencies charts*, bachelor's thesis, Masaryk University. 46 PDF pages, all read. Printed page numbers are used below; the PDF page is the printed page plus 7.
- **How this was made:**
  - An extractor read every page and listed 83 items.
  - A judge and a skeptic each gave a verdict per item and re-read the pages that carry the weight.
  - This writer reconciled the two reviews. They disagreed on 7 items (section 3).
  - This writer also re-checked Ratia Table 3 (pp.36-37) and the "Drc" chart (p.44) directly.
- **Card file:** `.cache/knowledge/cards-batch-1.json` holds 65 cards for the brains' shared knowledge memory. Section 9 lists the 18 items that have no card, with the reason for each.
- **Consistency:**
  - TRIAGE.md (T001-T161) is unchanged. One new id is proposed: T162.
  - Nothing here changes a user-owned limit, raises risk, or weakens M§26 (no martingale) or M§55 (NO_TRADE on bad data).
  - Every rule that adds to a losing position is rejected.
  - No file outside `.cache/knowledge/` was edited.
- **Copyright:** all summaries are in our own words and short. Page numbers let the user check the originals.

---

## 1. Summary

**The honest bottom line.** None of the three texts shows that anything makes money on Binance futures:
- Ratia and Buček are student theses. Their tests are in-sample only and contain many errors. Ratia's tests are long-only spot; Buček's are fee-free.
- The Chan file is only the book's front matter: prefaces and a table of contents, with no strategy, no table and no backtest.

What the bot learns from this batch is mostly negative or about method:
- **Rules that failed.** Single-indicator rules (Bollinger, price versus EMA, MACD, RSI 30/70, SMA crossovers) lost money. Two other rules failed even with zero fees: MA+RSI, and hammer or shooting-star candles with a 1:1 target.
- **Schemes that fail on paper.** The martingale "zone recovery" and the constant-value grid fail on simple arithmetic.
- **Backtest mistakes.** The theses show mistakes our Lab must catch:
  - a signal read about 200 days late;
  - a random baseline that only looks beaten because the rules held positions less often;
  - most of a profit coming from a single month;
  - an edge on 1-hour bars that costs mostly erase.

**4 ADOPT items.** Like ADOPT in TRIAGE, these are measurements, reports or a role framing. They can only hold a candidate back or lower risk:
1. Freshness, alignment and NaN checks in the backtest engine (ratia-07).
2. Benchmarks for every Lab result: cash, buy-and-hold, short-and-hold, a random baseline matched on exposure, and a sanity check of the baseline itself (ratia-08).
3. Metalabeling as the brains' entry role (CHAN2E-01). The brains decide whether to take, skip or shrink the next trade of a validated setup, instead of calling direction. Their value is measured against a random skip filter.
4. A profit-concentration report: R per month, the best month's share, and the result with the top trades removed (BUC-05).

**1 new Strategy Lab family.** The Donchian/Turtle channel breakout with a 2-ATR stop, proposed as T162 in Tier 1 because Binance klines are enough to test it. Its evidence is weak:
- the test had zero fees and was in-sample only;
- it used four pairs, all tied to BTC;
- in one run, about 64% of the result came from one month;
- on 1-hour bars, costs took most of the edge.

It may trade only after the full pipeline and PAPER.

**1 research-tier idea.** Conditional Parameter Optimization, which picks a strategy's parameters by market regime. Tier 3, and only after T162 passes.

**The other items:** 48 are already in our plan, 17 are knowledge only, and 10 are rejected.

---

## ملخص للمستخدم

- قرأتُ الملفات الثلاثة كاملة، صفحة صفحة. لا يوجد فيها أي دليل على ربح في عقود Binance الآجلة.
  - رسالتا Ratia وBuček رسالتا بكالوريوس، اختُبرت فيهما الاستراتيجيات على بيانات الماضي فقط، وفيهما أخطاء كثيرة.
  - ملف Chan هو مقدمة الكتاب فقط، بلا استراتيجيات ولا نتائج.
- يتعلّم البوت 4 إضافات صغيرة. كلها توقف استراتيجية أو تُبطئها، ولا ترفع المخاطرة:
  1. فحص تأخّر الإشارة في الاختبار التاريخي.
  2. مقارنة كل استراتيجية بأربعة أشياء: البقاء نقداً، والشراء والاحتفاظ، والبيع والاحتفاظ، ودخول عشوائي مماثل.
  3. يصبح دور الذكاء الاصطناعي أن يقرر أخذ صفقة من استراتيجية مُثبتة، أو تركها، أو تصغيرها، بدل التنبؤ باتجاه السوق.
  4. تقرير يكشف إن كان معظم الربح جاء من شهر واحد أو من صفقات قليلة.
- استراتيجية جديدة واحدة تدخل مختبر الاستراتيجيات: اختراق قناة Donchian (طريقة Turtle) مع وقف خسارة عند 2 ATR، على فريم 4 ساعات وفريم اليوم.
  - تُختبر مع الرسوم والتمويل والانزلاق.
  - لا تتداول قبل اجتياز كل الاختبارات ثم التداول الورقي.
- مرفوض:
  - المضاعفة بعد الخسارة (Martingale).
  - الشبكة التي تشتري أثناء الهبوط.
  - كل قاعدة تضيف إلى صفقة خاسرة.
  - استخدام RSI أو MACD أو Bollinger أو المتوسطات المتحركة إشاراتِ دخول منفردة.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة، ولا شيء يضمن الربح.
- جاهز للدفعة الثانية. يفيد كثيراً لو أرسلتَ الفصول 2 و3 و5 و6 و7 من كتاب Chan.

---

## 2. Verdict counts (final, 83 items)

| Verdict | Ratia | Chan | Buček | Total |
|---|---|---|---|---|
| ADOPT (measurement, report or role framing; only lowers risk or holds a candidate back) | 2 | 1 | 1 | **4** |
| ALREADY PLANNED | 13 | 12 | 23 | **48** |
| STRATEGY-LAB CANDIDATE (backtest, OOS and PAPER required before any trade) | 0 | 1 | 3 | **4** |
| KNOWLEDGE ONLY | 5 | 3 | 9 | **17** |
| REJECT | 4 | 1 | 5 | **10** |
| **Total** | **24** | **18** | **41** | **83** |

## 3. Where the judge and the skeptic disagreed (7 items)

| Item | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| ratia-06 SMA crossover | REJECT | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | The test is invalid because the signal is stale, so it is evidence neither for nor against SMA crossovers. It is not adopted as a trigger. It may serve only as a comparison rule beside T162. |
| ratia-08 benchmarks | ADOPT | ALREADY PLANNED | **ADOPT** | LR 6.2 already has a random-entry test. It lacks cash, buy-and-hold and short-and-hold rows, exposure matching, and a sanity check of the baseline. The skeptic's own notes list these as new. |
| CHAN2E-01 metalabeling | ADOPT | ALREADY PLANNED | **ADOPT (framing only)** | T009 already covers the downward-only confidence factor. What is new is the brains' take/skip role and the way it is measured. Adopted with the skeptic's controls (section 6). This is not evidence of edge. |
| CHAN2E-05 "the strategies still work" | REJECT | KNOWLEDGE ONLY | **REJECT** | Its only possible use is as evidence, and it is anecdotal and survivor-biased. No card. |
| CHAN2E-16 Chapter 7 families | ALREADY PLANNED | KNOWLEDGE ONLY | **ALREADY PLANNED** | Every family already has a home (T069, T084, T050, T008). This keeps it consistent with CHAN2E-11 to -14. |
| BUC-37 Fear & Greed timing | ALREADY PLANNED | KNOWLEDGE ONLY | **ALREADY PLANNED** | Strategy switching is T016. Fear & Greed is forward-only context (MI-F13) and never a trigger. |
| BUC-41 platform survey | REJECT | KNOWLEDGE ONLY | **REJECT** | Not applicable: we build our own Binance-only stack. No card. |

---

## 4. The documents and their evidence quality

### 4.1 Ratia 2023: evidence quality LOW (about 1.5 out of 5)

**What it is.**
- About a third of the thesis is background on blockchain, coin categories, market efficiency and behavioural finance.
- The empirical part backtests five indicators (Bollinger Bands, EMA, MACD, RSI and SMA) in 51 settings, each run on its own.
- The test set is 22 small and mid-cap Binance spot coins quoted in USDT.
- Data runs from 2022-01-01 to 2023-04-15. After a 200-day warm-up, about 270 trading days remain, all in a falling market.
- The simulator is long-only. It buys or sells 1,000 USD on every signal row, starting from 100,000 USD, with a 0.075% fee per side and no stops.
- Results are given only as end P&L (average, median, max, min). They are compared with a random buy/sell baseline.

**Weaknesses.**
- In-sample only, on one regime.
- No buy-and-hold or cash benchmark.
- No risk metrics.
- About 1,122 backtests with no multiple-testing control.
- Coins were chosen by file size, which leaves thin tokens.
- The data was not cleaned.
- The printed code has proven bugs: the SMA and Bollinger scripts read indicator values about 200 days stale.
- Text, tables and code contradict each other in many places.
- The author's conclusion about fees is contradicted by his own Table 44.

**This writer's re-checks.**
- **Table 3 (pp.36-37).** Within each period, the worst Bollinger result is identical across all nine combinations of band width and average type (-95,521.30, -95,520.58 and -95,515.30). The band settings therefore did not change the worst case, which fits the stale-band bug.
- **The chart labelled "Drc" (Decred), p.44.** It runs from 0.006 to about 3.3. That does not match Decred's usual price of tens of USD, so the file is probably mislabelled or redenominated. The Decred price level is the reviewers' outside knowledge and is UNVERIFIED here.

**Useful for:**
- weak negative evidence on plain single-indicator rules;
- a practical list of backtest mistakes our Lab must catch.

### 4.2 Chan 2021, excerpt: evidence quality VERY LOW as trading evidence (credible author)

**What it is.** The cover, the copyright page, the table of contents, two prefaces, the acknowledgments and page 1 of Chapter 1. There are no strategy rules, parameters, datasets, tables or backtests.

**Its value:**
- **The author's opinions:**
  - metalabeling as the right use of AI;
  - alpha decay and regime change;
  - how hard it is to abandon a strategy during a drawdown.
- **The table of contents,** which works as a checklist of backtest pitfalls.
- **A map of the chapters worth requesting:** Ch.2 pp.11-31, Ch.3 pp.33-79, Ch.5 pp.93-107, Ch.6 pp.109-132 and Ch.7 pp.133-192, including Example 7.1.

**Biases:**
- The author's company, PredictNow.ai, sells the metalabeling and Conditional Parameter Optimization approaches the preface promotes.
- The claims that "strategies still work" and "readers succeed" are anecdotal.
- The book's evidence base is US equity statistical arbitrage.

### 4.3 Buček 2022: evidence quality LOW (grade D; useful only to generate hypotheses)

**What it is.**
- An informal undergraduate thesis. Its sources are mostly Investopedia and vendor pages.
- It specifies five strategies: MA+RSI, a martingale "zone recovery", a constant-value grid, a hammer/shooting-star rule, and the Turtle Systems 1 and 2.
- It backtests three of them (MA+RSI, price action, Turtle) on BTCUSD, ETHUSD, ETHBTC and BNBBTC.
- The test uses 1W/1D/4H/1H candles from 2017-08-18 to 2021-09-23, with zero fees, fully in-sample.
- Results are given in R-multiples.

**Weaknesses.**
- No out-of-sample test, walk-forward, benchmark or significance test.
- No funding or leverage.
- Fill rules and the order of events inside a bar are not described.
- At least 13 internal errors (BUC-25), including a System 2 exit that repeats its entry rule.

**Useful for:**
- the exact textbook Turtle/Donchian parameters;
- robust negative screens: MA+RSI and 1:1 candle patterns fail even with zero fees;
- sound risk lessons: martingale exposure blow-up, one month making most of a profit, and costs eating the edge on low timeframes.

---

## 5. Item table (all 83 items)

"Skeptic's warning" is the main reason not to over-trust the item.

### 5.1 Ratia 2023 (24 items)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| ratia-01 | Headline: every single-indicator long-only rule lost in median. Average -44.9%, median -61.8% (pp.34-36) | KNOWLEDGE ONLY | Brain background. T110 unchanged | Cite only as weak negative evidence. The brains must not propose these rules as standalone triggers | Most of the loss is the coins' own fall: long-only, no hold benchmark. Two of the five methods are invalid (stale signal). The tested window is uncertain |
| ratia-02 | Bollinger fade as coded, 27 settings (pp.29-30, 36-37, 90-93) | REJECT | Bandwidth stays an MI-F01 feature. T110 stays the only Bollinger candidate (Phase 15) | Keep the script as a negative test case for the freshness check and the no-averaging-down rule | It buys on every bar near the lower band, which is averaging down (M§26). The bands are about 200 days stale, and the worst result is identical across all settings |
| ratia-03 | Price-below-EMA rule, periods 5-200, contrarian as coded (pp.30-31, 37-38, 88-90) | REJECT | The EMA stays a feature and the T072 baseline | No price/EMA trigger | It accumulates on dips rather than following trends. The results track the coins' fall |
| ratia-04 | MACD above its signal line, 10 settings (pp.31-32, 38, 85-88) | REJECT | No change: MACD's information is already in the MI-F01 EMA stack | Add as a feature only if a Lab ablation shows extra value | The worst method (average -50.8%). Several settings did worse than random |
| ratia-05 | RSI 30/70, periods 7/14/21: the best method, still losing (pp.32, 39, 83-85) | REJECT | T069 trial family (Phase 10 feature, Phase 15 candidate) | An RSI-extreme rule is at most one more T069 setting: one entry, an exchange-side stop, no adding, judged against the exposure-matched baseline | "Best" is an exposure effect: it was rarely invested in a falling market. It averages down every hour. Table 49 repeats one max for all periods |
| ratia-06 | SMA crossover, 5 pairs (pp.30, 39-40, 80-82) | KNOWLEDGE ONLY | Comparison rule beside T162 | If used, give it the same ATR stop and exits as T162 and count it as a trial | Invalid test: the crossover state is about 200 days stale |
| ratia-07 | Stale-signal bug in the SMA and Bollinger scripts (pp.80-82, 90-92) | ADOPT | Phase 12 backtest CI (the LR 6.4 no-look-ahead row). Phase 15/17 reports | Freshness, alignment and NaN checks, plus signal and fill plots (section 6) | Future-perturbation and shuffled-label canaries do not catch it. LR-17 lowers the risk but does not remove it |
| ratia-08 | "TA beats random" is an exposure effect; there is no cash or hold benchmark (pp.57-62) | ADOPT | The LR 6.2 baseline row and pattern stage V1 (Phases 12, 15) | Add the cash, hold and exposure-matched random benchmarks and the baseline sanity check (section 6) | The per-coin random results are implausible: SLP -4,130 against YGG -91,194. The random figure is called both a median and an average |
| ratia-09 | Results by coin category (pp.40-56, 62-68) | KNOWLEDGE ONLY | Context (MI-F12, T032) | No rule may depend on a coin's category | Only 1-4 coins per category, and the author finds no difference. The best categories rest on the suspect "Drc" series |
| ratia-10 | Adding every bar, no stop, long-only (pp.29, 33, 80-91) | ALREADY PLANNED | M§26, M§24; PLAN RK-54/55 | Use as a negative test: every add after the first fill must be refused | The worst runs lost 92-97% |
| ratia-11 | Suggested fixed-% stop, take-profit and trailing stop, untested (p.33) | ALREADY PLANNED | T006; M§24; the LR 6.1 atr_stop primitive | Set stops in ATR units chosen out of sample. A trailing stop is only added on top of the fixed stop | No evidence |
| ratia-12 | Fee of 0.075%; the claim that "fees caused the loss" is false (pp.29, 58, 69) | ALREADY PLANNED | LR 6.4 fees and funding; T051 | Show gross and net side by side. Never blame fees without both | Fees added only about 0.6 points of loss (Table 44). The printed code has fee = 0.0 as the active line |
| ratia-13 | Spot trade prints thinned to one per hour, with no OHLC bars (pp.27-28, 58) | ALREADY PLANNED | LR 6.4 data row; Q6 approvals | Spot results do not transfer to perpetuals | An indicator "period" is a count of rows, not a timeframe |
| ratia-14 | Universe chosen by file size (pp.27-28, 68) | ALREADY PLANNED | MI-D15; point-in-time universe | Small addition: split Lab reports by liquidity bucket | Survivorship bias; thin narrative coins |
| ratia-15 | Price anomalies left in the data: the "Drc" jump, the WAVES spike (pp.37, 43-44, 66) | ALREADY PLANNED | MI-Q02, MI-D15, M§55, LR-17 | Small addition: a symbol-identity check, exclusion of listing periods, and results with and without the top outlier symbol | The series labelled Decred is probably mislabelled (UNVERIFIED), yet it drove the "best coin" results |
| ratia-16 | One bear-market regime, in-sample (pp.12, 34, 69-70) | ALREADY PLANNED | TRIAGE pipeline; LR 6.2 regime coverage; M§35 | A result from one regime stays REGIME_SPECIFIC | The charts suggest the files start in 2021, contrary to the text (UNVERIFIED) |
| ratia-17 | About 1,122 backtests with no multiple-testing control (pp.36-39, 62) | ALREADY PLANNED | T113; LR 6.3 | A flat grid means there was no edge, not that the rule is robust | The best run (+99.9%) is the maximum of many draws |
| ratia-18 | Only end P&L reported; broken win counter (pp.34-36, 81-92) | ALREADY PLANNED | M§47, M§42; LR 8.1 | Nothing new | None |
| ratia-19 | Text, tables and code contradict each other (pp.29-32, 57-58, 70) | ALREADY PLANNED | LR 6.1; the LR 6.4 run manifest | Generate descriptions from the spec actually run | None |
| ratia-20 | Combine indicators; re-select methods as the market changes (pp.27, 70) | ALREADY PLANNED | T059, T016 | Each combination counts as a trial | Opinion only |
| ratia-21 | Single-narrative tokens collapse on one event (pp.20-21, 48-51) | ALREADY PLANNED | Phase 4 cluster cap; T008; MI-D15 | A note for the brains | A two-coin anecdote |
| ratia-22 | TA theory background (pp.7-8, 23-26) | KNOWLEDGE ONLY | Background | None | No evidence. No card |
| ratia-23 | Compute limits of raw trade tapes (pp.69-70) | ALREADY PLANNED | LR-19 | Never load raw tapes whole on the router; stream by symbol and day | LR-19 still has desktop wording (section 10) |
| ratia-24 | Simulator configuration (pp.29, 33, 80-93) | KNOWLEDGE ONLY | Background | Tag every Ratia number: spot, long-only, no stops, small caps, 2022-23, in-sample | Nothing in it resembles our execution model |

### 5.2 Chan 2021 excerpt (18 items)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| CHAN2E-01 | Metalabeling: ML estimates the chance that your own simple strategy's next trade wins (PDF p.14) | ADOPT (framing) | Phase 9-10 brain prompts; the LR 6.1 overlay-value diagnostic; T009 | The brains take, skip or shrink named validated setups. Record every base signal. Measure the gain over the spec-only book and over a random skip filter (section 6) | An assertion with no data, and the author's company sells it |
| CHAN2E-02 | Direct AI prediction has low signal-to-noise (PDF p.14) | KNOWLEDGE ONLY | Brain background; M§44 | The brains' direction calls never raise risk | Opinion plus one anecdote |
| CHAN2E-03 | Alpha decays through crowding and regime shift (PDF pp.14-15) | ALREADY PLANNED | T034, T016, M§37, LR §10 | Log Binance structure changes (RPI, funding-interval changes, listings) as regime events | No measurement |
| CHAN2E-04 | The author leaves abandoning a strategy in drawdown to judgement (PDF p.15) | ALREADY PLANNED | LR 8.5 demotion; T139, T034, T115 | Keep it a pre-committed rule. The brains may write a note and can only lower risk | Do not copy the discretion |
| CHAN2E-05 | The book's strategies "still work" (PDF pp.13-14, 16) | REJECT | None | Never cite it | Anecdotal and survivor-biased. No card |
| CHAN2E-06 | Start simple (PDF pp.13, 18-19) | ALREADY PLANNED | M§35; LR 6.3 | Nothing new | Opinion |
| CHAN2E-07 | Chapter 3 has a minimum backtest and paper length; the method is not in the excerpt (PDF p.15) | ALREADY PLANNED | LR 8.3 gates | Report the trades needed, n ≈ (1.645·sd_R/mean_R)². Ask the user for Chapter 3 | The method is absent from the excerpt |
| CHAN2E-08 | Published backtest code had a major bug (PDF pp.15, 23) | ALREADY PLANNED | LR 6.4, LR-17, LR 8.4 | Add hand-computed golden backtests to the Phase 12 acceptance tests | The bug is not described |
| CHAN2E-09 | Only fully encodable rules count (PDF p.25) | ALREADY PLANNED | The LR 6.1 grammar; M§36 | A plan that names an undefined pattern becomes NO_TRADE | A definition only |
| CHAN2E-10 | Scale strategies by live profitability; a pointer (PDF pp.17-20) | ALREADY PLANNED | T081; LR-45, LR-47 | Nothing new | A pointer only. No card |
| CHAN2E-11 | Chapter 2 plausibility checklist, headings only (PDF pp.9-10) | ALREADY PLANNED | LR 6.2, 8.1 | Use it as a review checklist. Add the ratia-08 benchmarks and show drawdown length | Headings only |
| CHAN2E-12 | Chapter 3 data pitfalls (PDF p.10) | ALREADY PLANNED | LR 6.4; T041; T079 | The crypto equivalents are already in LR 6.4 | Chan's reasoning on High/Low data is absent |
| CHAN2E-13 | Chapter 5 paper trading and live divergence, headings only (PDF p.11) | ALREADY PLANNED | M§76; LR 8.4 | Ask the user for Chapter 5 | Headings only. No card |
| CHAN2E-14 | Chapter 6 risk categories; Kelly under Gaussian returns (PDF pp.11, 16) | ALREADY PLANNED | T081, T149, CVaR, T079, fault injection | Gaussian Kelly understates crypto's tail risk | Headings only |
| CHAN2E-15 | Conditional Parameter Optimization (PDF pp.14, 16, 23) | STRATEGY-LAB CANDIDATE | Phase 15 Tier 3; extends T016 | Rule in section 7.4 | Named only, commercial, and it multiplies trials |
| CHAN2E-16 | Chapter 7 strategy families, headings only (PDF pp.11, 16) | ALREADY PLANNED | T069, T084, T050, T008; TRIAGE speed section | Ask the user for Chapter 7 before opening any new candidate. HFT is infeasible for us | The seasonal OOS results are not shown |
| CHAN2E-17 | The book's evidence comes from US equity statistical arbitrage (PDF p.20) | KNOWLEDGE ONLY | Background | Re-estimate everything on Binance futures. Import nothing as a default | None |
| CHAN2E-18 | Algorithms dominate equity volume; retail traders can win (PDF pp.13-18) | KNOWLEDGE ONLY | Background | Our own trade record is the credential that counts | Selection-biased anecdotes. No card |

### 5.3 Buček 2022 (41 items; printed pages)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| BUC-01 | Turtle System 1: 20-bar breakout, 10-bar exit, 2N stop (pp.25-27, 32-34) | STRATEGY-LAB CANDIDATE | Phase 15 Tier 1; new id **T162a**; M§33 breakout | Rule in section 7.1 | Zero fees, in-sample, 4 BTC-tied pairs, no benchmark, fill rule not stated. Needs a channel_exit primitive |
| BUC-02 | Turtle System 2: 55-bar breakout (pp.26-27, 34-36) | STRATEGY-LAB CANDIDATE | **T162b**, same family | Rule in section 7.2 (55/20) | The printed exit repeats the entry, so the thesis numbers cannot be reproduced |
| BUC-03 | System 1 results, Tables 5.9-5.12 (pp.32-33) | KNOWLEDGE ONLY | Prior for T162 | The expected shape: 35-45% winners, a few large winners. Gross R per trade for BTC: 2.42 on 1D, 0.51 on 4H, 0.21 on 1H | 1D samples per symbol (35-44 trades) are below our floors. BTC rose roughly tenfold over the window (outside context) |
| BUC-04 | System 2 results, Tables 5.13-5.16 (pp.34-36) | KNOWLEDGE ONLY | Prior for T162b | Slower breakouts earn more gross R per trade and survive costs better | The exit is unknown, there is a "517.77" trade count, and it has about half as many trades, not a third fewer |
| BUC-05 | One month (October 2020) made about 64% of a result (p.34) | ADOPT | Phase 12/15 report; flag in LR 6.2 | Concentration report and CONCENTRATED flag (section 6) | A one-symbol anecdote, but the gap in our gates is real |
| BUC-06 | Costs cut 1H System 1 from +671% to about +90% (p.34) | ALREADY PLANNED | T051; LR 6.4 cost stress | Show cost per trade in R by timeframe next to gross R. Prefer 4H/1D | The fee level is not stated. Implied cost is about 0.13R per trade |
| BUC-07 | Drawdowns of 14-37R on 1H (pp.33-35) | ALREADY PLANNED | T139, T081, T053; the LR mc_drawdown key | Risk per trade at most the drawdown limit divided by the 95th-percentile max drawdown in R | Fee-free, so real drawdowns would be larger |
| BUC-08 | True range and N, the 20-period Wilder ATR (p.26) | ALREADY PLANNED | MI-F01; LR 6.1 atr_stop | Pin Wilder smoothing in the method_id. Test the 2N stop between 1.5N and 3N | A definition only |
| BUC-09 | Size to the stop ("1 Unit") (p.26) | ALREADY PLANNED | Phase 4 sizing; T093, T023 | Add a COIN-M inverse-PnL test case | The formula holds only for linear contracts |
| BUC-10 | Pyramiding: add a unit every N/2 in profit (p.27) | STRATEGY-LAB CANDIDATE | **T162c**, low priority | Rule in section 7.3 | Untested. It raises open risk, and the original unit caps were left out |
| BUC-11 | MA+RSI crossover specification (pp.16-17) | REJECT | None | RSI and moving averages stay context features | The short rule copies the long rule, which puts a short's stop on the wrong side |
| BUC-12 | MA+RSI results (pp.29-30) | KNOWLEDGE ONLY | Brain background | Do not propose it: about -0.04 to +0.09R per trade on 1H before costs | The numbers are unreliable (a 142R drawdown against a +15R total) |
| BUC-13 | Hammer / shooting-star reversal with a 1:1 target (pp.24-25) | REJECT | MI sweep_rev; T029 | Wick ratios can at most be descriptive candle features | The entry timing is not specified |
| BUC-14 | Price-action results (pp.31-32) | KNOWLEDGE ONLY | Brain background | With a 1:1 payoff the win rate must clearly beat 50% plus costs, and these patterns never did | In-sample, but thousands of trades make this negative fairly robust |
| BUC-15 | Martingale "zone recovery" (pp.17-20) | REJECT | M§26; PLAN account-mode check (hedge mode refused) | Negative test case (BUC-16) | None |
| BUC-16 | Martingale arithmetic: about 11x gross exposure to earn 0.5% (pp.18-20) | ALREADY PLANNED | PLAN RK-54/55 | Encode Table 4.1 as a test case refused at the first add | Taker fees alone exceed the profit target |
| BUC-17 | Constant-value DCA grid on spot BTC (pp.20-24) | REJECT | None: row 84 allows futures trading only; M§26; T021 | None | It buys as price falls |
| BUC-18 | The grid's cash reserve is understated (p.23) | KNOWLEDGE ONLY | Brain background; T079 | Stress-test inventory schemes with exact arithmetic through the worst decline plus a margin | The "worst decline" is itself taken from the same history |
| BUC-19 | SMA, EMA and RSI formulas with unstated constants (p.16) | ALREADY PLANNED | MI-F01; Fact.method_id | Pin and version every constant | Reproducibility risk |
| BUC-20 | Look-ahead from candle indexing (p.12) | ALREADY PLANNED | LR 6.4; MI-P01 closed klines | Trigger only on closed bars (the kline 'x' flag), plus the ratia-07 checks | Qualitative |
| BUC-21 | Curve fitting (pp.14-15) | ALREADY PLANNED | M§35; T113; LR 6.3 | Nothing new | No card |
| BUC-22 | R-multiple accounting (pp.28-29) | ALREADY PLANNED | LR 6.3, 11.1; M§47 | Flip the sign for shorts | The printed formula is for longs only |
| BUC-23 | Backtest outputs: orders, monthly R, gross versus net (pp.28-29) | ALREADY PLANNED | LR 2, 8.1 | Monthly R comes from BUC-05; gross versus net from BUC-06 | No card |
| BUC-24 | Limits of the dataset and design (pp.28-29, 34) | KNOWLEDGE ONLY | Background | Tag every Buček number: zero fees, in-sample, 4 BTC-tied pairs, 2017-21, no benchmark | The Turtle 1D BTC result (about +121%) probably trailed simply holding BTC |
| BUC-25 | 13 internal errors (pp.16-37) | KNOWLEDGE ONLY | Background | Discount every number. Never use the absolute-profit column | Several were confirmed by re-reading |
| BUC-26 | The weekly timeframe gives too few trades (Tables 5.1, 5.5, 5.9, 5.13) | ALREADY PLANNED | M§41; LR 8.3 floors | Pool across symbols with a date-block bootstrap | 1D samples per symbol are also below our floors |
| BUC-27 | Order mechanics (pp.3-7) | ALREADY PLANNED | M§24; T012; T006 | Nothing new | No card |
| BUC-28 | Leverage and margin call (p.7) | ALREADY PLANNED | ISOLATED margin; T023 | Nothing new | No card |
| BUC-29 | Fees, maker and taker (p.8) | ALREADY PLANNED | T039, T065; commissionRate | Nothing new | No card |
| BUC-30 | Specify the strategy fully before anything else (p.9) | ALREADY PLANNED | LR 6.1; M§36 | Every brains' plan names its trigger, its exit and invalidation, and its sizing input, and is versioned | None |
| BUC-31 | Automation pros and cons; a person draws the levels, the robot executes (pp.9-10) | ALREADY PLANNED | Core design; M§39; T112, T115 | Nothing new | No card |
| BUC-32 | Do not trade without enough signal (p.10) | ALREADY PLANNED | M§27, M§55, M§29 | Nothing new | No card |
| BUC-33 | Calendar blackout (p.11) | ALREADY PLANNED | T008 | Nothing new | No dates or evidence. No card |
| BUC-34 | Fixed stops; start small and scale up (p.15) | ALREADY PLANNED | M§24; T081; LR-47 | Nothing new | No card |
| BUC-35 | Past profits do not guarantee future ones (pp.1, 14) | ALREADY PLANNED | M§39, M§40; T034 | Nothing new | No card |
| BUC-36 | Path-dependent strategies need random start dates (pp.20, 24, 27, 36) | ALREADY PLANNED | LR 6.2 Monte Carlo; Phase 12 backtester | Randomise start dates. Support adds and tighten-only stop changes if T162c is tested. Add a trade-timeline chart | None |
| BUC-37 | Switch by market phase; time buy-and-hold with Fear & Greed (pp.23-24) | ALREADY PLANNED | T016; MI-F13 (FORWARD_ONLY) | Fear & Greed is never a trigger and never backtest evidence | Untested opinion |
| BUC-38 | Turtle history: the "175M USD" claim (pp.25, 27) | KNOWLEDGE ONLY | None | Do not cite it | An unverified web source. No card |
| BUC-39 | The author's own verdicts (pp.29-37) | KNOWLEDGE ONLY | Context for T162 | The negative verdicts are informative; the positive Turtle verdict is weak | No card (covered by BUC-03, -12 and -14) |
| BUC-40 | On 1-3 minute charts, speed decides (p.14) | ALREADY PLANNED | TRIAGE speed section; MI-D07 | No strategy may depend on speed | None |
| BUC-41 | Survey of trading platforms (pp.10-13) | REJECT | None | None | Not applicable. No card |

---

## 6. Concrete additions per phase

Nothing below changes a user-owned limit. Each item is either a test, a report row or a role framing. Each needs a doc amendment when its phase is designed; nothing was edited now, because the project is read-only for this task.

### Phase 3/10: features
- Pin the indicator constants in each Fact's `method_id`: EMA smoothing 2/(n+1), Wilder RSI, Wilder ATR(20). Sources: BUC-08, BUC-19.
- MACD is not added. It could be added later only if a Lab ablation shows value beyond the MI-F01 EMA stack (ratia-04).

### Phase 4: Risk Engine (tests only)
- **Negative test cases.** The Risk Engine must refuse both of these:
  - (a) Ratia's pattern: buy a fixed amount on every bar while the condition holds and the position is under water. Every add after the first fill must be refused with INV_NO_MARTINGALE or INV_LOSS_CHASING (RK-54/55).
  - (b) Buček's Table 4.1 legs, translated into one-way-mode intents. They must be refused at the first add; hedge mode itself is refused (RISK.ACCOUNT_MODE_UNSUPPORTED).
- **Inverse contracts.** Add a COIN-M inverse-PnL case to the shared sizing tests (BUC-09).

### Phases 9-10: AI brains
- **Metalabeling role (CHAN2E-01, ADOPT as a framing).**
  - The entry question is: for this named Lab-validated Strategy Spec or MI setup id, take its next trade, skip it, or shrink it by a downward-only factor? It is never a raw direction call.
  - Each brain's stated confidence is recorded.
  - Until there are at least 50 closed outcomes per bucket and a passing reliability check (T009, M§72), the brains may only skip or shrink.
- **Plan completeness (CHAN2E-09, BUC-30).** Every conditional plan names its trigger, its exit and invalidation, and its sizing input, and is versioned. A plan that names an undefined pattern gets no trigger and becomes NO_TRADE.
- **Background cards.** The brains load the cards in `cards-batch-1.json`, covering the failed rules, costs in R, the 1:1-payoff arithmetic, sizing from drawdown in R, and "Fear & Greed is never a trigger".

### Phase 12: backtest engine
- **Freshness, alignment and NaN checks (ratia-07, ADOPT):**
  1. **Staleness canary.** At sampled decision times t, change only the newest closed bar before t. Every feature that lists that bar as an input must change at t. If one does not, raise a STALE_SIGNAL flag, which counts in `leakage_flags`.
  2. **Alignment.** Every decision row carries a feature `as_of` equal to the close of its decision bar. The fill is at the next bar's open plus latency. Signal and price come from the same frame index, with no index-offset arithmetic.
  3. **Property test.** Any NaN, None or inf input gives UNKNOWN or NO_TRADE (M§55), never a comparison result.
  4. **Visual check.** Every strategy report plots signals and fills on the price chart for sample windows before its numbers are trusted.
- **Golden backtests (CHAN2E-08).** Add hand-computed backtests to the acceptance tests, for example a small Donchian spec on a fixture of about 200 bars with known trades.
- **Backtester support for T162c and path-dependent rules (BUC-36):** adds, stop amendments that can only tighten, and randomised start dates.
- **Memory (ratia-23).** Never load raw trade tapes whole on the router; stream them by symbol and day.

### Phases 12/15: Lab reports and gates
- **Benchmarks (ratia-08, ADOPT):**
  - cash / NO_TRADE at 0R;
  - buy-and-hold and short-and-hold of the same perpetual at matched volatility, with fees and funding;
  - random entries matched on exits and frequency (as already in LR 6.2) and also on time in market, long/short mix and holding time;
  - a baseline sanity check: each symbol's random baseline must track that symbol's own price path, and an outlier is flagged until explained.
  - A candidate passes only if its OOS expectancy lower bound beats cash after costs AND it beats the matched random baseline.
- **Profit concentration (BUC-05, ADOPT):**
  - Show R per calendar month, and the share of total R from the best month and from the best 5 trades.
  - Recompute the OOS expectancy lower bound without the best month, and without the top 1, 3 and 5 trades.
  - Flag the candidate **CONCENTRATED** when either removal brings the lower bound to 0 or below, or when one month exceeds a policy share (0.4 proposed).
  - This is a report item first. Making it a promotion gate is a policy change through GOVERN (LR 9). The flag can block a promotion but never cause one.
- **Costs (BUC-06).** Show cost per trade in R by timeframe, and gross and net results side by side.
- **Liquidity (ratia-14).** Split results by liquidity bucket: terciles of 30-day median quote volume, or of depth cover at the reference notional.
- **Data identity and outliers (ratia-15).**
  - Check each symbol's identity: its price scale against exchangeInfo and a reference source.
  - Exclude listing and redenomination periods.
  - Report results with and without the single top outlier symbol, plus medians across symbols.
- **Trades needed (CHAN2E-07).** Show n ≈ (1.645 × sd_R / mean_R)². For example, a mean of 0.1R with an sd of 1.5R needs about 610 trades; 0.3R with 2R needs about 120. Slow strategies must pool across symbols and use a date-block bootstrap (BUC-26).
- **Drawdown.** Show drawdown length (time under water) next to depth (CHAN2E-11). This already exists in the LR 6.2 Monte Carlo output; make sure the report shows it.

### Phase 14: learning engine
- **Overlay value of the metalabeling role (CHAN2E-01):**
  - For every base-spec signal, record the brains' take/skip decision and confidence.
  - Label it with the real R if taken, or the counterfactual R if skipped. Counterfactual R is labelled HYPOTHETICAL (LR-13).
  - Report precision, recall and expectancy gain over the spec-only book and over a random skip filter with the same skip rate, using purged and embargoed labels.
  - This stays a diagnostic, never gate evidence (LR 6.1).
- **Regime events (CHAN2E-03).** Log Binance structure changes (RPI orders, funding-interval changes, new listings) as regime-shift events.

### Phase 15: Strategy Lab queue
- **T162 (new, Tier 1).** The Donchian/Turtle channel-breakout family, rules in section 7. Proposal for the TRIAGE candidate queue: add T162 to Tier 1, since klines, continuousKlines and fundingRate are enough.
- **CHAN2E-15.** Conditional Parameter Optimization, Tier 3, only after T162 passes.
- **T069 (unchanged).** RSI(14/21) extremes may be added as extra settings inside the T069 trial ledger (ratia-05). No new strategy.
- **Grammar gap.** LR 6.1 has `range_break` and `atr_stop` but no `channel_exit` (exit on a close beyond the opposite M-bar extreme). Adding it is a human-approved software release.

---

## 7. Strategy Lab candidates: exact testable rules

### 7.0 Rules shared by every T162 variant
- **Data.** Closed klines on the test timeframe, aggregated from 1m bars by the MI code. A bar is usable only after it closes. Channels use only the closed bars **before** the signal bar.
- **Universe:**
  - point-in-time admissible USDⓈ-M perpetuals (MI-D15);
  - COIN-M perpetuals, with the inverse PnL formula;
  - quarterlies through continuousKlines, respecting the PLAN D-05 48 h delivery cutoff;
  - listing-period bars excluded (the warm-up gate);
  - TradFi perpetuals are INSUFFICIENT DATA until enough history exists;
  - results carry SURVIVORSHIP_RISK until delisted symbols are shown to be covered.
- **Fills.** The decision is made at close t. The fill is at the open of t+1, plus a sampled latency of 100-500 ms, plus stressed slippage. A stop fills at the worse of its trigger and the next price. When the stop and an exit fall in the same bar, the stop counts first.
- **Costs.** Taker fees from `commissionRate` on both legs (a stop is a taker order). Funding at every funding timestamp while a position is open: long positions pay when funding is positive and short positions receive it. Slippage is stressed by `lab.slip.stress_multiple`.
- **Sizing.** Only through the Phase 4 chain: volatility target, the Kelly cap on the lower bound, CVaR, and the user-owned max risk per trade. The Lab uses `lab.ref_risk_fraction` and reports results in R. The thesis's fixed 2% is never used.
- **Comparators.** Each variant is compared with:
  - cash;
  - buy-and-hold and short-and-hold at matched volatility;
  - random entries matched on exits, frequency, exposure and side mix;
  - an SMA crossover with the same ATR stop and exits.
- **Pass criteria:**
  - the LR 8.3 LAB_to_PAPER gate: at least 200 pooled trades, 365 days and 3 regimes, with every `promo.gate.lab_to_paper.require` key at its LR 8.3 value. These include an OOS expectancy lower bound of at least 0 under stressed costs, a deflated Sharpe of at least 0.95, PBO of at most 0.20, a baseline p of at most 0.05, a Monte Carlo drawdown percentile of at most 0.30, and zero leakage flags, including STALE_SIGNAL;
  - beating every comparator out of sample;
  - no CONCENTRATED flag;
  - no LIQUIDATION_PATH in the crash replays of 2020-03-12, 2021-05-19 and 2025-10-10.
  - It then goes to PAPER as a Challenger. No live trade happens before M§77.

### 7.1 T162a: Turtle System 1, "20/10" (BUC-01)
- **Timeframes.** 4h and 1d. 1h only as a cost-stress variant.
- **Entry.** At the close of bar t:
  - LONG if close_t > max(high over bars t-20..t-1);
  - SHORT if close_t < min(low over bars t-20..t-1);
  - nothing if a position is already open on the symbol (one-way mode, one position per symbol).
  - Variant: a resting stop-entry at the channel level, filled at the worse of trigger and next price.
- **Stop.** An exchange-side STOP_MARKET on the mark price at fill − 2N for a long, or fill + 2N for a short.
  - N = Wilder ATR(20) at bar t: TR_t = max(H−L, |H−C_{t−1}|, |L−C_{t−1}|) and N_t = (19·N_{t−1} + TR_t)/20.
  - The stop is never widened and never moved.
- **Exit.**
  - LONG when a close falls below min(low over the prior 10 bars);
  - SHORT when a close rises above max(high over the prior 10 bars);
  - filled at the next open.
- **No adds.** No re-entry filter: the original Turtle "skip after a winner" rule is not in the thesis and would add a parameter.
- **Trial grid.** Entry lookback 15/20/25/30, exit lookback 7/10/15, stop multiple 1.5/2/2.5/3 N, on both timeframes. Every run counts in one family ledger shared with T162b.
- **Prior from the thesis:** gross R per trade for BTC was 2.42 (1D), 0.51 (4H) and 0.21 (1H). Our rough Binance cost estimate per trade is about 0.11R (1H), 0.05R (4H) and 0.02R (1D), before funding.

### 7.2 T162b: Turtle System 2, "55/20" (BUC-02)
- Same rules as T162a with these changes:
  - LONG if close_t > max(high over bars t-55..t-1); SHORT if close_t < min(low over bars t-55..t-1).
  - Exit on the opposite 20-bar extreme. This is the classic Turtle exit; the thesis's printed exit is an error.
  - Stop at 2N.
- **Timeframes.** 4h and 1d.
- **Trial grid.** Entry 45/55/65, exit 15/20/25, stop multiple 1.5/2/2.5/3 N, all counted in the same family ledger as T162a.

### 7.3 T162c: adding to winners (BUC-10), low priority
- Test only after T162a or T162b passes LAB_to_PAPER.
- **Units.** Each unit is a quarter of the Phase 4 size for the trade. With at most 4 units and tighten-only stops, the whole pyramid's stop risk then stays within the approved trade risk at every step.
- **Adds.** Add one unit each time price moves +N/2 beyond the last fill in the trade's favour, with N fixed at entry. At most 3 adds, and only while the whole position shows unrealised profit (RK-55 forbids adding on the losing side).
- **Stops.** After each add, move every unit's stop to the newest fill − 2N (long) or + 2N (short), but only if that is tighter. Stops are never widened.
- **Risk check.** Before each add, the Risk Engine re-approves the whole position: the sum of quantity × distance to stop must stay within the user's max risk per trade, the cluster cap (R7) and every other cap. An add that does not fit is refused, never resized upward.
- **Pass.** It must beat the no-add parent on the OOS expectancy lower bound (in R of the approved trade risk). It must also be no worse on drawdown and CVaR than the parent, within the LR-24 margin of 0.10. Every variant counts as a trial. Then PAPER.

### 7.4 Conditional Parameter Optimization (CHAN2E-15), Tier 3
- Test only after a T162 variant has passed LAB_to_PAPER.
- **Menu.** Pre-register at most 3 parameter sets taken from the stable region of the passed variant's grid.
- **Selector.** A fixed lookup from the stored MI RegimeState at decision time (trend axis × volatility axis, past data only, never relabelled) to one set. It is fitted on TRAIN only. A switch applies only to new entries; open positions keep their parameters.
- **Comparison.** Compare with the single best global set on concatenated walk-forward out-of-sample results, net of all costs. Every menu × regime cell counts as a trial, with a deflated Sharpe of at least 0.95 and PBO of at most 0.20.
- **Pass.** It must improve the expectancy lower bound and be no worse on drawdown or CVaR (LR-24 margin 0.10). Then PAPER as a Challenger.
- **Prerequisites.**
  - A regime-conditional parameter primitive in the grammar, which is a human-approved release.
  - Ask the user for Chan Chapter 7, pp.137-147 (Example 7.1), before designing it.

---

## 8. What must not be trusted

1. **Ratia's headline numbers as a measure of indicator skill.** They are mostly the coins' own fall: long-only rules that kept buying, with no hold benchmark.
2. **Ratia's Bollinger and SMA results.** They are invalid tests: the code reads the indicator about 200 days late. The identical worst result across all Bollinger settings confirms that the settings did nothing.
3. **"RSI is the best indicator" and "TA beats random".** Both are exposure effects in a falling market. Against cash, every method lost.
4. **Ratia's per-coin random baselines and coin categories.** The baselines are implausible, and each category has only 1-4 coins.
5. **Ratia's claim that fees caused the losses.** His own Table 44 shows the rules lost money before fees.
6. **Ratia's stated data window and the "Decred" series.** The charts suggest a 2021 start, and the "Drc" price scale does not fit Decred. Both points are UNVERIFIED.
7. **Buček's Turtle tables as stated.** Zero fees, in-sample, four BTC-tied pairs, no benchmark, an unknown fill rule, and an unknown System 2 exit. His verdict that the Turtle is "successful" is weak: about 64% of one result came from one month, and on 1H costs took most of the edge.
8. **Buček's absolute-profit column.** It fits 1% risk per trade, not the stated 2%. The MA+RSI numbers are also distorted by specification errors.
9. **Chan's claims** that metalabeling succeeded, that his strategies still work, and that retail traders win. These are assertions or anecdotes, and the first comes from a seller. Conditional Parameter Optimization is so far only a name.
10. **Any number from any of the three texts as a default parameter for our bot.** They come from spot, equity or fee-free settings. Every parameter must be re-estimated on Binance futures data with real fees and funding.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-1.json`, 65 cards.
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on lab candidates only.
- **What `evidence_quality` grades:** how well the card's own main claim is supported.
  - **strong:** a direct reading of code or tables, arithmetic, or a well-established method.
  - **moderate:** a sound argument, or a large but in-sample sample.
  - **weak:** an anecdote, an assertion, or a fee-free in-sample backtest.
  - No card is evidence of profit on Binance futures.
- **Cards per verdict:** ADOPT 4, ALREADY PLANNED 36, STRATEGY-LAB CANDIDATE 4, KNOWLEDGE ONLY 13, REJECT 8.
- **Items without a card (18):**
  - background or unverified claims with nothing for the brains to use: ratia-22, CHAN2E-05, CHAN2E-18, BUC-38, BUC-41;
  - pointers to chapters that were not supplied: CHAN2E-10, CHAN2E-13;
  - lessons already standard in the spec or covered by another card: BUC-21, BUC-23, BUC-27, BUC-28, BUC-29, BUC-31, BUC-32, BUC-33, BUC-34, BUC-35, BUC-39.

## 10. Notes and requests

- **Second batch.** Ready. For real content from Chan, please send Chapter 2 (pp.11-31), Chapter 3 (pp.33-79), Chapter 5 (pp.93-107), Chapter 6 (pp.109-132) and Chapter 7 (pp.133-192), especially Example 7.1 and the seasonal out-of-sample results.
- **Side note, out of scope here.** LR-19 still names the win_amd64 numpy wheel and pausing on battery, which is desktop wording. The Lab worker on the router (ARM64, 14 GiB, no GPU) needs its own check when Phase 12 is designed.
- **Files.** Only `BATCH-1.md` and `cards-batch-1.json` were written, both under `.cache/knowledge/`. No git command was run and nothing was downloaded.
