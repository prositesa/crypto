# Knowledge batch 2: Trading in the Shadow of the Smart Money (Holmes 2011, Volume Spread Analysis), judged against our bot

- **Date:** 2026-10-15. A private copy of the source is kept under `.cache/knowledge/sources/batch-2/` as three part files.
- **The document:** Gavin Holmes, *Trading in the Shadow of the Smart Money: How to Understand Market Manipulation and Become Profitable by Understanding How to Read a Chart Like the Smart Money by Using Volume Spread Analysis*, © 2011. The charts and indicator texts are by TradeGuider Systems, the author's company.
  - 192 book pages in three part files: p.1-80, p.80-160 and p.160-192. Pages 80 and 160 appear twice and were counted once.
- **Page citations.** Every "p.N" below is a book page:
  - part 1: p.N = PDF page N;
  - part 2: p.N = part-2 PDF page + 79;
  - part 3: p.N = part-3 PDF page + 159.
- **How this was made:**
  - Three readers read every page, including all figures, captions and TradeGuider dialog boxes (some re-rendered at 300 dpi), and listed 226 items: 86 from part 1 (HS1-), 74 from part 2 (H2-) and 66 from part 3 (H3-).
  - A rule writer turned them into 36 formal rules (VSA-P0 to VSA-D01).
  - A judge and a skeptic gave a verdict on every item and rule and re-read the pages that carry the weight. The skeptic also searched for systematic tests and checked JPM's published share prices.
  - This writer reconciled the points where they disagreed (section 3), aligned the verdicts with BATCH-1 and BATCH-7, and re-checked the load-bearing numbers in the PDF text layer (section 4.5).
- **Card file:** `.cache/knowledge/cards-batch-2.json` holds 50 cards: one per formal rule (36) and 14 for items that carry knowledge no rule carries. Section 9 maps the rest.
- **Consistency:**
  - TRIAGE.md (T001-T161) is unchanged. BATCH-1's proposed T162 (Donchian breakout) is a mandatory baseline here.
  - BATCH-7 already proposes **T163** for the Wyckoff structure family, so the VSA bar-reading family is proposed as **T164** (the judge's draft said T163). VSA-W09 is the exact rule for the existing **T058**.
  - Many VSA primitives overlap BATCH-7's (test bar, climax, effort and result, data gate, stops). Section 10.2 lists the overlaps and adds Holmes page citations to BATCH-7's "one canonical rule per event" table.
  - Nothing here changes a user-owned limit or raises risk. M§26 (no martingale) and M§55 (NO_TRADE on bad data) stay intact. The bot never manipulates a market; the book's manipulation material is used only to detect and avoid traps.
- **Files written:** only `BATCH-2.md` and `cards-batch-2.json`, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.
- **Copyright:** a third-party work for the user's private use. Everything below is in our own words, with no more than one short quoted phrase per item, and every claim is cited to a book page.

---

## 1. Summary

**What the book is.** A practitioner's introduction to Volume Spread Analysis (VSA), the method Tom Williams built from Wyckoff's ideas and sells through TradeGuider. Every bar is read through three things: its volume, its spread (high minus low) and where it closes. Each reading is judged against the bars before it (the "background") and the trend. The book names about a dozen signals:
- weakness, which shows on up bars: up-thrust, No Demand, Supply Coming In, Buying Climax, End of a Rising Market, the top reversal and the Gotcha bar;
- strength, which shows on down bars: shakeout, stopping volume, selling climax, No Supply, the test, bag holding, the bottom reversal and absorption.

Around them sit a trading-plan chapter (timeframes, trend channels, stops, a 2.5% risk ceiling, 3:1 reward-to-risk), a long chapter on belief and the "Law of Attraction", and interviews with five Wyckoff/VSA practitioners and with Williams.

**The honest bottom line.** As evidence that VSA makes money, it is worth almost nothing.

1. **No statistics anywhere.** The 192 pages contain no sample, no hit rate, no expectancy, no costs, no out-of-sample test and no count of failed signals. The proof is about 50 hand-picked charts from 2008-2011, mostly famous calls made in hindsight.
2. **Several of its numbers are wrong.**
   - JPM's own filings show a smaller fall than the "nearly 20 per cent in 8 weeks" caption, and prices above both signal-bar highs (skeptic's check).
   - Goldman's "400%" is about +308%, measured from a later low.
   - PALM's "nearly $100" fall does not fit its own chart.
   - BP's high is printed as 46.60 on one page and 49.50 on another.
3. **A vendor book.** The author co-founded TradeGuider. The charts, indicator texts, interviewees and closing advert all come from the people selling the software and the club. The "about 90% accurate" claim (p.186) is undefined. The same book mocks other vendors' "80% accurate" claims (p.154).
4. **Hidden thresholds and one bar of look-ahead.** TradeGuider's classes ("ultra high", "narrow") are never disclosed. Several signals need the next bar to confirm them, yet the charts mark them on the first bar.
5. **Every failure is explained away afterwards** as "wrong place", "unconfirmed" or "countermanded". Written that way, the method cannot fail. Frozen in code, it becomes testable.
6. **No outside support found.** The skeptic found no peer-reviewed test of VSA signals. Research on volume and returns says the meaning of extreme volume depends on the market, the horizon and the short-selling regime. That contradicts the book's universal rules.

**What is good in it.** The book is a reasonably clear *specification*:
- the close-location and volume-below-the-previous-two-bars definitions;
- explicit windows: 5, 10, 20, 25, 50 and 500 bars;
- the insistence that a signal only counts in the right place and after confirmation;
- stop-entries beyond the signal bar;
- stops at the last point of supply or demand;
- never entering on the extreme-volume bar itself.

These map directly onto our conditional plans.

**What the bot takes:**
- **3 ADOPT rules.** They are measurements and gates; none opens a trade or raises risk:
  - VSA-P0, the bar primitives: relative volume with an hour-of-week factor, relative spread, close location and direction;
  - VSA-M01, every VSA event stamped at the close of the bar that completes it, plus a CI test that enforces it;
  - VSA-D01, a universe and data-quality gate.
- **4 rules ALREADY PLANNED:**
  - W09, effort versus result (T058);
  - K01, structural stops with size from the stop (T023, M§24, WYK-G04/X01);
  - N01, news is never a trigger (T008, M§74);
  - X02, relative strength against BTC (T007, T032).
- **29 Strategy Lab rules,** proposed as one family, **T164 Tier 1**, because Binance klines (volume, taker-buy volume, trade count) are enough:
  - three gates: trend grade G01, right place G02, channel G03;
  - countermanding (M02);
  - eight weakness rules: W01-W08;
  - ten strength rules: S01-S10;
  - the phase label Z01;
  - two level rules: L01, L02;
  - multi-step templates: T01;
  - modifiers: X01, X03, X04.
- **Lab order:**
  1. the frequent single-bar rules first: S02 No Supply, S03 Test, W05 No Demand, W06, W01, plus W09 inside T058;
  2. then the climax family;
  3. then levels and zones;
  4. templates last.
- **Expect most rules to fail after costs.** Nothing from this book trades before backtest, out-of-sample tests, crash replay and PAPER.

**Item verdicts (226 items):** ADOPT 6, ALREADY PLANNED 60, STRATEGY-LAB CANDIDATE 92, KNOWLEDGE ONLY 41, REJECT 27. The 92 Lab items are folded into the rule set and share one trial ledger; they are not 92 separate tests. Most sit in the 29 Lab rules; a few are Lab variants inside M01, K01 and D01 (entry styles, Friston partials, timeframe stacks).

---

## ملخص للمستخدم

- **الكتاب:** «التداول في ظل الأموال الذكية» لغافن هولمز (2011)، 192 صفحة في 3 ملفات. قرأنا كل الصفحات والرسوم البيانية ونوافذ المؤشرات.
- **ما فيه:** طريقة «تحليل الحجم والمدى» (VSA). تقرأ كل شمعة من ثلاثة أشياء: الحجم، والمدى من القمة إلى القاع، وموضع الإغلاق، وتحكم عليها حسب الشموع التي قبلها واتجاه السوق.
  - **إشارات الضعف** تظهر على الشموع الصاعدة، مثل: «لا طلب»، و«ذروة الشراء»، و«الاختراق الكاذب للأعلى».
  - **إشارات القوة** تظهر على الشموع الهابطة، مثل: «لا عرض»، و«الاختبار»، و«النفضة».
- **ما ينقصه:**
  - لا يوجد فيه أي دليل رقمي: لا اختبار تاريخي، ولا نسبة نجاح، ولا تكاليف.
  - أمثلته رسوم مختارة بعد وقوع الحركة، وبعض أرقامه خاطئة، مثل مثال JPM ومثال «400%».
  - المؤلف شريك في الشركة التي تبيع البرنامج، وادعاء «دقة 90%» بلا تعريف.
- **ما يُعتمد الآن:** 3 أشياء لا تفتح صفقات ولا ترفع المخاطرة:
  1. قياسات الشمعة: الحجم النسبي، والمدى النسبي، وموضع الإغلاق.
  2. قاعدة تمنع النظر إلى المستقبل: كل إشارة تُسجَّل عند إغلاق الشمعة التي تؤكدها.
  3. بوابة تمنع التداول عندما تكون البيانات أو السيولة غير صالحة.
- **قواعد الدخول:** 29 قاعدة تذهب إلى مختبر الاستراتيجيات كعائلة واحدة مقترحة برقم T164. أولها: «لا عرض»، و«الاختبار»، و«لا طلب».
  - لا تتداول أي قاعدة قبل الاختبار التاريخي، ثم الاختبار خارج العينة، ثم اختبار الانهيارات، ثم التداول الورقي.
  - نتوقع أن تفشل أغلبها بعد التكاليف.
- **حجم Binance:** هو حجم منصة واحدة، فيُستخدم نسبياً داخل الرمز نفسه فقط، ولا يُعتبر دليلاً على «أموال ذكية».
- **أفكار التلاعب:** أفكار «تلاعب الأموال الذكية» تُستخدم لكشف الفخاخ وتجنّبها فقط. البوت لا يقلّدها أبداً.
- **المخاطرة:** نسبة 2.5% في الكتاب ليست افتراضياً لنا، ولا شيء هنا يغيّر حدودك أو يرفع المخاطرة. لا شيء يضمن الربح.

---

## 2. Verdict counts

### 2.1 Items (226)

| Verdict | Part 1 (p.1-80) | Part 2 (p.80-160) | Part 3 (p.160-192) | Total |
|---|---|---|---|---|
| ADOPT (a measurement, gate or leakage rule; only lowers risk or holds a candidate back) | 2 | 1 | 3 | **6** |
| ALREADY PLANNED | 16 | 23 | 21 | **60** |
| STRATEGY-LAB CANDIDATE (backtest, OOS, crash replay and PAPER before any trade) | 36 | 35 | 21 | **92** |
| KNOWLEDGE ONLY | 19 | 7 | 15 | **41** |
| REJECT | 13 | 8 | 6 | **27** |
| **Total** | **86** | **74** | **66** | **226** |

### 2.2 Formal rules (36)

| Verdict | Rules | Count |
|---|---|---|
| ADOPT | P0, M01, D01 | **3** |
| ALREADY PLANNED | W09, K01, N01, X02 | **4** |
| STRATEGY-LAB CANDIDATE | G01, G02, G03, M02, W01, W02, W03, W04, W05, W06, W07, W08, Z01, S01, S02, S03, S04, S05, S06, S07, S08, S09, S10, L01, L02, T01, X01, X03, X04 | **29** |

### 2.3 All 262 verdicts (items plus rules)

| ADOPT | ALREADY PLANNED | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | REJECT | Total |
|---|---|---|---|---|---|
| 9 | 64 | 121 | 41 | 27 | **262** |

The judge's draft counts were STRATEGY-LAB CANDIDATE 127, ALREADY PLANNED 60, KNOWLEDGE ONLY 55, REJECT 14, ADOPT 6. Section 3 explains every change.

---

## 3. Where the judge and the skeptic disagreed

The judge gave a verdict on all 262 entries. The skeptic gave one on all 36 rules and on 46 items, and said the remaining items inherit the verdict of their rule. This writer resolved 24 explicit disagreements and made 5 consistency changes.

### 3.1 Rules (7)

| Rule | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| VSA-P0 bar primitives | ADOPT | LAB | **ADOPT (measurement only)** | Relative volume, relative spread and close location are measurements. They cannot open a trade or raise size, like WYK-F01 and F03 in BATCH-7. The skeptic's conditions stay: defaults frozen first; never called TradeGuider's classes; shown to the brains only after the base-rate, leakage and quote/base/trade-count checks pass. Whether any class *predicts* anything is tested inside the W and S rules. |
| VSA-G01 trend grade | ALREADY PLANNED | LAB | **LAB** | The EMA inputs are planned (MI-F01, regime engine). But the grade mapping decides which trades happen, and the book's ordering G1 > G2 > G3 is untested. This matches WYK-G01 (LAB) in BATCH-7. |
| VSA-M01 confirmation protocol | ALREADY PLANNED | ADOPT | **ADOPT (the event-time rule)** | Arm-then-trigger already exists in the plan format. What is new is a leakage rule: each event is stamped at its confirming close, with a CI case that fails if a multi-bar pattern shows up in its first bar's feature row. Like ratia-07 in BATCH-1, it can only hold a candidate back. Entry styles (market, stop-entry, confirmed stop-entry) stay Lab variants. |
| VSA-M02 countermand, tested weakness | ALREADY PLANNED | LAB | **LAB** | Invalidation and expiry exist in the plan format. But these specific cancel rules are how the book rescues failed calls, so they must earn their place through the counterfactual P&L of the plans they cancel. The re-entry cap is already planned (RK-54/55). |
| VSA-W09 effort versus result | LAB | ALREADY PLANNED | **ALREADY PLANNED (T058)** | It is the exact rule for TRIAGE T058, which is already a Tier-1 Lab candidate. BATCH-7 classed WYK-F02 the same way. It is still tested, inside T058. |
| VSA-K01 stops and sizing | LAB | ALREADY PLANNED | **ALREADY PLANNED** | Already planned: size from the stop (T023), exchange-side stops (M§24), no adding to losers (M§26) and a net reward-to-risk floor (WYK-G04 rr_min). Structural stops are WYK-X01. Friston-style partials and adds to winners remain Lab variants inside each parent rule's ledger. |
| VSA-X02 relative strength | LAB | ALREADY PLANNED | **ALREADY PLANNED** | Strength against BTC and sector rotation are planned features (T007, T032). The "cause" filter is a counted variant. |

### 3.2 Items (17)

| Items | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| HS1-P10, H2-P10 "works in every market and timeframe" | KO | REJECT | **REJECT** | Stated as fact with no test; same verdict as HS1-C01. The usable lesson, testing each timeframe separately, lives in VSA-D01 and LP. |
| HS1-P15 "the chart never lies; past price does not move future price" | KO | REJECT | **REJECT** | Rhetoric used as an argument. VSA signals are built from past bars too. |
| HS1-N02 planted news and rumours | KO | ALREADY PLANNED | **ALREADY PLANNED** | The defensive response is the planned T004 integrity gate. The techniques themselves stay rejected. |
| HS1-C04 to C09; H2-C01, H2-C06; H3-C03, H3-C06 (outcome and probability claims) | KO | REJECT | **REJECT** | Their only possible use is as evidence. They are hand-picked, and the JPM figures are contradicted by JPM's filings. This is the same logic as CHAN2E-05 in BATCH-1. They survive only as illustrations labelled HINDSIGHT (card HS1-C05). |
| H2-P04 relative volume over 25-50 bars | ADOPT | LAB | **ADOPT** | As for VSA-P0: the measurement form is adopted, not any predictive claim. The robustness check across quote volume, base volume and trade count is a precondition. |
| H3-P12 "visible in hindsight, so visible at the live edge" | ALREADY PLANNED | ADOPT | **ADOPT** | The argument is a non-sequitur. Its reverse, a leakage lesson, becomes the M01 event-time CI rule. |
| H3-P13 "needs enough liquidity" | ALREADY PLANNED | ADOPT | **ADOPT** | Implemented by the VSA-D01 gate (ADOPT). MI-F14 already does part of it. |

### 3.3 Consistency changes by this writer (5 items, following the rule-level decisions)

| Item | Judge | Final | Reason |
|---|---|---|---|
| HS1-W07 AIG early warning | LAB | ALREADY PLANNED | It is W09 rule A, which sits in T058 |
| H2-W12 No Result From Effort | LAB | ALREADY PLANNED | It is W09 rule B, which sits in T058 |
| H2-R07 Wyckoff stock selection | LAB | ALREADY PLANNED | It follows VSA-X02 |
| H2-K02 3:1 reward to risk | LAB | ALREADY PLANNED | The net R:R floor exists (WYK-G04 rr_min, searched 1.0-3.0). 3.0 is one value in that search, not a default |
| H2-K04 wider structural stop, smaller size | LAB | ALREADY PLANNED | Size from the stop is T023 and structural stops are WYK-X01. The structural-against-ATR comparison is a Lab report row |

**ID change.** The judge proposed T163 for the VSA family. BATCH-7 had already claimed T163 for the Wyckoff structure family, so VSA is **T164**. Renumber at the cross-batch merge if needed.

---

## 4. The document and its evidence quality

### 4.1 What it is

| Pages | Content |
|---|---|
| p.1-11 | Cover, copyright, contents, acknowledgements; Foreword by Tom Williams (p.7-8); Introduction and background to VSA |
| p.12-18 | Ch.1: how the author met Williams; Williams' syndicate story and the birth of the software |
| p.19-30 | Ch.2: market manipulation (the Flash Crash, a 2006 Cramer interview transcript, a 2009 Daily Show exchange) |
| p.31-37 | Ch.3: "smart money" against the crowd; the crude-oil 2008 top (Charts VSA 1-2) |
| p.38-53 | Ch.4: beware of the news: JPM (Charts VSA 3-4), BP (5-9), Goldman Sachs (10); Wyckoff's 1914 tape-reading quotation |
| p.54-69 | Ch.5: reading a chart: the three laws, background, trend channels, trigger numbers, timeframes, grading (Charts VSA 11-18) |
| p.70-92 | Ch.6: signs of weakness: up-thrust, Buying Climax, No Demand, two-bar reversal, Top Reversal, Supply Coming In, End of a Rising Market, Gotcha (Charts VSA 19-29) |
| p.93-119 | Ch.7: signs of strength: shakeout, No Supply, bag holding, selling climax, stopping volume, tests, reversal bars, absorption (Charts VSA 30-43) |
| p.120-138 | Ch.8: building a trading plan: self-assessment, timeframe recipes, tick volume, 2.5% risk, 3:1, journal (Charts VSA 44-46) |
| p.139-152 | Ch.9: belief and the Law of Attraction, a reader's letter, the silver 2011 top (Charts VSA 47-48) |
| p.153-157 | Ch.10: why retail traders lose; the closing checklist |
| p.158-183 | Ch.11: interviews: David Weis (p.158-161), Philip Friston (p.162-168), Gary Dayton (p.169-173), Sebastian Manby (p.174-180, with his Charts 1-2), and an SFO profile of Tim Rayment (p.181-183) |
| p.185-190 | Ch.12: interview with Tom Williams |
| p.191-192 | Advert and back cover |

### 4.2 Evidence quality: VERY LOW as trading evidence (about 1 out of 5); fair as a specification

