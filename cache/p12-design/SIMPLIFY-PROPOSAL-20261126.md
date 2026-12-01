# SIMPLIFICATION OF THE PHASE 12-13 PLAN (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («موافق» on all six recommendations, plus «صلحها» on Phase 13 reusing the Phase 5 paper engine). Binding through AMENDMENT SIMPLIFY-P12-P13-20261126 at the end of .cache/p12-design/PLAN.md. Decision records: readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 and LIVE-CAPITAL-LADDER-AUTO-20261126. Method: 4 readers and 4 independent skeptics (26 verdicts corrected, 8 missed items added); verdicts KEEP, SIMPLIFY, REMOVE, ALREADY_DONE (origin/main 2026-11-26), OBSOLETE, DECIDED.

Totals: ALREADY_DONE 25, DECIDED 6, KEEP 149, OBSOLETE 29, REMOVE 2, SIMPLIFY 69 (280 items).

## Phase 13 tasks BT17-BT22 (plan lines 1219-1359)

Phase 13 (BT17-BT22, plan lines 1219-1359) covers paper feeds and latency, PaperBroker as PaperVenue v2, fill calibration, the shadow engine, the paper evidence, PaperGate, GO LIVE readiness and the live ladder, and the exit campaign. The text has no explicit in-process self-tamper fences. Most of the cut is duplication. BT18 would rebuild Phase 5's PAPER path: durable-before-reply, gap_replay and restart are already on main (P5 E15 PaperVenue v1, and RestRttWindow latency); the native restart/recovery is on PR216 (origin/claude/p5-path-merge), not merged. BT20 is the same task as the learning plan's LE9. BT19 restates LE6's m_exec CUSUM and the L8 cost-lowering rule. Two BT21 pieces were overtaken by user decisions: GO LIVE readiness as a lock (P12 AMENDMENT 1, 'Live from the first day') and the typed phrase (removed by the user's 'One press of GO LIVE' decision). The PaperGate stays binding because FIRST-LIVE-EVIDENCE-20261113 keeps the per-version PAPER gate before the first real-money order. The live ladder runs into ONE-LIVE-RUNG-20261113 and needs the user. The standing P17-P20 changes apply throughout: no arm64 or container emulation legs, native router runs through --target, each mutant once on x86, and one final train.

Final verdicts: DECIDED 3, KEEP 10, OBSOLETE 3, SIMPLIFY 20

### Items that change the plan (approved)

**BT-P13/BT17-AGGTRADE-D19: D19 extension for <symbol>@aggTrade (H-8)** (plan 1222; H-8 at 4.6 (line ~583)) -> **SIMPLIFY**
- Why: Phase 10 task OP4 already owns the AGG_TRADE stream kind and AggTradeEvent (p10-design PLAN 477-478, 489), and Phase 10 lands before 13 in dependency order. Building it in BT17 would duplicate it.
- Change: Drop the D19 file from BT17. BT17 uses OP4's AggTradeEvent and stream templates. It builds them only if OP4 has not delivered them when BT17 starts, and then reuses OP4's planned files rather than writing new ones.
- Protection that remains: Strict stream decoding and the Phase 3 stream limits (BT17 Must NOT, 1234) stay unchanged.
- Evidence: origin/main: aggTrade is still an UnknownEvent (src/trader_domain/market_ports.py:311). No AggTradeEvent class exists on main or on origin/claude/p10-op2 (only a comment in plan_vocab.py:57-58).

**BT-P13/BT17-FEEDS: depth@100ms and aggTrade subscriptions for paper symbols; paper.feed.max_symbols 50** (plan 1223, 1230 (paper.feed.max_symbols), 1231 (subscription lifecycle test)) -> **SIMPLIFY**
- Why: The Phase 3 hub already keeps the local books that PaperMarket reads, and P10 OP4 WatchControl (pins and priorities) manages hot-symbol subscriptions. A separate subscription lifecycle would be a second owner of the same streams.
- Change: BT17 only registers each symbol that has a paper working order or position as a WatchControl pin, and removes the pin when the symbol closes. Keep the 50-symbol cap. The lifecycle test becomes a pin and unpin test on WatchControl.
- Protection that remains: The 50-symbol resource cap, the Phase 3 stream limits, and no extra REST weight (streams have zero weight, section 8).
- Evidence: origin/main src/trader/adapters/paper/market.py: PaperMarket.observation uses view.book(symbol). WatchControl is in p10-design PLAN 474 and 485 (OP4). Section 8 line ~1409: 'PaperBroker reuses the hub's local books (at most 50 paper symbols)'.

**BT-P13/BT17-PROBE: Fresh-connection latency probe (latency_probe.py, a new TransportSettings flag, GET /fapi/v1/time every 300 s)** (plan 1224, 1227, 1230 (paper.probe.interval_s), 1231 (probe accounting test), 1232 (kept-alive mutant)) -> **SIMPLIFY**
- Why: The probe assumed that reads run on kept-alive connections (C5). On main, every non-session `send` already opens a new connection, and MeteredRest times small reads, including fetch_server_time, into RestRttWindow. P5 v1 paper already uses those samples (MEASURED_REST_RTT). The probe may therefore measure what is already measured. Measure before adding.
- Change: First, on the router, check that the RestRttWindow samples include DNS, TCP and TLS set-up. If they do, reuse them as the write-path latency source, with no new module, no TransportSettings flag and no probe key. The router-to-safe-box hop of the write path is added from measured P5/SI8 evidence. If they do not, add the small GET-only probe as planned (weight 1 per 300 s) with its accounting test and the kept-alive mutant.
- Protection that remains: An honest measured latency in paper fills (M§76), GET only, and no added weight.
- Evidence: origin/main src/trader/adapters/base/transport/constants.py:82 ('A new connection per request: no pooling, no keep-alive'). src/trader/marketdata/restmeter.py (MeteredRest times small reads, including fetch_server_time). src/trader/adapters/paper/settings.py:47 latency_source MEASURED_REST_RTT. readme-answers row 174 Q8 ('measure the per-order connection cost now and let Phase 5 decide').
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The direction is right, but the draft misses that H-4 is already adopted. On origin/main the safe-box gate SI5 keeps one GENERAL and one PROTECT pre-opened, single-use connection per write host (src/trader_safebox/gate/senders.py:18-22, :301; SPARE_MAX_AGE_S 30). The real write path therefore normally pays no TCP/TLS set-up: that is plan 4.4 row 'single-use pre-opened (only if P5 adopts H-4)', line 427. A fresh handshake happens only when no spare is ready, and P10 M0 already measures the handshake time and idle survival on the router (p10 PLAN 659; F05 'M0 / BT17 handshake probe'). Proposed: no latency_probe.py, no TransportSettings flag and no paper.probe.interval_s key. BASE = the kept-alive one-way RTT that the clock probes already record on HttpSession (transport/constants.py:85-89) + the core-to-sbox hop + signing. STRESS (spare miss) = the M0 handshake + the RestRttWindow fresh-connection samples (constants.py:82; first check on the router that they include set-up). Also drop the mutant 'probe on a kept-alive connection': with SI5 spares a kept-alive RTT is the correct BASE, so that mutant would 'kill' a correct model. The draft's fallback ('add the probe as planned with the kept-alive mutant') is therefore wrong. Kept: a measured, honest latency in paper fills; GET only.

**BT-P13/BT17-STREAMLAG: Stream-lag measurement (E against offset-corrected receive time) for bookTicker, aggTrade and markPrice** (plan 1225, 1228, 1231 (lag with a clock-offset fixture), 1232 (offset-not-subtracted mutant)) -> **SIMPLIFY**
- Why: Phase 3 delivered the offset-corrected lag measurement and its tests.
- Change: Do not rebuild it. BT17 only reads the existing LagMonitor values per stream kind into the latency distributions; aggTrade is added once OP4 delivers it. The offset fixture test and the mutant are reused.
- Protection that remains: Lag stays exchange-clock corrected; no host-clock lag.
- Evidence: origin/main src/trader/marketdata/loopmon.py:43-99 (LagMonitor.lag_ms uses corrected_lag_ms), src/trader/marketdata/state.py:535, tests/unit/marketdata/test_loopmon.py.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): Only the primitive is delivered: corrected_lag_ms, LagMonitor (loopmon.py:43-99) and the offset test (test_loopmon.py:35). origin/main has ONE session-wide LagMonitor (session.py:563) that pools bookTicker and markPrice samples (state.py:570, :649). There is no per-stream-kind distribution and no aggTrade lag, which is what BT17 line 1228 asks for. Remaining work: tag the existing samples by kind (bookTicker, markPrice, and aggTrade once OP4 lands) into the latency distributions. Reuse the offset fixture test, and point the offset-not-subtracted mutant at corrected_lag_ms. Lag stays exchange-clock corrected.

**BT-P13/BT18-ENGINE: PaperBroker = PaperVenue v2 as a new class (broker.py, queue.py) with the SCOPE-LATER grant** (plan 1236, 1238) -> **SIMPLIFY**
- USER 2026-11-26: «صلحها»: Phase 13 builds NO second paper engine. PaperBroker is the v2 of Phase 5's PaperVenue/PaperMarket, changed in place (FM2 profile, queue model, FillAudit, latency source) on the wave-B simplified code. The unmerged claude/p13-lane kernels (fill_calibration, paper_evidence, paper_gate, paper_twin, shadow_*) are pure domain code with no engine and plug into it.
- Why: Phase 5 already built the PAPER engine, PaperMarket, paper.db and the native PAPER path. A second engine class would DUPLICATE PHASE 5. The v2 changes are model upgrades to the same engine.
- Change: Make PaperBroker the v2 of the existing PaperVenue (P5 E15) in place: add the FM2 profile parameter, the queue model, FillAudit and the latency source to the current venue and venue_core code. Keep the reserved name 'PaperBroker' (README Phase 13) and its one pinned scope grant. Build on the wave-B-simplified PaperVenue/PaperMarket. Copy none of their self-tamper style revalidation (for example market.py's 'exact original native contract-price publication' type/vars re-check), and add no new fence.
- Protection that remains: One paper engine, one durable store (paper.db), the scope scanner, and no import of trader.adapters.binance (BT18 Must NOT).
- Evidence: origin/main: src/trader/adapters/paper/{venue.py, market.py, gap_replay.py, state.py, wire.py}, store/migrations/0002_paper.sql, store/migrate.py:34 (paper.db). paper/__init__.py: 'PaperBroker stays reserved for Phase 13'. P5 PLAN HO13-01..05 (lines 1864-1868). Native path on origin/claude/p5-path-merge (PR216), not merged.

**BT-P13/BT18-LIQ-FUNDING: Whole-margin liquidation with signed brackets; funding at the exact fundingTime from the mark stream** (plan 1240-1241) -> **SIMPLIFY**
- Why: Funding booking at an injected instant against the mark, and synthetic liquidation, already exist in P5 venue_core. Only the H-6 changes (whole isolated margin lost, STRESS +/-15 s funding) are new, and BT10 adds them in VenueCore.
- Change: No new funding or liquidation code in BT18. Consume the H-6 VenueCore changes from BT10, and use the account's signed brackets once P5 reads them. Add one paper test that a funding settlement inside the STRESS window charges the adverse side.
- Protection that remains: Whole-margin loss on liquidation (tightens only), adverse funding in STRESS, and liquidation failing every gate.
- Evidence: origin/main src/trader_domain/venue_core.py:1330-1358 (funding at an explicit instant with the mark), :1192 _check_liquidation and LiquidationReason at :38. Plan C12 and C22.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Funding booking exists: VenueCore.funding at the injected instant against the mark (venue_core.py:1330-1358), and PaperVenue.funding (venue.py:1342, 'only actual injected funding print'). But nothing feeds it from the mark stream: there is no awaited caller of PaperVenue.funding on origin/main or on origin/claude/p5-path-merge (PR216, not merged); only SimExchange and venue_gap call core.funding. 'No new funding code' would leave paper funding unbooked, which weakens honest costs (a KEEP item). Keep a small driver: the mark stream's fundingTime and rate go into the existing PaperVenue.funding, one transaction id per fundingTime, unless P5 delivers it first. Whole-margin liquidation and STRESS funding +/-15 s stay with BT10/H-6, as the draft says.

**BT-P13/BT18-LATENCY: paper.latency.source MEASURED_WRITE_PATH (new default); 'read-RTT latency kept' mutant** (plan 1242, 1249, 1257 (last mutant)) -> **SIMPLIFY**
- Why: This depends on BT17-PROBE. If RestRttWindow already holds fresh-connection round trips, the new source equals the existing MEASURED_REST_RTT plus the safe-box hop, and the mutant has no real difference to catch.
- Change: Decide after the BT17 measurement. If the samples include set-up, keep MEASURED_REST_RTT and add only the measured safe-box hop, with no new enum value and no read-RTT mutant. Otherwise add MEASURED_WRITE_PATH and the mutant as planned.
- Protection that remains: Measured, never assumed, latency in paper fills.
- Evidence: origin/main src/trader/adapters/paper/settings.py:47-49 (MEASURED_REST_RTT, rtt_max_age_ns), wire.py:58 (RestRttWindow).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Same SI5 fact as BT17-PROBE: writes normally go out on a pre-opened spare. Keeping MEASURED_REST_RTT, which comes from fresh-connection samples, as the single source would overstate BASE and hide the spare-miss case. Proposed: the paper latency composes existing measurements under an honest label (MEASURED_WRITE_PATH is only a label; no probe): spare hit in BASE (kept-alive one-way RTT + core-to-sbox hop + signing), spare miss in STRESS (M0 handshake). Retarget the mutant 'read-RTT latency kept' to 'core-to-sbox hop omitted or spare miss never modelled in STRESS'. After GO LIVE the safe box's own write timings may replace the composed model.

**BT-P13/BT18-DURABLE-GAP-RESTART: paper.db committed before the reply; gap_replay with adverse ordering; restart with gap_replay (arm64 kill test); M13-09** (plan 1245, 1255, 1257 (M13-09)) -> **SIMPLIFY**
- Why: DUPLICATE OF PHASE 5. Durable-before-reply, outage gap replay and restart are delivered by P5 E15 on main, with their mutants killed. The native start -> order -> durable result -> restart/recovery path is P5's PR216.
- Change: Do not rebuild or re-test the P5 machinery, and drop the arm64 kill test. BT18 adds one restart case proving the new v2 fields (FM2 profile, queue state, FillAudit) survive a restart through P5's existing recovery. The P5 gap_replay and restart evidence is cited as reused evidence.
- Protection that remains: A trade counts only after its durable commit; recovery after restart; gap replay. All stay, owned by P5.
- Evidence: origin/main tests/unit/paper/{test_durable_before_reply.py, test_gap_replay.py, test_restart.py, test_financial_restart.py}, tests/hardening/h2/test_paper_gap.py; commit 384f4cee56 'kill 7 surviving Paper mutants'. Native restart/recovery on origin/claude/p5-path-merge (PR216), not merged.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Reusing P5's durable, gap and restart evidence is right (tests/unit/paper/test_durable_before_reply.py, test_gap_replay.py, test_restart.py; commit 384f4cee56 on origin/main; native path on PR216, not merged). But FillAudit rows, queue state and the v2 paper_fill columns are NEW durable writes, and P5's durable-before-reply test covers only v1 rows. Dropping it for v2 would weaken 'a trade counts only after its durable commit'. Keep one durable-before-reply case: the FillAudit and queue rows commit in the same paper.db transaction as the fill, before the reply. Keep the restart case for the v2 fields as well. Drop the arm64 kill test (emulation leg); a kill case runs on x86 if needed. M13-09 stays P5 evidence.

**BT-P13/BT18-TESTS-SEPARATION: VenueContractSuite, D-37 parity with LabVenue, zero non-GET (transport spy), LIVE object never fills on paper; M13-01, M13-02, fill on touch** (plan 1251-1254, 1257) -> **SIMPLIFY**
- Why: These are real separation and honest-cost checks, but parts already exist. The paper contract suite and the book-scope check are on main, and core has no write target at all (the safe box is the only writer).
- Change: Reuse the existing paper VenueContractSuite and the static write confinement. Keep new: the D-37 recorded-stream parity with LabVenue (faults off), one runtime transport-spy session, and the M13-01, M13-02 and fill-on-touch mutants. 'LIVE object never fills' is one plain test unless the existing scope check already covers it.
- Protection that remains: No order reaches an exchange from paper; books stay separate; the same fill model is used in lab and paper.
- Evidence: origin/main tests/contract/venue/test_paper_venue.py, tests/security/test_write_path_confinement.py ('no core write target'), src/trader_domain/venue_core.py:208-213 (book-scoped profile), tests/unit/boundary/test_scope_paper_rule.py.

**BT-P13/BT19-DUP-LE: m_exec CUSUM (k 2 bps, ARL0 600), lowering only through L8 (>=200 fills, -10% per 7 days), cost_model_version bump with no pooling; keys learn.calib.lower_min_fills, lower_max_step, lower_period_days** (plan 1268-1269, 1271, 1274 (last three keys)) -> **SIMPLIFY**
- Why: This duplicates the learning plan: the m_exec CUSUM is LE6 exec_watch (5.3), L8 lowering is the 5.5 L8 row, and the version bump is LE6. Its keys are LE6's learn.exec.*. Two copies of the same rule with separate keys could drift apart.
- Change: BT19 computes residuals and the haircut only. It calls LE6's exec_step and the L8 lowering gate, and registers no learn.calib.lower_* keys; keep learn.calib.min_fills 30 if LE has no equivalent. The M13-03 mutant (cost lowered without L8) stays and targets the shared gate.
- Protection that remains: The same 200-fill, -10%-per-7-days limit, enforced in one place; versions never pooled.
- Evidence: learning-design PLAN 463-465 (m_exec CUSUM k 2 bps, ARL0 600), 528 (L8: 200 fills, CS bound, -10% per 7 days), 730 (learn.exec.slip_k_bps, learn.exec.arl0, owner LE6), 1191 (cost_model_version, no pooling).

**BT-P13/BT20-SHADOW: Shadow engine = LP LE9 (SH-1..SH-5, thinning, HYPOTHETICAL, no order, zero non-GET, loop-lag pause, caps) plus FM2 STRESS both sides and FORWARD_ONLY specs** (plan 1280-1291) -> **SIMPLIFY**
- Why: DUPLICATE OF LE9. BT20 says 'as LP LE9' and 'LE9 unchanged', and H-7 says LE9 is implemented as BT20. Two plan entries describe one engine.
- Change: One task, one implementation. LE9's text is authoritative and BT20 adds only FM2 STRESS on both sides of every pair, FORWARD_ONLY evidence collection and the SI21 shadow twins (P12 AMENDMENT 2). Mark LE9 in the learning plan as delivered by BT20. Keep the LE9 tests and the three mutants once.
- Protection that remains: Shadow sends no order and holds no reservation (transport spy); HYPOTHETICAL rows never reach a balance or a LIVE gate; the loop-lag pause protects trading performance on the router.
- Evidence: learning-design PLAN 1272-1301 (LE9). Plan 4.6 H-7 (line ~584), P12 AMENDMENT 2 (line ~1534). No src/trader/learn/shadow/ on origin/main.

**BT-P13/BT20-PRECOND: Precondition: router benchmark P3 recorded (bar-steps per core, VenueCore cost, nice/SCHED_IDLE honoured, memory); 'arm64 (CPU budget)'** (plan 1280, 1290; LE9 precondition at learning-design PLAN 1274-1278) -> **SIMPLIFY**
- Why: The router CPU factor was already measured (P10 AMENDMENT 1; lane D F01 says it is settled), and 'arm64' means an emulation leg, which the standing changes drop.
- Change: Reuse the P10 AMENDMENT 1 benchmark. Measure natively on the router through --target only what is missing: VenueCore fill cost per primitive, whether nice/SCHED_IDLE are honoured in the container, and the shadow CPU at the caps. No arm64 emulation leg.
- Protection that remains: A measured CPU budget for shadow on the router before it runs in production.
- Evidence: Plan section 10 verification F01 (line ~1546): 'settled by AMENDMENT 1's router benchmark (5.0-6.3x decode, 9-15x WS receive)'.

**BT-P13/BT21-EVIDENCE: PaperEvidence: episodes and n_eff per lineage; books never pooled; HYPOTHETICAL never counted as paper trades** (plan 1296 (evidence.py), 1301) -> **SIMPLIFY**
- Why: LE4 already writes episode observations (learn_obs, 5.2) with the LE1 n_eff kernel, refuses cross-book aggregation and keeps CF rows out of gate views. A second episode store would duplicate it.
- Change: PaperEvidence becomes a read view over LE4 learn_obs (book PAPER) using LE1 n_eff and the e-process, with no separate episode table. Reuse LE4's cross-book and CF-exclusion tests and keep the M13-06 mutant.
- Protection that remains: Books never pooled; hypothetical rows never counted (honest out-of-sample evidence).
- Evidence: learning-design PLAN 1083-1104 (LE4 learn_obs, 'Cross-book aggregation refused', 'CF rows never appear in a gate snapshot view'). LE1 learn_stats on origin/claude/le1-le2 (PR44), not merged.

**BT-P13/BT21-READINESS: GoLiveReadiness lock (>=30 paper days, LCB95, DD, incidents, recon clean 7 days, fill-realism floors); keys promo.golive.*; verb golive.readiness** (plan 1296 (readiness.py), 1298 (golive.readiness), 1303-1311, 1324) -> **OBSOLETE**
- Why: P12 AMENDMENT 1 (user, 'Live from the first day, learning as we go') removed the minimum paper period and the readiness floors as GO LIVE preconditions, and kept readiness only as an informational page. At GO LIVE the recon must be clean NOW, which golive_package already checks.
- Change: No lock, no live.go hook, and no promo.golive.* keys (min_paper_days and recon_clean_days were removed explicitly). The informational 'measured so far' figures become one section of paper.report. The 4.4 fill-realism criteria move to BT19 as the condition for the CALIBRATED_PRELIVE label.
- Protection that remains: Recon must be MATCH at the press (press_blockers). The phase_gate lock 1..19, hard limits and the per-version PaperGate all stay.
- Evidence: Plan AMENDMENT 1 (lines ~1525-1528); readme-answers row 197; origin/main src/trader/sys/control/golive_package.py docstring ('press_blockers ... recon not MATCH').

**BT-P13/BT21-LIVEGO-HOOK: live.go precondition hook: LIVE_LOCKED until phase_gate rows 1..19 AND readiness pass; M§77 screen keeps 8 items and the typed phrase; tests 'readiness never adds a screen line' and 'live.go stays locked with gates missing'; M13-05** (plan 1297, 1312, 1328-1329, 1333 (M13-05)) -> **OBSOLETE**
- Why: The readiness half is gone (AMENDMENT 1), and the typed phrase was removed by the user ('One press of GO LIVE'; RULES-PRECEDENCE M§77). The remainder is already on main: the phase_gate lock, exactly 8 items, and the press on the safe-box page.
- Change: Drop the hook and its two tests; they are covered by the existing golive and live-unreachable tests. Retarget M13-05 to 'a PaperGate FAIL still reports the version LIVE-eligible'. The stage-skip enforcement stays with Phase 16 (stage_skips_succeeded = 0).
- Protection that remains: GO LIVE refused until phase_gate 1..19 pass; 8 items only; a per-version paper gate before the first live order (Phase 16 reads PaperGate).
- Evidence: origin/main src/trader/sys/control/golive_package.py (GOLIVE_ITEMS = 8, GoLiveLocked via config/phase_gate.live_lock_open, 'there is no typed phrase'), tests/unit/control/test_golive_package.py, tests/security/test_live_unreachable.py; readme-answers row 201.

**BT-P13/BT21-LADDER: Live ladder proposal (CONTROLLED LIVE at E_base = min(E, 10%), steps 0.25/0.50/1.00 after >=45 days and 100 trades, etc.); keys promo.live.*; verb live.ladder.proposal; test 'ladder only proposes'; mutant 'ladder writes the limit'** (plan 1298 (live.ladder.proposal), 1313-1319, 1325, 1330, 1333 (last mutant)) -> **DECIDED**
- USER 2026-11-26: LIVE-CAPITAL-LADDER-AUTO-20261126: keep the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps down at once and restarts at 10% after a drawdown; below 1,000 USD the full balance is traded (row 186). The AI policy may still set a smaller share (TIGHTEN), never a larger one. This supersedes the 'full share' reading of ONE-LIVE-RUNG-20261113 for the capital share; FIRST-LIVE-EVIDENCE-20261113's per-version gates are unchanged. Drop the 'proposal' semantics; keep the promo.live.ladder keys and the live.ladder.freeze/step_down/unfreeze verbs that P17 FN4 consumes.
- Why: The user's decisions conflict. Row 174 (Q15 ladder) and rows 200-201 (automatic ladder) keep a 10/25/50/100 ladder. Row 186 drops it for accounts below 1,000 USD. The later FIRST-LIVE-EVIDENCE-20261113 ('removes only the reduced-allocation tier') and ONE-LIVE-RUNG-20261113 ('one live rung with the full share') read as no capital ladder. Recommended default: follow the latest decisions and drop the ladder from BT21.
- Change: Recommended default: remove the ladder proposal, the promo.live.* keys, the live.ladder.proposal verb, its test and its mutant. Per-strategy probation at half size stays with its owners (P4 m_state, learning plan S3 PROBATION). If he keeps the ladder, it is automatic (code criteria plus no objection from the brains, steps down immediate), not a proposal.
- Protection that remains: Every hard limit, the drawdown flatten and the 30% stop, probation at half size for new strategies, and the AI policy's power to set a smaller share only (ONE-LIVE-RUNG).
- Evidence: readme-answers origin/main rows 174, 186, 200, 201, and line 2041 ONE-LIVE-RUNG-20261113 / 2040 FIRST-LIVE-EVIDENCE-20261113. P4 key on main: src/trader/config/keys.py:1736 risk.limits.controlled_live_capital_fraction default 0.10.
- SKEPTIC CORRECTION (NEEDS_USER -> NEEDS_USER): NEEDS_USER is right, but the recommended default ('the latest decisions read as no ladder; drop it') does not hold. On 2026-11-26, later than ONE-LIVE-RUNG-20261113, the user approved every P17 verdict (PLAN-SIMPLIFY-P17-P20-APPROVED-20261126). That includes P17/FN4-LADDER KEEP: the verbs live.ladder.freeze, step_down and unfreeze for 'the 10/25/50/100% real-money ladder' (SIMPLIFY-PROPOSAL-20261126.md:762, :779 'keep both'). FN4 needs P12 BT21 and the promo.live.ladder keys (p17 PLAN 956, 580). The same proposal left HX3/Q7 ('does ONE-LIVE-RUNG remove the capital ladder') open (line 1013). Dropping the ladder from BT21 would break an approved P17 item and loosen a capital limit, which is a KEEP item. Safer default: keep the ladder AUTOMATIC (rows 200/201, AMENDMENT 1 line 1531: code criteria plus no brain objection, steps down immediately, restart at 10% after a drawdown) and drop the 'proposal' semantics. Row 186 still applies: below 1,000 USD the full balance is traded (his ~200 USD accounts). Ask ONE question covering BT21, P17 FN4 and the P4 key risk.limits.controlled_live_capital_fraction (keys.py:1736).

**BT-P13/BT21-LADDER-TAP: He applies each ladder step with one tap that writes the HUMAN row of controlled_live_capital_fraction** (plan 1320) -> **OBSOLETE**
- Why: Overtaken by the automatic ladder decision: no tap per step, pre-authorised once at GO LIVE (readme rows 200-201; P12 AMENDMENT 1 'Q15 LADDER IS AUTOMATIC'). Whatever the BT21-LADDER answer, the per-step tap is gone.
- Change: Delete the tap. Demotion stays immediate wherever the allocation lives.
- Protection that remains: Immediate demotion, hard limits, and the human-only stops.
- Evidence: Plan AMENDMENT 1 (line ~1531); readme-answers rows 200, 201.

**BT-P13/BT21-TWIN: PAPER twin after GO LIVE (HO13-05; book in the ti_ hash); test 'twin ids never collide'** (plan 1299, 1331) -> **SIMPLIFY**
- Why: Client ids already hash the book letter, so twins cannot collide. Only the twin flow is new, and LE9 SH-1 ('the champion twin, book trades re-marked with the paper fill model') would be a second twin of the same live trade.
- Change: Keep one twin source, the HO13-05 PAPER twin; SH-1 in BT20/LE9 reads its fills for pairing instead of re-marking separately. The collision test is already done: cite tests/unit/execution/test_ids.py and keep twin_collisions = 0 as an evidence row.
- Protection that remains: The twin is the reference for CALIBRATED_LIVE and L8 cost lowering (BT19); ids are collision-free across books.
- Evidence: origin/main src/trader_domain/exec_ids.py:47-52 and 125-164 (BookLetter in the client_id hash), tests/unit/execution/test_ids.py:169-183 (PAPER vs LIVE hash-bound). P5 PLAN 1868 (HO13-05). learning-design PLAN 1285 (SH-1).

**BT-P13/BT22-ZERO-WRITES: tests/security/test_paper_zero_writes.py: zero non-GET over a paper, shadow and calibration session; /fapi/v1/order/test refused by name; exit keys paper_non_get_requests = 0, shadow_order_creating_requests = 0** (plan 1340, 1345-1346, 1353 (transport spy)) -> **SIMPLIFY**
- Why: This is a real protection and the README Phase 13 exit, but two parts already exist: core has no write target (the safe box is the only writer), and /order/test is already a forbidden path in the static rule.
- Change: Keep one runtime transport-spy session over paper, shadow and calibration that asserts zero non-GET and zero non-allowlisted requests. Map README's shadow_non_allowlisted_requests = 0 onto it. Drop the new 'order/test by name' work and cite the existing static rule.
- Protection that remains: No order-creating request can leave paper, shadow or calibration.
- Evidence: origin/main tests/architecture/rules/exec_static.py:504 (path ending /order/test forbidden), tests/security/test_write_path_confinement.py; README phase 13 row (docs/README.md line ~233).

**BT-P13/BT22-PUMP-REPORT: Pump catch-rate report completeness (row 143 fields; 5 ms counterfactual labelled ESTIMATE)** (plan 1342) -> **SIMPLIFY**
- Why: An honest report of what the router's latency can catch (row 143), labelled ESTIMATE. It is cheap.
- Change: None. It depends on Phase 10 pump records.
- Protection that remains: An honest, labelled latency counterfactual.
- Evidence: Plan 4.4 latency table (TOKYO 0.005 s counterfactual), row 143.
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): Mostly a duplicate of P10 OP14 (p10 PLAN 1855-1897), which builds the catch-rate views per tier and lineage, the per-move records with complete timestamps (test O-1), MissReason, PathLabeller and the 5 ms counterfactual labelled ESTIMATE (test O-3, 'labelled ESTIMATE forever', line 2433). Phase 13's own part is only that paper-traded pump records carry their FillAudit send and fill times and their slippage. Keep one join test for that and cite OP14 O-1/O-3 as evidence rows. No protection is lost. Row 143 in the plan is readme line 166 on main.

