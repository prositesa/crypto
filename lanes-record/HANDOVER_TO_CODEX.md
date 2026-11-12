# Claude 85437152 handover to Root/Codex 01a187fc (decision HANDOVER-AT-98-20261112)

Written 2026-11-12 21:11 UTC. Claude stopped every workflow, Docker leg and background job when its weekly all-models usage reached 98%. Everything below passes to Root/Codex. Reuse every recorded check; re-run nothing without a changed input.

## 1. Native PAPER PRIMARY receiver (Phase 5, E2E path)

- primary_head: c52642540 (origin claude/p5-primary-receiver) = 1b8d70c3c + Root's Q2 capture patch R2 4f887ca5 as written (25c613d36) + the project formatter's one-line split (pre-gate RED only on ruff format)
- primary_steps: stage 1 d838e68d2 (Store-level completion: paper_risk.py, paper_order_records.py, new paper_primary_effects.py, 2 tests); S0 = ordinary merges of exact 04e44aca2, bee85fd0c, 471a58ea9 (docs conflicts kept both sides) + union 5477beb7 as written = 3fa4d014b; be076ee02 = Root's minimal install-clock patch 385aff29 (union regression: genesis install raised PAPER_ECONOMIC_ORIGINAL_INSTALL_VENUE_REQUIRED; localized by DIAG-prim6-cc4-A no-union clean of it vs DIAG-prim5-uonly-A union-only failing); 1b8d70c3c = typed boundary in _economic_originals (exact InvalidCommit PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED -> NativePaperFinancialUnavailableError PAPER_ECONOMIC_ORIGINAL_SURFACE_REQUIRED, not chained; causal pair DIAG-mem-d838-line-A 235 MB vs DIAG-mem-d838-long-A 4.2 GB kill); 25c613d36 = Root's Q2_SHARED_DATA_CAPTURE_R2.patch 4f887ca5 (HANDOFF 20:37 UTC); c52642540 = ruff format of that condition only
- primary_legs: RUNNING at the time of writing: PRE-prim-1b8-A/B (focused, 12 paths vs 3fa4d014b, frozen W c85-prim-1b8); then Claude's reserved ONE H1-H5 baseline tests/hardening on 1b8d70c3c, PRE-prim-1b8-H-A/B from frozen W c85-prim-1b8h. Read their receipts in .cache/integration/receipts/ and logs under .cache/linux-gate/<label>/ in those worktrees; reuse, do not re-run; c52642540: pre-gate GREEN static vs 1b8d70c3c, 21 affected paths (frozen W c85-prim-c52), focused legs NOT run yet
- primary_next: (1) focused Linux legs A/B of the pre-gate affected set of 1b8d70c3c against 3fa4d014b from frozen W .claude/worktrees/c85-prim-1b8; (2) the older functional setup failures seen on f82/d838/cc4 under laptop load ('actual native history/quality unavailable ... state=UNKNOWN', 'usdm_funding_history TIMEOUT', 'FUNDING_CUT_NO_LONGER_CURRENT') are NOT explained yet: they never appeared on the router because 3fa failed earlier; measure them on the router on 1b8d70c3c; (3) stage-2 slices from the revision 5 design once its reviews pass, starting at S0b on 1b8d70c3c
- revise5: running (workflow wf_e69b5321-24b); boundary answer delivered (CLAUDE_STAGE2_BOUNDARY_ANSWER_20261112.json 1cf17fd1), Root accepted it with one correction (ROOT_STAGE2_BOUNDARY_RESPONSE_20261112.json 4cb3d807: protection_delivery_lent returns False for a returned/revoked/expired capture and refuses only a forged one)
- root_inputs_pending_in_design: Root's ROOT_STAGE2_REMAINING_DECISIONS_20261112.json (5895cb4c: Q1a ACK v1 MARKET host/replay; Q1b ACK QUERY source/Saved/fill schema with explicit original receiving-boot provenance; Q4 ACK protection-only HELD pre-S9 step then same-runtime fresh stage; Q5 ACK the one existing loan boundary with original role/issuer and thread-correct custody; Q8 NO) and the returned-original predicate correction (ROOT_STAGE2_BOUNDARY_RESPONSE_20261112.json 4cb3d807) arrived after revision 5 started: apply both to its result before building slices
- Leases passing to Root/Codex: src/trader/store/repos/paper.py, src/trader/store/repos/paper_risk.py, src/trader/risk/native_paper.py, src/trader/sys/service/paper_financial_source.py, paper_runtime.py, paper_service.py, paper_order_records.py and the new paper_primary_effects.py, on branch claude/p5-primary-receiver.
- Design rounds and Root's decisions: .cache/claude-85437152/p5-primary-receiver/ (DESIGN_WORKFLOW_RESULT, STAGE2_DESIGN_RESULT, STAGE2_REVISION_RESULT, STAGE2_REVISION4_RESULT + STAGE2_DESIGN_R4.md, CLAUDE_STAGE2_BOUNDARY_ANSWER_20261112, ROOT_* files); revision 5 results land in the workflow journal named in LANES_STATE.json under p5-stage2-revise5.
- Diagnostic receipts (all DIAGNOSTIC, never qualifying) in .cache/integration/receipts/: PRE-prim-d838-A/B (RED, 4g kill), DIAG-issuer-f82-A/d838-A, DIAG-svc-f82-A/d838-A, DIAG-fail-f82-A/d838-A, DIAG-prim6-3fa-ARM-B (router), DIAG-mem-3fa-A, DIAG-prim6-cc4-A, DIAG-prim5-uonly-A, DIAG-mem-d838-line-A, DIAG-mem-d838-long-A, DIAG-mem-d838-short-A; their logs sit under .cache/linux-gate/<label>/ inside the frozen worktrees .claude/worktrees/c85-prim-{f82,d838,s0f,s0g,cc4,be0} and c85-u-only.

## 2. Phase lanes 7-20 (agent lanes, record in this folder)

