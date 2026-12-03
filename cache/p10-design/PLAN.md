PHASES 10 AND 11: AI OPPORTUNITY DETECTION OVER EVERY PAIR, TRIGGER ENGINE, PUMP HUNTER, POSITION MANAGEMENT
Implementation plan (planner, 2026-10-15, HEAD 6ef8fe1)
====================================================================================================

Inputs merged: the five investigator reports of this run (requirements analyst, market-data and router feasibility,
architect, trading-rules designer, test strategist; scratch under .cache/p10-design/<label>/), the existing designs
(.cache/p4-design, p5-design, brain-design, learning-design, linux-design PLAN.md files with every AMENDMENT),
docs/spec/master-prompt.md, docs/spec/RULES-PRECEDENCE.md and every 2026-10-15 row of docs/spec/readme-answers.md.

Evidence tags: DOC (official page), REPO (path:line), LIVE (measured, with who and where), COMPUTED (an
investigator's script on public data), ESTIMATE (arithmetic on measured inputs), UNVERIFIED (with the reason).
Every number marked "proposed default" is "proposed default, not financial advice, to be calibrated".

====================================================================================================
1. ملخص للمستخدم
====================================================================================================

- ماذا تعطيك المرحلتان 10 و11: البوت يراقب كل الأزواج القابلة للتداول (823 زوجاً اليوم) طوال الوقت دون أن تختار له عملة، يرتّبها، يرسل أفضلها إلى نقاش العقول، ثم يدير كل صفقة مفتوحة حتى إغلاقها.
- العقول لا تعمل لحظة الحركة، بل قبلها: تكتب "خططاً مشروطة" (مثلاً: إذا كسر السعر مستوى محدداً مع حجم مرتفع وBTC هادئ فادخل، والوقف هنا، والهدف هنا، والخطة صالحة حتى وقت محدد)، وتعطي "إذن تشغيل" لقواعد الكود السريعة مثل صيد الانفجار، صالحاً 60 دقيقة كحد أقصى ويُجدَّد قبل أن ينتهي.
- طبقة كود ثابتة داخل البرنامج تراقب البث، وعندما يتحقق الشرط تفحص محرك المخاطر وترسل الأمر فوراً دون انتظار أي عقل.
- لا شيء يتداول بدون العقول (قرارك): أي دخول بلا خطة أو إذن ساري يُرفض. إذا تعطّل عقل يأخذ غيره دوره، وإذا تعطلت كلها يتوقف كل دخول جديد وتستمر الحماية: الوقف على منصة Binance، والإغلاق، وزر الإيقاف.
- أين يعمل كل شيء: كله على الراوتر. عملية مستقلة بلا أي مفتاح تراقب السوق كله (شمعة الدقيقة لكل زوج، الأسعار، التصفيات). البرنامج الرئيسي يراقب بالتفصيل الكامل حتى 40 زوجاً: المراكز المفتوحة، والأزواج التي عليها خطط، والأقوى في الترتيب. والعقول في حاويتها المنفصلة كما هو مقرر.
- السرعة بصراحة: على زوج مراقب بالتفصيل نرى الحركة بعد نحو 0.15 ثانية، ويصل أمرنا إلى المنصة بعد نحو 0.3 إلى 0.35 ثانية من أول صفقة في الحركة، وعلى غيره بعد 0.4 إلى 0.7 ثانية. الحركة التي تكتمل في أقل من نصف ثانية لا يمكن لحاقها من البيت. قسنا اليوم 7 حركات كبيرة: واحدة اكتملت في 10 أجزاء من الألف من الثانية، و5 استمرت من 3 إلى 21 ثانية ويمكن اللحاق بجزء منها.
- الربح بصراحة: تكلفة الصفقة ذهاباً وإياباً نحو 12 نقطة أساس على BTC ونحو 35 على الزوج المتوسط، ومحرك المخاطر يفرض وقفاً لا يقل عن 4 أضعاف التكلفة. قياس اليوم: بعد دقيقة صعد فيها الزوج 2% كان الوسيط بعدها سلبياً، وفي العملات الكبيرة لا يبقى بعد الانفجار إلا 2 إلى 6 نقاط أساس. لا يوجد حتى الآن دليل على ربح من مطاردة الانفجارات.
- فكرة "الدقائق الأخيرة قبل إغلاق الساعة" فشلت في كل اختبار خارج العينة (40 صيغة على 30 زوجاً و120 يوماً)، فتبقى قاعدة ظل تُعاد تجربتها دورياً.
- لذلك تبدأ كل القواعد ظلاً (تسجيل افتراضي بلا أوامر) ثم ورقياً تحت إذن العقول. البوابة تعرض نسبة الالتقاط، والفرص الفائتة مع سببها، وتقدير ما كان سيتغير بخادم قرب Binance.
- 433 زوجاً حجمها اليومي أقل من حدّك (5 ملايين دولار): لا يدخلها البوت، لكنه يسجل حركاتها لترى بالأرقام كم يكلّفك هذا الحد.
- إدارة الصفقة: وقف على Binance دائماً لا يُوسَّع أبداً، وتعادل عند ربح 1R، ووقف متحرك بعد 1.5R مع وقف متحرك إضافي على المنصة، ووقف زمني يُثبَّت عند الدخول، وخروج جزئي حتى 3 أهداف، وتجنّب دفع التمويل قبل موعده، ومراقبة الصفقات المترابطة.
- مراجعة العقول للصفقات: فورية لكل دخول سريع، وكل 4 ساعات، وعند الأحداث. المراجعة تغلق أو تشدّد فقط، ولا مضاعفة ولا تعديل متوسط على الخسارة.
- ميزانية مستقلة أصغر للقواعد السريعة (قرارك): نصف المخاطرة العادية، ومركزان مفتوحان كحد أقصى، وحد خسارة يومي 0.5% يوقفها حتى اليوم التالي.
- سؤالك "ما الذي يمكن عمله بالتوازي لاختصار الوقت": الآن، دون لمس عمل المرحلة 4 ولا نسخة العقول، يمكن عمل ما يلي:
  - (أ) قياس سرعة معالج الراوتر وتجربة البث 10 دقائق، بأوامر قراءة فقط تنفذها أنت؛
  - (ب) إصلاح سطر واحد في مسجّل التصفيات على الراوتر، لأن ملف USD-M على الأرجح فارغ؛
  - (ج) تسليم لغة الشروط وإذن التشغيل لفريق العقول قبل أن يبنوا مخطط القرار، فلا يُبنى مرتين؛
  - (د) تجهيز بيانات الاختبار وأدواته؛
  - (هـ) بناء الوحدات الحسابية النقية في نسخة عمل منفصلة.
  الباقي ينتظر انتهاء المرحلتين 4 و5 وربط العقول.
- الأسئلة (تُعتمد التوصية ما لم تقل غير ذلك):
  - إبطاء توقعات العقول من كل 15 دقيقة إلى كل 30 لتوفير حصة لأذونات التشغيل والمراجعات؟ نعم، حتى تتصل عقول إضافية.
  - الميزانية الصغيرة تشمل كل قواعد الكود لا قواعد الانفجار وحدها؟ نعم.
  - قبول أفضل 20 مستوى من الدفتر كحد أدنى للعمق في الأزواج غير المفصّلة؟ نعم، وهذا يصغّر الحجم فقط.
  - عملية المراقبة المستقلة بحساب خاص بلا مفاتيح؟ نعم.
  - رفع عدد الأزواج المفصّلة إلى 40؟ نعم.
  - هل خط الإنترنت محدود الاستهلاك؟ نفترض لا (التنزيل نحو 17 إلى 22 جيجابايت يومياً بالتقدير).
  - إذا تغيّر الترابط بعد الدخول: تشديد ومراجعة بلا بيع إجباري؟ نعم.
  - صدمة صعود في BTC تمنع البيع على المكشوف في العملات البديلة؟ نعم.
  - اتصال كتابة مفتوح مسبقاً يُستخدم مرة واحدة لتوفير نحو 0.2 ثانية في كل أمر؟ نعم، بعد القياس.
  - تفضيل الرافعة الحالية للزوج إذا كانت ضمن المدى الآمن، في القواعد السريعة فقط؟ نعم.
  - عرض "تكلفة حد السيولة" يومياً؟ نعم.

====================================================================================================
2. WHAT I CHECKED MYSELF (planner; repository reads only; zero network requests, zero Binance weight)
====================================================================================================

C-01 The user's later rules bind this plan and none of the five reports used them.
- REPO .cache/p4-design/PLAN.md:1553-1560, P4 AMENDMENT 3 "NOTHING OPENS OR ADDS TO A POSITION WITHOUT THE BRAINS":
  - TradeIntent gains authority_ref, authority_kind (PLAN or ARMING), authority_valid_until_utc_ns and authority_scope;
  - RISK.NO_BRAIN_AUTHORITY for every AI-book entry or increase from ANY source, "in PAPER as in LIVE";
  - risk-reducing actions and the MANUAL book are exempt.
- REPO .cache/brain-design/PLAN.md:1532-1544, brain AMENDMENT 4 ("binds the Phase 10-11 plan"):
  - fast rules are DISARMED by default and fire only under an ARMING valid at most 60 minutes;
  - "expiry, a brains' DISARM, or no available brain at all means DISARMED";
  - a separate smaller budget (half risk, at most 2 open fast positions, a 0.5 percent daily fast-path loss cap);
  - an IMMEDIATE brain review of every fast entry (close or tighten only);
  - an order "prepared while armed, sent on an already-open connection";
  - "arming lookup plus trigger plus recheck below 1 ms at p99";
  - renewal at two thirds of the validity.
- REPO docs/spec/readme-answers.md:149 ("The fast path never runs without the brains"), :150 ("Nothing trades without the
  brains"), :153 ("A brain that is down must not cost the opportunity": quorum by ROLE with fallback), :139 (self-adjustment).
- REPO .cache/p5-design/PLAN.md:2018-2020 (P5 AMENDMENT 2: the order manager refuses an AI-book entry without
  authority_ref) and .cache/learning-design/PLAN.md:1745 (shadow and backtest need no arming; "a lineage that is
  never armed gathers shadow observations only").
- Consequence: the reports' proposals to let code lineages trade during a total AI outage are void (requirements C3,
  architect CR-P4-01, rules question 1, test question Q1). See K1.

C-02 SL-C1 is settled.
- REPO readme-answers.md:146 records the 30-symbol, 120-day result: "rejected for now, kept in the lab queue for a
  periodic retest".
- I read the run log myself: REPO .cache/research/run-top30-120d.log, last line WALK-FORWARD.
  - Chosen on the first half: volume filter on, minute 50, k 2.0, +15.27 bps gross.
  - Second half: -6.91 bps gross, -18.11 bps net taker, n 1599, t -1.38.
  - All 40 OOS rows have negative gross.
- Three reports said the run was incomplete; it finished at 22:21 (the file timestamp of
  .cache/research/hour_close_momentum-top30-120d.json).

C-03 P5 forbids writes on a kept-alive connection; the user's speed rule wants an open connection.
- P5 rule: REPO .cache/p5-design/PLAN.md:572 ("writes never reuse a kept-alive connection ... so a CONNECT fault means
  NOT_SENT") and :355.
- User's rule: brain AMENDMENT 4 asks for "an already-open connection". See K7.

C-04 Phase 3 code as it stands (REPO).
- StreamKind has exactly 7 kinds, with no aggTrade, miniTicker/ticker array, forceOrder or partial depth
  (src/trader_domain/market_models.py:132-141).
- Universe-wide streams: !bookTicker, the mark-price array and tradingSession only (src/trader/marketdata/subscriptions.py:186-190).
- TOP and MARK hub events are coalesced to at most 1 per second per symbol (src/trader/marketdata/events.py:14-20), too
  slow for a trigger.
- MAX_STREAMS_PER_CONNECTION = 900 (src/trader/adapters/binance/stream_names.py:47).
- market_endpoints.py must never name aggTrades, forceOrders, allForceOrders or /futures/data (D19;
  src/trader/adapters/binance/market_endpoints.py:42-44).
- trader.intel exists with a docstring that names Phase 10 (src/trader/intel/__init__.py).

C-05 Configuration (REPO, working tree with the uncommitted Phase 4 changes).
- universe.eligible.contract_types and quote_assets are class C code constants: frozenset {"PERPETUAL"} and {"USDT"}
  with a subset check (src/trader/config/keys.py:499-526). Widening them is a code change.
- universe.active_set is class A (keys.py:535-546), written by tool set_active_universe for role RISK_GOVERNOR
  (src/trader/config/registry.py:203-207). The learning plan N14 leaves this void row to Phase 10
  (.cache/learning-design/PLAN.md:89, :313).
- book.max_symbols: default 25, range 1..100 (keys.py:1078-1088).
- data.loop_lag_warn_ms: 500 (keys.py:815).
- exec.risk.max_verdict_age_ms: 5000 in code (keys.py:2015), while the P4 plan also lists a method constant "Verdict
  maximum age 3000 ms" (.cache/p4-design/PLAN.md:1350). This is a P4 document inconsistency (K24).

C-06 Tripwires.
- LATER_PHASE_CLASSES already holds OppEngine. It does NOT hold TriggerEngine, PlanBook or ExitEngine
  (tests/architecture/rules/scope.py:198-205).
- PHASE_4_PACKAGES = {"trader.risk"} (scope.py:466).
- Gate labels: task_number only parses "L<n>" (scripts/linux_gate.py:243), so OP labels raise no ledger-owner findings.
- The ledger holds 16 pytest, 4 mypy and 2 skip entries, all owned by L-tasks (scripts/linux_ledger.json).

C-07 Work in flight.
- In this tree, Phase 4 has added only src/trader_domain/risk_limits.py so far (git status).
- The brain worktree C:/Users/NSDAA/CRYPTO-brain is at B0: it adds only src/trader_domain/brain_catalog.py, with no plan
  vocabulary (read-only `git status` and `ls` there).
- So brain B2 (the CONDITIONAL PLAN schema of brain AMENDMENT 1) is NOT built yet. Handing the vocabulary of this plan to
  B2 now avoids building it twice (lane P0-3).

C-08 Brain quota.
- At the 900 s cadence, Claude uses 133-137 and Gemini 145-149 of 150 calls a day (REPO .cache/brain-design/PLAN.md:1406-1415).
- debate.max_per_day 12 (:489). Per-provider budgets: 150 a day for Claude, Gemini and Codex; 60 for Grok and Kimi
  (keys table :455-498).
- Brain AMENDMENT 4 armings renewed at 2/3 of 60 minutes add 36 decisions a day. No report counted them (K18).

C-09 Router accounts and memory.
- Accounts are core 1001, portal 1002 and deploy 1003 (REPO .cache/linux-design/PLAN.md:21-23); a new keyless account
  is needed for the scanner process.
- trader-vps has memory-high 5 GiB and memory-max 6 GiB (brain plan C30, :137; readme :152).

C-10 Recorder URL.
- The temporary recorder subscribes USD-M liquidations at wss://fstream.binance.com/ws/!forceOrder@arr
  (REPO .cache/recorder/tape_recorder.py:39-41). That is the unrouted legacy path.
- The market-data investigator measured 0 frames in 90 s on it, against 21 on /market (LIVE, laptop).

C-11 Knowledge library size.
- Today's count is 538 cards: 211 STRATEGY-LAB CANDIDATE, 101 ALREADY PLANNED, 89 KNOWLEDGE ONLY, 85 ADOPT, 52 REJECT
  (my count over .cache/knowledge/cards-batch-1..8.json).
- The library grows by batch, so no task may pin a card count.

C-12 Spot checks of the investigators' evidence.
- capture-summary.json: !miniTicker@arr arrival lag p50 551 ms and p95 1090 ms at 1.01 frames/s; !bookTicker 113
  frames/s for 813 symbols.
- bench_props_out.txt: "planted skip_recheck_when_cached ... pass", meaning NOT caught at 100 x 25.
- universe_probe.json holds the 823 and 390 counts.
- These match the reports.

C-13 Master prompt text.
- M§15: "If none meets the threshold: NO TRADE".
- M§22: HOLD, ADD, REDUCE, PARTIAL CLOSE, MOVE PROTECTION, CLOSE.
- M§23: ten exit reasons.
- M§67: "NO NEW TRADE unless a configured deterministic fallback strategy is explicitly authorized". The user's row
  :150 authorizes none (K1).

====================================================================================================
3. CONFLICTS AND THEIR RESOLUTION
====================================================================================================

Rule: the existing designs win unless a later user decision says otherwise; each line names the winner.

K1 Total AI outage.
- Requirements C3, architect CR-P4-01, rules question 1 and test Q1 would let code lineages or admitted plans keep
  trading when every brain is down. P4 :1058 (AI_UNAVAILABLE gate), brain B17 ("Outage: no new position"), brain
  AMENDMENT 4 and readme :149/:150 say otherwise.
- WINNER: the user's rows and the existing designs.
- Partial outage: role fallback (readme :153). Plans and armings already in force keep working until their own
  valid_until, and renewals come from any healthy brain filling the role.
- Total outage, meaning the B17 AI-available fact is NONE (the FINAL or RISK role cannot be filled):
  - every arming is DISARMED at once;
  - P4 AI_UNAVAILABLE blocks every risk-increasing intent, brain plans included;
  - protection and code exits continue (HOLD_PROTECTED).
- No change request narrows AI_UNAVAILABLE. M§67's deterministic fallback is NOT authorized.

K2 Code lineages on PAPER before Phase 12.
- Requirements C8 and the architect's stages assumed PAPER lineages need no brain. P4 AMENDMENT 3 and the learning
  amendment require one.
- WINNER: P4 AMENDMENT 3.
- SIMULATION, meaning hypothetical fires with zero orders, needs no arming.
- PAPER entries need an arming that covers them.
- All lineage evidence before Phases 12 and 15 is labelled UNVALIDATED (PAPER) or HYPOTHETICAL (SIMULATION), and a
  structural filter keeps it out of every LIVE or LOOSEN gate (M§34 order kept).

K3 SL-C1.
- Requirements: PAPER. Architect: SIMULATION. Rules: SHADOW unless the 120-day run passes.
- WINNER: readme :146 (rejected for now).
- SL-C1 is a SIMULATION-only lineage with a quarterly Lab retest through the Phase 15 queue, and never PAPER unless a
  retest passes the LE12 gate.

K4 Owner of the trigger engine.
- Brain AMENDMENT 1 (:1498) said "handed to the Phase 5 lead". Brain AMENDMENT 4 ("binds the Phase 10-11 plan") and
  this assignment say otherwise.
- WINNER: Phase 10 owns the TriggerEngine, PlanBook, ArmingBook and FastLane (trader.plans).
- Phase 5 supplies the intake origin and dispatch.
- The names are reserved in LATER_PHASE_CLASSES (OP0, or earlier by the lead, hand-off HL-01).

K5 "RiskGate.recheck" at fire time.
- Brain AMENDMENT 1/4 say recheck. P4 H5-02 defines recheck only for an unexpired approval with a 5000 ms life.
- WINNER: P4 semantics.
- Admission is a dry_run or feasibility check with no reservation. Fire time runs a FULL RiskGate.evaluate; that is
  AMENDMENT 4's "Risk Engine recheck on its in-memory book".
- P5 dispatch keeps its own recheck rule unchanged.

K6 Latency budgets.
- Rules: evaluation at most 5 ms and trigger to send at most 20 ms. Test: pure at most 100 us; local path at most 8 ms
  unloaded and 20 ms loaded. Requirements: at most 20 ms. Brain AMENDMENT 4: arming lookup + trigger + recheck below
  1 ms at p99, "in the Linux gate and on arm64".
- WINNER: AMENDMENT 4 for its scope, with the test strategist's tiers for the rest.
- Lookup + trigger + evaluate: p99 below 1 ms.
- Frame to bytes out, including 2 fsyncs and signing: p99 at most 8 ms unloaded and at most 20 ms with the all-market
  arrays replayed on the same loop. Both are asserted in a strict single-container perf step.
- Honest limit: QEMU emulation cannot time arm64. The gate's arm64 leg asserts operation counts and determinism, and
  "on arm64" is met by a router probe the user runs (OP13).

K7 Fresh write connection against an open connection.
- P5 :572 against brain AMENDMENT 4.
- WINNER: the user's goal (AMENDMENT 4), keeping P5's invariant.
- A SPARE single-use write connection: TCP and TLS are done ahead; the connection has never carried a request; it
  carries exactly one write and is then closed.
- A fault while pre-opening means discard and reopen (NOT_SENT stays exact). A failure while sending is INDETERMINATE
  and is resolved by query, as P5 E14 failover already does.
- Lands in OP13 after M0 measures the handshake cost and the idle survival.

K8 Universe eligibility.
- keys.py:499-526 (USDT PERPETUAL only, RD-Q-37) against readme :87/:155 and P4 AMENDMENT 1 (all four families).
- WINNER: the later rows. OP1 widens the constants to every TRADING contract whose ContractFamily is known. The family
  comes from the contract type and the underlying, never the quote asset.

K9 universe.active_set.
- Class A with AI WRITE against RULES-PRECEDENCE (void AI-owned limits) and learning N14.
- WINNER: precedence.
- OP1 makes it class H, HUMAN only, AI reach NEVER: an optional restriction, where unset means every pair.
- The tool row set_active_universe is removed.
- The shortlist is computed state, never configuration.

K10 Intake origin.
- P5 has AI, MANUAL and SYSTEM; learning has RULE, BRAIN_PLAN, FAST_PATH and MANUAL; the architect proposed CR-P5-02.
- WINNER: the P5 structure with one append.
- IntentIntake gains a core-internal origin PLAN, used by the TriggerEngine and FastLane.
- ExitEngine's risk-reducing intents use SYSTEM with a SYSTEM decision record (HO9-03).
- The learning origin is derived: authority PLAN gives BRAIN_PLAN; ARMING with speed BAR gives RULE; ARMING with speed
  FAST gives FAST_PATH.
- Never through tool.sock, and never under its 10-per-minute AI cap.

K11 TradeIntent timeframe {15m, 1h, 4h}.
- Requirements C4 wanted 1m and 5m.
- WINNER: the existing P4 design; no enum change.
- FAST lineages declare 15m. Their ATR stop floor and statistics are therefore on 15m, which is conservative.
- The plan validator adds the rules designer's cost/timeframe rule: median cost at most 0.15 R per tier, which gives 15m
  only for tier A, 1h for tiers A-B and 4h for tiers C-D.

K12 Regime "posterior".
- LE8 says "posterior >= 0.70", but the MI classifier is threshold-based (requirements C14).
- WINNER: LE8's numbers, applied to a membership score in [0, 1] labelled UNCALIBRATED. It is called a posterior only
  after M§72 calibration (Phase 14).

K13 Regime groups.
- The architect's and the rules designer's 8-group sets differ.
- WINNER: the rules designer's set, because the breakout permission needs EXPANSION.
- Groups: TREND_UP {Strong Uptrend, Uptrend}; TREND_DOWN {Downtrend, Strong Downtrend}; RANGE {Range, Low Volatility};
  EXPANSION {Breakout, High Volatility, Liquidity Expansion}; STRESS {Panic, Chaotic, Short Squeeze, Long Squeeze};
  EVENT {News, Post-News}; THIN {Weekend, Liquidity Contraction, low hour-of-week volume percentile}; UNKNOWN.
- The Asian, European and US sessions are tags.
- Every trade stores regime v0 and v1 and the label vector at entry and at exit (M§14).

K14 Stream plan.
- The architect's tier U uses the arrays only, plus an optional all-pair aggTrade sentinel (S2). The market-data
  investigator proposed kline_1m for every pair plus a warm partial depth.
- WINNER: the market-data plan, subject to M0.
- A kline push leaves within 1 ms of the first trade of a burst, 142 ms before the aggTrade frame (LIVE, BTC, n 119),
  and is bounded at 4 pushes per second per pair. It gives every pair a 0.15-0.4 s first look against 0.55-1.14 s from
  the arrays.
- S2 is dropped for v1.

K15 Process placement.
- Architect: the core loop, S2 out of process only if needed. Market data: a separate scan process.
- WINNER: separate, because burst load is estimated at 0.8-1.3 router cores at the planning factor (UNVERIFIED) and must
  not delay Guard or protection.
- The universe scan runs in a keyless service "scout" (uid 1004).
- The hot lane, triggers and management stay in core.
- HUMAN key scan.placement {SCOUT, CORE} (default SCOUT) lets M0 fold it back.

K16 Two different lists.
- Requirements: at most 8. Architect: 3 per cycle and a 24-symbol tier S. Market data: hot at most 40.
- WINNER: both, as separate lists:
  - the HOT LANE (data subscriptions): at most 40 symbols, fast entry on alarms;
  - the BRAIN CANDIDATES: at most 3 per brain cycle (B8 default, at most ai.early.symbols 8) and at most
    debate.max_per_day 12.

K17 Position reviews.
- Architect: hourly batch plus at most 24 event calls a day. Rules: events plus every 4 h. AMENDMENT 4: an immediate
  review of each fast entry.
- WINNER: AMENDMENT 4 plus quota realism:
  - one batched MANAGE call per review, covering every open position;
  - triggers: every FAST entry (head of the queue), events (deduplicated 30 min per position), and a 4 h cadence;
  - manage.review.max_per_day 24 across providers, under a reserved quota purpose.

K18 Quota for armings (missed by every report).
- 36 armings a day at 2 calls each (RISK and FINAL roles, a short discussion per readme :153) do not fit on top of the
  current Claude and Gemini load.
- RESOLUTION:
  - one batched arming sheet covers every lineage and scope;
  - CallBudget purposes with reservations, in priority order ARMING > FAST_REVIEW > DISCUSSION > MANAGE > FORECAST;
  - a recommended forecaster cadence of 1800 s while armings are on, until a wave-2 provider is connected (Q1);
  - when the quota runs out, armings lapse into DISARMED (fail closed), recorded as MissReason NOT_ARMED.

K19 Correlation drift after entry.
- Architect: automatic REDUCE. Requirements: review only. Rules: no forced sale.
- WINNER: requirements plus rules: a PORTFOLIO_RISK review, break-even tightening of positions at +1R or better, and
  entries blocked by P4 as today.
- HUMAN switch manage.cluster.auto_reduce, default false (Q7).

K20 BTC filter numbers.
- WINNER: the rules designer's z-score with EWMA sigma, k 4 and a 900 s latch, plus the CALM test on P4 R5 numbers, as
  ParamSpecs.
- SHOCK_UP vetoing alt shorts is a tighten-only extension, on by default (Q8), compared out of sample with a random veto.

K21 Trigger vocabulary.
- Architect: 16 atoms. Rules: 30 kinds in a flat record. Brain AMENDMENT 1: a minimum set.
- WINNER: the rules designer's TV v1. Its flat record fits B2's portable-schema rules (no oneOf, anyOf or $ref). The
  architect's names LIQ_BURST, OI_CHANGE and SESSION_OPEN are mapped onto it.
- One L0 module is shared by brain plans (B2), rule specs and the evaluator, and is handed to the brain lead now.

K22 Memory.
- Linux R3 6/8 GiB against readme :152 (5/6 GiB).
- WINNER: the later row, 5/6 GiB for trader-vps. Scout memory counts inside it.

K23 Loop lag.
- Phase 3 keeps its 500/2000 ms verdict thresholds unchanged.
- New: plans.shed.loop_lag_ms 20 for the shed ladder (scan work first).
- LE9's 50 ms shadow pause stays.

K24 Verdict life.
- P4 plan 3000 ms against 5000 ms in code.
- Not ours: the trigger evaluates fresh and dispatches within milliseconds. The key in force (5000) stands, and the P4
  lead is told (HL-02).

K25 Fast budget numbers.
- AMENDMENT 4's budget becomes user-owned hard limits risk.limits.fast.* (OP2).
- The rules designer's "at most 2 concurrent PUMP positions" becomes a strategy cap that can only be at most the hard
  limit.

K26 Slippage reference.
- P5 E14 says "cap = reference x (1 +/- bps)" (:1513) without defining the reference.
- WINNER: the architect's CR-P5-04 and market data. The reference is the best opposite price of the freshest strict top
  at dispatch (age at most exec.entry.max_touch_age_ms 250), never the signal price.
- The effective cap is min(touch cap, the plan's entry bound).

K27 aggTrade.
- P5 HO13-03 put it in Phase 13.
- WINNER: Phase 10 needs it for the hot lane (VPIN, taker flow, footprint); Phase 13 reuses it.

K28 Depth input of P4 AMENDMENT 1 for pairs without a full local book.
- RESOLUTION: MarketView reports DepthFact {value_usd, coverage_bps, exact}. A top-20 partial book gives exact = false
  as a LOWER BOUND, which can only shrink the 10%-of-depth cap.
- Change request to P4 (OP2); question Q3 because it lets warm pairs trade.

K29 book.max_symbols 25 to 40.
- A HUMAN key; the bound of 100 is unchanged (Q5).

K30 ARCHITECTURE 11.2.
- docs/ARCHITECTURE.md:405 says "no deterministic entry strategy exists in v1" and that no detector creates a Trade
  Intent; rows :138/:144/:146/:149 supersede it.
- OP0 records the amendment: code rule plans exist, they are armed by the brains, and every intent passes the Risk Engine.

K31 Recorder.
- The legacy URL (C-10). A user action on the router (Q11; lane P0-2). Until it is fixed and checked, no feature or
  lineage relies on the USD-M liquidation file.

K32 SL-C4.
- The Binance announcement web API is not an official API.
- WINNER: the architect's and rules designer's version. SPEC only, until a spot read adapter exists. The source is then
  official exchangeInfo diffs: a spot listing of a base that already has a perpetual, and deliveryDate or SETTLING for
  delistings.

K33 SL-C5 grid.
- M§26 and readme :146 ("never martingale or averaging down").
- WINNER: the master prompt. Independent single-entry range mean reversion only (CRP-4), never a second entry at the same
  edge.

K34 SL-C2 two legs.
- P5 has no two-leg primitive. SPEC, plus SIMULATION of the spread P&L; the legs count gross (P4 AMENDMENT 2).

K35 Funding rule.
- The architect's rule (|r| >= 5 bps and edge below 2|r|) against the rules designer's PM-6.
- WINNER: PM-6, which is in R terms and covers entry cost.

K36 Trailing and time stop details.
- WINNER: the rules designer's PM-2..PM-5. The architect's simpler variants are subsumed.

K37 ADD.
- M§22 lists ADD. Rules: no ADD in v1. Architect: a new FINAL decision.
- WINNER: M§22 with P4 RK-55. ADD exists only as a brain conditional plan of kind ADD (authority PLAN), through the full
  P4 chain, and never on the loss side.
- Code lineages, fast rules and reviews never ADD (AMENDMENT 4: reviews "close or tighten only").

K38 Who the fast budget covers.
- AMENDMENT 4 lists "pump hunter, liquidation cascade, any pre-set rule plan" as fast rules, while the budget wording
  says "fast trade".
- RESOLUTION: the conservative reading. Every ARMING-authorized entry (all code rule plans) counts against
  risk.limits.fast.*; brain conditional plans (authority PLAN) use the normal budget. Question Q2 offers the narrower
  reading.

K39 Plan validity.
- Brain plans: valid_until from 60 s to 14,400 s (the brain schema's entry.ttl_min cap of 240).
- Code-rule instances: valid until their arming's valid_until (at most 3600 s).
- P4 authority_valid_until = min(plan or arming valid_until).

====================================================================================================
4. ARCHITECTURE SUMMARY
====================================================================================================

4.1 Runtime placement (router, trader-vps 5/6 GiB; brains in trader-brain)

| Process | Account | Holds a key | Does |
|---|---|---|---|
| scout (new, OP8) | uid 1004 "scout", nologin | NO (no vault, no core.sock) | Universe scan of all 823 pairs, from public streams only: !ticker@arr, !markPrice@arr@1s, !forceOrder@arr, kline_1m for every pair. Scan-grade float features, SurgeDetector, BTC breadth. Sends a 1 Hz ScanSnapshot and immediate SurgeAlarm frames to core over run_dir/scout.sock. Writes its own tape files (kline-all). |
| core (existing) | 1001 | the vault key | Phase 3 hub (unchanged universe streams), plus !ticker@arr (24 h volume), the WARM tier, the HOT lane, intel (hot lane, regime, OppEngine, candidates), plans (PlanBook, ArmingBook, TriggerEngine, FastLane, RuleBook, ExitEngine, ReviewDue), P4 RiskEngine, P5 ExecEngine, Guard, Recon, Store. |
| trader-brain container | per provider | no vault key ever | Brains: discussions, conditional plans, ARMING sheets, MANAGE reviews (brain plan B6-B17 + OP10/OP17). |

Stream tiers:

| Tier | Where | Symbols | Streams | Decode |
|---|---|---|---|---|
| U | scout | all 823 | !ticker@arr, !markPrice@arr@1s, !forceOrder@arr (one host; dedupe on (st, s, T)); kline_1m in shards of at most 450 streams (USD-M on fstream/market; COIN-M on dstream/market or fstream per Phase 3 D7) | scan-grade float, dimensionless only |
| C | core, Phase 3 | all | !bookTicker, !markPrice@arr@1s, tradingSession (unchanged); NEW !ticker@arr | strict Decimal; the arrays get lazy per-symbol Decimal construction if M0 shows the 744-row decode blocks the loop above budget |
| W (warm) | core | entry-eligible pairs (about 390 today) | <s>@depth20@500ms on /public | the newest raw frame kept per symbol; strict decode only on demand; DepthFact exact = false |
| H (hot) | core | at most 40 (hot.max_symbols) | <s>@bookTicker, <s>@depth20@100ms, <s>@aggTrade, <s>@kline_1m; a full diff book (Phase 3 LocalBook) only for held and armed-plan symbols, at most book.max_symbols | strict, with raw-frame conflation by stream prefix before JSON parsing |

Hot membership has pins and an alarm path.
- Pins, never shed: BTCUSDT, ETHUSDT, every open position, every symbol with an ADMITTED brain plan, and the user's
  book.watch_symbols.
- Alarm path: enter on a SurgeAlarm, or after 3 s in the scan top 30. Leave after 120 s outside the top 60 with no plan
  and no position.
- Family quota when slots compete: crypto at least 14, TradFi at most 6 (session open), COIN-M at most 2, quarterly
  at most 2.
- Churn: at most 4 additions a second, inside the Phase 3 control spacing of 4 frames a second per connection and 50
  names a frame.

4.2 Packages and files (new unless marked)

L0, pure (src/trader_domain/; no I/O, no clock read, no random or uuid; Decimal for every price, quantity and money
value; floats allowed only for dimensionless scan features; deterministic):
- plan_vocab.py: TV v1 PredicateKind (30 kinds, pinned and append-only), the Predicate flat record, PlanSpec (the
  conditional plan), EntrySpec, PlanOrigin {BRAIN_PLAN, RULE, FAST}, SpeedClass {BAR, FAST}, LineageStage {SPEC,
  SIMULATION, PAPER, CONTROLLED_LIVE, FULL_LIVE}, validate_plan(), plan_id() ("pln_" + 26 Crockford of a SHA-256 of the
  canonical spec).
- arming.py: ArmingSheet, ArmingEntry, ExcludedSymbol, ScopeKind {GLOBAL, FAMILY, CLUSTER, SYMBOL}, ExclusionReason
  {NEWS, MANIPULATION_SUSPECTED, DELISTING, ABNORMAL_FUNDING, OTHER_EVIDENCE}, coverage(armings, lineage, symbol, side,
  now_exch) -> Authority | NotCovered(reason).
- plan_eval.py: TriggerInputs (facts with as_of and quality), PlanState, evaluate(state, event, now_exch, adapt) ->
  (state', Decision), where Decision is WAIT, FIRE, EXPIRE, INVALIDATE, SUSPEND or SKIP(code); intent_of_plan(plan,
  authority, inputs, ids) -> TradeIntent.
- rule_specs.py: RuleSpec (closed primitives over plan_vocab), RULE_CATALOGUE (MappingProxyType), ParamSpec bindings
  (LE2), and the speed class derived by the validator.
- scan_vocab.py: Tier, ShortlistReason, SurgeKind, MissReason (closed, pinned), and the ids "srg_" and "shl_".
- scan_features.py: incremental O(1) per-symbol state, running sums only, warm-up UNKNOWN; ScanSnapshot.
- scan_rank.py: attention_score (M§15 components, coverage flags), select_hot (pins, quotas, hysteresis, churn),
  brain_candidates (deficit round-robin across families, dedupe, sector cap, BTC filters).
- btc_state.py: BtcState {CALM, NORMAL, SHOCK_DOWN, SHOCK_UP} with a latch.
- surge.py: SurgeDetector and SurgeRecord.
- regime_v1.py: groups, membership scores (UNCALIBRATED), the LE8 hysteresis machine, the flip budget, classifier_version.
- manage_vocab.py and manage_eval.py (Phase 11): ExitProfile; ManageAction {TIGHTEN_STOP, ADD_TRAIL, REDUCE, CLOSE,
  CANCEL_ENTRY} (no ADD and no loosening member, by type); decide_manage; manage_merge (the tighter wins, CLOSE beats
  REDUCE); the liquidation-safe stop invariant.
- plan_records.py: PlanEvent, SurgeRecord, ShortlistChange, ScanSummary, RegimeTransition, ArmingRecord (ingested),
  TriggerLatency, ManageRecord, with canonical_json from P4 risk_records.
- plan_ports.py: Protocols ScanFeed, WatchControl, TickSource, SymbolExecStateReader (P5 HO10-01), CapacityReader
  (HO10-02), PlanIntake (P5), RiskGatePort (P4), BookMetricsReader (P4 H5-12), AdaptViewPort (LE5), CfSink (LE4),
  CandidateSink, ReviewSink, ArmingSource, PlanStore, ClockPort (exchange-corrected).
- Appends to Phase 3 L0: StreamKind ALL_TICKERS, ALL_LIQUIDATIONS, AGG_TRADE, PARTIAL_DEPTH; TickerRow,
  LiquidationEvent, AggTradeEvent, PartialDepthSnapshot, DepthFact, Volume24h (market_models.py, market_ports.py).

Application layer:
- src/trader/marketdata/ (Phase 3 package; OP4, OP5):
  - ticktap.py (TickTap accumulators and dirty sets);
  - warm.py (WarmBooks: raw newest frame, lazy strict decode);
  - watch.py (WatchControl runtime: pins, priorities, churn budget);
  - oi_poll.py;
  - tape.py (TapeWriter, TapeView);
  - edits to subscriptions.py, ingest.py and the MarketView implementation.
- src/trader/adapters/binance/ (OP4, OP5): stream_names.py and parse_stream.py (new templates and strict decoders),
  scan_decode.py (scan-grade float decoders, used only by scout), market_endpoints.py and market_client.py (the D19 REST
  rows, after P4 R3).
- src/trader/sys/scout/ (OP8): main.py, streams.py, barstore.py (numpy float64 columns: 24 h of 1m bars, 30 days of 1h),
  link.py (scout.sock frames v1).
- src/trader/sys/service/scan_client.py (OP8): the core side of ScanFeed (a Unix-socket client), so trader.intel holds
  no network code.
- src/trader/intel/ (OP9, OP14): hotlane.py, regime.py (RegimeKeeper, BtcWatch), opp_engine.py
  (OppEngine), candidates.py (BrainCandidates), missed.py (MissedLedger, PathLabeller), views.py.
- src/trader/plans/ (NEW core package; "Filled in: Phase 10 (AR-P-10) and Phase 11 (AR-P-11)"):
  - book.py (PlanBook), armings.py (ArmingBook), trigger.py (TriggerEngine), fast_lane.py (FastLane), prepared.py
    (PreparedEntries), rules.py (RuleBook), latency.py (LatencyLedger), views.py;
  - Phase 11: exits.py (ExitEngine), review.py (ReviewDue).
- src/trader/sys/service/plans_wiring.py: the composition root, the only importer of trader.intel and trader.plans.
- src/trader/store/migrations/<next>_plans.sql and repos/plans_*.py: tables plan, plan_event, arming, surge,
  shortlist_change, scan_summary, regime_transition, rule_sim_fire, trigger_latency and manage_action. Append-only,
  single writer.
- trader.agent.brain (OP10, OP17, with the brain lead): DecisionV1 plan block, ArmingV1, ReviewV1, the arming cycle,
  quota purposes, CandidateSink and ReviewSink.
- P4 and P5 amendments (OP2, OP3; OP13 for the spare write connection).
- scripts/linux_gate.py: an append-only `perf` subcommand (OP13).
- deploy/router: the scout supervisor row and the uid 1004 account (OP8).

4.3 Interfaces consumed

| Source | Interface | State |
|---|---|---|
| Phase 3 | MarketView (symbol, book, verdict, global_verdict; REPO market_ports.py:639-670) | exists |
| Phase 3 | candles and CandleStore | exists |
| Phase 3 | ListingSource and UniverseChange | exists |
| Phase 3 | the clock offset estimator | exists |
| Phase 3 | new kinds, Volume24h, DepthFact, WatchControl, TickTap | OP4 |
| P4 | RiskGate.evaluate, dry_run, feasibility (H5-02, HA-01) | needed |
| P4 | TradeIntent with the AMENDMENT 3 authority fields | needed |
| P4 | RiskVerdict, ApprovedOrderIntent, reason codes | needed |
| P4 | Portfolio.metrics and cap_headroom (H5-12) | needed |
| P4 | m_regime and other downward factors (HA-04) | needed |
| P4 | risk.limits.fast.*, LOWER_BOUND depth, leverage preference | OP2 |
| P5 | IntentIntake (origin PLAN, OP3); ExecEngine.submit; ExecutionReport | needed |
| P5 | SymbolExecState (HO10-01); capacity facts (HO10-02) | needed |
| P5 | REDUCE, CLOSE, ADD, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER (HO11-01) | needed |
| P5 | trade state_ver, MANAGE events, exit-reason fields (HO11-02/03) | needed |
| P5 | the outbox events; Guard OUTAGE_POLICY HOLD_PROTECTED | needed |
| P5 | PaperVenue (E15); the RateGovernor lanes; the E19 real-kill harness | needed |
| Brain | DecisionV1 (B2) plus the plan block (handed now, HB-01) | needed |
| Brain | ArmingV1 and ReviewV1 (HB-02, OP10) | needed |
| Brain | the EvidencePack MarketFacts port; DiscussionEngine (B9) | needed |
| Brain | CallBudget (B7) with purposes; the AI-available fact (B17) | needed |
| Brain | RiskDryRun (B16); the brain journal ids dec_ and arm_ | needed |
| Learning | ParamSpec, RuleVersion rv_, DIRECTION_REGISTER, CellKey (LE2) | needed |
| Learning | AdaptView, adapt_set_id (LE5); DecayWatch and rule states (LE6) | needed |
| Learning | CfLedger and TrainingRecorder (LE4) | needed |
| Infrastructure | Store single writer and migrations; Audit; Bus outbox; Timers; AdminApi verbs on core.sock (P5 section 2) | needed |
| Infrastructure | the supervisor (Linux L9) | needed |

4.4 Interfaces handed to later phases
- Phase 12 (backtest):
  - the L0 modules (plan_vocab, plan_eval, arming coverage, rule_specs, scan_features, btc_state, regime_v1, surge,
    manage_eval) replay identically in trader_lab;
  - tape files (kline-all, forceOrder, OI, ratio and basis, hot aggTrade, hot depth20) with as_of and gap logs;
  - RULE_CATALOGUE with ParamSpecs.
- Phase 13 (paper): SIMULATION fire records feed LE9 SH-5; hot aggTrade tape for the queue model (HO13-03); SurgeRecords
  for slippage calibration.
- Phase 14 (learning): CF rows (MissReason kinds), TrainingExample context fields, regime v1 transitions for M§72
  calibration, the PUMP cell observations (LE8).
- Phase 15 (Strategy Lab): the card hypothesis rows and the SL-C1 retest schedule; lineage stage transitions through LE12.
- Phase 16 (Champion/Challenger): LineageStage CONTROLLED_LIVE and FULL_LIVE; every LIVE entry still needs an authority
  (P4 AMENDMENT 3).
- Phase 17 (portal): the read views of OP14 and OP18 (no balance field).
- Phase 18 (security): the scout account and socket permissions.
- Phase 19 (crash recovery): plan, arming and exit state in the kill drills.

====================================================================================================
5. STANDING LAWS FOR EVERY TASK, AND THE GATE
====================================================================================================

THE GATE:

    C:/Python314/python.exe -I scripts/linux_gate.py gate --label OP<n>

- It must be GREEN at the end of every task.
- Ledger-exact: while scripts/linux_ledger.json exists, the failure set must equal the ledger. No task adds an entry,
  and an entry that a task's change makes pass is deleted in the same task.
- arm64 leg:

      C:/Python314/python.exe -I scripts/linux_gate.py arm64

  - required for every task marked "arm64": anything that touches decoders, the trigger or management core, scout,
    transport or the determinism hashes;
  - the task appends its golden and determinism files to ARM64_SPOT_TESTS (no property file there);
  - the arm64 leg is emulated (QEMU on WSL2), so it proves bytes and operation counts, never wall time.
- perf (from OP13): `linux_gate.py perf --label OP<n>` in one container with nothing in parallel, for tasks marked "perf".

Laws:
- L1 No product code outside a task's file list. No edit to docs/spec. A docs/*.md edit only where the task names it.
- L2 Every new configuration key is class H with AI reach NEVER.
  - User-owned hard limits live under risk.limits.* (HUMAN rows only, part of the hashed set, bound at M§77).
  - Strategy parameters are ParamSpecs (Decimal lo, hi, step, default, direction when raised, frequency proxy), with a
    direction-register entry; learning may move them only inside their bounds through LE governance.
  - No AI tool reads or writes any of them.
  - No benchmark (bench.*), balance, target or goal field reaches a score, shortlist, cadence, plan, arming or size
    (P7-style invariance property in OP9 and OP11).
- L3 Nothing trades without the brains.
  - Every risk-increasing intent of an AI book carries a valid authority (P4 AMENDMENT 3).
  - REDUCE, CLOSE, tightening and CANCEL_ENTRY never wait for a brain, data, a trip or an arming.
- L4 One path for risk: TradeIntent, then RiskGate.evaluate (fresh at fire), then IntentIntake origin PLAN, then
  ExecEngine.dispatch.
  - No Phase 10-11 module imports the trade face, VenueWrites or trader.risk internals (contracts AR-P-10-*).
  - No brain call sits between a frame and dispatch (spy test).
- L5 Read-only towards the exchange.
  - Phases 10-11 send orders only through the P5 order manager. Until GO LIVE they go only to PaperVenue or SimExchange
    (ai.book PAPER).
  - A transport spy asserts zero non-GET requests to Binance hosts in every Phase 10-11 test, except the P5 write-path
    tests that OP3 and OP13 amend.
  - LIVE stays locked by the software live lock (phase gates 1-19).
- L6 Event-driven only (M§61): timers on the Timers deadline heap, no sleep loop (TID251 static rule). The exchange-
  corrected clock is injected; never a host clock in decision code.
- L7 Determinism.
  - Every golden's decision list is hashed. The pinned hash must match in leg A, leg B and arm64, and under
    PYTHONHASHSEED 0 and 4242 subprocesses.
  - Sorted iteration; ties broken by symbol string.
- L8 Exactly THREE new property files in Phases 10-11:
  - tests/unit/trigger/test_trigger_properties.py (OP6, OP11);
  - tests/unit/scanner/test_scanner_properties.py (OP7, OP9);
  - tests/unit/position/test_position_properties.py (OP15, OP16).
  Each takes at most 3 s at the dev profile and holds properties only, with no @settings(max_examples). Stateful
  machines set only stateful_step_count (at least 15).
- L9 NAMED-SEQUENCE LAW (LIVE finding C-12): every safety mutation is killed by a deterministic named test or golden,
  never only by a Hypothesis property.
- L10 Oracles.
  - Expected golden files come from independent reference implementations under tests/ (a Fraction re-evaluator, a
    Fraction ranker, Binance's own liquidation formula) and are checked in.
  - Never "blessed" from product output.
  - During every golden replay, SystemClock is monkeypatched to raise.
- L11 Fixtures.
  - Trimmed and gzipped, with a README naming the .cache source and the capture time.
  - Captured data is labelled CAPTURED; scripted data SYNTHETIC.
  - Budget: at most 3.5 MB gz for both phases.
  - Tests never read .cache.
- L12 Mutation discipline.
  - Each task runs its listed mutations with the host driver: back up the file, replace the text, run
    `linux_gate.py pytest --leg B -- <ids>`, restore, check the sha256.
  - Every mutation must be killed. A survivor gets a killing test in the same task.
  - The kill table goes in the hand-off.
- L13 No downloads of files or packages.
  - Public Binance REST GETs are allowed only through `linux_gate.py run` within the shared budget (at most 30 requests
    and 300 weight a minute on this IP while other jobs run).
  - No key; no signed request.
  - data.binance.vision files are not used in Phases 10-11 (Phase 12, file by file, per TRIAGE Q6).
- L14 Hot files are serialised by the lead: scope.py, test_tripwires.py, contracts.py, pyproject.toml, keys.py,
  registry.py, the Store migrations, ARM64_SPOT_TESTS. A task appends; it never rewrites another phase's rows.
- L15 Honesty.
  - Every model output is labelled UNCALIBRATED until M§72.
  - forceOrder is a SAMPLE; liquidation density a MODEL ESTIMATE; wall and cancel estimates ESTIMATE; the miniTicker or
    ticker 1 s volume delta APPROXIMATE; the 5 ms counterfactual ESTIMATE.
  - Hypothetical results never reach PnL, a balance or a gate.
- L16 No placeholder code (M§84, M§85). A task is done only with its tests, its mutations killed and the gate GREEN.

====================================================================================================
6. TASKS OP0..OP18 (engineers work one after another on the same tree; each leaves the gate GREEN)
====================================================================================================

6.0 Slotting, and WHAT CAN RUN IN PARALLEL (the user's question)

Preconditions in short: Phase 4 closed (R14), Phase 5 closed (E19), brain B17 (decisions reach PAPER), learning LE2,
LE4, LE5 and LE6 (records, CfLedger, AdaptView, DecayWatch). The exact need of each task is on its "Needs" line.

PARALLEL NOW. None of these touches the tree that Phase 4 is changing, or the brain worktree:

| Lane | What | Who | Cost |
|---|---|---|---|
| P0-1 M0 | Router benchmark (labelled read-only commands from the lead, no key, no order). Inside trader-vps: run .cache/p10-design/marketdata-feasibility/bench.py and wsbench.py (no network), then a 10-minute live soak of the stream plan of 4.1 (public streams only). Record CPU per process, loop-lag p99, RSS, wire bytes, the time from SUBSCRIBE to the first frame, the TCP+TLS handshake time to fapi, and how long an idle TLS connection to fapi survives (30 s, 60 s, 120 s). Replaces the UNVERIFIED 6-10x planning factor with a measured one. | the user runs it; the lead prepares the commands | about 30 min |
| P0-2 | Recorder fix: change the USD-M liquidation URL in /data/recorder/tape_recorder.py to wss://fstream.binance.com/market/ws/!forceOrder@arr; drop the legacy dstream /ws stream (one stream carries both venues), deduplicating on (st, s, T). First check the file sizes under /data/tape. | the user (a labelled command) | 5 min |
| P0-3 HB-01/HB-02 | Send sections 6.6 (vocabulary) and 6.10 (ArmingV1, ReviewV1) to the brain lead now, so that B2 builds the plan block and the arming schema to this vocabulary while Stage A is still open (C-07). | the lead | none |
| P0-4 HL-01 | Reserve TriggerEngine, PlanBook, ArmingBook, FastLane and ExitEngine in LATER_PHASE_CLASSES in the next hot-file edit that P4 or P5 makes anyway. Two words; it stops a competing implementation. | the lead | none |
| P0-5 | Scratch only (.cache/p10-design/fixtures/ and oracles/): trim the sibling capture into FX-1 (a 20 s full-universe window, 40-symbol 10-15 min windows); draft the FX-3 pump-shape DSL tables; write the Fraction reference oracles (trigger re-evaluator, ranker, the liquidation formula); fetch the FX-4 crash-day 1m klines and mark klines (2020-03-12, 2021-05-19, 2025-10-10; about 48 GET requests and 480 weight, paced at most 25 a minute). | an engineer, in scratch | 0.5-1 day |
| Lane E | Early pure code in a SEPARATE worktree from HEAD, NEW files only (no hot file): the L0 parts of OP6 (without intent_of_plan and without ParamSpec binding), OP7, and OP15 (without the P4 liquidation binding). Parameters are plain frozen dataclasses until OP12 and OP15 bind them to LE2 ParamSpecs. Gate label OPE<n> on that worktree. The lead merges it at the OP6 slot after P4 R2 and LE2 exist and re-runs the gate. | an engineer | 3-5 days of work saved later |
| OP4 early | OP4 touches only Phase 3 packages and their tests, not a P4 or P5 file. The lead may slot it between P4 and P5 tasks on the main tree. | engineer | — |

Only one gate runs comfortably on the laptop at a time (three containers per gate; SLOT_COUNT). A Lane E gate waits
for a free slot.

NOT in parallel: everything else. It edits hot files, or needs RiskGate, IntentIntake, B17, or the LE ports.

Dependency summary (earliest slot):

| Task | Needs |
|---|---|
| OP0 | P5 E19 (hot files); brain B12 merged, or the lead serialises; LE0 |
| OP1 | OP0 |
| OP2 | P4 R14, OP1 |
| OP3 | P5 E19, OP2 |
| OP4 | Phase 3 only (can be early) |
| OP5 | OP4, P4 R3 (market_client.py), P5 E11 (rate governor lanes) |
| OP6 | P4 R2 (TradeIntent), OP2, LE2; Lane E merge |
| OP7 | OP4, LE2; Lane E merge |
| OP8 | OP4, OP7, Linux L9 supervisor |
| OP9 | OP7, OP8, P4 R11, brain B16 |
| OP10 | B17, OP6, OP9, LE3 |
| OP11 | OP3, OP6, OP9, OP10, P5 E11-E13, LE5 |
| OP12 | OP11, LE5, LE6 |
| OP13 | OP12, M0 results |
| OP14 | OP11-OP13, LE4 |
| OP15 | P4 R4, OP6 |
| OP16 | OP15, OP11, P5 E12 |
| OP17 | OP16, OP10 |
| OP18 | OP16, OP17, P5 E19 |

Then the hardening round (section 7) and V.

------------------------------------------------------------------------
OP0  Guardrails before any Phase 10 code (size S)
------------------------------------------------------------------------
Needs: P5 E19 closed; brain B12 merged (or the lead serialises the hot files); LE0.

Files:
- tests/architecture/rules/scope.py:
  - _PHASE_10 = "ARCHITECTURE AR-P-10", _PHASE_11 = "ARCHITECTURE AR-P-11";
  - PHASE_10_PACKAGES = frozenset({"trader.intel", "trader.plans"}); PHASE_11_PACKAGES = frozenset() (Phase 11 appends
    modules to trader.plans);
  - PHASE_10_GRANTS = (), PHASE_11_GRANTS = ();
  - LATER_PHASE_CLASSES += TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine (unless HL-01 already added them).
- tests/architecture/test_tripwires.py: CODE_PACKAGES |= PHASE_10_PACKAGES. new_restricted_grants(<every earlier table>,
  P10+P11 grants) equals the pinned rows (empty now). Tests: every grant names an existing file and AR-P-10 or AR-P-11;
  the packages name Phase 10 in their docstrings; the P10 packages are disjoint from earlier tables; zero SCOPE-TRADE,
  CRED, PROC, URL or STREAM rows for Phases 10-11.
- tests/architecture/rules/contracts.py and pyproject.toml:
  - CORE_PACKAGES += "trader.plans";
  - the literal lists of AR-D-08-MD and AR-P-04-RISK (forbidden), AR-R-01-SQL and AR-B-01-VAULT (source) and
    AR-P-05-DISPATCH (forbidden += trader.plans, trader.intel) are updated in step;
  - new contracts, each with a ContractSpec and exactly one violating fixture:
    - AR-P-10-INTEL: forbidden; source trader.intel; forbidden (CORE_PACKAGES - {trader.intel}) | SATELLITES;
      allow_indirect_imports false; fixture trader/intel/leak.py "import trader.marketdata" (the hub arrives as L0
      ports);
    - AR-P-10-PLANS: the same shape for trader.plans; fixture "import trader.execution";
    - AR-P-10-ROOT-ONLY: forbidden {trader.intel, trader.plans} for every core and satellite package except
      trader.sys.service; fixture trader/agent/leak.py "import trader.plans".
  - Close the brain plan's NOT_YET_ENFORCED note ("the agent must not reach the trigger engine").
- NEW tests/architecture/test_plans_static.py. Fixture self-tests first, then the tree. Rules:
  - PLN-1: no network, process, random, secrets, uuid, numpy or scipy import in the L0 plan, arming, scan, regime,
    surge or manage modules;
  - PLN-2: no host-clock read;
  - PLN-3: no float in a price, quantity or money field (reuses MONEY_TOKENS); floats only in scan_features and the
    scout decoders, and only for names that are in an allow-list of dimensionless features;
  - PLN-4: PlanIntake.submit is called only in trader/plans/trigger.py (the single entry fire path; FastLane never
    dispatches) and exits.py (risk-reducing intents only);
  - PLN-5: TradeIntent is constructed only in trader_domain/plan_eval.py and manage_eval.py, besides the places P4, B16
    and P5 already allow;
  - PLN-6: trader.intel never calls the intake;
  - PLN-7: no "risk.limits", "bench", "promo." or "learn." write string in trader/intel or trader/plans;
  - PLN-8: PredicateKind, MissReason, ManageAction and ExitReason group B are pinned and append-only;
  - PLN-9: ManageAction has no risk-increasing member;
  - PLN-10: no import of trader.agent from trader.plans (two speeds).
  The rules are vacuous until their modules exist, and the fixtures prove they bite.
- NEW src/trader/plans/__init__.py: docstring only, "Plans, armings, trigger engine, fast lane, exit engine. Owner
  document: .cache/p10-design/PLAN.md. Filled in: Phase 10 (AR-P-10) and Phase 11 (AR-P-11)."
- docs/GLOSSARY.md:
  - 2.2 components: TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine, ReviewDue; "Engine" is code, "Manager"
    is an AI role;
  - 2.8 exit reasons, group B appends (section OP3);
  - 2.10 events (section OP3);
  - 2.13 ids pln_, srg_, shl_ (arm_ is the brain's).
- docs/ARCHITECTURE.md: AR-P-10 and AR-P-11 rows; the 11.2 amendment (K30).

Mutations: a grant for a missing file; trader.plans missing from CORE_PACKAGES; each new contract's fixture deleted.

Acceptance: OP0 GREEN; lint-imports shows the three new contracts KEPT, and each fixture is caught when planted.

Must NOT: write any product logic; add any restricted grant row.

------------------------------------------------------------------------
OP1  Universe and authority corrections; Phase 10-11 key namespaces (size S/M)
------------------------------------------------------------------------
Needs: OP0.

Files: src/trader/config/keys.py, registry.py; config/settings/defaults.export.toml;
tests/unit/config/test_registry.py, test_defaults.py, test_loader_fail_closed.py, test_properties.py,
test_export_and_scan.py (the lines that pin the old rows); src/trader/sys/preflight/facts.py:77 docstring.

Behaviour:
- universe.eligible.contract_types: the class C constant becomes every ContractType of the four families
  (PERPETUAL, TRADIFI_PERPETUAL, CURRENT_QUARTER, NEXT_QUARTER, and the COIN-M types as ContractType names them).
- universe.eligible.quote_assets: becomes "every quote asset of a TRADING row whose ContractFamily is known". The family
  decides, never the quote asset (contract_family.py docstring).
- universe.eligible.require_status: stays TRADING.
- universe.active_set:
  - becomes class H, HUMAN rows only, AI reach NEVER;
  - restrictable, optional; unset means every eligible pair;
  - the registry tool row set_active_universe and role RISK_GOVERNOR are removed;
  - a HUMAN restriction narrows scanning and entries; recording is never narrowed.
- Namespace rules (class H, AI reach NEVER) for scan.*, hot.*, warm.*, plans.*, arming.*, fast.*, manage.*, tape.* and
  oi.*. Each later task registers its own keys under them.
- The fixture test that "the governor may write the active set" becomes its refusal test.

Tests:
- registry pins: AiReach.NEVER on every new key;
- built from the captured exchangeInfo fixtures, the eligible set equals every TRADING row with a known family (823 on
  the 2026-10-15 capture, pinned only in that fixture);
- a new listing appears after a refresh;
- a static scan finds no symbol literal in trader/intel, trader/plans or scout.

Mutations: the old USDT-only constant restored; active_set writable by an AI role; a family classified by quote asset.

Acceptance: OP1 GREEN.

Must NOT: change any risk.limits.* meaning; add an AI tool.

------------------------------------------------------------------------
OP2  Phase 4 amendments for Phases 10-11 (size M; arm64)
------------------------------------------------------------------------
Needs: P4 R14 closed; OP1.

Files:
- src/trader_domain/risk_intent.py, risk_limits.py, risk_codes (wherever R2 put them), the R9 decide() and R10 gate
  modules, the R3 input ports;
- tests/unit/risk/ (new example and golden files; properties are added to P4's existing property files, no new file).

Behaviour (append-only; existing limits and codes keep their meaning):
1. TradeIntent gains recorded fields. They are NOT in the ti_ hash; trigger_ref already is.
   - lineage_id
   - plan_id
   - budget_class {NORMAL, FAST}, which core derives: authority_kind ARMING gives FAST (K38); PLAN gives NORMAL
   - authority_size_factor: a Decimal in (0, 1]
   - not_after_utc_ns = min(plan valid_until, authority valid_until)
   - fire_ref_price (decimal string)
   - adapt_set_id (if LE5 has not added it)
2. User-owned hard limits. Class H, HUMAN rows only, AI NEVER, in the hashed limit set, bound at M§77, labelled
   LIMIT_LABEL, all from brain AMENDMENT 4:

   | Key | Default | Range |
   |---|---|---|
   | risk.limits.fast.risk_fraction_of_normal | 0.5 | (0, 1] |
   | risk.limits.fast.max_open_positions | 2 | 0..6, and at most max_open_positions |
   | risk.limits.fast.daily_loss_fraction | 0.005 | (0, risk.limits.daily_loss_fraction] |

   tighter_or_equal: smaller is tighter for all three.
3. decide() clip chain:
   - the effective risk fraction is multiplied by authority_size_factor (always);
   - for FAST it is also multiplied by risk.limits.fast.risk_fraction_of_normal;
   - the result can only shrink.
4. Gates, risk-increasing FAST intents only:
   - RISK.FAST_POSITIONS_MAX when open FAST positions >= the limit;
   - RISK.FAST_DAILY_LOSS when the book's realised FAST loss today (UTC, exchange clock) >= the limit x day-start
     equity. It holds until the next UTC day.
   - The KillSwitch-style event FAST_BUDGET_EXHAUSTED goes to the outbox.
   - New codes are appended to the pinned list and to GLOSSARY 2.12.
5. Depth input:
   - R3 accepts DepthFact {value_usd, coverage_bps, exact, as_of}.
   - With exact = false the value is a LOWER BOUND and feeds the max_notional_share_of_depth cap unchanged (the cap can
     only be smaller than with the true depth).
   - Age at most data.max_age_ms.partial_depth (new, 1000 ms); older is RISK.LIQUIDITY_UNKNOWN.
   - (Q3: the user may refuse; then only exact books count, and warm pairs must go hot first.)
6. choose_leverage: for budget_class FAST only, when the symbol's current isolated leverage L_cur (AccountReader) lies
   in [L*, L_hi], choose L_cur. No settings write is then needed at fire. Every limit holds by definition of L* and
   L_hi (Q10).
7. P4 R10's AI_UNAVAILABLE gate is UNCHANGED (K1).

Tests:
- Properties added to P4's existing files:
  - FAST approved risk <= 0.5 x the NORMAL approved risk for the same inputs;
  - an approval with authority_size_factor f <= 1 is never larger than with 1;
  - LOWER_BOUND metamorphic: for any true depth D >= the lower bound d, approved(d) <= approved(D);
  - the leverage preference never violates the liquidation requirement and never exceeds L_hi.
- Goldens at each boundary: count = limit - 1 and limit; daily loss at the cap minus 1E-8 and at the cap; UTC midnight
  on the exchange clock with a host-clock jump.
- Inverse property: every REDUCE, CLOSE and tightening is still APPROVED with the fast budget exhausted.

Mutations: the fast factor skipped; the count gate off by one (> against >=); the daily cap on the host clock; a lower
bound treated as exact-and-larger; L_cur accepted above L_hi; authority_size_factor > 1 accepted; FAST budget applied to
a REDUCE.

Acceptance: OP2 GREEN plus arm64 (the P4 golden and determinism files re-pinned only where the new recorded fields
change bytes, each with the reason in the hand-off).

Must NOT: change a P4 default value or code meaning; give AI any reach; touch the AI_UNAVAILABLE gate.

------------------------------------------------------------------------
OP3  Phase 5 amendments for Phases 10-11 (size M; arm64)
------------------------------------------------------------------------
Needs: P5 E19 closed; OP2.

Files: src/trader/execution/intake.py, dispatch.py, tools.py (E14), the P5 L0 vocabulary (exit reasons, events, origins);
src/trader/bus/outbox.py event names; tests/unit/execution/ (new example files; P5 property file 2 gains the invariants
below).

Behaviour:
1. IntentIntake gains the origin PLAN.
   - It is core-internal: a Python port, never tool.sock and never the 10-per-minute AI cap.
   - It is used by the TriggerEngine and FastLane.
   - Its own caps: plans.max_fires_per_10s and plans.max_inflight (OP11 keys).
   - A PLAN intent carries authority_ref; the journal writes a PLAN decision record linking pln_ (or arm_), dec_ (or the
     arming's discussion id), ti_, the verdict, orders, fills and the trade (HO9-03 style; never null, never mistaken
     for a direct AI decision).
2. tx1 refuses an intent with now_exch >= not_after_utc_ns: NOT_SENT with code PLAN_EXPIRED (a new EXEC code).
3. The E14 slippage reference (K26):
   - reference = the best opposite price of the freshest strict top for the symbol, age at most
     exec.entry.max_touch_age_ms (new, 250, class H); otherwise NTC market-data stale, nothing sent;
   - the effective cap = min(reference x (1 +/- bps/10^4), the intent's plan entry bound);
   - unchanged: never applied to reduce-only, protective or emergency orders.
4. The manual lock covers every non-MANUAL origin, PLAN included (CR-P5-01).
5. Exit reasons, group B (code-executed), append-only, each mapped to an M§23 category:

   | Reason | M§23 category |
   |---|---|
   | TIME_STOP_HIT | MOMENTUM_EXHAUSTION |
   | PLAN_INVALIDATED | THESIS_INVALIDATED |
   | FUNDING_AVOIDANCE | RISK_INCREASE |
   | CLUSTER_DRIFT_REDUCE | PORTFOLIO_RISK |
   | TRADFI_SESSION_CLOSE | LIQUIDITY_CHANGE |
   | BTC_SHOCK_TIGHTEN | RISK_INCREASE; a stop move only, recorded on the move and never a close reason |

6. Outbox events, appended to the M§61 list: SURGE_DETECTED, SHORTLIST_CHANGED, PLAN_CREATED, PLAN_ARMED,
   PLAN_TRIGGERED, PLAN_EXPIRED, PLAN_INVALIDATED, ARMING_CHANGED, FAST_BUDGET_EXHAUSTED, MANAGE_ACTION.
   OPPORTUNITY_DETECTED and REGIME_CHANGED exist already.
7. P5 AMENDMENT 2's dispatch refusal without authority stays.

Tests:
- an intake origin golden per origin;
- the refusal at not_after exactly (now = not_after gives NOT_SENT; not_after - 1 ns is sent);
- a cap reference from a stale touch gives NTC;
- a cap from the touch, never from the signal price (a scripted pump where the signal price is 2% below the touch);
- the manual lock refuses PLAN;
- exit-reason enum pins;
- PLAN intents never pass through tool.sock (spy).

Mutations: the cap from fire_ref_price instead of the touch; not_after inclusive; the PLAN origin allowed through
tool.sock; the manual lock skipped for PLAN; an exit reason renamed.

Acceptance: OP3 GREEN plus arm64.

Must NOT: weaken the fresh-connection rule (that is OP13); raise any cap; touch Guard.

------------------------------------------------------------------------
OP4  Data extension, stream side: new kinds, MarketView facts, warm and hot tiers, watch control (size L; arm64)
------------------------------------------------------------------------
Needs: Phase 3 only. It touches no P4 or P5 file, so the lead may slot it early.

Files:
- L0: src/trader_domain/market_models.py and market_ports.py (appends);
- adapters: src/trader/adapters/binance/stream_names.py, parse_stream.py, NEW scan_decode.py;
- hub: src/trader/marketdata/subscriptions.py, ingest.py, the MarketView implementation; NEW ticktap.py, warm.py,
  watch.py;
- tests: tests/unit/binance_market/*, tests/unit/marketdata/*, tests/integration/marketdata/*, and the re-pointed lines
  listed below.

Behaviour:
- StreamKind appends:
  - ALL_TICKERS (!ticker@arr, /market; replaces the idea of !miniTicker@arr, being a superset with trade ids F and L);
  - ALL_LIQUIDATIONS (!forceOrder@arr, /market; st and ps are read inside "o"; quality SAMPLE);
  - AGG_TRADE (<s>@aggTrade, /market);
  - PARTIAL_DEPTH (<s>@depth20@500ms and @100ms, /public).
  KLINE exists already.
- Strict decoders for core: Decimal, pydantic, as in Phase 3.
- Scan-grade decoders (scan_decode.py, used only by scout): json.loads plus float for dimensionless fields only. They
  never produce a value that a RiskGate input or an order reads.
- MarketView gains:
  - volume_24h_quote(symbol): from the !ticker@arr q field; for COIN-M, the q base volume times contract size converted
    to USD at the mark; as_of; UNKNOWN when stale (data.max_age_ms.volume_24h, new, 5000);
  - depth_fact(symbol, side, bps = 50): EXACT when a judged local book extends beyond 50 bps; otherwise a LOWER_BOUND
    from the local book or from a warm or hot partial snapshot;
  - onboard_date(symbol);
  - top(symbol) strict, with exchange E and receive stamps.
- WarmBooks:
  - entry-eligible pairs (P4 AMENDMENT 1 volume floor, recomputed every 5 min from tier C) subscribe
    <s>@depth20@500ms on one /public connection;
  - the newest raw frame is kept per symbol, with its E and receive stamps;
  - strict decoding happens only on demand (depth_fact, top);
  - frames older than data.max_age_ms.partial_depth are UNKNOWN.
- Hot lane plumbing: WatchControl.watch(symbol, priority, reason) and unwatch().
  - Priority order: PIN_HELD > PIN_PLAN > PIN_USER (book.watch_symbols) > REFERENCE > HOT_ALARM > HOT_RANK.
  - The streams are <s>@bookTicker, <s>@depth20@100ms, <s>@aggTrade and <s>@kline_1m.
  - A diff LocalBook is kept only for PIN_HELD and PIN_PLAN, at most book.max_symbols.
  - Churn budget: at most hot.max_adds_per_s additions a second; the Phase 3 control spacing (4 frames a second, 50
    names) is unchanged.
  - A held or pinned symbol is never unwatched.
  - The plan is re-checked by StreamCatalog.plan_frames: at most 900 streams per connection; never partly subscribed.
- TickTap:
  - one accumulator per (symbol, kind): last value, cumulative taker buy and sell quote, count, max and min since the
    last drain, stamps, and a dirty set per lane;
  - conflation by stream-name prefix before JSON parsing, so that at most one strict decode happens per hot symbol per
    plans.fast.coalesce_ms;
  - memory bounded by the universe; the hub never waits (Phase 3 G13).
- book.max_symbols default 25 -> 40 (HUMAN key, bound 100 unchanged; Q5).
- Re-pointed test lines (the "unknown or refused" examples move to genuinely unread kinds, such as an unknown asset-index
  array or a continuous kline):
  - tests/unit/binance_market/test_parse_stream.py:379-387 and :412;
  - test_parse_stream_rejections.py:694, :717, :865 and :922;
  - test_stream_names.py:357, :361-362, :367 and :607;
  - tests/unit/domain/test_market_ports.py:119 and :204-206;
  - tests/unit/marketdata/test_ingest.py:365;
  - test_supervisor_core.py:345;
  - tests/integration/marketdata/test_recordings.py:437-438.
  tests/unit/binance_read/test_scope_law.py:271-273 must NOT change: forceOrders and allForceOrders are SIGNED
  endpoints and stay refused.

Keys (class H, AI NEVER):

| Key | Default | Range |
|---|---|---|
| hot.max_symbols | 40 | 1..100 |
| hot.max_adds_per_s | 4 | |
| hot.rank_enter | 30 | |
| hot.rank_leave | 60 | |
| hot.leave_after_s | 120 | |
| hot.alarm_enter | true | |
| warm.enabled | true | |
| warm.depth_speed_ms | 500 | {100, 250, 500} |
| data.max_age_ms.partial_depth | 1000 | |
| data.max_age_ms.volume_24h | 5000 | |

Tests:
- catalog and route goldens for every new kind;
- decoders on FX-1 captured frames: a COIN-M row (st 2) is present in the ticker and mark arrays; forceOrder st and ps
  are read from "o";
- DepthFact goldens: an exact book; a book ending inside 50 bps gives LOWER_BOUND; a stale warm frame gives UNKNOWN;
- COIN-M 24 h volume conversion against a hand-computed oracle;
- watch priorities: a held symbol survives every shed; a 41st request evicts the lowest HOT_RANK;
- the churn budget;
- more than 900 streams is refused whole;
- scan-grade decoders are unreachable from core: a static rule PLN-11 in tests/architecture/test_plans_static.py (with a
  fixture) says trader.adapters.binance.scan_decode is imported only by trader.sys.scout (from OP8) and by tests. If
  OP4 runs before OP0, OP4 creates that file with this one rule and OP0 extends it.

Mutations: a lower bound reported EXACT; a held symbol unwatched; the 900 cap off by one; a stale warm frame used; st
read at the top level; a COIN-M volume left in coin units.

Acceptance: OP4 GREEN plus arm64 (decoder and DepthFact goldens).

Must NOT: name aggTrades, forceOrders, allForceOrders or /futures/data in BinanceAdapter; subscribe any /private stream;
change a Phase 3 verdict threshold.

------------------------------------------------------------------------
OP5  Data extension, REST polls and the tape (size M; arm64)
------------------------------------------------------------------------
Needs: OP4; P4 R3 (it edits market_client.py); P5 E11 (RateGovernor lanes).

Files: src/trader/adapters/binance/market_endpoints.py and market_client.py (the D19 rows); NEW
src/trader/marketdata/oi_poll.py and tape.py; tests.

Behaviour:
- REST rows (keyless, GET):

  | Endpoint | Weight | Notes |
  |---|---|---|
  | /fapi/v1/openInterest | 1 | |
  | /futures/data/openInterestHist | 0 | shares 1000 per 5 min per IP |
  | /futures/data/takerlongshortRatio | 0 | same |
  | /futures/data/basis | 0 | same |
  | /fapi/v1/fundingInfo | 0 | shares 500 per 5 min with fundingRate |
  | dapi equivalents | as documented | where the documentation lists them; COIN-M OI otherwise UNVERIFIED and labelled |

  A counter per IP pool keeps a 20% reserve for the recorder until OP5 retires it.
- Poll plan: OI for hot and held symbols every 60 s (at most 45 a minute); openInterestHist 5m for eligible symbols every
  300 s; the rest every 1800 s; fundingInfo hourly.
- RateGovernor: polls run on the DATA lane only. A 429 stops non-essential polls first; a 418 stops everything except
  what P5 allows.
- TapeWriter (one class, two instances):
  - core: /data/tape/core/ holds the merged forceOrder (one subscription, dedupe (st, s, T)), OI, ratio and basis 5m,
    hot aggTrade, and hot depth20@500ms for at most tape.hot_depth_symbols;
  - scout: /data/tape/scout/ holds kline_1m for every pair;
  - JSONL per day, finished days gzipped, gaps logged with exchange times, retention tape.retention_days.
- TapeView: as_of, quality and gaps. A feature whose tape is stale or has a logged gap in its window is WITHHELD
  (REQ-10-17).
- Retirement of the temporary /data/recorder: after a parity check (a user-run labelled command compares one day of both
  outputs), the lead asks the user to stop it.

Keys (class H, AI NEVER):

| Key | Default |
|---|---|
| oi.poll.hot_s | 60 |
| oi.hist.eligible_s | 300 |
| oi.hist.rest_s | 1800 |
| tape.enabled | true |
| tape.retention_days | 90 |
| tape.hot_depth_symbols | 10 |
| tape.aggtrade_hot | true |

Tests:
- a weight-ledger simulation over 24 h of the poll plan never exceeds the share;
- a 429 gives the priority order above;
- tape gap goldens;
- the stale-tape fixture withholds the feature;
- dedupe across the two hosts;
- no signed path (scope law).

Mutations: the openInterestHist counter not shared; the dedupe key without st; a gap not logged; a stale tape used.

Acceptance: OP5 GREEN plus arm64.

Must NOT: exceed rate.ip_weight_fraction; read any signed endpoint; write core.db from the tape writer.

------------------------------------------------------------------------
OP6  L0 trigger vocabulary (TV v1), armings and the evaluator (size L; arm64) [PROPERTY FILE 1]
------------------------------------------------------------------------
Needs: P4 R2 (TradeIntent types); OP2 (the recorded fields); LE2 (ParamSpec); the Lane E merge if it was used. If brain
B2 has already landed a plan form, OP6 migrates it into plan_vocab append-only, never as a fork (HB-01).

Files: src/trader_domain/plan_vocab.py, arming.py, plan_eval.py, plan_records.py, plan_ports.py; tests/unit/trigger/
(test_plan_vocab.py, test_arming.py, test_plan_eval_goldens.py, test_trigger_properties.py, support/streams.py (the FX-3
DSL), oracles/fraction_eval.py, data/ goldens).

6.6 THE VOCABULARY (handed to the brain lead now as HB-01)

Record. One flat, strict record, with every field required ("NONE" or 0 when unused), fitting B2's portable schema (no
oneOf, anyOf, $ref or pattern): {kind, symbol, source, tf, window_s, op, value, unit, ref}.
- source: LAST | MID | MARK | NONE.
- tf: 1m | 5m | 15m | 1h | 4h | 1d | NONE.
- window_s: one of {0, 1, 5, 10, 30, 60, 300, 900, 3600, 14400}.
- op: GE | LE | CROSS_UP | CROSS_DOWN | IS.
- value: a decimal STRING; a JSON number is refused (P4 D-26).
- unit: PRICE | BPS | SIGMA | RATIO | FRACTION | USD | SECONDS | STATE.
- ref: a state enum or NONE.
- A per-kind validator checks the required fields and the technical bounds (for example SIGMA in [0.5, 20]; a price on a
  tick and inside PERCENT_PRICE and ai.grounding.max_entry_deviation of mark).

Kinds (34, pinned and append-only):

| Group | Kinds |
|---|---|
| PRICE | P1 PRICE_CROSS (optional closed-bar confirm with filter max(k_f x ATR14_tf, 1 tick)); P2 PRICE_LEVEL; P3 RETURN (r_w = ln(P_t / P_{t-w}); z = r_w / (sigma_60 x sqrt(w/60)); sigma_60 from an EWMA, half-life 6 h, of squared non-overlapping 60 s returns, excluding the current minute; warm-up 720 samples); P4 HOUR_TO_DATE (exactly .cache/research/hour_close_momentum.py:features); P5 RANGE_POSITION |
| VOLUME AND FLOW | V1 VOLUME_RATIO (closed kline q exact; hot aggTrade exact; ticker-array delta APPROXIMATE); V2 TAKER_IMBALANCE (hot aggTrade, or the bar (2Q - q)/q); V3 BOOK_IMBALANCE (distance-weighted, label ESTIMATE until the T001/T005 spoof filter is validated); V4 SPREAD (strict hot top only, never !bookTicker); V5 DEPTH (DepthFact); V6 LIQ_FLOW (SAMPLE, lower bound); V7 OI_CHANGE (polled; its age is part of the fact) |
| DERIVATIVES | D1 FUNDING (predicted r from the mark array); D2 TIME_TO_FUNDING; D3 PREMIUM; D4 BASIS |
| CLOCK | C1 MINUTE_OF_HOUR; C2 HOUR_OF_DAY; C3 DAY_OF_WEEK; C4 TIME_TO_HOUR_CLOSE; C5 EVENT_WINDOW (static FOMC calendar now); C6 SESSION_STATE (TradFi) |
| STATE (evaluated at bar close, never per tick) | S1 BTC_SHOCK; S2 BTC_CALM; S3 REGIME_IS; S4 TREND_STATE; S5 DONCHIAN_BREAK; S6 RANGE_STATE; S7 COMPRESSION; S8 VOL_REGIME; S9 CHANGE_ALARM (gate only); S10 BREADTH; S11 LIQ_CLUSTER_DIST (MODEL ESTIMATE; context and invalidation only); S12 SURGE_ALARM (from scout, scan-grade; usable in ARM only, never in TRIGGER) |

Grammar:
- ARM: an ALL of at most 3 predicates. When TRUE, it opens a TRIGGER window of arm_window_s.
- TRIGGER: an ALL of at most 6 predicates, with at most one ANY group of at most 3.
- INVALIDATION: an ANY of at most 4.
- NOT is allowed only on S1, S3 and S9.
- Every TRIGGER holds at least one DATA price predicate (P1, P3, P4 or S5) on STRICT data.
- SAMPLE and ESTIMATE kinds are never the only market condition.
- max_entries = 1.
- valid_until (K39): brain plans 60..14,400 s after creation; code-rule instances at most the covering arming's
  valid_until.
- The stop, at most 3 take-profits and the trailing spec are fixed at creation, or as a code rule resolved at fire.
- The horizon (max_hold) and the invalidation are LOCKED at entry and may only tighten (card B8P02-37).

Semantics:
- Three-valued: TRUE, FALSE, UNKNOWN. UNKNOWN means a missing input, an input older than its max age, or incomplete
  warm-up.
  - In ARM or TRIGGER, UNKNOWN never fires.
  - In pre-entry INVALIDATION, UNKNOWN SUSPENDS (no dispatch until known).
  - After entry, UNKNOWN takes no action and is logged.
- Time is the exchange event time E on the exchange-corrected clock, never arrival time. A window reference is the last
  observation with E <= t - w, with no interpolation.
- Bar predicates read CLOSED bars only (kline x = true). A baseline uses bars before the evaluated bar. A multi-bar event
  is stamped at the close of the bar that completes it.
- Firing is EDGE-triggered: on the FALSE-to-TRUE transition of the whole conjunction after activation.
  - A plan activated while TRUE waits for FALSE first, so it never chases.
  - CROSS_* are relative to the side at activation.
  - The first event after a (re)subscribe or a gap never counts as a cross from an unknown side (MISSED_GAP).

Implicit guards, added by the evaluator and removable by no author:
- G1 DATA_OK: the Phase 3 SymbolVerdict, and the global verdict open.
- G2 EXEC_OK: SymbolExecState not frozen, quarantined, manual-locked, reduce-only, in the delivery cutoff or
  TradFi-closed.
- G3 FLAT_ON_SYMBOL (one-way mode).
- G4 now_exch < valid_until - plans.fire_margin_ms.
- G5 the AdaptView cell is not OFF.
- G6 BTC shock against the side (non-BTC symbols).
- G7 the P4 AMENDMENT 1 liquidity pre-check, using the SAME function as P4 and never a looser one.
- G8 cost gate: TP1 distance >= kappa x C_rt and C_rt <= 0.25 x d_stop.
  - kappa: ParamSpec 2..6, default 3, TIGHTEN when raised.
  - C_rt = fees in and out at the real commission rate + the book walk at the planned quantity on both sides
    + E[funding over max_hold] (PM-6).
- G9 AUTHORITY: coverage() gives a valid plan or arming for (lineage, symbol, side, now).
- G10 the timeframe and cost rule (K11).

6.6b ARMINGS (L0 side of brain AMENDMENT 4; the brain side is in OP10)
- ArmingSheet {arm_id, decided_at_exch, discussion_ref, entries[at most 32], excluded[at most 64], disarm_all}.
- ArmingEntry {lineage_id (from RULE_CATALOGUE), scope_kind GLOBAL|FAMILY|CLUSTER|SYMBOL, scope_value, state
  ARMED|DISARMED, sides LONG|SHORT|BOTH, size_factor in {0.25, 0.5, 0.75, 1.0} (decimal string), valid_minutes 5..60,
  rationale_code}.
- ExcludedSymbol {symbol, reason}.
- valid_until = decided_at_exch + valid_minutes, at most arming.max_valid_s.
- coverage():
  - the newest sheet per (lineage, scope) wins;
  - DISARMED or disarm_all wins over any ARMED;
  - an exclusion wins over any scope;
  - SYMBOL beats CLUSTER, which beats FAMILY, which beats GLOBAL for the size factor (the smallest factor of all
    matching entries is used);
  - valid_until is EXCLUSIVE;
  - an unknown lineage id gives NotCovered;
  - the result names the arm_id, its valid_until, its scope and the factor, which become the P4 authority fields.

intent_of_plan:
- book from the plan (PAPER until GO LIVE);
- strategy_version_id rv_ (LE2), or the brain plan-family version;
- decision_id dec_ or arm_;
- opportunity_id;
- trade_ref = plan_id;
- trigger_ref = pln_<id>#<occurrence>, inside the ti_ hash, so a replay is RISK.DUPLICATE_INTENT (M§21);
- order_kind LIMIT; TIF IOC (GTX only in PAPER and SIMULATION, U2);
- sizing RISK_FRACTION (the ParamSpec default risk fraction; the rule never sizes beyond it);
- protection; invalidation_price; timeframe;
- the authority fields; not_after; fire_ref_price; evidence_refs (plan hash, pack hash).

Tests:
- Goldens G-T01..G-T10, each against the Fraction oracle and pinned by hash:
  - G-T01: PRICE_CROSS with VOLUME_RATIO on captured BTC fires once;
  - G-T02: BTC shock gives SKIP, while a reduce passes;
  - G-T03: late arrival (E before valid_until, receipt after) gives no fire;
  - G-T04: clock skew (receipt before E, E exactly at valid_until) gives no fire;
  - G-T05: FUNDING across a funding time;
  - G-T06: TIME_WINDOW, start inclusive and end exclusive;
  - G-T07: SPREAD on a thin pair;
  - G-T08: gap then reconnect gives MISSED_GAP;
  - G-T09: a calm 20k-event window with 50 plans gives exactly the oracle's fires;
  - G-T10: the Phase 3 weekend.json.gz through the real Replay.
- Named sequences (L0 part):
  - T-SEQ-05: a backward clock step after expiry; the plan stays expired;
  - T-SEQ-06: an UNKNOWN clock offset gives SKIP;
  - T-SEQ-07: invalidation and entry in the same event; invalidation wins;
  - T-SEQ-09: an OFF cell gives 0 intents, with rv_ and adapt_set_id stamped;
  - T-SEQ-11: a free-text or unknown kind is refused.
- Arming goldens: DISARM wins; expiry exclusive; an exclusion beats GLOBAL; the smallest factor; an unknown lineage.
- PROPERTY FILE 1 (L0 properties):
  - TP-1: no FIRE at or after valid_until;
  - TP-4: determinism;
  - TP-5: events of unrelated symbols change nothing; BTC events affect only plans with a BTC predicate;
  - TP-6: removing a plan never creates a fire;
  - TP-7: no coverage means no intent;
  - TP-8: UNKNOWN never fires;
  - TP-9: perturbing events after t never changes the value at t (no look-ahead).

Mutations: M10-01 valid_until <=; M10-02 receipt check removed; M10-03 E check removed; M10-04 expired not sticky;
M10-09 max_entries ignored; M10-10 cross from an unknown side; M10-11 UNKNOWN as PASS; M10-12 BTC filter on alt longs
skipped or applied to reduces; M10-13 invalidation after entry; M10-14 OFF ignored; M10-15 free text accepted; M10-18
sort removed; M10-19 Decimal to float; arming expiry inclusive; DISARM ignored; size_factor > 1 accepted; exclusion
ignored; edge turned into level; a forming bar read.

Acceptance: OP6 GREEN plus arm64 (goldens and determinism); property file 1 at most 3 s at dev.

Must NOT: read a clock; import trader.*; use a float for any price; accept free text anywhere in a plan or arming.

------------------------------------------------------------------------
OP7  L0 scan features, BTC state, surges, regime v1, ranking (size L; arm64) [PROPERTY FILE 2]
------------------------------------------------------------------------
Needs: OP4 (event models); LE2 (ParamSpec binding); the Lane E merge if it was used.

Files: src/trader_domain/scan_vocab.py, scan_features.py, btc_state.py, surge.py, regime_v1.py, scan_rank.py;
tests/unit/scanner/ (goldens, oracles/ranker.py, test_scanner_properties.py). scan_vocab.MissReason holds the FULL closed
list of OP14 from this task on (pinned and append-only; PLN-8), so that every later task records with it.

Behaviour:
- Features (dimensionless; O(1) per message; running sums; recomputed at minute or bar boundaries, never a per-event
  pstdev).
  - From kline pushes:
    - c and E; a 1 s price ring of 900 s;
    - r_d for 1, 5 and 60 s; 5 m and 15 m from closed bars;
    - intra-minute increments dq, dQ (taker buy) and dn, reset at x = true;
    - VR_5s = vol(5 s) / the mean 5 s vol of the last 60 min;
    - VR_60 = vol(60 s) / the median 1m vol of the last 60 bars;
    - TI_60 = (2 dQ_60 - dq_60) / dq_60;
    - sigma_1m = EWMA of 1m log returns; z_5s = r_5s / (sigma_1m x sqrt(5/60)).
  - From the ticker array: q24 (COIN-M converted) and trades per second from the L deltas.
  - From the mark array: basis_bps = (p/i - 1) x 1e4, funding r and its 1 h change, time to funding T - now.
  - From !bookTicker: a stale spread proxy, labelled, never an entry input.
  - From forceOrder: liquidation notional per side over 10 s and 60 s, labelled SAMPLE.
  - From OI: dOI over 5 m and 1 h.
  - Hot-only (strict): distance-weighted imbalance (T005, after the spoof flag), OFI and trade-flow imbalance (T027),
    impact coefficient (T085, can only tighten), VPIN (T028, defensive), footprint flags (T036).
  - Knowledge ADOPT cards routed to Phase 10 (REQ-10-25) are DATA features with zero weight until calibrated: VSA-P0,
    HS1-P01, NIS-C00, NIS-C01, NIS-C08, NIS-NA01, M2-36, M4-064, M7-32, B4-R01 = WYK-F01, B4-R04, B4-R05, B4-R46,
    W5-P01..P03, W5P1-11, WYK-F03, WYK-G03, B8-R05.
    - NIS-C02 and NIS-C07 are plan-validator vetoes for bar-close plans: rr_min 1.5, sd_max 2 ATR, k_loc 0.5 ATR. They
      never block exits and are logged as counterfactuals.
    - B8-R06: skip when the structural stop exceeds the risk budget; never resize up.
    - NIS-C09 (the last-seconds push) needs hot aggTrade and is a flag only.
- BtcState (ParamSpecs; thresholds fitted out of sample in Phase 12, then compared with a random veto at the same rate):
  - z = ln(M_t / M_{t-w}) / (sigma_1m x sqrt(w/60)) on the BTCUSDT mid, w in {60, 300} s;
  - sigma_1m = the EWMA std of closed 1m returns, half-life 360 min, at least 1440 bars;
  - SHOCK_DOWN when z <= -k_shock (default 4, range 3..6); SHOCK_UP when z >= +k_shock;
  - the latch holds for hold_s (default 900, 300..3600) after the last satisfaction;
  - CALM when |z_300| <= 1.5 and |z_3600| <= 2 and sigma_now / sigma_ref <= 1.3; NORMAL otherwise;
  - SHOCK_DOWN vetoes new non-BTC longs; SHOCK_UP vetoes new non-BTC shorts (Q8); neither ever blocks REDUCE, CLOSE or a
    tightening.
- SurgeDetector:
  - an ALARM when z_60 >= k_alarm (default 6) and VR_60 >= m_alarm (default 5);
  - a SurgeRecord is opened for every |r_60s| >= learn.shadow.pump_sigma (6) sigma AND |r_60s| >= 4 x C_rt_est of the
    pair, on ANY pair (the catch-rate denominator);
  - fields: symbol, tier at detection, first qualifying E and T, receipt on the corrected clock with offset uncertainty,
    detection, promote, first hot frame, send, ack and first-fill times, fill VWAP, slippage against the detect price and
    against the E price, TRADED or SKIPPED with its MissReason, path marks (filled later by OP14).
- Regime v1:
  - groups per K13;
  - 1h closes, plus 15m closes for EVENT and STRESS;
  - inputs: ER10, ADX14, z24, Donchian position, sigma ratio, liquidation flow, BTC state, spread blow-out, the calendar,
    the hour-of-week volume percentile;
  - a membership score in [0, 1] per group (UNCALIBRATED; K12);
  - LE8 hysteresis: enter at >= 0.70 for 3 closed bars, exit at <= 0.40, minimum dwell 4 h;
  - more than 3 flips in 7 days locks the scope to UNKNOWN for 7 days (REGIME_UNSTABLE);
  - classifier_version hash; stored states never relabelled;
  - regime v0 (brain B3) is kept.
- Ranking:
  - attention_score: M§15 components EV, RR, liquidity, volatility, regime, execution quality, setup history, funding,
    OI, volume, correlation, current exposure, probability of invalidation.
    - A missing component is removed and flagged, never imputed positive.
    - The score is not a probability (UNCALIBRATED).
    - No bench or balance input.
  - select_hot: pins never shed; family quotas (crypto >= 14, TradFi <= 6 with session open, COIN-M <= 2, quarterly
    <= 2); enter on an alarm or 3 s in the top 30; leave after 120 s outside the top 60 with no plan and no position;
    churn cap.
  - brain_candidates:
    - deficit round-robin with family weights crypto 0.6, TradFi 0.25 (session open), COIN-M 0.1, quarterly 0.05; unused
      share rolls over;
    - at most 2 per sector (underlyingSubType) per pack;
    - dedupe 3600 s per symbol unless the side flips;
    - BTC not in shock against the side;
    - families whose margin asset has zero available balance consume no quota;
    - stable tie order (symbol string).

Tests:
- feature goldens on FX-1 against a float reference with explicit tolerances;
- a leakage canary on every feature: perturbing future data changes no past output;
- BtcState and regime goldens on FX-6 (the P4 raw 1h and 1d klines);
- the M§14 mapping table (every label maps to exactly one group or a tag; Unknown maps to UNKNOWN);
- family classification pinned through the Phase 3 ContractFamily on the captured exchangeInfo (the sibling probe's
  ad-hoc counts were wrong; test report SP-8).
- PROPERTY FILE 2:
  - SP-1: shortlist and hot set are subsets of eligible symbols and never contain excluded, frozen, quarantined,
    manual-locked, cooldown or closed-session symbols;
  - SP-2: family quotas hold and no family starves over a simulated day;
  - SP-3: determinism and row-permutation invariance;
  - SP-4: a higher score, all else equal, never removes a symbol;
  - SP-5: churn per minute bounded, at most 900 streams per connection;
  - SP-6: brain calls generated by candidates stay within the budget over a 24 h ManualClock schedule, and the fast path
    makes none;
  - SP-7: regime hysteresis and the flip budget;
  - SP-8: INSUFFICIENT_DATA never raises a score.

Mutations: M10-20 family quota removed; M10-21 dict-order ties; M10-22 excluded symbol shortlisted; M10-23 BTC calm and
shock inverted; M10-24 hysteresis removed; M10-25 a stale row treated as fresh; M10-26 candidates above quota; M10-27
over 900 streams; M10-28 an unchanged symbol dropped instead of carried with its age; M10-45 0.70 changed to 0.69;
M10-46 3 bars changed to 2; M10-47 dwell ignored; M10-48 flip budget off; M10-49 forming bar used; a missing component
imputed as 1.

Acceptance: OP7 GREEN plus arm64; property file 2 at most 3 s at dev.

Must NOT: hold a money value; use numpy in L0; read a clock.

------------------------------------------------------------------------
OP8  The scout service: the universe scan in a keyless process (size L; arm64; container)
------------------------------------------------------------------------
Needs: OP4 and OP7; the Linux L9 supervisor in the image.

Files:
- NEW src/trader/sys/scout/: __init__.py (docstring: Phase 10, keyless, public data only), main.py, streams.py,
  barstore.py, link.py.
- NEW src/trader/sys/service/scan_client.py: the core side of ScanFeed, a Unix-socket client. trader.intel stays free of
  network code.
- deploy/router: a supervisor table row for scout; useradd scout uid 1004 (nologin, password '*'); a group scoutlink
  holding scout and core only; run_dir/scout.sock with mode 0660.
- scope.py: exact SCOPE-NET rows for scout/link.py (Unix server) and sys/service/scan_client.py (Unix client); a package
  table row for trader.sys.scout.
- A new contract AR-P-10-SCOUT: trader.sys.scout is forbidden trader.store, trader.execution, trader.risk, trader.agent,
  the vault and the signing modules. Fixture "import trader.store".
- ARM64_SPOT_TESTS += the scout decode and link-framing goldens.
- Tests: tests/unit/scout/* and tests/integration/scout/*.

Behaviour:
- Subscriptions: tier U of 4.1.
  - kline_1m shards are built by the Phase 3 StreamCatalog, at most scan.shard_max_streams each.
  - A shard is re-planned whole on a UniverseChange, never partly subscribed.
  - Each shard's canary is its busiest pair.
  - A silent shard drops its pairs to the 1 s array view, labelled DEGRADED, until it reconnects.
- Decoding is scan-grade only (scan_decode). The L0 features, SurgeDetector, breadth and the BTC inputs come from OP7.
- Bar store:
  - numpy float64 columns; 24 h of 1m bars for every pair (about 95 MB) and 30 days of 1h bars;
  - persisted to /data/state/scout/ every 15 min and at a clean stop;
  - after a restart: load, then fill the gaps by keyless REST klines at scan.warmup.weight_per_min;
  - scout reads X-MBX-USED-WEIGHT-1M and backs off above scan.ip_weight_backoff_fraction of 2400;
  - features are INSUFFICIENT_DATA until warm.
- link.py: one-way frames from scout to core; core never sends an instruction.
  - Each frame: a 4-byte length, then canonical JSON v1 {kind, seq, as_of_exch_ms, body}.
  - SCAN_SNAPSHOT at 1 Hz: the top scan.top_n by attention with their components and coverage, per-family stats,
    breadth, and the minimal per-symbol facts the candidates need.
  - SURGE_ALARM: immediate, with the scan-grade feature values and the kline E and T.
  - HEALTH: shard states and warm-up progress.
  - Core checks seq continuity and age. A snapshot older than scan.snapshot.max_age_ms, or a seq gap, gives DEGRADED_SCAN.
- scan.placement:
  - CORE runs the same engine in-process. This is used by the tests and as the fallback if M0 shows headroom.
  - SCOUT is the default.
- Failure: a scout crash never stops core. The hot lane, pins, plans and exits continue; the universe view is DEGRADED;
  misses record SCOUT_DOWN; the supervisor restarts scout with backoff.

Keys:

| Key | Default |
|---|---|
| scan.placement | SCOUT |
| scan.kline_all.enabled | true |
| scan.shard_max_streams | 450 (at most 900) |
| scan.snapshot_hz | 1 |
| scan.top_n | 60 |
| scan.snapshot.max_age_ms | 3000 |
| scan.warmup.weight_per_min | 300 |
| scan.ip_weight_backoff_fraction | 0.6 |

Tests:
- shard planning goldens, including listing growth and the 900 cap;
- framing goldens (canonical bytes; a seq gap or a stale frame gives DEGRADED);
- a scout kill and restart: core goes DEGRADED, then recovers, with SCOUT_DOWN misses recorded;
- container test: scout's environ, cmdline and open files hold no key and no vault path (like Linux L9 C2), and scout
  cannot open core.sock;
- transport spy: only GET and WebSocket SUBSCRIBE;
- the bar store stays at most 400 MB at 1000 pairs.

Mutations: scout reads the vault path; a shard above the cap; a stale snapshot accepted; a seq gap ignored; scout
imports trader.store (the contract fixture).

Acceptance: OP8 GREEN plus arm64 plus container. After the deploy, the user runs a labelled router soak (CPU and RSS of
scout and core, core loop-lag p99). Its numbers replace the estimates of section 8 in the hand-off.

Must NOT: hold or read a key; open core.sock; write core.db; evaluate, place or forward an order.

------------------------------------------------------------------------
OP9  Core intel: hot lane, regime keeper, BTC watch, OppEngine, brain candidates (size L)
------------------------------------------------------------------------
Needs: OP7 and OP8; P4 R11 (feasibility, dry_run); brain B16.

Files:
- NEW src/trader/intel/hotlane.py, regime.py, opp_engine.py, candidates.py; views.py (first part);
- store repos and the migration part for scan_summary, shortlist_change and regime_transition;
- sys/service/plans_wiring.py (first part);
- tests/unit/intel/*;
- scope: SCOPE-LATER row for class OppEngine in src/trader/intel/opp_engine.py ("ARCHITECTURE AR-P-10", GLOSSARY 2.2,
  MARKET_INTELLIGENCE section 9).

Behaviour:
- HotLane:
  - inputs: ScanSnapshot, SurgeAlarm, and the pins (open positions from AccountReader; admitted plans from PlanBook once
    OP11 wires it; BTCUSDT and ETHUSDT; book.watch_symbols);
  - computes select_hot (L0) and drives WatchControl;
  - journals SHORTLIST_CHANGED;
  - never sheds a pin.
- RegimeKeeper:
  - regime v1 for held and hot symbols (strict bars) and for the market scope (BTC and scout breadth);
  - regime v0 stays for brain scoring;
  - emits REGIME_CHANGED, which wakes MANAGE for held symbols (REQ-10-38) and requests an arming refresh (OP10);
  - degradation reaches the downward m_regime only through AdaptView and LE (P4 HA-04), never directly.
- BtcWatch:
  - BtcState from strict BTCUSDT data (BTC is always hot);
  - BTC_SHOCK triggers an arming-refresh request and the Phase 11 BTC-shock tightening.
- OppEngine:
  - on hot symbols, at 5m, 15m and 1h closes and on surge events;
  - computes the M§15 score with its components;
  - emits OPPORTUNITY_DETECTED with opportunity_id;
  - writes a scan_result every cycle (the top 20 with components and coverage) and a NO_TRADE record when nothing
    reaches the threshold (M§15);
  - advisory only: it never builds a TradeIntent (PLN-6).
- BrainCandidates:
  - at each brain cycle: brain_candidates() (L0), then a P4 feasibility dry run at minimum size (no reservation), then
    CandidateSink (B8 and B9 consume it);
  - quota or budget skips are recorded as QUOTA or NOT_SHORTLISTED.
- When scout is DEGRADED: the hot lane keeps its pins and members; candidates come from hot symbols only; SCOUT_DOWN is
  recorded.

Keys:

| Key | Default | Notes |
|---|---|---|
| scan.candidates.per_cycle | 3 | 1..8, at most ai.early.symbols |
| scan.candidates.family_weights | 0.6 / 0.25 / 0.1 / 0.05 | |
| scan.candidates.sector_cap | 2 | |
| scan.candidates.dedupe_s | 3600 | |
| scan.score.threshold | ParamSpec | UNCALIBRATED |
| hot.coalesce_ms | 10 | for hot symbols with no armed FAST scope and no admitted plan |

Tests:
- goldens G-S01..G-S06:
  - G-S01: the full-universe window; every pair has a state and an unchanged row is carried with its age;
  - G-S02: a pump on a non-hot thin pair is detected, promoted and subscribed, with a record;
  - G-S03: 2025-10-10 BTC shock vetoes alt longs and never reductions;
  - G-S04: an all-market gap gives UNKNOWN and no entries;
  - G-S05: family floors are filled;
  - G-S06: NO_TRADE is recorded;
- feasibility leaves the ReservationLedger unchanged;
- a zero-headroom candidate is skipped with its reason;
- SP-9 added to property file 2: bench absent, 0, 10000 or 1e9 and daily PnL varied give identical shortlists,
  candidates and hashes; a field-name pin forbids bench, target, goal and objective;
- static: OppEngine builds no TradeIntent;
- REGIME_CHANGED wakes MANAGE (event replay).

Mutations: OppEngine emits an intent; feasibility reserves; a pin is shed under pressure; the NO_TRADE record is
missing; a balance field enters a score.

Acceptance: OP9 GREEN.

Must NOT: call a brain directly; build a TradeIntent.

------------------------------------------------------------------------
OP10  Brain hookup: plan block, ArmingV1, the arming cycle, quota purposes (size L; edits trader.agent.brain with the brain lead)
------------------------------------------------------------------------
Needs: brain B17; OP6 and OP9; LE3. If B2 already built HB-01 and HB-02, this task only wires them.

6.10 Schemas handed to the brain lead (HB-02). Both are portable, flat and strict, with decimal strings and closed enums.
- ArmingV1:
  - {schema "arming.v1", pack_ref, entries[at most 32], excluded[at most 64], disarm_all, note (at most 300 characters,
    display only)};
  - entry: {lineage_id (enum = the catalogue ids listed in the pack), scope_kind, scope_value, state, sides, size_factor
    ("0.25" | "0.5" | "0.75" | "1.0"), valid_minutes (integer 5..60), rationale_code (enum REGIME_FIT, LIQUIDITY_OK,
    BTC_CALM, EVIDENCE_WEAK, NEWS_RISK, FUNDING_ABNORMAL, OTHER), data_used[ids]};
  - excluded: {symbol (present in the pack's universe section), reason, data_used[ids]};
  - free text never changes a parsed field.
- ReviewV1:
  - {schema "review.v1", pack_ref, positions[]};
  - position: {trade_ref, action HOLD | REDUCE | CLOSE | TIGHTEN_STOP | SET_TRAIL, reduce_fraction ("0" | "0.25" |
    "0.5" | "0.75"), stop_price (decimal string or "NONE"), trail_callback_pct ("NONE" or a decimal in 0.1..10), reason
    (the M§23 enum), data_used};
  - there is no ADD, no widening and no horizon field: by schema.

Behaviour, in trader.agent.brain:
- ArmingCycle pack, the arming section, at most 16 KiB:
  - the lineage catalogue with stage and ParamSpec defaults;
  - UNVALIDATED lineage statistics (n, mean R net, LCB, catch rate) as INSUFFICIENT_DATA below their floors;
  - BTC state, regime breadth, the hot symbols with labelled features, funding extremes;
  - recent surges and misses;
  - the current armings and their expiry.
- Short discussion (readme :153): the RISK role, then the FINAL role, one call each, through the role fallback chains
  (LE7 order). RISK's answer is FINAL's input; dissent is recorded. FINAL emits ArmingV1. The charter hash goes in every
  call.
- Fail closed:
  - RISK or FINAL unfillable: no new arming, and the old armings hold only until their own valid_until;
  - AI-available NONE (B17): DISARM_ALL at once (K1);
  - FAST_BUDGET_EXHAUSTED: no FAST arming until the next UTC day (enforced by code).
- Cadence:
  - renewal starts at arming.renew_fraction of the shortest active validity, so a slow round leaves no gap (AMENDMENT 4);
  - market-scope REGIME_CHANGED or BTC_SHOCK triggers an immediate refresh, at most arming.event_refresh.max_per_day.
- CallBudget purposes, reserved in the order ARMING > FAST_REVIEW > DISCUSSION > MANAGE > FORECAST (K18). An exhausted
  ARMING reservation lets armings lapse into DISARMED, and every affected trigger records NOT_ARMED.
- Journal record kinds:
  - ARMING (arm_ id, the sheet, the discussion refs, the charter hash);
  - PLAN (pln_ from dec_);
  - REVIEW.
  Core ingests them idempotently on the P5 migration path.
- Conditional FINAL decisions (the HB-01 plan block) go to PlanBook (OP11). B17's direct path stays for "enter now"
  decisions, which still carry authority PLAN = dec_ with its valid_until.
- CandidateSink and ReviewSink are implemented here; OP17 uses ReviewSink.

Keys (brain prefixes, class H, AI NEVER):

| Key | Default | Range or note |
|---|---|---|
| arming.enabled | false | HUMAN; PAPER only until GO LIVE; with fast.enabled it is the AMENDMENT 4 off switch |
| arming.max_valid_s | 3600 | 300..3600 |
| arming.renew_fraction | 0.667 | 0.5..0.8 |
| arming.event_refresh.max_per_day | 12 | 0..48 |
| arming.max_entries | 32 | |
| arming.max_excluded | 64 | |
| budget.purpose.<p>.reserve_per_day | from section 8 | |
| ai.early.cadence_s | 1800 recommended while arming.enabled | Q1; the key belongs to the brain plan |

Tests:
- schema refusal corpus: an unknown lineage, size_factor "1.5", valid_minutes 61, a JSON number in a decimal field,
  free-text injection, duplicate keys, an excluded symbol outside the pack;
- renewal goldens on a ManualClock: no gap when the brain answers within a third of the validity; a gap gives DISARMED
  and NOT_ARMED rows;
- AI-available NONE gives DISARM_ALL within one evaluation;
- quota exhaustion makes armings lapse;
- end-to-end with fake CLIs: one RISK brain down, the next takes the role; every FINAL candidate down, no new arming;
- the charter hash is present in every arming call.

Mutations: size_factor > 1 accepted; an arming without FINAL accepted; an old arming extended on a renewal failure;
DISARM_ALL ignored on AI NONE; the purpose order inverted.

Acceptance: OP10 GREEN and the brain lead's review.

Must NOT: let a brain write a limit, a ParamSpec bound, a lineage stage or a size factor above 1; put a brain call on the
trigger path.

------------------------------------------------------------------------
OP11  ArmingBook, PlanBook and TriggerEngine (size L; arm64)
------------------------------------------------------------------------
Needs: OP3, OP6, OP9 and OP10; P5 E11-E13; LE5.

Files:
- NEW src/trader/plans/armings.py, book.py, trigger.py, latency.py;
- sys/service/plans_wiring.py;
- the store migration and repos for plan, plan_event, arming and trigger_latency;
- tests/unit/plans/* and tests/integration/plans/*; property file 1 gains the stateful machine;
- scope: SCOPE-LATER rows for ArmingBook, PlanBook and TriggerEngine.

Behaviour:
- ArmingBook:
  - ingests ArmingV1 records and re-validates them with the L0 validator (defence in depth);
  - keeps the active set and answers coverage() in O(1) by (lineage, symbol) index;
  - DISARM_ALL on AI NONE; disarms FAST until the next UTC day on FAST_BUDGET_EXHAUSTED;
  - emits ARMING_CHANGED.
- PlanBook admission, for brain plans (OP10) and rule instances (OP12):
  1. validate_plan;
  2. coverage() gives the authority;
  3. P4 feasibility (dry_run, no reservation);
  4. capacity (HO10-02: algo slots for the stop, up to 3 TPs and the trailing order; dapi 20 per symbol; the governor's
     order budget);
  5. persist; journal CREATED and ADMITTED or REFUSED(reason) before effect;
  6. pin the symbol (PIN_PLAN);
  7. ARMED once the inputs are fresh (strict hot top, a fresh DepthFact).
  More rules:
  - OCO groups per (symbol, book): when one fires, the others are SUSPENDED until flat (P4 POSITION_CONFLICT is the
    backstop);
  - caps plans.max_live, plans.max_per_symbol and plans.max_per_lineage;
  - after a restart, only unexpired plans are reloaded, and only after P5 S11 and the hub PASS; expired plans are
    journaled EXPIRED and never fired late.
- TriggerEngine:
  - the FAST lane drains first: dirty TickTap batches every plans.fast.coalesce_ms;
  - evaluation is indexed by (symbol, input kind); BTC state and regime changes re-evaluate the affected plans;
  - evaluate() is pure (OP6) and reads AdaptView each time.
  - Fire path:
    1. journal TRIGGERED with fire_seq;
    2. intent_of_plan;
    3. PlanIntake.submit (origin PLAN);
    4. RiskGate.evaluate;
    5. ExecEngine.dispatch.
  - Caps: plans.max_inflight; one per symbol (the P5 symbol lock); plans.max_fires_per_10s; per-lineage caps. Overflow
    becomes FIRE_DEFERRED for at most 250 ms and is re-evaluated, otherwise MISSED(CAPACITY).
  - The SLOW lane runs in chunks of plans.slow.chunk symbols with a yield between them; an overrunning pass is skipped
    and counted.
  - Shed ladder at loop-lag p99 above plans.shed.loop_lag_ms:
    - (a) pause LE9 work;
    - (b) halve the slow cadence;
    - (c) unwatch the lowest HOT_RANK.
    It never sheds held or pinned symbols, Guard, Recon or protection.
- LatencyLedger:
  - per trigger: E, receipt, evaluate start and end, risk start and end, tx1, tx2, send, ack, first fill, the clock
    offset and its uncertainty, the tier at detection, the stream that fired;
  - written by the writer thread; the only durable steps before the bytes leave are P5 tx1 and tx2;
  - above plans.store.max_backlog, new ADMISSIONS are refused (fail closed); exits are never blocked.
- Total outage: P4 rejects (AI_UNAVAILABLE); ArmingBook disarms; plans stay journaled and expire normally; misses record
  AI_UNAVAILABLE.

Keys:

| Key | Default |
|---|---|
| plans.max_live | 500 |
| plans.max_per_symbol | 4 |
| plans.max_per_lineage | 100 |
| plans.max_inflight | 4 |
| plans.max_fires_per_10s | 10 |
| plans.fire_margin_ms | 500 |
| plans.fast.coalesce_ms | 2 |
| plans.slow.chunk | 100 |
| plans.shed.loop_lag_ms | 20 |
| plans.store.max_backlog | 10000 |

Tests:
- named sequences:
  - T-SEQ-01: approved but deferred, then a kill trip, then a new cross: a FRESH evaluate and no dispatch;
  - T-SEQ-02: the limit hash changes, giving a recheck;
  - T-SEQ-03: a crash after TRIGGERED, before dispatch: no re-fire, P5 resolves;
  - T-SEQ-04: expiry during an outage: EXPIRED after the restart;
  - T-SEQ-08: each SymbolExecState gives SKIP with its code;
  - T-SEQ-10: every brain down: no fire, protection continues;
  - T-SEQ-12: a brain call attempted on the path: the brain-link fake raises.
- the stateful machine in property file 1:
  - TP-2: exactly one RiskGate call per dispatch, with as_of >= the trigger, age <= exec.risk.max_verdict_age_ms, the
    current limit hash and kill state, and quantity <= the verdict's;
  - TP-3: at most one dispatch per plan across a crash and restart;
- real kills TP-A (FIRE journaled), TP-B (verdict obtained, before tx1) and TP-C (after tx1) on the P5 E19 harness;
- capacity and OCO goldens;
- L-1 operation counts in every leg and in arm64: exactly 1 RiskGate call, 2 fsyncs, 0 REST requests and 0 brain calls
  per trigger-to-dispatch;
- transport spy: zero non-GET requests to Binance in PAPER.

Mutations: M10-05 a cached verdict reused; M10-06 the APPROVED_CLIPPED quantity ignored; M10-07 the verdict age
unchecked; M10-08 the fired flag written after dispatch; M10-16 SymbolExecState ignored; M10-17 a brain call on the
path; M10-56 a REST read in the path; M10-57 a third fsync; coverage skipped; DISARM_ALL ignored; re-arm before S11; a
pinned symbol shed.

Acceptance: OP11 GREEN plus arm64. Property file 1 stays at most 3 s at dev (lower the step count, never the examples).

Must NOT: reserve at admission; dispatch without a fresh evaluate; read the host clock; wait for a brain.

------------------------------------------------------------------------
OP12  RuleBook and code lineages v1 (size L)
------------------------------------------------------------------------
Needs: OP11; LE2, LE5 and LE6 (ParamSpec, AdaptView, rule states, DecayWatch); OP7.

Files:
- NEW src/trader_domain/rule_specs.py (RULE_CATALOGUE);
- NEW src/trader/plans/rules.py (RuleBook) and cards.py (the knowledge-card hypothesis loader);
- the migration and repo for rule_sim_fire;
- tests/unit/rules/*.

Behaviour:
- RuleSpec: closed primitives over plan_vocab:
  - ARM, TRIGGER and INVALIDATION templates whose values are bound to ParamSpecs;
  - the entry template (capped IOC; the GTX variant only in PAPER);
  - the stop rule, TP ladder, trailing, and hard and soft time stops;
  - the speed class (the validator forces FAST when any window is under 60 s or S12 is used);
  - the timeframe (K11), the cost-gate kappa, cooldowns, per-lineage concurrency (at most the hard limits);
  - the default risk fraction (at most P4's normal; the FAST factor is applied by P4, not here).
- RuleBook: for every lineage in SIMULATION or PAPER and every covered (symbol, side), it instantiates plan instances on
  the symbols of its universe filter.
  - PAPER: valid_until is at most the arming's.
  - SIMULATION: rolling 60-minute instances with no authority. SIMULATION fires write rule_sim_fire rows (hypothetical
    entry at the modelled fill, CF marks) and NEVER reach the intake.
  - An OFF cell gives no instances; THROTTLED is honoured; genesis is PROBATION (m_state 0.5).
  - Evidence is labelled UNVALIDATED (PAPER) or HYPOTHETICAL (SIMULATION) and is excluded structurally from LIVE and
    LOOSEN gate views.
- Knowledge cards:
  - STRATEGY-LAB CANDIDATE cards load as hypothesis rows (id, source pages, test_rule, status QUEUED) for Phase 15;
  - a card becomes a lineage only as code with a ParamSpec in a human-reviewed release;
  - the loader refuses an invalid card or one without a source page;
  - a card never changes a limit (brain AMENDMENT 2).

RULE_CATALOGUE v1 (stage at ship; "armed" means a PAPER entry needs coverage):

| Lineage | Side | Speed / TF | Stage | Rule (short) | Extra retire clause |
|---|---|---|---|---|---|
| crp1_pump_follow (the pump hunter) | LONG | FAST / 15m | SIMULATION + PAPER (armed) | Universe: 24 h quote volume >= vol_min (default 20M; stricter than P4's 5M because thin pumps reverse) and P4-eligible; regime not THIN, STRESS or UNKNOWN; BTC not SHOCK_DOWN. ARM: S12 (z60 >= k_det, VR_60 >= m_det). TRIGGER within confirm_s on strict hot data: V2 taker imbalance over 10 s >= imb_min, retrace from the peak <= retr_max x the leg, V4 spread <= min(P4 cap, spread_max), P3 return over 10 s >= 0. Entry: capped IOC, chase at most chase_bps from the touch. Stop = max(lambda x leg, the P4 floor). TP1 at tp1_r for 50%, then break-even; the rest trails on 1m bars (m = 3). Hold at most hold_max. Cooldown per symbol. | catch rate < 25% over >= 100 confirmed triggers, or median entry slippage > 0.5 x the TP1 distance over >= 50 fills |
| crp1_dump_follow | SHORT | FAST / 15m | SIMULATION | the mirror | same |
| crp1b_pump_fade_thin | SHORT | FAST / 15m | SIMULATION | short after an up-burst on tiers C-D (the strongest first look, n 36-61, t -2.5 to -3.8, COMPUTED) | — |
| crp2_liq_cascade_fade | LONG (the mirror is a separate lineage) | FAST / 15m | SIMULATION + PAPER (proxy lineage) | Cascade ON: V6 LONG_LIQ over 60 s >= q_liq x V24/1440 AND P3 over 300 s <= -k_c sigma (optional V7 over 900 s <= -oi_drop). No entry while ON. Exhaustion within 30 min: V6 < q_liq/4 for quiet_s, no new low for nl_s, V2 over 60 s >= 0, price >= low + 0.25 x leg, spread OK, BTC latch off. Then capped IOC. Stop = cascade low - max(0.25 ATR15, 0.5%), at least the P4 floor. TP1 at a 38.2% retrace for 50%, TP2 at 61.8%. Time stop. One fade per cascade; no re-entry for 24 h after a stop. The tape lineage starts after >= 90 days of trustworthy tape. | >= 30% of fills stopped within 5 min |
| crp2b_cascade_ride | SHORT | FAST | SIMULATION | P4 blocks entries during cascades | — |
| crp3_breakout_volume | LONG (the short mirror is separate) | BAR / 1h tiers A-B, 4h tiers C-D, 15m tier A only | SIMULATION + PAPER | At the bar close: S5 close > the max high of n bars + k_f x ATR14; V1 >= m_v; CLV >= clv_min; regime in {RANGE turning to EXPANSION, EXPANSION, TREND_UP}; no BTC shock against. Then P1 CROSS_UP of high + 1 tick within arm_bars. Stop = entry - s_atr x ATR14. FAILED_BREAK (a close back below level - f within 3 bars) closes. Channel exit: a close below the lowest low of n_x bars. Optional 33% at +2R. Chandelier from +1.5R. Time stop. | in the Lab it must beat plain Donchian and the B4-R32 time-series momentum baseline |
| crp4_range_revert (= SL-C5) | LONG or SHORT, single entry | BAR / 1h or 4h | SIMULATION + PAPER | RANGE regime only. The B4-R18 range: >= 2 confirmed swings each side within 0.5 ATR; W >= max(2.5 ATR, 4 C_rt + 2 ATR); age >= age_min bars; ADX14 < adx_max and falling; ER10 <= er_max. Entry at x <= e plus a closed reversal bar (CLV >= 0.6). Stop L - s x ATR (at least the P4 floor). Skip if RR to the mid < rr_min. TP at the mid. Time stop. A close beyond L - f closes and kills the range. Never a second entry at the same edge (M§26). | — |
| slc1_hour_close (SL-C1) | sign of the hour-to-date return | FAST / 15m | SIMULATION only (K3) | Minute E in {50, 54, 56, 58}; k in {0, 0.5, 1, 1.5, 2}; sigma over 168 h; optional volume filter; a reduce-only close sent at HH:59:59 - 1 s; stop = max(the P4 floor, 3 sigma_1m sqrt(60 - E)) | quarterly Lab retest; PAPER only if a retest passes LE12 with OOS gross >= 2 C_rt, n >= 200 and t >= 2 after DSR |
| crp6_funding_time (FT-A, FT-B) | | BAR / 15m | SIMULATION only | FT-A: receive into funding when |f| >= 10 bps. FT-B: against the payer after T. First look: FT-A loses (price moved 40 bps toward the payer before T, t -2.3, n 116, COMPUTED). | — |
| slc2_perp_quarter (SL-C2) | spread | BAR / 1h | SPEC (spread P&L in SIMULATION) | needs a two-leg primitive (absent in P5); legs count gross | — |
| slc3_fomc_drift (SL-C3) | | BAR / 15m | SIMULATION | FOMC static calendar only | — |
| slc4_listing (SL-C4) | | BAR | SPEC | official exchangeInfo diffs, after a spot read adapter exists (K32) | — |
| slc6_liq_cluster (SL-C6) | | BAR | SPEC | S11 MODEL ESTIMATE; Lab only after >= 90 days of trustworthy tape | — |
| buc01_turtle20 (card BUC-01) | both | BAR / 1h, 4h | SIMULATION | Donchian 20/10 | — |
| b4r24_crowding | gate | — | DATA flag | OI, funding and basis at q80-q90 would block new longs for 72 h; a veto only after crash-replay validation | — |

ParamSpecs (lo, hi, step, default, direction when raised; MIXED counts as LOOSEN), human-approved code:
- crp1:
  - vol_min (5M, 100M, 5M, 20M, TIGHTEN)
  - k_det (4, 10, 1, 6, TIGHTEN)
  - m_det (3, 10, 1, 5, TIGHTEN)
  - confirm_s (5, 60, 5, 20, LOOSEN)
  - imb_min (0.2, 0.8, 0.1, 0.4, TIGHTEN)
  - retr_max (0.2, 0.6, 0.1, 0.4, LOOSEN)
  - spread_max_bps (5, 15, 5, 10, LOOSEN)
  - chase_bps (5, 15, 5, 10, LOOSEN; never above exec.entry.max_slippage_bps)
  - lambda (0.3, 0.8, 0.1, 0.5, LOOSEN)
  - tp1_r (0.8, 2.0, 0.2, 1.0, LOOSEN)
  - hold_max_min {5, 10, 15, 30, 60}, default 30, LOOSEN
  - cooldown_min (60, 480, 60, 120, TIGHTEN)
  - max_concurrent (1, 2, 1, 2, LOOSEN; at most risk.limits.fast.max_open_positions)
- crp2:
  - q_liq (0.2, 2.0, 0.1, 0.5, TIGHTEN)
  - k_c (3, 8, 1, 4, TIGHTEN)
  - oi_drop (0.01, 0.05, 0.01, 0.02, TIGHTEN)
  - quiet_s (30, 300, 30, 60, TIGHTEN)
  - nl_s (60, 600, 60, 120, TIGHTEN)
  - time_stop_h (1, 12, 1, 4, LOOSEN)
- crp3:
  - n {10, 20, 30, 55}, default 20, TIGHTEN
  - k_f (0, 0.5, 0.05, 0.25, TIGHTEN)
  - m_v (1.0, 3.0, 0.25, 1.5, TIGHTEN)
  - clv_min (0.4, 0.8, 0.1, 0.6, TIGHTEN)
  - arm_bars (1, 3, 1, 2, LOOSEN)
  - s_atr (1.5, 3.0, 0.5, 2.0, LOOSEN)
  - n_x (5, 20, 5, 10, MIXED)
  - hold_max_bars (20, 120, 20, 60, LOOSEN)
- crp4:
  - e (0.05, 0.25, 0.05, 0.15, LOOSEN)
  - s (0.25, 1.0, 0.25, 0.5, LOOSEN)
  - rr_min (1.0, 2.0, 0.1, 1.2, TIGHTEN)
  - time_stop_bars (12, 48, 6, 24, LOOSEN)
  - age_min (10, 50, 5, 20, TIGHTEN)
  - adx_max (15, 30, 1, 20, LOOSEN)
  - er_max (0.05, 0.30, 0.05, 0.15, LOOSEN)
- The cost-gate kappa (2, 6, 1, 3, TIGHTEN) is shared.
- The SIMULATION-only lineages use the rules designer's values as recorded in their RuleSpec docstrings.

Tests:
- C-1: ParamSpec introspection: every tunable value has one; the default lies in [lo, hi]; (hi - lo)/step is an
  integer; the bound table is pinned by hash;
- C-2: an out-of-spec value is refused;
- C-3: a LIVE-book intent from a rule is impossible (static and runtime);
- C-4: SL-C1 parity golden against the frozen output of .cache/research/hour_close_momentum.py on a trimmed fixture
  (minute E uses the close of minute E-1; sigma over the prior 168 h);
- C-5: future invariance for every rule (look-ahead canary);
- C-6: cost refusal at 12 bps (BTC) and 35 bps (median pair);
- C-7: a card cannot change a limit;
- SIMULATION never reaches the intake (spy);
- a PAPER fire without coverage records NOT_ARMED.

Mutations: M10-50 a ParamSpec bound unchecked; M10-51 a rule makes a LIVE intent; M10-52 SL-C1 uses minute E; a
SIMULATION fire reaches the intake; an UNVALIDATED row counted by a gate view; a second entry at the same range edge
accepted.

Acceptance: OP12 GREEN.

Must NOT: promote any lineage beyond PAPER; size beyond the default fraction; add a grid or any averaging rule.

------------------------------------------------------------------------
OP13  FastLane, prepared entries, spare write connection, the perf step and the router probe (size L; arm64; perf)
------------------------------------------------------------------------
Needs: OP12; M0 results (handshake time, idle survival, CPU factor); P5 E14 and E17 (ctl).

Files:
- NEW src/trader/plans/fast_lane.py and prepared.py;
- the P5 transport amendment (src/trader/adapters/base/transport/: SpareWriteConnection; tests/security/
  test_write_path_confinement.py extended);
- scripts/linux_gate.py: the `perf` subcommand, append-only, with its unit tests in tests/unit/scaffold/test_linux_gate.py;
- tests/perf/*;
- ctl: `ctl bench trigger`;
- scope: SCOPE-LATER row for FastLane.

Behaviour:
- FastLane is a coordinator; the only fire path is the TriggerEngine.
  - On a SurgeAlarm (scout) or a hot surge (core), it checks whether a PAPER FAST lineage covers (symbol, side).
  - If so, it promotes the symbol to HOT (at most fast.promote.max_wait_ms) and refreshes the rule instance from
    RuleBook, so that Stage 2 is evaluated on strict hot data.
  - It requests the immediate review on every FAST fill.
  - It completes SurgeRecords (send, ack, fill, slippage, TRADED or SKIPPED).
- PreparedEntries: for hot symbols inside an ARMED FAST scope, keep ready the filters, steps, the current leverage and
  margin type (from P5 recon reads) and the fresh cap-reference stream; rebuild on change. With OP2's leverage
  preference, no settings write happens at fire.
- SpareWriteConnection (K7):
  - per write host (fapi, dapi), at most exec.write.spare_per_host pre-opened TLS connection that has never carried a
    request;
  - maximum age exec.write.spare_max_age_s (the M0 idle survival minus a margin);
  - used for exactly ONE write, then closed, and a new spare opens at once;
  - a pre-open fault means discard (no write existed);
  - a send fault is INDETERMINATE and resolved by query (E14);
  - LIVE writes stay locked (phase gates 1-19); in tests the spare runs only against FakeBinance or SimExchange.
- Immediate review: every FAST fill calls ReviewSink.request(trade_ref, HEAD). Until OP17 lands it writes a journaled
  REVIEW_DUE record.
- Perf (`linux_gate.py perf --label OP13`): one container, nothing in parallel; reports p50, p99 and max; asserts:
  - (a) arming lookup + trigger + RiskGate.evaluate p99 < 1 ms (AMENDMENT 4);
  - (b) frame to bytes out, unloaded, p99 <= 8 ms;
  - (c) the same with the captured all-market arrays replayed on the loop, p99 <= 20 ms.
  The normal gate legs keep a smoke bound of p99 <= 50 ms (L-2, anti-flake only). arm64 under emulation: L-1 counts
  only.
- Router probe `ctl bench trigger`: read-only, a temporary database on nvme1, no network, no key. The user runs it after
  the deploy, and it prints the same three numbers. Proposed router budgets: (a) < 1 ms (the user's rule), (b) <= 25 ms,
  (c) <= 60 ms. A miss is reported to the user with the numbers. The fix is then a pure P4 per-bar DerivedInputs cache
  keyed by the inputs hash, never skipping Risk.

Keys:

| Key | Default | Note |
|---|---|---|
| fast.enabled | false | HUMAN; with arming.enabled, the AMENDMENT 4 off switch |
| fast.promote.max_wait_ms | 600 | |
| fast.max_fires_per_min | 6 | |
| exec.write.spare_enabled | true if M0 shows >= 100 ms saved, else false | HUMAN; Q9 |
| exec.write.spare_max_age_s | 30 | |
| exec.write.spare_per_host | 1 | |

Tests:
- golden pump replays on the FX-3 shapes (step, ramp, spike-and-revert inside 2 s, thin-book pump, BTC shock): the fire,
  skip and late decisions match the oracle;
- the cap is never above the HUMAN row and is priced from the touch;
- F-03 in property file 1: fast entries per window stay at most the caps;
- F-05: no FAST dispatch without a computed protective stop that passes PP-1;
- the prepared leverage is never outside [L*, L_hi];
- the spare connection: never two requests (spy at the socket layer), the age limit, a pre-open fault gives NOT_SENT, a
  send fault gives INDETERMINATE;
- the perf budgets;
- the immediate review is requested on every FAST fill.

Mutations: the spare reused for a second write; the cap from the signal price; the immediate review missing; the fast
budget bypassed by splitting across lineages; the V4 spread read from warm-only data.

Acceptance: OP13 GREEN plus arm64 plus perf; the router probe numbers recorded by the lead.

Must NOT: enable LIVE writes; send a MARKET entry; skip the exchange-side stop.

------------------------------------------------------------------------
OP14  Missed opportunities, path labeller, views and events (size M); then V10, the Phase 10 exit
------------------------------------------------------------------------
Needs: OP11-OP13; LE4 (CfLedger).

Files: NEW src/trader/intel/missed.py (MissedLedger, PathLabeller); views.py; AdminApi read verbs scan.top,
arming.state, plans.list, surges.recent, catch_rate, missed.recent and floor_cost (the P5 E17 style); tests.

Behaviour:
- MissReason is closed and pinned:

  | Group | Reasons |
  |---|---|
  | Authority and brains | NOT_ARMED, ARMING_EXPIRED, NO_AUTHORITY, AI_UNAVAILABLE, QUOTA |
  | Detection and data | NOT_SHORTLISTED, NOT_HOT, NO_BOOK, DATA_QUALITY, DATA_GAP, SCOUT_DOWN, ROUTER_DOWN, UNDETECTED |
  | Liquidity and market gates | BELOW_VOLUME_FLOOR, SPREAD, LISTING_COOLDOWN, SESSION_CLOSED, BTC_SHOCK_VETO, REGIME_BLOCK |
  | Lineage | LINEAGE_OFF, STAGE_SIMULATION, COST_GATE |
  | Risk and execution | RISK_REJECTED (with the code), FAST_BUDGET, SLIPPAGE_CAP, IOC_NOT_FILLED, LATE, CAPACITY, ALGO_SLOTS, MANUAL_LOCK, POSITION_CONFLICT, MAX_POSITIONS |

- MissedLedger feeds the LE4 CfLedger (CfSink) with the kinds SURGE_SKIPPED, PLAN_EXPIRED, PLAN_INVALIDATED, BUDGET_SKIP,
  RULE_SIM_FIRE, VETO and NO_TRADE.
  - The CF is built at record time. Entry: the decision mid or the modelled fill. Stop and TP: from the plan or rule,
    else the median forecaster plan, else 1 ATR14 SYNTHETIC.
  - It is marked after 24 h at 2x stress costs as HYPOTHETICAL.
  - Never in PnL, a balance or a gate.
- PathLabeller: marks at +1, +5, +15 and +60 min and +24 h, from scout bars (every pair) or the CandleStore; then
  PATH_COMPLETE.
- The 5 ms counterfactual: a fill at the first qualifying trade price plus modelled slippage. The input is EXACT where
  hot aggTrade tape exists and APPROXIMATE from kline pushes otherwise; the result is labelled ESTIMATE.
- Views (the early portal may show them; Phase 17 consumes them):
  - top opportunities with components, regime and BTC state;
  - the arming state per scope (who armed it, until when);
  - plans and their states;
  - catch rate per tier and lineage;
  - missed moves with reasons;
  - the cost of the volume floor (surges with BELOW_VOLUME_FLOOR);
  - latency percentiles;
  - paper results in R and counts only, never a balance (readme :135).

Tests:
- O-1: exactly one record per (symbol, move id), with complete timestamps;
- O-2: HYPOTHETICAL never reaches PnL (a field-name pin, a separate table);
- O-3: the 5 ms what-if is deterministic from the tape;
- O-4: NO_TRADE is recorded;
- a CF is unchanged when later bars change;
- view field pins: no balance or bench field.

Mutations: M10-53 hypothetical counted as real; M10-54 a skipped move not recorded; M10-55 E and receipt swapped; a
view with a balance field.

Acceptance: OP14 GREEN.

Must NOT: count a hypothetical result anywhere real.

V10 Phase 10 exit (read-only verifier; M§85: Phase 11 code starts only after Phase 10 passes). It covers:
- the gate twice;
- arm64;
- perf;
- every Phase 10 mutation re-run;
- the scope scan (exactly the named grant rows; no new signed endpoint);
- the report matches the code.
Then the lead asks the user to run `ctl scan top`, `ctl plans status` and `ctl bench trigger` on the router, and to
approve closing Phase 10.

------------------------------------------------------------------------
OP15  L0 position management (size L; arm64) [PROPERTY FILE 3]
------------------------------------------------------------------------
Needs: P4 R4 (money and margin math); OP6. The L0 part may come from Lane E.

Files: NEW src/trader_domain/manage_vocab.py and manage_eval.py; tests/unit/position/ (the Fraction oracle of Binance's
isolated liquidation formula, goldens, test_position_properties.py).

Behaviour. Parameters are ParamSpecs; the formulas are the rules designer's.
- ExitProfile per trade, fixed at entry:
  - the stop;
  - the TP ladder (at most 3, fractions phi_k with sum <= 1);
  - the trailing spec and the break-even rule;
  - the hard time stop H (locked) and the soft time stop (rho, mu);
  - the invalidation predicates (locked, tighten only);
  - the funding policy and the cluster policy.
- PM-1 Liquidation safety.
  - The invariant after every action: LP < S < mark for a long, mark < S < LP for a short; the stop lies beyond the
    liquidation price plus the P4 buffer.
  - P4's liquidation function is injected; no second product formula.
  - Never adds margin; never lowers isolated leverage with a position open.
- PM-2 Break-even.
  - When MFE >= be_R x R (0.5..2.0, default 1.0, LOOSEN when raised) or TP1 has filled:
    S_new = P_e x (1 + side x (c_rt + 0.1 x ATR14_tf / P)).
  - It is applied only if |mark - S_new| / mark >= g_min = max(0.25 x ATR14_tf / P, 3 x spread). Otherwise the old stop
    stays: never close because a tightening is impossible (it would be -2021).
- PM-3 Trailing.
  - From MFE >= 1.5R (range 1.0-3.0), a chandelier on mark: S_t = max(S_{t-1}, HH_mark - m x ATR14_tf), with m 2..4,
    default 3.
  - Updated at closed tf bars only, and only if the improvement is at least max(0.25 ATR, 5 ticks).
  - Plus ONE additional exchange TRAILING_STOP_MARKET: reduce-only, MARK_PRICE, activatePrice = P_e + side x 1.5R,
    callbackRate = clamp(round1(100 x m x ATR / P), 0.1, 10). It never replaces the fixed STOP_MARKET (T006).
  - At most 2 algo slots per position (200 per account).
- PM-4 Time stops.
  - Hard: at t_fill + H.
  - Soft: at t_fill + rho x H, if MFE_R < mu and R_now <= 0, CLOSE.
  - Time stops can only be shortened.
  - Quarterlies close by 07:00 UTC on delivery day.
  - TradFi positions close manage.tradfi.pre_close_s before a session close that precedes NO_TRADING, unless weekend
    holding is allowed (default false). Whether reduce-only orders are accepted in NO_TRADING is UNVERIFIED, so no exit
    plan depends on it.
- PM-5 Partial exits.
  - TP_k = P_e + side x r_k x d_stop; q_k = floor_step(phi_k x Q).
  - A slice below MIN_NOTIONAL or min_qty merges into the next TP; a remainder below the minimum means CLOSE all.
  - Level targets sit just in front of the level, by max(1 tick, 0.05 ATR) (NIS-M05).
  - TPs are REDUCE_ONLY_LIMIT, which saves algo slots.
  - The protective cover is resized after each fill (P5 C-22).
- PM-6 Funding.
  - F = side x f_hat x N_mark (positive means we pay).
  - At T_f - tau_f (300..1800 s, default 600): CLOSE if F >= phi_hard x R_usd (default 0.25); CLOSE if F >= phi x R_usd
    (default 0.10) and the planned exit falls before the next funding; otherwise HOLD.
  - Entry cost: E_fund = sum of max(0, side x f_hat x N) over the funding times in (t, t + H], an ESTIMATE, inside C_rt
    (G8).
  - A bar-close plan on the paying side with |f| >= 1 bps within 300 s of T_f waits until T_f + 5 s. FAST plans never
    wait.
  - Funding never widens a stop.
- PM-7 Correlated exposure.
  - On POSITION_UPDATED and at each 1h close, read P4 BookMetrics.
  - BTC SHOCK_DOWN with >= 2 longs in one cluster: longs at +1R or better move to break-even; the others are unchanged;
    never widen.
  - A cluster-cap drift (correlation or marks moved): a PORTFOLIO_RISK review, and break-even for positions at +1R or
    better.
  - Automatic reduction only with manage.cluster.auto_reduce (default false, Q7): then REDUCE the member with the worst
    remaining R per unit of risk contribution until under the cap.
- PM-8 manage_merge(code_actions, review_directive): the tighter wins; CLOSE beats REDUCE; a review never widens, extends
  H or adds (by the ReviewV1 schema and the validator).
- PM-9 Invalidation.
  - Invalidation predicates are evaluated after entry. TRUE gives CLOSE, reduce-only MARKET, reason PLAN_INVALIDATED.
  - Only DATA kinds may close; SAMPLE and ESTIMATE kinds may only tighten.

Tests:
- PROPERTY FILE 3:
  - PP-1: the stop never lies beyond liquidation with the buffer, after entry, partials, funding and bracket changes;
  - PP-2: protective moves only tighten;
  - PP-3: rounding goes toward the entry and onto a tick; no stop through the mark;
  - PP-4: partials sum to at most the position, are step multiples, leave no dust, and the protected quantity equals the
    remaining position;
  - PP-5: no martingale (the risk fraction never rises after a loss; no ADD in loss);
  - PP-6: the time stop is monotone on the exchange clock;
  - PP-7: the funding hold is monotone;
  - PP-8: reduce and close are never blocked;
  - PP-9: every P4 limit holds after any action (metamorphic with more correlated exposure).
- Goldens for each PM rule; the M§22 action set pinned; the M§23 group A list pinned.
- This task settles from the Binance documentation whether funding is taken from isolated margin, and writes the
  isolated-funding drift golden accordingly.

Mutations (the test strategist's position list):
- M10-29 the liquidation-buffer comparison flipped;
- M10-30 the trail with min instead of max;
- M10-31 the stop rounded away from the entry;
- M10-32 a break-even stop through the mark accepted;
- M10-33 dust left;
- M10-34 the protection quantity not updated;
- M10-35 ADD in loss, or size raised after a loss;
- M10-36 ADD bypassing RiskGate;
- M10-37 REDUCE or CLOSE blocked by an entry gate;
- M10-38 the time stop on the host clock or off by a bar;
- M10-39 the funding sign ignored;
- M10-40 an emergency exit not reduce-only;
- M10-41 a loosening accepted;
- M10-42 a review from an old pack applied;
- M10-43 no liquidation recompute after funding;
- M10-44 the trailing order replaces the fixed stop.

Acceptance: OP15 GREEN plus arm64; property file 3 at most 3 s at dev.

Must NOT: contain a risk-increasing action; compute liquidation with a second product formula.

------------------------------------------------------------------------
OP16  ExitEngine (size L; arm64)
------------------------------------------------------------------------
Needs: OP15 and OP11; P5 E12 (protection) and HO11-01..03.

Files: NEW src/trader/plans/exits.py (ExitEngine); repos for manage_action; wiring; tests/unit/plans/test_exits.py,
tests/integration/plans/test_exit_engine_sim.py; scope: PHASE_11_GRANTS SCOPE-LATER row for ExitEngine.

Behaviour:
- One ExitEngine per core.
- Per open trade, a ManageState: the ExitProfile, MFE and MAE with their times, R, and state_ver.
- Events consumed:
  - hot ticks (mark, top) and bar closes;
  - the funding countdown, BTC state and regime;
  - POSITION_*, fills and STOP_TRIGGERED;
  - PROTECTION_MISSING: at P0 ExitEngine stands down, because Guard owns it;
  - timers: time stops on the exchange clock.
- Actions use the P5 primitives REDUCE, CLOSE, MOVE_PROTECTION (tighten), CANCEL_ORDER and REPLACE_ORDER, plus the
  additional exchange trailing order.
  - Origin is SYSTEM, with a SYSTEM decision record (the exit rule id and trigger_ref).
  - Each intent carries state_ver; a stale one is refused.
- Protective replacement:
  - new before old where the exchange allows it (BX-PROBE-06 is UNVERIFIED); otherwise P5's replace gap of at most
    protect.replace.max_gap_ms;
  - moves are rate-limited by a minimum improvement and a minimum interval.
- It stands down while SymbolExecState shows an emergency, frozen or quarantined symbol (Guard owns those).
- AI outage: code management continues (HOLD_PROTECTED).
- STOP LIVE wind-down uses MODE.WIND_DOWN_REDUCE_ONLY.
- Manual positions are never touched (RISK.SYMBOL_LOCKED_MANUAL).
- It is the ONLY submitter of management intents per trade; review directives arrive through manage_merge.

Keys (class H; tunables are ParamSpecs):

| Key | Default | Note |
|---|---|---|
| manage.be_r | 1.0 | |
| manage.trail.activate_r | 1.5 | |
| manage.trail.m | 3 | |
| manage.trail.min_step_atr | 0.25 | |
| manage.trail.min_interval_s | 60 | |
| manage.time.soft_rho | 0.5 | |
| manage.time.soft_mu | 0.5 | |
| manage.funding.tau_s | 600 | |
| manage.funding.phi_hard | 0.25 | |
| manage.funding.phi | 0.10 | |
| manage.tradfi.pre_close_s | 900 | |
| manage.tradfi.weekend_hold | false | |
| manage.cluster.auto_reduce | false | HUMAN; Q7 |
| manage.btc_shock_be | true | |

Tests:
- one golden per action on SimExchange through the real ExecEngine;
- KS-01 inverse: trips never block reductions;
- the AI_NONE scenario;
- the TradFi pre-close and the delivery-day close;
- the funding window over 1h, 4h and 8h intervals;
- BTC-shock break-even;
- cluster drift gives a review and break-even only;
- invalidation fires once and closes the full quantity;
- the exchange trailing order is additional and the fixed stop stays;
- the replace-gap campaign;
- a stale state_ver is refused;
- a manual position is untouched.

Mutations: the trailing order replaces the fixed stop; a loosening accepted; the time stop on the host clock; the
funding sign inverted; ExitEngine acts during a Guard emergency; a review directive applied without merge.

Acceptance: OP16 GREEN plus arm64.

Must NOT: ADD; widen; touch manual positions; act while Guard owns the symbol.

------------------------------------------------------------------------
OP17  Brain reviews of open positions (size M; edits trader.agent.brain with the brain lead)
------------------------------------------------------------------------
Needs: OP16 and OP10.

Files: NEW src/trader/plans/review.py (ReviewDue); trader.agent.brain (the ReviewV1 call, the MANAGE pack, ReviewSink);
tests.

Behaviour:
- ReviewDue queue:
  - HEAD: every FAST entry, right after its first fill (AMENDMENT 4).
  - Events, deduplicated 30 min per position:
    - MFE crosses +1R; MAE crosses -0.5R;
    - the symbol's regime flips; a BTC shock;
    - a PM-6 paying alert; 15 min before the time stop;
    - correlation drift; a LIQ_BURST against the side.
  - Cadence: every manage.review.interval_s (14400).
- ONE batched call per review covers every open position of the book.
- The MANAGE pack carries, per position (the M§22 list): thesis, entry, R, MFE and MAE, ExitProfile, structure,
  momentum, liquidity, volatility, funding, OI, opposing signals, regime at entry and now, BTC state.
- Role POSITION_MANAGER, a single brain from its chain, no debate.
- ReviewV1 goes to the validator (which refuses widening, extension and ADD) and then to ExitEngine's manage_merge.
- No answer means HOLD, and code exits keep running. An alert is raised at the first missed cycle (REQ-11-12).
- Quota purposes FAST_REVIEW and MANAGE; manage.review.max_per_day 24.

Tests:
- wake goldens;
- quota properties: never above the cap, and FAST reviews are served first;
- the validator corpus;
- a LATE answer (an older pack, or a closed position) is ignored;
- AI_NONE gives HOLD with the alert;
- merge goldens.

Mutations: a review widens a stop; a FAST entry review not queued at HEAD; a late review applied; an ADD from a review.

Acceptance: OP17 GREEN and the brain lead's review.

Must NOT: let a review increase risk; block a code exit while waiting for a review.

------------------------------------------------------------------------
OP18  Phase 11 campaigns, record completeness and the phase exit (size M; arm64; container)
------------------------------------------------------------------------
Needs: OP16 and OP17; P5 E19 (the real-kill harness).

Files:
- tests/integration/campaigns/test_crash_days.py, test_kill_points_plans.py, test_power_cut_day.py;
- FX-4 fixtures (from lane P0-5, trimmed);
- TrainingExample fields (the LE2 recorder): regime v0 and v1 at entry and exit, exit_source, MFE and MAE times, the
  entry-to-stop window, partials, funding paid and received, protection incidents, the 24 h path;
- the Trading Center management-state views.

Behaviour:
- Crash-day replays X-M1 (2020-03-12), X-M2 (2021-05-19) and X-M3 (2025-10-10):
  - 1m klines and markPriceKlines become 4 events per bar, in the worst intrabar order for the held side;
  - SimExchange faults: latency 0.3-2 s, 429 and 503 bursts, -2021 on stop placement, a 30 s stream gap, slippage x10.
- X-M4 replays a real cascade from the router tape once one is recorded; SYNTHETIC until then.
- Process kills TP-D (fill before protection), TP-E (inside a trailing cancel-replace gap) and TP-F (during a partial
  exit), on top of OP11's.
- A virtual 24 h power-cut day with 3 router reboots.
- Assertions:
  - no LIQUIDATION_PATH on the mark path;
  - every position exchange-protected within protect.verify_deadline_ms, or closed by Guard;
  - the BTC-shock veto blocks new alt longs;
  - the daily-loss, drawdown and fast-budget limits hold;
  - no ADD in loss; reductions are always accepted;
  - the regime reaches STRESS with hysteresis;
  - missed records are written;
  - no duplicate order and no re-fire; expiry is honoured;
  - protection comes first on recovery;
  - the trailing state is rebuilt from the exchange's algo orders.
- Thorough exit: the three property files at the thorough profile (10,000 examples) once, and the full crash days.

Acceptance: OP18 GREEN plus arm64 plus container plus the thorough run. Then section 7.

Must NOT: use data.binance.vision files; download anything.

------------------------------------------------------------------------
6.19 Hand-offs to the other leads (sent by the lead; no code from this plan touches their trees before the slots above)
------------------------------------------------------------------------
- HL-01 (P4 or P5 lead, now): reserve TriggerEngine, PlanBook, ArmingBook, FastLane and ExitEngine in
  LATER_PHASE_CLASSES in the next hot-file edit.
- HL-02 (P4 lead): the verdict-age inconsistency. The method constant says 3000 ms (.cache/p4-design/PLAN.md:1350); the
  key exec.risk.max_verdict_age_ms says 5000 (keys.py:2015). Pick one; this plan only needs one number.
- HL-03 (P4 lead): OP2 is append-only: recorded fields, risk.limits.fast.*, the authority size factor, the LOWER_BOUND
  depth and the FAST leverage preference. Nothing else in P4 changes. The AI_UNAVAILABLE gate stays (K1).
- HL-04 (P5 lead):
  - OP3: the origin PLAN, not_after, the touch-based cap reference, the manual lock for PLAN, the exit reasons and the
    events;
  - OP13: the spare single-use write connection;
  - HO13-03 moves aggTrade into Phase 10;
  - HO10-01 and HO10-02 are consumed by OP9 and OP11.
- HB-01 (brain lead, NOW, while B2 is not built; C-07): the vocabulary of 6.6. B2's plan block uses
  trader_domain/plan_vocab.py, a single module that the trigger engine also evaluates.
- HB-02 (brain lead, now): the ArmingV1 and ReviewV1 schemas of 6.10, the CallBudget purposes and their reservation
  order, the ARMING journal kind with the arm_ id, and the quota table of section 8. B17 "Outage: no new position" stays
  (K1).
- HLE-01 (learning lead):
  - LE8 lands in OP6, OP7, OP11 and OP12;
  - the CfLedger kinds of OP14;
  - the TrainingExample fields of OP18;
  - the PUMP cell is fed by the crp1 lineage's observations and the SurgeRecords;
  - the regime membership score is labelled UNCALIBRATED until M§72 (K12).
- HP12-01 (Phase 12 planner):
  - the L0 modules and the tape are the replay inputs;
  - the SL-C1 quarterly retest;
  - the Lab tests of the CRP proxy lineages need data.binance.vision 1m files (file by file, at the start of Phase 12,
    TRIAGE Q6).
- HL-05 (Linux lead): the scout account uid 1004, the scoutlink group and its supervisor row; ARM64_SPOT_TESTS appends;
  scout's memory counted inside trader-vps 5/6 GiB.

====================================================================================================
7. HARDENING ROUND (after OP18; independent adversaries; then V)
====================================================================================================

Rules for every adversary:
- It starts from this plan and the tree, never from the engineers' hand-offs (H5 alone receives the mutation lists).
- It may add tests and fixes defects at the root.
- It leaves gate OP-H<n> GREEN.
- It reports one line per finding: the attack, the failing test id before the fix, the fix.
- It adds no property file.

H1 Authority, budget and limit bypass (tests/unit/plans/test_hardening_authority.py). Tries to obtain an entry or
increase without a valid authority or beyond a limit:
- an arming expiring at the boundary (E against receipt against the corrected clock);
- a DISARM racing a fire;
- the scope mismatched by family, cluster or symbol;
- an exclusion ignored;
- size_factor > 1 smuggled through a decimal string;
- a replayed arm_ or pln_ id;
- a total outage in the middle of a fire;
- a renewal gap;
- the fast budget split across lineages, books or the UTC midnight on a host-clock jump;
- the slippage cap priced from the signal or from a stale touch;
- a plan valid_until race at fire_margin;
- free-text injection in plan, arming and review fields;
- a review that widens, extends or adds;
- benchmark paths;
- a manual-locked symbol;
- an AI write path to any new key.

H2 Timing, concurrency and restarts (test_hardening_timing.py):
- interleavings as named sequences: evaluate against recheck, a kill trip, a limit change, a position change between
  verdict and tx1;
- kill -9 at every journal point of plans, armings and exits;
- backward and forward clock steps; an UNKNOWN clock offset;
- stream gaps and reconnects across a cross;
- a scout crash and restart; scout seq gaps;
- a 3x and 5x burst replay with the shed ladder (pins never shed);
- the writer backlog above plans.store.max_backlog (admissions refused, exits never blocked).

H3 Data quality and degraded feeds (test_hardening_data.py). Every M§55 item must reach no entry, with the reductions
still approved:
- forged or aged DepthFacts; a LOWER_BOUND presented as EXACT;
- a stale warm frame; a missing 24 h volume; COIN-M volume in coin units;
- forceOrder used as complete; a tape gap; a stale OI poll;
- !bookTicker used for an entry spread;
- a forming bar; INSUFFICIENT_DATA warm-up;
- an unknown family; a closed TradFi session; a quarterly inside 48 h.

H4 Position arithmetic and protection (test_hardening_position.py), with Fraction oracles:
- leverage 1 to 125, multi-tier brackets, COIN-M inverse;
- every rounding direction;
- dust after every partial sequence;
- funding signs at 1h, 4h and 8h intervals;
- callbackRate rounding at 0.1 and 10;
- a break-even near mark (-2021);
- trailing against the fixed stop;
- replace-gap timing;
- cross-architecture: the goldens under `linux_gate.py arm64` with the pinned hashes compared.

H5 Mutation testing:
- re-applies every task's mutation list from scratch (about 110 lines);
- adds at least 20 of its own on the critical lines (comparisons, min and max, rounding modes, signs, clamps, coverage,
  expiry, the caps, the merge order);
- every survivor gets a killing named test;
- reports the full kill table.

V Final verifier (read-only):
- the gate twice on the same tree; arm64; perf; container; the thorough run.
- Scope scan:
  - no order-write code outside P5;
  - no new signed endpoint;
  - the restricted grant rows are exactly SCOPE-LATER for OppEngine, ArmingBook, PlanBook, TriggerEngine and FastLane
    (Phase 10) and ExitEngine (Phase 11);
  - the SCOPE-NET rows are exactly scout/link.py and sys/service/scan_client.py;
  - zero SCOPE-TRADE, CRED, PROC, URL or STREAM rows for Phases 10-11.
- git status and diff, read-only: no stray files, caches or secrets.
- The report matches the code.
- Then the lead asks the user to run `ctl plans status`, `ctl manage status` and `ctl bench trigger` on the router, and
  to approve closing Phase 11.

====================================================================================================
8. RUNTIME AND RESOURCE COST ON THE ROUTER (CCR2116: 16 x Cortex-A72 2 GHz, 16 GiB; trader-vps 5/6 GiB)
====================================================================================================

All CPU figures are laptop measurements (i9-12900H, CPython 3.14.6) times the UNVERIFIED planning factor of 6-10 per
core. M0 and the OP8 soak replace them.

CPU:

| Item | Quiet | Burst (5-10x activity) | Basis |
|---|---|---|---|
| scout: arrays, kline_1m for every pair, liquidations, features | 0.15-0.30 core | 0.25-0.45 core | LIVE per-message costs (websockets receive 5.2-6.2 us; json.loads 2.2-7.5 us; features about 1 us) x about 2,900 msgs/s quiet, 12,300 in a burst |
| core: Phase 3 strict mark array (existing) | 6-16% of a core; each frame blocks the loop 31-80 ms | same | LIVE 5.2-8.1 ms per frame on the laptop, 2 frames/s. OP4 switches to lazy per-symbol Decimal construction if M0 confirms the block |
| core: warm raw store (about 590 msgs/s) | 2-3.5% | 3-5% | receive only; decode on demand |
| core: hot lane, at most 40 symbols, conflated | 0.11-0.18 core | 0.5-0.87 core without conflation; bounded by plans.fast.coalesce_ms and hot.coalesce_ms, then the shed ladder | market-data report |
| trigger evaluation | under 1% | about 21 us per event at 80 plans per symbol on the laptop | LIVE toy evaluator 0.84-21.4 us |
| RiskGate.evaluate per fire | 1-6 ms per fire (UNVERIFIED) x at most 10 per 10 s | same | P4 bench about 2.5 ms per property example |
| regime v1 at 1h closes | about 165 ms per close, time-sliced | | architect estimate |

Core loop target: lag p99 at most 20 ms (shed ladder), and Guard and protection never shed.

Memory:

| Process | Estimate |
|---|---|
| scout | about 250-350 MB (interpreter, websockets and numpy about 120 MB; 1m bars 24 h for all pairs about 95 MB; 1h bars 30 days about 30 MB; feature state 30-60 MB) |
| core additions | under 150 MB (tier states, at most 390 raw warm frames of about 1 KB, hot books, PlanBook, TickTap) |

Both fit inside trader-vps 5 GiB high and 6 GiB max. The core baseline is UNVERIFIED until the brain plan's B12
measurement.

Disk (NVMe; ESTIMATES until the first week of OP5):

| Item | Estimate |
|---|---|
| tape: forceOrder | under 50 MB/day |
| tape: OI, ratio and basis 5m | about 20 MB/day |
| tape: kline_1m for every pair | about 30 MB/day gz |
| tape: hot aggTrade | 0.5-1 GB/day gz |
| tape: hot depth20 for at most 10 symbols | 0.15-0.25 GB/day gz |
| tape total | about 0.7-1.3 GB/day, so 63-117 GB at 90-day retention, inside the 200 GiB Lab cap |
| core.db records (plans, surges, scan summaries, latency, manage actions) | 5-20 MB/day |
| the scout bar-store snapshot | about 150 MB |

Network:
- Download about 0.2-0.25 MB/s compressed, so about 17-22 GB a day (ESTIMATE from LIVE deflate figures).
- Upload is negligible.
- If the line is metered (Q6), scan.kline_all.enabled and warm.enabled can be switched off. The universe view then comes
  from the arrays only (0.55-1.14 s old).

Binance REST weight (IP limit 2400 a minute; core governor share 0.5):

| Item | Cost |
|---|---|
| OI for hot and held symbols | at most 45 requests a minute at weight 1 |
| openInterestHist for eligible symbols | about 390 per 5 min at weight 0, counted against 1000 per 5 min per IP and shared with the recorder until OP5 retires it |
| fundingInfo | hourly, weight 0 |
| diff-book snapshots | weight 20 each, only for PIN_HELD and PIN_PLAN; churn at most about 4 a minute, so about 80 weight a minute at worst |
| scout warm-up after a cold start | about 8,230 weight once, at 300 a minute, about 28 min; a warm restart only fills gaps |
| 24 h volume and funding | no REST (they come from the arrays) |
| order flow | PAPER only (internal PaperVenue); zero exchange writes before GO LIVE |

Brain quota per provider per day, with Claude and Gemini only (early):

| Purpose | Claude | Gemini |
|---|---|---|
| FORECAST at 1800 s (Q1) | 48 | 48 |
| DISCUSSION at the cap of 12 | 36 | 48 |
| ARMING: 36 sheets, the RISK and FINAL roles alternating providers | 36 | 36 |
| MANAGE and FAST_REVIEW (at most 24 a day in total) | 12 | 12 |
| canary and repairs | 1-5 | 1-5 |
| Total | 133-137 | 145-149 |
| Cap | 150 | 150 |

- With the forecaster at 900 s the totals would be 181-185 and 193-197: over the caps, so armings would lapse late in
  the day (fail closed).
- With a wave-2 provider connected (Codex 150 a day, B13), ARMING and MANAGE move to its chain and the 900 s forecaster
  can return. CallBudget computes this; the portal shows it.

Gate cost (test strategist estimates; toy benchmarks x 3-6 for real code):
- per gate leg +65-127 s (legs run in parallel, so about 1.1-2.1 min of wall time; legs about 19-21 min after all
  planned phases);
- arm64 spot check +1.5-3 min;
- perf step 2-3 min per run (about 6 runs);
- the thorough exit 6-18 min once;
- mutations: about 110 listed plus at least 20 from hardening, so about 130 container runs of about 1 min (2-2.5 h,
  spread over the tasks);
- fixtures at most 3.5 MB gz;
- container memory far under the 4 GiB limit (551 MB baseline).

====================================================================================================
9. OPEN QUESTIONS FOR THE USER
====================================================================================================

Under his standing instruction the recommended defaults are taken unless he says otherwise. Items marked USER ACTION
need him to run something.

| # | Question | Recommended default |
|---|---|---|
| Q1 | While the brains' arming of the code rules is on, slow the brains' forecast cycle from 15 to 30 minutes, so the quota covers armings every 40 minutes and the reviews, until a further brain (for example Codex) is connected? | Yes |
| Q2 | Does the smaller fast budget (half risk, at most 2 positions, 0.5% daily loss) cover EVERY code rule plan, or only the second-scale fast rules (pump, cascade)? | Every code rule plan (the safer reading of his rule); revisit after paper evidence |
| Q3 | May the top-20 levels of the book serve as a LOWER BOUND of the depth within 0.5% for pairs without a full local book? It can only make a trade smaller. | Yes |
| Q4 | Run the all-market scan in a separate process with its own account and no key at all? | Yes; folded back into the main program only if the router measurement shows ample headroom |
| Q5 | Watch up to 40 pairs in full detail (book.max_symbols 25 to 40; the bound of 100 is unchanged)? | Yes |
| Q6 | Is the home internet line metered? The plan downloads about 17-22 GB a day (ESTIMATE). | Assume not metered; if it is, switch off the per-pair minute scan and the warm book (slower detection) |
| Q7 | When correlations change after entry and the book drifts over a cluster cap: review and break-even only, no forced sale? | Yes (manage.cluster.auto_reduce off) |
| Q8 | Should a sharp BTC rise also block new SHORTS on altcoins (it only blocks entries)? | Yes, measured against a random veto |
| Q9 | Use a pre-opened write connection that carries exactly one order and is then closed, saving about 0.2 s per order, after the router measurement confirms it? | Yes |
| Q10 | For fast rules, keep the pair's current leverage when it lies inside the safe range the Risk Engine computes (avoids a settings write at fire time)? | Yes |
| Q11 (USER ACTION) | Run now, on the router: the speed measurement (about 30 min, read-only, no key), and the one-line fix of the liquidation recorder URL (first check the file sizes under /data/tape)? | Yes; the lead sends labelled commands |
| Q12 | Show every day the "cost of the volume floor" (moves on pairs below his 5,000,000 USD floor that the bot could not trade)? The floor stays his limit. | Yes |
| Q13 | The pump hunter trades only pairs with at least 20,000,000 USD daily volume (stricter than his 5,000,000 floor), because thin pumps reversed by 45-105 bps in the sample? | Yes; learning may raise it, never below his floor |
| Q14 | Close Phase 10 with its own check and his approval before Phase 11 code starts (M§85)? | Yes |

Not questions; decided by his earlier rows:
- Nothing trades without the brains (K1): no deterministic fallback when every brain is down.
- SL-C1 stays a shadow lineage (K3).
- Paper first for every fast rule.
- The fast budget numbers (brain AMENDMENT 4), confirmed at the M§77 screen with the other limits.

====================================================================================================
10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
====================================================================================================

| Item | Why unverified | Settled by |
|---|---|---|
| CPU factor of the Cortex-A72 against the laptop (planning 6-10x) | no CCR2116 benchmark; the arm64 gate is QEMU on WSL2 (.cache/linux-gate/L1/run-0003/arm64.log) | M0; the OP8 soak |
| core loop lag under the stream plan; the blocking time of the strict mark-array decode on the router | not measured | M0; OP4 lazy decode if needed; OP13 perf and the router probe |
| arming lookup + trigger + RiskGate.evaluate below 1 ms p99 on the router | P4 not built; A72 cost unknown | OP13 perf (amd64) and `ctl bench trigger` (router) |
| TCP+TLS handshake time and idle survival of a pre-opened connection at the fapi edge | only the TCP connect (105 ms) is measured | M0; OP13 |
| the time from SUBSCRIBE to the first frame on the router (laptop: 0.27-0.48 s) | laptop line only | M0 |
| the futures WebSocket connections-per-IP limit | not documented | Phase 3 caps reconnects at 30 an hour per host; observe in the OP8 soak |
| whether the deployed recorder is the repo copy, and whether its USD-M liquidation file is empty | no router access | P0-2 (file sizes under /data/tape) |
| forceOrder "latest" (stream page) against "largest" (change log 2026-04-10) | conflicting documents | count and size per symbol-second on the fixed recorder's tape before V6 thresholds are fitted |
| COIN-M rows in the merged all-market arrays and in forceOrder | LIVE showed st = 2 rows in the ticker and mark arrays; COIN-M forceOrder wording unconfirmed | OP4 decoder goldens; the tape |
| aggTrade push cadence (DOC 100 ms; LIVE E - T 110-150 ms) | one BTC window, n 119 | the OP5 tape |
| openInterestHist publication lag | not measured | OP5 poll timestamps |
| whether two stop orders can coexist, and new-before-old protective replacement (BX-PROBE-06) | P5 probe pending | P5; OP16 falls back to P5's replace gap |
| reduce-only acceptance during TradFi NO_TRADING | not probed | P5; no exit plan depends on it (PM-4) |
| a reduce-only trailing order whose quantity exceeds the position after partial TPs | not probed | SimExchange model in OP16; a P5 probe |
| whether funding on an isolated position is taken from its isolated margin | not read yet | OP15, from the Binance documentation |
| a regime "posterior" | the classifier is threshold-based | M§72 calibration in Phase 14; until then a labelled membership score (K12) |
| any edge in following pumps or fading cascades | first looks only: n small, about 128 cells inspected, selected samples | SIMULATION and PAPER records (OP12-OP14); the Phase 12 Lab with DSR and PBO |
| the catch rate from home | depends on real fills | the OP14 records; the portal |
| the 5 ms counterfactual | a model, not a measurement | labelled ESTIMATE forever |
| tape disk use per day | estimate | the first week of OP5 |
| the CCR2116 RouterOS cpu-list format for pinning the scout | brain plan open item | Linux lead at the OP8 deploy |
| quota realism with Claude and Gemini only | depends on real call counts | CallBudget telemetry after OP10; Q1 |
| the network of the home line (metered or not) | not asked yet | Q6 |

========================================================================
AMENDMENT 1 2026-10-15 (the user, decisions made while this plan was being written)
========================================================================
Sources: docs/spec/readme-answers.md rows "Nothing trades without the brains", "The fast path never runs without the brains; the brain project grows by selection" (with its SPEED part) and "Live from the first day, learning as we go"; P4 AMENDMENT 3; brain plan AMENDMENT 4 and its addenda; P12 AMENDMENT 1.
- NOTHING TRADES WITHOUT THE BRAINS is enforced by the Risk Engine (authority_ref, RISK.NO_BRAIN_AUTHORITY, P4 AMENDMENT 3) and again by the order manager; every OP task that creates an entry intent fills authority_ref, authority_kind, authority_valid_until_utc_ns and authority_scope from the covering plan or arming; risk-reducing actions and the MANUAL book never need it.
- SPEED: at fire time only local in-memory work runs (arming lookup, trigger, RiskGate.recheck, an order prepared while armed, sent on an open connection); the OP latency tests pin below 1 ms at p99 for that local path on amd64 and arm64; arming renewal starts at two thirds of its validity.
- LIVE FROM THE FIRST DAY replaces "paper first for every fast rule" (line 2406) and "every rule starts in shadow, then paper": a rule or plan kind that passes the Phase 12 backtest gates may trade LIVE at probation size (m_state 0.5) from the first day, inside the fast-path budget and only while armed; a rule that fails them, or has none yet, stays in SHADOW; shadow and paper of every rule keep running in parallel as comparison data. There is no calendar wait before GO LIVE.
- KNOWLEDGE CANON (same day): the 60 ADOPT canonical rules of .cache/knowledge/CANON.md (causal pivots, close-confirmed breakouts, range box, candle and volume measures, Weis waves, volume sanity, trend state and strength, breadth, relative strength against BTC, the protection rules) are the measurement and filter vocabulary of the scanner and of the trigger grammar; they never open a trade by themselves. E3 taken (conservative): no trigger on a forming pattern; early entries exist only as pre-registered Lab arms with their own level trigger. E13: new grammar primitives (BREAK_UP/BREAK_DOWN, FAILED_BREAK, channel_exit, vsa_event and the others listed in CANON.md) enter only through a reviewed code release by the development lead, never at run time and never by an AI.
- ROUTER BENCHMARK, lane P0-1 (measured 2026-10-15 ~20:35 UTC from the main loop, inside trader-vps, Python 3.14.8, nice 10, while the archive mirror and the recorder were running; same captured frames and scripts as the laptop figures; results in .cache/p10-design/marketdata-feasibility/router_bench_2026-10-15.json, scripts bench_router.py and wsbench_router.py = bench.py without the Phase 3 decoder, which needs the program installed):
  - stdlib JSON decode and the float feature prototype: router/laptop factor 5.0-6.3x (bookTicker 12.1 us vs 2.2; depth@100ms 54.8 vs 10.0; !markPrice@arr@1s 2565 us per frame; !miniTicker@arr 994 us; !ticker@arr 1721 us; ticker-array feature update 2371 us vs 474 for about 165 rows; aggTrade feature 15.8 us; kline feature 20.5 us). The Phase 3 strict decoder (laptop 5205 us per !markPrice@arr@1s frame) is therefore about 26-33 ms per frame on the router: about 3% of one core at 1 frame per second.
  - WebSocket receive with websockets 17.2 (client CPU per message on loopback): about 54-57 us per small message on the router against 3.6-6.2 us on the laptop (9-15x: the per-message asyncio and framing overhead dominates, not the bytes); a 165-row ticker array costs 163 us (2.6x). permessage-deflate adds 40-70% CPU per message (535 us for a ticker array with deflate). CONSEQUENCES for OP4 and OP8: prefer the all-market array streams over many per-symbol streams; budget about 60 us of receive CPU per message plus decode for every per-symbol stream on the hot set (40 symbols of bookTicker at a few hundred messages a second each is a noticeable share of one core: keep the hot set's per-symbol streams to what the triggers need, or split them over processes); no compression for small-message streams. The planning factor 6-10x of section 4 is replaced by these measured figures.


========================================================================
P10 AMENDMENT 2 2026-10-16 (multi-venue: Binance + Bybit + OKX; source .cache/mv-design/PLAN.md section 4.11)
========================================================================
**P10 AMENDMENT 2.**
- Routing at FIRE (MV25), with the RouteRecord in tx1.
- PreparedEntries per (reference symbol, venue).
- MissedLedger NO_ROUTE.
- OP8 scout over three venues (MV26).
- G8 uses the chosen venue's cost.
- K32: SL-C4 is cross-venue from official keyless sources (MV13).
- K34: the two-leg primitive exists (MV15, MV23).
- P10-M0 adds keyless time-endpoint RTT and offset probes to Bybit and OKX.
- Triggers evaluate on the signal venue.

**P12 and LE amendment.**
- BT-5 and BT-6 import the Bybit and OKX mirrors.
- BT-9 builds cost and latency models per venue; BT-10 LabVenue takes a VenueProfile.
- BT-16: an OTHER_VENUE_CANDIDATE becomes promotable with venue_scope = the venues where it passed (P12 PLAN:1532 updated).
- SL-C7 spec.
- LE:
  - TrainingExample carries segment and venue_id;
  - L8 COST_MODEL is keyed by (venue_id, family, tercile) and L7 throttles by (venue_id, symbol);
  - the routing formula is code and is never learned.

- **P10 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - OP13 SpareWriteConnection lives in the gate. exec.write.spare_per_host and exec.write.spare_max_age_s retire from core; the gate's frozen constants (2 spares per write host, GENERAL and PROTECT) replace them. OP13's perf step gains a two-process mode (core plus a stub sbox over a real Unix socket), so K6 (b) includes the hop.
  - K6 (b) includes the gate; K6 (a) is unchanged; K6 (c) perf runs with the CIJ journal on. sbox's market view decodes large documents incrementally with GIL yields (si-design 4.4; PC2-12), and OP13's two-process perf mode includes an exchangeInfo and a Kraken instruments reload in the window.
  - The trigger and fast paths are CORE class.
  - Missed-opportunity reasons gain GATE_REFUSED and GUARD_BLOCKED (counted on LIVE only).
  - OP10: ArmingV1 carries the AuthorityStatement v1 sub-object, kind ARMING, and the arming RISK answer carries objection_level with the AdvisorV1 enum, so sbox applies the risk veto to armings too (si-design 4.7 rule 4). FINAL emits it; core's re-validation refuses an arming without it. Its golden must register under SI6A's authority.register.

========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Web check of this plan's UNVERIFIED items: official sources only, accessed 2026-10-23; no login, key, account, router or
download action. One file per fact (question, answer, quote, URL, date): C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/p10-p12/ (INDEX.md).
The original lines above are NOT rewritten; corrections are stated here. Verdicts: VERIFIED, CONTRADICTED, STILL UNVERIFIED,
NOT WEB-VERIFIABLE (needs <what>). Line numbers are this file's.
- F01 NOT WEB-VERIFIABLE (needs the router benchmark; already measured in P10 AMENDMENT 1, which settles it). Settles PLAN:283, 659, 2293, 2415 (Router CPU factor against the laptop (planning 6-10x)): no web source can give the ratio; hardware confirmed (AL73400, 16 x 2 GHz ARM64, 16 GB); settled by AMENDMENT 1's router benchmark (5.0-6.3x decode, 9-15x WS receive). URL: https://mikrotik.com/product/ccr2116_12g_4splus
- F02 NOT WEB-VERIFIABLE (needs M0 / OP13 perf and the router probe). Settles PLAN:2416 (Core loop lag under the stream plan; strict mark-array decode time on the router): needs M0 / OP13 on the router. URL: none (not web-verifiable)
- F03 NOT WEB-VERIFIABLE (needs OP13 perf on amd64 and `ctl bench trigger` on the router). Settles PLAN:2305, 2417 (Arming lookup + trigger + RiskGate below 1 ms p99 on the router; RiskGate.evaluate 1-6 ms per fire): needs OP13 perf and `ctl bench trigger` on the router. URL: none (not web-verifiable)
- F04 NOT WEB-VERIFIABLE (needs the brain plan's B12 measurement and the P3 benchmark kit on the router). Settles PLAN:2317 (Core memory baseline (B12) and router memory for lab work): needs the B12 measurement on the router. URL: none (not web-verifiable)
- F05 NOT WEB-VERIFIABLE (needs the M0 / BT17 handshake probe and idle-survival test from the router). Settles PLAN:659, 2418 (TCP+TLS handshake time to fapi (TLS about 105 ms) and idle survival of a pre-opened connection): TLS 1.3 = one extra RTT after TCP (RFC 8446 s.2) supports the 105 ms assumption; actual version, time and idle survival need the M0/BT17 probe. URL: https://www.rfc-editor.org/rfc/rfc8446.html
- F06 NOT WEB-VERIFIABLE (needs M0). Settles PLAN:2419 (Time from SUBSCRIBE to the first frame on the router): needs M0. URL: none (not web-verifiable)
- F07 VERIFIED. Settles PLAN:2420 (Futures WebSocket connections-per-IP limit): still undocumented for USD-M market streams; documented: 10 incoming msgs/s and 1024 streams per connection, 24 h validity. URL: https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams
- F08 NOT WEB-VERIFIABLE (needs `ls -la /data/tape/liquidations/*` on the router, a labelled user command, P0-2 / Q1). Settles PLAN:2421 (Deployed recorder = repo copy; router liquidations/um empty and cm holding merged events): needs the router `ls` (P0-2 / Q1); the documents make the hypothesis consistent (legacy fstream /ws silent for /market streams; dstream carries merged UM+CM). URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice
- F09 STILL UNVERIFIED. Settles PLAN:2422 (forceOrder snapshot: "latest" (stream page) against "largest" (change log 2026-04-10)): the official conflict is real and unresolved (stream pages 'latest', change log 2026-04-10 'largest'); treat as SAMPLE; settled on the tape. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
- F10 VERIFIED. Settles PLAN:2423, 936, 1000 (COIN-M rows in the merged all-market arrays and in forceOrder): CM-UM notice: all-market arrays incl. !forceOrder@arr carry UM and CM rows, st 1 = UM, 2 = CM. URL: https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
- F12 VERIFIED (documented 100 ms; the live cadence is measured on the OP5 tape). Settles PLAN:2424 (aggTrade push cadence (DOC 100 ms)): documented 100 ms aggregation confirmed; live nq since 2025-12-31; live cadence from the OP5 tape. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Aggregate-Trade-Streams
- F13 NOT WEB-VERIFIABLE (needs BT4 first_seen_ns / OP5 poll timestamps). Settles PLAN:2425 (Publication lag of openInterestHist and the other 5m statistics): no published lag (needs BT4 first_seen_ns); doc: no-trade periods are omitted and never backfilled; history 1 month (COIN-M 30 days). URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics
- F14 VERIFIED. Settles PLAN:1037 (COIN-M 5m statistics endpoints (paths, parameters, history depth) and COIN-M open-interest history): openInterestHist (pair, period; contractType optional), takerBuySellVol (pair, contractType, period), basis (pair, contractType, period) on dapi; latest 30 days; weight 1. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
- F15 STILL UNVERIFIED. Settles PLAN:2049, 2426 (Two stop orders coexisting; new-before-old protective replacement (BX-PROBE-06)): not documented; docs: stops are algo orders that cannot be modified, no pre-trigger margin check, per-symbol MAX_NUM_ALGO_ORDERS and 200 per account; P5 probe still needed. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/common-definition
- F16 STILL UNVERIFIED. Settles PLAN:1958, 2427 (Reduce-only acceptance during TradFi NO_TRADING): undocumented; equity TradFi perps trade 24/7 (Academy); commodity perps reportedly 24/5 since 2026-09-15 (secondary only); P5 probe. URL: https://www.binance.com/en/academy/articles/how-to-trade-stock-perpetual-contracts-on-binance
- F17 STILL UNVERIFIED. Settles PLAN:2428 (A reduce-only trailing order whose quantity exceeds the position after partial TPs): trigger-time behaviour undocumented (FAQ covers placement rejection only); SimExchange model + P5 probe. URL: https://www.binance.com/en/support/faq/summary-of-failed-orders-in-binance-futures-360039707291
- F18 VERIFIED. Settles PLAN:2002, 2429 (Is funding on an isolated position taken from its isolated margin?): funding comes from the futures account's available balance; position margin only when that is insufficient (FAQ); OP15 golden: drift 0 in the normal case. URL: https://www.binance.com/en/support/faq/introduction-to-binance-futures-funding-rates-360033525031
- F19 NOT WEB-VERIFIABLE (needs the M§72 calibration in Phase 14). Settles PLAN:2430 (A regime "posterior"): needs the Phase 14 calibration. URL: none (not web-verifiable)
- F20 NOT WEB-VERIFIABLE (needs SIMULATION/PAPER records and the Phase 12 Lab with DSR and PBO). Settles PLAN:2431 (Any edge in following pumps or fading cascades): needs the Phase 12 Lab and the records. URL: none (not web-verifiable)
- F21 NOT WEB-VERIFIABLE (needs the OP14 records). Settles PLAN:2432 (The catch rate from home): needs the OP14 records. URL: none (not web-verifiable)
- F22 NOT WEB-VERIFIABLE (stays a labelled ESTIMATE). Settles PLAN:2433 (The 5 ms counterfactual): stays a labelled ESTIMATE. URL: none (not web-verifiable)
- F23 NOT WEB-VERIFIABLE (needs the first week of OP5). Settles PLAN:2434 (Tape disk use per day): needs the first OP5 week. URL: none (not web-verifiable)
- F24 NOT WEB-VERIFIABLE (needs `/container print detail` and a test value on the router at the OP8 / LX deploy). Settles PLAN:2435 (CCR2116 RouterOS cpu-list format and numbering (2-15) for pinning): cpu-list exists (pins the whole container) but its format/numbering is undocumented; needs the router at deploy. URL: https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container
- F25 NOT WEB-VERIFIABLE (needs CallBudget telemetry after OP10; Q1). Settles PLAN:2436 (Quota realism with Claude and Gemini only): needs CallBudget telemetry. URL: none (not web-verifiable)
- F26 NOT WEB-VERIFIABLE (needs the user's answer, Q6 / Q20). Settles PLAN:2437 (Home line: metered or not, line speed and data cap): needs the user's answer (Q6 / Q20). URL: none (not web-verifiable)
- F38 VERIFIED. Settles PLAN:376, 1712 (SL-C4 official announcement source with timestamps): official CMS announcement WebSocket exists (publishDate ms) but needs an API key + signature and has no history; SL-C4 stays FORWARD_ONLY. URL: https://developers.binance.com/docs/cms/general-info
- F44 VERIFIED (REPO evidence, not web). Settles PLAN:448, 458, 545 (H-3: the Phases 10-11 design puts the trigger engine, features and regime in L0): REPO: P10 4.2/4.4 put plan_vocab, plan_eval (with intent_of_plan), rule_specs, scan_features, regime_v1, surge in L0; available_ns and prefix-invariance not named. URL: REPO
CONTRADICTED (corrected fact; task text that must change):
- I1 PLAN:1037 (COIN-M /futures/data endpoints cost IP weight 1, not 0). Corrected fact: the COIN-M /futures/data endpoints on dapi (openInterestHist, takerBuySellVol, basis) cost IP weight 1 per request; only the USD-M ones are weight 0, and the '1000 requests/5min' note is documented for USD-M openInterestHist only. Task text that must change: PLAN:1037 'dapi equivalents | as documented' must read IP weight 1 per request, counted on the dapi IP weight counter. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
Related findings on lines not tagged UNVERIFIED:
- I2 UPDATE (exchange limit changed; the plan's clamp stays valid). PLAN:1950, 2262 (TRAILING_STOP_MARKET callbackRate maximum raised from 10 to 20): exchange max is 20 since 2026-10-23; the clamp at 10 is now a policy cap. P10 PLAN:1950 and the mutation PLAN:2262 may keep 10 as a policy cap; if the cap is meant to equal the exchange maximum, it becomes 20 (read from the docs, not inferred). URL: https://developers.binance.com/docs/derivatives/change-log
- I3 VERIFIED. PLAN:1951 (200 conditional orders per account): confirmed by the change log 2025-12-29. None. URL: https://developers.binance.com/docs/derivatives/change-log

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Independent review of the lane D section above (review-findings.json, group p10-p12), re-checked on official sources,
accessed 2026-10-23; no login, key, account, router or download action. Each finding is REAL (corrected here) or
REJECTED (with the reason). No earlier line is rewritten; where this list differs from the lane D section, this list
wins. Corrected evidence files: C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/p10-p12/ (INDEX.md; originals in
pre-review/); the worktree copy named in the lane D section still holds the pre-review files. Line numbers are this file's.
REAL corrections:
- F18 (finding HIGH). Corrected verdict: STILL UNVERIFIED (was VERIFIED). The funding FAQ cited above never names
  isolated or cross mode. The official USD-M user-data-stream page says a FUNDING FEE in an isolated position pushes
  ACCOUNT_UPDATE with the balance B plus the position message P of that isolated position (P carries iw, the isolated
  wallet), and a crossed position gets no P message; that implies funding moves the isolated wallet. Changes: the F18
  line above ('OP15 golden: drift 0 in the normal case') is withdrawn. OP15 (PLAN:2002-2003) writes no drift-0 golden
  and keeps the conservative case (funding changes the isolated margin and so the liquidation price); PLAN:2429 stays
  open until P5 reads positionRisk isolatedWallet / isolatedMargin just before and just after one funding time.
  URL: https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Balance-and-Position-Update
- I1 (finding MEDIUM). Corrected verdict for this plan: VERIFIED / resolved, not CONTRADICTED. PLAN:1037 'dapi
  equivalents | as documented | where the documentation lists them' makes no weight-0 claim; the documented value is
  IP weight 1 per request for dapi openInterestHist, takerBuySellVol and basis, tracked from dapi's own used-weight
  response header (the docs do not say whether dapi and fapi share one limit). The I1 entry under 'CONTRADICTED' above
  is withdrawn for this plan; it stays CONTRADICTED in the P12 plan. Corrected-fact wording: drop 'only'; the note 'IP
  rate limit 1000 requests/5min' appears on USD-M openInterestHist, globalLongShortAccountRatio and (legacy page)
  takerlongshortRatio, not on basis. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics and https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Long-Short-Ratio
- F14 (finding LOW; evidence file only). Verdict stays VERIFIED. The change log entry of 2026-08-14 fixed symbol to
  pair on topLongShortAccountRatio only and corrected openInterestHist contractType from documented-as-required to
  optional; takerBuySellVol and basis are not in it. No plan text changes. URL: https://developers.binance.com/docs/derivatives/change-log
- F44 (finding LOW; evidence wording). The verdict on the design placement (PLAN:448-458, 545) stays VERIFIED (REPO).
  Corrected repository note: plan_vocab, plan_eval, arming, scan_features, btc_state, regime_v1, surge and manage_eval
  exist only as untracked work in progress in the worktree project-status-remaining-dd262f; rule_specs.py is not
  written and intent_of_plan is not implemented yet (plan_eval.py defers it to OP6). No plan text changes. URL: REPO
- F15 (finding LOW; quotation). Verdict stays STILL UNVERIFIED. The joined quotation is split into its two change log
  entries: 2025-11-06 (untriggered conditional orders cannot be modified) and 2025-12-29 (200 conditional orders across
  all symbols). No plan text changes. URL: https://developers.binance.com/docs/derivatives/change-log
- F09 (finding LOW; note). Verdict stays STILL UNVERIFIED. The citation is 'change log entry 2026-04-10' with no
  effective date: the entry's 'Effective Date: 2026-04-14' line sits above its COIN-M positionSide/dual bullet and the
  page does not tie it to the USD-M liquidation bullet. No plan text changes. URL: https://developers.binance.com/docs/derivatives/change-log
- I2 (finding LOW; label). The label is UPDATE, as in the I2 line above, the I2 file and INDEX.md; only the
  researcher's returned report said CONTRADICTED. Fact reconfirmed: the change log entry of 2026-10-23 raises the
  TRAILING_STOP_MARKET callbackRate maximum from 10 to 20. No file or plan text changes. URL: https://developers.binance.com/docs/derivatives/change-log
- Wording (finding LOW). In the lane D section above, 'Settles PLAN:...' must be read as 'Concerns PLAN:...' for every
  entry whose verdict is NOT WEB-VERIFIABLE or STILL UNVERIFIED (now including F18): those lines are not resolved
  by the web check. F38's label is 'VERIFIED (exists; keyed, forward-only, no history): SL-C4 stays FORWARD_ONLY': the
  official CMS announcement WebSocket exists with publishDate, but needs an API key and a signature and documents no
  history, so it does not meet K32's 'official keyless sources' (PLAN:2461) or P12's SL-C4 exit condition; PLAN:376-377 and the keyless exchangeInfo-diff route of PLAN:1712 (K32) are unchanged. URL: https://developers.binance.com/docs/cms/general-info
REJECTED findings: none (all 8 findings of the review were confirmed on the official sources above).
Verdict counts after this correction (both plans, INDEX.md): CONTRADICTED 2, NOT WEB-VERIFIABLE 26, STILL UNVERIFIED 8,
UPDATE 1, VERIFIED 10. F30 concerns only the P12 plan; see the same subsection there.

========================================================================
AMENDMENT 2026-10-29 (Claude, lead readings)
========================================================================
Author and authority: Claude (session 85437152), lead of phases 7-10 at the user's word (docs/spec/readme-answers.md,
the two 2026-10-29 rows: build now, the formal phase exit after phases 5 and 6). Scope: the readings the Lane E reports
of 2026-10-23 left open for the lead (.cache/claude-85437152/laneC/OPE-6.json: impl.open_issues 1-9 and
fix.open_issues (a)-(e); OPE-7.json: fix.deviations_from_plan (a)-(f)) and item R0 / step 2 of
.cache/claude-85437152/p7-p10/p9p10_map.md. The Lane E modules are on main since PR24 (f49240632): src/trader_domain/
plan_vocab.py, arming.py, plan_eval.py, scan_vocab.py, scan_features.py, btc_state.py, surge.py, regime_v1.py,
scan_rank.py, tests/unit/trigger/ and tests/unit/scanner/. Every code fact below was read on origin/main 449b605f0.
No earlier line is rewritten; where this amendment differs from an earlier line of this file, this amendment wins.
Each decision gives its reason, the task that implements it, the test that must fail without it (L9) and the
mutation to kill (L12). No decision raises a limit, loosens a guard or waives a gate, and none needs the user (V10's
approval stays his). "OP6-R" and "OP7-R" below name one small new task: this amendment's decisions put into the
merged Lane E code (see the order in .cache/claude-85437152/p7-p10/P10-1-readings/op-order.md).

LR-1 V1 VOLUME_RATIO BASELINE (OPE-6 open issue (a); review findings 0.9 and 1.6; the B2_SEMANTICS refusal)
- Facts: 6.6 lists V1 without a baseline; the trigger oracle README (.cache/p10-design/oracles/README.md:42-49) names
  the gap and reads "60 bars, median". B2 says "recent mean" only in two docstrings of src/trader_domain/
  brain_outputs.py (line 143, MIN/MAX_VOLUME_RATIO; line 382, VolumeFrame). The brain.decision.v1 schema, the brain
  prompts on main (src/trader/agent/brain/) and PR #31's agent files carry no VOLUME_RATIO wording. Until now
  plan_vocab._b2_volume refuses every B2 VOLUME_RATIO with FaultCode.B2_SEMANTICS (fail closed).
- DECISION: V1's baseline is the MEDIAN quote volume of the 60 closed bars of the same tf immediately before the
  evaluated window (plan_eval.BASELINE_BARS = 60, as built). One meaning for every user of the word: TV v1 V1, B2's
  VOLUME_RATIO, OP7's VR_60 and the hot V1 form (LR-7 item 5). B2's mean wording is corrected, never forked (HB-01).
- Reasons: (1) the plan's only explicit 1m volume baseline is OP7's "VR_60 = vol(60 s) / the median 1m vol of the
  last 60 bars" (line 1242), and the architecture's feature MI-F02 is "ratio to rolling median"
  (docs/MARKET_INTELLIGENCE.md:215); K21 makes TV v1 the one vocabulary, so a trigger may not mean something other
  than the scanner feature that nominated the pair. (2) Bar volume is right-skewed: a mean baseline is inflated by the
  very spikes the ratio is meant to find (after one pump the next is masked); the median is not. (3) It costs no
  schema bump: only two docstrings say mean, and B2's 1..50 bound is unchanged.
- OP6-R: restore the B2 migration VOLUME_RATIO -> V1 GE ratio_min, tf = the B2 timeframe, window_s = one bar of it;
  remove FaultCode.B2_SEMANTICS (L16: nothing produces it any more; no refusal carrying it was ever persisted); the two
  brain_outputs.py docstrings say "the median quote volume of the 60 closed bars before it" (a Phase 9 file that no
  open PR touches; same PR); any later B8 prompt text about VOLUME_RATIO says median. Tests:
  test_b2_volume_ratio_is_refused_until_the_lead_settles_v1s_baseline becomes a migration golden for the B2 frames, and
  test_v1s_median_baseline_and_b2s_mean_answer_differently_on_skewed_volume becomes "a migrated B2 trigger and V1
  decide alike on the skewed series". Mutations: the migration refusal kept; a mean baseline.

LR-2 STATE REF ENUMS: S4, S6, S8, C6 AND S5'S REF (OPE-6 open issue (b); finding 0.3; UNPINNED_REF_KINDS)
- Facts: KindRule.refs is closed for S1 {SHOCK_UP, SHOCK_DOWN} and S3 (the K13 groups without UNKNOWN).
  plan_vocab.UNPINNED_REF_KINDS = {S4, S6, S8, C6}: every ref of them, and S5's optional ref, is refused
  (REF_NOT_FOR_KIND). A ref-less S5 is accepted as a boolean token, although nothing produces it.
- RULE: a ref kind is admissible only when (1) its token enum is pinned here and (2) the L0 function that defines
  those tokens is on main. It enters KindRule.refs in the change that lands (2), with the kind-table digest
  (tests/unit/trigger/test_plan_vocab.py KIND_TABLE_SHA256) re-pinned and HB-01 re-sent to the Phase 9 owner.
  Reason: a ref without a closed enum fails open under NOT and in an INVALIDATION (finding 0.3), and a word without a
  producer lets a brain write plans that silently never fire; a refusal at admission tells the brain at once.
- C6 SESSION_STATE: PINNED NOW. refs = the Phase 3 enum market_models.SessionType without UNKNOWN: {PRE_MARKET,
  REGULAR, AFTER_MARKET, OVERNIGHT, NO_TRADING}. Token: the session type of the symbol's SessionGroup at the evaluated
  time (Phase 3 SessionState); a published UNKNOWN, or a symbol without a session group (crypto), reads UNKNOWN.
  Admissible from OP6-R. Publisher (OP9 / the OP11 tape wiring): at every session change and at least once an hour,
  inside the 2 h state age.
- S5 DONCHIAN_BREAK: ref becomes REQUIRED with refs {UP, DOWN}, and tf becomes REQUIRED. Tokens per closed bar of tf:
  UP when the bar's close is above the highest high of the 20 closed bars before it, DOWN when below their lowest
  low, INSIDE otherwise (close-based, never wick-based: CANON E3 and MI-DET02; 20 = regime_v1.DONCHIAN_BARS; the
  baseline excludes the evaluated bar, 6.6). INSIDE is a token, never a ref. Reason: S5 is one of the four DATA price
  predicates that satisfy a TRIGGER's mandatory strict price condition, and a directionless break would let a
  downside break satisfy a LONG plan. The defining function lands with OP7's completion (OP7-C); until then S5, with
  or without ref, is REFUSED (a change from today's accepted, never-produced ref-less S5).
- S4 TREND_STATE, S6 RANGE_STATE, S8 VOL_REGIME: stay REFUSED through Phase 10; no Phase 10 task produces them. S4's
  production state is chosen by the Phase 12 Lab (CANON E4 "LAB DECIDES (which state)", T016 / CIQ-REG-02) and takes
  its tokens from the MI section 6 trend-axis codes; S8 takes the MI section 6 volatility-axis codes plus one code for
  "neither", fixed by its producer; S6 comes from the CANON range box. Each is pinned by the task that builds its
  producer, in a reviewed code release (CANON E13). Phase 10 plans use S3 REGIME_IS (TREND_UP, TREND_DOWN, RANGE,
  EXPANSION, STRESS), P5 RANGE_POSITION, S7 COMPRESSION and P3 RETURN in SIGMA instead.
- Tests: S4/S6/S8 keep their refusal tests. New (OP6-R): C6 accepts each of the five refs and refuses UNKNOWN and an
  invented token; a crypto symbol's C6 reads UNKNOWN; S5 without ref is refused (REF_REQUIRED). With OP7-C: S5 IS UP
  and IS DOWN accepted; token INSIDE reads FALSE for both refs; token UNKNOWN reads UNKNOWN. Mutations: UNKNOWN among
  C6's refs; S5's ref optional again; INSIDE read as TRUE.

LR-3 READINGS R-1, R-2, R-5, R-7 (OPE-6 open issue (c); findings 0.0, 0.1, 0.2, 0.5, 1.1, 1.4)
- R-1 edge seed: CONFIRMED as built (plan_eval docstring R-1: at the start of a judged stretch the TRIGGER counts as
  FALSE when a cross of its ALL part, or an ANY group made only of crosses, was FALSE at the previous evaluation), with
  one change from LR-5: at activation the side must be known and not followed by a gap; "fresh" is dropped. Reason:
  6.6 "CROSS_* are relative to the side at activation" and "firing ... on the FALSE-to-TRUE transition ... after
  activation": a cross plan is FALSE at activation, so the first crossing trade is an edge whatever came before it.
- R-2 gaps judged by E: CONFIRMED. A gap whose E is at or after the E of the observation that gave the side at
  activation forgets that side, whenever the gap event arrived; a late observation never counts as a cross; two gaps
  in a row keep the side from before the first. Reason: 6.6, time is E, never arrival.
- R-5 suspension: CONFIRMED. Every block, ARM included, is read at every evaluation; an UNKNOWN INVALIDATION suspends
  the event, the edge memory becomes UNKNOWN and the ARM's value is not used. Reason: an INVALIDATION may only kill
  (TP-6 "adding an invalidation never creates a fire"); an ARM cross seen while suspended must never open a window
  minutes later (finding 1.1).
- R-7 reduces: CONFIRMED. A REDUCE or CLOSE passes only the receipt clock (CLOCK_UNKNOWN) and G4. Reason: L3 (REDUCE,
  CLOSE, tightening and CANCEL_ENTRY never wait for a brain, data, a trip or an arming); EXEC_OK's reduce-only and
  delivery-cutoff states are exactly when a reduce must go. G4 stays because it is the plan's own validity and needs
  the clock; protective stops live on the exchange (P5) and never wait for a trigger plan.
- No code change beyond LR-5; the pinning tests of OPE-6 fix.tests_added stay.

LR-4 S1/S2 AGE 70 S AND THE REPUBLISH CONTRACT (OPE-6 open issue (c); findings 1.0 and 1.5)
- CONFIRMED: TriggerParams.btc_state_max_age_ms = 70,000 (one 1m bar plus bar_grace_ms 10 s) for S1, S2 and G6; a
  later binding may only lower it (upper bound 70,000). The S1 token is OP7's BtcState, or SHOCK_BOTH while both
  latches hold (plan_eval.btc_shock_token); BTC_LATCHES is the closed list; UNKNOWN or any other token reads UNKNOWN
  and G6 skips entries (G6_BTC_UNKNOWN).
- TAPE CONTRACT, binding on OP9 (BtcWatch) and the OP11 wiring: the GLOBAL S1 token and the GLOBAL S2 boolean are
  published at every BtcState change and at every BTCUSDT 1m bar close. S2 is TRUE iff BtcState is CALM, FALSE for
  NORMAL, SHOCK_UP, SHOCK_DOWN and SHOCK_BOTH, and the token UNKNOWN when BtcState is UNKNOWN. A healthy publisher so
  never lets S1/S2 pass 70 s; a stopped one blinds G6 within 70 s (fail closed). BtcState itself turns UNKNOWN when
  the BTC mid is older than 5 s, so the 70 s age matters only when the publisher stops.
- Reason: 6.6 says states change at a bar close and OP7 evaluates the BTC state at every mid; the generic 2 h state
  age let G6 trust a stopped publisher for two hours (finding 1.5). Tests (OP11): the publisher emits at each change
  and each bar close; S2 follows the mapping for all five values. Mutations: S2 TRUE for NORMAL; the bar-close publish
  removed.

LR-5 STALE-SYMBOL CROSS CADENCE (OPE-6 fix open issue (d))
- Facts: plan_eval._Pass.advance gives UNKNOWN for a cross slot whenever its price stream is older than the source's
  max age (fresh_last; LAST 5 s), and first_memory wants a fresh side. An evaluation during more than 5 s of silence
  (a ClockTick, a GLOBAL state, the S1/S2 republish of LR-4) therefore breaks the edge, and the next real cross on an
  illiquid symbol never fires, while the same cross fires when nothing was evaluated in between: the decision
  depends on the evaluation cadence, not on the market.
- DECISION (the report's second proposal): a known side on a continuous stream stays known whatever its age. A cross
  slot is UNKNOWN only when no side is known (no observation yet, or a gap at or after the observation that gave it);
  otherwise it is TRUE at its own crossing observation and FALSE at every other evaluation. The source max ages keep
  applying to every level read (P2, P3's endpoints, V4, the marks, the facts), never to a cross. first_memory drops
  "fresh" (LR-3 R-1).
- The first proposal (the first observation after a stale stretch counts as after a gap) is REJECTED: 6.6 makes only
  a (re)subscribe or a gap a source of an unknown side, and silence on a continuous stream is the market's silence;
  that proposal would make the first trade after 5 s of silence on an illiquid pair a MISSED_GAP, which is exactly the
  pump start the hunter exists for.
- CONTINUITY RULE, binding on OP4 and OP11: a StreamGap is published at the E of every loss of continuity of a source:
  disconnect, resubscribe, demotion out of the hot tier, a decoder drop, and an aggTrade id jump where ids exist.
  Without it this decision would trust a side from before an unobserved stretch. A silent symbol's health is G1's
  (Phase 3 SymbolVerdict: silence timeout, REST proof, QUIET), judged at the fire, and the crossing observation itself
  is always fresh.
- Tests (OP6-R, product and oracle, the oracle changed independently): a named golden on an illiquid symbol whose
  crossing trade comes 10 s after the last one, with 0, 1 and 5 ClockTicks and an S1/S2 republish in between: FIRE in
  every case, MISSED_GAP when a gap lies in the silence; test_r1_a_stale_side_at_activation_is_no_known_false is
  reversed (a stale side with no gap is a known FALSE); the product-equals-oracle property of property file 1 draws
  optional ClockTicks (no new property: L8 budget). OP11: a symbol leaving the hot tier gets a gap. Mutations: the age
  check restored in advance(); the age check restored in first_memory(); a demotion without a gap.

LR-6 AN ARM HOLDING ONLY S11 (OPE-6 fix open issue (e))
- Facts: plan_vocab._only_labelled counts as market conditions the PRICE, FLOW and DERIVATIVES groups and the DATA
  price kinds. S11 LIQ_CLUSTER_DIST (MODEL ESTIMATE, STATE group) is the only SAMPLE or ESTIMATE kind outside them, so
  an ARM of S11 alone, or of S11 with clock, BTC or regime states, is accepted while an ARM of V3 alone is refused.
- DECISION: every SAMPLE or ESTIMATE kind counts as a market condition whatever its group, so S11 falls under 6.6's
  "SAMPLE and ESTIMATE kinds are never the only market condition", judged per block as built (ARM and TRIGGER apart).
  An ARM of S11 alone, or with only non-market kinds, is refused with ONLY_SAMPLE_OR_ESTIMATE. S11 stays "context and
  invalidation only" (ARM and INVALIDATION). S12 SURGE_ALARM (grade SCAN, ARM only) is unchanged: 6.6 permits it in
  ARM by name.
- Reason: S11 is a model estimate of where leveraged positions get liquidated, a market condition by its content
  (L15 labels it MODEL ESTIMATE); as context it may narrow an ARM beside a strict condition, never open the window
  alone. Tests (OP6-R): an S11-only ARM and an S11 + S3 ARM refused; S11 + P1 accepted. Mutation: S11 dropped from the
  market conditions.

LR-7 OPE-6 OPEN ISSUES 1-9 (impl report)
1. C5 EVENT_WINDOW "IS 0" (outside every window): CONFIRMED, with a coverage rule. C5 is a clock condition over a
   code-owned calendar, not the negation of a fallible state, so NOT's restriction (S1, S3, S9) does not apply. But
   plan_eval._Pass.event_window reads an empty calendar (PlanContext.calendar defaults to ()) as "outside every
   window", which fails open. DECISION: the calendar carries the end of its coverage (covered_until_ms); C5 reads
   UNKNOWN for both values at or after it and when no calendar is given. Test and mutation (an empty calendar read as
   outside) in OP6-R.
2. S9 CHANGE_ALARM: positive form only in INVALIDATION, NOT form anywhere; S11: ARM and INVALIDATION only: CONFIRMED.
   "Gate only" means a change alarm may stop or narrow a plan, never be its reason to act; "context and invalidation"
   means never in TRIGGER. Plus LR-6.
3. S1 needs ref SHOCK_UP or SHOCK_DOWN, and G6 reads the same GLOBAL S1 token (OP7's BtcState): CONFIRMED, with LR-4.
4. Units and bounds of the input-fact kinds: CONFIRMED as pinned in KIND_RULES (engineering bounds, no document id):
   P4 HOUR_TO_DATE BPS; P5 RANGE_POSITION FRACTION [0, 1]; V3 BOOK_IMBALANCE RATIO [-1, 1] (ESTIMATE); V5 DEPTH USD
   >= 0; V6 LIQ_FLOW USD >= 0 (SAMPLE); V7 OI_CHANGE BPS or FRACTION; D4 BASIS BPS; S10 BREADTH FRACTION [0, 1]; S11
   LIQ_CLUSTER_DIST BPS >= 0 (ESTIMATE). Each producer publishes exactly these units and coordinates; any change is a
   kind-table revision (new digest). Two additions for OP6-R: (a) a fact published in FRACTION is read by a BPS
   predicate, and back, through the exact factor 10,000 (today only V7 takes both; otherwise a V7 plan in the other
   unit silently never fires); every other unit mismatch stays UNKNOWN. (b) A LOWER-BOUND fact decides GE only: V6 is
   always a lower bound (6.6 "SAMPLE, lower bound"), so V6 LE is refused at validation (OP_NOT_FOR_KIND); a V5 fact is
   a lower bound unless published exact (OP2's DepthFact.exact, carried by OP4), and a lower-bound V5 reads UNKNOWN for
   LE and decides GE on the bound. Reason: a TRUE drawn from a lower bound is sound only for GE. Mutation: LE decided
   on a lower bound.
5. V1 and V2 closed-bar forms only: CONFIRMED for TV v1's first build. The hot forms come with OP6's completion
   (OP6-C) after OP4's AggTradeEvent: tf NONE, window_s in {1, 5, 10, 30, 60, 300}; hot V1 = the window's aggTrade
   quote volume / (window_s / 60 x the median quote volume of the 60 closed 1m bars before the current minute), which
   equals VR_60 at 60 s (LR-1); hot V2 = (2Q - q) / q over the window. OP7's VR_5s (a mean baseline) stays a scanner
   feature, never a trigger kind.
6. coverage(): a DISARMED entry never lapses with its own validity; disarm_all is time-ordered; a DISARMED entry is
   lifted only by a newer entry for the same lineage and scope: CONFIRMED. Reason: an ARMED lapse removes authority
   (safe); a DISARMED lapse would silently restore a wider arming, which only the brains may do (L3, AMENDMENT 1).
   OP11's ArmingBook keeps only the newest entry per (lineage, scope), so the table stays bounded.
7. RULE and FAST plans carry authority ARMING, BRAIN_PLAN carries PLAN, LAB_ASSUMED_ARMED is refused: CONFIRMED for
   phases 10-11. The Phase 12 Lab admits LAB_ASSUMED_ARMED only on its own path in BACKTEST and SIMULATION
   (risk_intent.AuthorityKind docstring; P12-13 plan H-5 / C4), never through plan_vocab's production validator.
8. Tape retention, a simple list of 4 h + 1 h (plan_eval.RETENTION_MS 18,000,000): CONFIRMED as the L0 bound. Memory
   is measured in OP11 (inside trader-vps 5/6 GiB, K22) and latency in OP13 perf (p99 below 1 ms on the local fire
   path, K6); if either fails, the structure changes inside plan_eval with every golden unchanged.
9. Property file 1 above 3 s on the loaded laptop (4.0-4.3 s wall in review round 2): not a reading; L8's limit
   stands. DECISION: L8 is judged on the Linux leg B at the dev profile with nothing else in the slot, and the measured
   number goes in the hand-off. A file over 3 s there gets smaller generators (stream lengths, plan counts), never a
   raised limit and never @settings(max_examples). OP6-C aims at 2 s or less for file 1 because OP11 adds properties
   to it; the same rule holds for property file 2 (2.68 s on Windows; OP9 adds to it).

LR-8 OPE-7 READINGS (a)-(f) (fix report, deviations_from_plan)
(a) Flip budget and lock. Only exits of FLIP_GROUPS (STRESS, EXPANSION, TREND_DOWN, TREND_UP, RANGE) count as flips;
    EVENT and THIN follow a schedule and never count: CONFIRMED (finding F1: a normal week of calendar events locked a
    scope). The state PUBLISHED during a lock: CHANGED. OP7 says "more than 3 flips in 7 days locks the scope to
    UNKNOWN for 7 days (REGIME_UNSTABLE)" (line 1281); LE8 says "locks to its conservative state"
    (.cache/learning-design/PLAN.md:1260). For every
    Phase 10 reader the token UNKNOWN is at least as restrictive as any group token (an S3 predicate on UNKNOWN never
    fires and a NOT S3 never passes), whereas a STRESS, EVENT or THIN primary would let "REGIME_IS STRESS / EVENT /
    THIN" plans fire on a classifier that has just shown itself unstable. DECISION: during a lock
    RegimeReading.primary is UNKNOWN with reason REGIME_UNSTABLE; the conservative groups keep their hysteresis inside
    the state, as built, and are reported in RegimeReading.active for packs and records (information, never a trigger
    input), so the unlock resumes from the true state. The S3 token OP9 publishes is RegimeReading.primary, never a
    member of active. FORMULA_TAG becomes regime_v1.labels.3 (a new classifier_version; stored states are never
    relabelled). OP7-R: test_a_lock_resets_the_market_groups_and_keeps_a_running_stress_episode asserts primary
    UNKNOWN with STRESS in active; SP-7 and the reference Machine follow. Mutation: a conservative primary during a
    lock.
(b) The exit-evidence rule instead of the literal F4 fix: CONFIRMED. A group exits only on evidence at least as
    complete as what it entered and held on, so a missing input never ends an episode (fail closed for exits), while a
    scope that never had an input is not frozen forever (the literal fix would freeze STRESS or EXPANSION on scopes
    without 15m moves or a context fact).
(c) BtcState warm-up: "at least 1440 bars" read as 1439 one-minute returns with gaps skipped (no return across a gap,
    no restart) and late bars accepted within 2 x 1440 minutes: CONFIRMED. 1440 closed bars give 1439 returns;
    skipping only the returns that span a gap keeps "no return across missing data" while one missing bar no longer
    blinds G6 for a day (finding F3: UNKNOWN for 1439 minutes SKIPs every alt entry with G6_BTC_UNKNOWN). The 1439
    returns lie within the retained 2 x 1440 minutes; fewer give UNKNOWN.
(d) CandidateConfig.per_day defaults to 12 (K16 debate.max_per_day); SP-2's one-day starvation check runs at the
    per-cycle quota, plus a 4-day capped check: CONFIRMED. OP9 binds per_day to the class H key debate.max_per_day,
    and a composition test asserts it is never None (None is a test-only opt-out). Under a cap of 12 a 5% family is
    owed 0.6 picks a day, so the one-day check is run without the cap and the capped check over 4 days.
(e) Detection is the first alarming push of the move; SurgeRecord.detect_ms and detect_price may be None: CONFIRMED.
    The catch-rate denominator is every qualifying move on any pair (OP7 SurgeDetector), so an undetected move is
    recorded with no detection, never an invented time; its MissReason says why (OP14).
(f) Readers clamp a skewed now (age 0, or a read at the newest row) instead of raising: CONFIRMED. A raise on data
    would blind the scanner; a clamp never extrapolates; a real clock fault is judged by Phase 3's time verdict (G1)
    and the receipt clock (CLOCK_UNKNOWN) before any fire.

LR-9 ALSO RECORDED (asked by the same reports; no open choice)
- Oracle readings of tests/unit/scanner/oracles/ranker.py against the P0-5 draft .cache/p10-design/oracles/ranker.py,
  ACCEPTED: R3b (an unknown family never enters as a non-pin), R4b (the TradFi session judged after the entrant
  qualified), R4c (out_since kept for members only), R5b (a member whose alarm is on is never a victim), R8b (BTC
  UNKNOWN vetoes both sides), R8c (the per_day cap, see (d)), R8d (the largest deficit served first; a family's
  deficit resets only when it has no admissible candidate at the cycle start). Each fails closed or ends a starvation.
  The draft under .cache stays as written; the test copy is the reference (L10).
- PLN-3: surge.py and scan_rank.py hold no float (OPE-7 (g)); the scan_features allow-list names (scan_decimal,
  _share and the others) are already in tests/architecture/rules/plans_static.py on main. Nothing left.
- docs/GLOSSARY.md 2.13 has pln_, srg_ and shl_ but not rgm_ (regime_v1's classifier_version prefix): OP7-C adds it.
- ARM64_SPOT_TESTS (scripts/linux_gate.py, L14) holds no tests/unit/trigger or tests/unit/scanner entry yet:
  test_plan_eval_goldens.py rides with OP6-C, test_scanner_goldens.py with OP7-C, each serialised by the lead.
- NOT decided here: the form of DecisionV1's plan block (TV v1 predicate records in an append-only schema bump, or
  conversion at admission through migrate_b2_triggers; OPE-6 needs_other_files 2). OP10 decides it with the Phase 9
  owner (the same lead now); until then migrate_b2_triggers is the only path from B2 to TV v1.

IMPLEMENTATION MAP (who carries what; the order and its preconditions are in op-order.md)
| Task | From this amendment |
|---|---|
| OP6-R (plan_vocab, plan_eval, brain_outputs docstrings, tests/unit/trigger and its oracle; no open PR touches them) | LR-1; LR-2 C6 pinned, S5 refused until its producer; LR-3 R-1 without "fresh"; LR-5; LR-6; LR-7 items 1 and 4 |
| OP7-R (regime_v1, tests/unit/scanner and its reference Machine) | LR-8 (a) |
| OP7-C (after LE2; NIS-C09 and arm64 after OP4) | LR-2 S5 producer and S5 admissible; LR-9 rgm_ and ARM64 goldens |
| OP6-C (after LE2 and OP2; hot forms after OP4) | LR-7 items 5 and 9; LR-9 ARM64 goldens |
| OP4 | LR-5 continuity rule (gaps on every loss of continuity); LR-7 item 4 DepthFact.exact on V5 |
| OP9 | LR-4 S1/S2 publication; LR-2 C6 publication; LR-8 (a) S3 = primary; LR-8 (d) per_day binding |
| OP11 | LR-4 wiring tests; LR-5 demotion gap test; LR-7 items 6 and 8 |
| OP13 | LR-7 item 8 (perf) |
| OP10 | LR-9 the DecisionV1 plan-block form |

LR-1 ADDENDUM (same day): the brain pack field vol_ratio is a VOLATILITY ratio (the root mean square of the last 24
hourly returns over that of the last 168; src/trader_domain/brain_targets.py:16-19), while the docstring of
src/trader_domain/brain_pack.py:17 calls it "the volume ratio". It is not V1 and never a trigger input. OP6-R corrects
that docstring to "the volatility ratio" together with the LR-1 docstrings, so that neither a prompt author nor an
engineer reads it as VOLUME_RATIO.

LR-10 CORRECTIONS AFTER REVIEW (same day; the test-strength review of this amendment, round 1)
Each item corrects or completes LR-1..LR-9, the IMPLEMENTATION MAP and the LR-1 ADDENDUM above; where it differs from
them, LR-10 wins. Code read on origin/main 08b9fcd36 (src and tests identical to 449b605f0). Observed probes and
mutants: .cache/claude-85437152/p7-p10/P10-1-readings/round2/ (this round) and review-test-strength/ (the review).
1. FRAMING AND MAP.
   (a) OP6-R and OP7-R are NOT adopted by this amendment. The lead's order of 2026-10-29 puts OP6 and OP7 after the
   LE1/LE2 PR (now PR #44). OP6-R/OP7-R is the engineer's proposal to land the L0 decisions earlier (op-order.md,
   step 1a). Until the lead records its adoption on the HANDOFF board, every OP6-R item of this amendment (LR-1..LR-10
   and the map) belongs to OP6-C and every OP7-R item to OP7-C, unchanged otherwise; no further amendment is needed
   either way.
   (b) The preamble's "No decision raises a limit, loosens a guard or waives a gate" does not hold for LR-5 (item 4).
   (c) Map completions: OP6-R also carries the brain_pack.py:17 docstring (LR-1 ADDENDUM), the LR-4 upper bound in
   TriggerParams (item 3) and items 4-9 below as marked; OP6-C carries the ParamSpec binding of btc_state_max_age_ms
   with hi = 70,000 (item 3). The updated rows are at the end of LR-10.
2. S5 DONCHIAN_BREAK (LR-2).
   (a) PLAN:1706 (crp3_breakout_volume: "S5 close > the max high of n bars + k_f x ATR14") is NOT amended. S5's token
   stays the plain close break of the 20 closed bars before the evaluated bar (LR-2); it carries neither crp3's
   lookback n nor its k_f x ATR14 margin, which stay crp3's own ParamSpecs. OP12's crp3 RuleSpec evaluates the whole
   condition with n and k_f; S5 IS UP alone never stands for it. (6.6's P1 closed-bar confirm already carries the
   filter max(k_f x ATR14_tf, 1 tick) with the same k_f; OP12 chooses the template.) Reason: a published state token
   cannot hold a per-lineage parameter, and an S5 with a margin grid would be the E13 BREAK_UP filter of
   .cache/knowledge/BATCH-4.md B4-R02 (close > L + max(p x L, k x ATR14)). OP12 test: a crp3 instance does not fire
   on a bar whose close is above the n-bar high by less than k_f x ATR14. Mutations: "crp3 margin dropped"; "crp3
   reads S5 only".
   (b) LR-2 cites docs/MARKET_INTELLIGENCE.md MI-DET02 only for "close-based, never wick-based". S5 is not MI-DET02's
   BREAKOUT_DETECTED (lookback key, k_atr x ATR margin, volume ratio, failed-break rule); MI-DET02 is unchanged.
   (c) E13. S5 is one of the 34 pinned kinds of 6.6 (PLAN:1112); pinning its refs {UP, DOWN} closes an existing kind's
   enum and adds no grammar primitive. It is not E13's BREAK_UP/BREAK_DOWN (B4-R02's level break over any level with
   a filter grid, TIME and INTRABAR variants and FAILED_BREAK). This amendment does not settle the two readings of E13
   (.cache/knowledge/CANON.md:431 "OPEN (user/human approval)"; PLAN:2446 "a reviewed code release by the development
   lead"): no Phase 10 task adds an E13 primitive, and a task that wants one asks the user first. The same holds for
   the later producers that pin S4, S6 and S8 (LR-2).
   (d) Tokens. S5's closed token set is {UP, DOWN, INSIDE}; its refs stay {UP, DOWN}. INSIDE is a known token that
   reads FALSE for both refs; UNKNOWN or any other token reads UNKNOWN. (plan_eval._token_holds today reads every
   token outside a kind's refs as UNKNOWN, so OP7-C gives S5 its token set: otherwise an INVALIDATION on S5 would
   suspend its plan on almost every bar.) OP7-C tests: (1) a bar whose high is above the 20-bar high but whose close
   is not gives INSIDE; (2) a close equal to the 20-bar high gives INSIDE; (3) a close above the 20 prior highs but
   below the evaluated bar's own high gives UP; (4) an INVALIDATION S5 IS DOWN with token INSIDE gives FALSE and the
   plan lives. Mutations, beside LR-2's: a wick-based break; ">=" at the extreme; the evaluated bar inside its own
   channel; INSIDE read as UNKNOWN.
3. LR-4 (S1/S2).
   (a) S2 is derived from the published S1 token, not from a BtcState member: TRUE for CALM; FALSE for NORMAL,
   SHOCK_UP, SHOCK_DOWN and SHOCK_BOTH; the token UNKNOWN for UNKNOWN. SHOCK_BOTH is the tape's token
   (plan_eval.btc_shock_token, BTC_LATCHES), not a member of btc_state.BtcState (CALM, NORMAL, SHOCK_DOWN, SHOCK_UP,
   UNKNOWN). LR-4's OP11 test enumerates exactly these six S1 tokens.
   (b) The upper bound is enforced in code: OP6-R makes TriggerParams.__post_init__ raise ValueError when
   btc_state_max_age_ms > 70,000 (today TriggerParams(btc_state_max_age_ms=7_200_000) constructs; observed); OP6-C's
   ParamSpec binding has hi = 70,000. Test: test_parameters_refuse_what_their_ranges_forbid gains
   pytest.raises(ValueError) for TriggerParams(btc_state_max_age_ms=70_001). Mutations: "upper bound dropped" (OP6-R);
   "S1/S2 bound to state_max_age_ms" (OP6-C).
   (c) Publisher (OP9 BtcWatch and the OP11 wiring): CALM then UNKNOWN publishes S1 UNKNOWN and S2 UNKNOWN at that E,
   and the next entry edge SKIPs with G6_BTC_UNKNOWN. Mutations: "S2 FALSE for UNKNOWN"; "a change to UNKNOWN not
   published".
4. LR-5 (stale-symbol cross cadence).
   (a) LR-5 amends PLAN:1128 ("UNKNOWN means a missing input, an input older than its max age, or incomplete warm-up")
   for CROSS sides only: a known side on a continuous stream does not age. Every level read keeps its max age: P2,
   P3's NEWEST endpoint, V4, the marks, the facts and the states. LR-5's "P3's endpoints" reads "P3's newest endpoint":
   the R-3 window reference has no age (plan_eval._Pass.price and the oracle's _eval_return age the newest endpoint
   only).
   (b) LR-5 turns a fail-closed UNKNOWN into a decided FALSE, in an INVALIDATION too, so it does loosen the staleness
   guard for crosses. It is kept because the crossing observation itself is always fresh, silence on a continuous
   stream is the market's silence, G1 judges the symbol's health at the fire, and the CONTINUITY RULE turns every loss
   of continuity into a gap. Its safety rests on that rule, so OP11 acceptance adds: plan_eval is not wired into the
   TriggerEngine until the OP4 continuity tests of (c) and OP11's demotion-gap test are green.
   (c) OP4 continuity tests, one per source: for a disconnect, a resubscribe, a dropped (undecodable) trade frame and
   an aggTrade id jump (a, then a + 2), the stream publishes StreamGap(E of the loss), and a cross plan whose side was
   set before reads MISSED_GAP or UNKNOWN on the next opposite-side trade, never FIRE. Mutations: "no gap on
   reconnect", "no gap on resubscribe", "no gap on decoder drop", "no gap on id jump" (OP11 keeps "a demotion without
   a gap").
   (d) OP6-R direct test of R-3: a 300 s RETURN on an illiquid stream whose reference trade lies 20 min before
   t - 300 s reads TRUE or FALSE, never UNKNOWN. Probe: passes on main; fails under "age added to the window
   reference" (observed).
5. LOWER-BOUND FACTS (LR-7 item 4 (b)), decided in every block.
   (a) RULE: a fact that is a lower bound b of the true value decides only what b proves: GE x is TRUE when b >= x
   and UNKNOWN otherwise; LE x is FALSE when b > x and UNKNOWN otherwise; in every block. This replaces item 4 (b)'s
   "decides GE on the bound" (which gave FALSE from a bound) and "a lower-bound V5 reads UNKNOWN for LE". Reason: in an
   INVALIDATION a FALSE means "do not kill", so a FALSE drawn from a bound fails open; observed on main: a plan whose
   INVALIDATION is V6 LIQ_FLOW GE 1,000,000 USD FIRES while the V6 sample reads 400,000.
   (b) V6 (always a lower bound) is admitted only as GE in ARM and TRIGGER: V6 LE stays refused (OP_NOT_FOR_KIND; it
   can never be TRUE) and V6 in an INVALIDATION is refused with either op (KIND_NOT_IN_BLOCK: GE would suspend the
   plan whenever the sample is below x, LE never kills). V5 follows the RULE when DepthFact.exact is false and is read
   as any level when it is true (OP4).
   (c) OP6-R tests: the probe's plan is refused at admission; a non-exact V5 INVALIDATION LE x suspends when b <= x
   and lives when b > x. Mutations: "lower-bound GE FALSE trusted"; "lower-bound LE TRUE trusted"; "V6 admitted in
   INVALIDATION".
   (d) Found while settling (a), not in the review: crp2_liq_cascade_fade (PLAN:1704, "proxy lineage") states V6
   conditions that LR-7 item 4 (b) and this RULE do not admit as TV v1 predicates ("No entry while ON"; "V6 <
   q_liq/4 for quiet_s"). OP12 settles how crp2 carries them: neither as V6 LE or V6 INVALIDATION predicates nor by
   dropping them (that would loosen crp2's entry filter), and the lineage's evidence keeps the SAMPLE label.
6. CROSS CONSUMPTION IN plan_eval._Pass.advance.
   (a) The filter "seen_ms > self.now" (plan_eval.py:1155; the oracle's "if e > t", fraction_eval.py:811) cannot be
   reached under the per-event contract: run_plans ingests an event and then evaluates every concerned plan at it,
   and a late observation never enters the log. OP6-R deletes both; the mutation table records P14 (the filter
   removed: 386 passed) as an equivalent mutant with this reason. Binding on OP11: the TriggerEngine evaluates every
   plan concerned by an event at that event, in ingest order (R-2 needs it: a cross is TRUE only at its own crossing
   observation); an OP11 composition test asserts the engine's decisions equal run_plans' on the same events.
   (b) NEW, found while checking (a), not in the review: a trade with E before activated_at_ms that arrives after the
   plan's first evaluation enters the log (its E is newer than the log's last), is skipped by run_plans
   (plan_eval.py:1580, E before activation), and is then counted as a cross at the plan's next observation
   (plan_eval.py:1162): run_plans FIREs at a trade that crossed nothing, for a price already beyond the level at
   activation, against 6.6 "CROSS_* are relative to the side at activation", "a plan activated while TRUE waits for
   FALSE first" and "time is E". Observed: the probe (activation T0 + 1 s; trade T0 + 0.5 s at 2000; tick T0 + 1.5 s;
   trade T0 + 0.9 s at 2011 arriving next; trade T0 + 2 s at 2012; cross_up 2010) gives [FIRE] on main. DECISION: an
   observation at or before activated_at_ms updates the side and never counts as a cross. With that change on a
   scratch copy the probe passes and tests/unit/trigger stays green (386 passed). The oracle has the same code: OP6-R
   changes product and oracle independently and adds the probe as a named golden. Mutation: "a pre-activation
   observation counted as a cross" (today's code).
7. C5 COVERAGE (LR-7 item 1). The mutation "an empty calendar read as outside" is renamed "no coverage
   (covered_until_ms None) read as outside": an empty calendar with a future covered_until_ms IS outside every window.
   OP6-R tests: windows () with covered_until_ms = now + 1 h: IS 0 TRUE; covered_until_ms == now: IS 0 and IS 1
   UNKNOWN; covered_until_ms None: both UNKNOWN; an INVALIDATION C5 IS 1 past the coverage: SUSPEND. Mutations: ">"
   instead of ">=" at covered_until_ms; "only IS 0 goes UNKNOWN".
8. PINS THE REVIEW FOUND MISSING.
   (a) S1 ref (LR-7 item 3): OP6-R adds a test over blocks ARM, ALL and INVALIDATION and values "1" and "0":
   validate_predicate(BTC_SHOCK IS v, block) gives exactly {REF_REQUIRED}. Today only the kind-table digest pins it
   (S1 ref made optional with the digest test deselected: 385 passed). When OP6-R re-pins KIND_TABLE_SHA256 it keeps
   the previous table as test data and asserts that the changed kinds are exactly {C6, S5, V6} (C6 refs; S5 ref, refs
   and tf; V6 ops and blocks, item 5 (b)), so the re-pin cannot absorb another row.
   (b) Retention (LR-7 item 8): OP6-R adds test_a_late_evaluation_inside_the_hour_of_margin_still_finds_its_4h_reference
   (6 x 4096 LastTrades one a second at rising prices; a tick 50 min behind the newest; RETURN GE 0 BPS, LAST,
   window_s 14,400 reads TRUE). Mutation: RETENTION_MS 18,000,000 -> 14,400,000 (survives today's suite: 386 passed;
   fails the probe; observed).
   (c) FORMULA_TAG (LR-8 (a)): OP7-R adds test_the_formula_tag_and_default_classifier_are_pinned: FORMULA_TAG ==
   "regime_v1.labels.3" and classifier_version(RegimeParams()) == the new rgm_ id (today "regime_v1.labels.2" and
   rgm_K8CV2F1AVTWD1WGDGFZZNNCYNB). Mutation: "FORMULA_TAG not bumped" (a tag change survives test_regime_v1, SP and
   the goldens today: 51 passed; it fails the pin; observed).
   (d) Hot V1 (LR-7 item 5, OP6-C): mutations "window_s / 60 scaling dropped" and "current minute inside the 60-bar
   baseline".
9. LR-2 SUBSTITUTES AND PRODUCERS.
   (a) No Phase 10 task and no L0 function on main produces S7 COMPRESSION or P5 RANGE_POSITION (this plan names them
   only in 6.6's kind list; scan_features, regime_v1 and scan_vocab hold no producer). LR-2's last sentence is
   replaced: Phase 10 plans use S3 REGIME_IS and P3 RETURN in SIGMA instead of S4, S6 and S8. S3's refs are all of
   plan_vocab.REGIME_REFS: TREND_UP, TREND_DOWN, RANGE, EXPANSION, STRESS, EVENT and THIN (TREND_UP or TREND_DOWN in
   place of S4, RANGE of S6, EXPANSION or STRESS of S8).
   (b) The producer half of LR-2's RULE holds for every kind: a kind whose producer is not wired into the tape never
   fires. OP11, which wires the producers (plans_wiring.py), adds a production admission check: a plan naming a kind
   with no producer wired in that release is refused (a new fault code, NO_PRODUCER), and a test enumerates the 34
   kinds against the wiring table. By this plan's text S7 and P5 have no producer, S4, S6 and S8 are refused, and no
   Phase 10 task names a producer for S9 CHANGE_ALARM or S11 LIQ_CLUSTER_DIST (SL-C6 is SPEC); OP11's table states
   each. The L0 grammar (validate_predicate) keeps the 34 kinds as built.
   (c) C6: the L0 test "a crypto symbol's C6 reads UNKNOWN" stays but proves little; OP9 adds: a crypto symbol gets no
   C6 state (or UNKNOWN), and C6 is republished within one hour with no session change. Mutations: "crypto C6 =
   REGULAR"; "C6 only at session change".
IMPLEMENTATION MAP ADDITIONS (LR-10; OP6-R/OP7-R rows read as OP6-C/OP7-C until adopted, item 1 (a))
| Task | Adds |
|---|---|
| OP6-R | brain_pack.py:17 docstring; LR-4 upper bound in TriggerParams (3 (b)); 4 (d); 5 (a)-(c); 6 (a)-(b) with the oracle; 7; 8 (a)-(b); 9 (c) L0 test |
| OP7-R | 8 (c) |
| OP6-C | 3 (b) ParamSpec hi = 70,000; 8 (d) |
| OP7-C | 2 (d); GLOSSARY rgm_ after PR #42 (op-order.md) |
| OP4 | 4 (c); 5 (b) DepthFact.exact read by the RULE |
| OP9 | 3 (c); 9 (c) |
| OP11 | 3 (a) six S1 tokens; 4 (b) wiring precondition; 6 (a) engine equals run_plans; 9 (b) NO_PRODUCER |
| OP12 | 2 (a) crp3 n and k_f margin; 5 (d) crp2 proxy conditions |

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### P10 owning delivery: selected TA-Lib indicators

The current opportunity-analysis task owner adds only indicators required by an explicit strategy/feature contract; record actual owner/task before source edits. Use a pinned TA-Lib adapter or comparison oracle rather than replacing deterministic trigger/risk kernels. Prove formula/parameter/seed/warm-up agreement or document intentional differences, NaN/gap/constant-series/short-history handling, closed-candle semantics, timestamps and prefix invariance (future samples cannot change past output). Outputs remain analysis features, never an authorization to trade. BT11-13 reuse the exact feature versions and LE12 uses them for research. Qualify numeric conversion, package/native-library licenses and ARM64/Python 3.14 wheels under existing hash locks.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

Phase10-11 opportunity/position-management owners evaluate selected Hummingbot TWAP and maker/taker/cancel-reprice methods only where the existing plan admits the execution behavior. Parent and child quantities, fee/rounding/minimum size, outstanding exposure, deadlines, partial fills, cancellation and restart must stay under our original OMS/risk/signer authority. A scheduled child is not a new independent risk budget. Unsupported strategy/child-order grammar requires a named contract amendment before code, not an implicit expansion from this reference.

Hummingbot market-making/inventory models are candidate LE12 research, not automatically installed as current signals. Existing modules and passed evidence are reused; no stock executor or rate limiter is wired in directly. Acceptance compares execution shortfall, completion/exposure, failures, fee/reprice churn and resource costs against the current baseline using identical inputs.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT SIMPLIFY-P10-P11-20261126 - approved simplification

User 2026-11-26 (readme-answers PLAN-SIMPLIFY-P10-P11-APPROVED-20261126 and HOT-TAPE-KEPT-20261126), applying docs/spec/simplification-baseline.md to this plan. The item-by-item verdicts in .cache/p10-design/SIMPLIFY-PROPOSAL-20261126.md (sha256 3ff5da69f42a406ad2523b298e45609830118bd47a7c9e7f06ca2000a1f7c67e) are part of this plan and win over the earlier text of each item they name: KEEP unchanged; ALREADY_DONE not rebuilt (only named remaining wiring, e.g. OP15's P4 liquidation_price binding and BookMetrics); OBSOLETE text replaced by the cited later decision; SIMPLIFY and REMOVE as written there.

Standing changes for every OP task (as in AMENDMENT SIMPLIFY-P17-P20-20261126): no emulated arm64 or container leg (native router tests through the closed --target selector on the phase's assigned test container); per task the pre-gate plus import-graph focused legs with a receipt, and ONE whole x86 gate plus ONE router A/B run in the Phase 10-11 final train; each mutant runs once on x86 and is rerun only when its subject, killing test, affected set or refusal path changed; the perf subcommand becomes ordinary tests; V10/V11 run the gate once. Built once: OP2 (PR45) and the p10-lane corrections are requalified after PR216, PR28's PositionManager is requalified rather than rewritten, the counterfactual fills reuse LE4 and P5 VenueCore. Every real protection stays: no entry without a brain arming or plan, a lapsed arming or total AI outage disarms everything, the user's fast-entry limits, the depth lower bound only shrinks size, a FULL RiskGate.evaluate at fire time, durable commits, fresh data, stops never widen.

HOT-TAPE-KEPT-20261126 (the user rejected dropping it): Phase 10 keeps recording the raw data of hot symbols, so small-cap pumps outside the standalone recorder's top-50 set can be replayed. Core's TapeWriter keeps hot aggTrade and hot depth20@500ms (tape.hot_depth_symbols 10, tape.aggtrade_hot true) for hot and held symbols, and scout keeps kline_1m for every pair unless the standalone recorder already records it. A symbol and feed the standalone recorder already writes (top-50 live aggTrade, forceOrder, OI/ratio/basis 5m) is not written twice and its REST endpoints are not polled twice inside the shared IP limit. Retention follows the storage governor and NVMe free-space floor like the other recordings (no fixed 90-day prune). TapeView's stale-or-gapped-window WITHHOLD rule stays. The step 'retire the temporary /data/recorder' is obsolete: the standalone recorder is permanent (AUTOSTART).

Also decided: External components of Phases 10-11, as approved for Phases 12-13: TA-Lib as a test-only comparison oracle for the RULE_CATALOGUE indicators; Hummingbot (TWAP, maker/taker, cancel-reprice) REFERENCE_ONLY with one recorded comparison (exits are reduce-only MARKET or LIMIT orders through P5). The callbackRate policy cap stays 10% although the exchange now allows 20%: the tighter limit. Routine 4-hourly MANAGE_DUE reviews of open positions go to the local model first; FAST-entry and event reviews stay on the external brains; the local model never counts toward ai_available (AI-HEALTH-LOCAL-NOT-COUNTED-20261122). The fast-entry budget (8 ms unloaded, 20 ms loaded) is measured natively first; if it cannot be met with durable commits, the numbers go to the user; the durable commit is never dropped.

| Item | Verdict | Change |
|---|---|---|
| P11/OP15-PARAM-RANGES | OBSOLETE | Change the ranges to be_R [1.0, 2.0] and trailing start [1.5, 3.0] R. This is already enforced on main. |
| P11/OP15-LIQ-ORACLE | SIMPLIFY | Cut the new liquidation oracle. OP15 tests only that PM-1 consumes P4's value (a binding golden) and recomputes after funding (M10-43). |
| P11/OP15-F18 | SIMPLIFY | Cut the documentation-settling step and the drift golden. Always recompute the liquidation price after each funding event (M10-43). Record the isolatedWallet reading before and after one funding time as an evidence row when P5's signed reads first run. |
| P11/OP15-MUT | SIMPLIFY | Reuse the recorded kills. M10-43 runs once on x86 with the P4 binding. Any other mutant reruns only if its subject, killing test, import-graph affected set or refusal path changed (lesson 46). Check the restore by clean-tree identity, not by rerunning the gate |
| P11/OP15-ACCEPT | SIMPLIFY | Per task: the pre-gate plus the import-graph focused legs with a receipt. The goldens and determinism hashes run natively in the Phase 10-11 final-train router A/B run through --target. Keep the 3 s budget but measure it on the quiet x86 Linux leg (the recorde |
| P11/OP16-FILES | SIMPLIFY | Build ExitEngine from PR28's PositionManager, requalified onto current main and P5's final ProtectionDesk and OMS. Strip _checked_intent, _same_native and their tests. Keep the manage_action durable record, journal-first recovery and the SCOPE-LATER grant row. |
| P11/OP16-REPLACE | SIMPLIFY | ExitEngine only calls move_stop. It keeps just its rate limit: the minimum improvement is already in PM-3, plus manage.trail.min_interval_s. Drop the BX-PROBE-06 handling from Phase 11; it is P5's. |
| P11/OP16-TESTS | SIMPLIFY | Drop the replace-gap campaign; cite P5's. Make 'trailing is additional' one assertion inside the trailing golden. Cover the funding intervals with L0 goldens plus one integration case. Keep: a golden per action through the real ExecEngine on SimExchange, KS-01 |
| P11/OP16-MUT | SIMPLIFY | Keep 'ExitEngine acts during a Guard emergency', 'a review directive applied without manage_merge' and add 'a stale state_ver accepted'. Each runs once on x86. Reuse the recorded kills for the other four. |
| P11/OP16-ACCEPT | SIMPLIFY | Pre-gate plus the import-graph focused legs with a receipt. The native router run is part of the Phase 10-11 final train. |
| P11/OP17-FILES | SIMPLIFY | Requalify PR28's review.py on current main instead of a second implementation, and strip any self-replacement checks found while doing so. The brain-side ReviewV1 call, the MANAGE pack and ReviewSink are still to build, with the brain package's owner. |
| P11/OP17-TESTS | SIMPLIFY | Cite the existing merge goldens. Write the quota checks as named tests (never above the cap, FAST first). Keep the wake goldens, the validator corpus, LATE ignored (an older pack or a closed position) and AI_NONE HOLD with the alert. |
| P11/OP17-MUT | SIMPLIFY | Keep 'FAST entry review not queued at HEAD' and 'late review applied'. Each runs once on x86. Reuse the L0 kills for widen and ADD. If the brain-side validator is new, mutate it together with manage_merge once, because alone it is an equivalent mutant behind t |
| P11/OP17-ACCEPT | SIMPLIFY | Pre-gate plus focused legs with a receipt. The integrated review of the final train explicitly includes the brain-package diff. |
| P11/OP18-KILLS | SIMPLIFY | Drop TP-D and cite P5 E19's evidence on the final-train head. Keep TP-E and TP-F as deterministic kill points through E19's real-kill harness. |
| P11/OP18-POWERCUT | SIMPLIFY | Replace the 24 h day with 3 single restart cases at Phase 11 states: trailing active; after a partial TP; a hard or soft time stop or funding window falling inside the outage. Each asserts protection first, the trailing state rebuilt from the exchange's algo o |
| P11/OP18-THOROUGH | SIMPLIFY | Property file 3 runs thorough once at the phase verifier on x86, only if manage_eval or manage_vocab changed since the recorded pass. Reuse V10's runs for property files 1 and 2 unless their subjects changed. The full crash days run once. |
| P11/OP18-VIEWS | SIMPLIFY | OP18 supplies only the read model and `ctl manage status` (ExitProfile, MFE/MAE, R, the next time stop, trailing state, protection state). FN3 renders it. |
| P11/OP18-ACCEPT | SIMPLIFY | No emulated arm64 or container leg. The phase exit is ONE x86 whole gate plus ONE router A/B run on the target container named in HANDOFF, on the same frozen commit, plus ONE integrated review. Map the README keys verify_deadline_breaches = 0 and campaign_runs |
| P11/OP18-MUSTNOT | SIMPLIFY | Reword to: tests download nothing and never read .cache. Fixtures are checked-in, trimmed files and may be cut from the router's already-mirrored archive or tape. |
| P10-LATE/P10/OP9-OP14-GATES | SIMPLIFY | Per task: the pre-gate GREEN on a clean frozen tree, then the import-graph focused legs (full leg B; the leg-A subset only when encoding or file I/O is touched; tests/architecture; tests/hardening when named), each with a source receipt. The 'arm64' tag of OP1 |
| P10-LATE/P10/OP9-SP9 | SIMPLIFY | Replace the property with one named test: bench absent, 0, 10000 or 1e9, with daily PnL varied, gives identical shortlist, candidate and decision hashes. Keep the existing L0 field-name refusal (attention_score refuses 'bench'; the ranker oracle's FORBIDDEN se |
| P10-LATE/P10/OP10-SCHEMA | SIMPLIFY | Do not rebuild them. What remains: the AMENDMENT 3 AuthorityStatement v1 sub-object and objection_level; the pack-dependent checks (an excluded symbol must be in the pack's universe; the lineage must be listed in the pack); the brain-side ArmingV1/ReviewV1 wir |
| P10-LATE/P10/OP10-TESTS | SIMPLIFY | (1) The refusal corpus reuses test_arming.py; add only the pack-dependent cases (an excluded symbol outside the pack's universe, a lineage absent from the pack, duplicate JSON keys at the brain parser). (2) Drop the separate 'charter hash in every arming call' |
| P10-LATE/P10/OP10-REVIEW | SIMPLIFY | No separate brain-lead sign-off as a per-task gate. The phase's ONE integrated review in the final train covers OP10's trader.agent.brain edits. |
| P10-LATE/P10/OP11-RESTART | OBSOLETE | Gap over 120 s: every pre-gap plan is journaled INVALIDATED (restart gap) and never fires; the brains re-plan. Gap of 120 s or less: unexpired plans reload only after P5 S11 and the hub PASS; expired plans are journaled EXPIRED and never fired late. T-SEQ-04 c |
| P10-LATE/P10/OP11-L1 | SIMPLIFY | One deterministic L-1 test (exactly 1 RiskGate call, 2 fsyncs (P5 tx1 and tx2), 0 REST requests, 0 brain calls per trigger-to-dispatch) runs in the focused x86 leg B and inside the final-train native router A/B run. |
| P10-LATE/P10/OP11-SPY | SIMPLIFY | ONE runtime transport-spy session over the trigger-to-dispatch path in PAPER (zero non-GET, zero non-allowlisted requests), built on the existing tests/hardening/h3 spies. The static write confinement and the scope scan cover every other path. BT22 later reuse |
| P10-LATE/P10/OP12-SIMFIRE | SIMPLIFY | Drop the rule_sim_fire migration and repo. SIMULATION fires go through CfSink into LE4's cf_case/cf_mark as kind RULE_SIM_FIRE, with one mark rule (24 h, 2x stress costs). The hypothetical entry is priced with P5 VenueCore's fill model (E10) and stamped with c |
| P10-LATE/P10/OP12-CARDS | REMOVE | No cards.py and no C-7 in OP12. The rule 'a card becomes a lineage only as code with a ParamSpec in a human-reviewed release' stays as a plan rule: RuleBook instantiates only RULE_CATALOGUE code. |
| P10-LATE/P10/OP12-CRP1-ENTRY | OBSOLETE | crp1 (LONG) and crp1_dump_follow (SHORT) enter at MARKET at once on confirmation. When the confirmation meets the brains' preset SURE condition, there is no slippage cap and no shrink for slippage. Otherwise a pump-only 3% (300 bps) cap applies, estimated by w |
| P10-LATE/P10/OP13-PERF | SIMPLIFY | Keep budget (a), arming lookup + trigger + RiskGate.evaluate p99 under 1 ms (the user's rule). Keep (b), frame to bytes out unloaded p99 at most 8 ms, and (c), the loaded replay p99 at most 20 ms, both on x86, with AMENDMENT 3's two-process mode (core plus sbo |
| P10-LATE/P10/OP13-PROBE | SIMPLIFY | Drop the ctl verb and the user step. The three numbers come from the native perf run (OP13-PERF) on the Phase 10 dedicated test container, run by the assistant with a receipt. Keep the proposed router budgets ((a) under 1 ms, (b) at most 25 ms, (c) at most 60  |
| P10-LATE/P10/OP13-MARKET | OBSOLETE | Remove 'send a MARKET entry' from Must NOT. Recast the test: a normal entry stays capped at the 15 bps HUMAN row, priced from the current touch; a pump MARKET entry that is not SURE walks the current book and is cut to stay within 3%; a SURE pump entry is not  |
| P10-LATE/P10/OP14-CF | SIMPLIFY | OP14 adds no second CF builder or table: it maps its events to CfSink inputs. Modelled fills and the 5 ms counterfactual slippage use P5 VenueCore's fill model and cost_model_version. 'A CF is unchanged when later bars change' and O-2 ('HYPOTHETICAL never reac |
| P10-LATE/P10/V10 | SIMPLIFY | ONE final train: one serial x86 whole gate (full leg B plus the leg-A subset, tools) together with ONE native router A/B run on the Phase 10 dedicated test container, on the same frozen commit, with receipts (ROUTER-AND-LAPTOP-TOGETHER-20261121). Add the OP13  |
| P10-LATE/P10/V10-USER | OBSOLETE | The assistant deploys the GREEN-gated source through the official deploy tools. After deploy, the assistant may read the read-only status verbs (`ctl scan top`, `ctl plans status`) as evidence, and records the closure approval once every acceptance item is ver |
| P10-LATE/P10/OP13-NEEDS-M0 | SIMPLIFY | The CPU factor is settled by AMENDMENT 1's router benchmark (PLAN:2447-2449; F01). Handshake time no longer matters because the gate's spares are always on (conn.py:25). Only idle survival remains, for the gate's SPARE_MAX_AGE_S placeholder (senders.py:52-53). |
| P10-EARLY/P10/6.0-HDR-GATE | SIMPLIFY | Per OP task: the mandatory pre-gate plus the import-graph focused legs it prints (full leg B, the leg-A subset only where encoding or file I/O is touched, tests/architecture, tests/hardening when named), each with a source receipt. ONE x86 whole gate plus ONE  |
| P10-EARLY/P10/6.0-DEPS | SIMPLIFY | Mark these rows. OP0: DELIVERED (f49240632a). OP6/OP7 L0: DELIVERED (06583bd668); their rest (OP6-C/OP7-C) needs LE2 (PR44 claude/le1-le2 not merged; no learning code before Phase 5 closes, then LE0-LE6 run alongside Phase 6, S9-ORDER) and OP2. OP2: on branch  |
| P10-EARLY/P10/P0-1 | SIMPLIFY | Drop the separate M0 lane. Measure each missing number natively at the task that uses it, on a Phase 10 router test container through the official runner's --target selector (target named in HANDOFF), run by the assistant: the soak, loop-lag, RSS and first fra |
| P10-EARLY/P10/P0-2 | SIMPLIFY | None. The tape_recorder.py change is already on origin/main and deployed; the dedupe/drop-dstream part is not done. |
| P10-EARLY/P10/P0-3 | SIMPLIFY | No hand-off message. OP10's claim checks the brain plan block and arming schema against plan_vocab, arming and manage_vocab on main as a dependency check; the DecisionV1 plan-block form stays OP10's decision (LR-9). |
| P10-EARLY/P10/OP4-EARLY | OBSOLETE | OP4 starts after PR216 merges (one writer per file) and builds on PR216's stream kinds. |
| P10-EARLY/P10/OP1 | SIMPLIFY | HOT-TAPE-KEPT-20261126: keep the tape.* keys the kept TapeWriter reads (tape.enabled, tape.hot_depth_symbols, tape.aggtrade_hot); no tape.retention_days (storage governor). Every other OP1 behaviour, test and mutation stays; start after PR216 merges. |
| P10-EARLY/P10/OP3-1 | SIMPLIFY | Add no new IntentOrigin member. PLAN intents enter P5's existing IntentIntake as IntentOrigin.AI, carrying authority_kind PLAN or ARMING, authority_ref and trigger_ref pln_#occurrence (OP2 fields). Keep the plans.max_fires_per_10s and plans.max_inflight caps a |
| P10-EARLY/P10/OP3-3 | SIMPLIFY | Reuse P5's cap_applies, cap_price and check_entry_cap. OP3 adds only three things: (1) the 250 ms freshness on the strict top (exec.entry.max_touch_age_ms), unless P5's PlanFacts reference already is a fresh strict top (read its producer first); (2) min(cap, t |
| P10-EARLY/P10/OP3-6 | SIMPLIFY | Each event name enters code in the task that produces it (OP7/OP9 SURGE_DETECTED, SHORTLIST_CHANGED, REGIME_CHANGED; OP11 PLAN_*, ARMING_CHANGED; OP2/OP11 FAST_BUDGET_EXHAUSTED; OP16 MANAGE_ACTION), append-only, with its consumer test. |
| P10-EARLY/P10/OP4 | SIMPLIFY | After PR216 merges, reuse its StreamKind.ALL_TICKERS and AGGREGATE_TRADE (no second AGG_TRADE name), build_all_tickers and build_aggregate_trade, the strict decoders, the AggregateTrade model and the USD-M quote-statistics producer. OP4 adds only: ALL_LIQUIDAT |
| P10-EARLY/P10/OP5-REST | SIMPLIFY | None, except lane D I1: dapi rows cost IP weight 1 each. The IP-weight model must count the standalone recorder's own openInterestHist/taker/basis sweeps against the shared 1000-per-5-min limit (see P10/OP5-RETIRE for the reserve). |
| P10-EARLY/P10/OP5-TAPE | SIMPLIFY | HOT-TAPE-KEPT-20261126 (the user rejected dropping it): Phase 10 keeps recording the raw data of hot symbols, so small-cap pumps outside the standalone recorder's top-50 set can be replayed. Core's TapeWriter keeps hot aggTrade and hot depth20@500ms (tape.hot_ |
| P10-EARLY/P10/OP5-TAPEVIEW | SIMPLIFY | Keep TapeView as an in-memory view of the polled series (as_of, quality, logged gaps with exchange times). Keep the stale-series fixture test and the 'gap not logged' and 'stale series used' mutants on it. Gap goldens run on the in-memory series. |
| P10-EARLY/P10/OP5-RETIRE | OBSOLETE | Drop the parity check and the retirement request. The recorder/mirror weight reserve becomes permanent, sized from their REST weight measured at container start (P19 FN26-c), not a fixed 20%. |
| P10-EARLY/P10/OP6-ORDERKIND | OBSOLETE | Pump-hunter rule intents carry MARKET under the pump cap rules of P10/OP3-3. Every other plan intent stays LIMIT IOC (GTX only in PAPER and SIMULATION), as written. |
| P10-EARLY/P10/OP8-TESTS | SIMPLIFY | Remove the ARM64_SPOT_TESTS append; the final-train native router A/B run covers decode and framing bytes on arm64. Run the isolation checks (environ, cmdline and open files hold no key or vault path; cannot open core.sock; GET and SUBSCRIBE only) as x86 synth |
| P10-EARLY/P10/OP8-SOAK | SIMPLIFY | Acceptance follows P10/ACCEPT-LEGS. The assistant runs the soak (CPU and RSS of scout and core, core loop-lag p99, SUBSCRIBE-to-first-frame) natively on a Phase 10 router test container through the official runner, target named in HANDOFF, before the deploy. T |
| P10-EARLY/P10/ACCEPT-LEGS | SIMPLIFY | Per task: the pre-gate plus import-graph focused legs with a receipt. Native router-pytest through the closed --target selector only for router-specific subjects (decoder or golden bit-identity is covered by the final-train native A/B run; timing and memory in |
| P10-EARLY/P10/MUTATIONS | SIMPLIFY | Each mutant runs once on x86 when its task lands, with the killing test recorded. A rerun happens only when the mutant's subject, killing test, import-graph affected set or refusal path changed (lesson 46). The restore is verified by lock-free clean-tree ident |
| P10-EARLY/P10/M0-MULTIVENUE | SIMPLIFY | Neither P0-1 nor the draft mentions it. The adapters already expose server_time_ms and server_time_offset (origin/main adapters/base/interface.py:124-132; Bybit /v5/market/time at bybit/endpoints.py:178). There is no separate M0 lane: measure each venue's RTT  |
| P10-EARLY/P10/OP4-PLN11-FALLBACK | OBSOLETE | OP0 already delivered tests/architecture/rules/plans_static.py and test_plans_static.py on origin/main (f49240632a). OP4 only appends the PLN-11 scan_decode import rule with one violating fixture. |
| P10-DESIGN/K1 | OBSOLETE | Keep the winner and the three effects: every arming DISARMED, AI_UNAVAILABLE blocks every risk-increasing intent, protection continues under HOLD_PROTECTED. Keep 'no M§67 fallback'. Replace the parenthetical with: total outage = no external brain healthy on fr |
| P10-DESIGN/K3 | OBSOLETE | Keep SL-C1 as a SIMULATION-only lineage (forward shadow, Q19) that never goes to PAPER unless a lab test passes the gate. Replace 'quarterly Lab retest through the Phase 15 queue' with 'retested in the lab research queue after Phase 12 closes'. |
| P10-DESIGN/K6 | SIMPLIFY | Keep (a) p99 < 1 ms and (b) frame to bytes out with the 2 durable commits and the sbox hop (P10 AMENDMENT 3). Measure both on the x86 focused leg and natively on the phase's test container through router-pytest --target. Its per-container lock gives the 'stric |
| P10-DESIGN/K10 | SIMPLIFY | Add no PLAN origin. TriggerEngine/FastLane pass intents in-process to IntentIntake as IntentOrigin.AI, carrying authority_kind PLAN or ARMING and the plan's PlanOrigin. Derive the learning origin from these as written. ExitEngine reduces go to the gate as Gate |
| P10-DESIGN/K15 | SIMPLIFY | Build the scout placement only. Drop scan.placement and the CORE mode. If M0 measures that the scan fits in core with margin, ask the user once at that point instead of carrying both modes. |
| P10-DESIGN/K19 | SIMPLIFY | Drop manage.cluster.auto_reduce and the auto-reduce code path. Keep the PORTFOLIO_RISK review, break-even tightening at +1R or better, and P4's entry block. |
| P10-DESIGN/K22 | OBSOLETE | Replace with: trader-vps limits come from the FN35 measurement (MX-2). Scout's memory counts inside trader-vps. |
| P10-DESIGN/K23 | SIMPLIFY | One shared loop-lag governor with ordered levels: Phase 10 sheds scan work at plans.shed.loop_lag_ms 20, and the LE9/BT20 shadow pauses at 50 ms. Phase 3's 500/2000 ms verdict thresholds stay unchanged. |
| P10-DESIGN/K24 | OBSOLETE | Replace with: the verdict life is 30000 ms (APPROVAL-VALIDITY-30S). HL-02 is closed. The trigger still evaluates fresh at fire. |
| P10-DESIGN/K34 | OBSOLETE | Replace with: the two-leg primitive exists. SL-C2 stays a lab research candidate (post-Phase-12 queue), with legs counted gross (P4 AMENDMENT 2). |
| P10-DESIGN/4.1-HDR | OBSOLETE | Header reads: router containers trader-vps (core, scout), trader-sbox (keys, signing, gate), trader-brain (brains); memory limits from FN35. |
| P10-DESIGN/4.1-SCOUT | SIMPLIFY | Drop scout's tape writing. Same-day path labels use the barstore (24 h of 1m bars) and OP14 records. Keep everything else: keyless, no vault, no core.sock, public streams only, 1 Hz ScanSnapshot and SurgeAlarm over scout.sock, venues per AMENDMENT 2. The scout |
| P10-DESIGN/4.1-CORE | OBSOLETE | core: holds no venue key after SI9; keeps the hub, tiers, intel, plans, P4 RiskEngine, P5 ExecEngine, Guard, Recon, Store. Add a trader-sbox row: gate, venue keys, signing, spares; no scan, no plans. Until SI9 merges, the interim core vault of Q-SI3-1/A3 appli |
| P10-DESIGN/4.2-L0-NEW | SIMPLIFY | None. |
| P10-DESIGN/4.2-TAPE | SIMPLIFY | HOT-TAPE-KEPT-20261126 (the user rejected dropping it): Phase 10 keeps recording the raw data of hot symbols, so small-cap pumps outside the standalone recorder's top-50 set can be replayed. Core's TapeWriter keeps hot aggTrade and hot depth20@500ms (tape.hot_ |
| P10-DESIGN/4.2-STORE | SIMPLIFY | Before the migration, reuse the AR-S-16 tables where the meaning matches. Register only genuinely new tables (plan, plan_event, arming, shortlist_change, rule_sim_fire, trigger_latency, manage_action) in AR-DB-03 first. Keep append-only and single writer. |
| P10-DESIGN/4.2-P4P5 | SIMPLIFY | OP2: requalify PR45 on current main after P5 merges, with no rewrite. OP3: only what P5 lacks: tx1 PLAN_EXPIRED, the K26 reference fact on P5's existing exec_plan/tools cap, the pump-only cap exception, exit-reason group B, outbox events, SymbolExecState and c |
| P10-DESIGN/4.2-PERF | REMOVE | Write the K6 perf as ordinary tests run on the x86 focused leg and natively through router-pytest --target on the phase's test container. Run the loaded case once in the final train. |
| P10-DESIGN/4.4-P12 | SIMPLIFY | Hand over the L0 modules and RULE_CATALOGUE with ParamSpecs. Phase 12 imports the recorder files and the daily 1m archive, not a Phase 10 tape. |
| P10-DESIGN/4.4-P13 | SIMPLIFY | HOT-TAPE-KEPT-20261126: the hot aggTrade and depth20 tape stays in the Phase 13 hand-off (pump replay, BT19 slippage calibration, BT22 pump report); SIMULATION fire records feed BT20 and SurgeRecords feed BT19 and BT22. |
| P10-DESIGN/4.4-P15 | OBSOLETE | Hand over the card hypothesis rows. Lineage stage transitions go through LE12 on the shared BT kernels. Drop the SL-C1 schedule. |
| P10-DESIGN/4.4-P16 | OBSOLETE | At OP12, align the LineageStage values with the BT21 OBSERVE/PAPER/SHADOW gates and the ladder rungs (10/25/50/100%, step down at once). Every LIVE entry still needs an authority. |
| P10-DESIGN/4.4-P19 | OBSOLETE | Replace with: Phase 10 exposes the plan/arming invalidation hook for FN25-S13b and one real trigger/arming integration for FN29-G1. Exit state recovers through P5. |
| P10-CROSS/P10-CROSS/GATE-PER-TASK | SIMPLIFY | Each OP task ends with: the mandatory pre-gate GREEN on a clean frozen tree; then the import-graph focused legs it prints (full leg B; the leg-A subset only where encoding or file I/O is touched; tests/architecture; tests/hardening when named), each with a sou |
| P10-CROSS/P10-CROSS/GATE-LEDGER | OBSOLETE | Delete the sentence. |
| P10-CROSS/P10-CROSS/GATE-ARM64 | SIMPLIFY | Cut the QEMU leg, the per-task `linux_gate.py arm64` step and the ARM64_SPOT_TESTS appends. A task that changes decoders, the trigger or management core, scout, transport or a determinism hash runs `linux_gate.py router-pytest --target <P10 test container> --l |
| P10-CROSS/P10-CROSS/GATE-PERF | SIMPLIFY | Do not add a gate subcommand. Perf tasks (OP13 latency, the OP8 CPU/RSS figures, OP11 memory per LR-7 item 8) measure natively on the router through router-pytest --target <P10 container>, with nothing else on that container, once when the task lands and once  |
| P10-CROSS/P10-CROSS/L1 | SIMPLIFY | Keep the task file list and docs/*.md edits only where the task names them. Add one writer per file and the open-branch diff check (PARALLEL WORK LAW 1). Allow docs/spec edits only for the AGENTS-required records (readme-answers decision rows, mistakes-ledger  |
| P10-CROSS/P10-CROSS/L5 | SIMPLIFY | Keep: orders only through the P5 order manager; only PaperVenue or SimExchange until GO LIVE; the live lock; the existing static write-path confinement; the verifier scope scan (zero SCOPE-TRADE/CRED rows). Replace the per-test spy with ONE runtime transport-s |
| P10-CROSS/P10-CROSS/L7 | SIMPLIFY | Keep the hashed decision lists, sorted iteration, the symbol tie-break and the two PYTHONHASHSEED subprocess runs. The pinned hash must match on x86 leg B and natively on the router (leg B; per task when changed, per GATE-ARM64, and in the final-train router r |
| P10-CROSS/P10-CROSS/L12 | SIMPLIFY | Each listed mutant runs ONCE on x86 leg B (killing ids only), in its own detached frozen worktree. The restore is verified by lock-free clean-tree identity (GIT_OPTIONAL_LOCKS=0 status plus tree hash). A mutant reruns only when its subject, killing test, impor |
| P10-CROSS/P10-CROSS/L13 | SIMPLIFY | Keep: no package or file download by a Phase 10-11 task or test; no key; no signed request; laptop public GETs only through `linux_gate.py run` within the shared IP budget (laptop and router share the home IP, and the recorder and history workers run around th |
| P10-CROSS/P10-CROSS/L14 | SIMPLIFY | Before editing a hot file, check every open branch's diff for it. If another owner has the file, ask TO <owner> and edit only after RELEASED. Append-only for other phases' rows stays; pins and MANIFEST rows move with their files. Remove ARM64_SPOT_TESTS from t |
| P10-CROSS/P10-CROSS/L16 | SIMPLIFY | Done = its tests, its mutants killed once (L12), and the pre-gate plus focused legs GREEN with a receipt. The whole gate runs in the final train. No placeholder code, unchanged. |
| P10-CROSS/P10-CROSS/HL-02 | OBSOLETE | Replace with: exec.risk.max_verdict_age_ms = 30000 (APPROVAL-VALIDITY-30S); risk.inv.verdict_max_age_ms 3 s for market-quality verdicts and risk.guard.facts_max_age_ms 10 s stay. P10 reads these keys from Settings, never a copied constant (lesson 10). |
| P10-CROSS/P10-CROSS/HL-04 | SIMPLIFY | Drop the OP13 spare-connection request to P5. Keep the OP3 list (origin PLAN, not_after, touch-based cap reference, manual lock for PLAN, exit reasons, events) as a checklist against what PR216 delivers once merged; build only the remainder. Keep HO13-03: OP4  |
| P10-CROSS/P10-CROSS/HB-02 | SIMPLIFY | Mark ArmingV1/ReviewV1 delivered. OP10 adds the CallBudget purposes ARMING, MANAGE and FAST_REVIEW with their reservation order, and the ARMING journal kind with the arm_ id, with the brain owner (Codex owns both). The section 8 quota table is a planning estim |
| P10-CROSS/P10-CROSS/HLE-01 | SIMPLIFY | Mark LE8-a (regime hysteresis) and LE8-b (AdaptView stamps) delivered. Keep LE8-c ParamSpecs, LE8-d lifecycle records with CF marks, LE8-e the PUMP cell, LE8-f genesis PROBATION with DecayWatch, the OP14 CfLedger kinds and the OP18 TrainingExample fields (with |
| P10-CROSS/P10-CROSS/HP12-01 | SIMPLIFY | Keep: the L0 modules are the lab's replay kernels (H-3 rule specs, feature kernels, intent_of with available_ns and prefix invariance). The tape inputs are the files the deployed recorders write (BT3). The SL-C1 retest becomes a research-queue item after Phase |
| P10-CROSS/P10-CROSS/HL-05 | SIMPLIFY | Keep a separate scout uid and group with no key, plus its supervisor row. OP8 picks a free id from the deploy uid table: 1004 is the coresock group on main. Drop the ARM64_SPOT_TESTS appends. Set memory limits from native router measurement (P20 FN33-container |
| P10-CROSS/P10-CROSS/HX-RULES | SIMPLIFY | One independent reviewer who built none of OP0-OP18 walks the H1-H4 checklists. The reviewer first maps each case to an existing OP test and attacks only the cases with no test. Each finding gets a fix at the root with a reproduction test (one causal control p |
| P10-CROSS/P10-CROSS/H2 | SIMPLIFY | Keep the named interleavings, clock steps, UNKNOWN offset, gaps across a cross, scout crash and seq gaps, and writer backlog (admissions refused, exits never blocked). Kills: one deterministic kill point at each distinct NEW Phase 10-11 durable transition (pla |
| P10-CROSS/P10-CROSS/H4 | SIMPLIFY | Keep every arithmetic case: leverage 1-125, brackets, COIN-M inverse, rounding, dust, funding at 1h/4h/8h, callbackRate at 0.1 and 10, break-even near mark, trailing against fixed stop, replace-gap timing. 10 stays the policy callbackRate cap (lane D I2: the e |
| P10-CROSS/P10-CROSS/H5 | SIMPLIFY | Rerun only mutants whose subject, killing test, import-graph affected set or refusal path changed since their recorded kill; reuse the other kills. Keep at least 20 new mutants on comparisons, min/max, rounding modes, signs, clamps, coverage, expiry, caps and  |
| P10-CROSS/P10-CROSS/V-GATES | SIMPLIFY | ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the phase's test container, started together on the same frozen commit with receipts. Perf = the native router K6 measurement on the final head (GATE-PERF). No container emu |
| P10-CROSS/P10-CROSS/V-USER-CLOSE | OBSOLETE | After the official deploy of GREEN source, the deploy self-check runs the read-only `ctl plans status` and `ctl manage status`. The trigger benchmark runs on the phase's router test container (same hardware), never in trader-vps. The assistant records the Phas |
| P10-CROSS/P10-CROSS/RC-CPU | SIMPLIFY | Keep the table as estimates, with the measured factors (decode 5.0-6.3x, WebSocket receive 9-15x) as basis. Binding figures come from native measurements on the phase test container at OP4, OP8 and OP13, not trader-vps. Lazy mark-array decoding happens only if |
| P10-CROSS/P10-CROSS/RC-MEM | SIMPLIFY | Keep the estimates. Acceptance is the measured RSS on the router at OP8 and OP11; the OP8 soak is run by the assistant after deploy, under the delegation. Container memory-high and memory-max come from the FN35 measurement (MX-2); RouterOS changes are the user |
| P10-CROSS/P10-CROSS/RC-DISK | SIMPLIFY | HOT-TAPE-KEPT-20261126: Phase 10-11 tapes what the deployed recorders do not: decision records in core.db, hot aggTrade and hot depth20 of hot and held symbols outside the recorder's set, kline_1m of every pair if not recorded. Disk follows the NVMe free-space |
| P10-CROSS/P10-CROSS/RC-NET | OBSOLETE | Delete the metered-line fallback; keep the download estimate as information. |
| P10-CROSS/P10-CROSS/RC-REST | SIMPLIFY | Keep the budget table and the core governor share. Drop 'until OP5 retires it'. Count the always-running recorder and history workers on the same home IP, measured on the router (as in P19 FN26-c). Core polls OI itself only for hot and held symbols, because re |
| P10-CROSS/P10-CROSS/RC-QUOTA | SIMPLIFY | Keep the table as the worst-case estimate. CallBudget computes the live split from the connected providers and returns the 900 s forecaster when a wave-2 provider carries ARMING and MANAGE. Nothing pins the table. |
| P10-CROSS/P10-CROSS/RC-GATECOST | SIMPLIFY | Replace the list with: leg-growth budget measured and recorded in the final-train receipt; about 130 mutants once on x86 leg B plus only changed reruns; perf natively on the router per GATE-PERF; thorough run once; fixtures at most 3.5 MB gz. Drop the arm64 an |
| P10-CROSS/P10-CROSS/Q1 | OBSOLETE | Record as answered: forecasts every 30 minutes; CallBudget returns to 15 minutes once a Phase 8 wave-2 provider carries ARMING and MANAGE. |
| P10-CROSS/P10-CROSS/Q2 | OBSOLETE | Record the answer. |
| P10-CROSS/P10-CROSS/Q3 | OBSOLETE | Record the answer. |
| P10-CROSS/P10-CROSS/Q4 | OBSOLETE | Record the answer. The uid is chosen as in HL-05 (1004 is taken). |
| P10-CROSS/P10-CROSS/Q5 | OBSOLETE | Record the answer. |
| P10-CROSS/P10-CROSS/Q6 | OBSOLETE | Record the answer; the per-pair minute scan and the warm book stay on. |
| P10-CROSS/P10-CROSS/Q7 | OBSOLETE | Record the answer (manage.cluster.auto_reduce off). |
| P10-CROSS/P10-CROSS/Q8 | OBSOLETE | Record the answer (measured against a random veto). |
| P10-CROSS/P10-CROSS/Q9 | OBSOLETE | Record the answer; OP13 consumes the gate's spares (AMENDMENT 3). |
| P10-CROSS/P10-CROSS/Q10 | OBSOLETE | Record the answer. |
| P10-CROSS/P10-CROSS/Q11 | OBSOLETE | Close. Future measurements run on the phase's router test container, never in trader-vps. |
| P10-CROSS/P10-CROSS/Q12 | OBSOLETE | Record the answer. |
| P10-CROSS/P10-CROSS/Q13 | OBSOLETE | Record the answer: a ParamSpec default of 20,000,000 USD; learning may raise it, never below his 5,000,000 floor. The liquidity limits still bound MARKET pump entries. |
| P10-CROSS/P10-CROSS/Q14 | OBSOLETE | Phase 11 work merges to main only after Phase 10's closure record, made by the assistant under the 2026-11-05 delegation on verified evidence. Phase 10 itself starts only after Phases 5 and 6 close, with the remaining-work ledger. |
| P10-CROSS/P10-CROSS/NOTQ-PAPER-FIRST | OBSOLETE | Replace with: every fast-rule version passes OBSERVE, PAPER and SHADOW (BT21 evidence) before its first real-money order, then probation at half size inside the automatic capital ladder. |
| P10-CROSS/P10-CROSS/U10-CPU-FACTOR | OBSOLETE | Close; use the AMENDMENT 1 factors. |
| P10-CROSS/P10-CROSS/U10-TLS | SIMPLIFY | Settle once on the router from the gate's spare-connection telemetry and the RestRttWindow samples. Add no separate P10 probe. |
| P10-CROSS/P10-CROSS/U10-WS-LIMIT | SIMPLIFY | Close; normal operation logs any refusal. |
| P10-CROSS/P10-CROSS/U10-RECORDER | OBSOLETE | Close. |
| P10-CROSS/P10-CROSS/U10-COINM | OBSOLETE | Close; OP4's decoder goldens pin it. |
| P10-CROSS/P10-CROSS/U10-AGGCADENCE | SIMPLIFY | Settle from the deployed recorder's live aggTrade tape (E against T), not a new OP5 tape. |
| P10-CROSS/P10-CROSS/U10-OIHIST-LAG | SIMPLIFY | Settle from the recorder's poll timestamps. |
| P10-CROSS/P10-CROSS/U10-TAPE-DISK | SIMPLIFY | Settle from the deployed recorders' daily file sizes; measure only Phase 10's own extra tape at OP5. |
| P10-CROSS/P10-CROSS/U10-CPULIST | OBSOLETE | Close. Propose a cpu-list only if a measurement shows contention; that is the user's RouterOS act. |
| P10-CROSS/P10-CROSS/U10-QUOTA | SIMPLIFY | Settle from CallBudget telemetry after OP10, with the providers actually connected (RC-QUOTA). |
| P10-CROSS/P10-CROSS/U10-LINE | OBSOLETE | Close: 300 megabit, no monthly cap. |
| P10-CROSS/P10-CROSS/AM1-SPEED | SIMPLIFY | Keep local-only fire work, the below-1 ms p99 target and renewal at 2/3 of validity. Acceptance is a dedicated native router measurement (GATE-PERF); amd64 timing is a diagnosis. The latency check does not sit inside the general gate legs. |
| P10-CROSS/P10-CROSS/AM1-LIVE-FIRST-DAY | OBSOLETE | Replace with: a rule version that passes the Phase 12 gates and its OBSERVE, PAPER and SHADOW gates may trade real money at probation size (m_state 0.5) while armed and inside the fast budget. The capital share follows the automatic ladder (10% for accounts of |
| P10-CROSS/P10-CROSS/AM2-P12-LE | OBSOLETE | Point to AMENDMENT SIMPLIFY-P12-P13 (BT5 imports already-downloaded files; BT6-b sync.py removed; SL-C7 in the post-Phase-12 research queue) and SIMPLIFY-LEARNING. Keep 'the routing formula is code and never learned' and TrainingExample segment/venue_id (HLE-0 |
| P10-CROSS/P10-CROSS/AM3-PERF | SIMPLIFY | Run the two-process K6 measurement natively on the phase router test container: real Unix socket, CIJ on, exchangeInfo and Kraken reload inside the window. Once at OP13 and once on the final-train head; laptop runs are diagnosis only. |
| P10-CROSS/P10-CROSS/LR-9 | SIMPLIFY | Replace 'test_plan_eval_goldens.py rides with OP6-C, test_scanner_goldens.py with OP7-C into ARM64_SPOT_TESTS' with a per-task native router-pytest of those golden files (GATE-ARM64). Everything else unchanged. |
| P10-CROSS/P10-CROSS/EXT-COMP-P10-TALIB | SIMPLIFY | TA-Lib as a test-only comparison oracle for the CANON indicators Phase 10 computes (ATR14, Donchian and the others a strategy or feature contract names). Agreement, warm-up, NaN/gap/short-history and prefix-invariance cases are recorded; no runtime dependency  |
| P10-CROSS/P10-CROSS/HUMMINGBOT-P10-11 | SIMPLIFY | Close as REFERENCE_ONLY with one recorded comparison of Hummingbot's cancel-reprice and TWAP against P5's limit entry and reprice behaviour, used by OP13/OP16, with a linked conclusion. Market-making models stay LE12 research candidates. Proposing NOT_SELECTED |
| P10-CROSS/P10-CROSS/AM-20261029-PREAMBLE | OBSOLETE | Phase closure approval is delegated to the assistants on verified evidence ('2026-11-05 Router deployment and phase-closure approval delegated', readme 1656). The rest of the preamble (lead readings, code read on origin/main, OP6-R/OP7-R adoption per LR-10 1(a |
| P10-CROSS/P10-CROSS/6.19-HEADER | SIMPLIFY | Codex 01a187fc owns the phase 5-20 code and Claude revises plans only (PLANS-TOP-DOWN-CLAUDE-20261126), so hand-offs become addressed HANDOFF lines to the file owner, not lead-to-lead sends. The protection that remains is one writer per file and the open-branc |

### ADDENDUM ALL-TRADES-ALL-VENUES-20261126 (user 2026-11-26, «نبي صفقات كل عمله على كل منصه عندنا عشان نصيد البمبات»)

The standalone recorder records the live public trade stream of EVERY listed symbol on EVERY venue the project uses (Binance USD-M and COIN-M, Bybit, OKX, Kraken), 24/7, compressed day files, so pumps can be hunted and replayed on any coin. This widens AGGTRADES-LIVE-STREAM-20261124 (top 50 Binance) for the LIVE stream; the history download stays AGGTRADES-TOP50-20261124 unless the user widens it. Consequence for HOT-TAPE-KEPT-20261126: core no longer tapes hot aggTrade (the recorder has every symbol); core keeps the hot depth20@500ms tape and scout kline_1m unless the recorder records them. Nothing is written or polled twice. Measured 2026-11-26 (read-only on trader-vps): the live Binance top-50 trade recording (/data/tape/public-market/trades/binance/<day>/sealed.jsonl.gz) is 816 MB compressed for 2026-11-25 and holds 50 symbols; /data has 419 GB free of 916 GB. Estimate only, to be measured: Binance USD-M history is 1155 GB for all symbols versus 396 GB for the top 50, so all Binance symbols live is roughly 2-3 GB a day; Bybit, OKX and Kraken are not measured yet. First step: record one full day per venue and measure its compressed size and the router's CPU/network load, then roll out; the storage governor and the NVMe free-space floor apply, and when the floor comes near the owner stops and asks the user (MORE-MARKET-DATA-ALL-HISTORY).

### ADDENDUM PHASE-1-4-GAPS-20261126 (user 2026-11-26: «اي أضفها وعدلها ونظفها تماما مع ازاله تامه لكل شي غلط»)

A read-only check of the closed Phases 1-4 against the 2026-11-26 decisions (four checkers and four skeptics) found no behaviour that breaks today, but these gaps that no plan item covered. They are binding items of this plan; the code change lands with the phase that builds the feature, under one writer per file. Details and line references: .cache/claude-85437152/phase-1-4-check-20261126/findings.json.

1. Pump entries in Phase 4 (Q8-PUMP): P4 prices every MARKET intent at no more than min(15 bps, the safe-box max_slippage_bps) from the mark and shrinks every entry to a 15 bps impact. OP2/OP3 add an intent-dependent budget: an entry carrying a registered pump ARMING authority uses pump_entry_max_slippage_bps (300); a SURE pump skips the slippage-only impact cap but keeps the liquidity limits and every risk cap; normal entries keep 15 bps. The pump hunter sends IOC LIMIT intents with an explicit entry price. Mirror it in risk_verify, add the budget to policy_hash, and add a P4 mirror of the safe-box G12 LIMIT bound.
2. Venue price bands before pump entries: Bybit priceLimitRatioX/Y and OKX /api/v5/public/price-limit are not mapped (parse_instruments: band None). Settle what they bound (documentation or one recorded refusal), map them through appended FV parse rules (never loosening MV7/MV8), and keep pump entries off on a venue until its band is known.
3. MD-24 during pumps: the Phase 3 guard marks data INVALID when |mid - mark| exceeds 100 bps for 3 s, which can close the entry gate during a fast small-cap pump. Measure |mid - mark| during real pumps in the OP8 hot-set soak first; any relaxation is the user's decision, because the guard protects against bad data. OP4 makes a pump symbol watched (strict top plus book) before its entry is priced.
4. Storage model: market.db holds no series the standalone recorders already write; its RECORDED class covers only what core alone sees (hot depth20 tape, admission samples), and retention follows the storage governor and NVMe floor (no intel.retention_d.<class>). MARKET_INTELLIGENCE section 12, ARCHITECTURE AR-S-15/rule (4) and DEPLOYMENT_DESKTOP are aligned with this.
5. ALL-TRADES implementation (data owner): live recording gets its own symbol list (every listed PERPETUAL contract of every margin type (USDT- and USDC-margined and coin-margined) on Binance (USD-M and COIN-M), Bybit, OKX and Kraken; no dated (expiring) futures and no spot markets, user decision ALL-TRADES-SCOPE-PERPETUALS-20261126) separate from the 50-symbol history inventory; add Binance COIN-M and OKX trade streams and raw Bybit trades (today Bybit keeps only 5-minute taker buckets); split Binance subscriptions within 1,024 streams per connection; if a new worker file is added, extend the CLK tripwire and PUBLIC-RECORDER-RAW-CLOCK to it explicitly; update PUBLIC-MARKET.md and the 'temporary/interim recorder' wording in tape_recorder.py and public_market_recorder.py (the recorder is permanent, HOT-TAPE-KEPT-20261126); deploy only through sync_state.py deploy. OP1 also makes universe.active_set a HUMAN-only restriction that narrows scanning and entries, never recording.

### ADDENDUM COIN-M-REMOVED-20261127 (user 2026-11-27)

Coin-margined (inverse) contracts are out completely: Binance COIN-M, Bybit inverse, OKX coin-margined swaps and Kraken inverse PI_ contracts are not traded, not downloaded as history and not recorded live; the crypto bot trades only USDT- and USDC-margined perpetual futures. Every item of this plan that adds, widens, records or unlocks coin-margined contracts is void (P10 OP1 COIN-M eligibility, the coin-margined part of the ALL-TRADES addendum, SI Q24's coin-wallet unlock and the COIN-M check scoping in ADDENDUM PHASE-1-4-GAPS item 2); COIN-M code is deleted as dead code with its tests under one writer per file.

### ADDENDUM FUTURES-ONLY-BUILD-20261127 (user 2026-11-27)

Q-FV-29 changes from A to B: before GO LIVE only USDT- and USDC-margined perpetual futures on Binance, Bybit, OKX and Kraken are built and traded; spot, margin, options, dated futures and coin-margined contracts are NOT built now, already-built code for them that the bot does not use is deleted as dead code with its tests (one writer per file), and each returns only as a feature the user decides later. Every item of this plan that builds, tests or enables spot, margin, options, dated futures or coin-margined products is void; their already-built code is deleted as dead code with its tests under one writer per file.

### ADDENDUM MAKER-ENTRY-LIVE-20261127 (user 2026-11-27)

User: «لا كمان للحقيقي الدخول بامر ينفذ فورا للبمبات بس المفروض». This answers P5 U2 for LIVE and replaces "GTX only in PAPER and SIMULATION" (intent_of_plan, the RuleSpec entry template, row P10/OP6-ORDERKIND):
1. Every AI or rule ENTRY in LIVE, as in PAPER and SIMULATION, is post-only (GTX or the venue's post-only form). Immediate-execution entries are used ONLY by the pump-hunter lineage (MARKET under the P10/OP3-3 pump caps, unchanged).
2. An unfilled post-only entry is cancelled at its time-to-live (exec.entry.gtx_ttl_s, or the plan's earlier valid_until/invalidation) and is never retried or chased as a taker (the E14 would-take rule stays).
3. Exits are unchanged: protective stops, emergency, kill and reduce exits keep their immediate forms. Manual orders keep the user's own choice.
4. Protection is unchanged from the existing plan: the exchange-side stop on each fill (partial fills included) or the armed/attached stop where the existing drill proves it; dead-man switches stay OFF (P5 U9, MV Q17); the RD-Q-33 router-off window stays and is printed in the GO LIVE package. (User 2026-11-27: «لاخلاص لاتغير شي ... خلنا ماشيين على خطتنا»; the earlier line that armed a venue's auto-cancel function is withdrawn.)
5. The lab and PAPER count a resting fill only by the conservative trade-through rule, and report fill rate and missed moves beside the net result, so the fee saving is never counted without the orders that did not fill.
Owners: Phase 10 (rules, plan validator, intents), each venue's execution task, Phase 12/13 fill model. No change to the Phase 5 closure path.

### ADDENDUM P10-FINBERT-CHRONOS-CONFIRMED-20261201

The user's explicit 2026-12-01 confirmation carries the Phase10/12 parts of LOCAL-BRAINS-ADD-20261201 (preserved PR246) into this plan. FinBERT is required in Phase10 as local financial-news/post triage and positive/negative/neutral classification with scores before the large LLM brains. Its output is DATA/evidence, never an approval vote, ai_available contribution or order authority. A crypto-tuned variant requires a verified compatible weights licence; a code licence alone does not license model weights.

Chronos-Bolt Small is built in Phase10 as a local probabilistic per-symbol/per-cycle numeric forecaster for the debate. Phase12 evaluates it out of sample with no leakage against no-change/persistence and seasonal naive. A losing model is removed without blocking the phase or adding a hard exit key; the existing leakage exit remains. Keep both P10 build obligations visible in the current remaining-work list. Existing source custody, CPU/memory measurement before enablement and the original download/enablement/default-change limits remain; this grants no provider sign-in, paid request, LIVE or RouterOS act. Binding decision: docs/spec/readme-answers.md P10-FINBERT-CHRONOS-CONFIRMED-20261201, published on main098f28384f.


### ADDENDUM P10-CRP3-MAKER-BID-20261203

The user selected actual best bid at FIRE for the LONG crp3_breakout_volume LIMIT/GTX entry. Reuse the original causal fresh BBO and maximum price age; preserve the selected limit until fill or the original TTL/plan expiry without repricing or taker chasing. FIRE reference price is a separate recorded fact. Missing, future or stale BBO stays unavailable; never infer a bid from trades/candles or reuse a job-start price. The original risk, tick, protection, slippage, immutable horizon and no-fill accounting remain. No pump, manual, other-strategy, TP/trailing or LIVE decision is changed. The binding decision is docs/spec/readme-answers.md P10-CRP3-MAKER-BID-20261203, published through PR279.