**BT-P13/BT22-EXITKEYS-OTHER: Exit keys twin_collisions = 0, gap_replay goldens green, calibration labels on every paper row, readiness computed, void soak absent** (plan 1348-1352) -> **SIMPLIFY**
- Why: Twin collisions and gap replay are already proven elsewhere (exec_ids tests; P5 E15). 'Readiness computed' falls with BT21-READINESS. Calibration labels and the absent soak stay.
- Change: twin_collisions and gap_replay become evidence rows citing the existing tests, with no new campaign. Drop 'readiness computed'. Keep the calibration-label check and a one-line 'no paper_soak_days gate' check (the soak is void per RULES-PRECEDENCE and plan C15).
- Protection that remains: Labels on every paper row; no reinstated soak gate.
- Evidence: origin/main tests/unit/execution/test_ids.py:169-183, tests/unit/paper/test_gap_replay.py; plan C15 (line ~244).

**BT-P13/BT22-SESSION: 24-hour virtual-clock paper session with faults (rate 0.002) and restarts** (plan 1353) -> **SIMPLIFY**
- Why: The fault and restart coverage DUPLICATES PHASE 5: the paper fault rate, the SimExchange RC 9.1 faults and E19 campaigns, plus PR216's native restart/recovery path. A 24 h virtual session mostly replays it.
- Change: One shorter virtual-clock session that exercises each new Phase 13 path at least once: FM2 BASE and STRESS fills, the queue, a STRESS funding boundary, shadow thinning, a calibration update, and one restart with gap replay. Cite P5's restart and fault campaigns as reused evidence.
- Protection that remains: The new paper and shadow paths are proven under faults and a restart; P5 keeps the full recovery coverage.
- Evidence: origin/main src/trader/adapters/paper/settings.py:53 (fault_rate), tests/unit/paper/test_restart.py; P5 E19 campaigns (plan 4.3 line ~400); native path on origin/claude/p5-path-merge (PR216), not merged.

**BT-P13/BT17-22-ACCEPT-LEGS: Acceptance legs: 'arm64' for BT17, BT18, BT20 and BT22, and 'container' for BT22; gate per task** (plan 1219, 1233, 1236, 1258, 1280, 1290, 1334, 1337, 1355) -> **SIMPLIFY**
- Why: These are the standing changes of the approved P17-P20 revision: no emulated arm64 or container legs, and the whole gate runs only in the final train. Phase 13 changes no image, so it needs no container leg.
- Change: Per task: the pre-gate plus import-graph focused legs with a receipt. Native router runs through the closed --target selector only for router-specific measurements (BT17 latency, BT20 CPU budget). ONE x86 whole gate plus ONE router A/B run in the final train, on the same frozen commit. No container leg.
- Protection that remains: Real native router results where hardware matters; one whole gate before merge.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 (p17-design PLAN 2128-2130, rows CROSS/GATE-PER-TASK, GATE-C-CONTAINER); APPROVED P7 REVISION P7-S4/S5 (brain-design PLAN 1887); readme PLAN-SIMPLIFY-P17-P20-APPROVED-20261126.

**BT-P13/BT17-22-MUTATIONS: Mutation lists per task and 'the full M13 list' rerun in BT22** (plan 1232, 1257, 1276, 1289, 1333, 1354) -> **SIMPLIFY**
- Why: Standing change (lesson 46; CROSS/GATE-MUTATION): each mutant runs once on x86. Rerunning the whole list in BT22 repeats passed work.
- Change: Each mutant runs once on x86 when its task lands. BT22 reruns only mutants whose subject, killing test, affected set or refusal path changed. The restore is verified by clean-tree identity, not a gate rerun. Mutants of removed items are dropped (ladder writes limit, read-RTT kept if moot, M13-09 owned by P5).
- Protection that remains: Every remaining real protection keeps a killing test.
- Evidence: p17-design PLAN AMENDMENT rows CROSS/GATE-MUTATION and V17-TWICE.

**BT-P13/BT21-OBSERVE-SHADOW-GATES: OBSERVE and SHADOW per-version gates / README 'SHADOW validation path'** (plan 21 (OBSERVE/SHADOW modes void), 773 (books removed from AR-P-13), 1293-1302 (BT21 builds only PaperGate); README phase 13 row (docs/README.md ~228)) -> **DECIDED**
- USER 2026-11-26: FIRST-LIVE-EVIDENCE-20261113 binds: BT21 gains the OBSERVE and SHADOW per-version gate evidence beside PaperGate, built on the BT20 shadow engine (LE9 spec) and the learning S0-S1 stages, so no version reaches its first real-money order without OBSERVE, PAPER and SHADOW.
- Why: The plan voided OBSERVE and SHADOW before FIRST-LIVE-EVIDENCE-20261113 (readme line 2040), which requires every version to pass 'the OBSERVE, PAPER and SHADOW gates under the policy before its first real-money order' (no upward stage skip). The README Phase 13 row still lists the OBSERVE/PAPER/SHADOW books and a 'SHADOW validation path'. No BT17-BT22 item produces the SHADOW-gate evidence or an OBSERVE stage; BT21 gate.py builds only PaperGate. The draft raised this only as an open question, without a verdict.
- Added by the skeptic (missed by the draft).

**BT-P13/BT22-SHADOW-REAL-POSITION: README Phase 13 scenario: a version in SHADOW with a real position may send only reduce-only or protective requests and cancels by id** (plan README phase 13 row (docs/README.md ~228); plan 773-775 (AR-P-13 rows amended, allow-list re-targeted); no BT task carries it) -> **DECIDED**
- USER 2026-11-26: Real-money protection kept as a Phase 13 exit test: a version in SHADOW that still holds a real position sends only reduce-only or protective requests. The phase owner cites the existing P4 reduce_only_valid / P11 test that covers it, or adds that one test.
- Why: This is a real-money protection (a demoted version that still holds a live position must never add exposure), and it appears in the README Phase 13 exit. The plan's re-targeting of AR-P-13 to 'paper zero non-GET' covers sessions with no real position, not this scenario. It may already be covered by P4 reduce_only_valid (plan 400) and P11 position management, but nothing in BT17-BT22 cites that. Settle it by checking that coverage.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| BT-P13/BT17-LATVERSION: Latency distributions versioned weekly into latency_model_version | KEEP | An honest cost label: results of different model versions are never pooled (S8, LR-18). |
| BT-P13/BT18-FM2: FM2 at T2 on the live book, queue model on live prints (nq), BASE and STRESS on every fill | KEEP | Honest costs, a baseline KEEP for learning and backtesting. STRESS for gates is a user decision (row 174, Q10). One fill model across BACKTEST, PAPER and shadow keeps paper results comparable. |
| BT-P13/BT18-FILLAUDIT-MIGRATION: FillAudit rows; v2 columns of paper_fill; v1 rows keep fill_model_version 1; v1-to-v2 migr | KEEP | Durable, versioned fill provenance, needed for calibration and for never pooling model versions. |
| BT-P13/BT18-AUTHORITY-LABEL: Label UNCALIBRATED until BT19; BR AMENDMENT 4 authority rule (PAPER as LIVE) | KEEP | Honest labels (M§83). 'Nothing trades without the brains' applies in PAPER (user rows 149-150, C4), and AI health gates PAPER entries too (AI-HEALTH-PRODUCER-20261121). |
| BT-P13/BT19-CALIB: FillCalibrator: buckets, residual e in bps, UCB95 haircut from 30 fills raised at once, ma | KEEP | Honest costs plus a limit on what the bot may change by itself (raises at once, never lowers without evidence): baseline KEEP items. Not reading his manual fills (LP Q6) and never writing risk.limits are real limits. |
| BT-P13/BT21-PAPERGATE: PaperGate (4.5 PAPER forward via the LE1 kernel, e-LOND alpha 0.05 per 90-day epoch); keys | KEEP | Out-of-sample validation is a baseline KEEP. FIRST-LIVE-EVIDENCE-20261113 makes the per-version PAPER gate binding before the first real-money order, and Q12 (e-LOND) was approved (row 174). |
| BT-P13/BT21-VERBS-DISPLAY: AdminApi read verbs paper.report and paper.gate.status; R, bps and counts only; M13-04; Mu | KEEP | The user's rule that a simulated balance is never shown (row 135 and row 157 'no simulated balance shown'), and the rule that nothing in Phase 13 writes hard limits. |
| BT-P13/BT22-SEPARATION: tests/integration/paper/test_separation.py; exit key paper_to_account_paths = 0; portal re | KEEP | Book separation and never showing paper as his balance (row 135 and row 157) are real user rules. |
| BT-P13/BT22-REPORT: docs/evidence/phase-13/report.md | KEEP | Phase evidence is required for phase closure (AGENTS section 2; COMPONENT-PHASE-EXIT). |
| BT-P13/BT22-USER-CHECK: User acceptance: he opens the Lab and Validation pages and sees the hypothetical labels | KEEP | A cheap user-visible check of the 'hypothetical' and 'never a balance' rules. |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- BT21-LADDER (NEEDS_USER): the user's decisions conflict. Rows 174 and 200-201 keep the automatic 10/25/50/100 ladder, while ONE-LIVE-RUNG-20261113 ('one live rung with the full share') and FIRST-LIVE-EVIDENCE-20261113 ('removes only the reduced-allocation tier') read as no capital ladder. Recommended default: drop the ladder from BT21. If dropped, the P4 owner must reconcile risk.limits.controlled_live_capital_fraction (default 0.10, src/trader/config/keys.py:1736, risk_book.py base_equity); that is not Phase 13 work.
- The README Phase 13 row (docs/README.md ~233) still lists OBSERVE, PAPER and SHADOW books in separate tables, plus a SHADOW scenario with a real position (reduce-only or protective requests only). The plan header voids the old OBSERVE/SHADOW modes, yet FIRST-LIVE-EVIDENCE-20261113 requires OBSERVE, PAPER and SHADOW gates per version. No BT17-BT22 item builds an OBSERVE book. Settle whether Phase 10 OBSERVE / LE4 records cover it, or reconcile the README row. No item was added here.
- BT17-PROBE: a one-off router measurement must show whether the RestRttWindow samples (MeteredRest small reads, each on a new connection per transport/constants.py:82) include DNS, TCP and TLS set-up. The answer decides whether the probe module, the TransportSettings flag and MEASURED_WRITE_PATH are needed. The write path's extra safe-box hop also needs a measured figure from P5/SI8 evidence.
- Phase 13 has no dedicated router test target yet (ROUTER-PHASE-DEDICATED-TARGETS-20261124 maps only phases 5, 6 and 7). Its native BT17 and BT20 measurements need one assigned when the phase starts.
- The BT21-TWIN and BT20 SH-1 merge needs the LE9 text in .cache/learning-design/PLAN.md marked 'delivered by BT20, SH-1 reads the HO13-05 PAPER twin' in the same plan revision, so the two plans do not both build it.

