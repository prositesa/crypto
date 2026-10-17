# Knowledge batch 6: Williams, *Master the Markets* (the original VSA text), judged against our bot

- **Date:** 2026-10-15. A private copy of the source is kept under `.cache/knowledge/sources/batch-6/` as two part files.
- **The document:** Tom Williams, *Master the Markets*, 4th edition (TradeGuider Systems, 2009). It is based on his 1993 manuscript *The Undeclared Secrets That Drive the Stock Market*. Williams is the originator of Volume Spread Analysis (VSA), and TradeGuider, the publisher, sells the software built on it.
  - About 185 printed pages in two part files.
  - **Part 1** (`...part1-p1-89.pdf`): PDF page 1 is the cover; from PDF page 2 on, printed page = PDF page + 2. It covers printed pp.4-91, including pp.90-91 (absorption volume). Printed pp.4 and 7 are blank, and the acknowledgement on p.3 is not in the file.
  - **Part 2** (`...part2-p90-185.pdf`): PDF page 1 = printed p.92. Printed = PDF + 91 up to PDF 47 (p.138). **Printed p.139 (customer testimonials) is missing from the file.** From PDF 48 (p.140), printed = PDF + 92, up to PDF 93 (p.185). PDF 94-95 are blank and PDF 96 is the back cover.
  - The file names suggest parts of pp.1-89 and 90-185. The real split is pp.4-91 and pp.92-185. This writer confirmed the mapping from the printed page footers in the text layer.
- **Page citations.** Every "p.N" below is a printed book page.
- **How this was made:**
  - Two readers read every page, including all charts, captions and TradeGuider status bars. They listed 131 items: 76 from part 1 (W6A-) and 55 from part 2 (W6P2-).
  - A formaliser turned them into 41 formal rules.
  - A judge and a skeptic gave verdicts and re-read the pages that carry the weight. Both searched for systematic tests of VSA.
  - This writer:
    - reconciled their disagreements (section 3);
    - **fixed an id collision with BATCH-2** (below);
    - merged every signal into one canonical rule in BATCH-2;
    - re-checked the load-bearing pages in the PDF text layer and three chart images (section 4.5).
- **Card file:** `.cache/knowledge/cards-batch-6.json` holds 58 cards: one per formal rule (41) and 17 for items whose knowledge no rule carries. Section 9 maps the rest.
- **Id collision and merge.** The formaliser and the judge wrote as if BATCH-2 (Holmes, VSA) and BATCH-5 (Weis) did not exist. Both exist now, along with BATCH-7 (Villahermosa, Wyckoff). The formaliser's ids VSA-S01..S19, VSA-K01..K05 and VSA-X01..X05 would collide with BATCH-2's VSA-S01..S10, VSA-K01 and VSA-X01..X04, which mean different things (BATCH-2's VSA-S01 is the shakeout; the formaliser's was No Demand).
  - Every batch-6 rule is therefore renamed **W6-** (W6-F01..F12, W6-S01..S19, W6-K01..K05, W6-X01..X05).
  - Each W6 rule is mapped onto its canonical home, a BATCH-2 VSA id where one exists. Williams' definitions become **named settings ("Wil") under that id**, in the same **T164** trial ledger. Effort versus result stays in **T058**.
  - Seven batch-6 rules have no twin in an earlier batch: W6-F06, F10, F11, S15, K01 and K02 (the checklists), and K03.
- **Consistency:**
  - TRIAGE.md is unchanged. No new TRIAGE family is proposed; everything goes into T164 (BATCH-2) and T058.
  - BATCH-1's T162 Donchian breakout is a mandatory baseline.
  - BATCH-2's protocol LP and BATCH-7's cost model CM-1 apply to every rule here.
  - Nothing here changes a user-owned limit or raises risk. M§26 (no martingale) and M§55 (NO_TRADE on bad data) stay intact.
  - The bot never manipulates a market. The book's manipulation material is used only to detect and avoid traps.
- **Files written:** only `BATCH-6.md` and `cards-batch-6.json`, both under `.cache/knowledge/`. No product file was edited, no git command changed anything, and nothing was downloaded.
- **Copyright:** a third-party work for the user's private use. Everything below is in our own words, with at most one short quoted phrase per item, and every claim is cited to a printed page.

---

## 1. Summary

**What the book is.** Tom Williams' own account of Volume Spread Analysis, the method Holmes (batch 2) later popularised. It reads every bar through three things judged against earlier bars:
- its volume;
- its spread (high minus low);
- where it closes.

It has four teaching sections, a product section and a glossary:
- **Section 1, basics:** professionals and market makers, supply and demand, No Demand, testing, effort versus result.
- **Section 2, trends:** trend lines, channels and "trend clusters".
- **Section 3, anatomy of tops and bottoms:** climaxes, up-thrusts, shake-outs, stopping volume, absorption.
- **Section 4, becoming a trader:** news, the main signs of strength and weakness, and long and short checklists.
- **Section 5:** TradeGuider marketing.
- **Glossary:** annotated vendor screenshots.

**The honest bottom line.** As evidence that VSA makes money, it is worth almost nothing.
1. **No statistics.** The 185 pages contain no sample, hit rate, cost or out-of-sample test. The proof is about 46 numbered, hand-picked charts from 1987-2004, plus glossary screenshots. Many are TradeGuider screens with the signals already drawn, including signals that need the next bar.
2. **Certainty language from the seller.** It calls tops "certain" (pp.77, 83) and bull or bear moves guaranteed (pp.83, 87, 152). It says trading only up-thrusts must pay (p.79), and that 1% a day brings success (p.119); compounded, that is about 12x a year over 252 trading days or about 38x over 365 days. It claims the software needs no parameters (p.122), which its own next page contradicts (p.123). The author's company sells the software.
3. **It contradicts itself on its own definitions:**
   - three buying climaxes (pp.22, 77, 143);
   - two selling climaxes (pp.22, 81);
   - three shake-outs (pp.96, 110, 167), with contexts that also disagree (p.95 against pp.96 and 167);
   - two stopping-volume forms (pp.97, 168);
   - tests that must have low volume (pp.95, 110) against high-volume tests that show strength in futures (p.158).
4. **No outside support.** Two independent searches found no peer-reviewed out-of-sample test of VSA. Research on volume and returns says the meaning of extreme volume depends on the market, horizon and short-selling regime. That contradicts the book's universal rules and gives no prior for the sign on Binance perpetuals.