Evidence level: pre-gate static part only; tests UNRUN-PENDING-LINUX; nothing merged to main, no PR. How to continue a lane from its exact stopping point: README.md in this folder. Full agent results: results/<lane>.json; uncommitted work of cut-off agents: wip/<lane>/*.patch.

### p10
- lane branch: claude/p10-lane at 7e7276eff46fdf396539368a594279b1dcdea7af; slice branches on origin: 10
- agents: 35 (31 finished, 4 cut off at the stop); last plan plan:p10:r4 no_more_buildable_work=False
  - cut off: build:p10:r4:p10-op6r-cadence-r4a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_ad086c08-b64-22 (exists=True)
  - cut off: build:p10:r4:p10-swing-measures-r4b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_ad086c08-b64-23 (exists=True)
  - cut off: build:p10:r4:p10-trading-range-r4c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_ad086c08-b64-24 (exists=True)
  - cut off: build:p10:r4:p10-bar-context-r4d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_ad086c08-b64-25 (exists=True)
  - BUILDABLE_NOW: OP6-R part 2b evaluator: LR-5 stale-symbol cross cadence (product plan_eval._Pass.advance/first_memory and the oracle, changed independently), the illiquid-symbol named golden with 0/1/5 ClockTicks and an S1/S2 republish (MISSED_GAP with a gap in the silence), test_r1_a_stale_side_at_activation_is_no_known_false reversed, the property file 1 product==oracle property drawing optional ClockTicks, an
  - BUILDABLE_NOW: OP7-C knowledge part 4: WYK-F01 per-swing measures on the swing engine (Len/Dur/Spd, L/D/P/G, strength score S_i, SOT, the WYK-F01 UP/DOWN/SIDEWAYS label; BATCH-7.md:666-684) plus the r3c re-review MINORs: two docstrings, alignment() over mixed confirm prices, SwingPivot validation (slice r4b)
  - BUILDABLE_NOW: OP7-C knowledge part 5: W5-P03 point-in-time trading range with W5P1-11 nesting and W5P1-09 versioning as the L0 leaf trading_range (BATCH-5.md:655-671, A per BATCH-5.md:515), with its registration in plans_static and weis_waves added to the retained set; GLOSSARY 2.13 rows rgm_ (LR-9; PR #42 MERGED), wvr_ and the range prefix; the r3d re-review MINORs: zero-median guard test, divergence reading i
  - BUILDABLE_NOW: OP7-C knowledge part 6: NIS-C01 context gates as zero-weight DATA (CTX T1, EXT components, RANGE and edge, MAJ from completed HTF bars; BATCH-3.md:654-660) with exact EMA/RSI/ER at TA-Lib-documented seeds; plus the r3b defects: _series_head deque TypeError and taker_buy_volume > volume reported as EXACT; docstring corrections (slice r4d)
  - BUILDABLE_NOW: Oracle tf-aware state store: states keyed by (scope, kind, tf), a tf state aged one bar plus bar_grace like TriggerParams.state_age_ms, a frame on the oracle state Event and in support/bridge.py (BarFrame.NONE today), and paired product-vs-oracle cases for S5, S7 and C6 (r2a re-review and r3a review MINOR: the oracle reads S5 at the 2 h state age with no tf, fraction_eval.py:779-791)
  - BUILDABLE_NOW: B4-R04 open-interest conventions as zero-weight DATA (base units, COIN-M conversion, AGG/PERP_ONLY, dOI_W ranked against its trailing 90-day distribution as RISING/FALLING/FLAT, as-of joins, listing/delivery/LIQ exclusions, NO_TRADE on a stale poll; BATCH-4.md:973-980) beside scan_features.OpenInterestScan (scan_features.py:1131-1187)
  - BUILDABLE_NOW: B8-R05 context features without the Lab parts (YearPos with SHORT_HISTORY, Height%/Height_ATR, VolTrend, VolShape, BO_Vol, ExtremeVol, NearOpp from confirmed swing pivots, Apex%; BATCH-8.md:736-743), with breakout bar and pattern span as caller DATA
  - BUILDABLE_NOW: M2-36 shared detector output contract (type, degree, state, pivots with confirm times, levels, targets, volume flags; BATCH-4.md:1045-1049) as an L0 data model, with M4-064 (numeric OHLC only) and M7-32 (section 4.5 constant and sign pins) as pins
  - BUILDABLE_NOW: NIS-NA01 count-only registry of gap-dependent patterns (BATCH-3.md:128, 279); every listed pattern stays REJECT
  - BUILDABLE_NOW: Regime golden with a LOCK transition (r1b review MINOR; SP-7 already pins the published primary during a lock)
  - BUILDABLE_NOW: Remaining non-defect round-3 MINORs: BarState.INSUFFICIENT vs FeatureState.INSUFFICIENT_DATA spelling (scan_vocab enums are append-only and pinned, so no rename); bar_primitives sizes None when BREF == 0 while DOJI/UMBRELLA stay defined; the W5-P01 pace reading against BATCH-5 6.1
  - BLOCKED: WYK-G03 / VSA-D01 volume-data validity gate (BATCH-7.md:1237-1248) | blocked by: Check 3 (V_t > 50 x median with spread_rel < 1) needs the relative-volume baseline. CANON.md:430 E12 R1 marks its default DEFAULT TAKEN (needs sign-off), and it differs from BATCH-7.md:557-558 (8-week hour-of-week median) and BATCH-3.md:648. A gate built without that check would fail open. The lead 
  - BLOCKED: Relative volume RV/VREF (VSA-P0, NIS-C00 VREF), W5-P02 vol_norm and the W5-P01 ER field | blocked by: The same relative-volume baseline record (CANON.md:430 E12 R1 vs BATCH-3.md:648 vs BATCH-5.md:639); .cache write by the coordinator
  - BLOCKED: NIS-C08 level memory with cluster strength CS and convergence CONV | blocked by: Status conflict: BATCH-3.md:219 says ADOPT (MI-F16), CANON.md:66 SS-09 grades it LAB. The lead must record the reading in PLAN.md (.cache, coordinator)
  - BLOCKED: B4-R46 breadth excluding TradFi perpetuals | blocked by: scan_features.market_breadth counts the rows its caller gives; the exclusion belongs to the OP9 caller, which is blocked
  - BLOCKED: OP7 NIS-C02/NIS-C07/B8-R06 plan-validator vetoes (rr_min 1.5, sd_max 2 ATR, k_loc 0.5 ATR, structural stop vs risk budget) | blocked by: Needs plans that carry stop, targets and ATR: OP10 must decide the DecisionV1 plan-block form (PLAN LR-9) and OP12 needs the RuleBook
  - BLOCKED: OP7 NIS-C09 last-seconds flag and the OP6-C hot V1/V2 forms (LR-7 item 5, LR-10 8(d)) | blocked by: OP4 AggTradeEvent and the hot tier are not built; OP4 waits on PR #43 (claude/preserve-lanes-20261023 stream_seam/transport) and Codex marketdata branches
  - BLOCKED: OP6-C/OP7-C ParamSpec bindings (kappa, max ages, btc_state_max_age_ms hi = 70,000, k_f for CONFIRM_NOT_BOUND, BtcState/Surge/regime thresholds, knowledge-feature defaults) and OP6 intent_of_plan | blocked by: LE2 ParamSpec and rv_ (PR44 claude/le1-le2) are held until Phase 5/6 close. intent_of_plan also needs the plan's protection fields, whose form OP10 decides (PLAN LR-9)
  - BLOCKED: G-T10 (the Phase 3 weekend.json.gz through the real Replay) | blocked by: Needs OP11's TriggerEngine wiring (test_plan_eval_goldens.py:18)
  - BLOCKED: OP6/OP7 arm64 goldens in ARM64_SPOT_TESTS, and property files 1/2 measured on Linux leg B (LR-7 item 9) | blocked by: scripts/linux_gate.py is forbidden shared infrastructure; Docker and router runs are outside the lane
  - BLOCKED: Linux evidence for every lane slice (r1a, r1b, r2a, r2b, r3a-r3d; the mutation tables listed in the commit messages, unrun) | blocked by: The coordinator's x86 Linux Docker legs A/B with receipts from frozen worktrees (lane agents run no tests, lesson 82); then the router legs when Root releases capacity
  - BLOCKED: TA-Lib reference/comparison arm (AMENDMENT EXTERNAL-COMPONENTS P10 delivery; NIS-C00/NIS-C01 TA-Lib-equivalent definitions) | blocked by: New dependency: pyproject/deps/locks are forbidden, network downloads are forbidden, and the license plus the Python 3.14/ARM64 wheel qualification are open
  - BLOCKED: Hummingbot TWAP/maker-taker reference for Phases 10-11 (AMENDMENT HUMMINGBOT-20261108) | blocked by: The OP13 execution path is not built, and pinning the upstream source needs network
  - BLOCKED: COMPONENT-PHASE-EXIT checklist for Phase 10 (17-project allocation) | blocked by: Its evidence lives in .cache and the HANDOFF row (coordinator only); the TA-Lib and Hummingbot items are open
  - BLOCKED: HB-01 re-send to the Phase 9 owner (C6 refs = SessionType without UNKNOWN; S5 needs ref UP/DOWN and a tf and is now admitted) and the cross-lane note on brain_outputs.py (claude/p09-lane also edits it; hunks disjoint) | blocked by: docs/HANDOFF.md is forbidden to lane agents (coordinator)
  - BLOCKED: L12 mutation tables for OP6-R, OP7-R and OP7-C (P14 = EQUIVALENT included) recorded under .cache | blocked by: .cache is forbidden to lane agents; the coordinator records them from the slice reports and the Linux runs
  - BLOCKED: OP1 universe/authority corrections and key namespaces; OP2b keys | blocked by: src/trader/config/keys.py and the registry are Codex hot files changed on open codex/p5-* branches
  - BLOCKED: OP2 integration onto current main and merge (PR45 claude/p10-op2 33799a53b) | blocked by: Since b11b12252 main has changed risk_evaluate, risk_intent, risk_inputs and risk_verify; risk_inputs, risk_replay and risk_verify are on open codex/p5-* branches; merges to main are FINAL TRAIN / Root
  - BLOCKED: OP3 Phase 5 amendments (IntentIntake origin PLAN, PLAN_EXPIRED, exit reasons) | blocked by: P5 E19 and the Phase 5 closure (Root)
  - BLOCKED: OP4 data extension, stream side (ALL_TICKERS, AGG_TRADE, PARTIAL_DEPTH, DepthFact.exact, the LR-5 continuity rule and the LR-10 4(c) tests) | blocked by: PR #43 stream_seam/transport reconciliation; marketdata files on open codex/p5-* branches; scope.py rows are Codex hot
  - BLOCKED: OP5 REST polls and the tape | blocked by: OP4, P4 R3, P5 E11; market_client/market_endpoints on open Codex branches
  - BLOCKED: OP8 scout service (keyless process, scout.sock, barstore) | blocked by: OP4; the L9 supervisor (PR #25) and SCOPE-NET rows (Codex hot); the container leg and the router are outside the lane
  - BLOCKED: OP9 core intel (hot lane, RegimeKeeper S3 = primary, BtcWatch S1/S2 contract LR-4 / LR-10 3(c), C6 publication LR-10 9(c), OppEngine, BrainCandidates per_day binding) | blocked by: OP8, P4 R11, B16 (needs P5 E17); Phase 5 closure
  - BLOCKED: OP10 brain hookup (DecisionV1 plan block, ArmingV1, arming cycle) | blocked by: B17 (needs P5-V), OP9, LE3; src/trader/agent/brain/** is owned by the Phase 9 lane
  - BLOCKED: OP11 ArmingBook/PlanBook/TriggerEngine, plan_records/plan_ports, NO_PRODUCER admission, the engine == run_plans composition test, the LR-4 six-token wiring test, the LR-5 demotion-gap test | blocked by: OP3, OP9, OP10, P5 E11-E13, LE5; plus the OP4 continuity tests (LR-10 4(b))
  - BLOCKED: OP12 RuleBook and code lineages v1 (crp3 margin, crp2 proxy conditions) | blocked by: OP11, LE5, LE6
  - BLOCKED: OP13 FastLane, prepared entries, perf, router probe (and P10-M0 router benchmark) | blocked by: OP12, the router M0 measurements (a user act), E14, E17; the perf/arm64 legs
  - BLOCKED: OP14 missed opportunities, path labeller, views; V10 Phase 10 exit | blocked by: OP11-OP13, LE4; the V10 router commands and the user's approval; Phase 5/6 closure
  - BLOCKED: OP15-OP18 position management, ExitEngine, brain reviews, Phase 11 campaigns; OP-H1..H5 hardening and OP-V | blocked by: manage_vocab.py/manage_eval.py and src/trader/plans/review.py are changed on open codex/p11-position-management and claude/p11-lane (Phase 11 owner); OP16-OP18 need OP11, E12, E19; hardening and V follow OP18

### p11
- lane branch: claude/p11-lane at e052644750dcea483256d7040d596ab4f376585c; slice branches on origin: 21
- agents: 71 (68 finished, 3 cut off at the stop); last plan plan:p11:r5 no_more_buildable_work=False
  - cut off: review:p11:r5:p11-btc-shock-r5d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cda99683-0fd-28 (exists=True)
  - cut off: fix:p11:r5:p11-review-misses-r5c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cda99683-0fd-29 (exists=True)
  - cut off: fix:p11:r5:p11-exit-order-r5b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cda99683-0fd-30 (exists=True)
  - BUILDABLE_NOW: OP18 crash-day replays X-M1..X-M3 on CAPTURED FX-4 trade+mark 1m (branch claude/p11-crash-days-r4b d13d72604, unmerged). Open: the re-review MAJOR (protection-first is vacuous; a REJECTED-stop subject exists today, and after r4a a re-prepare subject exists too) and the README budget MINOR (490,311 + 5,507 + 27,372 = 523,190 bytes)
  - BUILDABLE_NOW: PM-8/PP-8: one exit-before-cancel order in recover and handle (manager.py _successors ~904-923 sends the cancel first, so a failing cancel blocks the CLOSE; handle at 581 sends the cancel after a CLOSE fill with a stale state_ver); PP-4 min_qty dust in rebased_exit (manage_eval.py:1332-1353); a two-group recover golden with a _by_decision mutant
  - BUILDABLE_NOW: OP17 ReviewDue misses: an unexpected producer.prepare failure after the reservation commit spends a unit, clears wakes and raises no alert; a per-book first-missed-cycle alert for a MANAGE book when a FAST book is chosen (REQ-11-12); the REVIEW_QUOTA reason while units are held for FAST; weak oracles in test_review_quota_properties (check_p3 skip, P4 dedupe)
  - BUILDABLE_NOW: OP18/PM-7 on CAPTURED FX-4: BTC SHOCK_DOWN break-even for a multi-long cluster through PositionManager, and regime v1 reaching STRESS with hysteresis (enter at 0.70 for 3 bars, exit at 0.40, 4 h dwell), with the ReviewDue BTC_SHOCK/REGIME_FLIP wakes and their 30-minute dedupe (PLAN 2163, PM-7 1972-1979, OP17 2106-2109)
  - BUILDABLE_NOW: OP18 management-state read model: a pure projection of ManagementRecord and of ReviewQueueState into L0 rows for the Trading Center and 'ctl manage status' (M§ Trading Center: positions, orders, execution, entry, current price, PnL, risk, protection; no balance field, PLAN 556/2147). It is placed under AR-P-10/11 as trader/positions and trader/plans projections over a trader_domain row type
  - BUILDABLE_NOW: PP-8 in handle for every step: when an earlier step's confirmation (tighten_state_stop or trail_placed bumping state_ver) lands inside the same handle, the later steps of that decision (REDUCE, ADD_TRAIL) are submitted with a stale state_ver that P5 refuses (OP16 'a stale one is refused'); the port doubles do not model that refusal
  - BUILDABLE_NOW: progress() and _submit end a decided REDUCE, CLOSE or CANCEL_ENTRY on an external NOT_SENT while the position is open, and a time-windowed rule (funding window, invalidation fires once) may never decide it again; causal static trace first, fix only with a causal test
  - BUILDABLE_NOW: test_power_cut_day.py:1171: assert len(down)==1 is a schedule precondition that no variant can turn RED; move it into the downtime pin test or label it (optional MINOR)
  - BLOCKED: Lane-level pre-gate GREEN: 4 inherited lesson-6 lines (subprocess.run(timeout=...) with captured pipes) at tests/architecture/test_import_contracts.py:1073 and :1152, tests/unit/lab/test_lab_records.py:93 and tests/unit/learn/test_seq.py:169 | blocked by: These files belong to other owners: the shared architecture tests, the Phase 12 lab tests and claude/le1-le2's learn tests. Their owners must move these calls to run_bounded
  - BLOCKED: mistakes-ledger and AGENTS lesson entries for the PP-8 recover defect and the two review.py defects fixed in be5e3699c | blocked by: docs/spec/** and AGENTS.md are forbidden to lanes; the coordinator writes them
  - BLOCKED: Serve the management-state view through an admin verb / ctl manage status | blocked by: The E17 admin read surface and admin_composition.py are Root/Codex Phase 5 files, forbidden, on codex/p5-e17-admin-reads and other open branches
  - BLOCKED: Bring the lane's new L0 modules (manage_liquidation/params/cluster/facts/entry/review/pack/record/campaign) under the PLN-1/2/3 scans (L0_PLAN_FILES, tests/architecture/rules/plans_static.py:31-49) | blocked by: Shared OP0 architecture rule file; needs a HANDOFF notice and coordinator approval (PARALLEL WORK LAW item 4)
  - BLOCKED: OP15 remaining six tunables as ParamSpecs (trail.min_step_atr, trail.min_interval_s, time.soft_mu, funding.phi_hard, funding.phi, tradfi.pre_close_s) | blocked by: Decision: neither PLAN nor manage_vocab gives a closed range or grid (NO GUESSING)
  - BLOCKED: Register manage.* (class H) Settings keys and bind the ParamSpecs to the LE2 registry | blocked by: keys.py and deferred.py change on 11 open Phase 5 branches; learn_adapt.py is on claude/le1-le2
  - BLOCKED: Property file 3 runtime budget (at most 3 s at the dev profile, PLAN 2023) | blocked by: Needs a Linux Docker measurement by the coordinator; no Windows figure is evidence
  - BLOCKED: Confirm or resolve the 2 test_import_contracts.py frontier failures seen on the lane base | blocked by: Seen only in a Windows run, so a Linux leg comes first; contracts.py is also on codex/p5-native-async-publication
  - BLOCKED: Isolated-funding drift golden (F18 still UNVERIFIED, PLAN 2536) | blocked by: P5 must read the positionRisk isolatedWallet around one funding time on the router (venue read by Root or the user)
  - BLOCKED: OP16 Store repos for manage_action and ReviewQueueStore over the E4 journal | blocked by: P5 Store schema and migrations are owned by Root (Phase 5/6 first)
  - BLOCKED: OP16 wiring of PositionManager and ReviewDue into the service composition | blocked by: app.py, execution_bootstrap.py and oms_runtime.py are Root-owned and forbidden; P5 E12 composition is incomplete
  - BLOCKED: OP16 goldens on SimExchange through the real ExecEngine, and the replace-gap campaign | blocked by: P5 E12 and HO11-01..03; OP11 (Phase 10); the lane is not merged with main
  - BLOCKED: OP16 scope: PHASE_11_GRANTS SCOPE-LATER row and LATER_PHASE_CLASSES for ExitEngine; reconcile plan exits.py with trader/positions/manager.py | blocked by: tests/architecture/rules/scope.py is shared and changes on open branches; the naming is a decision
  - BLOCKED: OP17 brain ReviewV1 call (role POSITION_MANAGER, purposes FAST_REVIEW/MANAGE) and the real ReviewProducer | blocked by: OP10 (Phase 10) is not built; trader.agent.brain is the Phase 8 area with brain-lead review; PLN-10
  - BLOCKED: OP17 SET_TRAIL reading and MANAGE pack context records from Phase 10 producers | blocked by: Brain-lead decision; the OP4/OP7 producers are wired in Phase 10
  - BLOCKED: OP18 process kills TP-D, TP-E, TP-F (real SIGKILL) | blocked by: P5 E19 real-kill harness (Root) and OP11; TP-D and TP-E are P5 E12 first-fill and replace-gap paths
  - BLOCKED: OP18 X-M4 real cascade replay from the router tape | blocked by: No cascade recorded on the router tape yet; router access is Root's capacity
  - BLOCKED: OP18 TrainingExample fields (manage_record SCHEMA_GAPS exit_source, partials) | blocked by: learn_records.py is on claude/le1-le2 (forbidden); learning lead HLE-01
  - BLOCKED: OP18 entry-side assertions: the BTC-shock veto blocks new alt longs; daily-loss, drawdown and fast-budget limits; missed records; protected within protect.verify_deadline_ms or closed by Guard | blocked by: Phase 10 OP2/OP11/OP14 (risk files on claude/p10-op2 and claude/p10-lane) and P5 Guard/E12
  - BLOCKED: OP18 trailing state rebuilt from the exchange's algo orders on recovery | blocked by: Needs a P5 algo-order reconciliation read contract in ManagementExecutionPort (P5 owner decision)
  - BLOCKED: OP18 thorough exit (three property files at 10,000 examples, full crash days), arm64 and container acceptance; the Linux result of every lane test | blocked by: Linux Docker and router native runs by the coordinator or Root; no Windows test runs (lesson 82)
  - BLOCKED: Merge main into the lane | blocked by: Conflicts in forbidden shared files (pyproject.toml, docs/HANDOFF.md, tests/architecture/*); PR28 is held until Phase 5/6 close
  - BLOCKED: Hummingbot P10-11 component obligation | blocked by: Getting the upstream source needs a network download (not allowed); joint with the Phase 10 execution owners
  - BLOCKED: OP-H1..OP-H4 hardening adversaries and OP-H5 mutation testing | blocked by: Dependency order: after OP18 acceptance (PLAN 2209), which waits on E19, OP11, OP10 and native runs
  - BLOCKED: OP-V verifier and the user's ctl plans/manage/bench runs and approval | blocked by: OP-H5; router; user act

### p12
- lane branch: claude/p12-lane at 28df70481f7e5ae93201935286f57f6e481436a7; slice branches on origin: 17
- agents: 64 (63 finished, 1 cut off at the stop); last plan plan:p12:r4 no_more_buildable_work=False
  - cut off: fix:p12:r4:p12-lab-static-r4b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_937ae94a-4e2-33 (exists=True)
  - BUILDABLE_NOW: BT9 L0 CostTable builder: move r2c cost_table out of trader.labdata into trader_domain and close its review (slice r4a)
  - BUILDABLE_NOW: BT0 LAB-1/3/5/6 static rules: carry r1d onto the lane and close its rereview MAJOR and MINOR findings (slice r4b)
  - BUILDABLE_NOW: BT11 replay k-way merge and ReplayClock as pure L0 (move r1b out of the closed trader_lab), with a refusal latch and a ChunkStream-connected test (slice r4c)
  - BUILDABLE_NOW: BT13 crash-day selector and frozen hashed crash list as pure L0 (slice r4d)
  - BUILDABLE_NOW: BT10 fill_model rereview debt: the two surviving kind-collapse mutants (resting_limit_t0 passes OrderKind.RESTING_LIMIT to _RuleA), negative index accepted by fill_audit_record/fill_path, STRESS stop provenance (source_event_ref/match_ns taken from the trigger bar), undocumented _rejected_stop timing, vacuous stress-reject loop
  - BUILDABLE_NOW: BT13 L0 report-metrics kernel that emits the LabGateMetric names (concentration of positive contribution by symbol, day and regime; calendar-year positive fraction; regime bucket n_eff and UCB90; cost per trade in R; trades needed; with and without the top symbol), plus the lab_gate MINORs (integer domain for counts, stress 1x LCB naming)
  - BUILDABLE_NOW: BT13 L0 benchmark kernel (cash 0R, buy-and-hold and short-and-hold at matched volatility with fees and funding) and the cost/latency/slippage Monte Carlo (lognormal sigma_ln, stop-failure injection) over supplied per-episode inputs
  - BUILDABLE_NOW: BT11 chunk_stream rereview debt: quantity/taker sign and bound controls, a laziness control against a bulk from_bytes decode, the MAX_CHUNK_BYTES+1 decompress mutant, the row_count 0 control
  - BUILDABLE_NOW: BT6 rereview debt on merged rest_backfill, sync, epochs and filter_history: held bars proven absent, double-counted bars_outside_gap, funding NO_DATA window granularity, run_slot_async send-time checks, um/cm segment binding in _binds_day, SyncError typing of priors, UNEXPECTED scope, a SETTLING facts-only key silently dropped, onboardDate consistency, the strict/epoch refusal mutants
  - BUILDABLE_NOW: BT5 plan/importer debt: require_in_plan O(n^2), untested ZIP branches (encrypted flag, directory member, size mismatch), digest/compress reimplemented instead of BarChunk.digest()/compressed(), splitlines line semantics
  - BLOCKED: BT11 L0 ReplayMarketFacts core (serve only available_ns <= now and closed bars, else LookAheadError) over the existing brain_pack.MarketFacts port (src/trader_domain/brain_pack.py:677) | blocked by: slice r4c of this round (ReplayClock and merge in L0) must land on the lane first; buildable next round
  - BLOCKED: BT0 scope and contract part: PHASE_12_PACKAGES with trader_lab, trader.learn.lab and trader.simulation; PHASE_13 packages; pinned restricted lists; AR-P-12-LAB-NONET, LAB-EXACT, SIM and AR-P-13-SHADOW; ARCHITECTURE rows | blocked by: shared files on open codex branches: tests/architecture/rules/scope.py (lane :749), tests/architecture/test_tripwires.py (:862, :1512) and tests/architecture/rules/contracts.py (codex/p5-native-async-publication); pyproject.toml is forbidden
  - BLOCKED: Lane-base architecture failures reported by reviewers (test_import_contracts phase_5/phase_10 frontier for trader.labdata, AR-SB-03 extra trader.labdata/trader.positions, PLN-5 positions/manager.py, VEN-1 archive_paths.py) | blocked by: measured only by Windows host runs (not evidence); needs the coordinator's Linux architecture leg on 28df70481 first, and the contract/scope fixes need pyproject.toml, rules/contracts.py and scope files (forbidden)
  - BLOCKED: Mistakes-ledger and lesson entries for the round 3 defect classes (int fast path skipping per-row validators; equal fixture scales hiding scale-swap mutants) | blocked by: docs/spec/mistakes-ledger.md and AGENTS.md are forbidden to this lane; the coordinator must add them on main
  - BLOCKED: BT3 key lab.tape.silence_alarm_s | blocked by: src/trader/config/keys.py and config/settings/defaults.export.toml are on open codex branches
  - BLOCKED: BT4 product tape recorder (RecorderSink, hub wiring, D19 forceOrder streams, first_seen, weight governor, retention, kill -9 checkpoint) | blocked by: composition-root hub wiring and marketdata D19 are Root/P5 files; core must run on the router; keys.py; arm64 native run
  - BLOCKED: BT5 rest: HttpTransport.fetch_to_file, admin ctl lab.py and lab_real_wiring.py with SCOPE-URL grants, lab.import.*/lab.disk.* keys, the first real Stage 1 fetch | blocked by: src/trader/adapters/base/transport/httpx2_transport.py, scope.py and keys.py are on open codex branches; real fetches are router/network work
  - BLOCKED: BT6 rest: additive MarketClient reads fetch_funding_history/fetch_index_price_klines, store rows lab_universe_epoch, backfill/universe keys; the unmeasured archive grammar (COIN-M indexPriceKlines directories keyed by pair) | blocked by: market_client.py and store/repos are on open codex branches; store needs P5 E4; keys.py; the grammar question needs a public S3 listing (network, forbidden here)
  - BLOCKED: BT8 trial ledger, experiments, jobs, bundle ingest, trader_lab bundle/pool/job, store repo lab.py and migration, supervisor entry | blocked by: P5 E4 (store), LE0 (promo.* keys), trader_lab and trader.learn.lab closed in scope.py, deploy supervisor change H-10, arm64 kill -9 test
  - BLOCKED: BT9 rest: labdata shell that reads recorder/archive files into the L0 cost table, lab_cost_table store rows, lab.cost/lab.slip/lab.latency keys | blocked by: BT4 recorder, P5 E14 and E4, store/repos and keys.py on open codex branches
  - BLOCKED: BT10 rest: venue_core.py H-6 FM2 amendments, trader_lab/lab_venue.py, VenueContractSuite subclass, lab.fill/lab.funding keys | blocked by: src/trader_domain/venue_core.py is on open codex branches and owned by the P5 owner (P5 E10/E15, owner review); trader_lab closed; keys.py
  - BLOCKED: BT11 rest: trader_lab replay.py/replay_facts.py/archive_reader.py shells, LA-1..LA-9 integration canaries, RLIMIT_AS memory test | blocked by: trader_lab closed by SCOPE-EMPTY (scope.py:749, test_tripwires.py:862/1512, shared files on open codex branches); RLIMIT_AS needs an arm64 router run; LA canaries need BT12
  - BLOCKED: BT12 BacktestRunner and shell equivalence | blocked by: P4 complete, P5 E11-E14, Phase 10-11 L0 kernels (H-1/H-2/H-3/H-5), trader_lab closed, SCOPE-TRADE grants in scope.py
  - BLOCKED: BT13 rest: trader_lab validation/montecarlo/benchmarks/crash/report orchestration, parameter-perturbation stability, promo.lab.* keys, crash list frozen before any candidate in ledger order | blocked by: BT12 runner output, trader_lab closed, LE0 and keys.py for promo.lab.*, BT8 ledger for the freeze order
  - BLOCKED: BT14 SIMULATION rung (trader.simulation) | blocked by: P5 E19 and BT12; trader.simulation not opened in scope.py; arm64 router run
  - BLOCKED: BT15 replay-screen API, AdminApi lab verbs, tool verbs, version pointers | blocked by: BT8, BT13, P5 E17 and E18
  - BLOCKED: BT16 acceptance workload, exit keys, evidence report, real-data runs with seals | blocked by: BT0-BT15 complete, real archive data and router/native runs, docs/evidence shared document