## Section 6 header and Phase 12 tasks BT0-BT16 (plan lines 723-1218)

Lines 723-1218 cover the Section 6 header, the 6.0 slotting, and the Phase 12 tasks BT0-BT16: guardrails, the lab vocabulary, data import, the recorder, the universe, the validation statistics, the trial ledger, the cost, latency and fill models, replay with look-ahead guards, the runner, the validation pipeline and LAB gate, the SIMULATION rung, the lab APIs and the acceptance workload. Nothing past the skeleton is on origin/main (src/trader_lab/__init__.py only). Most L0 pieces of BT0-BT13 exist only on origin/claude/p12-lane 4daa53a186 and the r5 branches, all unmerged, and the lane's pre-gate was RED on 2026-11-17. All the real protections stay: no look-ahead, point-in-time universe and survivorship, honest STRESS costs and FM2 fills, walk-forward/CPCV/DSR/PBO with every trial counted, the same decision code, the rerun hash, and no exchange or network access from the lab. The cuts are of four kinds. First, duplicate re-verification of our own outputs: core recomputing the bundle's DSR/PBO, the trial-ledger hash chain, a per-read sha256 on top of zlib's built-in check, and an oversized self-scanning LAB static rule. Second, work other phases or deployed tools already own: the in-core product recorder and the nightly sync/fetch are now the standalone router recorder, mirror and history worker; BT14's fault pass conditions are P5 E19; the H-5 admissions are already on main; tool.sock is gone under no-tools brains. Third, emulated arm64 legs and repeated gates and mutations, replaced by the approved P17-P20 standing form. Fourth, research-family runs used as phase exit gates, which goes to the user.

Final verdicts: ALREADY_DONE 1, DECIDED 2, KEEP 20, OBSOLETE 2, REMOVE 1, SIMPLIFY 17

### Items that change the plan (approved)

**BT-P12/6-HDR: Section 6 header: every task leaves the whole gate GREEN** (plan 723 (and 778, 800, 820, 838, 869, 902, 926, 954, 987, 1017, 1052, 1076, 1105, 1141, 1160, 1173, 1216)) -> **SIMPLIFY**
- Why: A whole gate per task replays passed checks. The approved standing form (SIMPLIFY-P17-P20-20261126, the FINAL TRAIN rule, ROUTER-AND-LAPTOP-TOGETHER-20261121) runs one whole gate in the final train.
- Change: Each BT task gets the mandatory pre-gate, then its import-graph focused legs (full leg B, plus the leg-A subset where encoding or file I/O is touched, plus tests/architecture and tests/hardening when named), with a source receipt. Phase 12 gets ONE serial x86 whole gate and ONE native router A/B run on the same frozen commit in the final train.
- Protection that remains: Every test still runs before merge, on exact source identity, with receipts. All real checks of each task are unchanged.
- Evidence: AGENTS.md FINAL TRAIN and PRE-GATE rules; readme-answers LEGENDARY-HOME-ROUTER-20261120 (1) and ROUTER-AND-LAPTOP-TOGETHER-20261121; .cache/p17-design/PLAN.md:2128-2130 (standing changes) and CROSS/GATE-PER-TASK.

**BT-P12/6-X-ARM64: 'arm64' acceptance legs (ARM64_SPOT_TESTS appends) in BT1, BT2, BT4, BT5, BT7, BT8, BT10, BT11, BT14** (plan 800, 820, 841, 867-869, 872, 902, 929, 954, 957, 985-987, 1020, 1052, 1055, 1074-1076, 1144, 1160) -> **SIMPLIFY**
- Why: The emulated `linux_gate.py arm64` leg is forbidden ('NEVER run emulated arm64 tests on the laptop'). The approved P17-P20 standing change replaces it with native router runs through the closed --target selector.
- Change: Drop the arm64 leg and the ARM64_SPOT_TESTS appends. Only router-specific checks run natively via `scripts/linux_gate.py router-pytest --target <the phase's test container>`, once in the final train unless the task's subject is router timing or memory. These checks are: the seal and golden determinism sample (BT1/BT7/BT10, the same run as the rerun_hash_equal native sample), the BT11 RLIMIT_AS full-year memory test, and BT5 importer file I/O. BT2, BT8 and BT14 need no native leg beyond the final train. The BT4 and BT8 kill tests are replaced (see BT4 and BT8-e).
- Protection that remains: Cross-architecture determinism and router memory and I/O bounds are still proven on the real CCR2116 hardware, not under emulation.
- Evidence: AGENTS.md 'Testing on the router'; .cache/p17-design/PLAN.md:2130 standing change; readme-answers ROUTER-THREE-CONTAINER-CAPACITY-20261124.

**BT-P12/6-X-MUT: Per-task mutation runs and 'the full M12 list (hardening re-runs it)'** (plan 777, 799, 819, 837, 868, 901, 925, 953, 986, 1016, 1045-1051, 1075, 1104, 1140, 1159, 1172, 1213, 1215) -> **SIMPLIFY**
- Why: Re-running every killed mutant in hardening repeats passed work with no changed input (lesson 46, the approved CROSS/GATE-MUTATION form).
- Change: Each listed mutant runs once on x86 when its task lands, and the killing test is recorded. A mutant is re-run only when its subject file, killing test, import-graph affected set or refusal path has changed. Hardening re-runs only those mutants. The restore after a mutant is checked by clean-tree identity, not by a gate re-run. The exit key 'mutation survivors = 0' stays, judged on the recorded kills.
- Protection that remains: Every mutant (look-ahead, cost, fill, ledger, authority) must still be killed, with zero survivors.
- Evidence: .cache/p17-design/PLAN.md:2130 and CROSS/GATE-MUTATION; AGENTS.md lesson 46.

**BT-P12/6.0-EARLY: Early slots (BT0-3, BT5, BT7; BT4 after LX L11 with the temporary recorder until then)** (plan 728-730) -> **SIMPLIFY**
- Why: The 'temporary recorder until core runs on the router' premise is overtaken. The standalone recorder on trader-vps is now the product recorder (PUBLIC-RECORDER-RAW-CLOCK-20261124, AUTOSTART-SERVICES-20261123).
- Change: Keep the early slots for BT0, BT1, BT2, BT3, BT5 and BT7 (their L0 parts already sit on origin/claude/p12-lane). Delete the BT4 slot sentence and point BT4 to its simplified form (see BT4).
- Protection that remains: Recording continues without interruption through the deployed recorders. Phase order is unchanged.
- Evidence: origin/claude/p12-lane 4daa53a186 (not merged): replay_events.py, bar_chunk.py, tape_import.py, importer.py, lab_stats.py. readme-answers AUTOSTART-SERVICES-20261123 and PUBLIC-RECORDER-RAW-CLOCK-20261124.

**BT-P12/6.0-DEPS: Serial dependency table** (plan 731-742) -> **SIMPLIFY**
- Why: Several prerequisites are delivered or superseded.
- Change: Mark these rows. BT16: the user's Stage 1 yes is GIVEN (readme row 175, 2026-10-15). BT12: H-5 is DELIVERED (risk_inputs.py) and the first part of H-1 is delivered (risk_reservations.py); H-2 and the H-3 available_ns/prefix-invariance part remain. BT15: needs P5 E17 (AdminApi) only, not E18 tool.sock. BT9: needs the recorder's spread and depth feeds (BT4 simplified) instead of 'BT4 formats'. BT14: reuses the P5 E19 harness. The BT17-BT22 rows are not in this part.
- Protection that remains: Every real dependency is still waited for.
- Evidence: origin/main src/trader_domain/risk_inputs.py:1782-1810 (liquidity_input_admissible, authority_admissible, 'hand-off H-5'); risk_reservations.py:1-3 ('the first part of H-1'); no protection_for in exec_plan.py; readme-answers row 175.

**BT-P12/6.0-P2: Parallel now P2: Stage 1 manifest for his approval** (plan 746) -> **OBSOLETE**
- Why: The approval was given and Stage 1 started on 2026-10-15. Later decisions approve all free history.
- Change: Delete P2. The mirror's manifest under /history/archive/manifests/ is the import input of BT5.
- Protection that remains: Downloads use official public archives only, verified against .CHECKSUM.
- Evidence: origin/main docs/spec/readme-answers.md:175 ('download what you need', Stage 1 started with mirror.py); MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124.

**BT-P12/6.0-P3: Parallel now P3: router benchmark kit** (plan 747) -> **SIMPLIFY**
- Why: The CPU factor (F01, by the P10 AMENDMENT 1 benchmark) and container capacity are already measured.
- Change: Drop the CPU-factor and capacity parts. Measure the remaining facts (bars/s per core, VenueCore cost, nice/SCHED_IDLE F27, memory F04) natively on the test container at the task that consumes each one (BT8 job pacing, BT11 replay throughput, BT20).
- Protection that remains: NO GUESSING: every router number is still measured before use.
- Evidence: PLAN.md:1545 (F01 settled), 1546 (F04), 1555 (F27); readme-answers ROUTER-THREE-CONTAINER-CAPACITY-20261124.

**BT-P12/6.0-P5: Parallel now P5: send H-1..H-10 to their owners** (plan 749 (table 576-585)) -> **SIMPLIFY**
- Why: Most hand-offs are delivered or superseded, and one owner (Codex) now holds the P5-P20 code.
- Change: Status of each hand-off. H-5: done. H-1: first part done. H-3: plan_eval, plan_vocab, regime_v1 and scan_features are on main, while available_ns and prefix invariance are still open (F44). H-8: superseded by the standalone recorder. H-10: moved to P19 FN29-REC (approved: one kill-and-restart per tool). H-9: P17 read pages. H-7: applied in the learning-plan revision. The remaining H-2, H-4 and H-6 become dependency checks in the BT10, BT12 and BT17 claims, not separate messages.
- Protection that remains: The same decision code (protection_for, VenueCore FM2) is still required before BT10 and BT12.
- Evidence: origin/main risk_inputs.py:1782-1810, risk_reservations.py:1-3, plan_eval.py, plan_vocab.py, regime_v1.py, scan_features.py; .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md P19/FN29-REC; AGENTS.md section 2 (Phases 9-20 Codex).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Two hand-off statuses are wrong. H-8 is NOT superseded for the hub. origin/main src/trader_domain/market_ports.py:311 still counts aggTrade and forceOrder as unread UnknownEvent, and plan_vocab.py:57-58 says the hot-aggTrade forms need OP4's AggTradeEvent. The live aggTrade route is still needed by Phase 10 and by BT17's paper queue model; only the BT4 recording use of H-8 is superseded. H-10 is split: the lab uid is P18 FN18-d (approved KEEP, uid 1005 lab, .cache/p17-design/PLAN.md:436); the recorder/mirror kill test is P19 FN29-REC; the importer's crash case stays a BT5 unit test. The rest of the draft's statuses hold.

**BT-P12/BT0-b: BT0 LAB-1/3/5/6 static rules and the rule-removal mutants** (plan 766-770, 777) -> **SIMPLIFY**
- Why: The lane version is a 1,197-line AST scanner with a 1,922-line test. It traces import receivers, aliases, compression, TarFile and archive-extract writes in our own code, which amounts to the program policing itself. The real protections come from elsewhere: OS isolation (uid lab, no DB, SW-4), the rerun-hash determinism test and shell equivalence.
- Change: Make each rule a small direct scan with one violating fixture. LAB-1: a fixed banned list (random, secrets, uuid, hash(), id(), math.exp/log/pow/erf, statistics.NormalDist, numpy) in the sealed modules. LAB-3: no def/class with an L0 kernel name. LAB-5: no 'bench.' key read. LAB-6: open()/write calls only in bundle.py. Drop the receiver and alias tracing. Drop the 'remove each contract / drop LAB-3 / drop LAB-5' mutants, because each violating fixture is already the kill. Keep 'widen PHASE_12_GRANTS'.
- Protection that remains: Determinism is still proven by rerun_hash_equal and the RunSeal PYTHONHASHSEED test. The lab still cannot write core data (uid lab, SW-4). The same-code rule holds through LAB-3 and shell equivalence (BT12). bench is never read (LAB-5 plus P4 INV-17).
- Evidence: origin/claude/p12-lane: tests/architecture/rules/lab_static.py (1197 lines), tests/architecture/test_lab_static.py (1922 lines); commits on p12-lab-static-r1d/r4b ('LAB-6 judges writes through an imported receiver', '...TarFile writes'); readme-answers SIMPLIFY-SELF-TAMPER-FENCES-20261119, LEGENDARY-HOME-ROUTER-20261120.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Cutting the 1197-line scanner (origin/claude/p12-lane tests/architecture/rules/lab_static.py) is right, but the draft's LAB-1 list drops three S6 items that protect cross-machine determinism (router vs laptop rerun hash): 'set iteration in output paths' and 'unsorted directory listings' (both literal S6 text, PLAN 698), and float `**` (libm pow, the same reason math.pow is banned). It also drops the refusal of importlib/__import__/eval/exec in trader_lab. That refusal is the only thing stopping a dynamic import from bypassing AR-P-12-LAB-NONET; uid lab shares trader-vps's port-only egress (approved P18/FN22-b), so the static contract plus the transport spy are the no-network protection. Keep the direct forms of every S6 item, plus the dynamic-import/eval refusal, each with one violating fixture. Drop the receiver, alias and value tracing and the closed math/statistics member census beyond the S6 names. Dropping the remove-contract mutants is fine.

**BT-P12/BT3: BT3 tape import and the temporary recorder's format** (plan 823-839) -> **SIMPLIFY**
- Why: The recorder is no longer temporary. The standalone recorders on trader-vps are the product recorders, so there is no 'temporary versus product' format pair to support.
- Change: Import only the formats the deployed recorders write that a consumer needs. These are /data/tape (tape_recorder.py liquidations and 5m statistics), the verified per-day gzip batches of scripts/public_market_recorder.py (top-50 live aggTrades, Bybit/OKX ratios) and scripts/public_liquidation_recorder.py (Bybit/OKX liquidations). Use one reader per format. Receive time is the recorder's archival receive time.
- Protection that remains: All the rules stay: read-only, closed days only, byte-offset checkpoints, family taken from the payload and never from the folder, dedupe on (s, E, T, z, ap), both rt and E kept, gaps as NO_DATA, the 600 s silence detector as gap labelling, SAMPLE labels, available_ns per C11, and the availability canary.
- Evidence: origin/main scripts/public_market_recorder.py, scripts/public_liquidation_recorder.py; readme-answers PUBLIC-RECORDER-RAW-CLOCK-20261124, AGGTRADES-LIVE-STREAM-20261124, LIQUIDATIONS-FOUR-VENUES-20261125; origin/claude/p12-lane src/trader/labdata/tape_import.py (not merged).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The direction is right, but the format list misses feeds the deployed recorder already writes and later tasks consume. origin/main deploy/router/tape_recorder.py:22-25 writes books/um and books/cm (best bid/ask every 5 min) and depth/um (20 levels every 30 min, DEPTH_LIMIT 20 at line 934), plus funding/bn\|by\|ok snapshots every 5 min (lines 55-58). These are BT9's spread/depth inputs and BT10's funding inputs. Add those readers to the import list. Keep 'family from the payload' because older cm files hold merged USD-M events. Keep every listed import rule.

**BT-P12/BT4: BT4 the product tape recorder (RecorderSink in core)** (plan 841-870) -> **SIMPLIFY**
- Why: Recording now lives in the standalone recorders, which auto-start and are watched by the early monitor. An in-core RecorderSink with hub wiring would be a second recorder. The Q11-approved feeds that BT9 needs for honest costs (spread buckets, depth bands, filter snapshots) are not yet recorded by any deployed recorder.
- Change: Drop the in-core RecorderSink, the composition-root hub wiring, the scope grants, the D19/H-8 core extension and 'liquidations from both hosts' (F11: one fstream /market feed suffices, and liquidations are already taped). Add to the existing standalone recorder only the Q11 feeds measured missing: per-15-min bookTicker spread buckets, the 30-min REST depth band summaries, daily fapi+dapi exchangeInfo filter snapshots, COIN-M 5m statistics (weight 1 per lane D I1), and markPrice@1s for held and shortlisted symbols. Apply the Q3 retention there. Replace the arm64 kill -9 with the recorder's existing verified batch publish plus P19 FN29-REC.
- Protection that remains: first_seen_ns on every row (no look-ahead for 5m statistics), the weight governor under exchange limits, public streams only (no private stream), outages recorded as gaps, and normalised history kept.
- Evidence: origin/main scripts/public_market_recorder.py (only exchangeInfo, aggTrade and ratios; no bookTicker/depth/markPrice); PLAN.md:1574-1575 (F11, I1); PLAN Q11 line 1474; readme-answers PUBLIC-RECORDER-RAW-CLOCK-20261124, AUTOSTART-SERVICES-20261123, MONITOR-ALERT-EARLY-20261124.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Dropping the in-core RecorderSink is right, but the draft's 'measured missing' list is wrong. It cites only scripts/public_market_recorder.py. origin/main deploy/router/tape_recorder.py already records spreads every 5 min for all USD-M/COIN-M contracts and 20-level depth every 30 min, so do not add a !bookTicker stream or a limit-50 rotation unless BT9 measures that 5-min snapshots or 20 levels are not enough for its p50/p90 per 15-min bucket and the 200 bps bands (NO GUESSING). Genuinely missing, and to add: (1) a receive time (rt/first_seen) on the 5m statistics rows: MetricFile.append (tape_recorder.py:785-795) writes raw rows with no receive time, yet the draft lists first_seen as a remaining protection; until it exists AvailabilityPolicy keeps the 900 s default (C11); (2) persisted daily fapi+dapi exchangeInfo snapshots: they are fetched for symbol lists (lines 584, 759) but not stored, and BT6 needs them for PIT filters; (3) COIN-M 5m statistics (dapi, weight 1 per I1); (4) markPrice@1s for held or shortlisted symbols, only if 1m archive mark plus the 5-min premiumIndex snapshots prove insufficient. The retention key learn.tape.retention_days becomes a recorder setting, not a core key; tell the learning plan (H-7).

**BT-P12/BT5: BT5 import plan, fetch and verify** (plan 872-903) -> **SIMPLIFY**
- Why: Fetching is already done by the deployed router mirror (mirror.py, Stage 1 approved and running) and by the daily full-speed history worker. The per-stage approval was given. The night window and bandwidth cap are superseded. 'Delete the zip' contradicts the later decision to keep archives zipped and the history worker's no-deletion rule.
- Change: Keep plan.py and importer.py as an IMPORTER of already-downloaded files into chunks. Drop HttpTransport.fetch_to_file and its contract cases, `lab import fetch`, the SCOPE-URL grants in lab_real_wiring.py, the approved-plan-hash refusal, `lab.import.max_mbps`, `lab.import.window_utc` and `lab.import.max_parallel`. Raw zips stay where the deployed workers keep them; chunks are a derived, rebuildable cache.
- Protection that remains: The importer itself still verifies sha256 against .CHECKSUM, and refuses or labels the mirror's 'ok-no-checksum' files. Also kept: refusal on truncation and mismatch, a MANIFEST row with source sha256 and chunk digest, republished-file handling (new LastModified/sha gives a new row and old chunks stay for old runs), lab disk caps checked before writing, a pause on core loop-lag p99 > 50 ms or hub alarms, and dead months verified by content.
- Evidence: origin/main readme-answers.md:175; HISTORY-DAILY-FULLSPEED-20261125; AGGTRADES-TOP50-20261124 ('kept zipped'); origin/main scripts/public_market_history.py:3 ('no credentials, trading imports or archive deletion'); .cache/p17-design/PLAN.md:206-214 (mirror.py accepts a missing .CHECKSUM); approved P18/FN21-f; origin/claude/p12-lane importer.py:22 (removes the verified zip; not merged).