**What it is good for.** As the original specification it settles several points Holmes left vague (section 6.7):
- a test closes on or near its high;
- every climax needs very high volume;
- shake-outs come on high volume;
- an up-thrust may close below the previous close (Williams' own Chart 33 is a down bar).

Its "five signs of supply" (p.77) and its two checklists (pp.112-115) turn cleanly into code.

**What the bot takes.** No new strategy family. Every Williams definition becomes a named, counted setting under a BATCH-2 rule in the T164 ledger.
- **5 ADOPT rules.** None opens a trade or raises risk:
  - three bar-primitive merges into VSA-P0 (W6-F01..F03), adding a VeryWide spread class and a net-change feature;
  - support runs (W6-F11);
  - the supply-present and demand-present flags (W6-K03). They are logged from Phase 10 but veto nothing until the trades they would block are shown to do worse than a random veto, the same rule as TRIAGE T007.
- **8 ALREADY PLANNED:**
  - effort versus result (T058);
  - stops (VSA-K01);
  - entries (VSA-M01);
  - trap risk (T008);
  - the data gate (VSA-D01);
  - position management (VSA-K01, T162c);
  - the volume split by open-interest change and liquidations (Tier 2);
  - relative strength against BTC (T007, T032).
- **27 STRATEGY-LAB CANDIDATES** and **1 KNOWLEDGE ONLY** (trend clusters, parked until simple channels beat a placebo).

**Expectations.** Most of these rules will probably fail after costs. Test single-bar rules on 1h and 4h first: a taker round trip is a large share of a narrow 15m bar. The volume condition must beat its price-only twin, because "volume below the previous two bars" holds on about one bar in three by chance. Nothing from this book trades before backtest, out-of-sample tests, crash replays and PAPER.

**All 172 verdicts:**
- 131 items: ADOPT 12, ALREADY PLANNED 32, STRATEGY-LAB CANDIDATE 59, KNOWLEDGE ONLY 21, REJECT 7.
- 41 rules: ADOPT 5, ALREADY PLANNED 8, STRATEGY-LAB CANDIDATE 27, KNOWLEDGE ONLY 1.

---

## ملخص للمستخدم

- **الكتاب:** «Master the Markets» لتوم ويليامز (الطبعة الرابعة، 2009)، وهو الكتاب الأصلي لطريقة «تحليل الحجم والمدى» (VSA)، كتبه مؤسّس الطريقة. ناشره هو الشركة التي تبيع برنامج TradeGuider. قرأنا الجزأين كاملين، كل الصفحات وكل الرسوم.
- **ما فيه:**
  - قراءة كل شمعة من حجمها ومداها وموضع إغلاقها، مقارنةً بما قبلها؛
  - إشارات الضعف مثل «لا طلب» و«الاختراق الكاذب للأعلى» و«ذروة الشراء»؛
  - إشارات القوة مثل «الاختبار» و«حجم الإيقاف» و«النفضة» و«ذروة البيع»؛
  - خطوط الاتجاه، وقائمتا فحص للشراء والبيع.
- **الدليل ضعيف جداً:**
  - لا توجد أي إحصاءات ولا اختبار تاريخي ولا تكاليف. الأمثلة رسوم مختارة بعد وقوع الحركة.
  - الكتاب يستعمل لغة اليقين («قمة مؤكدة» و«صعود مضمون»)، ويناقض نفسه في تعريف عدة إشارات.
  - لم نجد أي دراسة علمية تثبت ربح هذه الطريقة.
- **ما يفيدنا منه:** يحسم بعض النقاط الغامضة في كتاب هولمز (الدفعة 2)، مثلاً:
  - الاختبار يُغلق قرب أعلى الشمعة؛
  - الذروة تحتاج حجماً عالياً جداً؛
  - الاختراق الكاذب للأعلى قد يُغلق تحت الإغلاق السابق.
- **ما يُعتمد الآن:** 5 قواعد لا تفتح صفقات ولا ترفع المخاطرة:
  1. ثلاث قواعد لقياسات الشمعة: الحجم النسبي، والمدى النسبي، وموضع الإغلاق؛
  2. عدّاد القيعان الصاعدة؛
  3. علامتا «ظهور العرض» و«ظهور الطلب». تُسجَّلان فقط، ولا تمنعان أي صفقة حتى يثبت الاختبار أنهما تمنعان صفقات خاسرة فعلاً.
- **قواعد الدخول:** 27 قاعدة تذهب إلى مختبر الاستراتيجيات، كإعدادات ويليامز تحت قواعد الدفعة 2 في العائلة نفسها T164. لا نُنشئ عائلة جديدة.
- **التوقعات:** نتوقع أن تفشل أغلبها بعد الرسوم. نختبر أولاً على فريم الساعة والأربع ساعات.
- **حجم Binance:** حجم Binance جزء من السوق فقط ويشمل التصفيات الإجبارية، فلا نعتبره دليلاً على «أموال ذكية».
- **أفكار التلاعب:** تُستخدم لكشف الفخاخ فقط، والبوت لا يقلّدها أبداً.
- **قبل أي تداول:** لا تتداول أي قاعدة قبل الاختبار التاريخي، ثم خارج العينة، ثم اختبار الانهيارات، ثم التداول الورقي.
- لا شيء هنا يغيّر حدودك أو يرفع المخاطرة، ولا شيء يضمن الربح.

---

## 2. Verdict counts

### 2.1 Items (131)

| Verdict | Part 1 (pp.4-91) | Part 2 (pp.92-185) | Total |
|---|---|---|---|
| ADOPT (a measurement, gate, label or bookkeeping rule; only adds context or holds a candidate back) | 7 | 5 | **12** |
| ALREADY PLANNED | 17 | 15 | **32** |
| STRATEGY-LAB CANDIDATE (backtest, OOS, crash replay and PAPER before any trade) | 33 | 26 | **59** |
| KNOWLEDGE ONLY | 14 | 7 | **21** |
| REJECT | 5 | 2 | **7** |
| **Total** | **76** | **55** | **131** |

The 59 lab-candidate items are not 59 strategies. Each one maps to a W6 rule, and through it to a BATCH-2 rule. Its conditions became a named setting, flag or variant counted in that rule's trial ledger.

### 2.2 Formal rules (41)

| Verdict | Rules | Count |
|---|---|---|
| ADOPT | F01, F02, F03 (all into VSA-P0), F11, K03 | **5** |
| ALREADY PLANNED | F09, F12, S14, X01, X02, X03, X04, X05 | **8** |
| STRATEGY-LAB CANDIDATE | F04, F05, F07, F08, F10, S01-S13, S15-S19, K01, K02, K04, K05 | **27** |
| KNOWLEDGE ONLY | F06 | **1** |
| REJECT | — | **0** |

### 2.3 All 172 verdicts

| ADOPT | ALREADY PLANNED | STRATEGY-LAB CANDIDATE | KNOWLEDGE ONLY | REJECT | Total |
|---|---|---|---|---|---|
| 17 | 40 | 86 | 22 | 7 | **172** |

The judge's draft counts were ADOPT 24, ALREADY PLANNED 38, STRATEGY-LAB CANDIDATE 87, KNOWLEDGE ONLY 16, REJECT 7. Section 3 explains every change.

---

## 3. Where the judge and the skeptic disagreed, and the final call

The judge gave a verdict on all 172 entries. The skeptic gave one on all 41 rules and on 31 items, and said the remaining items inherit the verdict of their rule. "LAB" means STRATEGY-LAB CANDIDATE, "AP" ALREADY PLANNED and "KO" KNOWLEDGE ONLY.

### 3.1 Rules (10)

| Rule | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| W6-F04 trend state, move size, new ground | AP | LAB | **LAB** | The trend definition decides which trades happen. BATCH-2 classed its trend grade VSA-G01 as LAB for the same reason. The measurement parts (move size in ATR, new-ground flags, the first-lower-top alert) join the VSA-P0 helpers. New ground is FALSE when the history is shorter than the window, not "use the whole history" (skeptic). |
| W6-F05 pivots and channels | ADOPT | LAB | **LAB (Tier 3 feature screen)** | Williams admits trend lines lack research (pp.50, 55). BATCH-2 (G03) and BATCH-5 (W5-R16) both treat channels as Lab items that must beat a placebo before the brains see them. |
| W6-F06 trend clusters | LAB | KO | **KO (parked)** | The only evidence is vendor adjectives on a proprietary feature (p.59), and four free parameters sit on top of unproven lines. One pre-registered test is allowed only after W6-F05 beats its placebo. This matches BATCH-5's handling of P&F counts. |
| W6-F07 zones, old ranges, volume-at-price | ADOPT | LAB | **LAB, inside the T083 level ledger** | DEMAND and SUPPLY tags are defined by later price moves, which leaks unless they are stamped at first passage. BATCH-5 put its level store (W5-R17) in the same ledger. Frozen ranges are already W5-P03, and volume-at-price is MI-F02. |
| W6-F11 support runs | ADOPT | LAB | **ADOPT (measurement only)** | Counting rising lows is a measurement with no trading authority. The skeptic's condition stays: as a confirmer it must beat a plain momentum confirmer with the same firing rate inside the S02/S03/S06 studies. |
| W6-F12 strength against the parent | LAB | AP | **AP** | It is relative strength against BTC: TRIAGE T007/T032 and BATCH-2's VSA-X02 (AP). The "resists the index's down-swings" selection is a counted variant in T032, labelled SURVIVORSHIP_RISK until delisted history exists. |
| W6-K03 supply-present / demand-present flags | ADOPT | LAB | **ADOPT (shadow-first)** | This is the TRIAGE T007 pattern: a downward-only veto, computed and logged from Phase 10. It acts only after the trades it would block are shown to do worse than a random veto of the same rate, out of sample and in PAPER. The skeptic's worry (exits can lower expectancy) is met: exit, tighten and target-cap actions stay Lab variants. |
| W6-K05 timeframe agreement grade | AP | LAB | **LAB** | It is BATCH-2's G01 grade, classed LAB because the grade ordering is untested. MI's alignment score is planned, but the mapping from grade to size is not. |
| W6-X02 entries, no chasing, time stop, exits | LAB | AP | **AP** | Stop entries, the event-time rule and no chasing are VSA-M01 and the conditional-plan design. Time stops and exit methods are Lab variants inside each parent rule's ledger, not a rule of their own. |
| W6-X05 adds, scale-outs, no averaging down | LAB | AP | **AP** | It is BATCH-2's VSA-K01 (bounded adds to winners only, after the parent rule passes; the T162c pattern) plus M§26. Williams' "money management" (p.152) adds nothing new. |
| (all others) | — | — | as both | Judge and skeptic agreed on the other 31 rules. |

### 3.2 Items (12)

| Item | Judge | Skeptic | Final | Reason |
|---|---|---|---|---|
| W6A-032 weak-to-strong transfers | LAB | KO | **KO** | A perpetual has no float, so the transfer cannot be observed. Only the transfer_seen proxy is tested, inside W6-K04, so the item would otherwise be counted twice. |
| W6A-041 channel zones, "far more reliable" | ADOPT | REJECT | **LAB (Tier 3 screen)** | Same resolution as BATCH-5's W5P1-16: the zones may be screened in W6-F05, and the superiority claim is never cited. |
| W6A-044 trend clusters | LAB | KO | **KO** | Follows W6-F06. |
| W6A-049 related markets | AP | REJECT | **AP** | The usable part, comparing contracts of the same base and open-interest change, is W6-F09 / T011 / T068. The rejected part, "option volume always means professionals" (p.43), goes to section 8. Options are out of scope (TRIAGE Q3). |
| W6A-055 "volume = professional activity" | ADOPT | REJECT | **ADOPT (the report split)** | Both agree the assumption is false on perpetuals. What is adopted is the item's lesson: label every VSA volume reading and split every climax-type study by open-interest change and liquidation share. The assumption itself is in section 8. |
| W6A-064 news | AP | REJECT | **AP** | "News is never a trigger" is VSA-N01 / M§74. "Good news at tops, bad news at bottoms" is anecdote and goes to section 8. |
| W6P2-33 stronger than the index | LAB | AP | **AP** | Follows W6-F12. |
| W6P2-40 late-Friday reversals | LAB | REJECT | **REJECT** | An unsupported claim (p.104). The crypto analogue, an optional event study at the CME weekly close, is noted under W6-X03 and becomes no rule. |
| W6P2-41 half-day volume | ADOPT | AP | **ADOPT (merged into VSA-P0)** | Same reasoning as W6-F01..F03: adopted as part of P0's seasonal factor, one implementation. |
| W6P2-43 bull markets run longer | LAB | KO | **KO** | The testable part, regime flips only on extreme events, is already a W6-K04 transition rule. The claim itself is untested and in tension with K03. |
| W6P2-50 vendor symbols, ADX | REJECT | KO | **KO** | The black boxes are not adopted. One idea survives as knowledge: summing same-side signals inside a near-background window (W6-F08). |
| W6P2-53 internal inconsistencies | ADOPT | KO | **ADOPT** | A bookkeeping rule that only holds candidates back: every inconsistent definition is a named, pre-registered setting counted as a trial. BATCH-2 (H3-P12) and BATCH-5 (W5P1-69) adopted rules of this kind. |

### 3.3 Consistency changes by this writer (5 items, following the rule-level decisions)

| Item | Judge | Final | Reason |
|---|---|---|---|
| W6A-036 trend lines without look-ahead | ADOPT | LAB | Follows W6-F05 (Tier 3 screen) |
| W6A-047 old ranges as supply | ADOPT | LAB | Follows W6-F07 (T083 ledger) |
| W6P2-26 resistance areas | ADOPT | LAB | Follows W6-F07 |
| W6P2-27 channel construction | ADOPT | LAB | Follows W6-F05 |
| W6P2-28 trend clusters | LAB | KO | Follows W6-F06 |

**Judge notes superseded.** The judge wrote that BATCH-2 and BATCH-5 did not exist and accepted the formaliser's ids as canonical. Both files exist, so the canonical ids are BATCH-2's (section 6.0), and the batch-6 ids carry the W6- prefix. The judge's four corrections all stand:
1. the checklists apply to VSA-family plans only;
2. entries are trigger-engine level crossings sent as price-capped IOC orders (T012);
3. vetoes are shadow-first;
4. there is one trend definition.

---

## 4. The document and its evidence quality

### 4.1 What it is

| Printed pages | Content |
|---|---|
| 4-11 | Contents, preamble (p.8), introduction (pp.9-11) |
| 12-48 | **Section 1, market basics:** randomness and chaos; the professionals; market makers; volume as the key; bullish and bearish volume; accumulation and distribution; strong and weak holders; resistance and crowds; supply and demand; reading a bar; weak or strong markets; buying and selling; lack of demand; testing supply; pushing through supply; high volume on tops; effort versus results; the path of least resistance; mark-ups and mark-downs; related markets; timeframes; cash and futures; manipulation (Charts 1-13) |
| 50-68 | **Section 2, trends and VSA:** trend lines; tops and bottoms; trend scaling; why lines seem to work; overbought and oversold; perceived value; trend clusters; volume near a trend line; pushing through supply and support lines; absorption at lower lines (Charts 14-29) |
| 70-98 | **Section 3, anatomy of bull and bear markets:** what starts a bull market; campaigns; the likely top; the end of a rally (the five signs of supply); up-thrusts; the selling climax and professional support; the buying climax (Nikkei, BP); bear to bull; bear markets; what stops a down-move (absorption); bottoms; professional support; the shake-out; stopping volume; falling pressure (Charts 30-43) |
| 100-119 | **Section 4, becoming a trader:** the dream; news; systems; hints and tips; main signs of strength (p.110) and weakness (p.111); checklists for going long (pp.112-113) and short (pp.114-115); selecting a stock (pp.116-118); closing comments (p.119) (Charts 44-46) |
| 120-140 | **Section 5, the TradeGuider system:** product description, features, symbols, data, brokers, reading list, testimonials (p.139, missing from the file), "trading facts". Marketing; note only |
| 141-179 | Glossary, with annotated TradeGuider screenshots of most signals |
| 180-185 | Notes page and index |

### 4.2 Evidence quality: VERY LOW as trading evidence (about 1 out of 5); fair as a specification

- **No statistics.** No sample, hit rate, expectancy, cost model or out-of-sample result appears anywhere. The book scorns systems "back-tested over 25 years" (p.9). The only mention of trading costs is the vendor's trade-history report (p.123).
- **Hand-picked charts from one era.** The evidence is:
  - 46 numbered charts plus the glossary screenshots, from 1987-2004;
  - daily US and UK stocks and indices, Nikkei and BP weeklies, grain and soft futures, and one 1-2 minute S&P chart.

  Most are TradeGuider screens with the signal marks already drawn.
- **One bar of look-ahead in the illustrations.** Signals that need the next bar are marked on the signal bar:
  - selling climax, next bar up (p.165);
  - stopping volume (p.168);
  - supply present (p.171);
  - failed down-move (p.147).
- **Failures are explained away afterwards.**
  - In Chart 32, four up-thrusts (a-d) come before the one that "really" mattered (e) (pp.79-80).
  - The average-volume Sugar up-thrust was followed by two more up days (p.66).
  - The test that fails becomes "negative action" (p.152).
- **Vendor interest.** Section 5 (pp.120-140) sells the software. The glossary charts are its screenshots. The text repeatedly says that without TradeGuider you would miss the signs (e.g. p.76).
- **Undisclosed thresholds.** High, narrow and ultra are never defined numerically. "No configuration, no setting of parameters, and no optimization" (p.122) is contradicted on p.123 (channel sensitivity and support/resistance can be configured).
- **Internal contradictions.** These are kept as named settings, never resolved by fitting:
  - buying climax: narrow spreads (p.22), a very wide spread closing well off the high (p.77), or a very wide spread closing above previous bars (p.143);
  - selling climax: narrow spreads closing middle or low (p.22), or ultra-wide spreads usually closing near the high (p.81);
  - shake-out: three shapes (pp.96, 110, 167), and the context too: "often seen at the end of a bear move" (p.95) against after a bull move, with a selling climax as the bear-market twin (pp.96, 167);
  - stopping volume: a one-bar close on the high (p.97) or a wide bar followed by an up bar closing high (p.168). The book's own example is a narrow gap-down bar labelled only High volume, while the text says very high;
  - tests: low volume required (pp.95, 110), yet high-volume tests show strength in futures (p.158);
  - up-thrust volume: high (pp.78, 111), low (p.78), or average and low in the examples (pp.66, 151);
  - bag holding: the checklist demands a close on the lows (p.112); the glossary has no close rule (p.142).
- **What it is good for:**
  - precise words for each sign;
  - the "volume below the previous two bars" footnotes (p.19);
  - the five signs of supply (p.77);
  - the two checklists (pp.112-115);
  - negative action as an invalidation rule (p.152);
  - an honest admission that trend lines lack research (pp.50, 55).

### 4.3 Systematic tests: what the reviewers found

- **VSA itself.** On 2026-10-15:
  - the judge's two web searches returned only practitioner, vendor and indicator pages;
  - the skeptic's arXiv search for "volume spread analysis" returned nothing;
  - "Wyckoff market" returned only Pal 2024 (arXiv 2403.18839: phase detection on synthetic data, not trading evidence) and a Markov-regime paper with no out-of-sample result.

  No peer-reviewed out-of-sample test of VSA as Williams defines it was found. This absence is UNVERIFIED: paywalled databases were not searched. It agrees with BATCH-2 4.3, BATCH-5 4.3 and BATCH-7 4.3. Vendor and practitioner reports count as weak evidence.
- **Adjacent evidence** (checked by the skeptic at abstract level; not re-fetched by this writer):
  - Conrad, Hameed & Niden 1994 (J. Finance 49(4)): weekly returns on high activity reverse and on low activity continue. That cuts against reading No Demand and No Supply as reversal signs.
  - Garfinkel, Hsiao & Hu 2025 (Financial Management 54(3)): on Binance, abnormal volume predicts lower returns only while short sales are constrained. Perpetuals are not constrained.
  - Ammann, Burdorf, Liebi & Stöckl 2022: crypto survivorship and delisting bias of 0.93% a year value-weighted and 62.19% a year equal-weighted.
  - Baur & Dimpfl 2018 (Economics Letters 173): crypto volatility rises more after positive shocks, against "markets fall faster".
  - Caporale & Plastun 2019 (FRL 31): Bitcoin's Monday effect does not give significant trading results in most simulations.
  - Bouri et al. 2019: volume helps predict extreme crypto returns, with no direction premium.
- **Carried over from BATCH-2, 5 and 7:**
  - Campbell, Grossman & Wang 1993;
  - Gervais, Kaniel & Mingelgrin 2001;
  - Llorente, Michaely, Saar & Wang 2002;
  - Bianchi, Babiak & Dickerson 2022;
  - Sullivan, Timmermann & White 1999;
  - Bajgrowicz & Scaillet 2012;
  - Hudson & Urquhart 2021;
  - Osler 2000, 2003 and 2005;
  - Urquhart 2017;
  - Cong, Li, Tang & Yang 2023;
  - Zaremba et al. 2021;
  - Marshall, Young & Rose 2006.
- **Mixture-of-distributions theory:** Clark 1973; Tauchen & Pitts 1983; Karpoff 1987. Volume and range rise and fall together by construction, so "high volume with a narrow spread" is a rare tail cell whose frequency depends on the normaliser.
- **Bottom line.** The sign of every volume-conditioned rule depends on the market, horizon, how informed the trading is and the short-sale regime. No VSA direction may be assumed on perpetuals.

### 4.4 Crypto fit

This batch agrees with BATCH-2 4.4 and BATCH-7 4.4.

1. **One venue's volume.** Binance volume is one venue's share and includes forced liquidations. Williams' premise that volume is professional activity "and little else" (p.18) is false here. Volume is used only as a relative, within-symbol, seasonally normalised feature. Climax, shake-out and stopping-volume studies are split by open-interest change and liquidation share once recorded (Tier 2); until then they are labelled FORCED_UNKNOWN.
2. **24/7 trading.**
   - "Below the previous two bars" fires constantly in quiet hours, so the hour-of-week factor is mandatory.
   - Funding timestamps (00, 08 and 16 UTC, or the symbol's own interval) inflate volume.
   - Session gaps barely exist, so every gap variant (weak gap-ups, gap-down shake-outs, gapping through supply) runs only on TradFi perpetuals around their underlying session opens.
3. **No float.** A perpetual has no float to accumulate or distribute. Telling distribution from short covering needs open-interest change.
4. **No specialists.** Williams reasons from the 1990s London market-maker and NYSE specialist systems (pp.28, 46, 48). Binance is a central limit order book. The capping story behind "narrow spread on high volume" can only be checked through its proxy: a high taker-buy share on such a bar means passive sellers absorbed aggressive buyers.
5. **Parent index and options.** The parent index maps to BTC or a top-20 composite. Option volume (pp.43, 113) has no in-scope analogue.
6. **Costs.** A taker round trip of about 10-12 bps is a large share of a narrow 15m bar on the majors. Signal timeframes are 1h and 4h first, then 1d; 15m is secondary and 5m is execution timing only.

### 4.5 This writer's re-checks

The PDF text layer was extracted with pdftotext into the session scratchpad. Three chart pages were viewed as images.

- **Page mapping.** Confirmed from the printed footers: part 1 PDF 2 = p.4 and PDF 89 = p.91; part 2 PDF 1 = p.92, PDF 47 = p.138, PDF 48 = p.140 (p.139 missing) and PDF 93 = p.185.
- **Text confirmed:**
  - the No Supply and No Demand footnotes (p.19). No Demand needs no close rule, and its narrow spread is a preference, a grade rather than a requirement;
  - the claim that climaxes always occur at major turns, and the two climax definitions (p.22);
  - the testing passage: low and high-volume tests, the W shape, and "springboard" (pp.34-35);
  - the elements of the end of a rising market, each called essential (pp.75-76);
  - the five signs, the certain-top claim and the close-on-the-high remark (p.77);
  - up-thrust volume can be low or high (p.78);
  - "a poor trader not to make money" (p.79);
  - the selling climax, professional support and the liquid-markets remark (p.81);
  - absorption volume (pp.90-91);
  - professional support, with volume not excessive (p.94);
  - the shake-out pages, including the context contradiction (pp.95-96);
  - stopping volume (p.97) and falling pressure (p.98);
  - short only on up days (p.108);
  - the main signs (pp.110-111) and both checklists (pp.112-115);
  - top 5% and 1% a day (p.119);
  - accuracy offered as proof of substance (p.121);
  - the no-configuration claim (p.122) against configurable features (p.123);
  - the 10-bar near background (p.134);
  - bag holding (p.142) and the buying-climax glossary (p.143);
  - effort and effort to rise failed (pp.144-145);
  - end of a rising market (p.149);
  - the long-term test of supply (p.150);
  - money management and negative action (p.152);
  - No Demand defined (p.153);
  - the futures high-volume test exception (p.158);
  - the shake-out (p.167) and stopping volume (p.168) glossary entries;
  - late-Friday reversals (p.104).
- **Chart images viewed:**
  - **Chart 33 (p.80):** status bar Down / Low close / UHigh volume / UWide spread, vendor label "Trap upmove". **Williams' showcase up-thrust closes below the previous close.** This matters for the merge, because BATCH-2's VSA-W01 requires C_t ≥ C_{t−1} (section 6.7).
  - **Chart 42 (p.97):** status bar GapDn / High close / High volume / Narrow spread, vendor label "Stopping Volume". The volume class is only High, while the text says very high volume.
  - **p.151:** the "Basic Upthrust" status bar reads GapUp / Low close / Low volume / Average spread, while the text on p.111 says high volume.
- **Arithmetic.** 1.01^252 ≈ 12.3 and 1.01^365 ≈ 37.8. The judge's "about 37x" and the skeptic's "about 38x" both refer to 365 days.
- **Not re-checked by this writer:**
  - the remaining chart status bars (the readers transcribed them);
  - the outside literature listed in 4.3.

---

## 5. Item table (all 131 items and 41 rules)

"Skeptic's warning" is the main reason not to over-trust an item; a dash means none beyond the rule's own warnings. LAB stands for STRATEGY-LAB CANDIDATE, AP for ALREADY PLANNED and KO for KNOWLEDGE ONLY. "into VSA-W05" means the item becomes a named Williams setting of BATCH-2's rule VSA-W05. Pages are printed book pages.

### 5.1 Part 1 (76 items, pp.4-91)

| ID | Item | Pages | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|---|
| W6A-001 | VSA core: volume, spread and close read together | pp.8, 18, 26-27 | ADOPT | W6-F01 into VSA-P0 (Phase 10) | One implementation of rV, rS, CL and direction on closed bars | The book gives no numbers; every class cut is ours |
| W6A-002 | Relative volume against the previous 30 bars; five volume labels | pp.16, 18-19, 26-27 | ADOPT | W6-F02 into VSA-P0 | rV over 30 bars with the 12-week hour-of-week factor; LV2 also on seasonally adjusted volume | LV2 holds on about 1 bar in 3 by chance; Binance-only, liquidation-inclusive volume |
| W6A-003 | Spread classes Narrow to UWide | p.27; status bars pp.26-90 | ADOPT | W6-F03 into VSA-P0; adds a VeryWide class | rS against its 30-bar mean, seasonally adjusted | Thin-hour bars are narrow by construction |
| W6A-004 | Up and down bars by close against the previous close; HLC bars | pp.26, 31 | ADOPT | W6-F01 into VSA-P0 direction | Direction from closes; candle colour kept separate; gap variants off on 24/7 perps | No rule may silently swap the two definitions |
| W6A-005 | Bullish and bearish volume | p.19 | LAB | W6-F10 (low priority) | Filter on trend-continuation pullbacks only | The author says it helps little alone; the sign is unknown on perps (Conrad et al. 1994) |
| W6A-006 | Background outweighs the current bar | pp.19, 33-34, 66 | LAB | W6-F08 into VSA-G02 and M02 | Gated against ungated in every event study; N_bg 10/30/50/100 | The book explains failures away (Chart 32); ledger rows are never edited |
| W6A-007 | No Demand | pp.19, 31-33, 47, 89 | LAB | W6-S01 into VSA-W05 (Wave A) | Williams close settings; confirmation by a lower next close | Fires often; quiet-hour artefact; fill-versus-confirmation rule (6.1) |
| W6A-008 | No Supply | pp.19, 30-31, 37, 40, 42, 66-67 | LAB | W6-S02 into VSA-S02 (Wave A) | Williams setting with a middle or high close | Power may come from the trend preconditions; run the high-volume variant (p.158) |
| W6A-009 | Test of supply | pp.34-35, 39, 42-43, 47, 74, 89, 91 | LAB | W6-S03 into VSA-S03 (probe setting); W6-S16 into VSA-S06 | Probe that closes high on low volume; response within 2 bars | Overlaps MI sweep_rev; one family ledger |
| W6A-010 | Failed test; a test with no response | pp.34-35, 77, 89 | LAB | W6-S04 into VSA-S03 failed branch and VSA-M02 | Long block with counterfactual P&L of blocked plans | p.158 says high-volume tests can mean strength in futures |
| W6A-011 | Wide down bar on thin volume is not genuine selling | p.41 | LAB | W6-S15 sub-type (b) | Feature test against matched average-volume down bars | One chart; thin hours; may come just before a cascade |
| W6A-012 | Path of least resistance | pp.40-41, 43 | KO | Brain card; PLR in W6-F10 | Background for the discussion round | Restates the low-volume assumption; not independent evidence |
| W6A-013 | Healthy moves need rising but not excessive volume | pp.29, 31, 39 | LAB | W6-F10 healthy band | Ablation on continuation entries | Band edges are free parameters and count as trials |
| W6A-014 | Effort versus result | pp.38-39, 64, 66 | AP | W6-S14 into T058 (VSA-W06/W09) | Williams settings inside the one T058 experiment | The sign differs by market (Llorente et al. 2002) |
| W6A-015 | High-volume up bar followed by a stall | pp.38-39, 88 | AP | W6-S14 new-ground grade (T058) | Flag set at the close of t+1 | One chart; ordinary consolidation looks the same |
| W6A-016 | End of a rising market | pp.33, 75-77 | LAB | W6-S06 into VSA-W04 (Wave B) | Ablate each element the book calls essential; veto first | Rare; stops just above the signal high were hit in Holmes's examples |
| W6A-017 | Buying climax (three definitions) | pp.22, 77, 82-85, 88 | LAB | W6-S07 into VSA-W03 (Wave B) | Shapes as named trials; long veto first | 'Certain top' carries no weight; squeezes on perps |
| W6A-018 | Selling climax (two definitions) | pp.22, 70, 74, 81, 87 | LAB | W6-S08 into VSA-S05 (Wave B) | Short veto; longs only through later tests | 'Guaranteed' carries no weight; survivorship; forced flow |
| W6A-019 | 'Climaxes always occur at major turns' | pp.22, 74, 88 | REJECT | None; W6-K04 keeps a slow-transfer path | Never require a climax before a regime change | Contradicted by the book itself |
| W6A-020 | Up-thrust | pp.19, 46, 66, 77-80, 84, 88 | LAB | W6-S05 into VSA-W01 (Wave A) | Williams setting drops W01's close-up condition (Chart 33) | Osler 2003/2005: price often runs through stop clusters |
| W6A-021 | Two-bar reversal, the fifth sign of supply | pp.26, 77 | LAB | W6-S10 into VSA-W07 (Wave B) | High volume on bar A; strong form required | Without volume it is a plain bearish engulfing bar |
| W6A-022 | The five signs of supply | p.77 | ADOPT | W6-K03 flag (shadow-first, T007 pattern) | Log from Phase 10; acts only after blocked trades beat a random veto | Inputs unvalidated; may cut trends (p.109) |
| W6A-023 | Reverse up-thrust / professional support | p.81 | LAB | W6-S09 into VSA-S01 (Wave B) | High-volume branch; later low-volume down bar closing high | Mid-crash bounces in bear contexts |
| W6A-024 | Absorption volume (three variants) | pp.42, 68, 90-91 | LAB | W6-S12 into VSA-S04; W6-S11 into S08/S04; W6-S16 into S06 | Deceleration flag and short-veto candidate; longs only on later tests | Short covering after a liquidation flush; split by OI change |
| W6A-025 | Narrow down bar on above-average volume | p.43 | LAB | W6-S13 mild grade into VSA-S07 | Pooled, weak grade | One chart |
| W6A-026 | Several high-volume bars with no progress | pp.83-84 | LAB | W6-S18 into VSA-Z01 and W5-R06 | Window event study | One weekly chart |
| W6A-027 | Breakout through an old range, then a test | pp.29-30, 36-37, 64 | LAB | W6-S17 into VSA-S09 and W5-R04 | Wait-for-test against immediate entry; T162 baseline | Breakout edges vanish after data-snooping control |
| W6A-028 | Weak gap-up into new highs on good news | pp.28-29 | AP | W6-X03 into T008 and VSA-N01 | Start-of-bar burst flag, reduce-only | No session gaps on 24/7 perps |
| W6A-029 | Market makers' view shows in the spread | pp.28, 46 | KO | Brain card | Explains W04; test the mechanism through taker-buy share | Specialist-era mechanism; Binance is an order book |
| W6A-030 | Signs of an accumulation campaign | pp.20, 70-71, 73 | LAB | W6-F12 accumulation score (T032 family) | Cross-sectional test with beta and size controls | Narrative only; altcoin betas are unstable (T078) |
| W6A-031 | Distribution and the mushroom top | pp.20, 33, 88 | LAB | W6-S18 and W6-F08 DistributionScore (VSA-Z01) | Score as a gate inside the S02/S03 studies | Rounding tops are seen in hindsight; confirmed pivots only |
| W6A-032 | Bull and bear markets follow weak-to-strong transfers | pp.21, 74, 87 | KO | W6-K04 transfer_seen proxy | Only the proxy is tested, inside K04 | No float on perps; transfers cannot be observed |
| W6A-033 | Point-and-figure count of the base | pp.27, 74 | KO | VSA-X03 and WYK-X03 | No method in this book | Do not invent one |
| W6A-034 | Markets fall faster than they rise | pp.40, 72-73 | KO | W6-X02 asymmetry test | Measure per symbol; separate long and short parameters | Crypto volatility rises more after positive shocks (Baur and Dimpfl 2018) |
| W6A-035 | Moves happen in one or two bars, then rest | p.41 | AP | W6-X02 into VSA-M01; conditional plans | Trigger levels set before the burst; no chasing | - |
| W6A-036 | Trend lines and channels without look-ahead | pp.51, 87 | LAB | W6-F05 into VSA-G03 (Tier 3 screen) | Confirmed pivots only; placebo channels | Largest leakage risk; the author admits no proof |
| W6A-037 | What trend lines are for; channel breaks | pp.51, 53 | KO | Brain card; W6-S19 | Context only | Predicts both reversal and acceleration, so cannot fail |
| W6A-038 | Higher lows and lower highs; first lower top | pp.52-53 | ADOPT | W6-F11; trend_alert helper | Confirmer and DATA feature only | Momentum in disguise; noisy intraday |
| W6A-039 | Trends are fractal; the intermediate trend matters | p.54 | AP | W6-K05 into VSA-G01; MI MTF view | Add channel age and touch count | - |
| W6A-040 | Role reversal of a broken trend line | pp.55, 57, 64, 67 | LAB | W6-S19 into VSA-L01 (Tier 3) | Low-volume pullback to the broken line; placebo lines | Runs only after W6-F05 passes |
| W6A-041 | Channel zones; overbought above the line is 'far more reliable' | pp.56-57, 66, 80 | LAB | W6-F05 Tier 3 screen | Zones as context after the placebo test | The superiority claim is never cited |
| W6A-042 | Volume as price approaches a line | pp.53, 63-64, 66-68 | LAB | W6-S19 into VSA-L01 | Hold and break classes against the base rate | Hand-picked charts |
| W6A-043 | Punch-through against approach-and-fail | pp.64-67 | LAB | W6-S19 into VSA-L01; breakout ledger | Each sub-rule its own trial | Overlaps brk_vol; count once |
| W6A-044 | Trend clusters | pp.51, 53, 59-62 | KO | W6-F06 (parked) | One pre-registered test only after W6-F05 passes | Vendor praise only |
| W6A-045 | The author admits trend lines lack research | pp.50, 55, 58 | KO | Cards for W6-F05, F06, S19 | Cite as a reason for skepticism | - |
| W6A-046 | Markets trend about 30% of the time | p.51 | REJECT | None | Measure the share per symbol and timeframe | Unsourced |
| W6A-047 | Old ranges hold locked-in traders who become supply | pp.23, 29, 36-37, 70, 72 | LAB | W6-F07 into the T083 level ledger and W5-R17 | Overhead supply as a location grade | Past traded volume is not resting liquidity |
| W6A-048 | Accumulation and distribution defined | pp.20, 70 | KO | Brain card; MI-F11 breadth | Background | No float on perps |
| W6A-049 | Volume surges in related markets | pp.17, 42-43 | AP | W6-F09 (Tier 2); T011, T068 | Cross-contract rV comparison | 'Option volume always means professionals' is never cited; options out of scope |
| W6A-050 | Futures lead cash within arbitrage limits | pp.45, 48 | AP | W6-F09 (Tier 2); MI-F06, T041, T126 | - | A spot lead on Binance is UNVERIFIED |
| W6A-051 | Use more than one timeframe | pp.44, 53 | AP | W6-K05 into VSA-G01; MI alignment | Grade is downward-only | - |
| W6A-052 | Manipulation windows: thin hours, news, holidays | pp.15, 47-48 | AP | W6-X03 into T008 | Funding-time window added to the event study | Thin-hours manipulation is UNVERIFIED |
| W6A-053 | Stop hunting at obvious levels and round numbers | pp.25, 30, 46, 78-79 | AP | W6-X01 into VSA-K01; T031, T029 | The offset must clear the stop cluster beyond the level | Stops cluster just beyond round numbers (Osler 2003) |
| W6A-054 | Late-reported trades corrupt bars | pp.27, 48 | AP | W6-X04 into VSA-D01 | Flagged bars leave the baselines; NO_TRADE for touched rules | - |
| W6A-055 | 'Volume is professional activity' may fail in crypto | pp.18, 30, 47 | ADOPT | Lab report split by OI change and liquidation share; label in the brains' evidence pack | Label every VSA volume reading Binance-only and liquidation-inclusive | The assumption itself is rejected (section 8) |
| W6A-056 | Survivorship bias in indices | p.13 | AP | W6-X04 into VSA-D01; MI-D15 | Point-in-time universe with delisted contracts | Equal-weighted crypto bias about 62% a year (Ammann et al. 2022) |
| W6A-057 | Perceived value | pp.13, 58 | KO | Brain card (with W6A-029) | - | Thought experiment |
| W6A-058 | Market makers do not control the market | pp.15, 30, 41, 46 | KO | Brain card (with W6A-029); rule 1 | Trap detection only | Specialist-era narrative |
| W6A-059 | Large resting orders behind 'a buyer for every seller' | pp.16-17 | AP | T001, T005, T066, MI-F09 | Combine VSA flags with depth context | Depth can be spoofed |
| W6A-060 | Herd panic and euphoria as turning conditions | pp.23, 88 | KO | Brain card | News only as context labels | Hindsight narrative |
| W6A-061 | The two fears | pp.47, 79, 88 | AP | Conditional plans | No entry without a trigger | - |
| W6A-062 | Decide in advance; never override the system | pp.10, 24 | AP | Core design; M§10 | Brains may only tighten or cancel during a move | - |
| W6A-063 | Strong holders cut losses fast | pp.21, 40 | AP | M§24, M§26, RK-54/55 | - | - |
| W6A-064 | News is a short-lived catalyst; do not trade on it | pp.23, 29, 39, 48, 76, 85-86, 88, 91 | AP | W6-X03 into VSA-N01, M§74, T008 | News never a trigger; context label only | 'Good news at tops' is never a rule |
| W6A-065 | Liquid markets need several bars to stop a fall | pp.70, 81 | LAB | W6-S18 window by liquidity tier | Single-bar against multi-bar stopping | Assertion |
| W6A-066 | Bear-market tests need an immediate answer | pp.31, 66, 89 | LAB | W6-S03 bear-regime rule; W6-S04 | Rule on and off, per regime | One example |
| W6A-067 | A shake-out usually comes before the markup | pp.71, 73 | LAB | W6-S09; W6-K04; VSA-K01 stop variant | Stop beyond the shake-out zone against waiting for the test | A wider stop means a smaller size; never loosen |
| W6A-068 | Spike rallies from unprepared bases fail | pp.70, 73 | LAB | W6-K04 quality flag | Event study | Narrative |
| W6A-069 | Rallies without a transfer fail | p.74 | LAB | W6-K04 veto | Against a random veto of the same rate | Assertion |
| W6A-070 | Vendor certainty claims | pp.9, 56, 59, 77, 79, 83, 87 | REJECT | None | Never cite | - |
| W6A-071 | Markets are chaotic and so predictable | p.12 | REJECT | None | - | - |
| W6A-072 | Governments cannot control markets | pp.81-82, 86 | REJECT | None; policy events go to T008 | - | - |
| W6A-073 | TradeGuider labels and SOS/SOW numbers | pp.8, 10, 16, 26-27, 76, 80 | KO | Bucket names in VSA-P0 | Names only | Black boxes |
| W6A-074 | Rallies after supply are short-lived | pp.34, 39 | LAB | W6-K03 management variant | 1R cap and 10-bar time stop against neither | May cut winners |
| W6A-075 | Strength on down bars, weakness on up bars | pp.22, 83 | LAB | W6-K01 L1; W6-K02 S1 | Up-bar shorts against down-bar breakdown shorts | VSA family only; conflicts with T162 |
| W6A-076 | Longer bases give larger moves | p.27 | KO | W6-K04 records base duration | Research feature | Unmeasured |

### 5.2 Part 2 (55 items, pp.92-185)

| ID | Item | Pages | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|---|
| W6P2-00 | Coverage and evidence audit of part 2 | pp.92-185 | KO | Section 4.2 | Every card graded weak | - |
| W6P2-01 | Status-bar vocabulary and signal names | pp.97-98, 125, 127, 144-178 | ADOPT | W6-F01..F03 into VSA-P0 (adds VeryWide and Chg) | Cut-offs fitted only inside training windows | Vendor thresholds unknown |
| W6P2-02 | Background decides the bar; 10-bar near background | pp.93, 95-96, 98, 109-110, 134 | LAB | W6-F08 into VSA-G02 | N_bg grid including 10 | Gated samples may be small |
| W6P2-03 | Bottom by absorption (Chart 39) | pp.92-93 | LAB | W6-S12 and W6-S16 (VSA-S04, S06) | Arm, then a low-volume test | One example |
| W6P2-04 | Low-volume return into a high-volume area | pp.93, 110, 150 | LAB | W6-S16 into VSA-S06 | Ablate retests on rV of Avg or above | Zone-tag leakage (see W6-S16) |
| W6P2-05 | Professional support bar | p.94 | LAB | W6-S11 into VSA-S04 two-bar form and S08 | Volume-cap grid | Text only |
| W6P2-06 | Reading low volume: who is absent | pp.93-94, 153, 161 | KO | Brain card (with W6A-012) | - | Low volume often just means thin hours |
| W6P2-07 | Shake-out (three definitions) | pp.95-96, 103, 110, 167 | LAB | W6-S09 into VSA-S01 | Close-high against next-bar-up shapes | Context contradiction between p.95 and pp.96/167 |
| W6P2-08 | Test volume and the futures exception | pp.95, 158 | LAB | W6-S03 and W6-S04 settings | Low-volume and futures high-volume tests as two trials | The exception weakens the canonical rule |
| W6P2-09 | Stopping volume (two definitions) | pp.97, 110, 112, 114, 168 | LAB | W6-S12 into VSA-S04 one-bar; W6-S11 into S04 two-bar | Does the sign change with context? | The example is narrow with only High volume |
| W6P2-10 | Falling pressure; reduction in selling pressure | pp.98, 156, 163 | LAB | W6-S15 | Feature; short-stop tightening variant | Also appears early in bear markets (p.98) |
| W6P2-11 | Selling climax confirmed by an up bar next | pp.96, 110, 112, 114, 165 | LAB | W6-S08 into VSA-S05 | Short veto; crash replays | Rare |
| W6P2-12 | Buying climax, glossary form | pp.111, 117, 143, 145 | LAB | W6-S07 into VSA-W03 (shape BC-143) | Compare shapes | Conflicts with pp.22 and 77 |
| W6P2-13 | End of a rising market, glossary form | pp.110-111, 115, 149 | LAB | W6-S06 into VSA-W04 | Close-high setting | One soybean chart |
| W6P2-14 | Up-thrust, high-volume form | pp.108-109, 111, 115, 151, 178 | LAB | W6-S05 into VSA-W01 | Volume grades tested separately | The p.151 chart shows low volume and an average spread |
| W6P2-15 | Low-volume trap up-thrust after a decline | pp.111, 127 | LAB | W6-S05 trap form; BREAKOUT_TRAP shadow veto | Against a random veto of the same rate | One intraday screenshot |
| W6P2-16 | No Demand, vendor definition (close middle or low) | pp.92-93, 96, 108, 110-111, 114, 153 | LAB | W6-S01 into VSA-W05 | CL of 0.6 or less as a setting | As VSA-W05 |
| W6P2-17 | Test: down in the bar, closes on the high, low volume | pp.108-110, 112-113, 159 | LAB | W6-S03 into VSA-S03 probe setting | - | No statistics |
| W6P2-18 | Negative action | pp.110, 150, 152, 155, 159 | LAB | W6-S04 into VSA-M02 | N_na fixed before testing | An escape hatch if defined afterwards |
| W6P2-19 | High-volume up bar, then a down or flat bar | pp.108-109, 111, 171 | AP | W6-S14 into T058 (VSA-W06/W09) | Shorts only through a later W05 or W01 | Not proof of a bear move (p.171) |
| W6P2-20 | Effort; effort to rise failed | pp.144-145 | AP | W6-S14 into T058; W6-S10 into VSA-W07 | A low-volume second bar cancels the weakness | As T058 |
| W6P2-21 | No progress on high volume; absorption check | p.154 | AP | W6-S14 into T058; VSA-S09 | Absorption stored as a forward event; N_abs fixed | Unfalsifiable unless frozen |
| W6P2-22 | Failed down-move; support coming in | pp.146-147, 166, 170 | LAB | W6-S11 into VSA-S08 and S04 | Flag only in a bear regime | The Heinz example fell afterwards |
| W6P2-23 | Bag holding | pp.112, 142 | LAB | W6-S13 into VSA-S07 | Three close-location settings | Text only; rare |
| W6P2-24 | Heavy supply entering an uptrend | p.148 | AP | W6-S14 PROFIT_TAKING label (T058) | Expect a range | One example |
| W6P2-25 | Pushing or gapping up through supply | pp.162, 164, 174 | LAB | W6-S17 into VSA-S09 | Gap form on TradFi perps only | - |
| W6P2-26 | Resistance areas: where and how strong | pp.107, 164 | LAB | W6-F07 into the T083 level ledger | Strength weights as counted variants | Heuristic weights |
| W6P2-27 | Trend-channel construction; overbought and oversold | pp.113-114, 129, 172-173, 176 | LAB | W6-F05 into VSA-G03 (Tier 3) | Traditional construction as a G03 variant | Look-ahead risk |
| W6P2-28 | Trend clusters | pp.130, 177 | KO | W6-F06 (parked) | - | Vendor screenshots only |
| W6P2-29 | Daily support: each low above the last | pp.96, 112, 114, 160 | ADOPT | W6-F11 | Confirmer only | Never a trigger |
| W6P2-30 | Checklist for going long | pp.112-113 | LAB | W6-K01 (VSA-family long plans only) | Leave-one-out ablation | Family-scoped |
| W6P2-31 | Checklist for going short; short only on up bars | pp.108, 114-115 | LAB | W6-K02 (VSA-family short plans only) | Leave-one-out; 'up bar' means H above the prior H for item S1 | Conflicts with T162 and with Chart 33 |
| W6P2-32 | What a strong market lacks | p.110 | LAB | W6-F08 DistributionScore; W6-S18 | Gate inside the S02/S03 studies | Hand-set weights |
| W6P2-33 | Instruments stronger than the parent index | pp.108, 113, 116-118, 151-152, 156, 169, 179 | AP | W6-F12 into VSA-X02, T007, T032 | Beta and size controls | Survivorship (Ammann et al. 2022) |
| W6P2-34 | Rotation; tops form more slowly than bottoms | pp.118, 151-152 | KO | Brain card; MI-F11 breadth | Measure first | Untested; mixed in crypto |
| W6P2-35 | Stops under the last reaction low, off round numbers | pp.107, 112, 118 | AP | W6-X01 into VSA-K01 | The offset must clear the cluster | Never loosen a stop |
| W6P2-36 | Cut losses fast; let profits run | pp.105, 109, 164 | AP | M§24, M§26, kill switch, PAPER | - | - |
| W6P2-37 | Money management as adding to winners | p.152 | LAB | W6-X05 into VSA-K01 adds (after the parent rule passes) | Combined stop risk within the original budget | Raises open risk |
| W6P2-38 | Always have a written plan B | pp.107-108, 113, 115 | AP | Conditional plans | - | - |
| W6P2-39 | News is a tool, never the signal | pp.102-103, 106, 109, 161 | AP | W6-X03 into VSA-N01, M§74, T008 | Context label only | - |
| W6P2-40 | Late-Friday moves reverse on Monday | p.104 | REJECT | Optional Tier 3 event study (W6-X03 note) | No rule | Crypto day-of-week trading tests mostly not significant (Caporale and Plastun 2019) |
| W6P2-41 | Double the volume of half-day sessions | p.103 | ADOPT | W6-F02 into the VSA-P0 seasonal factor; W6-X04 partial bars | - | New listings have no seasonal history: rV is null |
| W6P2-42 | Trade with the trend; no mid-range turns | pp.106, 109, 113, 175 | LAB | W6-K01 L6, W6-K02, W6-K04 RANGE | Mid-range against edge signals | Overlaps the planned regime_fit component |
| W6P2-43 | Bull markets run longer; re-assess only on extremes | pp.109, 114, 152 | KO | Hysteresis tested inside W6-K04 | Reason to measure K03's opportunity cost | In tension with K03 |
| W6P2-44 | Cause and effect; the weighted coin | pp.142-143, 157, 161, 179 | KO | Brain card (with W6A-032); batch 5/7 merge | - | - |
| W6P2-45 | Cross-check related markets | p.113 | AP | W6-F09; MI-F10 | Down-weight single-contract spikes | Options view out of scope |
| W6P2-46 | Emotion under stress | pp.100-101, 105, 108 | AP | Automated exits | - | - |
| W6P2-47 | Minimise losses; stop and study | p.109 | AP | Kill switch; T081; T014 | No size increases from recent PnL streaks | - |
| W6P2-48 | Targets and outside opinions bias perception | pp.106, 108, 119 | ADOPT | Brain prompt rule (B8) and plan schema | Triggers and invalidations, not price targets | A framing, not evidence of edge |
| W6P2-49 | Sideways whipsaw markets | pp.101, 132 | AP | W6-K04 RANGE state; M§14 RANGE and CHAOTIC regimes | Edge-only signals in RANGE | - |
| W6P2-50 | TradeGuider symbol hierarchy; ADX confirmation | pp.123, 131-132, 134-135 | KO | Near-background sum idea in W6-F08 | Black boxes not adopted | One screenshot |
| W6P2-51 | Per-instrument trade-history report | p.123 | AP | LR 8.1, M§47 | Net of fees, funding and slippage | - |
| W6P2-52 | Vendor and author performance claims | pp.119, 121-123, 133, 140, 152, 162 | REJECT | None | Never cite | - |
| W6P2-53 | Internal inconsistencies become named variants | pp.95-97, 110-112, 127, 142-143, 149, 151, 158, 167-168, 178 | ADOPT | T164 trial ledger (LR 6.3) | Every variant counted as a trial | - |
| W6P2-54 | Adapting this part to Binance futures | pp.103-104, 107-108, 110, 112-113, 158, 168, 174 | AP | W6-F09, X03, X04; closed-bar rule | - | - |

### 5.3 Formal rules (41)

The formaliser drafted these as VSA-F01..F12, VSA-S01..S19, VSA-K01..K05 and VSA-X01..X05; they are renamed W6- to avoid the collision with BATCH-2 ids. "Canonical home" is the rule (usually BATCH-2's) under which the Williams definition becomes a named, counted setting.

| Rule | Name | Canonical home | Verdict | Where it fits | How to use | Skeptic's warning |
|---|---|---|---|---|---|---|
| W6-F01 | Bar anatomy: spread, close location, direction, wicks, gaps | VSA-P0 | ADOPT | Phase 10 (one P0 implementation) | Batch-6 differences only as robustness variants | Base volume against P0's quote volume: reject on an OOS sign flip |
| W6-F02 | Relative volume, buckets and LV2 | VSA-P0 | ADOPT | Phase 10 | W = 12 weeks; LV2 also on adjusted volume | Volume and range co-move by construction (Clark 1973; Karpoff 1987) |
| W6-F03 | Relative spread classes (adds VeryWide) | VSA-P0 | ADOPT | Phase 10 | Mean over 30 bars canonical; median and ATR are variants | Seasonal step mandatory; cut-offs only in training windows |
| W6-F04 | Trend state, move size, new ground | VSA-G01; P0 helpers | LAB | Phase 10 inputs; Phase 15 gate | Measurements to P0; gate choice is a trial | New-ground is FALSE on short histories |
| W6-F05 | Confirmed pivots, Williams channel, zones | VSA-G03; W5-R16; WYK-F07 | LAB | Tier 3 feature screen | Placebo channels first | Pivot leakage; Osler stop cascades |
| W6-F06 | Trend clusters | none | KO | Parked | One test only after W6-F05 passes | Vendor praise only; four free parameters |
| W6-F07 | High-volume zones, old ranges, volume-at-price | VSA-L01/L02; W5-R17; T083 | LAB | T083 level ledger | Tags stamped at first passage | Outcome tags leak; past volume is not resting liquidity |
| W6-F08 | Background ledger; Distribution and Accumulation scores | VSA-G02, M02 | LAB | Phase 15 gate | Gated against ungated; counterfactual P&L | Events keyed by confirmation time; never edit rows |
| W6-F09 | Volume decomposition and related-contract check | P0 extras; VSA-X04; T011, T058, T068 | AP | Tier 2 (D19 recording) | FORCED_UNKNOWN until recorded | forceOrder is a size-biased sample |
| W6-F10 | Bullish/bearish volume, path of least resistance, healthy band | none | LAB | Phase 15 filter (low priority) | Both signs tested | No prior for the sign on perps |
| W6-F11 | Support runs and reaction-low structure | none | ADOPT | Phase 10 feature | Confirmer only, against a momentum twin | Credit momentum, not VSA, if that is all it adds |
| W6-F12 | Strength against the parent (BTC) | VSA-X02; T007, T032 | AP | Phase 10; Phase 15 cross-section | DR as a counted variant | Survivorship: about 62% a year equal-weighted |
| W6-S01 | No Demand | VSA-W05 | LAB | Wave A | Williams close settings | Quiet-hour artefact; fill-versus-confirmation |
| W6-S02 | No Supply | VSA-S02 | LAB | Wave A | NS-Wil setting | Trend preconditions may carry the edge |
| W6-S03 | Test (probe setting) | VSA-S03; WYK-F06 | LAB | Wave A | T-Wil; futures high-volume trial | Confirmation conditions are exits after a fill |
| W6-S04 | Failed test and negative action | VSA-S03, S06, M02 | LAB | Wave A/B veto | Forward events only | Report how many SOS end as negative action |
| W6-S05 | Up-thrust and the low-volume trap | VSA-W01, W02; W5-R02 | LAB | Wave A | UT-Wil drops the close-up condition | Squeeze wicks; Osler |
| W6-S06 | End of a rising market | VSA-W04 | LAB | Wave B; long veto | Three close bands | Excursion above H_t |
| W6-S07 | Buying climax | VSA-W03; WYK-S03; W5-R15 | LAB | Wave B; long veto | Shapes BC-77, BC-143 | No float on perps; squeezes |
| W6-S08 | Selling climax | VSA-S05; WYK-S03; W5-R15 | LAB | Wave B; short veto | Shapes SC-81, SC-165 | Survivorship; forced flow |
| W6-S09 | Shake-out / reverse up-thrust | VSA-S01; W5-R01; WYK-S08 | LAB | Wave B | High-volume branches only | Context contradiction in the book |
| W6-S10 | Two-bar top reversal | VSA-W07 | LAB | Wave B | TR-Wil | Plain engulfing twin |
| W6-S11 | Two-bar bottom reversal, professional support | VSA-S08; VSA-S04 two-bar | LAB | Wave B/C | Five named forms | Liquidation bounces |
| W6-S12 | Stopping and absorption volume | VSA-S04 one-bar | LAB | Wave C | Context sign test | Short covering after cascades |
| W6-S13 | Bag holding | VSA-S07 | LAB | Wave B (low priority) | Three close settings | Rare; text only |
| W6-S14 | Effort versus result | VSA-W06, W09 (T058); W5-R06 | AP | T058 | Williams settings in one experiment | Sign depends on market |
| W6-S15 | Low-volume down-bar family | none | LAB | Phase 10 feature; management variant | Tighten-only | Ambiguous sign (p.98) |
| W6-S16 | Low-volume retest of a high-volume zone | VSA-S06; W5-R03 | LAB | Wave B | Forward-safe zone tags | Zone-tag leakage |
| W6-S17 | Pushing up through supply | VSA-S09; W5-R04 | LAB | Wave B/C | Wait for the test; T162 baseline | Breakout edges fade after costs |
| W6-S18 | Multi-bar no progress; mushroom top | VSA-Z01; W5-R05/R06 | LAB | Wave C | Context only | Shape seen after the top |
| W6-S19 | Channel-line approach | VSA-L01 | LAB | Tier 3 | After W6-F05 passes | Pivot leakage |
| W6-K01 | Long-entry checklist gate | none | LAB | VSA-family long plans | Leave-one-out | Overlaps the background gate |
| W6-K02 | Short-entry checklist gate | none | LAB | VSA-family short plans | Leave-one-out; S1 fix | Down-closing up-thrusts |
| W6-K03 | Supply-present and demand-present flags | none (W09 DIST_WARN overlap) | ADOPT | Phase 10 shadow flag | Active only after the T007-style test | May cut trends (p.109) |
| W6-K04 | Campaign regime state machine | VSA-Z01; WYK-S12 | LAB | Wave C/D | Against a plain trend filter | Labels never revised |
| W6-K05 | Multi-timeframe agreement grade | VSA-G01 | LAB | Downward-only size input | Grade 1 against all | May be plain trend following |
| W6-X01 | Stops under the reaction low, off round numbers | VSA-K01; WYK-G04/X01; T023 | AP | Phase 4/5 | Offset clears the cluster | Never loosen |
| W6-X02 | Entries, no chasing, time stop, exits | VSA-M01; LP labels | AP | Phase 5 trigger engine; Phase 12 | Variants inside each parent ledger | No assumed asymmetry |
| W6-X03 | Trap-risk context | VSA-N01; T008 | AP | Phase 4 follow-on m_event | Reduce-only | Gate on measured liquidity, not the clock |
| W6-X04 | Data-quality gate | VSA-D01; WYK-G03 | AP | Phase 3/10 | NO_TRADE for touched rules | SURVIVORSHIP_RISK until delisted history |
| W6-X05 | Adds as plan steps, scale-outs, no averaging down | VSA-K01; T162c | AP | Phase 4; Phase 15 variants | Within Risk Engine limits | Nothing weakens a user limit |

---

## 6. The exact rule set for the Strategy Lab

**How to read this section.**
- BATCH-2 section 6 is the canonical VSA rule set: primitives VSA-P0, gates, the confirmation protocol M01, the weakness rules W01-W09, the strength rules S01-S10, levels, risk, protocol LP and costs CM-1.
- This section does not repeat those rules. For each signal it gives:
  1. the canonical home;
  2. the exact **Williams setting** ("-Wil"), written in BATCH-2's P0 notation, as a pre-registered, counted trial in that rule's T164 ledger;
  3. where Williams differs from Holmes;
  4. confirmation, invalidation and the test.
- Rules with no earlier twin are written out in full (6.4).
- Defaults come first, with search ranges in brackets, for example `10 [5-30]`. Every number is ours unless a page is cited. The book discloses none of TradeGuider's thresholds.

### 6.0 Canonical homes

| W6 rule (formaliser's draft id) | Canonical home | What Williams adds |
|---|---|---|
| W6-F01, F02, F03 (VSA-F01..F03) | VSA-P0 (W5-P04 is the same primitive) | VeryWide class; net change Chg; wick fractions; LV2 on adjusted volume as a variant |
| W6-F04 (VSA-F04) | VSA-G01; P0 helpers AdvUp, FNG | BigAdvUp/Dn for "a bull/bear market behind"; FNG variant N_f = 100; trend_alert |
| W6-F05 (VSA-F05) | VSA-G03; W5-R16; WYK-F07 | The traditional channel (two confirmed lows plus the intervening high) as a third construction |
| W6-F06 (VSA-F06) | none | Trend clusters (parked, KO) |
| W6-F07 (VSA-F07) | VSA-L01/L02; W5-R17; T083 | Forward-safe DEMAND/SUPPLY zone tags; zone strength |
| W6-F08 (VSA-F08) | VSA-G02 and M02 | 10-bar near-background variant; DistributionScore and AccumulationScore |
| W6-F09 (VSA-F09) | P0 extras (TB, ΔOI); VSA-X04; T011, T058, T068 | Cross-contract volume check; FORCED_UNKNOWN label |
| W6-F10 (VSA-F10) | none | Bullish and bearish volume, PLR, healthy-trend band |
| W6-F11 (VSA-F11) | none | Support and weakness runs |
| W6-F12 (VSA-F12) | VSA-X02; T007, T032 | Down-swing resistance DR as a counted variant |
| W6-S01 No Demand | VSA-W05 | `nd_close` settings; spread as a grade |
| W6-S02 No Supply | VSA-S02 | NS-Wil: middle or high close, Williams contexts |
| W6-S03 Test | VSA-S03; WYK-F06 | T-Wil probe (close high); futures high-volume trial |
| W6-S04 Failed test, negative action | VSA-S03 failed branch; VSA-S06; VSA-M02 | Fixed N_na; forward events |
| W6-S05 Up-thrust | VSA-W01 (W02); W5-R02 | UT-Wil without the close-up condition; trap form |
| W6-S06 End of a rising market | VSA-W04 | ERM-Wil: close on the high scored, not a middle close |
| W6-S07 Buying climax | VSA-W03; WYK-S03; W5-R15 | Shapes BC-77 and BC-143 |
| W6-S08 Selling climax | VSA-S05; WYK-S03; W5-R15 | Shapes SC-81 and SC-165; short veto |
| W6-S09 Shake-out, reverse up-thrust | VSA-S01; W5-R01; WYK-S08 | High-volume branches only; SO-167, SO-96 |
| W6-S10 Two-bar top reversal | VSA-W07 | TR-Wil: volume on bar A; low-volume bar B cancels |
| W6-S11 Two-bar bottom forms | VSA-S08; VSA-S04 two-bar form | SUP-94, SV-97, SV-168, FDM-147, TL-68 |
| W6-S12 Stopping and absorption volume | VSA-S04 one-bar form | SV-Wil; ABS-91; context sign test |
| W6-S13 Bag holding | VSA-S07 | BH-112 (close low) and BH-142 (any close); mild BH-43 |
| W6-S14 Effort versus result | VSA-W06, W09 (T058); W5-R06; WYK-F02/F03 | EffortUp-Wil, FAIL_up, HV-then-stall, PROFIT_TAKING |
| W6-S15 Low-volume down bars | none | Falling pressure family; short-stop tightening |
| W6-S16 Low-volume retest of a zone | VSA-S06; W5-R03 | RT-Wil with forward-safe zones |
| W6-S17 Pushing through supply | VSA-S09; W5-R04 | PT-Wil: frozen range tops; LOWVOL_BREAK |
| W6-S18 No-progress clusters, mushroom | VSA-Z01; W5-R05/R06 | Volume condition on the roll-over |
| W6-S19 Channel-line approach | VSA-L01 | Punch-through, approach-and-fail, role reversal |
| W6-K01, K02 Checklists | none | VSA-family entry gates |
| W6-K03 Supply/demand present | none (overlaps W09 DIST_WARN) | The five signs as a shadow-first flag |
| W6-K04 Campaign state | VSA-Z01; WYK-S12 | transfer_seen; slow-absorption path; extremes-only flips |
| W6-K05 Timeframe agreement | VSA-G01 grade | — |
| W6-X01..X05 | VSA-K01, M01, N01, D01; T008, T023, T162c | Section 6.6 |

### 6.1 Primitives and the event-time rule

**P0 additions (ADOPT with VSA-P0; one implementation, labelled DATA)**
- **VeryWide spread class:** rS ≥ 1.6 [1.4-1.9]. It sits between P0's Wide (≥ 1.3) and UltraWide (≥ 2.0) and matches Williams' "VWide" status class (pp.97-98, 144-178).
- **Net change:** Chg_t = |C_t − C_{t−1}| / ATR_{t−1}, classed like rS. A feature only (the vendor's "Chg").
- **Wick fractions** (feature): uw = (H − max(C_{t−1}, C_t))/S and lw = (min(C_{t−1}, C_t) − L)/S on perpetuals, where O ≈ C_{t−1}. Real opens are used only on TradFi perpetuals after a session break.
- **BigAdvUp_t:** (C_t − min L over t−100..t)/ATR_t ≥ 10 [6-20], meaning a substantial bull market behind the bar (pp.77, 143). BigAdvDn mirrors it. P0's AdvUp (6 ATR over 50 bars) remains the plain substantial rise (pp.75, 115, 149).
- **FNG:** P0's N_f = 500 stays canonical. Williams' "nothing higher on your chart to the left" (p.75) is a variant N_f = 100 [50-250], counted as a trial. FNG is FALSE when fewer than N_f valid bars exist; the formaliser's "use the whole history" is dropped, because every new listing would make trivial new highs.
- **LV2s:** LV2 computed on seasonally adjusted volume V_t/f_t, a counted variant. Canonical LV2 compares raw adjacent bars; across a session open, the 00:00 UTC boundary or a funding time their seasonal levels differ, which LV2s corrects.
- **RES_t:** the residual of ln S_t on ln V_t from a rolling OLS over bars t−120..t−1. The skeptic's measure for the joint "high volume, narrow spread" cell (W04/W6-S06, S07/W6-S13), run as a counted twin of P0's rank difference ER_t, with base rates reported per hour-of-week slot.
- **support_run, weakness_run, trend_alert:** W6-F11 (6.4).
- The P0 checks still apply before anything is shown to the brains: base rates, seasonal flattening, quote/base/trade-count robustness and leakage.

**Event time and fills (VSA-M01, with the skeptic's precision)**
1. Every event is stored as (event, signal_bar, confirm_bar). It is visible only once confirm_bar ≤ t.
   - Two-bar and next-bar forms are stamped at the later bar.
   - Window rules (W6-S18, negative action) are stamped at the window's last bar.
   - Absorption reinterpretations and countermands are new forward events. Earlier ledger rows are never edited.
2. **Fill against confirmation,** pre-registered per rule:
   - **Variant A:** the stop order rests from the close of t, and its fill is the confirmation. Any condition that needs the close or volume of a later bar becomes an **exit** rule (exit at the next open if it fails). It is never an entry filter.
   - **Variant B:** wait for the confirming close, then place the stop order.
   - Keeping a fill only if a later close confirms it is one bar of look-ahead and is forbidden in backtests.
3. **Live path.** A stop "entry" is a local trigger-engine level crossing, sent as a price-capped marketable IOC (T012). Resting exchange-side entries stay PAPER/SIM until Phase 5 supports `/fapi/v1/algoOrder`.
   - Backtests fill at the worse of the trigger and the next 1m open, with 100-500 ms of injected latency.
   - The trigger engine refuses a fill more than 2·ATR beyond the trigger level (no chasing; W6-X02).

### 6.2 Williams settings of the canonical weakness rules (shorts)

**W6-S01 No Demand into VSA-W05** (LAB, Wave A; pp.19, 31-33, 47, 66, 88-89, 111, 114, 153)
- **Bar:** W05 unchanged: an Up bar, rS ≤ 0.7, LV2.
- **Williams settings,** each a counted trial:
  - `nd_close`: any (W05 default); **mid_low, CL ≤ 0.6** (the vendor definition, p.153); high, CL ≥ 0.67 (Holmes' high-quality grade);
  - **spread as a grade:** rS ≤ 0.7 only adds +1. Williams' footnote only prefers a narrow spread (p.19), while his basic form and vendor definition require it (pp.32, 153);
  - **range to the left:** +1 if H_t lies inside a frozen prior range (W5-P03) or AtRes, because a low-volume rally into an old range is "a very strong indication of lower prices" (p.31).
- **Contexts** map onto W05's:
  - after signs of weakness (pp.111, 114) = ND_TOP or ND_DOWN with SOW_bg;
  - a low-volume rally in a bear market (p.89) = ND_DOWN;
  - an uptrend = ND_UP, a feature only for both authors.
- **Confirmation:** C_{t+1} < C_t (W05; Williams also requires confirmation before shorting, p.33). It is applied under the 6.1 fill rule.
- **Invalidation:** within 5 bars, a Down bar with LV2 and rS ≤ 0.7 (No Supply) or an S03 test (p.32). This agrees with W05.
- **Sequence:** at least 2 confirmed No Demand bars within 10 bars after a confirmed pivot high feed the W6-S18 mushroom flag (p.33).
- **Test:** W05's comparisons plus the three `nd_close` settings, the spread-as-grade ablation, the price-only twin and an hour-of-week split.

**W6-S05 Up-thrust into VSA-W01** (LAB, Wave A; pp.19, 46, 66, 77-80, 84, 88, 108-109, 111, 115, 127, 151, 178)
- **UT-Wil bar t:**
  - **push**, one of:
    - H_t > max(H over t−10..t−1) [5-30];
    - H_t ≥ the upper channel line (G03);
    - H_t within 0.5·ATR above a frozen range top or an AtRes level, where stops sit (pp.79, 151);
  - **spread:** rS ≥ 1.3, a wide spread up within the bar (pp.78, 111);
  - **close:** CL ≤ 0.25, on or very near the low (p.78). A weak grade allows 0.25 < CL ≤ 0.5, "at best in the middle" (p.79);
  - **no close-to-close condition.** Williams' own showcase, Chart 33 (p.80, re-checked), is a Down bar. W01's C_t ≥ C_{t−1} is a Holmes-only restriction; UT-Wil drops it.
- **Volume grade:**
  - SUPPLY: rV ≥ 1.3, UltraHigh best (pp.78, 111; Chart 33);
  - BASIC: 0.8 < rV < 1.3 (the p.151 example);
  - NO_DEMAND: rV ≤ 0.8 (p.78).
- **Context:**
  - AdvUp, or SOW_bg, or DistributionScore ≥ 1 (p.178);
  - and NOT (MT_TF1 = +1 with an SOS within 10 bars): up-thrusts are rare in strong markets (p.79).
  - Best grade: a distribution area within the last 30 bars (p.151) and channel p ≥ 0.75.
- **Confirmation:** C_{t+1} < C_t, strong if rS_{t+1} ≥ 1.3 (p.151).
  - Variant A sells at L_t − δ from the close of t, the book's advice to short on the turn (p.80). Variant B waits for the t+1 close.
- **Stop:** H_t + 0.1·ATR, under the VSA-K01 anchor rules. **Invalidation:** a close above H_t.
- **Trap form** (p.111, second type; vendor label p.127):
  - after AdvDn, the same geometry with rV ≤ 0.8 emits BREAKOUT_TRAP;
  - BREAKOUT_TRAP is a shadow-first veto on long breakout plans for 5 bars [3-10];
  - a short is allowed only with SOW_bg.
- **Test:**
  - W01's tests, plus UT-Wil against W01;
  - **the close-up condition on and off** (the Chart 33 question);
  - each volume grade separately;
  - the price-only twin: wide new-high bars closing in the bottom third, with no volume rule;
  - the BREAKOUT_TRAP veto against a random veto of the same rate.

**W6-S06 End of a rising market into VSA-W04** (LAB, Wave B; pp.22, 28, 33, 75-77, 110-111, 115, 149)
- **ERM-Wil bar:**
  - an Up bar with rS ≤ 0.7;
  - rV ≥ 1.8 [1.3-2.5]: high volume on p.75, very high on pp.111 and 149;
  - FNG_up (500; variant 100) and AdvUp;
  - **no close condition, with CL ≥ 0.67 scored +1.** A close on the high is "an even weaker signal" (p.77) and the ideal (p.149). This is the opposite of Holmes' middle close.
- **CL bands,** three trials: Holmes 0.35-0.65; Williams ≥ 0.67; any.
- **Each element is essential** (p.76): ablate the narrow spread, the volume and the new ground one at a time.
- **Mid-trend form** (no FNG; p.149 note): weight 0.5, a feature only, no trigger.
- **Confirmation,** two pre-registered forms:
  - Williams: neither of the next 2 bars closes above H_t and at least one closes down (p.149: price should fall at once);
  - Holmes: a Gotcha bar (W08) within 25 bars.
- **Effect:** a long-veto and stop-tighten candidate through W6-K03 (shadow-first). Short entries come only through W05 or W01 after confirmation.
- **Invalidation:** W04's, plus a close above H_t with rS ≥ 1.3 and rV < 2.5 not followed by an SOW within 5 bars.
- Record the excursion above H_t before any fall.

**W6-S07 Buying climax into VSA-W03** (LAB, Wave B; pp.22, 77, 82-85, 88, 111, 117, 143, 145)
- **Shapes,** each a named trial:
  - **BC-77** (p.77): Up; rS ≥ 1.6; CL ≤ 0.5 ("well off the highs"); UltraHigh; BigAdvUp; FNG_up scored.
  - **BC-143** (p.143): Up; rS ≥ 1.6; C_t > max(C over t−3..t−1); UltraHigh (p.143 insists the volume be extremely high); BigAdvUp; any CL. An all-time high gets the top grade.
  - **BC-22** (p.22: narrow spreads, close middle or high) is routed to W04/ERM-Wil and not counted again.
  - **The weekly multi-bar form** (p.83: several ultra-volume up weeks with narrow spreads and little progress) is a W6-S18 distribution cluster.
- **Every Williams form requires very high volume** (pp.22, 77, 143). He gives no support to BATCH-7's no-volume climax form x.
- **Confirmation:**
  - Holmes: a close below L_t within 25 bars;
  - Williams: a later W05 or W01 (p.85). W03 already enters only through those.
- **Effects at detection:** a long-veto candidate and W6-K04 DIST_WATCH, both shadow-first.
- **Invalidation:** W03's, plus a valid S03 above L_t within 10 bars followed by a close above H_t (absorption).
- **Test:**
  - W03's shapes A and A′ (= BC-143) against BC-77;
  - the opportunity cost of the long veto in trends (the book says bull markets run longer than you think, p.109);
  - crash replay of 2021-05-19;
  - a Tier 2 split by liquidation share.

**W6-S10 Two-bar top reversal into VSA-W07** (LAB, Wave B; pp.26, 77, 109, 144-145)
- **TR-Wil** (the fifth sign of supply, p.77):
  - bar A: Up with rV_A ≥ 1.3 (high, not ultra);
  - bar B: Down with rS_B ≥ 1.3 and **C_B < L_A (required)**, and rV_B ≥ 0.8;
  - if rV_B ≤ 0.8 the event is downgraded to neutral: a low-volume second bar may mean the selling has stopped (p.145);
  - CL_B ≤ 0.33 is scored, not required; Williams gives no close rule.
- **Location:** AtRes, FNG_up or channel p ≥ 0.75. Holmes' 20-bar wipe-out is scored.
- **Event** at B's close. SOW weight 2 in the ledger; W6-K03 supply_present.
- **Entries:** W07's re-test, or a W05 within 15 bars.
- **Test:** TR-Wil against W07. The ablation with rV_A ≤ 1.0 is the price-only twin: a bearish engulfing bar closing below the prior low.

### 6.3 Williams settings of the canonical strength rules (longs)

**W6-S02 No Supply into VSA-S02** (LAB, Wave A; pp.19, 30, 37, 40, 42, 66-67, 89, 156)
- **NS-Wil bar:**
  - a Down bar with LV2;
  - rV ≤ 0.8 is not required;
  - **CL ≥ 0.4** (middle or high, the p.19 footnote; Holmes accepts a close on the low);
  - rS ≤ 0.7 scored +1, not required.
- **Context** replaces Holmes' three-timeframe checklist in this setting. One of:
  - (a) MT_TF1 = +1 with SOS_bg;
  - (b) within 20 bars after a W6-S17 breakout, with L_t ≥ range top − 0.5·ATR (pp.30, 37);
  - (c) channel p ≤ 0.25 in an up-channel (pp.66-67);
  - in all cases DistributionScore = 0 (W6-F08).
- **Confirmation:** Holmes' next Up bar with V_{t+1} > V_t and rV_{t+1} < 2.5 (Williams agrees on a slight rise in volume, p.89). Under variant A this is an exit condition.
- **Overlap:** an NS-Wil bar with CL ≥ 0.67 and L_t below the prior 5-bar low is a Williams test (T-Wil) and is counted there, not twice.
- **Test:** the S02 ablation ladder plus NS-Wil; a high-volume variant (p.158) as its own trial.

**W6-S03 Test into VSA-S03** (LAB, Wave A; pp.34-35, 39, 42-43, 47, 89, 91, 109-110, 112-113, 158-159)
- **T-Wil probe test** (BATCH-7's variant b′; `test_close` = high):
  - **probe**, one of:
    - L_t < min(L over t−5..t−1) [3-20];
    - L_t inside a DEMAND zone (W6-S16, visible from its tag time);
    - L_t within 0.25·ATR of a broken resistance line (W6-S19; only once W6-F05 has passed its placebo test);
  - **close:** CL_t ≥ 0.67, on or near the high (pp.35, 110, 158), with lw ≥ 0.5 scored;
  - **volume:** LV2 and rV ≤ 0.8 (strict ≤ 0.6);
  - the close-to-close direction and the spread are free.
- **Background:** SOS_bg or MT_TF1 = +1, because a test means strength only with strength behind it (p.34). Also DistributionScore = 0: the same test after distribution means little (p.110).
- **Confirmation:** price trades above H_t within E = 2 bars ("immediately... or during the next day or so", p.35). Under variant A the buy stop at H_t + δ rests 2 bars and its fill is the confirmation.
- **Bear-regime rule** (p.89): in MARKDOWN (VSA-Z01 or W6-K04), the confirming bar must have rV above rV_t. Under variant A this is an exit condition after the fill.
- **Futures exception** (p.158), its own trial: allow 1.3 ≤ rV_t < 2.5 when MT = +1 on TF1 and TF2 and V_t is below the volume of the climactic bar whose zone is being tested.
- **Invalidation:**
  - no fill within 2 bars, which is negative action (W6-S04b);
  - a close below L_t;
  - a later test-shaped bar in the same zone on higher volume (hidden supply, p.150).
- **Test:** S03's settings plus T-Wil; the low-volume and futures high-volume trials; background gate on and off.

**W6-S04 Failed test and negative action into VSA-S03, S06 and M02** (LAB; pp.34-35, 77, 89, 95, 110, 150, 152, 155, 158)
- **(a) Failed test** (p.77, sign 2):
  - **Bar:** a T-Wil or S03 geometry with rV ≥ 1.3, or with V_t at or above the last successful test in the same zone (p.95). It emits supply_present at the close of t.
  - **Effect:** VSA-family longs in that zone are blocked until a later test with V below both this bar and the last good test (p.95). A re-test is expected (the W shape, p.34), which hands over to VSA-S06.
  - The futures exception of W6-S03 applies.
- **(b) Negative action** (p.152):
  - **Bar:** any armed SOS plan (S02, S03, S06, S08, S09, W6-S11, W6-S12, W6-S16) with no close above its signal-bar high within N_na = 3 bars [2-5]. N_na is fixed before testing.
  - **Effect:** cancel the plan, and write a SOW event of weight 1 stamped at bar t + N_na.
    - In MARKDOWN, the following Up bars are evaluated as W05 ND_DOWN (p.110).
    - In MARKUP, wait for a second test on lower volume (p.155).
- **Test:**
  - (a) as a veto, with the counterfactual P&L of blocked plans, with and without the futures exception;
  - (b) responding against non-responding SOS events.
  - Report the share of armed SOS plans that end as negative action. If most do, the SOS itself has no edge (skeptic).

**W6-S08 Selling climax into VSA-S05** (LAB, Wave B; pp.22, 70, 74, 81, 87, 96, 110, 112, 114, 165)
- **Shapes,** each a named trial:
  - **SC-81** (p.81): Down; rS ≥ 2.0; UltraHigh; CL ≥ 0.5 (variant ≥ 0.67, "usually closing on or near the highs"); BigAdvDn.
  - **SC-165** (p.165): Down; rS ≥ 1.6; rV ≥ 1.8; BigAdvDn; then C_{t+1} > C_t, so the event is stamped at t+1.
  - **SC-22** (p.22: narrow, close middle or low) is routed to W6-S13 bag holding.
- **A bear market behind** (BigAdvDn) separates it from a shake-out (p.96).
- **Decision time:** the close of t+1 for both shapes, so the bot never acts inside the panic bar.
- **Short veto:** no new VSA-family shorts for K_sc = 20 bars [10-50] after confirmation; shorting here is called extremely dangerous (p.114). Shadow-first, T007 pattern.
- **Longs:** S05's triggers. Williams' aggressive form (p.112) is S05 trigger (3): the first Down bar with LV2 and rV ≤ 0.8 after the climax, a buy stop above it, and the stop below the climax low.
- **A slow transfer** without any climax (p.74) needs no climax (W6A-019); VSA-Z01 and W6-K04 handle it.
- **Labels:** results after capitulation carry SURVIVORSHIP_RISK until delisted history is loaded (coins that capitulated and died are missing), and FORCED_UNKNOWN until forceOrder data exist.
- **Test:** S05's tests; P(a new low within 20 bars); the crash days 2020-03-12, 2021-05-19 and 2025-10-10, where no variant may buy before the final low.

**W6-S09 Shake-out and reverse up-thrust into VSA-S01** (LAB, Wave B; pp.34, 71, 73, 81, 95-96, 103, 110, 167)
- **Volume:** high only. Williams supports S01's SO_HIGH and SO_UHV branches (pp.81, 167; Chart 40). His low-volume probe is a test (W6-S03), not a shake-out.
- **Shapes,** each a named trial:
  - **SO-167** (pp.81, 167): L_t below the 10-bar low or below range support (recent or new lows, p.81); rS ≥ 1.3; CL ≥ 0.67; rV ≥ 1.3.
  - **SO-96** (p.96): rS ≥ 1.3, rV ≥ 1.3, any CL; then C_{t+1} > C_t and L_{t+1} ≥ L_t, so the event is stamped at t+1.
  - **SO-110** (gap down, then a gap up next bar): TradFi perpetuals only.
- **Context:**
  - no distribution behind: DistributionScore = 0 and no W03/W04 within 100 bars (p.95);
  - NOT BigAdvDn. With a bear market behind, the same bar is a selling climax (p.96).
  - Williams contradicts himself here. p.95 introduces his Chart 40 shake-out as often seen at the end of a bear move, while pp.96 and 167 place it after a bull move or in a bullish market. The canonical context follows pp.96 and 167; the "end of a bear move" reading belongs to S05.
- **Entries:** S01's conservative default. Williams' follow-ups are variants:
  - (i) within 20 bars, a later Down bar with LV2, rV ≤ 0.8 and CL ≥ 0.67 (p.81);
  - (ii) a reaction into the shake-out bar's range on rV ≤ 1.0, with V below every earlier re-test (p.95). This is W6-S16.
- **Stop:** L_t − 0.1·ATR. A VSA-K01 stop variant puts range-based long stops beyond the likely shake-out zone, or waits for the shake-out and its test (pp.71, 73).

**W6-S11 Two-bar bottom forms and professional support into VSA-S08 and the VSA-S04 two-bar form** (LAB, Wave B/C; pp.42, 68, 94, 97, 146-147, 166, 168, 170)
- **Williams forms,** each a named trial (A = t−1, B = t):
  - **SUP-94** professional support (p.94): MT_TF1 = −1; A Down with CL_A ≥ 0.4 and 1.8 ≤ rV_A ≤ cap, where cap = 4 [3-6] ("not excessive"); B Up.
  - **SV-97** (p.97): A Down with rV_A ≥ 1.8 and CL_A ≤ 0.33; B with C_B ≥ C_A (level or up).
  - **SV-168** (p.168): A Down with rS_A ≥ 1.3 and rV_A ≥ 1.3; B Up with CL_B ≥ 0.67.
  - **FDM-147** (p.147): up to 3 consecutive Down bars with rS ≥ 1.3 and rV ≥ 1.3 (especially closing low), then an Up bar.
  - **TL-68** (p.68): A comes within 0.25·ATR of the lower channel line (G03) with rV ≥ 1.3; B Up.
- **Comparison with Holmes:** all of these are weaker than Holmes' strict bottom reversal (C_B > H_A), which stays the S08 default.
- **Bear regime** (BigAdvDn, or MT = −1 on TF1 and TF2): a flag only, meaning deceleration or a possible range. No long: a bear market needs a whole accumulation phase to stop (p.146), and Holmes agrees.
- **Effects:**
  - SOS weight 1 (2 if UltraHigh);
  - a short-veto candidate for 10 bars (p.114), shadow-first;
  - a DEMAND zone record (W6-F07, forward-safe).
- **Entries:**
  - default: a later S02, S03 or W6-S16 within 20 bars whose low is at or above L_A;
  - variant: Holmes' aggressive buy stop above H_B.

**W6-S12 Stopping and absorption volume into the VSA-S04 one-bar form** (LAB, Wave C; pp.42, 90-91, 94, 97, 110, 112, 114, 168)
- **SV-Wil:**
  - a Down bar with rV ≥ 1.8. Variant ≥ 1.3, because Williams' own Chart 42 is labelled only High volume;
  - CL ≥ 0.6 ("usually closing on the highs", pp.97, 110);
  - any spread (Chart 42 is a narrow gap-down bar).
- **ABS-91 absorption grade:** rS ≥ 1.3, UltraHigh and CL ≥ 0.67 with MT_TF1 = −1. It typically ends a downtrend, followed by a sideways drift and a test (p.91).
- **The key test.** Williams reads stopping volume as strength in any down-move or reaction (pp.97, 114). Holmes calls it bullish only in an uptrend and not a buy in a downtrend. So: does the sign differ across S04's SV_UP, SV_DOWN and SV_RANGE?
- **Effects in every context:**
  - expect deceleration or a sideways phase (vendor caption, p.97; p.91);
  - a short-veto candidate for 10 bars (p.114), shadow-first;
  - a DEMAND zone record;
  - longs only through a later low-volume test (p.97), never on the bar itself.
- **Excess-volume cap variant** (p.94): rV ≤ 4 [3-6].
- **Test:** the price-only twin (down bars of the same volume closing in the bottom third); the context split; ABS-91 against SV-Wil; a Tier 2 split by open-interest change (absorption against short covering).

**W6-S13 Bag holding into VSA-S07** (LAB, Wave B, low priority; pp.43, 112, 142)
- **Williams settings:**
  - **BH-112** (checklist): CL ≤ 0.33 ("must close on lows"); rV ≥ 1.8 [1.3-2.5].
  - **BH-142** (glossary): any CL.
  - Both need AdvDn (substantial declines behind, p.142), a Down bar and rS ≤ 0.7.
  - **Mild BH-43** (p.43): 0.8 < rV < 1.8, rS ≤ 0.7, price staying above the projected lower channel line. A weak grade, pooled.
- **Confirmation:** C_{t+1} > C_t (p.142). If the next bar is not up, the event stays a pending SOS that needs another SOS within 10 bars.
- **Entries:** Holmes' default (wait for MT_TF3 to turn +1, then S02 or S03); Williams' immediate entry at the open after the confirming close as variant A.
- **Contradiction:** Holmes' CL ≥ 0.45 and Williams' checklist CL ≤ 0.33 are opposites, so they are three trials. The rule is INSUFFICIENT_DATA below 200 OOS events.

**W6-S16 Low-volume retest of a high-volume zone into VSA-S06** (LAB, Wave B; pp.34, 37, 91-93, 95, 110, 150)
- **Zone Z = [L_z, H_z],** made forward-safe:
  - a Down bar z with rV ≥ 1.8, confirmed as absorbed when C_{z+k} ≥ C_z for k = 1..3 (no lower close in 3 bars, p.93). The zone exists from bar z+3;
  - S05, S01 high-volume, W6-S11 and W6-S12 bars also create zones at their confirm bars;
  - the formaliser's tag ("price rose ≥ 2·ATR within 10 bars") is kept only as a variant, stamped at first passage.
- **Trigger bar t:**
  - after the zone's tag time;
  - L_t ≤ H_z and C_t ≥ L_z;
  - V_t ≤ 0.5·V_z [0.3-0.7];
  - LV2 and CL_t ≥ 0.5.
  - Successive re-tests must show falling volume (p.95). A re-test on higher volume than the previous one cancels.
- **Entry:** buy stop above H_t, live 2 bars. **Stop:** L_z − 0.1·ATR.
- **Bearish mirror:** a SUPPLY zone (from W03, W04/ERM-Wil, W07/TR-Wil or W06) re-tested from below on low volume is W05's location grade.

**W6-S17 Pushing up through supply into VSA-S09 and W5-R04** (LAB, Wave B/C; pp.23, 29-31, 36-37, 41, 64, 70, 72, 162, 174)
- **Resistance R:** a frozen prior range top (W5-P03) or an old SUPPLY zone, built from bars ≤ t−1 and at least 10 bars old.
- **PT-Wil push bar:**
  - C_t > R_top + 0.1·ATR;
  - rS ≥ 1.3 and CL ≥ 0.67;
  - 1.3 ≤ rV < 2.5, healthy effort (pp.29, 37, 162);
  - with rV ≥ 2.5, expect a test first (DELAY).
- **Confirmation** within N_b = 10 bars: a W6-S03 or S02 bar with L ≥ R_top − 0.5·ATR, then a buy stop above it. Williams says any later test or low-volume down bar is a strong buy (p.37); Holmes allows 10 bars (p.117).
- **Failure:** a W05 bar and a close back below R_top − 0.25·ATR within N_b. SOW weight 1.
- **LOWVOL_BREAK:** a close above R_top with rV ≤ 0.8 or rS ≤ 0.7. Williams calls low-volume rallies false (pp.31, 41). It is tested both ways, as in BATCH-7, and is only a shadow veto.
- **Gap-through form** (p.174): TradFi perpetuals only.
- **Baselines:** T162 Donchian breakout with identical stops; the same breakout without the volume condition.

**W6-S14 Effort versus result into VSA-W06/W09 (T058)** (ALREADY PLANNED; pp.38-39, 64, 66, 88, 108-109, 111, 144-145, 148, 154, 171)

Williams' settings are added to the single T058 experiment, which also covers W5-R06 and WYK-F02/F03.
- **EffortUp-Wil** (pp.39, 144): Up; rS ≥ 1.3; CL ≥ 0.67; 1.3 ≤ rV < 2.5 (not excessive). At rV ≥ 2.5 it is a W03/W04 candidate instead.
- **FAIL_up** at t+1 (p.39): C_{t+1} ≤ C_t, or (Up_{t+1} with rS_{t+1} ≤ 0.7 and CL_{t+1} ≤ 0.5).
- **HV-then-stall** (pp.38, 109; p.111 sign 5; p.171): Up with rV ≥ 1.3, then C_{t+1} ≤ C_t or H_{t+1} ≤ H_t. FNG_up raises the weight (p.38).
- **PROFIT_TAKING** (p.148): a Down bar with rS ≥ 1.6, rV ≥ 1.3 and CL ≤ 0.33 while MT_TF1 = +1. Expect a range; no short unless W05 or W01 follow.
- **Absorption reinterpretation** (pp.111, 154): if a valid test holds above L_t within N_abs = 10 bars (fixed in advance; Holmes p.117 uses the same window), the SOW becomes absorption (the S09 branch). Stored as a new forward event.
- **Mirror:** an effort down with no lower close next bar gives demand_present.
- **Timing and sign:** every event is stamped at t+1. The sign is estimated per liquidity tier, never assumed.

### 6.4 Rules with no earlier twin

**W6-F11 Support runs and reaction-low structure** (ADOPT, measurement only; pp.52-53, 96, 112, 114, 160)
- **support_run_t:** the number of consecutive closed bars with L_i > L_{i−1}. **weakness_run_t:** the number with L_i < L_{i−1}.
- **early_uptrend:** the last confirmed reaction low (a P0 pivot, usable k bars later) is above the previous one. **early_downtrend** mirrors it.
- **trend_alert:** the first lower confirmed pivot high while MT_TF1 = +1, or the first higher confirmed pivot low while MT_TF1 = −1 (pp.52-53).
- **Use:** DATA features and a confirmer slot, never a trigger. Its value as a confirmer is tested inside S02, S03 and S06 against a plain momentum confirmer with the same firing rate. If it adds only what momentum adds, momentum gets the credit.

**W6-F10 Bullish and bearish volume, path of least resistance, healthy-trend band** (LAB, low priority; pp.19, 29, 31, 39-43, 66, 93-94, 153, 161)
- **PLR_t** = (Σ rV over Up bars − Σ rV over Down bars)/K over the last K = 10 bars [5-30].
- **Swing participation:** the slope of rV on bar index across the with-trend bars of the current swing (since the last confirmed pivot). A falling slope means participation is fading (pp.40-43).
- **Healthy band** for a continuation plan in direction d (pp.29, 31, 39, 153):
  - median rV of the last 5 with-trend bars in [0.8, 1.8);
  - no with-trend bar with rV ≥ 2.5, since excess volume is a climax or absorption candidate and never a confirmation;
  - median rV of the counter-trend bars ≤ 1.0.
- **FALSE_RALLY:** the last 3 Up bars all have rV ≤ 0.8, with a frozen range (W5-P03) at the same level to the left (p.31).
- **Use:** a filter on trend-continuation pullback entries only, never a trigger. Williams says these definitions help little on their own (p.19).
- **Test:**
  - continuation entries with and without the band;
  - PLR against the sign of the next K-bar return, compared with a matched control;
  - both signs allowed: low-activity returns continue in equities (Conrad et al. 1994), the opposite of what the book implies.

**W6-S15 Low-volume down-bar family** (LAB, a feature and a management variant; pp.31, 41, 98, 156, 163)
- **Family:** a Down bar with rV ≤ 0.8 and LV2.
- **Sub-types:**
  - **(a) falling pressure** (p.98): rS ≥ 1.3 and CL ≤ 0.33. A feature: "unlikely to fall much further". If instead CL ≥ 0.67 and L lies inside an old support zone, it is a T-Wil test candidate, counted in W6-S03.
  - **(b) low-volume mark-down** (p.41): rS ≥ 1.3, 0.33 < CL < 0.67, and no SOW_bg. A bullish-lean feature.
  - **(c) reduction in selling pressure** (p.163): any family bar.
- **Output:** SPF_t, the count of family bars in the last 5.
- **Short-management variant:** if SPF ≥ 2 during an open short, tighten the stop to the last confirmed pivot high + 0.1·ATR. Tighten only; the exchange-side stop stays.
- **Caution** (p.98): if MT_TF1 turned −1 within the last 20 bars, low down-bar volume can be the start of a bear market. No long without SOS_bg.
- **Mirror:** an Up bar with rS ≥ 1.3 and rV ≤ 0.8 gives TRAP_UP: never chase that bar; W05 context.
- **Test:**
  - forward returns per sub-type against matched down bars of average volume;
  - open shorts with and without the tightening (net P&L, MAE);
  - an hour-of-week split, since quiet-hour artefacts are likely.

**W6-K01 Long-entry checklist gate** (LAB; VSA-family long plans only; pp.22, 83, 108-110, 112-113, 175)

Evaluated at the decision close of every VSA-family long plan. It is never applied to non-VSA plans, because L1 would block validated breakout entries such as T162.

| Item | Condition (code) | Page |
|---|---|---|
| L1 trigger | One of S02/NS-Wil, S03/T-Wil, S06/W6-S16, a W6-S09 follow-up, or a W6-S17 confirmation, AND the decision bar is a Down or test bar (buy reactions on low volume; do not chase) | 112 |
| L2 background | SOS_bg within N_bg, or a W6-S13 bag-holding event | 112 |
| L3 trend | MT_TF1 = +1 (each reaction low above the last), or W6-K04 ACCUMULATION with a first higher low; HTF not −1 | 112 |
| L4 support | support_run ≥ 2 within the last 3 bars, or early_uptrend | 112 |
| L5 weakness above | An unresolved SOW (W6-S04a, W01, W04, W03, W07, W06) within N_bg whose zone lies within 3·ATR above entry requires a confirmed S03 at entry and a size factor of 0.5 (reduce-only) | 112 |
| L6 range middle | Channel p in 0.25-0.75 requires a strong background (recency-weighted SOS_bg ≥ 2) | 113, 175 |
| L7 overbought | Veto if C > the upper channel line | 113 |
| L8 selling climax under way | S05 within 3 bars: only entries on a Down bar with LV2 and rV ≤ 0.8 | 112 |
| L10 stop | VSA-K01 stop price set, and Risk Engine size computed, before any order | 112 |
| L11 parent | BTC not in supply_present and BTC MT_TF1 ≠ −1; for alts RS_t ≥ 0 (VSA-X02) | 113 |
| L12 related contracts | No contradicting SOW on the same base's other contracts in the last 3 bars (Tier 2) | 113 |
| L13 no distribution | DistributionScore = 0 | 110 |

- **Not code items.** The awareness items (facts not hunches, assume you are wrong, ignore news, no impulse trades, specialise; pp.112-113) are already the conditional-plan design. The TradeGuider items (green indicators, trend diamonds, bar colours) are replaced by L2 and L3. The book's ninth item, a narrow-spread high-volume down bar, is counted inside L2.
- **Test:**
  - no gate, the full gate, and leave-one-out versions under LP;
  - keep an item only if removing it lowers the OOS net-expectancy lower confidence bound;
  - report how many trades each item removes.
  - L2, L6 and L13 overlap the G02 background gate, so the same evidence must not be counted twice.

**W6-K02 Short-entry checklist gate** (LAB; VSA-family short plans only; pp.83, 108, 111, 114-115)

| Item | Condition (code) | Page |
|---|---|---|
| S1 trigger | W05 (No Demand), W01/UT-Wil, or W6-S14 HV-then-stall. The signal bar must be an **intrabar mark-up, H_t > H_{t−1}**. Closing up is not required, so a down-closing up-thrust such as Chart 33 qualifies (skeptic fix). Never start a short on a plain down bar (p.114) | 108, 114 |
| S2 background weakness | SOW_bg, plus one of: lower confirmed tops, MT_TF1 = −1, or a high-rV Up bar with no progress | 108 |
| S3 early downtrend | The last correction low is below the previous one | 114 |
| S4 no support | weakness_run ≥ 2 | 114 |
| V1 oversold (hard) | Veto if C < the lower channel line | 114 |
| V2 uptrend (hard) | Veto if MT = +1 on TF1 and TF2. A Lab variant allows a factor of 0.25 | 114 |
| V3 test behind (hard) | Veto if a confirmed S03 lies within N_bg | 114 |
| V4 stopping volume (hard) | Veto if an S04, W6-S11 or W6-S12 event lies within 10 bars | 114 |
| V5 selling climax (hard) | Veto if an S05 lies within K_sc = 20 bars | 114 |
| V6 answered strength (hard) | Veto if a filled S02 or S03 lies within 10 bars | 114 |
| Supporting items | Low-volume Up bars after an SOS (W6-S04b); W04/ERM-Wil after a big rise, stronger in new ground; W01 today, stronger in a downtrend | 114-115 |

- **Already covered.** The item on never holding a position you cannot monitor (p.115) is the existing exchange-side stop, data-health and monitoring rules. The item on how much you are prepared to lose is the VSA-K01 stop fixed before entry.
- **Chasing.** The check against a fill more than 2·ATR beyond the trigger runs in the trigger engine before an order is sent; it is not a resting-order feature.
- **Test:** as K01. The short-on-up-bars item is tested directly against down-bar breakdown shorts of equal frequency. The gate is family-scoped, because T162 breakdown shorts decide on down closes.

**W6-K03 Supply-present and demand-present flags** (ADOPT, shadow-first; pp.34, 39, 77, 114)
- **supply_present** (for longs) is set by any of Williams' five signs of supply (p.77), plus two other weakness flags:

  | Source | Rule |
  |---|---|
  | Sign 1 | W03/W6-S07 buying climax |
  | Sign 2 | W6-S04a failed test |
  | Sign 3 | W04/W6-S06 |
  | Sign 4 | W01/W6-S05 up-thrust |
  | Sign 5 | W07/W6-S10 |
  | Also | W6-S14 HV-then-stall or FAIL_up; DistributionScore ≥ 2 |

  It overlaps BATCH-2's W09 DIST_WARN; both are logged.
- **demand_present** (for shorts) is set by S05, W6-S11, W6-S12, W6-S13, S01 and a confirmed S03 (the p.114 list), plus the W6-S15 count.
- **Phase 10:** compute and log both flags and the plans they would have blocked. Show them to the brains as HEURISTIC, UNVALIDATED.
- **Activation** follows TRIAGE T007:
  - the veto on new VSA-family plans of the opposite side becomes active only after the blocked trades are shown to do worse than a random veto of the same rate, out of sample and in PAPER;
  - it never blocks a reduce or a close;
  - stop changes are tighten-only and never replace the fixed exchange-side stop.
- **Clearing:** a later confirmed S03 or S02 on lower volume than the flagging bar, or K_clear = 20 bars [10-50] with no new SOW.
- **Lab variants** (they change P&L, so they are tested, not adopted):
  - tighten to the last confirmed reaction low;
  - exit 50% or exit fully after two signs within 10 bars, or after one strong sign (W03, or W07 with UltraHigh volume);
  - after supply, cap a new long's target at 1R and add a 10-bar time stop (pp.34, 39).
- **Warning:** measure the opportunity cost in strong trends. The book itself says bull markets run longer than you think (p.109).

**W6-F06 Trend clusters** (KNOWLEDGE ONLY, parked; pp.51, 53, 59-62, 130, 177)
- **Definition kept** for one possible test:
  - project every line through two confirmed same-type pivots (both confirmed k bars before t; age ≤ 500 bars) to bar t;
  - Gaussian density over price with bandwidth 0.25·ATR;
  - a cluster has at least 3 lines within 0.5·ATR and lies within 2·ATR of price.
- **Allowed test:** only after W6-F05 beats its placebo, one pre-registered test against lines shifted in time: do closes avoid cluster bands? Nothing else.
- **Why parked:** the only evidence is vendor praise on four screenshots (p.59). Plans must never treat clusters as support or resistance before that test. Compute cost on the router is also a concern: restrict to 4h and 1d and a shortlist.

### 6.5 Gates, levels and regime (merged into BATCH-2)

**W6-F04 Trend state, move size and new ground into VSA-G01** (LAB; pp.52-53, 75-77, 112, 114-115, 143, 149)
- **One trend definition.** BATCH-2's MT and ST (EMA based) stay canonical, as G01 extends MI TfState; there is no second trend_state.
- **Williams' swing definition** (each reaction low above the last, pp.112, 114) is a counted robustness variant: up if the last two confirmed pivot lows and the last two confirmed pivot highs both rise.
- **Measurements added to the P0 helpers:** BigAdvUp/Dn, the FNG variant N_f = 100, and trend_alert (W6-F11).

**W6-F05 Pivots, channels and zones into VSA-G03** (LAB, Tier 3 feature screen; pp.50-57, 87, 113-114, 129, 172-173, 176)
- **Williams' traditional channel** is a third construction beside G03's anchored and regression channels.
  - **Up-channel:** the lower line passes through the two most recent rising confirmed pivot lows; the parallel passes through the highest high between them.
  - **Down-channel:** mirrors it.
- **No look-ahead.** A channel exists only from the confirmation bar of its second pivot. It is rebuilt only when a new pivot is confirmed. A break is a close beyond the defining line by ≥ 0.25·ATR. Broken lines are kept 50 bars for W6-S19.
- **Position and zones:** channel_pos p; zones p < 0, 0-0.25, 0.25-0.75, 0.75-1 and > 1, which match G03's quadrants and Williams' quarters (p.56).
- **Before the brains see it:** the leakage test with the pivot delay, and the placebo test (channels from random pivot pairs of equal spacing; does price return into the channel more often than with the placebo?). Report the rebuild rate.
- **Never cited:** the claim that this overbought measure is "far more reliable" (p.56).
- **Measure, do not assume:** the share of time each symbol trends, in place of the unsourced "30%" (p.51).

**W6-F07 High-volume zones, old ranges, volume-at-price into the T083 level ledger** (LAB; pp.23, 29, 36-37, 58, 70, 72, 107, 164)
- **Sources:**
  - old ranges are W5-P03 frozen ranges;
  - volume-at-price nodes are MI-F02 (APPROXIMATE from klines);
  - high-volume bar zones are tagged DEMAND or SUPPLY by forward-safe rules (W6-S16).
- **Leakage fix.** The formaliser's outcome tag ("followed by a ≥ 2·ATR move within 10 bars") is stamped at first passage or at the end of its window, never at the bar. It is also compared with untagged rV ≥ 1.8 zones, because outcome-tagged zones are "zones that worked" by selection.
- **Zone strength** = duration × touches × volume share (p.164). The weights are counted variants.
- **Use:** S01's location grade, W6-S16, W6-S17 and stop anchors. Past traded volume is not current resting liquidity (T083).

**W6-F08 Background ledger into VSA-G02 and M02** (LAB; pp.19, 33-34, 66, 93, 95-96, 98, 109-110, 134)
- **Background flags:** G02's SOW_bg and SOS_bg (N_bg = 50, τ = 25) stay canonical. Williams' "near background" of 10 bars (vendor, p.134) is a variant in the grid N_bg ∈ {10, 30, 50, 100}.
- **Scores,** computed over the last 30 bars [20-60], counting only bars with p ≥ 0.5 or within 2·ATR of the 30-bar high for the distribution score:
  - **DistributionScore** = count(W01) + count(W6-S14 supply) + count(Up bars with rS ≤ 0.7 and rV ≥ 1.3) + the W6-S18 mushroom flag (pp.88, 110);
  - **AccumulationScore** = count(S04 or W6-S12) + count(S01 or W6-S09) + count(W6-S13) + count(W6-S11) + count(confirmed S03) + the W6-S18 accumulation flag.
- **Event time.** Events count from their confirm bar. Countermands (M02) halve the remaining weight through a new forward event; history is never edited.
- **Test:** gated against ungated signals for every rule, with the counterfactual P&L of every vetoed signal. If vetoed signals do no worse than kept ones, the gate is dropped (BATCH-2 G02).

**W6-S18 No-progress clusters and the mushroom top into VSA-Z01 and W5-R05/R06** (LAB, Wave C; pp.20, 33, 81, 83-84, 88, 110)
- **Distribution cluster** over W_m = 3 bars [2-6]; T1 symbols use up to 6, because liquid markets need several bars to turn (p.81):
  - Σ rV ≥ 1.6·W_m [1.4-2.5];
  - at least ceil(2W_m/3) Up bars;
  - net progress (C_t − C_{t−W_m})/ATR ≤ 0.5;
  - AdvUp or p ≥ 0.75 (p.84, points d and g).
- **Accumulation cluster:** the mirror after AdvDn (p.84, point c).
- **Mushroom flag** (pp.33, 88): Z01's roll-over plus Williams' volume condition, a counted variant:
  - a lower confirmed pivot high within 20 bars of a pivot high;
  - lows flat within 0.5·ATR;
  - mean rV of the last 10 Up bars below that of the 10 before.
- **Event time:** the window's last bar. **Effect:** it feeds the W6-F08 scores and is never a trigger.

**W6-S19 Channel-line approach into VSA-L01** (LAB, Tier 3, only after W6-F05 passes; pp.51, 53, 55, 57, 63-68)

L01's BREAK, HOLD and ABSORB classes stand. Williams adds three sub-rules, each its own trial:
- **Punch-through** (p.65): a close beyond the line by ≥ 0.25·ATR with rS ≥ 1.3 and rV ≥ 1.3, then C_{t+1} ≥ C_t. BREAK_CONFIRMED is stamped at t+1. A later low-volume pull-back is the long trigger.
- **Approach-and-fail** (p.66): an Up bar with rS ≥ 1.3 and rV ≥ 1.3 whose high reaches the line while its close stays below it, then C_{t+1} < C_t. An SOW "effort failed at the line" is stamped at t+1.
- **Role reversal** (pp.55, 57, 64, 67): after a confirmed break, a pull-back within 0.5·ATR of the broken line on rV ≤ 0.8 gives an entry in the break's direction (S02/S03 above old resistance; W05 below broken support). Williams' own explanation is admittedly unproven (p.55).

**W6-K04 Campaign state machine into VSA-Z01 and WYK-S12** (LAB, Wave C/D; pp.20-21, 27, 70-74, 87, 101, 109, 113, 142-143, 157, 161, 175, 179)
- **States:** Z01's ACCUM, MARKUP, DISTRIB, MARKDOWN and RANGE, plus two watch states, ACCUM_WATCH and DIST_WATCH, entered on climax-class events.
- **Williams' transitions,** each a counted variant:
  - **transfer_seen:**
    - set after an S05 when a confirmed S03 or W6-S16 shows volume below the climax bar's and price holds above the climax low for 10 bars;
    - or after a slow absorption range of at least 40 bars with AccumulationScore ≥ 2 (p.74). A climax is never required (W6A-019).
  - **extremes-only flips** (p.109): MARKUP → DIST_WATCH only on climax-class events (W03, W04 with FNG, W07 with UltraHigh volume) or on DistributionScore ≥ 2.
  - **unprepared base** (pp.73-74): a rally from lows without transfer_seen that shows a W05 or a W6-S14 FAIL_up vetoes VSA-family longs. A volume-spike rally from a base with no climax, test or shake-out gets a LOW_QUALITY label.
  - **RANGE:** no transition for 100 bars and a flat channel. Only edge setups are allowed (S01, W01, S03 at the box edge); the middle is ignored (pp.113, 175).
- **Soft target inputs:** range duration and volume transferred, the cause-and-effect idea (pp.27, 74, 143, 157). The P&F count stays VSA-X03 / WYK-X03; this book gives no method.
- **Test:**
  - label each bar with its state and report the flip rate;
  - forward 50-200 bar returns per state, against a plain trend filter;
  - the vetoes against random vetoes of equal rate;
  - state labels are never revised after the fact.

**W6-K05 Timeframe agreement into the VSA-G01 grade** (LAB; pp.44, 53, 113)
- BATCH-2's G1, G2 and G3 grade on stacks S15, S1h and S4h.
- Williams supports reading two or more timeframes together (pp.44, 53) but gives no grading rule.
- Size multipliers are downward-only: g1 1.0, g2 0.5, g3 0 (paper only). Any value other than 0 or 1 waits for M§72 calibration.
- A VSA edge seen only at grade 1 may be plain trend following, so it is checked against the T162 baseline.

### 6.6 Risk, execution and data (ALREADY PLANNED)

**W6-X01 Stops into VSA-K01** (pp.25, 30, 46, 78-79, 107, 112, 118)
- **Anchor:** K01's stop anchors stand. Williams' stop under the last reaction low, where price dipped and then continued (pp.107, 112), is K01's long fallback anchor, a confirmed pivot low − b.
- **Correction to the round-number nudge.** Williams says to avoid even numbers (p.112), and K01 nudges the stop 0.1·ATR further away. The skeptic's point: stop orders cluster **just beyond** round numbers (Osler 2003), so a small nudge can land the stop inside the crowd's cluster, the opposite of the intent.
  - Lab variants: (a) no offset; (b) K01's nudge; (c) clear the measured cluster depth from our own aggTrade and forceOrder recordings (Tier 2).
  - Report the share of stop-outs followed by a recovery past entry within 5 bars, the stop-hunt signature.
- **Never loosen** a stop. The fixed exchange-side STOP_MARKET always stays (M§24, T006).

**W6-X02 Entries, no chasing, time stop, exits into VSA-M01 and the LP labels** (pp.40-41, 72-73, 106, 108, 112, 114, 175)
- **Entries:** 6.1. Variant A or B, a price-capped IOC on a level crossing, and the 2·ATR no-chase check.
- **No chasing after bursts:** no market entry after a 1-2 bar burst of ≥ 3·ATR without a plan trigger. Moves between levels happen in one or two bars and then rest (p.41).
- **Exits and time stops** are counted variants inside each parent rule's ledger:
  - a time stop T = 12 bars [6-48] if MFE < 0.5R;
  - exits by trailing confirmed pivots, by an opposite confirmed signal, at a fixed 2R, or at a range-height objective.
  - No fixed price targets by default: targets bias judgement (pp.106, 175).
- **Asymmetry is measured, not assumed.** Williams says markets fall faster (pp.40, 72), but crypto volatility rises more after positive shocks (Baur & Dimpfl 2018). Long and short parameters are fitted separately.

**W6-X03 Trap risk into VSA-N01 and T008 `m_event`** (pp.15, 23, 28-29, 39, 47-48, 76, 86, 88, 102-104, 106, 112-113, 161)
- **Additions to the T008 event study:**
  - a ±5 min window around funding timestamps;
  - Saturday-Sunday UTC as a slot;
  - a "burst into new highs" flag: from 1m sub-bars, the first 10% of the bar's time holds at least 70% of its range, into FNG_up with no range to the left. This is the crypto version of Williams' weak gap-ups on good news (pp.28-29).
- **Reduce-only:** one extra confirming bar or a 0.5 size factor.
- **News never sets direction** (pp.86, 103, 113). Bad-news context may only raise the grade label of S01, S04 or S05, and good-news euphoria that of W03 or W04, for the event study.
- **Late-Friday reversals** (p.104): REJECT as a rule. An optional Tier 3 event study (moves into the CME weekly close against the Monday open) may run, and becomes no rule unless it is significant OOS after costs.

**W6-X04 Data gate into VSA-D01** (pp.27, 48, 103)
- **Additions:**
  - flagged bars (gaps, duplicates, partial bars after a reconnect, maintenance or settlement windows) are left out of the rV/rS baselines and the seasonal factor;
  - any rule whose window touches a flagged bar returns NO_TRADE for that signal;
  - the last closed bar is re-fetched and compared before each decision. This is the analogue of late-reported trades corrupting two bars (p.48).
- **Open interest is never used as volume** (p.27).
- **Volume-glitch check:** the check against the aggTrade sum needs the D19 tape; until then use D01's glitch rule and the REST cross-check.

**W6-X05 Adds, scale-outs and no averaging down into VSA-K01** (pp.21, 40, 105, 109, 113, 152)
- **Adds:** K01's bounded adds to winners. Only after the parent rule passes LAB_to_PAPER; only at ≥ 1R profit on a new confirmed S02, S03 or W6-S16; with the combined stop risk within the original budget; and re-approved by the Risk Engine.
- **Scale-out:** 50% at a SUPPLY zone or on K03 supply_present is a Lab variant.
- **Never:** add to a loser (M§26; RK-54/55), or raise size after a winning streak unless the T081 step-up rule allows it (p.109).

**W6-F09 Volume decomposition and related contracts into P0 extras, VSA-X04, T011, T058 and T068** (Tier 2; pp.16-18, 27, 30, 43, 45, 47-48, 113, 158)
- **Per bar:**
  - ΔOI over the bar (our own 5m openInterestHist recording; REST history is about 30 days);
  - long and short liquidation notional (forceOrder, a size-biased lower bound, T011);
  - taker-buy share TB;
  - premium and funding.
- **Reading a high-rV bar:** ΔOI > 0 means new positions; ΔOI < 0 with large liquidations means forced closing; ΔOI < 0 without liquidations means voluntary closing.
- **Related contracts:** compare rV for the same base on the USDⓈ-M perpetual, the COIN-M perpetual and the nearest quarterly (Binance spot read-only once T126's adapter exists). A spike on a single thin contract gets weight 0.5.
- **Missing data:** fields are null (never imputed) when stale. Until recorded, climax, shake-out and stopping-volume events carry FORCED_UNKNOWN.

**W6-F12 Strength against the parent into VSA-X02, T007 and T032** (pp.20, 70-73, 108, 113, 116-118, 151-152, 156, 169, 179)
- **Parent:** BTCUSDT (BTCUSD for COIN-M) or a top-20 composite.
- **Counted variants added to X02:**
  - DR_t, the sum of beta-adjusted residuals over the bars where the parent fell, within 50 bars (resisting the index's falls, pp.108, 116-117);
  - an accumulation-campaign score inside a frozen range: DR > 0, quiet up bars, and a high-volume up bar knocked back (pp.70-73);
  - change of character: the parent makes new highs while the symbol does not and RS < 0, so tighten longs (p.118).
- **Entries** are timed on the parent's own S02 or S03 (p.117).
- **Controls:** beta and size, since DR > 0 is close to a low-beta tilt.
- **Survivorship:** results carry SURVIVORSHIP_RISK until delisted history is loaded (Ammann et al. 2022: about 62% a year bias for equal-weighted crypto portfolios).

### 6.7 Settling the terms the earlier batches left open

**BATCH-2 asked this batch to settle five terms** (its 10.2):

| Term | What Williams says (pages) | Effect on the canonical rule |
|---|---|---|
| Stopping volume | One bar: a down bar on very high volume closing on the highs. If it closes on the lows, a level or up next bar shows buying too (p.97; p.110 sign 3). Two bars: a wide high-volume down bar, then an up bar closing high (p.168). Professional support adds "not excessive volume" (p.94). His own example (Chart 42) is a narrow gap-down bar labelled only High volume. He reads it as strength in any down-move (pp.97, 114) | S04 one-bar form: CL ≥ 0.6 with any spread (rV floor 1.8; 1.3 as a variant). The two-bar forms are W6-S11 settings of S04 and S08. **Not settled:** Williams and Holmes disagree on context, so the Lab tests whether the sign differs across SV_UP, SV_DOWN and SV_RANGE |
| Test close | On or near the high, after a mark-down inside the bar, on low volume (pp.35, 110, 158-159) | `test_close = high` is Williams' definition (T-Wil). Holmes' close-on-the-low "test in a rising market" (his p.112) is his own; both stay `test_close` settings |
| Gotcha bar volume | No "Gotcha" term. His fifth sign of supply (p.77) puts the high volume on the up bar and requires a wide down bar closing below its low. He adds that a low-volume second down bar may mean selling has stopped (p.145) | Supports W08's volume floor (rV ≥ 0.8) on the confirming down bar; the exact floor stays a parameter |
| Hidden up-thrust | Not named. His showcase up-thrust (Chart 33, p.80) is a down bar closing on its low on ultra-high volume, and an up-thrust may close "at best in the middle" (p.79) | **W01's C_t ≥ C_{t−1} condition is Holmes-only.** UT-Wil drops it (requiring only H_t > H_{t−1}), and K02's short-on-up-bars item uses H_t > H_{t−1}. W02's hidden up-thrust (C_t between the prior two closes) stays a Holmes/Manby variant |
| Spring | No "spring". "Springboard" is used for a low-volume mark-down test that runs stops (p.34). His nearest events, the shake-out and reverse up-thrust, come on high volume (pp.81, 95-96, 167) | Williams supports S01's high-volume branches and the test (S03), not a low-volume spring. Low-volume springs remain a Weis/Villahermosa variant (W5-R01, WYK-S08) |

**BATCH-7 asked for five author differences** (its 10, line 1431), with Williams' page citations for its 6.2 table:
- **Climax without volume.** Williams never describes one; every climax form needs very or extremely high volume (pp.22, 77, 143). BATCH-7's form x has no Williams support.
- **Secondary-test undercut.** Williams is silent. His re-tests go back into the earlier high-volume area (pp.93, 95) or re-test the same price area in a W shape (p.34), with no undercut rule. BATCH-7's u_st setting rests on Holmes and Villahermosa.
- **Low-volume breakout.** Williams is against it. Low-volume up-moves are a false picture (p.31). Pushing through needs wide spreads and more volume (pp.29, 37, 63-65). He sides with Holmes; LOWVOL_BREAK stays tested both ways.
- **Shake-out volume.** High (pp.81, 167; Chart 40).
- **Fixed against ATR wave reversal.** Not addressed; Williams works bar by bar.
- **Page citations** for BATCH-7's table:
  - preliminary stop: stopping volume p.97 and professional support p.94;
  - climax: pp.22, 77, 81, 143, 165;
  - test: pp.34-35, 110, 158-159;
  - up-thrust: pp.78-80, 111, 151;
  - shake-out: pp.81, 95-96, 110, 167;
  - SOS bar (effort to rise): pp.39, 144;
  - effort and result: pp.38-39, 144-145, 154.

**Where Williams differs from Holmes** (all kept as named settings, none chosen by authority):

| Signal | Williams | Holmes (BATCH-2) |
|---|---|---|
| No Demand | No close rule (p.19) or middle/low (p.153); narrow is "especially" | Any close, high scored (his p.80); shorts only in weak contexts, within 5 or 25 bars of a serious SOW (his pp.81-82) |
| No Supply | Middle or high close (p.19) | Close on the low accepted (his p.99); price above the climactic bar's high; next bar up on more but not ultra volume (his p.98) |
| Test | Probe closing on or near the high (pp.35, 110) | Narrow down bar that may close on its low, body inside the prior bar, uptrend on 3 TFs (his p.112) |
| Buying climax | Three forms (pp.22, 77, 143) | Wide, middle close, 500-bar new ground, break of the climax low within about 25 bars (his pp.74-76) |
| End of a rising market | A close on the high is weaker still (p.77) | Middle close, ultra volume, then a Gotcha bar (his pp.91-92) |
| Up-thrust | High volume (pp.78, 111) but low allowed; may close down (Chart 33) | Any volume; up or level close; graded by context (his pp.70-75) |
| Stopping volume | Strength in any down-move (pp.97, 110, 114) | Bullish only in an uptrend; neutral in a range; no long in a downtrend (his pp.101-105) |
| Bag holding | Checklist: close on the lows (p.112); glossary: any (p.142); immediate entry | Middle or high close; wait for a trend change (his p.100) |
| Shake-out | Three forms, high volume (pp.96, 110, 167) | Any volume branch; close high or middle; back above the shake-out high before a test or No Supply entry (his pp.93-99) |
| Background window | Near background about 10 bars (vendor, p.134) | 50 bars or more (his pp.73, 98) |
| Two-bar top | High volume on the up bar (p.77) | Ultra volume on either bar; the 20-bar wipe-out (his pp.85-87) |
| Absorption test | Any later test (p.37) | A test within 10 bars (his p.117) |
| Entry | Act on the turn; less explicit | Stop orders beyond the signal bar; grades by timeframe alignment (his pp.66-67, 81, 98, 109) |

### 6.8 Protocol, costs and Lab order

**Protocol.** BATCH-2's LP and BATCH-7's CM-1 apply unchanged, including:
- the price-only twin, the shuffled-volume placebo, the T162 baseline and matched random entries;
- walk-forward 12m/3m, CPCV, PBO and a deflated Sharpe over the T164 ledger;
- at least 200 OOS trades per rule, tier and timeframe, otherwise INSUFFICIENT_DATA;
- crash replays of 2020-03-12, 2021-05-19 and 2025-10-10;
- PAPER.

Batch-6 additions:
1. **The base-rate control is mandatory.** LV2 holds on about one bar in three by chance, because V_t is the smallest of three roughly exchangeable values. Every LV2 rule (W05, S02, S03, W6-S15, W6-S16) must beat its price-only twin; otherwise volume gets credit for what the price shape does. Report the LV2 firing rate per hour-of-week slot.
2. **Dependence.** VSA events across hundreds of perpetuals are strongly cross-correlated through BTC beta and overlap in time. Use a date-block bootstrap or clustering by timestamp, and report the effective N beside the raw event count.
3. **Trials.** Every Williams setting is one trial in its parent rule's T164 ledger; W6-S14 settings go in T058. Pre-register at most about 10 variants per signal. Shared primitives with BATCH-7's T163 (test, climax, effort and result) count in both ledgers, or in one merged ledger after the cross-batch merge.
4. **Labels.** Every result carries SURVIVORSHIP_RISK until delisted history is loaded (Q6), and climax-type results carry FORCED_UNKNOWN until forceOrder and OI are recorded (Q7).
5. **Fill against confirmation:** 6.1. **Event time:** BATCH-2's M01 CI case covers every W6 two-bar, next-bar and window rule.
6. **Timeframes:** 1h and 4h first, 1d next, 15m secondary, 5m execution timing only. Daily bars are cut at 00:00 UTC, with the day boundary shifted by 8 and 16 h as a robustness check.
7. **Full denominator.** Report every raw signal, every negative-action cancellation and every countermand, with its counterfactual outcome.

**Lab order** (inside BATCH-2's waves; all Tier 1, klines only, no download):
- **Wave A:**
  - S02 with NS-Wil;
  - S03 with T-Wil and the futures trial;
  - W05 with the `nd_close` settings;
  - W01 with UT-Wil (the close-up condition on and off);
  - the W6-S14 settings inside T058.
- **Wave B:**
  - W04 with ERM-Wil;
  - W03 with BC-77 and BC-143;
  - S05 with SC-81 and SC-165;
  - S01 with SO-167 and SO-96;
  - W07 with TR-Wil;
  - S06 with RT-Wil;
  - S07 with the BH settings;
  - S08 and S04 with the W6-S11 forms;
  - W6-S17 together with S09, W5-R04 and T162.
- **Wave C:** the S04/W6-S12 context-sign test; W6-S18; the W6-F08 gates; W6-K04; the W6-S15 features; W6-F10.
- **Wave D:** W6-K01 and K02 leave-one-out, once their triggers exist; the W6-K05 grade.
- **Tier 3:** the W6-F05 placebo test; then W6-S19; then, only if both pass, W6-F06.
- **From Phase 10, shadow only:** the W6-K03 flags, BREAKOUT_TRAP, and the S05/S04/W6-S11/W6-S12 short-veto candidates, logged with the trades they would block.
- **Tier 2:** the W6-F09 splits, after the D19 recording.
- **Data source:** REST klines for about 823 symbols on 4 timeframes are taken from the MI bootstrap store (market.db, rebuildable), not fetched again for the Lab.

**Grammar.** This batch adds no new primitive beyond BATCH-2's `vsa_event`, close location, spread ratio, volume class, LV2, `bars_since` and multi-state plans. VeryWide and Chg are P0 classes. A conditional plan may name a W6 setting as a trigger only after its parent rule passes LAB_to_PAPER (brain AMENDMENT 2); until then a plan naming one becomes NO_TRADE.

---

## 7. Features the brains get

Nothing below can open a trade or raise size. Each feature is computed and stored from the start, so tests can use the live recordings. It reaches the brains' prompt only after the test named in the table. Everything in BATCH-2 section 7 still applies; this table lists only what batch 6 adds or changes.

| Feature | Rule | Label in the prompt | Shown to the brains when | Never used for |
|---|---|---|---|---|
| VeryWide spread class; net change Chg; wick fractions; LV2 on adjusted volume | W6-F01..F03 into VSA-P0 | DATA | After the P0 checks (base rates, seasonal flattening, quote/base/count robustness, leakage) | A trigger; "smart money" claims |
| support_run, weakness_run, early_uptrend/downtrend, trend_alert | W6-F11 | DATA | After the leakage test (pivots usable k bars later) | A trigger; size |
| BigAdvUp/Dn, FNG (500 and 100 variants, FALSE on short histories) | W6-F04 into P0 helpers | DATA | With P0 | Calling a top or bottom |
| supply_present and demand_present, with the source sign and bars since | W6-K03 | HEURISTIC, UNVALIDATED | From Phase 10, as a shadow flag with its would-have-blocked log | Blocking or exiting anything before the T007-style test passes |
| Falling-pressure count SPF and its sub-type; TRAP_UP | W6-S15 | HEURISTIC, UNVALIDATED | After the feature test against matched down bars | A trigger |
| PLR, swing participation slope, healthy-band flag, FALSE_RALLY | W6-F10 | DATA (values), HEURISTIC (flags) | After the leakage test | Direction on its own (Williams: little help alone) |
| DistributionScore, AccumulationScore, mushroom flag | W6-F08, W6-S18 | HEURISTIC | After the G02 ablation report | A trigger |
| Campaign state with transfer_seen and LOW_QUALITY base | W6-K04 | HEURISTIC | After the flip-rate report | A trigger; raising size |
| Williams setting tags on VSA events (for example W05 `nd_close=mid_low`, W01 UT-Wil, S04 SV-Wil), plus BREAKOUT_TRAP | W6-S01..S19 | HEURISTIC, marked UNVALIDATED | With BATCH-2's event list, after the event-time CI case | A trigger, until that setting's parent rule passes LAB_to_PAPER |
| Channel position and zone (Williams construction) | W6-F05 | DATA (position), HEURISTIC (zone) | Only after the placebo test passes (Tier 3) | Assuming lines attract or repel price |
| ΔOI sign, liquidation share, cross-contract spike flag, FORCED_UNKNOWN | W6-F09 | DATA | After the D19 recording and data-health checks (Tier 2) | Imputing missing data |
| Trap-risk score (thin hours, funding window, burst into new highs) | W6-X03 into T008 | DATA | With T008 `m_event` | Anything except reducing size or adding a confirmation bar |
| Long and short checklist pass or fail, with the failing items | W6-K01, K02 | HEURISTIC | After the leave-one-out report | Non-VSA plans; raising size |

**Prompt rule (W6P2-48, ADOPT).**
- **Plans, not targets.** Brains state a plan as triggers and invalidations, not as forecast price targets.
- **Cancelling.** A confirmed contrary signal can cancel a plan without having to "disprove" a target.
- **Targets.** They stay soft plan fields.

This only lowers risk; it is a framing, not evidence of edge.

**Discussion order.** Williams' checklists give a useful order for the discussion round, answered from the features above, never from a chart image:
1. background;
2. trend and support;
3. weakness above or strength below;
4. channel position;
5. a test or No Demand bar as the trigger;
6. stop;
7. parent and related contracts.

**The brains' role.** It is as in BATCH-2: they decide whether to take, skip or shrink the next trade of a **named, validated** VSA setup. They never "read" VSA from charts themselves.

---

## 8. What must not be trusted

1. **Certainty and guarantee language:**
   - "certain top" (pp.77, 83);
   - bear and bull moves called guaranteed (pp.83, 87, 152);
   - trading only up-thrusts must pay (p.79);
   - trend clusters praised as astonishing (p.59);
   - trend-based overbought and oversold called far more reliable than other measures (p.56).

   All are hand-picked charts with no statistics.
2. **Vendor and performance claims:**
   - the software's signal accuracy offered as proof that the method has substance (p.121);
   - testimonials (pp.121, 139-140; p.139 is not in the file);
   - 400 indicators and an expert system (p.121);
   - "no configuration... no optimization" (p.122), contradicted on p.123;
   - the top 5% of traders (p.119);
   - 1% a day (p.119), about 12x a year on 252 days or 38x on 365. It conflicts with our rule that profit figures are benchmarks, not targets (M§27);
   - up to 90% of traders lose (p.9, given as hearsay).
3. **"Volume is professional activity and little else"** (pp.18, 47). On perpetuals, volume includes liquidations, market making, arbitrage and retail, and it is one venue's share.
4. **"Climaxes always occur at major trend changes"** (p.22). The book itself shows slow transfers (p.74) and slow mushroom tops (p.88).
5. **Chart-marked signals as timing references.** Next-bar signals are drawn on the first bar (pp.147, 165, 168, 171).
6. **"Wrong place", "negative action", "countermanded" and absorption reinterpretations** used as after-the-fact explanations. They make the method impossible to falsify unless frozen in advance and audited by counterfactual P&L.
7. **"Option volume always indicates professional activity"** (p.43). One 1992 FTSE example, and options are out of scope.
8. **"Good news at tops, bad news at bottoms"** (pp.29, 76, 88) as a rule: anecdotes (the Gulf war, one FT headline) with no event study. News is never a trigger.
9. **Late-Friday reversals** (p.104): no data. Crypto day-of-week trading tests are mostly not significant.
10. **Markets trend about 30% of the time** (p.51), **markets are chaotic and therefore predictable** (p.12), and **no government can control a market or its currency** (p.86): unsourced or overclaimed.
11. **"Markets fall faster than they rise"** (pp.40, 72) as a fixed asymmetry. Measure it per symbol.
12. **Low-volume tests as the only valid tests on futures.** The book itself says high-volume tests can show strength in a future (p.158).
13. **Trend lines and clusters as support or resistance.** The author admits there is no research (pp.50, 55). Clusters rest only on vendor screenshots.
14. **The specialist and market-maker capping story** as a mechanism on Binance's order book. Test it only through its taker-flow proxy.
15. **The TradeGuider signals, numbers, diamonds, rectangles, triangles, "volume thermometer", stop-and-reverse system and scanner:** black boxes. No equivalence may be claimed for our versions.
16. **Anything from this book as a reason to raise size or loosen a limit.** Nothing here may do either.

---

## 9. The card file

- **File:** `.cache/knowledge/cards-batch-6.json`, 58 cards. It was checked with a JSON parser and a word counter: every `summary_en` is in our own words and at most 80 words.
- **Fields:** `id`, `source{document,pages}`, `kind`, `title`, `summary_en`, `use`, `verdict`, `evidence_quality`, `warnings`, and `test_rule` on every STRATEGY-LAB CANDIDATE card.
- **What `evidence_quality` grades:** how well the card's own main claim is supported, as in BATCH-2. No card is evidence of profit on Binance futures.
  - **strong:** a direct reading of the text, arithmetic, or a logical necessity;
  - **moderate:** a sound argument or definition with some outside support;
  - **weak:** assertion, anecdote or hindsight charts.
- **Cards per verdict:** ADOPT 8, ALREADY PLANNED 8, STRATEGY-LAB CANDIDATE 27, KNOWLEDGE ONLY 11, REJECT 4.
- **Rule cards (41):** W6-F01..F12, W6-S01..S19, W6-K01..K05, W6-X01..X05. Each names its canonical BATCH-2 (or BATCH-5/7, TRIAGE) home in its title or warnings. Every item whose "Where it fits" column names a W6 rule is covered by that rule's card.
- **Item cards (17):**

  | Card | Topic | Also covers |
  |---|---|---|
  | W6P2-00 | Evidence audit | — |
  | W6A-070 | Vendor certainty claims | W6P2-52 |
  | W6A-019 | Climaxes always occur | — |
  | W6A-046 | Unsupported general claims | W6A-071, W6A-072 |
  | W6P2-40 | Late-Friday reversals | — |
  | W6A-055 | Volume is not professional activity on perps (ADOPT report split) | W6A-049's rejected options claim |
  | W6P2-53 | Contradictions become counted variants (ADOPT) | — |
  | W6P2-48 | Triggers, not targets (ADOPT) | — |
  | W6A-012 | Path of least resistance | W6P2-06 |
  | W6A-029 | Market-maker narrative | W6A-057, W6A-058 |
  | W6A-034 | Markets fall faster | — |
  | W6A-045 | Trend lines unproven | W6A-037 |
  | W6A-032 | Transfers and cause | W6A-048, W6A-076, W6P2-44 |
  | W6A-060 | Herd turning conditions | — |
  | W6P2-34 | Rotation; tops slower | — |
  | W6P2-43 | Bull markets run longer | — |
  | W6A-073 | Vendor labels | W6P2-50 |

- **Items with no card of their own (10):** every other item names a W6 rule in its "Where it fits" column, or is listed under an item card above. The 10:
  - **Already-planned process items standard in our spec,** covered by the core design or the TRIAGE and spec ids in their row: W6A-059, 061, 062, 063; W6P2-36, 38, 46, 47, 51.
  - **Covered by BATCH-2's VSA-X03 card:** W6A-033 (P&F count).
  - This was checked with a script over the item table and the card file.

---

## 10. Notes, corrections and requests

### 10.1 Corrections made by this writer
- **The id collision** with BATCH-2 is resolved with the W6- prefix and canonical homes (6.0). The formaliser's VSA-S01..S19, K01..K05 and X01..X05 must not be used anywhere.
- **Merge, not a second rule set.** The formaliser's notes and the judge assumed BATCH-2 and BATCH-5 did not exist. Every signal now has one canonical rule, BATCH-2's, with Williams' definitions as named settings in the same T164 ledger. W6-F02's median baseline and 6-week seasonal window are replaced by P0's 30-bar mean and W = 12 weeks; the median is kept as a counted robustness variant.
- **New ground on young contracts** is FALSE, not "the whole history".
- **Outcome-tagged zones** (W6-F07, W6-S16) are stamped at first passage. The default zone tag is now forward-safe: no lower close in the next 3 bars, visible from bar z+3.
- **The fill-against-confirmation rule** (6.1) is applied to every rule whose confirmation needs a later close or volume (W05, S02, S03, W01).
- **The checklists' short-on-up-bars item** uses H_t > H_{t−1}, so Williams' own down-closing up-thrust (Chart 33) is not vetoed by his own checklist.
- **The round-number stop offset** must clear the stop cluster, which sits just beyond the round number, or not be applied (W6-X01).
- **Writer's findings** from the re-checks:
  - the shake-out context contradiction (p.95 against pp.96 and 167);
  - Chart 42's stopping volume is labelled only High volume while the text says very high;
  - Chart 33's up-thrust closes below the previous close;
  - p.139 (testimonials) is missing from the part-2 file.

### 10.2 Merge notes for BATCH-2, BATCH-5 and BATCH-7
- **BATCH-2.** Proposed additions to its rule set, each a named, counted setting under the existing id. The BATCH-2 file itself is not edited.
  - **W01:** the UT-Wil setting (no close-up condition; wide spread; on-the-low close; volume grades; trap form).
  - **W05:** `nd_close` = mid_low; the spread-as-grade ablation.
  - **S01:** Williams supports only the high-volume branches; add the SO-167 and SO-96 shapes.
  - **S03:** T-Wil (probe closing high) and the futures high-volume trial (p.158).
  - **S04:** SV-Wil (CL ≥ 0.6, any spread, rV floor variant 1.3), ABS-91, and the explicit context-sign test.
  - **S07:** the BH-112 and BH-142 close settings.
  - **W03:** shapes BC-77 and BC-143.
  - **W04:** the Williams close band CL ≥ 0.67.
  - **W07:** TR-Wil.
  - **W08:** Williams' p.145 supports the volume floor.
  - **G02:** the N_bg = 10 variant.
  - **G03:** the traditional channel.
  - **P0:** the VeryWide class, Chg, wick fractions, LV2s, RES_t, BigAdvUp/Dn and the N_f = 100 variant.
- **BATCH-7.** The section 6.7 table above supplies the Williams citations for its 6.2 table and settles three of its five differences (climax volume, shake-out volume, low-volume breakout). Williams is silent on the secondary-test undercut and on wave reversal size.
- **BATCH-5.** W5-P04 and VSA-P0 should be one implementation (BATCH-5 asked for this; BATCH-2 did not reference W5 ids). The W6-S17 breakout and W5-R04 share one ledger with T162 as the baseline. W6-S18 adds the bar-level form of W5-R06's effort versus reward. The spring stays W5-R01 territory: Williams has no low-volume spring.
- **Cross-batch merge.** When the merge is done, these batch-6 ids map onto the canonical ids and are never counted as new rules (W6P2-53).

### 10.3 Proposals for other owners (not edited; product docs are read-only here)
- **MARKET_INTELLIGENCE.md owner:**
  - a BREAKOUT_TRAP shadow label (a low-volume or close-on-the-low push above a recent high after a decline) beside `failed_brk`;
  - a forward-safe DEMAND/SUPPLY zone tag in the MI-F02 volume profile;
  - BATCH-5's request (a) to classify `sweep_rev` penetrations by volume class instead of requiring a spike is consistent with Williams' test, which needs low volume.
- **Risk Engine owner:** nothing. Every veto here is shadow-first and reduce-only, and K01/K02 are VSA-family gates, not global rules.

### 10.4 Prerequisites before any rule here can be simulated
- BATCH-2's list (10.3 there):
  - the Phase 12 backtester with worse-of stop-entry fills;
  - the event-time CI case;
  - the M01 precedence variants;
  - tighten-only stop amendments;
  - the grammar primitives (a human-approved release).
- The W6-K03 would-have-blocked log in Phase 10, for the T007-style test.
- Our own recordings of forceOrder, aggTrade and open interest for W6-F09 (the D19 extension; Q7). Q6 approval for any data.binance.vision file, including delisted symbols' history.

### 10.5 Outside sources

Listed by the skeptic and the judge; not re-fetched by this writer:
- Conrad, Hameed & Niden 1994, J. Finance 49(4):1305-1329
- Garfinkel, Hsiao & Hu 2025, Financial Management 54(3):633-672
- Ammann, Burdorf, Liebi & Stöckl 2022 (crypto survivorship and delisting bias)
- Baur & Dimpfl 2018, Economics Letters 173:148-151
- Caporale & Plastun 2019, Finance Research Letters 31
- Bouri et al. 2019, Finance Research Letters
- Clark 1973, Econometrica 41(1)
- Tauchen & Pitts 1983, Econometrica 51(2)
- Karpoff 1987, JFQA 22(1)
- Osler 2003, J. Finance 58(5)
- Pal 2024, arXiv 2403.18839
- Carried over from BATCH-2, 5 and 7 (see their reference lists): Campbell, Grossman & Wang 1993; Gervais, Kaniel & Mingelgrin 2001; Llorente et al. 2002; Bianchi, Babiak & Dickerson 2022; Sullivan, Timmermann & White 1999; Bajgrowicz & Scaillet 2012; Hudson & Urquhart 2021; Osler 2000 and 2005; Urquhart 2017; Cong et al. 2023; Zaremba et al. 2021; Marshall, Young & Rose 2006; Lo, Mamaysky & Wang 2000.

### 10.6 Files
- Only `BATCH-6.md` and `cards-batch-6.json` were written, both under `.cache/knowledge/`.
- The PDF text layer was extracted into the session scratchpad for the re-checks, and three chart pages were viewed as images.
- No product file was edited, no git command changed anything, and nothing was downloaded.