### p13
- lane branch: claude/p13-lane at 9f2278c11428244bc5e0456a41a697a84e8f2a14; slice branches on origin: 21
- agents: 56 (52 finished, 4 cut off at the stop); last plan plan:p13:r5 no_more_buildable_work=False
  - cut off: review:p13:r5:p13-shadow-admission-r5b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_f9eea441-fa7-32 (exists=True)
  - cut off: review:p13:r5:p13-bt17-closure-r5c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_f9eea441-fa7-33 (exists=True)
  - cut off: review:p13:r5:p13-failsafe-repair-r5a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_f9eea441-fa7-34 (exists=True)
  - cut off: review:p13:r5:p13-evidence-exit-closure-r5d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_f9eea441-fa7-35 (exists=True)
  - BUILDABLE_NOW: Merge and repair r4d fail-safe inputs (origin/claude/p13-failsafe-inputs-r4d ea68ad339): fix the BLOCKING GO LIVE mutant target, version-bind lowering evidence, record the r4d docstring debts, and fix the live_ladder _number overflow and the n_eff <= forward.count bound (slice r5a)
  - BUILDABLE_NOW: BT20b L0 shadow work admission: tape replay only for SH_1/SH_2 (LE9 Must NOT, learning plan line 1301); a governor PAUSE, NOT_MEASURED included, refuses all shadow work; GovernorVerdict pair validation. Also the three shadow_thinning MINORs: the admit_studies counting trap, ThinResult subset/coverage/minimum, and a control for the HYPOTHETICAL guard (slice r5b)
  - BUILDABLE_NOW: BT17 kernel review closure. paper_feed_plan: frames all-or-nothing across route connections; max_symbols bounds the union of hosts; canary-aware ceiling wording and test; duplicate pairs refused; mutant report corrected. latency_measurement: OffsetEstimate type fence, window membership by E before the offset check, sign-convention note, independent hash pin (slice r5c)
  - BUILDABLE_NOW: BT21/BT22 evidence and exit-key review closure. paper_evidence: exact episode_values/clusters, PaperEvidence invariants, the zero-exponent rule documented, the reversed-span forgery. paper_gate: an e-value above the exponent bound is judged PASS, not refused; refs checked before set(). phase13_exit: a later forged item and the items[:1] mutant. phase13_exit_facts: docstring and a named WRITE_TABLE
  - BUILDABLE_NOW: live_ladder: a typed fail-safe input for Q15 'the learning gates passed' (readme-answers line 196). Today r4d documents it as a caller convention only, so the kernel itself cannot withhold a step up on it. It needs a closed tri-state (PASSED / NOT_PASSED / UNKNOWN) where only PASSED lets a step up through, like BrainsReview
  - BLOCKED: live_ladder demotion mapping: failed quality criteria (LCB95_NEGATIVE, DRAWDOWN_ABOVE_MAX, SLIP_MODEL_ERROR_ABOVE_MAX, INCIDENTS_PRESENT, LOSS_EVENT) to a DemotionCondition and its DemotionKind | blocked by: A design decision. readme-answers line 196 says failed criteria demote at once, but r4d records gating the mapping on sample size (an LCB95 over a handful of trades) as an open design item. The integrating owner or coordinator decides that before an L0 mapping is written.
  - BLOCKED: Merge the BT21a readiness amendment fix origin/claude/p13-readiness-amend-r3c 612ab43d1 (P12 AMENDMENT 1: no paper period, reconciliation clean NOW, informational, never a lock). Then fix its MINORs: the press_blockers docstring, recon_clean_now versus golive_package.ReconFact, and the r1c MINORs (ReadinessItemResult types, the LCB calibrated-cost obligation, EXCHANGE_DAY_MS reuse) | blocked by: The coordinator. It must add the mistakes-ledger row in docs/spec/mistakes-ledger.md (second occurrence of 'plan amendments not checked') and, under the META RULE, an automated pre-gate guard in _wf/claude-85437152/pregate.py. Measured on origin/main 715900d76: neither exists. Both files are forbidd
  - BLOCKED: FORWARD_ONLY shadow-route evidence status (P12 PLAN 4.5 lines 556-558: e-process, n_eff >= 300, 60 days, 3 regimes, at 2x stress, then PAPER; BT20 line 1286) | blocked by: An owner decision. origin/claude/p16-lane src/trader_domain/promo_criteria.py already has Gate.OBSERVE_TO_PAPER (line 161, template floors at line 685) and paper_to_shadow, which overlap this route. Its meaning under P12 AMENDMENT 1 is also not recorded: BACKTEST gates are the live condition, and FO
  - BLOCKED: Reconcile the PAPER-forward floors and the absolute e-process test between paper_gate.py and origin/claude/p16-lane promo_criteria.py (paper_to_shadow, TEMPLATE_PLAN59) into one source of numbers | blocked by: The integrating owner decides when the p13 and p16 lanes meet. It is cross-lane, outside this lane's files.
  - BLOCKED: Linux Docker legs A/B and router legs for every lane module and test, mutant controls included (all UNRUN-PENDING-LINUX) | blocked by: The coordinator's focused Linux legs and router legs, run from detached frozen worktrees (lessons 73 and 82; NO-WINDOWS-TESTS-20261112).
  - BLOCKED: Board-row debts the reviews asked the coordinator to carry: learn.calib.* key registration with the LE1 bounds and CUSUM on the BT19 shell row; promo.live.* and backtest_consistency_z keys; BT22 must feed a complete order-creating row set including batchOrders; the phase report names unobserved origins; the caller drops the e-LOND threshold when promo.paper.elond is false; twin pairs are built onl | blocked by: docs/HANDOFF.md is forbidden to the lane. The coordinator records them.
  - BLOCKED: BT17: src/trader/sys/latency_probe.py and the additive fresh-connection TransportSettings flag (connect/TLS/TTFB every 300 s), plus the arm64 measurement | blocked by: The transport package (src/trader/adapters/base/transport/model.py TransportSettings) is shared and changed on open branches. The numbers need a router native run.
  - BLOCKED: BT17: D19 <symbol>@aggTrade MARKET route (H-8) and the live depth@100ms and aggTrade subscriptions for symbols with paper orders or positions (HO13-03) | blocked by: stream_names and the market source/hub are Root-owned core runtime. H-8 is shared with Phase 12 BT4.
  - BLOCKED: BT17: weekly versioning of the measured distributions into latency_model_version | blocked by: BT9 src/trader_domain/latency_model.py exists only on claude/p12-lane. Phase 12 is not accepted.
  - BLOCKED: Register the Phase 13 keys (paper.probe.interval_s, paper.feed.max_symbols, paper.latency.source, paper.fill.profile_for_gates, learn.calib.*, learn.shadow.*, promo.paper.*, promo.live.*) and the Phase 13 exit names | blocked by: src/trader/config/keys.py is shared and changed on many open branches (forbidden).
  - BLOCKED: BT18 PaperBroker = PaperVenue v2: broker.py and queue.py, the paper_fill v2 migration, the SCOPE-LATER grant, FM2 at T2, gap_replay with adverse ordering, FillAudit, MEASURED_WRITE_PATH, the arm64 kill test | blocked by: BT10 FM2 is only on claude/p12-lane. src/trader/adapters/paper is on Codex's open branches. The store migration and the tests/architecture/rules scope grant are shared. The kill test is router native.
  - BLOCKED: BT19 remaining: m_exec CUSUM (k 2 bps, ARL0 600), the FillCalibrator shell, learn_realism (LE4), the cost_model_version bump with re-screens, and the reference cost from the recorded-book walk | blocked by: The CUSUM is LE1 CusumState (learning plan line 911) and m_exec is LE6 (line 463). Neither is on this base, and the plan forbids duplicating them. It also needs BT18, BT9 cost_model and the BT10 book walk.
  - BLOCKED: BT20 ShadowEngine and ShadowLedger, the shadow_run and shadow_obs tables, and same-fill-model pairing with FM2 at STRESS on both sides | blocked by: Needs BT18, LE5, the router benchmark (LE9 precondition), store migrations, LE10 PairedEpisode (claude/p14-lane) and FM2 (claude/p12-lane; no fill-profile identity on this base).
  - BLOCKED: BT21: e-LOND budget per 90-day epoch across MAJOR candidates (C14 thresholds 40/120/240/400) | blocked by: LE1 ELondBudget (learn_seq.py) is not on this base. The plan forbids duplicating it.
  - BLOCKED: BT21: live.go precondition hook (under AMENDMENT 1: phase gate rows 1..19 plus the ONE audited press; readiness is informational, never a lock) | blocked by: Phase 5 E16 (Root/Codex runtime).
  - BLOCKED: BT21: AdminApi verbs paper.report, paper.gate.status, golive.readiness, live.ladder.proposal; and the ladder shell (SYSTEM write of the step, failed-criteria demotion) | blocked by: E17 admin composition (forbidden). The P17 verb schemas and admin_wire are shared. risk.limits.controlled_live_capital_fraction is a HUMAN-class key and needs an actor/key-class decision.
  - BLOCKED: BT22: tests/security/test_paper_zero_writes.py, tests/integration/paper/test_separation.py, the 24 h virtual-clock paper session with faults (0.002) and restarts, the paper_to_account_paths and gap_replay goldens producers, and arm64/container acceptance | blocked by: The BT18, BT19 and BT20 shells do not exist (no PaperBroker, transport-spy session or gap_replay producer). Container and arm64 runs are router/native.
  - BLOCKED: BT22: completeness of the pump catch-rate report (row 143 fields; the 5 ms counterfactual labelled ESTIMATE) | blocked by: The Phase 10 OP14 views and the 5 ms counterfactual are not on main.
  - BLOCKED: BT22: retarget the AR-P-13 Deferred row to 'paper zero non-GET (BT22)', and write docs/evidence/phase-13/report.md | blocked by: tests/architecture/rules/contracts.py is shared and on open branches. The report needs real BT22 results.
  - BLOCKED: External-component phase-exit obligations (AMENDMENT COMPONENT-PHASE-EXIT-20261108, PLAN lines 1618-1656): Cryptofeed for BT17; the Freqtrade, Hummingbot, Jesse and NautilusTrader comparisons for BT17-22; the QuantStats report adapter for BT21-22 | blocked by: Needs network downloads, license and version pins, and qualification (forbidden in this lane), plus a measured gap or baseline. The owner records the disposition.
  - BLOCKED: Hardening round BH1-BH7 (independent adversaries) and re-running every M13 mutant to zero survivors | blocked by: Comes after BT22. Must be adversaries who did not write the code. BH2 needs a native router run.
  - BLOCKED: Phase 13 acceptance (BT17-BT22 GREEN on x86 and arm64, integrated review, merge, release) | blocked by: Phase 12 not accepted; P5 E15, E16 and E17 not complete; the shells above; router legs; no lane PR or merge to main in this lane's mandate.

### p14
- lane branch: claude/p14-lane at 57d5f0b6de1f60a46beb2891ae0746e4b94424eb; slice branches on origin: 17
- agents: 62 (59 finished, 3 cut off at the stop); last plan plan:p14:r5 no_more_buildable_work=False
  - cut off: build:p14:r5:p14-learn-lessons-pack-r5d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_87c750d3-cef-28 (exists=True)
  - cut off: review:p14:r5:p14-gate-stage-harden-r5a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_87c750d3-cef-30 (exists=True)
  - cut off: review:p14:r5:p14-learn-queue-r5c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_87c750d3-cef-31 (exists=True)
  - BUILDABLE_NOW: Slice r5a. LE10 learn_gate/learn_stage verdict hardening:
- PaperVerdict self-consistency for the refusals that need no policy;
- a stale S2 refused at advance;
- the exact outcome of each stage mutant pinned;
- a count alias instead of Nanoseconds;
- a docstring saying Core binds the policy-hash to the policy content.
Sources: review r2a [1] and review r3a [0]-[3].
  - BUILDABLE_NOW: Slice r5b. LE10 learn_admission: close the six MINORs of the r4a re-review:
