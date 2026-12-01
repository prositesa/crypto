# PHASES 12 AND 13: BACKTESTER WITH WALK-FORWARD AND HONEST COSTS, THEN PAPER TRADING

Planner, 2026-10-15, HEAD 6ef8fe1 (Phases 1-3 hardened, router image 0.1.2, Linux port chunk A).
- Read-only run. This file is its only write outside the planner scratch `.cache/p12-design/planner/` (two check scripts and their output). No product file was edited and no git write was made.
- It merges five reports: requirements analyst (`req-analyst/`), historical data (`hist-data/`), simulation fidelity (`sim-fidelity/`), validation statistics (`validation-stats/`) and architect and test strategist (`architect/`), all under `.cache/p12-design/`.
- Engineers implement BT0..BT22 one after another on the same tree. Every task leaves the Linux gate GREEN.
- Phase 4 (risk engine, uncommitted in the main tree) and brain stage A (worktree `C:/Users/NSDAA/CRYPTO-brain`) are being built now. This plan touches neither. Phases 10-11 are being designed now (`.cache/p10-design/`, no PLAN.md yet); this plan hands requirements to it (section 4.6).

Binding sources:
- `docs/spec/master-prompt.md` (M§). It is the only product specification; Phases 12 and 13 are M§84 items 12 and 13.
- `docs/spec/RULES-PRECEDENCE.md`, including the 2026-10-15 amendments (Linux only; shadow trading, walk-forward and Monte Carlo ADDED for Phases 12, 13 and 16).
- `docs/spec/readme-answers.md`. Every row dated 2026-10-15 was read (lines 106-158). Rows 135, 138, 139, 140, 141, 143, 144, 145, 146, 149, 150, 153 and 155 bind this work.
- The existing plans, which win over the reports unless a later user decision says otherwise:
  - `.cache/p4-design/PLAN.md` (P4), with AMENDMENTS 1-3;
  - `.cache/p5-design/PLAN.md` (P5), with AMENDMENTS 1-2;
  - `.cache/brain-design/PLAN.md` (BR), with AMENDMENTS 1-4;
  - `.cache/learning-design/PLAN.md` (LP), LE0-LE14;
  - `.cache/linux-design/PLAN.md` (LX), with AMENDMENTS 1-4;
  - `.cache/techniques/TRIAGE.md` (TR);
  - `.cache/knowledge/BATCH-*.md` and `cards-batch-*.json`.
- Reference only where it does not conflict: `docs/LEARNING_RESEARCH.md` (LR), `docs/ARCHITECTURE.md` (AR), `docs/EXECUTION.md` (EX). Their OBSERVE and SHADOW modes, AI-owned policy and soak rules are void.

Every number marked (pd) is a **proposed default, to be calibrated by evidence**. The user can change it, it is not financial advice, and nothing here guarantees profit.

---------------------------------------------------------------------------------------------------

## 1. ملخص للمستخدم

- **ما تعطيك المرحلتان 12 و13:**
  - مختبر يعيد تشغيل تاريخ Binance لكل الأزواج، ومعها الأزواج المشطوبة، بنفس كود القرار الذي سيتداول حقيقياً: نفس محرك المخاطر وحدودك، ونفس طريقة الأوامر ووقف الخسارة.
  - كل نتيجة تُحسب صافية بعد الرسوم والتمويل والسبريد والانزلاق والتأخير من الراوتر.
  - الاختبار على فترات لم يرها البحث (walk-forward)، مع تصحيح لكثرة التجارب، ومحاكاة أيام الانهيار 2020-03-12 و2021-05-19 و2025-10-10.
  - ثم تداول ورقي على السوق الحي بلا أي أمر حقيقي. يقيس الانزلاق الفعلي ويصحّح نموذج التكاليف.
- **أين يعمل:** كل شيء على الراوتر بأولوية منخفضة لا تزاحم التداول. اللابتوب للتطوير فقط، ونتيجته لا تُعتمد إلا إذا أعاد الراوتر حسابها وطابقت بصمتها.
- **البيانات:** نحمّل أرشيف Binance الرسمي على دفعات بموافقتك. الدفعة الأولى نحو 63 GB في ليلة واحدة: شموع الدقيقة لكل الأزواج. بيانات كل صفقة لكل الأزواج أكبر من القرص (أكثر من 1 TB)، فتؤخذ لأيام الانهيار وأكبر 30 زوجاً فقط.
- **اكتشاف عاجل:** مسجّل التصفيات على الراوتر يستخدم لـ USD-M عنواناً قديماً ألغته Binance في 2026-04-23، فقناته لا تستقبل شيئاً على الأرجح. التصفيات تصل الآن عبر قناة COIN-M وحدها. الإصلاح سطر واحد، وأقترحه اليوم، لأن ما يفوت لا يُستعاد.
- **صراحة عن السرعة:** نرى الحركة بعد نحو 0.15 ثانية، والأمر يصل بعد نحو 0.35 ثانية أخرى، لأن كل أمر يفتح اتصالاً جديداً. الحركات الأقصر من نصف ثانية خارج متناولنا. الاختبار يعرض أيضاً ما كان سيتغير بسيرفر قرب Binance (5 ms).
- **صراحة عن الربح:**
  - التكلفة ذهاباً وإياباً نحو 12 نقطة أساس على BTC ونحو 35 على الزوج المتوسط، فأغلب الحركات الصغيرة لا تنجو منها.
  - فكرتك (الدخول قبل إغلاق الساعة) لم تنجح: +15.3 نقطة في النصف الأول، ثم ‎-18.1 بعد التكاليف في النصف الثاني. ولم يربح خارج العينة أي إعداد من 40.
  - كلما زادت التجارب صار المعيار أشد، وفي مكتبتك الآن 211 بطاقة قابلة للاختبار. الميزة الصغيرة تحتاج 1000 صفقة أو أكثر لإثباتها.
- **الورقي:** اختبار داخلي فقط. يظهر في صفحات المختبر بوحدات R وعدد الصفقات، ولا يظهر رصيداً لك أبداً. معايرة الأوامر المعلقة وأثرنا على السعر تحتاج أوامر حقيقية، فتبقى النتائج موسومة "غير معايرة بأوامر حقيقية".
- **بعد ذلك:** يبقى GO LIVE مقفلاً حتى تنجح المراحل 1-19 ويجتاز خط واحد على الأقل اختبار الورقي. ثم حساب حقيقي صغير: 10% من رأس المال، ونصف الحجم لكل استراتيجية جديدة. ثم 25% ثم 50% ثم 100%. كل خطوة يقترحها البرنامج بأدلتها، وأنت تطبّقها بلمسة.
- **ماذا نعمل بالتوازي الآن (سؤالك)، دون لمس الكود الجاري:**
  - إصلاح المسجّل.
  - تجهيز قائمة ملفات التحميل لموافقتك.
  - عدّة قياس سرعة الراوتر.
  - تسليم متطلبات لفرق المراحل 4 و5 و10-11 الآن، قبل أن يكتمل كودها.
  - أول مهام هذه الخطة (المسجّل الدائم، صيغة الأرشيف، نواة الإحصاء) تدخل الشجرة مبكراً بعد حفظ المرحلة 4.
- **الأسئلة.** تؤخذ التوصية إن لم تقل غير ذلك:
  1. إصلاح المسجّل الآن؟ **نعم.**
  2. موافقة واحدة لكل دفعة تحميل، مع ملف يسرد كل ملف باسمه ومصدره وحجمه؟ **نعم.**
  3. نسخة مضغوطة دائمة من التصفيات والإحصاءات، والخام يُحذف بعد 90 يوماً كما قررت؟ **نعم.**
  4. في الاختبار التاريخي فقط: تقدير السيولة الماضية، وافتراض أن العقول فعّلت القاعدة (حكم العقول نفسه يُختبر في الورقي)؟ **نعم.**
  5. 30 يوماً ورقياً على الأقل قبل أن يصبح GO LIVE ممكناً، في صفحة منفصلة لا تضيف سطراً لشاشة التأكيد؟ **نعم.**
  6. سلّم المال الحقيقي 10% ثم 25% ثم 50% ثم 100%، كل خطوة بعد 45 يوماً و100 صفقة على الأقل؟ **نعم.**
- لا شيء من هذا يضمن الربح.

---------------------------------------------------------------------------------------------------

## 2. WHAT I CHECKED MYSELF (evidence)

Tags: LIVE = measured today in this run; DOC = official page; REPO = path:line; COMPUTED = arithmetic here.

LIVE, 5 public GETs from the laptop, no key, 23 weight in total (script and output: `.cache/p12-design/planner/live_check.py`, `live_check.out.json`, serverTime 1792092584859). The IP's used-weight header read 1 to 23, so the other job was quiet at that moment.

| Check | Result |
|---|---|
| fapi exchangeInfo | 927 rows: TRADING PERPETUAL 568, TRADING TRADIFI_PERPETUAL 221, TRADING CURRENT_QUARTER 2, TRADING NEXT_QUARTER 2, SETTLING PERPETUAL 133, PENDING_TRADING 1. SETTLING deliveryDate from 1655456400000 (2022-06-17 09:00 UTC) to 1791190800000 (2026-10-05). SRMUSDT and LUNAUSDT absent. liquidationFee on TRADING rows: 0.015 x554, 0.020 x182, 0.025 x29, 0.0125 x28 |
| dapi exchangeInfo | 30 rows, all TRADING: PERPETUAL 20, CURRENT_QUARTER 5, NEXT_QUARTER 5. So TRADING across both hosts = 568 + 221 + 4 + 30 = **823** |
| fapi fundingInfo | 809 rows: fundingIntervalHours 4 on 470, 8 on 339. A fixed 00/08/16 UTC schedule is wrong for most pairs |
| fapi aggTrades 3 days back | HTTP 400, code -4166, "Search window is restricted to recent 2 days only." Tick history exists only in the archive or our own tape |
| fapi time | round trip 444 ms from the laptop including the TLS handshake of a fresh connection |

LIVE, 2 data.binance.vision S3 listings (metadata only, no data file; `.cache/p12-design/planner/s3_check.py`):
- BTCUSDT 1m monthly klines: 81 zips, 151.8 MB, 2020-01 to 2026-09, about 1.75-1.80 MB per recent month. Every `.zip.CHECKSUM` is 89 bytes (sha256sum format, consistent with the hist-data report).
- SRMUSDT (delisted, absent from exchangeInfo): 45 zips, 2020-09 to 2024-05. The tail months are 206-234 KB each, the flat zero-volume dead tail that must never be tradable.

DOC:
- Binance "All Market Liquidation Order Streams" page: stream `!forceOrder@arr`, base `wss://fstream.binance.com`, paths `/market/ws/` and `/market/stream`, update speed 1000 ms. The page still says "only the latest one liquidation order within 1000ms will be pushed as the snapshot". TR T011 cites the change log of 2026-04-10 saying **largest**. Either way the stream is a per-symbol, per-second sample.
- Derivatives change log:
  - 2026-04-02: the legacy WebSocket URL "decommissioning date: 2026-04-23";
  - 2026-08-11 (effective 2026-08-13): aggTrades lookback "extended from 24 hours to 48 hours";
  - 2026-07-29: historicalTrades weight 20 to 200;
  - 2026-06-10: COIN-M architecture integration with USD-M, effective 2026-06-30.

REPO:
- `.cache/recorder/tape_recorder.py:40-41`: `"um": "wss://fstream.binance.com/ws/!forceOrder@arr"` and `"cm": "wss://dstream.binance.com/ws/!forceOrder@arr"`. These are the legacy `/ws` paths. With the DOC above and the hist-data LIVE test (0 messages in 120 s on the um URL against 32 on `/market/ws`), the USD-M channel is very likely silent on the router. That is UNVERIFIED on the router itself (no SSH in this run). `:191` keeps only `contractType == "PERPETUAL"`, so TradFi and COIN-M statistics are not recorded.
- `src/trader/marketdata/candle_store.py:17`: "Memory only: nothing is persisted (decision D24)". The 1m frame holds 1,500 bars (`M1_CAPACITY`). "Replay the Phase 3 candle store" therefore means building a persistent archive.
- `pyproject.toml:73-75`: numpy 2.5.3 is in the `lab` group only. Core has no numpy, so no gate statistic that core must recompute may use numpy.
- `docs/ARCHITECTURE.md`:
  - :228 AR-R-01: trader_lab imports only trader_domain and third-party packages;
  - :265 SW-4: lab never opens a database and returns hashed result files;
  - :303 AR-S-21 names `job`, `backtest_run`, `backtest_trade`, `sim_run`, `paper_order`, `paper_fill`, `paper_trade`;
  - :304 AR-S-22 names a hash-chained `trial_ledger`;
  - :357 AR-P-13 still carries the void OBSERVE and SHADOW books and `paper_soak_days = 7`.
- `tests/architecture/rules/contracts.py:364`: the Deferred row "AR-P-13 transport allow-list" (the SHADOW allow-list, now void).
- `src/trader/config/registry.py:240-241`: `learn.`, `lab.`, `paper.`, `sim.` are class H, AI NEVER. `:222-231`: `promo.` is still class A, AI WRITE. That is void by RULES-PRECEDENCE.md:11 and is reclassified by LP LE0.
- `scripts/linux_gate.py`:
  - :242 labels match `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`;
  - :243 task numbers come only from `L<n>`, so a `BT<n>` label is ledger-exact without an owner-order check;
  - :193-202 ARM64_SPOT_TESTS lists 8 files.
- `src/trader_lab/__init__.py`: a skeleton whose docstring names Phase 12 (AR-P-12).
- P5 PLAN:572: "writes never reuse a kept-alive connection".
- BR PLAN:1543: the fast path's order is "sent on an already-open connection". These two collide (conflict C5).
- P4 PLAN:1557: RISK.NO_BRAIN_AUTHORITY binds "code rule plans, Strategy Lab and champion lineages ... in PAPER as in LIVE". No report raised what this does to a backtest (conflict C4).
- P4 PLAN:152: SYNTHETIC_PAPER brackets are admissible only for BACKTEST, SIMULATION and PAPER through `bracket_admissible(book, table)`. That is the pattern reused for the other BACKTEST-only assumptions.
- `.cache/research/run-top30-120d.log`: the SL-C1 120-day run is COMPLETE. Two reports read it before it finished.
  - WALK-FORWARD chose vol filter on, entry minute 50, k 2.0: first half +15.27 bps gross; second half -6.91 bps gross (n 1,599, t -1.38), -18.11 bps net taker, -10.91 bps net maker.
  - The universe is today's top 30 by 24 h volume, and the spread is one snapshot (BTCUSDT 0.01 bps), so it is survivorship-biased and look-ahead-biased.
  - `hour_close_momentum.py:135-136` enters at the close of minute E-1 and exits at close(59).
- `.cache/knowledge/cards-batch-1..8.json`: 8 batches now (batch 6 arrived), with **211** STRATEGY-LAB CANDIDATE cards (4, 29, 31, 27, 16, 27, 30, 47). The reports counted 184.

---------------------------------------------------------------------------------------------------

## 3. CONFLICTS AND HOW THEY ARE RESOLVED

Rule: the existing designs win, unless a later decision of the user says otherwise. Each item names what wins.

**C1. "Replay the Phase 3 candle store" cannot work as written.**
- The store is memory only (D24), and `market.db` has no writer (`store/constants.py:42`).
- The reports proposed a market.db writer (req-analyst), chunk files (architect), or the zips as the canonical store (hist-data).
- **Resolution:** a file archive of canonical int64 column chunks under `/data/lab/archive/v1/`, with a MANIFEST table in core.db.
- **Why:**
  - SW-4 (an existing rule) forbids lab workers to open a database;
  - about 0.9 billion USD-M 1m bars do not fit SQLite rows on the router at a sane size;
  - archive files get republished (hist-data LIVE: LastModified 2026-10-07 on 2023 aggTrades), so the canonical bytes must be ours.
- Zips are deleted after the checksum check and normalisation; their sha256 stays in the manifest.
- `market.db` stays reserved and unused by this plan.

**C2. Same decision code, but trader_lab cannot import trader (AR-R-01, existing).**
- **Resolution:** every decision kernel runs from L0 (`trader_domain`).
- Three hand-offs are required:
  - **H-1**, P4: reservation arithmetic and VirtualAccount transitions into L0;
  - **H-2**, P5: `exec_plan.protection_for` into L0;
  - **H-3**, Phases 10-11: trigger engine, plan schema, rule specs, features, regime and intent builder into L0.
- Proof:
  - a shell-equivalence test, where the core shell on SimExchange and the lab shell on LabVenue give byte-identical intent, verdict, plan, fill and protection hashes;
  - the static rule LAB-3: no second implementation.
- Both the architect's and the req-analyst's versions are adopted; they are the same idea.

**C3. Liquidity hard limits against missing history.**
- P4 AMENDMENT 1 (user decision): an unknown spread or depth REJECTS an entry.
- History has no spread or depth before 2023 (bookDepth) and only fragments of bookTicker (2023-05-16 to about 2024-03).
- **Resolution:** a labelled `LIQUIDITY_PROXY`, admissible ONLY on RiskBook BACKTEST and SIMULATION through `liquidity_input_admissible(book, source)` (hand-off **H-5** to P4, same pattern as `bracket_admissible`).
  - On PAPER or LIVE it gives RISK.LIQUIDITY_UNKNOWN.
  - It never raises a limit.
  - Every result is tagged, and stressed at 2x proxy error.

**C4. "Nothing trades without the brains" against backtests (NEW; no report raised it).**
- P4 AMENDMENT 3 and BR AMENDMENT 4 (user, row 150) require a valid brain authority (plan `dec_` or arming `arm_`) for every entry from any source, Strategy Lab lineages included.
- LLM decisions cannot be replayed on history: quota, and the outcome may be in the model's training data (LR-05).
- Without a resolution, every historical entry would be rejected.
- **Resolution:**
  - authority_kind gains `LAB_ASSUMED_ARMED`, admissible only on BACKTEST and SIMULATION (hand-off H-5);
  - a backtest of a code rule therefore measures the rule **under the assumption that the brains armed it**, labelled `ASSUMES_ARMING`;
  - the brains' arming judgement is measured FORWARD only (shadow and paper);
  - in Mode B, fast rules carry the BR AMENDMENT 4 fast budget: half risk, at most 2 open fast positions, 0.5% daily fast-path loss cap;
  - recorded live or paper plans and armings may be replayed as `PLAN_REPLAY` (execution and exit studies only).
- The user's rule holds in PAPER and LIVE unchanged.