**BT-P12/BT6-b: BT6 nightly sync of yesterday's daily files (sync.py)** (plan 918 (file 908)) -> **REMOVE**
- Why: It duplicates the deployed mirror's nightly loop and the daily full-speed history worker. The approved P18/FN21-f cut the same product re-implementation.
- Change: Drop sync.py. Apply the LA-1 rules (re-fetch by LastModified, prune daily files only after the monthly file verifies) to the deployed worker. The lab imports what that worker wrote.
- Protection that remains: Archive files are still refreshed daily and verified, and old files are pruned only after the replacement verifies.
- Evidence: readme-answers.md:175 (mirror.py loop nightly sync), HISTORY-DAILY-FULLSPEED-20261125; .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md:581-584 (P18/FN21-f approved); origin/claude/p12-lane labdata/sync.py (not merged).

**BT-P12/BT8-b: BT8 hash-chained trial ledger and 'a tampered row breaks it'** (plan 966 ('chains'), 979) -> **SIMPLIFY**
- Why: The only writer is core's own repo. The lab has no DB (SW-4) and the AI cannot write (G-05). The chain therefore only detects our own code rewriting rows it just wrote, which is self-distrust and re-verification of the same owner's writes.
- Change: Make the trial table append-only: the repo exposes insert only, and failed or aborted trials are inserted too. Keep the 'N is monotone' and 'unregistered refused' tests. Drop the hash chain and the tampered-row test. Tamper evidence for the DB file itself, if wanted, comes from the P18 audit anchor (an audit row per ingest), not a second chain.
- Protection that remains: Every trial is counted (M12-15), no update or delete path exists, and DSR/PBO use the full N.
- Evidence: readme-answers SIMPLIFY-SELF-TAMPER-FENCES-20261119; docs/spec/simplification-baseline.md 'Remove: re-verifying what the same owner just wrote'; approved P18/FN21-b (incremental audit verify).

**BT-P12/BT8-c: BT8 BundleIngest recomputes DSR and PBO with the L0 kernel** (plan 971, 981, 986 ('recompute skipped')) -> **SIMPLIFY**
- Why: The bundle's DSR and PBO were already computed by the same L0 kernel in our own lab worker from the sealed records. Re-running that kernel in core on the same records verifies our own output a second time. The seal check already proves the records are the ones sealed, and the AI cannot supply metrics (G-05).
- Change: Drop the recompute, the test 'recomputation mismatch is refused' and the mutant 'recompute skipped'. Core still computes the ledger-wide DSR_global once, because only core holds the total N; that is not a recompute.
- Protection that remains: Kept: the seal check at the process boundary, trial count = registered grid, DSR_global with the full ledger N, and a gate that reads STRESS.
- Evidence: PLAN.md:969-973; BT15 line 1168 (G-05); baseline 'heavy duplicate verification of our own outputs is not' a protection.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): This is not 'same owner, same job'. The bundle crosses an OS boundary (uid lab -> core), and validating at that boundary is exactly what the baseline keeps. Core holds the registered grid and the ledger N. Mutant M12-14 (DSR over passing trials only, or N=1) is precisely a lab-side orchestration error that only a core-side computation over the full registered N catches; a shared L0 kernel does not prevent passing it the wrong trial set. C8 (PLAN 186) also rests on core computing these. The gate numbers can let a strategy trade LIVE at probation size (AMENDMENT 1), and the cost is tiny. Simplify instead: core computes DSR/PBO ONCE at ingest from the sealed trial records, and the gate uses only core's numbers. The lab need not ship them (or ships them for display only), so there is one computation and no compare-and-refuse step. Replace 'recompute skipped' with the mutant 'gate reads bundle-supplied DSR/PBO'.

**BT-P12/BT8-e: BT8 'a kill -9 during ingest leaves no partial run (arm64)'** (plan 985) -> **SIMPLIFY**
- Why: The ingest is one SQLite transaction, so atomicity is SQLite's guarantee. A container kill loop re-tests SQLite. The approved P19 FN29-K10 analogue replaced such runs with injected-failure unit tests.
- Change: Write one unit test that injects a failure inside the ingest transaction and proves rollback leaves no partial run and that the restart sees nothing. No arm64 or container kill run.
- Protection that remains: Ingest atomicity and durability are still proven.
- Evidence: .cache/p17-design/PLAN.md:2229 (P19/FN29-K10 approved); PLAN.md:972.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Replacing the container kill with injected failures follows approved P19/FN29-K10, but the draft covers only rollback inside the transaction. Crash recovery and idempotence are on the KEEP list. Ingest spans the transaction plus job/bundle-file state, so also inject a failure AFTER commit and BEFORE the job is marked done and the spool file retired. Restart must then neither ingest the bundle twice nor lose it.

**BT-P12/BT11-b: BT11 archive reader re-checks every chunk sha256 against the MANIFEST on every read** (plan 1062, 1075 ('digest check skipped')) -> **SIMPLIFY**
- Why: The chunks are our own files, already verified at import (BT5). zlib's built-in adler32 check (over the same uncompressed bytes) refuses random on-disk corruption on every decompress, and section 4.7 already re-verifies the manifest monthly. A per-read sha256 on top re-verifies our own output on every replay.
- Change: Keep 'read only manifest-listed files', for example with chunk names derived from their digest. Drop the per-read sha256. Rely on the zlib check on every decompress plus the monthly manifest re-verify (line 621). The mutant becomes 'a decompress error is swallowed instead of refused'.
- Protection that remains: Corrupt or unlisted chunks are still refused, on-disk data is re-verified monthly, and RunSeal still cites data_manifest_hash.
- Evidence: PLAN.md:813 (zlib storage), 621 (monthly re-verify), 882 (digest at import); baseline 'validate once at the boundary and reuse'.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft's form weakens a KEEP item. On-disk verification is kept (SIMPLIFY-SELF-TAMPER-FENCES (2)), and RunSeal cites data_manifest_hash. With only zlib's adler32 and a monthly re-verify, a chunk damaged or replaced in between is replayed under a seal that claims the manifest's bytes. The draft also gives no cost measurement (NO GUESSING). Apply the baseline's 'validate once and reuse within the job' instead: check each chunk's digest on its first read in a job, reuse it for later trials of that job, and read only manifest-listed files. The mutant becomes 'first-read digest check skipped'.

**BT-P12/BT12: BT12 BacktestRunner with the same decision code (shell equivalence, Modes R/B, EPHEMERAL, PLAN_REPLAY, Kelly, no martingale)** (plan 1079-1106) -> **SIMPLIFY**
- Why: The H-5 P4 admissions this task was to land are already on origin/main with their tests, and P4 is closed. Everything else is a real protection.
- Change: Drop the file item 'the P4 admissions of H-5 in its L0 modules' and the duplicate checks 'assumed authority on PAPER' and M12-22 (proxy on PAPER or LIVE), which reuse the P4 tests. Add one lab-side test that the runner sets LIQUIDITY_PROXY and LAB_ASSUMED_ARMED only on BACKTEST, with labels. Keep shell equivalence, Modes R and B, the fast budget, PLAN_REPLAY never after valid_until, KELLY_NO_EDGE, INV_NO_MARTINGALE, and M12-23/28/29/30.
- Protection that remains: The backtest runs the live decision code. PAPER and LIVE still refuse a proxy or assumed authority (P4 code). No sizing on future equity, no Risk Engine bypass.
- Evidence: origin/main src/trader_domain/risk_inputs.py:1782-1810, risk_evaluate.py:1519/1584/1706; tests/unit/risk/test_r9_contracts.py:130,162 and test_engine_gate_properties.py:414 (LAB_ASSUMED_ARMED); baseline 'Phases 1-4 closed'.

**BT-P12/BT14: BT14 the SIMULATION rung (faulted campaigns on real ExecEngine/Guard/OMS/Recon, sim parity)** (plan 1144-1161) -> **SIMPLIFY**
- Why: Its fault pass conditions (no duplicate order, protect first, no unprotected position past the deadline, recon converges) and the protect-first and lost-reply mutants are P5 E19's campaign exit keys (duplicate_orders = 0, unprotected_after_recovery = 0, RC-FT, power-cut model). Phase 11 and Phase 19 reuse that evidence (approved P19/FN29-K1). Re-running 100 campaigns here duplicates it.
- Change: Keep the parity differential: with faults off, SimExchange equals the lab replay byte for byte (the sim_parity exit key). Report the PnL impact of faults with the P5 E19 scenario table run once per scenario on fixed seeds, not sim.campaign.runs 100. Drop the re-asserted P5 safety conditions and the mutants 'protect-first order swapped' and 'duplicate on lost reply'. Keep 'a fault silently skipped', ADL injection in the PnL report, and no arm64 leg.
- Protection that remains: Backtest and execution simulation must agree (sim_parity). Execution safety under faults stays proven by P5 E19, with no core.db writes and no transport.
- Evidence: .cache/p5-design/PLAN.md:1742-1765 (E19 campaigns, exit keys, power-cut model); .cache/p17-design/PLAN.md:2219 (P19/FN29-K1 reuse P5 E19 evidence); README Phase 11 campaign_runs.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Reusing P5 E19 (PR216 tests/sim/test_campaign_*.py, not merged) for fault safety is right, but do not drop the P5 invariants from BT14's runs. A BT14 run drives a CANDIDATE strategy's own manage and exit sequences through the real ExecEngine/Guard/OMS, paths E19's fixed scenarios do not contain. Assert the existing E19 invariant checker (RC-U01..U08: no duplicate, protect first, no unprotected position past the deadline) after each BT14 run. That reuses code and adds no new test file. Drop only the separate per-fault pass tests, the two duplicate mutants and sim.campaign.runs 100; keep sim_parity, ADL and 'fault silently skipped'.

**BT-P12/BT15-b: BT15 tool verbs run_backtest/run_simulation/get_job_result on tool.sock** (plan 1165) -> **OBSOLETE**
- Why: The brains are stateless and have no tools, and nothing listens on tool.sock. An AI request now arrives as structured JSON in the brain's answer.
- Change: Replace the tool.sock verbs with core handling an ExperimentSpec draft (spec hash only) from the brain's structured answer. Core pre-registers it as an AI_PROPOSAL trial and enforces G-05 and the quota. No tool.sock server.
- Protection that remains: The AI never touches files, the DB or raw paths. The pre-registration, G-05 and quota checks are unchanged.
- Evidence: .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md:562-566 (P18/FN18-g approved: 'nothing listens on tool.sock'; origin/main has no tool.sock server); readme-answers.md:1744 ('retain stateless no-tools brains'), 1754 ('per-provider UID/no-tools boundaries').

**BT-P12/BT16-b: BT16 SL-C1 point-in-time run, SL-C2..C6 and the 211-card runs, and the exit key 'SL-C1..C6 reports complete'** (plan 1186-1203, 1212) -> **DECIDED**
- USER 2026-11-26: SL-C1..SL-C6 and the 211-card parse report become the lab's first research queue in knowledge-canon order after Phase 12 closes; the exit key 'SL-C1..C6 reports complete' is dropped; T162 and the SL-C1 parity stay in BT16-a.
- Why: These are real-data research runs of candidate families, mostly expected to end as REJECT, INSUFFICIENT_DATA or FORWARD_ONLY. They are not part of the README Phase 12 exits. The protections (no look-ahead, STRESS costs, out-of-sample validation, ledger) apply on every run through the pipeline whether or not the reports gate the phase. Making them exit gates costs much router compute and calendar time and protects nothing extra.
- Change: Recommended default: SL-C1 (point-in-time run) through SL-C6 and the 211-card parse report become the lab's first research queue in the knowledge-canon order (AMENDMENT 1, line 1530), run and sealed after Phase 12 closes. Drop the exit key 'SL-C1..C6 reports complete'. T162 and the SL-C1 parity stay in BT16-a.
- Protection that remains: Each candidate run, whenever it happens, still passes the same pipeline and gate, with a pre-registered ledger row and an honest report.
- Evidence: origin/main docs/README.md:229 (exit: known answers, rerun hash, look-ahead probe, LEAKY_REPLAY excluded); PLAN.md:1527 ('BACKTEST gates of Phase 12 cost no calendar time'), 1530 (canon order); readme-answers LEGENDARY-HOME-ROUTER-20261120 (proportionate protection).

