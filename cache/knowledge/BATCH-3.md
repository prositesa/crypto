# Knowledge batch 3: Nison, *Japanese Candlestick Charting Techniques*, judged against our bot

- **Date:** 2026-10-15.
- **Source:** Steve Nison, *Japanese Candlestick Charting Techniques*, 2nd edition, Prentice Hall Press, 2001. About 298 PDF pages in four part files, kept under `.cache/knowledge/sources/batch-3/`:
  - **Part 1** (`...part1-p1-80.pdf`): cover, front matter, printed pp.1-70 (Ch.1-4, Ch.5 up to the abandoned baby). Printed page = PDF page − 11 for pp.23-59 and − 10 for pp.61-70.
  - **Part 2** (`...part2-p80-160.pdf`): printed pp.70-151 (end of Ch.5, Ch.6 more reversal patterns, Ch.7 continuation patterns up to separating lines). Printed = PDF + 69 for PDF 1-10, PDF + 70 for PDF 11-81.
  - **Part 3** (`...part3-p160-240.pdf`): printed pp.151-237 (end of Ch.7, Ch.8 doji, Ch.9 putting it together, Part 2 on convergence, Ch.10-13, Ch.14 oscillators up to MACD).
  - **Part 4** (`...part4-p240-298.pdf`): printed pp.237-299 (end of Ch.14, Ch.15 volume, Ch.16 measured moves, Ch.17 convergence, conclusion, two glossaries, bibliography, index).
  - Each part's first page repeats the previous part's last page. Blank printed pages are missing from the scan. **All page numbers below are the book's printed pages.**
- **How this was made:**
  - Four readers read every page, exhibits and captions included, and listed 287 items (58 + 85 + 58 + 86).
  - A merger turned them into 72 formal rules. Its own note says 66, but the ids add up to 72.
  - A judge gave a verdict for all 287 items and 72 rules.
  - A skeptic gave a verdict for the 72 rules and for 16 items not covered by a rule, searched for systematic tests of candle patterns, read Caginalp & Laurent (1998) in full and re-read the weight-bearing pages.
  - This writer reconciled the two reviews. They disagreed on 13 rules and 6 items (section 3).
  - This writer re-checked printed pp.32, 58, 59 and 129 directly. Finding: the passage on subjectivity and computer recognition is on **p.58**, not p.59 as two notes say.
- **Card file:** `.cache/knowledge/cards-batch-3.json`, 83 cards (section 10).
- **Consistency:**
  - TRIAGE.md (T001-T161) is unchanged; BATCH-1's proposed T162 is unchanged.
  - Proposed new ids, provisional and to be renumbered if batch 2 claims them first: **T163** candlestick pattern family, **T164** window-proxy impulse zones, **T165** measured-move targets and chart-pattern breakouts. Proposed MI feature ids: **MI-F15** candle anatomy and flags, **MI-F16** level memory and convergence.
  - Nothing here changes a user-owned limit, raises risk, or weakens M§24 (exchange-side stops), M§26 (no martingale, no averaging down) or M§55 (NO_TRADE on bad data).
  - Consistent with BATCH-1: MACD is not added (ratia-04), RSI and moving averages stay context (BUC-11), BUC-13/14's negative hammer result is the prior, and the brains' entry role stays take/skip/shrink of validated setups (CHAN2E-01).
  - No file outside `.cache/knowledge/` was edited.
- **Copyright:** every summary is in our own words, with one short quotation in the whole file. Page numbers let the user check the original.

---

## 1. Summary

**The honest bottom line.** This is the classic reference that brought candlestick charts to the West, and it is a good dictionary of pattern definitions. It is **not evidence that any pattern makes money**:
- Every claim rests on charts chosen and annotated after the fact: mostly US stocks and indexes of about 1990-2000, plus some FX, bonds and commodities, on 3-minute to weekly bars.
- It has no counts, base rates, cost analysis or out-of-sample test.
- Nison himself says patterns fail and get missed (p.10), that reading them is subjective (pp.8, 58, 268), and that candles give no price targets (pp.10, 249).
- He relabels non-ideal patterns after the fact (pp.57-58) and closes by promoting his paid services (pp.287-288).