- **No statistics.** The book contains no win rates, samples, expectancy, out-of-sample results or costs, and no count of failed signals. The skeptic checked the full text layer and viewed the pages.
- **Hand-picked charts from one era.** Nearly every example is from 2008-2011, a crisis-and-recovery period: oil in 2008, banks in 2008-09, BP in 2010, silver in 2011. The examples come from US stocks, CME futures and spot FX, where volume is broker tick volume.
- **Look-ahead in the illustrations.** Several signals need the next bar to confirm them:
  - SOS 33 requires the next bar up (dialog box, p.46);
  - No Demand requires a lower next close (p.79);
  - Top Reversal, stopping volume and reversal bars read two bars (p.87, 105, 116);
  - Chart VSA 7 says some signals need next-bar confirmation (p.47).

  Yet the screenshots mark them on the first bar, so any hit rate read off those charts carries one bar of look-ahead (VSA-M01). The confirmation tools themselves (the Gotcha bar, a break of the climax low, the trend tools turning red) are also judged on charts where the outcome is already visible.
- **Escape hatches.** Each failure the book shows is explained afterwards as "wrong place", "unconfirmed" or "countermanded":
  - SLV, p.55 and 109-111;
  - 6A Supply Coming In, Chart VSA 28;
  - PALM bar D, p.118-119;
  - E-mini No Demand C and D, Chart VSA 23;
  - Manby's Chart 1, p.176.

  The book never gives the denominator: how many signals of each kind appeared in total.
- **Vendor marketing.** The author co-founded TradeGuider ("my partner and me", p.6). The charts are supplied by TradeGuider (p.2), and Friston co-wrote its dialog boxes and runs the paid club (p.5, 97). The interviewees promote the club, the software and websites, and the book ends with an advert (p.191).
  - The method's origin is in-sample chart mining: Williams studied thousands of charts, a programmer coded what he saw, and "they worked" within weeks (p.10, 16).
- **Undisclosed thresholds.** "Ultra high", "narrow", the diamonds and the coloured bars are never defined numerically. The book's "no parameters" claim (p.9-10) is false. Every threshold in our rule set is ours.
- **Contradicted by outside data** (the skeptic's check; not re-fetched by this writer).
  - JPM's 10-Q share-price tables give 4Q09 high 47.47 and low 40.04, and 2Q10 high 48.20 and low 36.51.
  - From the 14 Oct 2009 signal close of 46.90, the largest fall within that quarter was therefore about 15%, not "nearly 20 per cent in 8 weeks" (Chart VSA 3 caption, p.39).
  - Both signal-bar highs (47.20 and 47.93) were exceeded on or after their signal days (exact day UNVERIFIED), so a stop just above the signal bar was probably hit before the fall.
  - The book's own charts show the same pattern elsewhere: BP went from the SOS 33 bar's low of 29.00 down to 26.83 before rallying (p.45, 47), and oil rose for about four more weeks, to 147.27, after its signal week (Chart VSA 1).
- **Internal errors.**
  - PALM's "nearly $100.00" fall (p.82) does not fit its 0-20 dollar chart.
  - Williams' "400%" for Goldman (p.53) is about +308% (47.41 to 193.60).
  - BP's later high is 46.60 on p.45 but 49.50 on p.101.
  - The 2.5% risk example switches from a $25,000 to a $20,000 account (p.136).
  - p.55 promises a glossary of indicators at the back that does not exist.
  - The skeptic also reports that the captions of Charts VSA 1 and 2 date the 2008 oil top as 2009.
- **What it is good for:**
  - the bar vocabulary;
  - explicit bar-count windows;
  - the rule that a signal only arms a plan and needs confirmation in the right place;
  - stop-entries beyond the signal bar;
  - stops at the last point of supply or demand;
  - the honest silver example where the method kept the author out (p.54-55).

### 4.3 Systematic tests: what the skeptic found

The skeptic searched on 2026-10-15. This writer did not re-fetch the sources.

- **VSA and Wyckoff.** No peer-reviewed systematic test of VSA or TradeGuider-style signals was found. Practitioners themselves describe Wyckoff reading as judgement. The only quantified VSA results were vendor-blog backtests with small samples and no costs or out-of-sample test. "None exists" is UNVERIFIED: this is a search result, not proof.
- **Volume and returns.** These studies are related to VSA but do not test it:
  - Campbell, Grossman & Wang 1993 (QJE 108(4)): returns on high-volume days tend to reverse in indexes and large stocks.
  - Gervais, Kaniel & Mingelgrin 2001 (J. Finance 56(3)): unusually high or low volume predicts higher or lower next-month equity returns.
  - Llorente, Michaely, Saar & Wang 2002 (RFS 15(4)): the sign depends on whether trading is informed or for hedging.
  - Garfinkel, Hsiao & Hu 2025 (Financial Management 54(3)): in crypto, abnormal volume predicts lower returns, and the effect disappears once margin trading is available.
  - Bianchi, Babiak & Dickerson 2022 (J. Banking & Finance 142): crypto reversal returns concentrate in low-activity pairs.

  Together they say the meaning of extreme volume depends on the market, the horizon and the short-selling regime. That contradicts the book's universal rules and gives no prior for the sign on Binance perpetuals.
- **Technical rules in general.**
  - Sullivan, Timmermann & White 1999 and Bajgrowicz & Scaillet 2012: edges disappear after data-snooping control and low costs.
  - Hudson & Urquhart 2021: no out-of-sample predictability for Bitcoin.
- **Levels.**
  - Osler 2003 (J. Finance 58(5)): in FX, take-profit orders cluster at round numbers and stop-losses just beyond them.
  - Urquhart 2017 (Econ. Letters 159): Bitcoin prices cluster at round numbers with no significant return pattern after them.
- **Volume quality.** Cong, Li, Tang & Yang 2023 (Management Science 69(11)): wash trading above 70% on average on unregulated exchanges.

### 4.4 Single-venue crypto volume: verdict

This batch agrees with BATCH-7 section 4.4.
- Binance futures volume is usable only as a **relative, within-symbol, seasonally normalised** feature.
- The book itself prescribes relative volume against the last 25-50 bars (p.132), argued from spot-FX tick volume (p.129-134). That argument rests on one picture (Chart VSA 45).

Five VSA-specific consequences:
1. **"Ultra high" means unusual on Binance only.** Spikes on other venues are invisible to us (Q1 keeps other feeds off).
2. **Quiet hours.** "Volume below the previous two bars" fires constantly in quiet hours on a 24/7 market. The hour-of-week factor in VSA-P0 is mandatory, and No Demand / No Supply results are split by slot.
3. **Forced flow.** Climaxes, shakeouts and up-thrust wicks on perpetuals are often forced liquidations. forceOrder tags are a size-biased, forward-only sample (T011).
4. **No float.** A perpetual has no float to accumulate or distribute. Telling distribution from short covering needs open-interest change (Tier 2, recorded data).
5. **Robustness gate.** Every rule is re-run on quote volume, base volume and trade count, and rejected if its out-of-sample sign flips. Every volume condition must also beat its price-only twin and a shuffled-volume placebo.

### 4.5 This writer's re-checks

All checks used the PDF text layer, extracted with pdftotext into the session scratchpad. Chart images and dialog boxes were not re-rendered by this writer; the readers checked those at 300 dpi.

- **Identity.** Chapter openings were confirmed at p.12, 19, 31, 38, 54, 70, 93, 120, 139, 153, 158 and 185.
- **Thresholds confirmed in the text:**
  - volume below the previous two bars (p.44, 47, 79, 83, 98);
  - fresh new ground of at least 500 bars (p.40, 76, 92);
  - Buying Climax low broken "usually within 25 bars", with "no exact science" (p.75);
  - 10-20 sideways bars after a climax (p.75);
  - No Demand within 5 bars of a serious SOW, and a SOW "usually within 25 bars" (p.81-82);
  - the 20-bar closing-support wipe-out (p.87);
  - Supply Coming In not shorted in an uptrend when strength lies at least 50 bars back in the background (p.89);
  - the No Supply checklist with price above the top of the climactic bar (p.98);
  - bag holding (p.100);
  - the Test in a Rising Market checklist, including the open-and-body rule (p.112);
  - the absorption test "within 10 bars" (p.117);
  - judging volume and spread by eye against the last 25-50 bars (p.132);
  - the FX recipe of 500 bars, with 200 often enough (p.134).
- **Numbers confirmed:**
  - JPM's signal bars as printed (p.40, 43): 14 Oct 2009 high 47.20, low 46.37, close 46.90; 14 Apr 2010 high 47.93, low 46.78, close 47.73;
  - the $25,000/$20,000 switch and the 2.5% ceiling (p.136); Friston's 2.5% and Tom's 3% (p.165);
  - "approximately 90% accurate" against "40% of the time" (p.186);
  - "80% accurate" quoted as a sales line in a list of what confuses losing traders (p.154);
  - BP's rise from the 26.83 low to $46.60 by 6 January 2011 (p.45), and later to $49.50 (p.101);
  - "nearly $100.00" for PALM (p.82);
  - "Rally 400%" (p.53);
  - the promised glossary (p.55).
- **A merge-relevant detail.** In the AAPL weekly W-bottom, bar C falls below the selling-climax bar B on lower but still high volume, and the market fails to rally (p.108). Holmes therefore allows a secondary test to undercut the climax low. This sides with Villahermosa's "slight undercut allowed" in BATCH-7 S05, not with the classic rule.
- **Not re-checked by this writer:**
  - JPM's SEC 10-Q share-price figures (the skeptic's check, accessions 0000950123-10-047138 and -074254);
  - the "nearly 20 per cent in 8 weeks" caption on Chart VSA 3 (an image);
  - the dates in the captions of Charts VSA 1 and 2;
  - the Goldman Chart VSA 10 path.

---

## 5. Item table (all 226 items)

"Skeptic's warning" is the main reason not to over-trust an item; a dash means none beyond the rule's own warnings. LAB stands for STRATEGY-LAB CANDIDATE, AP for ALREADY PLANNED and KO for KNOWLEDGE ONLY. Rule ids such as W05 mean VSA-W05 (section 6). Pages are book pages.

### 5.1 Part 1 (86 items, p.1-80)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| HS1-W01 | Narrow up bar into new highs on very high volume, Williams' Foreword definition (p.8) | LAB | T164 wave B, VSA-W04 | Test only as VSA-W04, with the W09 effort/result feature; compare with the same bar shape without the volume condition | A mechanism with no statistics. The same bars can come before breakouts (T058). It comes from the method's inventor |
| HS1-W02 | End of a Rising Market (SOW 22): narrow, ultra-high-volume up bar in 500-bar new high ground after a long advance; the author's favourite short (pp.34, 39-43, 78) | LAB | VSA-W04 | Conservative trigger by default (Gotcha bar, then a stop-entry below the next No Demand or up-thrust). Williams' immediate No Demand short is an aggressive variant | The JPM numbers do not hold (section 4.2): JPM's 10-Q tables put the quarter's low about 15% below the signal close, and prices above both signal highs were printed later. Fresh ground is false with under 500 bars. Gaps are rare on perpetuals |
| HS1-W03 | No Demand at a top: higher prices on falling volume after a climactic week (weekly crude, 2008) (pp.34, 53) | LAB | VSA-W05 (ND_SEQ, ND_TOP) | Only after a serious sign of weakness, confirmed by a lower close | Low-volume up bars cluster in quiet hours on 24/7 markets; the hour-of-week factor is mandatory |
| HS1-W04 | Ultra-high-volume down bars closing on their lows after a rally confirm earlier supply (p.35) | LAB | VSA-W08 (confirmation-bar variant) | Moves an armed climax plan to ACTIVE; entries only on a later rally bar | On perpetuals these are often long-liquidation cascades. forceOrder tags are size-biased and forward-only (T011) |
| HS1-W05 | Rule 1: weakness shows on up bars, on unusually high or unusually low volume (pp.38-39, 59, 75) | LAB | VSA-G02 direction constraint | Ablation: ungated, direction-only, full right-place filter | A framing principle, untested |
| HS1-W06 | Supply Coming In (SOW 26): a jump in volume on an up bar, which may instead be a genuine breakout (pp.43, 73, 75, 77) | LAB | VSA-W06 | Downtrend gate, top-of-channel preference and the false-breakout check | Ambiguous by its own definition: label both branches with forward returns |
| HS1-W07 | AIG early warning: ultra-high-volume wide up bar closing well off its high, then a lower close; not a short in an uptrend (pp.57-58) | AP | T058, through VSA-W09 rule A (DIST_WARN) | Test as a tighten-or-reduce variant for open longs inside the T058 experiment | Must not run live before validation; tighter stops mean more stop-outs |
| HS1-W08 | Up-thrust (failed effort to rally, close at or near the low) and its three context cases, with the highest-probability checklist (pp.58, 70-75, 77) | LAB | VSA-W01 | Uptrend with strength behind: no short. Uptrend with weakness behind: LONG_REDUCE feature only. Downtrend with weakness behind: stop-entry short | Evidence is one E-mini session and the AIG chart. The checklist is close to a plain pullback short in a downtrend, so trend-following baselines are mandatory. Many perpetual wicks are short squeezes |
| HS1-W09 | Hidden up-thrust: closes below the prior close inside the prior bar's body; cancelled by a successful low-volume test of its low (pp.55, 74) | LAB | VSA-W02 | Variants A and B with the VSA-M02 TESTED_WEAKNESS negation | The book shows no successful example. It uses the open, which degenerates on 24/7 perpetuals |
| HS1-W10 | Buying Climax: wide up bar, middle close, high or ultra-high volume after a bull run; wait for its low to break, usually within 25 bars (pp.73-77, 79) | LAB | VSA-W03 | Arm only. Shorts come through W01, W05 or W06 after the low breaks | The author calls the window 'no exact science'. Report the share never confirmed. A perpetual has no float to distribute |
| HS1-W11 | Gotcha bar: a wide down bar closing on its low that wipes out months of support after a climax (pp.55, 77-78) | LAB | VSA-W08 | 40-bar window for No Demand or up-thrust entries after it | Works like a Donchian breakdown, so T162 is a mandatory baseline. Its volume is Average on p.77 and High on p.92 |
| HS1-W12 | No Demand: up bar, narrow spread, volume below the prior two bars, next close lower; three trend contexts (pp.40, 66-67, 78-80) | LAB | VSA-W05 | ND_UP is a feature only; ND_TOP and ND_DOWN use a stop-entry short | Volume below the prior two bars fires constantly in quiet hours. The event is stamped at the t+1 close |
| HS1-W13 | Distribution, supply overcoming demand and the 'mushroom' top (pp.14, 39, 66-68, 76) | LAB | VSA-Z01 | A phase label; shorts only through W01, W05 or W06 | A shape seen after the move; the definition is ours. Report the label's flip rate |
| HS1-S01 | Rule 2: strength shows on down bars (pp.43-44, 59) | LAB | VSA-G02 direction constraint | Mirror of HS1-W05; same ablation | A framing principle, untested |
| HS1-S02 | Accumulation and the 'saucer' bottom (pp.14, 44, 48, 50, 68-69) | LAB | VSA-Z01 | Longs only through S02 or S03 once an uptrend has started | A hindsight shape |
| HS1-S03 | No supply as the uptrend begins (p.44) | LAB | VSA-S02 | The stricter p.99 form is the default | Most of the selection power sits in the trend preconditions |
| HS1-S04 | Potential Climactic Action (SOS 33): ultra-high-volume down bar into new lows in a downtrend; the author waits (pp.44-47) | LAB | VSA-S05 | Arm only; triggers are S06, S02 or S03 | BP went about 7.5% below this bar's low (29.00 to 26.83) before rallying. Many such bars are liquidation cascades |
| HS1-S05 | No Supply / Test (SOS 81): narrow down bar on low volume; the background decides its weight (pp.47-48) | LAB | VSA-S02 (low close) and VSA-S03 (middle or high close) | Pre-register the close mode | Some signals need the next bar (p.47), so the event is stamped at t+1 |
| HS1-S06 | A successful low-volume test back into the earlier high-volume zone (pp.20, 48) | LAB | VSA-S03 location (ii) | Zone test with V_t at most 0.3 x the zone bar's volume | One BP chart |
| HS1-S07 | Shakeout (SOS 87) with its low, high and ultra-high volume branches; the Flash Crash read as one (pp.20-21, 50, 63) | LAB | VSA-S01 | Conservative entry after a close above the Shakeout bar's high | Labels applied in hindsight: the Flash Crash eight months later, and Goldman fell two more months after its 'shakeout' week. Liquidation wicks look identical |
| HS1-S08 | Stopping Volume, named only in part 1 (pp.20, 63, 68) | LAB | VSA-S04 | Three contexts | Never fully defined in the book |
| HS1-S09 | Two-bar reversal: wide ultra-high-volume down bar, then a close above its whole range (pp.63, 80) | LAB | VSA-S08 | Strict against relaxed; aggressive against conservative entry | Few examples. The event exists only at bar B's close |
| HS1-S10 | Climactic selling with a middle close (the 9/11 script) (pp.17, 79) | LAB | VSA-S05 middle-close form | Compare with the low-close form | A hypothetical script, not a recorded trade |
| HS1-P01 | The three inputs: volume, spread and close; the open is ignored (pp.16, 56-57) | ADOPT | VSA-P0; Phase 10 MI-F02 extension | Frozen classes labelled DATA, plus the taker-buy share | TradeGuider's thresholds are undisclosed; our classes are ours and must never be called equivalent |
| HS1-P02 | Three laws; effort versus result on the AIG chart (pp.56-57) | AP | T058 (VSA-W09) | The ER feature; test both outcomes | The same bars can precede breakouts |
| HS1-P03 | Volume is only half of the analysis (pp.10-11) | KO | Background | LP baseline (a), the rule without its volume condition, tests it | - |
| HS1-P04 | Background windows used in the book: 50, 500, 120 and 750 bars (pp.35-36, 49, 57, 60, 73) | LAB | VSA-G02, VSA-P0 | Pre-register each window with a range | Choosing lookbacks after seeing results is leakage |
| HS1-P05 | Ultra-high and ultra-low volume are the footprints (pp.36, 42, 74) | ADOPT | VSA-P0 volume classes | UltraHigh must also be the 30-bar maximum; a percentile variant is kept | Binance-local extremes only; other venues are invisible |
| HS1-P06 | Indicators measure imbalance; a second signal plus context makes the trade (pp.55, 70) | AP | Conditional plans (brain AMENDMENT 1) | The VSA-M01 arm-then-trigger protocol | - |
| HS1-P07 | Fresh new ground: no trading at the level for at least 500 bars (pp.39-40, 76) | LAB | VSA-P0 FNG helper; W03, W04 | False when the history is shorter than 500 bars | 500 daily bars is about 1.4 years |
| HS1-P08 | Wyckoff phases and the syndicate cycle (pp.10, 14-15, 76) | KO | Background; BATCH-7 (T163) | Phase labels come only from VSA-Z01 or the T163 state machine | - |
| HS1-P09 | Professionals sell into rallies: suckers' rallies and stop hunting (pp.36, 58, 65) | KO | Card H3-P09; T031 stop hygiene | Do not chase high-volume breakouts; keep stops away from obvious levels | A narrative only |
| HS1-P10 | The same principles in every market and timeframe, down to tick charts (pp.7, 40, 47, 70, 75) | REJECT | - | Test each timeframe, tier and contract family separately; 1m-5m are research only | Universality is asserted, never tested |
| HS1-P11 | Volume spikes at the open are genuine (pp.71, 80) | AP | T008 hour-of-week profile; VSA-P0 seasonal factor | Normalise funding-time, 00:00 UTC and TradFi session spikes | - |
| HS1-P12 | Trend-channel zones: buy low in an uptrend channel, sell high in a downtrend channel (pp.59-60) | LAB | VSA-G03 | A location filter | Channels are drawn by hand in the book |
| HS1-P13 | VSA trigger numbers: levels of ultra-high-volume reversal bars at resistance (pp.61-62, 64-65) | LAB | VSA-L02 | Level store; reaction test against matched random levels | One 6B example |
| HS1-P14 | Mushroom tops show first on the smallest timeframe (pp.67-68) | LAB | VSA-Z01 | The roll-over trigger must appear on TF3 first | An untested lead claim |
| HS1-P15 | 'The chart never lies; past price does not move future price' (pp.32, 35-36, 41-42) | REJECT | - | VSA must beat LP baselines (a) to (e) | Rhetoric: VSA signals are built from past bars as well |
| HS1-P16 | 'No parameters, no optimisation' (pp.9-10) | REJECT | - | Our version exposes about 60 parameters and freezes them before any OOS test | Hidden thresholds are still parameters |
| HS1-P17 | Tick volume and continuous imbalance (pp.10, 56) | AP | D19 aggTrade, MI-F08, T036; VSA-P0 | Trade count and taker-buy share serve as robustness checks | - |
| HS1-P18 | Old support and resistance recur; cycles of about 10 years (pp.42-43, 49, 60) | KO | Tested through VSA-L02 | - | Hand-picked; most perpetuals lack 10 years of history |
| HS1-P19 | Momentum can carry price beyond the signal (p.76) | KO | Card on VSA-W03 and M01 | Measure the excursion above the climax high | - |
| HS1-P20 | Sideways markets are harder to read (p.31) | LAB | VSA-G01 RANGE state | Compare VSA expectancy inside and outside RANGE | - |
| HS1-T01 | The four Ps: practice, patience, perseverance and a plan (p.54) | AP | Brain AMENDMENT 1; Phase 13 PAPER | - | - |
| HS1-T02 | Trade with the trend; take signals only in the right place (pp.58-59, 64, 71, 74) | LAB | VSA-G01, G02 | Grade G1 by default plus the right-place filter | The filters were added after failures; count every one as a trial |
| HS1-T03 | Short only after the downtrend is confirmed (pp.35, 39, 58, 62) | LAB | VSA-M01; W03 break of the climax low | Confirmation triggers | - |
| HS1-T04 | Don't pick tops and bottoms; wait for the lower-risk entry (pp.44, 46-47, 76) | LAB | VSA-M01 item 6 | Conservative and aggressive entries as separate variants | - |
| HS1-T05 | The three-part BP set-up (pp.46-47) | LAB | VSA-T01 template T-A | Compare with its single-step components | Fitted to one episode; needs a state-machine primitive in the plan grammar |
| HS1-T06 | Grade every trade 1-3 by timeframe agreement (pp.66-67) | LAB | VSA-G01 | G2 at half size only in the Lab; any live grade factor is downward-only through D-08 after M§72 | The book does not link grade to size |
| HS1-T07 | Five questions before a counter-trend short (pp.64-65) | LAB | VSA-L02 gate | Grade G3, x0.25 size in the Lab, NO_TRADE by default | Question 5 must be inverted to make sense |
| HS1-T08 | Choosing timeframes and drawing a Wyckoff trend channel (pp.60-61) | LAB | VSA-G03, VSA-D01 | Pre-registered stacks S15, S1h, S4h | Choosing timeframes by trial and error is leakage |
| HS1-T09 | Trend on at least three timeframes with proprietary trend tools (pp.72-73) | LAB | VSA-G01 | Our EMA trend states with persistence counts | No equivalence with TradeGuider may be claimed |
| HS1-T10 | Log unusual volume next to the news; check again six months later (p.36) | AP | MI-W7 detector log; Phase 12 event study; VSA-N01 tags | A point-in-time event study | Informal, with no numbers |
| HS1-R01 | Stop at the last point of accumulation, on an odd number (pp.63-64) | AP | M§24; T031; VSA-K01 | Structural stop anchor plus the round-number nudge | - |
| HS1-R02 | Size from the stop width; add only while winning (p.64) | AP | Phase 4 sizing (T023); T162c pattern | Adds only as a Lab variant after the parent rule passes | Never add to a loser (M§26, RK-55) |
| HS1-R03 | Stand aside for major scheduled news; trade the reaction (p.64) | AP | T008 m_event; VSA-N01 | Stand-aside window | Never a news signal |
| HS1-R04 | High leverage is not sane; there is no easy money (pp.26, 28) | AP | Phase 4 leverage caps; M§27 | - | - |
| HS1-R05 | Even large funds fail (pp.29, 31) | KO | Background | - | - |
| HS1-R06 | Flash Crash: busted trades and unreliable prints (pp.19-21) | AP | M§55; T079 crash replay; VSA-D01 glitch rule | T056 stays Lab-only | - |
| HS1-N01 | Good news at tops, bad news at bottoms (pp.8, 17, 21-22, 32-50, 53) | AP | M§74, T008, T013; VSA-N01 tags | Never a trigger | Hand-picked headlines with no event study |
| HS1-N02 | News and rumours planted by syndicates; the Cramer interview (pp.15, 23-24, 38) | AP | T004 market-integrity gate | Defensive use only | The techniques themselves stay rejected even if profitable (T031) |
| HS1-N03 | The crowd's 'tick the box' reasoning on good news (p.42) | KO | Background | Testable only through VSA-W04 plus event tags | - |
| HS1-PS01 | Fear and greed drive the market (pp.21, 53) | AP | Deterministic fast layer; Risk Engine | - | - |
| HS1-PS02 | People act as a herd (pp.21, 31) | KO | - | - | - |
| HS1-PS03 | The five tools the crowd loses with, including back-tests and black boxes (p.32) | KO | Framing for user-facing reports | Our difference must be honest validation | The book itself sells proprietary signal software |
| HS1-PS04 | Contrarian mindset (pp.49, 54) | KO | VSA-X04 is the testable form | - | - |
| HS1-PS05 | Chart reading is a learned skill (pp.18, 30, 36-37, 54) | KO | - | - | - |
| HS1-PS06 | Be the predator, not the prey (pp.21-22, 29) | KO | Detection of traps only | - | Predatory tactics stay rejected (T031) |
| HS1-PS07 | System-hopping fails (p.7) | AP | Lab promotion only (M§28, M§37, T034) | - | - |
| HS1-PS08 | Too much information gets in the way (pp.8, 34, 48) | KO | - | - | - |
| HS1-E01 | Williams' Foreword: learn what volume implies; sell into good news (pp.7-8) | KO | Background | - | The method's inventor and the vendor's chairman |
| HS1-E02 | Williams: the market needs losers (pp.17, 48, 53) | KO | - | - | - |
| HS1-E03 | Wyckoff on tape reading, 1914 (pp.50-52) | KO | Background; Wyckoff batches | - | - |
| HS1-E04 | Quoted outsiders: Buffett, Ferrari, Spitzer, Twain (pp.21, 29, 38, 54) | KO | - | - | Rhetoric |
| HS1-C01 | VSA as the 'Holy Grail', working in every market and timeframe (pp.7, 9-10, 40, 47, 70, 75) | REJECT | Card | Never cite; at most a claim to falsify | No sample, no costs. Data-snooping studies find such edges vanish |
| HS1-C02 | TradeGuider software claims (pp.9-11, 16) | REJECT | - | - | Vendor claims; the rules were mined from charts and then illustrated with charts |
| HS1-C03 | At least 80% of volume is professional money (p.8) | REJECT | Card | Volume is activity, not intent | Perpetual volume is largely market makers, arbitrage, liquidations and retail |
| HS1-C04 | The 2008 oil call made in advance (pp.34-35, 45, 53) | REJECT | - | A hindsight illustration only | One self-reported call; price rose four more weeks after the signal week |
| HS1-C05 | JPM: 'nearly 20 per cent in 8 weeks', twice (pp.39, 42-43) | REJECT | Card; VSA-W04 test design | Always measure the excursion beyond the signal high | JPM's own 10-Q tables contradict it (section 4.2) |
| HS1-C06 | BP nearly doubled after the oil-spill climax (pp.44-45, 48) | REJECT | Shape kept in VSA-T01 T-A | - | Price fell below the signal bar first; two different highs are printed |
| HS1-C07 | Goldman Sachs 47.41 to 193.60, called a 400% rally (pp.50, 53) | REJECT | - | - | About +308%, measured from a later low |
| HS1-C08 | The Flash Crash as a precursor of new highs (p.21) | REJECT | Risk lesson via HS1-R06 | - | Labelled eight months later |
| HS1-C09 | 6B 949-tick fall; E-mini 9-point fall (pp.62, 70) | REJECT | - | - | Single examples, no trade log |
| HS1-C10 | Williams' syndicate years and early retirement (pp.14-16, 53) | KO | No card | - | Unverifiable |
| HS1-C11 | Markets are deliberately manipulated and never change (pp.13-15, 19-30) | REJECT | Card; T004 defensive | Treat 'markets never change' as false | Contradicts our regime-change and walk-forward design |
| HS1-C12 | Silver: a warning that never became a trade (pp.54-55) | KO | Card for VSA-M01/M02 | Shows 'arm, do not enter' | Still a single case |

