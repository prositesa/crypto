# Knowledge batch 8: Bulkowski, Encyclopedia of Chart Patterns (2nd edition, 2005), judged against our bot

- **Date:** 2026-10-15. Private copies of the source are kept under `.cache/knowledge/sources/batch-8/` as twelve part files.
- **The document:** Thomas N. Bulkowski, *Encyclopedia of Chart Patterns*, **second edition**, John Wiley & Sons (Wiley Trading), 2005, ISBN-13 978-0-471-66826-8. Second-edition preface dated January 2005; printer slugs dated 2/23/05.
  - 53 chart-pattern chapters (Part One, pp.9-826), 10 event-pattern chapters (Part Two, pp.827-964), a Statistics Summary (pp.965-981), a Glossary and Methodology chapter (pp.982-992), an Index of Chart and Event Patterns (pp.993-999) and a general Index (pp.1001-1012).
  - About 38,500 hand-logged patterns from daily US stocks, mostly mid-1991 to mid-1996 (bull) and 2000-2003 (bear), with some weekly charts.
- **Is the book complete?** Yes. The twelve parts are continuous, and part 12 ends on p.1012 with the last Index entries. 11 × 90 + 45 = 1,035 PDF pages = 1,012 printed pages + 23 front-matter pages. The user's "13 parts" was a miscount; nothing is missing.
- **Page citations.** Every "p.N" below is the book's printed page. Whole-book PDF page = printed page + 23. Inside part n (n ≥ 2), printed page = part PDF page + 90(n − 1) − 23; part 1 holds the cover, front matter i-xx and pp.1-67. Each part's printed range is in section 5.2.
- **How this was made:**
  - Twelve readers read every PDF page, including every chart, caption and table, and listed **898 items** (62, 56, 95, 94, 83, 63, 108, 62, 78, 80, 77 and 40 per part).
  - A rule writer merged them into **58 formal rules**, B8-R00 to B8-R57.
  - A judge gave a verdict on all 898 items and 58 rules. A skeptic gave a verdict on every rule and on 34 items, and searched the literature for systematic tests of chart patterns.
  - This writer reconciled the points where they disagreed (section 3) and recounted every verdict from the final tables with a script that checks each id appears exactly once.
- **Card file:** `.cache/knowledge/cards-batch-8.json` holds **93 cards**: one per formal rule (58), 34 for items whose lesson no rule card carries, and one for the skeptic's literature search (section 9).
- **Consistency with earlier batches:**
  - TRIAGE.md (T001-T161) is unchanged. T162 (Donchian, BATCH-1) is the mandatory plain-breakout comparator. T163 is already claimed twice (BATCH-7 Wyckoff, BATCH-3 candles) and BATCH-3 also uses T164-T165, so this batch proposes **no new number**: its pattern rules join the classical chart-pattern ledger already proposed as **BATCH-3 T165 = BATCH-4 TB4-a**, and its detector library joins the same family (placeholders TB8-a and TB8-b in section 6.12, to be merged by whoever integrates batches 1-8).
  - B8-R01 (pivots) merges with B4-R01, WYK-F01 and W5-P01: one causal swing engine. B8-R03 (close-confirmed breakout) is the same convention as B4-R02. B8-R53 (bar reversals) merges into the BATCH-3 candle definitions (MI-F15).
  - BATCH-3 (Nison) and BATCH-4 (Murphy) now exist and were checked for overlaps (section 4.7). Where Bulkowski's counts contradict Murphy (broadening tops, triangle direction, volume confirmation), the contradiction becomes a counted arm in the shared ledger, not a new rule.
  - Nothing here changes a user-owned limit or raises risk. M§24 (exchange-side stops), M§26 (no martingale, no averaging down) and M§55 (NO_TRADE on bad data) stay intact. Every item that adds to a losing position is rejected.
  - The bot never manipulates a market. Stop-run, round-number and false-breakout ideas are used only to detect and avoid other traders' traps.
- **Files written:** only `BATCH-8.md` and `cards-batch-8.json`, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.
- **Copyright:** a third-party work for the user's private use. Everything below is in our own words, with numbers and page citations; no passage is reproduced.

---

## 1. Summary

**What the book is.** The most data-driven book in our library. For each of 63 patterns it gives identification rules, a "Results Snapshot", failure-rate tables, breakout and throwback statistics, size and volume splits, a measure rule, trading tactics, a sample trade and a "For Best Performance" checklist, split into bull and bear markets and into up and down breakouts. It is an excellent *specification and replication target*.

**The honest bottom line.** Its numbers are **not expected returns** and must never be used as such:
1. **Perfect trades.** Every average rise or decline runs from the breakout price to the "ultimate" high or low, a point defined by a later 20% reversal, with no commissions or slippage. The author himself says the chance of matching these numbers is zero (p.982).
2. **Hand-picked, hindsight samples.** Patterns were found by eye on daily US stocks, 1991-2004, a period dominated by a historic bull market; the bear market is one hindsight-dated window (24 March 2000 to 10 October 2002). Several samples are selected on outcome (cups with down exits removed, pennant reversals excluded, double tops counted only after confirmation, measured moves identified after both legs existed).
3. **Many small cells and many splits.** Dozens of 1-5 point differences per pattern, many cells under 30 samples, no significance tests, and some findings that flip between editions.
4. **Not portable as is.** Gaps and island reversals depend on overnight stock sessions, which 24/7 perpetuals do not have. Event patterns (earnings, FDA approvals, same-store sales, analyst ratings) have no crypto counterpart.
5. **Outside evidence** (section 4.4): chart patterns sometimes carry statistically detectable information in stocks and FX, but standalone profits after costs are weak and often dominated by simpler momentum, moving-average or breakout rules. No test of Bulkowski's numbers on crypto futures was found.

**What the bot takes:**
- **11 ADOPT rules.** All are measurements, labels, gates or resolvers; none opens a trade or raises risk:
  - the retest harness with RAW and volatility-scaled thresholds and three comparators: T162 Donchian, B4-R32 time-series momentum and a price-to-moving-average rule (B8-R00);
  - causal pivots and explicit tolerances (R01, R02); the close-confirmed breakout convention with every candidate logged (R03);
  - the book's outcome vocabulary as an offline replication table with a capture ratio (R04); pattern context features (R05);
  - the exit and risk template with a target-feasibility gate and "skip, never resize up" (R06);
  - structure context features (R54); an evidence-weighted testing order (R55); the acceptance checklist (R56); the overlap and conflict resolver giving NO_TRADE (R57).
  - Two item-level ADOPTs: a horizon lock on open plans (B8P02-37, B8P10-23) and a check of wick-defined pivots against mark price (B8-P03-74).
- **42 Strategy Lab rules**, run in two stages: Stage 1 rebuilds the book's tables on Binance (no edge claim); Stage 2 trades executable exits under the BATCH-1 cost model and the LR 8.3 gate. Testing order (section 6.11):
  - **Tier A** (outside tests exist, good book ranks): head-and-shoulders bottoms and tops (R25, R26), double bottoms and tops (R21, R22), rectangles (R32), ascending and descending triangles (R33, R34), flags (R27).
  - **Tier B:** bump-and-run reversals, cup with handle, inverted cup (bear only), diamonds, triple bottoms and tops, high and tight flag (trap-prone), symmetrical triangle, falling wedge, rounding bottom, two scallop types, three falling peaks and rising valleys, measured moves, pennants, descending broadening wedge, the busted-pattern, throwback-re-entry and partial-signal rules (R07-R09), the impulse flag, the dead-cat cooling-off filter and the day-2 take-profit after large jumps.
  - **Tier C:** the broadening family, pipes (weekly, data-limited), rising wedge, rounding top, the shock-bar event proxy.
  - Every Lab pattern must beat T162, a momentum rule and a moving-average rule with identical exits, plus matched random entries. Stage 2 budget: about 20 trials per Tier A family.