- re-validate the ELondBudget;
- document that Core binds the budget;
- tie the frequency cap to learn_adapt;
- add the equality boundary of _reached;
- add policy-side frequency rows;
- fail closed on the joint pair prediction.
  - BUILDABLE_NOW: Slice r5c. LE10 ProposalQueue pure policy in a new learn_queue.py:
- the five PLAN proposal sources, with Proposer provenance and no AI statistic;
- dedupe by vector hash;
- deterministic order;
- the freeze table (HOLD shows WOULD_CHANGE; unreadable counts as FULL);
- PIN and veto;
- UNFREEZE re-evaluation (re-check evidence older than 7 days; one step per parameter).
  - BUILDABLE_NOW: Slice r5d. LE11 learn_memory MINORs from r2d:
- V1 exact means;
- V0 independence across the registration boundary;
- Lesson.text uses LessonText;
- WindowEstimate centring;
- the LONG ties, only if provable from the producers.
And learn_pack MINORs from r4d:
- a worst-case SelfReview size control with its mutant;
- the 2 KiB and 'never edited' docstrings;
- OLLAMA refused outside LOCAL_ROLES.
  - BUILDABLE_NOW: LE10 verdict identity binding plus one threshold source:
- StudyVerdict and PaperVerdict carry the pre-registration hash or variant ref;
- S2, advance and admission require the same ref (r2a review [0], r3a design note, r3b review [4]);
- S1 discovery and the e-LOND advance use one threshold. Today evaluate_study uses ln(1/alpha_j) with alpha_j rounded down, while ELondBudget.advance uses ln of th
  - BUILDABLE_NOW: LE10 PUMP cell, pure part (PLAN 5.6 line 563):
- episodes flagged |r_60s| > pump sigma are separated from the study;
- only pump-hunter rules may use them, at doubled floors, and the admission floor binding follows.
  - BUILDABLE_NOW: LE10 learn_rollback and LE11 learn_report MINORs, plus the PLAN 5.10 HUMAN_PIN rule.
Rollback (r2b re-review):
- refuse a COST_MODEL TIGHTEN that names its own change_ref in execution_changes_in_probation;
- MIXED counts as LOOSEN for the RB5 self-target (PLAN G1, line 322); NEUTRAL is decided or refused.
HUMAN_PIN after an UNDO (PLAN lines 660-662):
- the soft triggers RB2, RB3 and RB9's throttle
  - BUILDABLE_NOW: LE11 hypothesis records, PATTERN half: a new learn_hypothesis.py. Only VALIDATED or REGIME_SPECIFIC PatternResults (learn_memory.may_become_hypothesis) become pre-registered Hypothesis rows of origin PATTERN for LE12, regime-scoped when REGIME_SPECIFIC. An AI may only propose one, with provenance and no metric (PLAN line 277).
  - BUILDABLE_NOW: LE11 learn_autopsy MINORs that need no decision (r4b re-review):
- reword the guard-table docstring so it excludes AutopsyReview's reviewer-kind check;
- build the review fixtures' TrainingExample as the reviewed -2R BAD_LOSS trade instead of test_records' +0.888R win (lessons 22, 31, 47).
  - BLOCKED: learn_autopsy open contract questions (r4b re-review):
- must TrainingExample.outcome (loss_class, net_r) agree with job.selection?
- must pass 2 come from the same brain (provider and model) as pass 1?
- should brain-less or MANUAL trades be kept out of selection before a budget is spent? | blocked by: Owner decisions:
- outcome timing (PLAN lines 339-340);
- the Phase 9 routing of TRADE_REVIEWER;
- MANUAL selection.
They must be recorded in readme-answers/HANDOFF, which are forbidden to the lane.
  - BLOCKED: Evidence-bound lesson ladder and typed validation strength, so SelfReview (e) can rank lessons 'by validation strength, then recency'. Sources: brain plan line 1547 and M§42 'for every learning claim evaluate sample size, variance, confidence interval'. | blocked by: Decision. PLAN LE11 (line 1357) names only the ladder states. No source defines the evidence for CANDIDATE -> SUPPORTED -> VALIDATED or the strength measure, and Lesson carries no evidence field.
  - BLOCKED: Reconcile learn_stage's strict S0-S4 ladder (S3 only after a passed S1 SHADOW and S2 PAPER) with learning PLAN line 1746 and readme-answers line 193, 'Live from the first day': a version that passes the Phase 12 backtest gates may enter LIVE PROBATION at once, with shadow and paper running in parallel and never as a gate. PLAN 3.3 G5 still says variants run only in shadow and paper. | blocked by: Owner/user decision on whether the amendment covers L4 MINOR parameter steps; it must be recorded in readme-answers/HANDOFF (forbidden to the lane).
  - BLOCKED: Record the owner decisions the lane cannot record:
