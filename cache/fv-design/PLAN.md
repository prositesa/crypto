# FULL-VENUE PRODUCTS PLAN (FV): every trading product on Binance, Bybit, OKX and Kraken, built now, traded only when he switches it on

Architect, 2026-10-23 (Riyadh morning). This was a read-only run. This file is the only write. No tracked file, git state, gate
slot, router, account or key was touched. No exchange request was sent by the architect; the facts below come from the five
research reports of this workflow (which made only keyless public GETs) and from the repository.

Inputs:
- the five research reports in `.cache/fv-design/research/`: `binance.md`, `bybit.md`, `okx.md` (with `okx-endpoints.txt`, 395
  endpoint rows), `kraken.md`, `internal-change-map.md`;
- `docs/spec/readme-answers.md` section "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and both clarifications,
  rows "Scope" (:84), "Key model" (:76, :78), "Options and FIX permissions" (:103), and the MV and Kraken rows (:156-:174);
- `docs/spec/RULES-PRECEDENCE.md` "User amendment of the product scope (2026-10-23)" and the exchange-scope amendment above it;
- `.cache/ROADMAP.md`; the plans MV (`.cache/mv-design/PLAN.md`, the house style of this file), KR, P4, P5, SI (SAFE BOX) and their
  amendments;
- the session worktree at head 878bd7ba plus the uncommitted R11 batch-3 files (`git status`).

Evidence tags:
- DOC: an official venue page, cited in the research report named (BN = binance.md, BY = bybit.md, OK = okx.md, KR = kraken.md,
  ICM = internal-change-map.md), with its section;
- LIVE: a keyless public read made by a researcher on 2026-10-23 (counts are one snapshot);
- REPO: path:line in the worktree (`src/...`, `tests/...`) or in `C:/Users/NSDAA/CRYPTO/.cache/<plan>` (cited MV:716, KR:817,
  P4:1306, P5:438, SI:626 ...);
- DERIVED: my reasoning; ESTIMATE: arithmetic on assumptions; UNVERIFIED: not confirmed, with the step that settles it (section 16).

Task ids are FV0..FV32 (FV29 and FV30 run per product group: -FUT, -SPOT, -MRG, -OPT, -OTH). Lead actions are LA-FV1..LA-FV4 and
the router change RC-FV1. The hardening round is HX-FV1..HX-FV7; the verifiers are FV-V-BN, FV-V-BY, FV-V-OK and FV-V-KR, each
writing one row per product group. Questions are Q-FV-1..Q-FV-33. Amendment texts are named "<PLAN> AMENDMENT FV" so they never
collide with the numbered amendments other plans still append (P4 AMENDMENT 9 of Kraken is not yet appended, D6).

Revision: hardening round 1 (2026-10-23) by three independent reviewers (safety, facts, consistency); 41 findings, each verified
against this plan, the research reports, the sibling plans and the repository; the log is at the end of this file ("FV DESIGN
HARDENING LOG (round 1, 2026-10-23)"). Where a finding changed a rule, the rule text below is the revised one.

Regional availability was NOT researched: the user states that all four exchanges are allowed for him in Saudi Arabia
(«مسموح بالسعوديه», readme 2026-10-23, and his message to this workflow «مسموح بالسعوديه مايحتاج ايجينت تبحث عن السعوديه»).
MV U-5 ("Saudi residents' access") is closed by his statement.

=====================================================================================================
## 1. ملخص للمستخدم
=====================================================================================================

1. القرار: نبني المنصات الأربع (Binance وBybit وOKX وKraken) كاملة بكل منتجاتها. البوت يتداول العقود (الفيوتشر) فقط افتراضياً.
   كل منتج ثاني (سبوت، هامش، أوبشن، وغيرها) يُبنى ويبقى مقفلاً، وأنت وحدك تشغّله أو تطفيه لكل منصة من صفحة الصندوق الآمن.
   الذكاء الاصطناعي والعقول والتعلّم لا يقدرون يغيّرون هذا المفتاح أبداً. لو ضاع سجل المفاتيح أو تلف، يُقفل كل منتج للدخول حتى
   تؤكد أنت الجدول من جديد.
2. التوقيت سؤال لك (س-29): قرارك السابق "كل شي يُبنى قبل الإطلاق" يعني أن الإطلاق ينتظر بناء كل المنتجات (وهي مقفلة)،
   بتأخير تقديري أسبوع إلى ثلاثة أسابيع حسب الرصيد (تقدير، مو وعد). الافتراض المقترح: نلتزم بقرارك السابق. البديل: نطلق العقود
   أولاً والباقي بعده. في الحالتين مهمتان صغيرتان فقط قبل المرحلة الخامسة (سد ثغرة في الفحص الثابت، ومفاتيح المنتجات).
3. العقود الجديدة (الآجلة والعكسية في Bybit وOKX وKraken، وعقود USDC في Bybit) تُحسب "فيوتشر": مفتاحها شغّال من البداية،
   لكنها لا تتداول إلا بعد اختبارها الصغير وجولة التدقيق والتحقق الخاصة بها، والصندوق الآمن نفسه يتأكد من ذلك (مو كلام البرنامج)،
   ويجيك بريد قبل أول صفقة.
4. عقود الأسهم والسلع (TradFi)، ومنها عقود الذهب المرمّز XAUT وPAXG في Bybit وعقود X-Perps على الأسهم والسلع في OKX، وعقود ما قبل
   الإدراج في Bybit وOKX وKraken: مقفلة افتراضياً، مثل قرارك السابق "عملات رقمية فقط" (س-30). Binance يبقى كما قررت سابقاً.
5. الأوبشن: شراء فقط (أقصى خسارة = السعر المدفوع + الرسوم)، والفروقات محددة الخسارة بعد اختبارها. البيع المكشوف ممنوع بإعداد
   منفصل حتى لو شغّلت الأوبشن.
6. الهامش: معزول لكل زوج فقط، رافعة 3 كحد أقصى، سقف للاقتراض والفائدة (يشمل الأوامر المعلّقة)، والسداد تلقائي. الهامش المتقاطع
   ممنوع. هامش Binance يبقى غير جاهز حتى نتأكد أن صلاحيته لا تسمح بالتحويل (س-33).
7. السبوت: شراء ثم بيع ما اشتراه البوت فقط. عملاتك الخاصة لا يبيعها ولا يرهنها أبداً: أنت تحدد كم من كل محفظة مشتركة للبوت
   (س-32)، والعقود العكسية في Bybit وOKX ما تشتغل إذا كانت محفظة العملة فيها شي من عملاتك.
8. لا تحويل بين المحافظ ولا سحب. أنت تموّل محفظة كل منتج تشغّله. التحويل بين العملات المستقرة (Convert) بيدك أنت فقط أو بقرار
   من العقول، وما ينقص هامش أي محفظة.
9. Bybit: الأوبشن يحتاج حساباً فرعياً منفصلاً تفتحه أنت (هذا استثناء صريح من قرار "لا هامش متقاطع أبداً" يخص ذلك الحساب الفرعي
   فقط، س-8)، ومفتاحه للأوبشن فقط، وأي دين فيه يوقف الدخول. Kraken: الأوبشن فقط في حساب فرعي للمشتقات تطلبه من دعم Kraken
   (س-31)، لا تفعّل الأوبشن على حسابك الرئيسي أبداً لأنه يدمج هامش العقود. سبوت Kraken يحتاج مفتاحاً ثانياً تصنعه لما تشغّله.
10. بصراحة: بـ 200 دولار وحد 0.5% للصفقة، أغلب الأوبشن أكبر من المسموح، وصفقات السبوت صغيرة، والأسهم بدون وقف خسارة على المنصة
    تُحسب بكامل قيمتها فتبقى صغيرة جداً. والأوبشن يحتاج تاريخاً مسجّلاً قبل ما ينجح في المختبر، والتسجيل يبدأ بعد ما تنتهي جلسة
    المسجّل الحالية على الراوتر، فالأوبشن عملياً بعد أشهر.
11. المطلوب منك فقط لما تشغّل منتجاً: صلاحية المفتاح لذلك المنتج، وتمويل محفظته وتحديد حصة البوت فيها، والموافقات على موقع المنصة.
12. الأسئلة في القسم 14 (33 سؤالاً)، والافتراض المقترح يؤخذ إلا إذا قلت غير ذلك. أهمها س-29 (التوقيت) وس-30 وس-31 وس-8.

=====================================================================================================
## 2. THE DECISION, WHAT IT SUPERSEDES, WHAT STAYS
=====================================================================================================

### 2.1 The decision, quoted (docs/spec/readme-answers.md, section "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken")

His words (Arabic, verbatim from the record):
«نعدل الخطة رسميًا ونضيف مراحل/مهام خاصة بـ OKX وكراكن وBybit وبايننس، كامل الخيارات فيهم، ضيفهم كل هالاربع منصات تكون مضافه بشكل
كامل بكل الخيارات مو بس فيوتشر كل شي، لان البوت يمكن يقرر يلعب اوبشن وكذا».

Recorded meaning (English, from the record): "the plan is formally amended. All four exchanges are added COMPLETELY, with every
trading product each offers (spot, margin, perpetual and dated futures, linear and inverse, options and any other trading
product), not only futures, because the bot may choose options and others."

Clarification the same day (Arabic, verbatim):
«احنا نبيه بالفيوتشر يلعب بس لكن ضيف كل المنصات بس برضو ضيف كل الخيارات، لكن انا اللي احدد من البوابه وش يلعب فيه يعني اطفي كذا
واشغل كذا ... الفكره ضيف كل المنصات الاربع بشكل كامل».

Recorded meaning: "all four exchanges are BUILT completely with every product, but the bot TRADES FUTURES ONLY by default. Every
other product (spot, margin, options, ...) is built and stays OFF; only the user turns a product on or off per exchange in the
portal (a HUMAN switch the AI can never change). The bot trades only what he has switched on, and only after that product's own
checks pass." And: «مسموح بالسعوديه» (all four are allowed for him).

### 2.2 What it supersedes

| Superseded text | Where | Replaced by |
|---|---|---|
| "Trading ONLY on Binance futures: no spot trading and no margin trading ... never traded" | readme row "Scope" (:84) | every product is built; futures ON by default; every other product OFF behind his switch (law FV-L1) |
| "Still out of scope: SPOT trading (he confirmed 'no spot, only futures')" | RULES-PRECEDENCE exchange-scope amendment (:62) | already amended by RULES-PRECEDENCE :64-65; this plan is the design it names |
| MV law 5 "No spot orders, ever ... A static test forbids spot order paths (Binance /api/v3/order, Bybit category=spot writes, OKX tdMode cash)", and MV :222, :544, :1348, :1356 (MV13 "Must NOT create any spot order code"), C21 "No spot ORDER path ever exists" | MV:716 | law FV-L9: a product's write paths exist ONLY in that product's granted module; a write of an OFF product never reaches the wire (core gate AND sbox G1/G3); the static test lists every product path and its one home (FV0) |
| Kraken law 4 "Never api.kraken.com (spot)" and law 7 "Forbidden: spot orders, ever"; KR:196; Q-KR5 "no spot key"; KR-W1 "no PI_, FI_ or FF_" | KR:817, :826, :2539, :2890 | api.kraken.com becomes the second Kraken account slot (SPOT_API), refused while every Kraken spot product is OFF; FF_ admitted as a futures product (C-FV4, FV7) |
| P5 "No withdrawal, transfer, wallet, Spot, Margin or Options code" | P5:438-441, :2131 | the withdrawal, transfer and wallet part stays; Spot, Margin and Options code may exist only in the files of the FV tasks, with exact grants (P5 AMENDMENT FV) |
| SAFE BOX "Refused by name: every /sapi write; every spot path or category"; SG2 "There is no spot path"; mutation "Bybit category spot accepted" | SI:774, :2820, :393, :1830 | exact per-product rows, each refused while its product is OFF; "no path of an OFF product" (SI AMENDMENT FV) |
| SAFE BOX G2: "A withdrawal, transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write on every venue" | SI:2831, SI:654 (a) | per-product permission states from FV5 (core and sbox together): a non-futures trade permission is NEEDED when its product is ON and a WARN when OFF and acknowledged; newly seen and unacknowledged refuses that venue; withdraw, transfer, portfolio margin and the never-built groups stay ON = refuse-all (C-FV2) |
| MV2 Bybit verdict "Spot, Options, Exchange, Earn groups must be empty"; OKX "acctLv must be 2" only | MV:965, :966 | per-product verdict (FV5); Exchange and Earn stay FAIL unless their product is ON (Exchange) or never (Earn) |
| Preflight "API key has no spot, margin or portfolio-margin trading" stances | src/trader/sys/preflight/checks.py:1364-1418, :1695-1720 | stance by his product switch (FV5) |
| MV Q1 / Q-KR1 "crypto only on Bybit, OKX and Kraken" as a permanent refusal | MV:2015; KR:2886 | built as their own product (TRADIFI_PERPETUAL, PREMARKET_PERPETUAL on those venues), switch default OFF (Q-FV-3) |
| P17 C14 "Unsupported Binance options" | P17:392 | supported, OFF by default |
| ROADMAP human step 3 "turn Vanilla Options and FIX OFF" | ROADMAP:28, :503 | the NEW router key starts Reading + Futures (P17/LX unchanged); the options permission is added by him only when he switches an options product ON; his laptop key keeps both as readme :103 says (C-FV5) |
| "futures-only spreads ...; spot, other exchanges and DeFi/MEV stay out of scope"; not adopted: "cross-exchange, spot-futures and triangular arbitrage (Binance futures only)" | RULES-PRECEDENCE :55, :59 | spot is built (OFF); the spot-perp cash-and-carry becomes buildable as a declared TWO_LEG (8.3, FV32) and trades only with SPOT ON; DeFi/MEV and triangular arbitrage stay out |
| readme :163 item 3 "NO SPOT ... only futures" (inside the "build everything now" row) | readme-answers :163 | spot built, OFF by default (FV-L1). The row's main rule "every capability known today is built before GO LIVE" is NOT superseded: Q-FV-29 |
| readme :173 SAFE BOX allow-list "futures only, never spot" | readme-answers :173 | exact per-product allow-list rows, each refused while its product is OFF or unlicensed (SI AMENDMENT FV) |
| readme :174 Kraken "no spot, as for the others"; Q-KR1 "the dated FF_ contracts are never used" | readme-answers :174; KR:2886 | Kraken spot built on the SPOT_API slot (OFF); FF_ admitted as a futures product, ON when ready (C-FV4, FV7, FV8) |
| MV Q7 / readme :158 Q7 "never cross margin" | MV:2022; readme-answers :158 | kept for every futures position on every slot (his MARGIN_MODE ceiling) and for MAIN accounts; ONE stated exception: the account-level cross mode of a Bybit SUB sub-account that holds options only, valid only if he answers Q-FV-8 yes (C-FV3, FV-L8). Cross-scope MARGIN stays refused |
| readme :157 "GO LIVE opens when the program is complete" and :163 "every capability known today is built before GO LIVE" | readme-answers :157, :163 | NOT superseded by this plan: the timing of the non-futures products is his decision Q-FV-29 (default: keep :163 and :157) |

### 2.3 What stays (unchanged by this plan)

- Withdrawals stay HUMAN everywhere; no withdrawal path, flag or verb exists (M§56).
- No DeFi or MEV: Binance Prediction and Alpha, Bybit Alpha trade and Alpha prediction, OKX on-chain products are not built for
  trading (section 5.6).
- ONE Risk Engine over every venue and every product; one bet per coin across venues AND products (MV C8 widened).
- His SAFE BOX ceilings (the ten CeilingKeys) apply to every product; new per-product numbers are his class-H numbers inside
  CeilingView (section 7.9). The guard (GR-1) re-checks every product independently.
- Nothing trades without the brains (readme :151): every risk-increasing order of every product carries a valid authority; his
  manual book and risk-reducing actions are the only exceptions (a convert is either his manual act or carries a brain authority;
  no third exception is created, section 7.6).
- Every phase gate (M§84, M§85), the hardening rounds, the verifiers, GO LIVE (one press), STOP LIVE, HALT, per-venue START/STOP.
- Futures stay ISOLATED (P4:1306, SI G4/G15) on every account slot. No product may put a futures position into a shared cross pool
  (law FV-L6); no slot that runs in cross or portfolio margin may hold a futures position (FV-L8).
- Exchange-side protection for every position that can lose more than its entry cost (readme :43).
- The money-moving rule: the program moves no money between wallets, sub-accounts or venues (MV law 6, KR law 7, SG2). Borrow and
  repay inside an isolated margin pair are a separate, bounded write class, never a transfer (law FV-L7).

### 2.4 What "futures" means for the default

"Futures" = every perpetual and dated futures contract, linear or inverse, crypto-referenced, on every venue: the products
already designed (Binance USD-M crypto perpetuals, USD-M quarterlies, Binance TradFi perpetuals as decided, COIN-M; Bybit USDT
crypto perpetuals; OKX USDT crypto swaps; Kraken PF_ crypto perpetuals) AND the futures kinds this plan adds (Bybit USDT dated, USDC
perpetuals, inverse perpetual and quarterly; OKX inverse swaps, coin-margined and USD-margined dated futures, crypto X-Perps;
Kraken FF_ dated). The new ones are "ON when ready": the switch value is ON from the start, but each listing segment of them
cannot trade until its tasks, its drill, its group's hardening and verifier rows, its licence (sbox's own licensed allow-list rows)
and its key/wallet/account-mode checks pass (law FV-L3), all computed by sbox, and he gets an e-mail before its first trade.
TradFi and pre-market perpetuals on Bybit, OKX and Kraken stay OFF (his MV Q1 / Q-KR1 defaults); TradFi includes Bybit's tokenized
gold perpetuals XAUTUSDT and PAXGUSDT (Q-FV-30) and OKX's stock and commodity X-Perps (instCategory 3-6). The first value of every
(venue, family) is an explicit row of DEFAULT_SWITCH (FV1), never "is_futures implies ON". The choices are questions Q-FV-2,
Q-FV-3 and Q-FV-30.

=====================================================================================================
## 3. WHAT I CHECKED MYSELF (with evidence)
=====================================================================================================

| # | Check | Evidence | Consequence |
|---|---|---|---|
| K-FV1 | `VenueId` has BINANCE, BYBIT, OKX only ("one key, one wallet", module doc :3-8); KRAKEN is appended by KR0, not yet run although its slot was "NOW, before MV2 and P4-R5" (R5 is done): KR0 is OVERDUE | REPO src/trader_domain/venues.py:86-95; KR:905, :932, :1008-1088 | KR0 and KR1 are hard predecessors of FV1 (no Kraken placeholder branch in FV0/FV1); "one wallet" must become "one venue, several accounts and wallets" (C-FV10) |
| K-FV2 | `ContractVenue` = USD_M, COIN_M, BYBIT_LINEAR, OKX_SWAP (append-only, never renamed) | REPO src/trader_domain/contract_family.py:90-105 | new listing segments are appended by FV1/FV7/FV13-FV16 |
| K-FV3 | `ContractFamily` has five known members + UNKNOWN; `RISK_FAMILIES = every known family`; `risk.limits.allowed_families` defaults to ALL of them ("the bot trades every pair of the four groups") | REPO contract_family.py:145-158; src/trader/config/keys.py:1311-1316, :1407-1418 | appending SPOT or OPTION would silently ADD it to the default allow-list. FV1 makes the default an explicit futures tuple BEFORE any member is appended (ICM finding 1) |
| K-FV4 | `FUNDS_MOVEMENT = {"withdraw", "withdrawal", "withdrawals", "withdrawing"}` only; the SCOPE-TRADE docstring claims it catches transfers | REPO tests/architecture/rules/scope.py:173, :46-53 | a hole TODAY, futures included: `transfer_to_margin`, `borrow_usdt`, `repay_loan` are not findings. FV0 closes it (why FV0 may run before GO LIVE) |
| K-FV5 | `CeilingKey` is a closed StrEnum of exactly ten; `CeilingView` carries allowed_families and other class-H numbers | REPO src/trader_domain/guard_wire.py:215-227, :404-433 | product numbers go into CeilingView as class-H numbers, not new CeilingKeys (C-FV11 of the change map; section 7.9) |
| K-FV6 | The only HUMAN switch is per venue: `VenueSwitch {STARTED, STOPPED}`, durable record in sbox consent/ | REPO guard_wire.py:435-437; SI:433, :2019 | the product switch is a new durable record beside venue_switch in sbox consent/ (FV1 seam, FV4 live) |
| K-FV7 | SAFE BOX G2 refuses all risk-increasing writes on every venue when a non-futures write permission is SEEN on any key | SI:2831; SI:654 (a) | must become per product before any non-futures permission is put on a key (C-FV2, FV5) |
| K-FV8 | Binance PREMARKET (pre-IPO) symbols are classified inside TRADIFI_PERPETUAL today; P4 stress floor PREMARKET 0.30 | REPO contract_family.py:195, :219, :300; P4:1345 | Binance keeps its decided classification; pre-market perpetuals of the other venues get PREMARKET_PERPETUAL (default OFF) |
| K-FV9 | Readme :78 keeps every trade permission on his laptop key (WARN), :103 keeps Vanilla Options and FIX ON; ROADMAP step 3 asks him to turn them OFF on the new key | REPO docs/spec/readme-answers.md:78, :103; ROADMAP:28 | C-FV5 |
| K-FV10 | The risk arithmetic is delta-one and linear in quantity (candidate row, stress min(|N|s, |N|/L), CVaR linear in delta); RSK-3 bans math.exp, log, pow in the decision path; "no hedge credit anywhere" | REPO risk_book.py:966-970, :50; risk_stats.py:1441-1462, :1088-1165; tests/architecture/test_risk_static.py:20-33 | spot fits; margin needs a liability and interest term; options need exact piecewise-linear payoffs and a venue-Greek Taylor bound, never an in-engine pricer (C-FV8); structures are risk objects of their own, never per-leg credit (C-FV7) |
| K-FV11 | LIVE universes 2026-10-23 (except where tagged): Binance spot 1,387 TRADING (800 margin-enabled), USD-M 931, COIN-M 30, options 1,716; Bybit spot 527, linear 870 perps + 40 dated, inverse 26, options about 8,010; OKX SWAP 505 (saved capture 2026-10-15, okx.md:62, not a 2026-10-23 read), FUTURES about 275, options on 5 underlyings, 20 event series, 49 spreads; Kraken PF_ about 209, FF_ 10, PI_ 4 and FI_ 8 (delisting 2026-10-30), OF_ about 152 (empty books, RFQ only) | LIVE BN §1; BY §3; OK §1; KR §2 | breadth is large; liquidity limits (P4 AMENDMENT 1) and the product switches decide what trades |
| K-FV12 | Account structure: Binance separate wallets per product; Bybit UTA 2.0 one UNIFIED wallet but margin mode is ACCOUNT-WIDE (Isolated forbids options and spot margin); OKX Futures mode = one trading account for every product, isolated available; Kraken two separate systems (two hosts, two keys) and separate wallets unless the Unified Wallet is chosen | DOC BN §2; BY §2; OK §2; KR §1, §4 | section 5.7; C-FV3 (Bybit sub-account), C-FV4 (Kraken second slot) |
| K-FV13 | OKX now has separate Transfer, Loan and Earn key permissions that were AUTO-GRANTED to every key that had Trade | DOC OK §4 (HELP api-faq, 2026-09-28) | a futures-path gap: MV2's OKX judge and his new OKX key must exclude them (hand-off H-FV4) |
| K-FV14 | Binance TradFi perps pay a dividend "Special" funding (rateType Special, income SPECIAL_FUNDING_FEE) that no plan models | DOC BN P6 (change-log 2026-07-23, 2026-09-10) | a futures-path gap for an already-ON product: P4 funding and SI G6F must count it (hand-off H-FV1) |
| K-FV15 | Kraken inverse PI_ and FI_ are delisted and settle on 2026-10-30 | DOC KR P4, P5 | not built (C-FV12) |
| K-FV16 | Kraken maker protection: the held-request cap of 500 is ALREADY in force (raised from 250, changelog 2026-10-19); from 2026-10-29 08:00 UTC leverage and margin-mode changes are allowed while requests are held, and the new error editAlreadyHeld appears | DOC KR P1 (maker-protection guide, changelog) | KR 4.6 "no leverage write while any own request is held" may relax from 2026-10-29 (hand-off H-FV3; never loosen without a drill); the KR plan's own cap 200 stays inside 500 |
| K-FV17 | Binance legacy futures streams `wss://fstream.binance.com/ws|stream` were decommissioned on 2026-04-23 (new /public, /market, /private) | DOC BN P4; REPO src/trader_domain/stream_seam.py:205 (routes /public/stream, /market/stream), tests/unit/transport/test_stream_policy.py:213, :323, :336, docs/research/binance.md:72 (BX-ENV-02), src/trader/config/keys.py:1007 (LIVE 2026-10-10) | ANSWERED for USD-M fstream by the repository: the hub already uses the routed paths and the private /private form. H-FV2 is closed except a dstream (COIN-M) route check if its owner still considers it open |
| K-FV18 | Bybit returns the tokenized-gold perpetuals XAUTUSDT and PAXGUSDT with contractType LinearPerpetual and an EMPTY symbolType, outside symbolType=commodity queries; the existing classifier maps "" to COIN | DOC BY §4.4 (tradfi-integration), research bybit.md:229-230, :150; REPO src/trader_domain/coin_map.py:302-317 | today these gold contracts are classified CRYPTO (tradable under "crypto only"); a futures-path gap: hand-off H-FV8 and Q-FV-30 (default: TradFi, OFF) |
| K-FV19 | `LIMIT_FAMILIES` = every known ContractFamily; every limit set must hold one FamilyLimits per member; the limit-set hash covers every `risk.limits.family.<family>.<limit>` key; paper configs must list exactly LIMIT_FAMILIES | REPO src/trader_domain/risk_limits.py:97, :301; src/trader/config/keys.py:435, :1320; tests/unit/risk/test_limit_set.py:309-310; src/trader_domain/paper_config.py:876-880 | appending families would change every limit-set hash and invalidate stored limit sets: FV1 pins LIMIT_FAMILIES and RISK_FAMILIES to the explicit five-family tuple; each later family is widened in its own task with a declared re-pin |
| K-FV20 | The SAFE BOX classifies a request RISK_REDUCING only by an exchange-enforced reduceOnly/closePosition flag, a VALID_STOP or a cancel; "everything else that can create exposure" is RISK_INCREASING, and a SYSTEM-origin request may never be RISK_INCREASING | REPO SI:599-607; research okx.md:128-129 (reduceOnly only for MARGIN and net-mode FUTURES/SWAP), binance.md:145 (margin orders carry sideEffectType, no reduceOnly) | spot SELLs, spot stops, margin AUTO_REPAY exits, a standalone REPAY and several option closes would be RISK_INCREASING: exits trapped under OFF, HALT or STOP. The SI AMENDMENT FV adds a per-product Effect text computed from sbox's own counts (C-FV20) |
| K-FV21 | Kraken options: "portfolio margin is automatic from day one", "one wallet across Futures and Options", "cross-margin across the lot"; derivatives subaccounts exist for eligible clients via a support ticket | DOC KR P6 (kraken.com/pro/options, fetched by a reviewer 2026-10-23; blog), research kraken.md:186-189, :396, :398-401, :114-115 | Kraken options must never share the MAIN futures account: they live only in a Kraken derivatives subaccount (slot SUB, C-FV19) |
| K-FV22 | sbox egress lists no ws-api.binance.com, stream.binance.com, nbstream.binance.com, eapi.binance.com, ws.kraken.com or ws-auth.kraken.com; a venue port other than 443 is LOCKED | REPO src/trader_safebox/data/egress.toml:3-4, :9-42; research binance.md:118-119, :149-150, :274-275, :362; kraken.md:41 | the private user-data streams of the new products need owners and NEEDS_ROUTER_ACT egress rows (8.1, FV11, FV16); spot streams use port 443 |

=====================================================================================================
## 4. CONFLICTS AND HOW THEY ARE RESOLVED
=====================================================================================================

Rule: the existing designs win unless a later decision of the user says otherwise. Each line names the winner.

C-FV1. MV law 5 "no spot orders, ever" against the 2026-10-23 decision.
- WINNER: the decision (later). Law 5 is replaced, not deleted: law FV-L9. Spot order code exists only in the spot trade-face
  files named by FV18-FV21, each with exact SCOPE grants; while a spot product is OFF the core gate refuses (RISK.PRODUCT_OFF) and
  sbox G1/G3 refuse (GUARD.PRODUCT_OFF) before any byte leaves.

C-FV2. SAFE BOX G2 (any non-futures write permission anywhere refuses everything) against per-product switches.
- WINNER: per product (the decision needs the permission on the key once a product is ON). New G2 per (venue, product family):
  permission present and product ON = PASS; present, OFF and ACKNOWLEDGED by him = WARN (refuse nothing; the allow-list still
  refuses the paths); absent and ON = that product NOT_READY only; withdraw, universal/inter-account transfer, portfolio-margin,
  Earn, loan-management and every group of a never-built product present = ON (refuse every risk-increasing write on every venue,
  as today).
- Permission-drift tripwire kept: a non-futures trade permission NEWLY SEEN on a key since sbox's last good read (not present in
  the acknowledged set) refuses every risk-increasing write on THAT venue (GUARD.PERMISSION_UNACKNOWLEDGED) until he acknowledges
  it on the safe-box page; switching a product ON on the safe-box page acknowledges exactly the permission its cell names.
- The new G2 applies only from FV5, in core (MV2 judges, preflight) and sbox together; until FV5 both keep the futures-only
  verdict (C-FV2 never lands on one side alone).
- The account-takeover logic of MV C26 (withdrawal ON at one venue pauses all) is unchanged.

C-FV3. Futures ISOLATED (P4:1306, SI G4/G15, MV Q7 "never cross") against Bybit options and spot margin, which exist only in Cross or
Portfolio margin mode, and the mode is ACCOUNT-WIDE (DOC BY §2).
- WINNER: the isolated invariant (his ceiling MARGIN_MODE = ISOLATED) for every FUTURES position on every slot, and MV Q7 "never
  cross margin" for every MAIN account. The main Bybit account stays ISOLATED_MARGIN. Bybit options are built for a SEPARATE Bybit
  sub-account (account slot SUB) that he creates, sets to Cross, funds and keys himself; a cross liquidation there can take only
  that sub-account's money. This is a STATED EXCEPTION to MV Q7, scoped to that one sub-account and valid only if he answers
  Q-FV-8 yes; it is recorded in readme-answers with his answer. Bybit spot margin is built for SUB but stays refused
  (margin.cross_allowed false).
- The SUB slot holds OPTIONS ONLY: its key gets the least privilege that options need (the Options group; ContractTrade only if the
  FV14 signed read proves Bybit requires it for USDT options, U-FV-9; never the Spot group while spot margin is refused, because
  Spot also authorises crypto-loan borrow and repay; never Wallet, Exchange, Earn or BlockTrade). The sbox allow-list rows are per
  SLOT: SUB admits only category=option writes and their reads; linear, inverse, spot, spot-margin and loan writes signed with the
  SUB key are refused by name (GUARD.SLOT_SCOPE). No futures position can therefore exist in cross.
- Cash rule on SUB (Bybit cross turns negative coin equity from premium, fees or losses into an interest-bearing liability, BY §2):
  before an option entry, premium + fees ≤ sbox's own read of free USDT on SUB; any SUB liability > 0 (sbox's read of
  wallet-balance borrow fields) refuses every risk-increasing write on SUB, sends an alarm and leaves only risk-reducing requests.
- Until the sub-account exists, Bybit OPTION shows NOT_READY "needs a sub-account". Switching the main account to cross is never
  done by the program (Q-FV-8).

C-FV4. Kraken law 4 (never api.kraken.com) against Kraken spot, spot margin and xStocks.
- WINNER: the decision. api.kraken.com becomes Kraken account slot SPOT_API with its own key (created by him only when he switches a
  Kraken spot product ON), its own signer in sbox/sign (HMAC-SHA512 with the nonce rule, DOC KR §9.1), its own egress row
  (NEEDS_ROUTER_ACT), its own allow-list. Spot-key traps are refused by name: WalletTransfer (it moves Spot -> Futures with only the
  "Query Funds" flag, DOC KR §5), AccountTransfer, Earn Allocate/Deallocate, withdrawal paths. The Unified Wallet stays refused.

C-FV5. ROADMAP human step 3 ("turn Vanilla Options and FIX OFF") against readme :103 (he keeps them ON) and this decision.
- RESOLUTION: they talk about different keys. His existing laptop key keeps what readme :103 says (WARN, held by his decision).
  The NEW router key generated in the safe box is Reading + Futures, exactly as P17/LX/ROADMAP say, while only futures are ON. When he
  switches an options or spot product ON, the safe-box page tells him the one permission to add (FV5, FV27); FIX stays unused.
  LA-FV1 corrects ROADMAP step 3 to say this.

C-FV6. `allowed_families` default "all known families" against "OFF by default".
- WINNER: OFF by default. FV1 changes the default to the explicit futures tuple BEFORE appending a member; the product switch is a
  SECOND gate ANDed with it (both must allow).
- One switch is enough for him (his 2026-10-23 clarification): from FV4 on, one Save writes both. Switching a family ON on any venue
  adds it to allowed_families in the same sbox.db transaction (the confirmation shows it). allowed_families keeps working as his
  global exclusion: a family he has removed from it shows NOT_READY "excluded in allowed families" in every cell (readiness item
  ALLOWED_FAMILY). Before FV4 (seam only, matrix read-only) a futures family can be excluded only through allowed_families; the
  safe-box page says so.

C-FV7. "No hedge credit anywhere" (risk_book.py:50) against defined-risk option spreads.
- RESOLUTION: no per-leg credit ever. A structure is ONE risk object whose loss is its exact max loss, valid only while every leg is
  held; removing a protecting leg is RISK_INCREASING (section 7.5).

C-FV8. RSK-3 (no exp, log, pow) against option pricing.
- WINNER: RSK-3. The decision path never prices an option. It uses the venue's mark price, mark IV and Greeks as inputs with
  freshness rules, exact piecewise-linear payoffs at expiry, and a Taylor bound in + - x / only. A surface fit, if ever wanted,
  lives in the lab and only feeds data.

C-FV9. MV Q1 / Q-KR1 "crypto only" against "every product".
- RESOLUTION: built (the decision) and switch default OFF on Bybit, OKX and Kraken (his earlier default about trading). Q-FV-3.

C-FV10. `VenueId` "one key, one wallet" against Binance's per-product wallets, Bybit's sub-account and Kraken's two keys.
- RESOLUTION: VenueId stays the venue (routing order, ladders, E_v and latches stay per venue). A venue has one or more ACCOUNT
  SLOTS {MAIN, SPOT_API, SUB}; each slot has its own credential and its own wallets; a POOL is keyed by (slot, wallet, asset).
  E_v = the sum over every pool of every slot of min(wallet, margin balance) (SI 4.5 Notation, unchanged formula, wider sum),
  counting only the bot's part of a shared wallet (FV-L12). The guard ladders, D_v, H_v and latches stay per venue.
- Slot events are per slot (SI AMENDMENT FV): connecting, renewing or losing a SUB or SPOT_API slot (his act through FV31's
  check-before-save) never voids the global lva_ and never trips the MAIN slot's futures; a withdraw or transfer permission seen on
  ANY slot's key still refuses every risk-increasing write on every venue (C-FV2 unchanged).

C-FV11. Scope scanner gap (K-FV4).
- RESOLUTION: FV0 adds transfer, borrow, repay and loan words. borrow/repay are grantable ONLY to the margin trade faces by exact
  rows; transfer and withdraw are never granted.

C-FV12. "Every product" against Kraken inverse PI_/FI_ delisted on 2026-10-30.
- RESOLUTION: not built; the catalogue records "delisted 2026-10-30" (DOC KR P4-P5). The research report says building them is
  wasted work; the decision covers products the venue OFFERS.

C-FV13. Products reachable only by market makers, by whitelist or above a size the account cannot reach (Bybit event contracts
and RWA stocks: MM only; Binance spot block matching: whitelist; Binance options block and Bybit RFQ: eligibility; OKX RFQ: 100,000
USD deposit; Kraken OTC: institutional).
- RESOLUTION: catalogued with availability UNAVAILABLE_TO_ACCOUNT; the switch cell is shown disabled with the reason; no trade code
  until the venue opens them to him (Q-FV-17). Building write code that can never be used would only add attack surface.