### 5.2 Part 2 (74 items, p.80-160)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| H2-W01 | No Demand defined; not bearish in an uptrend with strength behind it (pp.80-81) | LAB | VSA-W05 ND_UP | A feature, never a short | Chart VSA 23's two failed No Demand bars are explained after the fact |
| H2-W02 | No Demand at tops: within 5 bars of a serious SOW, in new ground or at old resistance, with a SOW usually within 25 bars (pp.81-83) | LAB | VSA-W05 ND_TOP | Sell stop below the bar's low | PALM's 'nearly $100' fall on p.82 does not fit its own chart |
| H2-W03 | No Demand in a downtrend; the high-quality form; stop above the last supply (pp.84-85) | LAB | VSA-W05 ND_DOWN | VSA-K01 stop anchor | - |
| H2-W04 | High-quality up-thrust in a downtrend at an earlier No Demand area (p.85) | LAB | VSA-W01 | Sell stop below its low | One HMV chart |
| H2-W05 | Top two-bar reversal at resistance; bar B wipes out 20 bars of closing support (pp.85-87) | LAB | VSA-W07 | Re-test entry via No Demand | The 20-bar threshold comes from one example |
| H2-W06 | Top Reversal: ultra-high-volume up bar, then a close below its low (pp.87-88) | LAB | VSA-W07 subtype | - | No chart; 'majority of cases' is unquantified |
| H2-W07 | Supply Coming In: high-volume wide up bar, lower next close; short only in a downtrend (pp.88-91) | LAB | VSA-W06 | Gated against ungated | The book's own uptrend examples fail |
| H2-W08 | End of a Rising Market restated: the narrow spread is what matters (pp.91-92) | LAB | VSA-W04 | Ablate the narrow-spread condition | Rare |
| H2-W09 | Gotcha bar defined (pp.82, 92, 110) | LAB | VSA-W08 | - | Same PALM figure problem |
| H2-W10 | Hidden up-thrust inside an uptrend carries less weight; a low-volume test of its low cancels it (pp.109-111) | LAB | VSA-W02 with VSA-M02 | TESTED_WEAKNESS | One SLV chart |
| H2-W11 | Buying Climax, then up-thrust, then No Demand: the silver 2011 top (pp.150-151) | LAB | VSA-T01 template T-B | Compare with its components | Fitted to one famous top; the scanner is proprietary |
| H2-W12 | No Result From Effort at old supply (pp.117-118) | AP | T058, through VSA-W09 rule B, run with VSA-S09 | Label both branches | PALM bar D's expected fall never came |
| H2-W13 | Stopping Volume in a downtrend is bearish: do not buy (pp.103-104) | LAB | VSA-S04 SV_DOWN | A short-priority feature for the W rules | - |
| H2-S01 | Shakeout: definition and volume branches (pp.93-97, 99) | LAB | VSA-S01 | - | Hindsight labels; liquidation cascades look the same |
| H2-S02 | After a Shakeout, wait for price above its high, then a low-volume test (pp.94-97) | LAB | VSA-S01 conservative entry | Against the aggressive test of the Shakeout close | The conservative entry is a breakout entry: T162 baseline |
| H2-S03 | No Supply with its full entry checklist (pp.97-100) | LAB | VSA-S02 (start Lab work here) | Ablation ladder | Two charts; the definition differs between pp.98 and 99 |
| H2-S04 | Test in a Rising Market checklist (pp.111-114) | LAB | VSA-S03 location (i) | Close-mode variants | One live trade; the body rule degenerates on perpetuals |
| H2-S05 | Bag Holding (p.100) | LAB | VSA-S07 | Variant A (immediate) against B (wait) | No chart, rare, and its gap condition rarely applies |
| H2-S06 | Selling Climax (pp.100-101, 107) | LAB | VSA-S05 | - | - |
| H2-S07 | Stopping Volume in an uptrend (pp.101-103) | LAB | VSA-S04 SV_UP | Buy stop above the bar | One BHP chart |
| H2-S08 | High-volume test and the W-shaped bottom (pp.107-108) | LAB | VSA-S06 | Volume shrinking across pull-backs | One AAPL weekly chart |
| H2-S09 | Test defined, with the book's test categories (pp.105-107, 109, 127) | LAB | VSA-S03 category labels | Only bullish categories may trigger a long | The definitions disagree across authors |
| H2-S10 | Stopping Volume in a range and Strength Coming In: neutral (pp.104-105) | LAB | VSA-S04 SV_RANGE | Low priority | Expect it to fail after costs |
| H2-S11 | A sign of weakness that gets tested turns bullish (pp.109-111) | LAB | VSA-M02 TESTED_WEAKNESS | Cancel shorts; allow S03 longs | One example; an escape-hatch risk |
| H2-S12 | Reversal bars / bottom reversal (pp.80, 115-117) | LAB | VSA-S08 | - | Stop hunts 'almost to the tick' are anecdote |
| H2-S13 | Absorption volume: pushing through old supply, then a test within about 10 bars (pp.117-119) | LAB | VSA-S09 (with W09 rule B) | The 10-bar test window | One PALM weekly chart |
| H2-P01 | Right place against wrong place: the trend and background filter (pp.80-81, 89-91, 100, 103, 156) | LAB | VSA-G02 | Three-way ablation with the counterfactual of vetoed signals | Unfrozen, this filter makes every failure explainable |
| H2-P02 | Always wait for confirmation; many patterns need 2-3 bars (pp.80, 86-87, 91, 109, 111, 156) | AP | Conditional plans; VSA-M01 | - | - |
| H2-P03 | No volume extreme is good or bad on its own (pp.87-88, 118, 150) | KO | Inside VSA-G02 and the S09/W09 branches | - | The literature agrees the sign depends on context |
| H2-P04 | Relative volume against the last 25-50 bars; tick volume is enough (pp.84, 129-133) | ADOPT | VSA-P0 | Robustness across quote volume, base volume and trade count | The evidence is one chart |
| H2-P05 | Strength on down bars, weakness on up bars (pp.84, 91, 94, 114, 156) | LAB | VSA-G02 | Stop-entries rather than market chases | - |
| H2-P06 | Trade with the trend on at least three timeframes (pp.91, 97, 110) | AP | Regime engine mtf_alignment; VSA-G01 | - | Possibly just momentum |
| H2-P07 | Background lookback of at least 50 bars; the last highest-volume bar (pp.98, 114-115) | LAB | VSA-G02 HV1 anchor; VSA-K01 | Pre-register | - |
| H2-P08 | Trend channels give location (pp.91, 113-114, 156) | LAB | VSA-G03 | Causal construction | - |
| H2-P09 | Ultra-high volume means supply remains and must be tested (pp.93, 98-99, 112-113, 116) | LAB | VSA-M01 DELAY | - | - |
| H2-P10 | Lower timeframes lead; VSA works on any timeframe (pp.113, 116, 125-127, 156) | REJECT | - | Test per timeframe; the lead claim only through the VSA-S08 test | One chart pair |
| H2-P11 | Wyckoff's three laws (pp.87, 117, 123) | AP | T058 (VSA-W09) | - | - |
| H2-P12 | Trigger numbers projected from unusual-volume bars (pp.128-129, 159) | LAB | VSA-L02 | Level store as DATA; reaction test | - |
| H2-P13 | Countermanding indicators (pp.89, 104, 118-119) | AP | Plan invalidation; VSA-M02 | - | An escape hatch: audit its counterfactual |
| H2-P14 | How the smart money act across timeframes; futures lead spot (pp.134-135) | KO | - | Ignore the spot-lead part (futures only) | - |
| H2-P15 | The book's closing checklist (pp.155-157) | KO | Card; brain discussion prompt | Each question maps to a computed feature | - |
| H2-R01 | Let the market come to you: stop-entry beyond the signal bar (pp.81, 84-85, 98-99, 102, 109) | AP | Phase 10-11 trigger engine; T012; VSA-M01 | Local level-cross trigger then a price-capped IOC; worse-of fills in the Lab | Exchange-side conditional entries would need the algoOrder endpoint (Phase 5) |
| H2-R02 | Timeframe recipes by market (pp.97-98, 128-129, 134) | LAB | VSA-D01 stacks | Bar counts become history requirements | The E-mini 1-5 minute recipes are research only |
| H2-R03 | At least 75% of timeframes agreeing (pp.129, 134-135) | LAB | VSA-G01 alignment | Validate the threshold | - |
| H2-R04 | Building a plan: self-assessment, one market, demo practice (pp.120-125, 135-136) | AP | Lab, PAPER, then live (M§37, M§77); VSA-D01 starts on T1 | - | - |
| H2-R05 | Journal and record the reasoning (pp.137-138) | AP | M§47/M§59; MI-W7 | - | - |
| H2-R06 | Liquid, volatile instruments; learn each one's personality (pp.124-125, 156) | AP | MI-F14; VSA-D01 | - | - |
| H2-R07 | Wyckoff's stock-selection rules (pp.123, 129) | AP | T007, T032; VSA-X02 | The 'cause' filter as a counted variant | - |
| H2-R08 | Aggressive against conservative entries (pp.82, 96, 100, 117) | LAB | VSA-M01 item 6 | Never mixed at runtime | - |
| H2-K01 | Never risk more than 2.5% per position (p.136) | AP | Phase 4 user-owned limit | - | The author's personal ceiling; the example switches from $25,000 to $20,000. Never our default |
| H2-K02 | At least 3-to-1 reward to risk, set before entry (p.137) | AP | Phase 4 net R:R floor (WYK-G04 rr_min); VSA-K01 | 3.0 is one value in the search, not a default | Untested; a high floor can cut expectancy |
| H2-K03 | Always a stop, plus a far emergency stop (pp.85, 137, 156) | AP | M§24; T079 | - | - |
| H2-K04 | Smaller size with a wider, structural stop (pp.85, 118, 137) | AP | T023 sizing; WYK-X01; VSA-K01 | Report structural against ATR stops by MAE | - |
| H2-K05 | Cut losses; do not hope (pp.121, 136-137, 154-155) | AP | M§26 | - | - |
| H2-K06 | Trade only money you can afford to lose (p.121) | AP | User-owned limits; M§77 | - | - |
| H2-K07 | Get back in after an up-thrust stop-out (pp.82, 116) | AP | RK-54/55; VSA-M02 | Only as a new plan at no larger size | Close to loss-chasing |
| H2-N01 | Read the news contrarily and trust the chart (pp.81, 87-88, 91-93, 100-103, 134, 151, 156) | AP | M§74, T008, T013; VSA-N01 tags | - | Anecdotes |
| H2-Y01 | Patience: wait for your bus (pp.104, 111) | AP | NO_TRADE default | - | - |
| H2-Y02 | Belief and the Law of Attraction, Chapter 9 (pp.138-145, 150-152) | REJECT | - | - | Unproven by the author's own admission; not applicable to software |
| H2-Y03 | Rakesh Kumar's letter: the 10% and the 90% (pp.146-149) | KO | - | - | Unsourced figures |
| H2-Y04 | Practise until execution is automatic (pp.135-136) | AP | Paper and replay (Phases 12-13) | - | - |
| H2-Y05 | Decision environment; being 'in the zone' (pp.138, 153) | KO | - | - | - |
| H2-Y06 | Ten reasons retail traders lose (pp.153-154) | AP | Existing controls; T059 feature ablation | - | - |
| H2-Y07 | Traits of winners; the Ali Baba story (pp.154-155) | KO | - | - | - |
| H2-Y08 | No Holy Grail; guaranteed-profit marketing is false (pp.120-121, 127, 153-154) | AP | M§27 | - | - |
| H2-E01 | Weis: act only on market-generated information (pp.158-159) | KO | Batch 5 merge | - | 'High degree of certainty' is unproven |
| H2-E02 | Weis: what Wyckoff examined (p.159) | AP | MI-F01/F02; VSA-P0 | - | - |
| H2-E03 | Weis: Point and Figure measures cause and targets (p.160) | LAB | VSA-X03 (Tier 3) | - | Targets unproven |
| H2-C01 | Price outcomes from chart examples (pp.82, 85, 92, 94, 100-102, 151) | REJECT | Card HS1-C05 | Illustrations only | No denominator of failed signals |
| H2-C02 | Live-trade and track-record claims (pp.91, 96-97, 111, 122, 134, 144, 150-151) | REJECT | Card H3-C07 | - | Sources tied to the vendor |
| H2-C03 | 90% of tick volume is professional; tick volume matches exchange volume (pp.130-134) | REJECT | Card HS1-C03 | The relative-volume idea survives only as VSA-P0 tests | Unsourced; one picture |
| H2-C04 | The Flash Crash came from stolen HFT code (pp.120-121) | REJECT | - | - | Speculation, admitted |
| H2-C05 | 90% lose and belief is the only difference (pp.146-149) | REJECT | Card H3-C01 | Expectancy with confidence intervals, never win rate | Unsourced; win-rate fallacy |
| H2-C06 | Unquantified probability language (pp.82, 88, 96, 103, 113, 136) | REJECT | Card H3-C01 | Each phrase is now a pre-registered hypothesis | - |