**What the published tests say** (skeptic's search, section 4.4):
- Large tests with cost and data-snooping controls mostly find **no tradable edge**: DJIA and Japanese stocks, intraday DAX and Bund futures, 5-minute Dow stocks, Thai stocks, a daily test of 23 coins.
- The positive results cluster in **confirmed three-bar patterns with 1-3 bar holds** (Caginalp & Laurent 1998; Lu, Chen & Hsu 2015).
- One large crypto study (Moser & Brauneis 2026; hourly spot, many venues; abstract only) reports the harami and the hanging man as informative.
- **Nothing has been tested on Binance perpetuals.** Our prior for candle entries is low, and lowest on 5m and 15m bars.

**The 24/7 finding that shapes every rule.** A continuous Binance kline opens at the first trade after the previous close. So:
- Windows (gaps), star body gaps and "opens beyond the prior high/low" almost never happen. Nison himself notes that intraday windows form almost only between sessions (p.129) and relaxes his star rules where the open is about the prior close (pp.64-66).
- Eleven pattern types that need a true gap are **count-only** (abandoned baby, island, tasuki, separating lines, counterattack lines, upside-gap two crows, side-by-side white lines and others).
- Dark cloud, piercing and the stars are **translated** (a new extreme replaces the opening gap). Each translation is our own hypothesis, never reported as Nison's pattern.
- Structural side effects: on 24/7 bars a harami is almost always opposite-coloured or a doji, and a bullish engulfing reduces to "a white bar closing above the prior black bar's open", which is very common. Selectivity must come from context.

**What we adopt (20 rules).** All are context or risk-lowering, as ADOPT means in TRIAGE:
1. Exact candle measurements and size classes from closed klines (C00), and trend, extension and range context computed only from bars before the pattern (C01).
2. A candle reversal against the major trend may only reduce, exit or tighten, never open (C02). "Reversal" success is measured as trend change against matched controls.
3. Entry vetoes for poor reward-to-risk, late completion and a nearby opposing level (C07). Targets are exit-only (M05).
4. Level memory and a convergence count as features (C08), plus round-number distance (X10).
5. A candle test protocol (C04) and the 24/7 translation with a data-quality check on every literal gap (C06), plus a count-only registry of impossible patterns (NA01).
6. A close-push guard that detects bars painted in their last seconds (C09). Detection only.
7. Descriptive flags: spinning top, doji, high-wave, body and shadow features, exhaustion and first-break flags, inside bar and outside reversal (S01, S02, S04, S12, F01, F02, D07, D11, D12).

**31 Strategy Lab candidates**, all in one candle trial ledger. Tier A: harami (with three-inside), engulfing (with three-outside), hammer and hanging man (confirmed and unconfirmed arms), shooting star and inverted hammer, morning and evening stars. Tiers B and C follow in section 7. None may trade before the full pipeline and PAPER.

**The rest:** 12 rules are already planned, 6 are knowledge only and 3 are rejected. Items: ADOPT 67, ALREADY PLANNED 62, STRATEGY-LAB CANDIDATE 103, KNOWLEDGE ONLY 28, REJECT 27.

---

## ملخص للمستخدم

- قُرئ الكتاب كاملاً بأجزائه الأربعة، صفحة صفحة مع كل الرسوم.
- الكتاب مرجع ممتاز لتعريف أنماط الشموع اليابانية، لكنه لا يقدّم أي دليل إحصائي على الربح. كل الأمثلة رسوم اختيرت بعد وقوعها. ويقول Nison نفسه إن الأنماط تفشل، وإن قراءتها ذاتية، وإنها لا تعطي أهدافاً سعرية.
- الدراسات المنهجية المنشورة على الأسهم والعقود الآجلة وجدت في الغالب أنه لا ربح بعد التكاليف. النتائج الإيجابية قليلة. ودراسة كبيرة واحدة على العملات المشفرة (سوق فوري، شموع ساعة) وجدت إشارة في نمطي الهارامي والرجل المشنوق، ولم نتحقق من تفاصيلها. لم يُختبر أي شيء على عقود Binance الدائمة.
- نتبنّى 20 قاعدة، كلها تضيف سياقاً أو تخفّض المخاطرة فقط:
  1. تعريف الشمعة بالأرقام من الشموع المغلقة فقط.
  2. لا يُفتح مركز عكس الاتجاه الرئيسي بسبب الشموع وحدها. إشارة الانعكاس تُستخدم لتقليل المركز أو إغلاقه أو تضييق الوقف.
  3. رفض الدخول إذا كان العائد مقابل المخاطرة ضعيفاً، أو اكتمل النمط متأخراً، أو كان السعر قرب مستوى معاكس.
  4. الهدف السعري للخروج فقط، ولا يُفتح عنده مركز معاكس.
  5. ذاكرة للمستويات، ومؤشر لتلاقي الإشارات، وكشف دفع الإغلاق المصطنع (كشف فقط، والبوت لا يفعل ذلك أبداً).
  6. بروتوكول اختبار صارم لأنماط الشموع في المختبر.
- سوق Binance يعمل 24 ساعة، فكل شمعة تفتح تقريباً عند إغلاق السابقة. لذلك الفجوات السعرية شبه معدومة. الأنماط التي تحتاج فجوة (مثل الطفل المهجور والجزيرة وخطوط الانفصال) تُعدّ فقط ولا يُتداول بها. أنماط مثل الغطاء السحابي والنجوم تُعاد صياغتها، وتُعامل فرضيات جديدة منّا لا أنماطاً لـ Nison.
- 31 قاعدة مرشحة لمختبر الاستراتيجيات، أولها: الهارامي، والابتلاع، والمطرقة والرجل المشنوق، والشهاب والمطرقة المقلوبة، ونجمتا الصباح والمساء. توقّعنا لنجاحها ضعيف، ولا تتداول قبل اجتياز كل الاختبارات ثم التداول الورقي.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة، ولا شيء يضمن الربح.
- لا يلزمك قرار جديد. يفيد البدء بتسجيل صفقات aggTrade والاهتمام المفتوح (Q7)، وتحميل أرشيف الرموز المشطوبة يحتاج موافقتك ملفاً ملفاً (Q6).

---

## 2. Verdict counts (final)

### 2.1 The 72 formal rules

| Verdict | Shared (C) | Single (S) | Two-bar (D) | Multi-bar (T) | Window (W, NA) | Features (F) | Western (X) | Volume (V) | Targets (M) | Total |
|---|---|---|---|---|---|---|---|---|---|---|
| ADOPT | 8 | 4 | 3 | 0 | 1 | 2 | 1 | 0 | 1 | **20** |
| ALREADY PLANNED | 2 | 0 | 1 | 1 | 0 | 0 | 5 | 3 | 0 | **12** |
| STRATEGY-LAB CANDIDATE | 0 | 7 | 5 | 9 | 2 | 0 | 3 | 1 | 4 | **31** |
| KNOWLEDGE ONLY | 0 | 1 | 1 | 1 | 0 | 0 | 3 | 0 | 0 | **6** |
| REJECT | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | **3** |
| **Total** | **10** | **12** | **12** | **12** | **3** | **2** | **12** | **4** | **5** | **72** |

### 2.2 The 287 reader items

| Verdict | Part 1 | Part 2 | Part 3 | Part 4 | Total |
|---|---|---|---|---|---|
| ADOPT | 15 | 22 | 14 | 16 | **67** |
| ALREADY PLANNED | 14 | 12 | 16 | 20 | **62** |
| STRATEGY-LAB CANDIDATE | 19 | 32 | 21 | 31 | **103** |
| KNOWLEDGE ONLY | 6 | 7 | 4 | 11 | **28** |
| REJECT | 4 | 12 | 3 | 8 | **27** |
| **Total** | **58** | **85** | **58** | **86** | **287** |

An item's verdict is the judge's, changed where the final rule verdict or the skeptic's own item verdict differs (section 3). Items take the verdict of the use they describe: for example, the item "tweezers combined with dark-cloud variations" stays a Lab candidate because its dark-cloud arm is tested, while the tweezers rule itself is already planned.

---

## 3. Where the judge and the skeptic disagreed

### 3.1 Different verdicts (13 rules, 6 items)

| Item | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| NIS-C01 context gates | ADOPT | ALREADY PLANNED | **ADOPT** | TfState already has trend_state. What is new (anchoring at the bar before the pattern to stop leakage, the extension gate, the Caginalp-Laurent trend variant) only removes signals. |
| NIS-X07 oscillator context | ALREADY PLANNED | ADOPT | **ALREADY PLANNED** | RSI is already a pinned context feature (BATCH-1). Stochastics and the MA oscillator count as one family with it; divergence is a small detector on existing pivots. |
| NIS-S11 belt-hold | LAB (Tier 3) | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | On 24/7 bars a shaven open only means price never traded below the prior close, so the rule reduces to "long bar closing near its high", already an S12 feature. Keep the flag, save the trials. |
| NIS-D05 on-neck, in-neck, thrusting | LAB (Tier 3) | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | The book contradicts itself (weak bottom hint in Ch.4, bearish continuation in the glossary). Two opposite hypotheses invite picking the winner. Penetration becomes a D04 stratum. |
| NIS-D08 tweezers | LAB | ALREADY PLANNED | **ALREADY PLANNED** | The equal-high/low flag is T029. Both reviewers test tweezers only as a booster stratum inside partner patterns; a weekly standalone test runs only if pooled n_eff ≥ 300. |
| NIS-D09 counterattack substitute | LAB (Tier 3) | REJECT | **REJECT** | The literal pattern is impossible on continuous bars; the substitute is ours, needs 1m sub-bars, and Nison ranks the original weak. Its early-excursion timing survives as a strength feature. |
| NIS-T10 dumpling top / frypan substitute | LAB (Tier 3) | REJECT | **REJECT** | The judge allowed it only as a filter on M01 after M01 passes. The substitute is ours and duplicates the box breakout. |
| NIS-T12 high/low-price gapping plays | LAB (in the M03/M01 ledger) | ALREADY PLANNED | **ALREADY PLANNED** | The 24/7 version is the planned `compress_exp` / `trend_cont` setups. It is one counted parameterisation there, attributed by the rule T12 > M03 > M01. |
| NIS-X04 trend lines | ADOPT (feature) | LAB (low priority) | **LAB, Tier C** | Many degrees of freedom and a strong pull toward after-the-fact stories. Lines reach the brains only after the C08 ablation shows value, the same treatment the judge gave Fibonacci levels. |
| NIS-X05 Fibonacci retracements | LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | Both allow only one counted slot in the C08 ablation. Gurrib et al. (2022) found weak results on crypto. |
| NIS-X08 MACD as lagging confirmation | LAB (ablation) | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | "Candles lead MACD" is true by construction. The ablation spends trials and cannot inform a candle rule. MACD stays out (BATCH-1 ratia-04). |
| NIS-X12 oscillator reset through time | LAB | KNOWLEDGE ONLY | **KNOWLEDGE ONLY** | One chart. Kept as a stratum inside the gapping-play family tests. |
| NIS-NA01 not-applicable registry | REJECT | ADOPT | **ADOPT (registry); every listed pattern REJECT** | The judge rejected the patterns and the skeptic adopted the count-only registry. Both hold: counting is a risk-lowering data check, and none of the listed patterns may trade. |
| NIS1-002 "candles signal turns earlier" | KNOWLEDGE ONLY | REJECT | **REJECT** | Its only use would be as evidence, and it has none. Precedent: BATCH-1 CHAN2E-05. |
| NIS1-007 open and close as emotional prices | ALREADY PLANNED | KNOWLEDGE ONLY | **ALREADY PLANNED** | The actionable part (evaluate on closed klines) is planned. Whether some boundaries carry extra weight is measured under C09 and C04. Precedent: BATCH-1 BUC-37. |
| NIS1-057 "ageless, all markets and time frames" | KNOWLEDGE ONLY | REJECT | **REJECT** | An authority claim from a seller of seminars, contradicted by published tests. |
| B3P2-14 Nison's strength ranking (p.81) | KNOWLEDGE ONLY | REJECT | **REJECT** | No counts behind it, and Bulkowski's statistics rank patterns differently. The test order now comes from the literature (section 7). |
| B3P2-53 success label for continuation patterns | ADOPT | KNOWLEDGE ONLY | **ADOPT** | A label definition is a measurement. It is adopted inside C04 and is not yet in any project document. |
| N3-17 Nison's two-source rule | ALREADY PLANNED | KNOWLEDGE ONLY | **ALREADY PLANNED** | Same use either way: a closed pattern registry, which is the LR pre-registration and trial ledger. |

### 3.2 Same verdict, different detail (all adopted)
- **S08 hanging man.** The skeptic adds an **unconfirmed** arm, because the one large crypto study reports the unconfirmed TA-Lib hanging man as bearish. Both arms are tested.
- **C02 trend-change label.** The skeptic notes that "trend change, sideways included" succeeds about half the time by chance. It is used only as lift over matched controls.
- **C04 protocol.** The skeptic's additions are adopted: timestamp-clustered effective sample size, market-adjusted returns, a regime split, holding-rule arms (the Caginalp-Laurent exit and a fixed horizon), two-sided reporting, a TA-Lib reference arm and the break-even cost.
- **Test order.** The judge put D03/D04, T11 and W02 in Tier 1. The skeptic ordered by literature and sample size. The final order (section 7) follows the skeptic: D03/D04 and T11 move to Tier B, W02 to Tier C.
- **The judge's corrections** are all adopted: a zero-volume bar is a liquidity matter, not NO_TRADE (C00); stop backtests use the live workingType MARK_PRICE, and GTX cannot also be GTD (C03); delisted-symbol history needs Q6 approval (C04); veto keys are policy, not user limits (C07); 1s sub-bars only where the interval is served (C09); the data-quality step reuses MI-Q02 and MI-Q05 (C06).

---

## 4. The document and its evidence quality

### 4.1 What it is
- The second edition (2001) of the book that, by Nison's account, introduced candlestick charting to Western traders (first edition 1991).
- **Part 1 (Basics):** history (Munehisa Homma, the Dojima rice exchange), how a candle is drawn, single-line and two- and three-candle reversal patterns, continuation patterns, and a chapter on the doji.
- **Part 2 (Convergence):** candles combined with Western tools (trend lines, springs and upthrusts, change of polarity, retracements, moving averages, oscillators, volume, measured moves) and the idea that several signals at one price raise the odds of a turn.
- **Back matter:** a candle glossary with drawings, a Western glossary, a bibliography of Japanese charting books and Western classics, and pages promoting the author's company.

### 4.2 Evidence quality: VERY LOW as trading evidence (expert opinion; useful as a dictionary)
- Hundreds of chart exhibits: US stocks and indexes of about 1990-2000, the NASDAQ-100 trust, Treasury bond, crude oil, natural gas, soybean oil, platinum, silver, sugar, orange juice and cotton futures, the yen, Deutsche mark, pound and euro. Bars from 3 minutes to weekly.
- **No counts, hit rates, returns, sample sizes, costs or out-of-sample tests anywhere.** A few failures are shown, but the examples were chosen to illustrate.
- **Subjectivity, admitted.** The drawings are idealised and variations still count (p.8). Definitions were chosen by reasoning about which should forecast better (pp.8-9). On p.58 Nison counts two non-classic patterns as dark-cloud covers and writes that "it is this subjectivity that makes computer recognition of candle patterns so difficult". Several definitions are loosened after the fact: a nearly equal close is accepted, a small body is treated as a doji.
- **Single-source content.** The tri-star rests on one trader's word, an exception to Nison's own two-source rule (p.170).
- **Commercial interest.** The book closes by promoting seminars, videos and advisory services (pp.287-288). The bibliography cites no statistical study of candles, not even the supportive Caginalp & Laurent (1998).
- **Internal slips** (none changes a rule): "April 17" for a May date (Exh. 7.20); "September 26" for an October gap (Exh. 6.58); "September 22" for Feb 22 (p.255); "ascending triangle projection" for a descending one (p.262); crude prices on p.216 that do not fit the chart scale; Exh. 16.2's scale reads ten times the text values; the MA oscillator's sign is described two ways (p.229); rising-three-methods containment differs between p.142 and Exh. 7.24; on-neck/in-neck/thrusting mean different things in Ch.4 and the glossary.
- **Grade:** about 1 out of 5 as evidence of profit. The definitions themselves are the standard reference and are used as such.

### 4.3 Nison's own cautions about context and confirmation (each built into a rule)
1. **Candles give no price targets.** Targets come from Western tools (pp.10, 182-184, 249). → C03, M05.
2. **A "reversal" means the trend changes, often to sideways.** It is a brake light, not reverse gear (pp.31-32, 85; glossary p.283). → C02 label.
3. **Open new positions only in the direction of the major trend.** A top pattern in a bull market means selling longs, not shorting (p.32, re-checked; p.268). → C02 gate.
4. **A signal exists only at the close** (p.10). → C03.
5. **Levels break on closes, not intraday pokes** (p.9 and throughout). → C05.
6. **Check reward to risk first.** Multi-candle patterns complete late and long candles put the stop far away (pp.36-37, 64, 97, 143, 268). → C07.
7. **Location matters more than the pattern.** Do not buy a bullish signal under resistance (pp.147-148, 151, 175). → C07.
8. **The hanging man and the inverted hammer need confirmation** (pp.38-42, 77-79). A shallow piercing pattern needs a higher close (p.59, re-checked). → S08, S10, D04.
9. **Doji matter less in declines, inside a box, and where doji are common** (pp.155-158, 165-166). → S02.
10. **A window outranks a single candle** (pp.129-131, re-checked; p.141). → W01/W02.
11. **Convergence raises the odds of a turn, never its size** (pp.93, 263). → C08.
12. **What works differs by market; learn your own** (p.10; pp.157-158). → C04 per contract family.
13. **Not every turn is signalled by a candle** (p.251). → exchange-side stops always (M§24).
14. **Accept a pattern only from two independent sources** (p.170). → the closed pattern registry and trial ledger.

### 4.4 What systematic tests found (skeptic's search; this writer did not re-check these)

| Study | Data and method | Finding | How it was checked |
|---|---|---|---|
| Caginalp & Laurent 1998, *Applied Mathematical Finance* 5:181-205 | S&P 500 stocks Jan 1992-Jun 1996 and 54 closed-end funds; 8 three-day patterns (three white soldiers, three black crows, three inside/outside up/down, morning/evening star) | Down-to-up patterns followed by a higher price about 71-74% of the time against a 45% base rate; about 0.9% per roughly 2-day long trade, before costs | Read in full. Survivorship (1996 list applied back to 1992), a bull market, correlated stocks; the authors cut their own Z from 36 to about 6.6 |
| Marshall, Young & Rose 2006, *J. Banking & Finance* 30(8):2303-2323 | DJIA stocks 1992-2002, 28 signals, random-OHLC bootstrap, 10-day hold | No value | Companion-paper summary |
| Marshall, Young & Cahan 2008, *Rev. Quant. Finance & Accounting* 31(2):191-207 | Japanese stocks 1975-2004 | Not profitable | Summary |
| Lu, Shiu & Liu 2012, *Rev. Financial Economics* 21(2):63-68 | Taiwan 50 stocks 2002-2008 | Three bullish two-day patterns profitable | Cost treatment UNVERIFIED |
| Lu, Chen & Hsu 2015, *J. Banking & Finance* 61:172-183 | DJIA stocks | Eight three-day patterns profitable after 0.5% costs and a data-snooping adjustment with the Caginalp-Laurent exit; not with a 10-day exit; the trend definition hardly mattered | Working-paper abstract |
| Lu & Hsu 2016, *Applied Economics* 48(35):3345-3354 | DJIA one-day patterns 1974-2009 | More predictive after 1992; some profitable | Abstract |
| Tharavanij et al. 2017, *SAGE Open* 7(4) | Thai SET50 stocks 2006-2016 | Mostly not significant; RSI, %D or MFI filters did not help | Summary |
| Detollenaere & Mazza 2012 (working paper) | 81 Euronext Paris stocks | Hammer-like and doji candles did not forecast returns; market impact was lower at doji | Working paper; the 2014 journal version not checked |
| Horton 2009, *QREF* 49(2):283-294 | n/a | n/a | Bibliographic data only; findings UNVERIFIED |
| Fock, Klein & Zwergel 2005, *J. Derivatives* 13(1):28-40 | Intraday DAX and Bund futures 2002-2003 | Poor even before costs; mostly no better than random trades | Summary |
| Duvinage, Mazza & Petitjean 2013, *Quantitative Finance* 13(7):1059-1070 | 83 rules on 5-minute Dow-30 stocks, Apr 2010-Apr 2011 | About a third beat buy-and-hold before costs; none survived costs plus SSPA data-snooping control | Summary |
| Ho, Chan, Pan & Li 2021, IEEE BigData pp.4566-4569 | 68 patterns, daily, top 23 coins | Of little use | Summary |
| Cohen 2021, *RQFA* 57(3):1155-1167 | BTC 2012-2020 | Engulfing profit factor 3.54; "reversed" harami and kicker profitable | Abstract: in-sample, no costs shown, patterns optimised on the same data |
| Moser & Brauneis 2026, *Int. Rev. Economics & Finance* | Hourly, Jul 2018-Jan 2022, about 400 coins, 2000 pairs, 36 venues; 55 TA-Lib reversal patterns; stepwise SPA | Bullish harami and Hikkake followed by significant gains; bearish harami and hanging man by declines; robust across subsets | Abstract only. Costs, effect size and venue liquidity UNVERIFIED; spot, not Binance perpetuals |
| Broader crypto TA | Hudson & Urquhart 2021 (*Annals of OR* 297); Anghel 2021 (*FRL* 39); Grobys, Ahmed & Sapkota 2020 (*FRL* 32); Detzel et al. 2021 (*Financial Management*) | Many rules predictive in-sample but no out-of-sample BTC predictability (H&U); excess returns rare after data snooping and frictions (Anghel); some MA rules work on coins other than BTC (Grobys); price-to-MA ratios forecast BTC out of sample (Detzel) | Summaries |
| Practitioner statistics | Bulkowski, US stocks, in-sample, no costs | Hammer reverses 60% of the time; bullish engulfing 63% but short-lived; bearish engulfing 79% but ranks 91st of 103 on the trend after the breakout | Summary |

**Reading.** Most cost- and snooping-controlled tests find nothing. The positives are concentrated in confirmed three-bar patterns, short holds and the Caginalp-Laurent exit, and in crypto point to the harami and the hanging man. Our Binance perpetual round trip costs about 15 bps before funding (5 bps taker fee per side plus about 2.4 bps half-spread per side on the median perpetual). That is the hurdle every candle rule must clear.

---

## 5. The 72 formal rules

Exact definitions of every Lab candidate are in section 7; shared thresholds are in section 7.0. "T163" etc. are the proposed TRIAGE ids. "Skeptic's warning" is the main reason not to over-trust the rule.

### 5.1 Shared rules (C)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-C00 | Candle primitives, size classes, data hygiene (pp.23-27, 155-157, 173-174; glossary pp.269-277) | ADOPT | Phase 10, proposed MI-F15; data quality via MI-Q02/MI-Q05 (Phase 3) | Implement §7.0 exactly; versioned thresholds frozen before any backtest; add a TA-Lib-equivalent reference definition set | Only the hammer shadow (2-3x the body) has a number in the book; every other threshold is ours. A zero-volume bar is a liquidity matter (MI-F14), not NO_TRADE |
| NIS-C01 | Trend, extension and range context computed before the pattern (pp.9, 33, 38-39, 67-68, 134, 165-168, 250) | ADOPT | Phase 10 context fields on MI-F01/TfState | T1 primary; T2, T3 and the Caginalp-Laurent T4 counted; a pattern failing its gate is discarded, never relabelled | No study shows the trend gate helps; report lift against an ungated arm; pivots only after confirmation |
| NIS-C02 | Major-trend gate; "reversal" means trend change (pp.31-32, 85, 158-159, 268; glossary p.283) | ADOPT | Phase 10/11 plan validator; Phase 12/15 labels | A candle-only OPEN against the higher-timeframe trend is refused; counter-trend candles may reduce, exit or tighten; TC label as lift only; rules that open positions also need the tradable label | TC succeeds about half the time by chance; never report raw TC or "reversal rate" figures |
| NIS-C03 | Signal at the close; entry modes A/B/C; stops; costs (pp.10, 36-37, 64, 68-69, 249, 268) | ALREADY PLANNED | LR 6.1/6.4, T012, T039, M§24, Phase 4 sizing | Modes B and C are new grammar primitives (a human-approved release) | Mode-B limits fill most often when the pattern is failing; stop backtests use MARK_PRICE; GTX cannot be GTD, so the engine cancels unfilled limits |
| NIS-C04 | Standard test protocol for candle rules (pp.10, 157-158, 170, 268; the protocol is ours) | ADOPT | Phase 12/15; one candle family ledger (T163) | §7.0 protocol including the skeptic's additions; known-null canary first | SURVIVORSHIP_RISK until delisted history is loaded; apply the 300-event floor to n_eff, not the raw count |
| NIS-C05 | Close-based level states: test, break, failed break, valid break (pp.9, 49, 52, 126, 136, 141, 200-202, 237-265) | ALREADY PLANNED | MI-DET02 semantics extended to candle levels (Phase 10) | Log test counts as a feature; close-based vs intrabar break is one counted trial | A close-based invalidation lets a bar run against us; the exchange hard stop stays and takes priority |
| NIS-C06 | 24/7 translation of gap clauses; literal windows go to a data check first (pp.64-66, 127-129, 228) | ADOPT | Phase 12 descriptive pre-step; Phase 3 MI-Q02/MI-Q05; M§55 | Measure the gap distribution before any star or window test; label every translation as ours | A small gap on a thin symbol is not a data error; check aggTrades or REST before declaring NO_TRADE |
| NIS-C07 | Reward-to-risk, late-completion and location vetoes (pp.36-37, 53, 64, 97, 139, 143-148, 175, 187-188, 268) | ADOPT | Phase 10 Opportunity vetoes; Phase 15 spec gate | rr_min 1.5, sd_max 2 ATR, k_loc 0.5 ATR, broken-level block; vetoes never block exits; log the veto rate and counterfactual outcomes (M§31) | The keys are policy, not new user limits, and counted trials; a dense level memory could veto almost everything |
| NIS-C08 | Level memory, cluster strength CS, convergence count CONV (pp.75-77, 93, 113-114, 182-191, 263-267) | ADOPT | Phase 10, proposed MI-F16; feeds T059 | CS and CONV are features; equal-weight count as baseline; weights stay zero until calibrated (M§72) | With eight families and a quarter-ATR band most prices sit near something; measure how often CONV ≥ 2 occurs before trusting it |
| NIS-C09 | Close-push guard: "night attack" and "morning attack" detection (p.29; glossary pp.273-274) | ADOPT | Phase 10 after the D19 aggTrade extension | Flag CLOSE_PUSH bars; close-dependent patterns on them need one more confirming close | Detection only (REJECT-MANIPULATION); thresholds untested; report flag and false-positive rates first |

### 5.2 Single-line rules (S)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-S01 | Spinning top / small-body warning state (pp.26-28, 37, 41, 85, 92) | ADOPT | MI-F15 | WARN and TREND_NEUTRAL flags; automatic tightening only after a stage-2 overlay test | Nison calls one spinning top a tentative clue; overlaps T074 and MI-F01 bandwidth |
| NIS-S02 | Doji: near-doji acceptance, rarity, northern vs southern (pp.26-27, 155-158, 165-169, 245) | ADOPT | MI-F15; asymmetry test in Phase 15 | Publish the state; the top-vs-bottom claim and the rarity filter are counted strata | Doji did not forecast returns in Paris stocks (Detollenaere & Mazza); quiet periods make noise doji on 1m-5m |
| NIS-S03 | Doji after a tall white candle / at a new high close (pp.158-161, 167, 169-170, 178-179) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2: exit overlay first, short only in MAJ_DN | Three charts; general doji results are negative |
| NIS-S04 | High-wave candle, long-legged doji, rickshaw man (pp.71, 161-165, 239, 253, 265) | ADOPT | MI-F15 | Feature; the entry block stays off until tested | Wide-range bars cluster in liquidation cascades (T011), where fills are worst |
| NIS-S05 | Gravestone doji (pp.75, 162-164) | STRATEGY-LAB CANDIDATE | Arm of S09 in T163 | Zero-body arm against small-body stars | Rare; "more bearish" is an assertion |
| NIS-S06 | Dragonfly doji (pp.162, 164-165, 177, 190) | STRATEGY-LAB CANDIDATE | Arm of S07 in T163 | Acts only at a known support | Rare; pool and use n_eff |
| NIS-S07 | Hammer (pp.32-38, 173-175, 242-243) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1 | BATCH-1 hammer rules lost even with zero fees; Marshall et al. found no value; long shadows push stops past the C07 limit |
| NIS-S08 | Hanging man (pp.33-34, 38-42, 87, 91, 232-233, 251) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1: confirmed and unconfirmed arms; exit overlay first | Events cluster in bull runs, so use market-adjusted returns and a regime split |
| NIS-S09 | Shooting star (pp.74-77, 174-175, 190-191, 259, 265) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1: exit overlay first; short arm counted | Weak or negative evidence; Nison ranks it below the engulfing and the evening star |
| NIS-S10 | Inverted hammer, confirmation required (pp.77-79, 178, 196, 259) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1 | Two charts; confirmation costs a bar |
| NIS-S11 | Belt-hold lines (pp.93-95) | KNOWLEDGE ONLY | Shaven-open flag inside S12 | No separate test | On 24/7 bars a shaven open says little; a separate test only adds trials |
| NIS-S12 | Body-size momentum and extension features; blow-off labels (pp.26-27, 69; glossary pp.279, 282) | ADOPT | MI-F15 | Keep a feature only if permutation importance beats MI-F01 out of sample | A blow-off or climax label used in real time is look-ahead |

### 5.3 Two-line rules (D)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-D01 | Bullish engulfing (pp.42-47, 177, 187-188, 228, 247) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1 with the three-outside-up arm | Very common on 24/7 bars; do not adopt Cohen's in-sample strength threshold |
| NIS-D02 | Bearish engulfing (pp.42-49, 59, 67-68, 247, 254-255) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1: exit overlay first | Bulkowski: frequent reversal but ranks 91st of 103 on follow-through; bearish signals drowned by bull drift |
| NIS-D03 | Dark-cloud cover, 24/7 translation (pp.8-9, 49-54, 57-58, 88, 177) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2 | A new hypothesis, never "Nison's dark cloud"; count how often H2 > H1 first |
| NIS-D04 | Piercing pattern, 24/7 translation (pp.55-57, 88, 177, 260) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2 with penetration strata | A new hypothesis; the midpoint rule is convention, not an estimate |
| NIS-D05 | On-neck, in-neck, thrusting lines (pp.55-56, 59; glossary pp.273-276) | KNOWLEDGE ONLY | Penetration stratum inside D04 | Report D04 by penetration tercile | The book contradicts itself; on 24/7 bars the neck class is nearly empty |
| NIS-D06 | Harami and harami cross (pp.81-87, 122, 175-177, 198-199) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1 with the three-inside arm | On 24/7 bars a contained body is almost always opposite-coloured or a doji; do not import Moser & Brauneis's sign without our own test |
| NIS-D07 | Inside session, range-based, kept apart from the harami (pp.82-83; glossary p.281) | ADOPT | MI-F15 | Separate flag; "inside bar + false break" (Hikkake) is one counted variant in the FAILED_BREAKOUT family | Descriptive only, never a trigger on its own |
| NIS-D08 | Tweezers top and bottom (pp.87-93; glossary p.277) | ALREADY PLANNED | T029 equal-high/low flags | Booster stratum on partner patterns; weekly standalone only if pooled n_eff ≥ 300 | Equality must be tick-aware |
| NIS-D09 | Counterattack lines, intrabar substitute (pp.109-113) | REJECT | Literal form counted under NA01 | Early-excursion timing kept as a strength feature for S05-S07 | Our own invention, very low prior |
| NIS-D10 | Separating lines, substitute (pp.150-153) | REJECT | Literal form counted under NA01 | None | Overlaps the bullish engulfing; Nison's own example failed at resistance |
| NIS-D11 | Outside reversal and reversal session (pp.43, 48; glossary p.282) | ADOPT | MI-F15 | Overlap flag for de-duplication; never required by D01/D02 | Descriptive only |
| NIS-D12 | Failed follow-through: long body then small body (p.41) | ADOPT | MI-F15 | Context; enters a score only after measured lift | One chart; overlaps S01/S12 |

### 5.4 Multi-line rules (T)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-T01 | Morning star and morning doji star, 24/7 translation (pp.61-68, 70-72, 134) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1 | Caginalp & Laurent's evidence used stocks with real gaps; completes late (C07) |
| NIS-T02 | Evening star and evening doji star, 24/7 translation (pp.66-72, 239, 251, 259) | STRATEGY-LAB CANDIDATE | Phase 15 Tier A, T163 | §7.1: exit overlay first | Use market-adjusted returns; the ideal "no bodies touching" form cannot occur |
| NIS-T03 | Three black crows (pp.97-99, 143-144) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2: short on 4h/1d, exit overlay below | Very late: Nison's own example had already given up much of the move |
| NIS-T04 | Three white soldiers with the soldier-pullback entry (pp.99-102, 126) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2: pullback plan primary | The supporting evidence comes from a bull market with survivorship |
| NIS-T05 | Advance block and stalled pattern, exit-only (pp.99-103) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B overlay, T163 | §7.2; never a short | Tightening adds turnover and whipsaw cost |
| NIS-T06 | Tri-star (pp.166, 170-171) | KNOWLEDGE ONLY | Count only, in the C06 report | Informational flag | Single source; never let the brains cite it |
| NIS-T07 | Three mountain top, three Buddha (head and shoulders), double top (pp.103-108; glossary pp.275-276, 281) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T165, pooled | §7.3 | Pivot confirmation is a leakage risk; few events per symbol |
| NIS-T08 | Three river bottom, inverted three Buddha, double bottom (pp.104, 107-109) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T165, pooled | §7.3 | Same as T07 |
| NIS-T09 | Tower top and tower bottom (pp.119-124) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T163 | §7.3 | Many free parameters; completes late |
| NIS-T10 | Dumpling top and frypan bottom, substitute (pp.114-119, 188-189) | REJECT | The breakout part is M01; the literal form counted under NA01 | None | Ours, subjective, duplicates M01 |
| NIS-T11 | Rising and falling three methods (pp.142-150, 175-179) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T163 | §7.2: loose and strict containment | The book is inconsistent on containment; completes late |
| NIS-T12 | High- and low-price gapping plays, 24/7 = consolidation breakout (pp.136-139, 153) | ALREADY PLANNED | `compress_exp` / `trend_cont` setups; VOL_COMPRESSION_EXPANSION and TREND_CONTINUATION families | One counted parameterisation; attribution T12 > M03 > M01 | Do not open a new family |

### 5.5 Window rules (W) and the not-applicable registry (NA)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-W01 | Literal windows: zone, close-based break, precedence, stack, trailing (pp.96-97, 126-141, 244-245, 258-265) | STRATEGY-LAB CANDIDATE (conditional) | Phase 15, T164 | §7.3; only where a family has ≥ 300 data-checked windows per timeframe | Never treat a data hole as a window |
| NIS-W02 | Window proxies: 3-bar imbalance and displacement-bar zones (ours) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T164 | §7.3 | Our hypothesis, close to the practitioner "fair value gap"; no academic test found |
| NIS-NA01 | Registry of patterns that need a true gap (pp.70-74, 95-97, 131-141, 150-153; glossary pp.269-277, 281) | ADOPT (count-only registry); listed patterns REJECT | Phase 10 counter; C06 report | Count by family, timeframe and year; every hit goes through the data check | Reopen a pattern only on ≥ 300 data-checked occurrences in one family |

### 5.6 Feature rules (F)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-F01 | Shadow clusters: rejection overhead, support below (pp.45-48, 75, 91-92, 98-103, 116-119, 174-178, 247-248) | ADOPT | MI-F15; deposits for C08 | Context; tightening only after an overlay test | One shadow never changes the state |
| NIS-F02 | Rally-exhaustion and first-break flags (pp.40-41, 160; glossary pp.279, 282) | ADOPT | MI-F15 | Boosts a pattern score only after measured interaction lift | Overlaps `mom_exh`; de-duplicate |

### 5.7 Western-tool rules (X)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-X01 | Horizontal zones and change of polarity (pp.107, 109, 150, 205-211, 252-262) | ALREADY PLANNED | `reclaim_rej`; SUPPORT_RECLAIM / RESISTANCE_REJECTION | Candle-confirmed retest as a counted trigger variant | Nison's "works everywhere" is unsupported; zone width and touch count are trials |
| NIS-X02 | Spring and upthrust; failed new extremes (pp.55-57, 65, 72, 98, 144, 199-205; glossary p.283) | ALREADY PLANNED | T029; `sweep_rev`, `failed_brk`; LIQUIDITY_SWEEP_REVERSAL / FAILED_BREAKOUT | Volume filter (light break, heavy reclaim) and targets as counted variants; fade vs follow | Osler (2003): stops cluster beyond round numbers and trends accelerate through them; the bot reacts after others' sweeps and never causes one |
| NIS-X03 | Breakout validity; failed-pattern breakouts (pp.48-49, 54, 200-202, 248, 254-255) | ALREADY PLANNED | MI-DET02; FAILED_BREAKOUT | "Close above a bearish pattern's resistance" as a counted variant | Do not double-count it with box breakouts |
| NIS-X04 | Trend lines through shadow extremes (pp.179, 193-199, 265; glossary pp.282-283) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T165; then a C08 family | §7.3: test against random lines before any brain use | Many degrees of freedom; pivots are known only k bars later |
| NIS-X05 | Fibonacci retracement zones with candle confirmation (pp.213-216, 257) | KNOWLEDGE ONLY | One counted slot in the C08 ablation | Never acted on alone | Gurrib, Nourani & Bhaskaran (2022): low Sharpe, worse on crypto |
| NIS-X06 | Candles at moving averages; close-through rule (pp.217-224) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T163 | §7.3 | Crypto MA evidence is about trend following, not bounces, and is mixed |
| NIS-X07 | Oscillator context: RSI, stochastics, MA oscillator, divergence (pp.9, 225-237, 265) | ALREADY PLANNED | MI-F01 (RSI); stochastics and MAO as one family with it | Oscillator states arm a setup, never trigger; price structure overrides them | Indicator filters did not improve candle patterns (Tharavanij et al. 2017) |
| NIS-X08 | MACD as lagging confirmation (pp.3-4, 237-239) | KNOWLEDGE ONLY | None | No MACD confirmation in candle rules | The lead is mechanical, so it is not evidence for candles |
| NIS-X09 | Long exit: overbought plus a confirmed bearish candle, window precedence (pp.59, 136-139, 231-233) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B overlay, T163 | §7.2 | The fixed exchange-side stop stays (T006); evidence is one annotated chart |
| NIS-X10 | Round-number levels (pp.71-72) | ADOPT | MI-F16; one C08 family | Feature; test both the bounce and the acceleration reading | Urquhart (2017): BTC prices cluster at round numbers but show no return pattern after them |
| NIS-X11 | Multi-timeframe confirmation (pp.264-265) | ALREADY PLANNED | MI 5.2 CONTEXT/SETUP/TRIGGER layers and `alignment_score` | MTF_CONFIRM as a pattern stratum | Never read a partial higher-timeframe bar; one event on two timeframes counts once |
| NIS-X12 | Oscillator reset through time (pp.136-139) | KNOWLEDGE ONLY | Stratum inside the T12 family tests | None | One chart |

### 5.8 Volume rules (V)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-V01 | Relative volume; two- and three-candle volume profiles (pp.67, 145-146, 241-247) | ALREADY PLANNED | MI-F02; T008 hour-of-week profile | Add VREF_how and VP2 as strata; OI and liquidation interactions after D19 | Binance volume is only its own share of crypto volume; compare a symbol only with itself |
| NIS-V02 | Entry choice for a high-volume hammer (pp.36-37, 242-243) | STRATEGY-LAB CANDIDATE | Arm of S07 | §7.1 | Report fill rate and missed-move cost |
| NIS-V03 | High-volume doji or spinning top (pp.243-247) | ALREADY PLANNED | T058 effort versus result | One module for both | Such bars can also come before breakouts (Karpoff 1987) |
| NIS-V04 | Volume on breakouts, long white candles and windows (pp.241, 244-245, 248) | ALREADY PLANNED | MI-DET02 volume ratio; `brk_vol` | The low-volume size multiplier is a counted variant before it is enabled | A size reducer can still lower expectancy; measure it |

### 5.9 Measured-move and target rules (M)

| Rule | What it is (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS-M01 | Box range and breakout target (pp.250-255) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B; breakout family, ledger shared with T162 and `brk_vol` (T165) | §7.2: target-exit variant | Nison's examples overshot their targets |
| NIS-M02 | Swing target: next leg at least the first (pp.255-258) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T165 | §7.3 | One chart; needs leak-free zigzag confirmation |
| NIS-M03 | Flags and pennants with Nison's conservative target (pp.255-260) | STRATEGY-LAB CANDIDATE | Phase 15 Tier B, T165 | §7.2 | Selected examples; compare on expectancy, not hit rate |
| NIS-M04 | Ascending and descending triangles (pp.260-262) | STRATEGY-LAB CANDIDATE | Phase 15 Tier C, T165 | §7.3 | One 5-minute chart; the text mislabels the triangle |
| NIS-M05 | Targets are exit-only zones; take-profit in front of the level (pp.201, 203-204, 250, 252, 256-259) | ADOPT | Plan validator; LR 6.4 fills | A target never opens a counter-position; take-profit limits fill only on trade-through | Scale-out levels are counted trials |

---

## 6. Item tables (all 287 reader items)

"Home" is the formal rule or project component that carries the item. "How to use" is short because the rule (section 5) and the exact Lab rule (section 7) carry the detail.

### 6.1 Part 1: printed pp.1-70 (58 items)

| ID | Item (pages) | Verdict | Home | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NIS1-001 | Candle anatomy: body, shadows, colour, shaven head/bottom (pp.23-26) | ADOPT | C00 | Primitives from closed klines only | A zero-volume bar voids its pattern, not the symbol |
| NIS1-002 | Candles add signals and lead bar charts (pp.3-4, 23) | REJECT | none | Never cite "candles lead" as fact | No numbers; the false-alarm rate of an earlier signal is unknown |
| NIS1-003 | Body size and colour as momentum (pp.26-27, 69) | ADOPT | S12 | Body-ratio and body-slope features | Probably redundant with MI-F01 momentum |
| NIS1-004 | Spinning top (pp.26-28) | ADOPT | S01 | Warning state only | One spinning top is a tentative clue |
| NIS1-005 | Doji (pp.26-27, 44-45, 67) | ADOPT | S02, C00 | Relative doji test with an ATR range floor | Meaningless on doji-rich thin symbols |
| NIS1-006 | Small bodies at new highs near resistance (pp.28, 37) | ADOPT | S01, C08 | Caution feature, never an entry | Two examples |
| NIS1-007 | Open and close as the emotional prices (pp.28-29) | ALREADY PLANNED | MI-DET01; C09 | Evaluate on closed klines | A 24/7 open carries no overnight news; special boundaries UNVERIFIED |
| NIS1-008 | Night attack and morning attack (p.29) | ADOPT | C09 | Detect last-seconds pushes; downgrade close-dependent patterns | Detection only; thresholds untested |
| NIS1-009 | Pattern names carry emotion (p.29) | KNOWLEDGE ONLY | none | None | No trading content |
| NIS1-010 | Drawings are idealised; matching is subjective (p.8) | ALREADY PLANNED | M§36; LR trial ledger | Freeze every tolerance before testing | Nison's examples are curated |
| NIS1-011 | Prefer the stricter definition (pp.8-9) | ALREADY PLANNED | LR pre-registration; C06 | Strict primary, relaxations counted | Strict opening gaps rarely occur on 24/7 bars |
| NIS1-012 | "Surpassed" means on a close (pp.9, 49, 52) | ALREADY PLANNED | C05; MI-DET02 | Close-based pattern state | The exchange stop stays intrabar (M§24) |
| NIS1-013 | Oscillator to judge a high- or low-price area (p.9) | ADOPT | C01 EXT gates | Pre-registered gate inside specs | Gate thresholds are counted trials |
| NIS1-014 | Patterns work differently per market (p.10) | ALREADY PLANNED | C04; LR V4/V5 | Report per contract family and timeframe | Multiple-testing control across the ledger |
| NIS1-015 | A signal exists only after the close (p.10) | ALREADY PLANNED | C03; LR 6.1/6.4 | Mode A at the next open | "Anticipating the close" reads an open bar; not adopted |
| NIS1-016 | No targets; fallible; not a system (pp.10, 47) | ALREADY PLANNED | C03, M05; Phase 4 | Targets and size from other modules | None |
| NIS1-017 | The Chicago rain story (pp.11-12) | KNOWLEDGE ONLY | none | None | Anecdote |
| NIS1-018 | Real money breeds emotion; stops impose discipline (p.12) | ALREADY PLANNED | M§24; Phase 4; M§37 | None new | Paper fills differ from live fills |
| NIS1-019 | Hoping a losing position recovers (p.12) | ALREADY PLANNED | M§26; RK-54/55 | Brains cannot move stops or extend a losing plan | None |
| NIS1-020 | Why technicals matter (p.13) | KNOWLEDGE ONLY | none | Watched levels may serve as crowd features | Arguments, not evidence |
| NIS1-021 | Homma's 100 straight winning trades (pp.15-19) | REJECT | none | Never cite | Unverifiable legend; his edge was information and speed |
| NIS1-022 | Dojima history; cornering punished (pp.17-18) | KNOWLEDGE ONLY | none | Manipulation is detect-only | History |
| NIS1-023 | A reversal pattern means trend change (pp.31-32) | ADOPT | C02 label | Reduce, tighten or stop adding first | The TC base rate is high; use lift only |
| NIS1-024 | Open new positions only with the major trend (p.32) | ADOPT | C02 gate | Counter-trend candles may only reduce or exit | The higher-timeframe trend definition is a parameter |
| NIS1-025 | Umbrella-line criteria (pp.32-34) | STRATEGY-LAB CANDIDATE | S07, S08 | UMBRELLA shape (§7.0) | The shape has no direction without context |
| NIS1-026 | Hammer (pp.33-38, 40) | STRATEGY-LAB CANDIDATE | S07 | Tier A | Low prior (BATCH-1 BUC-14); wide stops |
| NIS1-027 | Hammer risk/reward: buy inside the lower shadow (pp.36-37) | STRATEGY-LAB CANDIDATE | C03 mode B; V02 | Entry-mode arms | Mode-B fills are adversely selected |
| NIS1-028 | A price that proves you wrong (pp.37-38) | ALREADY PLANNED | M§24; plan validator | A plan without invalidation is refused | None |
| NIS1-029 | Hanging man needs confirmation (pp.38-42) | STRATEGY-LAB CANDIDATE | S08 | Confirmed and unconfirmed arms | Bull-run clustering; market-adjust |
| NIS1-030 | Rally-exhaustion clues (pp.40-41) | ADOPT | F02 | Context only | Overlaps `mom_exh` |
| NIS1-031 | Failed follow-through (p.41) | ADOPT | D12 | Context only | One example |
| NIS1-032 | Bullish engulfing (pp.42-47, 54) | STRATEGY-LAB CANDIDATE | D01 | Tier A | Very frequent on 24/7 bars |
| NIS1-033 | Bearish engulfing (pp.42-49, 67-68) | STRATEGY-LAB CANDIDATE | D02 | Exit overlay first | Weak follow-through (Bulkowski) |
| NIS1-034 | Engulfing levels; retest entries; breakout over a bearish engulfing (pp.44-49) | STRATEGY-LAB CANDIDATE | D01 mode B; X03 variant | Counted arms | De-duplicate against box breakouts |
| NIS1-035 | Engulfing versus outside reversal (pp.43, 48) | ADOPT | D11 | Overlap flag, never required | None |
| NIS1-036 | Shadow clusters reject a level or mark support (pp.45-48, 56-57) | ADOPT | F01, C08 | Level deposits | Charts only |
| NIS1-037 | Dark-cloud cover (pp.49-54) | STRATEGY-LAB CANDIDATE | D03 | Translated (H2 > H1) | Not Nison's gap pattern |
| NIS1-038 | Dark-cloud strength factors (pp.51-52, 55) | STRATEGY-LAB CANDIDATE | D03/D04 strata | Score, never gate | OI history must be recorded first |
| NIS1-039 | An intraday poke is not a break; sell the bounce (pp.52-54) | STRATEGY-LAB CANDIDATE | D03 mode B; C05 | Counted arm | Missed fills count against it |
| NIS1-040 | A breakout that cannot hold flips the view (p.54) | ALREADY PLANNED | X03; MI-DET02 | Re-check plans on every closed bar | None |
| NIS1-041 | Piercing pattern (pp.55-57) | STRATEGY-LAB CANDIDATE | D04 | Translated (L2 < L1) | Not Nison's gap pattern |
| NIS1-042 | On-neck, in-neck, thrusting (pp.55-56) | KNOWLEDGE ONLY | D04 penetration stratum | Report D04 by penetration tercile | Ch.4 and the glossary contradict each other |
| NIS1-043 | Shallow piercing waits for a higher close; exit on an opposite pattern (p.59) | STRATEGY-LAB CANDIDATE | D04 shallow arm; D02 exit overlay | Counted arms | One chart |
| NIS1-044 | Non-ideal patterns judged by context; subjectivity (pp.57-58) | ALREADY PLANNED | LR pre-registration | Never relabel after the outcome | The central formalisation risk |
| NIS1-045 | Stops set at entry; exit when the market fails to confirm (p.50) | ALREADY PLANNED | M§24, M§26; LR time stop | None new | Proverbs, no data |
| NIS1-046 | Star definition (pp.61-62) | STRATEGY-LAB CANDIDATE | T01/T02 via C06 | Location replaces the body gap | The middle candle's colour is forced on 24/7 bars |
| NIS1-047 | Morning star (pp.62-66) | STRATEGY-LAB CANDIDATE | T01 | Tier A | Completes late (C07) |
| NIS1-048 | Evening star (pp.66-69) | STRATEGY-LAB CANDIDATE | T02 | Tier A, exit overlay first | Market-adjust |
| NIS1-049 | Star strength factors (p.67) | STRATEGY-LAB CANDIDATE | T01/T02 strata; V01 | Score only | None |
| NIS1-050 | Three-candle lag: trade the pullback (pp.64, 68-69) | STRATEGY-LAB CANDIDATE | C03 mode B; C07 | Mode-B arm | Report the fill rate |
| NIS1-051 | Relaxed body gaps where open ≈ prior close (pp.64-66) | ADOPT | C06 | Measure gaps first | Translations are new hypotheses |
| NIS1-052 | Failed breakdown hints at a reversal (pp.55-57, 65) | ALREADY PLANNED | X02; T029; `sweep_rev` | Fade versus follow | Stops can accelerate breaks (Osler) |
| NIS1-053 | "Three-river" stars as support and resistance (pp.63, 67-68) | STRATEGY-LAB CANDIDATE | T01/T02 invalidation; X03 | A close beyond invalidates | None |
| NIS1-054 | Evening and morning doji stars (pp.68, 70) | STRATEGY-LAB CANDIDATE | T01/T02 doji class | Separate class | Small samples |
| NIS1-055 | Abandoned baby (p.70) | REJECT | NA01 | Count only | Needs a shadow gap on both sides |
| NIS1-056 | Same shape, meaning set by the prior trend (pp.33, 67-68) | ADOPT | C01 | Context from bars before the pattern only | Never relabel |
| NIS1-057 | "Ageless", for all markets and time frames (pp.v-vi, 2-8) | REJECT | none | Test per contract family instead | An authority claim, contradicted by tests |
| NIS1-058 | Evidence is hand-picked charts (pp.1-70) | KNOWLEDGE ONLY | §4 | Sets a low prior | Study list verified only as in §4.4 |

### 6.2 Part 2: printed pp.70-151 (85 items)

| ID | Item (pages) | Verdict | Home | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| B3P2-01 | Evening doji star (pp.70-72) | STRATEGY-LAB CANDIDATE | T02 doji class | Bar 2 a DOJI | Nison accepted shallow penetration after the fact |
| B3P2-02 | Morning doji star (pp.70-71) | STRATEGY-LAB CANDIDATE | T01 doji class | Bar 2 a DOJI | One example |
| B3P2-03 | Abandoned baby top (pp.70-73) | REJECT | NA01 | Count only; a hit is a data check | Needs two shadow gaps |
| B3P2-04 | Abandoned baby bottom (pp.70-74) | REJECT | NA01 | Count only | Definition loosened after the fact |
| B3P2-05 | Round-number levels (pp.71-72) | ADOPT | X10 | dRN feature | One example; effect on Binance unverified |
| B3P2-06 | Failed new high or low (pp.72, 98, 144) | ALREADY PLANNED | X02; `failed_brk`; T029 | Failed-extreme flag | Fade versus follow is tested |
| B3P2-07 | Shooting star (pp.74-77) | STRATEGY-LAB CANDIDATE | S09 | Tier A, exit overlay first | Negative prior |
| B3P2-08 | Clusters of long upper shadows (pp.75, 98-99, 102-103, 119) | ADOPT | F01 | RISING_IN_AGONY flag | Tightening only after a test |
| B3P2-09 | Gravestone stronger than a shooting star (p.75) | STRATEGY-LAB CANDIDATE | S05 arm of S09 | Zero-body arm | Assertion only |
| B3P2-10 | Repeated rejection at one level (pp.75-77) | ADOPT | C08 (CS) | Three or more rejections mark a zone | Charts only |
| B3P2-11 | Same patterns on intraday timeframes (pp.76-77, 94, 108, 115, 130) | ALREADY PLANNED | C04; LR V2/V4 | Each timeframe is a counted hypothesis | Low timeframes have the weakest literature |
| B3P2-12 | Inverted hammer (pp.77-79) | STRATEGY-LAB CANDIDATE | S10 | Confirmation required | Two charts |
| B3P2-13 | Trapped-trader logic behind confirmations (pp.78, 96, 110, 150) | STRATEGY-LAB CANDIDATE | V01 interactions, after D19 | OI, liquidation and funding over 1-3 bars after a pattern | forceOrder is a size-biased sample (T011) |
| B3P2-14 | Nison's ranking of reversal strength (p.81) | REJECT | none | Test order comes from the literature | No counts behind it |
| B3P2-15 | Harami (pp.82-87) | STRATEGY-LAB CANDIDATE | D06 | Tier A | Opposite colour forced on 24/7 bars |
| B3P2-16 | Harami versus inside day (pp.82-83) | ADOPT | D07 | Separate flags | None |
| B3P2-17 | Harami cross (pp.83-85, 122) | STRATEGY-LAB CANDIDATE | D06 cross class | Tops and bottoms reported apart | "Better at tops" is unproven |
| B3P2-18 | A trend change can mean neutral (p.85) | ADOPT | C02 label | Pre-register the TC and tradable labels | Otherwise unfalsifiable |
| B3P2-19 | Candles confirming Western levels (pp.84-87) | ADOPT | C08 | Convergence feature | Must show lift over the pattern alone and the level alone |
| B3P2-20 | Harami after a breakout: scale back longs (p.85) | STRATEGY-LAB CANDIDATE | D06 overlay arm | Reduce and tighten | One chart |
| B3P2-21 | Tweezers top and bottom (pp.87-93) | ALREADY PLANNED | D08; T029 | Booster flag | Equality must be tick-aware |
| B3P2-22 | Tweezer combinations; dark-cloud and piercing variants opening beyond the prior close (pp.87-88) | STRATEGY-LAB CANDIDATE | D03 DC0 and D04 PP0 arms | Counted arms | Each variant is a trial |
| B3P2-23 | Tweezers depend on the timeframe (pp.88-89) | ALREADY PLANNED | D08 | Weekly standalone only if pooled n_eff ≥ 300 | Claim untested |
| B3P2-24 | Tweezers need an overbought market; a close beyond negates (pp.89-92) | ALREADY PLANNED | D08 with EXT_UP | Strata | Charts only |
| B3P2-25 | Repeated long lower shadows form support (pp.91-92, 116-118) | ADOPT | F01 | SUPPORT_FORMING flag | One shadow is not enough |
| B3P2-26 | Hanging-man confirmation (pp.87, 91) | STRATEGY-LAB CANDIDATE | S08 | Close-only confirmation | Plus the unconfirmed arm |
| B3P2-27 | Belt-hold lines (p.93) | KNOWLEDGE ONLY | S12 flag | No separate test | Little information on 24/7 bars |
| B3P2-28 | Belt-hold invalidation and weighting (pp.93-95) | KNOWLEDGE ONLY | S12 flag | None | Same |
| B3P2-29 | Convergence raises the odds, not the size; no targets (pp.93, 124, 146-147) | ALREADY PLANNED | C03, M05; T059 | Candles never set target or size | None |
| B3P2-30 | Upside-gap two crows (pp.95-97) | REJECT | NA01 | Count only | Impossible on continuous bars |
| B3P2-31 | A prior rising gap outweighs a bearish pattern (pp.96-97) | STRATEGY-LAB CANDIDATE | W01/W02 rule 4 | Damp bearish scores above an unbroken zone | One chart |
| B3P2-32 | Three black crows (pp.97-99) | STRATEGY-LAB CANDIDATE | T03 | Tier B on 4h/1d | Very late signal |
| B3P2-33 | Late completion spoils reward-to-risk (pp.97, 100, 120-122, 143-144) | ADOPT | C07 | Stop-size and reward vetoes; log the move already spent | Veto keys are counted trials |
| B3P2-34 | Three white soldiers (pp.99-102) | STRATEGY-LAB CANDIDATE | T04 | Pullback plan primary | Bull-market source evidence |
| B3P2-35 | Advance block (pp.99-103) | STRATEGY-LAB CANDIDATE | T05 | Exit overlay | Turnover cost |
| B3P2-36 | Stalled (deliberation) pattern (pp.99-100) | STRATEGY-LAB CANDIDATE | T05 | Exit overlay | Diagram only |
| B3P2-37 | Weak top patterns protect longs, never short (p.100) | ADOPT | C02 action mapping | Plan-validator restriction | None |
| B3P2-38 | First or second soldier as pullback support (pp.100-102) | STRATEGY-LAB CANDIDATE | T04 pullback plan | Zone [O1, C2] | Two charts |
| B3P2-39 | Three mountain top (pp.103-106) | STRATEGY-LAB CANDIDATE | T07 | Pooled | Few events |
| B3P2-40 | Three Buddha top and neckline (pp.103-108) | STRATEGY-LAB CANDIDATE | T07; C07(d) neckline block | No longs under a fresh broken neckline | Pivot leakage |
| B3P2-41 | Three river bottom and inverted three Buddha (pp.104, 107-109) | STRATEGY-LAB CANDIDATE | T08 | Close above the peak between troughs | Pooled; few events |
| B3P2-42 | Support and resistance swap roles (pp.107, 109, 150) | ALREADY PLANNED | X01; `reclaim_rej` | Polarity list | Must beat a no-level baseline |
| B3P2-43 | The number three may be cultural (pp.104, 132) | KNOWLEDGE ONLY | Lab ledger policy | Counts are free parameters | None |
| B3P2-44 | Bullish counterattack line (pp.109-113) | REJECT | D09 rejected; literal under NA01 | None | Literal form impossible |
| B3P2-45 | Bearish counterattack line (pp.109-113) | REJECT | D09 rejected; literal under NA01 | None | Same |
| B3P2-46 | Cluster of candles (pp.113-114) | ADOPT | C08 | CS and CONV features | One chart |
| B3P2-47 | Candles give everything bars give (pp.113, 131-132) | KNOWLEDGE ONLY | none | None | True by construction |
| B3P2-48 | Dumpling top (pp.114-118) | REJECT | T10 rejected; literal under NA01 | M01 covers the breakout | Needs a window |
| B3P2-49 | Frypan bottom; the market ignores bad news (pp.114-119) | REJECT | T10 rejected; news idea goes to T008 event studies | None | Needs a window |
| B3P2-50 | Tower top (pp.119-122) | STRATEGY-LAB CANDIDATE | T09 | Tier C | Completes late |
| B3P2-51 | Tower bottom (pp.120-124) | STRATEGY-LAB CANDIDATE | T09 | Lull-length grid counted | Many free parameters |
| B3P2-52 | Close-basis invalidation at the pattern extreme (pp.122, 124) | ALREADY PLANNED | C05; M§24 | Cancel on a close beyond | The hard stop stays |
| B3P2-53 | Definition of a continuation pattern (pp.125-126) | ADOPT | C04 label | Trend resumes within a fixed horizon without a breach | None |
| B3P2-54 | Windows (pp.126-127) | STRATEGY-LAB CANDIDATE | W01 (count first), W02 | Zone rules | Literal windows almost absent on 24/7 bars |
| B3P2-55 | A window needs non-overlapping shadows (pp.127-128) | ADOPT | C06 | Count at size 0 and at 0.05 ATR | One-tick windows are noise |
| B3P2-56 | Trading a window: zone, stop, width (pp.127-129) | STRATEGY-LAB CANDIDATE | W01/W02 rules 2-3 | Zone entry, close-based stop | The proxy is ours |
| B3P2-57 | When a window breaks, the next one is support (pp.129, 132) | STRATEGY-LAB CANDIDATE | W01/W02 rule 5 | Zone stack | Charts only |
| B3P2-58 | Intraday windows form at session breaks (p.129) | ADOPT | C06 | Supports the 24/7 gap finding | TradFi jumps at the cash open UNVERIFIED |
| B3P2-59 | A window outranks a single candle (pp.129-131, 141) | STRATEGY-LAB CANDIDATE | W01/W02 rule 4 | Precedence gate | Charts only |
| B3P2-60 | A breakaway window under support becomes pivotal resistance (pp.129-131) | STRATEGY-LAB CANDIDATE | W01/W02 rule 7 | Extra weight | One chart |
| B3P2-61 | Island bottom (pp.131-132) | REJECT | NA01 | Count only | Needs two windows |
| B3P2-62 | The trend lasts until the last window closes (pp.132-134) | STRATEGY-LAB CANDIDATE | W01/W02 rule 6 | Trailing arm against an ATR trail | Never replaces the fixed stop (T006) |
| B3P2-63 | Re-evaluate with each new bar (pp.85, 133-134) | ALREADY PLANNED | Phase 10 MANAGE cycles | Downgrade, do not flip | None |
| B3P2-64 | A morning star inside a range is not classic (p.134) | ADOPT | C01 RANGE rule | Range patterns only add level strength | None |
| B3P2-65 | Upward and downward gapping tasuki (pp.134-136) | REJECT | NA01 | Count only | Needs a window |
| B3P2-66 | High-price gapping play (pp.136-139) | ALREADY PLANNED | T12 → `compress_exp`/`trend_cont` | One counted parameterisation | De-duplicate |
| B3P2-67 | Low-price gapping play (pp.136-139) | ALREADY PLANNED | T12 → same families | Same | Same |
| B3P2-68 | Small bodies relieve an overbought oscillator (pp.136-139) | KNOWLEDGE ONLY | X12 stratum | None | One chart |
| B3P2-69 | Little profit room below resistance (pp.139, 147, 151) | ADOPT | C07(c) | Location veto | Counted trial |
| B3P2-70 | Gapping side-by-side white lines (pp.139-141) | REJECT | NA01 | Count only | Needs a window and equal opens |
| B3P2-71 | The window is what matters, not the candles after it (pp.135-136, 139-140) | ADOPT | Lab ledger policy | Fold window variants into one zone rule | None |
| B3P2-72 | Breaks count only on closes (pp.126, 136, 141) | ALREADY PLANNED | C05; MI-DET02 | None new | None |
| B3P2-73 | Rising three methods (pp.142-147) | STRATEGY-LAB CANDIDATE | T11 | Tier B | The book is inconsistent on containment |
| B3P2-74 | Falling three methods (pp.142, 148-150) | STRATEGY-LAB CANDIDATE | T11 | Stop at H1 | Same |
| B3P2-75 | Three methods: reward-to-risk and stop anchor (pp.143-144) | STRATEGY-LAB CANDIDATE | T11 with C07 | Stop at L1 | Completes late |
| B3P2-76 | Volume confirms three methods and windows (pp.145-146) | STRATEGY-LAB CANDIDATE | V01 strata inside T11/W02 | Strata only | Binance holds only part of crypto volume |
| B3P2-77 | Location matters more than the pattern (pp.147-148, 151) | ADOPT | C07 | A location term downgrades or vetoes | None |
| B3P2-78 | Separating lines (pp.150-151) | REJECT | NA01 (D10 rejected) | Count only | Impossible on continuous bars |
| B3P2-79 | Long-legged doji and spinning-top clusters (pp.71, 83, 85, 92, 116, 121) | ADOPT | S04, S01 | Small-body share feature | Check redundancy with T074 |
| B3P2-80 | One long lower shadow does not change the trend (p.116) | ADOPT | F01 | Require repetition | None |
| B3P2-81 | Proposed numeric bar measures (ours; pp.83, 111) | ADOPT | C00 | Frozen defaults | Every threshold is a trial |
| B3P2-82 | Gap-dependent patterns are infeasible on 24/7 bars (derived; p.129) | ADOPT | C06; NA01 | Drop, translate, proxy or refuse | Translations are new hypotheses |
| B3P2-83 | Literal windows are first checked as data problems (derived) | ADOPT | C06; MI-Q02/MI-Q05; M§55 | Data check first | A small jump is not a data error |
| B3P2-84 | Evidence quality: hand-picked, definitions loosened (pp.70-151) | KNOWLEDGE ONLY | §4 | Sets a low prior | None |
| B3P2-85 | Japanese metaphors; the reaction-to-news idea (pp.74, 82-83, 114-115, 142) | KNOWLEDGE ONLY | T008 event windows (study only) | None | Metaphor |

### 6.3 Part 3: printed pp.151-237 (58 items)

| ID | Item (pages) | Verdict | Home | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| N3-01 | Separating lines: location and confirmation (pp.151-153) | REJECT | NA01; the location lesson lives in C07 | Count only | Literal form impossible |
| N3-02 | Bullish separating lines as a rare bottom; high-price gapping play (p.153) | REJECT | NA01; gapping play under T12 | Count only | Same |
| N3-03 | Doji: definition and three conditions (pp.155-156) | ADOPT | S02 | Feature | Doji did not forecast returns in the literature |
| N3-04 | Near-doji tolerance and four tests (pp.156-157) | ADOPT | S02 | Frozen relative tolerance | Each acceptance branch is a trial |
| N3-05 | Doji work better at tops (pp.157-158, 163, 166) | STRATEGY-LAB CANDIDATE | S02 asymmetry test | Northern versus southern lift | Personal experience; crypto squeezes may reverse it |
| N3-06 | A doji downgrades the trend to neutral; defensive actions (pp.158-159) | STRATEGY-LAB CANDIDATE | S02/S03 overlay | Overlay test | Options are out of scope |
| N3-07 | Resistance after a doji that follows a tall white candle (pp.159-161, 167) | STRATEGY-LAB CANDIDATE | S03 | Rz = higher of the two highs | Three charts |
| N3-08 | Small clues add up (p.160) | ADOPT | F02 FIRST_BREAK | Score only | One chart |
| N3-09 | Long-legged doji and high-wave candle (pp.161-165, 197, 216) | ADOPT | S04 | Feature | Entry block stays off until tested |
| N3-10 | Gravestone doji (pp.162-164) | STRATEGY-LAB CANDIDATE | S05 | Arm of S09 | Rare |
| N3-11 | Dragonfly doji (pp.162, 164-165, 177, 190) | STRATEGY-LAB CANDIDATE | S06 | Arm of S07 | Rare |
| N3-12 | A reversal needs a trend; a doji in a box means little (pp.165-166, 168) | ADOPT | C01 | Range-edge rule | None |
| N3-13 | Southern doji failed; engulfing invalidation (pp.166-167) | STRATEGY-LAB CANDIDATE | D01 | A close below the pattern low invalidates | One chart |
| N3-14 | Doji context case study (pp.167-169) | ADOPT | S02 | Weighting inputs | One chart |
| N3-15 | A doji at a new high close needs a lower close (pp.169-170, 178-179) | STRATEGY-LAB CANDIDATE | S03 | Confirmation within 2 bars | Costs a bar |
| N3-16 | Tri-star (pp.166, 170-171) | KNOWLEDGE ONLY | T06 | Count only | Single source |
| N3-17 | Two-source rule (p.170) | ALREADY PLANNED | LR trial ledger | Closed pattern registry | Two sources are not evidence |
| N3-18 | No targets or move size from candles (pp.163, 170-171, 182-184, 198, 211) | ALREADY PLANNED | Phase 4; M01-M05 | None new | None |
| N3-19 | Guidelines, not rules; hammer 1.5x borderline (pp.173-174) | ADOPT | C00 and S07 parameters | Default 2.0; 1.5 and 3 counted | None |
| N3-20 | Shooting star needs an advance; repeated upper shadows (pp.174-175, 190-191) | STRATEGY-LAB CANDIDATE | S09 with C08 | CS ≥ 3 stratum | Negative prior |
| N3-21 | A bullish signal at resistance is a trap (pp.151-153, 175) | ADOPT | C07(c) | Location veto | Counted trial |
| N3-22 | The hammer's low is support (pp.175, 189, 236) | STRATEGY-LAB CANDIDATE | S07 | A close below L invalidates; window override | Low prior |
| N3-23 | Windows as support and resistance; they override single candles (pp.164, 175-176, 189, 195-199, 224, 232-237) | STRATEGY-LAB CANDIDATE | W01/W02 | Count first | One-tick windows on 1m-15m bars |
| N3-24 | Harami and harami cross (pp.175-177, 190, 198-199, 237) | STRATEGY-LAB CANDIDATE | D06 | Tier A | As D06 |
| N3-25 | Engulfing: prior trend, body size, FX equal open (pp.177, 188, 228, 230, 235-237) | STRATEGY-LAB CANDIDATE | D01/D02 | Body-ratio strata | Very common on 24/7 bars |
| N3-26 | Piercing and dark cloud: the midpoint rule (pp.177, 179, 194-195, 207, 227-228, 237) | STRATEGY-LAB CANDIDATE | D03/D04 | Translated | Not Nison's gap version |
| N3-27 | Inverted hammer and hanging man confirmation; stacked support (pp.178, 196, 232-233) | STRATEGY-LAB CANDIDATE | S10/S08; C08 | ARMED state, 1-2 bar expiry | None |
| N3-28 | Three methods and minor patterns in context (pp.175, 177-179) | STRATEGY-LAB CANDIDATE | T11 (gap patterns under NA01) | Only the three methods can be coded | Gap patterns not applicable |
| N3-29 | Convergence (pp.182-184, 207-208) | ADOPT | C08 | Correlated tools count once | Invites after-the-fact stories |
| N3-30 | The market is never wrong: follow trends (pp.184-185) | ALREADY PLANNED | C02; ISOLATED margin; M§26 | None new | None |
| N3-31 | DISCIPLINE rules (p.185) | ALREADY PLANNED | Various (M§24, T016, MI 5.2, T008) | "More indicators" only if independent | Options are out of scope |
| N3-32 | Cluster of candles (pp.187-191) | ADOPT | C08 (CS) | Age-decayed deposits | Charts only |
| N3-33 | An oversized reversal candle gives a poor entry (pp.187-188) | ADOPT | C07(b) | Convert to a mode-B plan | None |
| N3-34 | Frypan bottom in a cluster (pp.188-189) | REJECT | T10 rejected | None | Needs a window |
| N3-35 | Rising support line through lower-shadow lows (pp.179, 193-195) | STRATEGY-LAB CANDIDATE | X04 | Tier C | Pivot leakage |
| N3-36 | Falling support line (pp.194-196) | STRATEGY-LAB CANDIDATE | X04 | Take-profit level or one vote only | Many degrees of freedom |
| N3-37 | Resistance lines: candles give the turn, lines the target (pp.196-199) | STRATEGY-LAB CANDIDATE | X04 | Exit targets only after a test | Many degrees of freedom |
| N3-38 | Spring (pp.199-200, 204-205) | ALREADY PLANNED | X02; T029 | Fade versus follow | Osler (2003) |
| N3-39 | Upthrust (pp.200-203) | ALREADY PLANNED | X02; T029 | Mirror of the spring | Same |
| N3-40 | Scouting parties and the beachhead (pp.200-202) | ALREADY PLANNED | C05; MI-DET02 | Detection only | The bot never runs such tests itself |
| N3-41 | Define in advance the price that proves the view wrong (pp.185, 205) | ALREADY PLANNED | M§24; plan validator | None new | None |
| N3-42 | Change of polarity (pp.205-211) | ALREADY PLANNED | X01; `reclaim_rej` | Candle-confirmed retest variant | "Works everywhere" is unproven |
| N3-43 | The entry price is the most emotional price (pp.206-207) | ALREADY PLANNED | M§26 | Never anchor exits to the bot's own entry | None |
| N3-44 | Retracements with candle confirmation (pp.213-216) | KNOWLEDGE ONLY | X05 (one C08 slot) | Never acted on alone | Weak evidence |
| N3-45 | Moving averages: types and five uses (pp.217-220) | ALREADY PLANNED | MI-F01 | Map day lengths to bar counts | None |
| N3-46 | Do not optimise MA lengths (pp.220-221) | ALREADY PLANNED | MI-F01 `method_id` | Neighbouring lengths only for robustness | None |
| N3-47 | Candle signal at an MA; close-through rule (pp.221-224) | STRATEGY-LAB CANDIDATE | X06 | Tier C | Crypto MA evidence is mixed |
| N3-48 | Oscillators: clues, not triggers (pp.225-226) | ALREADY PLANNED | X07 | Arm setups only | None |
| N3-49 | RSI computation and divergence (pp.226-229) | ALREADY PLANNED | X07 | Wilder primary, Nison's simple average counted | Divergence needs confirmed pivots |
| N3-50 | 24-hour markets: open equals prior close (p.228) | ADOPT | C06 | Anchor-shift test | Supports the translation |
| N3-51 | MA oscillator; measured move from a range (pp.229-231) | STRATEGY-LAB CANDIDATE | M01 | Target variant | The book's MAO sign is inconsistent |
| N3-52 | Exit longs on overbought plus a confirmed bearish candle (pp.231-233) | STRATEGY-LAB CANDIDATE | X09 | Overlay | The fixed stop stays |
| N3-53 | Stochastics with candles (pp.233-237) | ALREADY PLANNED | X07 (one family with RSI) | Strata only | Indicator filters did not help |
| N3-54 | MACD with candles (p.237) | KNOWLEDGE ONLY | X08 | No MACD confirmation | The lag is mechanical |
| N3-55 | Judge levels on closes, not pokes (pp.160-161, 164, 176-177, 200, 222-224, 237) | ALREADY PLANNED | C05 | None new | Hard stop intrabar |
| N3-56 | Shadow and small-body clues (pp.174-178, 189-190, 203, 210, 214-216, 222, 227, 231, 236) | ADOPT | F01, S01 | Context votes | None |
| N3-57 | Targets are zones: conservative and liberal (pp.201, 203-204) | ADOPT | M05 | Take-profit in front of the level; trade-through fills | None |
| N3-58 | Evidence: selected charts, no statistics (pp.151-237) | KNOWLEDGE ONLY | §4 | Sets a low prior | None |

### 6.4 Part 4: printed pp.237-299 (86 items)

| ID | Item (pages) | Verdict | Home | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| NISON-P4-001 | MACD construction (pp.237, 281) | KNOWLEDGE ONLY | X08 | Not added | Lagging by construction |
| NISON-P4-002 | Candle signals came before MACD crossovers (pp.237-239) | KNOWLEDGE ONLY | X08 | Not evidence for candles | The lead is mechanical; only successes shown |
| NISON-P4-003 | Levels hold until a close beyond (pp.237, 244, 252, 259, 265) | ALREADY PLANNED | C05 | A wick breach is a test | The hard stop stays |
| NISON-P4-004 | Windows as continuation and support/resistance (pp.237, 244, 258, 262, 265, 277) | STRATEGY-LAB CANDIDATE | W01/W02 | Count first | A data hole is never a window |
| NISON-P4-005 | Island top (pp.239, 281) | REJECT | NA01 | Count only | Needs two windows |
| NISON-P4-006 | Volume measures the force of a move (p.241) | ALREADY PLANNED | MI-F02; T058 | Relative measures only | Unquantified |
| NISON-P4-007 | Use relative, not absolute, volume (p.242) | ALREADY PLANNED | MI-F02; T008 profile | Hour-of-week reference for TF ≤ 1h | Venue share |
| NISON-P4-008 | High-volume hammer: more aggressive entry (pp.242-243) | STRATEGY-LAB CANDIDATE | V02 | Switch arm | One chart |
| NISON-P4-009 | High-volume spinning top inside a harami (pp.243-244) | ALREADY PLANNED | V03; T058 | One module | Can precede breakouts |
| NISON-P4-010 | Lighter volume on the first candle, heavier on the second (pp.244, 247) | STRATEGY-LAB CANDIDATE | V01 strata | Split by VP2 | Venue share |
| NISON-P4-011 | High-volume windows are stronger (pp.244-245) | STRATEGY-LAB CANDIDATE | V04/W02 strength | +1 zone strength | Needs the proxy |
| NISON-P4-012 | High-volume doji or small body (pp.244-247) | ALREADY PLANNED | V03 | Ablate against T058 | Context only |
| NISON-P4-013 | Upper-shadow clusters confirm resistance (pp.247-248) | ADOPT | F01, C08 | Zone feature | Charts only |
| NISON-P4-014 | Long white candles and breakouts need volume (p.248) | ALREADY PLANNED | V04; MI-DET02 | Downward-only size multiplier, tested first | A reducer can still hurt |
| NISON-P4-015 | Candles time turns; Western tools give targets (pp.249, 263) | ALREADY PLANNED | M01-M05 | None new | None |
| NISON-P4-016 | A target is not support or resistance (pp.250, 252) | ADOPT | M05 | Only reduce or close at a target | None |
| NISON-P4-017 | Conservative targets (pp.256-259) | STRATEGY-LAB CANDIDATE | M03 | Nison versus classic projection | Compare on expectancy, not hit rate |
| NISON-P4-018 | Markets are mostly in box ranges (p.250) | ALREADY PLANNED | T016; C01 RANGE share | Measure the share of time in range | Unquantified |
| NISON-P4-019 | Box breakout target (pp.250-255) | STRATEGY-LAB CANDIDATE | M01 | Reach before invalidation | Examples overshot |
| NISON-P4-020 | Box break on a close; falling highs inside the box (pp.252-253) | ALREADY PLANNED | MI-DET02; M01 stratum | Slope stratum | None |
| NISON-P4-021 | Polarity after a breakout; a close back inside voids the target (pp.252-262) | ALREADY PLANNED | X01; MI-DET02 | Cancel the target | None |
| NISON-P4-022 | NASDAQ worked example (pp.251-252) | KNOWLEDGE ONLY | none | Template for multi-step plans | Hindsight |
| NISON-P4-023 | Not every reversal is signalled by candles (p.251) | ALREADY PLANNED | M§24 | Stops always on the exchange | None |
| NISON-P4-024 | A close over a bearish pattern's resistance is a breakout (pp.254-255) | STRATEGY-LAB CANDIDATE | X03 counted variant | De-duplicate with M01 | One chart |
| NISON-P4-025 | High-wave candles near a target (p.253) | ADOPT | S04 | Feature | Context only |
| NISON-P4-026 | Swing target (pp.255-256) | STRATEGY-LAB CANDIDATE | M02 | Tier C | One chart |
| NISON-P4-027 | Flags and pennants (pp.255-257, 281) | STRATEGY-LAB CANDIDATE | M03 | Tier B | Selected examples |
| NISON-P4-028 | Bearish engulfing exactly at a projected target (pp.257-258) | STRATEGY-LAB CANDIDATE | C08 target family; M02 | Reversal-at-target stratum | One example |
| NISON-P4-029 | Transocean worked example (pp.258-259) | KNOWLEDGE ONLY | none | Illustrates the pipeline | Hindsight |
| NISON-P4-030 | Internet Index worked example (pp.259-260) | KNOWLEDGE ONLY | none | None | Hindsight |
| NISON-P4-031 | Sub-half piercing as the first white candle (p.260) | STRATEGY-LAB CANDIDATE | D04 PV arm | Frozen before testing | Counted variant |
| NISON-P4-032 | Ascending and descending triangles (pp.260-262) | STRATEGY-LAB CANDIDATE | M04 | Tier C | The text mislabels the triangle |
| NISON-P4-033 | Convergence at the March 2000 NASDAQ top (pp.263-267) | ADOPT | C08 | Count an event once across timeframes | One famous top, chosen in hindsight |
| NISON-P4-034 | Multi-timeframe confirmation (pp.264-265) | ALREADY PLANNED | X11; MI 5.2 | Completed higher-timeframe bars only | None |
| NISON-P4-035 | Rising resistance line at all-time highs (p.265) | STRATEGY-LAB CANDIDATE | X04 | Tier C | Many degrees of freedom |
| NISON-P4-036 | The overall picture outranks a candle; no bullish buy in a bear market (p.268) | ADOPT | C02 | Counter-trend candles only reduce or close | None |
| NISON-P4-037 | Check reward-to-risk first (p.268) | ADOPT | C07 | Veto | None |
| NISON-P4-038 | Reading is subjective; ideal patterns are rare (pp.268-269) | ALREADY PLANNED | LR pre-registration | Results describe our formalisation, not "candles" | None |
| NISON-P4-039 | Candle anatomy and a common vocabulary (pp.270-277) | ADOPT | C00 | Closed bars only | None |
| NISON-P4-040 | Abandoned baby (glossary p.269) | REJECT | NA01 | Count only | Impossible on continuous bars |
| NISON-P4-041 | Advance block (pp.269-270) | STRATEGY-LAB CANDIDATE | T05 | Exit overlay | Turnover |
| NISON-P4-042 | Belt-hold lines (p.270) | KNOWLEDGE ONLY | S12 flag | None | Little information on 24/7 bars |
| NISON-P4-043 | Counterattack lines (p.270) | REJECT | NA01 | Count only | Collapses into a doji |
| NISON-P4-044 | Dark-cloud cover (p.270) | STRATEGY-LAB CANDIDATE | D03 | Translated | Not Nison's pattern |
| NISON-P4-045 | Doji family (pp.270-273) | ADOPT | S02, S04 | Classifier | Noise doji on low timeframes |
| NISON-P4-046 | Doji star (p.271) | STRATEGY-LAB CANDIDATE | S03; T01/T02 doji class | Relaxed form only | The strict form is under NA01 |
| NISON-P4-047 | Dumpling top and frypan bottom (p.271) | REJECT | T10 rejected; NA01 | None | Needs a window |
| NISON-P4-048 | Engulfing patterns (p.271) | STRATEGY-LAB CANDIDATE | D01/D02 | Tier A | Very common on 24/7 bars |
| NISON-P4-049 | Evening star and evening doji star (p.271) | STRATEGY-LAB CANDIDATE | T02 | Translated | The ideal form cannot occur |
| NISON-P4-050 | Morning star and morning doji star (pp.273-274) | STRATEGY-LAB CANDIDATE | T01 | Translated | Same |
| NISON-P4-051 | High- and low-price gapping plays (pp.271-272) | ALREADY PLANNED | T12 | One counted parameterisation | De-duplicate |
| NISON-P4-052 | Hammer (p.272) | STRATEGY-LAB CANDIDATE | S07 | Tier A | Low prior |
| NISON-P4-053 | Hanging man (p.272) | STRATEGY-LAB CANDIDATE | S08 | Close-only confirmation plus the unconfirmed arm | Market-adjust |
| NISON-P4-054 | Harami (p.272) | STRATEGY-LAB CANDIDATE | D06 | Tier A | Colour forced on 24/7 bars |
| NISON-P4-055 | Harami cross (p.273) | STRATEGY-LAB CANDIDATE | D06 | Tops and bottoms apart | None |
| NISON-P4-056 | High-wave candle (p.273) | ADOPT | S04 | Feature | Context only |
| NISON-P4-057 | In-neck, on-neck and thrusting lines (pp.273-276) | KNOWLEDGE ONLY | D04 stratum | None | Contradicts Ch.4 |
| NISON-P4-058 | Inverted hammer (p.273) | STRATEGY-LAB CANDIDATE | S10 | Confirmation required | The open-based part is dropped |
| NISON-P4-059 | Shooting star (p.275) | STRATEGY-LAB CANDIDATE | S09 | Exit overlay first | Low prior |
| NISON-P4-060 | Piercing pattern (p.274) | STRATEGY-LAB CANDIDATE | D04 | Translated | Not Nison's pattern |
| NISON-P4-061 | Separating lines (p.274) | REJECT | NA01 | Count only | Impossible on continuous bars |
| NISON-P4-062 | Side-by-side white lines (p.275) | REJECT | NA01 | Count only | Impossible on continuous bars |
| NISON-P4-063 | Tasuki gaps (p.275) | REJECT | NA01 | Count only | Needs a window; rare |
| NISON-P4-064 | Three Buddha, three mountains, three rivers (pp.275-276, 281) | STRATEGY-LAB CANDIDATE | T07/T08 | Pooled | Few events |
| NISON-P4-065 | Three black crows (p.276) | STRATEGY-LAB CANDIDATE | T03 | Tier B | Late |
| NISON-P4-066 | Rising and falling three methods (p.276) | STRATEGY-LAB CANDIDATE | T11 | Tier B | Late |
| NISON-P4-067 | Three white soldiers (p.276) | STRATEGY-LAB CANDIDATE | T04 | Tier B | Bull-market source |
| NISON-P4-068 | Tower top and bottom (p.277) | STRATEGY-LAB CANDIDATE | T09 | Tier C | Many free parameters |
| NISON-P4-069 | Tri-star (p.277) | KNOWLEDGE ONLY | T06 | Count only | Extraordinarily rare |
| NISON-P4-070 | Tweezers (p.277) | ALREADY PLANNED | D08; T029 | Booster flag | None |
| NISON-P4-071 | Upside-gap two crows (p.277) | REJECT | NA01 | Count only | Impossible on continuous bars |
| NISON-P4-072 | Morning attack and night attack (pp.273-274) | ADOPT | C09 | Detect only | Never do it |
| NISON-P4-073 | Golden cross, dead cross, MA types (pp.270-284) | ALREADY PLANNED | MI-F01 | Regime features only | None |
| NISON-P4-074 | Trend and trend-line definitions (pp.280-283) | ADOPT | C01 (T2 structure variant) | Pivot-structure trend | The trend-line part is X04 (Lab) |
| NISON-P4-075 | "Reversal" means trend change (p.283) | ADOPT | C02 label | Passes TC but fails tradable → exits only | None |
| NISON-P4-076 | Reversal session (p.282) | ADOPT | D11 | Overlap flag | None |
| NISON-P4-077 | Inside session (p.281) | ADOPT | D07 | Separate flag | None |
| NISON-P4-078 | Blow-off and selling climax (pp.279, 282) | ADOPT | S12 | Label only after the event | Fills are worst in these episodes (T011) |
| NISON-P4-079 | Spring and upthrust (p.283) | ALREADY PLANNED | X02; T029 | React after, never cause | None |
| NISON-P4-080 | Oscillators (pp.280-283) | ALREADY PLANNED | X07 | Context | None |
| NISON-P4-081 | Fibonacci retracement levels (pp.257, 281-282) | KNOWLEDGE ONLY | X05 | One C08 slot | Unproven |
| NISON-P4-082 | Polarity, confirmation, the gap family (pp.279-284) | ALREADY PLANNED | X01; MI-DET02; C06 | Gap terms follow C06 | None |
| NISON-P4-083 | Other Western definitions (pp.279-284) | ALREADY PLANNED | M§37; MI-F02; T07 | A V reversal gives no warning, so stops stay | None |
| NISON-P4-084 | Evidence quality and a commercial author (pp.237-288) | KNOWLEDGE ONLY | §4 | Sets a low prior | None |
| NISON-P4-085 | Gaps and windows on 24/7 bars (derived) | ADOPT | C06; NA01; W02 | Translation table | One-tick windows are possible |
| NISON-P4-086 | Index cross-references (pp.289-299) | KNOWLEDGE ONLY | none | Coverage check only | None |

---

## 7. The exact rule set for the Strategy Lab

Everything here is pre-registered. Each rule has **one primary specification** (the stated defaults). Every other setting in brackets is a **counted arm** in the T163 (or T164/T165) ledger. Nothing here may trade before LAB_to_PAPER and PAPER.

### 7.0 Shared conventions (frozen before any backtest)

**A. Data and bars (C00, C06).**
- Closed Binance futures klines only (kline event `x=true`, or REST bars whose closeTime is past). Fields O, H, L, C, V (base), Vq (quote), Vtb (taker-buy base).
- Per bar: R = H − L; B = |C − O|; U = H − max(O,C); D = min(O,C) − L; TOP = max(O,C); BOT = min(O,C); M = (O + C)/2. White if C > O, black if C < O.
- Reference scales use only bars up to s − 1, where s is the pattern's first bar: ATRr = Wilder ATR(14); BREF = median body of the 20 prior bars; VREF = median volume of the 20 prior bars (for timeframes ≤ 1h, the same hour-of-week median over the prior 8 weeks); RV = V / VREF. tick = PRICE_FILTER tickSize.
- **Size classes.** DOJI: R > 0, B ≤ min(0.10 R, 0.25 BREF) and R ≥ 0.3 ATRr. SMALL: not DOJI and B ≤ 0.5 BREF. LONG: B ≥ 1.3 BREF and B ≥ 0.5 R. XLONG: B ≥ 2.0 BREF. NEARHI: H − C ≤ 0.15 R. NEARLO: C − L ≤ 0.15 R.
- **Equality and tolerance.** EQ(x, y) when |x − y| ≤ max(2 ticks, 0.05 ATRr). eps_o = max(tick, 0.02 ATRr). buf = max(2 ticks, 0.2 ATRr).
- **Shared shapes.** UMBRELLA: D ≥ 2.0 B, U ≤ 0.10 R, D ≥ 0.55 R, R ≥ 0.75 ATRr, not DOJI. INV_UMBRELLA: U ≥ 2.0 B, D ≤ 0.10 R, U ≥ 0.55 R, R ≥ 0.8 ATRr, not DOJI.
- **Data hygiene.** A missing interval, an MI-Q05 gap, exchange maintenance, a stitched-contract roll, or a delisting/relisting inside the pattern or its 20-bar reference window voids the pattern and puts the symbol in NO_TRADE for new entries (M§55) until 50 clean bars exist. A zero-volume bar voids only patterns that touch it; thin symbols are handled by MI-F14 admission. Any literal window, or any |O_t − C_{t−1}| > 0.5 ATRr, goes through the data check first (C06 step 3).

**B. Context (C01, C02).**
- **CTX_DN(s), primary T1:** (C[s−1] − C[s−8]) / ATRr ≤ −1.0 and C[s−1] < EMA20[s−1]. CTX_UP mirrors it. Counted arms: T2 (the last two confirmed pivot highs and lows both falling, pivots k = 3), T3 (EMA20 slope over 5 bars < 0), T4 (Caginalp-Laurent: a 3-bar moving average of closes falling over 6 bars, at most one violation).
- **EXT_UP(s):** CTX_UP and at least one of RSI14 (Wilder) ≥ 70, (C[s−1] − EMA20) / ATRr ≥ 2, or the pattern's high ≥ the 50-bar high. EXT_DN mirrors it.
- **RANGE(s):** efficiency ratio over 20 bars < 0.30 and neither CTX. A reversal counts in a range only at an edge (pattern high within 0.25 ATRr of the 50-bar high for tops; mirror for bottoms). Otherwise it only deposits a level.
- **Major trend (higher timeframe).** 15m → 4h, 1h → 4h, 4h → 1d, 1d → 1w; the last completed HTF bar only. MAJ_UP: C_htf > EMA50_htf and EMA50_htf rising over 3 HTF bars. MAJ_DN mirrors it; else MAJ_FLAT.
- **Action mapping.** A with-trend pattern may OPEN (bullish in MAJ_UP after CTX_DN on the signal timeframe; bearish in MAJ_DN after CTX_UP). In MAJ_FLAT a pattern may open only at a RANGE edge. A counter-trend pattern may only REDUCE, EXIT or TIGHTEN an existing opposite position and cancel pending same-side plans. The ungated variant is one counted arm.
- A pattern that fails its context gate is discarded, never relabelled.

**C. Timing, entries, stops, targets, costs (C03, C05, C07, M05).**
- A pattern exists only at the close of its last bar t.
- **Mode A (default):** price-capped IOC (T012) at the open of t+1; backtest fill = O[t+1] adjusted by slippage, plus 100-500 ms sampled latency.
- **Mode B (retracement):** limit at X_p + f_b·(C_t − X_p), f_b = 0.5 (arms 0.25, 0.75), valid 3 bars, filled only when a later bar trades through by at least one tick; cancelled by the engine after 3 bars (GTX cannot be GTD). An unfilled signal is a counted missed trade with its mode-A counterfactual logged.
- **Mode C (confirmation):** wait for the rule's confirming close, then as mode A.
- **Stops.** Thesis invalidation is a close beyond the defended extreme X_p, exited at the next open. A hard exchange-side STOP_MARKET on MARK_PRICE sits at X_p − side·buf. Backtest stop fill = the worse of the stop price and the crossing bar's open, with 3x normal slippage (10x in crash replay). Stops are never widened.
- **Targets** never come from the pattern. They come from the next opposing level (C08, X01) or a measured move (M01-M04), and are exit-only (M05). For pure pattern evaluation: fixed 1, 1.5, 2 and 3R targets plus a 10-bar time stop. **CL-exit arm:** close one third at each of the opens after the closes of t+1, t+2 and t+3 (the holding rule under which Lu, Chen & Hsu found three-day patterns profitable).
- **Vetoes before sizing (C07).** Refuse an OPEN if reward to the nearest opposing level is below 1.5 times the stop distance; if the stop distance exceeds 2 ATRr; if the entry lies within 0.5 ATRr of an opposing level; or if an unbroken opposite window/zone, or a level broken in the last 20 bars, lies within 1 ATRr in the trade direction. Vetoes never block exits.
- **Size** comes only from the Phase 4 chain. A pattern never sets size.
- **Costs per side.** Taker fee from `commissionRate` (research default 5.0 bps; maker 2.0 bps only for mode-B fills where GTX applies); slippage = half-spread by symbol and hour-of-week from recorded bookTicker (fallback 2.4 bps) plus impact against recorded depth; funding at every funding timestamp crossed. Quarterlies exit at least 172800 s before delivery and no pattern spans a roll. TradFi perpetuals: no entries outside regular sessions (`tradingSchedule`).

**D. Protocol (C04, with the skeptic's additions).**
1. **Pre-steps.** Run a known-null canary (random "patterns" at the same frequency) through the whole pipeline: it must show no edge. Run the C06 gap measurement per family, timeframe and year before any star or window test.
2. **Data.** USDⓈ-M perpetuals (all TRADING symbols plus delisted ones where history exists), COIN-M perpetuals, quarterlies via `continuousKlines` CURRENT_QUARTER, TradFi perpetuals (INSUFFICIENT DATA until about 2 years exist). `fundingRate` history. Results carry SURVIVORSHIP_RISK until delisted history is covered (data.binance.vision archives need Q6 approval, file by file).
3. **Timeframes.** 1h, 4h and 1d first; 15m afterwards; 5m only for intraday checks; 1w where a rule says so. Each family × timeframe is a separate counted hypothesis.
4. **Split.** 2019-09 to now; rolling walk-forward with 18-month train and 6-month test windows; the final 12 months untouched as holdout; CPCV (6 groups, 2 test) for PBO. Parameters are fitted on train folds only.
5. **Stage 1, event study.** At each completion bar: r_h = side·(C[t+h] − C[t]) / ATRr for h in {1, 3, 5, 10, 20}, as raw and as **excess over BTC and over an equal-weight universe**. Labels: TC_h (trend change, sideways counts) and a triple barrier (+1 or +2 ATRr before the stop within 20 bars). Baselines: matched controls (same context, volatility decile, symbol, timeframe and period, no pattern), random bars, and a label-permutation null. Report lift with Wilson intervals by year, family and **bull/bear regime**.
6. **Stage 2, strategy.** The full rule with section C, all costs and the vetoes. Report net expectancy in R with a stationary-block-bootstrap 95% interval, profit factor, hit rate, MAE/MFE, holding time, trades per month, maximum drawdown, cost share and the **break-even cost per trade**.
7. **Dependence.** Effective sample size is measured at the timestamp level across symbols (a time-clustered bootstrap), because Binance perpetuals move together with BTC. The minimum is **n_eff ≥ 300 per family × timeframe**, otherwise INSUFFICIENT DATA (M§41).
8. **Multiple testing.** Every variant × timeframe × family is registered in one ledger. Deflated Sharpe, Hansen SPA or White's reality check across the ledger, PBO from CPCV, Benjamini-Hochberg (q = 0.1) on stage-1 p-values.
9. **Reference arms.** A TA-Lib-equivalent definition of each pattern (comparison with Moser & Brauneis), and the Caginalp-Laurent definitions for their eight three-day patterns.
10. **Two-sided reporting.** If a pattern "works" in reverse, that is a counted trial, never a discovery.
11. **Leakage.** Recompute every signal with all bars after t deleted or perturbed; the signal at t must not change. Pivots only after their k-bar confirmation; higher-timeframe values only from completed bars.
12. **Robustness.** Rebuild 1d bars from 1h at 0/4/8/12/16/20 UTC and 4h bars at +1/+2/+3 h: the sign must hold at every anchor. A one-step parameter neighbourhood must keep the sign.
13. **Crash replay.** 2020-03-12, 2021-05-19, 2022-06-13, 2022-11-08/09 and 2025-10-10 (T079), with 10x stop slippage and outage gaps. Pass: no liquidation path and losses within the user's limits.
14. **Promotion.** The LR 8.3 LAB_to_PAPER keys as in BATCH-1 §7.0 (pooled trades, days and regimes; OOS expectancy lower bound ≥ 0 under stressed costs; deflated Sharpe ≥ 0.95; PBO ≤ 0.20; baseline p ≤ 0.05; Monte Carlo drawdown percentile ≤ 0.30; zero leakage flags), the BATCH-1 benchmarks (cash, buy-and-hold, short-and-hold, exposure-matched random) and no CONCENTRATED flag, **plus** n_eff ≥ 300, lift over matched controls, sign stability across anchors, and a positive market-adjusted result. The rule is then used only in the families where it passed, and goes to PAPER as a Challenger for at least 60 days or 100 signals with realised costs.

### 7.1 Tier A: test first (largest samples; the literature's best leads)

**NIS-D06 Harami and harami cross (with three inside up/down).**
- Bars t−1 (the mother) and t. Mother LONG with B[t−1] ≥ 1.5 BREF. Body inside body: TOP_t ≤ TOP[t−1] and BOT_t ≥ BOT[t−1]. B_t ≤ 0.5 B[t−1]. HARAMI_CROSS when bar t is a DOJI.
- Bearish: white mother in CTX_UP(s = t−1). Bullish: black mother in CTX_DN.
- Primary label: TC_5 lift over matched controls.
- Overlay arm: against an open position, reduce by 50% and tighten its stop to just beyond the pair's extreme (min(L) − buf for a long).
- Directional arm: **three inside up** = bullish harami plus bar t+1 white closing above O[t−1]; **three inside down** mirrors it. Enter mode A at the next open, per the action mapping. X_p = the three bars' extreme.
- Other arms: range-based inside bar (D07), TA-Lib CDLHARAMI/CDLHARAMICROSS/CDL3INSIDE reference.
- Report harami and cross, tops and bottoms separately; two-sided.
- 24/7 note: bar t starts at C[t−1], so a contained body is almost always opposite-coloured or a doji. Record the colour.

**NIS-D01 Bullish engulfing (with three outside up).**
- Bar t−1 black (or DOJI), bar t white. O_t ≤ C[t−1] + eps_o and C_t ≥ O[t−1], at least one strict. B_t ≥ 1.3 BREF. CTX_DN(s = t−1). If bar t−1 is a DOJI, bar t must be XLONG and the context EXT_DN.
- Sp = min(L[t−1], L_t). Entry mode A; long only per the action mapping; vetoes apply (an oversized white bar usually fails the 2-ATR stop veto). Stop Sp − buf; invalidation: close < Sp; expiry 5 bars.
- Arms: **three outside up** (bar t+1 closes above C_t, enter at the next open); mode B toward Sp; CL exit versus fixed horizon; TA-Lib CDLENGULFING / CDL3OUTSIDE reference.
- Strata: B_t / B[t−1], number of consecutive black bodies engulfed, V_t / V[t−1] > 1, outside-reversal flag (D11), CONV.
- Do not adopt Cohen's in-sample 0.9% strength threshold.
- 24/7 note: the operative condition is "white bar closing above the prior black bar's open", which is common. Selectivity comes from context.

**NIS-D02 Bearish engulfing (with three outside down).**
- Mirror of D01: bar t−1 white (or DOJI), bar t black; O_t ≥ C[t−1] − eps_o and C_t ≤ O[t−1], one strict; B_t ≥ 1.3 BREF; CTX_UP(s = t−1). A black bar wrapping a white one after a decline does not qualify.
- Rs = max(H[t−1], H_t), judged on closes.
- Stage 2 first as an **exit overlay** for longs in MAJ_UP (exit or reduce at the next open), then as a short only in MAJ_DN or at a MAJ_FLAT range high, stop Rs + buf, invalidation close > Rs.
- Arm: three outside down. Report the failed-pattern rate (a close above Rs within 20 bars), market-adjusted returns and the regime split.

**NIS-S07 Hammer (with dragonfly S06 and volume switch V02 arms).**
- HAMMER(t) = UMBRELLA(t) and CTX_DN(s = t). Colour ignored; white is a stratum.
- Primary: no confirmation (Nison); mode A at the open of t+1; long only in MAJ_UP after a pullback, or at a MAJ_FLAT range low; vetoes apply.
- Stop L_t − buf; invalidation close < L_t; expiry 5 bars.
- Window precedence: if bar t opened a falling window/zone, or an unbroken one lies within 1 ATRr above, require a close above its top first.
- Arms: confirmation C[t+1] > C_t; mode B limit at L + 0.25 to 0.5·(BOT − L) for 3 bars; **V02 switch** (RV ≥ 2.0 → mode A, else mode B; skip when (C − L)/ATRr > 2.5 and RV < 2); shadow ratio 1.5, 2, 3; **S06 dragonfly** (DOJI, U ≤ 0.1R, D ≥ 0.67R, R ≥ 1.0 ATRr, acting only when L_t lies within 0.25 ATRr of a support zone with CONV ≥ 1); TA-Lib CDLHAMMER reference.

**NIS-S08 Hanging man (confirmed and unconfirmed arms).**
- HANGMAN(t) = UMBRELLA(t) and EXT_UP(t).
- Confirmed arm (primary, Nison): some j in 1..2 with C[t+j] < BOT_t and no earlier close > H_t; act at the next open. The "lower open" branch is dropped (meaningless on 24/7 bars).
- Unconfirmed arm (the TA-Lib form that Moser & Brauneis report as bearish): act at the open of t+1.
- Stage 2 first as an exit overlay on a baseline long strategy (exit or reduce 50%), then as a short only in MAJ_DN or at a MAJ_FLAT range high, stop H_t + buf, invalidation close > H_t.
- If an unbroken rising window/zone lies within 1.5 ATRr below, require a close under its bottom first.
- Report market-adjusted returns and the regime split (events cluster in bull runs).

**NIS-S09 Shooting star (with gravestone S05 arm).**
- SSTAR(t) = INV_UMBRELLA(t) and CTX_UP. No body-gap clause (Nison: the no-gap version is if anything more bearish).
- Primary use: exit overlay that tightens a long's stop to L_t − buf or reduces it by 50% at the next open.
- Short arm: C[t+1] < BOT_t within 1-2 bars, in MAJ_DN or at a range high; stop H_t + buf; invalidation close > H_t (for repeated stars, above their highest high).
- **S05 gravestone arm:** DOJI, D ≤ 0.1R, U ≥ 0.67R, R ≥ 1.0 ATRr, CTX_UP; trigger C[t+1] < C_t and, if H_t poked through a known resistance zone, a close back below that zone.
- Strata: single star versus CS ≥ 3 rejections within 0.25 ATRr; shadow ratio 1.5, 2, 3; TA-Lib CDLSHOOTINGSTAR reference.

**NIS-S10 Inverted hammer (confirmation required).**
- INVHAM(t) = INV_UMBRELLA(t) and CTX_DN.
- Confirmation: C[t+1] > TOP_t (arms: within 2 bars; weaker C[t+1] > C_t). The "higher open" branch is dropped.
- Entry mode A at the open after the confirming bar, per the action mapping. X_p = min(L_t, L of the confirming bar); stop X_p − buf; invalidation close < X_p.
- Strata: at an existing support (CONV ≥ 1, for example a prior hammer low) versus away; RV of the confirming bar.

**NIS-T01 Morning star and morning doji star (24/7 translation).**
- Bars t−2, t−1, t. Bar t−2 black LONG. Bar t−1 SMALL or DOJI (B ≤ 0.5 BREF or ≤ 0.3 B[t−2]) with TOP[t−1] ≤ C[t−2] + eps_o (touching allowed; primary). Bar t white with C_t ≥ M[t−2] (penetration ≥ 0.5). CTX_DN(s = t−2).
- MORNING DOJI STAR (bar t−1 a DOJI) is a separate class.
- Sp = min(L of the three bars); invalidation close < Sp; long only per the action mapping; vetoes apply (late completion).
- Arms: strict star TOP[t−1] < C[t−2] − tick; penetration 0.3 / 0.7; mode B toward Sp; CL exit versus fixed horizon; TA-Lib CDLMORNINGSTAR / CDLMORNINGDOJISTAR reference.
- Strata: no bodies touching; RV_t / RV[t−2] > 1; bar t closes back above a support broken in the last 10 bars; bar t−1 also a hammer; CONV.
- Reported as our translation, not Nison's pattern. On 24/7 bars the middle candle must be black or near-doji.

**NIS-T02 Evening star and evening doji star (24/7 translation).**
- Mirror of T01: bar t−2 white LONG; bar t−1 SMALL or DOJI with BOT[t−1] ≥ C[t−2] − eps_o; bar t black with C_t ≤ M[t−2]; CTX_UP(s = t−2). Doji class separate.
- Rs = max(H of the three bars), judged on closes. Exit overlay first; short only in MAJ_DN or at a range high; stop Rs + buf.
- Strata as T01, plus bar t−1 also a hanging man, shooting star or high-wave candle; within 0.25 ATRr of a round number; at a measured target. Also report how often later rallies stall within 0.25 ATRr of Rs against matched levels.

### 7.2 Tier B

**NIS-D03 Dark-cloud cover, 24/7 translation.** Run after the C06 count of how often H2 > H1 occurs.
- Bar 1 white LONG; bar 2 black. **NEWHI:** H2 > H1 + tick (replaces Nison's open above the prior high: a new high made, then failed). Penetration p = (C1 − C2)/(C1 − O1) > 0.5 and C2 > O1 (if C2 ≤ O1 it is a bearish engulfing). CTX_UP or a range high.
- Rs = max(H1, H2); invalidation close > Rs. Action per the mapping; mode A, or a counted mode-B sell limit at C2 + 0.5·(Rs − C2) for 3 bars.
- Arms: **DC0** (no new-high requirement; Nison's own "open above the prior close" allowance); shallow 0.3 < p ≤ 0.5 with confirmation C3 < C2 within 2 bars; p grid 0.3-0.7.
- Strata: both bars shaven; RV2; bar 2's first-quarter volume from 1m bars; an open-interest jump (needs recorded OI).

**NIS-D04 Piercing pattern, 24/7 translation.**
- Bar 1 black LONG; bar 2 white. **NEWLO:** L2 < L1 − tick. p = (C2 − C1)/(O1 − C1) > 0.5 strictly and C2 < O1 (else a bullish engulfing). CTX_DN.
- Sp = min(L1, L2); invalidation close < Sp; long only per the mapping.
- Arms: **PP0** (no new-low requirement); **PV** (0.3 < p ≤ 0.5 accepted only if bar 2 is the first white bar among the prior 8, or L2 lies on a CONV ≥ 1 zone); shallow arm with confirmation C3 > C2.
- Report by penetration tercile, which absorbs the on-neck, in-neck and thrusting classes (D05). Stratum V2/V1 > 1.

**NIS-S03 Doji after a tall white candle / at a new high close.**
- DOJI(t) in CTX_UP, and bar t−1 LONG white with NEARHI, or at least 2 of the last 3 bars LONG white. Rz = max(H[t−1], H_t), judged on closes.
- If C_t is the highest close of the prior 20 bars, require C[t+j] < C_t for some j in 1..2, else the setup expires.
- Action per the mapping: in MAJ_UP reduce or exit longs; in MAJ_DN, or MAJ_FLAT at a range high, short in mode A with stop Rz + buf. Invalidation close > Rz.
- Arms: with and without the new-high-close confirmation; REDUCE versus OPEN_SHORT.

**NIS-T03 Three black crows.** 4h and 1d as a short; 15m-1h only as an exit overlay.
- Bars t−2..t black with strictly falling closes; each NEARLO and B ≥ 0.8 BREF; each O_j ≤ O[j−1] and O_j ≥ C[j−1] − eps_o (automatic on 24/7 bars); EXT_UP(s = t−2).
- Stop above O[t−2] + buf; invalidation close > O[t−2]. Log the share of the prior swing already spent.
- Reference arm: the Caginalp-Laurent definition (each open inside the prior day's range, no length rule).

**NIS-T04 Three white soldiers with the pullback plan.**
- Bars t−2..t white with strictly rising closes; each NEARHI, B ≥ 0.8 BREF and O_j ≥ BOT[j−1] − eps_o. Context: CTX_DN(s = t−2), or the 20-bar range / ATRr in the bottom 30% of its own history.
- Primary plan: buy zone [O[t−2], C[t−1]] valid 20 bars, triggered by a confirmed bullish reversal bar (S07, D01, D04 or T01) whose low lies in the zone; stop L[t−2] − buf; invalidation close < O[t−2].
- Arms: entry at completion (refused if (C_t − O[t−2]) / ATRr > 3); Caginalp-Laurent definition.

**NIS-T05 Advance block and stalled pattern: exit-only overlay.**
- Base: three white bars with rising closes in CTX_UP. ADVANCE_BLOCK: B3 < B2 < B1, or U/R ≥ 0.3 on bars 2 and 3. STALLED: bars 1-2 white LONG with C2 > C1; bar 3 white with B3 ≤ 0.4 B2 and O3 ≥ C2 − 0.25 B2.
- Action on an open long: tighten the stop to min(L[t−1], L_t) − buf and/or reduce by 25-50%. Never a short.
- Compare with no overlay and an ATR trail on net expectancy, drawdown and turnover.

**NIS-T11 Rising and falling three methods.**
- Rising: bar 1 white with B1 ≥ 1.5 BREF in CTX_UP or RANGE; 2-5 middle bars with B ≤ 0.5 B1 and bodies inside [L1, H1]; final bar white with C > C1 and C > the highest high of the middle bars. Entry mode A; stop L1 − buf; invalidation close < L1; vetoes apply.
- Arms: strict containment (whole middle ranges inside [L1, H1]); minimum final condition C > C1 only; exactly 3 middle bars.
- Stratum: V1 and V_final both above every middle-bar volume. Falling mirrors it with stop H1 + buf.

**NIS-X09 Long exit: overbought plus a confirmed bearish candle** (mirror for shorts). Overlay on baseline strategies.
- Exit or reduce 50-100% at the next open when all hold: (a) RSI14 ≥ 70, slow %K ≥ 80 or the MA oscillator in its top decile over 200 bars; (b) a bearish candle confirmed on a closed bar (completed D02; S08 with a close under its body; S03 confirmation; D03 with p > 0.5); (c) no unbroken rising window/zone within 1.5 ATRr below, unless price has closed under it.
- Overbought alone only tightens a trail. Compare with no overlay, overbought-only, candle-only and an ATR trail. The fixed exchange stop stays (T006).

**NIS-M01 Box breakout target** (inside the breakout family; ledger shared with T162 and `brk_vol`).
- BOX: at least 15 bars within a band of width W ≤ 4 ATRr, at least 2 touches of each edge within 0.2 ATRr, efficiency ratio < 0.3. Breakout: a close > top + 0.1 ATRr. Target = top + W (arm: top + 0.5 W), exit-only; a close back inside the box cancels it. Downside mirrors.
- Stage 1: target reach before invalidation, and time to target, against a volatility-matched random walk. Stage 2: compare against the T162 exits. Attribution T12 > M03 > M01.

**NIS-M03 Flags and pennants.**
- Pole: a move of at least 3 ATRr within at most 8 bars. Congestion: 3-15 bars with total range ≤ 0.5 × pole; flag = flat or slight counter-slope, pennant = lower highs and higher lows. Breakout: a close beyond the band edge in the pole direction.
- Target (Nison, primary): pole added to the far, less favourable band edge. Classic arm: from the breakout edge. Invalidation: a close back inside the band.
- Compare targets on expectancy and MAE/MFE, not hit rate alone.

**Counted variants inside already-planned families** (not separate rules): X03's "close above a bearish pattern's resistance" breakout (FAILED_BREAKOUT); X01's candle-confirmed polarity retest (SUPPORT_RECLAIM / RESISTANCE_REJECTION); X02's light-volume-break / heavy-volume-reclaim spring and upthrust (T029, fade versus follow); D07's Hikkake (inside bar plus false break); B3P2-13's trapped-trader interactions (OI change, liquidations and funding over the 1-3 bars after a pattern; after D19).

### 7.3 Tier C and conditional

**NIS-W02 Impulse-zone proxies for windows (T164; our hypothesis).**
- Proxy A: L_t > H[t−2] with bar t−1 white and B ≥ 1.5 BREF; zone [H[t−2], L_t], minimum width max(2 ticks, 0.1 ATRr). Proxy B: bar t white, B ≥ 2.0 BREF, NEARHI; zone [O_t, M_t]. Bearish mirrors.
- Rules carried over from Nison's windows: continuation bias; the zone is support on the first retest; a break counts only on a close below the zone bottom; single-candle reversals against an unbroken zone within 1.5 ATRr need a close beyond it first; keep a stack of unfilled zones; trailing exit on a close below the newest zone.
- Stage 1: holding rate on the first retest against matched random zones of equal width and distance. Stage 2: zone-entry plan and zone-trailing exit against an ATR trail.

**NIS-W01 Literal windows (conditional).** Rising window: L_t > H[t−1] + tick (arm: + 0.05 ATRr), only after a data check; zone [H[t−1], L_t]. Run the W02 rules on literal windows only where a family × timeframe has at least 300 data-checked windows (perhaps TradFi perpetuals across closed sessions, UNVERIFIED). Otherwise INSUFFICIENT DATA.

**NIS-X04 Trend lines.** Pivots k = 3, used only k bars after forming. Lines through the last 2-3 pivots: rising support, falling resistance, rising resistance at all-time highs, falling support. Touch: the bar extreme within 0.2 ATRr; break: a close beyond by 0.1 ATRr. Stage 1: rejection rate at touches against random lines of equal slope and age. Only a pass lets lines enter MI-F16 as a C08 family and as an exit-target source.

**NIS-X06 Candles at moving averages.** EMA20 and SMA50, fixed. RESPECTED_MA: at least 2 touches in 100 bars where L came within 0.2 ATRr of a rising MA and the close stayed above it. Long trigger: a confirmed bullish candle (S07, S06, D01, D04 or T01) with its low within 0.25 ATRr of a rising respected MA. Against a falling MA that rejected price at least twice, require a close above the MA first. Stop below min(pattern low, MA − 0.25 ATRr) − buf. Compare candle-at-MA, MA-touch only and candle only.

**NIS-T07 / NIS-T08 Three mountains / three rivers (head and shoulders, double top/bottom)** (T165, 4h/1d/1w, pooled with clustered n_eff).
- Pivots k = 5, used only after confirmation. Three consecutive pivot highs within 1.0 ATRr of each other (or each rising by less than 1 ATRr), at least 5 bars apart. Buddha variant: the middle peak above the others by > 0.5 ATRr. Double-top variant: two peaks.
- T07 trigger: a bearish candle signal (S03, S05, S08, S09, D02, D03 or T02) with its high within 0.5 ATRr of the last peak, then within 20 bars a close below the lowest trough between the peaks (or the neckline). Stop above the last peak + buf; target = height projected down (exit-only). Arm: Western-only, no candle.
- T08 mirror: three troughs; confirmation is a close above the highest high between them (Nison's explicit rule); stop below the lowest trough.
- After a break, block opposite-side candle entries under (over) the broken neckline until a close back through it (C07 d).

**NIS-T09 Tower top and bottom.** A white bar with B ≥ 1.5 BREF in CTX_UP; then 1 to M bars (M arms 3, 8, 15) with B ≤ 0.5 BREF and closes within [the white bar's midpoint, its high + 0.5 ATRr]; then a black bar with B ≥ 1.5 BREF closing below the cluster's lowest low. Stop above max(cluster high, black-bar high) + buf; vetoes apply. Bottom mirrors.

**NIS-M02 Swing target.** First leg A→B of at least 4 ATRr within at most 15 bars, efficiency ratio ≥ 0.6; correction to a confirmed pivot C retracing 30-70%. Target C + (B − A), armed by a confirmed bullish reversal at C or a close above B; exit-only; cancelled by a close below C. Stage 1: reach rate against matched random targets.

**NIS-M04 Triangles.** Descending: flat support with at least 3 touches within 0.2 ATRr and at least 2 descending pivot highs with regression t-stat < −2. Break: a close below support. Target: support minus the widest height, exit-only. Invalidation: a close back above. Ascending mirrors it. Symmetrical triangles and wedges are excluded.

---

## 8. The features the brains get

All features are computed by deterministic code from closed klines, published as MI Facts, and never written by the brains. Each needs a doc amendment when Phase 10 is designed; nothing was edited now.

### 8.1 Proposed MI-F15: candle anatomy and flags (per symbol and timeframe)
- **Primitives and classes (C00):** R, B, U, D, CLV, body ratio B/BREF, DOJI / SMALL / LONG / XLONG, NEARHI / NEARLO, shaven-head and shaven-bottom flags (the shaven-open flag replaces the belt-hold rule, S11).
- **States:** WARN_UP / WARN_DN and TREND_NEUTRAL (S01); doji state with northern/southern side, near-doji acceptance and DOJI_RATE (S02); HIGH_WAVE, LONG_LEGGED_DOJI, RICKSHAW (S04).
- **Body and extension (S12):** body slope over 5 bars, SB_UP (bodies shrinking after a rise), GB_DN (black bodies growing in a fall), EXT_SCORE = (C − EMA20)/ATRr, RANGE_EXP = R/ATRr, RV. Blow-off and climax labels exist only in research data, after the event.
- **Shadows and exhaustion:** UPR_k and shadow-cluster counts, RISING_IN_AGONY, SUPPORT_FORMING (F01); DECEL, FIRST_BLACK, FIRST_ST, FIRST_BREAK, EXTREME_EXT (F02); MOMENTUM_FADING (D12).
- **Overlap flags:** INSIDE (D07), OUTSIDE_REVERSAL and REVERSAL_SESSION (D11).
- **CLOSE_PUSH (C09)**, after the D19 aggTrade extension.
- **Counters:** literal-window and gap-distribution statistics (C06) and the NA01 registry counts, shown in data-quality reports, not to the brains.

### 8.2 Proposed MI-F16: level memory and convergence
- Candle-derived levels with their state (TEST count, BREAK, FAILED_BREAK, VALID_BREAK; C05), cluster strength CS and convergence count CONV (C08), and distance to the nearest round number in ATR units (X10).
- Trend lines (X04) and Fibonacci zones (X05) are **not** published until the Lab shows they add value.

### 8.3 Context
- CTX_UP / CTX_DN / RANGE and EXT_UP / EXT_DN (C01), MAJ_UP / MAJ_DN / MAJ_FLAT (C02), all from bars before the pattern and completed higher-timeframe bars. Oscillator states stay in MI-F01 (X07).

### 8.4 Pattern detector records
- Each Lab-candidate detector publishes {rule_id, version, side, t_complete, X_p, invalidation price, expiry bar, strength features, context flags, CONV, CS, **status**}.
- **status** is UNVALIDATED or INSUFFICIENT_DATA until the Lab validates the rule for that family and timeframe; then VALIDATED with its measured stage-1 lift and stage-2 net expectancy.

### 8.5 What the brains may and may not do with candles
- **May:** cite a candle flag as context; ask the fast layer to tighten or reduce a position on a counter-trend candle signal inside Risk Engine limits; write a conditional plan whose trigger is a code-evaluable confirmation close, zone retest or close beyond a level, with a mandatory invalidation price.
- **May not:**
  - state an UNVALIDATED pattern as the reason for an entry, or let it raise score or size (LR-15: only validated patterns are building blocks);
  - open a position against the higher-timeframe trend on candle evidence alone (C02);
  - set a target or a size from a pattern (C03, M05);
  - open a counter-position at a target (M05);
  - describe a translated pattern as Nison's pattern (C06);
  - widen a stop or add to a loser (M§24, M§26).
- **Role:** as in BATCH-1 (CHAN2E-01), the brains take, skip or shrink the next trade of a validated setup. Candle detectors are base signals, never the brains' own direction calls.
- **Known bias:** language models have read a great deal of Nison-style material and tend to over-weight named patterns. The UNVALIDATED label and the card NIS-BRAIN-01 exist to counter that.

### 8.6 Background cards
The brains load `cards-batch-3.json`: one card per formal rule, plus cards on the book's evidence, the published tests, Nison's own cautions, the brain-bias rule and four rejected claims.

---

## 9. What must not be trusted

1. **Any Nison chart as evidence that a pattern works.** Every exhibit was chosen and annotated after the fact, and Nison relabels non-ideal patterns when they worked (pp.57-58).
2. **Strength rankings** ("more potent", "stronger", the p.81 ranking). There are no counts behind them, and Bulkowski's statistics rank patterns differently.
3. **"Candles signal turns earlier than Western tools"** (pp.3-4) and the candle-before-MACD examples (pp.237-239). The false-alarm rate of the earlier signal is unknown, and MACD lags by construction.
4. **"Ageless, for all markets and time frames"** (preface). Published tests contradict it.
5. **Homma's 100 consecutive winning trades.** An unverifiable legend.
6. **Raw "reversal rate" or "trend change" hit rates**, including Bulkowski's. "Trend change, sideways included" succeeds about half the time by chance; only lift over matched controls counts.
7. **A translated pattern reported as Nison's.** On 24/7 bars the dark cloud, piercing, stars and harami are structurally different from the book's versions.
8. **A literal window on Binance klines read as a market signal.** It is a data-quality event until checked; a one-tick window is noise.
9. **Cohen (2021)'s BTC engulfing profit factor and "reversed" patterns.** In-sample, optimised on the same data, no costs shown.
10. **Moser & Brauneis (2026)'s harami and hanging-man signs as if they applied to Binance perpetuals.** Abstract only; spot data from 36 venues, many thin; costs and effect sizes unknown.
11. **Caginalp & Laurent's 71-74% figures as an edge for us.** Stocks with real overnight gaps, a bull market, survivorship, correlated samples, before costs.
12. **Convergence as a forecast of size, and a measured target as support or resistance.** Nison himself says neither holds (pp.93, 250, 263).
13. **The tri-star, abandoned baby, island and other strict-gap patterns** as tradable on continuous bars.
14. **Any number read off a chart** (for example the "2-4x volume spike" readings) and the book's misprinted dates and prices (§4.2).
15. **Any number from the book as a default parameter for our bot.** Every threshold is re-estimated on Binance futures data with real fees and funding, frozen before testing and counted as a trial.

---

## 10. The card file

- **File:** `.cache/knowledge/cards-batch-3.json`, 83 cards: one per formal rule (72) plus 11 cross-cutting cards (NIS-EVID-01, NIS-LIT-01 to -03, NIS-CAUT-01, NIS-BRAIN-01, NIS1-002, NIS1-021, NIS1-057, B3P2-14, B3P2-43).
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on the 31 Lab candidates only.
- **What `evidence_quality` grades:** how well the card's own main claim is supported.
  - **strong:** a direct reading of the text, arithmetic, or a well-established method (for example the 24/7 gap arithmetic, the test protocol).
  - **moderate:** a sound argument or risk logic, or peer-reviewed results with known limits.
  - **weak:** hand-picked charts, an assertion, or an in-sample result.
  - Every pattern card is weak. No card is evidence of profit on Binance futures.
- **Cards per verdict:** ADOPT 22, ALREADY PLANNED 12, STRATEGY-LAB CANDIDATE 31, KNOWLEDGE ONLY 11, REJECT 7.
- **How items reach the cards.** Every item reaches the brains through the card of its home rule (section 6), with three exceptions:
  - background with nothing usable, no card: NIS1-009, NIS1-017, NIS1-020, NIS1-022, B3P2-47, B3P2-85, NISON-P4-022, NISON-P4-029, NISON-P4-030, NISON-P4-086;
  - lessons already standard in the project spec (M§24, M§26, M§36, Phase 4, the LR ledger), no new card: NIS1-010, NIS1-018, NIS1-019, NIS1-028, NIS1-045, B3P2-63, N3-30, N3-31, N3-41, N3-43, NISON-P4-023, NISON-P4-038;
  - the four evidence-quality items (NIS1-058, B3P2-84, N3-58, NISON-P4-084) share NIS-EVID-01.

---

## 11. Notes and requests

- **Proposed TRIAGE ids** (provisional; renumber if batch 2 claims them first):
  - **T163** candlestick pattern family: every S, D and T trigger rule in one trial ledger, with Benjamini-Hochberg, deflated Sharpe and PBO across the family. M§33's 13 pattern families contain no candle family, so LR's PatternSpec family list needs an amendment when Phase 15 is designed.
  - **T164** window-proxy impulse zones (W02; W01 counted first).
  - **T165** measured-move targets and chart-pattern breakouts (M01-M04, T07, T08). Merge with the Bulkowski findings when batch 8 is judged.
  - No existing T-id verdict changes.
- **Grammar and releases.** Candle detectors are new MI feature ids, and entry modes B and C, the confirmation window, `measured_target` and `scale_out` are new LR 6.1 primitives. Each ships as a human-approved software release.
- **Data needs.**
  - Tier A needs only klines (with 1m sub-bars), `continuousKlines` and `fundingRate`.
  - C09, the OI-jump strata and the trapped-trader interactions need the D19 extension (aggTrade, forceOrder, open interest). REST open-interest history covers only about 30 days, so recording should start now (Q7).
  - Survivorship-free tests need delisted-symbol klines, probably from data.binance.vision archives, which need the user's approval file by file (Q6).
  - TradFi perpetuals stay INSUFFICIENT DATA (M§41) until about 2 years of history exist.
- **Corrections to the working notes** (none changes a verdict):
  - the merger counted 66 rules; the ids add up to 72;
  - the subjectivity passage is on p.58, not p.59 (re-checked);
  - some Part 4 cross-references are off by one (items cite "086" for the gap item, which is 085; "076" for the outcome label, which is 075; "078" for the inside session, which is 077).
- **Process disclosure.**
  - This writer re-read printed pp.32, 58, 59 and 129. All other page content comes from the four readers.
  - The skeptic's literature details come from search summaries, abstracts and repository pages, except Caginalp & Laurent (1998), which was read in full. Fetching that paper left an automatic copy under the session's tool-results folder, outside the project; it was not requested as a download.
  - This writer wrote only `BATCH-3.md` and `cards-batch-3.json` under `.cache/knowledge/`, ran no git command and downloaded nothing.
- **Next.** Ready for the next batch. When batch 8 (Bulkowski) is judged, its statistics should be merged into T165 and into the Tier A priors here.