C-FV14. Execution services that make the VENUE create child orders (Binance algo TWAP/VP, Bybit strategy orders, OKX twap,
iceberg, chase, smart iceberg).
- RESOLUTION: refused by name (Q-FV-16). Their children are orders the guard never signed, so G1-G15 could not check them; P5 E14
  already builds the program's own TWAP. Recon classifies their createTypes as FOREIGN (BY §4.15).

C-FV14b. Bybit's own doc requires a human confirmation per Alpha trade and Alpha prediction order (DOC BY §4.20).
- RESOLUTION: not built for the bot (and Alpha trade is an on-chain swap: no-DeFi rule).

C-FV15. Manual trading of a product he has not switched ON.
- RESOLUTION: one rule for both books: a product trades (bot or manual) only when ON and READY (Q-FV-15). He can switch it on
  himself in one tap.

C-FV16. Exchange spread products create real legs (a Bybit spread fill creates a spot holding even when spot is OFF, DOC BY §11.17).
- RESOLUTION: EXCHANGE_SPREAD is admissible only when EVERY leg's product is ON and READY; risk counts it as a TWO_LEG (MV15).

C-FV17. Binance options writing (selling) needs VIP 1 or 100,000 USDT and approval; LIVE `nakedSell` only BTC/ETH (DOC BN P9).
- RESOLUTION: on Binance only long-premium kinds are READY by default; structures with a short leg are NOT_READY until a signed read
  shows writing access (UNVERIFIED current rule).

C-FV18. Binance Stocks has only MARKET and LIMIT orders, so no exchange-side stop exists (DOC BN P17), against "exchange-side
protection".
- RESOLUTION: built (read and write) and OFF; its readiness also needs his class-H flag `stocks.allow_without_exchange_stop`
  (default false). Until he sets it, Binance Stocks cannot trade even when switched ON (Q-FV-24).

C-FV19. Kraken options are "margined like futures (no full premium upfront)", portfolio-margined by default and cross-margined
with futures in one wallet, and need "eligible professional" status; the order book is empty and the API is RFQ only (DOC KR P6,
K-FV21).
- RESOLUTION: built as an RFQ REQUESTER only (never a maker), OFF, and ONLY for a separate Kraken derivatives subaccount (account
  slot SUB: he requests it from Kraken support, funds it and keys it himself), mirroring C-FV3. Kraken OPTION is never READY on
  the MAIN futures account: until the SUB slot exists the cell shows NOT_READY "needs a separate derivatives subaccount". An OF_
  order signed with the MAIN key is refused by name (GUARD.SLOT_SCOPE). His act list says: never enable options on the MAIN
  account (H-FV9, Q-FV-31).
- Readiness on SUB needs the `restricted` flag false on that slot's /trading/instruments read and the RFQ drill. The risk stays
  premium-bounded (an option is never worth less than 0); a venue margin call on SUB is a liquidation trip (HUMAN). Kraken
  portfolio margin is never accepted on a slot that holds futures (ACCOUNT_MODE readiness item, read by sbox).

C-FV20. "Risk-reducing requests are never refused" (FV-L1, FV-L2) against the SAFE BOX Effect rule that admits as RISK_REDUCING only
an exchange-enforced reduceOnly/closePosition flag (K-FV20). Spot SELLs and stops, margin AUTO_REPAY exits, a standalone REPAY,
Kraken spot exits and RFQ closes, OKX option, event and spot-algo closes carry no such flag.
- RESOLUTION: the SI AMENDMENT FV adds a per-product Effect text, computed ONLY from sbox's own counts (its signed fills and reads,
  never a declared effect): RISK_REDUCING when the request stays within what the bot owns or owes, RISK_INCREASING otherwise
  (exact text in 7.8 "Effect per product"). These exits pass under OFF, NOT_READY, HALT, venue STOP and expired authority, and from
  SYSTEM origin (B1, the 72 h margin time stop, the T − 7,200 s option close, the residual REPAY). A loose "any SELL reduces" or
  "any AUTO_REPAY reduces" rule is never used: a margin BUY with AUTO_REPAY larger than the debt would open a new long.

C-FV21. readme :163 ("every capability known today is built before GO LIVE") and :157 ("GO LIVE opens when the program is complete")
against the first draft's "futures GO LIVE waits for no non-futures product" (an architect's lens, not his decision; the 2026-10-23
decision is silent on timing).
- RESOLUTION: his standing rows win until he says otherwise. The timing is Q-FV-29 with both options and their cost; default (A):
  build every product (still OFF) before GO LIVE, as :163 says; alternative (B): futures GO LIVE first, the rest after. FV-L15 and
  the slot table carry both.

C-FV22. Bybit tokenized-gold perpetuals (XAUTUSDT, PAXGUSDT, empty symbolType, K-FV18) are classified crypto by today's code, against
the first draft's matrix row "gold RWA in TRADIFI_PERPETUAL, OFF".
- RESOLUTION: his question Q-FV-30; default: a base-coin rule (XAUT, PAXG and any later gold or RWA token named in a pinned data row)
  classifies them as TRADIFI_PERPETUAL (perps), SPOT_TOKENIZED (spot) and OPTION_TRADFI (options), OFF on Bybit, OKX and Kraken.
  It touches the futures path (CRYPTO_PERPETUAL is ON at GO LIVE): hand-off H-FV8 to the MV2/MV7 owner with a test.