### 5.3 Part 3 (66 items, p.160-192)

| ID | Item (pages) | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| H3-W01 | Buying climax (Dayton): wide ultra-high-volume up bar closing off the high, late in an advance (pp.171-172) | LAB | VSA-W03 | Close location kept as a feature in [0.2, 0.7] | High volume early in a move is positive |
| H3-W02 | Topping process: climax, reaction, then a no-demand rally (pp.171-172) | LAB | VSA-T01 template T-C | Stop above the rally high | Described in words only |
| H3-W03 | No demand after weakness: operators hold price up while unloading (pp.171-172, 179) | LAB | VSA-W05 ND_TOP | Time-of-day-normalised volume | - |
| H3-W04 | Excessive volume on an up bar shows supply; the next bars decide (pp.178-179, 185) | LAB | VSA-W06; W09 RF feature | Test both outcomes | Tom's p.185 text repeats Manby's article: one source, not two |
| H3-W05 | Manby's hidden up-thrust after a climax; short on a second lower high (Chart 1) (p.176) | LAB | VSA-W02 variant B | Hard stop above the swing high | Chart 1 shows price back at the old high within a month |
| H3-W06 | Teledyne up-thrust anecdote (p.166) | KO | Note on the W01 card | 'It may be an up-thrust' never widens or removes a stop | Anecdote |
| H3-W07 | Low-volume up bars approaching an old top or a trend line (pp.179-180) | LAB | VSA-L01 HOLD short | - | 'Fairly safe' is not quantified |
| H3-S01 | Friston's favourite long: a test back into the accumulation area (pp.163-165) | LAB | VSA-S03 location (ii) | Stop below the zone | - |
| H3-S02 | A down close on massive volume after days or weeks of panic selling (p.170) | LAB | VSA-S05 arming | Then an S03 test | - |
| H3-S03 | High-volume bars are two-sided; wait for confirmation (pp.163, 179, 185) | LAB | VSA-M01 item 1 | Compare with a market-on-close entry | - |
| H3-S04 | Shakeout, then a test of supply at the same level (pp.174-175) | LAB | VSA-S01 aggressive entry; VSA-S03 location (iii) | Low-volume test as the default | Volume is not specified |
| H3-S05 | Secondary reaction to a higher low after a shakeout, climax or spring (Chart 2) (pp.176-177) | LAB | VSA-S10 | Volume branch as a parameter | Chart 2 marks a HIGH-volume bar, unlike Friston's low-volume test; spot FX tick volume |
| H3-S06 | Low-volume narrow down bars below an old top (p.179) | LAB | VSA-L01 ABSORB_EXPECTED | Vetoes shorts at that resistance in the Lab | - |
| H3-P01 | What VSA reads: volume, spread and close; the open is not used (pp.185-186) | ADOPT | VSA-P0 | Day-boundary shift check on daily bars | - |
| H3-P02 | Rising prices create demand: the operator's mark-up (pp.179, 185) | KO | VSA-W09 RF / DIST_WARN | - | A narrative |
| H3-P03 | Fear makes the volume at bottoms, greed at tops (p.164) | KO | T011, funding, VSA-X04 | - | - |
| H3-P04 | High volume early in a move is positive; late in a move negative (pp.170-171) | LAB | VSA-G02 phase modifier | EARLY/LATE tag | - |
| H3-P05 | Wyckoff's Composite Operator (p.170) | KO | Background; BATCH-7 | - | - |
| H3-P06 | Round numbers as trigger numbers (silver near $50) (p.171) | LAB | VSA-L02 | Against matched non-round levels | Bitcoin prices cluster at round numbers with no return pattern after them (Urquhart 2017) |
| H3-P07 | At a level: a wide bar on rising volume breaks it; no demand or a test holds it (pp.179-180) | LAB | VSA-L01 | Hold and break rates against the base rate | 'We know' is unquantified |
| H3-P08 | Path of least resistance; early-rally whipsaws; false drives (pp.178-180) | KO | VSA-K01; MI-DET02 | - | - |
| H3-P09 | Professionals hide volume and hunt stops (pp.177-178) | KO | Card; T031 | - | Unverified |
| H3-P10 | Volume is the consensus of professionals who close bad trades fast (p.186) | AP | M§24, M§26 | - | - |
| H3-P11 | Syndicates' accumulation and distribution drive bull and bear moves (pp.187-189) | KO | Card | - | A perpetual has no float; open interest is needed |
| H3-P12 | Signals obvious in hindsight must be visible at the live edge (p.185) | ADOPT | VSA-M01 event-time rule; Phase 12 leakage CI | - | The argument is a non-sequitur; what is adopted is its leakage lesson |
| H3-P13 | Works in all markets given enough liquidity and volume (pp.166, 170, 188) | ADOPT | VSA-D01 gate | - | Universality itself is not adopted |
| H3-P14 | VSA reads in real time; the background gives the trend (p.162) | LAB | VSA-G02 background snapshot | - | - |
| H3-P15 | The chart never lies; do the opposite of retail (pp.188, 190) | KO | VSA-X04 | - | - |
| H3-P16 | VSA rules were computerised into automatic signals (pp.185-188) | AP | Brain AMENDMENT 1; LR 6.1 | New grammar primitives need a human-approved release | - |
| H3-R01 | Friston: stop below accumulation, sell half on weakness, buy it back on a test (p.165) | LAB | VSA-K01 partials variant | - | A buy-back while the remainder is under water is refused (RK-55); his setting is unlevered stocks |
| H3-R02 | Never enter on the extreme-volume bar (pp.163, 171-172) | LAB | VSA-M01 item 1 | - | - |
| H3-R03 | Friston would not buy this way on a future (p.164) | KO | Card | Funding counted in Lab costs | - |
| H3-R04 | VSA as a cross-check; cut size sharply on disagreement (p.186) | LAB | VSA-X01 | Validate before the D-08 slot | An uncalibrated factor can cut winners |
| H3-R05 | Fundamentals only to screen; the chart decides (p.163) | AP | MI-F14; T004 | - | - |
| H3-R06 | Replay 500 bars one at a time; review every loss (pp.167, 190) | AP | Walk-forward; M§47 | - | - |
| H3-R07 | Trading as a business with a plan (p.168) | AP | M§37, M§77 | - | - |
| H3-R08 | Rayment: counter-trend at crowded trades, daily anchor, 1-3 day holds (p.183) | LAB | VSA-X04 (Tier 2) | Record the data first (Q7) | One sentence in a magazine reprint |
| H3-R09 | DW: Point and Figure filters noise and sets targets (pp.160-161) | LAB | VSA-X03 (Tier 3) | - | Unproven |
| H3-R10 | Reading the market and trading it are separate skills (p.186) | AP | Architecture (brains, fast layer, Risk Engine) | - | - |
| H3-K01 | Risk management is rule one; skip trades whose risk is too high (pp.165, 167) | AP | Phase 4 | - | - |
| H3-K02 | About 2.5% of capital per position (around 40 stocks); Tom 3% (p.165) | AP | Phase 4 user-owned limits | - | A capital allocation, not stop risk. Never copy |
| H3-K03 | Losses are inevitable, even for professionals (pp.163, 166) | AP | T014, T139 | - | - |
| H3-K04 | Crash memories: 1973-74 and 1987 (pp.162, 165) | AP | T079 crash replays | Optionally add November 2022 (FTX) | - |
| H3-K05 | The market is treacherous and needs losers (p.189) | AP | M§55; Lab gates | - | - |
| H3-N01 | Bad news at bottoms, good news at tops (pp.164, 171, 189-190) | AP | M§74, T008; VSA-N01 tags | - | Anecdotes |
| H3-N02 | News timed by insiders to hit stops (pp.174, 178) | AP | T008; VSA-N01 | Do not encode the 'last two weeks' timing | Unverified |
| H3-N03 | Do not be swayed by news (pp.166-167, 182, 187-188) | AP | M§74; VSA-N01 | - | - |
| H3-Y01 | Re-program yourself against instinct (pp.166, 190) | AP | INV-18 grounded facts; brain B8 | Plan prompts require volume and spread evidence | - |
| H3-Y02 | Belief in one tested method; 'more than one clock' (p.172) | AP | LR 6.1 pre-registration | - | - |
| H3-Y03 | Fear, hope and greed (p.178) | AP | Phases 4-5 | - | - |
| H3-Y04 | Stress in a live trade; learn VSA in stages (p.175) | KO | Lab order waves A-D | - | - |
| H3-Y05 | Computerise the logic to remove emotion (p.187) | AP | Deterministic fast layer | - | - |
| H3-Y06 | Rayment: an independent mind; no complacency (pp.181-183) | AP | T034; M§47 | - | - |
| H3-Y07 | Human behaviour changes slowly, so Wyckoff stays relevant (p.170) | KO | - | Re-validate on Binance data | Perpetuals add liquidations, funding, 24/7 trading and bots |
| H3-Y08 | Calm about losses as an investor (p.166) | AP | Phase 4 limits | - | - |
| H3-C01 | VSA signals are 'approximately 90% accurate' (pp.185-186) | REJECT | Card | - | Undefined; the same book warns against '80% accurate' sales claims (p.154) |
| H3-C02 | Point and Figure gives 'very reliable' signals (pp.160-161) | REJECT | VSA-X03 tests the target only | - | - |
| H3-C03 | Rayment: 44% contest win; 35% a year possible (pp.181, 183) | REJECT | Card H3-C07 | Benchmarks, never targets (M§27) | One year; survivorship; no drawdown data |
| H3-C04 | Loss statistics: 85% of options, 50% of stock traders, 90% of futures traders (p.188) | REJECT | Card H3-C01 | - | Unsourced; the options reasoning is wrong |
| H3-C05 | Testimonials without figures (pp.162-192) | REJECT | Card H3-C07 | - | Commercial ties |
| H3-C06 | Hunt brothers' silver, silver at $50 in 2011, BP at an eight-year low (pp.164, 171) | REJECT | Card HS1-C05 | - | Hindsight |
| H3-C07 | Promotional content and conflict of interest throughout (pp.167-192) | KO | Card | Tag every performance claim as vendor-sourced | - |
| H3-E01 | Friston's three rules: risk management, discipline, follow VSA (pp.167-168) | AP | Phase 4; Phase 15 | - | - |
| H3-E02 | Dayton's reading list (pp.169-173) | KO | Merge with batches 5-7 | Hutson's book would need the user's approval | - |
| H3-E03 | Manby: work hard, one method; 'volume is the key to the truth' (pp.175-180) | KO | - | Qualify: one venue; T004 and liquidity gates come first | - |
| H3-E04 | Tom's closing advice; he tracked 10-12 instruments by hand (pp.187-190) | KO | VSA-D01 note | Scanning every pair multiplies false signals | - |

### 5.4 Formal rules (36)

| Rule | Name | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|
| VSA-P0 | Bar primitives and VSA bar classes | ADOPT | Phase 10 features (MI-F02 extension, T058 module) | Freeze defaults; run the base-rate, seasonal-flattening and quote/base/count checks; label DATA | All class cuts are ours; every grid point is a trial. 'UltraHigh' means unusual on Binance only. Never on volume or dollar bars (T141) |
| VSA-G01 | Trend state, timeframe alignment and grade | LAB | Phase 10 inputs (MI-F01); Phase 15 VSA gate | Freeze before any W or S test; G2 at 0.5x only as a Lab variant | A VSA edge seen only under G1 may be plain trend-following: baseline (d) and T162 |
| VSA-G02 | Background, bar-direction constraint, right place / wrong place | LAB | Phase 15 gate | Three-way ablation; counterfactual P&L of every vetoed signal | Each filter was added after a failure; count every variant as a trial; drop the gate if vetoed signals do no worse |
| VSA-G03 | Wyckoff trend channel, quadrants and zones | LAB | Phase 10 location feature; wave C | Regression fallback first, anchored channel second | Anchors only from confirmed pivots; report the rebuild rate |
| VSA-M01 | Arm on the signal, enter beyond the bar; events stamped at the confirming close | ADOPT | Phase 12 leakage CI; conditional plans (Phase 9-10) | CI case: no multi-bar pattern may appear in its first bar's feature row; entry styles stay Lab variants | No evidence that stop-entries improve net R; worse-of fills |
| VSA-M02 | Countermand, expiry, tested weakness, re-entry | LAB | Phase 15; re-entry caps are RK-54/55 | Log every cancelled plan with its counterfactual outcome | Escape hatches that rescue failed calls; drop them if they add nothing |
| VSA-W01 | Up-thrust in the right place | LAB | Wave A | Event study by volume class and context | Possibly a trend pullback short in disguise; squeeze wicks; may end INSUFFICIENT_DATA |
| VSA-W02 | Hidden up-thrust; Manby's second lower high | LAB | Wave C (low priority) | Only as a variant in the W ledger | No successful example in the book |
| VSA-W03 | Buying Climax (arms a short) | LAB | Wave B | Arm only; measure the break rate and the excursion above the high | Report never-confirmed climaxes; no float on perpetuals; liquidation cascades |
| VSA-W04 | End of a Rising Market | LAB | Wave B | Pool tiers and timeframes; conservative trigger default; record excursions | The JPM examples would have hit a stop just above the signal bar |
| VSA-W05 | No Demand with its three contexts | LAB | Wave A | Compare ND_UP, ND_TOP, ND_DOWN | Quiet-hour artefact without the seasonal factor |
| VSA-W06 | Supply Coming In / Supply Overcoming Demand | LAB | Wave A | Label the SOW and genuine-breakout branches | Ambiguous by definition |
| VSA-W07 | Top two-bar reversal and Top Reversal | LAB | Wave B | Event at bar B's close; re-test against immediate entry | One example sets the 20-bar threshold |
| VSA-W08 | Gotcha bar (confirmation) | LAB | Wave B, with T162 | Keep only if it adds beyond T162 breakdowns | Volume definition unstable (pp.77, 92) |
| VSA-W09 | Effort versus result: early warning and No Result From Effort | AP | T058 (Phase 10 feature, Phase 15 rule) | Run rule B with VSA-S09 as one T058 experiment | DIST_WARN must not run live before calibration |
| VSA-Z01 | Accumulation/distribution zones and the phase label | LAB | Wave C; later Phase 10 regime context | Flip rate and per-phase returns first | Shapes recognised after the move; several zone definitions are several trials |
| VSA-S01 | Shakeout with the conservative entry | LAB | Wave B | Three branches; three entry styles; T162 baseline | Liquidation cascades; worst fills |
| VSA-S02 | No Supply with the entry checklist | LAB | Wave A (start here) | Ablation ladder | Selection power may be the trend preconditions |
| VSA-S03 | Test (rising market, zone, after shakeout) and the test categories | LAB | Wave A | Close mode pre-registered; every variant a trial | Sources disagree on the definition |
| VSA-S04 | Stopping Volume in three contexts | LAB | Wave C | Test whether the contexts differ in sign | Crypto reversal returns sit in low-activity pairs (Bianchi et al. 2022) |
| VSA-S05 | Selling Climax / SOS 33 (arms a long) | LAB | Wave B | Arm only; three triggers | BP went below the signal low first |
| VSA-S06 | High-volume test, W bottom, longer-term test of supply | LAB | Wave B | Volume shrinkage against depth alone | One chart |
| VSA-S07 | Bag Holding | LAB | Wave B (low priority) | Pool; INSUFFICIENT_DATA under 200 OOS events | No chart in the book |
| VSA-S08 | Bottom reversal and reversal bars | LAB | Wave B | Event at bar B's close | Lower-TF lead claim untested |
| VSA-S09 | Absorption volume (bullish branch at old supply) | LAB | Wave C, with W09 rule B | Branch probabilities by trend state | 10-bar window from one example |
| VSA-S10 | Higher low after a shakeout, climax or spring | LAB | Wave C (low priority) | Both volume branches | One spot-FX chart |
| VSA-L01 | Level-approach classifier: break, hold, absorb | LAB | Wave C | Classifier accuracy against the base rate | Levels from confirmed pivots only |
| VSA-L02 | Trigger numbers, round numbers, counter-trend gate | LAB | Wave C; level feature with T083 | Matched random and non-round levels | Counter-trend is NO_TRADE by default |
| VSA-T01 | Multi-step templates T-A, T-B, T-C | LAB | Wave D (last) | Compare with components; extra trials | Each fitted to one famous episode |
| VSA-K01 | Stops, sizing input, R:R floor, bounded partials and adds | AP | Phase 4 sizing (T023); M§24; WYK-G04/X01 | Supplies only the stop price; variants are Lab parameters | Tight stops above signal bars get hit (JPM, oil); 2.5% is never a default |
| VSA-N01 | News: never a trigger; stand aside; seasonal spikes are not climaxes | AP | T008 m_event; PLAN R5; M§74 | Event-window tags for the Phase 12 study | News never becomes a contrarian trigger |
| VSA-X01 | VSA agreement as a downward-only size modifier | LAB | Wave D; later D-08 | Live only after M§72 calibration | Uses validated VSA rules only |
| VSA-X02 | Relative strength against BTC and the 'cause' filter | AP | T007, T032 (Phase 10) | The cause filter is a counted variant | Report correlation with T032 |
| VSA-X03 | Point and Figure count as a target | LAB | Tier 3 | Against 2R/3R exits | Box and reversal choices are trials |
| VSA-X04 | Crowding proxy for reversals | LAB | Tier 2 | Record data first (Q7); feature only | Overlaps T017/T020 |
| VSA-D01 | Universe, timeframe and data-quality gate | ADOPT | Phase 3/10 data gates; Phase 12/15 reports; merges with WYK-G03 | Apply before any VSA run; report passing pairs over time | Point-in-time universe with delisted symbols, or results carry SURVIVORSHIP_RISK |

---

## 6. The exact VSA rule set for the Strategy Lab

**Notation.** Every number below is ours unless a book page is given. Defaults come first, with the search range in brackets, for example `30 [20-50]`. The book discloses none of TradeGuider's thresholds, so every class cut is a pre-registered hypothesis.