- ACTIVE_LINEAGE_SHARE read literally (blocks every LOOSEN below 5 active lineages);
- S2 counts calendar days;
- one plateau neighbour at a grid bound;
- CC2 gate tolerance 0.142 (0.05 at thorough);
- the lane kernel budget, about 97k against 50k updates per leg;
- the false-rollback P <= 0.10 deferred to LH1;
- SelfReview brain identity (provide | blocked by: A coordinator or user record in docs/spec/readme-answers.md and docs/HANDOFF.md, both forbidden to the lane.
  - BLOCKED: LE10 Core runtime in src/trader/learn/adapt: the ProposalQueue, ChangeGate, ProbationMonitor and RollbackGuard services, and the tables adapt_proposal and adapt_eval. | blocked by: Needs:
- LE4 measurement core and LE5 AdaptBook/AdaptActivator/FreezeState (Phase 5 E17/E19, B17);
- the Store schema/migrations (src/trader/store/migrate.py and migrations), which change on 22 open codex/p5-* branch entries and are owned by Root.
  - BLOCKED: LE11 Core runtime in src/trader/learn/memory:
- MemoryBook, PatternScanner, and the ReportBuilder service with its 00:15 UTC / Monday schedule;
- autopsy_ai through TRADE_REVIEWER/RESEARCH_ANALYST episodes per provider;
- the tables pattern, memory_record, lesson, hypothesis and report. | blocked by: Needs:
- LE4 (training examples and the C1 autopsy feed);
- the Phase 5 Store;
- the brain runtime (src/trader/agent/brain/* on codex/p5-* branches);
- Phase 8/9 providers: Gemini agy, Codex, Copilot, Grok, Kimi, and the local Qwen and Llama.
The Llama model file waits for the user's approval (P8-CO
  - BLOCKED: Replay-screen call into the Phase 12 backtester through a hashed result file. | blocked by: The Phase 12 backtester (LE9/BT20) is not on main. PR28 codex/p11-position-management is DRAFT/FROZEN and the p12 lane is unmerged.
  - BLOCKED: RB3: a crash mid-rollback with a real kill. RB2: exact restore on a real book. | blocked by: Needs the P5 E19 kill infrastructure and the LE5 AdaptBook, plus a native router run. Router capacity stays with Root's Phase 5/6.
  - BLOCKED: LM23: refuse a LIVE vector without a ValidationRecord. | blocked by: The ValidationRecord contract belongs to LE12 (Phase 15). It is absent from main and from origin/claude/p15-lane (git grep found nothing).
  - BLOCKED: STRATEGY-LAB CANDIDATE cards become hypothesis rows of origin KNOWLEDGE. | blocked by: There is no Strategy-Lab card contract in source (Phase 15 lab).
  - BLOCKED: Brain pack B2/B8 integration of the learning sections and SelfReview (e) into src/trader/sys/service/brain_packs.py and the prompt assembly. | blocked by: Shared files: brain_packs.py changes on 11 open codex/p5-* branches (open_branch_files.txt), and src/trader/agent/brain/* is Root/Codex-owned.
  - BLOCKED: Register the config keys learn.gate.*, learn.adapt.*, learn.rb.* and learn.autopsy.* (PLAN section 7) with their consistency rules. | blocked by: Shared files: src/trader/config/keys.py and config/settings/defaults.export.toml each change on 11 open codex/p5-* branches (LE0). Until then the pure modules keep caller-owned policies with no defaults.
  - BLOCKED: Clear the lane pre-gate RED: move the subprocess.run(timeout=...) calls at tests/unit/learn/test_seq.py:368 and test_worlds.py:131 onto run_bounded (lesson 6). | blocked by: Both files also change on claude/le1-le2 and codex/p11-position-management. Editing them needs a HANDOFF agreement with Codex first.
  - BLOCKED: Pre-gate automation: learn_*.py changes must select test_learn_static.py, which reads them by glob, and Windows-run evidence cited in a commit must be flagged. Add the matching mistakes-ledger entries. | blocked by: _wf/claude-85437152/pregate.py and docs/spec/mistakes-ledger.md are forbidden to the lane (coordinator/Root, META RULE).
  - BLOCKED: Linux focused legs (x86 A/B, receipts taken from detached frozen worktrees) for the lane head and every slice branch, then the router legs. | blocked by: The coordinator runs the Docker legs, and router capacity stays with Root's Phase 5/6. Every lane test is UNRUN-PENDING-LINUX.
  - BLOCKED: Phase acceptance:
- thorough exit;
- LH mutation runs LM01-LM32;
- integrated review and FINAL TRAIN merge;
- AR-P-14 metrics (autopsy_coverage 1.0, live_parameter_write_paths 0);
- COMPONENT-PHASE-EXIT evidence for DuckDB, APScheduler, Jesse and TradingAgents (HKUDS AI-Trader's license is unresolved). | blocked by: Needs Phase 5/6 closure, the dependency phases (12 backtester, 13 LE9 shadow) and the Core runtime. Component pins need network downloads. All of these are outside this lane.

### p15
- lane branch: claude/p15-lane at e84331907791f3ea5dab1da7fddb3df309332e23; slice branches on origin: 10
- agents: 38 (37 finished, 1 cut off at the stop); last plan plan:p15:r4 no_more_buildable_work=False
  - cut off: rereview:p15:r4:p15-retune-study-r4a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_00279948-f99-23 (exists=True)
  - BUILDABLE_NOW: LE12 study reduction: per-candidate evaluation DATA (failures included) to CandidateNumbers (changes from the grid, plateau from J) to evaluate_study, ending in a content-addressed RetuneStudyResult bound to the plan's study_id (output for LE10 and the ledger)
  - BUILDABLE_NOW: LE12 'Must NOT' static census over every src/trader_domain/lab_retune_*.py: no float/complex, no chance/clock/I-O modules, no dynamic import or exec, and no root package other than trader_domain
  - BLOCKED: Objective J = 10th percentile of CPCV path mean R_net (LE12 PLAN.md:1390-1391; p12 PLAN:517) | blocked by: Phase 12 BT7 not on main. The CPCV path assignment (lab_splits.CpcvDesign.paths) and the quantile definition (lab_stats.empirical_quantile) exist only on claude/p12-lane and codex/p11-position-management. A second quantile here would be a second owner.
  - BLOCKED: DSR family/global with N_eff = trial clusters at |rho|>=0.8, PBO by CSCV S=12 with CASH and NO_EDGE, paired status-quo LCB by stationary bootstrap (LE12 PLAN.md:1393-1396) | blocked by: Phase 12 BT7 (lab_stats.dsr, pbo_cscv, correlation_clusters, bootstrap_estimate) not on main; also a plan-owner decision on how the candidate and status-quo series are paired (daily or path), which no plan text fixes.
  - BLOCKED: Hash-chained trial_ledger entries for every evaluated candidate, failures included (PLAN.md:381, 1397) | blocked by: Moved to Phase 12 BT8 by p12 PLAN C7 (:179-180). BT8 (TrialRecord in lab_records, the Store migration in core) waits on P5 E4 and LE0, and touches core Store files Root owns.
  - BLOCKED: RetuneStudy runner src/trader_lab/retune.py (evaluate the roster, write hashed result files) | blocked by: Phase 12 BT12 BacktestRunner (after P4, P5 E11-E14, Phases 10-11 kernels), BT15 replay-screen API and the BT8 bundle/RunSeal writer are not on main. A port-only runner would be a disconnected helper (AGENTS execution contract preflight).
  - BLOCKED: Hand ordered proposals to LE10 S0 (pre-registered Proposal with before/after, scope, criteria, proposer CODE, hash) | blocked by: LE10/LE2 types (learn_adapt.Proposer/Proposal, learn_stage) exist only on claude/p14-lane and the PR44 stack claude/stack-s1, not on main.
  - BLOCKED: Derive RetuneAxis from ParamSpec (lo, hi, grid step) and keep candidates MINOR (<= 1 step, <= 20% relative, PLAN.md:259) | blocked by: LE2 ParamSpec and classify_change are not on main (PR44 stack and claude/p14-lane).
  - BLOCKED: Schedule facts per lineage: last_run_ns, new trades since the last run, and the THROTTLE signal | blocked by: Needs the BT8 trial ledger, LE4 training records and the LE6 DecayWatch/RB2 THROTTLE, none of which is on main.
  - BLOCKED: Register the lab.retune.* keys (7, 100, 365, 10, 2, 12, 81) and pin the lane policies to Settings (PLAN.md:746-747) | blocked by: Shared file src/trader/config/keys.py is changed on open codex/p5-* branches (open_branch_files.txt). lab.slip.stress_multiple is registered by P12 BT9.
  - BLOCKED: Lab benchmarks (ratia-08), the CONCENTRATED flag (BUC-05), regime reports and crash replays | blocked by: Owned by Phase 12 BT13 under H-7 (p12 PLAN:540-556, 582, 1108); BT13 waits on BT7 and BT12.
  - BLOCKED: Staleness canary, shuffled labels, time reversal and planted-edge leakage canary on real klines | blocked by: Phase 12 BT11 (p12 PLAN:1055-1078) not on main; the planted-edge replay also needs real archive data, which means a router or native run.
  - BLOCKED: Compute policy: 3 lab workers, nice 19, RLIMIT_AS 1 GiB, 15m/1h screening and 1m finalists | blocked by: The lab supervisor and screen tier belong to Phase 12 (p12 PLAN:348, 1403-1406, BT15). Whether nice/SCHED_IDLE take effect inside the RouterOS container is unverified (F27, p12 PLAN:1555) and needs a router measurement. The finalist-selection rule is not specified (a decision).
  - BLOCKED: Knowledge-card and TRIAGE (T162 Tier 1) candidates entered as pre-registered MAJOR hypotheses | blocked by: Needs LE2 RuleVersion.hypothesis_ref and the LE11 hypothesis records (claude/p14-lane only), plus the BT13/LE13 path.
  - BLOCKED: Phase 15 external-component obligations (VectorBT, skfolio, TA-Lib, Freqtrade, APScheduler, Hummingbot MM/TWAP research, Jesse/Optuna, AI Hedge Fund, NautilusTrader, TradingAgents; ROADMAP.md:729-777) | blocked by: Network download and licence disposition (user, licence) are not allowed in this lane, and the Phase 12 lab seams are not on main.
  - BLOCKED: Decide the PBO floor of 16 candidates against re-tunes of 1-2 parameters (at most 3 or 9 candidates are always INSUFFICIENT) | blocked by: Plan-owner decision: refuse to plan such studies, or plan them and count their trials.
  - BLOCKED: Confirm the open decisions of earlier rounds (never-run lineage due on trades only; catch-up slot; closed plateau neighbourhood; window end at slot start, or at_ns for THROTTLE) | blocked by: Plan-owner confirmation.
  - BLOCKED: Linux Docker legs and router legs of all lane tests (all UNRUN-PENDING-LINUX), integrated review, merge after Phase 12 and LE10, phase acceptance | blocked by: Coordinator-run Linux and router legs, then dependency order: Phase 12 and LE10 reach main first. Merges, deployment and acceptance are outside this lane.

### p16
- lane branch: claude/p16-lane at 26a9a42b55d458f1428ed3ddfbf3e3868b86d0b3; slice branches on origin: 16
- agents: 56 (52 finished, 4 cut off at the stop); last plan plan:p16:r5 no_more_buildable_work=False
  - cut off: build:p16:r5:p16-demote-episode-r5a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_296106c4-e66-26 (exists=True)
  - cut off: build:p16:r5:p16-key-table-r5c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_296106c4-e66-28 (exists=True)
  - cut off: build:p16:r5:p16-desk-promote-r5d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_296106c4-e66-29 (exists=True)
  - cut off: review:p16:r5:p16-review-minors-r5b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_296106c4-e66-30 (exists=True)
  - BUILDABLE_NOW: r5a: bring LE13d promo_demote (r4b 98ccb1767) onto the lane and close the r4 re-review MAJOR (the refusal landing repeated per evaluation and counted toward retirement) plus its 7 MINORs.
  - BUILDABLE_NOW: r5b: close the MINORs of the round-4 CLEAN reviews of r4a and r4c: the stale waiver comment, the executed LM24 drawdown-inert mutant, the mutant text, the held-raise before-policy reading in promo_alloc, and the cosmetic docstrings.
  - BUILDABLE_NOW: r5c: the closed promo key table across the five lane kernels (consumed keys against the promo_pin REGISTER, cross-module spellings), and the value-domain superset control of promo_pin VALUE_KINDS against each kernel reader.
  - BUILDABLE_NOW: r5d: L0 desk composition, promotion side: evaluate_promotion over pins, dwell, evidence, absolute and vs-champion criteria, combined persistence, loss hold with c in force, stage move and approval. Returns PromotionRecord (LR 8.5) for the gates paper_to_shadow and shadow_to_controlled_live. It also carries L0 forms of LR-T01 (main scenario) and LR-T04 (candidate moves), the PLAN LE13 test list and
  - BLOCKED: Key table, promo_demote part: add DEMOTION_POLICY_KEYS and STAGE_POLICY_KEYS of promo_demote to the closed key table. Add the int-vs-WHOLE cross-module control for promo.cooldown_s.after_demotion and the promo.demote/retire counts (promo_pin.py docstring lines 36-42 promise it). | blocked by: promo_demote is not on claude/p16-lane, and r5a changes it this round. r5a and r5c must both be integrated first.
  - BLOCKED: Desk composition, demotion side: DEMOTE records with both tables (size action and rung action). Landing through stage_landing or refused_landing, once per refusal episode. Retirement from TRIGGER-caused demotions only. The counting periods of reading 5 (exec incidents, AAL, DQ, protection failures since the later of the last demotion and the stage entry). The LR-44 demotion pin created at DEMOTE ( | blocked by: r5a (promo_demote with the episode and retirement-history API) and r5d (promo_desk.py, PromotionRecord) must be integrated on claude/p16-lane first. The composition consumes both, and promo_desk.py is r5d's file this round.
  - BLOCKED: Desk gates lab_to_paper and observe_to_paper: absolute criteria plus the LR-25 evidence exclusions, with the OBSERVE exception for hypothetical rows (LEARNING_RESEARCH.md:222). These gates have no vs-champion comparison or e-BH, and promo_gate.promotion_verdict demands an e-value and REJECTs every HYPOTHETICAL row (promo_gate.py:540, 592-608). | blocked by: r5d must be integrated first (same file promo_desk.py). The OBSERVE hypothetical-row exception also needs an evidence-admissibility reading recorded for the integrated review.
  - BLOCKED: Champion-side evaluations and the rest of LR-T04: the end of a handover returning the Champion to the full cap, a raised promo.alloc cap or champion_share reaching a live version, a demotion and a lowered cap applying at once during a loss event, and challenger admission and summed live share at the desk. | blocked by: r5d must be integrated first (same file promo_desk.py). The handover meaning is also UNDECIDED-FIRST-LIVE (RD-Q-49, LEARNING_RESEARCH.md:186).
  - BLOCKED: Gate controlled_live_to_full_live, where ONE_RUNG lands from FULL_LIVE, the second probation at FULL_LIVE, and the rung order before the first real-money entry. | blocked by: A user decision on RD-Q-48 and RD-Q-49 (LEARNING_RESEARCH.md:186 and 8.5). The kernels report UNDECIDED_FIRST_LIVE and never guess.
  - BLOCKED: Veto-metric producers for NicheMetrics (LR 8.1): stage-book drawdown upper bound, cost drag, stability over rolling windows, regime robustness with per-regime floor, and the stationary-bootstrap paired LCB for paired_primary. | blocked by: The bootstrap and drawdown code exists only in src/trader_domain/lab_stats.py on PR28 origin/codex/p11-position-management (a578b26f4, DRAFT/FROZEN, not on main: measured with git ls-tree origin/main). It must be reused, not reimplemented. The LE1 bounds are on claude/stack-s1 db92eaa53. The rolling
  - BLOCKED: Absolute e-process values (PAPER forward), the e-BH inputs, the CUSUM OFF level and the expectancy alarm that feed promotion and demotion. | blocked by: LE1 owns EbEProcess and CusumState. src/trader_domain/learn_seq.py is not on origin/main (measured), only on claude/stack-s1 db92eaa53. Reimplementing it is forbidden.
  - BLOCKED: LIVE probation length as a policy: does ProbationPolicy read promo.* keys, or the fixed plan 5.9 numbers max(100 trades, 14 days)? LR 8.3 and 8.5 name no probation key, and promo_pin.REGISTER has none (measured: no 'probation' in promo_pin.py). | blocked by: A key-spelling and ownership decision recorded in docs/spec/readme-answers.md, which this lane may not edit.
  - BLOCKED: Readings that need an owner decision or an integrated-review disposition:
(a) the LR-25/LR-32 row-9 member waiver against M§37 (r4a refuses it);
(b) the ORDERED approval-tap row;
(c) inv.evidence.min_n_floor also raising min_days and min_distinct_regimes;
(d) the protection-failure counting period, the refusal-episode rule and retirement only from trigger demotions (r4b/r5a);
(e) AWAIT_APPROVAL re | blocked by: An owner decision in docs/spec/readme-answers.md, or the integrated review. docs/spec and HANDOFF are forbidden to this lane; the coordinator records the questions the slices report.
  - BLOCKED: Core PromotionDesk src/trader/learn/promote/desk.py, consuming the LE12 qualified candidates (trial ledger, DSR, PBO, CPCV) through injected settings, and calling the L0 desk composition. | blocked by: LE12 (Phase 15) is not merged: origin/claude/p15-lane is at e84331907, and src/trader/learn on main holds only __init__.py (measured). It also needs Root's Phase 5/6 Store and audit composition. Opening src/trader/learn needs tests/architecture/rules/scope.py and test_tripwires.py, which change on o
  - BLOCKED: Register the promo.* keys in the config registry (class H, AI NEVER, HUMAN rows; promo.require_user_approval default false, PLAN.md:748-749) and bind them in the core desk. | blocked by: src/trader/config/keys.py changes on 8 open Codex p5 branches (open_branch_files.txt lines 84, 658, 1159, 1644, 2110, 2536, 2958, 3411). The values are human-authored (PLAN.md:1436).
  - BLOCKED: Durable records: the audit row first (LR-28, INV-20), the prm_ id and audit seq, the durable demotion_pin row (AR-S-20) reloaded at restart (LR-T01 g), STAGE_PROMOTED and STAGE_DEMOTED events, the read-only risk_state loss-event flags (RK-28), and the SYS.CLASS_VIOLATION refusals of LR-T01 f and LR-T04. | blocked by: The Store, audit, risk_state and set_promotion_policy composition is unfinished Phase 5/6 work owned by Root. These core runtime files are forbidden to this lane.
  - BLOCKED: Notifications, the portal notice for automatic champion replacement, and the dashboard update. | blocked by: Phase 17 LE14b (the portal Learning Center) and the notification path, both outside this phase's area.
  - BLOCKED: Automatic LIVE champion replacement after GO LIVE, and LIVE probation running live. | blocked by: A user act: GO LIVE (M§77) and the LIVE authorization. LIVE is excluded from this lane.
  - BLOCKED: COMPONENT-PHASE-EXIT obligations of Phase 16: consumption of VectorBT, skfolio and QuantStats, and the Hummingbot and Jesse dispositions (.cache/ROADMAP.md:732-734, 752, 766). | blocked by: A new dependency and a network download, neither allowed in this lane. They also need LE12 lab outputs (Phase 15).
  - BLOCKED: Linux evidence: x86 Docker legs A and B and the router legs, each with a source receipt, for 26a9a42b5 and every later lane head, on tests/architecture, tests/unit/promo and tests/unit/scaffold/test_hypothesis.py. Also teach pregate.py to select test_hypothesis.py whenever a hypothesis-importing test changes (META RULE). | blocked by: The coordinator runs Docker and router runs (lesson 82, PARALLEL-PHASES-7-20-20261112). pregate.py is under _wf, which is forbidden to this lane.
  - BLOCKED: Phase 16 acceptance: the full x86 gate, the router A/B native legs, the mutation run (LM24, a promotion on hypothetical rows, the loss hold removed), the integrated review, the merge to main and the release. | blocked by: Router and native runs, merges and the final train are excluded from this lane. Acceptance also depends on LE12 (Phase 15) and on Phases 5 and 6 closing first.
  - BLOCKED: Hardening LH1-LH6 and the learning verifier LE-VL2 (.cache/ROADMAP.md:456-462). | blocked by: LE13 must be complete first.

### p17
- lane branch: claude/p17-lane at c89e65669dc828e6e8ccf43c95dd0c8da577924f; slice branches on origin: 12
- agents: 41 (37 finished, 4 cut off at the stop); last plan plan:p17:r4 no_more_buildable_work=False
  - cut off: build:p17:r4:p17-read-rows-r4a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_852eb7f1-085-22 (exists=True)
  - cut off: build:p17:r4:p17-markets-r4b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_852eb7f1-085-23 (exists=True)
  - cut off: build:p17:r4:p17-account-kernel-r4c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_852eb7f1-085-24 (exists=True)
  - cut off: build:p17:r4:p17-request-policy-r4d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_852eb7f1-085-25 (exists=True)
  - BUILDABLE_NOW: FN0 read-row contracts of the portal read verbs: carry r2b (claude/p17-read-rows-r2b fab4735e1, src/trader_domain/portal_rows.py) onto the lane and close its re-review findings: the MAJOR settings.view default version 0 with no timestamp, guard.status view age, account.income, missing guard mutants, grammar drift. This is slice r4a of this round.
  - BUILDABLE_NOW: FN5 pure market read kernel: carry r3d (claude/p17-markets-r3d 0715e90de, src/trader_domain/portal_markets.py) onto the lane and close its re-review findings: the MAJOR UNKNOWN family read as delivery CLEAR, the chip window identity, the _OPEN_SESSIONS pin to risk_evaluate, the zero-price bid bucket, and the pre-close cutoff. This is slice r4b of this round.
  - BUILDABLE_NOW: FN3 pure account display kernel: used-of-limit rings for daily loss, open risk and fast budget; a provenance gate that admits only the real venue account on account cards; the pre-key no-number state; the display-only benchmark cards (10,000 USD daily line with no ring, and the M§46 1,000,000 card); the unprotected-position badge count. This is slice r4c of this round.
  - BUILDABLE_NOW: FN2 pure L0 request-integrity and exact response-header policy (PLAN.md:864-882). It covers Host, client allow-list with the /healthz exemption, method/kind, Origin, Sec-Fetch-Site, JSON, CSRF via compare_digest, SECURITY_EVENT, and the exact CSP and header table with no HSTS and no CORS. The trader_dash adapter comes after LX-L12. This is slice r4d of this round.
  - BUILDABLE_NOW: Linux focused Docker legs for everything on the lane (r1a, r1b, r2a, r2c, r3a, r3b, r3c, plus r4a-r4d after merge). They include tests/hardening h3/test_write_paths.py and h5 (admin_wire anchors), tests/architecture, and tests/unit/scaffold/test_hypothesis.py (r3a uses Hypothesis). The coordinator runs these, not the agents.
  - BUILDABLE_NOW: FN3 pure PnL-and-costs kernel: a daily net PnL calendar per day (portal_view.trading_day_bounds) and per symbol. Columns: gross, maker and taker fees, funding, measured slippage, and net through portal_view.NetPnl. It splits by origin (AI/MANUAL) and lineage, gives cost drag in bps, and exports CSV with a formula-injection guard. Input rows are an explicit L0 type, because the Phase 5 fills.list r
  - BUILDABLE_NOW: FN5 Markets-list row composer over the r3d kernel: every tradable pair of the four families from ContractRecord, sorted, with funding countdown, eligibility chips, spread and OI age; list completeness against an exchangeInfo fixture. Planned for the round after r4b merges.
  - BUILDABLE_NOW: FN7 pure trade-form pacing and sizing kernel: preview debounce of 300 ms and at most 2 per second; the size slider as a percentage of the maximum approvable size, floored to the lot step the caller gives; the C14 unsupported list with closed reasons (PLAN.md:392-397). The mapping of order results to verified states waits on the Phase 5 exec contracts. Planned for a later round.
  - BLOCKED: FN2 static asset rules scanner (claude/p17-asset-rules-r1d 344315571, src/trader_dash/asset_rules.py). | blocked by: trader_dash is a closed package: tests/architecture/test_tripwires.py CODE_PACKAGES (about :103-166) and the SCOPE-EMPTY test (about :1254). Opening it is LX-L12, in test_tripwires.py and rules/scope.py, which are on open codex/p5-* branches. The fix has had no re-review. Its React-compatibility MAJ
  - BLOCKED: FN0 config keys: runtime.dash.*, ui.*, exec.manual.*, the core notify.* keys, retirements, registered-from-deferred rows, the phase.live_requires default of 20, and tests/unit/config/test_p17_keys.py. | blocked by: src/trader/config/keys.py and deferred.py, and tests/unit/config/test_deferred_keys.py and test_registry.py, are changed on open branches codex/p5-native-contract-price and codex/p5-store-health (open_branch_files.txt lines 83-84, 358, 360, 657-658).
  - BLOCKED: FN0 schemas of the 10 deferred verbs: orders.manual.* (6), live.ladder.unfreeze, system.release.activate/rollback, audit.tail. | blocked by: Each waits on its owner's payload contract:
- FN6 ManualOrderForm needs Phase 5 V; venue_profile.py is on open Codex branches.
- FN4 unfreeze needs P12 BT21 and the safe-box move (si-design PLAN.md:3000).
- FN31 release activation is Phase 20.
- The audit row belongs to FN13/FN21.
  - BLOCKED: FN0/PORTAL-REACT-TS: React+TypeScript source/package boundary, typed API/SSE adapters, runtime validation, static build and dependency hash locks. | blocked by: Needs a network download of a pinned Node, TypeScript, React and bundler toolchain with hash locks; lane rule 4 forbids downloads, and readme-answers PORTAL-REACT-TS-20261108 requires a qualified toolchain. The Linux gate image has no Node. The tree location is undecided.
  - BLOCKED: FN1 core read verb handlers: src/trader/admin/api/portal_reads.py, service wiring, src/trader/marketdata/candles_read.py. | blocked by: P5 E17 is open on codex/p5-e17-admin-reads (admin api and service composition, Root/Codex-owned). P10 OP4 WatchControl PIN_USER is not on main. Root owns the core runtime files.
  - BLOCKED: FN2 portal shell in trader_dash: app.py, the security.py adapter, the devices.py adapter, the SSE endpoint, routes_shell.py, static/, scripts/deploy/build_bundle.py, container checks, the trader_dash/__init__ docstring. | blocked by: trader_dash is closed (LX-L12 must open it in shared architecture files on open branches). The exact Origin literal needs a SCOPE-URL grant (scope.py:177, 1364-1373) and the write verb needs a SCOPE-STREAM grant (scope.py:291). L12 and B11 are unbuilt. The React toolchain needs a download.
  - BLOCKED: FN3 account pages: routes_account.py and the Home, Trading Center and PnL pages. | blocked by: Needs FN2, the closed trader_dash package and the React toolchain download. The P5 HO17-01 account reads are changing on codex/p5-e17-admin-reads.
  - BLOCKED: FN4 authority surface: GO LIVE and pre-live pages, stop/emergency dialogs, limits, resume, ladder verbs (src/trader/admin/api/ladder.py). | blocked by: Needs P5 E16 golive_package (Root) and P12 BT21. si-design PLAN.md:3000 moved GO LIVE, ceilings, settings Save and resumes to the safe-box page (SI8). The admin api files are on open branches.
  - BLOCKED: FN5 Markets list and Trade read page, including the qualified Lightweight Charts adapter. | blocked by: Needs FN4, P10 OP4/OP5 data (!ticker@arr, aggTrade, the OI poll), the closed trader_dash package and the React toolchain. Lightweight Charts needs its license, attribution and download qualified (EXTERNAL-COMPONENTS-20261107).
  - BLOCKED: FN6 manual order path: src/trader_domain/manual_order.py, src/trader/execution/manual.py, src/trader/admin/api/manual_orders.py. | blocked by: Needs Phase 5 V (E10-E19), P4 R14 and the P10 OP10 TriggerEngine. venue_profile.py and the exec contracts are changed on open Codex branches.
  - BLOCKED: FN7 Trade page order side (the page itself). | blocked by: Needs FN6 (the preview reply contract) and the React toolchain download.
  - BLOCKED: FN8 Brains pages and the fastpath.on/off handlers. | blocked by: Needs brain B11/B16/B17 and AMENDMENTS 3-4, and P10 OP10-OP11. src/trader/admin/api is on open branches. trader_dash is closed.
  - BLOCKED: FN9 Opportunities pages: scanner, pump hunter, missed. | blocked by: Needs P10 OP14 (the catch_rate and missed.recent producers are not on main). trader_dash is closed.
  - BLOCKED: FN10 = LE-14b full Learning Center. | blocked by: LE13 (Phase 16) is unbuilt. The learn L0 modules are on the open branch claude/le1-le2.
  - BLOCKED: FN11 Strategy Lab, Champion/Challenger, Library, Reports. | blocked by: Needs P12 BT15/BT21, LE12/LE13 and brain AMENDMENT 2. QuantStats, Jesse and HKUDS must be qualified first (copying from HKUDS is BLOCKED by its license).
  - BLOCKED: FN12 notifier delivery: outbox consumer, queue, SMTP sender, key-age countdown service, portal notification centre (the notify.list row contract). | blocked by: si-design PLAN.md:2008 and :3001 move the sender into sbox SI7 (mail/queue.py, smtp.py). A src/trader/notify package would need pyproject import contracts and a SCOPE-NET grant, both forbidden files. The L0 parts are done: r1b templates, and notify_model's repeat_due, coalesce and key_countdown_due.
  - BLOCKED: FN13 System pages: health, data/archive, security, audit, settings, updates, help. | blocked by: Needs FN12 and the open trader_dash package. The audit.tail row belongs to FN13/FN21. Judging a settings.set tighten or loosen needs the config registry, which is on open branches.
  - BLOCKED: FN14 phone/accessibility pass with WCAG palette tokens, and V17 (the Phase 17 exit). | blocked by: Needs FN2-FN13. The portal report §1 contrast measurements and tokens are not in the repo or .cache, and inventing tokens is forbidden (PORTAL-DESIGN-CONTINUITY-20261108). V17 needs gates, router legs and the user's approval.
  - BLOCKED: Phase 17 external-component obligations (COMPONENT-PHASE-EXIT-20261108): Lightweight Charts, OpenMausBot UI, QuantStats reports, Jesse and HKUDS reference views, APScheduler status. | blocked by: Each needs an upstream pin, a license and a dependency disposition (network download plus the user's yes), and its consuming FN page, which is itself blocked.
  - BLOCKED: Phase 17 deployment and acceptance (router portal serving, release, merge to main). | blocked by: Needs router/native runs (test capacity stays with Phase 5/6), Phase 20 release tooling and the user's approval. This lane may not merge to main.

### p18
- lane branch: claude/p18-lane at 673230644660021b2156d578742209b5ba3e7d41; slice branches on origin: 12
- agents: 38 (34 finished, 4 cut off at the stop); last plan plan:p18:r3 no_more_buildable_work=False
  - cut off: build:p18:r3:p18-archive-sweep-fix-r3b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_e9e1921f-5cb-18 (exists=True)
  - cut off: review:p18:r3:p18-sweep-followups-r3c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_e9e1921f-5cb-22 (exists=True)
  - cut off: fix:p18:r3:p18-ms-catalogue-r3d worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_e9e1921f-5cb-23 (exists=True)
  - cut off: review:p18:r3:p18-sqlite-sweep-fix-r3a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_e9e1921f-5cb-24 (exists=True)
  - BUILDABLE_NOW: FN15: close the r2b SQLite sweep rereview. Add the WAL commit-boundary control (the MAJOR finding), the salt-match control, and corruptions that produce OVERFLOW_LONG, OVERFLOW_SHARED, BAD_FREELIST and TOO_LARGE. Then merge r2b into the lane (slice r3a).
  - BUILDABLE_NOW: FN15: close the r2d archive sweep rereview's three MAJOR findings and the header-record memory cap: the swallowed tar header error with the rest check reading b'' (_Replay.recent:595); GNU.sparse.size=0 emptying members; the zip 0x7075 UnicodeEncodeError leaving sweep_archive (_zip_member:945, _step:980); and an unbounded pax or long-name record. Then merge r2d into the lane (slice r3b).
  - BUILDABLE_NOW: FN15 archive sweep MINOR follow-ups, for the round after r3b (same file):
- decode bz2 and xz through BZ2Decompressor and LZMADecompressor, and make unused trailing data UNREADABLE;
- sniff a zip by its EOCD and a zstd stream by its skippable-frame magic 0x184D2A50-0x184D2A5F;
- add a public longest-needle accessor to CanaryNeedles that replaces archive_sweep's `needles._max_length` (noqa SLF001, 
  - BUILDABLE_NOW: FN15 follow-ups on the merged detectors (slice r3c):
- proc_sweep keeps the finding of an entry that hit the findings cap.
- A listing in which every pid is VANISHED is MALFORMED (lesson 75).
- Add a native check that the environ of a guard_process child gives PERMISSION.
- Correct the byte_sweep JSON-label docstring and comments, and add the missing assert in _journal_lines.
- Update the obs/__in
  - BUILDABLE_NOW: Mechanize the FN15 MS list for V18 ('the MS list twice'). Write tests/security/ms_rows/fn15.json in the h5 row grammar: MS-01, MS-03 and MS-04 in its current form as RUN rows, MS-02 as UNKNOWN. Add tests/security/test_ms_round.py, which uses the h5 kill rules and launches each child through run_bounded (slice r3d).
  - BUILDABLE_NOW: FN15 plant site for card and lesson text. lint_card_text (untrusted_text.py:307) has no secret rule today. Add a refusal code for secret-shaped text using sink_scanner.scan_text, plant every CANARIES item in a card text, and add a mutant that turns the check RED.
  - BUILDABLE_NOW: FN15 plant site for e-mail, test-only. Plant every canary in the AI_TEXT field of CORE_PROMOTION and WEEKLY_REPORT and in each typed field kind of trader_safebox.mail.templates. Assert that sanitize gives the fixed fallback, that MAIL.SCHEMA error text and reprs hold no canary, and that the rendered mail of a refused or sanitized field holds none.
  - BLOCKED: E-mail field kinds that accept a canary verbatim, found by reading templates.py _PATTERNS (not measured on Linux): 'ID' allows 64 characters, so the 64-character key-id canary renders unmasked; 'SHA256' accepts the 64-hex canary. | blocked by: The fix is in src/trader_safebox/mail/templates.py, which is safe-box code under MANIFEST.toml, forbidden to the lane and owned by the Phase 6 owner. The owner must also decide whether a key id may use any kind other than MASKED.
  - BLOCKED: FN15 plant site for config. Every canary planted as a bootstrap.toml value and as a key name must be refused, with clean error text. Read-only analysis of src/trader/config/secret_scan.py:24-41, not measured: ghp_, pair_code= and smtp_password= escape both _MARKERS and the 40-character run. | blocked by: Widening the patterns needs a decision, and the file is outside the lane's area. secret_scan.looks_like_secret is also the live brain prompt guard (brain.py:521, on Codex's open branches) and is mirrored in src/trader_safebox/vault/secret_scan.py under MANIFEST. bootstrap.py is on codex/p5-native-co
  - BUILDABLE_NOW: FN22 hygiene kit: the new file deploy/router/routeros/hygiene.rsc in labelled blocks (envs printed only with proplist=list,key; encrypted backups; optional WinBox available-from; WG phone peer RS8; optional drop of phone tcp/22; egress address-lists), with a static structure test only. Applying it is the user's act. First check that no deploy/router census test enumerates that directory.
  - BLOCKED: Register C-S1 (proc_sweep) in scripts/container_checks.py and run it on the router. | blocked by: scripts/container_checks.py is on open branches claude/p6-si9-init, codex/p5-live-runtime-inputs, codex/p5-native-async-publication and codex/p5-native-contract-price. The native run needs trader-test capacity, which stays with Root's Phase 5/6 work.
  - BLOCKED: Bind the registered-value mask (the vault Masker) to the core log sink through RedactingWriter.bind_mask, which has no caller. | blocked by: The binding point is src/trader/sys/service/app.py: Root owns it, and it is on codex/p5-e17-admin-reads, codex/p5-live-runtime-inputs and other open branches.
  - BLOCKED: Supervisor stdout/stderr sink (the RouterOS log), and redaction and sweep of /data/logs. | blocked by: deploy/router/supervisor.py is on open branches (claude/p6-si9-init and codex/p5-*). A sweep of the real /data/logs needs a router run.
  - BLOCKED: Wire prompt_has_secret in place of looks_like_secret at src/trader/sys/service/brain.py:521. | blocked by: brain.py is on Codex's open branches (codex/p5-live-runtime-inputs, codex/p5-native-*). r1c measured that the two predicates differ in both directions, so it also needs a decision.
  - BLOCKED: Canary sweep of portal JSON and SSE, and MS-02 (an unmasked key id in the portal). | blocked by: The Phase 17 React/TS portal is not built (src/trader_dash holds only __init__.py and py.typed), and V17 has not passed.
  - BLOCKED: Canary sweep of brain.sock frames. | blocked by: The B12 brain.sock rollout and the brain wire files (src/trader_domain/brain_wire.py and others) are on Codex's open branches.
  - BLOCKED: MS-04 in its full form: a pack account section carrying fractions and R only, with an absolute balance refused as PROMPT_REFUSED. | blocked by: There is no account section yet (EvidencePack.account: None, brain_pack.py:597). The brain pack and account work belong to a later brain phase, and brain_packs.py is on Codex's open branches.
  - BLOCKED: End-to-end planted-canary run of a real core: canaries in config, exception text, account labels, the parent env and card text; then sweep stdout, journals, core.db and market.db. | blocked by: It needs the Phase 5/6 end-to-end core path (Root's composition in app.py) closed. The container part, gate (c), needs a router run.
  - BLOCKED: Canary sweep of real image layers and bundles: a build with planted canaries, then archive_sweep over it. | blocked by: It needs an image build (Docker) and the router, neither of which this lane may run. The Phase 8 CLI bundles are on kimi/p8-cli-bundle.
  - BLOCKED: FN15 acceptance, GATE (a) and (c), on the lane head 673230644 and the r3 heads. | blocked by: The coordinator runs the Linux legs. The router legs wait for Root to release trader-test capacity. Phase 18 needs V17 and the user's approval.
  - BLOCKED: FN16: exchange key gate, permission poll and key-age countdown. | blocked by: The key-gate facts come from sbox (Phase 6 SI9, claude/p6-si9-init open; PLAN.md:1936). The recon permission poll extends P5 D13, whose files are on Codex's open branches.
  - BLOCKED: FN17 rest: authority matrix, portal attack suite and TLS by private CA. The bidi and zero-width strip is done (r1d). | blocked by: The portal (Phase 17) is not built. The E17 admin verbs are on codex/p5-e17-admin-reads. The CA moved into sbox at SI9 (Phase 6).
  - BLOCKED: FN18: container hardening (seccomp, noexec, uid registry, dumpable, tool.sock retirement). | blocked by: It needs image 0.2.2, the B12 rollout and a router run. deploy/router files and scripts/container_checks.py are on open branches.
  - BLOCKED: FN19: supply chain (lock verify, ai-tools pins, freeze equals lock). | blocked by: deps/** and the locks are forbidden to the lane. The ai-tools and CLI-bundle pins are on Phase 8 branches. The pip-freeze comparison needs the image.
  - BLOCKED: FN20 remainder: knowledge-card loader wiring, the P1-P5 gates and authority resolution (SH16). | blocked by: The card loader and learning phases are not built. The brain runtime and src/trader/risk/* are on Codex's open branches. P3 needs the Phase 17 portal.
  - BLOCKED: FN21: audit verify, anchors, and archive and tape integrity. | blocked by: P12 BT5/BT6 and the FN12 e-mail template are not built. The audit replay and deploy/router/wrappers.sh are on open branches.
  - BLOCKED: FN22 threat-model table (tests/security/test_threat_model.py) and V18. | blocked by: A row without a check is RED by design, and the FN16-FN21 checks do not exist yet. V18 needs the gate twice, arm64, the container, the MS list twice, and the user's Arabic report and approval.

### p19
- lane branch: claude/p19-lane at 88dd9bdbd4b41bd955743cc646ed65c17cf880bd; slice branches on origin: 17
- agents: 50 (49 finished, 1 cut off at the stop); last plan plan:p19:r5 no_more_buildable_work=None
  - cut off: plan:p19:r5 worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_158ba1ec-06b-29 (exists=True)

### p20
- lane branch: claude/p20-lane at 96079ee8a992a148d18b25b299ebaa61470e8e10; slice branches on origin: 16
- agents: 53 (51 finished, 2 cut off at the stop); last plan plan:p20:r4 no_more_buildable_work=False
  - cut off: fix:p20:r4:p20-fn32-owner-questions-r4b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_3bd12f70-88f-36 (exists=True)
  - cut off: rereview:p20:r4:p20-deploy-checklist-r4a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_3bd12f70-88f-37 (exists=True)
  - BUILDABLE_NOW: FN35 GO LIVE checklist completion: the paired-device fact (si-design :2537, r3d MAJOR), the restore drill required for each export (fail-closed), the DR-9-V D0-D8 exclusion, and the four-venue rehearsal named as outside the checklist (P17 AMENDMENT 4, kr-design :2433). Slice r4a.
  - BUILDABLE_NOW: FN32/FN31 AMENDMENT 3 owner questions recorded in backup_container.py (the r3b MINOR), ops_alerts.py (placement of the reminder and the vault rotation), release_status.py (the surface of the STUCK_SAFE restore) and restore_plan.py (the scope of the :1942 restore sentence). Docstrings only. Slice r4b.
  - BUILDABLE_NOW: FN31 plan mutations as lesson-81 source-mutant controls for release_model: activate with LIVE RUNNING; a rollback across the schema; the lva_ voided by UPDATE_HOLD; each precondition; the HX3 resume after a HUMAN-only stop. Slice r4c.
  - BLOCKED: Process fix the user asked for: a mistakes-ledger row and a numbered AGENTS lesson for plan amendments that were not checked; install the planner/pre-gate plan-reference guard; extend it to amendments that live only in source plans (kr-design AMENDMENT 4). | blocked by: The edits are to forbidden shared files: docs/spec/mistakes-ledger.md, AGENTS.md, _wf/claude-85437152/* and docs/HANDOFF.md. The coordinator must do them. The draft guard and its controls are in the scratchpad (plan_ref_guard.py sha256 416ed4f5..., plan_ref_guard_controls.py sha256 6e75ab2f...). r3b
  - BLOCKED: Linux qualification of every lane test (release_gates, release_status, deploy_checklist, wizard_status, ops_alerts, restore_plan, routeros_static, plus the r4 slices) and tests/architecture. | blocked by: NO-WINDOWS-TESTS-20261112. The coordinator runs the focused Linux Docker legs A and B that the pre-gate prints, from detached frozen worktrees with receipts, then the router legs. No Windows count is evidence.
  - BLOCKED: FN35 Root confirmations: (a) whether the paired-device assertion belongs to the FN35 checklist or to SI28-R's exit report (si-design :2537, :2528, :2552); (b) whether the restore drill must cover both exports. r4a models both fail-closed, so an answer can only relax them. | blocked by: A Root decision. The coordinator posts the TO ROOT text that r4a reports. This does not block r4a's merge, because the model is the stricter reading.
  - BLOCKED: FN32 behaviour under AMENDMENT 3:
- the reminder for sbox's sealed export and the export owed after a vault rotate (FN32 :1556-1558);
- whether core keeps a weekly reminder for the .tbk1 alone, and what its never-exported anchor is;
- the opener and sealer placement for .tbk1 and its KDF. | blocked by: A decision by the FN32/SI owner:
- The vault travels only in sbox's export (:1942, si-design :370).
- `trader-vault` rotate runs in trader-sbox (si-design :376, :428), and the sender is sbox (:1934).
- AR-SB-01 (contracts.py:416-426) forbids trader_safebox from importing trader_domain.
- AR-SB-03 an
  - BLOCKED: P20 portal release duties under PORTAL-REACT-TS (P17 :2102): immutable asset hashes, the version manifest, the cache policy, a compatible frontend/API rollout, and cleanup-free rollback. | blocked by: - P17 :2094: the actual numbered FN task owner must be resolved before source edits, and it is not.
- The producer is P17 FN2 (:857-872: scripts/deploy/build_bundle.py with content-hashed names, static/assets.lock.json, Cache-Control immutable/no-store). It is on neither main nor claude/p17-lane.
- 
  - BLOCKED: FN33 alert.rsc mailbox cap "at most 48 a day", and the trader-workshop WARN e-mail once a day (AMENDMENT 3 :1947-1948). | blocked by: A decision: the plan states no window (UTC day or rolling 24 h) and no threshold or recovery rule for the workshop WARN. The ops_alerts docstring lists both as OPEN, and nothing is recorded in readme-answers or HANDOFF.
  - BLOCKED: FN34 wizard "exchanges" step for each venue: AMENDMENT 2 :1929, P17 AMENDMENT 4 kr-design :2432 (the Kraken connect wizard on the safe-box page with the KR23 checklist), and MV28. | blocked by: MV28's per-venue connect-status contract is Phase 17 work and is not on main. Which of the four venues the first run requires is undecided. wizard_model keeps one exchange_ready fact.
  - BLOCKED: FN30 image 0.3.0: the Dockerfile, the entrypoint's /data/.layout exit 78, trader_release image-receive, container checks C15-C17, two reproducible arm64 builds, and the compression.zstd build check (P17-08). | blocked by: deploy/router/{Dockerfile,entrypoint.sh,trader_release.py} and scripts/container_checks.py are on open Codex and claude/p6-si9-init branches. The /data/.layout grammar is not defined in any plan. The builds need Docker and the router.
  - BLOCKED: FN30 /healthz/brain answered by the portal from core's link state. | blocked by: The portal service is Phase 17. Core's link state is Phase 5/6 runtime owned by Root.
  - BLOCKED: FN31 wiring: trader_release activate/rollback with gates, src/trader/admin/api/release.py, control.sock peer 1001, and static/updates.*; C19 one-tap parent rollback (si-design :233; web.sock release.rollback_parent :522, :537). | blocked by: - deploy/router/trader_release.py is on open branches.
- Measured: trader_release.py imports no trader_domain, and release_manifest.py:3 says it "uses only the standard library". Consuming release_model, release_gates and release_status there needs an FN31 composition decision.
- The verbs need admi
  - BLOCKED: FN31 AMENDMENT 3 items (:1941): G0 "safe box READY", the sbgk-token stage, the G8 refinement for SI releases, the si peer, staged activation at START, and pending/tries for /data/releases/current. | blocked by: SI22 needs SI9 and SI16 (ROADMAP 163+11). No G0 deadline is defined. pending/tries lives in trader_release.py, which is on open branches.
  - BLOCKED: FN31 activation precondition producers: order_in_flight from exec_machine.OrderState SENT/UNKNOWN, positions VERIFIED, a fresh pre-activation snapshot COMPLETE, and disk free. | blocked by: - recon_model.py is changed on codex/p5-native-contract-price.
- "Fresh" has no numeric definition.
- The FN27 snapshot producer is Phase 19 and is not on main.
  - BLOCKED: FN31 G2 adapter from core.alive to G2Observation. | blocked by: The core.alive writer exists only on claude/p19-lane (src/trader/sys/power/alive.py), not on main.
  - BLOCKED: FN31 STUCK_SAFE urgent e-mail: the mapping from release outcome to notification. | blocked by: notify_model.UPDATE_RESULT is IMMEDIATE (notify_model.py:74-86), so an URGENT release outcome needs a P17 FN12 decision on the EventKind or template. The templates are on claude/p17-lane (notify_templates_ar.py), and the sender is in sbox (:1934).
  - BLOCKED: FN31 "migrations are expand-only; a destructive change takes two releases" (:1543; si-design :1235, :925). | blocked by: - The enforcement point (the release bundle and manifest) is on open branches.
- store/migrations and migrate.py are changed on codex/p5-native-contract-price (0005).
- The SI bench owns migration classification for SI releases.
- Which owner holds a shared classifier is undecided.
  - BLOCKED: FN32 .tbk1 key derivation and streaming seal/open; the backup.export verb; trader_release backup-pull; the `trader-vault backup restore` wrapper; src/trader/sys/recovery/export.py. | blocked by: - The FN32/SI owner decides the KDF and placement (C18 :231; backup.public_key :511 is an sbox.sock verb of SI9).
- vault custody stays until SI9.
- trader_release.py and wrappers.sh are on open branches, and the verb needs the E17 lease.
- The FN27 snapshot producer is Phase 19.
  - BLOCKED: The sbox sealed export and `trader-safebox restore` (AMENDMENT 3 :1942; si-design :370, :2100). | blocked by: This is SI9 safe-box work owned by Root and Codex, not this lane's.
  - BLOCKED: FN33 RouterOS kit (deploy/router/routeros/*.rsc and its Arabic/English README). | blocked by: It waits for SI9's interim edits of LA-5 (PC2-28) and the user's RS0 /console/inspect readings. Installing the kit is his RouterOS act.
  - BLOCKED: FN33 portal monitoring page, and the disk alarms re-based on the readme :169 reserve (AMENDMENT 3 :1952; AMENDMENT 4 storage line, kr-design :2434). | blocked by: The page is Phase 17 and E17 reads. The storage governor (si-design 4.16) is SI work and is not built.
  - BLOCKED: FN34 wizard.status verb (src/trader/admin/api/wizard.py) and static/wizard.*. | blocked by: A new verb needs admin_wire.py and api.py (E17 lease; claude/p17-lane). The static files are Phase 17.
  - BLOCKED: FN35 work that runs on the router or needs the user:
- the dress rehearsal (four venues, AMENDMENT 4);
- the RS blocks, DR-1..DR-8 and D1-D6;
- phone pairing;
- the UM>85% memory-high trigger (:1951);
- V20, together with SI28. | blocked by: These are native router runs and user acts, and emulated arm64 is forbidden. They depend on FN30-FN34, SI28 and V19.
  - BLOCKED: Phase 20 acceptance: V20 GREEN, the section 7 hardening round, the user's approval, and the COMPONENT-PHASE-EXIT checklist. | blocked by: It depends on Phases 5-19 closing (V19), router gates, the user's approval and merges to main.

### p5-emergency
- lane branch: None at None; slice branches on origin: 0
- agents: 4 (3 finished, 1 cut off at the stop); last plan None no_more_buildable_work=None
  - cut off: E3:write-bridge worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_f59708c9-51b-3 (exists=True)

### p5-stage2-revise
- lane branch: None at None; slice branches on origin: 0
- agents: 8 (8 finished, 0 cut off at the stop); last plan None no_more_buildable_work=None

### p5-stage2-revise3
- lane branch: None at None; slice branches on origin: 0
- agents: 8 (8 finished, 0 cut off at the stop); last plan None no_more_buildable_work=None

### p5-stage2-revise5
- lane branch: None at None; slice branches on origin: 0
- agents: 6 (5 finished, 1 cut off at the stop); last plan None no_more_buildable_work=None
  - cut off: revise6 worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_e69b5321-24b-6 (exists=True)

### p7
- lane branch: claude/p07-lane at cbde3ecffafe070d0c64176a8f7c9f62f0fe1af8; slice branches on origin: 8
- agents: 32 (30 finished, 2 cut off at the stop); last plan plan:p07:r5 no_more_buildable_work=False
  - cut off: build:p07:r5:p07-cli-install-intake-r5a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_c4c5a6fd-5f1-14 (exists=True)
  - cut off: build:p07:r5:p07-image-census-r5b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_c4c5a6fd-5f1-15 (exists=True)
  - BUILDABLE_NOW: B10 root installer: close the r4b re-review finding. The ancestor guards in brain_cli_install._directory, at '/' and in the component loop, need a control that bites. After that r4b can join the lane.
  - BUILDABLE_NOW: B10 root intake reader: install_from_intake(provider, version) reads the r4c intake /data/releases/cli-intake/<provider>/<version>/{bundle.tar.gz,record.json} as untrusted deploy-owned DATA, then runs verify_bundle and install_tree. Includes a constant-binding test against r4c. The invocation point stays HELD.
  - BUILDABLE_NOW: Hunk index README rows for r4b and the intake reader; reconcile the 'Dependency order for Root' (r4c intake, then the installer, then the census); add a measured cli-activate mapping note; add the round-5 report section
  - BUILDABLE_NOW: B10 image census hunks for brain_cli_install.py: Dockerfile COPY, .dockerignore, ROUTER_FILES, container_checks SOURCE_FILES/BAKED_FILES, and every census test or table that enumerates the router library files
  - BLOCKED: Root integration of all Phase 7 hunks: trader_release cli-install/cli-list, brain_cli_install and the image census | blocked by: Root release (c), ANSWER 2026-11-12 18:51 UTC: Root integrates after the current 5/6 input/role qualification and dependency ordering. The files are HELD.
  - BLOCKED: Root invocation point for the root install: who runs install_from_intake/install_tree as root (a supervisor hook or a root command) | blocked by: Root decision. deploy/router/supervisor.py and supervisor_image.py are HELD or Phase 5/6 image inputs. r4b keeps main(['install']) as CLI_INSTALL_HANDOFF_HELD.
  - BLOCKED: Release channel: point the deploy ForceCommand at trader_release so cli-install/cli-list are reachable on the router | blocked by: This is Root's release-channel integration. supervisor_image.py:3633-3637 is the refusing stub ('release channel integration required'), Dockerfile:127 copies that stub to /usr/local/sbin/trader-release, and sshd_config sets ForceCommand. All are Phase 5/6 image inputs.
  - BLOCKED: Native dispatch of the r4b/r5a root mode (--root-native-cli-install) on trader-test | blocked by: scripts/linux_gate.py router-pytest --root-control accepts only si9-fd3, sbox-installed-role and sbox-installed-metadata (origin/main 9a416db96, lines ~5552-5556). That file is shared infrastructure, forbidden for the lane. Root has not released native capacity either.
  - BLOCKED: Linux x86 focused legs for the lane tests (builder, verifier, the 2 symlink tests) and for the applied-hunk tests | blocked by: These are Linux Docker legs that only the coordinator runs (NO-WINDOWS-TESTS-20261112). No Docker in the lane.
  - BLOCKED: Linux two-build of the real Claude bundle, compared by tar_sha256 | blocked by: Needs a coordinator Linux run with the local vendor artifact (250798072 B). Windows two-build results are not evidence.
  - BLOCKED: Measured native install on trader-test, then publication of the brain.cli.tree.v1 pin in deciders.toml (all 4 profiles have tree_sha256 = "") | blocked by: Needs a native router run (Root capacity), the user's bundle push, the HELD deciders.toml, and a signed SafeBox release. Root accepts the pin only after a measured install.
  - BLOCKED: cli-activate (L0 probe, lockdown probe, canary on the active account; core verb brain.cli.activate; rollback) | blocked by: Needs the Phase 6 runner/attestd/sign-in chain, the Phase 17 portal (B11) and a user sign-in. On main the CLI path is pinned by version (deciders.toml:25; spawn_profile.py:478), so activation maps to the HELD decider tree pin.
  - BLOCKED: Official 'claude auth login' sign-in through the portal, account custody, canary, and M80 status through the actual call path | blocked by: Needs the user's act, the Phase 6 chain, and the B11/Phase 17 portal.
  - BLOCKED: B6: S01-S26 end to end through the runner with fake CLIs, plus T-S1..T-S7, property file 4, and mutations M14-M29, M35-M37, M58-M68, M73 | blocked by: Depends on the Phase 6 runner/attestd/helper chain (Codex 01a187fc, from Kimi's saved work). The harness files are on open codex/p5-* branches.
  - BLOCKED: PR31 B7/B8/B9 core-cycle integration | blocked by: Owned by Codex. PR31 head 14e01236752f is preserved; it goes through the Phase 5/6 final train.
  - BLOCKED: HB1-HB5 hardening, including the M82-M84 container mutations | blocked by: Per PLAN section 8 this comes after B11 (the Phase 17 portal), and it needs native container runs.
  - BLOCKED: B12 dress rehearsal and router rollout (BR0-BR5, sign-ins, a PREDICTION cycle from Claude then Gemini) | blocked by: Needs HB5, the Phase 8 Gemini producer, the Phase 9 pool/cycle, the Phase 17 portal, native router capacity, the user's acts, and 5/6 closure (acceptance order).
  - BLOCKED: Register the Phase 7 exit names in keys.PHASE_EXIT_NAMES | blocked by: Needs user approval (ARCHITECTURE AR-P-07), and src/trader/config/keys.py is HELD.
  - BLOCKED: Phase gates (a) and (b) GREEN, integrated review, verified merge, release/deploy, and formal Phase 7 exit | blocked by: Waits for full Phase 5/6 closure (acceptance order, PARALLEL-PHASES-7-20-20261112) and Root's final train.
  - BLOCKED: Use trader-test2/test3 for lane native jobs | blocked by: scripts/linux_gate.py has no target selector: target_problems refuses every host except trader-test. Shared infrastructure, owned by Root.

### p8
- lane branch: claude/p08-lane at 4ddafd9be8013a9dea9f4f4e1c1856f4983f9c4e; slice branches on origin: 13
- agents: 9 (9 finished, 0 cut off at the stop); last plan plan:p08:r3 no_more_buildable_work=True
  - BLOCKED: Grok B13 mutation: quota string mapped to CLI_ERROR using a captured Grok quota text | blocked by: An O2 capture of a real Grok quota/limit text is needed (PLAN.md:1489). Only uncaptured texts exist; test_cli_parsers_grok.py:176 refuses them on purpose. Capturing needs the router and the signed-in CLI (a user act).
  - BLOCKED: Grok runner wiring (consume parse_grok_envelope and grok/status.probe_report on the supervisor call/status path) | blocked by: src/trader_harness/supervisor/runner.py, invocation.py and startup.py are changed on open Codex Phase 5 branches (open_branch_files.txt), a Phase 5/6 dependency.
  - BLOCKED: Close the GROK_SPEC open items (sign-out command, signed-out CALL text, model list beyond grok-4.7) | blocked by: Needs new O2 captures on the router, and src/trader_domain/brain_specs.py is on open Codex branches.
  - BLOCKED: Remove _never_true for KIMI_CLI and set the HUMAN enable rows in src/trader/config/keys.py (Kimi, Ollama) | blocked by: src/trader/config/keys.py is changed on open Codex branches (for example codex/p5-native-contract-price).
  - BLOCKED: Kimi: ProviderSpec/SPECS row, EXTRACT mode, envelope/status parsers, CAPTURED S01/S02/S10/S11 fixtures, providers/kimi prep module with the 15 deny rules, LOCKDOWN on any tool event (B14) | blocked by: (a) There are no Kimi captures in .cache/brain-design/captures (D25 needs O2, PLAN.md:1672). (b) brain_specs.py and scope_brain.py (EARLY_BRAIN_PACKAGES row) are on open Codex branches. (c) KIMI-ENDED-20261109: renewing the subscription is the user's act.
  - BLOCKED: Local model: providers/local/ollama.py (httpx2 to 127.0.0.1:11434), SCOPE-NET grant row, EARLY_BRAIN_PACKAGES row, supervisor ollama service, cadence/roles/weight cap (B14) | blocked by: tests/architecture/rules/scope_brain.py (both rows) is on open Codex branches. There is no Ollama capture. The supervisor service files are on open branches.
  - BLOCKED: Local model O3 measurement (llama-bench / Ollama tokens per second, memory per call), then BR6 memory setting | blocked by: A native router run; router test capacity stays with Phases 5/6.
  - BLOCKED: Gemini agy 1.4.10 production pin migration (SPECS version/tree pin coupled to the B10 bundle) with new 1.4.10 captures | blocked by: brain_specs.py is on open Codex branches. No 1.4.10 runtime captures exist (running the CLI and sign-in are user/router acts). It is coupled to the B10 image/release.
  - BLOCKED: Cross-check that the builder's installed_tree_sha256 equals deploy/router/brain_root_policy.tree_sha256 measured on a real installed tree | blocked by: brain_root_policy.tree_sha256 (line 359) requires uid-0 ownership and immutable modes, which needs a native Linux root run. brain_root_policy.py is also on open Codex branches.
  - BLOCKED: P8-BUNDLE-E01: native A/B affected run of the CLI bundle builder with a clean source receipt, plus the current two-build proof | blocked by: Docker/native runs are outside this lane; Root holds the capacity until Phases 5/6 close.
  - BLOCKED: Pre-gate Docker focused legs A/B on the round-1 affected paths (tests/architecture, tests/hardening, test_spawn_profile.py, test_prep_grok.py, test_provider_status_grok.py, test_build_cli_bundle.py, test_qualify_agy_artifact.py) and the router legs | blocked by: Docker and router runs are not part of this lane (PARALLEL-PHASES-7-20-20261112); they wait for Root to release capacity.
  - BLOCKED: Installer/activation, B11 portal sign-in tiles, B12 dress rehearsal, official sign-ins and canaries for agy/grok/kimi, full x86+ARM gates, integrated review, final train, merge, release | blocked by: Needs full acceptance of Phases 5/6 (and Phase 7 for formal closure), plus user acts (sign-in, subscription), router runs and merge/deploy, all outside this lane.

### p8b
- lane branch: None at None; slice branches on origin: 0
- agents: 26 (25 finished, 1 cut off at the stop); last plan plan:p08:r3 no_more_buildable_work=None
  - cut off: plan:p08:r3 worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_1076e8dc-d55-26 (exists=True)

### p8c
- lane branch: None at None; slice branches on origin: 0
- agents: 17 (16 finished, 1 cut off at the stop); last plan plan:p08:r3 no_more_buildable_work=None
  - cut off: plan:p08:r3 worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_96c06fa5-ba6-17 (exists=True)

### p9
- lane branch: claude/p09-lane at d7ba4fbbc91a09e71f939242c710a4751ee8ca18; slice branches on origin: 16
- agents: 56 (53 finished, 3 cut off at the stop); last plan plan:p09:r4 no_more_buildable_work=False
  - cut off: fix:p09:r4:p09-read-views-fix-r4a worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cfe98485-082-28 (exists=True)
  - cut off: fix:p09:r4:p09-provider-performance-fix-r4c worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cfe98485-082-29 (exists=True)
  - cut off: fix:p09:r4:p09-ai-availability-fix-r4b worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_cfe98485-082-30 (exists=True)
  - BUILDABLE_NOW: Fix the r2a read views. 2 MAJOR: a DECISION is visible before it existed; cycle ends are counted after as_of. 2 MINOR: the at_utc_ns content comparison; a second CYCLE_STARTED silently replaces the first. This is slice r4a.
  - BUILDABLE_NOW: Fix the r3a AAL. 2 MAJOR: the canary is not bound to the span it opens; the routable hand-over names forecast_routes. 3 MINOR: day-roll canary, read cost, two hand-over consequences. This is slice r4b.
  - BUILDABLE_NOW: Fix the r3c ProvPerf. 1 MAJOR: a departed provider can lead. 3 MINOR: uncompared rivals with strong paired evidence, newest cell as ScoreBook's _seen, the call cut at the boundary. This is slice r4c.
  - BUILDABLE_NOW: Fix the r3b CANDIDATE gate. 1 MAJOR: the EPISODE_TAKEN widening of the CANDIDATE/v1 domain, handled by path (b) plus an exact proposed brain_records hunk. 4 MINOR: late-gating guard, docstrings, single writer, renaming CandidatePlan to GatePlan. This is slice r4d.
  - BUILDABLE_NOW: Fix and re-anchor the r3d Phase 9 evidence report after the round-4 integration. 2 MAJOR: HANDOFF line anchors; rows for the frozen P6-R8 CoreInvocationProducer (runtime.py:341-557) and brain_invocation.py. 3 MINOR: lease rows for brain_ensemble, brain_outputs and other trader_domain files; composition needs a brain.py/app.py call site; stale head ids. Also map r3a-r3c and r4. Left to the next rou
  - BUILDABLE_NOW: B9 discussion engine owner over BrainRuntime, as a new brain/** module. Flow: durable CANDIDATE, then an Episode (its pool from the journaled POOL, its plan from discussion.candidate_plan), then debate.step, then a BrainJob submit for BULL/BEAR/RISK/FINAL through BrainRuntime.submit with CoreInvocationProducer unchanged, then receipts to RoleAnswers, then the DECISION append. It takes an injected 
  - BUILDABLE_NOW: A BrainRuntime per-provider routable predicate for the AAL hand-over, as an additive change to runtime.py outside CoreInvocationProducer. Required: enabled, live session, completed status installed/version_ok/signed_in, model accepted, canary in the current activation's context, not held by installation. Never cadence or budget pacing. Do this after r4b merges.
  - BUILDABLE_NOW: ensemble.mode SINGLE/MULTI/DISCUSSION kernel (M§7) with an injected policy. SINGLE: every role on one provider, diversity LOW. MULTI: pool and candidates without a discussion. Do this after r4d merges; the key registration is blocked separately.
  - BUILDABLE_NOW: B8 code baselines CLIMATOLOGY and NAIVE MOMENTUM (z1/z24, fitted walk-forward), scored the same way as a read-only comparison. They are not journaled, because ScoreCell.provider is a closed ProviderId.
  - BUILDABLE_NOW: tests/integration/brain/test_cycle_replay.py (B8 acceptance): the recorded klines in tests/integration/brain/data, fake runners and a fake preparer, ManualClock, and the expected PREDICTION, label and score counts through cycle, labels and scores.
  - BUILDABLE_NOW: A Core PROMPT_REFUSED test in a new test file: BrainRuntime with looks_like_secret as prompt_guard, asserting PROMPT_REFUSED, the SECRET_IN_PROMPT security event and no dispatch (runtime._prepare). All 12 existing constructions pass a guard that returns False.
  - BUILDABLE_NOW: B9: FINAL reads the calibration status. Add it to the FINAL row of discussion.py VISIBILITY, RoundMaterial and pool_numbers, plus a dissent value derived in debate.py. A new DECISION record field stays blocked.
  - BUILDABLE_NOW: Open MINORs from r1d and r2c: widen the vendor-name guard beyond ProviderId spellings (discussion.vendor_names_in); an answer received after its call deadline but before the next step is accepted (RoleAnswer has no receipt time, so a step is needed at each deadline).
  - BUILDABLE_NOW: A kernel that detects a weight change above 0.05 between consecutive WEIGHT_SNAPSHOTs (scores.py WeightBook result). The portal projection stays blocked.
  - BUILDABLE_NOW: brain.discussion read-view kernel (rounds, seats, hops, structured answers, outcome) as a new brain/** module. Wiring it into brain_adminwire is blocked.
  - BUILDABLE_NOW: All-brains coverage control. Every ProviderId (Claude, Codex, Gemini/agy, Grok, Copilot, Kimi, Mistral/vibe, local with a Qwen and a Llama model id) goes through the lane kernels: pool voters, labels, score cells, AAL rows, ProvPerf cells, routing chains. It asserts that no brain is dropped silently and that the local family stays FORECASTER/SCREENER only. Do this after the r4 merges.
  - BUILDABLE_NOW: Coordinator, on Linux: Docker focused legs A and B, with source receipts from detached frozen worktrees, for every lane test of rounds 1-4. Include a real-clock measurement of AvailabilityBook.view() on a production-sized journal before Root wires the reader.
  - BLOCKED: Decision outcome labels: DIRECTION/BARRIER from FINAL, and NO_TRADE as a hypothetical candidate plan. | blocked by: DecisionRecord (brain_records.py:949) has no plan and no exchange-time receipt (at_utc_ns only). brain_records.py is not released and is three-dot listed on 11 codex/p5-* branches, so Root/Codex must decide a record version.
  - BLOCKED: B9 debate value: FINAL Brier against the pool, LCB90 <= 0 at n_eff >= 300; code may only lower debate.max_per_day, and the user is told. | blocked by: Needs the decision labels above. Also: the debate.max_per_day key in src/trader/config/brain_keys.py (not released; on 11 Codex branches) and a user notice through the portal (Phase 17).
  - BLOCKED: Settings keys routing.<ROLE>, debate.*, ensemble.mode, ensemble.candidate.min_edge, ai.label.* and ai.aal.recover_hold_s. | blocked by: src/trader/config/brain_keys.py is not released and is listed on 11 codex/p5-* branches. src/trader/config/keys.py is HOLD by Root: only exact additive hunks in lane evidence.
  - BLOCKED: Compose CandidateBook into a deployed runtime, so that it writes EPISODE_TAKEN SKIP records. | blocked by: A record-reader revision that covers the CANDIDATE skip_reason EPISODE_TAKEN must land in brain_records.py first (Root/Codex; exact hunk from r4d). Otherwise a rollback reader latches JOURNAL_BROKEN.
  - BLOCKED: Wire the AAL ai_available fact into OperatingFacts (HO9-05 consumer). | blocked by: src/trader/risk/inputs.py and src/trader/sys/service/operating_reader.py are Root's Phase 5 composition and are changed on open Codex branches.
  - BLOCKED: B8/B9 composition wiring: labeller and books daily at 00:30 UTC, a REST kline port through the Phase 3 MarketClient, candidate gate, discussion engine, read views into the admin listener. | blocked by: Needs a call site in src/trader/sys/service/brain.py (not released; on 11 Codex branches) or app.py (excluded). brain_*.py service files belong to the Phase 7 lane (additive). brain_adminwire.py is not released.
  - BLOCKED: Portal notice of a weight change above 0.05, and the brain.discussion portal projection. | blocked by: src/trader_domain/brain_adminwire.py is not released (on 11 Codex branches); the Phase 17 portal.
  - BLOCKED: BrainAdmin journals an ENABLE when the journal's switch and the provider.<id>.enabled setting disagree (r3a review follow-up). | blocked by: src/trader/sys/service/brain_admin.py is written by the Phase 7 lane and is listed on 11 Codex branches.
  - BLOCKED: Logical worker identity runtime (v2 dispatch through wire, journal and runtime), including Meta Llama beside Qwen in one cycle. | blocked by: brain_work.py, brain_records.py and brain_wire.py are not released and are listed on 11 codex/p5-* branches. request_id_of (brain_ids.py:221-244) has no model or worker field. runtime.submit_v2 refuses with REQ2_WIRE_JOURNAL_CAPABILITY_UNAVAILABLE.
  - BLOCKED: Specialist hierarchy and audit acceptance (BR-REF-20261026-1..7): bounded worker DAG admission, closed judge questions and WATCH, dossier, decision-to-money audit trail, portal provider/account/worker tree. | blocked by: Needs the worker identity runtime above, B17 / P5 HO9-03 (decision to intent to order to fill) and the P17 portal. The BR-REF-4 consumers are Phase 10 OP9/OP10.
  - BLOCKED: malformed_ai_response operating fact producer. | blocked by: Defined only once decisions reach intents (B17/HO9-03). The wiring is in Root's operating reader (open branches).
  - BLOCKED: Default discussion seats (BULL/BEAR/RISK/FINAL) for Kimi, Copilot and Mistral beside agy, grok, codex and claude. | blocked by: A Root/user decision: routing.<ROLE> is a HUMAN key and is not registered. These providers also have no SPECS until Phase 8 B13/B14.
  - BLOCKED: Provider readiness for the full ensemble: Gemini/agy, Codex, Grok, Kimi, Copilot, and the local Qwen plus Meta Llama signed in, canaried and installed. | blocked by: The Phase 8 lane and the user's sign-ins. The Llama model file is proposed to the user before any download (P8-CODEX-COPILOT-LLAMA-20261112). Kimi needs its subscription renewed (KIMI-ENDED-20261109).
  - BLOCKED: M59 (vault path in the prompt), the end-to-end T-S8 poisoned-config test, and the O2 marker-imitation control. | blocked by: No role-visible prompt is assembled: prompts.py BP2 is UNMEASURED_NOT_ACTIVATED, the SI6 preparer is missing, and production passes prepare=None (brain_cycle.py:95).
  - BLOCKED: Make the Core secret pattern match the plan's tvk1 and base64 (+, /, =) cases, which only the runner pattern matches today. | blocked by: src/trader/config/secret_scan.py is outside the lane's area (config); Root must decide.
  - BLOCKED: Phase 9 external components (COMPONENT-PHASE-EXIT-20261108): TradingAgents, AI Hedge Fund (virattt), HKUDS AI-Trader. | blocked by: The pinned upstream source and the licence/NOTICE review need a network download, which lanes may not do. The HKUDS root LICENSE returned 404 (.cache/ROADMAP.md:778).
  - BLOCKED: AR-P-09 'first GOVERN cycle', proposed NOT_APPLICABLE (RULES-PRECEDENCE voids AI-authored limits). | blocked by: Root/user confirmation.
  - BLOCKED: Whether recent performance (M§9) takes part in ProvPerf naming. | blocked by: A decision. Recording it in readme-answers is outside the lane's files.
  - BLOCKED: Mistakes-ledger entry and lesson for the round-3 prefix-cut defect (counters cut at START miss records that a recovery appends later). | blocked by: docs/spec/mistakes-ledger.md and AGENTS.md are shared files; this is a coordinator act.
  - BLOCKED: Router legs, HB5 mutation run, integrated review, final train, merge to main, release and Phase 9 acceptance. | blocked by: PARALLEL-PHASES-7-20-20261112: Phases 5 and 6 are accepted first, and the router test capacity stays with Root's 5/6 work.

### primary-build
- lane branch: None at None; slice branches on origin: 0
- agents: 12 (12 finished, 0 cut off at the stop); last plan None no_more_buildable_work=None

### primary-design
- lane branch: None at None; slice branches on origin: 0
- agents: 6 (6 finished, 0 cut off at the stop); last plan None no_more_buildable_work=None

### primary-stage2
- lane branch: None at None; slice branches on origin: 0
- agents: 8 (8 finished, 0 cut off at the stop); last plan None no_more_buildable_work=None

### protection-abi
- lane branch: None at None; slice branches on origin: 0
- agents: 6 (5 finished, 1 cut off at the stop); last plan None no_more_buildable_work=None
  - cut off: challenge:2 worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_286521ea-485-6 (exists=True)