- **4 rules KNOWLEDGE ONLY:** horns (too few weekly samples), ascending and descending scallops (poor ranks, the author's own patterns), bar reversals (features only, merged with BATCH-3).
- **1 rule REJECTED:** gaps, islands and breakout-gap splits (R48).
- **Nothing from this book trades** before backtest, walk-forward, out-of-sample tests, crash replay and PAPER.

**Item verdicts (898 items):** ADOPT 84, ALREADY PLANNED 51, STRATEGY-LAB CANDIDATE 232, KNOWLEDGE ONLY 510, REJECT 21. The 232 Lab items fold into the 42 Lab rules, so they form one shared pattern ledger with per-pattern sub-ledgers, not 232 separate tests. Most KNOWLEDGE ONLY items are the book's statistics tables: they are kept as replication targets, never as priors.

---

## ملخص للمستخدم

- **الكتاب:** «موسوعة النماذج السعرية» لتوماس بولكوفسكي، الطبعة الثانية (Wiley 2005). قرأنا الأجزاء الاثني عشر كلها، صفحة صفحة، مع كل الرسوم والجداول.
- **الكتاب كامل:** ينتهي الجزء الثاني عشر بالفهرس في الصفحة 1012، ولا يوجد جزء ثالث عشر ناقص.
- **ما فيه:** 63 نموذجاً (الرأس والكتفان، القمم والقيعان المزدوجة والثلاثية، المثلثات، الأعلام، الأوتاد، المستطيلات، الأكواب، الماسات وغيرها). لكل نموذج: قواعد التعرّف، نسب الفشل، متوسط الصعود أو الهبوط، الارتدادات، أثر الحجم وأثر السوق الصاعدة والهابطة.
- **لماذا لا نثق بأرقامه كأرباح:**
  1. كل متوسط فيه صفقة مثالية: دخول عند الاختراق وخروج عند أعلى قمة لا تُعرف إلا بعد حدوثها، وبلا عمولات. الكاتب نفسه يقول إن تكرار هذه الأرقام مستحيل.
  2. النماذج اختيرت بالعين على أسهم أمريكية يومية من 1991 إلى 2004، ومعظم تلك الفترة سوق صاعدة.
  3. خلايا كثيرة فيها أقل من 30 حالة، وبعض النتائج انقلبت بين الطبعتين.
  4. الفجوات والجزر لا تنطبق على عقود تتداول 24 ساعة، ونماذج الأخبار (أرباح الشركات وموافقات الأدوية وتقييمات المحللين) لا مقابل لها في العملات الرقمية.
  5. الدراسات المحكّمة: بعض النماذج تحمل معلومة إحصائية، لكن ربحها بعد التكاليف ضعيف، وغالباً تتفوق عليها قواعد أبسط. لم نجد أي اختبار لأرقام الكتاب على عقود Binance.
- **ما يُعتمد الآن (أدوات قياس وحماية فقط):**
  1. كاشف قمم وقيعان لا يرى المستقبل.
  2. الاختراق يُحسب عند إغلاق الشمعة فقط، وتُسجَّل كل الحالات، حتى الفاشلة.
  3. جدول يقارن أرقام الكتاب بنتائج Binance.
  4. بوابة ترفض أي خطة لا يغطي هدفها الرسوم والتمويل.
  5. إذا كان وقف الخسارة بعيداً جداً تُترك الصفقة ولا يُكبَّر حجمها.
  6. قفل يمنع تمديد مدة الصفقة بعد الدخول.
  7. فحص الذيل الطويل بسعر المؤشر قبل الوثوق به.
  8. عند تعارض النماذج لا صفقة.
- **مختبر الاستراتيجيات:** 42 قاعدة. نبدأ بالنماذج التي لها اختبارات خارجية: الرأس والكتفان، القمة والقاع المزدوجان، المستطيل، المثلث الصاعد والهابط، العلم. يجب أن يتفوّق كل نموذج على اختراق Donchian البسيط وعلى قاعدة الزخم وعلى الدخول العشوائي بنفس طريقة الخروج، ثم ينجح في التداول الورقي.
- **مرفوض:** نماذج الفجوات والجزر، وكل إضافة إلى صفقة خاسرة، والإحصاءات التي اختيرت بعد معرفة النتيجة.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة، ولا شيء يضمن الربح.

---

## 2. Verdict counts

### 2.1 Items (898)

| Verdict | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | P9 | P10 | P11 | P12 | Total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ADOPT | 10 | 5 | 11 | 6 | 4 | 5 | 5 | 8 | 5 | 4 | 5 | 16 | **84** |
| ALREADY PLANNED | 9 | 1 | 4 | 6 | 3 | 6 | 7 | 3 | 3 | 4 | 4 | 1 | **51** |
| STRATEGY-LAB CANDIDATE | 12 | 19 | 26 | 27 | 20 | 13 | 30 | 16 | 22 | 24 | 22 | 1 | **232** |
| KNOWLEDGE ONLY | 28 | 31 | 54 | 55 | 50 | 33 | 62 | 35 | 48 | 48 | 45 | 21 | **510** |
| REJECT | 3 | 0 | 0 | 0 | 6 | 6 | 4 | 0 | 0 | 0 | 1 | 1 | **21** |
| **Items per part** | 62 | 56 | 95 | 94 | 83 | 63 | 108 | 62 | 78 | 80 | 77 | 40 | **898** |

Most KNOWLEDGE ONLY items are the book's per-pattern statistics, sample trades and checklists: they are replication targets (section 6.11), never priors. The 232 Lab items fold into the 42 Lab rules.

### 2.2 Formal rules (58)

| Verdict | Rules | Count |
|---|---|---|
| ADOPT | R00 harness, R01 pivots, R02 tolerances, R03 breakout convention, R04 outcome labels, R05 context features, R06 exit and risk template, R54 structure context, R55 testing order, R56 acceptance checklist, R57 resolver | **11** |
| STRATEGY-LAB CANDIDATE | R07-R29, R31-R39, R41, R43-R47, R49-R52 | **42** |
| KNOWLEDGE ONLY | R30 horns, R40 ascending scallop, R42 descending scallop, R53 bar reversals | **4** |
| REJECT | R48 gaps and islands | **1** |

Lab rules by tier (section 6.11): **Tier A 8** (R21, R22, R25, R26, R27, R32, R33, R34); **Tier B 25** (R07, R08, R09, R15, R16, R17, R18, R19, R20, R23, R24, R28, R29, R35, R36, R38, R41, R43, R44, R45, R46, R47, R50, R51, R52; R51 is Tier B as a filter and Tier C for its trades); **Tier C 9** (R10, R11, R12, R13, R14, R31, R37, R39, R49).

---

## 3. Where the judge and the skeptic disagreed

The judge assigned verdicts by mapping every item to a rule or a group. The skeptic gave verdicts on all 58 rules and on 34 items, re-tiered the Lab queue by outside evidence, and searched the literature. They agreed on most rules (ADOPT for R00-R06, R56 and R57; Strategy Lab for R07-R29, R31-R39, R41, R43-R47 and R49-R52; REJECT for R48). Where they differed, this writer took the more conservative verdict when risk or evidence was at stake, and the judge's placement when the difference was only a label.

### 3.1 Rules

| Rule | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| B8-R30 horns | Lab, Tier C | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | Author-invented weekly pattern whose key finding flipped between editions; Binance weekly history (BTCUSDT perpetual from 2019) cannot reach the gate. Reopen only if pooled, date-clustered N ≥ 200. |
| B8-R40 ascending scallop | Lab, Tier C | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | Ranks 16-20, bull-market down breakouts fail 27%, author's own pattern, no outside test. Not worth trial budget; its series shortening stays a context feature (R54). |
| B8-R42 descending scallop | Lab, Tier C | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | Ranks 11-22 with noisy oddities; the bowl low stays in the level registry (R54). |
| B8-R53 bar reversals | Lab, Tier C | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | Drawings only, no statistics; candle and bar-reversal tests were negative after costs; BATCH-3 already owns the candle definitions and ledger. Features and exit inputs only. |
| B8-R54 structure context | ADOPT | Lab | **ADOPT (logged context only)** | Both say "features, never an entry trigger". Computing and logging them for the brains is a measurement; using them to gate entries or tighten exits is a Lab trial. |
| B8-R55 testing order | ADOPT (book ranks) | KNOWLEDGE ONLY, re-tier by evidence | **ADOPT the evidence-weighted order** | The book's rank sums perfect-trade magnitude, the 5% failure rate and a column fixed by construction. The final queue puts patterns with outside tests first and author-invented ones a tier down (section 6.11). |
| Lab tiers | By book rank | By outside evidence | **By outside evidence** | Flags, rectangles and ascending triangles move up to Tier A; bump-and-run, inverted cup, diamonds, triple bottom, high and tight flag, rounding bottom, the two inverted scallops and three falling peaks move to Tier B; pipes move to Tier C; symmetrical triangle and falling wedge move up to Tier B. |
| B8-R00 harness | ADOPT | ADOPT with additions | **ADOPT with the additions** | Add a time-series momentum comparator (B4-R32) and a price-to-moving-average comparator beside T162; date-clustered inference; a 5/7 bar-count variant of the book's day counts; a Stage 2 trial budget per pattern family. |
| B8-R06 exit and risk template | ADOPT | ADOPT with a correction | **ADOPT with the correction** | The feasibility gate uses the training-fold probability that the target is hit before the stop and the time exit. The book's failure ladder measures the maximum move to a peak found in hindsight, which can come after the stop, so it overstates success. |
| B8-R46 / R47 measured moves | Lab, book half-leg target as prior | Lab with no prior | **Lab with no prior** | The book identified measured moves after both legs existed, so its 83-99.6% half-leg hit rates are close to true by definition. |
| B8-R49 shock-bar proxy | Lab; shock flag as input to the T008 study | Lab; risk window split off as ALREADY PLANNED | **Lab (trades); risk window ALREADY PLANNED** | Reducing size after a shock bar is T008/T053/T007. Not counted as a separate rule. |
| B8-R51 dead-cat bounce | Lab | Lab, cooling-off only after idiosyncratic shocks | **Lab with the skeptic's restriction** | The book's crashes were company-specific; many crypto crashes are market-wide cascades that recovered (2020-03-12). A blanket ban would block those recoveries. |

### 3.2 Items

| Item | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| B8-P01-012 adding as the stock falls | KNOWLEDGE ONLY with an M§26 warning | REJECT | **REJECT** | Averaging down; becomes a Phase 4 negative test. |
| B8-P01-023 doubling before confirmation | KNOWLEDGE ONLY (sample trade) | REJECT | **REJECT** | Adds risk on an unconfirmed signal; the author says it went wrong. |
| B8-P01-058 'change after trend ends' | KNOWLEDGE ONLY | REJECT | **REJECT** | Measured from a hindsight extreme; at least about 20% by construction. Same as B8-P11-16 (both rejected). |
| B8P06-47, B8P06-55 measured-move statistics | KNOWLEDGE ONLY | REJECT | **REJECT (as priors)** | Selected after completion. |
| B8P05-017 high-and-tight-flag statistics | KNOWLEDGE ONLY | REJECT | **REJECT (as a prior)** | Bubble-era sample, eye-picked pauses, a breakout redefinition. The pattern itself stays in R29. |
| B8-P07-003 measured-move-up target rule | Lab (R46) | REJECT | **Lab, as one target variant** | The rule can be tested; its published hit rates are rejected with B8P06-47. |
| B8P08-32, B8P04-067 round-number stops and targets | KNOWLEDGE ONLY | Lab (execution trial) | **ALREADY PLANNED** | The round-number grid already exists (T031, B4-R10): take-profits just in front, no resting stop inside the band beyond a grid level. The book's habit of stops just below round numbers is not copied. |
| B8P02-37, B8P10-23 horizon lock | ADOPT | ALREADY PLANNED | **ADOPT** | The docs already forbid widening stops (M§24, RK) and bound approval lifetimes, but no rule stops an open plan's horizon or time stop from being extended. The lock is downward-only. |
| B8-P07-024, B8P06-19 definition and timeframe fragility | ALREADY PLANNED | KNOWLEDGE ONLY | **ALREADY PLANNED** | Label difference only; both say these lessons are handled by counting variants as trials. |

No other item verdict changed. The judge's mapping covered every one of the 898 ids exactly once; after the changes above, a script re-checked coverage and recounted every verdict (section 2).

---

## 4. The document and its evidence quality

### 4.1 What it is

- **Structure.** Introduction (pp.1-8); Part One, 53 chart patterns (pp.9-826, from broadening bottoms p.11 to rising wedges p.811); Part Two, 10 event patterns (pp.827-964: dead-cat bounce and its inverted form, bad and good earnings surprises, FDA drug approvals, earnings flag, bad and good same-store sales, analyst downgrades and upgrades); Statistics Summary (pp.965-981); Glossary and Methodology (pp.982-992); Index of Chart and Event Patterns (pp.993-999, drawings only, including bar reversals with no chapter); general Index (pp.1001-1012). The chapter map is item B8-P12-36.
- **One template per chapter** (pp.vii-viii): Results Snapshot, Tour, Identification Guidelines (a table), Focus on Failures, Statistics, Trading Tactics, Sample Trade, For Best Performance. The Statistics section repeats the same tables in four cells (bull-up, bear-up, bull-down, bear-down):
  - general statistics: count, reversal/continuation split, average rise or decline (ARD), moves over 45%, change after the trend ends, busted-pattern performance, S&P 500 change, days to the ultimate extreme;
  - a failure ladder: the share of patterns whose maximum move stays below 5, 10, 15, 20, 25, 30, 35, 50 and 75%;
  - breakout statistics: delay, position in the 12-month range by thirds, throwback or pullback rate and timing, performance with and without a throwback and with and without a breakout-day gap;
  - a histogram of days to the ultimate extreme in 7-day bins;
  - size (tall/short and narrow/wide split at the sample median) and volume (trend, U/dome/neither shape, heavy/light breakout volume);
  - pattern-specific splits (neckline slope, which shoulder is lower, handle length, and so on).
- **Sample.** About 38,500 patterns (up from 15,000 in the first edition). Main database: 500 stocks, about five years from mid-1991; plus about 200 followed stocks and about 300 others to cover 1999/2000-2004 (pp.3-4). Stocks needed a price "heartbeat", thinly traded or very volatile stocks were excluded, and stocks under $1 were usually removed. Patterns were found by computer search plus hand searching, and many chapters say the search was manual or not exhaustive (p.755).
- **Regime labels.** Bear market = the S&P 500 decline from 24 March 2000 to 10 October 2002; bull = every other date (pp.4-5, 985-986). Both dates were chosen after the fact.
- **Sample trades** are mostly fictional, with invented traders (p.8).

### 4.2 Evidence quality: LOW as trading evidence (about 2 out of 5); high as a specification and replication target

Better than Murphy (batch 4) because there are real counts, failure ladders and splits on tens of thousands of patterns. Still low as evidence of tradable edge:

| Weakness | Where | Effect on the numbers |
|---|---|---|
| Perfect-trade measurement: entry at the breakout, exit at an ultimate extreme defined by a later 20% reversal, no costs | pp.8, 982, 985, 991 | Averages overstate any real result; the author says matching them is impossible |
| Favourable base price: the breakout-day intraday low (up) or high (down) | p.985 | Better than any real fill |
| 5% break-even as a flat cost proxy | p.985 | Stock-era cost assumption; meaningless at crypto volatility without scaling |
| Failures counted only among breakouts in the measured direction | pp.185, 987 | Direction-guessing risk is missing |
| Selection on outcome | p.157 (cups with down exits removed), p.341 (pennant reversals excluded), p.263 (only confirmed double bottoms), measured moves (identified after both legs) | Failure rates and hit rates are conditional on success |
| Rules tuned after results | p.165 (inverted-cup measure rule), p.537 (daily pipes dropped), p.355 (high and tight flag breakout redefined) | In-sample choices |
| Eye-picked patterns, hindsight boundaries | Fig 5.3 (line redrawn after a false break), Fig 7.3 (alternative line chosen later), p.673 (ambiguous end points), p.774 (wide patterns deleted to fit the screen) | Unconscious selection |
| Small cells, many splits | Every table (footnote a = fewer than 30 samples) | Dozens of 1-5 point differences per pattern with no significance tests |
| Hindsight regime labels and market drift | pp.4-5, S&P change rows | Bull up-move averages include S&P gains of 11-20% |
| Results that flip between editions | p.99 (descending broadening wedge), p.150 (cup lips), p.447 (horn inside week) | Statistics depend on definitions |

### 4.3 The book's measurement conventions (needed for replication)

- **Breakout:** a close beyond the boundary (trendline, or the pattern's high or low); premature breakouts count as breakouts in the 2nd edition (pp.985-990). The glossary lists the boundary for every pattern (B8-P12-21).
- **Ultimate high:** the highest high before a close at least 20% below it, or a close below the formation low; mirror for the ultimate low; if the data end first, the extreme so far (p.991). Flags and pennants are measured to the local trend end instead (p.341), so they are not comparable with other chapters.
- **Break-even failure:** the maximum favourable move after the breakout is 5% or less (p.985). Busted pattern: under 5%, then a reversal (p.982 says "at most 5%", p.986 "less than 5%").
- **Throwback / pullback:** a return to (or very near) the breakout price within 30 days, after white space (p.991).
- **Height:** (highest high − lowest low) / breakout price, tall if above the cell median. Width: length in days, narrow if at or below the median (pp.984, 989-992). The medians are full-sample values, which is a form of leakage.
- **Volume:** trend = sign of a linear-regression slope from pattern start to end (not to the breakout); shape = U, dome or neither; breakout volume heavy if above the prior 30-day average excluding the breakout day; extreme volume = the 5 days around a peak or valley (pp.984-991).
- **Yearly position:** the breakout price in thirds of the prior 12-month high-low range (p.992).
- **Rank:** sum of the ranks of ARD, break-even failure and change after the trend ends, re-ranked densely (p.990).
- **Days:** the book's day counts look like calendar days (7-day bins, "3 weeks"), but the glossary never says so; our harness tests both calendar-day and 5/7 bar-count readings.

### 4.4 What systematic tests found (the skeptic's search; this writer did not re-check these)

- **Information, not profit.** Lo, Mamaysky & Wang (2000, J. Finance 55(4)) used kernel-smoothed detection on US stocks 1962-1996 for ten patterns (head and shoulders, broadening, triangle, rectangle and double tops and bottoms); several of them changed the conditional return distribution; no profit claim. A UK replication found weaker effects (Dawson & Steeley 2003, JBFA 30).
- **Head and shoulders.** Osler (1998, FRBNY Staff Report 42) and Bender, Osler & Simon (2013, Review of Finance 17(2)) found H&S trading unprofitable, mainly a volume event. Savin, Weller & Zvingelis (2007, JFEc 5(2)) found H&S tops predicted underperformance worth 5-7% a year risk-adjusted when combined with the market, but a standalone short was not profitable for S&P 500 stocks, and part of the effect was momentum. Chang & Osler (1999, Economic Journal 109) found FX H&S profits dominated by simpler rules. Chong & Poon (2017, SNDE 21(5)) report that a filter on the pattern's position in the trend helps.
- **Flags.** Bull-flag template studies on the NYSE Composite (Leigh, Paz & Purvis 2002, Economics Letters 77) and flag rules on DJIA intraday data (Cervelló-Royo et al. 2015, ESWA 42(14); Arévalo et al. 2017, positive after costs) were positive, each on one index series with many configurations.
- **Saucers.** Zapranis & Tsinaslanidis (2012, ESWA 39(7)): plain resistance levels beat rule-identified saucers on seven US tech stocks.
- **Data snooping.** Sullivan, Timmermann & White (1999, J. Finance 54) and Bajgrowicz & Scaillet (2012, JFE 106(3)): after correcting for data snooping and costs, technical rules show no persistent outperformance.
- **Crypto.** Hudson & Urquhart (2021, Annals of OR 297): about 15,000 rules, some profitable in sample after multiple-testing control, no Bitcoin predictability out of sample. Detzel et al. (2021, Financial Management 50(1)): a price-to-moving-average ratio predicted daily Bitcoin returns out of sample. Miller et al. (2019, J. Applied Statistics): smoothing-spline patterns on one month of 1-minute Bitcoin looked "promising" (cost treatment unverified). Caporale & Plastun (2019, J. Economic Studies 46(5)): abnormal-return days were not exploitable.
- **Mechanism for levels.** Osler (2003, J. Finance 58): take-profit orders cluster at round numbers and stop orders just beyond them, so price accelerates through stop clusters. Kavajecz & Odders-White (2004, RFS 17(4)): support and resistance levels coincide with depth already in the order book.
- **Confound.** George & Hwang (2004, J. Finance 59): nearness to the 52-week high predicts returns, which overlaps the book's yearly-position splits.
- **Not found:** any independent peer-reviewed replication of the encyclopedia's statistics, and any rigorous test of classical chart patterns on crypto perpetual futures with costs and out-of-sample data. Bulkowski's own 2009 article on whether chart patterns still work (13,932 patterns, 1991-2008) was not retrieved.
- **Bottom line:** classical patterns sometimes carry detectable conditional information; standalone profits after costs are weak and unstable and often dominated by simpler momentum, moving-average or breakout rules. Hence the three comparators in B8-R00.

### 4.5 Translating Bulkowski to Binance futures

| Book concept | Binance translation | Rule |
|---|---|---|
| Eye-picked minor highs and lows, zero lag | Confirmed fractal pivots (k = 3 on 1d) or an ATR zigzag; usable only from confirmation | R01 |
| "Touch", "nearly flat", "about the same price" | ATR touch bands, drift ≤ 0.2 × height, tolerances from the book's own medians | R02 |
| Daily close in New York | Closed Binance kline (UTC 00:00 daily); a shifted boundary as a robustness check | R03 |
| Calendar-day windows (3 weeks, 2 months, 30-day throwback) | 1:1 daily bars on a 24/7 market, plus a 5/7 bar-count variant | R00 |
| 5% break-even, 10% rise, 20% reversal, 15% crash | RAW (as printed) and VOL (scaled by realised volatility / 0.02) | R00 |
| $0.10-$0.15 stop buffers, $1 lead-in, $0.25 gap | ATR or tick-based buffers | R00, R06 |
| S&P 500 bull/bear dates | T016 regime state; BTC above/below SMA200 only for replication | R05 |
| Industry peers | exchangeInfo underlyingSubType baskets (T032), net of BTC beta | R05 |
| Consolidated stock volume | Binance-only volume and taker-buy volume (a venue sample) | R05 |
| Overnight gaps, islands | Not portable; a true kline gap is a data event (NO_TRADE) | R48 |
| Earnings, FDA, sales, ratings events | Price-only shock bars; event feeds we do not have | R49-R51 |
| Weekly patterns (horns, pipes, large cups) | Pooled, date-clustered; short histories (BTCUSDT perpetual from 2019) | R30, R31 |
| 365-day yearly position | Needs 365 daily bars; younger symbols are SHORT_HISTORY | R05 |
| Unlimited stock holding, no leverage | Funding every 8 h, liquidation buffer, isolated margin, crash replays | R00, R06 |

### 4.6 Internal inconsistencies in the book (encode the table version; test the alternatives as counted arms)

1. Broadening bottom width: the p.21 text favours wide, Table 1.6 favours narrow.
2. Broadening bottom target anchor: extremes (text) versus the most recent minor pivot (Table 1.8).
3. Table 1.2 labels every up breakout a reversal yet reports separate reversal and continuation values.
4. Prior trend is short-term for broadening bottoms (Table 1.1) but intermediate for broadening tops (Table 4.1).
5. Busted threshold: at most 5% (p.982) versus under 5% (p.986).
6. Ascending triangle: Table 47.8 says 43% break down; the data say 30%.
7. Symmetrical triangle throwbacks: 37% in the snapshot, 54% in Table 49.4.
8. Diamond tops: target hit "just over half" (p.197) versus 59-79% (snapshot); gaps help (snapshot) versus hurt (p.206).
9. H&S top alternative target: anchored at the trough low (text) versus the trough high (Table 26.9).
10. H&S breakout for an up-sloping neckline: the highest high (chapter) versus the high between head and right shoulder (glossary).
11. Eve & Eve double bottom formation end measured from the left bottom (p.268) versus the right bottom elsewhere.
12. Eve & Adam double top volume sentence printed with 'bear market' twice (p.317).
13. Rounding bottom dome-volume share: 54% (p.598) versus 51% (p.604).
14. Three falling peaks width: the prose says wide, the numbers favour narrow (p.693).
15. Triple bottom: 'price trend' printed for 'volume trend' (p.774).
16. Earnings flag: days to the ultimate high, table (11% over 70 days) versus text (about half); a quarter versus 47% peaking in week 1.
17. Bad earnings busted values swapped between text and table.
18. Upgrades, bear-market down breakouts: pullbacks 17% (snapshot) versus 50% (table).
19. The bear event table prints +32 for the earnings flag's change after the trend ends, probably −32.
20. The inverted dead-cat 15% sample starts in 1998, the others in 1987-88.
21. The author's own filter ("trade event patterns only near new highs") contradicts his tables, which favour the yearly low.

### 4.7 Overlaps with earlier batches and TRIAGE

| Topic in Bulkowski | Overlaps | Our handling |
|---|---|---|
| Swing pivots | B4-R01, WYK-F01, W5-P01 | B8-R01 merges into the one causal swing engine |
| Close-confirmed breakout | B4-R02 breakout grammar | Same convention; B8-R03 adds "log every candidate" and premature-breakout labels |
| H&S, double tops and bottoms, triangles, wedges, rectangles, flags, pennants, measured moves | B4-R07, R17-R21 (Murphy); NIS-T07/T08, M01-M04 (Nison); proposed ledger T165 = TB4-a | One shared ledger per pattern type. Bulkowski's tolerances and statistics become counted arms beside Murphy's, never separate families |
| Murphy's direction rules (ascending long only, descending short only, broadening top short) | B4-R19 | Bulkowski's counts (30% of ascending triangles break down; descending-triangle best cell is up; broadening tops split evenly) add a both-sides arm |
| Murphy's break window [0.67, 0.75] of the apex distance | B4-R19 | Bulkowski measured 54-66% (descending), about 62% (ascending), 71-75% (symmetrical): a "no window, expire at the apex" arm |
| Murphy's mandatory volume gates (inverse H&S vr ≥ 1.5, flag vr ≥ 1.3) | B4-R17, B4-R20 | Light breakout volume did as well or better in several Bulkowski chapters: the gate becomes an arm |
| Murphy's double-top tolerance 1.5%, separation ≥ 20 daily bars | B4-R07 | Bulkowski allows 0-6% and 10-120 bars (best 2-7 weeks): both are arms |
| Bar reversals (key, hook, inside/outside, spike) | BATCH-3 candle family and MI-F15; B4-R15 | B8-R53 is knowledge only; detectors merge into MI-F15 |
| Gaps, windows | BATCH-3 window proxy (proposed T164); B4 gap item (knowledge only) | B8-R48 rejects gap statistics on perpetuals; any displacement-bar proxy belongs to the T164 ledger |
| Round numbers, stop clusters | T031, B4-R10, T029 | Already planned |
| Regime | T016, T007 | Already planned; regime split mandatory in every B8 test |
| Event windows | T008, T053 | Already planned (downward-only) |
| Throwback levels, depth | T005, T066, T083 | Measured depth preferred to chart-inferred levels |
| Crash bounces | T056, T079 | The dead-cat bounce long inherits T056's limits |
| Plain breakout comparator | T162 (BATCH-1) | Mandatory comparator for every pattern |
| Momentum comparator | B4-R32 (TB4-b) | Mandatory comparator for every pattern |

---

## 5. Rule table (58 rules) and item table (898 items)

"Where it fits" names the phase and module. "Skeptic's warning" is the main reason not to over-trust the rule. Exact definitions of every Lab rule are in section 6.

### 5.1 Formal rules (58)

| Rule | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-R00 | Shared frame: notation, RAW and VOL thresholds, units, universe, fills, costs, comparators, trial ledger | ADOPT | Phase 12 B8 harness; Phase 15 one ledger | Build once before any pattern test; comparators T162, B4-R32 momentum, price/MA ratio | ref_sig 0.02 is our assumption; the trial count can make the deflated-Sharpe bar unreachable: fix a budget |
| B8-R01 | Look-ahead-free pivots (fractal k, ATR zigzag, prominence) | ADOPT | Phase 10 swing engine (merge with B4-R01, WYK-F01, W5-P01) | Pivots usable only from confirmation; report the lag | The lag costs part of the move the book shows; never tune k on results |
| B8-R02 | Lines, touches, tolerances, shape tests, prior trend, trend start | ADOPT | Phase 10 primitives | ATR-scaled tolerances; every grid point is a trial | All tolerances are ours; book tolerances are noise on altcoins (VOL primary) |
| B8-R03 | Breakout = first closed bar beyond the boundary; premature breakouts count; every candidate logged | ADOPT | Phase 10 trigger convention (same as B4-R02) | Closed bars only, next-open fill; denominator includes expired and adverse candidates | Stop-entry variant measures intrabar pierces; daily boundary is arbitrary |
| B8-R04 | Outcome labels and the replication table | ADOPT | Phase 12/15 reports (offline) | Book cell beside Binance cell with N, under-30 flag and capture ratio | Labels need future bars; a descriptive match is not tradability |
| B8-R05 | Context features: yearly position, size, volume, regime, nearest opposing level, Apex%, peer rate | ADOPT | Phase 10 features (T016, T032) | Context; a filter only after OOS with consistent signs | Tall = volatility; YearPos = 52-week-high momentum; regime splits include drift |
| B8-R06 | Exit and risk template; feasibility gate; skip, never resize up | ADOPT | Phase 4/5/11; plan validation | Exchange-side structural stop; reject plans with P_hit < 0.5 or E[R] ≤ 0 | P_hit from target-before-stop paths, not the book's ladder |
| B8-R07 | Busted pattern: follow the opposite breakout | STRATEGY-LAB CANDIDATE | Phase 15 Tier B (with T029) | Pooled across patterns | Busted cells are tiny and hindsight-measured |
| B8-R08 | Throwback feature (NearOpp) and resumption re-entry | STRATEGY-LAB CANDIDATE | Phase 10 feature; Phase 15 Tier B | Predictor test; re-entry after the retest resumes | 'Had a throwback' is future information; depth beats chart levels |
| B8-R09 | Partial rise / partial decline early entry | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Pairs with book accuracy ≥ 74% only | Book accuracy is outcome-defined |
| B8-R10 | Broadening bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Stage 1; Stage 2 with-regime cells | Ranks 12-18 |
| B8-R11 | Broadening top | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Stage 1; time exit mandatory | No bearish bias (245 up, 248 down) |
| B8-R12 | Right-angled ascending broadening | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Bear-down and bull-up only | Bull-down fails 20% |
| B8-R13 | Right-angled descending broadening | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Bear cells only | Bull-up ranks last |
| B8-R14 | Ascending broadening wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Breakout short; partial-rise short | Bear cells of 10 and 21 cases |
| B8-R15 | Descending broadening wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bull-up long; partial-decline long | Definition-fragile across editions |
| B8-R16 | Bump-and-run reversal bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Slope ratios instead of degrees | Author's own pattern; no outside test |
| B8-R17 | Bump-and-run reversal top; parallel sell lines | STRATEGY-LAB CANDIDATE | Phase 15 Tier B; exit-policy trial | Short; sell-line exit vs trailing | Small targets inflate the hit rate |
| B8-R18 | Cup with handle | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Log every exit; half-height target | Down exits removed from the book's sample |
| B8-R19 | Inverted cup with handle | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, bear only | Short on close below the right rim | Measure rule data-snooped |
| B8-R20 | Diamond bottoms and tops | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Cells with N ≥ 30 | n = 20 bear-down cell; text contradictions |
| B8-R21 | Double bottoms (4 variants) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Pooled first | Adam/Eve is an eye judgement |
| B8-R22 | Double tops (4 variants) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Bear shorts first; half-height target | Funding and squeezes on shorts |
| B8-R23 | Triple bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Pooled with double bottoms | Author deleted wide patterns |
| B8-R24 | Triple top | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bear shorts, feasibility-gated | Measure rule hits 40-51% |
| B8-R25 | H&S bottom (simple and complex) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Must beat three comparators | Outside evidence mixed |
| B8-R26 | H&S top (simple and complex) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A; downward-only context | Short trigger and 'block new longs' flag | Information, not standalone profit |
| B8-R27 | Flags | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Pole in ATR; comparator T162 | Post-flag leg shorter than the pole |
| B8-R28 | Pennants | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Pooled with flags | Reversals excluded by the book |
| B8-R29 | High and tight flag | STRATEGY-LAB CANDIDATE | Phase 15 Tier B; pump-trap flag | Liquidity and listing filters | Bubble-era sample; heavy decay expected |
| B8-R30 | Horn bottom and top (weekly) | KNOWLEDGE ONLY | Phase 10 detector, descriptive | Reopen at pooled N ≥ 200 | Too few independent weekly samples |
| B8-R31 | Pipe bottom and top (weekly) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Pooled, date-clustered | Daily pipes dropped after results |
| B8-R32 | Rectangles; partials; in-range scalp | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Paired test against T162 | Scalp fails in trends |
| B8-R33 | Ascending triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Both directions logged | 30% break down |
| B8-R34 | Descending triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier A | Bull-up cell first | Down break against rising BTC is a red flag |
| B8-R35 | Symmetrical triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bear-up and busts | Search not exhaustive |
| B8-R36 | Falling wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bull up; dip-reversal variant | Rare with 5 touches |
| B8-R37 | Rising wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Bear-down only | Worst ranks |
| B8-R38 | Rounding bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Against plain resistance break | Outside test favoured plain resistance |
| B8-R39 | Rounding top | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Stage 1 | Down targets hit 15-24% |
| B8-R40 | Ascending scallop | KNOWLEDGE ONLY | Context only (R54) | No trades | Poor ranks |
| B8-R41 | Ascending-and-inverted scallop | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bull regime, beta-adjusted | Author's own pattern |
| B8-R42 | Descending scallop | KNOWLEDGE ONLY | Context only (R54 registry) | No trades | Poor ranks |
| B8-R43 | Descending-and-inverted scallop | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, bear | Short on close below the end low | Hindsight end points |
| B8-R44 | Three falling peaks | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Must beat momentum | Late trend-following short |
| B8-R45 | Three rising valleys | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bull regime | Small 1999-2003 sample |
| B8-R46 | Measured move up | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | No prior; count setups without a second leg | Book hit rates conditional on completion |
| B8-R47 | Measured move down; counter-trend block | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Bear shorts; block as downward-only filter | Same selection |
| B8-R48 | Gaps, islands, breakout-gap splits | REJECT | M§55 data alarm only | Not ported | Next-day price used as the island breakout price |
| B8-R49 | Shock-bar proxy for event patterns (risk window = T008) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C | Baseline: random shock bars | No crypto event analogue |
| B8-R50 | Impulse flag (earnings-flag proxy) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B | Must beat plain flags | Earnings drift has no crypto analogue |
| B8-R51 | Dead-cat bounce: cooling-off filter, post-bounce short, bounce long | STRATEGY-LAB CANDIDATE | Phase 15 Tier B filter / C trades | Idiosyncratic crashes only | Market-wide crypto crashes recovered |
| B8-R52 | Large one-day jump: profiles; day-2 take-profit | STRATEGY-LAB CANDIDATE | Phase 15 Tier B exit trial | Replicate profiles first | 5% jumps are routine in crypto |
| B8-R53 | Bar reversals from the pattern index | KNOWLEDGE ONLY | Phase 10 bar features (MI-F15) | Features and exit inputs | No statistics; candle tests negative |
| B8-R54 | Structure context features | ADOPT | Phase 10 context (ESTIMATE) | Logged context; gating is a Lab trial | No statistics |
| B8-R55 | Evidence-weighted testing order | ADOPT | Phase 15 queue | Tier A first | Book ranks are not evidence |
| B8-R56 | Acceptance checklist | ADOPT | Phase 12/15 gate | Tick every control with evidence | Pass only with all controls |
| B8-R57 | Overlap and conflict resolver | ADOPT | Phase 9-10 plan validation | Conflicts give NO_TRADE; smaller target | Label precedence is a convention |

**Rule counts:** ADOPT 11, STRATEGY-LAB CANDIDATE 42, KNOWLEDGE ONLY 4, REJECT 1 (58).

### 5.2 Items (898), by part

Rows group items that share a verdict and a lesson; every id appears exactly once. Statistics items are kept as replication targets (section 6.11), never as priors.

#### Part 01: front matter i-xx and pp.1-67, 62 items

Introduction; ch.1 broadening bottoms; ch.2-3 right-angled broadening; start of ch.4 broadening tops.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P01-032, B8-P01-044 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8-P01-002, B8-P01-005 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8-P01-053, B8-P01-054, B8-P01-055 | Volume trend by regression, volume shape, breakout volume, height and width, yearly position | ADOPT | Phase 10 context features B8-R05 | Context only; a filter only after OOS with the same sign in both regimes | Height% is a volatility proxy; YearPos overlaps 52-week-high momentum; Binance-only volume |
| B8-P01-052 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8-P01-034 | Structure context: extended pattern lines, shortening series, accelerating trendlines | ADOPT | Phase 10 context features B8-R54 (labelled ESTIMATE) | Logged context for the brains; any gating or exit use is a Lab trial | No book statistics; never raises size |
| B8-P01-062 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P01-022 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8-P01-059 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8-P01-051 | Partial rise / partial decline as an early direction signal | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R09 | Only pairs with book accuracy >= 74%; count every armed shape in the denominator | The book's accuracy is outcome-defined (misses relabelled 'internal partials') |
| B8-P01-057 | Trend turns cluster 4-7 weeks after the breakout | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials (B8-R06 time grid) | Time exits 14-70 bars vs trailing on identical entries | A histogram bump; test calendar days and bar counts |
| B8-P01-014 | Multi-timeframe, peer, and 'something to reverse' filters | STRATEGY-LAB CANDIDATE | Phase 15 filter trials (T032 sector tags) | Each filter is a counted trial | Peer agreement in crypto is mostly BTC beta |
| B8-P01-015, B8-P01-021 | Broadening bottom rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R10 | Stage 1 replication; Stage 2 only with-regime cells | Ranks 12-18; text and table disagree on width |
| B8-P01-048 | Broadening top rules, failures and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R11 | Stage 1; time exit mandatory | Breakouts split evenly (245 up, 248 down): no bearish bias |
| B8-P01-025, B8-P01-031 | Right-angled ascending broadening rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R12 | Stage 2 only bear-down and bull-up | Bull-down break-even failure 20% |
| B8-P01-037, B8-P01-043 | Right-angled descending broadening rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R13 | Stage 1; bear cells only | Bull-up ranks 23 of 23 |
| B8-P01-012, B8-P01-023 | Adding as price falls, doubling before confirmation, doubling at a retest | REJECT | Phase 4 negative test cases (M§26, RK-54/55) | The Risk Engine refuses adds while under water | A good outcome in an anecdote does not justify an add |
| B8-P01-058 | Trading the 'change after trend ends' / buying at the ultimate low | REJECT | Not used | Only a causal trend-change detector (T112/T115, 1-2-3) can be tested | Needs a later 20% reversal: hindsight |
| B8-P01-004, B8-P01-056 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8-P01-008, B8-P01-045, B8-P01-060 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8-P01-009, B8-P01-010 | Boredom trading, needing the trade to pay, wide stop means smaller size, accidental orders | ALREADY PLANNED | Phase 4 invariants (RK-54/55, M§26, M§44) | Illustrative cards | None new |
| B8-P01-011, B8-P01-050 | Explain the trade in a paragraph; pattern labels can change | ALREADY PLANNED | Phase 9-10 plan schema (CHAN2E-09, BUC-30) | Add 'label changed after confirmation' as a named invalidation test | None new |
| B8-P01-001 | Edition, scope and completeness check | KNOWLEDGE ONLY | BATCH-8 header | Report to the user | None |
| B8-P01-003, B8-P01-006, B8-P01-007, B8-P01-013, B8-P01-061 | Database build, headline findings, sample trades are fiction, one hindsight anecdote, inconsistency list | KNOWLEDGE ONLY | Brain cards; inputs to B8-R56 | Encode the table version of inconsistent values | Sample trades are never evidence |
| B8-P01-016, B8-P01-017, B8-P01-018, B8-P01-019, B8-P01-020, B8-P01-024 | Broadening bottom statistics and checklist | KNOWLEDGE ONLY | Replication table for B8-R10 | Comparison prior only | Perfect trades; bear cells under 30 |
| B8-P01-026, B8-P01-027, B8-P01-028, B8-P01-029, B8-P01-030, B8-P01-033, B8-P01-035, B8-P01-036 | RAAB statistics, mechanism story, sample trade, checklist | KNOWLEDGE ONLY | Replication table for B8-R12 | Comparison prior only | Perfect trades |
| B8-P01-038, B8-P01-039, B8-P01-040, B8-P01-041, B8-P01-042, B8-P01-046, B8-P01-047 | RADB statistics, sample trade, checklist | KNOWLEDGE ONLY | Replication table for B8-R13 | Comparison prior only | Perfect trades |
| B8-P01-049 | Broadening top snapshot, statistics, sample trade, checklist | KNOWLEDGE ONLY | Replication table for B8-R11 | Comparison prior only | Stop gap-through in the sample supports stressed slippage |

#### Part 02: pp.68-157, 56 items

end of ch.4; ch.5-6 broadening wedges; ch.7-8 bump-and-run reversals; start of ch.9 cup with handle.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P02-15 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8P02-01 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P02-37 | Fix the holding horizon at entry; never turn a loser into a long-term holding | ADOPT | Phase 9-10 plan schema and Phase 5 amendment guard | Refuse amendments that extend the horizon or time stop, or loosen invalidation, on open positions | None; downward-only |
| B8P02-54 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P02-40 | Pattern precedence; overlapping labels take the more conservative target | ADOPT | Phase 9-10 resolver B8-R57 | Conflicts and weekly-vs-daily conflicts give NO_TRADE; smaller target, wider stop | Confluence is a feature, never a size multiplier |
| B8P02-14, B8P02-24 | Partial rise / partial decline as an early direction signal | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R09 | Only pairs with book accuracy >= 74%; count every armed shape in the denominator | The book's accuracy is outcome-defined (misses relabelled 'internal partials') |
| B8P02-29 | Exit variants: 1.5x range stop floor, minor-pivot trailing, resistance-adjusted targets | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials | Same entries, worst order inside each bar; trailing only tightens (T006) | Anecdotal support only |
| B8P02-02, B8P02-04, B8P02-10 | Broadening top rules, failures and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R11 | Stage 1; time exit mandatory | Breakouts split evenly (245 up, 248 down): no bearish bias |
| B8P02-13, B8P02-18 | Ascending broadening wedge rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R14 | Breakout short and partial-rise short as separate trials | Fig 5.3 redraws a line after a false break (hindsight) |
| B8P02-21, B8P02-28 | Descending broadening wedge rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R15 | Bull-up long and partial-decline long | Statistics reversed between editions: definition-fragile |
| B8P02-31, B8P02-32, B8P02-36 | Bump-and-run reversal bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R16 | Scale-free slope ratios; target the old high | Author's own pattern; up breakouts only; few samples per symbol |
| B8P02-39, B8P02-41, B8P02-45, B8P02-46 | Bump-and-run reversal top and parallel sell lines | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R17 | Breakout short; sell-line exit vs trailing | Small lead-in targets inflate the hit rate |
| B8P02-50, B8P02-51 | Cup with handle: selection rules, targets, inner cup, stops | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R18 | Log every exit direction; half-height target default | Cups with down exits were removed from the book's sample |
| B8P02-25 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8P02-03, B8P02-05, B8P02-06, B8P02-07, B8P02-08, B8P02-09, B8P02-11, B8P02-12 | Broadening top snapshot, statistics, sample trade, checklist | KNOWLEDGE ONLY | Replication table for B8-R11 | Comparison prior only | Stop gap-through in the sample supports stressed slippage |
| B8P02-16, B8P02-17, B8P02-19, B8P02-20 | ABW statistics, sample trade, checklist | KNOWLEDGE ONLY | Replication table for B8-R14 | Comparison prior only | Bear cells 10 and 21 samples |
| B8P02-22, B8P02-23, B8P02-26, B8P02-27, B8P02-30 | DBW statistics; edition change; volume and Fibonacci remarks | KNOWLEDGE ONLY | Replication table for B8-R15; input to B8-R56 | Volume trend by regression is adopted in R05 | Fibonacci claims rest on one chart |
| B8P02-33, B8P02-34, B8P02-35, B8P02-38, B8P02-42, B8P02-43, B8P02-44, B8P02-47, B8P02-48 | BARR statistics, sample trades, checklists | KNOWLEDGE ONLY | Replication tables for B8-R16/R17 | Log exit regret, judge on full OOS distribution | Author's own pattern |
| B8P02-49, B8P02-52 | Cup with handle snapshot, statistics, size and volume, checklist | KNOWLEDGE ONLY | Replication table for B8-R18 | Comparison prior only | Left-lip result reversed between editions |
| B8P02-53, B8P02-55, B8P02-56 | Cross-pattern regularities, crowd narratives, parameter index | KNOWLEDGE ONLY | Brain cards; B8 rule set | Narratives describe context only | Unfalsifiable stories |

#### Part 03: pp.158-247, 95 items

end of ch.9; ch.10 inverted cup; ch.11-12 diamonds; ch.13-14 double bottoms AA/AE; start of ch.15.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P03-92 | Pivot definition, trend start, causal pivot and line fitting | ADOPT | Phase 10 primitives B8-R01/R02 (merge with B4-R01, WYK-F01, W5-P01) | Confirmed fractal or ATR-zigzag pivots; ATR-scaled tolerances; trial grid | All tolerances are ours; report the confirmation lag next to every result |
| B8-P03-14, B8-P03-31, B8-P03-62 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8-P03-01 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8-P03-47, B8-P03-60 | Volume trend by regression, volume shape, breakout volume, height and width, yearly position | ADOPT | Phase 10 context features B8-R05 | Context only; a filter only after OOS with the same sign in both regimes | Height% is a volatility proxy; YearPos overlaps 52-week-high momentum; Binance-only volume |
| B8-P03-91 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8-P03-74 | Verify a suspicious spike with a second data source | ADOPT | Phase 3/10 data quality (M§55) | Wick pivots must agree with markPriceKlines (later aggTrade); else UNVERIFIED and NO_TRADE | Mark price smooths real liquidation wicks; calibrate the tolerance |
| B8-P03-93 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P03-46 | Pattern precedence; overlapping labels take the more conservative target | ADOPT | Phase 9-10 resolver B8-R57 | Conflicts and weekly-vs-daily conflicts give NO_TRADE; smaller target, wider stop | Confluence is a feature, never a size multiplier |
| B8-P03-64 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8-P03-30, B8-P03-32, B8-P03-56, B8-P03-89 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8-P03-88 | Trend turns cluster 4-7 weeks after the breakout | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials (B8-R06 time grid) | Time exits 14-70 bars vs trailing on identical entries | A histogram bump; test calendar days and bar counts |
| B8-P03-09, B8-P03-48 | Exit variants: 1.5x range stop floor, minor-pivot trailing, resistance-adjusted targets | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials | Same entries, worst order inside each bar; trailing only tightens (T006) | Anecdotal support only |
| B8-P03-61 | Multi-timeframe, peer, and 'something to reverse' filters | STRATEGY-LAB CANDIDATE | Phase 15 filter trials (T032 sector tags) | Each filter is a counted trial | Peer agreement in crypto is mostly BTC beta |
| B8-P03-06, B8-P03-07, B8-P03-08 | Cup with handle: selection rules, targets, inner cup, stops | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R18 | Log every exit direction; half-height target default | Cups with down exits were removed from the book's sample |
| B8-P03-13, B8-P03-15, B8-P03-23, B8-P03-24 | Inverted cup with handle | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, bear regime only, B8-R19 | Short on a close below the right rim | Measure rule chosen after seeing results |
| B8-P03-29, B8-P03-39, B8-P03-44, B8-P03-45, B8-P03-55 | Diamond bottoms and tops | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R20 | Cells with N >= 30 only; reward/risk >= 2 | Bear-down bottom n = 20; snapshot contradicts text |
| B8-P03-59, B8-P03-70, B8-P03-75, B8-P03-84, B8-P03-87 | Double bottoms (four Adam/Eve variants): rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R21 | Pool variants first; close above the middle high only | Adam/Eve is an eye judgement; sub-findings flip |
| B8-P03-90 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8-P03-77 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8-P03-40 | Greed or hesitation at the target | ALREADY PLANNED | Phase 5 resting target and stop orders | Exit changes may only tighten | None new |
| B8-P03-41 | Boredom trading, needing the trade to pay, wide stop means smaller size, accidental orders | ALREADY PLANNED | Phase 4 invariants (RK-54/55, M§26, M§44) | Illustrative cards | None new |
| B8-P03-02, B8-P03-03, B8-P03-04, B8-P03-05, B8-P03-10 | Cup with handle snapshot, statistics, size and volume, checklist | KNOWLEDGE ONLY | Replication table for B8-R18 | Comparison prior only | Left-lip result reversed between editions |
| B8-P03-00, B8-P03-94 | Page map; overlap with Murphy and Nison | KNOWLEDGE ONLY | BATCH-8 merge notes (section 4.7) | Keep Bulkowski tolerances as the spec | Murphy's volume rule is a hypothesis |
| B8-P03-11, B8-P03-12, B8-P03-16, B8-P03-17, B8-P03-18, B8-P03-19, B8-P03-20, B8-P03-21, B8-P03-22, B8-P03-25, B8-P03-26 | Inverted cup statistics, rule redefinition, sample, checklist | KNOWLEDGE ONLY | Replication table for B8-R19 | All three target rules are trials | Volume showed no effect |
| B8-P03-27, B8-P03-28, B8-P03-33, B8-P03-34, B8-P03-35, B8-P03-36, B8-P03-37, B8-P03-38, B8-P03-42, B8-P03-43, B8-P03-49, B8-P03-50, B8-P03-51, B8-P03-52, B8-P03-53, B8-P03-54, B8-P03-57 | Diamond statistics, mechanics, checklists | KNOWLEDGE ONLY | Replication tables for B8-R20 | Comparison prior only | Bear-down bottom n = 20 |
| B8-P03-58, B8-P03-63, B8-P03-65, B8-P03-66, B8-P03-67, B8-P03-68, B8-P03-69, B8-P03-71, B8-P03-72, B8-P03-73, B8-P03-76, B8-P03-78, B8-P03-79, B8-P03-80, B8-P03-81, B8-P03-82, B8-P03-83, B8-P03-85, B8-P03-86 | Double bottom statistics (AA, AE, EA, EE), 'test of the low' story, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R21 | Comparison prior only | Sub-findings flip across variants |

#### Part 04: pp.248-337, 94 items

end of ch.15; ch.16 double bottoms EE; ch.17-20 double tops (four variants); start of ch.21 flags.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P04-016 | Pivot definition, trend start, causal pivot and line fitting | ADOPT | Phase 10 primitives B8-R01/R02 (merge with B4-R01, WYK-F01, W5-P01) | Confirmed fractal or ATR-zigzag pivots; ATR-scaled tolerances; trial grid | All tolerances are ours; report the confirmation lag next to every result |
| B8P04-017, B8P04-082 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8P04-088 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P04-089 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8P04-093 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P04-061 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8P04-004, B8P04-019, B8P04-058, B8P04-085 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8P04-087 | Trend turns cluster 4-7 weeks after the breakout | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials (B8-R06 time grid) | Time exits 14-70 bars vs trailing on identical entries | A histogram bump; test calendar days and bar counts |
| B8P04-054 | Exit variants: 1.5x range stop floor, minor-pivot trailing, resistance-adjusted targets | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials | Same entries, worst order inside each bar; trailing only tightens (T006) | Anecdotal support only |
| B8P04-045 | Multi-timeframe, peer, and 'something to reverse' filters | STRATEGY-LAB CANDIDATE | Phase 15 filter trials (T032 sector tags) | Each filter is a counted trial | Peer agreement in crypto is mostly BTC beta |
| B8P04-086 | Resting order just inside the level to get ahead of breakout gaps | STRATEGY-LAB CANDIDATE | Phase 15 ENTRY_STOP variant of B8-R03 | Fill at the worse of trigger and next price with depth slippage | Measures intrabar pierces, which the book never measured |
| B8P04-078 | Post-decline buy confluence; exit a long that lags a strong market; flag-pole and 1-2-3 tools | STRATEGY-LAB CANDIDATE | Phase 15 trials; relative strength vs BTC as a Phase 10 feature | Define each signal from confirmed pivots; test the combination | Anecdotes; Fibonacci and round-number claims stay context |
| B8P04-003, B8P04-011, B8P04-015, B8P04-018, B8P04-026, B8P04-027 | Double bottoms (four Adam/Eve variants): rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R21 | Pool variants first; close above the middle high only | Adam/Eve is an eye judgement; sub-findings flip |
| B8P04-031, B8P04-039, B8P04-040, B8P04-044, B8P04-052, B8P04-057, B8P04-066, B8P04-070, B8P04-077 | Double tops (four variants): rules, half-height target, holder exits | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R22 | Bear-regime shorts first; holder exits as exit trials | Selling before confirmation was mostly wrong |
| B8P04-081 | Flags: identification, failures, measure rule, tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R27 | Pole in ATR; comparator T162 short channel | Post-flag leg usually shorter than the pole |
| B8P04-028 | Dead-cat bounce: definition, cooling-off, bounce and post-bounce trades | STRATEGY-LAB CANDIDATE | Phase 15 Tier B (filter) / C (trades), B8-R51 | Cooling-off only after idiosyncratic shocks | Market-wide crypto crashes rebounded; cluster crash days |
| B8P04-083 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8P04-032, B8P04-091 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8P04-053 | Factor-by-factor pre-trade score | ALREADY PLANNED | T059 opportunity score | Inputs only after calibration | None new |
| B8P04-084 | Check the industry; watch which peer turns first | ALREADY PLANNED | T032 sector tags and lead-lag | Context unless a Lab trial shows value | Mostly BTC beta in crypto |
| B8P04-067 | Targets just ahead of round numbers; stop placement near round numbers | ALREADY PLANNED | T031 / B4-R10 round-number grid (Phase 5) | Take-profits just in front; no resting stop inside the band beyond a grid level | Do not copy the book's 'stop just below the round number' (Osler 2003 stop clusters) |
| B8P04-005, B8P04-006, B8P04-007, B8P04-008, B8P04-009, B8P04-010, B8P04-012, B8P04-013, B8P04-014, B8P04-020, B8P04-021, B8P04-022, B8P04-023, B8P04-024, B8P04-025, B8P04-029 | Double bottom statistics (AA, AE, EA, EE), 'test of the low' story, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R21 | Comparison prior only | Sub-findings flip across variants |
| B8P04-030, B8P04-033, B8P04-034, B8P04-035, B8P04-036, B8P04-037, B8P04-038, B8P04-041, B8P04-042, B8P04-043, B8P04-046, B8P04-047, B8P04-048, B8P04-049, B8P04-050, B8P04-051, B8P04-055, B8P04-056, B8P04-059, B8P04-060, B8P04-062, B8P04-063, B8P04-064, B8P04-065, B8P04-068, B8P04-069, B8P04-071, B8P04-072, B8P04-073, B8P04-074, B8P04-075, B8P04-076, B8P04-079, B8P04-090 | Double top statistics (four variants), psychology, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R22 | EADT cost example supports the R06 gate | Comparison prior only |
| B8P04-001, B8P04-002, B8P04-092, B8P04-094 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8P04-080 | Flag statistics (measured to trend end), sample, checklist | KNOWLEDGE ONLY | Replication table for B8-R27 | Not comparable with other chapters | Sample entered on an intraday pierce |

#### Part 05: pp.338-427, 83 items

end of ch.21 flags; ch.22 high and tight flags; ch.23 gaps; ch.24-26 head-and-shoulders; start of ch.27.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P05-078 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8P05-082 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P05-067 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8P05-083 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P05-080 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8P05-037, B8P05-039, B8P05-047, B8P05-048, B8P05-051, B8P05-052, B8P05-060 | Head-and-shoulders bottom (simple and complex) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R25 | Must beat T162, momentum and MA-ratio rules | Outside tests mixed; H&S partly a momentum proxy |
| B8P05-063, B8P05-065, B8P05-073, B8P05-074, B8P05-077 | Head-and-shoulders top (simple and complex) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R26; also a downward-only context flag | Short trigger and 'block new longs' context, both tested | Savin et al. 2007: information, not standalone profit |
| B8P05-002, B8P05-003, B8P05-011, B8P05-012 | Flags: identification, failures, measure rule, tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R27 | Pole in ATR; comparator T162 short channel | Post-flag leg usually shorter than the pole |
| B8P05-015, B8P05-016, B8P05-023 | High and tight flag | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R29; pump-trap flag in Phase 10 | Liquidity and listing filters; 2x slippage | Bubble-era sample; breakout redefinition moved +4% to +21% |
| B8P05-026, B8P05-027, B8P05-033, B8P05-034, B8P05-036 | Gaps, gap types, island reversals, long islands, breakout-gap splits | REJECT | Not ported; true kline gaps are data events (M§55) | Any displacement-bar analogue is a new hypothesis | Island price used the next day's best intraday price (p.471) |
| B8P05-017 | HTF and measured-move statistics as priors | REJECT | Not used as priors (patterns stay as fresh hypotheses R29, R46, R47) | Never cite these numbers | Bubble-era sample; measured moves selected after completion |
| B8P05-081 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8P05-075 | Boredom trading, needing the trade to pay, wide stop means smaller size, accidental orders | ALREADY PLANNED | Phase 4 invariants (RK-54/55, M§26, M§44) | Illustrative cards | None new |
| B8P05-018 | Breakout definition and timeframe change the statistics; bar-by-bar replay; paper first | ALREADY PLANNED | Phases 12-16 Lab pipeline (trial counting, walk-forward) | Cite when counting definition variants as trials | None new |
| B8P05-001 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8P05-004, B8P05-005, B8P05-006, B8P05-007, B8P05-008, B8P05-009, B8P05-010, B8P05-013, B8P05-014 | Flag statistics (measured to trend end), sample, checklist | KNOWLEDGE ONLY | Replication table for B8-R27 | Not comparable with other chapters | Sample entered on an intraday pierce |
| B8P05-019, B8P05-020, B8P05-021, B8P05-022, B8P05-024, B8P05-025 | HTF breakout, timing, size and volume statistics, sample, checklist | KNOWLEDGE ONLY | Replication table for B8-R29 | Expect heavy decay | Bubble-era sample |
| B8P05-028, B8P05-029, B8P05-030, B8P05-031, B8P05-032, B8P05-035 | Gap closing, island and gap-size statistics; gap-based samples | KNOWLEDGE ONLY | Background only (see B8-R48) | Never a crypto prior | Overnight-session concepts |
| B8P05-038, B8P05-040, B8P05-041, B8P05-042, B8P05-043, B8P05-044, B8P05-045, B8P05-046, B8P05-049, B8P05-050, B8P05-053, B8P05-054, B8P05-055, B8P05-056, B8P05-057, B8P05-058, B8P05-059, B8P05-061, B8P05-062 | H&S bottom and complex bottom statistics, rationale, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R25 | HSB cost-hurdle method supports R06 | Neckline and shoulder splits are small differences |
| B8P05-064, B8P05-066, B8P05-068, B8P05-069, B8P05-070, B8P05-071, B8P05-072, B8P05-076, B8P05-079 | H&S top and complex top statistics, narrative, novice story, checklist | KNOWLEDGE ONLY | Replication tables for B8-R26 | Distribution story only to detect traps | Comparison prior only |

#### Part 06: pp.428-517, 63 items

end of ch.27 complex H&S tops; ch.28-29 horns; ch.30-31 islands; ch.32 measured move down; start of ch.33.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P06-60 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P06-40 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8P06-38, B8P06-52 | Structure context: extended pattern lines, shortening series, accelerating trendlines | ADOPT | Phase 10 context features B8-R54 (labelled ESTIMATE) | Logged context for the brains; any gating or exit use is a Lab trial | No book statistics; never raises size |
| B8P06-61 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P06-58 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8P06-11 | Partial rise / partial decline as an early direction signal | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R09 | Only pairs with book accuracy >= 74%; count every armed shape in the denominator | The book's accuracy is outcome-defined (misses relabelled 'internal partials') |
| B8P06-59 | Trend turns cluster 4-7 weeks after the breakout | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials (B8-R06 time grid) | Time exits 14-70 bars vs trailing on identical entries | A histogram bump; test calendar days and bar counts |
| B8P06-34 | Multi-timeframe, peer, and 'something to reverse' filters | STRATEGY-LAB CANDIDATE | Phase 15 filter trials (T032 sector tags) | Each filter is a counted trial | Peer agreement in crypto is mostly BTC beta |
| B8P06-01, B8P06-08, B8P06-09, B8P06-10 | Head-and-shoulders top (simple and complex) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R26; also a downward-only context flag | Short trigger and 'block new longs' context, both tested | Savin et al. 2007: information, not standalone profit |
| B8P06-54, B8P06-57 | Measured move up: rules, targets, entry trigger | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R46 | Count setups that never produced a second leg | Hit rates come from completed patterns; never cite them |
| B8P06-46, B8P06-51, B8P06-53 | Measured move down: rules, tactics, counter-trend block | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R47 | Bear shorts; block tested as a downward-only filter | Selection on completion |
| B8P06-13, B8P06-14, B8P06-20, B8P06-22, B8P06-23, B8P06-26 | Horn bottoms and tops (weekly 3-bar spikes): rules and tactics | KNOWLEDGE ONLY | Phase 10 detector library, descriptive only (B8-R30) | Reopen as a Lab candidate only if pooled, date-clustered N >= 200 | Author's own pattern; inside-week result flipped between editions |
| B8P06-28, B8P06-35, B8P06-37, B8P06-43 | Gaps, gap types, island reversals, long islands, breakout-gap splits | REJECT | Not ported; true kline gaps are data events (M§55) | Any displacement-bar analogue is a new hypothesis | Island price used the next day's best intraday price (p.471) |
| B8P06-47, B8P06-55 | HTF and measured-move statistics as priors | REJECT | Not used as priors (patterns stay as fresh hypotheses R29, R46, R47) | Never cite these numbers | Bubble-era sample; measured moves selected after completion |
| B8P06-12 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8P06-36, B8P06-44 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8P06-19, B8P06-30, B8P06-62 | Breakout definition and timeframe change the statistics; bar-by-bar replay; paper first | ALREADY PLANNED | Phases 12-16 Lab pipeline (trial counting, walk-forward) | Cite when counting definition variants as trials | None new |
| B8P06-63 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8P06-29, B8P06-31, B8P06-32, B8P06-33, B8P06-39, B8P06-41, B8P06-42, B8P06-45 | Gap closing, island and gap-size statistics; gap-based samples | KNOWLEDGE ONLY | Background only (see B8-R48) | Never a crypto prior | Overnight-session concepts |
| B8P06-02, B8P06-03, B8P06-04, B8P06-05, B8P06-06, B8P06-07 | H&S top and complex top statistics, narrative, novice story, checklist | KNOWLEDGE ONLY | Replication tables for B8-R26 | Distribution story only to detect traps | Comparison prior only |
| B8P06-15, B8P06-16, B8P06-17, B8P06-18, B8P06-21, B8P06-24, B8P06-25, B8P06-27 | Horn statistics and samples | KNOWLEDGE ONLY | Background for B8-R30 | Descriptive | Weekly samples few on Binance |
| B8P06-48, B8P06-49, B8P06-50, B8P06-56 | Measured-move retrace, volume and post-pattern statistics | KNOWLEDGE ONLY | Background for B8-R46/R47 | Never as priors | Conditional on completed moves |

#### Part 07: pp.518-607, 108 items

end of ch.33 measured move up; ch.34 pennants; ch.35-36 pipes; ch.37-38 rectangles; ch.39 rounding bottoms.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P07-106 | Pivot definition, trend start, causal pivot and line fitting | ADOPT | Phase 10 primitives B8-R01/R02 (merge with B4-R01, WYK-F01, W5-P01) | Confirmed fractal or ATR-zigzag pivots; ATR-scaled tolerances; trial grid | All tolerances are ours; report the confirmation lag next to every result |
| B8-P07-102 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8-P07-099 | Volume trend by regression, volume shape, breakout volume, height and width, yearly position | ADOPT | Phase 10 context features B8-R05 | Context only; a filter only after OOS with the same sign in both regimes | Height% is a volatility proxy; YearPos overlaps 52-week-high momentum; Binance-only volume |
| B8-P07-101 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8-P07-105 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P07-065, B8-P07-087, B8-P07-098 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8-P07-061, B8-P07-079 | Partial rise / partial decline as an early direction signal | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R09 | Only pairs with book accuracy >= 74%; count every armed shape in the denominator | The book's accuracy is outcome-defined (misses relabelled 'internal partials') |
| B8-P07-005 | Exit variants: 1.5x range stop floor, minor-pivot trailing, resistance-adjusted targets | STRATEGY-LAB CANDIDATE | Phase 15 exit-policy trials | Same entries, worst order inside each bar; trailing only tightens (T006) | Anecdotal support only |
| B8-P07-010, B8-P07-019, B8-P07-022 | Pennants | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R28 (pooled with flags) | Shares the flag pole definition | Reversal pennants excluded by the book |
| B8-P07-025, B8-P07-026, B8-P07-027, B8-P07-035, B8-P07-036, B8-P07-040, B8-P07-041, B8-P07-048 | Pipe bottoms and tops (weekly) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R31 | Pooled, date-clustered; 1d/3d as trials | Daily pipes dropped after poor results; few weekly samples |
| B8-P07-052, B8-P07-053, B8-P07-054, B8-P07-063, B8-P07-064, B8-P07-070, B8-P07-072, B8-P07-081 | Rectangles: labels, rules, targets, in-range scalp | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R32 | Paired test against T162 Donchian | Scalp fails in trends; length-projection target rejected |
| B8-P07-086, B8-P07-094 | Rounding bottom | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R38 | Bull regime vs plain resistance break | Curvature by eye; few long-window samples |
| B8-P07-002, B8-P07-003, B8-P07-004 | Measured move up: rules, targets, entry trigger | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R46 | Count setups that never produced a second leg | Hit rates come from completed patterns; never cite them |
| B8-P07-103 | Gaps, gap types, island reversals, long islands, breakout-gap splits | REJECT | Not ported; true kline gaps are data events (M§55) | Any displacement-bar analogue is a new hypothesis | Island price used the next day's best intraday price (p.471) |
| B8-P07-037 | Adding as price falls, doubling before confirmation, doubling at a retest | REJECT | Phase 4 negative test cases (M§26, RK-54/55) | The Risk Engine refuses adds while under water | A good outcome in an anecdote does not justify an add |
| B8-P07-062, B8-P07-080 | Pre-formation rise/drop splits | REJECT | Not used | Re-proposing needs a mechanism and counts as a trial | Author sees no causal link; data mining |
| B8-P07-097 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8-P07-006, B8-P07-107, B8-P07-108 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8-P07-008 | Greed or hesitation at the target | ALREADY PLANNED | Phase 5 resting target and stop orders | Exit changes may only tighten | None new |
| B8-P07-066 | Boredom trading, needing the trade to pay, wide stop means smaller size, accidental orders | ALREADY PLANNED | Phase 4 invariants (RK-54/55, M§26, M§44) | Illustrative cards | None new |
| B8-P07-024 | Breakout definition and timeframe change the statistics; bar-by-bar replay; paper first | ALREADY PLANNED | Phases 12-16 Lab pipeline (trial counting, walk-forward) | Cite when counting definition variants as trials | None new |
| B8-P07-100, B8-P07-104 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8-P07-007, B8-P07-082 | Gap closing, island and gap-size statistics; gap-based samples | KNOWLEDGE ONLY | Background only (see B8-R48) | Never a crypto prior | Overnight-session concepts |
| B8-P07-001, B8-P07-009 | Measured-move retrace, volume and post-pattern statistics | KNOWLEDGE ONLY | Background for B8-R46/R47 | Never as priors | Conditional on completed moves |
| B8-P07-011, B8-P07-012, B8-P07-013, B8-P07-014, B8-P07-015, B8-P07-016, B8-P07-017, B8-P07-018, B8-P07-020, B8-P07-021 | Pennant statistics, sample, checklist | KNOWLEDGE ONLY | Replication table for B8-R28 | Log all converging patterns after a pole | Reversals excluded |
| B8-P07-023, B8-P07-028, B8-P07-029, B8-P07-030, B8-P07-031, B8-P07-032, B8-P07-033, B8-P07-034, B8-P07-038, B8-P07-039, B8-P07-042, B8-P07-043, B8-P07-044, B8-P07-045, B8-P07-046, B8-P07-047, B8-P07-049, B8-P07-050 | Pipe statistics, spike measurements, rise-retrace symmetry anecdote, checklists | KNOWLEDGE ONLY | Replication tables for B8-R31 | Symmetry idea could become a leg-ratio parameter later | Data-limited on 1w |
| B8-P07-051, B8-P07-055, B8-P07-056, B8-P07-057, B8-P07-058, B8-P07-059, B8-P07-060, B8-P07-067, B8-P07-068, B8-P07-069, B8-P07-071, B8-P07-073, B8-P07-074, B8-P07-075, B8-P07-076, B8-P07-077, B8-P07-078, B8-P07-083 | Rectangle statistics, seller-versus-buyer story, checklists | KNOWLEDGE ONLY | Replication tables for B8-R32 | Boundary exhaustion may be logged from order flow (T036) | Comparison prior only |
| B8-P07-084, B8-P07-085, B8-P07-088, B8-P07-089, B8-P07-090, B8-P07-091, B8-P07-092, B8-P07-093, B8-P07-095, B8-P07-096 | Rounding bottom and top statistics, dynamics, psychology, checklists | KNOWLEDGE ONLY | Replication tables for B8-R38/R39 | Comparison prior only | Dome share reported two ways |

#### Part 08: pp.608-697, 62 items

ch.40 rounding tops; ch.41-44 scallops (four types); ch.45 three falling peaks.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P08-52 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P08-60 | Volume trend by regression, volume shape, breakout volume, height and width, yearly position | ADOPT | Phase 10 context features B8-R05 | Context only; a filter only after OOS with the same sign in both regimes | Height% is a volatility proxy; YearPos overlaps 52-week-high momentum; Binance-only volume |
| B8P08-18, B8P08-54, B8P08-56 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8P08-34, B8P08-59 | Structure context: extended pattern lines, shortening series, accelerating trendlines | ADOPT | Phase 10 context features B8-R54 (labelled ESTIMATE) | Logged context for the brains; any gating or exit use is a Lab trial | No book statistics; never raises size |
| B8P08-62 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P08-17 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8P08-09, B8P08-35, B8P08-49, B8P08-55 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8P08-01, B8P08-05, B8P08-07 | Rounding top | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R39 | Stage 1; bear pre-breakout short as a trial | Down targets hit 15-24% |
| B8P08-20, B8P08-23, B8P08-25 | Ascending-and-inverted scallop | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R41 | Bull regime, BTC-beta-adjusted | Author's own pattern; S&P +18% inflates the result |
| B8P08-37, B8P08-41 | Descending-and-inverted scallop | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, bear regime, B8-R43 | Short on close below the end low | End points chosen with hindsight |
| B8P08-44, B8P08-48, B8P08-50 | Three falling peaks | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R44 | Bear shorts; must beat momentum | Much of the fall happens before entry |
| B8P08-12, B8P08-16 | Ascending scallop rules and tactics | KNOWLEDGE ONLY | Context only (B8-R40, series feature in R54) | No trades | Poor ranks; bull-down break-even failure 27% |
| B8P08-26, B8P08-31 | Descending scallop rules and tactics | KNOWLEDGE ONLY | Context only (B8-R42; bowl low in the R54 registry) | No trades | Poor ranks; noisy oddities |
| B8P08-57 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8P08-61 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8P08-32 | Targets just ahead of round numbers; stop placement near round numbers | ALREADY PLANNED | T031 / B4-R10 round-number grid (Phase 5) | Take-profits just in front; no resting stop inside the band beyond a grid level | Do not copy the book's 'stop just below the round number' (Osler 2003 stop clusters) |
| B8P08-53 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8P08-58 | Gap closing, island and gap-size statistics; gap-based samples | KNOWLEDGE ONLY | Background only (see B8-R48) | Never a crypto prior | Overnight-session concepts |
| B8P08-02, B8P08-03, B8P08-04, B8P08-06, B8P08-08, B8P08-10, B8P08-11 | Rounding bottom and top statistics, dynamics, psychology, checklists | KNOWLEDGE ONLY | Replication tables for B8-R38/R39 | Comparison prior only | Dome share reported two ways |
| B8P08-13, B8P08-14, B8P08-15, B8P08-19, B8P08-21, B8P08-22, B8P08-24, B8P08-27, B8P08-28, B8P08-29, B8P08-30, B8P08-33, B8P08-36, B8P08-38, B8P08-39, B8P08-40, B8P08-42, B8P08-43 | Scallop statistics, samples, checklists; stop-running remark | KNOWLEDGE ONLY | Replication tables for B8-R40-R43 | Stops are never placed on obvious levels (T031) | Author's own patterns |
| B8P08-45, B8P08-46, B8P08-47, B8P08-51 | 3FP and 3RV statistics, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R44/R45 | Comparison prior only | Width text-table contradiction |

#### Part 09: pp.698-787, 78 items

ch.46 three rising valleys; ch.47-49 triangles; ch.50 triple bottoms; start of ch.51 triple tops.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P09-14 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8-P09-73 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8-P09-72 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8-P09-74, B8-P09-75 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P09-35, B8-P09-46, B8-P09-66 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8-P09-23, B8-P09-71 | Throwbacks and pullbacks hurt; nearby opposing support or resistance causes failures | STRATEGY-LAB CANDIDATE | Phase 10 NearOpp feature and Phase 15 re-entry trial B8-R08 | Test distance-to-opposing-level as a predictor; re-enter only on resumption | Splitting by 'had a throwback' conditions on the future; depth beats chart-inferred levels |
| B8-P09-50, B8-P09-57, B8-P09-58 | Triple bottom rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R23 | Pool with double bottoms as 'multiple bottoms' | Author deleted wide weekly patterns (selection bias) |
| B8-P09-61, B8-P09-65 | Triple top rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R24 | Bear shorts gated by feasibility | Measure rule hits 40/51% |
| B8-P09-13, B8-P09-21, B8-P09-22 | Ascending triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R33 | Bull up and bear down; Apex% feature | 30% break down; Table 47.8's 43% is stale |
| B8-P09-27, B8-P09-34 | Descending triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, B8-R34 | Priority cell: bull-regime up breakout | Down breakout while BTC rises is a red flag |
| B8-P09-38, B8-P09-45, B8-P09-47 | Symmetrical triangle | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R35 | Bear-up cell and busts only | Search not exhaustive; snapshot vs table conflict |
| B8-P09-01, B8-P09-08, B8-P09-09, B8-P09-10 | Three rising valleys | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R45 | Bull regime with early-entry variants | Fewer than 100 stocks, 1999-2003 |
| B8-P09-69 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8-P09-67, B8-P09-77 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8-P09-00, B8-P09-68, B8-P09-70, B8-P09-76 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8-P09-02, B8-P09-03, B8-P09-04, B8-P09-05, B8-P09-06, B8-P09-07, B8-P09-11, B8-P09-12 | 3FP and 3RV statistics, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R44/R45 | Comparison prior only | Width text-table contradiction |
| B8-P09-15, B8-P09-16, B8-P09-17, B8-P09-18, B8-P09-19, B8-P09-20, B8-P09-24, B8-P09-25, B8-P09-26, B8-P09-28, B8-P09-29, B8-P09-30, B8-P09-31, B8-P09-32, B8-P09-33, B8-P09-36, B8-P09-37, B8-P09-39, B8-P09-40, B8-P09-41, B8-P09-42, B8-P09-43, B8-P09-44, B8-P09-48, B8-P09-49 | Triangle statistics (ascending, descending, symmetrical), stories, samples, checklists | KNOWLEDGE ONLY | Replication tables for B8-R33-R35 | Comparison prior only | Throwback splits are hindsight |
| B8-P09-51, B8-P09-52, B8-P09-53, B8-P09-54, B8-P09-55, B8-P09-56, B8-P09-59, B8-P09-60, B8-P09-62, B8-P09-63, B8-P09-64 | Triple bottom and top statistics, fear-driven exit sample, checklists | KNOWLEDGE ONLY | Replication tables for B8-R23/R24 | Comparison prior only | Bull and bear samples selected differently |

#### Part 10: pp.788-877, 80 items

end of ch.51; ch.52-53 wedges; Part Two intro; ch.54-55 dead-cat bounces; ch.56-57 earnings surprises.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8P10-39 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8P10-79 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8P10-23 | Fix the holding horizon at entry; never turn a loser into a long-term holding | ADOPT | Phase 9-10 plan schema and Phase 5 amendment guard | Refuse amendments that extend the horizon or time stop, or loosen invalidation, on open positions | None; downward-only |
| B8P10-80 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8P10-21 | Busted patterns: a breakout under 5% that reverses through the far side | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R07 (with T029) | Pooled across patterns; enter on the opposite-boundary close | Book busted cells are mostly n < 30 and measured to a hindsight extreme |
| B8P10-62, B8P10-63 | Post-decline buy confluence; exit a long that lags a strong market; flag-pole and 1-2-3 tools | STRATEGY-LAB CANDIDATE | Phase 15 trials; relative strength vs BTC as a Phase 10 feature | Define each signal from confirmed pivots; test the combination | Anecdotes; Fibonacci and round-number claims stay context |
| B8P10-06, B8P10-07 | Triple top rules and tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R24 | Bear shorts gated by feasibility | Measure rule hits 40/51% |
| B8P10-10, B8P10-15, B8P10-19, B8P10-20 | Falling wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R36 | Bull up; dip-reversal variant | 27% close below the lower line first |
| B8P10-26, B8P10-35, B8P10-37 | Rising wedge | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R37 | Stage 1; bear-down only | Worst ranks in the book |
| B8P10-66, B8P10-70, B8P10-71, B8P10-74, B8P10-76 | Event-day patterns (earnings, FDA, sales, ratings) as a price-only shock-bar proxy | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R49; risk window = T008 (already planned) | Baseline = random shock bars | No crypto event analogue; book event patterns fail its own 20% limit |
| B8P10-42, B8P10-48, B8P10-49, B8P10-50 | Dead-cat bounce: definition, cooling-off, bounce and post-bounce trades | STRATEGY-LAB CANDIDATE | Phase 15 Tier B (filter) / C (trades), B8-R51 | Cooling-off only after idiosyncratic shocks | Market-wide crypto crashes rebounded; cluster crash days |
| B8P10-55, B8P10-60, B8P10-61 | Inverted dead-cat bounce profiles; take profit after a jump | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R52 | Replicate profiles; day-2 exit as an exit trial | 5% daily jumps are routine in crypto; VOL variant |
| B8P10-78 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8P10-52 | Breakout definition and timeframe change the statistics; bar-by-bar replay; paper first | ALREADY PLANNED | Phases 12-16 Lab pipeline (trial counting, walk-forward) | Cite when counting definition variants as trials | None new |
| B8P10-64, B8P10-77 | Trading journal; no entries that span a scheduled event | ALREADY PLANNED | M§47 journal; T008 m_event | Input to the T008 event-window study | Validate window length on crypto |
| B8P10-01 | Page maps, sample universes, psychology notes, crowd remark, bear-faster observation, merge notes | KNOWLEDGE ONLY | BATCH-8 notes; brain cards | Bear declines faster supports shorter short time exits | Background only |
| B8P10-02, B8P10-03, B8P10-04, B8P10-05, B8P10-08, B8P10-09 | Triple bottom and top statistics, fear-driven exit sample, checklists | KNOWLEDGE ONLY | Replication tables for B8-R23/R24 | Comparison prior only | Bull and bear samples selected differently |
| B8P10-11, B8P10-12, B8P10-13, B8P10-14, B8P10-16, B8P10-17, B8P10-18, B8P10-22, B8P10-24, B8P10-25, B8P10-27, B8P10-28, B8P10-29, B8P10-30, B8P10-31, B8P10-32, B8P10-33, B8P10-34, B8P10-36, B8P10-38, B8P10-40 | Wedge statistics, failure causes, samples, 'hard to see' admission, checklists | KNOWLEDGE ONLY | Replication tables for B8-R36/R37 | Macro-shock failures support T008 | Obvious examples only |
| B8P10-41, B8P10-43, B8P10-44, B8P10-45, B8P10-46, B8P10-47, B8P10-51, B8P10-53, B8P10-54, B8P10-56, B8P10-57, B8P10-58, B8P10-59, B8P10-65 | Event definitions, dead-cat statistics, inverted dead-cat profiles, contagion, 'peaking' | KNOWLEDGE ONLY | Replication for B8-R51/R52; brain cards | Contagion supports the cluster cap | Company-specific events |
| B8P10-67, B8P10-68, B8P10-69, B8P10-72, B8P10-73, B8P10-75 | Earnings-surprise and FDA statistics, persistence, sell-the-news, author's own filter vs tables | KNOWLEDGE ONLY | Brain cards; background for B8-R49/R50 | Test both yearly-position conditions | No crypto analogue |

#### Part 11: pp.878-967, 77 items

end of ch.57; ch.58 FDA; ch.59 earnings flag; ch.60-61 same-store sales; ch.62-63 analyst ratings; start of Statistics Summary.

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P11-09 | Pivot definition, trend start, causal pivot and line fitting | ADOPT | Phase 10 primitives B8-R01/R02 (merge with B4-R01, WYK-F01, W5-P01) | Confirmed fractal or ATR-zigzag pivots; ATR-scaled tolerances; trial grid | All tolerances are ours; report the confirmation lag next to every result |
| B8-P11-02 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8-P11-39 | Check a target against the failure table and costs; measure rules rarely reach 80% | ADOPT | Phase 9-10 plan validation B8-R06 (feasibility gate, skip-not-resize) | Reject plans with P(target before stop and time exit) < 0.5 or expected R <= 0 after costs | Compute P_hit from training-fold paths, never from the book's ladder |
| B8-P11-33 | Structure context: extended pattern lines, shortening series, accelerating trendlines | ADOPT | Phase 10 context features B8-R54 (labelled ESTIMATE) | Logged context for the brains; any gating or exit use is a Lab trial | No book statistics; never raises size |
| B8-P11-77 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P11-60 | Measured move down: rules, tactics, counter-trend block | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R47 | Bear shorts; block tested as a downward-only filter | Selection on completion |
| B8-P11-01, B8-P11-08, B8-P11-15, B8-P11-31, B8-P11-32, B8-P11-40, B8-P11-43, B8-P11-44, B8-P11-45, B8-P11-49, B8-P11-52, B8-P11-53, B8-P11-58, B8-P11-62, B8-P11-63, B8-P11-68, B8-P11-70 | Event-day patterns (earnings, FDA, sales, ratings) as a price-only shock-bar proxy | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, B8-R49; risk window = T008 (already planned) | Baseline = random shock bars | No crypto event analogue; book event patterns fail its own 20% limit |
| B8-P11-19, B8-P11-20, B8-P11-27, B8-P11-28 | Earnings flag rules, failures, measure rule, tactics | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R50 | Must beat plain flags without the shock | Text and table disagree on timing |
| B8-P11-16 | Trading the 'change after trend ends' / buying at the ultimate low | REJECT | Not used | Only a causal trend-change detector (T112/T115, 1-2-3) can be tested | Needs a later 20% reversal: hindsight |
| B8-P11-76 | Always use stops; exits in code; no hoping; paper first; NO_TRADE when in doubt | ALREADY PLANNED | M§24 exchange stops, T006, M§55, PAPER (M§37) | Supporting cards for the brains | None new |
| B8-P11-41 | Greed or hesitation at the target | ALREADY PLANNED | Phase 5 resting target and stop orders | Exit changes may only tighten | None new |
| B8-P11-59 | Boredom trading, needing the trade to pay, wide stop means smaller size, accidental orders | ALREADY PLANNED | Phase 4 invariants (RK-54/55, M§26, M§44) | Illustrative cards | None new |
| B8-P11-50 | Breakout definition and timeframe change the statistics; bar-by-bar replay; paper first | ALREADY PLANNED | Phases 12-16 Lab pipeline (trial counting, walk-forward) | Cite when counting definition variants as trials | None new |
| B8-P11-03, B8-P11-04, B8-P11-05, B8-P11-06, B8-P11-07, B8-P11-10, B8-P11-11, B8-P11-12, B8-P11-13, B8-P11-14, B8-P11-17 | Earnings-surprise and FDA statistics, persistence, sell-the-news, author's own filter vs tables | KNOWLEDGE ONLY | Brain cards; background for B8-R49/R50 | Test both yearly-position conditions | No crypto analogue |
| B8-P11-18, B8-P11-21, B8-P11-22, B8-P11-23, B8-P11-24, B8-P11-25, B8-P11-26, B8-P11-29, B8-P11-30 | Earnings-flag statistics, cost arithmetic, sample, checklist | KNOWLEDGE ONLY | Replication for B8-R50 | Comparison prior only | Text and table disagree on timing |
| B8-P11-34, B8-P11-35, B8-P11-36, B8-P11-37, B8-P11-38, B8-P11-42, B8-P11-46, B8-P11-47, B8-P11-48, B8-P11-51, B8-P11-54, B8-P11-55, B8-P11-56, B8-P11-57, B8-P11-61, B8-P11-64, B8-P11-65, B8-P11-66, B8-P11-67, B8-P11-69, B8-P11-71, B8-P11-72 | Same-store-sales and analyst upgrade/downgrade statistics, samples, checklists | KNOWLEDGE ONLY | Brain cards; background for B8-R49 | Sentiment shocks near extremes do not protect a position | No crypto analogue |
| B8-P11-73, B8-P11-74, B8-P11-75 | Statistics Summary rows, rank tables, rank method, data quirks | KNOWLEDGE ONLY | Section 6.11 replication targets; B8-R55 | Exclude flags, pennants, measured moves, gaps, dead-cat bounces, n=20 cell | Perfect-trade ranks |

#### Part 12: pp.968-1012, 40 items

end of Statistics Summary; Glossary and Methodology; Index of patterns; general Index (ends p.1012).

| Items | Content | Verdict | Where it fits | How to use it | Skeptic's warning |
|---|---|---|---|---|---|
| B8-P12-39 | How to retest the book's rules on Binance (controls list) | ADOPT | Phase 12 B8 harness (section 6.0) | Build once before any pattern test; comparators T162, B4-R32 momentum, price/MA ratio | ref_sig 0.02 is our assumption; every variant counts in the trial ledger |
| B8-P12-23, B8-P12-24 | Pivot definition, trend start, causal pivot and line fitting | ADOPT | Phase 10 primitives B8-R01/R02 (merge with B4-R01, WYK-F01, W5-P01) | Confirmed fractal or ATR-zigzag pivots; ATR-scaled tolerances; trial grid | All tolerances are ours; report the confirmation lag next to every result |
| B8-P12-21, B8-P12-22 | Breakout = first close beyond the boundary; wait for confirmation; premature breakouts count | ADOPT | Phase 10 trigger convention B8-R03 (merges with B4-R02) | Closed bars only, entry next open; log every candidate incl. expired and adverse | Stop-entry variant fires on intrabar pierces and is a separate trial |
| B8-P12-15, B8-P12-17, B8-P12-18, B8-P12-19, B8-P12-25, B8-P12-31 | The book's measurement vocabulary (ultimate high, ARD, failure ladder, busted, throwback, medians) | ADOPT | Phase 12 replication table B8-R04 (offline labels) | Book cell next to Binance cell, with N, under-30 flag and capture ratio | These labels need future bars; any use as a feature is leakage |
| B8-P12-27, B8-P12-28, B8-P12-29 | Volume trend by regression, volume shape, breakout volume, height and width, yearly position | ADOPT | Phase 10 context features B8-R05 | Context only; a filter only after OOS with the same sign in both regimes | Height% is a volatility proxy; YearPos overlaps 52-week-high momentum; Binance-only volume |
| B8-P12-14 | Patterns ranked well in both regimes (testing order) | ADOPT | Phase 15 queue B8-R55 (evidence-weighted) | Orders the Lab work only | The book's rank ignores costs and drawdown and never overrides a Lab result |
| B8-P12-38 | Skeptic notes: what limits the statistics and what a crypto retest must control | ADOPT | Phase 12/15 acceptance checklist B8-R56 | Tick every control with evidence before promotion | No book number may become an expected return or a default |
| B8-P12-26 | Partial rise / partial decline as an early direction signal | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, B8-R09 | Only pairs with book accuracy >= 74%; count every armed shape in the denominator | The book's accuracy is outcome-defined (misses relabelled 'internal partials') |
| B8-P12-34, B8-P12-35 | Bar reversals (key, pivot-point, hook, inside/outside, spike, wide-range) | KNOWLEDGE ONLY | Phase 10 bar features; merge with BATCH-3 candle definitions (MI-F15) | Features and exit inputs only | No statistics in the book; candle tests negative after costs |
| B8-P12-30 | Gaps, gap types, island reversals, long islands, breakout-gap splits | REJECT | Not ported; true kline gaps are data events (M§55) | Any displacement-bar analogue is a new hypothesis | Island price used the next day's best intraday price (p.471) |
| B8-P12-13 | Trade with the market regime; bull/bear labels are hindsight S&P dates | ALREADY PLANNED | T016 regime engine, T007 veto; regime split mandatory in every B8 test | Causal regime labels; report BTC return over the hold | Up-move averages include market drift |
| B8-P12-02, B8-P12-03, B8-P12-04, B8-P12-05, B8-P12-06, B8-P12-07, B8-P12-08, B8-P12-09, B8-P12-10, B8-P12-11, B8-P12-12, B8-P12-20, B8-P12-40 | Statistics Summary rows, rank tables, rank method, data quirks | KNOWLEDGE ONLY | Section 6.11 replication targets; B8-R55 | Exclude flags, pennants, measured moves, gaps, dead-cat bounces, n=20 cell | Perfect-trade ranks |
| B8-P12-01, B8-P12-16, B8-P12-32, B8-P12-33, B8-P12-36, B8-P12-37 | Completeness, universe, glossary terms, chapter map, index pointers | KNOWLEDGE ONLY | BATCH-8 notes | Coverage checks | None |

---

## 6. The exact rule set for the Strategy Lab

Everything here is pre-registered. Each rule has one primary specification (the stated default); every bracketed alternative is a counted arm in the shared pattern ledger (BATCH-3 T165 = BATCH-4 TB4-a, section 6.12). Nothing here may trade before LAB_to_PAPER and PAPER.

### 6.0 Shared frame (B8-R00, ADOPT)

- **Notation.** Bar t has O, H, L, C, V from closed Binance klines aggregated from 1m. ATR = Wilder ATR(14) of the test timeframe at the referenced bar. sig = stdev of daily log returns over the 60 daily bars ending at the referenced bar. ref_sig = 0.02 (our assumed typical daily stdev of the book's 1991-2004 large caps; to be checked). Hgt = max H − min L inside the pattern. W = width in bars. bo = breakout price. b = stop buffer (B8-R06).
- **Timeframes.** 1d primary (closest to the book's daily bars); 4h secondary; 1h only as a cost-stress variant; 1w only where the book used weekly bars (horns, pipes, large rounding bottoms and cups).
- **Units.** Every percentage threshold from the book runs twice: **RAW** (as printed) and **VOL** (book number × sig / ref_sig). That covers the 5% break-even, 10% rise between double bottoms, 20% trend-end reversal, 30% cup prior rise, 90% HTF rise, 15% dead-cat drop and 5-20% one-day jumps. Every dollar offset ($0.10-0.15 stops, $0.15 touch tolerance, $1 horn stop, $1-2 lead-in, island gap sizes) becomes an ATR or tick buffer. Day counts: 1 calendar day = 1 daily bar on the 24/7 market (primary) and a 5/7 bar-count variant; on 4h/1h/1w the numbers are used as bar counts, each timeframe a separate trial.
- **Universe, fills, costs, sizing, gate.** Exactly BATCH-1 section 7.0: point-in-time USD-M perpetuals; COIN-M with the inverse PnL formula; quarterlies via continuousKlines with the 48 h delivery cutoff; listing warm-up excluded; TradFi perpetuals INSUFFICIENT DATA; SURVIVORSHIP_RISK flag until delisted symbols are covered. Decision at the close of t; fill at the open of t+1 plus 100-500 ms latency and stressed slippage; stops fill at the worse of trigger and next price, and a stop beats a target inside the same bar; taker commission on both legs; funding at every funding timestamp; sizing only through the Phase 4 chain; results in R. Gate LR 8.3: at least 200 pooled trades, 365 days, three regimes, OOS expectancy lower bound ≥ 0 under stressed costs, deflated Sharpe ≥ 0.95, PBO ≤ 0.20, baseline p ≤ 0.05, zero leakage flags, no LIQUIDATION_PATH in the crash replays of 2020-03-12, 2021-05-19 and 2025-10-10.
- **Comparators for every pattern trade** (same symbols, timeframe, side, stop, target and time exits): (a) T162 Donchian breakout; (b) B4-R32 time-series momentum (sign of the 20- and 60-bar return); (c) a price-to-moving-average ratio rule (the rule that predicted daily BTC returns out of sample in Detzel et al. 2021); (d) matched random entries (side, frequency, holding time); (e) cash and buy-and-hold at matched volatility. A pattern counts only if it beats (a)-(d).
- **Inference.** Date-clustered bootstrap: one market-wide day is one observation, because many of the ~823 pairs break out together on BTC-driven days (TRIAGE T093 measured an effective N of 1.18 for four crypto longs). Report BTC-beta-adjusted returns.
- **Trial ledger and budget.** Each combination of pattern × direction × timeframe × RAW/VOL × grid point is one trial in the shared ledger for deflated Sharpe and PBO. Stage 1 (descriptive replication) runs widely; Stage 2 (tradable backtest) starts with pooled Tier A families and at most about 20 trials each.
- **Status.** Every B8 detector is a Phase 10 feature: context for the brains, a reason for NO_TRADE, or a code-evaluable trigger inside a conditional plan. Every entry carries an exchange-side stop. No averaging down (M§26). NO_TRADE on data gaps (M§55).
- **Acceptance of the harness:** golden tests on hand-labelled synthetic OHLCV for every detector (positive and negative cases); a future-perturbation leakage test (changing any bar after t must not change any detection, line, feature or stop stamped at or before t); pre-registration of every variant before any result is viewed.

### 6.1 Primitives (ADOPT)

**B8-R01 pivots** (p.989).
- Method A (default), fractal: bar i is a pivot high PH if H[i] > max(H[i−k..i−1]) and H[i] ≥ max(H[i+1..i+k]); pivot low PL mirrors with L. Usable only at the close of bar i+k (t_conf = i+k). k = 3 on 1d (one 24/7 week); grid {2, 3, 5, 8}; k = 1 inside small consolidations (flags, pennants, horns, pipes).
- Method B (robustness), ATR zigzag: a PL is confirmed at the first close ≥ running low + z × ATR since the last PH; PH mirrors; z ∈ {1.5, 2, 3}, default 2.
- Keep only alternating pivots (higher of two consecutive PH, lower of two consecutive PL). Pattern pivots need prominence ≥ p_min × ATR (p_min ∈ {0.5, 1, 1.5}, default 1).
- A line, level or ratio used for a decision at bar t uses only pivots with t_conf ≤ t − 1. If a pattern's last pivot is confirmed after price already crossed the boundary, the breakout is the first close beyond the boundary at or after that t_conf. Pivots are never revised. Report the lag; flag PIVOT_FRAGILE when a result flips sign between methods.

**B8-R02 lines and tolerances** (pp.715, 751, 989, 991).
- Trendline: OLS on (bar index, pivot price); two pivots give the line through them; line(t) projected forward.
- Touch: pivot within 0.25 × ATR of its line (grid {0.1, 0.25, 0.5}).
- Horizontal: |slope| × W ≤ 0.2 × Hgt (grid {0.1, 0.2, 0.3}). Rising if slope ≥ +0.02 ATR/bar, falling if ≤ −0.02 ATR/bar (grid 0.01-0.05).
- Equal prices: |P1 − P2| / P1 ≤ eq_tol, defaults per pattern from the book's medians and limits; VOL variant max(eq_tol, 0.5 × ATR / price).
- Parallel: |slope_u − slope_l| ≤ 0.15 ATR/bar or ≤ 25% of the pole slope. Converging: the lines meet at an apex later than the last pivot.
- White space (triangles, rectangles, wedges): at least 4 alternating touches (wedges at least 5, as 3 + 2) and no gap between consecutive touches longer than 0.4 × W.
- Prior trend: trend_N = C[t0 − 5] / C[t0 − 5 − N] − 1 (the 5-bar skip ignores overshoots, p.989); UP if ≥ +sig × √N, DOWN if ≤ −sig × √N, else FLAT; short-term N = 20, intermediate N = 60.
- Trend start (cup prior rise, HTF pole, measured-move legs): walk back from t0 to the first close at least 20% (RAW, or VOL) against the running extreme (p.991). Uses only bars before t0.
- Flag TOLERANCE_FRAGILE when results move more than 50% between neighbouring grid points.

**B8-R03 breakout** (pp.185, 985-990).
- Breakout bar = the FIRST bar whose close is strictly beyond the boundary value for that bar. Intrabar pierces never count. Premature breakouts count; a later return inside labels the event PREMATURE or BUSTED, never deletes it.
- Breakout price for replication = the boundary value at t; tradable entry = open of t+1. Variant ENTRY_STOP: resting stop-entry at the boundary once the pattern is valid (re-placed each bar for sloped lines), filled at the worse of trigger and next price.
- Expiry: E bars after the last used pivot (default max(10, W); each pattern names its own E); triangles and wedges expire at the apex. Cancel on the pattern's invalidation level.
- Bilateral patterns (broadening, diamonds, rectangles, triangles, wedges, scallops, rounding tops) never pre-commit a side; the breakout sets it. Exceptions only through B8-R09.
- Scanning at every bar close from confirmed pivots within each rule's maximum width; overlapping same-type candidates: keep the one with the most touches, then the smallest mean touch residual in ATR; different types go to B8-R57. One position per symbol.
- Robustness: daily bars cut at UTC 00:00 and shifted to 12:00.

**B8-R04 outcome labels** (offline only; pp.982-992). Ultimate high/low by the 20% rule (RAW and VOL; CENSORED if the data end first; flags and pennants to the first confirmed opposite pivot). ARD from the book base (breakout-bar low for longs, high for shorts) and from the tradable base (next open). MFE; break-even failure at 5% RAW and at the cost-based break-even; the failure ladder at 5-75%; BUSTED (MFE < 5% then a close beyond the opposite boundary); THROWBACK/PULLBACK (first ≥ 0.5 ATR away from bo, then back within 0.1 ATR of bo, within 30 bars); days to the ultimate in 7-bar bins; change after the trend ends (reported, no weight); measure-rule hit. Splits exactly as the book's tables, with training-fold medians. Every cell carries N and the under-30 flag. Output: one replication table per pattern, direction and regime beside the book's printed cells (section 6.11), plus the capture ratio.

**B8-R05 context features** (computed from data up to the breakout bar).
- YearPos = (C_bo − min L[t−365..t−1]) / (max H[t−365..t−1] − min L[t−365..t−1]), in thirds; SHORT_HISTORY if fewer than 365 daily bars (never imputed). Add a momentum control (20/60-bar return) when testing it.
- Height% and Height_ATR = Hgt / ATR (primary); TALL if above the training-fold median; NARROW if W ≤ the training median.
- VolTrend = sign of the OLS slope of V on bar index from pattern start to pattern end. VolShape: thirds with mean volumes m1, m2, m3; U if m1 and m3 ≥ 1.1 × m2; DOME if m2 ≥ 1.1 × max(m1, m3); else NEITHER. BO_Vol HEAVY if V_bo > mean(V[t−30..t−1]). ExtremeVol = mean V over the pivot bar ± 2 (usable once +2 has closed). Taker-buy share.
- Regime: T016 RegimeState at the breakout bar; replication proxy BULL if BTCUSDT 1d close[t−1] > SMA200[t−1]. WITH-TREND = up breakout in BULL or down breakout in BEAR. BTC return over the hold is logged.
- NearOpp = distance from bo to the nearest confirmed opposing pivot within 365 bars, in % and ATR; NEAR if < 5% or < 2 ATR.
- Apex% = (t_bo − t_start) / (t_apex − t_start). Peer breakout rate in the same underlyingSubType basket over 20 bars, net of BTC.
- A feature becomes a filter only out of sample, with a multiple-testing correction, and only if its effect has the same sign in both regimes and in every walk-forward fold (the book discounts regime-flipping effects itself, p.694).

**B8-R06 exit and risk template.**
- Initial stop beyond the structural level each pattern names, buffer b = b_k × ATR (b_k ∈ {0.25, 0.5, 1.0}, default 0.5). Volatility floor variant: distance ≥ 1.5 × mean(H − L) of the prior 30 bars (pp.112-113, 305-306). Exchange-side STOP_MARKET on mark price; never widened. If the stop needs more risk than the user's max risk per trade, the trade is SKIPPED, never resized up (pp.448, 546).
- Targets: T_full = the measure rule; T_half = half height; T_mfe = q-quantile of training-fold MFE (q ∈ {0.4, 0.5, 0.6}). Take-profit limits just in front of round numbers per the planned grid (T031, B4-R10).
- Feasibility gate: P_hit = training-fold probability, for the same pattern, direction and regime, that the target is touched before the stop and before the time exit, net of round-trip fees, stressed slippage and expected funding. Reject the plan if P_hit < 0.5 or expected R ≤ 0. Cells with N < 30 use the pooled estimate or refuse the plan.
- Time exit T_time bars after the breakout: default 35 (grid {14, 21, 35, 49, 70}); flags, pennants and event proxies default 14; shorter grids tested for bear-regime shorts.
- Trailing: after each new extreme in the trade direction, tighten to just beyond the most recent confirmed opposite pivot ± b; engine-side, tighten-only (T006).
- Invalidation exit: a close back beyond the opposite pattern boundary, or beyond the head or handle low where a rule names it.
- Forbidden (M§26): adding to a losing position, including the book's doubling at a retest (p.548), adding as price falls (pp.7-8) and adding before confirmation (p.26).

### 6.2 Cross-pattern rules (STRATEGY-LAB CANDIDATE)

**B8-R07 busted pattern** (Tier B, pooled). A pattern broke out in direction d at t_bo; within 30 bars its MFE in d stays below 5% RAW or 2 ATR VOL; then a bar closes beyond the opposite boundary. Enter −d at the next open. Stop beyond the failed move's extreme + 0.5 ATR. Target = the pattern's measure rule from the opposite boundary. Time exit 35 bars. Cancel if the opposite close comes more than 30 bars after t_bo; exit on a close back inside the pattern. No long bust during a dead-cat cooling-off period (R51). Comparators: plain reversal at the opposite boundary without the MFE condition, T029, matched random.

**B8-R08 throwback feature and re-entry** (Tier B). (a) NearOpp as a predictor of throwback and lower MFE, out of sample. (b) Re-entry: after a breakout that was not entered (or was exited at target), price first moves ≥ 0.5 ATR away from bo, then returns within 0.1 ATR of bo within 30 bars; enter only when price resumes (long: a close above the high of the bar that made the retest low; short mirrors), never during the retrace. Stop beyond the retest extreme + 0.5 ATR. Target = the original measure rule. Cancel on a close back inside the pattern (then it may be a bust, R07). Compare with order-book depth levels (T005, T066) as the level source.

**B8-R09 partial rise / partial decline** (Tier B). Applies to broadening patterns (R10-R15) and rectangles (R32) once valid (≥ 2 touches per line). Partial decline: after an upper-line touch, price declines and forms a confirmed PL lying at least φ × Hgt above the lower line at that bar (φ default 0.25, grid {0.15, 0.25, 0.35}), then turns up. Trigger (long): close > midpoint of that PL and the upper-line value (p.41); alternative = the normal breakout close. Stop = PL − 0.5 ATR. Partial rise mirrors for shorts. Exit if price touches the far line and reverses (p.591). Tested only for pairs with book accuracy ≥ 74%: ascending-broadening-wedge partial rise, descending-broadening-wedge partial decline, broadening top, RAAB, rectangle-top partial decline, rectangle-bottom partials. Precision is measured over every armed shape, including those later relabelled 'internal partials'.

### 6.3 Pattern rules (STRATEGY-LAB CANDIDATE unless marked)

Every rule uses R01-R06. "Stop" means the structural level plus b = 0.5 ATR by default.

**B8-R10 broadening bottom** (Tier C; pp.11-27). At least 2 confirmed PH on a rising line and at least 2 PL on a falling line (need not alternate), every used pivot within the touch band; PH_last > PH_first, PL_last < PL_first; short-term trend (N = 20) DOWN at t0; width 15-120 bars. Breakout: close > max H (up) or close < min L (down); E = 60. Target max H + Hgt or min L − Hgt (variant: from the most recent PH/PL). Stop below the last PL (long) or above the last PH (short). Five-point reversal (3 PH + 2 PL alternating) is a sub-label. Narrowing swings before the breakout relabel the pattern as a possible diamond. Intraformation variant (lowest priority): after a line touch, enter on a close ≥ 0.25 Hgt away; exit at the opposite line.

**B8-R11 broadening top** (Tier C; pp.63-80). Same geometry; intermediate trend (N = 60) UP at t0. Breakout: close > the highest peak or < the lowest low; E = 60; time exit mandatory (sideways drift for months is common, Fig 4.4). Target ± Hgt; stop beyond the last opposite pivot.

**B8-R12 right-angled ascending broadening** (Tier C; pp.28-44). Horizontal base through ≥ 2 distinct PL (or lows within max(0.5 ATR, 1%)); upper line through ≥ 2 PH with slope ≥ +s_min; width 30-180. Down: close < base; up: close > max H; E = 60. Never pre-short the base. Targets T_full (base − Hgt / max H + Hgt) and T_half. Short stop above the nearest PH inside the pattern; long stop below the base. Pullback to the base is a second short only via R08. Void if a PL forms below the base before the breakout.

**B8-R13 right-angled descending broadening** (Tier C; pp.45-62). Flat top through ≥ 2 distinct PH; falling lower line through ≥ 2 PL; width 30-180. Up: close > top line; down: close < lower line(t) (variant: < min L). A one-day push above the top that closes back inside is not a breakout. Target ± (top − min L). Reward/risk to target ≥ 2.

**B8-R14 ascending broadening wedge** (Tier C; pp.81-97). Both lines rise and widen (slope_u > slope_l ≥ +s_min); ≥ 3 touches per line; width 30-150. Down: close < lower line(t); up: close > upper line(t); E = 30. No redrawing after a false break. Down target = min L in the pattern; up target = bo + Hgt. Partial-rise short via R09 (move the stop to break-even at the lower line; exit if price turns up there).

**B8-R15 descending broadening wedge** (Tier B; pp.98-114). Both lines fall and widen (slope_l < slope_u ≤ −s_min); ≥ 2 touches per line; width 25-120; E = 30. Up target = max H; down target = nearest confirmed PL support (the measure rule hits only 32-36%). Partial-decline early long via R09. Report as DEFINITION_FRAGILE unless stable across the tolerance grid.

**B8-R16 bump-and-run reversal bottom** (Tier B; pp.115-131). Lead-in line: OLS through ≥ 2 confirmed PH with slope ≤ −0.03 ATR/bar over ≥ 30 bars (replaces 30-45 degrees; horizontal lead-ins rejected). Lead-in height LH = max over the first quarter of (line(t) − L[t]). Bump depth BD = max(line(t) − L[t]) afterwards, BD ≥ 2 × LH (grid {1.5, 2, 2.5}); bump slope ≤ 2 × lead-in slope; a confirmed PL at the bump low, then ≥ 3 bars of rising lows. Breakout: close > line(t); E = 60 after the bump low. Dual bump (about 20%): wait. Several valid lead-in lines: require the close above the highest. Target = max H in the pattern (half off there). Stop below the most recent PL, trailed.

**B8-R17 bump-and-run reversal top** (Tier B; pp.132-148). Lead-in line through ≥ 2 PL, slope ≥ +0.03 ATR/bar and ≤ 0.5 × bump slope, ≥ 30 bars; LH = max over the first quarter of (H − line(t)), LH ≥ 1 ATR; bump height BH ≥ 2 × LH. Short on close < line(t); E = 40. Target bo − LH. Stop above the most recent PH. Sell lines for longs: line_k(t) = line(t) + k × LH; K = highest line closed above; exit the bar after a close below line_{K−1} (pointed bumps: below line_K). An H&S, double or triple top inside the bump takes precedence (R57).

**B8-R18 cup with handle** (Tier B; pp.149-163). Prior rise to the left lip ≥ 30% from the backward trend start (RAW/VOL); left lip = PH; right lip RL = next PH within lip_tol (default 5%, grid {3, 5, 8}%); cup 49-455 bars; cup low CL. U-shape: share of cup bars with L ≤ CL + 0.25 × (min lips − CL) ≥ 0.15 (grid {0.10, 0.15, 0.25}; variant: quadratic fit R² ≥ 0.6). Handle ≥ 5 bars, handle low HL ≥ CL + 0.5 × (RL − CL), handle high ≤ RL; E = 90. Breakout: close > RL (variant: close above a falling handle trendline). Targets T_half = RL + 0.5 × (RL − CL) (default) and T_full. Stop HL − b, trailed. Inner-cup and O'Neil (12-33% depth, 10-15% handle, breakout volume ≥ 1.5 × average) variants are separate trials. Log every exit direction.

**B8-R19 inverted cup with handle** (Tier B, bear regime only; pp.164-178). Rims LR and RR (confirmed PL) within rim_tol (default 5%, grid {3, 5, 6}%); cup top CT = max H between; handle high HH with RR < HH < CT; E = 120 after RR. Short on close < RR; never inside the handle. Targets: handle rule RR − (HH − RR), half cup, MFE (all trials: the rule was chosen after results). Stop HH + b. Check weekly support near RR first.

**B8-R20 diamonds** (Tier B; pp.179-212). Window 15-90 bars. Widening half: PHs rise to PHmax and PLs fall to PLmin, with at least one earlier PH below PHmax and one earlier PL above PLmin. Narrowing half: at least one lower PH after PHmax and one higher PL after PLmin. PHmax and PLmin in the middle 20-80% of the window. Right-side lines: upper through PHmax and later PH, lower through PLmin and later PL. Prior trend (N = 20) DOWN = bottom, UP = top. Breakout: close beyond a right-side line(t); E = 15. Targets bo ± (PHmax − PLmin) or the start of the run into the diamond. Stop beyond the last right-side opposite pivot. Reward/risk ≥ 2. Overlap with an H&S: the smaller target (R57). Cells with N ≥ 30 only.

**B8-R21 double bottoms** (Tier A; pp.213-274). B1, B2 confirmed PL; C = max H between them. B1 is the lowest low of the prior 60 bars; trend into B1 DOWN (or a measured-move correction). Rise (C − min B) / min B ≥ 10% (RAW/VOL). |B1 − B2| / B1 ≤ eq_tol (default 4%, grid {2, 4, 6}%; Murphy's 1.5% as an arm). Separation 10-120 bars (cap grid {60, 90, 120}). No close below min B × (1 − eq_tol) before the breakout. Breakout: close > C before any close < B2; E = 90. Adam/Eve classifier: n_i = bars within ±10 of the pivot with L ≤ L_i + 0.2 × (C − L_i), single lowest bar removed; ADAM if n_i ≤ 3, EVE if n_i ≥ 5, else AMBIGUOUS (pooled only). Target C + (C − min B) (or MFE). Stop min B − b. Flat-shelf early entry (a close above a congestion or nested inverse H&S at B2) is a separate trial. Pooled first; variants only if the pool passes.

**B8-R22 double tops** (Tier A; pp.275-334). Mirror: T1, T2 confirmed PH; V = min L between. T1 the highest high of the prior 60 bars with an uptrend into it. Valley depth ≥ 10% (grid {5, 10}%). |T1 − T2| / T1 ≤ 3% (grid; Murphy's 1.5% arm). Separation 10-120 bars. Short on close < V before any close > max T × (1 + eq_tol); E = 90. Target V − 0.5 × (max T − V). Stop max T + b. Holder exits before confirmation (a close below the up-trendline into T2; a bar with range ≥ 2 ATR closing in its lowest 25%) are exit-policy trials. Bear-regime shorts first.

**B8-R23 triple bottom** (Tier B; pp.765-778). Three confirmed PL separated by ≥ 10 bars, within a band of eq_tol (default 3%, grid {2, 3, 5}%), middle not clearly lower (else an H&S bottom). K = max H from P1 to P3. Breakout: close > K (early variant: close above a falling line through the two intervening PH). Invalid if a close < min P × (1 − eq_tol) first. E = 120. Target K + (K − min P). Stop min P − b. Throwback re-entry via R08. Pooled with double bottoms.

**B8-R24 triple top** (Tier B; pp.779-794). Mirror of R23; short on close < the lowest low (early variant: close below a rising line through the two valleys); invalid if a close > max P × (1 + eq_tol) first; E = 90. Target lowest low − Hgt, gated by R06 (fewer than 18% fell more than 30%). Stop max P + b. Also an exit signal for longs.

**B8-R25 head-and-shoulders bottom** (Tier A; pp.374-404). Confirmed PL LS, HD, RS and PH N1, N2; neckline NL through N1 and N2; D = NL(t_HD) − L_HD; shoulder depths in [0.3 D, 0.9 D]; |L_LS − L_RS| ≤ 0.35 D; time symmetry in [0.4, 2.5]; width 20-150; prior trend (N = 60) DOWN (consolidation cases logged separately). Breakout: falling or flat NL → close > NL(t); rising NL → close > H(N2) (glossary) [variant: the highest high (chapter)]; E = 60 after RS; void on a close < L_HD first. Target bo + D. Stop below the lower shoulder − b. Exit on a close below the head. Complex form: ≥ 2 shoulders per side or two heads within 30 bars and eq_tol; inner-H&S early entry as a trial. Volume gates (B4-R17's vr ≥ 1.5) are an arm, not mandatory. Prior-trend-position filter (Chong & Poon) as a variant.

**B8-R26 head-and-shoulders top** (Tier A; pp.405-437). Mirror of R25 with prior trend UP. Breakout: rising or flat NL → close < NL(t); falling NL → close < L(N2) [variant: the right-shoulder low]. Targets: conventional bo − D; alternative H_HD − L(higher trough) projected from that trough's low [variant: from its high]; flat-base fall-back = the base. Stop: RS high + b (default) [variant: the book's tight stop above max(lower trough, neckline)]. Second test: a downward-only context flag that blocks new longs on the symbol for N bars after a confirmed top, judged on fewer trades with equal or better expectancy. Control for prior momentum.

**B8-R27 flags** (Tier A; pp.335-349). Pole from A to B: |C_B − C_A| ≥ m × ATR within ≤ 10 bars (m default 3, grid {2, 3, 4, 5}), mean slope ≥ 0.4 ATR/bar. Flag: 3-21 bars after B (k = 1 pivots), two parallel lines with ≥ 2 touches each, sloping against the pole or flat (with-pole slope as a variant), retracement ≤ 50% of the pole (grid {38, 50, 62}%), flag height ≤ 0.5 × pole, flag length ≤ 3 × pole length. Breakout: close beyond the flag line in the pole direction (continuations only; against-pole breaks logged). Target (book): up = flag-end low + (B − A); down = flag-end high − (A − B) [variants: half pole, MFE]. Stop beyond the flag's far extreme. Time exit 14 (grid {7, 14, 21}). Volume gates are arms. Comparator T162 with a 20-bar channel.

**B8-R28 pennants** (Tier B; pp.522-535). Same pole; 2-21 bars of converging lines (k = 1 pivots or envelope lines) with ≥ 2 touches each. Breakout in the pole direction. Target low(C) + (high(B) − low(A)), mirrored for down. Stop beyond the far extreme. Exits: target; the first bar with a lower close and a lower high while in profit; or 14 bars.

**B8-R29 high and tight flag** (Tier B, trap-prone; pp.350-361). (P − L60) / L60 ≥ 90% RAW within ≤ 60 bars (grid {90, 100}% RAW/VOL); consolidation 3-40 bars with highs ≤ P and drawdown ≤ 25% (grid {15, 25, 35}%). Breakout: close above the consolidation's upper trendline (if ≥ 2 PH fit) or above its highest high, whichever is lower [the two triggers are separate trials]; entry variant = resting stop. Exit at once on a close below the consolidation low. Target consolidation low + 0.5 × (P − L60). Trail below each new PL. Filters: no trades in the first 60 days after listing; median 30-day quote volume above the universe's 20th percentile; funding and OI growth logged. 2× slippage stress; crash replay mandatory.

**B8-R30 horns** (KNOWLEDGE ONLY; pp.438-463). Detector kept for descriptive counts: weekly bars w1-w3; both outer spikes at least the 80th percentile of 52-week spike lengths; lows within 1.5%; clear left side; week 4 rises; confirmation = weekly close beyond the three-week range within 8 weeks. Reopen only if pooled, date-clustered N ≥ 200.

**B8-R31 pipes** (Tier C; pp.536-562). Weekly bars t, t+1. Bottom: spike depth SD = min(L_{t−1}, L_{t+2}) − max(L_t, L_{t+1}) > 0 and ≥ the 80th percentile of 52 weeks; overlap ≥ 0.6; lows within 1.3%; spike-length ratio in [0.5, 2]; C_{t+2} > C_{t+1}; confirmation = weekly close > max(H_t, H_{t+1}) within 6 weeks; invalid on a weekly close < min L × 0.995 first. Target max H + Hgt; stop min L − max(0.5%, 0.5 ATR_w). Top mirrors; avoid when the downtrend is older than about 12 months. Pooled; Stage 2 only if pooled N ≥ 200; 1d and 3d are counted trials.

**B8-R32 rectangles** (Tier A; pp.563-594). Top line through ≥ 2 distinct PH separated by a PL; bottom line through ≥ 2 distinct PL; both horizontal; touches within the band; alternation and white-space test; width 14-200 bars (grid min {10, 14, 21}); Hgt ≥ 2 ATR. Label by the intermediate trend in: DOWN = bottom, UP = top. Breakout: close beyond either line. Target line ± Hgt (the length projection is rejected). Stop beyond the nearest opposite pivot inside the rectangle (or the midline; skip if too wide). Exit if a breakout reverses and closes beyond the opposite line. Partials via R09. In-range scalp only if Hgt ≥ 4 × round-trip cost + 2 ATR: after a line touch, enter on a close ≥ 0.25 Hgt away; stop on a close beyond that line + b; exit at the opposite line. Paired test against T162. Merge with B4-R18.

**B8-R33 ascending triangle** (Tier A; pp.711-729). Horizontal upper line through ≥ 2 distinct PH; rising lower line through ≥ 2 distinct PL not from one congestion; ≥ 4 alternating touches; white-space test; width 21-180. Exclude one-central-peak shapes (an H&S with a flat neckline) and rounding bottoms with a tangent. Breakout: close beyond either line before the apex (both directions logged) [arm: Murphy's window 0.67-0.75 of the apex distance]. Target: start height added to the line (up) or subtracted from bo (down). Stop beyond the last opposite pivot.

**B8-R34 descending triangle** (Tier A; pp.730-747). Horizontal lower line through ≥ 2 distinct PL; falling upper line through ≥ 2 distinct PH; white-space test; width 21-180. Breakout either way before the apex. Priority cell: bull-regime up breakout, target pierce price + Hgt, stop below the last PL. Bear-regime short: after a pullback to the base and a renewed close lower (never chase a breakdown with no pullback). Down breakouts while BTC is in an uptrend run only with the regime filter.

**B8-R35 symmetrical triangle** (Tier B; pp.748-764). Falling upper and rising lower lines, each through ≥ 2 distinct pivots, ≥ 4 reversals, white-space test, width > 21. Precedence check first (R57). Breakout either way before the apex. Target bo ± Hgt [half-staff variant]. Stop beyond the last opposite pivot. A weekly-chart conflict = NO_TRADE. Stage 2 only bear-up and busts.

**B8-R36 falling wedge** (Tier B; pp.795-810). slope_u < slope_l ≤ −s_min; ≥ 5 alternating touches (3 + 2); width 15-120. Breakout before the apex. Up target = max H; down target bo − Hgt. Dip variant: a short opened on a close below the lower line exits if price closes back inside within 5 bars (27% of cases loop up).

**B8-R37 rising wedge** (Tier C; pp.811-826). slope_l > slope_u ≥ +s_min; ≥ 5 touches; width 15-90. Down target = min L in the wedge; up target bo + Hgt. Stage 2 only bear-down and busts.

**B8-R38 rounding bottom** (Tier B; pp.595-607). Window 60-250 daily bars (or 20-130 weeks). Quadratic on bar lows: curvature > 0, R² ≥ rsq (default 0.6, grid {0.5, 0.6, 0.75}), vertex in the middle 25-75%. Left lip = max H in the first 15%; right lip RL = a PH in the last 15%. Breakout: close > RL [variant: close above the lower lip; with a handle, close above RL or a falling handle line]. E = 90. Target RL + (RL − min L). Stop below the handle low (or the last PL) − b. Exit on a close below the up-trendline from the saucer low. Fit only bars up to t. Compare with a plain resistance-break rule.

**B8-R39 rounding top** (Tier C; pp.608-623). Window 60-250; quadratic on highs with curvature < 0, R² ≥ 0.6, vertex in the middle; start low A and right rim low B (both PL) within 5%; a single bump. Up: close > max H; down: close < B; E = 150. Early long variant: close ≥ B + 0.3 × Hgt. Bear pre-breakout short (trial): bear regime, prior downtrend, no PL support within 2 × Hgt below; after the bounce off B forms a PH and price closes below the prior bar's low, short with a progressive stop.

**B8-R40 ascending scallop** (KNOWLEDGE ONLY; pp.624-638). Detector kept for the R54 series feature only: P2 ≥ P1 × 1.05, rounded bowl (quadratic R² ≥ 0.5), width 14-120.

**B8-R41 ascending-and-inverted scallop** (Tier B, bull; pp.639-653). Start A (PL); straight rise to B (R² of closes ≥ 0.7, grid {0.6, 0.7, 0.8}); smooth top (quadratic on highs, curvature < 0, R² ≥ 0.6); end C (PL) with retrace (B − C)/(B − A) in [0.2, 0.8] and C > A; established uptrend. Entry: close > B before any low < A; E = 60. Target B + (B − A). Stop C − b; exit on a close < C. Report BTC-beta-adjusted returns.

**B8-R42 descending scallop** (KNOWLEDGE ONLY; pp.654-669). Detector kept only to register the bowl low as a later resistance level (R54).

**B8-R43 descending-and-inverted scallop** (Tier B, bear; pp.670-683). In a downtrend: start A (PL), smooth top B, sharp fall to end C (PL) with C < A; (B − A) in [0.35, 0.8] × (B − C); bowl width ≤ 2 × the bars of the fall B → C. Short on close < C without first trading above B; E = 60. Target bo − Hgt (gated). Stop B + b; consider covering at A; exit at once on a rise to B.

**B8-R44 three falling peaks** (Tier B; pp.684-697). PH P1 > P2 > P3 strictly; P1 the highest high of the prior 60 bars; prominences and widths within a ratio of [0.5, 2]; separation ≥ 2k bars; valleys V1, V2. Short on close < min(V1, V2) [variants: close < V2 if V2 > V1; close below a rising V1-V2 line]. Invalid on a close > P1 first; E = 60. Target lowest low − (P1 − lowest low). Stop P3 + b. Must beat a T162 short and B4-R32.

**B8-R45 three rising valleys** (Tier B, bull; pp.698-710). Mirror of R44: PL V1 < V2 < V3 strictly, similar size; long on close > the highest high [variants: the peak between V2 and V3 when the highest high lies between V1 and V2; a close above a falling peak line]; invalid on a close < V3 first; E = 60. Target HH + Hgt. Stop V3 − b. Skip when a congestion block sits just above.

**B8-R46 measured move up** (Tier B; pp.510-521). A (PL), leg 1 to B (PH) straight (R² ≥ 0.7 or efficiency |ΔC| / Σ|dC| ≥ 0.4), correction to C (PL) with retrace in [0.3, 0.7] (reject > 0.8; a retrace ≤ 0.15 suggests a false start), correction duration ≤ 1.5 × leg 1. Entry: close above a falling trendline through ≥ 2 correction PH (a close > B after a choppy correction). Stop C − b. Targets T_half = C + 0.5 × (B − A), T_full = C + (B − A), MFE. Denominator includes every leg-1-plus-correction setup, whether or not a second leg came. Exit on a confirmed double top (R22).

**B8-R47 measured move down** (Tier B, bear; pp.496-509). Mirror: A (PH at a 60-bar high, uptrend into it, not from a flat base), straight leg down to B, corrective rally to C < A with retrace in [0.3, 0.7] (≥ 0.85 = reject), skip third and later legs of a cascade. Short on close below a rising trendline through ≥ 2 rally PL. Stop C + b (b ≥ 0.5 ATR). Targets T_half, T_full; a target ≤ 0 is refused. Block test: while a leg-1-plus-retrace structure is live, new longs on the symbol are blocked until a close > A; judged as a downward-only filter on other long rules.

### 6.4 Gaps (B8-R48, REJECT)

Up gap L_t > H_{t−1}; down gap H_t < L_{t−1} (p.987). On 24/7 perpetual klines O_t ≈ C_{t−1}, so a true gap needs an outage, maintenance or a roll: it is a DATA EVENT (NO_TRADE, M§55) and invalidates every pattern window that contains it. Island, long-island and breakout-gap statistics are not ported; every "with or without breakout gap" split elsewhere is dropped. The "resting order just inside the level" tactic becomes R03's ENTRY_STOP arm. A displacement-bar analogue (range ≥ 2 ATR, body ≥ 0.7 × range) is a new hypothesis that belongs to the BATCH-3 window-proxy ledger (proposed T164), with no prior from this book. TradFi perpetuals with session breaks: INSUFFICIENT DATA.

### 6.5 Event-pattern proxies

**B8-R49 shock bar** (Tier C; pp.855-964). Shock bar S at t: range_t ≥ m × mean(range[t−30..t−1]), m default 2 (grid {1, 1.5, 2, 3}); optional |C_t / C_{t−1} − 1| ≥ the 95th percentile of the symbol's 365-bar absolute returns. Breakout: first close > H_S or < L_S within 21 bars, else expire. Target H_S + (H_S − L_S) or the mirror; stop the opposite side of S + b; time exit 14. Veto longs in a 60-bar DOWN trend and shorts in an UP trend. Fade variants (separate trials): inverted-J (after an up-shock breakout, a peak 21-48 bars later, then a close below the rising trendline through post-breakout PL → short; book n = 20); upgrade-style fade (after an up-shock breakout, short on the first close below the prior bar's low after a confirmed PH within 21 bars; mirror for down shocks). Baseline = random shock bars. The downward-only risk window after shock bars is T008 (already planned).

**B8-R50 impulse flag** (Tier B; pp.893-907). Day 0 = an up shock bar (R49, m ≥ 2) or a 1-3 bar move ≥ 3 ATR; the pole starts no later than day +2; pole top H = max H within 10 bars; flag 3-21 bars after H, any shape, flag low Lf > L0. Entry: close > H [variant: close above a falling flag trendline through ≥ 2 PH]. Target Lf + (H − L0). Stop Lf − b, trailed. Exit if price curls over within 5-7 bars; re-entry on a throwback rebound via R08. Vetoes: 60-bar DOWN trend into day 0; a confirmed PH within 5% above H; a small range that closes back within 2 bars. Test both yearly-position conditions (the author's preference contradicts his table). Comparator: R27 flags without the shock.

**B8-R51 dead-cat bounce** (Tier B filter / Tier C trades; pp.829-843). Idiosyncratic crash: the symbol's drop from C_{t0−1} to the lowest low within ≤ 8 bars, net of beta × BTC's move, ≥ 15% RAW or ≥ 4 × sig × √n VOL, at least half on day t0. Event low EL; bounce high BH = a confirmed PH 5-25 bars later. (a) Cooling-off: no bullish B8 entry on that symbol for D bars (grid {30, 90, 180}); judged as a downward-only filter that must not lower the filtered rules' expectancy. (b) Holder exit: first close below a rising line through the bounce PL. (c) Post-bounce short: after BH is confirmed, short on the first close below the bounce trendline; target EL; stop BH + b; skip if (entry − EL) < 2 × round-trip cost + 1 ATR; exit on a close above the pre-event close. (d) Bounce long: limit buy at L_{t0}; stop fill − 1 ATR (mandatory); exit per (b) or at 21 bars; single entry, no adds (T056 limits). Cluster crash days by date (2021-05-19, 2025-10-10).

**B8-R52 large one-day jump** (Tier B; pp.844-854). Event: day-1 close-to-close jump J ≥ J_min, J_min ∈ {5, 10, 15, 20}%, RAW and VOL, on UTC daily bars (and 4h). Stage 1: mean and median H, L, C profiles relative to day 0 for days 1-20, with dispersion; share making a higher high on days 2, 3 and 20. Exit trial for existing longs (all B8 and T162 longs): limit at H_1 on day 2; if day 2 makes a lower high and closes below C_1, sell at that close; against the existing trailing exit. Buy-back variants are low priority. No fade short (not in the book).

### 6.6 Bar reversals (B8-R53, KNOWLEDGE ONLY)

Detectors for features only (p.993-999), "near" = within 25% of the bar range: key reversal (outside bar opening beyond the last close and closing beyond the prior extreme against the trend); pivot-point reversal; closing-price reversal; open-close reversal; hook reversal (inside bar opening near one extreme, closing near the other); inside and outside bars; Shark-32 (two consecutive inside bars); spike (H_t ≥ max H[t−5..t−1] + 1.5 ATR, or the low mirror); wide-ranging day (range ≥ 2 ATR, close in the extreme 25% against the prior move). They merge into BATCH-3's candle anatomy features (MI-F15) and its ledger; thresholds reconciled with BATCH-3 definitions.

### 6.7 Structure context (B8-R54, ADOPT as logged features)

(1) Scallop series narrowing: W_n ≤ 0.7 × median of earlier widths and height ≤ 0.8 × earlier median. (2) Shortening consolidations between impulse legs: the latest ≤ 0.5 × the median of earlier ones. (3) Accelerating trendlines: ≥ 3 lines through successive PL pairs, each slope ≥ 1.5 × the previous; a close below the latest = TREND_CHANGE flag. (4) 1-2-3 trend change: a close above a down trendline through ≥ 2 PH, a higher confirmed PL, a close above the prior PH (mirror for tops). (5) Registry of broken pattern lines, apexes and bowl lows as candidate levels (tested against random lines of the same slope and age). (6) Month-one window: bars 28-49 after a breakout. Logged and labelled ESTIMATE; any use for gating or exits is a Lab trial against matched controls.

### 6.8 Acceptance checklist (B8-R56, ADOPT)

A Stage 2 report ticks, with evidence: leakage test passed; confirmed pivots with the lag reported; closed-bar breakouts and next-open fills; executable exits (no ultimate-extreme exits); BATCH-1 costs including funding; causal regime and BTC-beta-adjusted returns; training-fold medians; every candidate logged (expired, adverse, never-confirmed, premature); outcome-defined parts removed (completed measured moves, "internal" partials, confirmed-only samples); height in ATR; target-before-stop probabilities; comparators T162, B4-R32 momentum, price/MA ratio and matched random beaten; date-clustered inference; one trial ledger with deflated Sharpe and PBO; at least 30 per reported cell and 200 per gate; walk-forward across crypto bull, bear and chop; crash replays; delisted symbols; RAW and VOL thresholds; daily-boundary robustness; Binance-only volume acknowledged; liquidation buffer beyond the structural stop. A pattern that passes only without one of these stays in the Lab.

### 6.9 Overlap and conflict resolver (B8-R57, ADOPT)

(1) A more specific named reversal wins over a generic shape (an H&S, double or triple top inside a bump-and-run bump; a symmetrical triangle with a matching left peak, a mirror widening phase or a flat side is relabelled). (2) Same direction: the smaller target and the wider structural stop (at fixed risk, a smaller size). (3) Conflicting directions on one timeframe, or a daily signal against a confirmed weekly pattern: NO_TRADE. (4) Nested early entries (inner H&S, inner cup, flat shelf) only as pre-registered trials. (5) Confluence count is a logged feature, never a size multiplier. (6) A confirmed opposite pattern during a trade tightens the stop or exits. The losing labels stay in the log.

### 6.10 What runs first

Stage 1 (descriptive replication against section 6.11) for every rule with a detector, RAW and VOL, on 1d (and 4h), with N and the under-30 flag; it is cheap and claims no edge. Stage 2 in the order of 6.11 below, within the trial budget.

### 6.11 Testing order (B8-R55, ADOPT) and replication targets

**Order.** Tier A: R25, R26, R21, R22, R32, R33, R34, R27. Tier B: R16, R17, R18, R19 (bear), R20, R23, R24, R29, R35, R36, R38, R41, R43, R44, R45, R46, R47, R15, R28, R07, R08, R09, R50, R51 (filter), R52. Tier C: R10-R14, R31, R37, R39, R49, R51 (trades). Report the rank correlation between the book's ranks and the Binance Stage 1 ranks.

**Replication targets (book cells; perfect-trade, US stocks, never priors).** BE = share failing to move 5% after the breakout; ARD = average rise/decline to the ultimate extreme; rank out of 23 (bull-up), 19 (bear-up) or 21 (down).

| Pattern (pages) | Direction | N bull / bear | BE bull / bear | ARD bull / bear | Rank bull / bear |
|---|---|---|---|---|---|
| Broadening bottom (11-27) | up / down | 92/34 ; 79/32 | 10/9 ; 16/9 | +27/+21 ; −15/−18 | 17/12 ; 17/18 |
| Broadening top (63-80) | up / down | 183/62 ; 182/66 | 15/11 ; 18/3 | +29/+24 ; −15/−20 | 19/13 ; 18/11 |
| Right-angled ascending broadening (28-44) | up / down | 92/37 ; 186/65 | 11/11 ; 20/8 | +29/+15 ; −15/−22 | 19/15 ; 19/14 |
| Right-angled descending broadening (45-62) | up / down | 104/36 ; 87/47 | 19/6 ; 14/4 | +28/+23 ; −15/−23 | 23/7 ; 13/4 |
| Ascending broadening wedge (81-97) | up / down | 58/10 ; 166/21 | 2/0 ; 11/14 | +38/+18 ; −17/−21 | 6/10 ; 14/20 |
| Descending broadening wedge (98-114) | up / down | 270/97 ; 47/50 | 6/11 ; 9/2 | +33/+24 ; −20/−25 | 12/14 ; 11/6 |
| Bump-and-run bottom (115-131) | up | 412/120 | 2/1 | +38/+31 | 8/3 |
| Bump-and-run top (132-148) | down | 673/104 | 5/1 | −19/−27 | 3/4 |
| Cup with handle (149-163) | up | 412/59 | 5/7 | +34/+23 | 13/9 |
| Inverted cup with handle (164-178) | down | 257/181 | 11/2 | −16/−26 | 8/1 |
| Diamond bottom (179-195) | up / down | 140/63 ; 72/20 | 4/3 ; 10/0 | +36/+36 ; −21/−44* | 8/2 ; 1/2* |
| Diamond top (196-212) | up / down | 88/28 ; 203/56 | 10/0 ; 6/4 | +27/+33 ; −21/−24 | 21/2 ; 7/10 |
| Double bottom AA / AE / EA / EE (213-274) | up | 206/75 ; 319/70 ; 161/66 ; 412/74 | 5/7 ; 5/4 ; 5/8 ; 4/7 | +35/+24 ; +37/+33 ; +35/+23 ; +40/+24 | 10/10 ; 8/3 ; 11/8 ; 6/8 |
| Double top AA / AE / EA / EE (275-334) | down | 188/108 ; 238/102 ; 212/105 ; 264/196 | 8/11 ; 14/7 ; 13/5 ; 11/2 | −19/−19 ; −18/−22 ; −15/−24 ; −18/−25 | 4/17 ; 15/15 ; 13/7 ; 2/9 |
| Flags (335-349) | up / down | 149/133 ; 103/138 | 4/3 ; 2/0 | +23/+17 ; −16/−25 (trend end) | not ranked |
| High and tight flag (350-361) | up | 253/54 | 0/0 | +69/+42 | 1/1 |
| H&S bottom / complex (374-404) | up | 554/118 ; 268/98 | 3/4 ; 4/3 | +38/+30 ; +39/+31 | 7/6 ; 9/4 |
| H&S top / complex (405-437) | down | 640/174 ; 210/78 | 4/1 ; 4/1 | −22/−29 ; −23/−27 | 1/6 ; 3/8 |
| Horn bottom / top (438-463) | up / down | 286/118 ; 266/57 | 9/7 ; 7/2 | +35/+27 ; −21/−22 | 14/6 ; 4/10 |
| Island reversal (464-479) | up / down | 345/118 ; 289/165 | 18/10 ; 17/5 | +23/+21 ; −17/−23 | 23/11 ; 21/13 |
| Pennants (522-535) | up / down | 173/107 ; 84/98 | 2/2 ; 4/0 | +25/+21 ; −19/−25 (trend end) | not ranked |
| Pipe bottom / top (536-562) | up / down | 926/226 ; 412/418 | 5/4 ; 11/2 | +45/+32 ; −20/−27 | 2/3 ; 4/3 |
| Rectangle bottom (563-578) | up / down | 115/55 ; 98/106 | 10/11 ; 16/4 | +46/+24 ; −14/−25 | 11/11 ; 12/8 |
| Rectangle top (579-594) | up / down | 331/129 ; 136/80 | 9/16 ; 11/9 | +39/+20 ; −17/−21 | 12/19 ; 6/16 |
| Rounding bottom (595-607) | up | 261/192 | 5/5 | +43/+31 | 5/6 |
| Rounding top (608-623) | up / down | 238/173 ; 157/208 | 9/16 ; 12/9 | +37/+19 ; −19/−23 | 13/16 ; 5/10 |
| Ascending-and-inverted scallop (639-653) | up | 357/178 | 4/7 | +43/+26 | 3/7 |
| Descending-and-inverted scallop (670-683) | down | 556/177 | 10/5 | −18/−23 | 6/5 |
| Three falling peaks (684-697) | down | 321/206 | 12/4 | −17/−24 | 8/6 |
| Three rising valleys (698-710) | up | 248/248 | 5/9 | +41/+22 | 4/13 |
| Ascending triangle (711-729) | up / down | 663/103 ; 237/89 | 13/12 ; 11/3 | +35/+30 ; −19/−24 | 17/11 ; 9/9 |
| Descending triangle (730-747) | up / down | 312/113 ; 561/180 | 7/9 ; 16/11 | +47/+27 ; −16/−25 | 5/7 ; 10/12 |
| Symmetrical triangle (748-764) | up / down | 476/246 ; 361/264 | 9/7 ; 13/9 | +31/+26 ; −17/−19 | 16/7 ; 15/18 |
| Triple bottom (765-778) | up | 286/316 | 4/8 | +37/+23 | 7/8 |
| Triple top (779-794) | down | 278/349 | 10/5 | −19/−24 | 7/12 |
| Falling wedge (795-810) | up / down | 245/126 ; 93/78 | 11/11 ; 15/6 | +32/+26 ; −15/−24 | 20/11 ; 17/7 |
| Rising wedge (811-826) | up / down | 128/64 ; 292/137 | 8/14 ; 24/15 | +28/+17 ; −14/−20 | 18/17 ; 20/21 |

\* bear-market down-breakout diamond bottoms: 20 cases; the author says to disregard. Measured moves (MMD 911, MMU 810) are not ranked and their statistics are rejected as priors. Event patterns (bull-market BE / ARD, p.969): bad earnings 31% / −13%; good earnings 29% / +24%; FDA down 39% / −13%, up 34% / +20%; earnings flag 10% / +34%; bad same-store sales 26% / −12%; good same-store sales 20% / +23%; downgrades down 26% / −14%, up 25% / +27%; upgrades up 18% / +24%, down 38% / −12%.

### 6.12 Proposed TRIAGE families (placeholders)

| Id | Name | Rules | Tier | Data |
|---|---|---|---|---|
| TB8-a | Chart-pattern detector library (Phase 10 features) | R01-R05, R53 detectors, R54, R57 | Feature | Klines; markPriceKlines for wick checks |
| TB8-b | Bulkowski arms inside the classical chart-pattern Lab ledger | R07-R09, R10-R29, R31-R39, R41, R43-R47, R49-R52 | Tier A-C (section 6.11) | Klines, continuousKlines, markPriceKlines, fundingRate |

These are placeholders only. TB8-a merges with the pivot and breakout primitives (B4-R01, B4-R02, WYK-F01, W5-P01) and with BATCH-3's MI-F15. TB8-b is not a new family: it adds Bulkowski's definitions and statistics as counted arms to the ledger already proposed as **T165 (BATCH-3) = TB4-a (BATCH-4)**. No row of TRIAGE.md was edited.

---

## 7. Features the brains get

All are computed from closed bars only, stamped with their confirmation time, and labelled DATA (measured) or ESTIMATE (model or untested heuristic). None raises size on its own, and none is an entry signal outside a Lab-validated plan.

| Feature | Source rule | Label | Schedule | What the brains must not do |
|---|---|---|---|---|
| Confirmed pivots (fractal k and ATR zigzag) with confirmation lag | R01 | DATA | Every closed bar, per symbol and timeframe | Treat an unconfirmed swing as a pivot |
| Pattern detector records: type, degree, state (forming, complete, failed, stale, premature, busted), pivots with confirm times, boundary, invalidation level, measure-rule target, Apex% | R02, R03, R10-R47 detectors | DATA (geometry), ESTIMATE (label) | On each pivot confirmation and bar close | Plan on a "forming" or unconfirmed pattern; quote the book's statistics as expected returns |
| Breakout flag: first close beyond the boundary, with candidate id | R03 | DATA | Bar close | Use intrabar pierces |
| YearPos (thirds of the 365-day range) or SHORT_HISTORY | R05 | DATA | Daily | Impute for young symbols |
| Height% and Height_ATR, width, TALL/NARROW versus training medians | R05 | DATA | On detection | Treat tall as better without the Lab result |
| Volume trend (regression slope), volume shape (U/dome/neither), breakout volume vs prior 30 bars, extreme-window volume, taker-buy share | R05 | DATA | On detection | Require heavy breakout volume as a rule (not supported in several chapters) |
| Nearest opposing pivot distance (NearOpp, % and ATR) | R05, R08 | DATA | On breakout | Treat a nearby level as certain to stall or certain to break |
| Peer breakout rate in the underlyingSubType basket, net of BTC | R05 (T032) | DATA | Bar close | Mistake BTC beta for confirmation |
| Regime at the breakout (T016) and BTC return over the hold | R05 | DATA | Bar close | Use hindsight regime labels |
| Wick-pivot verification against mark price | B8-P03-74 | DATA | On pivot confirmation | Trust an unverified wick pivot (it means NO_TRADE) |
| Overlap and conflict flags (NO_TRADE reason) | R57 | DATA | On detection | Size up on confluence |
| Structure context: extended line and apex registry, series shortening, accelerating trendlines, 1-2-3 change, month-one window | R54 | ESTIMATE | On pivot confirmation | Use any of these as a trigger or to raise size |
| Shock-bar flag and idiosyncratic-crash flag with age | R49, R51 | DATA | Bar close | Treat a shock bar as a news-trading signal; ban longs after market-wide crashes |
| Pump-trap context (HTF-style run on a thin or newly listed symbol) | R29 | ESTIMATE | Bar close | Join a pump; this flag exists to avoid traps |
| Large-jump day count and day-1 high (for the day-2 take-profit trial) | R52 | DATA | Daily | Hold for more after a jump without a validated exit rule |

**Plan-protocol additions (ADOPT):**
- A plan that names a Bulkowski pattern must name its detector record (candidate id), trigger (close beyond the stated boundary), invalidation level, target type, time exit and horizon.
- On an open position, amendments may only tighten the stop, the time stop, the horizon or the invalidation (B8P02-37, B8P10-23).
- A plan whose target fails the feasibility gate (R06) or whose structural stop exceeds the user's max risk per trade is refused, never resized up.
- Conflicting pattern directions, a daily signal against a confirmed weekly pattern, or an unverified wick pivot give NO_TRADE.

**Background cards the brains may cite (knowledge, never as numbers to expect):** perfect-trade warning (B8-P12-15), sample trades are fictional (B8-P01-007), textbook biases corrected (B8-P09-76), volume confirmation not universal (B8-P03-83), cross-chapter regularities (B8-P11-75), bear declines faster (B8P08-53), give-backs after a move ends (B8-P07-108), definitions change statistics (B8P02-22), the crowd and levels (B8-P09-68), outside literature (B8-LIT-01).

---

## 8. What must not be trusted

1. **Every average rise or decline and every rank.** Perfect trades from a favourable base price to a hindsight extreme, with no costs; the author says matching them is impossible (p.982). Use them only as replication targets with a capture ratio.
2. **Break-even failure rates.** A 5% stock-cost proxy, counted only among breakouts in the measured direction, on hand-picked patterns. Our cost-based break-even and stop-hit rates replace them.
3. **Measure-rule hit rates and the failure ladder as P(target).** The ladder measures the maximum move to a peak found in hindsight, which can come after the stop. Our feasibility gate uses target-before-stop paths.
4. **Selected-on-outcome statistics:** measured moves (identified after both legs; half-leg hit rates 83-99.6%), partial-signal accuracy (misses relabelled "internal"), confirmed-only double patterns, cups with down exits removed, pennant reversals excluded.
5. **Throwback and pullback splits.** Whether a throwback happened is future information. Only the pre-entry distance to opposing levels is testable.
6. **Size and yearly-position effects** as stated. Tall versus short is largely a volatility effect; nearness to the yearly high overlaps 52-week-high momentum. Medians were full-sample (leakage).
7. **Bull/bear cells.** Hindsight S&P dates; bull up-move averages include 11-20% market drift; the bear market is one 2000-02 episode.
8. **Volume effects.** Inconsistent across patterns and regimes, often a few points on small samples, and Binance volume is one venue's share.
9. **Gap and island statistics.** Built on overnight stock sessions; the island breakout price used the next day's best intraday price.
10. **Busted-pattern returns.** Best case, measured to a hindsight extreme, often from 1-23 cases.
11. **Event-pattern statistics** (earnings, FDA, same-store sales, analyst ratings). No crypto analogue, and most exceed the author's own 20% failure ceiling.
12. **High-and-tight-flag numbers.** A 1990s internet-boom sample, eye-picked pauses and a breakout redefinition that moved one example from +4% to +21%.
13. **Adam/Eve sub-variants and other small splits.** Eye judgements whose effects flip sign between variants, regimes and editions.
14. **"Change after trend ends" and "buy at the ultimate low".** At least about 20% by construction, and known only afterwards.
15. **The days-to-extreme histograms and the 4-7 week turn window** as timing rules. They are bumps in histograms; we test them as time exits.
16. **Sample trades.** Fictional (p.8), and several show behaviour we forbid (adding while under water, doubling before confirmation, mental stops, horizon changes).
17. **The author's own filters** where they contradict his tables (trading event patterns only near new highs).
18. **Any claim that a pattern "works" because it is popular.** Crowd attention explains why levels attract orders (Osler 2003), not that shapes pay after costs.

---

## 9. The card file

`.cache/knowledge/cards-batch-8.json` is a JSON array of **93 cards** in the shared format (id, source {document, pages}, kind, title, summary_en of at most 80 words in our own words, use, verdict, evidence_quality, warnings, and test_rule for every lab-candidate card). A script checked that the JSON parses, every summary has at most 80 words, ids are unique, and every lab-candidate card has a test_rule while no other card does.

**By verdict:** STRATEGY-LAB CANDIDATE 47, ADOPT 15, KNOWLEDGE ONLY 15, REJECT 8, ALREADY PLANNED 8.
**By use:** lab-candidate 47, knowledge 26, risk 13, feature 5, execution 2.
**By evidence quality:** weak 45, moderate 34, strong 14. Pattern cards are weak because the book's statistics are descriptive, hand-picked and cost-free; method and risk cards are moderate or strong.

**What the cards cover:**
- **58 rule cards, B8-R00 to B8-R57.** Each pattern card summarises the identification rules and the book's headline cell, and its test_rule points to the exact definition in section 6.3 plus the shared gate.
- **34 item cards** for lessons no rule card carries:
  - completeness and edition (B8-P12-01); the perfect-trade warning (B8-P12-15); sample trades are fiction (B8-P01-007);
  - ADOPT: horizon lock (B8P02-37), wick-pivot verification (B8-P03-74), never enter a double pattern before confirmation (B8P04-017);
  - REJECT: adding as price falls (B8-P01-012), doubling before confirmation (B8-P01-023), doubling at a retest (B8-P07-037), trading the hindsight 'change after trend ends' (B8-P01-058), measured-move statistics selected on success (B8P06-47), HTF statistics as a prior (B8P05-017), pre-formation splits (B8-P07-062);
  - Lab: the 4-7 week turn window (B8-P03-88), the 1.5× range stop floor (B8P02-29), multi-timeframe and peer filters (B8-P01-014), the resting entry beyond the level (B8P04-086), the exit for a long that lags a strong market (B8P10-62);
  - ALREADY PLANNED: give-backs after a move ends (B8-P07-108), no entries spanning scheduled events (B8P10-64), no hoping after a failed breakout (B8-P07-107), pre-committed targets (B8-P11-41), boredom and counter-trend shorts (B8-P11-59), paper first and NO_TRADE (B8-P01-008), round-number placement (B8P08-32), regime split (B8-P12-13);
  - KNOWLEDGE: textbook biases corrected (B8-P09-76), volume confirmation not universal (B8-P03-83), cross-chapter regularities (B8-P11-75), bear declines faster (B8P08-53), the author's own filter contradicts his tables (B8-P11-04), analyst ratings arrive late (B8-P11-64), definitions change statistics (B8P02-22), the crowd and levels (B8-P09-68).
- **1 literature card (B8-LIT-01)** summarising the skeptic's search (section 4.4); its source is marked as outside literature, not the book.

**Items without their own card.** The other 864 items are carried by a rule card or one of the cards above, as mapped in section 5.2: every pattern's statistics, samples and checklists by that pattern's rule card; the measurement vocabulary by B8-R04; the skeptic notes by B8-R56; regime items by B8-P12-13; stop and exit discipline items by B8-P07-107, B8-P07-108 and B8-P01-008; gap and island items by B8-R48; event-chapter items by B8-R49 to R52 and B8-P11-64.

---

## 10. Notes and requests

1. **Completeness.** The book is complete in twelve parts (cover to p.1012). No thirteenth part is needed. The task's estimated page ranges per part were off by about 23 pages; the corrected map is in section 5.2.
2. **Ids.** No TRIAGE number is proposed: T163 is claimed by both BATCH-3 and BATCH-7, and BATCH-3 also uses T164-T165. Batch 8 feeds the classical chart-pattern ledger already proposed as T165 (BATCH-3) = TB4-a (BATCH-4) and the shared swing and breakout primitives. Whoever integrates batches 1-8 assigns the numbers (placeholders TB8-a, TB8-b).
3. **Murphy reconciliation (BATCH-4).** Four of Murphy's fixed choices should become counted arms because Bulkowski's counts contradict them: the triangle break window [0.67, 0.75] (add "expire at the apex"); one-sided direction rules for ascending, descending and broadening patterns (add both sides); mandatory volume gates on inverse H&S and flags (add "no gate"); the 1.5% / 20-bar double-top definition (add Bulkowski's 0-6% and 10-120 bars).
4. **Nison reconciliation (BATCH-3).** B8-R53's bar reversals and the gap/window analogue (R48) join BATCH-3's candle and window ledgers; thresholds for "near the extreme" must match BATCH-3.
5. **Data.** Stage 1 and Stage 2 need only klines, continuousKlines, markPriceKlines and fundingRate, so no download approval is needed for the first tests. The aggTrade check of wick pivots, depth-based levels (T005, T066, T083) and absorption context (T036) need the D19 recording extension. Weekly patterns and the 365-day YearPos feature are limited by short Binance histories; expect INSUFFICIENT DATA cells and report them as such.
6. **ref_sig.** The VOL scaling assumes a typical daily stdev of 2% for the book's stocks. A cheap check (S&P 500 constituents' median daily stdev 1991-2004 from any public source) would firm this up; until then RAW and VOL both run.
7. **Literature.** The skeptic's citations were not re-checked by this writer. Bulkowski's 2009 article on whether chart patterns still work was not retrieved; if the user has it, it would show the author's own out-of-sample decay.
8. **Nothing trades** from this batch before Stage 2 passes the LR 8.3 gate and PAPER. Nothing here changes a user-owned limit, raises risk, or weakens M§24, M§26 or M§55.