**What this writer added to the rule writer's draft:**
- the skeptic's and judge's corrections: event time-stamps, open-free definitions, W = 12 weeks, wider W04 stops, the K01 sizing boundary;
- BATCH-7's shared cost model (CM-1) and validation protocol (VP-1).

### 6.0 Conventions and bar primitives (VSA-P0, ADOPT)

**Bars and timeframes**
- **Closed bars only.** Every rule reads closed klines only (kline flag `x = true`); t is the last closed bar.
- **Event time-stamps.** Every event is stored as (event, signal_bar, confirm_bar, values). A feature, plan or backtest sees it only once confirm_bar ≤ t (VSA-M01).
- **Timeframes:**
  - entries on 15m, 1h and 4h;
  - detection of climaxes and fresh ground on 4h, 1d and 1w;
  - 1m-5m are research only (costs; VSA-D01).
  - Bars of 5m and above are built from 1m klines by the MI aggregation code, as in BATCH-7.
- **Stacks** (TF1 largest, TF3 the entry timeframe):

  | Stack | TF1 | TF2 | TF3 | Trigger-number TF |
  |---|---|---|---|---|
  | S15 | 4h | 1h | 15m | 1d |
  | S1h | 1d | 4h | 1h | 1w |
  | S4h | 1w | 1d | 4h | 1w |

  A timeframe's state always comes from its last closed bar.

**Inputs** per closed bar t:
- O, H, L, C;
- V = quote volume (USDⓈ-M and TradFi perpetuals), or contracts × face value (COIN-M);
- n = trade count;
- Vtb = taker-buy volume;
- ATR_t = Wilder ATR(14).
- **Delivery contracts** use their own series and are never spliced across a roll:
  - their last 7 days are excluded from volume baselines;
  - entries are blocked 48 h before delivery (D-05).

**Spread**
- S_t = H_t − L_t.
- rS_t = S_t / mean(S over t−N_s..t−1), with N_s = 30 [20-50].
- Variant S_t / ATR_{t−1}, which equals BATCH-7's `spread_rel`.

| Spread class | Rule |
|---|---|
| VeryNarrow | rS < 0.5 [0.35-0.6] |
| Narrow | rS < 0.7 [0.5-0.85] |
| Average | 0.7 ≤ rS < 1.3 |
| Wide | rS ≥ 1.3 [1.15-1.6] |
| UltraWide | rS ≥ 2.0 [1.7-2.6] |

**Close location**
- CL_t = (C_t − L_t)/S_t.
- A bar with S_t = 0 is ZERO_RANGE, and any rule whose window contains it returns NULL. (BATCH-7 sets CLV = 0.5 instead; unify at the merge.)
- Zones:
  - Low CL ≤ 0.33 and High CL ≥ 0.67 (cut points searched over 0.25-0.40 and 0.60-0.75);
  - OnLow CL ≤ 0.2 and OnHigh CL ≥ 0.8 [0.1-0.3].

**Direction, from closes; the open is not used** (p.56, 186)
- Up if C_t > C_{t−1} + ε; Down if C_t < C_{t−1} − ε; Level otherwise.
- ε = 0.02·ATR_t [0-0.05].
- GapUp: L_t > H_{t−1}. GapDn: H_t < L_{t−1}. Gaps only add score; they matter mainly on TradFi perpetuals at session breaks.
- **24/7 rule.** On perpetuals O_t ≈ C_{t−1}. Any "body" condition is therefore written with closes (W02, S03). Real opens are used only on TradFi perpetuals after a session break.

**Volume**
- RV_t = V_t / mean(V over t−N_v..t−1), with N_v = 30 [20-50]. The book judges volume against the last 25-50 bars (p.132).
- **Seasonal factor f_t** (timeframes below 1d):
  - the median of RV in the same hour-of-week slot over the previous W = 12 weeks [8-16];
  - past weeks only, never bar t;
  - f_t = 1 on 1d and above.
- **rV_t = RV_t / f_t.**
- LV2_t := V_t < min(V_{t−1}, V_{t−2}) (p.44, 79, 98).

| Volume class | Rule |
|---|---|
| UltraLow | rV ≤ 0.5 [0.35-0.6] |
| Low | rV ≤ 0.8 |
| Average | 0.8 < rV < 1.3 |
| High | rV ≥ 1.3 |
| VeryHigh | rV ≥ 1.8 [1.5-2.2] |
| UltraHigh | rV ≥ 2.5 [2.0-4.0] AND V_t = max(V over t−N_v..t). Variant: percentile rank ≥ 0.97 over 120 bars |

**Helpers**
- **AdvUp_t:** C_t > EMA50_t AND (C_t − min L over t−50..t)/ATR_t ≥ 6 [4-12]. AdvDn mirrors it.
- **Fresh new ground** (p.40, 76, 92):
  - FNG_up_t := H_t ≥ max(H over t−500..t−1), with N_f = 500 [250-1000];
  - FALSE when fewer than N_f valid prior bars exist;
  - FNG_dn mirrors it.
- **Pivots:**
  - a pivot high at bar j has H_j > max(H over j−k..j−1) and H_j ≥ max(H over j+1..j+k), with k = 3 [2-5];
  - it is usable only from bar j+k.
- **At resistance:**
  - AtRes_t := some confirmed pivot high P within 500 bars has |H_t − P| ≤ 0.5·ATR_t [0.25-1.0];
  - AtSup mirrors it.
- **Effort and result:**
  - ER_t = prank_120(V_t) − prank_120(S_t);
  - R_t = (C_t − C_{t−1})/ATR_t.
- **Extra features the book lacks:**
  - TB_t = Vtb_t / V_t, the taker-buy share. It measures the aggressor side that VSA only infers from the close, and is used in the "VSA+" ablation.
  - ΔOI over the bar, Tier 2 from recorded data. It separates distribution from short covering on a market with no float.

**Validity**
- A bar is VALID only if:
  - it is closed;
  - it is contiguous with the previous bar;
  - V > 0 and S > 0;
  - it is not within N_v bars after listing, a data gap or maintenance.
- A detector whose window holds an invalid bar returns NULL, and its plan resolves to NO_TRADE.

**P0 checks (before any rule is tested):**
1. LP leakage test on every primitive.
2. Base rates per timeframe and tier: UltraHigh on about 2-4% of bars and Narrow on about 20-30%, stable over time.
3. The seasonal factor must flatten the UltraHigh frequency across hour-of-week slots to within ±50%. Check the funding timestamps, the 00:00 UTC boundary and TradFi session opens.
4. rV built from quote volume, base volume and trade count must have a rank correlation of at least 0.8.
5. Never compute VSA on volume or dollar bars (T141), where volume is constant by construction.

### 6.1 Gates

**VSA-G01: trend state, timeframe alignment and grade** (LAB; p.31, 58-59, 64, 66-67, 71-73, 91, 97-98, 110-112, 128-129, 134-135)
- **Medium-term trend MT** per timeframe:
  - +1 if EMA(C,20) > EMA(C,50), EMA50_t − EMA50_{t−10} > 0, and C_t > EMA50_t;
  - −1 for the mirror; 0 otherwise.
  - Parameter ranges: f 20 [10-30], s 50 [40-100], m 10 [5-20].
- **Short-term trend ST:**
  - +1 if EMA8 > EMA21 and C_t > EMA21; −1 for the mirror; 0 otherwise.
  - ST stands in for the book's "diamonds"; 0 plays the role of its white diamond.
- **Persistence:**
  - PST(dir, tf, n) := MT = dir for the last n closed bars;
  - PSS(dir, tf, n) := ST = dir for the last n closed bars.
  - The book's "5 diamonds" maps to PSS(·, TF3, 5) [3-8].
  - Its "red bars on 3 timeframes" maps to PST(·, tf, 3) [2-6] on each timeframe.
- **Alignment** A(dir) = (number of timeframes with MT = dir) / 3. The book's "at least 75%" means all three (p.129).
- **Grade:**
  - G1: A(dir) = 1 and a VSA signal is present;
  - G2: MT_TF3 = MT_TF2 = dir but MT_TF1 ≠ dir;
  - G3: otherwise;
  - RANGE: MT_TF1 = 0 and MT_TF2 = 0.
- **Use:**
  - trend entries default to G1;
  - G2 at ×0.5 [0-0.5] is a Lab variant only;
  - G3 means NO_TRADE except through the VSA-L02 counter-trend gate;
  - RANGE means NO_TRADE for trend entries (only the S04 range variant may run).
  - Any live grade factor is downward-only, through D-08, after M§72 calibration.
- **Invalidation:** re-evaluated at every entry-timeframe close. A plan whose grade drops below its minimum before the fill is cancelled. The gate never force-closes a position.
- **Unification:** BATCH-7's TrendUp/TrendDown (6.0 there) is a second definition. Each family keeps its own frozen version until the merge, and runs the other as a robustness variant.