**C5. Latency of the order path.**
- The task says 0.15 s to see and 0.29 s for the order.
- P5 4.2 (PLAN:572) sends every write on a fresh connection: TCP 105 ms (LIVE) + TLS 1.3 about 105 ms (UNVERIFIED) + about 144 ms one way = **about 0.35 s to land and about 0.5 s to ack** (COMPUTED).
- BR AMENDMENT 4 (later, the user's "fast enough to catch the pump") wants the order "sent on an already-open connection".
- **Resolution:**
  - the mechanism is the P5 owner's (hand-off **H-4**): a pre-opened connection used for exactly one write would satisfy both rules, but that is P5's decision;
  - the latency model carries both paths and BASE uses the path **as built**;
  - STRESS always uses the fresh-path p99;
  - Phase 13 measures the fresh-connection cost on the router (BT17 probe).
- The P5 PaperVenue v1 latency (read round trips, PLAN:967) understates writes and is replaced in v2.

**C6. Tape retention (user, row 141: tape kept 90 days) against the 365-day gate.**
- **Resolution:**
  - the user's decision stands for the RAW tape files;
  - the normalised chunks of liquidations and 5m statistics are lab history like klines (LP 14: klines and funding are never pruned) and are kept;
  - asked as Q3 because it touches his decision.

**C7. trial_ledger belongs to LE12 (Phase 15), but Phase 12 runs and the earlier research must already be counted.**
- **Resolution:** the ledger lands in BT8; LE12 reuses it. The 240 SL-C1 research trials are imported. This is a move earlier, not a change.

**C8. Gate statistics: numpy (LP LE12 and 4.2) against an exact L0 kernel (architect).**
- **Resolution:** every number that decides a gate or enters a seal is computed by the L0 kernel:
  - Decimal, or float with only + - * / sqrt and fsum;
  - Phi and Phi^-1 in Decimal;
  - shared with LE1's `learn_stats`.
- **Why:** core recomputes DSR and PBO on ingest and has no numpy (pyproject); the P4 D-21 cross-architecture law already bans libm transcendental functions in decision paths.
- numpy stays in trader_lab for the SCREEN tier only, which never feeds a gate.
- LE12's numbers are unchanged; only where they are computed moves (hand-off H-7).

**C9. Download approval: "file by file with name, source and size" (TR Q6, the user) against about 100,000 files per stage.**
- **Resolution:**
  - one approval per stage;
  - the approval shows a manifest file listing EVERY file's name, source URL and size, plus totals;
  - nothing is fetched outside an approved manifest hash.
- This keeps his "name, source and size" literally. Asked as Q2.

**C10. Stage contents differ between reports.**
- hist-data: trade + mark + premium, about 76 GB of zips. Architect: trade + mark + index, about 38 GB transient.
- **Resolution:** Stage 1 = 1m trade and mark klines for every epoch, every fundingRate month, and 1m index klines only for dated contracts, COIN-M and the last 2 months of every delisted epoch (delivery settlement). premiumIndex is on demand.
- About 63 GB of zips (section 4.7). About 30-35 GB kept after normalising (ESTIMATE).

**C11. Availability lag of the 5m statistics.**
- hist-data: OI T+300 s, taker and basis T+600 s. Architect: +900 s. sim-fidelity: measured p99.
- **Resolution:**
  - every 5m statistic row is usable at `timestamp + 900 s` until our recorder logs `first_seen_ns` per row;
  - then the rule becomes measured p99 + 60 s per metric;
  - archive metrics use `create_time + 900 s`.
- 900 s covers the worst LIVE observation (taker, period start + 300 + 171 s).

**C12. Liquidation in simulation.**
- P5 v1 closes at the liquidation price with liquidationFee (PLAN:979).
- The Binance FAQ 360033525271 (DOC, via sim-fidelity) says liquidation executes at the bankruptcy price, and small positions lose the whole margin.
- **Resolution:** the whole isolated margin is lost. This tightens only (hand-off **H-6** to P5's VenueCore). It is liquidation-first in STRESS and inside the entry-to-stop window.

**C13. Monte Carlo drawdown gate.**
- LP 5.9 / LR: p95 drawdown <= 0.30 at reference risk 0.005, which is 60R.
- The user's own P4 limit FLATTENs at 10% (20R at 0.005, 40R at the initial 0.0025).
- **Resolution:**
  - the gate is measured in Mode B, at the version's real sizing;
  - its threshold is `min(promo.lab.mc_dd_p95_max, risk.limits.max_drawdown_fraction)`;
  - this tightens only and ties the gate to his own limit;
  - f_safe = limit / DD_p95_R is reported, not applied.

**C14. Multiple testing.**
- LP 5.9 has a per-candidate DSR >= 0.95 and e-BH among at most 3 concurrent challengers.
- The reports add program-level control: DSR_global >= 0.50 and e-LOND across MAJOR candidates entering PAPER (alpha 0.05; thresholds 40, 120, 240, 400).
- **Resolution:** LP 5.9 stays. The two additions only tighten and become human-owned promo.* keys, default ON. Asked as Q12.
- The learning plan's e-LOND for L4 parameter steps (alpha 0.10) is a different scope and is unchanged.

**C15. Paper duration.**
- AR-P-13 `paper_soak_days = 7` is void (RULES-PRECEDENCE.md:21).
- The per-lineage forward gate is LP 5.9: at least 100 trades, 14 days and 2 regimes, with the e-process (existing; it stays).
- **Resolution:**
  - a SYSTEM readiness record is added: at least 30 days of paper (pd), reconciliation clean for 7 days, and the fill-realism criteria (section 4.4);
  - it is a configurable validation criterion of M§53, owned by the user (he may set it to 0), not an architecture soak gate;
  - it is shown on its own page, never as extra M§77 lines (RULES-PRECEDENCE.md:19);
  - the phase-gate live lock (rows 1..19) binds anyway.
- Asked as Q14.

**C16. CONTROLLED to FULL LIVE.**
- `controlled_live_capital_fraction` is a P4 risk.limits key: class H, HUMAN rows only, never learned (LP N1). That is existing and wins.
- **Resolution:**
  - the program PROPOSES each ladder step (0.10, 0.25, 0.50, 1.00) with its evidence;
  - the user applies it with one tap that writes the HUMAN row;
  - automatic promotions of strategies inside the allocation (LP Q3/Q4) are unchanged.
- Asked as Q15.

**C17. Calibration before GO LIVE.**
- There is no demo account (readme rows 20-24, 52; EX:454).
- **Resolution:** labels UNCALIBRATED, then CALIBRATED_PRELIVE (model agrees with a book walk of the recorded book), then CALIBRATED_LIVE (real fills of CONTROLLED LIVE against their PAPER twins, HO13-05).
- Maker fill probability, queue position, own impact and adverse selection stay unknown until CONTROLLED LIVE, and the portal says so.

**C18. "Every paper entry needs a completed discussion" (BR Q10) and code rule plans (req-analyst C14).**
- **Resolution:** settled by the later rows 149-150. An arming IS a completed discussion of the brains and covers code and fast rules. Every PAPER entry therefore has a brain decision behind it (plan or arming), as in LIVE.

**C19. Paper display.**
- The architect proposed R and % of virtual equity. Row 135 (user) says no simulated balance is ever shown.
- **Resolution:** R, bps and counts only, with the PAPER chip and the calibration label. Never USD and never an equity percentage.

**C20. USDC and COIN-M wallets are unfunded.**
- Row 133 (user): those families are rejected for insufficient margin until he funds them.
- **Resolution:**
  - PAPER follows row 133 unchanged;
  - BACKTEST and SIMULATION may use per-family virtual wallets labelled `VIRTUAL_WALLET`, so SL-C2 and COIN-M rules can gather lab evidence.
- Asked as Q16.

**C21. Data-tier names and rules.**
- sim-fidelity T0/T1/T2 with a minimum tier per trigger kind, against the architect's F0/F1/F2 with "hold under 30 min needs F1".
- **Resolution:** T0/T1/T2 and the trigger-kind table (section 4.4), plus the delay-sensitivity tripwire. The architect's rule is implied.

**C22. Funding boundary.**
- sim-fidelity: STRESS within 2 s. validation-stats: the DOC FAQ 360033525031 "15-second deviation".
- **Resolution:**
  - BASE: a position open at fundingTime pays;
  - STRESS: a position open anywhere in [T-15 s, T+15 s] pays the adverse side and never receives.
- SL-C1 exits at the hour close, which is a funding time for most pairs, so it pays funding in STRESS.

**C23. Walk-forward windows.**
- LR 180/30/30 against class-based windows.
- **Resolution:** class-based windows A-D (section 4.5); class B equals LR.

**C24. Evidence location.**
- **Resolution:** a gate verdict needs either a router run, or a laptop Linux-runner run whose seal the router reproduced bit for bit (every finalist plus 5% of the other trials). Laptop research scripts are never evidence. Asked as Q5.

**C25. Facts that changed during the run.**
- SL-C1 120-day: complete (section 2).
- Lab candidate cards: 211, not 184.
- TR T011 says "largest" and the stream page says "latest": the SAMPLE label covers both.

---------------------------------------------------------------------------------------------------

## 4. ARCHITECTURE

### 4.1 One decision path, three shells

| Step | Pure function (L0) | LIVE / PAPER shell (core) | BACKTEST shell (trader_lab) |
|---|---|---|---|
| Clock | Clock Protocol (`clock.py:60`) | SystemClock + ClockOffsetEstimator | ReplayClock (ManualClock, `clock.py:92`) set to each event's `available_ns` |
| Market facts | MarketView / MarketFacts port | Phase 3 hub | ReplayMarketFacts: only data with `available_ns <= now`, closed bars only, else LookAheadError |
| Features, regime, trigger, intent | Phases 10-11 L0 kernels (H-3) | core trigger engine | BacktestRunner |
| Authority | P4 AMENDMENT 3 fields | brain journal `dec_` / `arm_` | `LAB_ASSUMED_ARMED` (BACKTEST/SIM only, H-5) or a recorded PLAN_REPLAY |
| Risk | `risk_evaluate.evaluate` (P4) | RiskEngine | L0 evaluate + EPHEMERAL VirtualAccount + L0 reservations (H-1) |
| Dispatch plan | `exec_plan` (P5) | ExecEngine | runner |
| Venue | VenueCore (P5, FM2 amendments H-6) | LIVE: BinanceTradeFace; PAPER: PaperBroker | LabVenue = VenueCore + book source + latency queue |
| Protection | `exec_plan.protection_for` (H-2) | Guard places it on the first fill | runner places it on the first fill |

SIMULATION (M§53) is a fourth shell, in core code but in a separate process. It runs the real ExecEngine, Guard, OMS and Recon on SimExchange, with a virtual clock and recorded data plus the RC 9.1 faults. With faults off, it must match the lab shell byte for byte (BT14).

### 4.2 Packages and files

**L0, `src/trader_domain/`** (pure: no I/O, no clock read, Decimal money, no numpy):
- `replay_events.py`:
  - the replay event union: BarClosed {TRADE, MARK, INDEX}, AggTradePrint, LiquidationPrint, FuturesStat {OI, TAKER, BASIS}, FundingSettled, UniverseChange, FilterSnapshot;
  - each event carries `exchange_ns` and `available_ns`;
  - `event_order_key = (available_ns, kind_rank, family, symbol, seq)` is a total order;
  - `AvailabilityPolicy` holds the per-source rules of section 4.7.
- `bar_chunk.py`:
  - the canonical chunk codec: little-endian int64 columns with fixed price and quantity scales, a header, a day-block index and a gap list;
  - `digest()` is computed over the UNCOMPRESSED canonical bytes; zlib is used for storage only.
- `data_manifest.py`:
  - `InstrumentEpoch` (family, symbol, epoch id, listed_from, listed_to, contract multiplier, source);
  - `UniverseRecord`, `DataManifest` with a Merkle root = `data_manifest_hash`.
- `lab_spec.py`:
  - `ExperimentSpec` (the pre-registration: hypothesis, spec hash, grid, universe rule, window, SplitPlan, model versions, seeds, success keys, origin);
  - `JobSpec`, `RunManifest`.
  - It wraps the Phases 10-11 rule spec and ParamSpec (LE8) by reference and defines no rule grammar of its own.
- `lab_splits.py`: chronological TRAIN, VALIDATION and TEST; walk-forward classes A-D; purged k-fold; CPCV(N, k) with purge and embargo on [entry, exit] intervals.
- `lab_stats.py`:
  - PSR and DSR (family and global), with Decimal Phi and Phi^-1;
  - PBO by CSCV with a CASH column;
  - stationary-bootstrap index generator with Politis-White block length;
  - matched random baseline p, LCB, max drawdown and time under water;
  - n_eff and the e-process are imported from LE1's `learn_stats`.
- `lab_rng.py`: SplitMix64 counter streams keyed by (seed, experiment, trial, purpose).
- `lab_records.py`: ExperimentRecord, TrialRecord, BacktestTradeRecord, ReportRecord, FillAuditRecord and RunSeal, through `canonical_json` (BR B1 / P4 R2).
- `lab_gate.py`: the LAB_to_PAPER evaluator. It reads promo.lab.* values and a ReportRecord and returns a verdict with reasons.
- `latency_model.py`: components, BASE and STRESS quantiles, inverse-CDF sampling with lab_rng, and the write path as built (fresh or single-use pre-opened).
- `cost_model.py`:
  - CostTableRow, a synthetic book from depth bands, the square-root fallback and own-depth consumption;
  - it EXTENDS the P5 pre-trade cost estimate (P5 AMENDMENT 1); whichever lands first owns the file and the other reuses it.
- `fill_model.py`: tier book sources T0/T1/T2, the queue model (Rule A, ahead factor), BASE and STRESS profiles, and FillAudit fields. VenueCore walks the books.
- Hand-offs into L0, owned by other phases:
  - `risk_reservations.py` (P4, H-1);
  - `exec_plan.protection_for` (P5, H-2);
  - `trigger_eval.py`, `plan_schema.py`, `features_*.py`, `regime_v1.py`, `intent_of` (Phases 10-11, H-3).

**Satellite `src/trader_lab/`** (uid `lab`, started per job by the supervisor, nice 19, SCHED_IDLE if honoured, RLIMIT_AS 1 GiB per worker):
- `__main__.py` (`python -I -m trader_lab run --job FILE --out DIR`), `job.py`;
- `archive_reader.py`: chunk to event stream; sha256 against the MANIFEST; streamed by day block;
- `replay.py`: ReplayLoop, a k-way merge on `event_order_key`; ReplayClock;
- `replay_facts.py`: ReplayMarketFacts;
- `lab_venue.py`: LabVenue;
- `runner.py`: BacktestRunner, modes R and B;
- `validation.py`, `montecarlo.py`, `crash.py`, `benchmarks.py`: orchestration over the L0 kernels;
- `screen.py`: numpy, SCREEN label only;
- `pool.py`: ProcessPoolExecutor, deterministic shard merge;
- `bundle.py`: the only writer (result bundle, local chain, seal).

**Core, data, `src/trader/labdata/`** (contract AR-P-12-LABDATA: imports trader_domain only; sinks and fetchers injected):
- `plan.py`: DownloadPlan from an S3 listing; the manifest with name, URL, size and LastModified; the plan hash the user approves;
- `importer.py`: fetch, sha256 verify, normalise, chunk, MANIFEST row, delete zip;
- `tape_import.py`, `rest_backfill.py`, `universe.py`, `sync.py` (nightly archive sync), `recorder.py` (the product tape recorder sink), `cost_table.py`.

**Core, adapters:**
- `src/trader/adapters/binance/archive_paths.py`: pure path and column specs;
- `parse_archive.py`: CSV to L0 rows; header-driven; explicit UTF-8;
- one read seam addition `HttpTransport.fetch_to_file(request, path, max_bytes)` in `src/trader/adapters/base/transport/`, with both implementations;
- additive MarketClient reads: `fetch_funding_history`, `fetch_index_price_klines`, `fetch_mark_price_klines` (P5 E15 owns the last if it lands first).

**Core, lab orchestration, `src/trader/learn/lab/`** (under AR-P-14-LEARN):
- `experiments.py`: ExperimentRegistry; the pre-registration is chained BEFORE the job;
- `jobs.py`: LabJobs (spool, start through the supervisor, pause rules);
- `ledger.py`: TrialLedger, hash-chained;
- `ingest.py`: BundleIngest (seal check, recompute of the gate statistics, trial count = registered grid);
- `replay_screen.py`: the LE10 S0 API;
- `reports.py`.

**Core, SIMULATION, `src/trader/simulation/`** (new package; a separate process, uid `lab`; contract AR-P-12-SIM: no trader.store writer, no trader.adapters.binance, no vault, no transport writes):
- `campaign.py`: SimCampaign;
- `feed.py`: recorded events from the archive through the L0 codec.

**Core, store:** `src/trader/store/repos/lab.py` plus a migration. Tables: `job` [M], `backtest_run` [A], `backtest_trade` [A] (finalists only), `sim_run` [A], `trial_ledger` [A, chained], `lab_experiment` [A], `lab_data_chunk` [A], `lab_universe_epoch` [A], `lab_cost_table` [A]. These are new AR-S-21 and AR-S-22 rows.

**Core, ctl:** `src/trader/admin/ctl/lab.py` (`lab import plan|fetch|verify`, `lab run`, `lab report`) and `lab_real_wiring.py` (host literals).

**Phase 13:**
- `src/trader/adapters/paper/broker.py`: `class PaperBroker` = PaperVenue v2. `queue.py`.
- `src/trader/sys/latency_probe.py`: the fresh-connection probe.
- `src/trader/learn/calib/fill_calib.py`: FillCalibrator, extending LE4 RealismAudit.
- `src/trader/learn/shadow/`: LE9 ShadowEngine, ThinRule, ShadowLedger.
- `src/trader/learn/paper/`: `evidence.py` (PaperEvidence), `gate.py` (PaperGate), `readiness.py` (GoLiveReadiness).
- AdminApi read verbs: `lab.report`, `paper.report`, `paper.gate.status`, `golive.readiness`.

### 4.3 Interfaces consumed

| From | What |
|---|---|
| Phase 3 (REPO) | MarketView (`market_ports.py:639`); the 7 MarketRest reads; Candle, Timeframe, DepthSnapshot, MarkPriceTick, TradingSchedule; market_quality verdicts (L0); ExchangeClock; the hub's stream events. aggTrade and forceOrder are UnknownEvent today (`market_ports.py:309-312`): the D19 extension (H-8) |
| P4 | L0 `risk_evaluate` (evaluate, decide, derive_inputs, reduce_only_valid), `risk_sizing`, `risk_stats`; TradeIntent, RiskVerdict, ApprovedOrderIntent, RiskCode, RiskBook, LiveStage; the 9 ports; `bracket_admissible`; limit-set hash; `paper.starting_equity_usd` 10000; `paper.fee.*`; `controlled_live_capital_fraction` 0.10; the crash constants; AMENDMENTS 1-3 (liquidity limits, stress days, authority) |
| P5 | VenueCore (HO13-01); VenueReads, VenueWrites, VenueEvents; exec_plan, exec_machine, exec_ids, JournalSink; SimExchange and the RC 9.1 faults (E10); PaperVenue v1, paper.db, gap_replay (E15); E14 tools and the pre-trade cost estimate; E19 campaigns; RestRttWindow; the TRADE_COMPLETED outbox kind; live.go LIVE_LOCKED and the 8-item GO LIVE function (HO17-05); AMENDMENT 2 authority_ref in the order journal |
| Phases 10-11 (being designed) | the L0 trigger engine, rule specs with ParamSpec and the direction register, MI features, regime v1 with hysteresis, the scanner and pump records (catch rate, row 143), arming records, stamps rv_ and adapt_set_id (LE8) |
| Brain | conditional-plan schema and trigger vocabulary (AM1); the plan and arming journal (`dec_`, `arm_`); the B3 barrier labeller; knowledge cards (AM2); ai.book PAPER (B17); the B18 LIVE rule (FINAL CALIBRATED n_eff >= 150) |
| Learning | LE0 (promo.* class H); LE1 `learn_stats` (n_eff, e-process, CUSUM); LE4 TrainingRecorder and RealismAudit; LE5 AdaptView; LE6 m_exec; LE9 spec; LE10 S0 contract; LE12 and LE13 as consumers; keys lab.*, learn.* |
| Data | the router tape (`/data/tape`, `tape_recorder.py` layout); data.binance.vision zips and their `.CHECKSUM`; daily exchangeInfo snapshots of fapi and dapi |

### 4.4 Fill model FM2 (one model for BACKTEST, SIMULATION, PAPER and shadow)

FM2 = VenueCore + `cost_model` + `latency_model` + `fill_model` tier sources. Every fill is computed twice:
- **BASE** is the best estimate. It is used for display and book PnL.
- **STRESS** is used by every gate (LP C15). It applies:
  - 2x (half-spread + slippage + impact + latency drift), with fees x1 and funding x1;
  - p99 latency;
  - worse-of fills;
  - maker fills by trade-through only;
  - adverse funding within +/-15 s of the funding time.
- COST_FRAGILE (BASE positive, STRESS LCB < 0) fails a gate. So does a gross edge below 1.5x the STRESS round-trip cost (row 138, "clear its cost by a margin").

**Latency** (BASE / STRESS, until measured on the router; versioned in `latency_model_version`):

| Component | BASE | STRESS | Source |
|---|---|---|---|
| L_see, exchange event to our process | 150 ms | 400 ms | row 143; then measured as tape rt - E - clock offset (about 75 ms) |
| stream cadence | depth@100ms U(0,100) ms; markPrice@1s U(0,1000) ms; aggTrade and bookTicker 0 | same | stream specs |
| L_dec, trigger + recheck + journal | 5 ms | 50 ms | BR AM4 budget (< 1 ms p99 local) plus 2 fsyncs at p99 0.56 ms; 50 = the LE9 loop-lag threshold |
| L_order, fresh connection (P5 as designed) | 354 ms | 900 ms | COMPUTED 105 + 105 + 144 |
| L_order, single-use pre-opened (only if P5 adopts H-4) | 144 ms | 400 ms | one way of 288 ms |
| L_ack | 144 ms | 400 ms | |
| L_algo, exchange-side trigger to engine order | 50 ms | 3000 ms | UNVERIFIED; 3000 = protect.trigger_stall_ms |

- Event-to-match is therefore **about 0.51 s** BASE on the fresh path, and about 0.30 s on a pre-opened path.
- Every report carries the latency curve at {0, 0.005 (the TOKYO counterfactual of row 143), 0.30, 0.51, 1, 5, 60} s.
- A rule whose net edge at 0.51 s is below 50% of its edge at 0 s is LATENCY_FRAGILE.
- A rule whose expectancy drops by more than 50% with one extra bar of delay is LATENCY_SENSITIVE and needs T1 evidence.
- Exchange-side stops pay L_algo only, never router latency.

**Data tiers:** T0 = 1m trade, mark and index klines plus funding; T1 = aggTrades; T2 = recorded or live book. A result carries the lowest tier among its trades.

| Trigger kind | Screening | Gate evidence |
|---|---|---|
| BAR_CLOSE, median hold >= 15 bars | T0 | T0 |
| INTRABAR level cross | T0 | T1 if median hold < 60 min |
| SUB_MINUTE (pump, cascade, book imbalance, announcement); any maker or GTX entry | T1 | T1, and T2 when the trigger reads the book |

**Orders:**
- **Marketable entry** (P5 E14 capped LIMIT IOC, clipped by PERCENT_PRICE and marketTakeBound):
  - T2 walks the book at t_m = t_dec + L_dec + L_order;
  - T1 uses the first opposite print in [t_m, t_m + 2 s] plus impact;
  - T0 uses the first bar open with open_time >= t_m, plus half-spread, book walk and drift;
  - the remainder expires.
  - Never at the decision price. Never on a bar with trades = 0, after the delist time or before onboardDate.
  - A fill above 10% of that minute's quote volume is LOW_LIQUIDITY and costed at STRESS.
- **GTX:** a crossing order is rejected (-5022, terminal). Otherwise it rests under the queue model. The TTL cancel takes L_order to act.
- **Queue model:**
  - Rule A, exact by price priority: a print strictly beyond our limit is a FULL fill at the limit.
  - T2: queue ahead = displayed size x ahead_factor, depleted by prints at our price (nq live; q in the archive, labelled), and by cancels pro rata in BASE and not at all in STRESS.
  - T0: Rule A only, with through_ticks 1/2 and participation 0.10.
  - A touch never fills.
- **STOP_MARKET (mark price):**
  - active only after t_fill + L_ack + L_dec + L_order (about 0.5 s);
  - if the mark has already crossed by then, the stop is rejected and a reduce-only MARKET follows;
  - at T0 the contract-equivalent level is S_c = S x close / mark_close of the previous bar; BASE = min(S_c, open) less costs; STRESS = the worse of trigger and next-bar open;
  - a gap through the stop fills at the open;
  - Monte Carlo injects protection REJECTED at a rate of 0.002 (P5 paper.fault.rate) per stop.
- **TRAILING_STOP_MARKET** is additional to the fixed stop. T0 is labelled APPROX (peak known before the bar); T1 is exact.
- **Same-bar order at T0:** funding, then liquidation, then stop, then take-profit, then a resting entry with its own stop.
- **Funding:**
  - only from history rows (fundingTime, rate, markPrice; the 1m mark open when markPrice is empty, labelled APPROX);
  - USD-M: -side x |Q| x P_mark x rate;
  - COIN-M in coin: -side x contracts x contractSize / P_mark x rate;
  - a missing row is a FUNDING_GAP, charged adversely at the trailing 30-day max |rate|.
- **Liquidation:** the mark crosses the P4 liquidation price (SYNTHETIC_PAPER brackets in BACKTEST; signed brackets in PAPER v2). Then:
  - the WHOLE isolated margin is lost;
  - the symbol's orders are cancelled;
  - EXCHANGE_FAULT trips (U7);
  - the run is marked LIQUIDATION_PATH, which fails every gate.
  - ADL is modelled in SIMULATION only.
- **Delivery and delisting:** settlement at the mean of 1m index closes over the last 30 minutes (APPROX). A delisted epoch closes at deliveryDate or at the last traded bar (DELISTED_CLOSE). No exclusion is ever based on a future delist date.
- **Fees:**
  - the account's commissionRate once P5 reads it;
  - until then P4 paper.fee taker 0.0005 and maker 0.0002, labelled;
  - no BNB discount; the current tier is applied to all history, labelled;
  - STRESS charges taker when maker status is uncertain at T0.
- **Filters:** point-in-time from our daily snapshots; before them, today's filters labelled FILTERS_CURRENT.

**Fill-realism exit criteria for paper** (system readiness, pd):
- at least 200 paper taker fills over at least 20 symbols in at least 2 liquidity terciles;
- per bucket, |median(model - reference walk)| <= max(1 bp, 20% of modelled cost);
- reject and partial rates within +/-50% of the backtest prediction;
- paper slippage <= 1.5x the model;
- at least 14 days, including 2 weekends and 1 stress day;
- at least 50 maker orders, with BASE and STRESS predictions, for maker strategies.

### 4.5 Validation statistics (summary; numbers are pd, promo.* and lab.* human-owned)

- **Unit:** the episode of LP 5.2: (lineage, source, P4 correlation cluster, 1-hour bucket), with n_eff = Kish / DEFF / HAC. On SL-C1, DEFF measured 1.46-3.14 (median 1.9), so naive pooled t overstates evidence by 1.2-1.8x (validation-stats, COMPUTED). Every Lab rule declares an exchange-side stop, so R exists (M§24); SL-C1's stop distance becomes a declared, ledgered parameter.
- **Partition per family:**
  - DEV, where all selection happens;
  - LOCKED TEST: the newest max(90 d, 15%) for classes A and B, 180 d for C, 365 d for D; looked at once (lab.max_test_looks 1), then burned;
  - FORWARD: shadow and paper.
- **Walk-forward** (lab.wf.<class>.*):

| Class | Bars and hold | Mode | Train | Test | Step | Min folds |
|---|---|---|---|---|---|---|
| A | 1m, hold <= 60 min | rolling | 90 d | 30 d | 30 d | 8 |
| B | 15m-1h, hold <= 1 d | rolling | 180 d | 30 d | 30 d | 8 |
| C | 4h, hold <= 30 d | rolling | 365 d | 90 d | 90 d | 6 |
| D | 1d | anchored from 730 d | grows | 180 d | 180 d | 5 |

  - Plateau selection in train.
  - At least 100 train trades and 20 test trades per fold.
  - Positive-window fraction >= 0.6; degradation >= 0.5.
  - Anchored WF also runs as a diagnostic; a sign disagreement gives REGIME_DRIFT.
- **Purge and embargo:**
  - purge if t_i < b1 and e_i + 15 s >= b0;
  - embargo (CPCV only) h = max(max_hold, feature lookback, 1% of the window).
- **CPCV:** N 10, k 2 (45 splits, 9 paths); J = the 10th percentile of path mean R_net. If a group is shorter than 3 x embargo, N = floor(window / (3 x embargo)) >= 6; otherwise NOT_APPLICABLE.
- **Trial ledger:**
  - a trial = a distinct (spec_hash, window, universe);
  - cost variants of one trial are the same trial;
  - failed and aborted runs count;
  - research scripts are imported;
  - N never decreases;
  - N_eff = complete-linkage clusters at |rho| >= 0.8 of the daily series.
- **DSR:** DSR_family >= 0.95 AND DSR_global >= 0.50 (Q12), with V = max(cross-trial variance, 1/T) and raw skew and kurtosis. Golden: SR0 0.1132, DSR 0.9004. The hurdle at n_eff 1,000 is 0.133R per episode at N = 10, 0.202R at N = 1,000 and 0.249R at N = 100,000 (COMPUTED).
- **PBO:**
  - CSCV with S = 12 (924 combinations);
  - a CASH column is always included;
  - NO_EDGE if CASH is the in-sample best in at least 50% of combinations;
  - at least 16 candidates;
  - never read alone: on noise it "passes" <= 0.20 3-12% of the time, and SL-C1 gross passed at 0.118 while losing out of sample.
- **Monte Carlo:**
  - stationary bootstrap of the episode series with a Politis-White block length clamped to [5, 100], 5,000 draws (iid shuffles understate p95 drawdown by 1.2-1.6x);
  - a cost, latency and slippage Monte Carlo (lognormal sigma_ln 0.54 until calibrated) with P(mean <= 0) <= 0.10;
  - parameter perturbation +/-1 step, stability >= 0.6;
  - stop-failure injection at 0.002;
  - a matched random-entry baseline, 1,000 draws, p <= 0.05;
  - the drawdown gate of C13.
- **Regime reports:**
  - point-in-time labels, never relabelled;
  - at least 3 regime_v0 buckets with n_eff >= 30;
  - no bucket with n_eff >= 50 and UCB90 < 0 unless m_regime 0 is pre-registered;
  - positive in >= 60% of calendar years with n_eff >= 30;
  - not CONCENTRATED: symbol <= 20%, day <= 25%, regime <= 60% of the positive contribution.
- **Benchmarks:** cash at 0R; buy-and-hold and short-and-hold at matched volatility, with fees and funding.
- **Crash suite (forced STRESS, T1 where approved files exist):**
  - mandatory: 2020-03-12/13, 2021-05-19 and 2025-10-10/11;
  - added (Q17): 2021-12-04, 2022-05-09..12, 2022-06-13, 2022-11-08..10 and 2024-08-05;
  - plus the top 10 days by |BTC 1d return| and by the cross-sectional median alt return, chosen from the archive in BT13 BEFORE any candidate is run and frozen in a hashed list;
  - pass = no LIQUIDATION_PATH, and loss within the daily latch and the drawdown trip, with the trips acting.
- **LAB_to_PAPER** (LP 5.9, with C13 and C14): all of the above, plus:
  - at least 200 trades, n_eff >= 150, 365 days, 3 regimes, 5 symbols (3 TradFi or COIN-M);
  - OOS LCB >= 0 at 1x and 2x;
  - zero leakage flags;
  - the locked test passed.
- **FORWARD_ONLY route:** for specs whose features have no history (SL-C6, SL-C4, brain families):
  - shadow with the e-process (e-LOND threshold if Q12), n_eff >= 300, 60 d and 3 regimes, at 2x stress;
  - then PAPER.
- **PAPER forward** (LP 5.9; Phase 13 evaluates it, LE13 consumes it):
  - absolute e-process on clipped net R at 2x stress;
  - at least 100 trades, n_eff >= 80, 14 d, 2 regimes;
  - M§37 vetoes at 10% relative;
  - paired LCB > 0 against a champion when one exists;
  - slippage <= 1.5x the model;
  - zero protection incidents;
  - BACKTEST consistency: z = (m_f - 0.5 m_b) / sqrt(s_f^2/n_f + (0.5 s_b)^2/n_b); z < -2.33 at n_eff >= 100 gives BACKTEST_INCONSISTENT and THROTTLE.
- **Honest power:**
  - 100 trades confirm only edges of about 0.3R or more;
  - a 0.2R edge needs a median of 634 independent episodes (p90 1,319) at threshold 40;
  - at 30 independent episodes a day that is about 21 days (median) to 44 days (p90).

### 4.6 Hand-offs (sent now, while the owners still build)

| Id | To | What | Why |
|---|---|---|---|
| H-1 | P4 owner (chunk B) | ReservationLedger arithmetic and VirtualAccount state transitions as L0 `risk_reservations.py`; the core classes become shells | the lab runs the same reservation logic (P4 PLAN:1131-1141) |
| H-2 | P5 owner | `exec_plan.protection_for(intent, fill)` in L0; Guard calls it | the protection construction must be the same in every book |
| H-3 | Phases 10-11 planner (running now) | trigger_eval, plan_schema, rule specs with ParamSpec, feature kernels, regime v1, pump-detector predicates and intent_of as pure L0 over a MarketFacts port with `available_ns`; no wall-clock read; a prefix-invariance property on every feature | otherwise the lab must copy them and backtests diverge from live |
| H-4 | P5 owner | measure the fresh-connection write cost (BT17 probe gives the number); decide single-use pre-opened write connections for BR AMENDMENT 4; expose the mode as a fact for `latency_model` | about 0.2 s per order and per protective stop (C5) |
| H-5 | P4 owner | `liquidity_input_admissible(book, source)` and `authority_admissible(book, kind)`: LIQUIDITY_PROXY and LAB_ASSUMED_ARMED only on BACKTEST and SIMULATION; PAPER and LIVE give RISK.LIQUIDITY_UNKNOWN and RISK.NO_BRAIN_AUTHORITY; mutations "proxy on PAPER" and "assumed authority on PAPER" | C3, C4 |
| H-6 | P5 owner | VenueCore: whole-margin liquidation loss; a BASE/STRESS profile parameter; tier book sources; the entry-to-stop window; funding +/-15 s in STRESS; Rule A; delist settlement; FillAudit fields. BT10 implements these in `venue_core.py` after E10/E15 land, and the P5 owner reviews | C12, FM2 |
| H-7 | learning plan | LE12 uses the BT7 kernel (no numpy in gate numbers) and the BT8 TrialLedger; LE9 is implemented as BT20 on FM2; LE10 S0 uses the BT15 API; `learn.tape.retention_days` is registered by BT4; LE13 consumes `lab_gate` (BT13) and PaperGate (BT21); the 5.9 additions of Q12 and Q13 | C7, C8, C13, C14 |
| H-8 | Phase 3 / Phases 10-11 | the D19 extension (`!forceOrder@arr` on the `/market` path, `<symbol>@aggTrade` MARKET route): whoever lands first builds it, the other reuses it | BT4, BT17 |
| H-9 | Phase 17 and LE14 | read verbs `lab.report`, `paper.report`, `paper.gate.status`, `golive.readiness`; R, bps and counts only; the PAPER chip and calibration label | row 135 |
| H-10 | Phases 18-19 | the lab uid and per-job start through the supervisor; crash drills of the importer and recorder (kill -9 mid-chunk) | resilience |

### 4.7 Data plan

**Availability rules** (`AvailabilityPolicy`; a replayed record may be read only when `available_ns <= now`):
- 1m kline: close_time + 1 ms + L_see.
- Funding: fundingTime.
- 5m statistics: timestamp + 900 s until first_seen is measured (C11).
- Archive metrics: create_time + 900 s.
- Liquidation: max(E + L_see, rt - clock offset).
- Universe: listed at listed_from; closed at listed_to.
- Filters: snapshot time.

**Survivorship:**
- The universe at t = the union of exchangeInfo snapshots (SETTLING included) and the archive's symbol folders (hist-data LIVE: 1,066 USD-M folders = 793 TRADING + 133 SETTLING + 140 absent; 272 COIN-M).
- `...SETTLED` folders are separate epochs.
- An epoch runs from the first bar with volume > 0 (or onboardDate) to deliveryDate (or the last bar with volume > 0). Dead bars after it are never tradable.
- The monthly coverage report flags SURVIVORSHIP_RISK above a 2% gap.
- Residual, said plainly: delisted symbols with no archive folder cannot be known from Binance, and 2020-03 has only 24 USD-M symbols.

**Stages** (each fetched only after the user's yes to its manifest hash; data.binance.vision is not the Binance API, so zero request weight):

| Stage | Contents | Files (zips; each with a .CHECKSUM) | Size |
|---|---|---|---|
| 0, no approval needed | router tape import; daily exchangeInfo snapshots; REST gap fills (BTC 1m 2019-09-08..2019-12-30, about 327 pages; COIN-M funding before 2022-07 and from 2026-07; the current-day tail) | REST only | small |
| 1 | monthly 1m trade klines for every USD-M and COIN-M folder, delisted included (minus the 1,526 flat dead months); monthly 1m markPriceKlines; monthly fundingRate; 1m indexPriceKlines for dated contracts, COIN-M and the last 2 months of every delisted epoch; the current month's daily files | about 99,000 | about 63 GB (klines 35.9 measured, mark about 22.8, index about 4, funding 0.025, daily about 0.6). Kept after normalising: about 30-35 GB (ESTIMATE) |
| 2 | aggTrades for the top 30 by current volume, last 12 months (351 files, 56.3 GB measured); daily aggTrades for every symbol listed on the crash days (about 2,180 files, about 10 GB); daily metrics for every USD-M perpetual, last 12 months (about 219,000 files, about 2.5 GB); daily bookDepth for 30 symbols stratified 10 per liquidity tercile from 2023-01-01 (about 30,600 files, about 14 GB) | about 252,000 | about 83 GB |
| 3, per test only | more aggTrades months for finalists; bookTicker calibration days; premiumIndex | | on demand |
| Never | all aggTrades (1,128 GB), trades (2,099 GB), bookTicker (1,120 GB): larger than the disk | | |

**Integrity:**
- sha256 against `.CHECKSUM`;
- exact name patterns only (reject `part-*.zip` and `__HIVE_DEFAULT_PARTITION__`);
- the header row is read before parsing (bookDepth and metrics columns are UNVERIFIED);
- millisecond range asserted per file;
- explicit UTF-8 (5 TRADING symbols have non-ASCII names);
- the manifest is re-verified monthly; every run cites `data_manifest_hash`.

### 4.8 Interfaces handed to later phases

Phase 12:
- **IP12-01** HistoricalArchive: a read-only reader of bars, marks, index, funding, tape, universe epochs and filter snapshots.
- **IP12-02** Historical adapters for the P4 ports; LIQUIDITY_PROXY and LAB_ASSUMED_ARMED (BACKTEST and SIM only).
- **IP12-03** ExperimentSpec, JobSpec and RunManifest; the bundle schema; tables job, backtest_run, backtest_trade, sim_run, lab_experiment.
- **IP12-04** The M§57 verbs `run_backtest` and `run_simulation` (spec hash only), plus `get_job_result`.
- **IP12-05** The LE10 S0 replay-screen API (90 days, 2x cost; paired d >= -0.02R, own expectancy >= 0).
- **IP12-06** The L0 validation kernel for LE12 (CPCV, DSR, PBO, bootstrap, baseline).
- **IP12-07** TrialLedger (the ledger of record from Phase 12 on).
- **IP12-08** The crash suite, benchmark suite and leakage canaries.
- **IP12-09** The SIMULATION rung and its parity differential.
- **IP12-10** ReportRecord pointers for M§36 version records and the Learning Center.
- **IP12-11** `lab_gate` (LAB_to_PAPER evaluator) for LE13.

Phase 13:
- **IP13-01** PaperBroker (FM2 at T2), FillCalibration records and `cost_model_version`.
- **IP13-02** The aggTrade and depth feed for paper symbols; the queue model.
- **IP13-03** ShadowEngine and ShadowLedger (HYPOTHETICAL).
- **IP13-04** PaperEvidence (episodes, n_eff, e-process inputs; books never pooled) and PaperGate.
- **IP13-05** Portal read verbs.
- **IP13-06** The live-against-paper twin feed for L8 cost lowering.
- **IP13-07** GoLiveReadiness: a code precondition of live.go, never an M§77 line.

### 4.9 M§ requirements of Phases 12 and 13

| M§ | Requirement | Where |
|---|---|---|
| 75 | historical OHLCV, fees, slippage, funding, execution and latency assumptions, partial fills, stop behaviour; no future information; no look-ahead, survivorship, leakage or overfitting | 4.4, 4.5, 4.7; BT5, BT6, BT9-BT13 |
| 76 | paper as close as possible to live: latency, slippage, fees, partials, rejects, impact where practical | BT17-BT19 |
| 34, 35 | hypothesis, backtest, OOS, walk-forward, Monte Carlo, paper; train, validation and test; parameter stability; costs; drawdown and regime analysis | BT7, BT13, BT16 |
| 36, 37 | versions point to backtest, OOS, paper and live evidence; challenger vetoes | BT15, BT21 |
| 41, 42 | INSUFFICIENT_DATA; n_eff; confidence intervals; tails | BT7, BT13 |
| 52, 53 | BACKTEST, SIMULATION, PAPER, CONTROLLED LIVE, FULL LIVE with configurable criteria | BT14, BT21 |
| 57 | `run_backtest()`, `run_simulation()` as tools | BT15 |
| 59 | backtests and paper trades stored | BT8, BT18 |
| 62, row 135 | paper never shown as his account | BT21, BT22 |
| 73 | no invented data; gaps give NO_TRADE; ESTIMATE labels | BT11, BT9 |
| 77 | GO LIVE screen of 8 items plus the phrase; nothing added | BT21 |
| 78 | backtest and paper tests | every task |
| 83 | no guarantees; HYPOTHETICAL and calibration labels | BT13, BT21 |
| 26, 27/46 | no martingale; benchmark never in the lab | BT12 (INV_NO_MARTINGALE), LAB-5 |
| 84, 85 | phase order; no placeholder claiming completeness | section 6.0 |

---------------------------------------------------------------------------------------------------

## 5. STANDING LAWS FOR EVERY BT TASK, AND THE GATE

**THE GATE.**
- Run `C:/Python314/python.exe -I scripts/linux_gate.py gate --label BT<n>` (BT0..BT22, BH1..BH7).
- It is ledger-exact while `scripts/linux_ledger.json` exists: a new Linux failure is RED, and an entry that now passes is RED until deleted. A BT label carries no L-task number, so no owner-order check applies.
- The arm64 leg is `C:/Python314/python.exe -I scripts/linux_gate.py arm64`. It is required where a task says "arm64": file I/O and volumes, timing budgets, golden seals and determinism. The task appends its named files to `ARM64_SPOT_TESTS` (append only).
- Every task ends GREEN on both legs.

Laws:
- **S1 Scope.** Edit only the files the task names. Never touch Phase 4 files under work, the brain worktree, or another plan's open task. Read every AMENDMENT of each plan the task consumes before starting.
- **S2 No downloads.**
  - Tests never use the network and never call an AI.
  - Fixtures are trimmed copies with a source line (path, URL, capture time), taken from the investigators' captures under `.cache/p12-design/` or `.cache/research/klines/`.
  - No package or data file is downloaded by any task. Real archive fetches happen only in production on the router, after the user's yes to a stage manifest.
- **S3 Exchange.**
  - Read-only. No task sends a non-GET request to Binance.
  - PaperBroker, the shadow engine and the lab send zero non-GET requests, proven by the transport spy.
  - Phases 12 and 13 need no order flow, and nothing goes through the P5 order manager to the venue.
- **S4 L0 purity.** trader_domain does no I/O, reads no clock, uses Decimal money and imports no numpy (contract AR-D-01-L0-NONUMPY).
- **S5 Same code.**
  - The lab never re-implements a decision kernel (LAB-3).
  - If a needed kernel is not yet in L0, the task STOPS at that point and the lead routes the hand-off. It never copies the kernel.
- **S6 Determinism.**
  - Decimal with an explicit Context.
  - Floats only with + - * / sqrt and fsum. exp and ln only in Decimal.
  - No `random`, `secrets`, `uuid`, `hash()`, `id()`, set iteration in output paths, unsorted directory listings, `math.exp/log/pow/erf` or `statistics.NormalDist` in sealed paths.
  - lab_rng only.
  - Shards merge by (trial_id, shard).
  - Host timestamps stay outside the seal.
- **S7 Configuration.**
  - Every new key is class H, AI reach NEVER, accepted from HUMAN rows only, and labelled "proposed default, not financial advice, to be calibrated".
  - The task registers it in `keys.py`, adds its consistency rules, and regenerates `config/settings/defaults.export.toml`.
  - Hard limits (risk.limits.*) are user-owned and never written by any Phase 12/13 code.
  - promo.* keys need LE0 first.
- **S8 Labels.** Every result row carries:
  - fill_model_version, cost_model_version, latency_model_version;
  - data_tier, data_manifest_hash, limit_set_hash, code_version, seed;
  - book, calibration label, HYPOTHETICAL;
  - any of ESTIMATE, APPROX, ASSUMES_ARMING, LIQUIDITY_PROXY, FILTERS_CURRENT, VIRTUAL_WALLET, SURVIVORSHIP_RISK, SAMPLE, DATA_WINDOW_LIMITED, FORWARD_ONLY that apply.
  - Results of different model versions are never pooled (LR-18).
- **S9 Money display.** No backtest, simulation, paper or shadow figure ever reaches `account.*`, the account cards or a notification as his balance or USD PnL. bench.* is never read (LAB-5).
- **S10 Mutations.**
  - Each task lists its mutations. The task's mutation script lives in `.cache/bt<n>-mutation/` and applies each mutant to a temporary copy.
  - The gate's test subset must fail for every mutant: zero survivors.
  - The task report lists mutant, file and the killing test.
- **S11 Test budget.** Property files take <= 3 s each at the dev profile. Heavy replays and Monte Carlo go to the thorough exit. No sleep in tests (CLK-3).
- **S12 Encoding.** Every file open names `encoding="utf-8"`. Symbols may be non-ASCII; canonical JSON escapes them.
- **S13 Honesty.**
  - Every fact in a docstring or report has its evidence tag.
  - An unverified number is labelled UNVERIFIED.
  - No result is described as profitable; reports say "hypothetical".

---------------------------------------------------------------------------------------------------

## 6. TASKS (sequential; each leaves the gate GREEN)

### 6.0 Slotting and parallel work

- **M§84 holds.** Phase 12 is declared complete only after Phases 4-11 pass their gates, and Phase 13 only after Phase 12. As in the brain and learning plans, tasks that need nothing from a later phase may slot early; that is not a completion claim (M§85).
- **Early slots** (after P4 is committed and brain stage A is merged into main):
  - BT0, BT1, BT2, BT3, BT5, BT7;
  - BT4 (the product recorder) as soon as core runs on the router (after LX L11). Until then the temporary recorder, fixed per Q1, keeps recording.
- **Serial dependencies:**

| Task | Needs |
|---|---|
| BT8 | P5 E4 |
| BT9 | P5 E14 |
| BT10 | P5 E10 and E15 |
| BT12 | P4 complete, P5 E11-E14, Phases 10-11 L0 kernels (H-1, H-2, H-3) |
| BT14 | P5 E19 |
| BT15 | P5 E17 and E18 |
| BT16 | all of Phase 12 plus the user's Stage 1 yes (for real runs; the gate uses fixtures) |
| BT17-BT22 | Phase 12 accepted; LE4-LE6 for BT19 and BT20; LE0 and LE1 for BT21 |

- **Parallel NOW, with no tree edits** (the user's question):
  - P1: the recorder fix (Q1). This is a step on the router; the main loop does it over SSH with his yes.
  - P2: the Stage 1 manifest, computed from public S3 listings into `.cache/p12-design/manifests/`, for his approval.
  - P3: the router benchmark kit for LE9 and R-02 (bars per second per core, VenueCore cost, whether nice and SCHED_IDLE are honoured, memory), run later from the main loop.
  - P4: the DSR, PBO and CPCV goldens and the SL-C1 parity fixture as data under `.cache/p12-design/fixtures/`.
  - P5: sending H-1..H-10 to their owners now, while P4 and the Phases 10-11 design are still open.
  - P6: translating the 211 card test rules into ExperimentSpec drafts (data only).

### BT0 Guardrails before any Phase 12 code (size M; after P4 committed and the brain merge)

- **Goal:** the static rules and tables exist before the code they guard.
- **Files:**
  - `tests/architecture/rules/scope.py`: `PHASE_12_PACKAGES = {trader_lab, trader.labdata, trader.learn.lab, trader.simulation}`; `PHASE_12_GRANTS = ()`; `PHASE_13_PACKAGES = {trader.learn.calib, trader.learn.shadow, trader.learn.paper}`; `PHASE_13_GRANTS = ()`.
  - `tests/architecture/test_tripwires.py`: pins `PINNED_PHASE_12_RESTRICTED` and `PINNED_PHASE_13_RESTRICTED`.
  - `pyproject.toml` contracts, each with a ContractSpec and a violating fixture in `tests/architecture/rules/contracts.py`:
    - AR-D-01-L0-NONUMPY;
    - AR-P-12-LAB-NONET (no HTTP or WebSocket library, `http.client`, `urllib.request` or `asyncio.streams` in trader_lab);
    - AR-P-12-LAB-EXACT (replay, runner, lab_venue, bundle, validation, montecarlo and crash import neither numpy nor trader_lab.screen; indirect imports checked);
    - AR-P-12-LABDATA;
    - AR-P-12-SIM;
    - AR-P-13-SHADOW (trader.learn.shadow, .paper and .calib never import trader.adapters).
    - A contract whose package does not exist yet is entered as a NOT_YET_ENFORCED row naming its task.
  - new `tests/architecture/test_lab_static.py`, rules each proven by fixture breaks:
    - LAB-1: the banned modules and calls of S6;
    - LAB-3: no function or class defined with an L0 kernel's name;
    - LAB-5: no 'bench';
    - LAB-6: file writes only in `bundle.py`.
  - `docs/ARCHITECTURE.md`:
    - an AR-R-02(e) row for the Phase 12/13 placements;
    - the AR-P-12 and AR-P-13 rows amended: OBSERVE and SHADOW books removed, `paper_soak_days` removed (void), the exit keys of BT16 and BT22 added;
    - new AR-S-21 and AR-S-22 rows: lab_experiment, lab_data_chunk, lab_universe_epoch, lab_cost_table.
  - The Deferred row "AR-P-13 transport allow-list" is re-targeted to "paper zero non-GET (BT22)".
- **Tests:** contract fixtures; the LAB rules with breaks; `test_layout` reads the AR-R-02(e) row.
- **Mutations:** remove each contract; widen PHASE_12_GRANTS; drop LAB-3; drop LAB-5.
- **Acceptance:** BT0 GREEN.
- **Must NOT:** add any grant; create any src package; touch P4 rows.

### BT1 L0 lab vocabulary (size M; after the canonical JSON encoder of BR B1 or P4 R2)

- **Files:** `src/trader_domain/replay_events.py`, `data_manifest.py`, `lab_rng.py`, `lab_records.py`, `lab_spec.py`; `tests/unit/lab/`.
- **Public names:**
  - BarClosed, AggTradePrint, LiquidationPrint, FuturesStat, FundingSettled, UniverseChange, FilterSnapshot;
  - `event_order_key`, AvailabilityPolicy;
  - InstrumentEpoch, UniverseRecord, DataManifest;
  - SplitMix64Stream;
  - ExperimentSpec, JobSpec, RunManifest;
  - TrialRecord, BacktestTradeRecord, ReportRecord, FillAuditRecord, RunSeal;
  - LabLabel (the S8 enum);
  - Origin {LAB, RESEARCH_SCRIPT, KNOWLEDGE, AI_PROPOSAL, USER}.
- **Behaviour:**
  - every record round-trips through canonical JSON;
  - `RunSeal` = sha256 over canonical lines of the JobSpec, data_manifest_hash, code_version (src tree hash + lock sha256 + CPython and libmpdec versions), model versions, seeds and all records;
  - AvailabilityPolicy implements section 4.7, with the 900 s statistics default.
- **Keys:** none.
- **Tests:** round trips; a total order on random events; SplitMix64 golden vectors; RunSeal invariance under dict order and PYTHONHASHSEED 0/1/4242 (subprocess); availability goldens per source.
- **Mutations:** M12-17 (RNG from time), M12-18 (set order in the merge key), availability lag 0 for 5m statistics.
- **Acceptance:** BT1 GREEN; arm64 (seal goldens).
- **Must NOT:** define a rule grammar (the Phases 10-11 spec is referenced by hash); import numpy.

### BT2 Chunk codec and archive formats (size M; after BT1)

- **Files:**
  - `src/trader_domain/bar_chunk.py`;
  - `src/trader/adapters/binance/archive_paths.py` and `parse_archive.py`;
  - `tests/unit/lab/test_chunk_codec.py`, `tests/unit/binance/test_parse_archive.py`;
  - fixtures: trimmed CSVs of 1m klines, mark, index, fundingRate, aggTrades, metrics and bookDepth from the hist-data captures. Header rows are kept; source lines name `.cache/p12-design/hist-data/live/`.
- **Behaviour:**
  - fixed scales per (family, symbol) from tickSize and stepSize;
  - the digest is over uncompressed bytes;
  - zlib level 6 for storage;
  - the parser reads the header and refuses unknown columns;
  - the name allow-list (exact pattern) refuses `part-*.zip` and `__HIVE_DEFAULT_PARTITION__`;
  - the ms range is asserted;
  - files are opened as UTF-8; a non-ASCII symbol fixture is included.
- **Tests:** codec round trip (property); recompression independence (zlib levels 1 and 9 give the same digest); parser goldens; refusal cases.
- **Mutations:** M12-20 (hash over compressed bytes); a dropped header check; a cp1256 open.
- **Acceptance:** BT2 GREEN; arm64 (`test_chunk_codec.py` appended).
- **Must NOT:** perform I/O in L0; download anything.

### BT3 Tape import and the temporary recorder's format (size M; after BT2)

- **Files:** `src/trader/labdata/__init__.py`, `tape_import.py`; tests with a trimmed fixture of the `/data/tape` layout (`tape_recorder.py:8, 107, 116, 121, 199-217`).
- **Behaviour:**
  - read-only, closed days only, byte-offset checkpoints;
  - the family comes from `o.st` or exchangeInfo, never from the folder (the cm channel holds merged USD-M events);
  - dedupe on (s, E, T, z, ap) across folders;
  - keep both rt and E;
  - gap files become NO_DATA intervals;
  - a silence detector: no USD-M liquidation for more than 600 s is a suspected gap (about 37 events a minute were seen LIVE);
  - every liquidation is labelled SAMPLE;
  - 5m statistics become FuturesStat chunks with `available_ns` per C11.
- **Keys:** `lab.tape.silence_alarm_s` 600.
- **Tests:** import goldens; dedupe across folders; gap and silence intervals; an availability canary (a row moved one period earlier is caught).
- **Mutations:** family from the folder; dedupe off; gap ignored.
- **Acceptance:** BT3 GREEN.
- **Must NOT:** write into `/data/tape`; delete raw files (retention is BT4).

### BT4 The product tape recorder (size L; arm64; after BT3; useful once core runs on the router)

- **Files:**
  - `src/trader/labdata/recorder.py` (RecorderSink);
  - the hub wiring in the composition root;
  - the D19 extension in `trader.marketdata` only if not yet landed (H-8): `!forceOrder@arr` on `wss://fstream.binance.com/market/ws`, plus the dapi liquidation stream on its routed path;
  - the scope grants it needs (exact rows, pinned).
- **Behaviour:**
  - All-market liquidations from both hosts, deduped.
  - 5m openInterestHist, takerlongshortRatio and basis for EVERY TRADING perpetual: USD-M including TRADIFI_PERPETUAL, and COIN-M through the dapi futures data endpoints (their exact paths and parameters UNVERIFIED; BT4 reads the COIN-M docs first and records the page). Each row stores `first_seen_ns`. Weight-0 endpoints, paced under 1,000 requests per 5 min per IP.
  - Per-15-minute spread statistics for every pair from `!bookTicker`.
  - markPrice@1s for symbols held or shortlisted (at most 100).
  - A REST depth rotation (limit 50) over every pair every 30 min, stored as band summaries (cumulative notional within 5, 10, 25, 50, 100, 200 bps per side).
  - Daily exchangeInfo snapshots of fapi and dapi: filters, brackets where public, onboardDate, deliveryDate, status.
  - Retention: raw JSONL pruned after `learn.tape.retention_days`; normalised chunks kept (Q3).
- **Keys:**
  - `learn.tape.retention_days` 90 (the name LP 14 assigned to Phase 12);
  - `lab.tape.depth_rotation_interval_s` 1800, `lab.tape.depth_rotation_limit` 50;
  - `lab.tape.max_weight_per_min` 60;
  - `lab.tape.mark1s_max_symbols` 100;
  - `lab.tape.bookticker_bucket_s` 900.
- **Tests:**
  - fake hub streams through the recorder;
  - first_seen stamped;
  - the weight governor never exceeds its key;
  - retention keeps chunks;
  - a kill -9 mid-write leaves a recoverable checkpoint (arm64).
- **Mutations:** the legacy `/ws` path; dropped TradFi rows; first_seen missing; retention deleting chunks.
- **Acceptance:** BT4 GREEN; arm64.
- **Must NOT:** subscribe any private stream (SCOPE-STREAM); exceed the weight key; run while the hub is DEGRADED for that symbol (gaps are recorded instead).

### BT5 Import plan, fetch and verify (size L; arm64; after BT2; any time after LX port chunk C)

- **Files:**
  - `src/trader/labdata/plan.py`, `importer.py`;
  - `HttpTransport.fetch_to_file(request, path, max_bytes)` in `src/trader/adapters/base/transport/`, with both implementations and contract cases (truncation, size cap, checksum mismatch);
  - `src/trader/admin/ctl/lab.py` (`lab import plan|fetch|verify`) and `lab_real_wiring.py`;
  - scope grants: SCOPE-URL `literal 'https://data.binance.vision'` and the S3 listing host, in `lab_real_wiring.py` only;
  - tests with a FakeArchive.
- **Behaviour:**
  - DownloadPlan from a listing: every file's name, URL, size, LastModified, and its checksum path. The plan hash is shown to the user, and `fetch` refuses any file outside an approved plan hash.
  - Per file: fetch to a temp dir; verify sha256 against `.CHECKSUM`; normalise to chunks; MANIFEST row (source sha256, chunk digest); delete the zip.
  - At most 4 parallel GETs; a bandwidth cap; the night window; paused on hub data-quality alarms or core loop-lag p99 > 50 ms.
  - Flat dead months are skipped by size and verified by content.
  - The lab disk cap and sub-caps are enforced before each file.
- **Keys:**
  - `lab.import.max_parallel` 4;
  - `lab.import.max_mbps` 40;
  - `lab.import.window_utc` "21:00-03:00";
  - `lab.disk.cap_gib` 200 (the user's Q11);
  - `lab.disk.aggtrades_cap_gib` 70;
  - `lab.disk.bundles_cap_gib` 20;
  - `lab.disk.cache_cap_gib` 20.
- **Tests:**
  - plan determinism;
  - an unapproved file refused;
  - checksum mismatch and truncation refused;
  - republished-file handling (a new LastModified and sha means a new manifest row, and the old chunk is kept for old runs);
  - cap refusal;
  - pause on alarm.
- **Mutations:** skip checksum; accept a stray file; fetch outside the plan; cap check after write.
- **Acceptance:** BT5 GREEN; arm64. The first real Stage 1 fetch happens on the router only after Q2's yes.
- **Must NOT:** fetch in tests; keep zips past verification; use the Binance API pools for archive files.

### BT6 Universe, survivorship, REST backfill and nightly sync (size M; after BT5)

- **Files:**
  - `src/trader/labdata/universe.py`, `rest_backfill.py`, `sync.py`;
  - additive MarketClient reads `fetch_funding_history`, `fetch_index_price_klines` (and `fetch_mark_price_klines` if P5 E15 has not landed);
  - the store rows `lab_universe_epoch`.
- **Behaviour:**
  - InstrumentEpoch per section 4.7;
  - `...SETTLED` folders as epochs;
  - `UniverseAt(t)` and `InstrumentAt(t)` return only rows with listed_from <= t;
  - the monthly survivorship coverage report, with SURVIVORSHIP_RISK above a 2% gap;
  - FILTERS_CURRENT before our snapshots;
  - REST gap fills of Stage 0, paced in the DATA lane;
  - a nightly sync of yesterday's daily 1m trade, mark and index files for every TRADING pair (about 2,500 small GETs, about 0.15 GB a day, zero API weight).
- **Keys:** `lab.backfill.max_weight_per_min` 300 (night window only); `lab.universe.coverage_gap_max` 0.02.
- **Tests:**
  - an SRMUSDT dead-tail fixture (flat 0.2870, volume 0, months of 206-234 KB) is never tradable;
  - an OMGUSDT SETTLING fixture with deliveryDate;
  - a planted delisted symbol with a -90% path is selected when its rule fires (LA-7);
  - funding interval derived from rows (1 h, 4 h and 8 h fixtures).
- **Mutations:** M12-10 (delisted dropped), M12-11 (post-delist bars tradable), universe without as_of, 8 h funding assumed.
- **Acceptance:** BT6 GREEN.
- **Must NOT:** rank a universe by today's volume; read a filter snapshot later than t.

### BT7 Validation statistics kernel and splits (size L; arm64; after BT1 and LE1)

- **Files:** `src/trader_domain/lab_splits.py`, `lab_stats.py`; `tests/unit/lab/test_stats_golden.py`, `test_splits.py`, `test_stats_properties.py`.
- **Behaviour:** section 4.5: WF classes A-D, purge and embargo, CPCV and its fallback, DSR family and global, PBO-CSCV with CASH, stationary bootstrap indices, matched baseline p, max drawdown, LCB. n_eff and the e-process are imported from `learn_stats`.
- **Keys** (learning names reused where they exist):
  - `lab.wf.{A,B,C,D}.*` (table of 4.5); `lab.wf.min_train_trades` 100; `lab.wf.min_test_trades` 20;
  - `lab.retune.cpcv_groups` 10, `.cpcv_test_groups` 2, `.cscv_blocks` 12;
  - `lab.cpcv.min_groups` 6; `lab.pbo.min_candidates` 16; `lab.pbo.cash_dominance_max` 0.5;
  - `lab.dsr.cluster_rho` 0.8;
  - `lab.mc.draws` 5000, `.block_min` 5, `.block_max` 100;
  - `lab.baseline.draws` 1000;
  - `lab.max_test_looks` 1.
- **Tests (Fraction oracles, validation-stats V1-V12):**
  - PSR core z^2 = 200/201;
  - DEFF = 2 and n_eff = 4;
  - the CSCV 3x4 matrix gives PBO = 2/3, with its per-combination (best, rank) list;
  - exact CPCV purge and embargo sets;
  - fold boundaries; max drawdown 4;
  - ledger clustering by cov^2 >= (4/5)^2 var var;
  - e-LOND thresholds 40, 120, 240, 400;
  - funding 1/10 against 0 across the 15 s boundary;
  - gate boundaries at 1/5 and 3/5; regime additivity; the cost identity.
  - Goldens: SR0 0.1132, DSR 0.9004; C(12,6) = 924; 45 splits and 9 paths.
  - Properties: DSR non-increasing in N; noise PBO about 0.5; a planted edge gives a low value.
- **Mutations:** M12-13 (no purge or embargo 0), M12-14 (DSR with N = 1 or passing trials only), M12-16 (PBO combinations cut or the logit sign flipped), CASH column dropped, iid shuffle instead of block bootstrap.
- **Acceptance:** BT7 GREEN; arm64 (`test_stats_golden.py` appended).
- **Must NOT:** use numpy, libm transcendental functions or `statistics.NormalDist`; duplicate `learn_stats`.

### BT8 Trial ledger, experiments, jobs and bundle ingest (size L; arm64; after P5 E4 and LE0)

- **Files:**
  - `src/trader/learn/lab/` (`experiments.py`, `jobs.py`, `ledger.py`, `ingest.py`);
  - `src/trader/store/repos/lab.py` and a migration (tables of 4.2);
  - `src/trader_lab/__main__.py`, `job.py`, `bundle.py`, `pool.py`;
  - scope grant: SCOPE-PROC `imports concurrent.futures.process` in `src/trader_lab/pool.py`;
  - the supervisor entry that starts a lab job under uid `lab` (a deploy change, H-10).
- **Behaviour:**
  - ExperimentRegistry chains a pre-registration (spec hash, grid, window, universe rule, models, seed, success keys) BEFORE the job file is spooled.
  - LabJobs starts jobs through the supervisor, at most `lab.max_parallel_jobs`. Jobs pause while RECOVERING, or while core loop-lag p99 > 50 ms.
  - BundleIngest:
    - verifies the seal;
    - requires trial count = registered grid;
    - recomputes DSR and PBO with the L0 kernel;
    - writes in one transaction;
    - refuses unregistered jobs, count mismatches and seal mismatches.
  - TrialLedger counting rules are those of 4.5.
  - The SL-C1 research trials are imported as RESEARCH_SCRIPT rows: 240 rows = 3 runs x 80 (40 configurations x 2 signs). Their 2026-06-17..2026-10-15 window is marked BURNED for the SL-C1 family.
  - The 211 knowledge-card hypotheses are registered (REGISTERED, not run) with a parse status.
- **Keys:** `lab.max_parallel_jobs` 3; `lab.pause_loop_lag_ms` 50.
- **Tests:**
  - the chain verifies; a tampered row breaks it;
  - an unregistered bundle is refused; a missing trial is refused;
  - recomputation mismatch is refused;
  - research import goldens;
  - N is monotone;
  - a failed run still counts;
  - a kill -9 during ingest leaves no partial run (arm64).
- **Mutations:** M12-15 (failed trials not ledgered), M12-27 (unregistered JobSpec ingested), recompute skipped, window change deduped.
- **Acceptance:** BT8 GREEN; arm64.
- **Must NOT:** let the lab open a database (SW-4); let an AI request bypass pre-registration.

### BT9 Cost and latency models (size L; after BT4 formats and P5 E14)

- **Files:**
  - `src/trader_domain/latency_model.py`, `cost_model.py` (extends the P5 pre-trade estimate);
  - `src/trader/labdata/cost_table.py`: the CostTable builder from recorder data, archive bookDepth and bookTicker, and effective-spread estimators (aggTrades buyer-minus-seller prints; Corwin-Schultz and Abdi-Ranaldo from bars, cross-check only);
  - store rows `lab_cost_table`.
- **Behaviour:**
  - CostTableRow per (symbol epoch, 15-minute UTC bucket of the day);
  - the source rank of sim-fidelity section 3;
  - ESTIMATED when the current point-in-time tercile prior is used;
  - BASE uses spread p50 and depth p50; STRESS uses spread p90 x 2 and depth p10;
  - the square-root fallback Y = 1.0 is labelled ESTIMATED;
  - own-depth consumption decays with tau 10 s;
  - rows older than 30 days from a trade give COSTS_OUT_OF_WINDOW and STRESS costs;
  - the latency model holds the table of 4.4, both write paths, and a version.
- **Keys:**
  - `lab.slip.stress_multiple` 2.0 (LE12 name);
  - `lab.cost.max_row_age_days` 30;
  - `lab.cost.impact_y` 1.0;
  - `lab.cost.own_decay_s` 10;
  - `lab.latency.write_path` {FRESH, PREOPENED_SINGLE_USE}, default FRESH (as built).
- **Tests:**
  - LIVE-capture goldens: the 568-perpetual tercile spreads (4.27, 3.39 and 1.80 bps medians) and the n = 3 book walks from `sim-fidelity/probe_costs.out.json`;
  - STRESS >= BASE cost (property);
  - latency monotonicity: a momentum fill never improves with more latency;
  - inverse-CDF determinism.
- **Mutations:** M12-08 (spread dropped on one leg), M12-09 (impact 0), M12-25 (stress multiple 1), STRESS weaker than BASE, warm path used while FRESH is built.
- **Acceptance:** BT9 GREEN.
- **Must NOT:** fit a cost from future rows; lower a cost (lowering is L8 in Phase 13).

### BT10 FM2 in VenueCore, and LabVenue (size L; arm64; after P5 E10 and E15)

- **Files:**
  - `src/trader_domain/venue_core.py` (H-6 amendments, reviewed by the P5 owner);
  - `src/trader_domain/fill_model.py`;
  - `src/trader_lab/lab_venue.py`;
  - VenueContractSuite subclass for LabVenue;
  - P-file additions.
- **Behaviour:**
  - section 4.4 in full: tiers, BASE and STRESS, the queue model, the stop window, same-bar order, exact funding with the 15 s STRESS rule, whole-margin liquidation, delivery and delist settlement, rejects (-4131, -5021, -5022, -2027), point-in-time rounding;
  - FillAudit fields on every fill (BASE and STRESS prices, M_dec, M_arr, P_fill, latency sample id, tier, profile, maker or taker).
- **Keys:** `lab.fill.max_participation` 0.10; `lab.fill.through_ticks.base` 1, `.stress` 2; `lab.funding.boundary_s` 15.
- **Tests:**
  - P5 OP-3 and FM-11 stay green;
  - STRESS PnL <= BASE PnL per trade and tier;
  - funding conservation;
  - Rule A gives a full fill; ahead_factor infinite gives no touch fill;
  - goldens:
    - P4 liquidation prices 1153.2565 and 26316.8933;
    - BTCUSDT 2020-03-12 12:00 contract low 6000.00 against mark low 6019.63 (a stop at 6010 triggers on contract, not on mark);
    - funding -0.300% at 2020-03-13 08:00;
    - jittered fundingTime 1583884800001;
    - the 4 h interval;
    - OMGUSDT dead bars;
    - the immediate-trigger stop reject inside the window.
- **Mutations:**
  - M12-03 (fill at decision price), M12-04 (target before stop), M12-05 (gap fill at trigger), M12-06 (funding skipped, sign flipped, or charged after close), M12-07 (maker fee on a taker fill), M12-12 (liquidation on last price or skipped);
  - liquidation as LP plus fee instead of full margin;
  - router latency on exchange-side stops;
  - stop active inside the window;
  - q instead of nq live;
  - mark/contract swap.
- **Acceptance:** BT10 GREEN; arm64 (golden fills appended).
- **Must NOT:** import trader; change PaperVenue v1 behaviour (v2 is BT18).

### BT11 Replay loop, ReplayMarketFacts and look-ahead guards (size L; arm64; after BT3, BT6 and BT10)

- **Files:** `src/trader_lab/replay.py`, `replay_facts.py`, `archive_reader.py`; `tests/unit/lab/test_replay.py`; `tests/integration/lab/test_leakage_canaries.py`.
- **Behaviour:**
  - k-way merge by `event_order_key`;
  - ReplayClock advances to each `available_ns`;
  - ReplayMarketFacts serves only data with `available_ns <= now` and closed bars, else LookAheadError;
  - the archive reader checks every chunk digest against the MANIFEST, streams day blocks of int columns, and never builds bar objects in bulk;
  - market_quality verdicts come from the same L0 rules (gaps give NO_TRADE, M§73);
  - RLIMIT_AS 1 GiB is honoured.
- **Tests (LA-1..LA-9):**
  - prefix invariance;
  - a reader spy;
  - availability lags per source;
  - shuffled labels; time reversal;
  - a planted peeking edge is flagged and excluded (LEAKY_REPLAY);
  - the delisted-winner fixture;
  - STALE_SIGNAL;
  - event-time stamping of multi-bar patterns at the confirming close;
  - a memory test under RLIMIT_AS on a full year of one symbol (arm64).
- **Mutations:** M12-01 (forming bar served), M12-02 (zero lag on 5m statistics), M12-24 (LEAKY_REPLAY counted), digest check skipped.
- **Acceptance:** BT11 GREEN; arm64. `leakage_flags` = 0 on the goldens.
- **Must NOT:** read a file outside the manifest; allocate per-bar Decimal objects in bulk.

### BT12 BacktestRunner: the same decision code (size L; after P4 complete, P5 E11-E14, Phases 10-11 L0 kernels, and H-1/H-2/H-5)

- **Files:**
  - `src/trader_lab/runner.py`;
  - the P4 admissions of H-5 in its L0 modules (a small change landed by this task with the P4 owner's review);
  - `tests/integration/lab/test_shell_equivalence.py`, `test_runner_modes.py`;
  - scope grant: SCOPE-TRADE "calls submit_order", "calls cancel_order", "calls submit_algo", "calls cancel_algo" in `src/trader_lab/runner.py` (the "defines" rows stay in venue_core as P5 granted).
- **Behaviour:**
  - the chain of 4.1;
  - Mode R: each symbol is its own BACKTEST book at `lab.ref_risk_fraction`, giving net R episodes;
  - Mode B: one BACKTEST book under the user's limit set from `paper.starting_equity_usd`, with Phase 10 ranking, the position caps, CVaR, liquidity caps and the kill switch; it gives drawdown, Monte Carlo, crash results and the final gate;
  - EPHEMERAL accounts (P4 D-01);
  - LIQUIDITY_PROXY and LAB_ASSUMED_ARMED only on BACKTEST, with labels;
  - the BR AMENDMENT 4 fast budget for fast rules;
  - recorded plans as PLAN_REPLAY, never dispatched after valid_until;
  - KELLY_NO_EDGE probe sizes per P4;
  - INV_NO_MARTINGALE refuses averaging down.
- **Keys:** `lab.ref_risk_fraction` 0.005; `lab.authority.assumed_armed` true; `lab.liquidity_proxy.error_stress` 2.0; `lab.virtual_wallets` [] (Q16 default sets USDC and COIN for BACKTEST and SIM).
- **Tests:**
  - shell equivalence: one recorded stream through the core shell (ManualClock + SimExchange) and the lab shell (LabVenue) gives identical sequences of (intent, RiskCheckRecord, DispatchPlan, fill, protection) hashes;
  - a mutation of a live rule changes the backtest golden;
  - no proxy gives RISK.LIQUIDITY_UNKNOWN;
  - assumed authority on PAPER gives RISK.NO_BRAIN_AUTHORITY;
  - an SL-C5 averaging-down fixture is refused;
  - two runs with different external histories give identical results (EPHEMERAL).
- **Mutations:** M12-22 (SYNTHETIC or proxy accepted on PAPER or LIVE), assumed authority on PAPER, M12-28 (sizing on future equity), M12-29 (Risk Engine bypassed), M12-30 (a plan triggering after valid_until), M12-23 (bench read).
- **Acceptance:** BT12 GREEN.
- **Must NOT:** re-implement any kernel (LAB-3); call a provider (P-11); import ExecEngine, Guard or OMS.

### BT13 Validation pipeline, Monte Carlo, benchmarks, regime reports, crash suite and the LAB gate (size L; after BT7 and BT12)

- **Files:**
  - `src/trader_lab/validation.py`, `montecarlo.py`, `benchmarks.py`, `crash.py`;
  - `src/trader_domain/lab_gate.py`;
  - `src/trader_lab/report.py` (the ReportRecord builder);
  - the crash-day selector, which writes the frozen hashed list.
- **Behaviour:**
  - sections 4.4-4.5 orchestrated per family: the partition, WF, CPCV, DSR, PBO, Monte Carlo, the baseline, regime cells, benchmarks and concentration;
  - reports show gross, costs and net side by side;
  - reports show cost per trade in R, the liquidity-tercile split, results with and without the top symbol, medians, trades needed n = (1.645 sd / mean)^2, drawdown depth and duration, and the latency curve;
  - `lab_gate.evaluate(report, promo values, limit set)` returns PASS, FAIL or INSUFFICIENT_DATA with reasons.
- **Keys** (class H promo.lab.*, LP 5.9 values with C13 and C14):
  - `promo.lab.min_trades` 200, `.min_n_eff` 150, `.min_days` 365, `.min_regimes` 3, `.min_symbols` 5, `.min_symbols_small_family` 3;
  - `.oos_lcb_min_R` 0;
  - `.wf_positive_fraction` 0.6, `.wf_degradation` 0.5, `.param_stability` 0.6;
  - `.dsr_family` 0.95, `.dsr_global` 0.50, `.pbo_max` 0.20;
  - `.mc_dd_p95_max` 0.30 (bound by the user's drawdown limit), `.mc_p_mean_le0_max` 0.10;
  - `.baseline_p_max` 0.05;
  - `.concentration_symbol` 0.20, `.concentration_day` 0.25, `.concentration_regime` 0.60;
  - `.year_positive_fraction` 0.6;
  - `.gross_over_stress_cost_min` 1.5;
  - `.crash_days_hash`;
  - `lab.mc.slip_sigma_ln` 0.54; `lab.mc.stop_fail_rate` 0.002.
- **Tests:**
  - T162 Donchian hand-computed golden on about 200 bars (BATCH-1 section 7);
  - a noise strategy fails (false-pass fraction <= 0.05 over seeded noise);
  - a planted edge passes on synthetic data;
  - a missing promo key gives SYS.POLICY_INCOMPLETE;
  - the C13 bound uses the user's limit;
  - the crash list is frozen before any candidate run (ledger order);
  - Monte Carlo seeded determinism.
- **Mutations:** HYPOTHETICAL rows pooled into evidence; the gate reading BASE instead of STRESS; CONCENTRATED able to promote; a crash day skipped; the gate without its DSR_global clause.
- **Acceptance:** BT13 GREEN.
- **Must NOT:** let a gate number come from numpy; let a lab result activate anything (proposals only, LP LE12).

### BT14 The SIMULATION rung (size L; arm64; after P5 E19 and BT12)

- **Files:** `src/trader/simulation/` (`campaign.py`, `feed.py`, `__main__.py`); `tests/integration/simulation/`.
- **Behaviour:**
  - The version runs on SimExchange with recorded data, a virtual clock and the RC 9.1 faults: lost reply, duplicate or reordered events, stale REST, reject at trigger, clock jump, 418, router power cut.
  - Real ExecEngine, Guard, OMS and Recon, with VolatileJournal and memory sinks only.
  - Pass:
    - no duplicate order;
    - protect first;
    - no unprotected position past `protect.verify_deadline_ms`;
    - recon converges.
  - The PnL impact of the faults is reported.
  - With faults off it equals the lab replay byte for byte.
- **Keys:** `sim.campaign.runs` 100; `sim.fault.profile` RC91_DEFAULT.
- **Tests:** the parity differential (D-37 style); each fault scenario's pass condition; ADL injection.
- **Mutations:** a fault silently skipped; protect-first order swapped; a duplicate order allowed on a lost reply.
- **Acceptance:** BT14 GREEN; arm64.
- **Must NOT:** open core.db for writing; reach a transport.

### BT15 Replay-screen API, M§57 tools, AdminApi lab verbs and version pointers (size M; after BT8, BT13, P5 E17 and E18)

- **Files:** `src/trader/learn/lab/replay_screen.py`, `reports.py`; the AdminApi verbs `lab.run`, `lab.report`, `lab.jobs`; the tool verbs `run_backtest`, `run_simulation`, `get_job_result` on tool.sock (spec hash only); the M§36 version pointers.
- **Behaviour:**
  - The LE10 S0 screen runs variant and champion over the last 90 days at 2x cost. It returns paired d and the variant's expectancy.
  - An AI request is pre-registered as an AI_PROPOSAL trial before it runs. It cannot supply a metric, label, cost or gate input (G-05).
  - Version records point to computed reports, never typed values.
- **Keys:** `lab.screen.window_days` 90; `lab.ai.max_jobs_per_day` 10.
- **Tests:** an S0 golden; an injection attempt (an AI-supplied cost) refused; a quota; pointers resolve to sealed runs.
- **Mutations:** the AI supplies a metric; a screen without the ledger row; screen costs at 1x.
- **Acceptance:** BT15 GREEN.
- **Must NOT:** expose a raw file path or database to an AI.

### BT16 Acceptance workload and Phase 12 exit keys (size L; after BT0-BT15; real-data runs after Q2)

- **Files:**
  - `tests/acceptance/lab/` (fixture-scale goldens in the gate);
  - `docs/evidence/phase-12/report.md` (the short report of about 2 pages);
  - the run specs under `config/lab/specs/` (data, hashed).
- **Behaviour.** Each candidate runs end to end with a complete, reproducible, honestly tagged report. A REJECT verdict is a valid pass.
  1. **T162 Donchian/Turtle family:** the first golden family.
  2. **SL-C1:**
     - Parity first: with the `RESEARCH_PARITY` profile (latency 0, costs 0, fill at signal close, exit at bar close; allowed ONLY in this test, never for gates), reproduce the script's gross bps on its cached top-2 12-day klines to 0.01 bps.
     - Then the point-in-time run on the archive, under the following conditions:
       - class A WF on the DEV segment before 2026-06-17;
       - the declared stop grid;
       - funding in STRESS (the exit is at a funding time);
       - the trial ledger.
     - Expected path: REJECT, unless the net LCB at 2x is above 0.
  3. **SL-C2:**
     - Perpetual against quarterly, and COIN-M against USD-M.
     - Legs count gross. The 48 h cutoff applies. Settlement uses the 30-minute index mean. Inverse PnL. VIRTUAL_WALLET in BACKTEST.
     - Likely INSUFFICIENT_DATA, which sends it to the forward route.
  4. **SL-C3:** FOMC only now (static calendar, with `announced_at`). CPI and payroll after the TR Q14 probe. Unlocks and upgrades are DATA_UNAVAILABLE.
  5. **SL-C4:** FORWARD_ONLY until an official Binance announcement source with timestamps is verified. PROXY_TIMESTAMP variants never reach a gate.
  6. **SL-C5:**
     - Range regime only. Fixed levels and inventory. One position with one exchange-side stop. No averaging past the inventory.
     - T1 STRESS is required.
     - Trend days and 2025-10-10 are replayed.
  7. **SL-C6:** liquidation clusters from the tape plus OI. MODEL ESTIMATE; FORWARD_ONLY or DATA_WINDOW_LIMITED.
  8. **The 211 cards:** a parse-status report (SUPPORTED, or REFUSED with the grammar gap named, for example channel_exit).
- **Phase 12 exit keys:**
  - `leakage_flags` = 0;
  - `rerun_hash_equal` = true (x86_64, and a native router sample);
  - `shell_equivalence` = pass;
  - `sim_parity` = pass;
  - `survivorship_gap` <= 0.02;
  - `trials_without_ledger_row` = 0;
  - `crash_suite_complete` = true;
  - SL-C1..C6 reports complete;
  - mutation survivors = 0.
- **Tests:** the fixture-scale acceptance goldens; the report golden with gross, costs and net columns and the "hypothetical" sentence.
- **Mutations:** the full M12 list (hardening re-runs it).
- **Acceptance:** BT16 GREEN, plus the real-data runs recorded with their seals (router, or laptop seals re-verified on the router per Q5).
- **Must NOT:** claim profit; show any figure as a balance.

### BT17 Paper feeds and latency measurement (size M; arm64; after Phase 12 accepted and P5 E15)

- **Files:**
  - the D19 extension for `<symbol>@aggTrade` (MARKET route) if not landed (H-8);
  - depth@100ms and aggTrade subscriptions for every symbol with a paper working order or position (HO13-03);
  - `src/trader/sys/latency_probe.py`, with a fresh-connection read option (an additive TransportSettings flag);
  - stream-lag measurement (E against offset-corrected receive time).
- **Behaviour:**
  - The fresh-connection probe sends GET `/fapi/v1/time` on a NEW TLS connection every 300 s (weight 1). It records connect_ms, tls_ms and ttfb_ms: the write-path distribution before any order exists.
  - The stream lags of bookTicker, aggTrade and markPrice are measured.
  - The distributions are versioned into `latency_model_version` weekly.
- **Keys:** `paper.probe.interval_s` 300; `paper.feed.max_symbols` 50.
- **Tests:** probe accounting (weight); subscription lifecycle on open and close; lag computation with a clock-offset fixture.
- **Mutations:** probe on a kept-alive connection; offset not subtracted.
- **Acceptance:** BT17 GREEN; arm64.
- **Must NOT:** send a non-GET; exceed the stream limits of Phase 3.

### BT18 PaperBroker = PaperVenue v2 (size L; arm64; after BT10 and BT17)

- **Files:** `src/trader/adapters/paper/broker.py` (`class PaperBroker`), `queue.py`; a migration for the v2 columns of `paper_fill`; scope grant SCOPE-LATER "class PaperBroker" (pinned).
- **Behaviour:**
  - FM2 at T2 on the live book, the queue model on live prints (nq), BASE and STRESS on every fill;
  - whole-margin liquidation with the account's signed brackets once P5 reads them;
  - funding at the exact fundingTime from the mark stream;
  - latency from the BT17 probe (`paper.latency.source` gains MEASURED_WRITE_PATH, the new default);
  - FillAudit rows;
  - paper.db committed before the reply; gap_replay with adverse ordering;
  - v1 rows keep fill_model_version 1;
  - the label stays UNCALIBRATED until BT19;
  - the BR AMENDMENT 4 authority rule applies (PAPER as LIVE).
- **Keys:** `paper.latency.source` MEASURED_WRITE_PATH; `paper.fill.profile_for_gates` STRESS.
- **Tests:**
  - VenueContractSuite;
  - the D-37 parity with LabVenue on a recorded stream (faults off);
  - zero non-GET (transport spy);
  - a LIVE object never fills on paper;
  - a restart with gap_replay (arm64 kill test);
  - the v1-to-v2 migration.
- **Mutations:** M13-01 (a twin reaches a venue), M13-02 (a non-GET request in paper), M13-09 (restart without gap_replay), fill on touch, read-RTT latency kept.
- **Acceptance:** BT18 GREEN; arm64.
- **Must NOT:** show or export a paper balance; import trader.adapters.binance.

### BT19 Fill calibration (size M; after BT18, LE4 and LE6)

- **Files:** `src/trader/learn/calib/fill_calib.py` (FillCalibrator); the `learn_realism` extension (LE4); tests.
- **Behaviour:**
  - Bucket = (family, liquidity tercile, order kind {taker, maker, stop-trigger, take-profit}, size share {<1%, 1-5%, 5-10% of depth within 50 bps}, volatility tercile).
  - Residual e = reference cost - model cost, in bps. The reference is the recorded-book walk at t_m before GO LIVE, and the real fill against its PAPER twin after GO LIVE.
  - A haircut of max(0, UCB95(mean e)) applies from 30 fills, raised at once (TIGHTEN).
  - The m_exec CUSUM uses k 2 bps and ARL0 600.
  - Lowering only through L8: >= 200 fills, CS upper bound below the model, at most -10% per 7 days.
  - A maker fill rate below the STRESS prediction means MODEL_BROKEN, and m_exec 0 for maker entries.
  - Every change bumps `cost_model_version` and triggers re-screens; versions are never pooled.
  - Status labels: UNCALIBRATED, CALIBRATED_PRELIVE, CALIBRATED_LIVE.
  - `paper.queue.ahead_factor` only rises before live.
- **Keys:** `learn.calib.min_fills` 30; `learn.calib.lower_min_fills` 200; `learn.calib.lower_max_step` 0.10; `learn.calib.lower_period_days` 7.
- **Tests:** haircut >= 0; never lowered below 200 fills; CUSUM golden; label transitions; markouts at 1, 10, 60 and 300 s.
- **Mutations:** M13-03 (cost lowered without L8), M13-07 (absolute instead of signed error), ahead_factor lowered before live.
- **Acceptance:** BT19 GREEN.
- **Must NOT:** read his manual fills (LP Q6); write risk.limits.*.

### BT20 Shadow engine, LE9 (size L; arm64; after BT18 and LE5; precondition: the router benchmark P3 recorded)

- **Files:** as LP LE9: `src/trader/learn/shadow/` (`engine.py`, `thin.py`, `ledger.py`); tables `shadow_run` and `shadow_obs`.
- **Behaviour:**
  - LP LE9 unchanged: SH-1..SH-5, thinning to one observation per (lineage, cluster, hour), HYPOTHETICAL rows, no order, no reservation, zero non-GET, the loop-lag pause, caps;
  - plus FM2 at STRESS on both sides of every pair;
  - FORWARD_ONLY specs (SL-C4, SL-C6, brain families) collect their forward evidence here.
- **Keys:** the LE9 keys (`learn.shadow.*`).
- **Tests:** the LE9 tests, and the same fill model on both sides.
- **Mutations:** a twin reaching PaperBroker or Binance; thinning off; the governor ignored.
- **Acceptance:** BT20 GREEN; arm64 (CPU budget).
- **Must NOT:** run tape replay for more than the champion and challengers; write paper.db.

### BT21 Paper evidence, PaperGate, GO LIVE readiness and the live ladder proposal (size L; after BT19, BT20, LE0, LE1, P5 E16 and E17)

- **Files:**
  - `src/trader/learn/paper/` (`evidence.py`, `gate.py`, `readiness.py`);
  - the live.go precondition hook (P5 E16);
  - AdminApi verbs `paper.report`, `paper.gate.status`, `golive.readiness`, `live.ladder.proposal`;
  - the PAPER twin after GO LIVE (HO13-05; the book is in the ti_ hash).
- **Behaviour:**
  - **PaperEvidence:** episodes and n_eff per lineage; books never pooled; HYPOTHETICAL shadow rows never counted as paper trades.
  - **PaperGate:** section 4.5 PAPER forward, computed with the LE1 kernel. Plus e-LOND at alpha 0.05 per 90-day epoch across MAJOR candidates, if Q12.
  - **GoLiveReadiness** (a separate page; never an M§77 line):
    - at least one lineage LIVE-eligible;
    - at least 30 days of paper;
    - portfolio LCB95 >= 0 at calibrated costs;
    - max drawdown <= 50% of the limit in R;
    - zero unresolved protection or liquidation incidents;
    - reconciliation clean for 7 days;
    - the fill-realism criteria of 4.4;
    - the label "fills not yet calibrated against real orders".
  - live.go answers LIVE_LOCKED until phase_gate rows 1..19 pass AND readiness passes. The M§77 screen keeps exactly its 8 items and the typed phrase.
  - **Live ladder:** after GO LIVE, CONTROLLED LIVE at E_base = min(E, 10%). Each lineage starts at m 0.5 for max(100 trades, 14 days). The program PROPOSES each step (0.25, 0.50, 1.00) when all of these hold:
    - >= 45 days and >= 100 live trades at the current step;
    - live LCB95 >= 0 at real costs;
    - drawdown <= 10% of E_base;
    - slippage model error <= 0.25;
    - zero incidents;
    - no loss event.
  - He applies each step with one tap that writes the HUMAN row of `risk.limits.controlled_live_capital_fraction`. Demotion is immediate.
- **Keys:**
  - `promo.paper.min_trades` 100, `.min_n_eff` 80, `.min_days` 14, `.min_regimes` 2;
  - `.eprocess_alpha` 0.05, `.elond` true, `.slip_ratio_max` 1.5, `.backtest_consistency_z` -2.33;
  - `promo.golive.min_paper_days` 30, `.recon_clean_days` 7, `.min_fills_per_bucket` 200, `.min_taker_fills` 200, `.min_symbols` 20, `.min_stress_days` 1, `.min_maker_orders` 50;
  - `promo.live.ladder` [0.10, 0.25, 0.50, 1.00], `.step_min_days` 45, `.step_min_trades` 100, `.step_max_dd_of_base` 0.10, `.step_slip_model_error_max` 0.25.
- **Tests:**
  - gate goldens at boundaries;
  - readiness never adds a screen line;
  - live.go stays LIVE_LOCKED with gates 1..19 missing even when readiness passes;
  - the ladder only proposes and never writes risk.limits;
  - twin ids never collide;
  - min days from the exchange clock, not the host clock.
- **Mutations:** M13-04 (paper PnL in the account feed), M13-05 (GO LIVE unlocked with the paper gate unmet), M13-06 (HYPOTHETICAL counted as paper), M13-08 (min days from the host clock), M13-10 (e-process on unclipped R), the ladder writing the limit.
- **Acceptance:** BT21 GREEN.
- **Must NOT:** add M§77 lines; write `risk.limits.*`; show USD or equity percentages for paper.

### BT22 Phase 13 campaigns and exit keys (size M; arm64; container; after BT17-BT21)

- **Files:**
  - `tests/security/test_paper_zero_writes.py` (replaces the void AR-P-13 Deferred row: zero non-GET over a paper, shadow and calibration session; `/fapi/v1/order/test` refused by name);
  - `tests/integration/paper/test_separation.py`;
  - the pump catch-rate report completeness (row 143 fields, and the 5 ms counterfactual labelled ESTIMATE);
  - `docs/evidence/phase-13/report.md`.
- **Phase 13 exit keys:**
  - `paper_non_get_requests` = 0;
  - `shadow_order_creating_requests` = 0;
  - `paper_to_account_paths` = 0;
  - `twin_collisions` = 0;
  - gap_replay goldens green;
  - calibration labels present on every paper row;
  - readiness computed;
  - the void soak absent.
- **Tests:** a 24-hour virtual-clock paper session with faults (rate 0.002) and restarts; the transport spy; the portal read views show R, bps and counts only.
- **Mutations:** the full M13 list.
- **Acceptance:** BT22 GREEN; arm64 and container. Then the user's acceptance check: he opens the Lab and Validation pages and sees the hypothetical labels.
- **Must NOT:** send anything but GET; show paper as his balance.

---------------------------------------------------------------------------------------------------

## 7. HARDENING ROUND (after BT22; independent adversaries who did not write the code)

Each adversary gets read access to the tree and the plan. It writes attack tests and mutants under `.cache/p12-harden/<id>/`, files findings, and its tests land with the fixes in one fix round. The gate label is `BH<n>`.

| Id | Adversary | Attacks |
|---|---|---|
| BH1 | leakage | every peek: forming bar, 5m lag, funding before its time, universe by today's volume, a cost row from the future, a regime relabel, an embargo hole, a WF selection that touches test data, a planted LLM-history replay |
| BH2 | determinism | a native arm64 run on the router of the golden seals (the QEMU leg proves nothing about numpy, and none must be in gates); worker counts 1/4/7; PYTHONHASHSEED; both locale legs; a hostile Decimal context; recompression; shard order |
| BH3 | data integrity and survivorship | republished files, stray and truncated zips, checksum mismatch, non-ASCII symbols, dead tails, SETTLED epochs, a missing COIN-M funding month, a recorder silence |
| BH4 | fill realism | optimistic fills: touch, decision price, maker at T0, router latency on exchange stops, liquidation as LP plus fee, the funding boundary, q against nq, a proxy reaching PAPER, the warm path while FRESH is built |
| BH5 | statistics | N understated, trials outside the ledger, a CASH column missing, unclipped e-process, an iid bootstrap, pooled cost versions, PBO read alone |
| BH6 | paper separation and safety | non-GET requests, paper reaching account.*, GO LIVE unlocked early, ladder self-application, twin collision, a restart without gap_replay, assumed authority on PAPER |
| BH7 | resources | RLIMIT_AS, disk caps and sub-caps, the loop-lag pause, the import window and throttle, the recorder weight governor, a lab job during RECOVERING |

- Every M12 and M13 mutant is re-run: zero survivors.
- Findings are fixed in BH-fix with the gate GREEN.
- A short hardening report is added to the phase report.

---------------------------------------------------------------------------------------------------

## 8. RUNTIME AND RESOURCE COST ON THE ROUTER

All router numbers are ESTIMATES until the P3 benchmark kit runs on the CCR2116.
- Laptop measurements (architect `bench.py`, i9-12900H, one core):
  - Decimal parse 0.60 M bars/s;
  - merge plus a Decimal rule 1.41 M events/s;
  - Decimal 5-level fill walk 284 k/s;
  - canonical JSON plus sha256 75.6 MB/s.
- Router: Cortex-A72, estimated 4-8x slower per core.

**CPU** (logical plan LP 14: core 2, portal 1, lab 3, trader-brain 6):

| Job | Estimate |
|---|---|
| normalise Stage 1 (about 62,000 trade, mark and index symbol-months) | about 2.6 laptop core-hours; on the router 10-20 core-hours, so 3.5-7 h on 3 workers (one or two nights) |
| SL-C1 full history, Mode R, 40 cells in one pass | 30-60 min on 1 laptop worker; 1-3 h on 3 router workers |
| full-universe 1m study of 81 candidates | about 80 laptop core-hours: the router screens on 15m/1h, with 1m for finalists only (LP LE12) |
| LE10 S0 screen (90 days, 2 versions) | 1-3 min laptop; 10-20 min router |
| CSCV S=12, N=81, T=365 / stationary bootstrap 5,000 x 2,000 | 0.28 s / 4.05 s laptop pure Python |
| fill core per primitive | 0.1-2 us laptop: not the bottleneck |
| recorder | small: about 1% of one core (ESTIMATE) |
| shadow engine | capped by K, max_studies and the loop-lag pause (LE9) |

Lab work runs at nice 19 and SCHED_IDLE if the RouterOS container honours them (UNVERIFIED; the benchmark kit checks). It pauses when core's loop-lag p99 > 50 ms.

**Memory:**
- 3 lab workers at RLIMIT_AS 1 GiB each, inside trader-vps memory-high 5 GiB;
- the SIMULATION process at <= 1 GiB;
- the recorder under 100 MB (ESTIMATE);
- PaperBroker reuses the hub's local books (at most 50 paper symbols).
- Decimal bar objects are never built in bulk (about 1,200 B per Candle object).

**Disk** (nvme1; lab cap 200 GiB, the user's Q11):

| Item | Size |
|---|---|
| Stage 1 kept (normalised chunks) | about 30-35 GB |
| Stage 2 aggTrades (sub-cap 70 GiB) | about 66 GB |
| Stage 2 metrics and bookDepth | about 17 GB |
| tape raw, 90 days | about 7 GB |
| tape normalised, per year | about 5-10 GB (ESTIMATE) |
| recorder extras: bookTicker statistics, depth bands, mark@1s for at most 100 symbols (raw 90 days) | about 6 GB |
| bundles (cap) | 20 GiB |
| decoded caches (cap) | 20 GiB |
| download scratch | 5 GiB |
| **Total** | **about 175-185 GiB at the end of Stage 2** |

- The NVMe has 869 GB free (LIVE 2026-10-15).

**Network and Binance request weight** (the IP limit is 2,400 per minute on fapi and dapi together):

| Source | Cost |
|---|---|
| archive downloads (data.binance.vision, CloudFront) | zero API weight. Stage 1 about 63 GB, about 200,000 GETs: about 3.5 h at the 40 Mbit/s cap (line speed UNVERIFIED, Q20). Stage 2 about 83 GB over several nights. Nightly sync about 0.15 GB a day |
| recorder 5m statistics | weight 0, about 2,500 requests per hour (limit 1,000 per 5 min per IP) |
| depth rotation | about 27 requests and 55 weight per minute |
| daily exchangeInfo | 2 requests |
| latency probe | 1 weight per 300 s |
| night REST backfill | <= 300 weight per minute, Stage 0 only |
| streams (liquidations, bookTicker, mark, aggTrade and depth for paper symbols) | zero weight |
| **Steady total** | **about 60 weight per minute, about 2.5% of the IP limit** |

**Linux gate:**
- about +200-300 s per leg after all BT tasks (ESTIMATE);
- heavy replays in the thorough exit (+10-20 min, once);
- arm64 spot additions about +60-120 s.

**What a home router cannot do** (said plainly):
- catch moves shorter than about 0.5 s;
- model queue priority or make markets;
- replay sub-second pumps before our own recording (no historical L2; aggTrades only for selected windows);
- hold tick data for the whole universe;
- calibrate maker fills or our own impact before CONTROLLED LIVE;
- run full-universe 1m CPCV re-tunes every week on 3 A72 cores.

---------------------------------------------------------------------------------------------------

## 9. OPEN QUESTIONS FOR THE USER (recommended default taken unless he says otherwise)

| # | Question | Recommended default |
|---|---|---|
| Q1 | The router's liquidation recorder uses the legacy USD-M URL that Binance decommissioned on 2026-04-23. Change line 40 of `/data/recorder/tape_recorder.py` to `wss://fstream.binance.com/market/ws/!forceOrder@arr`, keep the COIN-M line, add TradFi and COIN-M statistics and a first-seen time per row, and restart it with `start-recorder.sh`? The main loop can do this over SSH with your yes; first it checks `ls -la /data/tape/liquidations/*` | Yes, today: lost liquidation data cannot be recovered |
| Q2 | Approve downloads per stage, with a manifest file listing every file's name, source URL and size plus totals, instead of more than 100,000 separate prompts? Stage 1 is about 63 GB, about 99,000 files plus checksums, from data.binance.vision, on the router at night, capped at 40 Mbit/s | Yes, one approval per stage |
| Q3 | Keep the normalised (compressed) liquidation and 5m statistics history forever, and prune only the raw tape files after 90 days as you decided? | Yes |
| Q4 | Stage 2 sizes: aggTrades for the top 30 over 12 months (56 GB) plus crash days (10 GB); metrics for 12 months (2.5 GB); bookDepth for 30 symbols, 10 per liquidity tercile (about 14 GB)? | Yes, as listed |
| Q5 | Gate evidence counts only from a router run, or from a laptop Linux-runner run whose seal the router reproduced (every finalist plus 5% of trials)? | Yes |
| Q6 | In BACKTEST and SIMULATION only, estimate historical spread and depth (LIQUIDITY_PROXY, stressed at 2x error), because no book history exists before 2023? Never in PAPER or LIVE | Yes |
| Q7 | In BACKTEST and SIMULATION only, assume the brains armed a code rule (labelled ASSUMES_ARMING), because past AI decisions cannot be replayed honestly; the brains' own judgement is tested forward in shadow and paper? Your rule "nothing trades without the brains" stays unchanged in PAPER and LIVE | Yes |
| Q8 | Every order currently opens a new connection (about 0.2 s extra). Measure it on the router now, and let the Phase 5 owner decide single-use pre-opened connections? Backtests use the path as built | Yes |
| Q9 | Model a liquidation as the loss of the whole isolated margin (Binance's bankruptcy-price rule), not "close at the liquidation price plus fee"? | Yes, it only tightens |
| Q10 | Every promotion gate uses the STRESS costs (2x spread and slippage, slow latency, worse-of fills), with the best estimate only for display? | Yes |
| Q11 | Record from now: per-15-minute spreads for all pairs, a REST depth snapshot of every pair every 30 minutes (about 55 weight per minute, about 2% of the limit), and 1-second mark prices for held and shortlisted pairs? | Yes |
| Q12 | Add program-level protection against lucky winners: global DSR >= 0.50 across all trials, and e-LOND across candidates entering paper (thresholds 40, 120, 240, ...)? | Yes (tightens only) |
| Q13 | Tie the Monte Carlo drawdown gate to your own 10% drawdown limit, instead of the looser 0.30 template value? | Yes |
| Q14 | Before GO LIVE can open: at least 30 days of system paper validation, reconciliation clean for 7 days, and the fill-realism criteria, on a separate readiness page (never extra lines on the confirmation screen)? | Yes, 30 days; in practice the phase lock lasts longer |
| Q15 | Real-money ladder after GO LIVE: 10%, then 25%, 50% and 100% of capital. Each step needs >= 45 days and >= 100 live trades with clean evidence; the program proposes it and you apply it with one tap. Reduction is immediate | Yes |
| Q16 | USDC and COIN-M wallets are unfunded: give BACKTEST and SIMULATION labelled virtual wallets for those families, while PAPER keeps rejecting them like live until you fund them? | Yes |
| Q17 | Add crash days 2021-12-04, 2022-05-09..12 (LUNA), 2022-06-13, 2022-11-08..10 (FTX) and 2024-08-05 to the mandatory three, plus the top 10 days chosen from the data? | Yes, after a coverage check |
| Q18 | SL-C3: FOMC now, CPI and payrolls after the planned probe; token unlocks and upgrades stay unavailable without a keyed feed. SL-C4: forward-only until an official Binance announcement history with publication times is found? | Yes |
| Q19 | Treat SL-C1's 2026-06-17..2026-10-15 window as already used, judge SL-C1 on older history plus forward shadow, and record its 240 research trials in the ledger? | Yes |
| Q20 | Fact needed: the download speed of your internet line, and whether it has a data cap (Stage 1 and 2 total about 146 GB)? | Assume no cap; cap the lab at 40 Mbit/s at night |

Decided by the planner (no question):
- lab uid and per-job start through the supervisor (an image change, deployed under LX D3 with his per-deploy yes);
- chunk files instead of market.db;
- zips deleted after verification;
- 900 s availability for 5m statistics until measured;
- class-based WF windows;
- R, bps and counts only for paper display.

---------------------------------------------------------------------------------------------------

## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH

| Item | Settled by |
|---|---|
| The router's `liquidations/um/` is empty and `cm/` holds merged USD-M events | Q1: `ls -la /data/tape/liquidations/*` from the main loop before the fix |
| The dstream legacy `/ws` path may be decommissioned too | BT4 uses the routed paths; Q1 adds the routed fstream path now |
| "largest" (change log per TR T011) against "latest" (stream page) liquidation per symbol per second | treated as SAMPLE either way; the BT3 silence detector and counts |
| Router per-core speed; nice and SCHED_IDLE honoured in the RouterOS container; memory | the P3 benchmark kit (LE9 precondition), before BT20 and before production lab jobs |
| TLS handshake cost on the fresh write path (about 105 ms assumed) | the BT17 probe; H-4 |
| Publication lag of the 5m statistics (single-sample and 11-minute observations) | BT4 first_seen_ns, then p99 + 60 s |
| bookDepth and metrics columns; metrics create_time semantics | the BT5 header check on the first approved file |
| Whether archive aggTrades carry nq | the BT5 header check; until then the archive uses q, labelled |
| `.CHECKSUM` = sha256sum format (inferred from 89/96 bytes) | the first BT5 verification |
| COIN-M liquidation formula | P5 positionRisk comparison (P4 PLAN:690-694) |
| His real fee tier | the P5 signed commissionRate read |
| Exchange-internal algo trigger latency (50/3000 ms) | CONTROLLED LIVE stop fills against their timestamps |
| Impact Y = 1.0 and own-depth tau 10 s for our pairs | BT19 calibration; CONTROLLED LIVE fills |
| Historical brackets, filters and fee schedules (not published) | labelled FILTERS_CURRENT; our daily snapshots from BT4 |
| Move sizes of the proposed extra crash days | the BT13 crash selector on the archive |
| SL-C3 event count; SL-C4 announcement source | TR Q14 probe; a documentation search at BT16 |
| Line speed and data cap | Q20 |
| Delisted symbols with no archive folder | unknowable from Binance; reported as residual SURVIVORSHIP_RISK |
| numpy SIMD differences under QEMU against the A72 | irrelevant to gates (no numpy); BH2 native router run of the seals |
| Decimal per-update cost of the LE1 kernel at gate scale | LE1 measurement |
| CCR2116 cpu-list numbering (2-15) against the logical plan | LX deploy check |
| Router line throughput while the import runs beside live streams | BT5 throttle plus the hub data-quality pause; measured on the first Stage 1 night |
| The 0.15 s see-latency is one-way, bounded by the 75 ms clock-offset uncertainty | BT17 stream-lag measurement with the offset estimator |
| COIN-M 5m statistics endpoints (paths, parameters, history depth) | BT4 reads the official COIN-M docs before coding and records the page |
| Whether the Phases 10-11 design puts the trigger engine, features and regime in L0 (H-3) | the Phases 10-11 PLAN.md when written; BT12 stops if it does not |

========================================================================
AMENDMENT 1 2026-10-15 (the user): LIVE FROM THE FIRST DAY, LEARNING ON LIVE TRADES
========================================================================
Source: docs/spec/readme-answers.md row "Live from the first day, learning as we go". His words: "No, we want to launch from the first day and learn". Q14 is OVERRIDDEN.
- There is NO minimum paper period before GO LIVE: `promo.golive.min_paper_days` and `.recon_clean_days` are removed, and so are the fill-count readiness floors of section 4.4 as GO LIVE preconditions (RULES-PRECEDENCE.md:21: soak durations are not product rules). GO LIVE becomes available as soon as the build is complete (every phase through 19 passes its tests, M§84) and the M§77 confirmation screen is done; at that moment the reconciliation must be clean NOW (an instantaneous check, not a period).
- Kept: the M§77 staged allocation (Q15 ladder; he chooses the first amount; each next step is proposed with its evidence and applied by him), every hard limit, "nothing trades without the brains", and the BACKTEST gates of Phase 12, which cost no calendar time. A strategy that passes them may trade live from the first day at PROBATION size (m_state 0.5); one that fails stays in shadow.
- Paper and shadow still run IN PARALLEL with live for every lineage, as learning and comparison data, never as a gate in front of GO LIVE. Fill-model calibration (section 4.4) now learns from the first real fills; until it has enough, reports keep the label UNCALIBRATED and the promotion gates use the STRESS costs (Q10).
- BT tasks that build the readiness record keep it as an informational page (what has been measured so far), not as a lock.
- KNOWLEDGE CANON (same day): the Strategy Lab queue is the "Strategy Lab testing order" of .cache/knowledge/CANON.md: first the baselines (T162 Donchian, momentum, price against its average, moving-average cross: everything later must beat them and matched random entries with identical exits), then one trend definition, then the top tier (head-and-shoulders, double tops and bottoms, rectangles, triangles, flags; Wyckoff spring, back-up and change of character; engulfing, star, harami, hammer, shooting star), then the rest; open-interest and funding rules after 6-12 months of our own recorded data. 111 candidates: 100 with weak evidence, 11 moderate, none strong, so most are expected to fail after costs. E8 taken: one fixed final holdout from 2025-10-01 to the end of the data for every family, walk-forward 12 months train and 3 months test. Ledger numbers T162-T167 as assigned in TRIAGE.md.
- (same day) Q15 LADDER IS AUTOMATIC: no separate consent and no tap per step; it is part of the single GO LIVE (P5 AMENDMENT 3). Steps up: code criteria plus no objection from the brains' discussion; steps down immediate; after a DRAWDOWN resume the ladder restarts at 10% (P4 AMENDMENT 4).
- (2026-10-16) CROSS-VENUE CONFIRMATION (readme row "Bybit and OKX history for cross-venue confirmation"): every Strategy Lab candidate that passes on Binance is re-run, with the same rules and each venue's own costs, on the Bybit and OKX history of the same coins. The verdict feeds the promotion gate automatically: passes on Binance AND on at least one other venue = CONFIRMED (normal path: live probation at half size); passes on Binance only = BINANCE_ONLY (allowed only with a stricter bar: twice the minimum trade count, a deflated-Sharpe threshold one step higher, and a quarter size at probation, unless a documented Binance-specific mechanism explains it, such as a Binance-only listing or funding schedule); fails on Binance = not traded now, but if it passes on Bybit or OKX it is kept as OTHER_VENUE_CANDIDATE for the later multi-venue phase (readme row "Trading on Bybit and OKX too"). The venues' history never feeds a trade decision directly.
- (2026-10-16) STRATEGY CAPACITY (the user raised slippage at 100,000-1,000,000 USD sizes): every Strategy Lab candidate that passes gets a CAPACITY estimate: its net edge re-run at increasing position sizes with the depth- and volume-based slippage model (and, once live, the measured market impact from our own fills), giving the capital at which the edge falls below costs; the promotion record stores it, the champion/challenger allocation never gives a strategy more than its capacity, and the portal's lab page shows it. Capacity is re-measured as the account grows.
- (2026-10-16) NEW LAB CANDIDATES from the multi-venue data (the user asked how to build something of our own rather than copy): SL-C7 cross-exchange lead-lag (does a move, a funding change or a liquidation burst on one of Binance, Bybit and OKX lead the same coin on the others by seconds; tested on our own recorded streams, not the archives, because second-level timing is needed); SL-C8 cross-exchange funding divergence (the futures-only two-leg carry, MV15/MV23); SL-C9 many-small-edges portfolio: the champion/challenger allocator treats every passing strategy as one small, capacity-limited, low-correlation sleeve (the Renaissance lesson: many weak independent edges, strict costs, capacity limits), never one big bet. All under the same gates (net of costs, walk-forward, deflated Sharpe, cross-venue confirmation, paper then probation).

- **P12 AMENDMENT 2 (2026-10-16).** The shadow engine (BT-20 = LE9) also serves the SI shadow twins (SI21). BACKTEST and SIMULATION use the pinned CeilingView fixture and PaperGuardFacts.

========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Web check of this plan's UNVERIFIED items: official sources only, accessed 2026-10-23; no login, key, account, router or
download action. One file per fact (question, answer, quote, URL, date): C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/p10-p12/ (INDEX.md).
The original lines above are NOT rewritten; corrections are stated here. Verdicts: VERIFIED, CONTRADICTED, STILL UNVERIFIED,
NOT WEB-VERIFIABLE (needs <what>). Line numbers are this file's.
- F01 NOT WEB-VERIFIABLE (needs the router benchmark; already measured in P10 AMENDMENT 1, which settles it). Settles PLAN:1499 (per-core speed part) (Router CPU factor against the laptop (planning 6-10x)): no web source can give the ratio; hardware confirmed (AL73400, 16 x 2 GHz ARM64, 16 GB); settled by AMENDMENT 1's router benchmark (5.0-6.3x decode, 9-15x WS receive). URL: https://mikrotik.com/product/ccr2116_12g_4splus
- F04 NOT WEB-VERIFIABLE (needs the brain plan's B12 measurement and the P3 benchmark kit on the router). Settles PLAN:1499 (memory part) (Core memory baseline (B12) and router memory for lab work): needs the B12 measurement on the router. URL: none (not web-verifiable)
- F05 NOT WEB-VERIFIABLE (needs the M0 / BT17 handshake probe and idle-survival test from the router). Settles PLAN:164, 429, 1500 (TCP+TLS handshake time to fapi (TLS about 105 ms) and idle survival of a pre-opened connection): TLS 1.3 = one extra RTT after TCP (RFC 8446 s.2) supports the 105 ms assumption; actual version, time and idle survival need the M0/BT17 probe. URL: https://www.rfc-editor.org/rfc/rfc8446.html
- F08 NOT WEB-VERIFIABLE (needs `ls -la /data/tape/liquidations/*` on the router, a labelled user command, P0-2 / Q1). Settles PLAN:88, 1496 (Deployed recorder = repo copy; router liquidations/um empty and cm holding merged events): needs the router `ls` (P0-2 / Q1); the documents make the hypothesis consistent (legacy fstream /ws silent for /market streams; dstream carries merged UM+CM). URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice
- F09 STILL UNVERIFIED. Settles PLAN:80, 1498 (forceOrder snapshot: "latest" (stream page) against "largest" (change log 2026-04-10)): the official conflict is real and unresolved (stream pages 'latest', change log 2026-04-10 'largest'); treat as SAMPLE; settled on the tape. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
- F11 CONTRADICTED. Settles PLAN:1497, 846, 849 (The dstream legacy /ws path may be decommissioned too): dstream /ws is still the documented COIN-M path (no routed path, no decommission notice) and carries the same merged UM+CM arrays as fstream /market. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
- F13 NOT WEB-VERIFIABLE (needs BT4 first_seen_ns / OP5 poll timestamps). Settles PLAN:1501, 206 (Publication lag of openInterestHist and the other 5m statistics): no published lag (needs BT4 first_seen_ns); doc: no-trade periods are omitted and never backfilled; history 1 month (COIN-M 30 days). URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics
- F14 VERIFIED. Settles PLAN:850, 1519 (COIN-M 5m statistics endpoints (paths, parameters, history depth) and COIN-M open-interest history): openInterestHist (pair, period; contractType optional), takerBuySellVol (pair, contractType, period), basis (pair, contractType, period) on dapi; latest 30 days; weight 1. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
- F24 NOT WEB-VERIFIABLE (needs `/container print detail` and a test value on the router at the OP8 / LX deploy). Settles PLAN:1516 (CCR2116 RouterOS cpu-list format and numbering (2-15) for pinning): cpu-list exists (pins the whole container) but its format/numbering is undocumented; needs the router at deploy. URL: https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container
- F26 NOT WEB-VERIFIABLE (needs the user's answer, Q6 / Q20). Settles PLAN:1433, 1512 (Home line: metered or not, line speed and data cap): needs the user's answer (Q6 / Q20). URL: none (not web-verifiable)
- F27 NOT WEB-VERIFIABLE (needs the P3 benchmark kit on the router). Settles PLAN:1403, 1499 (nice/SCHED_IDLE part) (nice 19 and SCHED_IDLE honoured inside the RouterOS container): MikroTik docs silent; needs the benchmark kit on the router. URL: https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container
- F28 NOT WEB-VERIFIABLE (needs CONTROLLED LIVE stop fills against their timestamps). Settles PLAN:429, 1507 (Exchange-internal algo trigger latency (50 / 3000 ms)): no published figure; needs CONTROLLED LIVE stop fills. URL: https://developers.binance.com/docs/derivatives/change-log
- F29 STILL UNVERIFIED. Settles PLAN:618, 1502, 208, 593 (bookDepth and metrics archive columns; metrics create_time semantics): no official column list (README covers klines/trades/aggTrades only); BT5 header check on the first approved file. URL: https://github.com/binance/binance-public-data
- F30 VERIFIED. Settles PLAN:1503, 456, 1050, 1369 (Do archive aggTrades carry nq?): README: futures aggTrades columns have no nq; archive uses q (labelled) permanently. URL: https://github.com/binance/binance-public-data
- F31 VERIFIED. Settles PLAN:1504, 617 (.CHECKSUM is in sha256sum format): README: verify with `sha256sum -c`. URL: https://github.com/binance/binance-public-data
- F32 STILL UNVERIFIED. Settles PLAN:1505 (COIN-M liquidation formula): official formula is an image; variables and isolated substitution match P4; P5 positionRisk comparison. URL: https://www.binance.com/en/support/faq/how-to-calculate-liquidation-price-of-coin-m-futures-contracts-ceccfcfb4e3a45e3b48b0b1bb1a8ae46
- F33 NOT WEB-VERIFIABLE (needs the P5 signed commissionRate read with his key). Settles PLAN:1506 (His real fee tier): needs the P5 signed commissionRate read. URL: none (not web-verifiable)
- F34 NOT WEB-VERIFIABLE (needs BT19 calibration and CONTROLLED LIVE fills). Settles PLAN:1508 (Impact Y = 1.0 and own-depth tau 10 s for our pairs): needs BT19 and live fills. URL: none (not web-verifiable)
- F35 VERIFIED. Settles PLAN:1509, 854, 484 (Historical brackets, filters and fee schedules are not published): no historical source; leverageBracket is signed USER_DATA, so keyless BT4 snapshots hold no brackets. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Notional-and-Leverage-Brackets
- F36 NOT WEB-VERIFIABLE (needs the BT13 crash selector on the archive). Settles PLAN:1510, 1477 (Move sizes of the proposed extra crash days): needs the BT13 selector on the archive. URL: none (not web-verifiable)
- F37 VERIFIED (FOMC part; CPI and payrolls still need the TR Q14 probe). Settles PLAN:1511, 1196 (SL-C3 event count (FOMC part)): 8 regular FOMC meetings a year plus unscheduled; calendar has no release times; CPI/payroll still TR Q14. URL: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
- F38 VERIFIED. Settles PLAN:1511, 1197, 1478 (SL-C4 official announcement source with timestamps): official CMS announcement WebSocket exists (publishDate ms) but needs an API key + signature and has no history; SL-C4 stays FORWARD_ONLY. URL: https://developers.binance.com/docs/cms/general-info
- F39 NOT WEB-VERIFIABLE (residual SURVIVORSHIP_RISK, as the plan says). Settles PLAN:1513 (Delisted symbols with no archive folder): residual SURVIVORSHIP_RISK. URL: none (not web-verifiable)
- F40 NOT WEB-VERIFIABLE (needs the BH2 native router run). Settles PLAN:1514 (numpy SIMD differences under QEMU against the A72): needs the BH2 native run. URL: none (not web-verifiable)
- F41 NOT WEB-VERIFIABLE (needs the LE1 measurement). Settles PLAN:1515 (Decimal per-update cost of the LE1 kernel at gate scale): needs the LE1 measurement. URL: none (not web-verifiable)
- F42 NOT WEB-VERIFIABLE (needs the first Stage 1 night). Settles PLAN:1517 (Router line throughput while the import runs beside live streams): needs the first Stage 1 night. URL: none (not web-verifiable)
- F43 NOT WEB-VERIFIABLE (needs the BT17 stream-lag measurement). Settles PLAN:1518 (The 0.15 s see-latency is one-way, bounded by the 75 ms clock-offset uncertainty): needs BT17. URL: none (not web-verifiable)
- F44 VERIFIED (REPO evidence, not web). Settles PLAN:1520, 136, 578, 738 (H-3: the Phases 10-11 design puts the trigger engine, features and regime in L0): REPO: P10 4.2/4.4 put plan_vocab, plan_eval (with intent_of_plan), rule_specs, scan_features, regime_v1, surge in L0; available_ns and prefix-invariance not named. URL: REPO
CONTRADICTED (corrected fact; task text that must change):
- F11 PLAN:1497, 846, 849 (The dstream legacy /ws path may be decommissioned too). Corrected fact: as documented on 2026-10-23, dstream /ws (and /stream) is NOT decommissioned: Binance's decommission notice covers fstream only, the COIN-M pages still give wss://dstream.binance.com/ws/... with no routed /public or /market path, and dstream's all-market arrays carry the same merged UM+CM content as fstream /market. Task text that must change: PLAN:1497 (this row and 'BT4 uses the routed paths'); BT4 PLAN:846 'plus the dapi liquidation stream on its routed path' (dstream has no routed path; its documented path is /ws or /stream); PLAN:849 'All-market liquidations from both hosts, deduped' (both hosts carry the same merged array, so one fstream /market subscription suffices, as in P10 PLAN:660 and P10 PLAN:431; a dstream /ws copy is only an optional redundant feed). The router tape (F08) stays the live confirmation. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
- I1 PLAN:850, 1434 (COIN-M /futures/data endpoints cost IP weight 1, not 0). Corrected fact: the COIN-M /futures/data endpoints on dapi (openInterestHist, takerBuySellVol, basis) cost IP weight 1 per request; only the USD-M ones are weight 0, and the '1000 requests/5min' note is documented for USD-M openInterestHist only. Task text that must change: PLAN:850 'Weight-0 endpoints' holds for USD-M only (COIN-M: weight 1, latest 30 days, pair + contractType parameters, takerBuySellVol instead of takerlongshortRatio); PLAN:1434 'weight 0' likewise for the COIN-M share. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Independent review of the lane D section above (review-findings.json, group p10-p12), re-checked on official sources,
accessed 2026-10-23; no login, key, account, router or download action. Each finding is REAL (corrected here) or
REJECTED (with the reason). No earlier line is rewritten; where this list differs from the lane D section, this list
wins. Corrected evidence files: C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/p10-p12/ (INDEX.md; originals in
pre-review/); the worktree copy named in the lane D section still holds the pre-review files. Line numbers are this file's.
REAL corrections:
- F30 (finding MEDIUM). Corrected verdict: STILL UNVERIFIED (was VERIFIED). The README's futures AggTrades section
  says the files carry the same data as /fapi/v1/aggTrades or /dapi/v1/aggTrades, and the USD-M endpoint now
  documents nq ('Normal quantity without the trades involving RPI orders'); the README never mentions nq and its
  Updates list ends 2022-08-08, so its column list cannot prove the archive has no nq. Changes: the F30 line above
  ('archive uses q (labelled) permanently') is withdrawn. PLAN:1503 'the BT5 header check; until then the archive uses
  q, labelled' stands as written, and the BT5 header check on the first approved file decides. PLAN:456, 1050 and
  1369 are unchanged. URL: https://github.com/binance/binance-public-data and https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List
- I1 (finding MEDIUM, part b; part a concerns the P10 plan only). Verdict for this plan stays CONTRADICTED: PLAN:850
  'Weight-0 endpoints' and PLAN:1434 'weight 0' hold for USD-M only; COIN-M costs IP weight 1 per request. The task
  text changes listed in the lane D section above stand. Corrected-fact wording: drop 'only'; the note 'IP rate limit
  1000 requests/5min' appears on USD-M openInterestHist, globalLongShortAccountRatio and (legacy page)
  takerlongshortRatio, not on basis. URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics and https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Long-Short-Ratio
- F14 (finding LOW; evidence file only). Verdict stays VERIFIED (PLAN:850, 1519). The change log entry of 2026-08-14
  fixed symbol to pair on topLongShortAccountRatio only and corrected openInterestHist contractType from
  documented-as-required to optional; takerBuySellVol and basis are not in it. No plan text changes. URL: https://developers.binance.com/docs/derivatives/change-log
- F44 (finding LOW; evidence wording). Verdict stays VERIFIED (REPO) for PLAN:1520, 136, 578, 738, and the BT12 impact
  (check available_ns and prefix invariance in code) is unchanged. Corrected repository note: the P10 L0 modules exist
  only as untracked work in progress in the worktree project-status-remaining-dd262f; rule_specs.py is not written and
  intent_of_plan is not implemented yet (plan_eval.py defers it to OP6). URL: REPO
- F09 (finding LOW; note). Verdict stays STILL UNVERIFIED (PLAN:80, 1498). The citation is 'change log entry
  2026-04-10' with no effective date: the entry's 'Effective Date: 2026-04-14' line sits above its COIN-M
  positionSide/dual bullet and the page does not tie it to the USD-M liquidation bullet. No plan text changes.
  URL: https://developers.binance.com/docs/derivatives/change-log
- Wording (finding LOW). In the lane D section above, 'Settles PLAN:...' must be read as 'Concerns PLAN:...' for every
  entry whose verdict is NOT WEB-VERIFIABLE or STILL UNVERIFIED (now including F30): those lines are not resolved
  by the web check. F38's label is 'VERIFIED (exists; keyed, forward-only, no history): SL-C4 stays FORWARD_ONLY': the
  official CMS announcement WebSocket exists with publishDate, but needs an API key and a signature and documents no
  history, so it does not meet the SL-C4 exit condition of PLAN:1197 for back-testing; SL-C4 stays FORWARD_ONLY and PLAN:1197, 1478 and 1511 are unchanged. URL: https://developers.binance.com/docs/cms/general-info
REJECTED findings: none (all 8 findings of the review were confirmed on the official sources above).
Verdict counts after this correction (both plans, INDEX.md): CONTRADICTED 2, NOT WEB-VERIFIABLE 26, STILL UNVERIFIED 8,
UPDATE 1, VERIFIED 10. F18, F15 and I2 concern only the P10 plan; see the same subsection there.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### P12/P13 owning deliveries: research data, validation and reports

- BT2/BT5-6/BT8/BT11-13: evaluate DuckDB over immutable exported archive/trial data. Preserve canonical formats, integrity hashes and original journals. Enforce memory/thread/scratch/time/disk quotas and offline operation; disable unneeded network/extensions/auto-install. No second financial writer, unrestricted live Store query or wholesale archive conversion.
- BT3-6/BT11 and BT17: consume qualified Cryptofeed recording/replay bridge and CCXT public backfill only where measured gaps exist. Prove units/product identity, gaps, receipt/event times and bounded channel ownership. New recording format does not replace accepted canonical tape without a separate migration proof.
- BT7/BT11-13: TA-Lib selected-indicator oracle and warm-up/prefix/NaN checks. Freqtrade is an external comparison/reference for lookahead and recursive-initialization tests plus fee/fill/paper assumptions; its commands require its strategy format, not automatic compatibility with ours. No copied GPL code before license disposition.
- BT13/BT15, then BT21-22: QuantStats report adapter from reconciled net equity/returns, with explicit sampling, crypto calendar/annualization, risk-free convention, funding/fees, deposits/withdrawals, missing data and benchmark alignment. Cross-check known numerical cases; displays do not replace BT7/LE1 acceptance metrics. No automatic Yahoo/network downloads in trader_lab.
- BT17-22: research-library results and external dry-run comparisons do not satisfy our FM2/PAPER/latency/recovery or phase exit gates. Preserve the existing same-decision-code and no-network lab rules.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

BT9-13 and BT17-22 use Hummingbot's strategy/executor/paper behavior as an external comparison/reference for fill timing, maker/taker fees, partial fills, slippage, stale/gapped feeds, cancel latency, inventory exposure and restart. External paper performance is not evidence of our own acceptance and does not replace same-decision-code/FM2 or the original ledger.

For market-making candidates, require measured router RTT, adverse-selection/inventory and queue/fill uncertainty, maker rebates/fees, minimum quantities and API budgets; do not claim queue position from unavailable L3 data. Capture assumptions explicitly and forward qualified cases to LE12. Use immutable research exports and no-network lab boundaries. No full Hummingbot bot or second live engine is deployed.

## AMENDMENT JESSE-20261108 - selective research/validation reference

Authority: docs/spec/readme-answers.md "2026-11-08 - Selective Jesse research integration" and RULES-PRECEDENCE. Supplement the existing external-component and Hummingbot allocations: thirteen distinct candidates, not thirteen runtime frameworks. Existing phase owners keep source leases;5/6 priority and scope remain. Pin upstream commit/file licenses/dependency graph before reuse, compare against our current implementation, document ADOPTED/REFERENCE_ONLY/NOT_SELECTED with measured rationale, qualify LinuxARM64/Python3.14/resources and normal affected gates/review/merge/deploy. No full framework/second executor/ledger/risk engine or blanket dependency installation, paid/premium action, account import, LIVE or router change is authorized. Original FM2/PAPER/learning/risk/SafeBox/brain boundaries remain.

BT7/BT11-13 compare selected Jesse research functions/source/tests with our original validation kernel: multi-symbol/timeframe candle availability, warm-up, incomplete bars, gaps, time boundaries and no lookahead. Its Rule Significance Testing addresses next-bar direction after drift adjustment against random-entry/bootstrap baseline; this is NOT net profitability, causal proof or multiple-testing correction. Specify null, overlap/dependence, sample size and any block/resampling assumptions; known synthetic positive/negative cases and no-future-data invariance are required.

Monte Carlo trade-order/candle perturbation is a research robustness supplement, not a replacement for our FM2/fees/funding/liquidation/slippage/recovery or DSR/PBO/CPCV. Preserve path-dependence, reproduce seeds/data/transforms and record limitations. BT19/BT21-22 may compare offline reports on our reconciled PAPER outcomes; no separate Jesse live/paper executor is installed or needed. Initial disposition is reference/research adapter only if a measured gap exists; no claim of all-source audit or that published marketing guarantees no bias.

## AMENDMENT AGENT-ENGINE-REFERENCES-20261108 - four selective candidates

Authority: matching readme-answers decision and RULES-PRECEDENCE; supplement external-components/Hummingbot/Jesse allocations to seventeen distinct candidates. These are approved scoped evaluation/qualified reuse tasks, NOT seventeen installed frameworks. Current phase owners and5/6 priority remain; no source lease transfer or completed-check replay. Freeze actual upstream commit, file license/NOTICE and dependency graph, compare measured gaps versus existing components, record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with evidence. Preserve one OMS/financial Store/risk/SafeBox authority and official provider/no-tools/UID boundaries. Qualify Python3.14/LinuxARM64/resources and affected normal gates/review/merge/deployment before actual adoption. No external registration/hosted connection/copy-trading/withdrawal/DEX/new venue/API subscription, paid call, credential import, LIVE or router change is authorized. Marketing, popularity, a successful comparison or an LLM risk opinion is not phase/risk acceptance.

BT7/BT11-13 evaluate TradingAgents/AI Hedge Fund point-in-time input and decision/outcome timing as independent reference cases, not profit proof. Freeze model/provider/prompt/data publication times, then measure lookahead, missing-data behavior, stochastic variability and report reproducibility; do not replay historical LLM results as if model training data could be proven point-in-time.

BT9-13 and BT17-22 evaluate NautilusTrader in an isolated differential benchmark only if useful: identical recorded data/order intents, documented event tie-breaks, exchange/product/Decimal/tick/lot identity, fees/funding, latency/partial fills/cancels, positions and recovery. Expected simulator differences must be explained against independent numerical cases; neither engine is automatically the oracle. Original same-code FM2/PAPER and journal acceptance remain authoritative. No live engine substitution, resource-unbounded workload or native Rust-core adoption is authorized; LGPL/dependency/native qualification must precede use.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT SIMPLIFY-P12-P13-20261126 - approved simplification

The item-by-item verdicts in .cache/p12-design/SIMPLIFY-PROPOSAL-20261126.md (sha256 fe4cc17b6c777684e32f05157d2641e8a56287800d03e2d48d4f5ecb73acd4a8) are part of this plan and win over the earlier text of each item they name: KEEP unchanged; ALREADY_DONE not rebuilt (only named remaining wiring); OBSOLETE text replaced by the cited later decision; SIMPLIFY and REMOVE as written there; DECIDED items carry the user's answer.

User 2026-11-26, readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 and LIVE-CAPITAL-LADDER-AUTO-20261126, applying docs/spec/simplification-baseline.md to this plan.

Standing changes for every task (as in AMENDMENT SIMPLIFY-P17-P20-20261126): no emulated arm64 or container leg (native router tests through the closed --target selector only); per task the pre-gate plus import-graph focused legs with a receipt, and ONE whole x86 gate plus ONE router A/B run in the owning phase's final train; each mutant runs once on x86 and is rerun only when its subject, killing test, affected set or refusal path changed (lesson 46); verifiers run the gate once. Every real protection stays, including the learning limits (closed layers, never-list, reduce fast and restore slow, anytime-valid gates, probation and rollback, freeze), no look-ahead, honest 2x costs and untouched holdouts.

Phase 13 builds no second paper engine: PaperBroker is Phase 5's PaperVenue/PaperMarket v2, changed in place; LE9 is built once as BT20; LE12 reuses BT7, BT8, BT11 and BT13. BT21 adds the OBSERVE and SHADOW per-version gates of FIRST-LIVE-EVIDENCE-20261113 beside PaperGate. Capital: the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps down at once and restarts at 10% after a drawdown; below 1,000 USD the full balance is traded (row 186). The AI policy may still set a smaller share (TIGHTEN), never a larger one. This supersedes the 'full share' reading of ONE-LIVE-RUNG-20261113 for the capital share; FIRST-LIVE-EVIDENCE-20261113's per-version gates are unchanged.

Readings applied (phase owner confirms at build): E8's fixed holdout and 12/3-month walk-forward apply to the knowledge-canon families, other lab rules keep the class windows (both look at a holdout once); the 200 GiB lab cap covers lab-derived files only, the raw archive falls under the NVMe free-space floor of MORE-MARKET-DATA-ALL-HISTORY; the recorded live aggTrade stream is pruned after the daily archive file verifies that day; only the router evidence path is built now (the laptop-reproduced lab path only if router capacity is measured insufficient).

| Item | Verdict | Change |
|---|---|---|
| BT-P13/BT17-AGGTRADE-D19 | SIMPLIFY | Drop the D19 file from BT17. BT17 uses OP4's AggTradeEvent and stream templates. It builds them only if OP4 has not delivered them when BT17 starts, and then reuses OP4's planned files rather than writing new ones. |
| BT-P13/BT17-FEEDS | SIMPLIFY | BT17 only registers each symbol that has a paper working order or position as a WatchControl pin, and removes the pin when the symbol closes. Keep the 50-symbol cap. The lifecycle test becomes a pin and unpin test on WatchControl. |
| BT-P13/BT17-PROBE | SIMPLIFY | First, on the router, check that the RestRttWindow samples include DNS, TCP and TLS set-up. If they do, reuse them as the write-path latency source, with no new module, no TransportSettings flag and no probe key. The router-to-safe-box hop of the write path is |
| BT-P13/BT17-STREAMLAG | SIMPLIFY | Do not rebuild it. BT17 only reads the existing LagMonitor values per stream kind into the latency distributions; aggTrade is added once OP4 delivers it. The offset fixture test and the mutant are reused. |
| BT-P13/BT18-ENGINE | SIMPLIFY | «صلحها»: Phase 13 builds NO second paper engine. PaperBroker is the v2 of Phase 5's PaperVenue/PaperMarket, changed in place (FM2 profile, queue model, FillAudit, latency source) on the wave-B simplified code. The unmerged claude/p13-lane kernels (fill_calibra |
| BT-P13/BT18-LIQ-FUNDING | SIMPLIFY | No new funding or liquidation code in BT18. Consume the H-6 VenueCore changes from BT10, and use the account's signed brackets once P5 reads them. Add one paper test that a funding settlement inside the STRESS window charges the adverse side. |
| BT-P13/BT18-LATENCY | SIMPLIFY | Decide after the BT17 measurement. If the samples include set-up, keep MEASURED_REST_RTT and add only the measured safe-box hop, with no new enum value and no read-RTT mutant. Otherwise add MEASURED_WRITE_PATH and the mutant as planned. |
| BT-P13/BT18-DURABLE-GAP-RESTART | SIMPLIFY | Do not rebuild or re-test the P5 machinery, and drop the arm64 kill test. BT18 adds one restart case proving the new v2 fields (FM2 profile, queue state, FillAudit) survive a restart through P5's existing recovery. The P5 gap_replay and restart evidence is cit |
| BT-P13/BT18-TESTS-SEPARATION | SIMPLIFY | Reuse the existing paper VenueContractSuite and the static write confinement. Keep new: the D-37 recorded-stream parity with LabVenue (faults off), one runtime transport-spy session, and the M13-01, M13-02 and fill-on-touch mutants. 'LIVE object never fills' i |
| BT-P13/BT19-DUP-LE | SIMPLIFY | BT19 computes residuals and the haircut only. It calls LE6's exec_step and the L8 lowering gate, and registers no learn.calib.lower_* keys; keep learn.calib.min_fills 30 if LE has no equivalent. The M13-03 mutant (cost lowered without L8) stays and targets the |
| BT-P13/BT20-SHADOW | SIMPLIFY | One task, one implementation. LE9's text is authoritative and BT20 adds only FM2 STRESS on both sides of every pair, FORWARD_ONLY evidence collection and the SI21 shadow twins (P12 AMENDMENT 2). Mark LE9 in the learning plan as delivered by BT20. Keep the LE9  |
| BT-P13/BT20-PRECOND | SIMPLIFY | Reuse the P10 AMENDMENT 1 benchmark. Measure natively on the router through --target only what is missing: VenueCore fill cost per primitive, whether nice/SCHED_IDLE are honoured in the container, and the shadow CPU at the caps. No arm64 emulation leg. |
| BT-P13/BT21-EVIDENCE | SIMPLIFY | PaperEvidence becomes a read view over LE4 learn_obs (book PAPER) using LE1 n_eff and the e-process, with no separate episode table. Reuse LE4's cross-book and CF-exclusion tests and keep the M13-06 mutant. |
| BT-P13/BT21-READINESS | OBSOLETE | No lock, no live.go hook, and no promo.golive.* keys (min_paper_days and recon_clean_days were removed explicitly). The informational 'measured so far' figures become one section of paper.report. The 4.4 fill-realism criteria move to BT19 as the condition for  |
| BT-P13/BT21-LIVEGO-HOOK | OBSOLETE | Drop the hook and its two tests; they are covered by the existing golive and live-unreachable tests. Retarget M13-05 to 'a PaperGate FAIL still reports the version LIVE-eligible'. The stage-skip enforcement stays with Phase 16 (stage_skips_succeeded = 0). |
| BT-P13/BT21-LADDER | DECIDED | LIVE-CAPITAL-LADDER-AUTO-20261126: keep the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no bra |
| BT-P13/BT21-LADDER-TAP | OBSOLETE | Delete the tap. Demotion stays immediate wherever the allocation lives. |
| BT-P13/BT21-TWIN | SIMPLIFY | Keep one twin source, the HO13-05 PAPER twin; SH-1 in BT20/LE9 reads its fills for pairing instead of re-marking separately. The collision test is already done: cite tests/unit/execution/test_ids.py and keep twin_collisions = 0 as an evidence row. |
| BT-P13/BT22-ZERO-WRITES | SIMPLIFY | Keep one runtime transport-spy session over paper, shadow and calibration that asserts zero non-GET and zero non-allowlisted requests. Map README's shadow_non_allowlisted_requests = 0 onto it. Drop the new 'order/test by name' work and cite the existing static |
| BT-P13/BT22-PUMP-REPORT | SIMPLIFY | None. It depends on Phase 10 pump records. |
| BT-P13/BT22-EXITKEYS-OTHER | SIMPLIFY | twin_collisions and gap_replay become evidence rows citing the existing tests, with no new campaign. Drop 'readiness computed'. Keep the calibration-label check and a one-line 'no paper_soak_days gate' check (the soak is void per RULES-PRECEDENCE and plan C15) |
| BT-P13/BT22-SESSION | SIMPLIFY | One shorter virtual-clock session that exercises each new Phase 13 path at least once: FM2 BASE and STRESS fills, the queue, a STRESS funding boundary, shadow thinning, a calibration update, and one restart with gap replay. Cite P5's restart and fault campaign |
| BT-P13/BT17-22-ACCEPT-LEGS | SIMPLIFY | Per task: the pre-gate plus import-graph focused legs with a receipt. Native router runs through the closed --target selector only for router-specific measurements (BT17 latency, BT20 CPU budget). ONE x86 whole gate plus ONE router A/B run in the final train,  |
| BT-P13/BT17-22-MUTATIONS | SIMPLIFY | Each mutant runs once on x86 when its task lands. BT22 reruns only mutants whose subject, killing test, affected set or refusal path changed. The restore is verified by clean-tree identity, not a gate rerun. Mutants of removed items are dropped (ladder writes  |
| BT-P13/BT21-OBSERVE-SHADOW-GATES | DECIDED | FIRST-LIVE-EVIDENCE-20261113 binds: BT21 gains the OBSERVE and SHADOW per-version gate evidence beside PaperGate, built on the BT20 shadow engine (LE9 spec) and the learning S0-S1 stages, so no version reaches its first real-money order without OBSERVE, PAPER  |
| BT-P13/BT22-SHADOW-REAL-POSITION | DECIDED | Real-money protection kept as a Phase 13 exit test: a version in SHADOW that still holds a real position sends only reduce-only or protective requests. The phase owner cites the existing P4 reduce_only_valid / P11 test that covers it, or adds that one test. |
| BT-P12/6-HDR | SIMPLIFY | Each BT task gets the mandatory pre-gate, then its import-graph focused legs (full leg B, plus the leg-A subset where encoding or file I/O is touched, plus tests/architecture and tests/hardening when named), with a source receipt. Phase 12 gets ONE serial x86  |
| BT-P12/6-X-ARM64 | SIMPLIFY | Drop the arm64 leg and the ARM64_SPOT_TESTS appends. Only router-specific checks run natively via `scripts/linux_gate.py router-pytest --target <the phase's test container>`, once in the final train unless the task's subject is router timing or memory. These c |
| BT-P12/6-X-MUT | SIMPLIFY | Each listed mutant runs once on x86 when its task lands, and the killing test is recorded. A mutant is re-run only when its subject file, killing test, import-graph affected set or refusal path has changed. Hardening re-runs only those mutants. The restore aft |
| BT-P12/6.0-EARLY | SIMPLIFY | Keep the early slots for BT0, BT1, BT2, BT3, BT5 and BT7 (their L0 parts already sit on origin/claude/p12-lane). Delete the BT4 slot sentence and point BT4 to its simplified form (see BT4). |
| BT-P12/6.0-DEPS | SIMPLIFY | Mark these rows. BT16: the user's Stage 1 yes is GIVEN (readme row 175, 2026-10-15). BT12: H-5 is DELIVERED (risk_inputs.py) and the first part of H-1 is delivered (risk_reservations.py); H-2 and the H-3 available_ns/prefix-invariance part remain. BT15: needs  |
| BT-P12/6.0-P2 | OBSOLETE | Delete P2. The mirror's manifest under /history/archive/manifests/ is the import input of BT5. |
| BT-P12/6.0-P3 | SIMPLIFY | Drop the CPU-factor and capacity parts. Measure the remaining facts (bars/s per core, VenueCore cost, nice/SCHED_IDLE F27, memory F04) natively on the test container at the task that consumes each one (BT8 job pacing, BT11 replay throughput, BT20). |
| BT-P12/6.0-P5 | SIMPLIFY | Status of each hand-off. H-5: done. H-1: first part done. H-3: plan_eval, plan_vocab, regime_v1 and scan_features are on main, while available_ns and prefix invariance are still open (F44). H-8: superseded by the standalone recorder. H-10: moved to P19 FN29-RE |
| BT-P12/BT0-b | SIMPLIFY | Make each rule a small direct scan with one violating fixture. LAB-1: a fixed banned list (random, secrets, uuid, hash(), id(), math.exp/log/pow/erf, statistics.NormalDist, numpy) in the sealed modules. LAB-3: no def/class with an L0 kernel name. LAB-5: no 'be |
| BT-P12/BT3 | SIMPLIFY | Import only the formats the deployed recorders write that a consumer needs. These are /data/tape (tape_recorder.py liquidations and 5m statistics), the verified per-day gzip batches of scripts/public_market_recorder.py (top-50 live aggTrades, Bybit/OKX ratios) |
| BT-P12/BT4 | SIMPLIFY | Drop the in-core RecorderSink, the composition-root hub wiring, the scope grants, the D19/H-8 core extension and 'liquidations from both hosts' (F11: one fstream /market feed suffices, and liquidations are already taped). Add to the existing standalone recorde |
| BT-P12/BT5 | SIMPLIFY | Keep plan.py and importer.py as an IMPORTER of already-downloaded files into chunks. Drop HttpTransport.fetch_to_file and its contract cases, `lab import fetch`, the SCOPE-URL grants in lab_real_wiring.py, the approved-plan-hash refusal, `lab.import.max_mbps`, |
| BT-P12/BT6-b | REMOVE | Drop sync.py. Apply the LA-1 rules (re-fetch by LastModified, prune daily files only after the monthly file verifies) to the deployed worker. The lab imports what that worker wrote. |
| BT-P12/BT8-b | SIMPLIFY | Make the trial table append-only: the repo exposes insert only, and failed or aborted trials are inserted too. Keep the 'N is monotone' and 'unregistered refused' tests. Drop the hash chain and the tampered-row test. Tamper evidence for the DB file itself, if  |
| BT-P12/BT8-c | SIMPLIFY | Drop the recompute, the test 'recomputation mismatch is refused' and the mutant 'recompute skipped'. Core still computes the ledger-wide DSR_global once, because only core holds the total N; that is not a recompute. |
| BT-P12/BT8-e | SIMPLIFY | Write one unit test that injects a failure inside the ingest transaction and proves rollback leaves no partial run and that the restart sees nothing. No arm64 or container kill run. |
| BT-P12/BT11-b | SIMPLIFY | Keep 'read only manifest-listed files', for example with chunk names derived from their digest. Drop the per-read sha256. Rely on the zlib check on every decompress plus the monthly manifest re-verify (line 621). The mutant becomes 'a decompress error is swall |
| BT-P12/BT12 | SIMPLIFY | Drop the file item 'the P4 admissions of H-5 in its L0 modules' and the duplicate checks 'assumed authority on PAPER' and M12-22 (proxy on PAPER or LIVE), which reuse the P4 tests. Add one lab-side test that the runner sets LIQUIDITY_PROXY and LAB_ASSUMED_ARME |
| BT-P12/BT14 | SIMPLIFY | Keep the parity differential: with faults off, SimExchange equals the lab replay byte for byte (the sim_parity exit key). Report the PnL impact of faults with the P5 E19 scenario table run once per scenario on fixed seeds, not sim.campaign.runs 100. Drop the r |
| BT-P12/BT15-b | OBSOLETE | Replace the tool.sock verbs with core handling an ExperimentSpec draft (spec hash only) from the brain's structured answer. Core pre-registers it as an AI_PROPOSAL trial and enforces G-05 and the quota. No tool.sock server. |
| BT-P12/BT16-b | DECIDED | SL-C1..SL-C6 and the 211-card parse report become the lab's first research queue in knowledge-canon order after Phase 12 closes; the exit key 'SL-C1..C6 reports complete' is dropped; T162 and the SL-C1 parity stay in BT16-a. |
| BT-P12/AM1-SLC7-9 | DECIDED | SL-C7..SL-C9 join the same post-Phase-12 research queue; they are not Phase 12 exits. |
| BT-DESIGN/C1 | SIMPLIFY | Keep T0 chunks (1m trade, mark and index klines plus funding) with MANIFEST rows. Treat the router zip mirror under /history/archive as the raw store and delete no zips. Normalise T1 aggTrades only for the windows a test needs (finalists, crash days), cached unde |
| BT-DESIGN/C5 | SIMPLIFY | Keep both write paths in latency_model: BASE uses the path as built, STRESS uses the fresh-path p99. Take the fresh-path number from the existing RestRttWindow samples, not a new BT17 probe service. Replace the P5 PaperVenue v1 latency by FM2 parameters inside |
| BT-DESIGN/C8 | SIMPLIFY | Gate numbers are computed once in the lab with the L0 kernel. BundleIngest keeps three checks: the file seal (corruption), trial count equals the registered grid, and refusal of unregistered jobs. Drop the recompute and its test/mutation ('recomputation mismat |
| BT-DESIGN/C9 | OBSOLETE | Drop the per-stage approval flow and approved-manifest-hash gating. Keep the mirror's manifest (key, size, LastModified) as the data record cited by data_manifest_hash. |
| BT-DESIGN/C10 | OBSOLETE | Record Stage 1 as executed. Use the AGGTRADES-TOP50 scope. premiumIndex stays on demand. |
| BT-DESIGN/C15 | OBSOLETE | Drop the 30-day/7-day readiness record as a lock; keep it only as an informational page (AMENDMENT 1). Keep the LP 5.9 per-lineage gate. |
| BT-DESIGN/C16 | SIMPLIFY | LIVE-CAPITAL-LADDER-AUTO-20261126: the per-step proposal and the tap are replaced by the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% a |
| BT-DESIGN/C23 | OBSOLETE | Replace the A-D class table with the single E8 scheme. |
| BT-DESIGN/C24 | SIMPLIFY | Build router lab runs as the evidence path now. Add the laptop-reproduction path only if the router's lab capacity is measured insufficient. Keep 'laptop research scripts are never evidence'. |
| BT-DESIGN/C25 | OBSOLETE | Cite CANON (111 candidates) instead of 211 cards; keep the SAMPLE label note. |
| BT-DESIGN/4.1-SIM | SIMPLIFY | Build ONE campaign runner shared with P5 E19 (whoever lands first) over the existing SimExchange plus RC 9.1 faults, fed from the archive through the L0 codec. Parity is the single C2 test (also BT14's), not a second differential. |
| BT-DESIGN/4.2-L0-MANIFEST | SIMPLIFY | data_manifest_hash = one sha256 over the sorted (chunk id, digest) list; keep InstrumentEpoch and UniverseRecord. |
| BT-DESIGN/4.2-L0-SPLITS | SIMPLIFY | One E8 walk-forward scheme plus the fixed holdout; CPCV(N,k) with purge/embargo, used with k=1 where purged k-fold was meant. |
| BT-DESIGN/4.2-L0-HANDOFF-FILES | SIMPLIFY | List only what remains: the H-3 rule specs, feature kernels, intent_of with available_ns and prefix invariance. Use the existing names. |
| BT-DESIGN/4.2-LAB-BUNDLE | SIMPLIFY | Atomic temp-then-rename write with one RunSeal sha256 over the finished bundle. Drop the bundle-local chain. |
| BT-DESIGN/4.2-LABDATA-PLAN | OBSOLETE | Drop. The importer reads the existing manifests under /history/archive/manifests. |
| BT-DESIGN/4.2-LABDATA-IMPORTER | SIMPLIFY | Importer = read verified local zips, run the header-driven parse, normalise, chunk, then write the MANIFEST row after an atomic rename. No fetch, no zip deletion. |
| BT-DESIGN/4.2-LABDATA-SYNC-RECORDER | OBSOLETE | Drop both; consume the deployed workers' files. |
| BT-DESIGN/4.2-ADAPTERS-FETCH-TO-FILE | REMOVE | Do not add fetch_to_file. |
| BT-DESIGN/4.2-LEARN-LAB-INGEST | SIMPLIFY | Keep the seal check, the trial-count check, refusal of unregistered jobs and the one-transaction write; drop the recompute. |
| BT-DESIGN/4.2-CTL | SIMPLIFY | Keep `lab import verify\|normalise`, `lab run` and `lab report`. Drop `plan\|fetch` and lab_real_wiring host literals. |
| BT-DESIGN/4.2-P13-BROKER | SIMPLIFY | No new broker class. After P5 merges, extend P5's PaperVenue/VenueCore with the FM2 profile (T2 book walk, queue model, STRESS/BASE, latency). 'PaperBroker' stays only as the README name. |
| BT-DESIGN/4.2-P13-LATENCY-PROBE | SIMPLIFY | latency_model reads RestRttWindow. If a connect/TLS split is measured as needed, add timing to the existing transport trace, not a new service. |
| BT-DESIGN/4.2-P13-READINESS | OBSOLETE | Keep only as an informational 'measured so far' page, or fold into PaperEvidence. It is not a live.go precondition. |
| BT-DESIGN/4.4-FILL-REALISM | OBSOLETE | Keep as an informational calibration report only. |
| BT-DESIGN/4.5-PARTITION | OBSOLETE | LOCKED TEST = 2025-10-01 to the end of data. Keep 'looked at once (lab.max_test_looks 1), then burned', and keep SL-C1's 2026-06-17..10-15 window burned for that family (Q19). |
| BT-DESIGN/4.5-WF | OBSOLETE | Replace the table with the E8 scheme. Keep plateau selection, minimum train/test trades per fold, positive-window fraction >= 0.6, degradation >= 0.5, and the anchored diagnostic (REGIME_DRIFT). |
| BT-DESIGN/H-1 | SIMPLIFY | The lab uses risk_reservations.py and takes account state from VenueCore for the L0 evaluate. Drop the VirtualAccount-transition hand-off. |
| BT-DESIGN/H-10 | SIMPLIFY | Keep the lab uid and per-job start (OS isolation). The importer gets one kill-mid-chunk test in its own task; the recorder drill is FN29-REC. |
| BT-DESIGN/4.7-STAGES | OBSOLETE | Record Stage 1 as done. Add the remaining Stage 2 items (crash-day aggTrades, daily metrics, bookDepth for 30 symbols) to the deployed history worker under the existing approval, within the disk floor. Stage 3 stays on demand. |
| BT-DESIGN/4.7-INTEGRITY | SIMPLIFY | Verify at import and on read. Drop the monthly full re-verify. Keep the checksum, name pattern, header, ms-range and UTF-8 checks. |
| BT-DESIGN/4.8-IP13-01 | SIMPLIFY | Deliver it as the FM2 extension of P5's PaperVenue/VenueCore. |
| BT-DESIGN/4.8-IP13-07 | OBSOLETE | Drop it as a precondition. |
| BT-DESIGN/4.9-ROW-52-53 | OBSOLETE | BACKTEST, SIMULATION, OBSERVE/PAPER/SHADOW, then the automatic live capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126). |
| BT-DESIGN/4.9-ROW-77 | OBSOLETE | Phase 13 adds no line to GO LIVE. |
| BT-CROSS/BT-GATE-LABEL | SIMPLIFY | Per BT/BH task: the mandatory pre-gate plus the import-graph focused legs it prints (plus tests/architecture and tests/hardening when named), with a source receipt. BT branches reach main only through the phase train carrier, which gets ONE x86 whole gate (ful |
| BT-CROSS/BT-GATE-LEDGER | OBSOLETE | Delete the sentence. |
| BT-CROSS/BT-GATE-BOTH-LEGS | SIMPLIFY | Each task ends with its pre-gate and focused legs GREEN: leg B, plus the leg-A subset when it touches encoding or file I/O, plus native router-pytest where it is router-specific. |
| BT-CROSS/S1 | SIMPLIFY | Keep: read every amendment of each consumed plan and the cited decision rows. Replace the scope rule with: one owner per phase, one writer per file; check the open branches' diffs for a file before editing it (PARALLEL WORK LAW 1, SPEEDUP-13 #12). Drop 'Phase  |
| BT-CROSS/S10 | SIMPLIFY | Each mutant runs once on the x86 legs (its killing test RED). The restore is verified by a lock-free clean-tree identity (git status and tree hash), not a gate rerun. The script may stay in .cache/bt<n>-mutation/. Zero survivors; the report lists mutant, file  |
| BT-CROSS/BH-ROUND | SIMPLIFY | One independent reviewer who wrote none of the BT code walks the seven BH checklists. It first maps each case to an existing BT or P5 test, then attacks only the cases with no test. Each finding gets a BH-fix with its reproduction test (one causal control plus |
| BT-CROSS/BH2 | SIMPLIFY | Drop the QEMU wording. 'Both locale legs' becomes the leg-A subset (seal goldens belong in it because they write files). The native router seal run is the final-train router A/B run, not a separate run. Keep worker counts, PYTHONHASHSEED, a modified ambient De |
| BT-CROSS/BH6 | SIMPLIFY | Keep: non-GET, account.*, twin collision, assumed authority on PAPER. 'Restart without gap_replay': reuse P5's native PAPER restart evidence on the final-train head; add a test only for state that Phase 13 itself owns and P5's path does not cover. 'GO LIVE unl |
| BT-CROSS/BH7 | SIMPLIFY | None (map to existing tests first; disk sub-cap wording follows RC-DISK). |
| BT-CROSS/BH-MUTANT-RERUN | SIMPLIFY | Rerun only mutants whose subject, killing test or import-graph affected set changed since their recorded kill, or whose refusal path gained a guard. Reuse the other recorded kills. Zero survivors stays. |
| BT-CROSS/BH-FIX | SIMPLIFY | Each finding: a repro test (causal control plus one mutant), the pre-gate and focused legs with a receipt; the whole gate once in the final train (FINAL-TRAIN-DELTA for a repaired RED). |
| BT-CROSS/RC-MEM | SIMPLIFY | Keep RLIMIT_AS 1 GiB per lab worker, SIMULATION <= 1 GiB and no bulk Decimal bars. Replace 'memory-high 5 GiB' with the measured limits (P20 FN33-containers/FN35, MX-2). Point the paper-books line at P5's PaperMarket (no second book store). Re-measure the reco |
| BT-CROSS/RC-DISK | OBSOLETE | Replace the table with the measured listing sizes and the free-space floor rule. Keep the caps on lab-derived files (bundles 20 GiB, decoded caches 20 GiB, download scratch 5 GiB, normalised chunks) under the 200 GiB lab cap. |
| BT-CROSS/RC-GATE | SIMPLIFY | Per-leg growth is paid once in the final-train whole gate. Heavy replays and Monte Carlo run under the thorough profile once at the phase verifier, not per task. The arm64 spot line becomes native router-pytest for router-specific tasks (BT-GATE-ARM64). |
| BT-CROSS/Q4 | OBSOLETE | Use AGGTRADES-TOP50-20261124 for aggTrades; the metrics and bookDepth parts of the Q4 default stay (mirror stage 2). |
| BT-CROSS/Q14 | OBSOLETE | Remove; the readiness page is informational (AMENDMENT 1). |
| BT-CROSS/Q15 | OBSOLETE | Use the automatic-ladder text (AMENDMENT 1 l.1531, row 200) with the row 186 small-account rule; the 45 days / 100 trades criteria stay. |
| BT-CROSS/U10-02 | OBSOLETE | Close; apply the F11 task-text corrections. |
| BT-CROSS/U10-14 | OBSOLETE | Close; FILTERS_CURRENT stays permanently; drop 'brackets' from the keyless snapshot claim. |
| BT-CROSS/U10-19 | OBSOLETE | Close. |
| BT-CROSS/U10-22 | SIMPLIFY | Settle it from the existing mirror/recorder logs and the HISTORY-DAILY-FULLSPEED measurement, with no separate first-night experiment. |
| BT-CROSS/U10-24 | OBSOLETE | Close; apply I1 to PLAN l.850 and l.1434. |
| BT-CROSS/COMP-P12-P13 | DECIDED | TA-Lib as a test-only indicator oracle; QuantStats as the report adapter only if a measured gap exists, otherwise REFERENCE_ONLY; Cryptofeed, CCXT, Freqtrade, Hummingbot, Jesse and TradingAgents/AI Hedge Fund close as REFERENCE_ONLY with one short recorded com |

### ADDENDUM PHASE-1-4-GAPS-20261126 (user 2026-11-26: «اي أضفها وعدلها ونظفها تماما مع ازاله تامه لكل شي غلط»)

A read-only check of the closed Phases 1-4 against the 2026-11-26 decisions (four checkers and four skeptics) found no behaviour that breaks today, but these gaps that no plan item covered. They are binding items of this plan; the code change lands with the phase that builds the feature, under one writer per file. Details and line references: .cache/claude-85437152/phase-1-4-check-20261126/findings.json.

1. BT21 capital ladder in Phase 4 terms (LIVE-CAPITAL-LADDER-AUTO-20261126): P4's base_equity is binary today (LiveStage CONTROLLED = min(E, 0.10 x reference), FULL = E). BT21, with the P4 owner, adds a SYSTEM-owned, audited ladder-rung input to EvaluationPolicy (in policy_hash): E_base = min(E, rung x reference), rungs 0.10/0.25/0.50/1.00. The rung and any AI TIGHTEN share live in journal/runtime state, never in a SYSTEM or AI config row (the loader refuses those by design); promo.live.ladder.* keys hold only the user's HUMAN criteria; risk.limits.controlled_live_capital_fraction 0.10 stays the first rung. Mirror it in risk_verify; carry the rung through 0001_core.sql live_stage, 0002_paper.sql, risk_inputs, risk_replay and risk_codes (LIMIT_STAGE_ALLOCATION) so replay and verdict hashes include it. The step-up predicate reads P4's loss and drawdown state (INV-05); a DRAWDOWN resume restarts at the first rung (P4 AMENDMENT 4).
2. Small accounts and the threshold band: per exchange account, the ladder starts when that account's reference capital reaches 1,000 USD and the full balance returns only below 950 USD (the recorded Q-KR19 band, approved by the user 2026-11-26), so a small gain, loss or a USDT/USD move cannot flip the size tenfold. Below the band the account trades its full balance (row 186), so the user's ~200 USD accounts never size on 20 USD. One HUMAN-owned threshold key with these defaults; a P4 test proves base_equity returns the full E below the band.
3. Prune rule (ALL-TRADES-ALL-VENUES-20261126): the reading 'the recorded live aggTrade stream is pruned after the daily archive verifies that day' applies only to a symbol-day of a venue that has its own verified archive file; the live files of every other symbol and venue are the only copy and are never pruned. BT3 imports the all-symbol, all-venue live trade files, not only the top-50 Binance set.

### ADDENDUM LAB-EARLY-20261127 (user 2026-11-27)

After Phase 5 closes, the Phase 12 backtest lab core (the deterministic backtester over the downloaded history with real fees, slippage and funding, its validation kernel and trial ledger) and the learning plan's lab bridge (LE12: hypotheses from the idea queue and from variants tested continuously, out-of-sample, then PAPER shadow) are built as a separate lane in parallel with Phase 6, by Claude 85437152, in files Phase 6 does not touch, with their own train. It runs on PAPER only (LIVE stays locked), needs no AI sign-in, never blocks or reopens Phase 6 acceptance, and Phase 12 still closes formally in its turn (phases build in parallel and close in order). Brain-dependent parts (brain weights, AI hypotheses, AI autopsy) stay with their phases.

## AMENDMENT PAPER-OUTAGE-INCOMPLETE-EXCLUDE-LEARNING-20261127

User2026-11-27 adds a mandatory input barrier for the early Phase12 lab and every learning consumer: exclude every PAPER result marked INCOMPLETE because of an unreplayed outage, and reject unknown quality from eligibility. Use the P5 shared quality/exclusion contract before consuming PAPER data; a UI warning alone is insufficient. Catch-up/reconstruction remains Phase13 on the same PaperVenue. No change to real LIVE exchange-side stops.

### ADDENDUM PHASES-IN-ORDER-20261127 (user 2026-11-27)

ADDENDUM PHASES-IN-ORDER-20261127 (user 2026-11-27): «موضوع المختبر والمراحل ٧-٩ لا ... امشي فيها كامله بالترتيب والتبسيط وننجز بسرعه خلنا على وضعنا نقفل مرحله مرحله بشكل كامل». LAB-EARLY-20261127 is withdrawn: the backtest lab and the LE12 bridge are built in their own phases (Phase 12 and the learning plan's order), not beside Phase 6; Phases 7-9 are not taken early. Phases are closed one at a time, completely, in order, with the approved simplifications. The early measurement lane LE0-LE6 keeps its earlier approved place (after Phase 5, beside Phase 6).

### ADDENDUM ARCHIVE-ROOT-HISTORY-20261201 (user 2026-12-01)

The lab's raw archive root is `/history/archive` only. Every importer, manifest read and zip source in this plan uses that root. `/data/archive` is not a lab source, not a fallback and not read. This replaces the `/data/archive` wording in BT-P12/6.0-P2, BT-DESIGN/C1, BT-DESIGN/4.2-LABDATA-PLAN and the same three sentences in SIMPLIFY-PROPOSAL-20261126.md. The downloaded zips stay on the history disk; the importer still does not delete them. Live tape stays on `/data/tape`.