**BT-P12/AM1-SLC7-9: AMENDMENT 1: new lab candidates SL-C7 (cross-exchange lead-lag), SL-C8 (funding divergence), SL-C9 (many-small-edges portfolio)** (plan 1534) -> **DECIDED**
- USER 2026-11-26: SL-C7..SL-C9 join the same post-Phase-12 research queue; they are not Phase 12 exits.
- Why: Same nature as BT16-b: research candidates, not README Phase 12 exits. Follow the user's BT16-b answer; the recommended default is the post-P12 research queue.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| BT-P12/6.0-ORDER: M§84/M§85: Phase 12 complete only after Phases 4-11; early slots are not completion claims | KEEP | Phase order and the no-placeholder rule are standing user rules. |
| BT-P12/6.0-P1: Parallel now P1: the recorder fix over SSH (Q1) | ALREADY_DONE | SKEPTIC CORRECTION (OBSOLETE -> ALREADY_DONE): The Q1 fix is delivered. origin/main deploy/router/tape_recorder.py:7-14 and line 134 use the routed fstream /market/ws path for !forceOrder@arr and per-symbol COIN-M dstream streams, which is exactly the fix. It auto-starts per AUTOSTART-SERVICES-20261 |
| BT-P12/6.0-P4: Parallel now P4: DSR/PBO/CPCV goldens and SL-C1 parity fixture as data | KEEP | Cheap known-answer oracles for the out-of-sample validation kernel (README Phase 12 exit 'known answers'). |
| BT-P12/6.0-P6: Parallel now P6: 211 card test rules as ExperimentSpec drafts (data only) | KEEP | Data-only preparation that feeds pre-registration (BT8) and the parse-status report. |
| BT-P12/BT0-a: BT0 scope rows, import contracts with violating fixtures, tripwire pins, ARCHITECTURE rows | KEEP | Static, runs in seconds, and guards real boundaries. trader_lab has no network library (S3: zero non-GET). Shadow, paper and calib never import adapters (README P13 shadow_order_creating_requests = 0). L0 and exact lab modules stay free of numpy (deterministic gate numbers). Grants stay () and are p |
| BT-P12/BT1: BT1 L0 lab vocabulary, RunSeal, SplitMix64, AvailabilityPolicy | KEEP | Reproducibility (the README 'rerun hash' exit) and no look-ahead (AvailabilityPolicy, 900 s default for 5m statistics) are real protections. |
| BT-P12/BT2: BT2 chunk codec and archive parsers | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The draft's reason does not hold. The ENC rule (origin/main tests/architecture/rules/encoding.py ENC-1..ENC-4) checks only open() and subprocess calls. The lane parser decodes zip bytes in memory (origin/claude/p12-lane src/trader/adapters/binance/parse_archive |
| BT-P12/BT6-a: BT6 universe, epochs, survivorship report, PIT filters, REST gap fills, funding interval | KEEP | Survivorship and no look-ahead are real: UniverseAt(t) uses only listed_from <= t, dead tails are never tradable, SURVIVORSHIP_RISK applies above a 2% gap, FILTERS_CURRENT is labelled, and funding intervals come from the rows. REST gap fills stay paced within the exchange weight budget. |
| BT-P12/BT7: BT7 validation statistics kernel and splits (WF, purge/embargo, CPCV, DSR, PBO-CSCV, boots | KEEP | This is the core out-of-sample and multiple-testing protection. The Fraction oracles and goldens are cheap. |
| BT-P12/BT8-a: BT8 pre-registration, LabJobs under uid lab, SL-C1 research import (BURNED window), 211 ca | KEEP | Pre-registration before spooling and counting every trial, failures included, are the real anti-overfitting protections. uid lab with no DB is OS isolation. Pausing on RECOVERING or loop-lag protects live trading on the router. |
| BT-P12/BT8-d: BT8 BundleIngest seal check, count = registered grid, one transaction, refusals | KEEP | Validation once at the process boundary (a file from uid lab to core), multiple-testing honesty and durable atomic writes. |
| BT-P12/BT9: BT9 cost and latency models (CostTable, BASE/STRESS, impact, own-depth decay, out-of-windo | KEEP | Honest costs are a baseline KEEP. The LIVE-capture goldens and the STRESS >= BASE property are cheap. |
| BT-P12/BT10: BT10 FM2 in VenueCore and LabVenue (tiers, queue, stop window, same-bar order, funding, wh | KEEP | Honest fills (no fill at the decision price, stop before target, gap fills, funding, liquidation) are real backtest protections. |
| BT-P12/BT11-a: BT11 k-way replay, ReplayClock, ReplayMarketFacts look-ahead guards, LA-1..LA-9, RLIMIT_AS | KEEP | This is the no-look-ahead core: only data with available_ns <= now and closed bars, prefix invariance, LEAKY_REPLAY excluded, the README exit leakage_flags = 0. RLIMIT_AS is a real router memory bound. |
| BT-P12/BT13: BT13 validation pipeline, Monte Carlo, benchmarks, regime and concentration reports, crash | KEEP | Out-of-sample validation, a gate on STRESS costs, noise fails (README P15 noise_false_pass_fraction_max 0.05), SYS.POLICY_INCOMPLETE, a crash list frozen before any candidate (anti-snooping) and concentration flags are real protections. Heavy Monte Carlo is already at fixture scale in the gate (S11) |
| BT-P12/BT15-a: BT15 LE10 S0 replay screen, AdminApi lab verbs, AI pre-registration and G-05 refusal, quot | KEEP | These limit what the AI and the bot may change by themselves. An AI request is pre-registered and cannot supply a metric, label, cost or gate input. The quota protects router resources. Version records point to computed reports, never typed values. |
| BT-P12/BT16-a: BT16 Phase 12 exit keys, T162 golden family, SL-C1 parity, report golden, short evidence r | KEEP | These cover the README Phase 12 exits (known answers, rerun hash, look-ahead probe, LEAKY_REPLAY excluded, leakage_flags = 0) plus shell_equivalence, sim_parity, survivorship_gap, trials_without_ledger_row = 0 and crash_suite_complete. All are real protections. The SL-C1 parity checks our engine aga |
| BT-P12/BT16-c: BT16 real-data runs recorded with seals (router, or laptop seals re-verified on the router | KEEP | Q5's rule (a laptop run counts only when the router reproduces every finalist plus 5% of trials) is a real reproducibility protection that lets laptop compute help. Whether lab runs will ever happen on the laptop is undecided. |
| BT-P12/AM-COMPONENTS-P12: External-component obligations attached to BT2/BT3-6/BT7/BT8/BT9-13/BT15 (DuckDB, Cryptofe | KEEP | Added by the skeptic (missed by the draft). |
| BT-P12/AM1-CROSSVENUE-CAPACITY: AMENDMENT 1: cross-venue confirmation (CONFIRMED / BINANCE_ONLY / OTHER_VENUE_CANDIDATE fe | KEEP | Added by the skeptic (missed by the draft). |
| BT-P12/AM2-CEILINGVIEW: P12 AMENDMENT 2: BACKTEST and SIMULATION use the pinned CeilingView fixture and PaperGuard | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- BT16-b: should the SL-C1 point-in-time run, SL-C2..C6 and the 211-card reports be Phase 12 exit gates, or the lab's first research queue after Phase 12 closes? Recommended default: the research queue in knowledge-canon order. T162 and the SL-C1 parity stay as the end-to-end acceptance.
- Q5 / BT16-c: will real-data lab runs happen only on the router? If yes, the laptop-run path and its router reproduction sampling (every finalist plus 5% of trials) can be dropped. Recommended default: keep Q5 as decided until laptop compute is shown to be unused.
- AMENDMENT 1 (PLAN 1532-1533): cross-venue confirmation (CONFIRMED / BINANCE_ONLY / OTHER_VENUE_CANDIDATE) and the per-strategy capacity estimate have no BT task in BT0-BT16. Recommended default: add them to BT13 as two report steps that reuse the BT9 cost model per venue, with no new gate machinery.
- Cross-plan consistency, for the learning-plan revision: LE12 (learning PLAN 1380-1415) defines its own validation.py with numpy, its own hash-chained TrialLedger, benchmarks, staleness canary and crash replays, duplicating BT7, BT8, BT11 and BT13. Recommended default: LE12 consumes the P12 kernel and ledger (H-7, IP12-06/07) and the duplicate items there are removed.

## Sections 3 and 4: conflicts, architecture, interfaces (plan lines 116-668)

Sections 3-4 (plan lines 116-668) settle 25 conflicts and set out the Phase 12/13 architecture: L0 replay and validation kernels, the trader_lab satellite, core labdata/lab/simulation packages, the FM2 fill model, validation statistics, hand-offs H-1..H-10, the data plan and the M§ map. Most conflicts are already settled by the user's answers (row 174 Q1-Q20) and by later decisions. Download approval and stage contents are settled by row 175 and the AGGTRADES/HISTORY decisions. The paper readiness lock goes (AMENDMENT 1). The ladder goes (ONE-LIVE-RUNG-20261113). The walk-forward windows and locked test are replaced by E8: one holdout from 2025-10-01, walk-forward 12 months train and 3 months test. Per-version OBSERVE/PAPER/SHADOW gates stay by the later FIRST-LIVE-EVIDENCE-20261113. Three kinds of item are overtaken by delivered or decided design. (1) Data fetch, sync and recording now belong to the deployed standalone workers on main (scripts/public_market_recorder.py, public_market_history.py, which keep zips). (2) PaperBroker must extend P5's PaperVenue/VenueCore, not rebuild the PAPER path. (3) H-2 and H-5 are on main and H-1 is half there. The main cuts are: core no longer recomputes gate statistics on ingest; the laptop-seal reproduction path and the monthly whole-archive re-hash are dropped; the separate latency probe service, the fetch_to_file seam and any second SIMULATION parity differential are dropped. Every real protection stays: no look-ahead, survivorship, STRESS costs, whole-margin liquidation, pre-registration with a monotone trial ledger, DSR/PBO/CPCV, and LIQUIDITY_PROXY and assumed arming allowed only in BACKTEST/SIM.

Final verdicts: ALREADY_DONE 3, KEEP 59, OBSOLETE 15, REMOVE 1, SIMPLIFY 19

### Items that change the plan (approved)

**BT-DESIGN/C1: Candle store: canonical int64 chunk archive, MANIFEST in core.db, zips deleted** (plan 120-129) -> **SIMPLIFY**
- Why: The chunk archive is still the right read format for many replays on A72 cores, and SW-4 still forbids lab DB access. The rule 'zips deleted after checksum and normalisation' is overtaken: the deployed history worker keeps Binance zips compressed and never deletes archives. AGGTRADES-TOP50-20261124 says 'kept zipped'. Republished files are handled by re-fetch on LastModified (P17 CROSS/LA-3, FN21-f).
- Change: Keep T0 chunks (1m trade, mark and index klines plus funding) with MANIFEST rows. Treat the router zip mirror under /history/archive as the raw store and delete no zips. Normalise T1 aggTrades only for the windows a test needs (finalists, crash days), cached under the decoded-cache cap. Do not chunk the full top-50 history (about 396 GB zipped).
- Protection that remains: Canonical bytes with a per-chunk sha256, data_manifest_hash in every run, no lab DB access, survivorship epochs.
- Evidence: origin/main:scripts/public_market_history.py header ('Binance ZIPs remain compressed', 'no ... archive deletion'); readme row 175; AGGTRADES-TOP50-20261124; HISTORY-DAILY-FULLSPEED-20261125.

**BT-DESIGN/C5: Order-path latency: fresh connection vs pre-opened; BT17 probe** (plan 162-171) -> **SIMPLIFY**
- Why: The decision part is settled. Row 198 (P10 default) adopts a pre-opened single-use write connection after measuring, so H-4 needs no new decision. Main still opens one connection per request, so the existing REST RTT samples already contain the TCP+TLS cost. A separate probe would only repeat that measurement.
- Change: Keep both write paths in latency_model: BASE uses the path as built, STRESS uses the fresh-path p99. Take the fresh-path number from the existing RestRttWindow samples, not a new BT17 probe service. Replace the P5 PaperVenue v1 latency by FM2 parameters inside P5's PaperVenue.
- Protection that remains: Honest latency in every gate (STRESS fresh p99). LATENCY_FRAGILE and LATENCY_SENSITIVE stay.
- Evidence: origin/main:src/trader/adapters/base/transport/constants.py:81-82 (CONNECTION_VALUE 'close', new connection per request); src/trader_domain/market_quality.py:1189 RestRttWindow; readme row 198.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The verdict is right; two facts are wrong. (1) The write path as built is already the pre-opened single-use connection: P5 AMENDMENT 5 sends writes through the sbox gate, and src/trader_safebox/gate/senders.py (SI5, commits 96050b73ad/35e2e1054c) keeps GENERAL and PROTECT spares per write host and opens a fresh connection only when no spare is free. So BASE = the pre-opened row (144 ms; about 0.30 s event-to-match) and STRESS = the fresh-path p99. (2) RestRttWindow cannot supply a p99: it keeps only the last 8 samples per host in memory for the MD-07 median (market_quality.py:112, 1189). Corrected: persist the round trips the product already times (MeteredRest small reads on Connection: close fresh connections = fresh path; clock-probe HttpSession round trips = established-connection path) into a weekly BASE/STRESS distribution. No new probe service. Also, line 171's 'v1 understates writes' is inverted for BASE: a fresh read RTT overstates a pre-opened write.

**BT-DESIGN/C8: Gate statistics in one exact L0 kernel; core recomputes DSR/PBO on ingest** (plan 182-189) -> **SIMPLIFY**
- Why: One L0 kernel shared with LE1 learn_stats is worth keeping. Core recomputing DSR/PBO from the bundle is not: the lab and core run the same kernel on the same records, so it re-verifies our own result and cannot catch anything real. A truncated or corrupt bundle is caught by the seal. The cross-architecture reason disappears once evidence is router-only (C24).
- Change: Gate numbers are computed once in the lab with the L0 kernel. BundleIngest keeps three checks: the file seal (corruption), trial count equals the registered grid, and refusal of unregistered jobs. Drop the recompute and its test/mutation ('recomputation mismatch refused', 'recompute skipped'). numpy stays SCREEN-only.
- Protection that remains: Pre-registration plus monotone trial count (anti-p-hacking); seal against a torn or corrupt bundle; a single deterministic kernel.
- Evidence: Plan BT8 971/981/986. learn_stats.py is only on branch origin/claude/le1-le2 (PR44), not merged.

**BT-DESIGN/C9: Download approval per stage with a manifest hash** (plan 191-196) -> **OBSOLETE**
- Why: The user approved the downloads ('download what you need', row 175). Stage 1 was run by the deployed mirror, which writes a manifest of every file first. HISTORY-DAILY-FULLSPEED-20261125 runs the history worker daily at full speed.
- Change: Drop the per-stage approval flow and approved-manifest-hash gating. Keep the mirror's manifest (key, size, LastModified) as the data record cited by data_manifest_hash.
- Protection that remains: Official public source only; checksum verification; disk free-space floor (MORE-MARKET-DATA-ALL-HISTORY).
- Evidence: readme row 175; HISTORY-DAILY-FULLSPEED-20261125; MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124.

**BT-DESIGN/C10: Stage contents (Stage 1 klines/mark/index/funding; premiumIndex on demand)** (plan 198-201) -> **OBSOLETE**
- Why: Stage 1 has already been fetched with exactly these contents (row 175). Stage 2 aggTrades (top 30, 12 months) is replaced by the full history of the top 50, kept zipped, plus the live aggTrade stream.
- Change: Record Stage 1 as executed. Use the AGGTRADES-TOP50 scope. premiumIndex stays on demand.
- Protection that remains: Delisted folders included (survivorship).
- Evidence: readme row 175; AGGTRADES-TOP50-20261124; AGGTRADES-LIVE-STREAM-20261124.
- SKEPTIC CORRECTION (OBSOLETE -> OBSOLETE): The verdict stands, but 'already fetched with exactly these contents' is false. (a) Readme line 175 says stage 1 'started'; completion is a router fact (manifests/stage1.complete), not readable from main. (b) mirror.py STAGES['1'] fetches USD-M indexPriceKlines only for 'dated' contracts; the plan's 'last 2 months of every delisted epoch' is missing. That data feeds delist settlement (4.4). Either add it under the existing approval or settle those epochs DELISTED_CLOSE, labelled; I recommend adding it. (c) Only stage 2's top-30 aggTrades part is superseded by AGGTRADES-TOP50. Crash days, metrics and bookDepth stay in mirror.py stage 2.

**BT-DESIGN/C15: SYSTEM readiness record: 30 days paper, 7 days clean recon, fill realism** (plan 231-239) -> **OBSOLETE**
- Why: Q14 was overridden by the user (AMENDMENT 1, row 197): no minimum paper period, and GO LIVE needs only a clean reconciliation at that moment. The per-lineage LP 5.9 forward gate is a separate thing and stays, confirmed by FIRST-LIVE-EVIDENCE-20261113.
- Change: Drop the 30-day/7-day readiness record as a lock; keep it only as an informational page (AMENDMENT 1). Keep the LP 5.9 per-lineage gate.
- Protection that remains: Phase-gate live lock (rows 1-19); recon clean at GO LIVE (P5 golive_package); per-version OBSERVE/PAPER/SHADOW gates.
- Evidence: PLAN 1526-1529 (AMENDMENT 1); readme row 197; FIRST-LIVE-EVIDENCE-20261113; origin/main:src/trader/sys/control/golive_package.py.

**BT-DESIGN/C16: CONTROLLED to FULL LIVE ladder proposed per step, applied by tap** (plan 241-247) -> **SIMPLIFY**
- USER 2026-11-26: LIVE-CAPITAL-LADDER-AUTO-20261126: the per-step proposal and the tap are replaced by the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps down at once and restarts at 10% after a drawdown; below 1,000 USD the full balance is traded (row 186). The AI policy may still set a smaller share (TIGHTEN), never a larger one. This supersedes the 'full share' reading of ONE-LIVE-RUNG-20261113 for the capital share; FIRST-LIVE-EVIDENCE-20261113's per-version gates are unchanged.
- Why: First the ladder was made automatic (AMENDMENT 1 Q15, rows 200-201). Then ONE-LIVE-RUNG-20261113 set one live rung with the full share; the AI policy may only set a smaller share. RD-Q-29 has no staged allocation.
- Change: Remove the 10/25/50/100% ladder and controlled_live_capital_fraction steps from Phase 12/13. The report only supplies evidence to the one-rung policy.
- Protection that remains: Every hard limit; the AI policy may only TIGHTEN the live share; steps down are immediate.
- Evidence: readme ONE-LIVE-RUNG-20261113; rows 200-201; README RD-L-13.

**BT-DESIGN/C23: Walk-forward windows: class-based A-D** (plan 279-281) -> **OBSOLETE**
- Why: Overtaken by E8 in the plan's own AMENDMENT 1 KNOWLEDGE CANON (readme row 165): one fixed final holdout from 2025-10-01 for every family, walk-forward 12 months train and 3 months test.
- Change: Replace the A-D class table with the single E8 scheme.
- Protection that remains: Walk-forward and out-of-sample holdout remain, with one scheme instead of four.
- Evidence: PLAN 1530; readme row 165 (E8).

**BT-DESIGN/C24: Gate evidence: router run, or laptop run whose seal the router reproduced bit for bit** (plan 283-284) -> **SIMPLIFY**
- Why: The product runtime is the router only, and the laptop is a development host. Laptop runs plus bit-identical cross-architecture reproduction (every finalist plus 5% of trials) is heavy machinery. Q5 allows the router path alone.
- Change: Build router lab runs as the evidence path now. Add the laptop-reproduction path only if the router's lab capacity is measured insufficient. Keep 'laptop research scripts are never evidence'.
- Protection that remains: Gate evidence comes from the real runtime with a reproducible RunSeal (seeds, data_manifest_hash, code version).
- Evidence: readme row 174 Q5; AGENTS.md router-only runtime (RULES-PRECEDENCE M1/M56).

**BT-DESIGN/C25: Facts changed during the run (211 cards, SL-C1 complete, SAMPLE label)** (plan 286-289) -> **OBSOLETE**
- Why: The card count was superseded by the merged CANON: 111 Strategy Lab candidates in a fixed testing order.
- Change: Cite CANON (111 candidates) instead of 211 cards; keep the SAMPLE label note.
- Protection that remains: n/a (fact note).
- Evidence: PLAN 1530; readme row 165.

**BT-DESIGN/4.1-SIM: SIMULATION rung (fourth shell, separate process, byte parity with lab; also 4.2 simulation package and IP12-09)** (plan 308, 379-381, 634) -> **SIMPLIFY**
- Why: SimExchange and the transport faults are on main. A whole-run byte-for-byte SIMULATION-vs-lab differential repeats the C2 shell-equivalence test, which already compares the core shell on SimExchange with the lab shell on LabVenue. The P5 E19 campaign runner is not built yet, so two runners could be written.
- Change: Build ONE campaign runner shared with P5 E19 (whoever lands first) over the existing SimExchange plus RC 9.1 faults, fed from the archive through the L0 codec. Parity is the single C2 test (also BT14's), not a second differential.
- Protection that remains: Real ExecEngine/Guard/OMS/Recon exercised under faults. The AR-P-12-SIM import contract stays: no store writer, no binance adapter, no vault, no transport writes, so simulated orders cannot reach the exchange.
- Evidence: origin/main:src/trader/adapters/sim/exchange.py, src/trader/adapters/base/transport/faults.py; no campaign runner on main or origin/claude/p5-path-merge (only a key in config/keys.py).

**BT-DESIGN/4.2-L0-MANIFEST: data_manifest.py: InstrumentEpoch, UniverseRecord, DataManifest with Merkle root** (plan 321-323) -> **SIMPLIFY**
- Why: A Merkle tree only helps partial-inclusion proofs, which nothing here needs.
- Change: data_manifest_hash = one sha256 over the sorted (chunk id, digest) list; keep InstrumentEpoch and UniverseRecord.
- Protection that remains: Every run still cites an exact data identity; survivorship epochs stay.
- Evidence: PLAN 321-323.

**BT-DESIGN/4.2-L0-SPLITS: lab_splits.py: TRAIN/VAL/TEST, WF classes A-D, purged k-fold, CPCV** (plan 328) -> **SIMPLIFY**
- Why: The WF classes are overtaken by E8. Purged k-fold is CPCV with one test group, so the two are one implementation.
- Change: One E8 walk-forward scheme plus the fixed holdout; CPCV(N,k) with purge/embargo, used with k=1 where purged k-fold was meant.
- Protection that remains: Chronological splits, purge, embargo, OOS holdout.
- Evidence: PLAN 1530 (E8).

**BT-DESIGN/4.2-L0-HANDOFF-FILES: Hand-off files into L0: risk_reservations.py, protection_for, trigger_eval/plan_schema/features/regime/intent_of** (plan 343-346) -> **SIMPLIFY**
- Why: Two of the three are already on main: risk_reservations.py and plan_protection. Of the P10 kernels, plan_vocab, plan_eval and regime_v1 exist.
- Change: List only what remains: the H-3 rule specs, feature kernels, intent_of with available_ns and prefix invariance. Use the existing names.
- Protection that remains: Single implementation (LAB-3).
- Evidence: origin/main:src/trader_domain/risk_reservations.py, exec_plan.py:675, plan_eval.py, plan_vocab.py, regime_v1.py.

**BT-DESIGN/4.2-LAB-BUNDLE: bundle.py: only writer (result bundle, local chain, seal)** (plan 358) -> **SIMPLIFY**
- Why: The bundle is written once by one writer and read once by core. A per-record hash chain inside it adds nothing to an atomic write plus one seal; the chained record of truth is core's trial_ledger.
- Change: Atomic temp-then-rename write with one RunSeal sha256 over the finished bundle. Drop the bundle-local chain.
- Protection that remains: Torn or corrupt bundles are refused at ingest (on-disk verification).
- Evidence: PLAN 358, 969-973.

**BT-DESIGN/4.2-LABDATA-PLAN: labdata/plan.py: DownloadPlan from S3 listing, user-approved plan hash** (plan 361) -> **OBSOLETE**
- Why: Downloads are approved (row 175) and done by the deployed mirror/history worker, which already writes the manifest.
- Change: Drop. The importer reads the existing manifests under /history/archive/manifests.
- Protection that remains: Official source and checksums stay in the deployed worker.
- Evidence: readme row 175; origin/main:scripts/public_market_history.py (LIST_URL data.binance.vision).

**BT-DESIGN/4.2-LABDATA-IMPORTER: labdata/importer.py: fetch, verify, normalise, chunk, MANIFEST row, delete zip** (plan 362) -> **SIMPLIFY**
- Why: Fetching and checksumming are done by the history worker, and zip deletion is overtaken (C1).
- Change: Importer = read verified local zips, run the header-driven parse, normalise, chunk, then write the MANIFEST row after an atomic rename. No fetch, no zip deletion.
- Protection that remains: Header and ms-range validation; atomic chunks; MANIFEST is the source of truth.
- Evidence: origin/main:scripts/public_market_history.py; C1.

**BT-DESIGN/4.2-LABDATA-SYNC-RECORDER: labdata/sync.py (nightly archive sync) and labdata/recorder.py (product tape recorder sink)** (plan 363) -> **OBSOLETE**
- Why: Nightly/daily sync is the deployed history worker. Recording is the standalone public recorder, started by the trader-vps entrypoint. P17 FN21-f already cut the separate product reimplementation.
- Change: Drop both; consume the deployed workers' files.
- Protection that remains: Recorder gap rows, durable checkpoints and monitoring stay in those tools (MONITOR-ALERT-EARLY).
- Evidence: origin/main:scripts/public_market_recorder.py, public_market_history.py, public_market_reconcile.py; AUTOSTART-SERVICES-20261123; HISTORY-DAILY-FULLSPEED-20261125; p17 AMENDMENT SIMPLIFY-P17-P20 FN21-f, FN18-e.

**BT-DESIGN/4.2-ADAPTERS-FETCH-TO-FILE: HttpTransport.fetch_to_file read seam (both implementations)** (plan 368) -> **REMOVE**
- Why: Nothing in the product downloads archives any more; the standalone history worker does. A new transport seam would widen the product's network surface for no use.
- Change: Do not add fetch_to_file.
- Protection that remains: None lost: downloads stay checksum-verified in the deployed worker.
- Evidence: origin/main:scripts/public_market_history.py; readme row 175.

**BT-DESIGN/4.2-LEARN-LAB-INGEST: ingest.py: seal check, recompute of gate statistics, trial count = registered grid** (plan 375) -> **SIMPLIFY**
- Why: The recompute re-verifies the lab's own result with the same kernel (see C8).
- Change: Keep the seal check, the trial-count check, refusal of unregistered jobs and the one-transaction write; drop the recompute.
- Protection that remains: Anti-p-hacking count; corrupt or partial bundles refused; atomic ingest.
- Evidence: PLAN 968-973, 981, 986.

**BT-DESIGN/4.2-CTL: ctl lab.py (lab import plan\|fetch\|verify, lab run, lab report) and lab_real_wiring.py host literals** (plan 385) -> **SIMPLIFY**
- Why: The plan and fetch verbs and the download host literals belong to the deployed worker now.
- Change: Keep `lab import verify\|normalise`, `lab run` and `lab report`. Drop `plan\|fetch` and lab_real_wiring host literals.
- Protection that remains: Import verification stays.
- Evidence: readme row 175; C9.

**BT-DESIGN/4.2-P13-BROKER: adapters/paper/broker.py PaperBroker = PaperVenue v2, queue.py** (plan 388) -> **SIMPLIFY**
- Why: P5 already delivers the native PAPER path: PaperVenue, PaperMarket, durable commit, restart and recovery. Its branch is changing these same files. A second broker class would duplicate it.
- Change: No new broker class. After P5 merges, extend P5's PaperVenue/VenueCore with the FM2 profile (T2 book walk, queue model, STRESS/BASE, latency). 'PaperBroker' stays only as the README name.
- Protection that remains: One PAPER engine with P5's durable commit, recovery and reconciliation; FM2 realism.
- Evidence: origin/main:src/trader/adapters/paper/venue.py, market.py, state.py; origin/claude/p5-path-merge (PR216, not merged) changes adapters/paper/* and store/repos/paper*.

**BT-DESIGN/4.2-P13-LATENCY-PROBE: sys/latency_probe.py fresh-connection probe** (plan 389) -> **SIMPLIFY**
- Why: Every REST request on main already opens a fresh connection, and RestRttWindow already records those round trips. The probe would duplicate that measurement.
- Change: latency_model reads RestRttWindow. If a connect/TLS split is measured as needed, add timing to the existing transport trace, not a new service.
- Protection that remains: Measured, honest fresh-path latency in STRESS.
- Evidence: origin/main:src/trader/adapters/base/transport/constants.py:81-82; src/trader_domain/market_quality.py:1189.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): Removing the service is fine; the proposed replacement would break honest costs. RestRttWindow keeps 8 in-memory samples for a median (market_quality.py:112) and cannot give a p99. Corrected: no new sys/latency_probe.py and no new TransportSettings flag. Persist the samples the product already takes (MeteredRest fresh-connection small reads for the fresh path; clock-probe kept-alive round trips for the pre-opened path) and version them weekly into latency_model. Check first that metered reads never use an HttpSession. Keep BT17's stream-lag measurement (L_see).

**BT-DESIGN/4.2-P13-READINESS: learn/paper/readiness.py GoLiveReadiness** (plan 392) -> **OBSOLETE**
- Why: AMENDMENT 1 removed paper-period and fill-count floors as GO LIVE preconditions. GO LIVE is P5's golive_package plus the safe-box page (P17 FN4-GOLIVE).
- Change: Keep only as an informational 'measured so far' page, or fold into PaperEvidence. It is not a live.go precondition.
- Protection that remains: Phase-gate lock; recon clean at GO LIVE.
- Evidence: PLAN 1526-1529; origin/main:src/trader/sys/control/golive_package.py; p17 AMENDMENT FN4-GOLIVE.

**BT-DESIGN/4.4-FILL-REALISM: Fill-realism exit criteria for paper (200 fills, 20 symbols, 14 days...)** (plan 486-492) -> **OBSOLETE**
- Why: AMENDMENT 1 removed these as GO LIVE preconditions.
- Change: Keep as an informational calibration report only.
- Protection that remains: Gates use STRESS costs until calibrated.
- Evidence: PLAN 1526.

**BT-DESIGN/4.5-PARTITION: Partition DEV / LOCKED TEST newest max(90 d,15%)... / FORWARD** (plan 497-500) -> **OBSOLETE**
- Why: Overtaken by E8: one fixed final holdout from 2025-10-01 for every family.
- Change: LOCKED TEST = 2025-10-01 to the end of data. Keep 'looked at once (lab.max_test_looks 1), then burned', and keep SL-C1's 2026-06-17..10-15 window burned for that family (Q19).
- Protection that remains: One untouched out-of-sample holdout.
- Evidence: PLAN 1530; readme row 165.

**BT-DESIGN/4.5-WF: Walk-forward class table A-D and fold rules** (plan 501-513) -> **OBSOLETE**
- Why: E8 sets walk-forward to 12 months train and 3 months test.
- Change: Replace the table with the E8 scheme. Keep plateau selection, minimum train/test trades per fold, positive-window fraction >= 0.6, degradation >= 0.5, and the anchored diagnostic (REGIME_DRIFT).
- Protection that remains: Walk-forward OOS validation.
- Evidence: PLAN 1530.

**BT-DESIGN/H-1: P4: ReservationLedger arithmetic and VirtualAccount transitions into L0** (plan 576) -> **SIMPLIFY**
- Why: The reservation ledger is on main. P5's native PAPER root runs with virtual=None and settles through VenueCore (isolated margin, funding, liquidation in L0), so a new VirtualAccount transition engine is not needed.
- Change: The lab uses risk_reservations.py and takes account state from VenueCore for the L0 evaluate. Drop the VirtualAccount-transition hand-off.
- Protection that remains: The same reservation arithmetic and the same risk evaluate in every book.
- Evidence: origin/main:src/trader_domain/risk_reservations.py header ('the first part of H-1'); src/trader/admin/ctl/virtual_account.py:3065 (virtual=None); src/trader_domain/venue_core.py.

**BT-DESIGN/H-10: Phases 18-19: lab uid, per-job start; importer and recorder kill -9 drills** (plan 585) -> **SIMPLIFY**
- Why: Recorder crash testing is already the approved P19 FN29-REC (one kill-and-restart per tool). The recorder stays as trader 1000 (FN18-e, FN26-d).
- Change: Keep the lab uid and per-job start (OS isolation). The importer gets one kill-mid-chunk test in its own task; the recorder drill is FN29-REC.
- Protection that remains: No torn chunk; recorder resume with a gap row.
- Evidence: p17 AMENDMENT SIMPLIFY-P17-P20 FN29-REC, FN18-e, FN26-d.

**BT-DESIGN/4.7-STAGES: Stages 0-3 table with per-stage approval** (plan 605-613) -> **OBSOLETE**
- Why: The approval was given (row 175) and Stage 1 was executed. Stage 2 aggTrades is replaced by the top 50 with full history plus the live stream. The worker runs daily at full speed.
- Change: Record Stage 1 as done. Add the remaining Stage 2 items (crash-day aggTrades, daily metrics, bookDepth for 30 symbols) to the deployed history worker under the existing approval, within the disk floor. Stage 3 stays on demand.
- Protection that remains: Disk floor; official sources; checksums.
- Evidence: readme row 175; AGGTRADES-TOP50-20261124; MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124; HISTORY-DAILY-FULLSPEED-20261125.
- SKEPTIC CORRECTION (OBSOLETE -> OBSOLETE): The verdict holds, but the proposed change would duplicate work. mirror.py already implements stage 2 (header lines 16-24: top-30 aggTrades, crash-day aggTrades for every folder, daily metrics, bookDepth for 30 symbols; it syncs forward). Corrected: nothing to add. Record which stages finished from the router manifests (stage<N>.complete). Top-50 full aggTrades history is public_market_history.py. Close the delisted-index gap of C10.

**BT-DESIGN/4.7-INTEGRITY: Integrity: sha256, name patterns, header, ms range, UTF-8, monthly manifest re-verify** (plan 615-621) -> **SIMPLIFY**
- Why: archive_reader already checks each chunk's sha256 on every read, so a monthly whole-archive re-hash repeats that on the router.
- Change: Verify at import and on read. Drop the monthly full re-verify. Keep the checksum, name pattern, header, ms-range and UTF-8 checks.
- Protection that remains: Corrupt data refused when used; external data validated.
- Evidence: PLAN 350 (archive_reader sha256 against MANIFEST); simplification-baseline.

**BT-DESIGN/4.8-IP13-01: IP13-01 PaperBroker (FM2 at T2), FillCalibration, cost_model_version** (plan 639) -> **SIMPLIFY**
- Why: Same as 4.2-P13-BROKER.
- Change: Deliver it as the FM2 extension of P5's PaperVenue/VenueCore.
- Protection that remains: One PAPER engine.
- Evidence: origin/main:src/trader/adapters/paper/venue.py; PR216 not merged.

**BT-DESIGN/4.8-IP13-07: IP13-07 GoLiveReadiness as a code precondition of live.go** (plan 645) -> **OBSOLETE**
- Why: AMENDMENT 1 made readiness informational. GO LIVE is P5's golive_package.
- Change: Drop it as a precondition.
- Protection that remains: Phase-gate lock; recon clean at GO LIVE.
- Evidence: PLAN 1526-1529; origin/main:src/trader/sys/control/golive_package.py.

**BT-DESIGN/4.9-ROW-52-53: M§52/53 row: BACKTEST, SIMULATION, PAPER, CONTROLLED LIVE, FULL LIVE** (plan 656) -> **OBSOLETE**
- USER 2026-11-26: BACKTEST, SIMULATION, OBSERVE/PAPER/SHADOW, then the automatic live capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126).
- Why: The staged CONTROLLED LIVE allocation was departed from (RD-Q-29), and there is one live rung (ONE-LIVE-RUNG-20261113).
- Change: BACKTEST, SIMULATION, OBSERVE/PAPER/SHADOW, then one live rung, with configurable criteria.
- Protection that remains: Per-version gates before real money.
- Evidence: README RD-L-13; ONE-LIVE-RUNG-20261113; FIRST-LIVE-EVIDENCE-20261113.

**BT-DESIGN/4.9-ROW-77: M§77 row: GO LIVE screen of 8 items plus the phrase (BT21)** (plan 661) -> **OBSOLETE**
- Why: The typed phrase was removed (row 201). GO LIVE lives in P5's golive_package and the safe-box page (P17 FN4-GOLIVE).
- Change: Phase 13 adds no line to GO LIVE.
- Protection that remains: GO LIVE stays the user's one press.
- Evidence: readme row 201; origin/main:src/trader/sys/control/golive_package.py; p17 AMENDMENT FN4-GOLIVE.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| BT-DESIGN/C2: Same decision code via L0 kernels; shell-equivalence test; LAB-3 | KEEP | One implementation is the simplification itself and protects backtest-live parity, which is real for learning. H-2 is already met on main by exec_plan.plan_protection. H-1 is partly met. H-3 is partly met. |
| BT-DESIGN/C3: LIQUIDITY_PROXY only on BACKTEST/SIMULATION | KEEP | User answer Q6 (row 174). PAPER and LIVE still reject unknown liquidity, which is a real money limit. The admissibility function is already on main; the tagging and 2x stress are lab-side and still to do. |
| BT-DESIGN/C4: LAB_ASSUMED_ARMED / ASSUMES_ARMING for backtests | KEEP | User answer Q7 (row 174). 'Nothing trades without the brains' stays in PAPER and LIVE. The authority kind and its admissibility are on main. |
| BT-DESIGN/C6: Tape retention: raw 90 days, normalised liquidations/5m stats kept | KEEP | User answered Q3 'keep the compressed history forever, prune raw tape after 90 days' (row 174). Liquidations and 5m statistics have no archive, so the normalised copy is the only history. |
| BT-DESIGN/C7: Trial ledger lands in BT8; LE12 reuses; 240 SL-C1 trials imported | KEEP | Counting every trial is the multiple-testing protection, and one ledger avoids a duplicate in LE12. |
| BT-DESIGN/C11: 5m statistics usable at timestamp+900 s until first_seen is measured | KEEP | SKEPTIC CORRECTION (KEEP -> KEEP): The KEEP is right; the proposed source does not exist. public_market_recorder.py:504 is the stream batch for aggTrade, Bybit and OKX. Binance 5m statistics are written by deploy/router/tape_recorder.py MetricFile.append (about lines 768-800) as raw rows with no rec |
| BT-DESIGN/C12: Liquidation = loss of the whole isolated margin | KEEP | User answer Q9. It only tightens, which keeps costs honest. It is not on main: VenueCore still closes at the computed boundary price. |
| BT-DESIGN/C13: MC drawdown gate tied to the user's drawdown limit | KEEP | User answer Q13; tightens risk. |
| BT-DESIGN/C14: Multiple testing: DSR_global >= 0.50 and e-LOND added | KEEP | User answer Q12. It is an anti-overfitting protection. |
| BT-DESIGN/C17: Calibration labels UNCALIBRATED / CALIBRATED_PRELIVE / CALIBRATED_LIVE | KEEP | Wording per LIVE-CAPITAL-LADDER-AUTO-20261126: CALIBRATED_LIVE comes from the first real live fills against their PAPER twins (at the 10% rung for accounts of 1,000 USD or more). |
| BT-DESIGN/C18: Every PAPER entry has a brain decision (plan or arming) | KEEP | Settled by user rows 149-150. Consistent with AI-HEALTH-PRODUCER: entries also need at least one healthy external brain. |
| BT-DESIGN/C19: Paper display: R, bps and counts only | KEEP | The user's rule: no simulated balance is ever shown (row 135/157). |
| BT-DESIGN/C20: Virtual USDC/COIN-M wallets in BACKTEST/SIM only | KEEP | User answer Q16. PAPER follows the unfunded rule. |
| BT-DESIGN/C21: Data tiers T0/T1/T2 with minimum tier per trigger kind | KEEP | Stops gates from claiming fill precision the data cannot support (honest costs). |
| BT-DESIGN/C22: Funding boundary: BASE at fundingTime; STRESS +/-15 s adverse | KEEP | Honest costs; based on the official FAQ. |
| BT-DESIGN/4.1-TABLE: One decision path, three shells (table) | KEEP | The same L0 functions in every shell, with ReplayMarketFacts raising LookAheadError, are the core no-look-ahead and parity design. |
| BT-DESIGN/4.2-L0-REPLAY: replay_events.py: event union, exchange_ns/available_ns, total order key, AvailabilityPoli | KEEP | The foundation of no-look-ahead replay. |
| BT-DESIGN/4.2-L0-CHUNK: bar_chunk.py: canonical int64 column codec, digest over uncompressed bytes | KEEP | Needed for replay speed on the router and for on-disk integrity of our own canonical bytes. |
| BT-DESIGN/4.2-L0-SPEC: lab_spec.py: ExperimentSpec pre-registration, JobSpec, RunManifest | KEEP | Pre-registration limits what the bot may change by itself and prevents hidden trials. |
| BT-DESIGN/4.2-L0-STATS: lab_stats.py: PSR/DSR family and global, PBO with CASH, stationary bootstrap, random basel | KEEP | Anti-overfitting statistics the user approved (Q12, Q13). n_eff and the e-process are reused from LE1. |
| BT-DESIGN/4.2-L0-RNG-RECORDS: lab_rng.py (SplitMix64) and lab_records.py (canonical_json records, RunSeal) | KEEP | Small; gives reproducible runs and records that can be stored. |
| BT-DESIGN/4.2-L0-GATE: lab_gate.py: LAB_to_PAPER evaluator | KEEP | The backtest gate is a real learning protection. Passing leads to PAPER/SHADOW under the policy before real money (FIRST-LIVE-EVIDENCE-20261113 supersedes AMENDMENT 1's 'live probation straight after backtest'). |
| BT-DESIGN/4.2-L0-COSTS: latency_model.py, cost_model.py, fill_model.py | KEEP | Honest costs. The P5 pre-trade cost estimate is not on main, so the 'whoever lands first owns it' rule still applies. |
| BT-DESIGN/4.2-LAB-SATELLITE: trader_lab satellite (uid lab, per-job start, nice 19, SCHED_IDLE, RLIMIT_AS 1 GiB; replay | KEEP | OS isolation (SW-4: no DB access) and bounded router resources. Router performance is first-class (LEGENDARY-HOME-ROUTER). |
| BT-DESIGN/4.2-LABDATA-OTHER: labdata tape_import.py, rest_backfill.py, universe.py, cost_table.py | KEEP | Tape normalisation, the Stage 0 gap fills, the survivorship universe and cost tables are still needed. |
| BT-DESIGN/4.2-ADAPTERS-PARSE: archive_paths.py and parse_archive.py (header-driven, explicit UTF-8) | KEEP | Validates external data. |
| BT-DESIGN/4.2-ADAPTERS-MARKET-READS: Additive MarketClient reads: funding history, index klines, mark klines | KEEP | Mark klines and COIN-M funding are already on main (P5 E15). Only USD-M funding history and index klines remain, and only for Stage 0 gaps and the current-day tail. |
| BT-DESIGN/4.2-LEARN-LAB: learn/lab: experiments (pre-registration chained before job), jobs, ledger, replay_screen, | KEEP | Pre-registration before the job, a monotone ledger and job pausing on loop lag are real protections. |
| BT-DESIGN/4.2-STORE: store repos lab.py + migration (job, backtest_run, backtest_trade, sim_run, trial_ledger c | KEEP | Durable storage of backtests and paper results (M§59); append-only ledger. |
| BT-DESIGN/4.2-P13-FILLCALIB: learn/calib/fill_calib.py FillCalibrator extending LE4 RealismAudit | KEEP | Calibration of costs from real fills (honest costs); it extends LE4 rather than duplicating it. |
| BT-DESIGN/4.2-P13-SHADOW: learn/shadow LE9 ShadowEngine, ThinRule, ShadowLedger | KEEP | One implementation shared with LE9 and the SI21 shadow twins (P12 AMENDMENT 2). |
| BT-DESIGN/4.2-P13-PAPER-EVIDENCE-GATE: learn/paper evidence.py (PaperEvidence) and gate.py (PaperGate) | KEEP | Per-version PAPER/SHADOW gates stand before the first real order (FIRST-LIVE-EVIDENCE-20261113). |
| BT-DESIGN/4.2-P13-ADMIN-VERBS: AdminApi read verbs lab.report, paper.report, paper.gate.status, golive.readiness | KEEP | Phase 17 consumes them; R, bps and counts only. |
| BT-DESIGN/4.3: Interfaces consumed (Phase 3, P4, P5, P10-11, Brain, Learning, Data) | KEEP | Keep risk.limits.controlled_live_capital_fraction 0.10 as the first rung of the automatic ladder (LIVE-CAPITAL-LADDER-AUTO-20261126); the rest of the row change stands. |
| BT-DESIGN/4.4-DUAL: FM2 BASE and STRESS for every fill; COST_FRAGILE; gross edge >= 1.5x STRESS cost | KEEP | User answer Q10 and row 138. Honest costs. |
| BT-DESIGN/4.4-LATENCY: Latency components BASE/STRESS, latency curve, LATENCY_FRAGILE/SENSITIVE | KEEP | Real for a home router about 0.5 s from the exchange. |
| BT-DESIGN/4.4-TIERS: Data tiers T0/T1/T2 and trigger-kind table | KEEP | No false precision. |
| BT-DESIGN/4.4-ORDERS: Order fill rules (marketable entry, GTX, queue, stops, trailing, same-bar, funding, liquid | KEEP | Honest fills. Later decisions add one case the plan lacks: pump-hunter MARKET entries. |
| BT-DESIGN/4.5-UNIT: Unit = episode with n_eff (Kish/DEFF/HAC); declared exchange-side stop gives R | KEEP | Stops evidence being overstated. |
| BT-DESIGN/4.5-PURGE-CPCV: Purge and embargo; CPCV N 10 k 2 | KEEP | Prevents leakage. |
| BT-DESIGN/4.5-TRIAL-LEDGER: Trial ledger counting rules | KEEP | Multiple-testing honesty. |
| BT-DESIGN/4.5-DSR-PBO: DSR family/global; PBO by CSCV with CASH | KEEP | Anti-overfitting (Q12). |
| BT-DESIGN/4.5-MC: Monte Carlo: stationary bootstrap, cost/latency MC, perturbation, stop failure, random bas | KEEP | Measures fragility and drawdown against his limit (Q13). Its cost is small (seconds). |
| BT-DESIGN/4.5-REGIME-BENCH-CRASH: Regime reports, benchmarks, crash suite | KEEP | Regime concentration and stress days (Q17) are real risk checks. |
| BT-DESIGN/4.5-LAB-TO-PAPER: LAB_to_PAPER thresholds | KEEP | The backtest gate; cross-venue confirmation is added by AMENDMENT 1. |
| BT-DESIGN/4.5-FORWARD-ONLY: FORWARD_ONLY route for specs without history | KEEP | There is no backtest for these, so forward evidence is the only check. |
| BT-DESIGN/4.5-PAPER-FORWARD: PAPER forward gate (e-process, 100 trades, 14 d, BACKTEST_INCONSISTENT throttle) | KEEP | FIRST-LIVE-EVIDENCE-20261113, a later decision, requires per-version PAPER/SHADOW gates before the first real order. |
| BT-DESIGN/4.5-POWER: Honest power note | KEEP | Informational; no cost. |
| BT-DESIGN/H-2: P5: exec_plan.protection_for in L0, Guard calls it | ALREADY_DONE | origin/main:src/trader_domain/exec_plan.py:675 plan_protection (P5 E2). |
| BT-DESIGN/H-3: Phases 10-11: trigger engine, plan schema, rule specs, features, regime, intent_of in L0 w | KEEP | Partly on main: plan_vocab, plan_eval and regime_v1. Rule specs, features, intent_of, available_ns and prefix invariance are not there yet. |
| BT-DESIGN/H-4: P5: measure fresh write cost, decide pre-opened single-use connections, expose mode | ALREADY_DONE | SKEPTIC CORRECTION (SIMPLIFY -> ALREADY_DONE): Both the decision and the mechanism exist on origin/main. P5 AMENDMENT 5 routes writes through the sbox gate.write. trader_safebox/gate/senders.py (SI5) has single-use write connections with pre-opened GENERAL and PROTECT spares, and a fresh connection  |
| BT-DESIGN/H-5: P4: liquidity_input_admissible and authority_admissible | ALREADY_DONE | origin/main:src/trader_domain/risk_inputs.py:1782, 1798; risk_intent.py:218. |
| BT-DESIGN/H-6: P5 VenueCore FM2 amendments (whole-margin liquidation, BASE/STRESS, tiers, Rule A, delist  | KEEP | Not on main. Honest costs; whole-margin loss tightens. |
| BT-DESIGN/H-7: Learning plan: LE12 uses BT7/BT8, LE9 = BT20, LE10 S0 = BT15, LE13 consumes lab_gate and P | KEEP | Removes duplicates between the two plans. |
| BT-DESIGN/H-8: D19 extension: forceOrder@arr on /market, aggTrade route | KEEP | The hub still treats aggTrade and forceOrder as UnknownEvent, and the PAPER T2 queue model needs live aggTrade. The standalone recorder covers only history. |
| BT-DESIGN/H-9: Phase 17/LE14 read verbs; R, bps, counts only | KEEP | Row 135/157 rule; P17 is already revised. |
| BT-DESIGN/4.7-AVAIL: Availability rules per source | KEEP | The no-look-ahead rule. |
| BT-DESIGN/4.7-SURV: Survivorship: universe from snapshots and archive folders, epochs, SURVIVORSHIP_RISK | KEEP | A real backtest bias protection. |
| BT-DESIGN/4.8-IP12: Interfaces IP12-01..IP12-11 | KEEP | The contracts later phases consume. |
| BT-DESIGN/4.8-IP13: IP13-02..IP13-06 (feed and queue model, ShadowEngine, PaperEvidence/Gate, portal verbs, li | KEEP | Still consumed by LE13, P17 and L8. |
| BT-DESIGN/4.9-TABLE: M§ requirements map | KEEP | A traceability table. |
| BT-DESIGN/4.7-STAGE0-EXINFO: Daily exchangeInfo snapshots of fapi and dapi (Stage 0; point-in-time filters and the surv | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- C6 raw-tape retention against AGGTRADES-LIVE-STREAM-20261124 ('records every trade ... files kept compressed'): does the 90-day raw-tape prune of Q3 also cover the recorded live aggTrade stream of the top 50 once the daily archive file has verified that day? Recommended: yes, prune the raw stream after the archive verifies the day. Liquidations and 5m statistics have no archive, so their normalised copies are kept forever as Q3 says.
- C24/Q5: build only the router evidence path now and add the laptop-reproduced path only if router lab capacity is measured insufficient? Recommended: yes. It stays within Q5's answer and avoids the cross-architecture bit-identity machinery.

## Laws and gate, hardening round, cost, questions, unverified items, amendments (plan lines 669-722, 1360-1666)

This part holds the standing laws and gate rules for every BT task (section 5), the BH hardening round (7), the router cost estimates (8), the open questions Q1-Q20 and the planner's own decisions (9), the unverified items (10), and the amendment and verification blocks. None of these lines asks for an in-process self-tamper fence. The laws S2-S9 and S11-S13 protect real things (no network, read-only exchange, L0 purity, same decision code, deterministic seals, user-owned keys, honest labels, no simulated money shown as his) and stay. The weight is in the gate and verifier rules. They are simplified the same way as the approved P17-P20 revision: a pre-gate plus import-graph focused legs per task; native router-pytest through --target for router-specific checks; ONE x86 whole gate plus ONE router A/B run in the final train; each mutant once on x86, rerun only under the lesson-46 rule; one independent BH reviewer instead of seven adversaries; P5 evidence reused for PAPER restart and GO LIVE. All of Q1-Q20 are already answered (readme-answers rows 174-175). Q4, Q14 and Q15, the 40 Mbit/s night cap, the disk table and 'zips deleted' are overtaken by later decisions (AGGTRADES-TOP50, HISTORY-DAILY-FULLSPEED, the automatic ladder, live from the first day). Many section 10 rows are settled by the 2026-10-23 verification or by delivered router work. One real choice goes to the user: the dispositions of the P12/P13 external-component obligations (SPEEDUP-13 #11).

Final verdicts: ALREADY_DONE 21, DECIDED 1, KEEP 60, OBSOLETE 9, SIMPLIFY 13

### Items that change the plan (approved)

**BT-CROSS/BT-GATE-LABEL: Gate per task: gate --label BT<n> for BT0..BT22 and BH1..BH7** (plan 672) -> **SIMPLIFY**
- Why: About 30 whole gates would replay the same suite with no changed input (golden rule 8). ONE-FINAL-TRAIN and the approved P17 CROSS/GATE-PER-TASK row already set the form.
- Change: Per BT/BH task: the mandatory pre-gate plus the import-graph focused legs it prints (plus tests/architecture and tests/hardening when named), with a source receipt. BT branches reach main only through the phase train carrier, which gets ONE x86 whole gate (full leg B, leg-A subset, tools) and ONE native router A/B run on the same frozen commit. A RED is requalified only under FINAL-TRAIN-DELTA. A focused leg never qualifies a merge.
- Protection that remains: Static tools and every affected test on each change; the whole suite once per phase on x86 and on router hardware; exact-head verified merge.
- Evidence: readme-answers ONE-FINAL-TRAIN-20261109 and FINAL-TRAIN-DELTA-20261109 (l.1895-1901), ROUTER-AND-LAPTOP-TOGETHER-20261121 (l.2192); p17 PLAN.md AMENDMENT SIMPLIFY-P17-P20 standing changes (l.2130) and CROSS/GATE-PER-TASK with its skeptic correction (SIMPLIFY-PROPOSAL l.801-806).

**BT-CROSS/BT-GATE-LEDGER: Gate is ledger-exact while scripts/linux_ledger.json exists** (plan 673) -> **OBSOLETE**
- Why: The ledger file no longer exists on main. The gate judges strictly without it.
- Change: Delete the sentence.
- Protection that remains: Any failure is RED (strict gate verdict), unchanged.
- Evidence: git ls-tree origin/main scripts/ lists linux_gate.py and no linux_ledger.json; p17 SIMPLIFY-PROPOSAL l.952 (CROSS/GATE-A-LEGS ALREADY_DONE).

**BT-CROSS/BT-GATE-BOTH-LEGS: Every task ends GREEN on both legs** (plan 675) -> **SIMPLIFY**
- Why: LEGENDARY-HOME-ROUTER item 1: the full suite runs in leg B only, and leg A keeps a small encoding/file-I/O subset. A whole gate runs only in the final train.
- Change: Each task ends with its pre-gate and focused legs GREEN: leg B, plus the leg-A subset when it touches encoding or file I/O, plus native router-pytest where it is router-specific.
- Protection that remains: Per-task affected tests on the real production environment; full suite once in the final train.
- Evidence: readme-answers LEGENDARY-HOME-ROUTER-20261120 (l.2151); ONE-FINAL-TRAIN-20261109.

**BT-CROSS/S1: Scope: edit only named files; never touch P4 files under work, the brain worktree or another plan's open task; read every amendment** (plan 678) -> **SIMPLIFY**
- Why: The serial and brain-worktree wording is overtaken. Phase 4 is closed. Same change as the approved CROSS/LAW-1.
- Change: Keep: read every amendment of each consumed plan and the cited decision rows. Replace the scope rule with: one owner per phase, one writer per file; check the open branches' diffs for a file before editing it (PARALLEL WORK LAW 1, SPEEDUP-13 #12). Drop 'Phase 4 files under work' and 'the brain worktree'.
- Protection that remains: No concurrent edits of one file, no lost patches, no work on another owner's lease.
- Evidence: AGENTS.md PARALLEL WORK LAW 1; SPEEDUP-13 #12 (docs/handoff-archive/HANDOFF-history-20261118.md l.2013); p17 CROSS/LAW-1 (SIMPLIFY-PROPOSAL l.789).

**BT-CROSS/S10: Mutations: per-task mutation script in .cache/bt<n>-mutation/, gate test subset must kill every mutant, report mutant/file/killing test** (plan 710-713) -> **SIMPLIFY**
- Why: Same as the approved CROSS/GATE-MUTATION with its skeptic correction. Running mutants on x86 once and checking the restore by tree identity costs far less than a gate rerun after each restore.
- Change: Each mutant runs once on the x86 legs (its killing test RED). The restore is verified by a lock-free clean-tree identity (git status and tree hash), not a gate rerun. The script may stay in .cache/bt<n>-mutation/. Zero survivors; the report lists mutant, file and killing test. At the verifier, rerun only mutants whose subject, killing test or any module in the pre-gate import-graph affected set changed since the recorded kill, or whose refusal path gained a guard (lesson 46). A survivor is a finding, never a deleted test.
- Protection that remains: Every mutant still has to fail its test on the final source; equivalent-by-new-guard mutants are caught.
- Evidence: SPEEDUP-13 #4; AGENTS lesson 46; p17 CROSS/GATE-MUTATION (SIMPLIFY-PROPOSAL l.814-819).

**BT-CROSS/BH-ROUND: Hardening round: independent adversaries per area, attack tests and mutants under .cache/p12-harden/<id>/, gate label BH<n>** (plan 1360-1362) -> **SIMPLIFY**
- Why: An independent pre-closure attack review is a real protection. Seven separate adversary agents with per-BH whole gates is disproportionate (Lean agent use, SPEEDUP-13 #8), and many cases repeat BT acceptance tests. Same form as the approved CROSS/HX-ROUND.
- Change: One independent reviewer who wrote none of the BT code walks the seven BH checklists. It first maps each case to an existing BT or P5 test, then attacks only the cases with no test. Each finding gets a BH-fix with its reproduction test (one causal control plus one mutant) and focused legs. No per-BH whole gate (drop the BH<n> gate label); the whole gate runs once in the final train. 'No finding closed by weakening a test or widening a table' stays.
- Protection that remains: The same seven threat areas, an independent reviewer, a repro test for every finding.
- Evidence: AGENTS 'Lean agent use'; SPEEDUP-13 #8; readme-answers 2026-11-05 'Fix the defects the hardening finds'; p17 CROSS/HX-ROUND (SIMPLIFY-PROPOSAL l.833-837).

**BT-CROSS/BH2: Determinism: native arm64 seal run, worker counts 1/4/7, PYTHONHASHSEED, both locale legs, hostile Decimal context, recompression, shard order** (plan 1367) -> **SIMPLIFY**
- Why: The QEMU remark and 'both locale legs' are overtaken (emulation banned; leg A is now a subset). The native seal check already happens in the final-train router run and in the Q5 router reproduction of finalists.
- Change: Drop the QEMU wording. 'Both locale legs' becomes the leg-A subset (seal goldens belong in it because they write files). The native router seal run is the final-train router A/B run, not a separate run. Keep worker counts, PYTHONHASHSEED, a modified ambient Decimal context, recompression and shard order as ordinary tests.
- Protection that remains: Seals reproducible across platforms, worker counts, hash seeds, Decimal contexts and compression.
- Evidence: readme-answers l.1459 (no emulation), LEGENDARY-HOME-ROUTER-20261120 #1 (l.2151), row 174 Q5.

**BT-CROSS/BH6: Paper separation and safety: non-GET, paper reaching account.*, GO LIVE unlocked early, ladder self-application, twin collision, restart without gap_replay, assumed authority on PAPER** (plan 1371) -> **SIMPLIFY**
- Why: Non-GET, paper reaching account.*, twin collision and assumed authority are real and stay. Three cases are owned elsewhere or overtaken. PAPER restart recovery is Phase 5's path. GO LIVE lives in P5's golive package and the live lock, and the paper readiness record is informational now. The ladder is automatic by his decision.
- Change: Keep: non-GET, account.*, twin collision, assumed authority on PAPER. 'Restart without gap_replay': reuse P5's native PAPER restart evidence on the final-train head; add a test only for state that Phase 13 itself owns and P5's path does not cover. 'GO LIVE unlocked early': one check that no Phase 12/13 page, verb or readiness record opens GO LIVE; the rest maps to P5/P17 tests. 'Ladder self-application' becomes: no step up without the code criteria, against the brains' objection, while Freeze is on or below 1,000 USD, and every reduction is immediate; mapped to the P4/P5 ladder tests.
- Protection that remains: LIVE only with his press; paper never shown as money; PAPER keeps 'nothing trades without the brains'; restart recovery proven once by its owner.
- Evidence: origin/main src/trader/adapters/paper/gap_replay.py and src/trader/sys/control/golive_package.py; the full P5 path is on origin/claude/p5-path-merge (PR216), not merged; AMENDMENT 1 PLAN l.1529, l.1531; readme rows 186, 200, 201; p17 CROSS/LIVE-LOCK KEEP (l.965); approved P19/FN29-K1 (reuse P5 E19/H2 evidence).

**BT-CROSS/BH7: Resources: RLIMIT_AS, disk caps and sub-caps, loop-lag pause, import window and throttle, recorder weight governor, lab job during RECOVERING** (plan 1372) -> **SIMPLIFY**
- Why: Router resources and the exchange IP weight limit are real risks. LEGENDARY-HOME-ROUTER makes router performance a first-class requirement.
- Change: None (map to existing tests first; disk sub-cap wording follows RC-DISK).
- Protection that remains: The lab never starves core or gets the IP banned.
- Evidence: readme-answers LEGENDARY-HOME-ROUTER-20261120 (l.2151).
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): 'The import window and throttle' means BT5's downloader controls (PLAN l.883: 'a bandwidth cap; the night window'). HISTORY-DAILY-FULLSPEED-20261125 (readme l.2340-2343) supersedes the night-only window and the bandwidth cap: all-hours, no artificial cap. Drop those two cases. Keep RLIMIT_AS, the disk caps and reserve, request pacing and backoff (which the same decision preserves), the loop-lag and data-quality pause, the recorder weight governor (418/429 stop, /futures/data at most 300 per 5 min, tape_recorder.py docstring) and 'lab job during RECOVERING'. Map them to existing tests first.

**BT-CROSS/BH-MUTANT-RERUN: Every M12 and M13 mutant is re-run: zero survivors** (plan 1374) -> **SIMPLIFY**
- Why: Replaying every recorded kill with unchanged inputs adds cost, not protection (golden rule 8). Lesson 46 names exactly which kills must be redone.
- Change: Rerun only mutants whose subject, killing test or import-graph affected set changed since their recorded kill, or whose refusal path gained a guard. Reuse the other recorded kills. Zero survivors stays.
- Protection that remains: Every mutant is proven killed on the final source.
- Evidence: AGENTS golden rule 8 and lesson 46; p17 CROSS/GATE-MUTATION and CROSS/VX skeptic corrections (SIMPLIFY-PROPOSAL l.819, l.850).

**BT-CROSS/BH-FIX: Findings fixed in BH-fix with the gate GREEN** (plan 1375) -> **SIMPLIFY**
- Why: A whole gate per fix repeats the final train.
- Change: Each finding: a repro test (causal control plus one mutant), the pre-gate and focused legs with a receipt; the whole gate once in the final train (FINAL-TRAIN-DELTA for a repaired RED).
- Protection that remains: Every finding fixed with a regression test and its mutant.
- Evidence: ONE-FINAL-TRAIN-20261109; NO GUESSING rule (AGENTS section 4).

**BT-CROSS/RC-MEM: Memory: 3 lab workers at RLIMIT_AS 1 GiB inside trader-vps memory-high 5 GiB; SIMULATION <= 1 GiB; recorder < 100 MB; PaperBroker reuses hub books; no bulk Decimal bars** (plan 1405-1410) -> **SIMPLIFY**
- Why: The fixed container figure is overtaken: trader-vps runs with memory-max 14 GiB, and the approved P20 row sets container limits from native measurement. Paper books belong to P5's PaperMarket. The recorder now also records the live aggTrade stream for 50 symbols.
- Change: Keep RLIMIT_AS 1 GiB per lab worker, SIMULATION <= 1 GiB and no bulk Decimal bars. Replace 'memory-high 5 GiB' with the measured limits (P20 FN33-containers/FN35, MX-2). Point the paper-books line at P5's PaperMarket (no second book store). Re-measure the recorder's memory with the aggTrade stream.
- Protection that remains: Per-process memory caps; the router never runs out of memory because of the lab.
- Evidence: AGENTS router list (trader-vps memory-max 14 GiB); approved P20/FN33-containers (p17 PLAN.md l.2126ff); readme AGGTRADES-LIVE-STREAM-20261124 (l.2288); origin/main src/trader/adapters/paper/market.py.

**BT-CROSS/RC-DISK: Disk table under the 200 GiB lab cap (Stage 2 aggTrades 66 GB with a 70 GiB sub-cap; total 175-185 GiB; 869 GB free)** (plan 1412-1427) -> **OBSOLETE**
- Why: Later decisions overtake the Stage 2 row and the totals. aggTrades cover the top 50 with full history (~396 GB zipped, kept zipped; ~681 GB free measured 2026-11-24). Downloads measure the listing sizes first, keep a free-space floor and stop and ask if the data does not fit. '869 GB free' is stale.
- Change: Replace the table with the measured listing sizes and the free-space floor rule. Keep the caps on lab-derived files (bundles 20 GiB, decoded caches 20 GiB, download scratch 5 GiB, normalised chunks) under the 200 GiB lab cap.
- Protection that remains: The NVMe never fills; the lab's own files stay capped.
- Evidence: readme-answers MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124 (l.2278-2280), AGGTRADES-TOP50-20261124 (l.2282-2284); learning defaults row l.163 (Lab disk cap 200 GiB).

**BT-CROSS/RC-GATE: Linux gate cost: +200-300 s per leg, thorough exit +10-20 min once, arm64 spot +60-120 s** (plan 1442-1445) -> **SIMPLIFY**
- Why: Per-task whole gates and arm64 spot growth are replaced by focused legs and native router-pytest; the whole gate runs once per phase.
- Change: Per-leg growth is paid once in the final-train whole gate. Heavy replays and Monte Carlo run under the thorough profile once at the phase verifier, not per task. The arm64 spot line becomes native router-pytest for router-specific tasks (BT-GATE-ARM64).
- Protection that remains: Deep cases still run once on the final source.
- Evidence: ONE-FINAL-TRAIN-20261109; tests/conftest.py l.43 (thorough profile).

**BT-CROSS/Q4: Stage 2 sizes: aggTrades top 30 for 12 months (56 GB) plus crash days, metrics 12 months, bookDepth 30 symbols** (plan 1464) -> **OBSOLETE**
- Why: The aggTrades part is superseded: top 50, full history, ~396 GB zipped, kept zipped, plus a live aggTrade stream for the same 50.
- Change: Use AGGTRADES-TOP50-20261124 for aggTrades; the metrics and bookDepth parts of the Q4 default stay (mirror stage 2).
- Protection that remains: Disk floor and measure-first rule.
- Evidence: readme-answers l.174, l.2284, l.2288; .cache/archive/mirror.py l.17-22.

**BT-CROSS/Q14: 30 days of paper and 7 clean reconciliation days before GO LIVE** (plan 1474) -> **OBSOLETE**
- Why: Overridden by him: live from the first day.
- Change: Remove; the readiness page is informational (AMENDMENT 1).
- Protection that remains: Reconciliation must be clean at the GO LIVE moment; hard limits; probation size.
- Evidence: readme-answers l.197; PLAN l.1525-1529.

**BT-CROSS/Q15: Real-money ladder 10/25/50/100% applied by him with one tap** (plan 1475) -> **OBSOLETE**
- Why: The ladder is automatic (code criteria plus no objection from the brains; reductions immediate), and there is no ladder fraction for accounts below 1,000 USD.
- Change: Use the automatic-ladder text (AMENDMENT 1 l.1531, row 200) with the row 186 small-account rule; the 45 days / 100 trades criteria stay.
- Protection that remains: Staged allocation, immediate reductions, Freeze switch, hard limits.
- Evidence: readme-answers l.186, l.200; PLAN l.1531.

**BT-CROSS/U10-02: dstream legacy /ws path may be decommissioned** (plan 1497) -> **OBSOLETE**
- Why: Lane D F11 CONTRADICTED it: dstream /ws is not decommissioned. The recorder uses the documented combined dstream /stream for COIN-M.
- Change: Close; apply the F11 task-text corrections.
- Protection that remains: Documented paths only.
- Evidence: PLAN l.1550, l.1574; tape_recorder.py l.135.

**BT-CROSS/U10-14: Historical brackets, filters and fee schedules not published** (plan 1509) -> **OBSOLETE**
- Why: Settled by F35: no historical source exists, and keyless BT4 snapshots hold filters but no brackets (leverageBracket is signed).
- Change: Close; FILTERS_CURRENT stays permanently; drop 'brackets' from the keyless snapshot claim.
- Protection that remains: Label on every affected result.
- Evidence: PLAN l.1563.

**BT-CROSS/U10-19: numpy SIMD differences under QEMU vs the A72** (plan 1514) -> **OBSOLETE**
- Why: Emulation is banned and gates use no numpy. The native seal check is in the final-train router run.
- Change: Close.
- Protection that remains: Native seal reproduction (BH2, Q5).
- Evidence: readme-answers l.1459; PLAN l.1568.

**BT-CROSS/U10-22: Router line throughput while the import runs beside live streams** (plan 1517) -> **SIMPLIFY**
- Why: The history worker has run on the router since 2026-10-15 and now runs daily at full speed. HISTORY-DAILY-FULLSPEED requires the resulting throughput to be measured anyway.
- Change: Settle it from the existing mirror/recorder logs and the HISTORY-DAILY-FULLSPEED measurement, with no separate first-night experiment.
- Protection that remains: Measured throughput; recorder gaps visible through gap rows and MONITOR-ALERT-EARLY.
- Evidence: readme-answers l.175, l.2342; PLAN l.1570 (F42).

**BT-CROSS/U10-24: COIN-M 5m statistics endpoints (paths, parameters, history depth)** (plan 1519) -> **OBSOLETE**
- Why: Settled: F14 VERIFIED, with the I1 correction (weight 1, latest 30 days).
- Change: Close; apply I1 to PLAN l.850 and l.1434.
- Protection that remains: Documented endpoints and weights.
- Evidence: PLAN l.1552, l.1575, l.1598-1600.

**BT-CROSS/COMP-P12-P13: Dispositions of the Phase 12/13 external-component obligations (about 10 projects)** (plan 1618-1666) -> **DECIDED**
- USER 2026-11-26: TA-Lib as a test-only indicator oracle; QuantStats as the report adapter only if a measured gap exists, otherwise REFERENCE_ONLY; Cryptofeed, CCXT, Freqtrade, Hummingbot, Jesse and TradingAgents/AI Hedge Fund close as REFERENCE_ONLY with one short recorded comparison each linked to an existing BT test (no code import).
- Why: P12/P13 carry obligations for DuckDB, Cryptofeed, CCXT, TA-Lib, Freqtrade, QuantStats, Hummingbot, Jesse, TradingAgents/AI Hedge Fund and NautilusTrader. Each needs frozen source, a license check, a measured gap and a deliverable: heavy for one home-router project. Only his word per item can remove or narrow one (SPEEDUP-13 #11).
- Change: Recommended default: TA-Lib as a test-only indicator oracle, and QuantStats as the report adapter only if a measured gap exists (otherwise REFERENCE_ONLY). Cryptofeed and CCXT (the deployed recorder and mirror already cover feeds and backfill), Freqtrade, Hummingbot, Jesse and TradingAgents/AI Hedge Fund close as REFERENCE_ONLY, with one short recorded comparison each linked to an existing BT test (no code import, no paid or LLM calls). DuckDB and NautilusTrader get NOT_SELECTED with a short measured rationale (chunk files chosen; same-code FM2 is authoritative) unless a measured gap appears. Phase 13 comparisons are made against P5's PaperMarket.
- Protection that remains: Every capability still covered by our own tested code; no obligation silently dropped.
- Evidence: SPEEDUP-13 #11 (docs/handoff-archive/HANDOFF-history-20261118.md l.2013); readme ALL-OPEN-WORK-ACK-CODEX-20261123 ('item11 still requires the user's decision for each'); p17 SIMPLIFY-PROPOSAL l.778 (same pattern for P17).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| BT-CROSS/BT-GATE-ARM64: arm64 leg for file I/O, timing, golden seals and determinism; append to ARM64_SPOT_TESTS | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The approved P17 revision kept exactly this clause. CROSS/GATE-B-ARM64 (SIMPLIFY changed to KEEP by its skeptic, p17 SIMPLIFY-PROPOSAL l.953) says: nothing is cut, the arm64 marking already limits the leg to router-specific tasks, and main's arm64 command alrea |
| BT-CROSS/S2: No downloads: tests no network and no AI; trimmed fixtures with a source line; archive fet | KEEP | No network or AI in tests and source-tagged fixtures are cheap, real protections (reproducibility, no paid calls). |
| BT-CROSS/S3: Exchange read-only; PaperBroker, shadow engine and lab send zero non-GET (transport spy);  | KEEP | The LIVE boundary and 'no real order from tests' are on the baseline KEEP list (P17 CROSS/LAW-3 KEEP). |
| BT-CROSS/S4: L0 purity: no I/O, no clock, Decimal money, no numpy (contract AR-D-01-L0-NONUMPY) | KEEP | A static import contract, not a runtime self-check. It keeps the shared kernels deterministic and the same in lab and live. |
| BT-CROSS/S5: Same code: the lab never re-implements a decision kernel (LAB-3); STOP if a kernel is not  | KEEP | Testing the same decision code that trades is what makes a backtest honest (no look-ahead or cost drift between lab and live). It is enforced by architecture, not by a runtime fence. |
| BT-CROSS/S6: Determinism: explicit Decimal Context, restricted float ops, no random/hash()/id()/set ord | KEEP | Seals make trial counts and results reproducible. A laptop run counts only after the router reproduces it bit for bit (Q5, row 174), which needs cross-platform-safe arithmetic. These are cheap coding rules in sealed paths, not self-tamper checks. |
| BT-CROSS/S7: Configuration: new keys class H, AI NEVER, HUMAN rows only, 'proposed default' label; regi | KEEP | The AI may not change limits or promotion criteria. This is on the KEEP list (limits on what the bot may change by itself). |
| BT-CROSS/S7-PROMO: promo.* keys need LE0 first | ALREADY_DONE | origin/main src/trader/config/registry.py l.264-274 (NamespaceRule 'promo.' KeyClass.H, AiReach.NEVER, human_rows_only=True). |
| BT-CROSS/S8: Labels on every result row (model versions, data tier/hash, limit-set hash, seed, book, HY | KEEP | Honest costs and validation: pooling across fill/cost versions, or an unlabelled proxy, overstates evidence. The fields are cheap. |
| BT-CROSS/S9: Money display: no backtest/sim/paper/shadow figure as his balance or USD PnL; bench.* neve | KEEP | Protects him from being misled about real money (P17 CROSS/LAW-6 KEEP). |
| BT-CROSS/S11: Test budget: property files <= 3 s at dev profile; heavy replays and Monte Carlo in the th | KEEP | Cheap, and it keeps the gate fast on the router. The profiles exist. |
| BT-CROSS/S12: Encoding: every open names encoding='utf-8'; canonical JSON escapes non-ASCII | KEEP | Real portability rule, already enforced statically, so it costs nothing extra. |
| BT-CROSS/S13: Honesty: evidence tags, UNVERIFIED labels, 'hypothetical', never 'profitable' | KEEP | Cheap; M§83 no guarantees. |
| BT-CROSS/BH1: Leakage: forming bar, 5m lag, funding before its time, universe by today's volume, future  | KEEP | No look-ahead is on the baseline KEEP list for backtesting. Each case is a real way to fake an edge. |
| BT-CROSS/BH3: Data integrity and survivorship: republished files, stray/truncated zips, checksum mismatc | KEEP | External data validation is on the KEEP list. |
| BT-CROSS/BH4: Fill realism: touch fills, decision price, maker at T0, router latency on exchange stops,  | KEEP | Honest costs are on the KEEP list for backtesting. Optimistic fills are the usual false edge. |
| BT-CROSS/BH5: Statistics: N understated, trials outside the ledger, CASH column missing, unclipped e-pro | KEEP | Out-of-sample validation and multiple-testing honesty are on the KEEP list. |
| BT-CROSS/BH-REPORT: Short hardening report added to the phase report | KEEP | Cheap evidence record. |
| BT-CROSS/RC-BENCH: Laptop micro-benchmarks and the estimated router factor (4-8x per core) | KEEP | Useful planning numbers; measuring before changing is the rule. |
| BT-CROSS/RC-CPU: CPU table (normalise Stage 1, SL-C1, 1m only for finalists, LE10, CSCV/bootstrap, fill cor | KEEP | These are estimates, and the finalists-only 1m rule is already a proportionate cut for 3 A72 lab cores. |
| BT-CROSS/RC-NICE-PAUSE: Lab at nice 19 and SCHED_IDLE if honoured; pause when core loop-lag p99 > 50 ms | KEEP | Protects the trading core from lab load on a shared router (a real resource race). |
| BT-CROSS/RC-NET: Network and Binance request weight (archive, 5m statistics, depth rotation, exchangeInfo,  | KEEP | The IP weight budget is a real external limit (risk of an IP ban). |
| BT-CROSS/RC-CANNOT: What a home router cannot do (sub-0.5 s moves, queue priority, pre-recording sub-second re | KEEP | Honest limits, cheap. |
| BT-CROSS/Q1: Fix the recorder's decommissioned USD-M liquidation URL | ALREADY_DONE | readme-answers row l.174 ('Q1 DONE the same day'); origin/main deploy/router/tape_recorder.py l.7-12, l.134-135, l.582-593. |
| BT-CROSS/Q2: One approval per stage with a manifest instead of 100,000 prompts | ALREADY_DONE | readme-answers l.174-175, MORE-MARKET-DATA-ALL-HISTORY (l.2280), HISTORY-DAILY-FULLSPEED-20261125 (l.2342); .cache/archive/mirror.py l.1-35. |
| BT-CROSS/Q3: Keep normalised liquidation/5m history forever, prune raw tape after 90 days | ALREADY_DONE | readme-answers l.174 (Q3). |
| BT-CROSS/Q5: Gate evidence only from a router run or a router-reproduced laptop run | ALREADY_DONE | readme-answers l.174 (Q5), l.1459. |
| BT-CROSS/Q6: LIQUIDITY_PROXY only in BACKTEST and SIMULATION | ALREADY_DONE | readme-answers l.174 (Q6). |
| BT-CROSS/Q7: ASSUMES_ARMING in BACKTEST/SIMULATION only | ALREADY_DONE | readme-answers l.174 (Q7), l.173. |
| BT-CROSS/Q8: Measure the per-order new-connection cost; Phase 5 decides pre-opened connections | ALREADY_DONE | readme-answers l.174 (Q8). |
| BT-CROSS/Q9: Liquidation = loss of the whole isolated margin | ALREADY_DONE | readme-answers l.174 (Q9). |
| BT-CROSS/Q10: Promotion gates use STRESS costs | ALREADY_DONE | readme-answers l.174 (Q10); PLAN l.1528. |
| BT-CROSS/Q11: Record spreads, depth snapshots and 1 s marks from now | ALREADY_DONE | readme-answers l.174 (Q11); origin/main deploy/router/tape_recorder.py l.22-25, l.933-1002. |
| BT-CROSS/Q12: Program-level DSR >= 0.50 and e-LOND | ALREADY_DONE | readme-answers l.174 (Q12). |
| BT-CROSS/Q13: Monte Carlo drawdown gate tied to his 10% limit | ALREADY_DONE | readme-answers l.174 (Q13), l.186 (drawdown 10%). |
| BT-CROSS/Q16: Virtual USDC/COIN-M wallets in BACKTEST and SIMULATION only | ALREADY_DONE | readme-answers l.174 (Q16). |
| BT-CROSS/Q17: Extra crash days plus top 10 from the data | ALREADY_DONE | readme-answers l.174 (Q17). |
| BT-CROSS/Q18: SL-C3 FOMC now, CPI/payrolls later; SL-C4 forward-only | ALREADY_DONE | readme-answers l.174 (Q18); PLAN l.1566, l.1611-1613. |
| BT-CROSS/Q19: Treat SL-C1's 2026-06-17..10-15 window as used; judge on older history plus forward shadow | ALREADY_DONE | readme-answers l.174 (Q19). |
| BT-CROSS/Q20: Line speed and data cap | ALREADY_DONE | readme-answers l.175, HISTORY-DAILY-FULLSPEED-20261125 (l.2342). |
| BT-CROSS/PD-LABUID: Planner: lab uid and per-job start through the supervisor (image change under LX D3 with h | KEEP | A separate uid for lab and SIMULATION workloads is OS isolation (KEEP list); approved P18 FN18-d creates uid 1005 lab. |
| BT-CROSS/PD-CHUNKS: Planner: chunk files instead of market.db | KEEP | Simple immutable files; no second database writer (SW-4). |
| BT-CROSS/PD-ZIPS: Planner: zips deleted after verification | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): The cited evidence does not overtake it. The mirror docstring (.cache/archive/mirror.py l.6-7) says 'The program's own importer (task BT5) normalises these files later; until then the zips are kept'. That matches the planner's delete-after-verification rule; it |
| BT-CROSS/PD-900S: Planner: 900 s availability for 5m statistics until measured | KEEP | A conservative no-look-ahead bound until first_seen is measured. |
| BT-CROSS/PD-WF: Planner: class-based WF windows (A-D) | KEEP | Out-of-sample validation is KEEP. AMENDMENT 1's E8 (one fixed holdout from 2025-10-01, WF 12 months train / 3 months test 'for every family') may conflict; see the open questions. |
| BT-CROSS/PD-DISPLAY: Planner: R, bps and counts only for paper display | KEEP | Honesty: no USD figure from paper looks like his money. |
| BT-CROSS/U10-01: Router liquidations/um empty and cm holding merged USD-M events | ALREADY_DONE | readme-answers l.174; origin/main deploy/router/tape_recorder.py l.7-12. |
| BT-CROSS/U10-03: 'largest' vs 'latest' liquidation per symbol per second | KEEP | Moot for the design: the stream is labelled SAMPLE either way (F09 still unverified). |
| BT-CROSS/U10-04: Router per-core speed; nice/SCHED_IDLE honoured; memory | KEEP | Per-core speed is settled (P10 AMENDMENT 1 benchmark). nice/SCHED_IDLE and lab memory still need a native measurement before BT20 and production lab jobs. |
| BT-CROSS/U10-05: TLS handshake cost on the fresh write path (~105 ms) | KEEP | Feeds the latency model; Q8 left the decision to Phase 5. |
| BT-CROSS/U10-06: Publication lag of the 5m statistics | KEEP | No look-ahead depends on it. The deployed recorder has no first_seen field yet. |
| BT-CROSS/U10-07: bookDepth and metrics columns; metrics create_time semantics | KEEP | Still unverified (F29); a cheap header check on the first mirrored file settles it. |
| BT-CROSS/U10-08: Whether archive aggTrades carry nq | KEEP | F30 was withdrawn on review, so it is still unverified; the BT5 header check decides. |
| BT-CROSS/U10-09: .CHECKSUM is sha256sum format | ALREADY_DONE | PLAN l.1559; .cache/archive/mirror.py l.30-34, l.408-421; readme l.175. |
| BT-CROSS/U10-10: COIN-M liquidation formula | KEEP | Still unverified (F32). It affects only backtest virtual COIN-M wallets until he funds COIN-M (Q16). |
| BT-CROSS/U10-11: His real fee tier | KEEP | The reader code is on main, but the value needs his signed key (his act). STRESS costs apply meanwhile. |
| BT-CROSS/U10-12: Exchange-internal algo trigger latency (50/3000 ms) | KEEP | Only real stop fills settle it (F28); STRESS uses the slow value. Live from the first day means calibration starts with the first fills. |
| BT-CROSS/U10-13: Impact Y = 1.0 and own-depth tau 10 s | KEEP | Needs BT19 and live fills (F34). |
| BT-CROSS/U10-15: Move sizes of the extra crash days | KEEP | The BT13 selector on the archive settles it (F36). |
| BT-CROSS/U10-16: SL-C3 event count; SL-C4 announcement source | KEEP | The FOMC part is verified and SL-C4 is settled as FORWARD_ONLY. CPI/payroll times still need the TR Q14 probe. |
| BT-CROSS/U10-17: Line speed and data cap | ALREADY_DONE | readme-answers l.175. |
| BT-CROSS/U10-18: Delisted symbols with no archive folder | KEEP | Unknowable; the residual SURVIVORSHIP_RISK label is the settlement. The mirror already fetches the delisted folders that exist. |
| BT-CROSS/U10-20: Decimal per-update cost of the LE1 kernel at gate scale | KEEP | Measure before relying on it (F41). LE1 is on origin/claude/le1-le2 (PR44), not merged. |
| BT-CROSS/U10-21: CCR2116 cpu-list numbering vs the logical plan | KEEP | A deploy check, needed only if cpu pinning is used (F24); container limits come from native measurement (P20 FN33). |
| BT-CROSS/U10-23: 0.15 s see-latency is one-way, bounded by the 75 ms offset | KEEP | Needs the BT17 stream-lag measurement (F43). |
| BT-CROSS/U10-25: Whether P10-11 put the trigger engine, features and regime in L0 (H-3) | KEEP | Mostly settled: plan_vocab, plan_eval, scan_features, regime_v1 and surge are L0 modules on main. rule_specs, intent_of_plan and available_ns/prefix invariance are not, so BT12's STOP check still applies. |
| BT-CROSS/AM1-GOLIVE: AMENDMENT 1: no minimum paper period; reconciliation clean now; paper/shadow in parallel;  | KEEP | This is his decision (live from the first day). One clause is overtaken: real money waits for all 20 phases plus the hardening round, not phase 19. |
| BT-CROSS/AM1-CANON: AMENDMENT 1: Strategy Lab testing order (baselines first, matched random entries), E8 hold | KEEP | Out-of-sample validation against baselines is KEEP. Its E8 scope against the class windows is an open question. |
| BT-CROSS/AM1-LADDER: AMENDMENT 1: Q15 ladder automatic; steps down immediate; restart at 10% after a drawdown r | KEEP | His decision; P4/P5 own it. Later row 186: no ladder fraction for accounts below 1,000 USD. |
| BT-CROSS/AM1-XVENUE: AMENDMENT 1: cross-venue confirmation on Bybit and OKX history (CONFIRMED / BINANCE_ONLY / | KEEP | Real out-of-sample validation; costs CPU only. |
| BT-CROSS/AM1-CAPACITY: AMENDMENT 1: strategy capacity estimate | KEEP | Honest costs at size; limits allocation to capacity. |
| BT-CROSS/AM1-CANDIDATES: AMENDMENT 1: new lab candidates SL-C7 lead-lag, SL-C8 funding divergence, SL-C9 many small | KEEP | Product scope he asked for, under the same gates. |
| BT-CROSS/AM2: P12 AMENDMENT 2: shadow engine BT-20 = LE9 also serves SI21 twins; pinned CeilingView fixt | KEEP | It already deduplicates (one shadow engine for BT20, LE9 and SI21), and backtests use the real limit view. |
| BT-CROSS/VERIF-1023: VERIFICATION 2026-10-23 lane D (F01-F44, CONTRADICTED F11 and I1) | KEEP | Evidence record. Its corrections are used above (U10 rows). |
| BT-CROSS/VERIF-REVIEW: Lane D review corrections (F30 withdrawn, I1 wording, 'Settles' read as 'Concerns') | KEEP | Evidence record; it wins over the lane D section. |
| BT-CROSS/AM-EXT: AMENDMENT EXTERNAL-COMPONENTS-20261107 (DuckDB, Cryptofeed/CCXT, TA-Lib/Freqtrade, QuantSt | KEEP | User-approved obligations. SPEEDUP-13 #11 lets a removal happen only with his word per item (see COMP-P12-P13). |
| BT-CROSS/AM-HB: AMENDMENT HUMMINGBOT-20261108 (reference for fills, fees, paper behaviour, market-making) | KEEP | User-approved reference obligation; it installs no runtime. |
| BT-CROSS/AM-JESSE: AMENDMENT JESSE-20261108 (no-look-ahead reference cases, rule significance, Monte Carlo ro | KEEP | User-approved reference obligation; no executor installed. |
| BT-CROSS/AM-AGENT: AMENDMENT AGENT-ENGINE-REFERENCES-20261108 (TradingAgents/AI Hedge Fund timing cases; Naut | KEEP | User-approved; the NautilusTrader part is already conditional ('only if useful'). |
| BT-CROSS/AM-CPE: AMENDMENT COMPONENT-PHASE-EXIT-20261108 (close every component obligation before phase exi | KEEP | User rule. It already says to reuse evidence and not repeat passed work. |
| BT-CROSS/Q-HEADER: Section 9 header: recommended default taken unless he says otherwise | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- COMP-P12-P13: approve the recommended disposition of each Phase 12/13 external-component obligation (SPEEDUP-13 #11 needs his word per removal or narrowing).
- Walk-forward scope: AMENDMENT 1 takes E8 (one fixed holdout from 2025-10-01, WF 12 months train / 3 months test 'for every family'), while section 4.5 and the planner decision use class windows A-D with a rolling locked test. Recommended reading for the phase owner to confirm: E8 applies to the knowledge-canon families, and the other lab rules keep the class windows. Both keep a holdout looked at only once.
- Disk caps: the 200 GiB lab cap (learning defaults) cannot hold the ~396 GB zipped aggTrades history of AGGTRADES-TOP50-20261124. Recommended reading: the cap covers lab-derived files (bundles, decoded caches, normalised chunks, scratch), and the raw archive falls under the NVMe free-space floor of MORE-MARKET-DATA-ALL-HISTORY.
- For the BT17 part (outside this range): sections 5 and 8 name a PaperBroker, while P5 already has PaperMarket on main (src/trader/adapters/paper/) and the full native PAPER path on PR216 (not merged). The BT17 reviewer should decide whether PaperBroker is only P5's PaperMarket used by the paper books.