**VSA-G02: background, bar direction and right place** (LAB; p.35-36, 38-39, 43-44, 49, 57-59, 73-74, 80-81, 87-91, 98, 103, 114-115, 156, 162, 170-171)
- **Direction constraint** (the book's Rules 1 and 2):
  - weakness detectors fire only on Up or Level bars, or on bars with H_t > H_{t−1} for up-thrusts;
  - strength detectors fire only on Down or Level bars;
  - named exceptions: bar B of a reversal, the absorption push bar and the two-bar stopping-volume form.
- **Background window:** N_bg = 50 bars [25-100] (p.73, 89, 98).
  - SOW_bg(t): a confirmed W03, W04, W06, W07 or W08 within [t−N_bg, t−1].
  - SOS_bg(t): a confirmed S05, S07, S01 (ultra-high branch), S08 or S04 (uptrend form) in the same window.
  - Recency weight exp(−age/τ), with τ = 25 [10-50].
  - The flags are computed in one causal forward pass with versioned state, and covered by the leakage perturbation test.
- **Right place for shorts:** either
  - MT_TF1 = −1, MT_TF3 ≤ 0 and SOW_bg; or
  - the top context: a serious SOW within the last 5 bars [3-8] with FNG_up or AtRes (p.81).
- **Wrong place for shorts:** SOS_bg with MT_TF1 = +1. No short; a feature only.
- Longs mirror both.
- **HV1 anchor:**
  - the bar with the largest V in the last 120 bars of TF1 [60-500];
  - if it is a down bar, it is the last point of demand; if an up bar, the last point of supply (p.115);
  - its direction, age and [L, H] zone go to the brains, and it anchors stops in VSA-K01.
- **Phase modifier** (Dayton, p.170-171):
  - a High-or-above up bar is EARLY if MT turned +1 within 10 bars [5-20], and is not weakness;
  - it is LATE if AdvUp holds, and is then a weakness candidate;
  - mirror for down bars.
- **Invalidation:** each plan stores the background snapshot it was armed with. It is cancelled if the right-place condition fails before the fill, or if an opposite climax appears within 100 bars.

**VSA-G03: trend channel, quadrants and zones** (LAB; p.58-63, 91, 113-114, 156, 179)
- **Anchored uptrend channel,** rebuilt only on a close that confirms a new pivot:
  - A = the latest confirmed pivot low with rV ≥ 2.5 [1.8-3.0] that follows at least 2 rising confirmed pivot lows within 100 bars;
  - B = among later confirmed pivot lows above L_A, the one with the largest V (fixed once 2 exist or after 50 bars);
  - lower line l(t) through L_A and L_B;
  - C = max H between t_A and t_B; upper line u(t) = l(t) + (H_C − l(t_C));
  - quadrant lines at q = 0.25, 0.5 and 0.75.
- **Position** p_t = (C_t − l)/(u − l).
- **Rebuild** after a close below l − 0.25(u − l). The downtrend channel mirrors it.
- **Fallback:** a causal OLS of ln C over 100 bars [50-200] with ±2σ bands [1.5-2.5], flagged FALLBACK.
- **Zones:**
  - buy zone p ≤ 0.25 (uptrend); sell zone p ≥ 0.75 (downtrend);
  - overbought p > 1; oversold p < 0;
  - a long reaching p ≥ 1 emits TAKE_PROFIT_RISK (p.59).
- The channel is NULL until both anchors are confirmed, and is never extrapolated after a break.
- **Unification:** WYK-F07 (BATCH-7) is the swing-based equivalent; merge at the canonical merge.

**VSA-D01: universe, timeframe and data-quality gate** (ADOPT; p.60, 97-98, 120-129, 134-136, 156, 163, 166-167, 188-189)
- **Symbol eligibility:**
  - listing age ≥ 180 days, and ≥ 500 bars on the detection timeframe for fresh-ground rules;
  - median 1m quoted spread ≤ 3 bps [2-8];
  - 30-day median quote volume in tier T1 or T2;
  - T004 integrity flag clean;
  - outside delisting, settlement and `tradingSchedule` closure windows;
  - delivery contracts excluded within 48 h of delivery.
- **Start narrow:** T1 first, then T2 (the book's "one market first", p.124).
- **Timeframe recipes mapped** (p.97-98, 128-129, 134):
  - the FX recipe (4h with 500 bars, 1h, 15m execution) becomes S15;
  - the futures intraday recipe (1d trigger numbers, 30m/15m/5m) becomes S15 with 1d trigger numbers;
  - the stock end-of-day recipe (monthly 120, weekly 360, daily 1080 bars) becomes S4h, with those counts as minimum history.
- **Cost floor:** a timeframe is dropped when its median cost exceeds 0.15R [0.1-0.25].
- **NO_TRADE** (merged with WYK-G03's list) on any of:
  - a stale stream (more than one bar late) or a missing bar;
  - zero or negative volume;
  - a ZERO_RANGE bar in a rule's window;
  - a volume glitch (rV ≥ 20 with S < 0.2·ATR, flagged by the integrity module);
  - the first N_v bars after a maintenance gap;
  - plus WYK-G03's checks.
- **Reports:** how many symbol-timeframe pairs pass at each point in time; daily results with the day boundary shifted by 8 and 16 h, and 4h bars with 1-3 h offsets (VP-1).
- It does not restrict the all-pairs scanner used by other strategies.

### 6.2 Confirmation protocol and plan hygiene

**VSA-M01: arm, confirm, enter beyond the bar** (ADOPT; p.39, 44, 46-47, 70, 76, 79-81, 84-87, 98-99, 102, 109, 111-113, 156, 163, 171-172, 185)
1. **Arming.** A signal bar only ARMS a conditional plan. An extreme bar (rV ≥ 2.5, or any climax) is never the entry bar.
   - Named aggressive variants are the only exceptions, and they are Lab-only: Williams' immediate long on bag holding; an immediate No Demand short right after a W03 or W04.
2. **Event time.** The event is stamped at the bar that completes it: t+1 for every rule with a next-bar condition, and bar B for two-bar patterns.
   - **CI case:** the build fails if any such event appears in the feature row of its first bar.
3. **Entry.** A stop order beyond the signal bar: SELL STOP at L_t − δ or BUY STOP at H_t + δ, with δ = max(1 tick, 0.05·ATR_t) [0.02-0.2 ATR].
   - It is live for K bars (default 2; each rule may set its own). Never a market order on the signal bar.
4. **Precedence,** pre-registered:
   - **Variant A (default, the book's practice, p.84-85, 98-99):** the stop order rests from the close of t, and its fill counts as the confirmation.
   - **Variant B:** wait for the confirming close of t+1, then place the stop order from t+2.
   - Both count as trials.
5. **Trap bar.** If a trap bar prints before the fill (an up-thrust after No Demand), move the stop-entry beyond that bar (p.85).
6. **Armed windows:** 25 bars for W03/W04, 50 for S05, 60 for S01. A plan expires at the end of its window.
7. **Entry styles.** Conservative and aggressive entries are separate Lab variants, never mixed at runtime.
8. **DELAY.** If the confirming bar is UltraHigh, expect churn or a re-test (p.93, 98-99, 112-113). Either wait for a low-volume re-test, or halve the size (Lab variant).
9. **Who does what.** The deterministic fast layer evaluates the triggers; the brains only choose which armed plans to submit; the Risk Engine keeps its veto.
   - Live path: the Phase 10-11 local level-cross trigger with a price-capped IOC (T012).
   - Exchange-side conditional entries would need `/fapi/v1/algoOrder` (Phase 5).
   - The Lab fills at the worse of the trigger and the next 1m open, plus latency.
- **Test:** market-on-close of the signal bar, against stop-entry (A), against confirmed stop-entry (B). Report the fill rate and the counterfactual of unfilled signals.

**VSA-M02: countermand, expiry, tested weakness, re-entry** (LAB; p.54-55, 82, 89, 103-104, 109-111, 115, 118-119)
- **Countermand.** An armed plan of polarity s is cancelled if:
  - a confirmed opposite-polarity signal prints within c = 5 bars [3-10] before the fill; or
  - MT_TF1 has not moved in the signal's direction within 50 bars [25-100].
- **Tested weakness turns bullish** (SLV, p.109-111). Take a weakness bar w (W01, W02, W06, or any UltraHigh up bar). Within 60 bars [20-120]:
  - there is no close below L_w followed by No Demand; and
  - at least 2 down bars appear with LV2, rV ≤ 0.8 and L ≥ L_w − 0.25·ATR, the last with rS ≤ 0.5 and an up close next.
  - Then emit TESTED_WEAKNESS: cancel shorts and allow S03 longs. "Tested strength turns bearish" mirrors it.
- **Opposite climax.** An UltraHigh climax of the opposite sign within 100 bars resets the background (p.115).
- **Re-entry after a stop-out** (p.82):
  - only as a new plan that qualifies on its own;
  - at a size no larger than the original;
  - inside the daily loss and kill-switch limits.
  - Never larger to recover a loss (M§26, RK-54/55).
- **Test:**
  - with and without the countermand: keep it only if cancelled plans' counterfactual net R is worse than kept plans';
  - an event study of TESTED_WEAKNESS;
  - re-entry against none, by CVaR and loss streaks.

### 6.3 Weakness rules (shorts)

**VSA-W01: up-thrust in the right place** (LAB; p.57-58, 70-75, 77, 85, 166)
- **Signal bar t:**
  - H_t > max(H over t−j..t−1), with j = 1 [1-5];
  - CL_t ≤ 0.3 [0.2-0.4];
  - rS_t ≥ 1.0 [0.7-1.5] (the book gives no spread rule);
  - C_t ≥ C_{t−1}; strict variant L_t ≥ C_{t−1};
  - volume score: 1 for Low or Average, 2 for High or VeryHigh, 3 for UltraHigh.
- **Short gate,** all required (p.73):
  - SOW_bg within 50 bars;
  - MT = −1 on 3 timeframes (2 for stacks of 1d and above);
  - channel position p ≥ 0.75 on 2 timeframes;
  - PSS(−1, TF3, 5), and PST(−1, tf, 3) on every timeframe.
  - High-quality form (p.85): in a downtrend, at an earlier No Demand area, UltraHigh volume, and a level next close.
- **Entry:** SELL STOP at L_t − δ, live 3 bars [1-5].
- **Stop:** max(H_t, high of the latest UltraHigh up bar within 50 bars if within 3 ATR) + 0.1·ATR [0.05-0.5].
- **Uptrend handling** (p.74):
  - MT_TF1 = +1 with SOS_bg: emit UT_WRONG_PLACE only;
  - MT_TF1 = +1 with SOW_bg: emit LONG_REDUCE; a short there is Lab variant B only.
- **Invalidation:** a close above H_t before the fill, or an S02, S03 or S04 within 5 bars.
- **Test:**
  - an event study of every up-thrust by volume class × context, with net R at 5, 10 and 20 bars;
  - UltraHigh against High;
  - gate against no gate;
  - the shape without its volume score;
  - tag short-liquidation bursts (squeeze wicks).

**VSA-W02: hidden up-thrust and the second lower high** (LAB; p.55, 74, 109-111, 176)
- **Signal bar t:**
  - H_t > H_{t−1} and C_t < C_{t−1};
  - C_t between C_{t−2} and C_{t−1}, the prior bar's body on 24/7 perpetuals (use real opens only on TradFi);
  - CL_t ≤ 0.35;
  - rV_t ≥ 1.3 [0.8-2.5] and rS_t ≥ 0.7 (Manby's chart status line reads Down / High / Average / Low);
  - SOW_bg.
- **Variant A (Holmes):** the W01 gate, then a sell stop below L_t.
- **Variant B (Manby, default):**
  - within 30 bars [10-60], a confirmed pivot high P2 < H_t;
  - then a SELL STOP below the low of P2's bar;
  - stop above H_t, with P2 + 0.1·ATR as a variant.
- **Inside an uptrend:** weight 0.5, and the short also needs a W08 within 25 bars, or a close below L_t followed by No Demand on a re-test from below.
- **Negation** (the book's own):
  - a down bar with LV2, rV ≤ 0.8, rS ≤ 0.7 and L ≥ L_t − 0.25·ATR, followed by an up bar;
  - it cancels all shorts and emits TESTED_WEAKNESS.
- **Invalidation:** any close above H_t, or no P2 within 30 bars.
- **Test:** variants A and B; the negation's forward returns. Pool tiers T1/T2 and 1h/4h; expect INSUFFICIENT_DATA.

**VSA-W03: buying climax (arms a short)** (LAB; p.73-77, 79, 150-151, 171-172)
- **Bar t:**
  - an Up bar;
  - rS ≥ 1.3 [1.15-1.8];
  - 0.2 ≤ CL ≤ 0.7, upper bound searched 0.55-0.75 (Holmes: middle close; Dayton: off the high, even on the low);
  - rV ≥ 1.8 (UltraHigh scores higher);
  - MT = +1 and AdvUp.
- **Score bonuses:**
  - FNG_up (a "genuine" climax, p.76; climaxes inside 500 bars still count);
  - AtRes or a round number;
  - narrowing spreads into the bar (mean rS over t−5..t−1 < 0.8 [0.6-1.0]).
- **Role.** Arms a short plan for W_bc = 25 bars [10-50] (p.75). It is never traded on its own bar.
- **Confirmation:** a close below L_t AND ST_TF3 = −1 for 3 bars.
  - Short entries then come only through W01, W05 or W06 stop-entries.
  - A feature records the expected 10-20 bars of sideways action (p.75).
- **Invalidation:**
  - no break within W_bc;
  - a close above H_t followed by S02 or S03;
  - an S05 within 100 bars.
- **Test:**
  - P(close below L_t within 25 bars) against matched wide up bars without the volume condition;
  - the share never confirmed;
  - the excursion above H_t before the break (the book's momentum effect, p.76), which sets the stop distance;
  - FNG against non-FNG;
  - 1h, 4h and 1d; liquidation-tag splits.

**VSA-W04: End of a Rising Market (SOW 22)** (LAB; p.8, 34, 39-43, 78, 91-92)
- **Bar t:**
  - an Up bar;
  - rV ≥ 2.5 [2.0-4.0];
  - rS ≤ 0.7 [0.5-0.85], the defining condition (p.92);
  - 0.35 ≤ CL ≤ 0.65 [0.3-0.7];
  - FNG_up with N_f = 500 (variant: AtRes instead, p.92);
  - AdvUp. GapUp adds score.
- **Role.** Arms a short for 25 bars [10-50].
- **Conservative trigger (default, p.92):** a W08 Gotcha after t, then a SELL STOP below the low of the first W05 or W01 bar after it.
- **Aggressive variant (Williams, p.78):** a W05 within 5 bars of t, then a sell stop below its low.
- **Stop:**
  - default: the highest high from t to the entry, + 0.1·ATR;
  - variant: H_t + 0.1·ATR, the book's last point of supply.
  - The book's own JPM and oil cases would probably have hit the narrow stop (section 4.2).
- **Invalidation:** a close above H_t + 0.5·ATR [0.25-1] followed by S02 or S03 within 5 bars; or expiry without a Gotcha.
- **Test:**
  - pool T1/T2 on 4h and 1d, and report symbols that cannot be evaluated (under 500 bars);
  - conservative against aggressive;
  - ablate the narrow-spread and UltraHigh conditions;
  - record the excursion beyond H_t;
  - tag event-window coincidence for the "good news at the top" study.

**VSA-W05: No Demand and its three contexts** (LAB; p.34, 40, 66-67, 78-85, 171-172, 179)
- **Bar t:**
  - C_t > C_{t−1};
  - rS ≤ 0.7 [0.5-0.85]; high quality ≤ 0.5;
  - LV2;
  - any CL, with +1 score if CL ≥ 0.67.
- **Confirmation:** C_{t+1} < C_t (p.79); otherwise the bar is discarded.
- **Sequence variant ND_SEQ** (crude 2008): at least 3 consecutive up bars, each on lower V than the last, after a SOW.
- **Contexts:**
  - **ND_UP:** MT_TF1 = +1 with SOS_bg. A feature only, never a short (p.80-81).
  - **ND_TOP:** a W03, W04 or W07 at bar s with 1 ≤ t − s ≤ 5 [3-8]; FNG_up within [s, t] or AtRes; a SOW within 25 bars (p.81-82).
  - **ND_DOWN:** MT = −1 on at least 2 timeframes (3 intraday), AND either channel p ≥ 0.6 or H_t inside the range of a prior UltraHigh up bar or No Demand bar within 30 bars (p.84-85).
- **Entry:** SELL STOP at L_t − δ, live 2 bars [1-3]. If a W01 prints before the fill, move the stop-entry to its low − δ.
- **Stop:** the last point of supply (the latest UltraHigh up bar within N_bg) + 0.1·ATR, capped at 3 ATR [2-5]; fallback H_t + 0.5·ATR.
- **Invalidation:** an unconfirmed bar; S02, S03 or S04 within 5 bars; a close above the stop anchor; or the ND_UP context.
- **Test:**
  - ND_UP against ND_TOP against ND_DOWN (the book predicts none, positive, best);
  - ablations: without LV2, without the narrow spread, confirmed against unconfirmed, high quality against normal;
  - hour-of-week split with and without the seasonal factor.

**VSA-W06: Supply Coming In / supply overcoming demand (SOW 26)** (LAB; p.43, 73, 75, 77, 88-91, 178-179, 185)
- **Bar t:** an Up bar; rV ≥ 1.3 [1.3-2.5] (UltraHigh scored); rS ≥ 1.3 [1.15-1.6].
- **Confirmation:** C_{t+1} < C_t; stronger if CL_{t+1} ≤ 0.33.
- **Entry:** only when price trades below L_t: SELL STOP at L_t − δ, live 5 bars [2-8]; stop above H_t.
- **Gate:**
  - MT_TF1 = −1 and MT_TF3 ≤ 0, best at p ≥ 0.75;
  - forbidden with SOS_bg within 50 bars and MT_TF1 = +1 (p.89).
- **False-breakout check** (p.43, 88): if C_t closes above the highest confirmed pivot high of 100 bars, require C_{t+1} back below it. Otherwise label GENUINE_BREAKOUT: no short, and emit a strength feature.
- **Distribution feature:** after AdvUp, label the bar DIST_START even when no trade is allowed.
- **Invalidation:** no trade below L_t within K bars; S02 or S03 in a following sideways stretch; a close above H_t.
- **Test:** label both branches with forward returns; gated against ungated; with and without the breakout check; confirmation rate and conditional expectancy.

**VSA-W07: top two-bar reversal and Top Reversal** (LAB; p.85-88)
- **Bars A = t−1 and B = t:**
  - A is an Up bar;
  - B is a Down bar with rS ≥ 1.3 and CL ≤ 0.25 [0.15-0.35];
  - max(rV_A, rV_B) ≥ 2.5, with more weight on A;
  - strong form C_B < L_A.
- **Context:**
  - MT = +1 for the prior 20 bars [10-40];
  - AtRes or FNG_up;
  - C_B < min(C over B−20..B−1) [10-40], the 20-bar wipe-out (p.87).
- **Event** at B's close.
- **Entry:**
  - within 30 bars [10-60] (the book's example took 14), price returns to L_B and prints a W05-shaped bar with H ≤ L_B + 0.25·ATR;
  - then a SELL STOP below its low.
- **Top Reversal subtype:**
  - AdvUp at A, rV_A ≥ 2.5 and C_B < L_A;
  - once MT turns −1, short Up bars with rV ≥ 2.5 or rV ≤ 0.5 via sell stops below their lows (p.88).
- **Stop:** max(H_A, H_B) + 0.1·ATR.
- **Invalidation:** a close above max(H_A, H_B); no re-test within the window; a strength signal at the re-test.
- **Test:** strong against weak; UltraHigh on A against on B; the 20-bar ablation; re-test against an immediate entry at B's close.

**VSA-W08: Gotcha bar and confirming down bars** (LAB; p.35, 55, 77-78, 82, 92, 110)
- **Bar g,** within 1..25 bars [10-50] after a W03 or W04 at bar s:
  - a Down bar;
  - rS ≥ 1.5 [1.3-2.0];
  - CL ≤ 0.25 [0.15-0.33];
  - rV ≥ 0.8 as a floor, with rV recorded: the book says Average on p.77 and High on p.92;
  - support break: C_g < min(L over g−20..g−1) [10-60] AND C_g < L_s.
- **Confirmation-bar variant** (weekly crude, p.35): a Down bar with rV ≥ 2.5 and CL ≤ 0.25 after a rally with earlier supply.
- **Role:** moves the climax plan from ARMED to ACTIVE.
- **Entry:** within 40 bars [20-80], a rally into [C_g, H_g] that prints a W05 or W01 bar, then a SELL STOP below that bar's low.
- **Stop:** above H_g; variant above the climax high.
- **Invalidation:** a close above H_g within 5 bars, or expiry.
- **Test:**
  - climax plans with and without the Gotcha;
  - against **T162 breakdowns with identical stops**; the Gotcha must add information beyond a channel breakdown;
  - sweep the support window.

**VSA-W09: effort versus result (T058)** (ALREADY PLANNED; p.56-58, 87, 117-118, 123, 170-171, 178-179, 185)
- **Features:**
  - ER_t;
  - UPEFF_t = (H_t > H_{t−1} OR Up) AND rV_t ≥ 1.3;
  - RF_t = UPEFF_t AND CL_t ≤ 0.8 [0.6-0.85] AND C_{t+1} < C_t. This is the AIG case: a close about 20% off the high, then a lower close.
- **Rule A** (early warning, p.57-58):
  - RF_t with rV ≥ 2.5 and rS ≥ 1.3 while MT_TF1 = +1;
  - no short; emit DIST_WARN for 50 bars;
  - "tighten or reduce longs" is a Lab variant only.
- **Rule B** (no result from effort at old supply, p.117-118):
  - old supply = a prior bar j within 500 bars with rV_j ≥ 1.8 that formed a confirmed pivot high; zone [C_j, H_j];
  - push bar t: Up, rV ≥ 1.3, H_t ≥ C_j;
  - **bearish branch:** within 10 bars [5-15], a W05-shaped bar AND a close below L_t. Then a SELL STOP below that bar's low, with the stop above the window's highest high.
  - **bullish branch:** VSA-S09.
- **Test (T058):**
  - label both branches by forward net returns, trend state and liquidity tier;
  - estimate continuation and reversal frequencies; the sign is estimated, never assumed;
  - ablate: the same zone logic without volume.

### 6.4 Strength rules (longs)

**VSA-S01: shakeout (SOS 87)** (LAB; p.20-21, 50, 63, 93-97, 99, 174-175, 180)
- **Bar t:**
  - L_t < min(L over t−10..t−1) [5-30];
  - rS ≥ 1.3 [1.15-1.8];
  - strict CL ≥ 0.7 [0.6-0.8]; general CL ≥ 0.4 (the close need not be at the high, p.20);
  - either direction.
- **Volume branches:**
  - SO_LOW, rV ≤ 0.8: supply has dried up, in effect a violent test;
  - SO_HIGH, 1.3 ≤ rV < 2.5: supply absorbed but to be retested;
  - SO_UHV, rV ≥ 2.5: climactic, possibly the start of accumulation.
- **Downgrades:**
  - GapDn (possible hidden weakness);
  - rS < 1.0;
  - within 3 bars, an up bar with rV ≤ 0.8, or with rV ≥ 1.3, a middle close and rS ≤ 0.7.
- **Background:** SOS_bg or MT_TF1 = +1 (works best in an uptrend, p.93).
- **Conservative entry (default, p.94-97):**
  - after a close above H_t with MT_TF1 = +1;
  - BUY STOP above the first qualifying S03 or S02 within W_so = 60 bars [20-120].
  - The book's weekly checklist for that bar: down, narrow, the lowest rV of 60 bars, and a next bar up with 1.3 ≤ rV < 2.5.
- **Aggressive variant:** a down bar with rV ≤ 0.8 and L ≤ C_t + 0.25·ATR, then an up close; buy stop above it.
- **After the shakeout:** a test with rV ≥ 1.3 means another leg down is likely: DELAY.
- **Stop:** L_t − 0.1·ATR.
- **Invalidation:** a close below L_t, expiry, or a serious SOW before the entry.
- **Test:**
  - the three branches; strict against general close;
  - conservative against aggressive against immediate;
  - T162 breakout as the baseline (the conservative entry is a breakout);
  - long-liquidation tags; crash days in the replay.

**VSA-S02: No Supply with the author's long checklist (SOS 81)** (LAB; p.44, 46-48, 97-100, 108)
- **Bar t:**
  - C_t < C_{t−1};
  - rS ≤ 0.7 [0.5-0.85];
  - LV2 AND rV ≤ 0.8 [0.5-1.0], with UltraLow scored higher;
  - CL ≤ 0.33 (with a higher close the bar is a Test, S03).
- **Confirmation t+1:** an Up bar with V_{t+1} > V_t and 0.8 ≤ rV_{t+1} < 2.5. If rV_{t+1} ≥ 2.5, set DELAY.
- **Preconditions** (p.97-99):
  - MT = +1 on 3 timeframes (2 for stacks of 1d and above);
  - SOS_bg within 50 bars on TF1 or TF2, with a selling climax, bag holding or UltraHigh shakeout scoring higher;
  - C_t above the high of that climactic bar;
  - PST(+1, ·, 5) and PSS(+1, ·, 5) on at least 2 timeframes.
- **Entry:** BUY STOP at H_t + δ, live 2 bars [1-3].
- **Stop:** the last point of demand (the latest UltraHigh down bar within N_bg) − 0.1·ATR, capped at 3 ATR; fallback L_t − 0.5·ATR.
- **Invalidation:**
  - two or more SOW signals after t before the fill (Chart VSA 38, bar D: wait);
  - a close below L_t;
  - a close below the climactic bar's low.
- **Test:**
  - the ablation ladder: drop the trend, then the background, then "above the climactic bar", then LV2;
  - close on the low against any close;
  - with and without the seasonal factor.
  - **Start the Lab here.**

**VSA-S03: Test** (LAB; p.20, 48, 105-114, 163-165, 174-175)
- **Bar t:**
  - a Down bar (a test that shows as an up bar on a higher timeframe is detected on the lower one);
  - rS ≤ 0.7;
  - LV2 AND rV ≤ 0.6 [0.4-0.8].
- **Close mode `test_close`:**
  - low (CL ≤ 0.33, the Test in a Rising Market, p.112);
  - mid_high (CL ≥ 0.33, Williams, p.106);
  - any (default, with CL kept as a feature).
- **Body containment** (p.112): C_t ≥ L_{t−1} on perpetuals; on TradFi, min(O_t, C_t) ≥ L_{t−1}.
- **Location,** one required:
  - **(i) Test in a Rising Market:** MT = +1 on 3 timeframes and climactic buying on TF1 within 120 bars (S01 UltraHigh, S05 or S07); best at p ≤ 0.25.
  - **(ii) Zone test (Friston, p.163):** L_t ≤ H_j and H_t ≥ L_j for a prior down bar j within 200 bars with rV_j ≥ 2.5, and V_t ≤ 0.3·V_j [0.2-0.5].
  - **(iii) A test of a shakeout or weakness-bar low** (S01, VSA-M02).
- **Success:** C_{t+1} > C_t with V_{t+1} > V_t and rV_{t+1} < 2.5.
- **Entry:** BUY STOP at H_t + δ, live 2 bars.
- **Stop:** below the zone low or the test low − 0.1·ATR (the Lab chooses).
- **Category labels** (p.127):
  - bullish: in a rising market, after a shakeout, after an up-thrust, after strength in an uptrend;
  - bearish: failed test, test after weakness in a downtrend;
  - neutral: all others.
  - Only bullish categories may trigger a long.
- **High-volume test** (rV ≥ 1.3): no entry. Wait for a later low-volume test at the same level (the Amazon re-test, p.112-113).
- **Failed test:** C_{t+1} < L_t with V_{t+1} > V_t. Label it bearish and cancel.
- **Test:** close-mode variants; channel against zone location; the body ablation; returns by category (the book predicts bullish > neutral > bearish).

**VSA-S04: stopping volume in three contexts** (LAB; p.20, 63, 68, 101-105, 170)
- **One-bar form:** a Down bar with rV ≥ 1.8 [1.5-3.0] and CL ≥ 0.4 [0.33-0.6]. The uptrend example (BHP) is narrow with a middle close.
- **Two-bar form:**
  - bar t−1: Down, rV ≥ 1.8, CL ≤ 0.25, ideally a 20-bar low;
  - bar t: Up.
  - Caution flag if bar t has rV ≥ 1.3 and CL ≤ 0.6 (heavy supply).
- **Strength Coming In:** a Down bar with a middle close and 0.8 ≤ rV < 1.3, then an Up bar on Average volume.
- **Confirmation:** C_{t+1} > C_t.
- **Contexts:**
  - **SV_UP** (MT_TF1 = +1, SOS_bg): bullish. BUY STOP at H_t + δ live 2 bars; stop L_t − 0.1·ATR. If the confirming bar is UltraHigh, prefer a later S02 in the area.
  - **SV_DOWN** (MT_TF1 = −1, SOW_bg): bearish. No long; raise W05, W01 and W06 priority for 20 bars (p.103-104).
  - **SV_RANGE** (MT_TF1 = 0, AtSup): neutral. No default trade; a Lab variant goes long with a stop 0.25·ATR below support.
- **Invalidation:** a close below L_t, or below the low of t−1 in the two-bar form.
- **Test:** whether the three contexts differ in sign (the book's central claim). SV_DOWN as a short-priority feature. Expect SV_RANGE to fail after costs.

**VSA-S05: selling climax / climactic action (SOS 33)** (LAB; p.17, 44-48, 79, 100-101, 107, 163-164, 170)
- **Bar t:**
  - a Down bar;
  - rV ≥ 2.5 [2.0-4.0];
  - AdvDn;
  - L_t ≤ min(L over t−100..t−1) [50-500], with FNG_dn scored higher.
- **Forms:**
  - general rS ≥ 1.3;
  - SOS 33 rS ≥ 2.0 with any close (BP closed on its low);
  - middle close CL ≥ 0.4, scored higher (the 9/11 example; Friston's "off its low").
- **Role.** Never entered. ARMS a long for W_sc = 50 bars [20-100]; fully armed if C_{t+1} > C_t (SOS 33 dialog).
- **Triggers:**
  1. VSA-S06;
  2. an S02 or S03 after a close above H_t with MT_TF3 = +1;
  3. aggressive: an S02 within 15 bars at any price.
- **Stop:** L_t − 0.25·ATR.
- **Invalidation:** a close below L_t − 0.5·ATR with rV ≥ rV_t; expiry; an opposite climax.
- **Test:**
  - P(new low within 20 bars) against matched UltraHigh down bars outside a prolonged fall;
  - the three triggers; middle against low close;
  - with and without forceOrder bursts; crash replays.

**VSA-S06: high-volume test, W bottom, longer-term test of supply** (LAB; p.105-109)
- **Setup:** a climactic down bar c (S05, or S01 UltraHigh) with zone Z = [L_c, H_c] and volume V_c.
- **Track pull-backs** k = 1, 2, … within 120 bars [40-250]: down-swings between confirmed pivots whose low is ≤ H_c. Vk = the largest V among that pull-back's bars inside Z.
- **High-volume test:** 0.5·V_c ≤ V1 < V_c. No rally expected yet.
- **W trigger:**
  - a pull-back with Vm ≤ 0.4·V_c [0.25-0.6];
  - every bar's rV ≤ 0.8;
  - low ≥ L_c − 0.5·ATR (a slight undercut is allowed, p.108);
  - then an up close.
  - Entry: an S03 after a close above H_c, with MT = +1 and PSS(+1, ·, 5).
- **Longer-term test variant (Williams, p.105-106):** after S04 or S05, a rally of ≥ 3·ATR, then a drift back into Z with mean rV ≤ 0.7. This arms the long.
- **Invalidation:** a pull-back low below L_c − 0.5·ATR with Vk ≥ V_c. Two SOW signals after a No Supply bar mean wait.
- **Test:** shrinking pull-back volume against pull-back depth alone; sweep α; W trigger against the later test.

**VSA-S07: bag holding** (LAB; p.97, 100)
- **Bar t:**
  - a Down bar (GapDn adds score);
  - MT = −1 on TF1 and on the bar's timeframe, and AdvDn;
  - rS ≤ 0.7 [0.5-0.85];
  - CL ≥ 0.45 [0.35-0.6];
  - rV ≥ 2.5;
  - FNG_dn adds score.
- **Variant A (Williams):** BUY STOP at H_t + δ live 3 bars; stop L_t − 0.25·ATR.
- **Variant B (Holmes, default):** arm; require MT_TF3 to turn +1 with PSS 5, then an S02 or S03, and a buy stop above it.
- **Invalidation:** a close below L_t.
- **Test:** pool symbols and timeframes (rare; no chart in the book); A against B; ablate the narrow spread.

**VSA-S08: bottom reversal and reversal bars** (LAB; p.63, 80, 115-117)
- **Bar A = t−1:**
  - a Down bar;
  - rV ≥ 1.8 (UltraHigh scored);
  - CL ≤ 0.25 and rS ≥ 1.0;
  - often AtSup or below the 20-bar low (a stop run).
- **Bar B = t:**
  - C_B > H_A (strict);
  - relaxed: C_B ≥ H_A − 0.1·S_A (the book accepts a close level with A).
- **Context:**
  - Bottom Reversal: MT = −1 for at least 20 bars before A;
  - in-uptrend reversal: MT_TF1 = +1 and p ≤ 0.25, strongest right after an S01 (6B example).
- **Confirmation:** 1-2 pull-back bars with rV ≤ 0.6 [0.4-0.8], or an S03 or S02.
- **Entries:**
  - aggressive: BUY STOP at H_B + δ;
  - conservative (default): a close above H_B, then an S03 test of [L_B, H_B], then a buy stop above the test.
  - rV_B ≥ 2.5 sets DELAY (a re-test into B's body is expected).
- **Stop:** L_A − 0.1·ATR. The mirror at tops is W07.
- **Invalidation:** a close below L_A, or no confirmation within 20 bars.
- **Test:** strict against relaxed; aggressive against conservative; after-downtrend against in-uptrend; the lower-timeframe-leads claim as conditional higher-timeframe returns.

**VSA-S09: absorption volume, pushing through supply** (LAB; p.117-119)
- **Old supply:** a prior bar j within 500 bars [200-1000] with rV_j ≥ 1.8 that formed a confirmed pivot high. Zone Z = [C_j − 0.5·ATR, H_j].
- **Push bar t:** Up; rV ≥ 1.3 (UltraHigh scored); C_t ≥ C_j − 0.5·ATR.
- **Absorption confirmation** within 10 bars [5-15] (p.117), a test bar u:
  - down or slightly up;
  - rV ≤ 0.6 and LV2;
  - rS ≤ 0.7;
  - L_u ≥ L_t (the push bar's low is never broken);
  - then C_{u+1} > C_u.
- **Entry:** BUY STOP above H_{u+1}; variant above H_u.
- **Stop:** L_t − 0.1·ATR (the book's stop for longs taken on these tests, p.118).
- **Invalidation:** a close below L_t; no test in the window; the W09-B bearish branch firing first.
- **Test:** run jointly with W09 rule B as one T058 experiment; branch probabilities and net R by trend state (the book: common in bull markets, rare in bear markets).

**VSA-S10: higher low after a shakeout, climax or spring (Manby)** (LAB; p.176-177)
- **L1:** the low of an S01 or S05 bar, or of a Spring.
  - Spring := L_t < min(L over the last 20 bars) [10-40], and C_t, or a close by t+2, back above that minimum.
- **L2:** a later confirmed pivot low (k = 2), 3-40 bars after L1 [3-60], with L1 < L2 ≤ L1 + 1.5·ATR [0.5-2.5].
- **Trigger:** the first Up bar at or after L2.
  - Volume branch vb ∈ {low: rV ≤ 0.8; high: rV ≥ 1.3}. Both are tested: Manby's chart marks a high-volume bar, while Friston's tests are low volume.
- **Entry:** BUY STOP above the trigger bar's high.
- **Stop:** L1 − 0.1·ATR.
- **Invalidation:** a close below L1, or no trigger within 10 bars after L2.
- **Test:** both volume branches; the L1 tag (spring, shakeout, climax).

### 6.5 Zones, levels and templates

**VSA-Z01: accumulation and distribution zones; phase label** (LAB; p.14-15, 38-39, 43-44, 48, 50, 66-69, 76)
- **Distribution zone D(t):**
  - within the last M = 20 bars [10-40], n_d ≥ 2 up bars with rV ≥ 2.5, or ≥ 3 with rV ≥ 1.8 [2-4];
  - their closes lie within 1.5·ATR [1-3] of each other;
  - AtRes or FNG_up at the first of them;
  - AdvUp before the zone;
  - then a sideways stretch: max H − min L over the last 10 bars ≤ 4·ATR [3-6].
- **Mushroom roll-over** (p.67-68):
  - on TF3: a confirmed pivot high below the zone high, a negative 5-bar EMA20 slope and C < EMA20;
  - then the same on TF2 within 2 TF2 bars.
- **Accumulation and saucer** mirror it:
  - UltraHigh down bars at AtSup;
  - then volume drying up as price drifts lower (mean rV of the last 10 down bars < 0.8);
  - then a roll-up trigger.
- **Phase label** per timeframe: ACCUM; MARKUP (MT = +1 after ACCUM); DISTRIB; MARKDOWN (MT = −1 after DISTRIB); RANGE otherwise.
- **Use:** a regime feature. W01/W05/W06 shorts get priority in DISTRIB inside a downtrend, and S02/S03 longs in ACCUM inside an uptrend.
- **Invalidation:** a close beyond the zone extreme by more than 1·ATR with MT turning the other way.
- **Test:**
  - the flip rate;
  - forward returns by phase;
  - W/S expectancy inside versus outside the preferred phases;
  - the roll-over against a lower-high-only rule.
  - Reconcile with the T163 state machine at the merge.

**VSA-L01: level-approach classifier** (LAB; p.159, 179-180)
- **Levels:** confirmed pivot highs and lows within 500 bars, plus a causal trend line through the last two confirmed pivot lows (or highs).
- **Approach state:** within 1.0·ATR [0.5-2] and moving toward the level. The class comes from the last 1-3 approach bars:
  - **BREAK_EXPECTED:** rS ≥ 1.3 and rV ≥ 1.3 into the level;
  - **HOLD at resistance:** an Up bar with LV2 and rV ≤ 0.8. Short: SELL STOP below its low, stop at the level + 0.25·ATR;
  - **HOLD at support:** a Down bar with LV2, rV ≤ 0.8 and rS ≤ 0.7. Long: the mirror;
  - **ABSORB_EXPECTED:** below an old top, down bars with rS ≤ 0.7 and rV ≤ 0.8. Raises the break probability and vetoes shorts at that resistance.
- **Invalidation:** for a HOLD trade, a close beyond the level by more than 0.25·ATR. For BREAK, a close back inside within 2 bars is a failed break.
- **Test:** P(break within 10 bars | class) against the unconditional rate at the same levels; the expectancy of both HOLD trades.

**VSA-L02: trigger numbers, round numbers and the counter-trend gate** (LAB; p.49, 60-65, 128-129, 159, 171)
- **Level store:** for each bar on the level timeframe with rV ≥ 2.5, store H, L and C, kept for 500 bars.
- **Trigger high T:** an Up bar with rV ≥ 2.5, rS ≥ 1.3 and AtRes, followed within 20 bars by a fall of ≥ 3·ATR; T = H_j. The trigger low mirrors it.
- **Round numbers** (Dayton's anchoring hypothesis, p.171): multiples of 10^floor(log10 P) × {1, 0.5, 0.25} within 1·ATR.
- **Counter-trend short gate.** The book asks for "yes" to five questions (p.64-65); the fifth is inverted here.
  - Q1: |H_t − T| ≤ 0.5·ATR.
  - Q2: p_TF1 ≥ 0.75 or > 1.
  - Q3: a W01, W05, W06 or W07 on TF2/TF3.
  - Q4: the Z01 roll-over on TF3.
  - Q5: NO SOS_bg on TF1 within 20 bars.
  - Then a SELL STOP below the signal low. Grade G3: ×0.25 [0-0.5] in the Lab, and **NO_TRADE live** until it passes.
- **Feature for every other rule:** distance to the nearest trigger number or round number, in ATR.
- **Invalidation:** a close above T + 0.5·ATR, or any of Q1-Q5 failing before the fill.
- **Test:** reaction (a reversal of ≥ 1 ATR within 10 bars) at stored levels against random levels matched on distance and volatility; round against non-round; the gate's expectancy. Report jointly with T083.

**VSA-T01: multi-step templates** (LAB; p.46-47, 150-151, 171-172)
- **T-A, three-part long (BP):**
  1. an S05 on TF1 or TF2;
  2. within 50 bars, an S02 or S03 whose low sits inside or above the climax zone;
  3. MT_TF3 turns +1 with PSS 5 and a close above the climax high;
  4. then a BUY STOP above the next S02 or S03.
- **T-B, top sequence (silver 2011):**
  1. a W03 at AtRes with the highest volume of 500 bars;
  2. a W01 above the climax high within 5 bars;
  3. a W05 confirmed by a lower close;
  4. a SELL STOP below its low.
  - Optional: narrowing spreads into the climax; at least 3 SOW signals across the stack within 20 bars.
- **T-C, Dayton's topping process:**
  1. a W03;
  2. a reaction of ≥ 1·ATR (pivot low R);
  3. a rally with mean rV ≤ 0.8, mean rS ≤ 0.8 and highs below the climax high;
  4. a SELL STOP below the rally's last No Demand low, with the stop above the rally high.
- Each template is a state machine with a per-state expiry of 20 bars [10-50], and resolves to NULL on invalid data.
- **Test:** each template against its single-step components. Every template counts as extra trials. It needs a state-machine primitive in the plan grammar.

### 6.6 Risk and modifiers

**VSA-K01: stops, sizing input, R:R floor, bounded partials and adds** (ALREADY PLANNED; p.63-64, 85, 118, 121, 136-137, 154-156, 163-167)
- **Stop anchors:**
  - shorts: above the last point of supply (the high of the latest UltraHigh up bar within N_bg, else the signal-bar high) + b;
  - longs: below the last point of demand (the low of the latest UltraHigh down bar within N_bg, else the accumulation low or the channel bottom) − b;
  - b = 0.1·ATR [0.05-0.5].
  - **Odd-number nudge** (p.64): if the stop lies within 0.1·ATR of a multiple of 10^floor(log10 P) × {1, 0.5}, move it a further 0.1·ATR away.
  - If the stop distance exceeds 3·ATR [2-5]: NO_TRADE.
- **Sizing:** K01 supplies **only the stop price** to the Phase 4 chain (T023). Size = risk budget / stop distance, under the user-owned limits. The book's 2.5% (p.136) and Friston's 2.5% allocation (p.165) are never defaults.
- **Net R:R floor:** the distance to the nearest opposing obstacle (L02 level, the opposite G03 line, an X03 target), net of CM-1 costs, must be ≥ rr_min × the stop distance. rr_min shares WYK-G04's search [1.0-3.0], plus 4. The book's 3 (p.137) is one point in that search.
- **Adds:** only to winners, after +1R with the whole position's stop at breakeven:
  - at most 2 adds [0-2];
  - never above the plan's maximum size;
  - only after the parent rule passes (the T162c pattern).
- **Friston partials** (p.165):
  - exit 50% [25-75%] of a long on a confirmed SOW or at p > 1;
  - buy that half back on an S03 at the zone, with the original stop, never above the original size;
  - **only while the remainder is in profit.** Otherwise the buy-back is an add to a loser, which RK-55 refuses; it must then be a new plan.
- **Always:** an exchange-side STOP_MARKET after the fill (M§24); no averaging down and no martingale (M§26).
- **Test:**
  - structural against fixed-ATR stops on the same entries (expectancy and MAE);
  - rr_min values;
  - partials against all-or-nothing;
  - adds against none (CVaR, maximum drawdown);
  - crash replay for stop gap-through.

**VSA-N01: news and events** (ALREADY PLANNED)
1. **Stand aside.** No new VSA entries from 30 min [15-120] before to 30 min [15-120] after FOMC (CPI and payrolls once Q14 is approved), through T008 `m_event`, which is downward-only. After the window, reaction bars are read normally (p.64).
2. **Seasonal spikes are not climaxes.** Spikes at funding timestamps, the 00:00 UTC boundary and TradFi session opens are normalised by the VSA-P0 factor (the crypto version of the opening spike, p.71, 80).
3. **Tags, never trades.** Record whether W03, W04, S05 or S07 coincides with an event window or a forceOrder burst, for a point-in-time event study of the "climax on news" claim (HS1-T10).

**VSA-X01: VSA disagreement as a size-down factor** (LAB; p.186)
- **VSA_agree** for any non-VSA plan of direction d:
  - +1 if a confirmed, right-place, **validated** VSA signal of direction d printed within 10 bars [5-20] on the entry timeframe or TF2;
  - −1 for the opposite direction;
  - 0 otherwise.
- **Multiplier:** 1 when agree ≥ 0; 0.15 [0.1-0.3] when agree = −1. Downward-only (M44, M72).
- **Test:** on other candidates' trades. Accept only if the disagree subset is worse OOS and the whole book's risk-adjusted return rises; then the D-08 slot.

**VSA-X02: relative strength against BTC and the cause filter** (ALREADY PLANNED; p.123-124, 129)
- **Relative strength:** RS_t = ln(C_t/C_{t−n}) − β·ln(BTC_t/BTC_{t−n}), with n = 20 [10-60] and β from a 90-day rolling OLS.
- **Preference:**
  - longs in RS percentile ≥ 0.7 [0.6-0.9] when BTC's MT_TF1 = +1;
  - shorts in RS percentile ≤ 0.3 when BTC's MT_TF1 = −1.
- **Cause:** at least 20 bars [10-60] in RANGE (Z01) before the signal.
- **Status:** the features are T007/T032. The filter is a counted variant; report its correlation with T032.

**VSA-X03: Point and Figure count** (LAB, Tier 3; p.157, 160-161)
- **Box and reversal:** box = 0.5 × daily ATR(14), frozen at the congestion start [0.25-1.0], or 0.5% [0.25-1%]; reversal 3 boxes [2-5]; columns from closes, with high/low as a variant.
- **Congestion:** at least 5 columns [4-12] within a 6-box band.
- **Target:** congestion low + columns × box × reversal, mirrored for down breaks. Dropped after a close back inside.
- **Test:** hit rate within 2× the congestion length against matched symmetric targets; P&F exits against 2R/3R exits. Merge with WYK-X03.

**VSA-X04: crowding proxy** (LAB, Tier 2; p.164, 183, 188, 190)
- **Crowded long:** 90-day funding-rate percentile ≥ 0.9 AND top-trader long/short account-ratio percentile ≥ 0.9 [0.8-0.95]. Crowded short mirrors it.
- **Use:** W03, W04 and L02 at tops, and S05 and S07 at bottoms, get +1 score when the crowd is on the opposite side. A feature only.
- **Data:** needs recorded long/short data first (Q7; REST history is about 30 days). Report overlap with T017 and T020.

### 6.7 Costs and validation protocol LP

**Costs: CM-1** from BATCH-7 section 6.8, so that both families are comparable:
- taker fees from `commissionRate`;
- book-walk or bucket slippage (BTC/ETH 1 bp, top-50 5 bps, median 12 bps, tail 30+ bps), with stress slippage on climax, shakeout and signal bars;
- stops at the worse of the stop and the next open plus 2× slippage (10× in the crash replay);
- funding at every timestamp crossed (COIN-M in coin);
- orders placed at bar close + 1 s;
- the stop is assumed first inside a bar.
- The rule writer's own slippage defaults (2/6/10 bps) are replaced by CM-1's buckets.

**LP = BATCH-7's VP-1 plus these VSA additions:**
1. **Data.** Binance klines from listing via REST: fapi klines; continuousKlines (CURRENT_QUARTER, NEXT_QUARTER) for delivery; dapi for COIN-M. Also fundingRate history and exchangeInfo (onboardDate, deliveryDate, tick size). 1m klines simulate intrabar fills. No bulk dumps unless Q6 is approved.
2. **Tiers,** point in time:
   - T1 = top 20 USDⓈ-M perpetuals by trailing 30-day quote volume with age ≥ 365 d;
   - T2 = ranks 21-100 with age ≥ 180 d;
   - TradFi, COIN-M and delivery as separate groups;
   - delisted symbols included, or the results carry SURVIVORSHIP_RISK.
3. **Leakage:**
   - features from closed bars ≤ t;
   - pivots usable k bars later;
   - confirmations only at their closing bar;
   - higher timeframes from their last closed bar;
   - seasonal factors from past weeks;
   - background flags in one causal pass;
   - the VP-1 truncation-invariance test;
   - the VSA-M01 event-time CI case.
4. **Labels:** net R per trade; MFE and MAE (M47), including the **MAE beyond the signal bar's extreme**; horizon exits at 5, 10, 20 and 40 bars; targets of 2R, 3R, the opposite channel line, a trigger number or the P&F count.
5. **Baselines:**
   - (a) the same rule without its volume condition (the price-only twin);
   - (b) volume replaced by trade count;
   - (c) random entries matched on symbol, timeframe, trend state, hour and ATR decile, with identical stops;
   - (d) plain trend-following with identical stops;
   - (e) **T162 Donchian breakout/breakdown with identical stops**;
   - (f) a shuffled-volume placebo (one-day blocks permuted within the symbol);
   - (g) the BATCH-1 benchmarks (cash, buy-and-hold, short-and-hold).
   - A VSA rule must beat (a), (c), (e) and (f) out of sample. That is the direct test of the book's claim that volume adds information.
6. **Validation:**
   - rolling walk-forward, 12 months train and 3 months test, with the last 9-12 months held out;
   - parameters only from the pre-registered ranges;
   - CPCV and PBO;
   - a deflated Sharpe counting every trial (grid × timeframes × tiers × variants × templates);
   - Benjamini-Hochberg across rules;
   - at least 200 OOS trades per rule-tier-timeframe, otherwise INSUFFICIENT_DATA, with no loosening afterwards.
7. **Full denominator:** every raw signal, every filtered, cancelled or countermanded one, and the counterfactual outcome of each.
8. **Splits:** by year (the book's examples are all 2008-2011), BTC regime, liquidity tier, contract family, liquidation-tagged bars, hour-of-week slot, and ΔOI sign once recorded.
9. **Robustness:** rerun on quote volume, base volume and trade count, and reject a rule whose OOS sign flips. Rerun with day boundaries shifted (8/16 h on 1d; 1-3 h offsets on 4h).
10. **Synthetic null:** the base rate of each VSA signal on GARCH and stationary block-bootstrapped price-and-volume series (VP-1 #6).
11. **Crash replays:** 2020-03-12, 2021-05-19 and 2025-10-10, plus optionally 2022-11 (FTX).
12. **Reports:** BATCH-1's profit-concentration report.
13. **PAPER:** a Champion/Challenger run before any controlled live use. Decay monitors may only throttle.

### 6.8 Parameter discipline, Lab order, TRIAGE id and grammar

- **Parameter discipline:**
  1. Freeze P0, G01 and D01 first, and run their checks with defaults only.
  2. Then pre-register a grid of at most 6 searched parameters per rule stage.
  3. Every run, variant, timeframe and template goes into **one T164 family ledger**. Primitives shared with T163 (the test bar, climax, effort/result) count in both ledgers, or in one merged ledger after the merge.
  4. Self-adjustment (the learning plan) may later tune only pre-registered parameters inside their ranges, through the Lab and PAPER gates, with rollback and a change log. It never touches hard limits.
- **Lab order:**
  - **Wave A, the largest samples:** S02, S03, W05, W06, W01, plus W09 inside T058.
  - **Wave B, the climax family:** W03, W04, W08, S05, S06, S07, S01, S08, W07.
  - **Wave C, levels and zones:** S09 with W09 rule B, L01, L02, Z01, S10, W02, S04, G03.
  - **Wave D, after their components:** T01, X01, X02's filter, X03.
  - **Tier 2:** X04, once recorded data exists.
- **Proposed TRIAGE id: T164, the VSA bar-reading family.**
  - Tier 1, because klines carry volume, taker-buy volume and trade count from listing, with no download.
  - It sits in the same module as T058 and T036.
  - VSA-W09 is T058's exact rule. The detectors are Phase 10 features (DATA or HEURISTIC context, never raising size) and Phase 15 rules.
- **New grammar primitives for LR 6.1:**
  - `vsa_event(rule_id, tf, max_age)`;
  - close location;
  - spread ratio;
  - relative volume class;
  - LV2;
  - `bars_since`;
  - multi-state plans (T01).
  - Adding them is a human-approved software release.
  - A conditional plan may name a VSA event as a trigger only after that rule passes LAB_to_PAPER (brain AMENDMENT 2). Until then a plan naming one becomes NO_TRADE.

---

## 7. Features the brains get

Nothing below can open a trade or raise size. Each feature is computed and stored from the start, so the tests can use live recordings. It reaches the brains' prompt only after the test named in the table.

| Feature | Rule | Label in the prompt | Shown to the brains when | Never used for |
|---|---|---|---|---|
| Relative volume class (with the hour-of-week factor), spread class, close location, direction, LV2, taker-buy share | P0 | DATA | After the P0 checks (base rates, seasonal flattening, quote/base/count robustness, leakage) | A trigger; size; "smart money" claims |
| Effort/result value ER, the RF flag, DIST_WARN | W09 (T058) | DATA (value), HEURISTIC (meaning) | On the T058 schedule; the sign comes from T058's estimate | Assuming reversal or continuation |
| Volume-data validity and universe flags; volume glitch; ZERO_RANGE | D01 | DATA | Immediately (Phase 3/10 gate) | Anything except blocking or flagging |
| Trend states MT and ST per timeframe, alignment A, grade G1/G2/G3, RANGE | G01 | DATA (states), HEURISTIC (grade) | After the G01 freeze and leakage test | Raising size; the grade is downward-only and needs M§72 |
| Background flags SOW_bg and SOS_bg with recency; HV1 anchor (side, age, zone); EARLY/LATE phase tag | G02 | HEURISTIC | After the leakage test and the G02 ablation report | A trigger |
| Channel position p and zone; TAKE_PROFIT_RISK | G03 | DATA (position), HEURISTIC (zone) | After the leakage test and rebuild-rate report | A trigger |
| Last VSA event per symbol and timeframe (W01-W09, S01-S10), with confirm bar, bars since, volume class, CL, context class (ND_UP/TOP/DOWN, SV_UP/DOWN/RANGE), test category | W, S rules | HEURISTIC, marked UNVALIDATED | After the event-time CI case and the funnel report pass | A trigger, until that rule passes LAB_to_PAPER |
| Flags DELAY, TESTED_WEAKNESS, LONG_REDUCE, UT_WRONG_PLACE, GENUINE_BREAKOUT | M01, M02, W01, W06 | HEURISTIC | With the events | Loosening any limit |
| Phase label (ACCUM, MARKUP, DISTRIB, MARKDOWN, RANGE) | Z01 | HEURISTIC | After the flip-rate report | A trigger |
| Distance to the nearest trigger number and round number (ATR); level class (BREAK/HOLD/ABSORB) | L02, L01 | DATA (distance), HEURISTIC (class) | After the leakage test | Assuming levels "attract" price |
| Template state (T-A/T-B/T-C) | T01 | HEURISTIC | After the grammar primitive exists and the leakage test passes | A trigger before validation |
| Crowding flag | X04 | HEURISTIC | After recorded data and calibration | Raising size |

**The brains' role.** It follows BATCH-1's metalabeling framing (CHAN2E-01), as in BATCH-7:
- The brains decide whether to take, skip or shrink the next trade of a **named, validated** VSA setup, for example T164-S02 on 1h.
- They never "read" VSA from charts themselves. A plan that names a VSA pattern with no validated rule behind it becomes NO_TRADE.
- **Discussion prompt.** The book's closing checklist (H2-P15) is a useful order for the discussion round. Each question is answered from the features above, never from a chart image:
  1. channel position;
  2. trend;
  3. reversal or retracement;
  4. volume extremes;
  5. confirmation count;
  6. news window;
  7. stop.
- **Plan template.** It matches BATCH-7's, written in this order:
  1. context (grade, background);
  2. signal (rule id, confirm bar);
  3. location (zone, level);
  4. trigger (stop-entry level, valid-until);
  5. stop (last point of supply or demand);
  6. target and net R:R;
  7. invalidation (countermand, expiry);
  8. expected hold.

---

## 8. What must not be trusted

1. **"VSA is the Holy Grail" and "it works in every market and timeframe"** (p.7, 40, 47, 70, 75): no sample, no costs, no test.
2. **"About 90% accurate"** (p.186) and "most traders' ideas work 40% of the time": undefined, and from the vendor's founder. A hit rate without payoff sizes means nothing.
3. **"At least 80% of volume is professional" (p.8) and "90% of tick volume is professional" (p.131):** unsourced. On perpetuals, volume is largely market makers, arbitrage, liquidations and retail.
4. **The success stories as evidence:** JPM, BP, oil 2008, Goldman Sachs, AAPL, PALM, silver, HMV, the 6B 949 ticks, the E-mini 9 points, the Flash Crash. All are hand-picked and judged in hindsight, with no record of misses. JPM's filings contradict its caption. Goldman's "400%" is about +308%. PALM's "$100" does not fit its chart. BP's high is printed two ways.
5. **"No parameters, no optimisation"** (p.9-10): false. The thresholds are hidden, not absent.
6. **Any chart-marked signal as a timing reference:** signals that need the next bar are drawn on the first bar.
7. **"Wrong place", "unconfirmed" and "countermanded"** as explanations after a failure: they make the method unfalsifiable unless frozen in advance and audited by counterfactual P&L.
8. **Climax volume read as professional buying or selling:** on perpetuals it is often forced liquidation or exchange stress, and there is no float to accumulate.
9. **"Good news at tops, bad news at bottoms"** as a trading rule: hand-picked headlines with no event study. News is never a trigger.
10. **"Markets have not changed for centuries and will not change"** (p.30): contradicts our regime-change design.
11. **The TradeGuider trend tools, diamonds, scanner clusters and indicator numbers:** proprietary and undefined. No equivalence may be claimed for our versions.
12. **The 2.5% risk per position, Friston's 2.5% allocation, Tom's 3%, and the 3:1 reward-to-risk** as our numbers. They are the authors' personal choices; the user's hard limits decide.
13. **Re-entering immediately after an up-thrust stop-out** (p.82) as a rule: close to loss-chasing. Re-entry is only a new plan at no larger size.
14. **Spot-FX examples** (Charts VSA 32, 42, 45; Manby's Charts 1-2) as evidence about volume: they use broker tick volume.
15. **The Law of Attraction, "belief is the only difference", and the 10%/90% figures** (p.138-152): unproven by the author's own admission, unsourced, and not applicable to software.
16. **Testimonials and track records:** the live Expo trade, "calls in foresight", Rayment's contest year, Friston's 20 years, Williams' retirement at 40. All are tied to the vendor or the club, with no audited statistics.
17. **Anything from this book as a reason to raise size or loosen a limit.** Nothing here may do either.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-2.json`, 50 cards, valid JSON (checked with a parser).
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en` (own words, at most 80 words, checked), `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule`. `test_rule` appears on every STRATEGY-LAB CANDIDATE card and on the VSA-W09 card, whose `use` is lab-candidate inside T058.
- **What `evidence_quality` grades:** how well the card's own main claim is supported. No card is evidence of profit on Binance futures.
  - **strong:** a direct reading of the text, arithmetic, or a logical necessity;
  - **moderate:** a sound argument with some outside support;
  - **weak:** assertion, anecdote or hindsight charts.
- **Cards per verdict:** ADOPT 3, ALREADY PLANNED 6, STRATEGY-LAB CANDIDATE 29, KNOWLEDGE ONLY 6, REJECT 6.
- **Rule cards (36):** VSA-P0, G01-G03, M01, M02, W01-W09, Z01, S01-S10, L01, L02, T01, K01, N01, X01-X04, D01. Every item whose "Where it fits" column names a rule is covered by that rule's card.
- **Item cards (14):**
  - HS1-C01, which also covers HS1-P10, H2-P10 and HS1-P15;
  - HS1-P16;
  - HS1-C03, which also covers H2-C03;
  - H3-C01, which also covers H2-C05, H2-C06 and H3-C04;
  - HS1-C05, which also covers HS1-C04, C06-C09, H2-C01 and H3-C06;
  - H3-C07, which also covers HS1-C02, H2-C02, H3-C03, H3-C05 and HS1-E01;
  - HS1-C11, which also covers HS1-N02;
  - HS1-C12;
  - H3-R03;
  - H3-P11, which also covers H3-P05 and HS1-P08;
  - H2-P15;
  - H3-P09, which also covers HS1-P09 and H3-P08;
  - H2-K01, which also covers H3-K02 and HS1-R02;
  - HS1-R06.
- **Items with no card of their own (51):** every other item names a rule in its "Where it fits" or "How to use" column, or is listed under an item card above.
  - Already-planned process items whose content is standard in our spec: HS1-T01, HS1-R04, HS1-PS01, HS1-PS07, H2-R05, H2-K03, H2-K05, H2-K06, H2-Y01, H2-Y04, H2-Y06, H2-Y08, H3-P10, H3-P16, H3-R05, H3-R06, H3-R07, H3-R10, H3-K01, H3-K03, H3-K04, H3-K05, H3-Y01, H3-Y02, H3-Y03, H3-Y05, H3-Y06, H3-Y08, H3-E01.
  - Psychology, biography and background with nothing for the brains to use: HS1-P03, HS1-R05, HS1-PS02, HS1-PS03, HS1-PS05, HS1-PS06, HS1-PS08, HS1-E02, HS1-E03, HS1-E04, HS1-C10, H2-P14, H2-Y03, H2-Y05, H2-Y07, H2-E01, H3-Y04, H3-Y07, H3-E02, H3-E03.
  - Rejected claims with no further use: H2-Y02, H2-C04.

## 10. Notes, corrections and requests

### 10.1 Corrections made by this writer
- **The family id.** It is T164, not the judge's T163, which BATCH-7 had claimed.
- **Three judge items changed to REJECT,** because they are claims of fact with no test: HS1-P10 and H2-P10 (universality), and HS1-P15 (the chart never lies).
- **The rule writer's draft:**
  - The seasonal window W = 8 is raised to 12, because a 4h slot would otherwise have only 8 samples.
  - COIN-M volume is measured in contracts × face value, matching BATCH-7.
  - The W04 stop default is the highest high since the signal, because the book's own JPM examples traded above the signal highs.
  - W02 and S03 use closes instead of opens on 24/7 perpetuals.
  - The M01 precedence between confirmation and stop fill is pre-registered.
  - K01 supplies only the stop price, and Friston's buy-back is limited to positions in profit.
  - The cost model is replaced by BATCH-7's CM-1.
  - Baselines (e) T162 and (f) the shuffled-volume placebo are added.
- **The formalizer's note said 38 rules;** its list contains 36.

### 10.2 Merge notes for BATCH-7 (Holmes page citations for its section 6.2 table)

BATCH-7 asked for these citations when BATCH-2 was written.

| BATCH-7 event | What Holmes says (pages) | Effect on the canonical rule |
|---|---|---|
| Preliminary stop | No "preliminary support" term. Stopping volume is defined as a single ultra-high-volume down bar closing off its low (BHP, p.101-103), or a two-bar form (p.104-105) | VSA-S04 is the nearest primitive; BATCH-7's real-time candidate list stands |
| Climax | Buying climax: wide, middle close, high or ultra-high volume, ideally in 500-bar new ground, though climaxes inside 500 bars still count (p.73-76). Selling climax: "extremely" ultra-high volume (p.100-101). Dayton: off the high, late in an advance (p.171-172). Holmes never describes a climax without volume | Keep BATCH-7's form x (no volume) as a separate trial; Holmes gives it no support |
| Secondary test | Not named. The high-volume test returns to the climax area on lower but still high volume. In AAPL the next low undercut the climax low on lower volume (p.107-108) | Supports Villahermosa's slight undercut (u_st 0.5) as well as the classic form |
| Phase B tests / upthrust | Up-thrust: a push to new highs closing at or near the low, on any volume, judged by context; ultra high is best after a buying climax (p.70-75) | Matches S06/UT; W01's context cases add the uptrend handling |
| Spring / shakeout | Shakeout: a wide mark-down closing back near the high. Low volume means supply dried up; high volume means supply must be retested; ultra high may be climactic (p.20-21, 93-97). "Spring" is only named by Manby, without a definition (p.176) | Supports "shakeout with any volume", with the volume branch as a parameter |
| Test | No Supply: down bar, narrow, close on or near the low, volume below the prior two bars (p.97-99). Test: low volume, narrow; close on the low for a Test in a Rising Market (p.112) but middle or high for Williams (p.106); next bar up | Same as WYK-F06 (a)-(c). Williams' probe is variant (b′). The close mode stays a parameter |
| SOS / low-volume breakout | Low-volume up bars are read as No Demand (p.79-85). A high-volume push through old supply followed by a low-volume test within about 10 bars is absorption (p.117-119). Supply Coming In "may be" a genuine breakout (p.43, 88) | Holmes leans against low-volume breakouts; keep LOWVOL_BREAK tested both ways |
| LPS / BUEC | Test in a Rising Market at the channel bottom (p.111-114); absorption test (p.117-118) | Matches S11's low-volume pull-back |
| SOS/SOW bar | No single "SOS bar". Strength shows on down bars (p.84, 91). The nearest is reversal bar B closing above bar A's whole range (p.80, 115-117) | F04 conditions 1-3 remain the VSA twin in the ablation |
| Effort and result | Three laws (p.56-57); AIG (p.57-58); no result from effort at old supply (p.117-118) | One T058 experiment covering WYK-F02, F03 and VSA-W09/S09 |

**Overlaps to dedupe at the canonical merge** (one primitive each, counted once in one ledger):

| VSA rule | BATCH-7 rule | Overlap |
|---|---|---|
| VSA-P0 | BATCH-7 6.0 conventions | Bar measures |
| VSA-W05, S02, S03 | WYK-F06 | Test bar |
| VSA-W03, S05 | WYK-S03 | Climax |
| VSA-S01, S10 | WYK-S08 | Spring and shakeout |
| VSA-S08, W07 | WYK-F05 | Reversal of movement |
| VSA-W09, S09 | WYK-F02, F03 | Effort and result |
| VSA-G03 | WYK-F07 | Lines and channels |
| VSA-L02 | WYK-F08 (T083) | Levels |
| VSA-X03 | WYK-X03 | Point and Figure |
| VSA-D01 | WYK-G03 | Data gate |
| VSA-K01 | WYK-G04, X01 | Stops and sizing |
| VSA-G01 | BATCH-7 TrendUp/TrendDown | Trend definition |
| VSA-Z01 | WYK-S12 | Phase state |

**Definition differences to settle at the merge:**
- spread normalised by its own 30-bar mean (VSA) or by ATR_{t−1} (BATCH-7);
- relative volume divided by a seasonal factor (VSA) or taken directly against the same-hour median (BATCH-7, at or below 1h);
- N_v = 30 (VSA) or 50 (BATCH-7);
- a zero-range bar excluded (VSA) or given CLV = 0.5 (BATCH-7).

Until the merge each family keeps its own frozen definition and runs the other as a robustness variant.

**Still to come.** Batch 6 (Tom Williams, *Master the Markets*, the original VSA text) should settle the terms this book leaves vague: stopping volume, the test close, the Gotcha bar's volume, the hidden up-thrust and the spring. Batch 5 (Weis) covers wave volume and P&F.

### 10.3 Prerequisites before any VSA rule can be simulated
- **The Phase 12 backtester:** worse-of stop-entry fills, the event-time CI case, the M01 precedence variants, and tighten-only stop amendments (for K01 adds).
- **New grammar primitives** (section 6.8): a human-approved release.
- **Live stop-entries:** the planned local level-cross trigger with a price-capped IOC (T012). Exchange-side conditional entries need `/fapi/v1/algoOrder` support in Phase 5.
- **Our own recordings** of forceOrder, aggTrade, open interest and long/short ratios for the Tier 2 splits (the D19 extension). Q6 approval is needed for any data.binance.vision file, including delisted symbols' history.

### 10.4 Outside sources (listed by the skeptic, not re-fetched by this writer)
- Campbell, Grossman & Wang 1993, QJE 108(4)
- Gervais, Kaniel & Mingelgrin 2001, J. Finance 56(3)
- Llorente, Michaely, Saar & Wang 2002, RFS 15(4)
- Garfinkel, Hsiao & Hu 2025, Financial Management 54(3)
- Bianchi, Babiak & Dickerson 2022, J. Banking & Finance 142:106547
- Sullivan, Timmermann & White 1999, J. Finance 54(5)
- Bajgrowicz & Scaillet 2012, JFE 106(3)
- Hudson & Urquhart 2021, Ann. Oper. Res. 297(1)
- Osler 2003, J. Finance 58(5)
- Urquhart 2017, Economics Letters 159
- Cong, Li, Tang & Yang 2023, Management Science 69(11)
- Pal 2024, arXiv 2403.18839
- Pruden's 2004 STA talk abstract
- CoinGlass 2025 and TokenInsight 2025 exchange-share figures (industry estimates)
- JPM's SEC 10-Q filings, accessions 0000950123-10-047138 and 0000950123-10-074254

The skeptic reports that one WebFetch of a Riksbank working-paper URL cached a PDF in that session's tool-results folder, outside the project; only its abstract was read.

### 10.5 Files
- Only `BATCH-2.md` and `cards-batch-2.json` were written, both under `.cache/knowledge/`.
- The PDF text layer was extracted into the session scratchpad for the re-checks.
- No product file was edited, no git command changed anything, and nothing was downloaded.