C-FV23. READY as "sbox's AND" of items that core computed (BUILT, DRILL, ACCOUNT_MODE) against the SAFE BOX independence rule (the
guard never trusts core's numbers; FV11 "Must NOT read core.db or core numbers").
- RESOLUTION: sbox computes EVERY readiness item from its own state: BUILT from its own allow-list rows carrying `licensed: true`
  (flipped only in the safe-box release that follows the product group's verifier row, which he approves); DRILL from its own drill
  journal (the drill orders it signed under a DRILL authority and its own reads of their lifecycle); ACCOUNT_MODE from its own
  signed reads; KEY_PERMISSION, WALLET_FUNDED, AGREEMENT, ALLOWED_FAMILY likewise. Core computes a display twin only (never read
  by sbox).

=====================================================================================================
## 5. THE PRODUCT MATRIX
=====================================================================================================

### 5.1 How to read it

- A PRODUCT is (VenueId, ContractFamily). The switch is kept per product: per exchange and per product, as he asked. ContractFamily
  stays the one risk-limit unit of P4 (no parallel enum, MV C1 lesson). FV1 appends these families (never renaming):
  SPOT, SPOT_TOKENIZED, STOCK, MARGIN, OPTION, OPTION_TRADFI, DATED_LINEAR, DATED_INVERSE, INVERSE_PERPETUAL, XPERP,
  PREMARKET_PERPETUAL, EVENT, EXCHANGE_SPREAD, CONVERT. The five existing families keep their meaning (CRYPTO_PERPETUAL also covers
  Bybit USDC perpetuals through a USDC pool; TRADIFI_PERPETUAL covers TradFi perps of every venue; COIN_M_* stay Binance COIN-M).
- Each family has properties instead of name checks (FV1): is_futures, has_funding, has_expiry, is_option, is_cash (no leverage,
  fully funded), needs_borrow, settles_in_coin_possible.
- DEFAULT switch = the first value of the durable record, written ONCE at the record's first creation (journaled), from the
  explicit row table DEFAULT_SWITCH (FV1): the "Default" column of 5.2-5.5, row by row. It is never derived from "is_futures":
  TRADIFI_PERPETUAL and PREMARKET_PERPETUAL are futures families whose rows are OFF on Bybit, OKX and Kraken. "ON (when ready)" = ON
  from the start, cannot trade before its own tasks, gates, drill and key/wallet checks pass. "OFF/refused" = OFF and, even when he
  switches it ON, refused by a separate class-H flag until he changes that flag too.
- READY is evaluated per (venue, family, listing segment) (one family can span several segments: Bybit CRYPTO_PERPETUAL covers
  BYBIT_LINEAR and BYBIT_LINEAR_USDC; an instrument of a segment without its own licence is PRODUCT_NOT_READY even when its family
  is READY elsewhere). READY = every item below holds, EACH COMPUTED BY SBOX FROM ITS OWN STATE (C-FV23); core shows a display twin:
  - BUILT: the segment's allow-list rows exist in sbox's data with `licensed: true`. Rows ship in their FV task with `licensed:
    false`; the flag flips only in the safe-box release that follows its product group's hardening round and verifier row (FV-V),
    which he approves; so BUILT also means HARDENED and VERIFIED;
  - DRILL: its drill passed (FV29 of its group), from sbox's own drill journal;
  - KEY_PERMISSION: the slot key's permission read PASS for this product (FV5);
  - WALLET_FUNDED: the bot's designated part of its pool > 0 (FV-L12);
  - ACCOUNT_MODE: correct per 5.7, from sbox's own signed reads (Bybit account/info marginMode and unifiedMarginStatus; OKX
    account/config acctLv, posMode, mgnIsoMode, opAuth; Kraken: the slot is not unified and not portfolio-margined, UNVERIFIED read,
    else his confirmation plus an alarm on any margin field outside the isolated model);
  - AGREEMENT: his agreement or activation done where the venue needs one (read where possible, else his confirmation on the
    safe-box page);
  - ALLOWED_FAMILY: the family is in allowed_families (C-FV6).
- The only admission of a NOT_READY product is the drill (FV-L3): G3 admits PRODUCT_NOT_READY only when DRILL is the SOLE missing
  item, the switch is ON, a registered DRILL authority covers that (venue, family, segment), the size is the venue minimum, the
  request belongs to one drill lifecycle, and the drill fee cap holds. Everything else stays refused.
- Each missing item is shown in the switch cell (FV4 on the safe-box page, FV27 in the portal).
- Status columns: DESIGNED = an existing plan builds it; NONE = no plan; EXCL = excluded on purpose by an existing plan.

### 5.2 Binance (classic separate wallets; Portfolio Margin refused)

| Product (family) | Kind | API (DOC BN) | Wallet / mode | Existing plans | Default | FV tasks |
|---|---|---|---|---|---|---|
| USD-M crypto perpetuals, USDT/USDC/USD1/U margined (CRYPTO_PERPETUAL) | perpetual-linear | fapi /fapi/v1 order, algoOrder; /fapi/v3 account | USD-M wallet, one-way, single-asset, ISOLATED | DESIGNED (P4, P5, MV, SI) | ON | none (stream routes already current, K-FV17) |
| USD-M quarterly BTC/ETH (QUARTERLY_DELIVERY) | dated-future | as above; delivery-price | USD-M wallet | DESIGNED (P4 family, P5 U8) | ON | FV6 (expiry rule generalised only) |
| USD-M TradFi perpetuals incl. Pre-IPO (TRADIFI_PERPETUAL) | perpetual-linear | as above; tradingSchedule; /fapi/v1/stock/contract (HUMAN) | USD-M wallet | DESIGNED (P4 D-17) | ON (entries blocked until he signs) | H-FV1 (Special funding) |
| COIN-M perpetual and quarterly (COIN_M_PERPETUAL, COIN_M_DELIVERY) | inverse | dapi; stops via /dapi/v1/algoOrder | COIN-M wallet (coin) | DESIGNED | ON (needs his coin funding) | none |
| Spot (SPOT) | spot | api.binance.com /api/v3 order, orderList; WS API; data-api.binance.vision | Spot wallet | NONE (MV13 listing read only) | OFF | FV1-FV2, FV9, FV11-FV13, FV17-FV18, FV22 |
| Isolated margin (MARGIN, isIsolated=TRUE) | margin | /sapi/v1/margin/order, borrow-repay, isolated/account | one isolated account per pair | NONE | OFF (NOT_READY until U-FV-5 settles that enableMargin is no transfer permission, or he decides Q-FV-33) | FV2, FV9, FV11, FV13, FV18, FV22 |
| Cross margin, Classic and Pro (MARGIN, cross) | margin | /sapi/v1/margin/* | cross margin wallet | NONE | OFF/refused (margin.cross_allowed false) | same as isolated (built, refused) |
| Options, crypto BTC ETH BNB SOL XRP DOGE (OPTION) | option | eapi.binance.com /eapi/v1 order (LIMIT only), mark, marginAccount | Options wallet (USDT) | NONE (key flag only) | OFF | FV3, FV10-FV13, FV18, FV22, FV26 |
| Options, TradFi XAU XAG (OPTION_TRADFI) | option | eapi; /eapi/v1/stock/contract (HUMAN) | Options wallet | NONE | OFF | same |
| US Stocks and ETFs (STOCK) | spot (equity, broker) | /sapi/v1/equity/*; disclaimer (HUMAN) | Funding/Spot wallet | NONE | OFF/refused (stocks.allow_without_exchange_stop false) | FV28 |
| Convert, Futures Convert (CONVERT) | other (quote swap) | /sapi/v1/convert/*; /fapi/v1/convert/* | Spot / USD-M wallet | NONE | OFF (stable-to-stable only, section 7.6) | FV28 |
| Options block trades | option RFQ | /eapi/v1/block/* | — | NONE | UNAVAILABLE_TO_ACCOUNT | catalogue only |
| Spot block matching | spot block | /sapi/v1/block-match/* | — | NONE | UNAVAILABLE_TO_ACCOUNT (whitelist) | catalogue only |
| Portfolio Margin, PM Pro | account mode | papi.binance.com | unified | REFUSED (readme :78) | refused | none |
| Algo TWAP / VP | execution service | /sapi/v1/algo/* | — | — | refused by name (C-FV14) | none |
| Prediction (Web3), Alpha | Web3 | /sapi/v1/w3w/*; Alpha has no order API | — | — | OUT (no-DeFi) | none |

### 5.3 Bybit (UTA 2.0 required, `unifiedMarginStatus` 5 or 6; main account ISOLATED_MARGIN account-wide; slot SUB, cross, options only)

| Product (family) | Kind | API (DOC BY) | Account / mode | Existing plans | Default | FV tasks |
|---|---|---|---|---|---|---|
| USDT crypto perpetuals incl. innovation (CRYPTO_PERPETUAL) | perpetual-linear | category=linear LinearPerpetual USDT | MAIN, IM | DESIGNED (MV0-MV29) | ON | none |
| USDC perpetuals BTCPERP (CRYPTO_PERPETUAL, segment BYBIT_LINEAR_USDC) | perpetual-linear | linear settleCoin USDC; 8 h session settlement | MAIN, IM (USDC single asset) | EXCL (MV7) | ON (when ready; needs USDC and the Options key group, UNVERIFIED) | FV6, FV7, FV8 |
| USDT dated futures BTCUSDT-25DEC26 (DATED_LINEAR) | dated-future | linear LinearFutures; delivery-price | MAIN, IM | EXCL (MV7) | ON (when ready) | FV6, FV7, FV8 |
| USDC dated futures | dated-future | documented, none listed LIVE | MAIN | NONE | ON (when ready, when listed) | FV7 parser only |
| Inverse perpetuals BTCUSD (INVERSE_PERPETUAL) | perpetual-inverse | category=inverse | MAIN, IM (coin single asset, drawn from the UNIFIED coin balance) | NONE | ON (when ready; needs his designated coin collateral; NOT_READY while that coin's balance holds foreign or spot-lot quantity, FV-L12) | FV6, FV7, FV8 |
| Inverse quarterlies BTCUSDZ26 (DATED_INVERSE) | dated-future inverse | category=inverse InverseFutures | MAIN, IM | NONE | ON (when ready; same coin rule) | FV6, FV7, FV8 |
| TradFi perps stock/ETF/commodity/forex, and the gold RWA perps XAUTUSDT, PAXGUSDT (TRADIFI_PERPETUAL) | perpetual-linear | linear symbolType; gold RWA perps have an EMPTY symbolType and are classified by the pinned base-coin rule (C-FV22, Q-FV-30); agreement (HUMAN, web) | MAIN, IM | watched (MV Q1); gold RWA today classified crypto by coin_map.py (K-FV18, H-FV8) | OFF | FV6-FV8 |
| Pre-market perps (PREMARKET_PERPETUAL) | perpetual-linear | linear status=PreLaunch; auction phases | MAIN, IM (not PM) | EXCL (MV7 M7-1) | OFF | FV6-FV8 |
| Spot crypto (SPOT) | spot | category=spot | MAIN, IM (spot allowed) | NONE (law 5) | OFF | FV9, FV11, FV12, FV14, FV17, FV19, FV22 |
| Spot xStocks, tokenized gold XAUTUSDT/PAXG pairs (SPOT_TOKENIZED) | spot | category=spot symbolType xstocks; gold by the base-coin rule | MAIN | NONE | OFF | same |
| Spot margin (MARGIN) | margin | spot isLeverage=1; /v5/spot-margin-trade/*; quiz (HUMAN) | SUB (Cross; error 182021 in IM); the SUB key has no Spot group while refused | NONE | OFF/refused (cross-scope: margin.cross_allowed false) | built in FV19, refused |
| Options USDT-settled crypto (OPTION) | option | category=option; orderLinkId required | SUB only (Cross; options-only key and allow-list, cash rule, liability = 0, C-FV3) | NONE | OFF | FV10, FV14, FV19, FV31, FV32 |
| Options on XAUT (underlyingType 0) and PerpOptions on TradFi perps (underlyingType 2) (OPTION_TRADFI) | option | category=option | SUB only | NONE | OFF | same |
| Spread trading combos (EXCHANGE_SPREAD) | spread | /v5/spread/* (modes UNVERIFIED) | MAIN | NONE | OFF (needs every leg ON) | FV19 |
| Convert (CONVERT) | other | /v5/asset/exchange/*; key group Exchange | MAIN (UNIFIED) | NONE (SI refuses "convert") | OFF (stable-to-stable) | FV28 |
| RFQ block trading | other | /v5/rfq/*; master only; cross/PM only | — | NONE | UNAVAILABLE_TO_ACCOUNT | catalogue only |
| Event contracts, RWA stocks | other | /v5/event/*, /v5/rwa/* MM only | — | NONE | UNAVAILABLE_TO_ACCOUNT | catalogue only |
| Strategy orders TWAP/Chase/Iceberg/POV | execution service | /v5/strategy/* | — | — | refused by name | none |
| Leveraged tokens | spot token | API terminated 2025-07-04 (UNVERIFIED live) | — | — | not built | none |
| Alpha trade and prediction, MT5 CFDs | on-chain / not V5 | — | — | — | OUT | none |

### 5.4 OKX (Futures mode acctLv 2, one trading account for every product; multi-currency and portfolio margin refused)

| Product (family) | Kind | API (DOC OK) | Mode | Existing plans | Default | FV tasks |
|---|---|---|---|---|---|---|
| USDT crypto swaps (CRYPTO_PERPETUAL) | perpetual-linear | SWAP linear instCategory 1 | isolated | DESIGNED (MV) | ON | none (H-FV4 permission drift) |
| Inverse coin swaps BTC-USD-SWAP (INVERSE_PERPETUAL) | perpetual-inverse | SWAP ctType inverse | isolated, coin from the trading account | NONE | ON (when ready; designated coin collateral; same coin rule as Bybit, FV-L12) | FV6-FV8 |
| Coin-margined dated BTC-USD-YYMMDD (DATED_INVERSE) | dated-future | FUTURES; estimated-price; settlement-history | isolated (cross has daily settlement) | NONE | ON (when ready; same coin rule) | FV6-FV8 |
| USD-margined dated *-USD_UM-YYMMDD (DATED_LINEAR) | dated-future | FUTURES; settleCcy USD/USDC/USDG | isolated, USDⓈ pool | NONE | ON (when ready; settle currency his act) | FV6-FV8 |
| X-Perps on crypto only, instCategory 1 and ruleType xperp (XPERP) | dated with funding | FUTURES ruleType xperp | isolated, USDⓈ | NONE | ON (when ready) | FV6-FV8 |
| TradFi swaps stock/commodity/forex/bond, AND stock/commodity X-Perps (instCategory 3-6, any ruleType other than pre_market) (TRADIFI_PERPETUAL) | perpetual-linear, or dated with funding for X-Perps | SWAP or FUTURES instCategory 3-6 | isolated | watched (MV Q1) | OFF | FV6-FV8 |
| Pre-market swaps and X-Perps, ruleType pre_market or rebase_contract (PREMARKET_PERPETUAL) | perpetual / dated | ruleType pre_market, rebase_contract | isolated only | EXCL (MV8 M8-2) | OFF | FV6-FV8 |
| Spot (SPOT) | spot | SPOT tdMode cash | cash | NONE (law 5) | OFF | FV9, FV11, FV12, FV15, FV17, FV20, FV22 |
| Spot tokenized stocks (SPOT_TOKENIZED) | spot | SPOT pairs of the delta-hedge list (UNVERIFIED count) | cash | NONE | OFF | same |
| Isolated margin (MARGIN) | margin | MARGIN tdMode isolated, ccy = the quote | isolated pair; mgnIsoMode must read `automatic` (never auto_transfers_ccy, which can take base coin as collateral, FV-L12) | NONE | OFF | FV9, FV15, FV20 |
| Cross margin (MARGIN cross) | margin | MARGIN tdMode cross | cross per currency | NONE | OFF/refused | built, refused |
| USD-margined options *-USD_UM (OPTION) | option | OPTION; px/pxUsd/pxVol, no market | isolated buyer; activate-option (HUMAN) | NONE | OFF | FV10, FV15, FV20 |
| Coin-margined options BTC-USD (OPTION, coin-settled) | option | OPTION inverse | coin | NONE | OFF/refused (options.coin_settled_allowed false until Q24) | same |
| XAU options (OPTION_TRADFI) | option | OPTION XAU-USD_UM | isolated | NONE | OFF | same |
| Event contracts yes/no (EVENT) | binary, fully paid | EVENTS outcome yes/no, isolated | isolated | NONE | OFF | FV20 |
| Nitro spreads (EXCHANGE_SPREAD) | spread | /api/v5/sprd/* | — | NONE | OFF (needs every leg ON) | FV20 |
| Convert, easy convert (CONVERT) | other | /api/v5/asset/convert/*, trade/easy-convert | trading account | NONE | OFF (stable-to-stable) | FV28 |
| RFQ block | other | /api/v5/rfq/* (100,000 USD) | — | NONE | UNAVAILABLE_TO_ACCOUNT | catalogue only |
| Algo twap, iceberg, chase | execution service | order-algo twap/iceberg/chase | — | — | refused by name (conditional and oco stay for stops, as designed) | none |
| Multi-currency, portfolio margin | account modes | set-account-level | — | — | refused | none |

### 5.5 Kraken (separate wallets; three account slots: MAIN = derivatives flex wallet (futures), SPOT_API = Main spot wallet, SUB = a separate derivatives subaccount for options only; Unified Wallet and portfolio margin refused on every slot that holds futures)

| Product (family) | Kind | API (DOC KR) | Slot / wallet | Existing plans | Default | FV tasks |
|---|---|---|---|---|---|---|
| PF_ crypto perpetuals (CRYPTO_PERPETUAL) | perpetual-linear | futures.kraken.com /derivatives/api/v3 | MAIN, flex | DESIGNED (KR0-KR25) | ON | none (H-FV3 maker protection) |
| PF_ non-crypto: xStocks perps, indices, FX, commodities (TRADIFI_PERPETUAL) | perpetual-linear | same | MAIN, flex | watched (Q-KR1) | OFF | FV6-FV8 |
| PF_ pre-IPO perps (PREMARKET_PERPETUAL) | perpetual-linear | same (minRelativeFundingRate) | MAIN, flex | watched | OFF | FV6-FV8 |
| FF_ fixed maturity BTC/ETH/SOL (DATED_LINEAR) | dated-future | same sendorder; type flexible_futures | MAIN, flex | EXCL (KR-W1) | ON (when ready; thin books) | FV6-FV8 |
| PI_ and FI_ inverse | inverse | delisted 2026-10-30 | — | never mapped | NOT BUILT (delisted) | none |
| OF_ options BTC/ETH (OPTION) | option | RFQ only: /rfqs/open-rfqs, accept-offer; tickers greeks | SUB only (a derivatives subaccount via a Kraken support ticket; portfolio-margined there); never MAIN (C-FV19) | refused by name (KR :2552) | OFF (requester only; eligibility; NOT_READY until SUB exists) | FV10, FV16, FV21, FV31, FV32 |
| Spot crypto (SPOT) | spot | api.kraken.com /0/private/AddOrder; WS v2 | SPOT_API, Main wallet | forbidden (laws 4, 7) | OFF | FV9, FV11, FV12, FV16, FV17, FV21, FV22 |
| xStocks spot (SPOT_TOKENIZED) | spot | AddOrder asset_class=tokenized_asset | SPOT_API | NONE | OFF | same |
| Spot margin (MARGIN) | margin | AddOrder leverage=N; account-level margin level | SPOT_API (whole Main wallet) | NONE | OFF/refused (cross-scope) | built, refused |
| Assignment program | other | /assignmentprogram/* | — | refused | never (breaks "nothing trades without the brains") | none |
| US Perps, NinjaTrader futures | separate US product | FIX/SBE only | — | — | OUT (not his venue) | none |
| Stocks (brokerage), OTC desk | other | no API / institutional | — | — | UNAVAILABLE | none |

### 5.6 Catalogued, not built for trading (and why)

| Group | Products | Why |
|---|---|---|
| Account modes | Binance PM and PM Pro; Bybit PORTFOLIO_MARGIN and REGULAR_MARGIN on the MAIN account; OKX multi-currency and portfolio margin; Kraken Unified Wallet, and Kraken portfolio margin on the MAIN futures account (options enablement turns it on, K-FV21) | they put futures into a shared cross pool (law FV-L6) and change keys or liquidation account-wide; PM needs 50,000 USDT (Binance) or 10,000 USD (OKX) |
| Execution services | Binance algo TWAP/VP; Bybit strategy orders; OKX twap/iceberg/chase/smart_iceberg | the venue creates child orders the guard never signs (C-FV14) |
| Web3 and DeFi | Binance Prediction and Alpha; Bybit Alpha trade, Alpha prediction, Alpha LP; OKX on-chain perps and Outcomes | no-DeFi rule; Bybit requires a human confirmation per trade |
| Market makers only, whitelist or large size | Bybit event contracts, RWA stocks, RFQ; Binance options block, spot block matching; OKX RFQ (100,000 USD); Kraken OTC, RFQ maker side | not reachable by his account (C-FV13); disabled cells with the reason |
| Delisted or terminated | Kraken PI_/FI_ (2026-10-30); Bybit leveraged tokens (2025-07-04 notice, UNVERIFIED) | nothing to trade |
| Not in an API | Bybit MT5 CFDs; Kraken stocks; Kraken US Perps (separate US venue) | outside the four APIs |
| Non-trading | copy trading, bots, earn, staking, loans (crypto, VIP, flexible, Flexline), P2P, fiat, pay, cards, launchpools, mining, sub-account administration, affiliate, broker | not trading products; every path stays refused by name |

### 5.7 Account mode per venue, and how each product is funded

| Venue | Mode chosen | Why | Funding of a product he switches ON |
|---|---|---|---|
| Binance | classic separate wallets; one-way; single-asset; ISOLATED futures | PM unreachable (50,000 USDT) and would merge cross margin with futures and invalidate keys (DOC BN P12) | he moves money into that product's wallet himself on the website (Spot, each isolated pair account, Options, Funding for Stocks); the switch cell names the wallet |
| Bybit MAIN | UTA 2.0, ISOLATED_MARGIN (written once while flat by MV22), one-way | futures isolated (his ceiling); IM still allows spot, every linear and inverse future, USDC perps (DOC BY §2) | one UNIFIED wallet: no transfer between those products; deposits routed to UNIFIED by him |
| Bybit SUB | UTA 2.0 sub-account in REGULAR_MARGIN (cross), created, set and funded by him; OPTIONS ONLY (the stated exception to MV Q7, Q-FV-8) | the only way to have options without putting the main account's futures into cross (C-FV3) | he transfers into the sub-account on the website; its own key with the least privilege options need (no Wallet, Spot, Exchange, Earn, BlockTrade group); connected through FV31 |
| OKX | Futures mode (acctLv 2); net mode; isolated derivatives; ctIsoMode and mgnIsoMode automatic | one trading account for every product, isolated available, no transfer needed (DOC OK §2, §7); multi-currency and PM need 10,000 USD and remove API isolated margin (50072) | deposits land directly in the Trading account (he chooses it as deposit account); options activation and the USD_UM settle currency are his acts in the app |
| Kraken MAIN | derivatives flex wallet (separate-wallet setup), isolated per symbol via maxLeverage; never unified, never portfolio-margined, options never enabled on it | as KR plan; Unified Wallet or options enablement would put futures into one cross / portfolio pool (DOC KR §4, P6) | he transfers to flex himself (Kraken Pro portfolio, instant) |
| Kraken SPOT_API | Main (spot) wallet with a second key | spot, xStocks and spot margin live on api.kraken.com with their own key (DOC KR §1) | he funds the Main wallet and designates the bot's part (FV-L12); the bot never calls WalletTransfer |
| Kraken SUB | a separate derivatives subaccount (support ticket), options only, portfolio-margined by Kraken | keeps options' cross/portfolio margin away from the MAIN futures (C-FV19) | he funds it himself; its own derivatives key; connected through FV31 |

Internal transfers: the program moves no money between wallets, accounts or venues (law FV-L7; Q-FV-4 offers a bounded,
audited same-account transfer verb only as a later decision of his). Withdrawals stay HUMAN.

=====================================================================================================
## 6. STANDING LAWS FOR EVERY TASK, AND THE GATE
=====================================================================================================

### 6.1 Laws (the MV laws 5.1, the KR laws 5.1 and the SI laws 5 apply, as amended here)

FV-L1. THE PRODUCT SWITCH.
- One durable record per (venue, family offered by that venue): {state ON|OFF, actor, ts, reason}, held in the safe box's
  consent/ store beside venue_switch, in sbox.db with the hash chain.
- It is class H with AI reach NEVER: only his act on the safe-box page (sbweb tcp/844, his device approval and phrase, SI7/SI8)
  changes it. No core verb, brain tool, learning layer, SI proposal, setting tool, recovery script or migration may write it; a
  static test pins the one writer (FV4). His Save rebinds consent.ceiling_set_sha256 (the switch states are part of his class-H
  set) without a new GO LIVE press (SI 4.4 rule).
- ONE location: the switch states live in CeilingView (field product_switches) and are covered by CeilingView.sha256 =
  ceiling_set_sha256; GuardFacts carries only sbox's readiness per (venue, family, segment), never a second copy of the switches.
- First values: the explicit DEFAULT_SWITCH row table (5.1; the "Default" column of 5.2-5.5), applied ONCE when the record is
  first created, and that creation is journaled. GO LIVE, START, STOP, recovery, a migration and a key change never alter it.
- Fail-closed: if the record is later missing, unreadable, fails its hash chain or would be re-initialised, every product of
  every venue is OFF for risk-increasing writes (GUARD.PRODUCT_RECORD_LOST) until he re-confirms the whole matrix on the safe-box
  page; first values are never re-applied silently. Risk-reducing requests still pass.
- Every change is audited (actor, device, old, new, receipt) and e-mailed to him in Arabic.
- OFF stops ENTRIES only. Positions of an OFF product stay protected and managed until they close; a separate "close all on this
  product" button is his manual risk-reducing act (FV27). Switching OFF never force-closes.
- Venue STOP (readme :161) still stops every product of that venue; HALT stops everything; the switch never overrides either.

FV-L2. THE RISK ENGINE AND THE GUARD REFUSE AN OFF OR UNREADY PRODUCT.
- Core decide() refuses any RISK_INCREASING intent on a product that is OFF (RISK.PRODUCT_OFF) or not READY
  (RISK.PRODUCT_NOT_READY with the missing items). sbox G3 refuses the same (GUARD.PRODUCT_OFF, GUARD.PRODUCT_NOT_READY, race kind)
  from its OWN record, never from core's word.
- sbox works out the request's (venue, slot, family, segment) ITSELF from its own instrument catalogue (its own public instrument
  reads) by symbol and path, with its own copy of the L0 classification rules (data in trader_safebox, parity-tested against
  trader_domain's rules; AR-SB-01 unchanged). An unknown symbol is refused; a declared family that disagrees gives
  GUARD.ENVELOPE_MISMATCH. Several products share one write path (Bybit category=linear, OKX SWAP/FUTURES, Kraken sendorder), so
  the path never identifies the product.
- Risk-reducing requests of any product are never refused by a switch, readiness, latch or authority (SI 4.5 rule, unchanged), and
  "risk-reducing" is decided by the per-product Effect text of 7.8 (C-FV20), from sbox's own counts.

FV-L3. A NEW PRODUCT TRADES ONLY AFTER ITS OWN GATES. Built (its tasks GREEN), its hardening rows, its verifier row, its drill
(FV29 of its group, with a brain DRILL consent), its key permission, its wallet, its account mode and his agreements, per listing
segment, each item computed by sbox (5.1). A futures product whose default is ON still waits for all of these; the five
already-designed families are READY only on the segments the existing plans license (MV29, KR24, P5), and every appended family
or segment starts NOT_READY. He receives an e-mail when it becomes READY and before its first trade. The drill is the one
admission of a NOT_READY product, exactly as 5.1 defines it.

FV-L4. BRAINS MAY PROPOSE ANY PRODUCT; AN OFF PRODUCT IS NEVER TRADED.
- The decision schema v2 (FV24) lets a brain state a view and a product preference for any product. A proposal for an OFF or
  unready product ends as NO_TRADE with the code PRODUCT_OFF or PRODUCT_NOT_READY, journaled (so learning can see what was
  skipped). Brains see the switch states as read-only data. No brain output, plan, arming or lineage can name a switch.
- The brains choose WHAT and WHEN on a coin; code chooses the venue (MV C18) and the concrete contract (strike, expiry, product)
  from a closed rule set (FV25).

FV-L5. ONE RISK ENGINE; ONE BET PER COIN ACROSS VENUES AND PRODUCTS. A spot holding, a margin position, an option position (by its
delta-equivalent) and a perpetual on the same coin are one bet. Two products on one coin are allowed together only as a declared
TWO_LEG (MV15) or option STRUCTURE (section 7.5), each with its own exact risk.

FV-L6. ACCOUNT MODES. Per venue as section 5.7. The program never switches an account mode, account level, unified wallet or
portfolio-margin mode, and never sets a margin mode other than ISOLATED on a futures position (his ceiling MARGIN_MODE). The only
mode writes are the existing flat-only ones (MV22, KR-W5). Cross-scope margin (Binance cross, OKX cross, Bybit spot margin, Kraken
spot margin) is refused by margin.cross_allowed = false even when MARGIN is ON. Options of a unified or portfolio-margined account
live only in a slot whose cross liquidation cannot reach futures and that holds no futures (Bybit SUB, Kraken SUB).

FV-L7. MONEY MOVES ONLY BY HIM.
- No transfer between wallets, accounts, sub-accounts or venues; no withdrawal; no deposit-address, Earn, loan-management or
  convert-to-fiat path. Each is a never-granted SCOPE word and refused by name in sbox.
- Borrow and repay are a SEPARATE write class, allowed only inside an ISOLATED margin pair of a MARGIN product that is ON:
  borrowing only as part of an entry order (Binance sideEffectType AUTO_BORROW_REPAY with autoRepayAtCancel true; OKX isolated
  MARGIN order; Kraken leverage on AddOrder, refused while cross-scope); a standalone REPAY is RISK_REDUCING and always allowed; a
  standalone BORROW is refused by name (Binance POST borrow-repay type BORROW, Bybit /v5/account/borrow and fixedborrow, OKX
  spot-manual-borrow-repay with side borrow, set-auto-loan).

FV-L8. SAFE BOX CEILINGS PER PRODUCT. His ten CeilingKeys apply to every product. MARGIN_MODE = ISOLATED binds every FUTURES
position on every slot and every MAIN account; the only account in cross is a SUB slot that holds options only (Bybit, valid only
if he answers Q-FV-8 yes; Kraken SUB, Q-FV-31), and the SI AMENDMENT FV states this scoped G4/G15 rule. Every product adds its own
class-H numbers (section 7.9), held by sbox in CeilingView, changed only on the safe-box page, "proposed default, not financial
advice, to be calibrated". The guard computes each product's W, A_v term and fence from its own reads (section 7.8).

FV-L9. WRITE PATHS LIVE ONLY IN THEIR PRODUCT'S MODULE. Every product write path (Binance /api/v3/order and orderList,
/sapi/v1/margin/order, /eapi/v1/order; Bybit category spot and option writes, /v5/spot-margin-trade, /v5/spread/order; OKX tdMode
cash, MARGIN, OPTION and EVENTS writes, /api/v5/sprd/order; Kraken api.kraken.com AddOrder, AmendOrder, CancelOrder, the RFQ
writes) may appear only in the file that FV_WRITE_HOMES names for it, with an exact grant; anywhere else it is a static finding.
Until a product's trade task runs, its row is absent and every occurrence is a finding (exactly the effect of MV law 5 today).

FV-L10. TERMS, QUIZZES, ACTIVATIONS AND AGREEMENTS ARE HIS. Refused by name for the program: Binance /fapi/v1/stock/contract,
/papi/v1/um/stock/contract, /eapi/v1/stock/contract, /sapi/v1/equity/account/disclaimer, margin isolated account enable/disable;
Bybit /v5/user/agreement, /v5/spot-margin-trade/switch-mode, set-margin-mode on SUB, upgrade-to-uta; OKX set-account-level,
activate-option, activate-feature, set-settle-currency, set-auto-loan, set-collateral-assets; Kraken unified-wallet enablement and
options enablement. The program READS their state where an API exists and otherwise asks him to confirm on the safe-box page.

FV-L11. SHORT OPTIONS WITH UNDEFINED OR LARGE RISK ARE REFUSED by options.short_uncovered_allowed = false (class H), whatever the
OPTION switch says. No code path for them is built in this plan; the flag makes the refusal explicit.

FV-L12. HOLDINGS THAT ARE NOT THE BOT'S ARE NEVER SOLD OR PLEDGED. Spot SELL and margin collateral are capped at the bot-owned lot
quantity, in core AND in sbox (sbox counts its own signed fills). His own coins and stables in any wallet are FOREIGN: excluded from
E_v and from the bot's exposure, shown separately in the portal (Q-FV-14).
- Bot capital in a SHARED wallet is explicit: a class-H designation per (venue, slot, asset), bot_capital.<venue>.<slot>.<asset>,
  set by him on the safe-box page (Q-FV-32). Defaults: the futures pools already designed (Binance USD-M and COIN-M wallets, the
  Bybit MAIN USDT/USDC, the OKX trading-account USDT, the Kraken flex wallet) count as today (whole balance, so futures goldens are
  unchanged); every coin in a shared wallet defaults to 0 (FOREIGN); a stable pool newly used by a non-futures product (Binance
  Spot, Kraken Main, OKX trading account for spot) has NO default: switching that product ON asks him for the amount, and
  WALLET_FUNDED uses it. sbox counts bot coins and bot stables from its own signed fills plus the designation, never from core.
- Unified accounts (Bybit MAIN, OKX trading account): the venue takes inverse-contract margin from the whole coin balance and
  settles inverse PnL in it. So INVERSE_PERPETUAL and DATED_INVERSE on coin c stay NOT_READY while c's balance holds any foreign
  quantity or bot spot-lot quantity beyond the designated inverse collateral; sbox refuses an inverse entry whose margin would draw
  on foreign or lot quantity (GUARD.COLLATERAL_NOT_BOT). OKX MARGIN requires mgnIsoMode `automatic` and ccy = the quote (never
  auto_transfers_ccy, which may take base coin as collateral).
- The P4 collateral rule "every pool whose asset is not a stable USD asset is such a holding" (risk_book.py:36-44) is narrowed by
  the P4 AMENDMENT FV: a coin pool is a long holding only for its BOT quantity (designated collateral + bot lots); foreign quantity
  is neither equity nor exposure. Binance COIN-M pools keep their whole-wallet designation, so R0-R11 goldens stay unchanged.

FV-L13. UNVERIFIED VENUE FACTS stay behind a capability flag with the conservative branch, each naming the step that settles it
(section 16). No task flips one without the evidence row (MV law 13).

FV-L14. HONESTY. The portal and the e-mails show per product: the fees actually measured, the venue minimums, why a product is
NOT_READY, and when a trade is impossible at his size (section 7.10). Nothing simulated is shown as real.

FV-L15. THE TIMING IS HIS DECISION (Q-FV-29, C-FV21). FV0 and FV1 (seams and the scanner hole, no product) are before P5-E0/E1 in
both options (Q-FV-20). Default (A), his standing rows readme :163 and :157: every FV build task, its hardening round and its
verifier rows land before GO LIVE; GO LIVE does not wait for drills of products he left OFF, for history-dependent lab promotion
(FV26 lineages) or for his own account acts. Alternative (B), if he chooses it: futures GO LIVE first; every other FV task after
it, recorded in readme-answers as his departure from :163. In both options parallel work means new files in the SAME checkout with
disjoint ownership (readme 2026-10-21), never a new worktree lane.

FV-L16. The MV laws 2 (exchange read-only for tests, Fakes only, transport spy), 3 (class H/C only), 7 (secrets), 8 (no downloads,
no new dependency), 9 (static pins change only in their task), 10 (no git writes by engineers), 11 (RouterOS commands he runs) and
the KR laws 3, 8, 9, 10, 11 apply to every FV task unchanged.

### 6.2 THE GATE (every task leaves it GREEN)

- (a) `C:/Python314/python.exe -I scripts/linux_gate.py gate --label FV<n>`: tools (ruff check, ruff format --check, mypy --strict,
  lint-imports, lock verify) plus the full pytest suite in legs A and B; ledger-exact while scripts/linux_ledger.json exists.
- (b) `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label FV<n>` for tasks marked arm64 (signing, books, chains, perf).
- (c) `C:/Python314/python.exe -I scripts/linux_gate.py container --label FV<n>` for tasks marked container.
- Cloud sessions run the same tools and both pytest legs with the same Python 3.14 and locked packages and say so (AGENTS.md 3);
  the laptop gate stays authoritative. Router changes go ONLY through `C:/Python314/python.exe -I scripts/sync_state.py deploy`.
- Mutation discipline (MV 5.2): each listed mutation is applied by a scratch script under C:/Users/NSDAA/CRYPTO/.cache/fv-impl/FV<n>/,
  one at a time; the named test must go RED; the tree is restored and the gate re-run GREEN; the verifiers re-run every list twice;
  a surviving mutation is a finding to fix, never a test to delete. No retry-away, no raised skip ceiling, no new ledger entry.

### 6.3 User decisions bound (docs/spec/readme-answers.md)

| Row | Decision | Where bound |
|---|---|---|
| 2026-10-23 section | every product built on all four; futures only by default; his per-exchange, per-product switch; AI never; allowed in Saudi Arabia | whole plan; FV-L1..L4; section 5 |
| :84 Scope | superseded | 2.2 |
| :76, :78, :103 | key model; laptop key keeps every trade permission, options and FIX ON (WARN) | C-FV5; FV5 |
| :151 | nothing trades without the brains | FV-L4; FV24; drills |
| :156, :161, :162 | connect in the portal; per-exchange switches; key check before save | FV27 (switch matrix next to the venue switches); FV5 (per-product key check lines); FV31 (check before save for every SUB and SPOT_API slot) |
| :157, :163 | GO LIVE when the program is complete; every capability known today built before GO LIVE | FV-L15, C-FV21, Q-FV-29 (default keeps both) |
| :158 (MV Q1-Q23), :174, Q-KR1, Q-KR5 | crypto only on Bybit/OKX/Kraken; no Kraken spot key; FF_ never used | C-FV9, C-FV4, C-FV22; Q-FV-3, Q-FV-9, Q-FV-30; 2.2 rows |
| :158 Q7 | never cross margin | C-FV3, FV-L8 (scoped exception, only with his Q-FV-8 yes) |
| :169 | record everything; no age prune; 10 % free reserve | RC-FV1 (8.2) |
| :173 | SAFE BOX: the bot deploys its own changes except the safe box | the product switch, every product ceiling, every readiness item and the licence flag are safe-box state (his tap) |
| :168, :147 (5) | P5 defaults; his savings advice | FV-L12 foreign holdings |
| 2026-10-23 R11 D1-D12 | R11 completion defaults | FV0/FV1 slot after P4-V (never inside P4 chunk B); D11/D12 leverage rule reused for margin leverage |
| 2026-10-19 one canonical checkout; 2026-10-21 parallel in the SAME checkout | no new worktree, branch or lane | 10.1 (same checkout, disjoint new files, one coordinator for shared pins) |

=====================================================================================================
## 7. THE RISK MODEL PER PRODUCT (exact formulas and safety defaults)
=====================================================================================================

Every number below is a "proposed default, not financial advice, to be calibrated" (MV law 3). Every formula is Decimal (or
Fraction in the oracles); losses and reserves round UP (ROUND_CEILING), equity and headroom round DOWN; no math.exp, log or pow
(RSK-3): a power with an integer exponent is a loop of multiplications.

### 7.0 Notation and what stays from P4 and the SAFE BOX

- E_v: the venue's equity for sizing = the sum over EVERY pool of EVERY account slot of min(wallet, margin balance) (SI 4.5,
  widened by C-FV10). Stable pools 1:1 (USDT, USDC); USD and USDⓈ pools through conv (SI 6.D, the USDT_USD_BASIS_B latch 0.02);
  coin pools at the index (COIN-M rule, Q24). Only the bot's part of a shared wallet counts (bot_capital designation plus bot
  lots, FV-L12); FOREIGN holdings are excluded.
- r_eff = min(RISK_PER_TRADE ceiling, the venue's guard step, the canary cap, the family's max_risk_fraction) (SI G6, P4).
- B = LIQ_BUFFER_MULT (3); a = 0.002 (futures stop slippage allowance); f = the taker-fee ceiling of (venue, family), class H.
- s_dn(c), s_up(c): P4 stress_move of coin c per side (max of the worst 1-day adverse move over cvar_max_days, the crash-day
  constant, the family floor; risk_stats.py:1407-1427).
- Every P4 cap stays in force for every product: one position's stress at most 0.03 E, the book's stress at most 0.12 E, the margin
  budget 0.60 E, OPEN_POSITIONS 10 over all venues and products (SI G8), FHS CVaR, sector and cluster caps, the liquidity limits of
  P4 AMENDMENT 1 per family.
- Every new rule has a core twin (decide(), FV9/FV10) and an independent guard twin (sbox GR-1, FV11) computed from sbox's own reads.

### 7.1 Spot (families SPOT, SPOT_TOKENIZED; STOCK in 7.6)

Admission. Quote asset in STABLE_QUOTES_v (Binance USDT, USDC; Bybit USDT, USDC; OKX USDT, USDC; Kraken USD, USDT, USDC); pairs
quoted in a coin (ETHBTC) or a fiat other than USD are not traded (Q-FV-12). Pair status trading/online; the family's liquidity
limits.

Sides. A BUY opens or adds (ENTER_LONG, ADD). A SELL only reduces bot-owned lots. ENTER_SHORT on spot is refused
(RISK.SPOT_SHORT_NEEDS_MARGIN); a short is a MARGIN product.

Inventory ledger (FV22; sbox keeps its own count from the fills it signed). A lot = (venue, slot, asset, qty_owned, cost, ts),
qty_owned = filled quantity minus any fee charged in the base asset (from the fill's commission fields). L_bot(x) = the sum of open
lots of asset x; q_lock(x) = the quantity held by our own resting SELL orders and spot stops on x.
BNB fee deduction (Binance; reviewer-sourced fact, UNVERIFIED U-FV-32: the "pay fees and margin interest with BNB" toggle, SAPI
bnbBurn with spotBNBBurn and interestBNBBurn): fees and margin interest paid in BNB would spend his BNB and leave the bot's BNB lot
count above the real balance. Binance SPOT and MARGIN readiness therefore requires sbox to read both toggles OFF (ACCOUNT_MODE
item); if he wants them ON, BNB-paid fees are booked against a designated BNB bot pool (bot_capital.BINANCE.MAIN.BNB) and entries
are refused while that pool cannot pay them.
- SELL q is admissible only if q ≤ L_bot(x) − q_lock(x) (+ the quantity of the order it replaces). Core: RISK.INVENTORY_NOT_OWNED;
  sbox: GUARD.INVENTORY (categorical). His coins are never sold.

Protection. spot.require_stop = true: a VALID_STOP_SPOT (7.8) on the whole bot-owned quantity within 10 s of a fill that grew it,
else entries on that venue are refused (the G14 (5) rule). The stop distance used for sizing is floored:
  S_eff = min(S, P × (1 − g)),  g = spot.min_stop_gap = 0.02.
Spot stops trigger on last or index price (spot has no mark price), so the slippage allowance is larger: a_s = spot.stop_slippage
= 0.005.

Per-trade risk:
  W_spot = q × [ (P − S_eff) + f × (P + S_eff) + a_s × S_eff ]   and   W_spot ≤ r_eff × E_v.

Stress (no leverage bound: cash has no isolated cap):
  W_stress = q × P × s_dn + 2 × f × q × P.

Cash: q × P × (1 + f) ≤ Cash_free(pool) = the bot's designated stable balance of the pool (FV-L12) − the notional of our own
resting BUYs − (on unified accounts, Bybit MAIN and OKX) the margin in use by futures. RISK.CASH_INSUFFICIENT.

Inventory cap: Σ over bot lots of (qty × bid_g) + q × P ≤ spot.max_inventory_share × E_v, spot.max_inventory_share = 0.50.
RISK.LIMIT_INVENTORY.

Margin budget: on unified accounts (Bybit MAIN, OKX) spot notional counts 1:1 inside P4's margin budget (0.60 E) because it uses
the same collateral; on separate-wallet venues (Binance Spot wallet, Kraken SPOT_API) it counts only inside its own pool.

Equity of a spot pool: the bot's designated stable cash + Σ bot lots × bid_g (bid at most 3 s old; else the index; else the lot
counts 0).

Exposure rows: + qty × price long delta on coin c (bot lots), in net, underlying (one bet per coin, FV-L5), cluster, sector and
CVaR (linear in delta, so the P4 statistics apply unchanged).

Fees: f = spot.fee_ceiling[v], proposed Binance 0.0010, Bybit 0.0010, OKX 0.0010, Kraken 0.0080 (Kraken Tier 1 is 0.40 % maker /
0.80 % taker as read on the fee page, UNVERIFIED as current; DOC KR P8). sbox measures the fee of every spot fill it signed (the G6K
rule); while the newest measured rate exceeds f, spot RISK_INCREASING on that venue is refused (GUARD.FEE_ABOVE_CEILING).

### 7.2 Margin (family MARGIN; isolated pair only)

State per isolated pair j (slot, symbol): own collateral C_j (stable, moved in by him), base held A_j, debt D_j (quote, long) or
B_j (base, short), accrued interest I_j, venue liquidation margin level ML*_j.

Rates and horizon:
- r = max(current hourly rate, next published hourly rate) × ρ, ρ = margin.rate_stress = 2 (Kraken: rollover fee per 4 h / 4).
- Refuse when the raw annual rate (raw hourly × 8760) > margin.max_apr = 0.25 (RISK.BORROW_RATE_TOO_HIGH).
- H = margin.max_hold_hours = 72: at H the position is closed (time stop, RISK_REDUCING).
- Interest bound: Int(X) = X × ((1 + r)^H − 1), (1 + r)^H by H multiplications, rounded up.

Long (buy q base at P with own collateral C_u ≤ C_j):
  D = q × P × (1 + f) − C_u;   L_m = q × P / C_u ≤ min(margin.max_leverage = 3, the venue's pair maximum);
  q_net = q minus any base fee;
  P_liq,L = ML* × (D + Int(D)) / q_net.

Short (borrow q base, sell at P):
  K = C_u + q × P × (1 − f);
  P_liq,S = K / (ML* × (q + Int(q))).

Buffer law (the futures rule, same B):
  long:  P_liq,L ≤ P − (B + 1) × (P − S);   short:  P_liq,S ≥ P + (B + 1) × (S − P).
Interest raises the debt over time, so the liquidation price is computed with the debt at the END of H at the stressed rate.
Failure: RISK.LIQUIDATION_TOO_CLOSE (the existing P4 refusal).

Per-trade risk (a stop is mandatory for every margin entry, margin.require_stop = true, RISK.MARGIN_NEEDS_STOP):
  W_long  = q × [ (P − S) + f × (P + S) + a × S ] + Int(D) + fee_open;
  W_short = q × [ (S − P) + f × (P + S) + a × S ] + Int(q) × S + fee_open.
fee_open = the venue's borrow opening fee (Kraken 0.01-0.05 %, DOC KR P10; 0 elsewhere unless read).

Stress (λ = the venue liquidation fee rate: Binance 0.02, Kraken 0.02, OKX the taker rate; VERIFY):
  long:  min(q × P × s_dn, C_u + λ × D) + 2 × f × q × P + Int(D);
  short: min(q × P × s_up, C_u + λ × q × P_liq,S) + 2 × f × q × P + Int(q) × P × (1 + s_up).

Book caps: Σ_j (D_j + I_j + (B_j + I_j^b) × index) + Σ_pending (D_k + Int(D_k)) ≤ margin.max_debt_share × E_v,
margin.max_debt_share = 0.25 (RISK.LIMIT_LIABILITY), in core AND in sbox. The pending term counts the borrow of EVERY resting or
in-flight margin entry: Binance AUTO_BORROW_REPAY borrows when the order is placed and interest runs while it rests (BY §2 says the
same for Bybit resting orders); sbox takes the borrowed amount from its own read of the pair (or, until read, the entry's maximum
borrow D_k = q × P × (1 + f) − C_u), and the interest reserve Int() of 7.2 covers it from placement. A borrowable read below the
need gives RISK.BORROW_UNAVAILABLE (no partial borrow).

Exposure rows: long = + q_net delta on the base and a liability row −(D + I) in stable (no delta; a cost); short = −(q + I_b)
delta on the base (a liability that grows with price) and + K stable. No credit between an asset and a liability of different coins.

ML* is an ASSETS-TO-LIABILITIES level (the formulas above). Each venue's own liquidation ratio is converted to it, never copied.
ML* per venue (MarginModel rows in FV9, VERIFY each; the conversion kernels and their Fraction oracles in FV2):
- Binance isolated 1.18 at 3x, 1.15 at 5x, 1.05 at 10x (the row of L_m rounded UP to the next tier; DOC BN P2/P3). Binance's
  margin level is already assets / liabilities.
- OKX: its "100 %" is a different ratio, equity / (maintenance margin + liquidation fee), with mmr = |liability + interest| × the
  position tier's mmr% (OKX help "iv-isolated-margin-mode", fetched by a reviewer 2026-10-23; research okx.md:228-231 gives only
  the 300 % / 100 % levels). Liquidation therefore starts at equity = mmr + fee, NOT at zero equity. The equivalent level is
  ML*_OKX = 1 + mmr_tier + λ_eff, where mmr_tier comes from sbox's signed interest-limits / position-tier read and λ_eff is the
  liquidation-fee rate per unit of liability (if OKX charges it on position value, λ_eff = λ × position value / liability, which at
  L_m = 3 is 1.5 λ; the fee basis is VERIFY, the larger reading is used until verified). FV2 also implements OKX's own ratio
  formula against a Fraction oracle and asserts the two agree; ML*_OKX = 1.00 is a mutation that must go RED.
- Kraken margin_stop 40 % on its own definition (equity / used margin), converted in its row (DOC KR P10).
- Bybit spot margin: account MMR 100 % (cross-scope, refused).

Cross-scope margin (Binance cross, OKX cross, Bybit spot margin in SUB, Kraken spot margin on the whole Main wallet): refused while
margin.cross_allowed = false (RISK.CROSS_MARGIN_REFUSED, GUARD.CROSS_MARGIN), even with MARGIN ON (Q-FV-5).

Lifecycle (FV18-FV22):
- entry = ONE order carrying the borrow (Binance sideEffectType AUTO_BORROW_REPAY with autoRepayAtCancel true; OKX isolated MARGIN
  order with ccy, auto-borrow UNVERIFIED U-OKX-2; Kraken leverage on AddOrder, cross-scope);
- exit = a reduce with auto-repay (Binance AUTO_REPAY; OKX reduceOnly on MARGIN; Kraken volume 0 close), classified by sbox's
  Effect text (7.8): RISK_REDUCING only up to sbox's own read of the held base (long pair) or of the debt plus interest (short
  pair); a larger quantity is RISK_INCREASING (it would open a new position);
- after every exit a liability read; any residual debt is repaid at once by a standalone REPAY (RISK_REDUCING up to sbox's own
  read of the debt, never refused, in the reserved reduce share of G13);
- interest is a cost booked hourly (never a NAV flow); a venue liquidation of a pair is a HUMAN-only trip (as a futures liquidation);
- a standalone BORROW is refused by name (FV-L7).

### 7.3 Dated futures (DATED_LINEAR, DATED_INVERSE; QUARTERLY_DELIVERY and COIN_M_DELIVERY keep their rows; XPERP)

- Entry: T_settle − now ≥ dated.min_time_to_expiry_s = 172,800 (the P4 value, P4:1323) AND T_settle − now ≥ the plan's maximum hold
  + dated.settle_margin_s = 3,600. RISK.DELIVERY_TOO_CLOSE (existing code). A weekly contract is therefore enterable only in its
  first days (honest consequence).
- Fail-closed: these expiry rules apply to EVERY instrument that carries a settlement or expiry time, whatever its family says
  (OKX stock, commodity and pre-market X-Perps land in TRADIFI_PERPETUAL or PREMARKET_PERPETUAL and still get them); has_expiry is
  a family property for defaults only, never a reason to skip the rule.
- The last 172,800 s are reduce-only. A position may be held to cash settlement (P5 U8) with its stop kept; settlement is a recon
  event (FV22), never an order. No automatic roll: a roll is a close plus a new entry with its own authority.
- W, stress, the G7 leverage line and G9 are the linear and inverse formulas of P4 and SI unchanged, with F_next = 0 (no funding).
  XPERP has funding (has_funding true) and an expiry 60 months out (has_expiry true): funding as a perpetual (OKX FUTURES funding
  endpoint, DOC OK P8), expiry rules as above.
- Settlement prices are venue averages (Bybit last 30 min of the index, mark = estimated delivery price in the last 30 min; OKX
  30 min, U-OKX-8; Kraken 07:30-08:00 in 1-minute partitions; Binance delivery price). Stops stay on mark.
- Settlement fee reserve: Bybit deliveryFeeRate from instruments-info (the 0.05 % versus none conflict is UNVERIFIED, BY §4.7), else
  0.0005; OKX the delivery fee of trade-fee; Kraken 0 until read (UNVERIFIED).
- OKX USDⓈ pools (USD_UM, X-Perps; settle currency USD, USDC or USDG): counted through conv like Kraken's USD pools; an OKX 54073
  depeg answer refuses entries on that pool (NTC). OKX cross daily settlement is not used (isolated only).
- Kraken FF_ books are thin (0 to about 0.78 M USD a day, LIVE): the P4 AMENDMENT 1 liquidity limits decide (most fail today,
  ESTIMATE).

### 7.4 Inverse (INVERSE_PERPETUAL, DATED_INVERSE; COIN_M_* unchanged)

The P4 COIN-M rules and SI formulas apply per venue: W_inv = n × CV × (|P − S| / min(P, S) + 2 × f + a) in USD; the coin pool at the
index; the K_p collateral term of G9 when Q24 = USD; the G7 inverse-long line (already the strictest of the four cases).
Contract values come from the instrument (Binance 100 USD BTC / 10 USD others; OKX ctVal 100 USD BTC / 10 USD others; Bybit qty in
USD), never constants. Bybit inverse in IM is single-asset: his designated coin collateral. On Bybit MAIN and OKX the coin
balance must hold nothing but that designated collateral (no foreign coins, no bot spot lots of the same coin), else the product
is NOT_READY for that coin and sbox refuses the entry (FV-L12); inverse settlement in coin is booked to the designated pool.

### 7.5 Options (OPTION, OPTION_TRADFI)

Instrument facts (per venue, FV13-FV16; VERIFY each): underlying index u, call or put, strike K, settlement time T, multiplier m,
premium asset, settlement asset, tick, minimum quantity, mark price V_m, mark IV σ_m, Greeks δ, γ, ν, θ normalised to "USD per
unit of underlying per contract unit, ν per 0.01 IV, θ per day" by a per-venue unit table pinned by fixtures (UNVERIFIED units;
OKX gives PA and BS forms, DOC OK P10), bid and ask (price and IV), open interest.

Kinds (a closed class-C set, StructureKind): LONG_CALL, LONG_PUT, LONG_STRADDLE, LONG_STRANGLE, CALL_DEBIT_SPREAD,
PUT_DEBIT_SPREAD, CALL_CREDIT_SPREAD, PUT_CREDIT_SPREAD, IRON_CONDOR. Every leg of one structure has the same underlying, the same
expiry and the same settlement price. Calendars, diagonals, ratios, naked shorts, short straddles and strangles, covered calls and
cash-secured puts are NOT in the set (FV-L11, Q-FV-6).

(a) Long premium (LONG_CALL, LONG_PUT, LONG_STRADDLE, LONG_STRANGLE):
  W = Σ_legs n × m × P_leg × FX(premium asset) + Σ_legs (fee_open + fee_close).
No stop, no liquidation (Kraken positions are "margined like futures" and portfolio-margined, which is why Kraken options live
only on the Kraken SUB slot: an option's value never goes below 0, so the loss stays at most the premium; a venue margin call on
SUB is a HUMAN trip). On a cross SUB slot (Bybit, Kraken) premium + fees must be ≤ sbox's own read of that slot's free balance
before the entry, and any slot liability > 0 refuses entries on that slot (C-FV3).

(b) Structures with short legs. With ε_i = +1 for a long leg and −1 for a short leg, quantity n_i:
  payoff Π(x) = Σ_i ε_i × n_i × m × (call: max(x − K_i, 0); put: max(K_i − x, 0));
  net premium N0 = Σ_i ε_i × n_i × m × P_i (positive = paid);
  slope at infinity s_∞ = Σ over call legs of ε_i × n_i × m; s_∞ < 0 means unbounded loss: RISK.STRUCTURE_UNBOUNDED (refused);
  max loss L* = N0 − min over x in {0, K_1, ..., K_k} of Π(x)  (exact: Π is piecewise linear with kinks only at the strikes);
  W_struct = L* + Σ_legs (fee_open + fee_close + settle_fee_reserve).
Example (CALL_CREDIT_SPREAD, short K1, long K2 > K1, n each): L* = n × m × (K2 − K1) − n × m × (P1 − P2).

(c) Legging (built by FV32, the option legging coordinator / StructureCoordinator; HX-FV4 is its adversary). Where the venue has a
native multi-leg order (Kraken RFQ with legs), the structure is one RFQ. Otherwise long legs first: a short leg is sent only after its protecting long leg is FILLED in at least the same quantity; a partial long fill caps the
short leg. During legging the reserve is max(W_struct, Σ long-leg premiums + fees). After options.leg_timeout_s = 30 s the filled
long legs are kept only if they fit as long premium within r_eff × E_v, else closed (RISK_REDUCING).
Closing or cancelling a protecting long leg while its short leg is open is RISK_INCREASING (the G14 cover rule for options): refused
for SYSTEM origin, full checks for the others. Short legs close first.

(d) Short options outside these kinds: refused by options.short_uncovered_allowed = false (RISK.SHORT_OPTION_REFUSED,
GUARD.STRUCTURE), whatever the OPTION switch says (FV-L11).

(e) Prices and liquidity: BUY P ≤ min(ask_g, V_m × (1 + options.price_cap)); SELL P ≥ max(bid_g, V_m × (1 − options.price_cap)),
options.price_cap = 0.05. Entry needs (ask − bid) / mid ≤ options.max_rel_spread = 0.10, ask IV − bid IV ≤ options.max_iv_spread =
0.05, our quantity ≤ options.max_oi_share = 0.05 of open interest. LIMIT orders only (Binance and OKX have no option market order).

(f) Greeks and IV freshness: entries need mark, IV and Greeks at most options.greeks_max_age_s = 5 s old; book stress at most 30 s;
else RISK.STALE_GREEKS / GUARD.GREEKS_STALE (race).

(g) Stress (book level, rational). Grid: dS in {−s_dn, −s_dn/2, 0, +s_up/2, +s_up} × u; dσ in {−0.3 × σ_m, 0, +max(0.5 × σ_m,
0.10)}; dt = 1 day. Per leg ΔV = ε × n × m × (δ dS + ½ γ dS² + ν dσ + θ dt). Loss_grid = max over the grid of −Σ ΔV.
  Loss_stress = min(Loss_grid, L_rem) + fees,  L_rem = V_now − min over x of Π(x) (for a long single, L_rem = V_now).
The Taylor bound may be wrong for large moves; the cap by the EXACT remaining max loss keeps the result an upper bound.

(h) Book caps: Σ W of open and pending option positions ≤ options.max_premium_share × E_v = 0.05 × E_v (RISK.LIMIT_PREMIUM);
|Σ ε n m ν| per coin ≤ options.max_vega_share × E_v = 0.002 × E_v per 0.01 IV (RISK.LIMIT_VEGA); the delta-equivalent
X_c = Σ ε n m δ u counts in net, underlying (FV-L5), cluster and CVaR; Loss_stress counts in the 0.03 E and 0.12 E stress caps.

(i) Expiry, exercise, settlement: entries need T − now ≥ options.min_time_to_expiry_s = 86,400 (daily options are excluded by
default). European automatic cash exercise on all four venues (Binance into the Options account; Bybit USDT; OKX in its settle
currency, coin for coin-margined; Kraken USD, no early exercise, the Assignment Program never assigns options; DOC BN P9, BY §4.11,
OK P10, KR P6). A structure may be held to settlement only because every leg settles at the venue's ONE settlement price of that
expiry (VERIFY per venue, FV29 D-OPT2); otherwise it closes at T − options.close_before_s = 7,200. Settlement is a recon event.
Settlement times: 08:00 UTC crypto on all four; Binance TradFi 21:00; Bybit PerpOptions 20:00 or 21:00.

(j) Settlement asset: USDT, USDC 1:1; USD and USDⓈ through conv; coin-settled options (OKX BTC-USD) refused while
options.coin_settled_allowed = false (RISK.COIN_SETTLED_REFUSED), because they need the coin-pool rule (Q24).

(k) Venue option margin is a RESOURCE, never the risk number: the margin a venue holds for a structure's short leg counts in the
0.60 E margin budget. Binance writing needs approval (C-FV17); Bybit options only in SUB (C-FV3); OKX: every option leg uses tdMode
isolated (buyer default isolated, DOC OK P10); if OKX refuses isolated for a short leg (UNVERIFIED), OKX structures with short legs
stay NOT_READY and are never sent cross (the cross pool is shared with free balance, FV-L6); Kraken options only on the Kraken SUB
slot, whose portfolio margin can reach only that subaccount's money (C-FV19; Q-FV-19 "portfolio margin refused" holds for every
slot that holds futures).

(l) Fees: fee_open and fee_close per leg = options.fee_ceiling[v] × u × n × m, the venue cap applied only where VERIFIED (Bybit
taker 0.03 % of index capped at 7 % of premium; Kraken capped at 12.5 % of premium or mark, basis UNVERIFIED FV-KR-U6; Binance
UNVERIFIED; OKX from trade-fee). settle_fee_reserve per leg = the venue delivery rate × (the largest strike + the width) × n × m
(Bybit 0.015 % BTC/ETH, 0.02 % others, capped at 12.5 %; daily options none; others UNVERIFIED, reserve 0.0003).

(m) Who picks the contract: the brain states coin, direction, horizon, volatility view and an optional StructureKind; code picks
the expiry (the nearest expiry with T − now ≥ max(options.min_time_to_expiry_s, the view's horizon)) and strikes (long single:
|δ| in options.delta_band = [0.20, 0.60], the most liquid strike that passes (e); spreads: long leg in the band, width ≤
options.max_width_pct = 0.10 of the index). No AI chooses a strike freely.

### 7.6 Events, exchange spreads, stocks and convert

- OKX EVENT (yes/no shares, 1 USDT face, fully paid): W = n × P + fee_open (taker K1 × C × P × (1 − P)) + the settlement fee on a win
  (DOC OK P12). No leverage, isolated. A separate event bucket: Σ W ≤ event.max_share × E_v = 0.02 × E_v; not counted as coin delta
  (its delta is not published) but counted at full W in the stress caps; entries need event.min_time_to_settle_s = 3,600; "hit"
  markets that settle on touch and "disputed" markets are refused for entries.
- EXCHANGE_SPREAD (Bybit spread combos, OKX Nitro spreads): one combo order; risk is a TWO_LEG (MV15, widened by the MV AMENDMENT
  FV to legs of any family; non-futures legs granted by FV32) with each leg under its own product's rules, gross; admissible only
  when EVERY leg's product is ON and READY (C-FV16); a spot leg creates bot-owned lots; a clearing rejection after a match (OKX
  pendingSettleSz) is an UNKNOWN outcome resolved by recon.
- STOCK (Binance US equities): fully funded, long only, sessions RTH/EXTENDED/24H, halts and LULD (DOC BN P17). No exchange stop
  exists: tradable only when stocks.allow_without_exchange_stop = true (default false, C-FV18); then the sizing W = q × P ×
  max(s_dn, 0.12) + 2 × f × q × P (stress sizing, no stop credit), and the program's own exit runs only inside a session. The GUARD
  bound is different: a stock position is always uncovered, so it counts in A_v at its FULL notional q × P (single stocks gap more
  than 12 % overnight; 7.8 G9). At 200 USD per venue this keeps stock positions very small (honest consequence).
- CONVERT (Binance, Bybit, OKX quote swaps): only between two assets of STABLE_QUOTES_v (for example USDT to USDC to fund a USDC
  pool he chose), never to or from a coin, convert.max_amount_share = 0.25 × E_v per day. A conversion is EITHER his manual act OR
  a request carrying a registered brain authority (readme :151 keeps its two exceptions; no brain-free cash rule exists); it is never
  a strategy. Stable-to-stable is not riskless: the converted amount counts against the depeg latch (USDT_USD_BASIS_B) and as W_conv
  = amount × 0.02 (the latch bound) + fees in the per-trade check; a convert that would leave any pool below the margin it backs
  (for example Futures Convert inside the USD-M wallet) is refused by core and sbox (RISK.CONVERT_DRAINS_MARGIN,
  GUARD.CONVERT_DRAINS_MARGIN).

### 7.7 How each product plugs into Phase 4

Families (FV1; FamilyLimits strict defaults, totality tables keys.py:1449-1496 extended; stress floors as P4:1345):

| Family | is_futures | has_funding | has_expiry | max_risk_fraction | max_leverage | max_spread_bps | stress floor |
|---|---|---|---|---|---|---|---|
| SPOT | no | no | no | 0.005 | 1 | 20 | crypto 0.30 |
| SPOT_TOKENIZED | no | no | no | 0.003 | 1 | 30 | equity 0.12 |
| STOCK | no | no | no | 0.003 | 1 | 30 | equity 0.12 |
| MARGIN | no | no (interest) | no | 0.005 | 3 | 20 | crypto 0.30 |
| OPTION | no | no (theta) | yes | 0.005 | 1 | 1,000 (10 % of mid) | the underlying's |
| OPTION_TRADFI | no | no | yes | 0.003 | 1 | 1,000 | commodity 0.10 / equity 0.12 |
| DATED_LINEAR | yes | no | yes | 0.005 | 5 | 25 | crypto 0.30 |
| DATED_INVERSE | yes | no | yes | 0.005 | 3 | 25 | crypto 0.30 |
| INVERSE_PERPETUAL | yes | yes | no | 0.005 | 3 | 20 | crypto 0.30 |
| XPERP (crypto X-Perps only) | yes | yes | yes | 0.005 | 5 | 25 | crypto 0.30 |
| PREMARKET_PERPETUAL | yes | yes | instrument (OKX pre-market X-Perps carry one) | 0.003 | 2 | 50 | 0.30 |
| EVENT | no | no | yes | 0.002 | 1 | 500 | full W |
| EXCHANGE_SPREAD | per leg | per leg | per leg | 0.005 | per leg | 30 | per leg |
| CONVERT | no | no | no | 0.005 (W_conv = amount × 0.02 + fees, depeg) | 1 | 10 | n/a |

TRADIFI_PERPETUAL keeps its Binance rows and also receives Bybit TradFi and gold-RWA perps and OKX TradFi swaps and stock/commodity
X-Perps (those with an expiry get the dated rules by 7.3's fail-closed rule).
These rows are the strict defaults that FV6, FV9 and FV10 add when each family gets real limits; FV1 adds NONE of them to the
limit-set tables (K-FV19: LIMIT_FAMILIES and RISK_FAMILIES stay the explicit five-family tuple until each widening task, which
declares its limit-set hash re-pin and its effect on stored limit sets, R11 records and paper configs).

- allowed_families default = every family with is_futures true (C-FV6). The product switch is the second gate; from FV4 one Save
  writes both (C-FV6).
- risk_evaluate instrument(): family allowed AND switch ON AND READY; "not delivery means perpetual" becomes has_funding;
  DELIVERY_TOO_CLOSE becomes has_expiry with the dated and option thresholds.
- _book_context: ISOLATED required becomes "the family's loss-bounding mode": futures ISOLATED; SPOT none; MARGIN isolated pair;
  OPTION long premium or structure; anything else ACCOUNT_MODE_UNSUPPORTED.
- risk_book rows: spot lots reuse the COLLATERAL-style long delta row (bot and foreign apart); MARGIN adds LIABILITY rows; OPTION adds
  delta-equivalent rows plus a structure max-loss row; candidates stay linear in the number of units (one structure = one unit), so
  cap_headroom works unchanged; new clip caps: inventory, liability, premium, vega.
- risk_money: cost_to_open per family (spot notional + fee; margin collateral + fee; option premium + fee); interest_estimate;
  margin-level liquidation rows (MarginModel SPOT_MARGIN_<venue>).
- risk_stats: stress per kind (cash, margin, long option, structure, event); option IV shock; correlation group crypto for crypto
  underlyings.
- Codes appended (risk_codes, never renamed): RISK.PRODUCT_OFF, RISK.PRODUCT_NOT_READY, RISK.SPOT_SHORT_NEEDS_MARGIN,
  RISK.INVENTORY_NOT_OWNED, RISK.LIMIT_INVENTORY, RISK.CASH_INSUFFICIENT, RISK.MARGIN_NEEDS_STOP, RISK.BORROW_UNAVAILABLE,
  RISK.BORROW_RATE_TOO_HIGH, RISK.LIMIT_LIABILITY, RISK.CROSS_MARGIN_REFUSED, RISK.EXPIRY_TOO_CLOSE, RISK.LIMIT_PREMIUM,
  RISK.LIMIT_VEGA, RISK.STALE_GREEKS, RISK.SHORT_OPTION_REFUSED, RISK.STRUCTURE_UNBOUNDED, RISK.STRUCTURE_INCOMPLETE,
  RISK.COIN_SETTLED_REFUSED, RISK.EVENT_TOO_CLOSE, RISK.CONVERT_DRAINS_MARGIN, RISK.COLLATERAL_NOT_BOT; NTC.PRODUCT_READY;
  NTC.PRODUCT_FUNDING_NEEDED. GuardCode gains (FV1 seam, FV11 rules): PRODUCT_OFF, PRODUCT_NOT_READY, PRODUCT_RECORD_LOST,
  PERMISSION_UNACKNOWLEDGED, SLOT_SCOPE, COLLATERAL_NOT_BOT, CONVERT_DRAINS_MARGIN, INVENTORY, STRUCTURE, CROSS_MARGIN.

### 7.8 The SAFE BOX fence per product (GR-1 extension, FV11; P4 AMENDMENT 8 mirror in FV9/FV10)

| Rule | Futures today (SI 4.5) | Spot | Margin | Options / structures | Events, spreads |
|---|---|---|---|---|---|
| G1 ALLOWLIST | exact rows | exact rows per product AND per slot (SUB admits only category=option writes; a write signed with the wrong slot's key is GUARD.SLOT_SCOPE); `licensed` flag per segment; refused while OFF (G3 also) | entry rows carry the borrow side effect; standalone borrow refused by name; repay row RISK_REDUCING up to sbox's own debt read | LIMIT rows only; Kraken RFQ requester rows (SUB slot only); no MMP rows | exact rows |
| G2 PERMISSIONS | non-futures write permission = ON (refuse all) | per product (C-FV2) from FV5; a permission newly seen and not acknowledged refuses that venue | per product; Binance enableMargin needed when MARGIN ON and, until U-FV-5 is settled, Binance MARGIN stays NOT_READY (conservative branch, FV-L13) | per product | per product |
| G3 SWITCHES | LIVE, HALT, venue STARTED, freshness | + his product switch ON and READY (per segment) from sbox's own record, the family worked out by sbox from its own instrument catalogue (FV-L2); the drill admission of 5.1 only; bid/ask at most 3 s | + borrow rate at most 3,600 s old | + Greeks/IV at most 5 s | + event market state |
| G4 FORM | LIMIT, ISOLATED, stop on loss side | BUY LIMIT; SELL ≤ bot-owned; stop below P | LIMIT, isolated pair, stop mandatory | LIMIT on premium; kind in the closed set; legging order | combo LIMIT |
| G5 AUTHORITY | registered authority covers coin and side | + product | + product | + product, StructureKind, max loss | + product |
| G6 PER-TRADE | W ≤ r_eff E_v (linear, inverse) | W_spot of 7.1 | W_long / W_short of 7.2 | W or W_struct of 7.5 | W of 7.6 |
| G6F FUNDING | next funding reserve | none | interest reserve Int() | none | per leg |
| G7 LEVERAGE | L ≤ 50 and the buffer line | n/a (cash) | L_m ≤ margin.max_leverage and the interest-loaded buffer law | n/a | per leg |
| G9 HEADROOM, A_v | X_pos per position | covered: X_pos at S* × (1 − a_s); UNCOVERED spot, tokenized spot and stock quantity at FULL notional q × P (the analogue of "isolated margin + liquidation fee", a true upper bound; the first 10 s after a fill that grew it at W to S, as SI); s_dn is used only for sizing caps, never as the guard bound | X_pos + I_T; liabilities at the adverse index; uncovered pair at its own collateral + λ × debt | each position's W (long) or structure L_rem | full W |
| G12 PRICE | worst-price limit per family | spot slippage cap | spot cap | options.price_cap against the guard's own mark | per leg |
| G14 PROTECTION | VALID_STOP cover | VALID_STOP_SPOT cover of bot lots | VALID_STOP on the pair | removing a protecting long leg = RISK_INCREASING | per leg |
| G15 SETTINGS | ISOLATED, flat-only | none | no mode writes (margin isolated account enable is his act, FV-L10) | no MMP, no set-greeks writes | none |
| G18 IP WEIGHT | per pool | spot pools (Binance api/ 6,000/min; Kraken spot counter) | /sapi UID weights (margin order 6, 1,500 with borrow) | Binance options 400/min, orders 100/min (LIVE) | per venue |

VALID_STOP_SPOT forms (pinned in data/allowlist/<venue>.json; UNVERIFIED until the spot drill D-SPOT3):
- Binance: STOP_LOSS (market on trigger) SELL, quantity ≤ the bot-owned lot, GTC (spot triggers on last price);
- Bybit: order/create category=spot, orderFilter StopOrder or tpslOrder, Market, triggerPrice (spot trigger kind UNVERIFIED);
- OKX: order-algo conditional on SPOT, slOrdPx −1, slTriggerPxType index if SPOT accepts it, else last (UNVERIFIED);
- Kraken: AddOrder ordertype stop-loss, trigger index (DOC KR P8).
A spot stop locks its quantity (q_lock); it is not reduce-only, so the guard checks it against the bot-owned lots itself.

Effect per product (C-FV20; part of the SI AMENDMENT FV; computed ONLY from sbox's own counts: its signed fills, its own reads,
never a declared effect). In addition to the SI 4.5 RISK_REDUCING list:
- Spot (Binance, Bybit, OKX, Kraken SPOT_API): a SELL, or a VALID_STOP_SPOT / spot stop, of quantity q on asset x is RISK_REDUCING
  iff q ≤ L_bot(x) − q_lock(x) + (the quantity of the own order it replaces); otherwise RISK_INCREASING (and categorically refused
  by GUARD.INVENTORY). A cancel of an own resting BUY is RISK_REDUCING.
- Margin: an exit carrying auto-repay (Binance AUTO_REPAY, OKX reduceOnly on MARGIN, Kraken close) is RISK_REDUCING iff it is a
  SELL of at most sbox's own read of the pair's bot base A_j (long pair) or a BUY of at most sbox's own read of the debt B_j + I_j^b
  (short pair); a larger quantity is RISK_INCREASING (a margin BUY with AUTO_REPAY above the debt would open a new long). A
  standalone REPAY of at most sbox's own read of the debt plus interest is RISK_REDUCING.
- Options and structures: a SELL to close of at most sbox's own long quantity of that option is RISK_REDUCING, EXCEPT a protecting
  long leg while its short leg is open (RISK_INCREASING, the G14 cover rule); a BUY to close of at most the own short quantity is
  RISK_REDUCING; OKX option closes, Kraken RFQ closes (on SUB) the same.
- Events: a SELL of at most the own shares of that outcome is RISK_REDUCING.
- Everything else of these products is RISK_INCREASING; a SYSTEM-origin request may never be RISK_INCREASING (SI rule kept), so
  B1, the 72 h margin time stop, the T − 7,200 s option close and the residual REPAY are all RISK_REDUCING by this text.
- These exits pass under OFF, NOT_READY, PRODUCT_RECORD_LOST, HALT, venue STOP and expired authority (FV11 tests).
- Properties G-P7 and G-P8 are extended to spot, stock and margin pools (oracle: uncovered spot/stock at full notional, margin
  pairs at collateral + liquidation fee), and FV11 mutations "spot SELL over the bot lots classed reducing" and "AUTO_REPAY BUY over
  the debt classed reducing" must go RED.

### 7.9 Safety defaults (class H, AI NEVER, held by sbox with his ceilings; his Save on the safe-box page changes them)

| Key | Default | Meaning |
|---|---|---|
| product.switch.<venue>.<family> | the explicit DEFAULT_SWITCH row (the "Default" column of 5.2-5.5; TradFi and pre-market OFF on Bybit, OKX, Kraken) | the product switch (FV-L1); fail-closed to OFF if the record is lost |
| product.permission_ack.<venue>.<slot> | empty | the non-futures permissions he has acknowledged (C-FV2 drift tripwire) |
| bot_capital.<venue>.<slot>.<asset> | designed futures pools: whole balance; coins: 0; a newly used stable pool: none (asked at switch-ON) | the bot's part of a shared wallet (FV-L12) |
| spot.require_stop | true | every spot entry needs a VALID_STOP_SPOT |
| spot.min_stop_gap | 0.02 | sizing floor of the stop distance |
| spot.stop_slippage | 0.005 | a_s |
| spot.max_inventory_share | 0.50 | bot spot holdings per venue / E_v |
| spot.fee_ceiling.<venue> | BN 0.0010, BY 0.0010, OK 0.0010, KR 0.0080 | taker ceiling; measured fills above it stop spot entries |
| margin.cross_allowed | false | cross-scope margin refused |
| margin.require_stop | true | every margin entry has a stop |
| margin.max_leverage | 3 | L_m bound (D11/D12 rule: a ceiling bounds, never raises) |
| margin.max_debt_share | 0.25 | Σ debts / E_v |
| margin.max_apr | 0.25 | refuse borrowing above 25 % a year |
| margin.rate_stress | 2 | ρ |
| margin.max_hold_hours | 72 | time stop and interest horizon |
| options.short_uncovered_allowed | false | naked and other undefined-risk shorts refused |
| options.coin_settled_allowed | false | coin-settled options refused until Q24 |
| options.max_premium_share | 0.05 | Σ option W / E_v |
| options.max_vega_share | 0.002 | per coin, per 0.01 IV, / E_v |
| options.min_time_to_expiry_s | 86,400 | no entries in the last day |
| options.close_before_s | 7,200 | when legs would not settle together |
| options.price_cap | 0.05 | against the mark |
| options.max_rel_spread / max_iv_spread / max_oi_share | 0.10 / 0.05 / 0.05 | liquidity limits |
| options.greeks_max_age_s | 5 (entries), 30 (stress) | freshness |
| options.delta_band / max_width_pct / leg_timeout_s | [0.20, 0.60] / 0.10 / 30 | code's contract choice and legging |
| options.fee_ceiling.<venue> | BY 0.0003; others 0.0005 until read | fee reserve rate on the index |
| dated.min_time_to_expiry_s / settle_margin_s | 172,800 / 3,600 | dated futures |
| event.max_share / min_time_to_settle_s | 0.02 / 3,600 | OKX events |
| stocks.allow_without_exchange_stop | false | Binance stocks stay untradable until he says otherwise |
| convert.max_amount_share | 0.25 a day | stable-to-stable only; his manual act or a brain authority |
| options.sub_free_balance_rule | true | premium + fees ≤ free balance of a cross SUB slot; any SUB liability > 0 stops entries there |

The ten CeilingKeys are unchanged (K-FV5). Every value above, with its default, and the switch records are put into CeilingView and
into consent.ceiling_set_sha256 in the PRE-GO-LIVE seam (FV1 wire types plus the SI7 owner's record), so a later task only starts
reading a number that is already bound by his GO LIVE consent. A class-H key added after GO LIVE arrives only in a safe-box release
he approves, and that approval rebinds consent.ceiling_set_sha256 in the same sbox.db transaction (like his Save); it is never an
"unattested change" and never voids the lva_. No core release can change the CeilingView shape.

### 7.10 What about 200 USD per venue allows (ESTIMATE; honest)

With E_v = 200 USD and the start step r_eff = 0.005, W ≤ 1.00 USD and one position's stress ≤ 6 USD.
- Spot BTC: the stop floor 2 % gives W ≈ 0.027 × notional (Binance fees) → notional ≤ 37 USD; the stress cap with the crypto floor
  0.30 gives notional ≤ about 20 USD. So spot positions of about 20 USD (futures at leverage 5 allow about 30 USD under the same cap).
  Binance's spot minimum notional is about 5 USDT (UNVERIFIED, read by FV13); Kraken XBTUSD ordermin 0.00006 BTC (about 5 USD) and
  costmin 0.5 (LIVE). At Kraken Tier 1 the round trip costs about 1.6 % (0.80 % taker each way): a spot strategy there needs a large
  edge (honest).
- Isolated margin at 3x: about the same notional (the stress term dominates); about 7 USD own collateral and 13 USD borrowed.
- Options: a BTC option of 0.01 BTC costs about 12-20 USD of premium at the money for a week (ESTIMATE at the BTC mark of about 81,000
  in MV K6) → SIZE_BELOW_MINIMUM at 200 USD. A minimum BTC option fits at about E_v = premium / r_eff ≈ 2,400-4,000 USD at the 0.5 %
  step, or earlier on higher ladder steps; options on coins with smaller units may fit sooner (FV13-FV16 read the minimums).
- Options history: no option lineage can pass the Strategy Lab gates before enough RECORDED chain history exists (no public
  history archive is assumed, UNVERIFIED). RC-FV1 starts recording as soon as the active recorder claim (RC-KR2..4, LIVE latency
  RED) is closed and released (8.2); options are realistically months away.
- Binance Stocks (if he ever sets the flag): counted in A_v at full notional, so a position is at most the daily headroom
  (a few USD at 200 USD per venue).
- OKX events: fully paid shares from about 0.01 USDT: feasible at 1 USD of W.
- New dated and inverse futures: as the perpetuals of the same venue (MV K6); inverse needs his coin funding.

=====================================================================================================
## 8. DATA, RESEARCH, LAB, BRAINS, ROUTING AND PORTAL
=====================================================================================================

### 8.1 Data each product needs (keyless public first; endpoints from the research reports)

| Need | Binance | Bybit | OKX | Kraken |
|---|---|---|---|---|
| Spot instruments, filters, status | GET /api/v3/exchangeInfo (also data-api.binance.vision), delist-schedule | /v5/market/instruments-info?category=spot (no paging) | /api/v5/public/instruments?instType=SPOT | /0/public/AssetPairs (status, ordermin, costmin, leverage, margin_call, margin_stop) |
| Spot book, trades, ticker | depth, trades, bookTicker; WS stream.binance.com:443 (Binance also serves spot streams on 443; a venue port other than 443 is LOCKED by the egress rule) | WS /v5/public/spot (10 args per request) | books, tickers; WS public | WS v2 book (CRC32), ticker, trade (ws.kraken.com:443) |
| PRIVATE user data (fills, order state) | spot: userDataStream.subscribe.signature on wss://ws-api.binance.com:443/ws-api/v3 (the REST listenKey path is gone from the Spot list); margin: POST /sapi/v1/userListenToken (24 h max) then subscribe.listenToken on ws-api; options: POST /eapi/v1/listenKey (60 min) then fstream /private/ws; stocks: listenKey and wss://nbstream.binance.com/equity | wss://stream.bybit.com/v5/private (order.spot, position.option, greeks; SUB slot its own connection) | ws.okx.com private (as designed) | spot: wss://ws-auth.kraken.com with a token from GetWebSocketsToken (SPOT_API slot); options: futures /ws/v1 on the SUB key |
| Option chain, mark, IV, Greeks | /eapi/v1/exchangeInfo, /mark, /depth, /ticker, openInterest; WS <underlying>@optionMarkPrice, @optionTicker | tickers?category=option (mark IV, Greeks), historical-volatility, delivery-price; WS /v5/public/option | /api/v5/public/opt-summary, instruments OPTION, estimated-price; WS opt-summary | instruments?contractType=options, /tickers/{symbol} (markIv, greeks); WS ticker greeks |
| Borrow rates and availability | /sapi/v1/margin/next-hourly-interest-rate, interestRateHistory, maxBorrowable, available-inventory (signed or API-key header; UNVERIFIED keyless) | /v5/spot-margin-trade/data (VIP margin data, keyless), position-tiers, max-borrowable (signed) | /api/v5/public/interest-rate-loan-quota (keyless); account/interest-rate, interest-limits, max-loan (signed) | AssetPairs margin fields; rollover rates on the fee page (UNVERIFIED as an API field) |
| Dated futures calendar, settlement | delivery-price; contractType | delivery-price, delivery-record; deliveryFeeRate | estimated-price, settlement-history, delivery-exercise-history | instruments lastTradingTime, isExpired; ?expired=true |
| Events, spreads | — | /v5/spread/instrument, orderbook, tickers | /api/v5/public/event-contract/series, events, markets; /api/v5/sprd/spreads, books | — |
| Fees | /api/v3/account/commission (signed) | /v5/account/fee-rate (signed) | /api/v5/account/trade-fee (signed) | /0/private/TradeVolume (spot and derivatives, signed) |

Rules: the watch set stays bounded (MV C10: at most 40 symbols per venue for streams; option chains only for the underlyings of the
watch set, at most BTC and ETH plus the coins he names); full-universe WebSockets are not used; REST scans at the MV 60 s cadence;
every reader is keyless unless the row says signed (signed reads go through sbox, SI).
Private streams (owner rule): sbox signs and holds every private user-data stream of every product, exactly as it relays Bybit
/v5/private and the futures user streams today (core never opens a signed connection, FV12). For each stream the owning task
names: who signs (sbox, per slot key); the listen-token or listenKey lifetime and its renewal well inside it (Binance margin 24 h,
options 60 min, Kraken token 15 min unless used, UNVERIFIED); reconnect with overlap; and gap recovery by an unconditional REST
resync (open orders, positions or lots, balances, trades since the last id), as BX-DC-11 does for futures. Owners: Binance spot,
margin, options, stocks in FV13 (reads) with the sbox relay in FV11; Bybit spot and SUB in FV14 with FV11; OKX in FV15 with FV11;
Kraken spot (ws-auth) and SUB options in FV16 (signer part). FV22 consumes them for recon; the trade faces' async acks
(ACCEPTED_PENDING) depend on them. Egress rows (NEEDS_ROUTER_ACT, port 443 only): ws-api.binance.com, stream.binance.com,
eapi.binance.com, nbstream.binance.com (FV11); api.kraken.com, ws.kraken.com, ws-auth.kraken.com (FV16).

### 8.2 Recording (RC-FV1; Q-FV-13) and its cost

Slot and owner: the router recorder is under an ACTIVE claim today (HANDOFF work board row "RC-KR2 review, router deploy of
RC-KR2..4", a Codex session on win-naji: "LIVE still RED ... Canonical frozen"; RC-KR4 is accepted only at loop_p99 ≤ 20 ms, KR:986).
RC-FV1 is therefore slotted AFTER that RED is closed and the claim is released, or it is done by that claimant; nobody else touches
the recorder files meanwhile (AGENTS.md 1.3). It is a SEPARATE recorder process (its own lock, its own loop budget and lag rows, its
own --selftest), so it can never push the RC-KR4 latency acceptance further RED. Its files live beside the tape recorder in
`.cache/recorder/` (not `.cache/venues/`, which holds venues.py).

RC-FV1 records these keyless captures:
- option chain snapshots once a minute for BTC and ETH on all four venues (mark, mark IV, Greeks, bid/ask, OI; Kraken by symbol);
- spot top of book at 1 Hz for the MV watch set on all four venues;
- borrow rates hourly (keyless sources only: Bybit spot-margin data, OKX interest-rate-loan-quota);
- event-contract and spread tops once a minute (OKX, Bybit).
Cost (ESTIMATE): chains about 190 KB per venue snapshot uncompressed → about 25-30 MB a day per venue gzip, about 100-120 MB a day
in total; spot tops about 110-150 MB a day gzip; total about 250 MB a day, about 91 GB a year. NO age prune (readme :169): the
storage governor keeps the fixed 10 % free reserve, recompresses old raw tape first, then drops only the oldest raw high-volume
streams that already have summaries; summaries are kept (869 GB NVMe, MV section 8). CPU: well under 0.05 core (ESTIMATE from the
MV per-message cost). Deployed only by `sync_state.py deploy` from the laptop, tests first, router self-check, rollback on failure
(AGENTS.md). Paced at the venue limits (Kraken public strikes, KR :601).

### 8.3 Strategy Lab and backtest support (FV26)

- History: spot klines and trades from the public archives where they exist (Binance data.binance.vision spot prefixes; extends
  P17:730, which keys only data/futures/(um|cm)); the RC-FV1 recordings for option chains, spot books and borrow rates; no option
  archive is assumed (UNVERIFIED for every venue).
- Cost models per (venue, family): spot fees and spreads (Kraken spot Tier 1 is about 10x futures), borrow interest, option
  spreads in IV terms, settlement fees.
- Fill models: spot (queue, partials, fee in the received asset); margin (interest accrual, borrow failure); options (limit fills
  at most at the touch, wide spreads, no market orders, expiry settlement at the venue average); events (binary settlement, fee on
  winners); exchange spreads (atomic legs, clearing rejection).
- Validation: the existing P12 and LE12 gates per lineage, scoped by (venue, family): a lineage passes only for the products it was
  tested on (BT-16 venue_scope widened to product_scope). A product with too little recorded history cannot pass.
- RA:147 (3) "DEFERRED: the spot leg of funding delta-neutral" becomes buildable (SL-C2 spot variant, cash-and-carry): a TWO_LEG
  whose spot leg is granted by FV32 (MV15/MV23 widened by the MV AMENDMENT FV); it trades only with SPOT ON for that venue and the
  lineage through the gates.

### 8.4 Brains: schema, evidence pack, tools, charter (FV24)

- Charter (human-owned version bump in FV24, the same bump as DecisionV2, so the brains are never told to propose what the v1
  schema rejects; Brain AMENDMENT FV): "You may propose any product of the four exchanges. The products he
  has switched ON are listed in the pack as data; a proposal for an OFF product is recorded and not traded. You decide WHAT and WHEN
  on a coin and your view; code chooses the venue, the product and the contract."
- DecisionV2 (append-only schema version; v1 stays valid for futures): {coin; direction LONG | SHORT | NEUTRAL; horizon; volatility
  view RISE | FALL | NONE; conviction; product_preference (optional ordered list of families); structure (optional StructureKind
  from the closed set, max_loss_fraction ≤ 1); stop (required for spot, margin and futures, absent for long premium);
  leverage_request (nullable; ignored for cash and options)}. Validation refuses free strikes, free expiries and any switch name.
- Authority scope (risk_intent AuthorityScope) gains families and StructureKinds; a registered authority covers (coin, side,
  families, kinds, max loss).
- Evidence pack sections per symbol: spot book and spot-perp basis; borrow rate and availability; option summary (ATM IV term,
  25-delta skew, OI, put/call ratio, days to the next expiries); event markets on the coin; the product switch and readiness states
  of every venue (read-only data). Funding stays mandatory only for families with has_funding.
- Tools (docs/TOOLS.md, FV24): get_market_data and get_positions become product-aware (no mandatory leverage or liquidation for cash
  and options); new read tools get_option_chain, get_borrow_rate, get_product_states; submit_order carries the family and the
  structure; NO tool writes a switch, a ceiling or a mode (static test).

### 8.5 Routing and the product choice (FV25)

- Code maps a view to (venue, family, contract) from a closed rule set: among the products that are ON and READY and allowed by the
  authority's families, choose by the MV cost formula extended with the product cost (fees both ways, spread, funding or borrow
  interest over the horizon, option premium per unit of expected move), then the MV tie rule (holding venue within 2 bps, then
  Binance > Bybit > OKX > Kraken).
- Defaults (Q-FV-11): a directional view goes to futures unless the authority names only another family; options only when the
  brain asks for a StructureKind; spot only for a LONG view when the brain prefers SPOT (or for a declared cash-and-carry TWO_LEG);
  margin only for a view whose authority names MARGIN.
- Futures-only product choice (built in FV8, before FV25, so the new futures kinds can go live with their own group): among
  READY futures segments, the perpetual of the coin is chosen; a dated, inverse, USDC or X-Perp contract only when the authority
  names that family (or a DRILL authority names that segment). FV25 later replaces this with the full cost rule.
- The router never splits one bet across products (FV-L5), except the declared TWO_LEG and structures.

### 8.6 Portal pages (FV27)

- Safe-box page (sbweb tcp/844, SI8; the ONLY place a switch changes): the PRODUCT SWITCH MATRIX, four venue columns by family rows.
  Each cell: ON or OFF, READY or NOT_READY with each missing item (built? drill? key permission? wallet funded? account mode?
  agreement?), the exact key permission it needs, the wallet to fund, the last change (who, when), and the class-H numbers of that
  product (7.9). A cell of a product not offered by the venue is absent; an unavailable product is shown disabled with its reason;
  a product not yet built shows "قيد البناء". Changing a cell uses the safe-box approval flow (device, phrase, receipt); an e-mail
  follows every change. Switching ON in the same flow: adds the family to allowed_families (C-FV6), acknowledges the one key
  permission the cell names (C-FV2), and asks for the bot_capital amount of a newly used shared wallet (FV-L12). The page also holds
  the "permissions to acknowledge" list and the bot-capital table. Each cell lists readiness per listing segment (5.1).
- Core portal (read-only views and manual orders through the same gates):
  - Exchanges page (MV28, KR23): next to each venue's START/STOP, a link "المنتجات" that opens the safe-box matrix;
  - Markets list per (venue, family) with filters; positions per product: spot holdings (bot-owned and foreign apart, cost,
    stop), margin pairs (collateral, debt, accrued interest, liquidation price after H, margin level), options (legs, Greeks,
    structure max loss, days to expiry, settlement asset), events, spreads; orders per product;
  - [SIMPLIFIED by RULES-REVIEW-20261120 #44: the first version of the manual Trade page per product offers Limit, Market, Stop, TP/SL and Close as single orders; the options structure builder and every other order option come in a later version; the symbol lock and the ON/READY rule stay.] the MANUAL Trade page per product (readme :136 symbol lock widened to coin and product): spot buy/sell capped at bot-owned and
    manual lots; margin entry showing the borrow, the interest bound and the liquidation price; dated futures with the expiry
    countdown; options chain picker and structure builder with the exact max-loss preview; every manual order goes through decide()
    and sbox (MANUAL book, G5) and only on a product that is ON and READY (C-FV15);
  - a "close all on this product" button per (venue, family) (his risk-reducing act).

=====================================================================================================
## 9. HAND-OFFS AND AMENDMENT TEXTS (LA-FV1; minutes each; no gate)
=====================================================================================================

### 9.1 Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)

- H-FV1 (named owners): Binance TradFi perpetuals pay a dividend "Special" funding (GET /fapi/v1/fundingRate rateType Special;
  income SPECIAL_FUNDING_FEE, DOC BN P6). P4-H2 (arithmetic hardening) makes P4's funding estimate count Special prints as adverse
  funding when published (inside P4's own hardening and verifier, so P4 behaviour changes only there); the SI6 owner makes G6F
  count them; P5-E13 recon classifies the income type. TRADIFI_PERPETUAL is ON at GO LIVE, so this is a futures fix, not FV work.
- H-FV2 CLOSED for USD-M by the repository (K-FV17: routed /public and /market paths and the private /private form, LIVE
  2026-10-10). Only a dstream (COIN-M) route check remains, if the Phase 3 hub owner still considers it open.
- H-FV3 (KR owner): Kraken maker protection. The held-request cap of 500 is already in force; from 2026-10-29 08:00 UTC leverage
  and margin-mode changes are allowed while requests are held, and the new error editAlreadyHeld appears (DOC KR P1). KR 4.6 "no
  leverage write while any own request is held" stays the stricter rule until a drill proves the new behaviour; FakeKraken gains
  editAlreadyHeld.
- H-FV4 (MV2/MV10/MV22 owners): OKX auto-granted Transfer, Loan and Earn to every key that had Trade (DOC OK §4). His OKX key must be
  NEW with Read + Trade only; MV2's judge_okx must read the new tokens and FAIL on any of them (an unknown token already FAILs);
  if account/config does not report them (U-OKX-1), the connect step asks him to confirm and every transfer bill raises an alarm.
- H-FV5 (MV7/MV17 owners): Bybit U-3 answered (ContractTrade {Order, Position}; Derivatives auto-identified) and U-18 answered (batch
  20 linear, 10 spot, 5 option; MV17 uses no batch anyway). DOC BY §12.
- H-FV6 (P5 owner): Binance COIN-M stop types move to POST /dapi/v1/algoOrder (-4120 on /dapi/v1/order after a date "announced
  separately", U-BN-10); P5 already plans algoOrder; keep the capability flag.
- H-FV7 (KR owner): Kraken PI_/FI_ settle on 2026-10-30; leftover Coin-M collateral moves to spot after 2026-11-15 08:00 UTC (DOC KR
  P4). Nothing to trade; recon must not alarm on that automatic movement in his account (a FOREIGN ledger class).
- H-FV8 (MV2/MV7 owner; touches CRYPTO_PERPETUAL, which is ON at GO LIVE): Bybit XAUTUSDT and PAXGUSDT come with an EMPTY symbolType
  and are classified COIN by coin_map.py:302-317 today (K-FV18). Per Q-FV-30 (default: gold RWA is TradFi, not crypto) add a pinned
  base-coin data row {XAUT, PAXG, and later gold/RWA tokens} that gives them UNKNOWN on the crypto path (and TRADIFI_PERPETUAL from
  FV6), with a test that XAUTUSDT with empty symbolType does NOT land in CRYPTO_PERPETUAL unless he decides so, and a mutation that
  removes the row (the test goes RED).
- H-FV9 (KR19/KR owner, futures account safety): Kraken turns portfolio margin on for options users and cross-margins options and
  futures in one wallet (K-FV21). The KR19 connect check and the safe-box key text add: "never enable options on this (MAIN)
  account"; sbox reads whether MAIN is unified or portfolio-margined where an API shows it (UNVERIFIED U-FV-33) and otherwise asks
  him to confirm and raises an alarm on any margin field outside the isolated model; a positive read stops Kraken futures entries
  (HUMAN trip, like a key or account change).

### 9.2 Amendment texts (exact; the lead appends each to the owning plan, named "AMENDMENT FV")

**MV AMENDMENT FV (replaces law 5; binds MV0 tests, MV2, MV7, MV8, MV13, MV15, MV17, MV18, MV22, MV23, MV28; KR13 by the KR
amendment).**
- Law 5 becomes: "A product's write paths exist only in its granted module (FV_WRITE_HOMES, .cache/fv-design/PLAN.md FV-L9). Spot,
  margin, option, event and spread write paths are findings until their FV task grants them, and a write of an OFF product never
  reaches the wire." MV13 "Must NOT create any spot order code" reads "must not create order code (the FV trade faces own it)".
- MV2, NOW (stricter, futures-safe): judge_okx FAILs on the auto-granted Transfer, Loan and Earn tokens (H-FV4).
- MV2, FROM FV5 ONLY, together with sbox G2 (never on one side alone, C-FV2): judge_bybit and judge_okx take the product switch view:
  Spot and Options groups are NEEDED for ON products, WARN for OFF and acknowledged; Wallet, Earn and loan-management FAIL; Exchange
  FAIL unless CONVERT is ON. Until FV5, MV2 keeps its futures-only verdict ("Spot, Options, Exchange, Earn groups must be empty").
- MV7/MV8: the parsers keep refusing what they refuse today; FV7 and FV13-FV15 add the new segments by appending parse rules, never by
  loosening MV7/MV8 rows. M7-1 and M8-2 stay mutations of THE MV PARSERS. H-FV8 (gold RWA base-coin row) lands in MV2/MV7's coin map.
- MV15 and MV23 (and KR13): a TwoLegIntent leg is keyed (venue, slot, family, symbol); a leg of a non-futures family is refused until
  FV32 grants it; the legging-risk arithmetic and the coupled-exit rules take each leg's own product rules (spot leg: bot lots and
  VALID_STOP_SPOT; option leg: 7.5); exchange spread combos (FV19, FV20) count as TWO_LEG risk. N-leg option structures are FV32's,
  not MV23's.
- MV22: mode setup unchanged; the Bybit SUB slot gets no mode write (his act); slot intake and check-before-save are FV31's.
- MV Q7 "never cross margin" stays for every futures position and every MAIN account; the Bybit SUB options-only sub-account is the
  one stated exception, valid only with his Q-FV-8 yes.
- MV28: the Exchanges page links each venue to the safe-box product matrix.

**KR AMENDMENT FV (binds laws 4 and 7, KR-W1, KR0, KR1, KR13, KR15, KR3, KR19, KR23).**
- KR0 and KR1 are OVERDUE (slot "NOW, before MV2 and P4-R5"; R5 is done) and are hard predecessors of FV1.
- Law 4 adds: "api.kraken.com is the SPOT_API slot of Kraken: refused while every Kraken spot family is OFF; never WalletTransfer,
  AccountTransfer, Earn, withdrawal or address paths."
- Law 7 "spot orders, ever" reads "spot orders outside FV21's granted module, or of an OFF product".
- KR-W1 admits FF_ only through FV8's rows (Q-KR1 "FF_ never used" superseded by the 2026-10-23 decision); PI_ and FI_ stay refused
  (delisted).
- [J] :2552: rfqs/open-rfqs and accept-offer become FV21 rows (requester only), on the Kraken SUB slot only, refused while Kraken
  OPTION is OFF; an OF_ request with the MAIN key is refused by name; options-mm-*, rfq-assignment, assignmentprogram,
  portfolio-margining writes stay refused by name.
- KR19: connect text and check gain H-FV9 ("never enable options on the MAIN account"; MAIN not unified, not portfolio-margined);
  slot intake for SPOT_API and SUB is FV31's.
- KR13: as MV15 in the MV AMENDMENT FV (legs keyed by family).
- Q-KR5 becomes "a spot key only when he switches a Kraken spot family ON" (Q-FV-9).

**P4 AMENDMENT FV (binds FV1 and the later FV tasks; nothing in R12-R14 changes behaviour; H-FV1 lands in P4-H2).**
- FV1 lands AFTER P4-V (never inside chunk B). It pins LIMIT_FAMILIES and RISK_FAMILIES to the explicit five-family tuple (K-FV19)
  BEFORE appending the FV families; the limit-set tables and their hash keep exactly the five families; the default of
  `risk.limits.allowed_families` becomes the explicit is_futures tuple of those five (byte-identical value); decide() ANDs the
  product switch and sbox's readiness (RISK.PRODUCT_OFF, RISK.PRODUCT_NOT_READY). Futures goldens stay byte-identical.
- FV6, FV9 and FV10 each widen LIMIT_FAMILIES for their families with strict FamilyLimits, declaring the limit-set hash re-pin and
  its effect on stored limit sets, R11 records and paper configs, and add the dated, spot, margin and option models of section 7.
- risk_book's collateral rule (risk_book.py:36-44 "every pool whose asset is not a stable USD asset is such a holding") becomes:
  a coin pool is a holding for its BOT quantity only (bot_capital designation + bot lots); foreign quantity is neither equity nor
  exposure (FV-L12). Binance COIN-M pools keep their whole-wallet designation (goldens unchanged).
- H-FV1 (Special funding) is a P4-H2 row.

**P5 AMENDMENT FV (binds E0, E1, E8, E12, E13, E15).**
- E0's "No withdrawal, transfer, wallet, Spot, Margin or Options code" reads "No withdrawal, transfer or wallet code; Spot, Margin,
  Options, Event and Spread code only in the FV task files with exact grants (FV_WRITE_HOMES)".
- E1: VenueModels carry the family on every order and position (futures only until FV); OWN_CLIENT_ID_RE gains nothing now.
- E13: recon keeps the "unknown wallet movement" alarm; FV22 adds the product ledgers.

**SI AMENDMENT FV (binds SI1, SI2, SI6, SI7, SI8 seams now; FV4, FV5, FV11, FV31 later).**
- Hand this text to the ACTIVE claimant of the SAFE BOX tasks on the HANDOFF work board ("Linux SAFE BOX foundation (existing
  SI3/SI7)", a Codex session today): never edit its files concurrently; the seam is added by that owner or after its claim closes.
- Split of ownership (one owner per piece): SI7 owns the product_switch record {venue, family, state ON|OFF, actor, ts, reason},
  its one-time first values (DEFAULT_SWITCH of .cache/fv-design/PLAN.md 5.1-5.5, journaled), its fail-closed rule (FV-L1) and its
  binding into CeilingView and ceiling_set_sha256 together with every 7.9 key and default; SI8 owns the READ-ONLY matrix (every
  non-futures cell disabled "قيد البناء" until built); FV4 owns the writer verb, readiness, the drill admission, permission
  acknowledgement, bot-capital entry and the e-mails. FV1 lands before the SI7 owner adds the record, so the record is built on
  the FV1 wire types. Until FV4 the matrix is read-only: a futures family can be excluded only through allowed_families (the page
  says so).
- CeilingView (guard_wire.py, trader_safebox/wire.py, parity test) carries product_switches and the 7.9 product numbers (FV1 seam);
  GuardFacts carries only sbox's readiness per (venue, family, segment). G3 refuses a RISK_INCREASING request whose family's switch
  is OFF or whose segment is not READY, the family worked out by sbox from its own instrument catalogue (FV-L2; an unknown symbol
  refused; a declared family that disagrees is GUARD.ENVELOPE_MISMATCH). Only the drill admission of 5.1 passes a NOT_READY
  segment.
- Readiness: every item computed by sbox from its own state (C-FV23): BUILT = its own allow-list rows with `licensed: true` (flipped
  only in the safe-box release after the group's verifier row, which he approves); DRILL from its own drill journal; ACCOUNT_MODE,
  KEY_PERMISSION, WALLET_FUNDED (bot_capital), AGREEMENT and ALLOWED_FAMILY from its own reads and records. Core's view is display.
- Effect: the per-product Effect text of .cache/fv-design/PLAN.md 7.8 is added to "Effect" (C-FV20); G-P7 and G-P8 extended to
  spot, stock and margin pools; uncovered spot, tokenized spot and stock quantity counts in A_v at full notional (7.8 G9).
- Scoped G4/G15: MARGIN_MODE = ISOLATED binds every futures position on every slot and every MAIN account; a SUB slot in cross holds
  options only (allow-list per slot, GUARD.SLOT_SCOPE), with the free-balance and zero-liability rules of C-FV3.
- Slots: connecting, renewing or losing a SUB or SPOT_API slot (FV31, his act) is a per-slot event: it never voids the global lva_
  and never trips the MAIN slot's futures; each slot has its own VENUE_ACCOUNT identity baseline; a withdraw or transfer permission on
  any slot still refuses everything everywhere.
- "Refused by name: every spot path or category" becomes "every path of a product that is OFF, unlicensed or not built"; SG2 reads
  "no path of an OFF product"; the mutation "Bybit category spot accepted" becomes "accepted while SPOT is OFF".
- G2 per product (C-FV2) from FV5, with the drift tripwire (a newly seen, unacknowledged permission refuses that venue).
- A class-H key added after GO LIVE arrives only in a safe-box release he approves, which rebinds consent in the same transaction
  (7.9); never an unattested change.

**Brain AMENDMENT FV (B10; nothing in BR-B8).** The charter line of 8.4 and DecisionV2 arrive together in FV24 (one human-owned
version bump); BR-B8's charter is unchanged; the B10 egress adds no new host for brains.

**P17 / LX AMENDMENT FV.** FN4 GO LIVE package shows the switch matrix read-only; LX egress rows per FV task (NEEDS_ROUTER_ACT);
P17 C14 "unsupported Binance options" reads "supported, OFF by default".

**ROADMAP correction (LA-FV1).** Human step 3 reads: "the new router key: Reading + Futures, withdrawals OFF. Add Spot or Options
permissions only when you switch that product ON (the safe-box page tells you which). Your laptop key keeps what readme :103 says."

### 9.3 LA-FV2..LA-FV4

- LA-FV2 (after he accepts this plan): readme-answers lists the FV tasks and the Q-FV defaults taken; RULES-PRECEDENCE :64-65 gets the
  path of this plan; HANDOFF and ROADMAP get the FV rows (section 10).
- LA-FV3: keyless fixture capture for the FV tests (paced at 1 request per second or less, at most 300 KB per venue and product,
  trimmed): Binance api/v3 exchangeInfo for 20 pairs, eapi exchangeInfo and mark for one expiry; Bybit instruments spot, inverse,
  option (one baseCoin), linear LinearFutures, spread; OKX instruments SPOT, MARGIN, FUTURES, OPTION, EVENTS, opt-summary, sprd;
  Kraken instruments?contractType=options, FF_ rows, AssetPairs (6 pairs). The researchers' scratch copies are not committed and are
  not reused.
- LA-FV4: RC-FV1 (section 8.2), laptop only, through sync_state deploy, only after the RC-KR2..4 claim is closed and released (or by
  that claimant).
- LA-FV2 also records his answers to Q-FV-8 (the scoped exception to MV Q7), Q-FV-29 (timing; under B, his departure from :163),
  Q-FV-30 and Q-FV-33 in readme-answers in the same commit as the plan rows.

=====================================================================================================
## 10. SLOTTING AND ORDER
=====================================================================================================

### 10.1 Waves (one checkout; Q-FV-29 decides where GO LIVE sits)

- "Parallel" means NEW FILES in the SAME original CRYPTO checkout with explicit disjoint file ownership and ONE coordinator for the
  shared pins (scope_fv.py rows, FV_WRITE_HOMES, ContractVenue members, egress.toml, the sbox allow-list files), who adds those rows
  one task at a time. No worktree lane and no MERGE step (readme 2026-10-19 "one canonical checkout", 2026-10-21 "parallel in the
  SAME checkout", HANDOFF "no new worktree"). Every gate run queues on the one laptop gate behind the acceptance gate that is running
  (today R11's).
- WAVE 0, NOW (no main-tree slot): this design and its reviews; LA-FV1 (amendment texts and the futures hand-offs H-FV1, H-FV3 to
  H-FV9; H-FV2 is closed); LA-FV3 fixtures; FV2 and FV3 (pure L0 kernels in NEW files, no hosts, no trade verbs, no grants; their gate
  runs queue behind the R11 acceptance gate). RC-FV1 waits for the recorder claim to close (8.2).
- WAVE 1, the seam, in BOTH options of Q-FV-29: FV0 then FV1, after P4-V (never inside P4 chunk B, never in the MV14/KR12 slot
  between R11 and R12) and before P5-E0 and P5-E1. FV1 also needs KR0 and KR1 (overdue, K-FV1) and must land before the SI7 owner
  adds the product_switch record (coordinated with the active SAFE BOX claimant).
- WAVE 2, new files in the same checkout: FV7 and FV13-FV16 read parts (each after the MV/KR adapter it extends), FV17 (tests only),
  FV31 (account slots; after MV22, KR19, SI4).
- WAVE 3, main tree, sequential, by PRODUCT GROUP; each group closes with its own drill, product campaign, adversary and verifier
  rows and then its licence release; no group waits for another group's verifier:
  - FUT (new futures kinds): FV4, FV5, FV6, FV8 (with its futures-kind recon and the futures-only product-choice rule) → FV29-FUT →
    FV30-FUT → HX-FV1 → FV-V rows FUT → licence release (sbox rows `licensed: true`, his approval);
  - SPOT: FV9, FV11 spot parts, FV12, FV18-FV21 spot parts, FV22 spot parts, FV23, FV25, FV27 spot views → FV29-SPOT → FV30-SPOT →
    HX-FV2 → FV-V SPOT;
  - MRG: the margin parts of FV9, FV11, FV18, FV20, FV22 → FV29-MRG → FV30-MRG → HX-FV3 → FV-V MRG;
  - OPT: FV10, FV11 option parts, FV31 SUB slots, FV32, the option parts of FV18-FV21 and FV22, FV24, FV25, FV27 option views →
    FV29-OPT → FV30-OPT → HX-FV4 → FV-V OPT;
  - OTH: FV28 and the event and spread parts of FV19/FV20 → FV29-OTH → FV30-OTH → HX-FV5 → FV-V OTH;
  - HX-FV6 (switch and permission adversary) after FV4, FV5 and FV31, before the first licence release; HX-FV7 (mutation round) per
    group.
- Q-FV-29 = A (default; readme :163 and :157): waves 1-3 all land before GO LIVE. GO LIVE needs the FUT group fully and every other
  group built, hardened and verified; it does NOT wait for the drills of products he left OFF (they run only when he switches them
  ON), for lab promotion of option lineages (months of recorded history) or for his own account acts. Q-FV-29 = B: only wave 1 and
  the hand-offs are before GO LIVE; waves 2-3 after it (FV16's signer part included).

### 10.2 Slot table

| FV | Runs after | Must land before | Lane | Before GO LIVE? (A default / B) |
|---|---|---|---|---|
| FV0 | P4-V (R12-R14, H1-H4 done) | P5-E0 | main | A yes / B yes (about 1 slot; closes K-FV4 for futures too) |
| FV1 | FV0, KR0, KR1 | P5-E1; the SI7 owner's product_switch record | main | A yes / B yes (about 1 slot; seam only) |
| FV2 | none (existing L0 types) | FV9 | new file, same checkout (gate queued behind R11) | A yes / B no |
| FV3 | none | FV10 | new file, same checkout (gate queued) | A yes / B no |
| FV4 | FV1, SI7, SI8 | FV8, FV18 | main (safe box) | A yes / B no |
| FV5 | FV1, MV2, KR3, SI6 | FV8, FV31 | main (core + safe box; no router deploy) | A yes / B no |
| FV6 | P4 exit (R14, H1-H4, P4-V), MV14, KR12, FV1 | FV8 | main | A yes / B no |
| FV7 | FV0, FV1, MV7, MV8, KR6 | FV8 | new files, same checkout | A yes / B no |
| FV8 | FV4, FV5, FV6, FV7, MV17, MV18, KR16, SI6 | FV29-FUT | main | A yes / B no |
| FV9 | FV2, FV6 | FV11 | main | A yes / B no |
| FV10 | FV3, FV9 | FV11 | main | A yes / B no |
| FV11 | SI6, SI7, FV9, FV10 | FV18-FV21 | main (safe box) | A yes / B no |
| FV12 | MV12, KR9, FV13-FV16 public parts | FV24 | main | A yes / B no |
| FV13 | FV0, FV1, the Phase 2 Binance adapters | FV18 | new files, same checkout | A yes / B no |
| FV14 | FV0, FV1, MV7, MV9 | FV19 | new files, same checkout | A yes / B no |
| FV15 | FV0, FV1, MV8, MV10 | FV20 | new files, same checkout | A yes / B no |
| FV16 | FV0, FV1, KR6, KR7, SI4 (signer slot) | FV21 | new files (signer part main, safe box) | A yes / B no |
| FV17 | MV11, MV16, KR8, KR14, FV13-FV16 | FV18-FV21 | new files (tests only) | A yes / B no |
| FV18 | P5-E8, FV4, FV11, FV13, FV17 | FV22 parts | main | A yes / B no |
| FV19 | MV17, FV11, FV14, FV17, FV31 | FV22 parts | main | A yes / B no |
| FV20 | MV18, FV11, FV15, FV17 | FV22 parts | main | A yes / B no |
| FV21 | KR16, FV11, FV16, FV17, FV31 | FV22 parts | main | A yes / B no |
| FV22 | P5-E13 and the FV18-FV21 parts of its group | FV29 of that group | main, one part per group | A yes / B no |
| FV23 | P5-E15, MV20, KR18, FV22 spot parts | FV26, FV29-SPOT | main | A yes / B no |
| FV24 | BR-B8, the MV/KR brain amendments, FV1, FV12 | FV25 | main | A yes / B no |
| FV25 | MV25, KR21, FV9, FV10, FV24 | FV29-SPOT, FV29-OPT (FUT uses FV8's futures-only rule) | main | A yes / B no |
| FV26 | P12 BT gates, MV27, KR22, FV23, RC-FV1 history | the go-live of each lineage | main | A built yes (promotion later) / B no |
| FV27 | MV28, KR23, SI8, FV4, the FV22 part of its group | FV29 of the non-futures groups | main | A yes / B no |
| FV28 | FV18-FV20, FV11 | FV29-OTH | main | A yes / B no |
| FV29-FUT | FV4, FV5, FV8, MV29, KR24 | FV30-FUT, HX-FV1 | main (container) | A yes / B no |
| FV29-SPOT | FV22 spot parts, FV23, FV25, FV27 | HX-FV2 | main (container) | A dry runs yes, live drill when he switches SPOT ON / B no |
| FV29-MRG | FV29-SPOT, FV22 margin parts | HX-FV3 | main (container) | as SPOT |
| FV29-OPT | FV22 option parts, FV25, FV27, FV31, FV32 | HX-FV4 | main (container) | as SPOT |
| FV29-OTH | FV28, FV22 other parts | HX-FV5 | main (container) | as SPOT |
| FV30-<group> | FV29-<group> | the group's HX round | main (container) | as its FV29 |
| FV31 | FV5, SI4, MV22, KR19 | FV19, FV21 | main (core + safe box) | A yes / B no |
| FV32 | FV10, FV11, the option parts of FV18-FV21, MV15, MV23 | FV29-OPT; any non-futures TWO_LEG | main | A yes / B no |

### 10.3 Product go-live order (each needs his switch ON; futures kinds are ON by default; each step depends only on its own group)

1. New futures kinds: Bybit USDT dated, USDC perps, inverse; OKX inverse swaps, dated (coin and USD_UM), crypto X-Perps; Kraken FF_
   (after FV4, FV5, FV6, FV7, FV8, FV29-FUT, FV30-FUT, HX-FV1, the FUT verifier rows and the FUT licence release), per segment.
2. Spot on all four (after the SPOT group of 10.1, FV29-SPOT on the venue he switched ON, HX-FV2, FV-V SPOT).
3. Isolated margin on Binance and OKX (after spot, the MRG group, FV29-MRG, HX-FV3; Binance also after U-FV-5 or Q-FV-33).
4. Options long premium: OKX USD_UM, Binance crypto, Bybit SUB, Kraken SUB RFQ (after the OPT group, FV26 history, FV29-OPT D-OPT1,
   HX-FV4).
5. Defined-risk structures (after long premium, FV32 and the legging drill D-OPT2).
6. Events, exchange spreads, stocks, convert (the OTH group, FV29-OTH, HX-FV5).
7. TradFi and pre-market perpetuals on Bybit, OKX, Kraken, including the gold RWA perps (same code as 1; only if he switches them ON,
   Q-FV-3, Q-FV-30).

=====================================================================================================
## 11. TASKS (dependency order; one engineer at a time on the same tree; parallel = new files only)
=====================================================================================================

Sizes: S = up to 1 day, M = 1-3 days, L = 3-6 days (plan convention; agents measured about 45-60 min per task). Every task ends with
its gate legs, its mutations killed, a short note in .cache/fv-impl/FV<n>/, and its "Must NOT" honoured.

---------------------------------------------------------------------------------------------------
### FV0 Scanner hole, product confinement pins and the FV grant table (S; gate a; main tree)
Slot: after P4-V (so after R11-R14, H1-H4, and after MV14 and KR12, which hold the slot between R11 and R12); before P5-E0. The FV
task justified on the futures path by a futures defect (K-FV4), in both options of Q-FV-29.

Files:
- tests/architecture/rules/scope.py:
  - FUNDS_MOVEMENT += transfer, transfers, transferring, borrow, borrows, borrowing, repay, repays, repaying, loan, loans;
  - SETTING_PHRASES += "spot margin", "auto borrow", "auto loan", "margin mode", "account level", "settle currency", "collateral",
    "greeks", "mmp";
  - LATER_PHASE_CLASSES reserves, each with its one owning task: SpotTradeFace, MarginTradeFace, OptionTradeFace (FV18-FV21),
    EventTradeFace, SpreadTradeFace (FV20, FV19), InventoryLedger, LiabilityLedger (FV22), OptionChainHub (FV12),
    StructureCoordinator (FV32), ProductSwitchBoard (FV4), AccountSlotIntake (FV31);
  - _PROVIDER_HOST: nothing (KR0 owns `kraken`, and KR0 runs before FV1);
  - _STREAM_WRITE_PATH names /sapi/v1/margin/order, /sapi/v1/margin/borrow-repay, /eapi/v1/order, /api/v3/orderList,
    /v5/spot-margin-trade, /v5/spread/order, /api/v5/sprd/order, 0/private/AddOrder (each must need an exact grant).
- NEW tests/architecture/rules/scope_fv.py: FV_PACKAGES = (), FV_GRANTS = (), PINNED_FV_RESTRICTED = (), FV_WRITE_HOMES = {} (product
  write path pattern → the one file allowed to hold it; empty now).
- tests/architecture/test_tripwires.py: ALL_GRANTS += FV_GRANTS; new_restricted_grants == PINNED_FV_RESTRICTED; every FV grant names
  an existing file and ".cache/fv-design"; FV_PACKAGES disjoint from earlier phase sets.
- NEW tests/architecture/test_product_confinement.py: every product write literal (the FV-L9 list) found outside its FV_WRITE_HOMES
  row is a finding; it replaces the MV law 5 static assertion by the same strength (no home exists yet).
- NEW tests/unit/boundary/test_scope_fv_rule.py: fixtures (transfer_to_margin, borrow_usdt, repay_loan, set_auto_loan, a Kraken
  WalletTransfer literal) are findings; existing futures write names unchanged.

Behaviour: no product code. The scanner now finds money-movement and borrow names. Futures goldens unchanged.
Tests: the fixtures above; the meta test that FV_WRITE_HOMES is empty; MV law 5 cases still fail without a home.
Mutations: M0-1 drop "transfer" from FUNDS_MOVEMENT (test_scope_fv_rule red); M0-2 add a FV_WRITE_HOMES row pointing at a scratch file
(test_product_confinement red); M0-3 grant borrow to a non-margin file (tripwire red); M0-4 drop /eapi/v1/order from the named list.
Acceptance: GATE (a) GREEN; FV_GRANTS empty; no futures behaviour change.
Must NOT: touch R11 files while R11 is open (it runs after P4-V anyway); grant anything; edit risk code.

---------------------------------------------------------------------------------------------------
### FV1 Product vocabulary and the switch seam (M; gate a; main tree)
Slot: after FV0, KR0 and KR1 (both overdue; VenueId.KRAKEN, the KRAKEN_PF segment and the Kraken scope rules are KR0's), after P4-V,
and before P5-E1 and before the SI7 owner adds the product_switch record (coordinated with the active SAFE BOX claimant: FV1's edits
to guard_wire.py and trader_safebox/wire.py are made by that owner or after its claim closes). No Kraken placeholder branch.

Files:
- src/trader_domain/contract_family.py: ContractFamily += SPOT, SPOT_TOKENIZED, STOCK, MARGIN, OPTION, OPTION_TRADFI, DATED_LINEAR,
  DATED_INVERSE, INVERSE_PERPETUAL, XPERP, PREMARKET_PERPETUAL, EVENT, EXCHANGE_SPREAD, CONVERT (appended); properties is_futures,
  has_funding, has_expiry, is_option, is_cash, needs_borrow; user_group rows (Arabic and English group names). No _RULES row maps a
  segment to a new family yet (nothing is classified into them).
- FIRST, before appending (K-FV19): every place that iterates every ContractFamily member for limits or risk is pinned to an
  explicit tuple of the five existing families: LIMIT_FAMILIES (risk_limits.py:97), RISK_FAMILIES (contract_family.py), the
  family key tables (keys.py :435, :1320, totality tables :1449-1496), the FamilyList subset type, the paper-config family rule
  (paper_config.py:876-880). A static test lists every `for ... in ContractFamily` in src and requires each to be an explicit tuple
  or a documented total table. The limit-set hash, stored limit sets, R11 records and paper configs stay byte-identical. The 7.7
  rows are NOT added here; FV6, FV9 and FV10 widen the tuple for their families with a declared re-pin.
- contract_family.py ContractVenue += EVERY FV listing segment now (appended, never renamed), so the adapter tasks touch only new
  files: BINANCE_SPOT, BINANCE_MARGIN, BINANCE_OPTIONS, BINANCE_STOCKS, BINANCE_CONVERT; BYBIT_LINEAR_USDC, BYBIT_LINEAR_DATED,
  BYBIT_INVERSE, BYBIT_SPOT, BYBIT_OPTION, BYBIT_SPREAD, BYBIT_CONVERT; OKX_SWAP_INVERSE, OKX_FUTURES, OKX_SPOT, OKX_MARGIN,
  OKX_OPTION, OKX_EVENTS, OKX_SPRD, OKX_CONVERT; KRAKEN_FF, KRAKEN_SPOT, KRAKEN_OPTIONS (KRAKEN_PF is KR0's). Each gets FAIL-CLOSED
  rows in every total table (venues.py SEGMENTS_OF and _VENUE_OF_SEGMENT, MarginModel NOT_BUILT, quantity_unit_of, risk_inputs
  _SEGMENT_RULES with families {UNKNOWN}, VenueDescriptor credential kind with its AccountSlot): any instrument of such a segment is
  refused (CALC_FAILURE / INSTRUMENT_UNMAPPED), the KC31 placeholder style. FV6, FV9 and FV10 replace the placeholders;
  require_binance_segment keeps refusing every new Binance segment on futures-only paths ("not a Binance FUTURES segment").
- NEW src/trader_domain/products.py: ProductKey (VenueId, ContractFamily); ReadinessKey (VenueId, ContractFamily, ContractVenue
  segment); SwitchState {ON, OFF}; Availability {BUILT, BUILDING, UNAVAILABLE_TO_ACCOUNT, NOT_BUILT}; OFFERED (total table venue →
  families offered, from section 5); DEFAULT_SWITCH = an EXPLICIT ROW TABLE total over OFFERED, one literal row per (venue, family)
  copied from the "Default" column of 5.2-5.5 (never computed from is_futures: TRADIFI_PERPETUAL and PREMARKET_PERPETUAL rows are OFF
  on Bybit, OKX and Kraken; Binance TRADIFI and its pre-IPO perps as decided); AccountSlot {MAIN, SPOT_API, SUB}; ReadinessItem
  {BUILT, DRILL, KEY_PERMISSION, WALLET_FUNDED, ACCOUNT_MODE, AGREEMENT, ALLOWED_FAMILY}; ProductReadiness {key: ReadinessKey,
  items_missing, as_of}; LICENSED_AT_SEAM = the (venue, family, segment) triples that the existing plans already license
  (Binance USD-M crypto, quarterly and TradFi; COIN-M; BYBIT_LINEAR crypto; OKX_SWAP crypto; KRAKEN_PF crypto): only these can be
  READY before an FV licence; every appended family and every new segment of an existing family (BYBIT_LINEAR_USDC) starts
  NOT_READY.
- src/trader/config/keys.py: RISK_ALLOWED_FAMILIES default = the explicit is_futures tuple of the five pinned families (the same
  value as today, so the hash is unchanged) (C-FV6); tests/unit/config/test_risk_keys.py re-pinned.
- src/trader_domain/risk_limits.py: validation refuses a non-futures family in allowed_families unless he sets it (class H, his act
  only); today no non-futures family can be named at all (pinned tuple).
- src/trader_domain/risk_codes.py: RISK.PRODUCT_OFF, RISK.PRODUCT_NOT_READY, NTC.PRODUCT_READY, NTC.PRODUCT_FUNDING_NEEDED appended.
- src/trader_domain/guard_wire.py and src/trader_safebox/wire.py (parity test tests/safebox/test_wire_parity.py): GuardCode +=
  PRODUCT_OFF, PRODUCT_NOT_READY, PRODUCT_RECORD_LOST, PERMISSION_UNACKNOWLEDGED, SLOT_SCOPE, COLLATERAL_NOT_BOT,
  CONVERT_DRAINS_MARGIN; CeilingView gains product_switches: Mapping[ProductKey, SwitchState] (total over OFFERED) and every 7.9
  product key with its default (so ceiling_set_sha256 binds them at GO LIVE, 7.9); VenueGuardFacts gains product_ready:
  Mapping[ReadinessKey, tuple[ReadinessItem, ...]] (the missing items, computed by sbox). The switches have ONE location
  (CeilingView); GuardFacts never carries a second copy.
- src/trader_domain/risk_evaluate.py instrument(): after the family check, AND CeilingView.product_switches[(venue, family)] is ON
  (else PRODUCT_OFF) and product_ready[(venue, family, segment)] is empty (else PRODUCT_NOT_READY, with the items); risk-reducing
  paths untouched.
- docs/GLOSSARY.md rows.

Behaviour: the LICENSED_AT_SEAM triples are ON and READY (readiness = the existing venue checks), so every R0-R11 golden is
byte-identical. Appended families and new segments can never be allowed by default, never be classified, never be READY, never be
traded.
Tests: OFFERED and DEFAULT_SWITCH totality and the section 5 defaults row by row (including (BYBIT, TRADIFI_PERPETUAL) = OFF and
(OKX, PREMARKET_PERPETUAL) = OFF); allowed_families default equals today's value; the limit-set hash and a stored R11 limit set are
unchanged after the append; a forced OFF switch on CRYPTO_PERPETUAL gives PRODUCT_OFF for an entry and still APPROVES a reduce; an
instrument of BYBIT_LINEAR_USDC gives PRODUCT_NOT_READY even with CRYPTO_PERPETUAL READY on BYBIT_LINEAR; wire parity; property: no
non-futures family is ever in a default allow-list and no appended family or new segment is READY at the seam.
Mutations: M1-1 allowed_families default back to every known family; M1-2 DEFAULT_SWITCH[(BINANCE, SPOT)] = ON; M1-3 the switch
check also refuses a REDUCE; M1-4 product_ready ignored; M1-5 a new family given a _RULES row; M1-6 DEFAULT_SWITCH computed as
"is_futures implies ON" ((BYBIT, TRADIFI_PERPETUAL) turns ON); M1-7 a new futures family READY without its licence (added to
LICENSED_AT_SEAM); M1-8 LIMIT_FAMILIES back to "every known family" (the limit-set hash test goes RED).
Acceptance: GATE (a); futures goldens and the limit-set hash unchanged; the ten CeilingKeys unchanged.
Must NOT: rename a member; classify any instrument into a new family; add a write path; add a family to the limit-set tables; edit
the SAFE BOX claimant's files while its claim is open; touch the brain worktree.

---------------------------------------------------------------------------------------------------
### FV2 L0 cash and margin kernels (M; gate a; parallel, new file)
Slot: now (wave 0).

Files: NEW src/trader_domain/risk_cash.py; NEW tests/unit/risk/test_risk_cash.py (+ Fraction oracles). The MarginModel enum rows
(SPOT_MARGIN_BINANCE_ISOLATED, SPOT_MARGIN_OKX_ISOLATED, SPOT_MARGIN_KRAKEN, SPOT_MARGIN_BYBIT) are FV9's (venues.py is a hot file);
FV2 holds only pure kernels and their test tables.
Public names: spot_trade_risk(q, P, S, f, a_s, g); spot_stress(q, P, s_dn, f); cash_ok(...); inventory_headroom(...);
sell_capacity(lots, q_lock); interest_bound(X, r, H) (H multiplications); margin_liq_price_long(...), margin_liq_price_short(...);
margin_buffer_ok(P, S, P_liq, B, side); margin_trade_risk_long/short(...); margin_stress_long/short(...); debt_headroom(open,
pending) (pending borrows counted, 7.2); okx_ml_equivalent(mmr_tier, fee_rate, fee_basis, L_m) and okx_margin_ratio(...) (OKX's own
ratio, 7.2).
Behaviour: exactly the formulas of 7.1 and 7.2; Decimal with the rounding rule; refuses non-finite input; no I/O.
Tests: each formula against a Fraction oracle on generated cases; monotonicity (more interest → liquidation closer to entry; longer H
→ larger W); the buffer law on both sides; sell_capacity never above the bot lots; okx_ml_equivalent agrees with OKX's own ratio
formula at the liquidation boundary and is always > 1; debt_headroom counts pending borrows; RSK-3 static rule passes (no exp, log,
pow).
Mutations: M2-1 interest compounded H−1 times; M2-2 short liquidation uses q instead of q + Int(q); M2-3 S_eff ignores the floor; M2-4
sell_capacity ignores q_lock; M2-5 W_short values the base interest at P instead of S; M2-6 OKX ML* = 1.00 (liquidation at zero
equity); M2-7 debt_headroom ignores pending entries.
Acceptance: GATE (a), queued behind the R11 acceptance gate. Must NOT: import trader.*, touch risk_evaluate, add a family or
MarginModel row (FV1 and FV9 own them).

---------------------------------------------------------------------------------------------------
### FV3 L0 option and structure kernels (M; gate a; parallel, new file)
Slot: now (wave 0).

Files: NEW src/trader_domain/risk_options.py; NEW tests/unit/risk/test_risk_options.py.
Public names: OptionLeg {side, kind, strike, qty, multiplier, premium, expiry, underlying}; StructureKind (closed set of 7.5);
Structure (validated: one underlying, one expiry, kind matches the legs); payoff(structure, x); slope_at_infinity(structure);
max_loss(structure) (exact, over {0} ∪ strikes); admissible(structure, flags) (refusal reasons STRUCTURE_UNBOUNDED,
SHORT_OPTION_REFUSED, COIN_SETTLED_REFUSED); legging_reserve(structure, filled); greek_grid_loss(legs, greeks, grid);
remaining_max_loss(structure, marks); delta_equivalent(legs, greeks, u); fee_reserve(...); GreekUnits (per-venue normalisation table,
rows VERIFY).
Behaviour: 7.5 exactly; rational arithmetic; the Taylor grid capped by the exact remaining max loss.
Tests: max_loss against brute force on a fine x grid (Fraction) for every kind; every credit kind's L* = width × n × m − credit;
unbounded detection for a net short call; legging reserve ≥ W_struct; grid loss ≤ remaining max loss always; a naked short leg is
refused whatever the flags say except short_uncovered_allowed (which still has no admissible kind).
Mutations: M3-1 max_loss misses x = 0; M3-2 slope sign flipped; M3-3 legging reserve = W_struct only; M3-4 the grid cap removed; M3-5
a calendar (two expiries) accepted.
Acceptance: GATE (a), queued behind the R11 acceptance gate. Must NOT: price an option (no Black-Scholes, no exp/log), import
trader.*.

---------------------------------------------------------------------------------------------------
### FV4 The product switch, live: writer verb, page, G3, readiness, drill admission, e-mails (M; gate a, c; main tree, safe box)
Slot: after FV1, SI7 (which owns the record, its first values, its fail-closed rule and its hash binding) and SI8 (the read-only
matrix). Before FV8 and FV18. Under Q-FV-29 = B it runs after GO LIVE; under A before.

Files: trader_safebox consent/ (the single WRITER verb of the product_switch record, reachable only from the sbweb approval flow;
the record itself is SI7's); approve/ sbweb page section (the matrix of 8.6 made writable: switch, acknowledge a permission, enter
bot_capital); guard rules G3 (product switch from CeilingView and readiness per (venue, family, segment) from sbox's own state; the
family worked out by sbox from its own instrument catalogue and its own copy of the classification rules; the drill admission of
5.1); the sbox readiness publisher (EVERY item computed by sbox, C-FV23: BUILT from its own allow-list rows with `licensed: true`;
DRILL from its own drill journal; ACCOUNT_MODE from its own signed reads; KEY_PERMISSION, WALLET_FUNDED from bot_capital and its
reads; AGREEMENT; ALLOWED_FAMILY); the core display twin (never read by sbox); allowed_families written in the same transaction as a
switch ON (C-FV6); mail/ closed Arabic templates (switch changed; product READY; funding needed; permission to acknowledge; record
lost); data/peers.toml (no core, brain or SI peer may call the writer); tests/safebox/*.
Behaviour: FV-L1 and FV-L2 in full. A change rebinds ceiling_set_sha256 in the same sbox.db transaction (no new GO LIVE). Positions of
an OFF product stay managed. Each newly READY futures segment with default ON sends "will trade from now; switch OFF to stop".
Tests: only the sbweb approval path writes the record (static peer matrix test and a runtime test from every other socket); OFF
refuses RISK_INCREASING with zero bytes; reductions pass under OFF, NOT_READY and PRODUCT_RECORD_LOST; HALT and venue STOP still
dominate; the e-mail on every change; restart keeps the record (hash chain); a corrupted record makes every product OFF until he
re-confirms; the drill admission passes only with DRILL as the sole missing item, the switch ON, a DRILL authority on that segment,
venue minimum size, one lifecycle and the fee cap; a TradFi symbol declared CRYPTO_PERPETUAL is GUARD.ENVELOPE_MISMATCH.
Mutations: M4-1 a core.sock verb that sets the switch; M4-2 G3 reads core's switch view instead of its own; M4-3 OFF also refuses a
reduce-only close; M4-4 the change does not rebind the ceiling hash; M4-5 GO LIVE resets the matrix; M4-6 core reports DRILL passed
and sbox admits; M4-7 the drill role admitted with another readiness item missing; M4-8 a drill order above the venue minimum
admitted; M4-9 a lost record re-initialised to first values; M4-10 G3 takes the family declared by core.
Acceptance: GATE (a), (c). Must NOT: let any AI-reachable process write the record or a readiness item; change a CeilingKey.

---------------------------------------------------------------------------------------------------
### FV5 Key permissions per product: core, safe box, MV/KR judges, the sbox key.check (M; gate a, b; main tree)
Slot: after FV1, MV2, KR3, SI6. Core and sbox change TOGETHER here (C-FV2): until FV5 lands, both keep the futures-only verdict.

Files: src/trader/sys/preflight/checks.py (stances by his switch: ON → must be ON else that product NOT_READY; OFF and acknowledged →
WARN; newly seen and unacknowledged → that venue refused; PM, withdrawals, internal/universal transfer FAIL);
src/trader_domain/key_model.py and exchange_models.py (a per-product verdict function; trading_scope_clean kept for the futures-only
model); src/trader_domain/venue_keys.py (judge_binance, judge_bybit, judge_okx, judge_kraken take the switch view and the slot;
OKX Transfer/Loan/Earn tokens FAIL, H-FV4; Kraken spot key judged on api.kraken.com GetApiKeyInfo names; the Bybit SUB key judged
against the options-only least privilege of C-FV3); sbox G2 per product (C-FV2) with the acknowledged set
(product.permission_ack); the sbox key.check and the MV22/KR19 connect and renew texts (the per-product advice lines, Arabic);
src/trader/admin/ctl/exchange.py, render.py, vault/commands.py PERMISSION_NOTE texts. The router checkers in
.cache/okx-check/ are NOT targeted: kraken_key_check.py and its manifest entry are removed at the SI9 kit (KR:969, :2663) and key
checks live in the sbox key.check from then on; only a checker that still exists when FV5 runs gets the per-product text, through
sync_state deploy, tests first.
Behaviour: the table of section 15 as code. Binance enableMargin is needed only for MARGIN. Whether its "Loan, Repay & Transfer"
wording also permits wallet transfers is UNVERIFIED (U-FV-5): the conservative branch holds (FV-L13), so Binance MARGIN stays
NOT_READY until U-FV-5 is settled from the official page or a signed read, unless he records Q-FV-33's alternative; the sbox
allow-list refuses every margin-transfer path by name either way (/sapi/v1/asset/transfer, /sapi/v1/margin/isolated/transfer and
the rest); permitsUniversalTransfer and enableInternalTransfer stay FAIL.
Tests: every (venue, slot, family, permission present/absent, acknowledged or not, switch ON/OFF) cell; a withdraw flag still refuses
everything everywhere; unknown tokens UNKNOWN; a non-futures permission newly seen refuses that venue until acknowledged; Binance
MARGIN NOT_READY while U-FV-5 is open.
Mutations: M5-1 an OFF, acknowledged product's permission FAILs (blocks futures); M5-2 permitsUniversalTransfer WARN; M5-3 OKX Transfer
token ignored; M5-4 a missing permission of an ON product blocks the whole venue instead of that product; M5-5 a newly seen
permission treated as acknowledged; M5-6 Binance MARGIN READY with U-FV-5 open; M5-7 a Bybit SUB key with ContractTrade linear
writes accepted.
Acceptance: GATE (a), (b). Must NOT: weaken any withdrawal or transfer rule; change core's verdict without sbox's in the same task.

---------------------------------------------------------------------------------------------------
### FV6 New futures kinds in the Risk Engine: dated, inverse, USDC perps, X-Perps; TradFi and pre-market rows (M; gate a; main tree)
Slot: after P4 exit, MV14, KR12, FV1.

Files: contract_family.py _RULES rows replacing FV1's placeholders for BYBIT_LINEAR_USDC, BYBIT_LINEAR_DATED, BYBIT_INVERSE,
OKX_SWAP_INVERSE, OKX_FUTURES, KRAKEN_FF (and TradFi/pre-market rows on BYBIT_LINEAR, OKX_SWAP and the KR PF_ segment); risk_inputs.py
_SEGMENT_RULES; venues.py MarginModel rows (VERIFY: Bybit inverse, OKX inverse, OKX FUTURES coin and USDⓈ, Kraken FF_);
risk_evaluate.py (has_funding, has_expiry, DELIVERY_TOO_CLOSE for every dated family, the XPERP funding source); risk_money.py
(cost_to_open rows; settlement fee reserve); the USDⓈ pool via conv (KR 4.4 rule); risk_stats.py floors; LIMIT_FAMILIES widened for
DATED_LINEAR, DATED_INVERSE, INVERSE_PERPETUAL, XPERP, PREMARKET_PERPETUAL with the 7.7 strict rows (declared limit-set hash re-pin,
its effect on stored limit sets and paper configs written in the task note).
Classification rules (each a pinned data row; an unknown value fails closed to UNKNOWN):
- OKX FUTURES/SWAP: XPERP only for instCategory 1 AND ruleType xperp; instCategory 3-6 (any ruleType except pre_market and
  rebase_contract) → TRADIFI_PERPETUAL; ruleType pre_market or rebase_contract → PREMARKET_PERPETUAL; ctType inverse → the inverse
  families;
- Bybit linear: the gold/RWA base-coin row {XAUT, PAXG, ...} → TRADIFI_PERPETUAL whatever the empty symbolType says (C-FV22, Q-FV-30;
  the crypto-path half is H-FV8 in MV2/MV7); stock/ETF/commodity/forex symbolType → TRADIFI_PERPETUAL; status PreLaunch →
  PREMARKET_PERPETUAL;
- the expiry rules of 7.3 apply to every instrument with a settlement time, whatever its family (fail-closed).
Behaviour: 7.3 and 7.4. TradFi and pre-market rows exist but their switch defaults OFF on Bybit, OKX, Kraken. Every new segment stays
NOT_READY until its FUT licence (5.1).
Tests: each segment's notional and W against oracles; DELIVERY_TOO_CLOSE at T − 172,799 s; XPERP funding reserve; USDⓈ conv with the
depeg latch; inverse G7 line; a TradFi X-Perp gets the expiry rule; XAUTUSDT with empty symbolType lands in TRADIFI_PERPETUAL;
Binance goldens unchanged.
Mutations: M6-1 a dated family treated as has_funding; M6-2 XPERP without funding; M6-3 USDⓈ counted 1:1 with USDT; M6-4 the expiry
rule skipped for DATED_INVERSE; M6-5 a TradFi row default ON on Bybit; M6-6 (OKX, XPERP) admits an instCategory 3 instrument; M6-7 a
TradFi X-Perp skips the expiry rule because TRADIFI_PERPETUAL has has_expiry false; M6-8 the gold base-coin row removed.
Acceptance: GATE (a). Must NOT: change Binance families' behaviour.

---------------------------------------------------------------------------------------------------
### FV7 Read adapters for the new futures kinds (L; gate a, b; parallel, new package files)
Slot: after FV0, FV1, MV7, MV8, KR6.

Files: src/trader/adapters/bybit/ (category=linear LinearFutures and settleCoin USDC parse rules, category=inverse; delivery-price and
delivery-record reads), src/trader/adapters/okx/ (SWAP inverse, FUTURES incl. xperp and pre_market rows, estimated-price,
settlement-history), src/trader/adapters/kraken/ (FF_ rows, expired listings), all for FV1's placeholder segments (no table
edit); scope_fv.py read grants (exact rows, added by the one coordinator of the shared pins, 10.1); trimmed fixtures (LA-FV3).
Behaviour: new parse rules appended; MV7/MV8/KR6 parse rows unchanged (M7-1, M8-2 stay mutations of those parsers); every unknown
field value fails closed (family UNKNOWN); the parsers carry instCategory, ruleType and the Bybit base coin so FV6's rules can
classify.
Tests: fixtures round-trip; PendingOpen (Bybit) and preopen/rebase (OKX) not tradable; FF_ isExpired handling; property: an unknown
contractType gives UNKNOWN.
Mutations: M7-1 PendingOpen admitted; M7-2 OKX state rebase admitted; M7-3 a Kraken PI_ row admitted; M7-4 USDC settleCoin mapped to
the USDT segment.
Acceptance: GATE (a), (b). Must NOT: add a write path; loosen an MV or KR parse row.

---------------------------------------------------------------------------------------------------
### FV8 Trade faces, safe-box rows, recon and product choice for the new futures kinds (L; gate a, b; main tree, arm64)
Slot: after FV4, FV5, FV6, FV7, MV17, MV18, KR16, SI6.

Files: Bybit and OKX trade faces (category=linear LinearFutures, settleCoin USDC, category=inverse; OKX SWAP inverse and FUTURES with
tdMode isolated); Kraken KR-W1 widened to ^FF_ by an exact row; sbox data/allowlist/{bybit,okx,kraken}.json rows (VALID_STOP forms
of SI 4.5 per segment; inverse qty in USD on Bybit), every new row shipped with `licensed: false`; sbox's own classification data
for these segments (the parity copy of FV6's rules); FakeBybit/FakeOKX/FakeKraken rows (delivery, settlement events); the
FUTURES-KIND RECON (delivery and settlement records, the inverse coin pool and the designated collateral rule of FV-L12), so the FUT
group never waits for FV22; the FUTURES-ONLY PRODUCT CHOICE rule of 8.5 (perpetual unless the authority names the family), so it
never waits for FV25; the scope_fv.py write grants; FV_WRITE_HOMES rows.
Behaviour: identical order semantics to the designed perpetuals; settlement is a recon event; no roll; nothing of these segments is
READY before the FUT licence release (5.1).
Tests: fidelity rows per segment; a settlement event closes the position in recon; a dated entry inside 172,800 s refused by core and
sbox; G7 on inverse; an inverse entry whose margin would draw on foreign coin refused (GUARD.COLLATERAL_NOT_BOT); an unlicensed
segment refused outside the drill admission.
Mutations: M8-1 an FF_ row without reduceOnly on its stop; M8-2 Bybit inverse qty in coin; M8-3 settlement not reconciled (position
stays); M8-4 PI_ allowed; M8-5 a new segment's rows shipped `licensed: true`; M8-6 the product choice picks a dated contract without
the authority naming it.
Acceptance: GATE (a), (b); the futures-kind drill FV29-FUT is the live proof.
Must NOT: use batch endpoints; write a mode.

---------------------------------------------------------------------------------------------------
### FV9 Spot and margin in the Risk Engine (L; gate a; main tree)
Slot: after FV2, FV6.

Files: risk_intent.py (spot BUY/SELL actions as appended IntentActions or the existing ENTER_LONG/REDUCE with family; MARGIN short;
leverage_request nullable for cash; the shape table per family); risk_inputs.py (PoolBalance per slot and wallet with the
bot_capital designation; Lot and Liability records; AccountModes per product; foreign holdings flagged); risk_book.py (lot rows,
liability rows, inventory and liability clip caps; the narrowed collateral rule of the P4 AMENDMENT FV: a coin pool is a holding
for its bot quantity only); risk_money.py (cost_to_open spot and margin, interest_estimate); risk_evaluate.py (7.1 and 7.2 gates and
codes; the debt cap with pending borrows); risk_stats.py (stress per kind); venues.py MarginModel rows SPOT_MARGIN_BINANCE_ISOLATED,
SPOT_MARGIN_OKX_ISOLATED (ML*_OKX of 7.2), SPOT_MARGIN_KRAKEN and SPOT_MARGIN_BYBIT (cross-scope), each VERIFY; keys.py (spot.* and
margin.* class-H keys of 7.9, mirrored from CeilingView); risk_codes.py (7.7 codes); LIMIT_FAMILIES widened for SPOT,
SPOT_TOKENIZED, STOCK, MARGIN, CONVERT (declared re-pin).
Behaviour: 7.1, 7.2, 7.7. Every spot SELL is capped at the bot lots. Cross-scope margin refused. Foreign coins and stables are
neither equity nor exposure; COIN-M goldens unchanged.
Tests: decide() goldens per scenario (spot BUY sized by stress; SELL above lots refused; margin long buffer law; short without stop
refused; debt cap with a resting entry; APR cap; interest at H; OKX liquidation at ML*_OKX > 1); P4 benchmark invariance extended;
one bet per coin across spot and perp; a foreign BTC in the Bybit UNIFIED wallet makes Bybit inverse BTC NOT_READY.
Mutations: M9-1 foreign coins counted in E; M9-2 spot stress divided by a leverage; M9-3 margin interest omitted from W; M9-4 cross
margin accepted when MARGIN is ON; M9-5 a spot holding and a perp on one coin both approved; M9-6 the debt cap ignores pending
borrows; M9-7 every non-stable pool counted as a holding again (foreign coins as exposure).
Acceptance: GATE (a). Must NOT: change futures goldens; add any write path.

---------------------------------------------------------------------------------------------------
### FV10 Options and structures in the Risk Engine (L; gate a; main tree)
Slot: after FV3, FV9.

Files: risk_intent.py (StructureIntent: kind, legs, max loss, authority covering the kind); risk_inputs.py (OptionPosition, chain
facts with ages); risk_book.py (delta-equivalent rows, structure rows, premium and vega caps); risk_evaluate.py (7.5 gates);
risk_stats.py (the grid stress, IV shock); keys.py (options.* keys); risk_codes.py; LIMIT_FAMILIES widened for OPTION,
OPTION_TRADFI, EVENT, EXCHANGE_SPREAD (declared re-pin).
Behaviour: 7.5 exactly; candidates linear in the number of structures; no per-leg hedge credit.
Tests: goldens for every kind (W = L* + fees); a structure with net short calls refused; stale Greeks refused; daily expiry refused;
coin-settled refused; vega and premium caps; the legging reserve during a partial fill.
Mutations: M10-1 per-leg credit in the book; M10-2 stress not capped by L_rem; M10-3 the min time to expiry skipped; M10-4 a naked put
accepted as a credit spread; M10-5 premium cap counts only filled legs.
Acceptance: GATE (a). Must NOT: price an option; touch the guard (FV11).

---------------------------------------------------------------------------------------------------
### FV11 The SAFE BOX fence per product (L; gate a, b; main tree, safe box)
Slot: after SI6, SI7, FV9, FV10.

Files: trader_safebox guard/rules.py (the per-product Effect text of 7.8, C-FV20; G3 with the family worked out by sbox; the slot
scope), cover.py (VALID_STOP_SPOT, structure cover), accounting.py (A_v terms of 7.8: uncovered spot, tokenized spot and stock at
full notional; margin pairs; pending borrows in the debt cap), view.py (lots counted from sbox's own fills; bot_capital and foreign
quantity; liabilities and interest from its own reads; option marks and Greeks from its own public reads; the SUB slots' free
balance and liability), leverage.py (margin line); data/allowlist/<venue>.json product rows PER SLOT with `licensed: false` (SUB:
category=option only; refused while OFF); sbox's own instrument classification data (parity-tested against trader_domain's rules);
the refused-by-name list (FV-L7, FV-L10, C-FV14, every margin-transfer path); the private-stream relays of 8.1 for Binance spot
(ws-api subscribe.signature), margin (userListenToken), options (listenKey on fstream /private), stocks (nbstream), Bybit spot and
SUB, OKX products (sbox signs and renews; gap recovery by REST resync); data/egress.toml rows (ws-api.binance.com,
stream.binance.com, eapi.binance.com, nbstream.binance.com, api.binance.com order paths; port 443 only; NEEDS_ROUTER_ACT; the Kraken
rows are FV16's); the L0 mirror in risk_ceilings.py (fence_form per family, P4 AMENDMENT 8 style); G-P7/G-P8 extended; tests/safebox/*.
Behaviour: 7.8 in full; categorical refusals are bugs of the requesting release (SI rule).
Tests: every row of 7.8 per venue; standalone borrow refused by name; WalletTransfer refused; a SELL above sbox's own lot count
refused even if core says otherwise; closing a protecting long leg is RISK_INCREASING; a spot SELL within the lots, a spot stop, an
AUTO_REPAY exit within the debt, a standalone REPAY and an option close all pass under OFF, NOT_READY, HALT, venue STOP, expired
authority and from SYSTEM origin; a linear order signed with the Bybit SUB key refused (SLOT_SCOPE); an OF_ order with the Kraken
MAIN key refused; a SUB entry above free balance refused; SUB liability > 0 stops entries there; latency target kept (SI5 perf with
the new rows).
Mutations: M11-1 sbox trusts core's lot count; M11-2 a spot stop on last price accepted where index is pinned; M11-3 the interest term
dropped from A_v; M11-4 an OFF product row admitted; M11-5 Kraken WalletTransfer admitted; M11-6 an option BUY above V_m × 1.05;
M11-7 a spot SELL over the bot lots classed reducing; M11-8 an AUTO_REPAY BUY over the debt classed reducing; M11-9 uncovered spot
counted at s_dn in A_v; M11-10 a TradFi symbol declared CRYPTO_PERPETUAL passes G3; M11-11 a linear order signed with the SUB key
admitted; M11-12 SUB liability ignored; M11-13 an OF_ order signed on the Kraken MAIN slot admitted.
Acceptance: GATE (a), (b). Must NOT: read core.db or core numbers (SI rule).

---------------------------------------------------------------------------------------------------
### FV12 Market data hubs: spot books, option chains, IV and Greeks, borrow rates (L; gate a, b; main tree, arm64, perf)
Slot: after MV12, KR9 and the public parts of FV13-FV16.

Files: src/trader/marketdata/ product hubs (bounded watch sets, conflation), market_models.py (SpotTick without funding; OptionMark
with IV and Greeks and their ages; BorrowRate), universe.py (per-product eligibility keys; OFF products excluded from the active
universe but recorded if Q-FV-13), the core recorder rows, keys.py universe.eligible.* per product (class C).
Behaviour: 8.1 rules; Greeks normalised by GreekUnits; ages carried to decide() and the pack.
Tests: book sync per venue (Kraken CRC32); chain snapshot parse per venue; staleness; CPU budget on arm64 (perf assertion).
Mutations: M12-1 Greeks age not carried; M12-2 an OFF product subscribed to streams beyond the recording set; M12-3 OKX PA Greeks used as
BS.
Acceptance: GATE (a), (b). Must NOT: open a signed connection (sbox owns signed reads and every private user-data stream, 8.1).

---------------------------------------------------------------------------------------------------
### FV13 Binance read adapters: spot, margin, options, stocks and convert reads (L; gate a, b; parallel, new files)
Slot: after FV0, FV1 and the Phase 2 Binance adapters.

Files: src/trader/adapters/binance/ (HostKind SPOT rows beyond apiRestrictions; EAPI host kind; endpoint rows with DOC weights:
api/v3 exchangeInfo, depth, trades, account, myTrades, openOrders, account/commission; /sapi/v1/margin isolated account, allPairs,
maxBorrowable, interestHistory, next-hourly-interest-rate; /eapi/v1 exchangeInfo, mark, depth, ticker, marginAccount, position,
userTrades, exerciseRecord, bill; /sapi/v1/equity market reads; /sapi/v1/convert exchangeInfo); parse modules per product;
for FV1's segments BINANCE_SPOT, BINANCE_MARGIN, BINANCE_OPTIONS, BINANCE_STOCKS, BINANCE_CONVERT (no table edit); scope_fv.py exact read grants;
src/trader/admin/ctl/real_wiring.py grant reasons.
Behaviour: keyless reads direct; signed reads through sbox gate.read rows (FV11 adds them). Chinese symbols URL-encoded (MV
addendum). Private user data (8.1 owner rule): the parse side of the spot (ws-api subscribe.signature), margin (userListenToken,
24 h), options (listenKey 60 min, fstream /private) and stocks (nbstream) streams, their event models, renewal timing and the REST
resync after a gap; the signing and holding of the stream are FV11's in sbox.
Tests: fixtures; weights; the require_binance_segment guard refuses the new segments on futures-only paths.
Mutations: M13-1 a spot segment accepted by a futures-only path; M13-2 options weight pool shared with fapi; M13-3 equity reads
without the disclaimer state.
Acceptance: GATE (a), (b). Must NOT: add a write row.

---------------------------------------------------------------------------------------------------
### FV14 Bybit read adapters: spot, options, spot-margin state, spread instruments, SUB slot (M; gate a, b; parallel)
Slot: after FV0, FV1, MV7, MV9.

Files: src/trader/adapters/bybit/ (category=spot, category=option with cursor and baseCoin=All, option-base-coins, spread instrument
and book; SUB slot signed reads: wallet-balance with its borrow/liability fields, coin-greeks, account/info marginMode, query-api of
the SUB key; the private /v5/private topics order.spot, position.option, greeks parse side) for FV1's segments BYBIT_SPOT,
BYBIT_OPTION, BYBIT_SPREAD (no table edit; the SUB slot credential kind is FV1's VenueDescriptor row); the U-FV-9 settlement: the
first SUB signed read names which group USDT options need (10005 answer), and FV31's least-privilege rule takes it; scope_fv.py rows.
Tests: fixtures; orderLinkId required for options noted as a capability; symbolId mapping for PerpOptions renames.
Mutations: M14-1 options listed from baseCoin default (BTC only); M14-2 the SUB slot's reads sent with the MAIN key; M14-3 the SUB
liability field not parsed.
Acceptance: GATE (a), (b). Must NOT: write anything.

---------------------------------------------------------------------------------------------------
### FV15 OKX read adapters: SPOT, MARGIN, OPTION, EVENTS, sprd (L; gate a, b; parallel)
Slot: after FV0, FV1, MV8, MV10.

Files: src/trader/adapters/okx/ (instruments SPOT, MARGIN, OPTION, EVENTS with seriesId; opt-summary; event-contract series, events,
markets; sprd spreads, books; signed reads interest-accrued, interest-rate, interest-limits / position tiers (mmr_tier for
ML*_OKX), max-loan, greeks, account/config opAuth, settleCcy and mgnIsoMode);
for FV1's segments OKX_SPOT, OKX_MARGIN, OKX_OPTION, OKX_EVENTS, OKX_SPRD (no table edit); scope_fv.py rows.
Tests: tradeQuoteCcy for USD on USDC books (OK P1); EVENTS YES-only market data; px/pxUsd/pxVol units.
Mutations: M15-1 a Crypto-USD instId accepted after 2026-09-30; M15-2 the opAuth flag ignored for readiness.
Acceptance: GATE (a), (b). Must NOT: write anything.

---------------------------------------------------------------------------------------------------
### FV16 Kraken read adapters and the SPOT_API slot (L; gate a, b; parallel for the adapter; the signer part main, safe box)
Slot: after FV0, FV1, KR6, KR7, SI4.

Files: src/trader/adapters/kraken/ (instruments?contractType=options, option tickers by symbol, rfqs public board; api.kraken.com
public AssetPairs, Depth, Trades, Ticker, OHLC; signed Balance, TradeBalance, OpenOrders, OpenPositions, TradesHistory, TradeVolume,
GetApiKeyInfo, GetWebSocketsToken through sbox; the Kraken SUB slot's derivatives reads for options: /trading/instruments
restricted flag, accounts, open positions); trader_safebox/sign Kraken spot signer (API-Sign HMAC-SHA512 over path +
SHA256(nonce + body), strictly increasing 64-bit nonce per key, DOC KR §9); the private spot stream on wss://ws-auth.kraken.com with
a GetWebSocketsToken token (sbox holds it; token lifetime and renewal UNVERIFIED, settled by the fixture; REST resync after a gap);
data/egress.toml rows api.kraken.com, ws.kraken.com, ws-auth.kraken.com (port 443, NEEDS_ROUTER_ACT; refused while every Kraken spot
family is OFF; this task is their ONLY owner); parse modules for FV1's segments KRAKEN_SPOT, KRAKEN_OPTIONS (no table edit);
scope_fv.py rows.
Tests: signer golden vectors from the DOC; nonce monotonic across restarts; option tickers without bid/ask handled (no liquidity → not
admissible); xStocks asset_class; the ws-auth token renewed before expiry and a gap triggers the REST resync.
Mutations: M16-1 nonce reused after restart; M16-2 the spot signer reachable for a futures path; M16-3 egress open while spot is OFF;
M16-4 the private stream gap not followed by a resync.
Acceptance: GATE (a), (b). Must NOT: call WalletTransfer or any write.

---------------------------------------------------------------------------------------------------
### FV17 The Fakes per product (L; gate a; tests only; new files, same checkout)
Slot: after MV11, MV16, KR8, KR14, FV13-FV16.

Files: tests/fakes/ FakeBinance spot, margin, eapi; FakeBybit spot, option, spread, SUB; FakeOKX SPOT, MARGIN, OPTION, EVENTS, sprd;
FakeKraken spot (api.kraken.com, ws-auth token), options RFQ on a SUB slot; Bybit SUB cross liability on negative equity; the private
user-data streams with gaps; wire_facts rows per product (fill fees in the received asset, borrow inventory errors
-3045, option LIMIT-only, settlement events, clearing rejection of spreads, FORBIDDEN_CALLED for every refused path).
Tests: fidelity tables; each Fake refuses what the venue refuses.
Mutations: M17-1 FakeBinance options accept MARKET; M17-2 FakeOKX spread never rejects at clearing; M17-3 a Fake allows WalletTransfer.
Acceptance: GATE (a). Must NOT: be imported by src.

---------------------------------------------------------------------------------------------------
### FV18 Binance trade faces: spot, isolated margin, options (L; gate a, b; main tree, arm64)
Slot: after P5-E8, FV4, FV11, FV13, FV17.

Files: src/trader/adapters/binance/trade_spot.py (POST /api/v3/order LIMIT, LIMIT_MAKER, STOP_LOSS protective; cancel; no SOR, no
pegged, no iceberg at his size), trade_margin.py (POST /sapi/v1/margin/order isIsolated TRUE with AUTO_BORROW_REPAY and
autoRepayAtCancel; AUTO_REPAY exits; repay row), trade_options.py (POST /eapi/v1/order LIMIT, reduceOnly; no MMP, no block); the
WRITE_TABLE rows as SUBSETS of the sbox allow-list (test_write_path_confinement); FV_WRITE_HOMES rows; licence rows per product.
Behaviour: every order through ExecEngine, RiskEngine and sbox gate.write; outcomes classified (503 = UNKNOWN).
Tests: fidelity; borrow failure; partial fills with fee in base; option LIMIT only; the 100 orders/min options pool (G13).
Mutations: M18-1 a margin entry without autoRepayAtCancel; M18-2 a spot stop larger than the lot; M18-3 an option MARKET order; M18-4 the
write row outside its home file.
Acceptance: GATE (a), (b). Must NOT: call /sapi/v1/asset/transfer, borrow-repay type BORROW, or any agreement path.

---------------------------------------------------------------------------------------------------
### FV19 Bybit trade faces: spot (MAIN), options (SUB), spot margin (SUB, refused), spread (M; gate a, b; main tree, arm64)
Slot: after MV17, FV11, FV14, FV17, FV31.

Files: src/trader/adapters/bybit/trade_spot.py (category=spot Limit and the spot stop form), trade_option.py (category=option Limit,
orderLinkId, reduceOnly; SUB key only), trade_spot_margin.py (isLeverage=1; SUB; refused while margin.cross_allowed false; the SUB
key carries no Spot group while it is refused), trade_spread.py (/v5/spread/order; both-legs rule); async-ack handling
(ACCEPTED_PENDING) fed by the sbox-held private streams; rows as allow-list subsets, per slot.
Tests: async ack and duplicates (HX-MV5 style); options cancel-all never used; batch never used; SUB slot isolation in BOTH directions
(no MAIN key on SUB paths; the SUB key signs category=option only); a SUB option entry with premium + fees above free USDT refused;
SUB liability > 0 leaves only reducing orders.
Mutations: M19-1 an option order without orderLinkId; M19-2 isLeverage=1 sent on MAIN; M19-3 a spread with spot OFF admitted; M19-4 a
linear order signed with the SUB key; M19-5 a SUB entry while the SUB liability is above 0.
Acceptance: GATE (a), (b). Must NOT: write /v5/account/set-margin-mode or any Wallet path.

---------------------------------------------------------------------------------------------------
### FV20 OKX trade faces: spot, isolated margin, options, events, Nitro spreads (L; gate a, b; main tree, arm64)
Slot: after MV18, FV11, FV15, FV17.

Files: src/trader/adapters/okx/trade_spot.py (tdMode cash; algo conditional stop on SPOT), trade_margin.py (MARGIN tdMode isolated,
ccy; reduceOnly exits), trade_option.py (OPTION limit/post_only/fok/ioc, px only; no mmp), trade_event.py (EVENTS outcome yes/no,
isolated), trade_sprd.py (/api/v5/sprd/order; pendingSettleSz and clearing rejection); clOrdId 32 alphanumerics; rows as subsets.
Tests: band edges (51006); 5 % frozen quote on spot market orders not used (LIMIT only); event disputes; spread rejection after match.
Mutations: M20-1 tdMode cross accepted on MARGIN; M20-2 an option px given as pxVol; M20-3 an event order on a "hit" market.
Acceptance: GATE (a), (b). Must NOT: activate options or set the settle currency (his acts).

---------------------------------------------------------------------------------------------------
### FV21 Kraken trade faces: spot and xStocks (SPOT_API), options RFQ requester (SUB) (M; gate a, b; main tree, arm64)
Slot: after KR16, FV11, FV16, FV17, FV31.

Files: src/trader/adapters/kraken/trade_spot.py (AddOrder limit, stop-loss trigger index, validate drill; AmendOrder; CancelOrder; no
CancelAll, no CancelAllOrdersAfter), trade_rfq.py (POST rfqs/open-rfqs with legs, accept-offer only within options.price_cap of the
mark; never place an offer; signed ONLY with the Kraken SUB slot key); spot margin (leverage) built and refused (cross-scope);
cl_ord_id format per U FV-KR-U10.
Tests: maker-protection holds; RFQ 404/403 mapping; the nonce; xStocks asset_class; an OF_ RFQ with the MAIN key refused.
Mutations: M21-1 an RFQ offer (maker side) placed; M21-2 AddOrder with leverage while cross is refused; M21-3 WalletTransfer; M21-4 an
RFQ signed with the MAIN futures key.
Acceptance: GATE (a), (b). Must NOT: call the Assignment Program or any transfer.

---------------------------------------------------------------------------------------------------
### FV22 Reconciliation and the product ledgers (L; gate a, b; main tree; built in one part per product group)
Slot: each group's part after P5-E13 and the FV18-FV21 parts of that group (SPOT, MRG, OPT, OTH); the futures-kind recon is FV8's.

Files: the P5 E13 recon modules, per product: inventory lots (FIFO, fee in base), FOREIGN holdings, liabilities and hourly interest,
option positions with exercise and settlement events (Binance EXERCISE_PNL and EXERCISE_FEE bills; Bybit delivery records; OKX bill
subtypes 170-172; Kraken settlement), event settlements, spread legs; foreign-order classes (Bybit createType of strategy, bot,
copy-trading and Paradigm children; OKX algo children); the "unknown wallet movement" alarm per wallet and slot; the bot_capital
ledger (designation, foreign quantity, BNB-paid fees when he allows them); fed by the sbox-held private streams of 8.1 and their REST
resync.
Tests: every settlement path closes positions exactly; a manual coin deposit becomes FOREIGN and is never sold; residual debt
triggers a repay; interest booked as cost not flow.
Mutations: M22-1 a deposit counted as a bot lot; M22-2 a settlement left as an open position; M22-3 interest booked as a NAV flow.
Acceptance: GATE (a), (b). Must NOT: write orders (recon reads only, plus the RISK_REDUCING repay through the gate).

---------------------------------------------------------------------------------------------------
### FV23 PaperVenue, SimExchange and LabVenue per product (M; gate a; main tree)
Slot: after P5-E15, MV20, KR18, FV22.

Files: VenueProfile rows per product; SimExchange fills (7 product models of 8.3); PaperVenue per product (keyless); paper guard
profiles built from the family tables (src/trader/risk/paper_guard.py:322-335 literals replaced, ICM 2.3); virtual account one pool
per product wallet.
Tests: paper decisions equal live decisions on the same inputs per product; settlement in paper.
Mutations: M23-1 paper options fill at mid regardless of spread; M23-2 paper margin without interest.
Acceptance: GATE (a). Must NOT: show paper as real.

---------------------------------------------------------------------------------------------------
### FV24 Brains: DecisionV2, evidence pack product sections, tools, charter (L; gate a, b; main tree)
Slot: after BR-B8, the MV/KR brain amendments, FV1, FV12.

Files: src/trader_domain/brain_outputs.py (DecisionV2 append-only; v1 still valid), brain_pack.py (product sections; FundingSection
optional when has_funding false), docs/TOOLS.md and the tool schemas (product-aware, new read tools, no switch tool), the charter
line of 8.4 (the SAME human-owned version bump as DecisionV2; BR-B8's charter is not touched), validators refusing free strikes and
switch names.
Tests: v1 decisions unchanged; v2 round-trips; a v2 asking an OFF product ends NO_TRADE PRODUCT_OFF journaled; the static test that no
tool or output field can name a switch, ceiling or mode.
Mutations: M24-1 a v2 decision with a free strike accepted; M24-2 a tool that writes product state; M24-3 an OFF-product proposal
silently dropped (not journaled).
Acceptance: GATE (a), (b). Must NOT: touch the brain worktree outside MERGE rules.

---------------------------------------------------------------------------------------------------
### FV25 Routing over (venue, product) and the contract choice (M; gate a, b; main tree, arm64, perf)
Slot: after MV25, KR21, FV9, FV10, FV24.

Files: src/trader_domain/venue_routing.py (product cost terms), NEW src/trader_domain/contract_choice.py (7.5 (m) expiry and strike
rules; spot versus futures rule of 8.5; it replaces FV8's futures-only product choice with the full cost rule), RouteRecord gains
family and contract.
Tests: the precompute under 1 ms per armed coin; ties; the closed rules; an OFF product never chosen.
Mutations: M25-1 the router picks an OFF product; M25-2 a strike outside the delta band; M25-3 a split across products.
Acceptance: GATE (a), (b). Must NOT: learn the routing formula (code only, MV rule).

---------------------------------------------------------------------------------------------------
### FV26 Lab and learning per product (L; gate a, b; main tree)
Slot: after the P12 BT gates, MV27, KR22, FV23 and enough RC-FV1 history.

Files: archive imports (spot prefixes), recorded chain loaders, cost and fill models per (venue, family), BT-16 product_scope, LE
TrainingExample family field, the SL-C2 spot variant spec (data).
Tests: a lineage tested on futures cannot be promoted for spot; too-short option history gives NOT_ENOUGH_HISTORY.
Mutations: M26-1 product_scope ignored at promotion; M26-2 option fills at mid in the lab.
Acceptance: GATE (a), (b). Must NOT: change a gate threshold.

---------------------------------------------------------------------------------------------------
### FV27 Portal: the switch matrix wiring, positions and orders per product, the manual Trade page per product (L; gate a, c; main tree)
SIMPLIFIED by RULES-REVIEW-20261120 #44 (user 2026-11-20): the manual Trade page per product starts with Limit, Market, Stop, TP/SL and Close; the options structure builder, its test "structure max-loss preview equals FV3" and mutation M27-2 move to its later version. Everything else in FV27 is unchanged.
Slot: after MV28, KR23, SI8, FV4 and, per product group, that group's FV22 part (the new futures kinds show in the existing futures
views with their family label and expiry countdown, so the FUT group does not wait for FV27).

Files: P17 portal views and static assets (no new JS library); sbweb matrix (FV4) linked from the Exchanges page; manual Trade page
variants (8.6); "close all on this product" (core.sock RISK_REDUCING verb, per (venue, family)); Arabic texts.
Tests: no portal page can change a switch (static and runtime); manual orders only on ON and READY products; numbers with their ages;
structure max-loss preview equals FV3.
Mutations: M27-1 a portal button that posts to the switch writer; M27-2 the preview uses a different max-loss function; M27-3 a manual
order on an OFF product accepted.
Acceptance: GATE (a), (c). Must NOT: hold a secret input (SI8 rule).

---------------------------------------------------------------------------------------------------
### FV28 Other products: Binance Stocks, Convert on three venues (M; gate a, b; main tree)
Slot: after FV18-FV20, FV11.

Files: Binance trade_stocks.py (MARKET/LIMIT, DAY/GTC, sessions; refused while stocks.allow_without_exchange_stop false); convert
faces (Binance /sapi/v1/convert getQuote and acceptQuote, Bybit /v5/asset/exchange quote-apply and convert-execute, OKX
/api/v5/asset/convert estimate-quote and trade) limited to stable-to-stable pairs and convert.max_amount_share, each convert either
his manual act or carrying a registered brain authority, W_conv counted against the depeg latch, and refused when it would leave a
pool below the margin it backs; allow-list rows; Fakes rows; stocks counted in A_v at full notional.
Tests: a convert to a coin refused by core and sbox; a convert without his manual act or a brain authority refused; a Futures Convert
that would drop the USD-M wallet below its margin refused; stocks refused while the flag is false; halts.
Mutations: M28-1 a stable-to-coin convert accepted; M28-2 stocks admitted with the flag false; M28-3 a brain-free automatic convert
accepted; M28-4 a convert that drains a futures margin pool accepted.
Acceptance: GATE (a), (b). Must NOT: call the equity disclaimer path.

---------------------------------------------------------------------------------------------------
### FV29 Product drills DR-FV, one task per product group: FV29-FUT, FV29-SPOT, FV29-MRG, FV29-OPT, FV29-OTH (M each; gate a, b, c; main tree, container)
Slots (10.2): FV29-FUT after FV4, FV5, FV8, MV29, KR24; FV29-SPOT after the FV22 spot part, FV23, FV25, FV27; FV29-MRG after
FV29-SPOT and the FV22 margin part; FV29-OPT after the FV22 option part, FV25, FV27, FV31, FV32; FV29-OTH after FV28 and the FV22
other part. No group waits for another group's drill.

Drill admission (5.1, the only way past PRODUCT_NOT_READY): DRILL is the sole missing readiness item, his product switch is ON, a
registered brain DRILL authority covers that (venue, family, segment) (SI cap 900 s), venue minimum size, one lifecycle, the drill
fee cap; sbox journals the drill from its own signed responses and reads, and only that journal sets DRILL. Drills run only for
products he switched ON or futures kinds that are ON by default.
- D-FUT: per new futures segment: entry LIMIT, VALID_STOP placed and read back, tighten, close; settlement not awaited.
- D-SPOT: buy minimum, spot stop placed and read back (settles VALID_STOP_SPOT forms, D-SPOT3), sell exactly the lot, fee in base
  booked.
- D-MRG: isolated pair: entry with borrow, interest booked after one hour, exit with auto-repay, zero residual debt.
- D-OPT1: long single at minimum size; Greeks and mark read; close; (settlement observed on a later expiry if he leaves one).
- D-OPT2: a debit vertical legged long-first by FV32; one settlement price per expiry verified from the venue's delivery record.
- D-OTH: one event share; one stable-to-stable convert (his manual act or a brain authority); a spread combo if both legs are ON.
Files: drill scripts in the P5/MV29 framework; sbox's drill journal and the DRILL readiness item; the core display licence rows per
(venue, family, segment); the licence release request (the safe-box release that flips `licensed: true` after the group's verifier
row, approved by him).
Tests: drill dry runs on the Fakes; licence absent → product NOT_READY; core's drill report never sets sbox's DRILL.
Mutations: M29-1 a drill without brain consent; M29-2 READY set before the drill passes; M29-3 a drill admitted with another
readiness item missing; M29-4 a drill above the venue minimum size.
Acceptance: GATE (a), (b), (c) per group. Must NOT: drill a product he left OFF (except default-ON futures kinds); set any readiness
item from core.

---------------------------------------------------------------------------------------------------
### FV30 Product campaign, real-kill tests and the FV mutation round, per group: FV30-FUT, -SPOT, -MRG, -OPT, -OTH (M each; gate a, b, c; main tree, container)
Slot: each after its FV29 group.

Files: the campaign of MV24/KR20 widened to the group's products: kills during legging, during a borrow, during settlement; restart
recovery of lots, liabilities and structures; a lost product_switch record (every product OFF until he re-confirms); every FV
mutation of the group re-run.
Acceptance: GATE (a), (b), (c); every mutation killed twice. Then the group's hardening round (section 12).

---------------------------------------------------------------------------------------------------
### FV31 Account slots: intake, vault, check-before-save, renewal and identity baseline for SUB and SPOT_API (M; gate a, b; main tree, core + safe box)
Slot: after FV5, SI4, MV22, KR19; before FV19 and FV21. Owner of AccountSlotIntake.

Files: the per-slot connect and renew wizard (readme :162: the full read-only check BEFORE save, atomic swap, every problem listed
in Arabic with the fix, "check again"), for the Bybit SUB (RSA key made in the router as MV Q4, or the sealed form), the Kraken
SPOT_API key and the Kraken SUB derivatives key; vault slots per (venue, slot); sbox VENUE_ACCOUNT identity baseline per slot (UID or
account id from its own signed read) and the vau_ per slot (P5 :2238); the per-slot least-privilege judges of FV5 (Bybit SUB:
options group only unless U-FV-9 proves ContractTrade is required; never Spot, Wallet, Exchange, Earn, BlockTrade; Kraken SPOT_API:
the section 15 list; Kraken SUB: General Full Access, withdrawal No Access, IP bound); the per-slot event rule of the SI AMENDMENT
FV (connecting, renewing or losing a slot never voids the global lva_ and never trips the MAIN slot's futures; a withdraw or transfer
permission on any slot refuses everything everywhere); the safe-box page texts; the MV22/KR19 amendment hooks.
Tests: a slot key with a withdraw or transfer permission refused at check and blocks all venues if seen later; a failed check
changes nothing (old key stays); adding a SUB slot leaves lva_ and MAIN futures untouched; a SUB key whose UID equals MAIN's is
refused (the SUB must be a different account); a Kraken SUB without the restricted flag false stays NOT_READY.
Mutations: M31-1 a slot connect voids the global lva_; M31-2 the SUB key saved before its check passes; M31-3 a SUB identity equal to
MAIN accepted; M31-4 a SUB key with the Spot group accepted while spot margin is refused.
Acceptance: GATE (a), (b). Must NOT: write any account mode or create a sub-account (his acts); hold a secret in core or the portal
(SI8 rule).

---------------------------------------------------------------------------------------------------
### FV32 Option legging coordinator (StructureCoordinator) and the non-futures TWO_LEG legs (M; gate a, b; main tree, arm64)
Slot: after FV10, FV11, the option parts of FV18-FV21, MV15 and MV23 (as widened by the MV AMENDMENT FV); before FV29-OPT and before
any TWO_LEG with a spot or option leg. HX-FV4 is its adversary.

Files: NEW src/trader/exec/structure_coordinator.py (the legging executor of 7.5 (c): long legs first, a short leg only after its
protecting long leg is FILLED in at least the same quantity, partial-fill caps, options.leg_timeout_s = 30 s, keep or close the
filled long legs by the long-premium rule, short legs closed first, the legging reserve max(W_struct, Σ long premiums + fees));
the Kraken native multi-leg RFQ path; the TwoLegIntent widening for a spot leg (cash-and-carry) and an option leg, under each leg's
product rules; exchange spread combos counted as TWO_LEG risk; scope_fv.py grants; FV_WRITE_HOMES rows.
Tests: every legging path on the Fakes (partial long fill caps the short; timeout; kill during legging; amend of a protecting leg
refused as RISK_INCREASING); a cash-and-carry with SPOT OFF refused; the reserve never below W_struct.
Mutations: M32-1 a short leg sent before its long leg fills; M32-2 a partial long fill not capping the short; M32-3 the long leg closed
first while the short is open; M32-4 a spot leg admitted with SPOT OFF.
Acceptance: GATE (a), (b). Must NOT: build calendars, ratios or naked shorts; give per-leg hedge credit.

=====================================================================================================
## 12. HARDENING ROUND AND VERIFIERS (independent adversaries per product group; each writes findings, a fix round follows)
=====================================================================================================

- HX-FV1 Futures-kind adversary (after FV30-FUT): settlement inside a hold; XPERP funding; USDⓈ depeg; inverse coin pool drawing on
  foreign or lot coin; a TradFi or gold-RWA symbol declared crypto; a new segment READY before its licence; a dated entry at
  T − 172,799 s by every path (core, manual, brain, drill).
- HX-FV2 Spot adversary: selling his coins (foreign lots, deposits during a trade, fee in base, BNB-paid fees, partial fills); stop gaps
  on last price; unified-account collateral double use (spot cash also counted as futures margin); exits trapped under OFF or HALT;
  uncovered spot under-counted in A_v.
- HX-FV3 Margin adversary: borrow left after cancel; interest growth past H; stacked resting borrows past the debt cap; borrow inventory
  failure mid-entry; a standalone borrow by any route; an AUTO_REPAY BUY above the debt classed reducing; a cross-scope account reached
  by a mis-keyed request; liquidation at margin level (OKX ML* conversion).
- HX-FV4 Options adversary: naked shorts by legging tricks (close the long leg first, partial fills, amend to a different strike);
  calendars disguised as verticals; stale Greeks; daily expiries; coin-settled options; settlement at different prices per leg;
  futures orders or loans through a SUB key; SUB liability growth; Kraken options reaching the MAIN account.
- HX-FV5 Others adversary: event "hit" markets and disputes; spread clearing rejection; stable-to-coin convert; a brain-free convert;
  a convert draining a margin pool; stocks without stops.
- HX-FV6 Switch and permission adversary (after FV4, FV5, FV31, before the first licence release): every process and socket trying to
  write the switch or a readiness item; a permission present for an OFF product, newly seen and unacknowledged; a missing permission
  for an ON product; switch flips during an in-flight order; a lost or corrupted record; GO LIVE, restart, a slot connect and a key
  change not altering it.
- HX-FV7 Mutation round per group: every FV mutation of the group and the meta-mutations, twice, then the fix round.

Verifiers: FV-V-BN, FV-V-BY, FV-V-OK, FV-V-KR, each writing one phase_gate row per product group. A segment becomes BUILT (and so can
become READY) only after its group's verifier row AND the safe-box licence release he approves (5.1). Under Q-FV-29 = A every group's
verifier rows land before GO LIVE; under B, futures GO LIVE waits for none of them (FV-L15).

=====================================================================================================
## 13. RUNTIME AND RESOURCE COST ON THE ROUTER
=====================================================================================================

| Item | Cost | Basis |
|---|---|---|
| RC-FV1 recording | about 250 MB a day gzip, about 91 GB a year, no age prune (readme :169 reserve governor); well under 0.05 core in its own process | ESTIMATE (8.2) |
| Core hubs for ON products | spot tops of the watch set and two option chains per venue: about 200-600 extra msg/s at worst, about 0.01-0.03 core at 55 µs per message | ESTIMATE from the MV per-message cost (MV section 8) |
| Memory | about +100-250 MB in core for chains (about 1,700 Binance, 3,400 Bybit crypto, OKX and Kraken rows) and books | ESTIMATE |
| sbox | product rows add allow-list lookups; the 3 ms p99 gate target re-measured in FV11 (SI5 perf) and on the router (SI10) | target |
| Request budgets | Binance options pool 400 weight/min and 100 orders/min (LIVE) is the tightest; Bybit options 10/s, cancel-all 1/s (never used); OKX 60 per 2 s per instrument (options per family); Kraken spot engine counter per pair | DOC |
| Gate time | about +90-180 s per leg after all FV tasks (fixtures, Fakes, property files); container leg +5-10 min for the product campaign | ESTIMATE |
| Agent time | 33 tasks (FV0-FV32; FV22, FV29 and FV30 in group parts, about 41 task slots) plus 7 adversaries, verifier rows per group and the fix rounds: about 40-58 h | ESTIMATE at 45-60 min per task slot |
| Before GO LIVE, Q-FV-29 = B | FV0 and FV1 (about 2 slots, about 2 h) PLUS added scope inside existing tasks: the SI7 record, first values, fail-closed rule and CeilingView binding (about +0.5 slot in SI7), the read-only matrix in SI8 (small), MV2 H-FV4 (small), the hand-offs H-FV1 (P4-H2, SI6, P5-E13), H-FV3, H-FV8 (MV2/MV7 coin-map row and test), H-FV9 (KR19 text and read), and the FN4 package showing the matrix: about 3-4 slots in all (3-5 h). FV16's signer part moves after GO LIVE | ESTIMATE |
| Before GO LIVE, Q-FV-29 = A (default) | all of the above plus every FV build task, hardening round and verifier row except the live drills of products he left OFF and lab promotion: about 40-55 h of agent time plus gate queue time; ESTIMATE +1 to 3 weeks of calendar time depending on usage limits (an estimate, not a promise) | ESTIMATE |

What cannot work, plainly:
- Options at 200 USD under his limits (7.10); option strategies before months of recorded history.
- Selling options without a defined maximum loss (refused by design, FV-L11).
- Moving collateral between a venue's own wallets or to a Bybit sub-account by the program (his act; Q-FV-4).
- Bybit options and spot margin in the main account (they need cross for the whole account; C-FV3).
- Kraken options on the MAIN futures account (portfolio margin would merge them with futures; only a separate derivatives
  subaccount, C-FV19); Kraken options on an empty order book; RFQ quotes depend on market makers answering at his size.
- Stocks without an exchange stop at any useful size under the guard's full-notional bound.
- Market-maker-only, whitelist and 100,000 USD products (C-FV13).

=====================================================================================================
## 14. OPEN QUESTIONS FOR THE USER (his standing rule: the recommended default is taken unless he says otherwise)
=====================================================================================================

| # | Question | Recommended default |
|---|---|---|
| Q-FV-1 | Which products are ON at the start? | Futures ON on every connected venue; every other product OFF |
| Q-FV-2 | The NEW futures kinds (Bybit USDT dated, USDC perps, inverse; OKX inverse swaps, coin and USD-margined dated, crypto X-Perps; Kraken FF_): count as "futures" and default ON? | Yes: ON, but each listing segment trades only after its own tasks, drill, hardening round and verifier row and the safe-box licence you approve, all checked by the safe box itself, and you get an e-mail before its first trade |
| Q-FV-3 | TradFi (stocks, ETFs, commodities, forex, bonds, including OKX stock and commodity X-Perps) and pre-market perpetuals on Bybit, OKX and Kraken | Built; switch OFF (your earlier "crypto only" default stays). Binance TradFi and its pre-IPO perps stay as you decided (ON, after you sign) |
| Q-FV-4 | Transfers between your own wallets (spot, margin, futures, options, a Bybit sub-account) | None by the program; you fund each wallet; withdrawals stay yours. A bounded, audited same-account transfer verb can be designed later only if you ask |
| Q-FV-5 | Margin: isolated pair or cross | Isolated pair only (Binance, OKX); cross-scope margin refused (margin.cross_allowed false), which keeps Bybit and Kraken spot margin built but not tradable |
| Q-FV-6 | Short options without a defined maximum loss (naked calls and puts, short straddles, ratios), and covered calls or cash-secured puts | Refused by a separate setting even with options ON; covered calls and cash-secured puts not in the first version |
| Q-FV-7 | Defined-risk structures (debit and credit verticals, iron condors) when options are ON | Yes, after their own legging drill; on Binance only if your account has writing access |
| Q-FV-8 | Bybit options need cross margin for the whole account; your MV rule Q7 says "never cross margin" | Allow ONE stated exception: a separate Bybit sub-account that you create, set to cross, key (options permission only) and fund, holding options only (no futures, no loans, any debt there stops new entries); the main account stays isolated; never switch the main account; spot margin stays refused. If you say no, Bybit options stay unavailable |
| Q-FV-9 | Kraken spot, xStocks and spot margin need a second key on api.kraken.com | Built; you create that key only when you switch a Kraken spot product ON; Kraken's Unified Wallet stays refused |
| Q-FV-10 | A permission for an OFF product found on a key | WARN only once you have acknowledged it on the safe-box page (the paths stay refused); a permission newly seen and not acknowledged stops entries on that exchange until you acknowledge it (it can mean someone changed your key); an ON product without its permission is NOT_READY for that product only; withdraw, transfer and portfolio margin still stop everything |
| Q-FV-11 | Who chooses the product for a view when several are ON | Code (cost and risk rule); the brains state the view and may prefer a product; options only as closed structure kinds; code chooses strike and expiry |
| Q-FV-12 | Spot pairs quoted in a coin (ETHBTC) or in EUR/TRY | Not traded; stable-quoted pairs only (USDT, USDC; USD on Kraken) |
| Q-FV-13 | Record option chains, spot books and borrow rates (about 250 MB a day on the router) even while OFF | Yes, BTC and ETH chains and the watch set, in a separate recorder process, starting as soon as the current recorder work on the router (another session's, latency still RED) is closed; no age prune, the 10 % free reserve rule of your recording decision |
| Q-FV-14 | Your own coins in a spot or unified wallet | Never sold or pledged; not counted in the bot's equity or exposure; shown separately |
| Q-FV-15 | Manual trading of a product | Only when that product is ON and READY (the same switch) |
| Q-FV-16 | Venue execution services (Binance algo TWAP/VP, Bybit strategy orders, OKX twap/iceberg/chase) | Not used; the program's own TWAP (P5 E14) only |
| Q-FV-17 | Products your account cannot reach today (market makers only, whitelist, 100,000 USD) | Catalogued and shown disabled with the reason; built when the venue opens them to you |
| Q-FV-18 | Web3 and DeFi products (Binance Prediction and Alpha, Bybit Alpha, OKX on-chain) | Not built (your no-DeFi rule; Bybit also requires a human confirmation per trade) |
| Q-FV-19 | Portfolio-margin and unified-margin account modes on any venue | Refused on every account that holds futures; the only portfolio-margined account is a Kraken options-only subaccount (Q-FV-31) |
| Q-FV-20 | Put FV0 (closes a scanner gap that also matters for futures) and FV1 (the switch seam) after the Phase 4 verifier and before Phase 5 starts, about 2 small task slots plus small additions inside existing safe-box tasks | Yes. Alternative: none before GO LIVE, with seam rework in the safe box and Phase 5 later |
| Q-FV-21 | Options settled in a coin (OKX BTC-USD options) | Built, refused (options.coin_settled_allowed false) until the coin-pool question Q24 is answered |
| Q-FV-22 | Spot entries without a stop | Refused; the stop is sized at least 2 % away |
| Q-FV-23 | Dated futures at expiry | May be held to cash settlement (as P5 U8); no automatic roll |
| Q-FV-24 | Binance US Stocks (no exchange stop exists) | Built, OFF, and not tradable until you also set stocks.allow_without_exchange_stop; the disclaimer is your act |
| Q-FV-25 | OKX event contracts (yes/no, fully paid) | Built, OFF; at most 2 % of equity; no "hit" or disputed markets |
| Q-FV-26 | Exchange spread products (Bybit spreads, OKX Nitro spreads) | Built, OFF; usable only when every leg's product is ON; counted as two legs |
| Q-FV-27 | The safety numbers of section 7.9 | Take them; each is yours to change on the safe-box page |
| Q-FV-28 | Convert | Built, OFF; stable-to-stable only (for example USDT to USDC), at most 25 % of equity a day; only your manual act or a request with a brain decision behind it (no automatic rule without the brains); counted against the stablecoin depeg guard; never leaves a wallet below the margin it backs |
| Q-FV-29 | Timing. Your rule of 2026-10-16 says every capability known today is built before GO LIVE, and GO LIVE opens when the program is complete | (A) Keep your rule: build every product (all still OFF except futures) before GO LIVE; GO LIVE waits for the build, hardening and verification, not for drills of products you leave OFF nor for options history; ESTIMATE +1 to 3 weeks depending on usage limits (not a promise). (B) instead: launch futures first, build the rest after (recorded as your change to the 2026-10-16 rule). Recommended default: A |
| Q-FV-30 | Bybit's tokenized-gold perpetuals XAUTUSDT and PAXGUSDT (Bybit lists them without a type, so today's code counts them as crypto) | Count them as TradFi (gold), switch OFF, like your "crypto only" rule; the same for XAUT/PAXG spot and options. This also corrects today's futures code (hand-off H-FV8) |
| Q-FV-31 | Kraken options turn on portfolio margin and share one wallet with futures | Kraken options only in a separate Kraken derivatives subaccount you request from Kraken support and fund; never enable options on your main Kraken futures account |
| Q-FV-32 | Your own money in a shared wallet (Bybit unified wallet, OKX trading account, Binance spot wallet, Kraken spot wallet) | You set on the safe-box page how much of each asset belongs to the bot; your coins count as yours (never sold, pledged or used as margin); coin-margined contracts on Bybit and OKX run only when that coin's wallet holds nothing of yours. The futures wallets already planned stay as they are |
| Q-FV-33 | Binance isolated margin needs the key permission "Enable Margin Loan, Repay & Transfer"; whether it also allows transfers is not confirmed | Binance margin stays NOT_READY until the official page or a signed read confirms it allows no transfer; alternative: you accept it now as your decision (the safe box refuses every transfer path by name either way) |

=====================================================================================================
## 15. THE USER'S OWN ACTS (key permissions per venue and product, account modes to enable)
=====================================================================================================

Nothing here is needed for futures beyond what the MV, KR and SI plans already ask. Each line applies only when he switches that
product ON; the safe-box page shows the same text in Arabic in the switch cell.

| Venue | Product he switches ON | Key permission to ADD (never withdrawals or transfers) | Account act on the website or app | Funding |
|---|---|---|---|---|
| Binance | futures (default) | Reading + Futures on the new router key (Ed25519, IP-bound) | futures account (exists) | USD-M wallet (and COIN-M in coin) |
| Binance | Spot | Enable Spot & Margin Trading | keep "pay fees with BNB" OFF (or designate a bot BNB pool) | Spot wallet; enter the bot's amount on the safe-box page |
| Binance | Isolated margin | Enable Spot & Margin Trading + Enable Margin Loan, Repay & Transfer (only for margin; the program never transfers; NOT_READY until U-FV-5 or Q-FV-33) | margin quiz and terms; enable each isolated pair; keep "pay margin interest with BNB" OFF | transfer into each isolated pair account |
| Binance | Options | Enable European Options | open the Options account; TradFi options agreement if XAU/XAG | Options wallet |
| Binance | Stocks | Enable Spot & Margin Trading (UNVERIFIED which flag) | accept the Stocks disclaimer; then set stocks.allow_without_exchange_stop if you accept no exchange stop | Funding wallet |
| Binance | Convert | Spot or Futures trading (UNVERIFIED flag) | — | — |
| Binance | never | Withdrawals, Internal Transfer, Permits Universal Transfer, Portfolio Margin | — | — |
| Bybit | futures (default) | ContractTrade {Order, Position} on MAIN (RSA key from the router) | UTA 2.0; the program sets isolated once while flat (MV22) | UNIFIED wallet |
| Bybit | USDC perps | Options group "OptionsTrade" (the doc calls it the USDC contract group; UNVERIFIED) | — | USDC in UNIFIED |
| Bybit | Inverse | — (ContractTrade) | keep none of your own coin of that kind in UNIFIED (or the product stays NOT_READY) | the coin in UNIFIED, designated as the bot's collateral on the safe-box page |
| Bybit | TradFi perps | — (ContractTrade) | sign the TradFi/commodity agreement on the website | UNIFIED |
| Bybit | Spot | Spot {SpotTrade} on MAIN (the safe box refuses the loan paths that flag also opens) | — | UNIFIED |
| Bybit | Options (spot margin stays refused) | a SUB key with the least privilege: the Options group only (ContractTrade only if the first SUB read proves USDT options need it, U-FV-9); no Spot, Wallet, Exchange, Earn or BlockTrade group; connected through the check-before-save wizard (FV31) | answer Q-FV-8 yes; create a sub-account; set it to cross (REGULAR_MARGIN) | transfer USDT into the sub-account (premium + fees must fit its free balance; any debt there stops new entries) |
| Bybit | Convert | Exchange group | — | — |
| Bybit | never | Wallet group (AccountTransfer, SubMemberTransfer, Withdraw), Earn, BlockTrade | — | — |
| OKX | futures (default) | a NEW key with Read + Trade only; untick Transfer, Loan, Earn, Withdraw (H-FV4) | Futures mode (acctLv 2) on web/app; deposits routed to the Trading account | Trading account |
| OKX | Spot, isolated margin, events, spreads | — (Trade) | margin needs the Futures-mode quiz (done when Futures mode was set; UNVERIFIED); keep the isolated-margin transfer setting at "automatic" (not auto_transfers_ccy) | Trading account; enter the bot's amount on the safe-box page; coin-margined contracts need that coin's balance to be the bot's only |
| OKX | Options | — (Trade) | activate options in the app (opAuth) | Trading account |
| OKX | USD-margined dated, X-Perps | — (Trade) | set the settle currency (recommended USDC) in the app | USDC in the Trading account |
| OKX | never | Withdraw, Transfer, Loan, Earn | multi-currency or portfolio margin modes | — |
| Kraken | futures (default) | derivatives key: General Full Access, Withdrawal No Access, IP = relay IP | — | flex wallet |
| Kraken | FF_ dated | — (same key) | — | flex wallet |
| Kraken | Spot, xStocks | a SPOT key on Kraken Pro: query-funds, query-open-trades, query-closed-trades, modify-trades, close-trades, query-ledger, create-ws-token; withdraw, deposit, earn, export OFF; IP restricted | — | Main (spot) wallet |
| Kraken | Options | a derivatives key of the SUB subaccount (General Full Access, Withdrawal No Access, IP bound), through FV31 | request a separate derivatives subaccount from Kraken support; options eligibility (professional status) and enablement ON THAT SUBACCOUNT ONLY; never enable options on the main futures account (Q-FV-31, H-FV9) | fund the subaccount yourself |
| Kraken | never | Withdrawal API access; withdraw-funds, add/update withdraw address; Unified Wallet; options or portfolio margin on the main futures account | — | — |

=====================================================================================================
## 16. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
=====================================================================================================

| # | Item | Settled by |
|---|---|---|
| U-FV-1 | Binance options settlement-price method and exercise fee (U-BN-1) | the contract-spec page read in a browser before FV18; the exercise fee from /eapi/v1/bill on D-OPT1 |
| U-FV-2 | Binance options writing eligibility today and the short-option margin formula (U-BN-2) | his account's signed read; structures with short legs stay NOT_READY on Binance until then |
| U-FV-3 | A dedicated Binance options demo host (U-BN-3) | not needed (drills on the real account at minimum size, MV Q21) |
| U-FV-4 | Which Binance flag covers Convert, Stocks and Algo (U-BN-4) | the first signed read with the flag off names it (FV5) |
| U-FV-5 | Whether enableMargin alone permits margin transfers; scope of enableInternalTransfer (U-BN-5) | the official permission page read in a browser or a signed read; until then the conservative branch: Binance MARGIN stays NOT_READY (unless he records Q-FV-33's alternative), enableInternalTransfer and permitsUniversalTransfer stay FAIL, and every margin-transfer path is refused by name |
| U-FV-6 | Cross Margin Pro thresholds (U-BN-6) | not needed while cross is refused |
| U-FV-7 | Binance pre-IPO perp rules (U-BN-7) | P4 owner, as today |
| U-FV-8 | Binance spot STOP_LOSS trigger kind and spot minimum notional per pair | FV13 exchangeInfo filters; D-SPOT3 |
| U-FV-9 | Bybit key group for USDT options, spot margin, spread, strategy (BY §13.1-2) | FV14 signed read; the 10005 answer names the missing group |
| U-FV-10 | Bybit USDC options and USDC futures discontinued or absent (BY §13.3) | FV7 instruments read at build time |
| U-FV-11 | Bybit USDT expiry settlement fee 0.05 % versus none (BY §13.5) | deliveryFeeRate field; D-FUT delivery record |
| U-FV-12 | Bybit hedge mode for inverse (BY §13.6) | not needed (one-way only) |
| U-FV-13 | Bybit margin modes that allow spread orders (BY §13.8) | FV19 test on MAIN (IM); refuse if rejected |
| U-FV-14 | Bybit spot TP/SL trigger kind | D-SPOT3 |
| U-FV-15 | OKX Transfer/Loan/Earn tokens in account/config perm (U-OKX-1) | the connect read of a key created with known ticks |
| U-FV-16 | OKX auto-borrow in Futures mode needs the Loan permission (U-OKX-2) | D-MRG on OKX (Loan stays OFF; if refused, OKX margin stays NOT_READY) |
| U-FV-17 | OKX isolated FUTURES/SWAP/OPTION in Futures mode (U-OKX-3, MV U-1) | the MV OKX drill (futures) and D-OPT1 (options) |
| U-FV-18 | OKX option activation needs a quiz (U-OKX-4) | his app act; readiness reads opAuth |
| U-FV-19 | OKX expiry settlement window 30 min versus 1 h (U-OKX-8) | settlement-history values in FV22 |
| U-FV-20 | OKX X-Perp settlement currency (U-OKX-11) | contract spec; until then the USDⓈ pool rule |
| U-FV-21 | OKX SPOT conditional stop with an index trigger | D-SPOT3 |
| U-FV-22 | Kraken options: order book or RFQ only; his eligibility on a derivatives subaccount (FV-KR-U1..U3). The wallet question is settled by design: options only on the Kraken SUB slot (C-FV19) | the trading/instruments read (restricted flag) with the SUB key |
| U-FV-23 | Kraken options fee cap basis; max position (FV-KR-U6) | first RFQ fill; support |
| U-FV-24 | Kraken spot WS margin leverage 5 versus REST 10 (FV-KR-U8) | REST only; margin stays refused (cross-scope) |
| U-FV-25 | Kraken spot cl_ord_id accepts the 32-character id (FV-KR-U10) | AddOrder validate=true in D-SPOT |
| U-FV-26 | Kraken current spot fee tiers (FV-KR-U14) | TradeVolume with his spot key; spot.fee_ceiling.KRAKEN until then 0.0080 |
| U-FV-27 | Greek units per venue (OKX PA/BS; Binance, Bybit, Kraken per-unit conventions) | FV12 fixtures and a numerical cross-check between snapshots |
| U-FV-28 | That every leg of one expiry settles at ONE venue price on all four venues | D-OPT2 from the delivery records; until then structures close at T − 7,200 s |
| U-FV-29 | Public option-history archives on any venue | FV26 survey; until then recorded history only |
| U-FV-30 | CLOSED for USD-M fstream by the repository (K-FV17); only a dstream (COIN-M) route check remains open if its owner says so | stream_seam.py:205; test_stream_policy.py; keys.py:1007 |
| U-FV-31 | Binance spot "Pre-Market" pairs through the API (U-BN-8); leveraged tokens (U-BN-9, BY §13.4) | not built; recorded |
| U-FV-32 | Binance "pay fees / margin interest with BNB" toggles (SAPI bnbBurn: spotBNBBurn, interestBNBBurn): a reviewer-sourced fact, not in the research report | the official SAPI page and sbox's signed read before Binance SPOT or MARGIN can be READY; until read, both products NOT_READY on that item |
| U-FV-33 | A Kraken read that shows whether an account is unified or portfolio-margined (U-KR-27 unified_balances flag; account margin fields) | FV16 / FV31 signed reads; until then his confirmation on the safe-box page plus an alarm on any margin field outside the isolated model (H-FV9) |
| U-FV-34 | OKX isolated-margin liquidation fee basis (liability or position value) and the position-tier mmr% | the OKX help page and the signed interest-limits / tier read in FV15; until then ML*_OKX uses the larger reading (7.2) |
| U-FV-35 | Kraken spot WebSocket token lifetime (GetWebSocketsToken) and Binance listen-token renewal details | FV16 / FV13 fixtures and the first signed session; renew well inside the shortest documented lifetime |

========================================================================
END OF PLAN. Program FV; tasks FV0..FV32 (FV22, FV29, FV30 in product-group parts); lead actions LA-FV1..LA-FV4 and RC-FV1;
hand-offs H-FV1..H-FV9 (H-FV2 closed); adversaries HX-FV1..HX-FV7; verifiers FV-V-BN, FV-V-BY, FV-V-OK, FV-V-KR (one row per product
group); questions Q-FV-1..Q-FV-33. Written 2026-10-23, revised the same day after hardening round 1; nothing here is accepted until
the user's defaults are recorded in readme-answers (LA-FV2).


=====================================================================================================
## FV DESIGN HARDENING LOG (round 1, 2026-10-23)
=====================================================================================================

Three independent reviewers: SAFETY (S1-S15), FACTS (F1-F6), CONSISTENCY (C1-C20). Every finding was checked against this plan,
the research reports in .cache/fv-design/research/, the sibling plans (SI, MV, KR, P4, ROADMAP), docs/spec and the repository
before a verdict. 41 findings: 41 APPLIED, 0 REJECTED (two pairs were duplicates and were applied once: S2 = F1; S7 and the drill
half of C16). Regional availability was not researched (the user's instruction).

| # | Severity | Finding (short) | Verdict | Verification and where it was applied |
|---|---|---|---|---|
| S1 | blocker | SAFE BOX classes as RISK_REDUCING only reduceOnly/closePosition-flagged orders; spot, margin, REPAY and option exits trapped under OFF/HALT/STOP and for SYSTEM | APPLIED | SI:601, :606-607 and okx.md:128-129, binance.md:145 confirm. K-FV20, C-FV20, 7.2 lifecycle, 7.8 "Effect per product" (counts from sbox only; spot SELL ≤ lots − lock; AUTO_REPAY ≤ held base or debt; REPAY ≤ debt; option close except a protecting leg), SI AMENDMENT FV, FV11 tests and mutations M11-7, M11-8 |
| S2 | major | Kraken options in the MAIN futures wallet; portfolio margin and one wallet with futures | APPLIED | kraken.md:186-189, :396, :114-115, :398-401 confirm. K-FV21, C-FV19 (Kraken SUB derivatives subaccount only), 5.5, 5.6, 5.7, FV-L6, 7.5 (a)(k), FV16, FV21, FV31, section 15, U-FV-22, H-FV9, Q-FV-31, M11-13, M21-4 |
| S3 | major | Bybit SUB key with ContractTrade/Spot groups allows cross futures and loans; no slot rule; auto-liability in cross | APPLIED | bybit.md:504, :507, :69, :590 confirm. C-FV3 (options-only SUB, least privilege, per-slot allow-list GUARD.SLOT_SCOPE, free-balance rule, liability > 0 stops entries), 5.3, 5.7, 7.5 (a), 7.8 G1, 7.9, FV14, FV19, FV31, section 15, M11-11, M11-12, M19-4, M19-5 |
| S4 | major | "ON for every futures family" contradicts TradFi/pre-market OFF rows; one XPERP switch enables stock/commodity X-Perps | APPLIED | okx.md:69, :176 confirm. 2.4, 5.1 (explicit DEFAULT_SWITCH table), 5.4 (XPERP = instCategory 1 only; TradFi X-Perps → TRADIFI_PERPETUAL; pre-market → PREMARKET_PERPETUAL), FV-L1, 7.3 fail-closed expiry rule, 7.7, 7.9, FV1 (M1-6), FV6 (M6-6, M6-7) |
| S5 | major | sbox does not work out the request's family itself; shared write paths | APPLIED | bybit.md:233, :254, okx.md:272, kraken.md:136, :152 and SI:598 confirm. FV-L2, 7.8 G3, SI AMENDMENT FV (own catalogue, own parity copy of the rules, AR-SB-01 kept; unknown symbol refused; mismatch = ENVELOPE_MISMATCH), FV4 (M4-10), FV8, FV11 (M11-10) |
| S6 | major | READY items BUILT, DRILL, ACCOUNT_MODE computed by core | APPLIED | PLAN FV4 text confirmed; SI independence rule. C-FV23, 5.1 (every item by sbox; BUILT = own allow-list rows `licensed: true` flipped only in a safe-box release he approves after the verifier row), FV-L3, SI AMENDMENT FV, FV4 (M4-6), FV29 |
| S7 | major | No defined drill path past PRODUCT_NOT_READY | APPLIED | PLAN :267, :408-409, :1574 and SI DRILL authority confirm. 5.1 drill admission (DRILL sole missing item, switch ON, DRILL authority on that segment, venue minimum, one lifecycle, fee cap), FV-L3, 7.8 G3, FV4 (M4-7, M4-8), FV29 (M29-3, M29-4) |
| S8 | major | His coins in unified wallets become inverse margin; E_v and P4 count every coin pool; foreign stables unruled | APPLIED | bybit.md:67, :303-305, okx.md:226, risk_book.py:36-44 confirm. FV-L12 (bot_capital designation, inverse NOT_READY while foreign or lot coin, OKX mgnIsoMode automatic), C-FV10, 5.3, 5.4, 7.0, 7.1, 7.4, 7.9, P4 AMENDMENT FV (collateral rule narrowed, COIN-M goldens unchanged), FV8, FV9 (M9-1, M9-7), Q-FV-32 |
| S9 | major | Uncovered spot and stocks counted at a stress figure in A_v, not a true upper bound | APPLIED | SI:594 and G-P7 (SI:1731) confirm. 7.6 STOCK, 7.8 G9 (full notional q × P; s_dn only for sizing), 7.10, SI AMENDMENT FV (G-P7/G-P8 extended), FV11 (M11-9), FV28 |
| S10 | minor | enableMargin treated as not-a-transfer although UNVERIFIED (permissive branch) | APPLIED | binance.md:166-169, :443-444 confirm. 5.2, 7.8 G2, FV5 (conservative branch, M5-6), U-FV-5, section 15, Q-FV-33 (his alternative) |
| S11 | minor | Convert as a brain-free cash rule (third exception to :151); convert at 0 risk; can drain a margin pool | APPLIED | readme :151 confirms two exceptions only. 2.3, 7.6 (manual act or brain authority; depeg W_conv; pool-margin refusal), 7.7, 7.9, FV28 (M28-3, M28-4), Q-FV-28 |
| S12 | minor | G2 "present and OFF = WARN" removes the permission-drift tripwire | APPLIED | SI:2831 confirms. C-FV2 (acknowledged set; newly seen permission refuses that venue until acknowledged), 7.8 G2, 7.9 product.permission_ack, FV4, FV5 (M5-5), Q-FV-10 |
| S13 | minor | No fail-closed rule for a missing or re-initialised switch record | APPLIED | SI:2019 (venue_switch first value STOPPED) confirms the contrast. FV-L1 (first values once, journaled; lost record = every product OFF until he re-confirms), 7.9, SI AMENDMENT FV, FV4 (M4-9), FV30 |
| S14 | minor | Debt cap ignores borrows of resting margin entries | APPLIED | binance.md:503 and bybit.md:590 confirm. 7.2 book caps (pending term in core and sbox), FV2 (M2-7), FV9 (M9-6), FV11 accounting, HX-FV3 |
| S15 | minor | Binance BNB fee and margin-interest deduction spends his BNB | APPLIED | Not in binance.md; the reviewer's fact is plausible and taken on the conservative branch with a VERIFY row. 7.1 (both toggles read OFF or a designated BNB pool), section 15, FV22, U-FV-32 |
| F1 | major | Kraken options in MAIN (official page: automatic portfolio margin, one wallet, cross across the lot) | APPLIED | Same as S2, applied once (C-FV19 and the rows listed under S2) |
| F2 | major | OKX ML* = 1.00 uses the wrong ratio; liquidation is at equity = mmr + fee, not zero | APPLIED | okx.md:228-231 gives only 300 %/100 %, so the plan's citation did not support the mapping; the formula difference is real. 7.2 (ML*_OKX = 1 + mmr_tier + λ_eff, larger fee reading until verified, OKX's own ratio as oracle), FV2 (M2-6), FV9, FV15 (tier read), U-FV-34, HX-FV3 |
| F3 | major | Bybit XAUTUSDT/PAXGUSDT have an empty symbolType and are classified crypto today | APPLIED | coin_map.py:302-317 (_BYBIT_CRYPTO_SYMBOL_TYPES = {"", "innovation"}) and bybit.md:229-230 confirm. K-FV18, C-FV22, 2.4, 5.3 (perps, spot, options rows made consistent: TradFi / SPOT_TOKENIZED / OPTION_TRADFI), FV6 (M6-8), H-FV8 (futures-path hand-off with test), Q-FV-30 |
| F4 | major | No owner for the private user-data streams of the new products; their hosts missing from egress; port 9443 | APPLIED | binance.md:118-119, :149-150, :274-275, :362, kraken.md:41 and egress.toml:3-4 confirm. K-FV22, 8.1 (443; private-stream row; owner rule: sbox signs and holds; renewal; REST resync), FV11, FV13, FV14, FV16 (only owner of the Kraken rows), FV17, FV22, U-FV-35 |
| F5 | minor | H-FV2 already answered by the repository | APPLIED | stream_seam.py:205, keys.py:1007, docs/research/binance.md:72 confirm. K-FV17, 5.2, 9.1 H-FV2 closed (dstream check only), U-FV-30 closed |
| F6 | minor | Evidence tags: OKX SWAP 505 is a 2026-10-15 capture; Kraken 500 cap already in force; FV5 stated enableMargin as fact | APPLIED | okx.md:62 and kraken.md:121-125 confirm. K-FV11, K-FV16, 9.1 H-FV3, FV5 (design rule pending U-FV-5) |
| C1 | blocker | New futures kinds READY (and tradable) before their drill, hardening and verifier | APPLIED | PLAN FV1 :1186 and slot table confirmed. 2.4, 5.1 (readiness per (venue, family, segment); BYBIT_LINEAR_USDC not READY through CRYPTO_PERPETUAL), FV-L3, FV1 (LICENSED_AT_SEAM; M1-7), FV4 before FV8, FV8 (`licensed: false`, M8-5) |
| C2 | major | 29 of 31 tasks moved after GO LIVE against readme :163 and :157 without naming them | APPLIED | readme :157 and :163 read; the 2026-10-23 decision is silent on timing. 2.2 rows, C-FV21, FV-L15, 6.3, 10.1, 10.2 (A/B column), section 12, section 13 cost rows, Q-FV-29 (default A keeps his rule; B is his choice), Arabic summary item 2 |
| C3 | major | FV29 monolithic, so the product-by-product go-live order cannot happen | APPLIED | Slot table confirmed. FV29 and FV30 split per group (-FUT, -SPOT, -MRG, -OPT, -OTH); FV22 per-group parts; futures-kind recon and a futures-only product choice moved into FV8; FV27 not needed by FUT; 10.1, 10.2, 10.3, section 12 |
| C4 | major | FV1 works around KR0 instead of depending on it; KR0 overdue | APPLIED | venues.py:86-95, KR:905, :932 confirm. K-FV1, KR AMENDMENT FV, FV0 (no `kraken` branch), FV1 (KR0 and KR1 hard predecessors), 10.2 |
| C5 | major | Appending families changes LIMIT_FAMILIES, every limit-set hash and paper configs; contradicts "goldens byte-identical" | APPLIED | risk_limits.py:97, :301, keys.py:435, :1320, paper_config.py:876-880 confirm. K-FV19, 7.7 note, P4 AMENDMENT FV, FV1 (explicit five-family tuple first; no 7.7 rows; M1-8), FV6, FV9, FV10 widen with declared re-pins |
| C6 | major | MV2 key-verdict loosening not deferred to FV5 while sbox G2 changes only at FV5 | APPLIED | MV:965 and SI:2831 confirm. C-FV2 (both sides together), MV AMENDMENT FV (H-FV4 now; per-product verdict from FV5 only), FV5 |
| C7 | major | No owner for the second credential per venue (Bybit SUB, Kraken SPOT_API) and its effect on lva_ voiding | APPLIED | SI:2838, readme :162, P5 :2238 confirm. New task FV31 (intake, vault, check before save, renewal, identity baseline, per-slot events), C-FV10, SI AMENDMENT FV, MV and KR amendments, 10.2 |
| C8 | major | MV Q7 "never cross margin" overridden without naming it; FV-L8 vs FV-L6 contradiction | APPLIED | MV:2022 and readme :158 confirm. 2.2 row, C-FV3 (stated exception valid only with his Q-FV-8 yes), FV-L8 (MARGIN_MODE binds futures on every slot and every MAIN), 6.3, SI AMENDMENT FV scoped G4/G15, Q-FV-8 |
| C9 | major | ~30 class-H numbers must enter CeilingView and the consent hash without breaking LIVE consent; two locations for switch states | APPLIED | SI:2837-2838 and guard_wire.py:404-433 confirm. FV-L1 (one location: CeilingView), 7.9 (all keys and defaults bound in the pre-GO-LIVE seam; later keys only by a safe-box release he approves, which rebinds consent), FV1 wire changes, SI AMENDMENT FV |
| C10 | major | Switching a product ON does nothing while allowed_families excludes it | APPLIED | PLAN :186, :1177 confirmed. C-FV6 (one Save writes both from FV4; ALLOWED_FAMILY readiness item), 5.1, 8.6, FV1 ReadinessItem, FV4 |
| C11 | major | StructureCoordinator and other reserved classes orphaned; MV15/MV23 not amended for spot/option legs | APPLIED | grep of the plan and ICM confirmed. New task FV32 (option legging coordinator and non-futures TWO_LEG legs), FV0 owner list per reserved class, MV AMENDMENT FV (MV15, MV23, KR13), 7.5 (c), 7.6, 8.3 |
| C12 | major | RC-FV1 scheduled on a claimed, RED recorder; wrong path; 90-day prune against readme :169 | APPLIED | HANDOFF work board row "RC-KR2 review ..." (LIVE still RED, Canonical frozen), KR:986, readme :169 confirm. 8.2 (after the claim closes or by its claimant; separate process; .cache/recorder/; no age prune), 9.3 LA-FV4, 7.10, 13, Q-FV-13 |
| C13 | major | Waves rely on worktree lanes and MERGE steps the user's later rules forbid | APPLIED | readme 2026-10-19 and 2026-10-21 confirm. 6.3, FV-L15, 10.1 (same checkout, disjoint new files, one coordinator, no MERGE, gates queue behind R11), 10.2 lanes, FV2, FV3, FV7 |
| C14 | minor | FV0 "right after R11" collides with MV14/KR12; FV1 inside P4 chunk B; H-FV1 owner unnamed | APPLIED | MV:672, KR:917 confirm. 6.3, 10.1, 10.2, FV0 and FV1 slots (after P4-V, before P5-E0/E1), P4 AMENDMENT FV, H-FV1 named to P4-H2, SI6, P5-E13 |
| C15 | minor | Switch record, G3 and matrix assigned twice (SI7/SI8 vs FV4); SI7 under an active claim | APPLIED | HANDOFF SAFE BOX claim row and SI:2008 confirm. SI AMENDMENT FV split (SI7 record, first values, fail-closed, hash; SI8 read-only matrix; FV4 writer, readiness, drill admission, e-mails), C-FV6 (until FV4 only allowed_families excludes), FV1 and FV4 slots |
| C16 | minor | Readiness circular: no hardening/verifier item; no drill exception | APPLIED | Drill half = S7 (applied once). Hardening and verifier folded into BUILT through the `licensed` flag (5.1, C-FV23, section 12) |
| C17 | minor | Superseded-rules table misses RULES-PRECEDENCE :55, :59, readme :163 item 3, :173, :174, Q-KR1 FF_, and :151 | APPLIED | Each line read. 2.2 new rows; :151 kept (no third exception, 2.3 and 7.6); KR AMENDMENT FV (Q-KR1 FF_) |
| C18 | minor | FV5 targets router key checkers that SI9 retires | APPLIED | KR:969, :2663 confirm. FV5 (targets the sbox key.check and the MV22/KR19 texts; no router deploy unless a checker still exists), 10.2 FV5 lane |
| C19 | minor | Duplicate ownership: MarginModel rows (FV2/FV9), Kraken egress (FV11/FV16), charter (BR-B8 vs FV24) | APPLIED | Confirmed in the plan text. FV2 (kernels only), FV9 (MarginModel rows), FV11 (Binance egress) and FV16 (Kraken egress, only owner), 8.4 and Brain AMENDMENT FV and FV24 (charter with DecisionV2) |
| C20 | minor | "About 2 slots on the futures path" undercounts the pre-GO-LIVE cost | APPLIED | Confirmed (SI7/SI8/MV2/FN4 additions and hand-offs). Section 13 rows for B (about 3-4 slots, FV16 signer part after GO LIVE) and A (about 40-55 h, +1 to 3 weeks ESTIMATE); Q-FV-20 wording |

Rejected: none. No finding was wrong on verification; where a reviewer offered alternatives, the choice taken is named in the row.

Effect on futures GO LIVE: H-FV8 (gold RWA classification on the crypto path) and H-FV9 (Kraken MAIN never portfolio-margined) are
new futures-path hand-offs; H-FV1 now has named owners; MV2's per-product loosening is deferred to FV5; FV0/FV1 move to after P4-V.
Whether every other product is built before GO LIVE is his answer to Q-FV-29 (default A, his rule :163).

=====================================================================================================
FV PLAN CORRECTION 2026-10-23 (found by FV3, wf_9acb8185-468; binds 7.5(c), FV10 and FV32)
=====================================================================================================
7.5(c) and FV32 read instead: "During legging the reserve is the largest reserve of any legging
state (each short leg filled at most as much as its protector), which is the maximum over the
corners." The earlier max(W_struct, long premiums + fees) under-reserves an IRON_CONDOR. Golden:
+P90 x1, -P100 x2, -C110 x2, +C120 x1 has W_struct 8, but the state "both long legs and the short
put filled, short call open" loses 10. An unwind (short legs closed first) passes through the same
partial states, so FV32 holds the partial reserve from the first close order onward.
Open question for 7.5(l) (default: keep, documented as ESTIMATE): fee reserves scale with the index;
they are priced at the evaluation index, not at a stressed index.
FV10/FV12: delta_equivalent and net_vega stay in the settlement asset (FV10 converts with its
netting rule); greeks_refusals (staleness) is called before the kernels. Scope rules: SCOPE-STREAM
will fire on FV13-FV16 option read adapters that parse a literal 'PUT'; FV13-FV16 add a grant.
FV2 hand-off to FV9/FV11: kernel inputs must fit the Decimal range (40 digits, exponent +-30); a
computed stressed rate outside it fails closed CALC_FAILURE; FV9 rounds such a rate UP to a grid.

=====================================================================================================
## VERIFICATION 2026-10-23 (lane D)
=====================================================================================================
Every UNVERIFIED fact of this plan was checked on 2026-10-23 against official sources only (exchange API docs, help centers,
announcements, product pages) and keyless LIVE reads of the exchanges' own public APIs. No login, key, router or account
action. One file per fact (question, answer, URL, quote, date): .claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/fv/ (INDEX.md).
The original lines above are not rewritten; this section settles them. Totals: CONTRADICTED 5, NOT WEB-VERIFIABLE 9, STILL UNVERIFIED 10, VERIFIED 28 (52 facts).

| Fact | Verdict | Settles plan line(s) | Finding | Source (accessed 2026-10-23) |
|---|---|---|---|---|
| U-FV-01a | STILL UNVERIFIED | 2222 (U-FV-1), 814 | Spec page not readable (client-rendered); method not confirmed on the page. | https://www.binance.com/en/support/faq/binance-options-contract-specifications-cdee5d43b70d4d2386980d41786a8533 |
| U-FV-01b | VERIFIED | 2222 (U-FV-1), 901-903 | Trading 0.024 % capped 10 % of option value; exercise 0.015 % capped 10 %. | https://www.binance.com/en/support/faq/binance-options-trading-fees-5326e5de61c34fed98abe28d2f175a23 |
| U-FV-02a | VERIFIED | 292-294 (C-FV17), 2223 (U-FV-2) | Writing by application: VIP 1 or 100,000 USDT (2023-09-27, newest rule found); short selling only for certain assets. | https://www.binance.com/en/support/announcement/binance-options-expands-options-writing-access-eligibility-23b9d38c76804aa7bf3786e0188c5c44 |
| U-FV-02b | NOT WEB-VERIFIABLE (needs his signed Binance options account read showing writing access, and the Clearing Procedures margin text) | 294, 2223 (U-FV-2) | His access and the short-margin formula are account/Clearing-Procedures facts. | https://www.binance.com/en/support/faq/frequently-asked-questions-on-binance-options-rfq-6d3a80c6574f482eb45457eac64bbff6 |
| U-FV-03 | VERIFIED | 2224 (U-FV-3) | Options testnet REST base is demo-fapi.binance.com (documented on the options page). | https://developers.binance.com/docs/derivatives/options-trading/general-info |
| U-FV-04a | VERIFIED | 2225 (U-FV-4) | Spot algo needs the Spot Trading permission; futures algo needs Futures (or PM) Trading permission. | https://developers.binance.com/docs/algo/spot-algo/Time-Weighted-Average-Price-New-Order |
| U-FV-04b | NOT WEB-VERIFIABLE (needs the first signed read with the flag off, FV5) | 2194-2195, 2225 (U-FV-4) | Stocks: 'Enable Trading' only; Convert: TRADE, flag not named. | https://developers.binance.com/en/docs/products/stocks/quick-start |
| U-FV-05a | STILL UNVERIFIED | 1637, 2194, 2226 (U-FV-5) | Margin transfer endpoints removed 2024-03-31, replaced by universal transfer (own 'Permits Universal Transfer' option); no page says enableMargin alone transfers nothing. | https://developers.binance.com/docs/margin_trading/best-practice |
| U-FV-05b | VERIFIED | 1637-1641, 2226 (U-FV-5) | enableInternalTransfer = master <-> sub-account transfers. | https://developers.binance.com/docs/wallet/account/api-key-permission |
| U-FV-06 | STILL UNVERIFIED | 2227 (U-FV-6) | Current FAQ omits Pro (Pro accounts moved to Classic 2025-01-15); isolated thresholds 1.18/1.15/1.05, fee 2 % of debt repaid. | https://www.binance.com/en/support/faq/how-are-liquidations-triggered-on-binance-margin-c08f0ef718214f40b651a2018ce1f71b |
| U-FV-07 | STILL UNVERIFIED | 2228 (U-FV-7) | No official Pre-IPO perpetual rule page found. | https://www.binance.com/en/futures/trading-rules/perpetual |
| U-FV-08a | VERIFIED | 1000, 2229 (U-FV-8) | Spot stops trigger on trades (last traded price). | https://developers.binance.com/docs/binance-spot-api-docs/faqs/trailing-stop-faq |
| U-FV-08b | VERIFIED | 1073, 2229 (U-FV-8) | BTCUSDT NOTIONAL minNotional 5 USDT, also for market orders (LIVE). | https://api.binance.com/api/v3/exchangeInfo?symbol=BTCUSDT |
| U-FV-09 | NOT WEB-VERIFIABLE (needs the FV14 signed read; the 10005 answer names the group) | 2198-2201, 2230 (U-FV-9) | Options group = 'USDC Contract', supports options and USDC perps; no group named for spot margin, spread, strategy. | https://bybit-exchange.github.io/docs/v5/user/apikey-info |
| X-BY-USDCPERP | VERIFIED | 408, 2198 | USDC perps need OptionsTrade; that also opens options on the MAIN key (GUARD.SLOT_SCOPE must refuse option on MAIN). | https://bybit-exchange.github.io/docs/v5/user/apikey-info |
| U-FV-10 | VERIFIED | 410, 2231 (U-FV-10) | No new USDC options or expiry futures since 2025-02-26; LIVE 0 USDC dated futures, all options USDT. | https://announcements.bybit.com/article/upcoming-changes-to-settlement-currencies-for-bybit-s-options-and-linear-expiry-futures-contracts-blt7a38862820dfad8b/ |
| U-FV-11 | VERIFIED | 814, 2232 (U-FV-11) | LIVE deliveryFeeRate 0 on all USDT dated futures; 0.0005 on inverse. | https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000 |
| U-FV-12 | VERIFIED | 2233 (U-FV-12) | Inverse supports hedge mode since 2026-08-06 (plan stays one-way). | https://bybit-exchange.github.io/docs/changelog/v5 |
| U-FV-13 | CONTRADICTED | 420, 2234 (U-FV-13) | Spreads only in Cross or Portfolio margin; Isolated not supported, so not on MAIN (IM). | https://www.bybit.com/en/help-center/article/FAQ-Spread-Trading |
| U-FV-14 | VERIFIED | 1001, 2235 (U-FV-14) | Spot triggers on last traded price; triggerBy only for linear/inverse. | https://bybit-exchange.github.io/docs/v5/order/create-order |
| U-FV-15 | NOT WEB-VERIFIABLE (needs the account/config read of a key created with known ticks) | 2236 (U-FV-15) | Docs perm lists read_only/trade/withdraw only; old Trade keys got Transfer/Loan/Earn switched ON. | https://www.okx.com/docs-v5/en/ |
| U-FV-16 | NOT WEB-VERIFIABLE (needs the D-MRG order on OKX) | 790, 2237 (U-FV-16) | Not documented; drill settles. | https://www.okx.com/docs-v5/en/ |
| U-FV-17 | STILL UNVERIFIED | 895, 2238 (U-FV-17) | REST text: isolated only for spot margin; help page: futures and options cross and isolated supported, long options not cross. | https://www.okx.com/docs-v5/en/ |
| U-FV-18 | STILL UNVERIFIED | 2239 (U-FV-18) | Current page lists no quiz; old Academy page did. | https://www.okx.com/help/get-started-with-okx-options |
| U-FV-19 | VERIFIED | 813, 2240 (U-FV-19) | 30 minutes (200 ms samples) on the rules page; one stale 1-hour example remains. | https://www.okx.com/help/iv-introduction-to-delivery-exercise-rules-6-20-2022 |
| U-FV-20 | VERIFIED | 2241 (U-FV-20) | X-Perps are USD_UM: settle in USDⓈ = his settleCcy (USD, USDC or USDG); cash settled. | https://www.okx.com/docs-v5/en/ |
| U-FV-21 | NOT WEB-VERIFIABLE (needs the D-SPOT3 order) | 1002, 2242 (U-FV-21) | Docs list last/index/mark with no SPOT restriction; only an order shows it. | https://www.okx.com/docs-v5/en/ |
| X-OK-QUIZ | STILL UNVERIFIED | 2206 | Two help pages (both 2026-08-11) disagree. | https://www.okx.com/help/i-introduction-to-unified-account |
| X-OK-TOKSTK | CONTRADICTED | 440 | SPOT stocks = 176 instCategory-3 pairs + 17 blank-category X* tokens; delta-hedge list (95 tokens, 124 pairs) is a subset. | https://www.okx.com/api/v5/public/instruments?instType=SPOT |
| U-FV-22a | VERIFIED | 2243 (U-FV-22) | RFQ-only (phase 1); order book planned; blog: spot, futures and options in one unified wallet. | https://www.kraken.com/pro/options |
| U-FV-22b | NOT WEB-VERIFIABLE (needs the trading/instruments read with the SUB key) | 2243 (U-FV-22) | Account-specific (UK: professional only). | https://www.kraken.com/pro/options |
| U-FV-23a | STILL UNVERIFIED | 901, 2244 (U-FV-23) | Support spec: 12.5 % of premium; product page: 12.5 % of mark, fees at settlement. | https://support.kraken.com/cn/articles/options-contract-specifications |
| U-FV-23b | NOT WEB-VERIFIABLE (needs the SUB instruments read or Kraken support) | 2244 (U-FV-23) | Spec: 25 BTC / 100 ETH; API value differs (research). | https://support.kraken.com/cn/articles/options-contract-specifications |
| U-FV-24 | STILL UNVERIFIED | 2245 (U-FV-24) | Conflict confirmed: WS v2 max 5; AssetPairs XBTUSD up to 10. | https://docs.kraken.com/api/docs/websocket-v2/add_order |
| U-FV-25 | VERIFIED | 2246 (U-FV-25) | Short UUID = 32 hex characters without dashes is accepted. | https://docs.kraken.com/api/docs/rest-api/add-order |
| U-FV-26 | VERIFIED | 724, 1074-1076, 2247 (U-FV-26) | Tier 1 maker 0.40 % / taker 0.80 % (current fee page). | https://www.kraken.com/features/fee-schedule |
| X-KR-FUTSETTLE | CONTRADICTED | 815 | FF_ settlement is charged a taker fee (0.05 % Tier 1), not 0. | https://support.kraken.com/articles/360048917612-fee-schedule |
| X-OPT-SETTLEFEE | CONTRADICTED | 902-903 | Binance 0.015 % and OKX <= 0.02 % fit 0.0003; Kraken taker at settlement (0.05 %) does not. | https://www.okx.com/help/trading-fee-rules-faq |
| U-FV-27 | STILL UNVERIFIED | 834, 2248 (U-FV-27) | Only OKX states units (BS dollars, PA coins); Kraken greeks pre-prod only. | https://www.okx.com/docs-v5/en/ |
| U-FV-28a | VERIFIED | 2249 (U-FV-28) | Public records: one price per expiry on Bybit, OKX, Binance (LIVE). | https://api.bybit.com/v5/market/delivery-price?category=option&baseCoin=BTC&limit=200 |
| U-FV-28b | NOT WEB-VERIFIABLE (needs D-OPT2 delivery records on the Kraken SUB) | 2249 (U-FV-28) | No public Kraken option settlement record. | https://support.kraken.com/cn/articles/options-contract-specifications |
| U-FV-29 | CONTRADICTED | 1081-1082, 1142-1143, 2250 (U-FV-29) | OKX publishes option trades/candles/books (daily and monthly files); Binance EOHSummary to 2023-10-23; Bybit, Kraken none. | https://www.okx.com/docs-v5/en/ |
| U-FV-30 | VERIFIED | 2251 (U-FV-30), 171 (K-FV17) | dstream still documents /ws and /stream; no COIN-M routed-path or decommission entry. | https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-market-streams |
| U-FV-31a | VERIFIED | 2252 (U-FV-31) | API users may trade Pre-Market after the disclosure; master account only. | https://www.binance.com/en/support/faq/what-is-binance-pre-market-d4c5afbf4b804c63908a63d760be97f9 |
| U-FV-31b | VERIFIED | 425, 478, 2252 (U-FV-31) | Binance BLVT ended 2024-04-03; Bybit LT API ended 2025-07-04, LIVE 404. | https://www.binance.com/en/support/announcement/updates-on-binance-leveraged-tokens-blvt-services-b982e8502e0d4a42aec8191a878f7895 |
| U-FV-32 | VERIFIED | 688-692, 2194, 2253 (U-FV-32) | POST /sapi/v1/bnbBurn (spotBNBBurn, interestBNBBurn) and GET /sapi/v1/bnbBurn status exist. | https://developers.binance.com/docs/wallet/asset/Toggle-BNB-Burn-On-Spot-Trade-And-Margin-Interest |
| U-FV-33 | VERIFIED | 371-372, 1241-1243, 2254 (U-FV-33) | Signed futures WS balances feed: unified_balances flag and portfolio_margin_breakdown. | https://docs.kraken.com/exchange/api-reference/futures-websocket/balances |
| U-FV-34 | VERIFIED | 2255 (U-FV-34) | Fee on liability + interest x (1 + mmr) x taker x mark; tier mmr public (BTC-USDT tier 1 0.02). | https://www.okx.com/help/vii-introduction-to-the-isolated-mode-of-single-multi-currency-portfolio-margin |
| U-FV-35a | VERIFIED | 1111, 1852, 2256 (U-FV-35) | Use within 15 min; no expiry while the private subscription is held. | https://docs.kraken.com/api/docs/rest-api/get-websockets-token |
| U-FV-35b | VERIFIED | 1100, 1111, 2256 (U-FV-35) | Margin listenToken max 24 h (renew by new token); options listenKey 60 min keepalive. | https://developers.binance.com/docs/margin_trading/trade-data-stream/Listen-Token-Websocket-API |
| X-BN-BORROWKEYLESS | VERIFIED | 1100 | All borrow-rate/inventory endpoints are USER_DATA (signed); none keyless. | https://developers.binance.com/docs/margin_trading/borrow-and-repay/Get-a-future-hourly-interest-rate |
| X-KR-ROLLOVER | VERIFIED | 1100 | No pre-trade API field; OpenPositions terms/rollovertm after opening; fee page ranges. | https://docs.kraken.com/api/docs/rest-api/get-open-positions |

CONTRADICTED facts: the corrected fact and the task text that must change (the lines above stay as written until their owner edits them):
- U-FV-13 (plan line(s) 420, 2234 (U-FV-13)): corrected fact: Bybit spread orders need an account in Cross or Portfolio margin; MAIN in isolated margin cannot place them. Change: 5.3 row 420 (slot MAIN -> none; status UNAVAILABLE_TO_ACCOUNT while MAIN is isolated), FV19 (the MAIN spread test becomes a refusal check), section 16 U-FV-13 (closed).
- X-OK-TOKSTK (plan line(s) 440): corrected fact: OKX SPOT tokenized stocks = instCategory 3 (176 pairs today) plus X* stock tokens whose instCategory is empty; gold tokens are instCategory 4. The delta-hedge list (95) is only a subset. Change: 5.4 row 440 (SPOT_TOKENIZED = instCategory 3, and 4 for commodity tokens; an empty instCategory fails closed to UNKNOWN, never crypto SPOT), the OKX SPOT parser in FV6/FV7 (add a mutation like M6-8 for a blank-category X* token).
- X-KR-FUTSETTLE (plan line(s) 815): corrected fact: Kraken FF_ settlement is charged at the futures taker rate (0.0005 at Tier 1) on the settled notional. Change: 7.4 'Settlement fee reserve' (815: 'Kraken 0 until read' -> 'Kraken = the futures taker ceiling, 0.0005 at Tier 1, until TradeVolume reads his rate'), and the FF_ cost model in FV7/FV8.
- X-OPT-SETTLEFEE (plan line(s) 902-903): corrected fact: Kraken options: the settlement fee is the derivatives taker rate (0.0005 at Tier 1) x notional, with no cap applied until U-FV-23a is settled; Binance 0.00015 and OKX 0.0002 are VERIFIED and below 0.0003. Change: 7.5(l) settle_fee_reserve text (903: 'others UNVERIFIED, reserve 0.0003' -> Binance 0.00015, OKX 0.0002 (none for daily), Kraken 0.0005 uncapped), FV10 kernel constants and FV16 (Kraken option fee model).
- U-FV-29 (plan line(s) 1081-1082, 1142-1143, 2250 (U-FV-29)): corrected fact: OKX publishes option trade, candle and order-book history (backfill in progress); Binance has hourly option summaries only up to 2023-10-23 and a BVOL index; Bybit and Kraken: none found. Change: 7.10/8.2 options-history text (1081-1082 and 1142-1143): add the OKX archive (and Binance EOHSummary 2023) as a backfill source for OKX option lineages; FV26 survey scope; RC-FV1 still records IV and greeks, which no archive provides.

Plan effects of VERIFIED facts (no line is wrong, but a task should use the settled value):
- X-BY-USDCPERP: OptionsTrade on the Bybit MAIN key (for USDC perps) also opens options on MAIN; GUARD.SLOT_SCOPE must refuse category=option on MAIN.
- U-FV-33: H-FV9 and ACCOUNT_MODE can read Kraken unified_balances / portfolio_margin_breakdown from the signed futures balances feed (sbox); his confirmation becomes the fallback.
- U-FV-32: the Binance BNB toggles are read by GET /sapi/v1/bnbBurn (signed); the allow-list refuses POST /sapi/v1/bnbBurn.
- U-FV-34: ML*_OKX for isolated MARGIN can use the liability + interest fee basis; the tier mmr is a keyless public read.
- X-BN-BORROWKEYLESS: Binance borrow rates need a signed read, so RC-FV1 cannot record them keyless.
- U-FV-27 (by-product): Kraken documents option greeks on tickers as pre-prod only; FV16 must compute Kraken greeks from mark IV or treat them as absent (8.1 table, Kraken cell).
- U-FV-30: the H-FV2 dstream check can close (dstream keeps /ws and /stream; re-read at build).
- U-FV-01b, U-FV-11: Binance option fee cap (10 % of option value) and Bybit deliveryFeeRate values are settled for 7.4 and 7.5(l).
Still open (verdict STILL UNVERIFIED or NOT WEB-VERIFIABLE): each keeps its conservative branch and its settling step in section 16.

### VERIFICATION 2026-10-23 (lane D) — review corrections

An independent review re-checked the lane-D section above. Each review finding was checked again on 2026-10-23 against
official sources and keyless LIVE reads. The lines above, including the lane-D header and table, are not rewritten; this
subsection corrects them. Corrected totals: CONTRADICTED 5, NOT WEB-VERIFIABLE 9, STILL UNVERIFIED 11, VERIFIED 27 (52 facts;
X-BY-USDCPERP is VERIFIED as documented only). All six findings are REAL; none is rejected.

REAL corrections:
- Evidence location (lane-D header above): the evidence lives in the original checkout,
  C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/fv/ (INDEX.md, the 52 fact files, backup/PLAN.md = this plan before the
  lane-D append, backup-r2/PLAN.md = this plan before this subsection, pre-review/ = the fact files before these corrections),
  mirrored by sync in sync-state cache/verify-20261023/fv/. That path replaces
  '.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/fv/' in the lane-D header (a generated worktree;
  its copy holds only the pre-review state). The 54 copied files matched the worktree originals by sha256, and the sync-state
  blobs match them.
- U-FV-11 (lines 814, 2232; the U-FV-11 row of the lane-D table; the 'U-FV-01b, U-FV-11' line under 'Plan effects of
  VERIFIED facts'): corrected verdict STILL UNVERIFIED (was VERIFIED). Official sources conflict:
  https://www.bybit.com/en/help-center/article/FAQ-USDT-Perpetual-and-Expiry-Contracts (updated 2026-09-10): "Expiry
  Contracts are subject to a 0.05% settlement fee when positions are automatically settled by the system on the settlement
  date."; https://www.bybit.com/en/help-center/article/Futures-Contracts-Fees-Explained (updated 2026-08-05): "For USDT
  Expiry Contracts, no settlement fee will be charged."; LIVE https://api.bybit.com/v5/market/instruments-info: deliveryFeeRate
  "0" on all 40 USDT LinearFutures, "0.0005" on the 4 InverseFutures. Plan text changed: 814 'Bybit deliveryFeeRate from
  instruments-info (...), else 0.0005' -> 'Bybit dated futures: reserve max(deliveryFeeRate, 0.0005) until the D-FUT delivery
  record shows the fee actually charged' (a LIVE "0" is not trusted while the newer FAQ says 0.05 %). The lane-D statement
  that Bybit deliveryFeeRate values are settled for 7.4 is withdrawn (U-FV-01b alone stays settled). 2232 (U-FV-11) stays
  open; the D-FUT delivery record settles it.
- X-OK-TOKSTK (line 440): verdict CONTRADICTED stands; the corrected fact is reworded. LIVE 2026-10-23
  (https://www.okx.com/api/v5/public/instruments?instType=SPOT, https://www.okx.com/api/v5/public/delta-hedge-currencies):
  the delta-hedge list (95 tokens, 124 pairs) is NOT a subset of the stock tokens. It is neither complete (57 of the 149
  instCategory-3 bases are missing) nor pure (ETH->BETH and SOL->OKSOL are crypto, XAU->XAUT is gold). The 17
  blank-category X* pairs (XWMT-USDT, XPYPL-USDT, ...) are in state 'preopen' with listTime 2026-10-26/27: not yet live, and
  the category may be filled at listing. https://www.okx.com/docs-v5/en/ defines instCategory "1 : Crypto 3 : Stocks 4 :
  Commodities 5 : Forex 6 : Bonds "" : Not available". Plan change kept for 440: SPOT_TOKENIZED = instCategory 3, and 4 for
  commodity tokens; a blank instCategory (like any value other than 1, 3 or 4) fails closed to UNKNOWN, never crypto SPOT.
  Added for FV6/FV7: a mutation where a delta-hedge crypto token such as BETH must stay crypto SPOT (besides the
  blank-category X* mutation).
- X-BY-USDCPERP (lines 408, 2198; the X-BY-USDCPERP row and line under 'Plan effects of VERIFIED facts'): corrected verdict
  'VERIFIED as documented (the group covers USDC perps); whether it is required is settled by the FV14 signed read (10005)'
  (was VERIFIED, 'USDC perps need OptionsTrade'). https://bybit-exchange.github.io/docs/v5/user/apikey-info: "Permission of
  USDC Contract. It supports trade option and USDC perpetual." It does not say the group is required under UTA, where USDC
  perps are category=linear and ContractTrade may cover them. Plan text: the 'needs ... the Options key group' of 408 and the
  'Options group "OptionsTrade"' of 2198 stay open until FV14. The GUARD.SLOT_SCOPE consequence stays (if OptionsTrade is
  ticked on MAIN, refuse category=option on MAIN); it is safe either way.
- Source quality (U-FV-05a, U-FV-06, U-FV-29): no verdict or plan change.
  U-FV-05a: the user-universal-transfer citation is marked 'secondary (search index), not page read' (its body still does
  not render). Added the read page https://developers.binance.com/docs/wallet/account/api-key-permission: "Each business's
  own transfer API rights are not affected by this authorization". The verdict stays STILL UNVERIFIED.
  U-FV-06: the announcement was read:
  https://www.binance.com/en/support/announcement/binance-margin-important-updates-on-cross-margin-pro-ec6e90659e9b4637bdcb72279f70b318
  (published 2024-12-13): "From 2025-01-15 00:00 (UTC) onwards, Binance Margin will switch these Cross Margin Pro accounts to
  Cross Margin Classic Mode." 'these' = the accounts that did not complete the updated questionnaire and Margin Terms. Pro
  itself remains, so the lane-D row text 'Pro accounts moved to Classic 2025-01-15' is narrowed to those accounts.
  U-FV-29: the Binance citation is now https://data.binance.vision/?prefix=data/option/daily/ (the raw S3 host listed the
  same bucket; EOHSummary BTCUSDT ends 2023-10-23 and BVOLIndex runs to 2026-10-22).
- X-OPT-SETTLEFEE (lines 902-903): verdict CONTRADICTED confirmed, no change. Note for FV16: https://www.kraken.com/pro/options
  says "Taker fees are charged at settlement, not at trade entry." So a per-leg fee_open for Kraken over-counts. That is
  conservative; it stays unless the owner wants it exact.

REJECTED findings: none.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### FV cross-plan ownership for external components

CCXT/Cryptofeed evaluations inherit FV product identity, defaults and per-venue HUMAN product switches. Enumerate actual support per spot/margin/linear/inverse/dated futures/options channel and operation; absent capability stays unavailable, never emulated silently. Existing P5/MV/KR adapter owners implement the seam; BT/LE own offline research. Library support cannot enable a disabled product, withdrawals, new exchange, or Core exchange writes contrary to P5 AMENDMENT 5. No changes to existing SafeBox limits, KeyManager/SI9 custody or two-leg authority.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

Every Hummingbot comparison records actual connector/product/channel/operation support. A connector name is not proof of all-product coverage. Current futures-only defaults and HUMAN product switches remain; no new venue, DEX/DeFi/wallet custody/withdrawal permission or L3/HFT capability is added. P5/MV/KR source owners implement measured gaps; LE12/13 own candidate strategy research/promotion. Existing Core/SafeBox signer and limits remain authoritative.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT RULES-REVIEW-20261120 - the user's seven chosen rule-review items

Authority: docs/spec/readme-answers.md decision RULES-REVIEW-20261120 (user 2026-11-20). #44 (SIMPLIFIED): the manual Trade page per product starts with Limit, Market, Stop, TP/SL and Close as single orders; the options structure builder and every other order option come later. Marked in place in section 8 (core portal) and FV27. The symbol lock, Q-FV-15 and C-FV15 are unchanged.

### ADDENDUM FUTURES-ONLY-BUILD-20261127 (user 2026-11-27)

Q-FV-29 changes from A to B: before GO LIVE only USDT- and USDC-margined perpetual futures on Binance, Bybit, OKX and Kraken are built and traded; spot, margin, options, dated futures and coin-margined contracts are NOT built now, already-built code for them that the bot does not use is deleted as dead code with its tests (one writer per file), and each returns only as a feature the user decides later. Every item of this plan that builds, tests or enables spot, margin, options, dated futures or coin-margined products is void; their already-built code is deleted as dead code with its tests under one writer per file.
