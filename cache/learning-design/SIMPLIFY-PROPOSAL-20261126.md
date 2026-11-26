# SIMPLIFICATION OF THE LEARNING PLAN, PHASES 13-16 AND THE LE HOOKS (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («موافق» on all six recommendations). Binding through AMENDMENT SIMPLIFY-LEARNING-20261126 at the end of .cache/learning-design/PLAN.md. Decision records: readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 and LIVE-CAPITAL-LADDER-AUTO-20261126. Method: 4 readers and 4 independent skeptics (24 verdicts corrected, 8 missed items added); verdicts KEEP, SIMPLIFY, REMOVE, ALREADY_DONE (origin/main 2026-11-26), OBSOLETE, DECIDED.

Totals: ALREADY_DONE 5, DECIDED 1, KEEP 198, OBSOLETE 23, REMOVE 1, SIMPLIFY 64 (292 items).

## Tasks LE9-LE13 (phases 13, 14, 15, 16; plan lines 1272-1445)

This part covers LE9 (shadow engine, Phase 13), LE10 and LE11 (paired adaptation lane; autopsy, memory, patterns and reports, Phase 14), LE12 (Lab bridge, Phase 15) and LE13 (Champion/Challenger, Phase 16). It also covers LE14a/b, which sit in the same line range (1438-1442). These tasks ask for no in-process self-tamper fences. The L0 kernels already written for them sit on the unmerged branches origin/claude/p13-lane, p14-lane, p15-lane and p16-lane, and they contain no fence markers. origin/main has only placeholder packages for them. The main simplification removes double builds with the Phase 12-13 plan: LE9 is BT20, LE12's validation kernel and TrialLedger are BT7/BT8, its canaries, benchmarks and crash replays are BT11/BT13, the fill haircut is BT19, and LE13's veto metrics are BT21's PaperGate. It also brings each repeated mechanism down to one: one scheduler, one loop-lag governor, one hypothesis registration and one demotion state machine. Tests and gates follow the approved P17-P20 standing changes: per-task pre-gate plus focused legs, one final train, each mutant once on x86, and no emulated legs. Every real protection stays (LOOSEN statistics, caps, cooldowns, rollbacks, pre-registration, no look-ahead, 2x costs, books never pooled, zero non-GET shadow, lab sandbox, promo.* human-only, GO LIVE). LE13's paper wait before LIVE is overtaken by LIVE-FROM-FIRST-DAY. One LE10 stage-order question goes to the user.

Final verdicts: KEEP 38, OBSOLETE 1, SIMPLIFY 20

### Items that change the plan (approved)

**LE-LATE/LE9: LE9 as a separate task (shadow engine and thinning)** (plan 1272, 1280) -> **SIMPLIFY**
- Why: Duplicate of another plan's task: Phase 13 BT20 builds exactly this component ('LP LE9 unchanged': same src/trader/learn/shadow/ files, shadow_run/shadow_obs tables, learn.shadow.* keys, tests). Two task entries invite two builds and two acceptances.
- Change: Replace the LE9 body with one line: 'Built once as Phase 13 BT20 on FM2; the Behaviour rows below are BT20's spec; no separate LE9 code, gate or acceptance.' The rows are kept with the verdicts given below.
- Protection that remains: Every LE9 behaviour (SH-1..SH-5, thinning, HYPOTHETICAL rows, no order/reservation, zero non-GET, governor, caps) is built and tested once, in BT20.
- Evidence: .cache/p12-design/PLAN.md:582 (H-7 'LE9 is implemented as BT20 on FM2'), :1280-1291 (BT20). L0 kernels shadow_thinning.py (BT20a) and shadow_admission.py (BT20b) are on origin/claude/p13-lane, not merged. origin/main has only the src/trader/learn/__init__.py placeholder.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): BT20 does not restate the spec. It points back to LE9: p12 PLAN:1283 says 'Files: as LP LE9' and :1285 says 'LP LE9 unchanged'. Removing the LE9 body would delete BT20's only spec. The draft keeps the rows anyway, so this is a merge, not a removal. Change: LE9 stays as the spec (lines 1274-1301), built and accepted once as BT20 (p12 H-7 :582), with no separate LE9 gate or acceptance. Verified: origin/main 331281a4fe has only the src/trader/learn/__init__.py placeholder. shadow_thinning.py and shadow_admission.py are on origin/claude/p13-lane, not merged.

**LE-LATE/LE9-PRE: Router benchmark precondition** (plan 1274-1278) -> **SIMPLIFY**
- Why: The same precondition is listed twice (the P12 plan's P3 kit says the same thing), and most of it is already measured (P10 AMENDMENT 1 router benchmark). A separate benchmark campaign duplicates both.
- Change: Reuse the measured router factors (decode 5.0-6.3x, WS receive 9-15x). Replace the campaign with ONE native run of BT20's tests on the phase's dedicated test container, recording: per-observation CPU of the real ShadowEngine/FM2 fill step, RSS, and a one-line read of the worker's nice/SCHED_IDLE class. Set K and max_studies from that measurement.
- Protection that remains: The loop-lag governor and the K/max_studies caps stay the runtime guard. Measure-before-change stays.
- Evidence: .cache/p10-design/PLAN.md AMENDMENT 1 lane P0-1 (router_bench_2026-10-15.json); .cache/p12-design/PLAN.md:747, :1499 (same LE9 precondition as the P3 kit); readme ROUTER-THREE-CONTAINER-CAPACITY-20261124 (per-job RSS measured).

**LE-LATE/LE9-SH1: SH-1 champion twin (book trades re-marked with the paper fill model)** (plan 1284) -> **SIMPLIFY**
- Why: The re-mark recomputes a value that already exists. Before GO LIVE the champion book is PAPER, whose fills already carry a STRESS price (BT18 FillAudit). After GO LIVE, the BT21 PAPER twin of each live trade carries it too.
- Change: SH-1 reads the STRESS fill price from the existing FillAudit row of the PAPER book or of the BT21 PAPER twin. It computes an FM2 re-mark only when no twin fill exists.
- Protection that remains: C8 stays: the same fill model and cost stress on both sides of every pair.
- Evidence: .cache/p12-design/PLAN.md:1239-1244 (BT18: BASE and STRESS on every fill, FillAudit), :1299 (BT21 PAPER twin after GO LIVE), :1285 (BT20: FM2 at STRESS on both sides). origin/main src/trader/adapters/paper/venue.py is PaperVenue v1 (UNCALIBRATED); FM2 is not merged.

**LE-LATE/LE9-FILL: Same fill model both sides; calibration haircut per bucket** (plan 1290) -> **SIMPLIFY**
- Why: The haircut is Phase 13 BT19's FillCalibrator. Restating it inside the shadow engine invites a second calibration.
- Change: Keep the rule 'same fill model on both sides'. The shadow engine consumes cost_model_version and the BT19 haircut and does not compute a haircut itself.
- Protection that remains: Honest costs: one calibrated haircut (raised at once, lowered only through L8) applied to both sides.
- Evidence: .cache/p12-design/PLAN.md:1261-1278 (BT19). fill_calibration.py is on origin/claude/p13-bt19-fill-calibration-kernel-r1b and p13-lane, not merged.

**LE-LATE/LE9-GOV: Governor pause at core loop-lag p99 > 50 ms; caps K and max_studies** (plan 1292) -> **SIMPLIFY**
- Why: The protection is real (it keeps the trading path's latency on the home router), but the lab job pause in BT8 is a second governor on the same metric and threshold.
- Change: One loop-lag governor (one measurement) pauses both shadow work and lab jobs. learn.shadow.pause_loop_lag_ms and lab.pause_loop_lag_ms stay as two keys read by that one governor. Thresholds and caps are unchanged; an unmeasured lag still pauses.
- Protection that remains: Shadow and lab work still yield to trading at 50 ms p99; the caps are unchanged.
- Evidence: .cache/p12-design/PLAN.md:967, :977 (BT8 lab.pause_loop_lag_ms 50); governor_decision in shadow_thinning.py on origin/claude/p13-lane, not merged.

**LE-LATE/LE9-T-SPY: Test: a twin never reaches PaperVenue or Binance (transport spy)** (plan 1296) -> **SIMPLIFY**
- Why: Duplicate test: Phase 13 BT22 already runs the transport spy over a paper, shadow and calibration session, and BT18/BT20 carry the mutant 'twin reaches a venue'.
- Change: Keep ONE transport-spy test (BT22 test_paper_zero_writes, shadow included) plus BT20's mutant. No second spy suite here.
- Protection that remains: Zero non-GET is still proven by one spy test and a killing mutant.
- Evidence: .cache/p12-design/PLAN.md:1257 (M13-01), :1289 (BT20 mutation), :1340 (BT22 test_paper_zero_writes).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft keeps only BT22's HTTP spy (p12:1340, non-GET over the session). That spy cannot see a twin handed to PaperBroker or PaperVenue: that path is in-process book contamination with no network request, and it breaks G8 (line 330) and the 'write paper.db' Must NOT. BT20's mutant 'a twin reaching PaperBroker' (p12:1289) would then survive. Safer form: keep one BT20 unit test with a spy on the paper venue/broker interface (twin never reaches PaperBroker), and let BT22's session spy cover the Binance/non-GET part. No second HTTP spy suite.

**LE-LATE/LE10-SRC: Proposal sources (THROTTLE, weekly schedule, LE12 results, cards, AI RESEARCH_ANALYST)** (plan 1319-1324) -> **SIMPLIFY**
- Why: The THROTTLE and weekly triggers are also LE12's schedule (line 1385), so the plan has two weekly schedulers and two +/-1 grid generators for the same lineage.
- Change: Before LE12 lands, LE10's weekly/THROTTLE trigger uses next_variants. Once LE12 lands, the same triggers start an LE12 re-tune only, and LE10 consumes its ORDERED proposals. lab_retune_grid builds its axes from next_variants. The card and AI sources are unchanged (with provenance, same code evidence).
- Protection that remains: Every proposal still enters S0 pre-registration and the full ladder.
- Evidence: next_variants is in learn_gate.py (origin/claude/p14-lane) and lab_retune_grid.py/lab_retune_schedule.py in origin/claude/p15-lane, both unmerged: two generators.

**LE-LATE/LE10-T-RB3: RB3 crash mid-rollback (real kill via P5 E19)** (plan 1335) -> **SIMPLIFY**
- Why: Recovery after restart is a real protection, but a kill matrix is heavy. The approved P19 FN25-T3 form kills only around the task's own new writes.
- Change: Deterministic kill points only around the rollback's own writes (before and after the ChangeRecord/AdaptationSet commit), using the P5 E19 harness on x86 Docker. Restart must converge to exactly the parent or the new set, never a mix. No campaign or emulated leg.
- Protection that remains: Crash safety of a rollback is still proven at its write boundaries.
- Evidence: .cache/p17-design/PLAN.md:2167 (FN25-T3 ~6 kill cases), :2130 (no emulated legs).

**LE-LATE/LE10-MUT: LE10 mutation list (LM05, LM07, LM08, LM18, LM19, LM23, loosen without E, per-symbol loosen, cooldown/loss hold/step cap removed)** (plan 1340) -> **SIMPLIFY**
- Why: The mutant set guards real limits; only the run cost is cut.
- Change: The set is unchanged. Each mutant runs once on x86 legs. Rerun a mutant only when its subject, killing test, import-graph affected set or refusal path changed (lesson 46). Verify the restore by clean-tree identity, not by rerunning the gate.
- Protection that remains: Every mutant is still killed once against the final source.
- Evidence: .cache/p17-design/PLAN.md:2130, :2235 (GATE-MUTATION).

**LE-LATE/LE10-ACCEPT: Acceptance: GATE GREEN; thorough exit GREEN (section 8 applies the same per-task gate to LE9-LE13)** (plan 1342 (section 8 lines 763-766)) -> **SIMPLIFY**
- Why: A whole gate per task and arm64/container legs are the over-heavy form that the user replaced for every phase.
- Change: Per task: the pre-gate plus import-graph focused legs (tests/architecture, tests/hardening when named), each with a source receipt. One x86 whole gate plus one router A/B run only in the final train. The thorough exit runs once on x86, its result recorded and reused. No emulated arm64 or container leg; the native router run covers aarch64 Decimal determinism.
- Protection that remains: Same tests and statistics, run once on the exact source.
- Evidence: .cache/p17-design/PLAN.md:2130, :2233 (GATE-PER-TASK); readme FINAL TRAIN, LEGENDARY-HOME-ROUTER-20261120.

**LE-LATE/LE11-PAT: Pattern discovery V0-V5 (independent events, 1,000-draw matched baseline, BH 0.10, pre-registered confirmation, 3 symbols and both halves, regime split)** (plan 1358-1365) -> **SIMPLIFY**
- Why: The rules are real out-of-sample and multiple-testing protection. The matched-baseline sampler and bootstrap already exist as BT7 L0 kernels, so a second sampler would duplicate them.
- Change: V0-V5 thresholds are unchanged. The 1,000 baseline draws and the bootstrap come from BT7's lab_stats (lab.baseline.draws). There is one BH helper, and PatternScanner implements no sampler.
- Protection that remains: Same validation steps and thresholds.
- Evidence: .cache/p12-design/PLAN.md:932, :939 (BT7 matched baseline, draws 1000). learn_memory.py (p14-lane, unmerged) takes the draws as caller input.

**LE-LATE/LE11-HYP: STRATEGY-LAB CANDIDATE cards become hypothesis rows (origin KNOWLEDGE)** (plan 1374 (and LE12 line 1405)) -> **SIMPLIFY**
- Why: Three plan places register the same cards: BT8 (211 cards REGISTERED in the TrialLedger), LE11 (hypothesis rows) and LE12 (pre-registered MAJOR hypotheses).
- Change: One registration path. BT8 registers each card once in the TrialLedger. LE11's hypothesis row references that trial id, and LE12 consumes it without registering again.
- Protection that remains: Every card stays counted once in the multiple-testing budget (no undercount, no double count).
- Evidence: .cache/p12-design/PLAN.md:976 (BT8 registers the 211 knowledge-card hypotheses).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): One card identity is right: BT8 registers the 211 cards as 'REGISTERED, not run' (p12:976). But 'LE12 consumes it without registering again' would skip the per-experiment pre-registration: ExperimentRegistry chains spec hash, grid, window, universe, seed and success keys BEFORE the job is spooled (p12:965). The S0 rule hashes before the window opens (line 514). That is a KEEP protection against look-ahead and p-hacking. Safer form: the card id is registered once (BT8), and LE11's hypothesis row references it. Each LE12 study still pre-registers its own experiment, and every evaluated candidate is a ledger trial (line 1398; a trial is a distinct spec_hash, window and universe, p12:518).

**LE-LATE/LE12-FILES: trader_lab retune.py, validation.py (DSR, PBO-CSCV, CPCV, bootstrap, numpy), core TrialLedger** (plan 1382) -> **SIMPLIFY**
- Why: Duplicate of the Phase 12 plan: BT7 builds DSR/PBO/CPCV/bootstrap as the exact L0 kernel (numpy is barred from gate numbers, C8), BT8 builds the TrialLedger (C7: 'LE12 reuses it'), and BT13 runs the validation pipeline.
- Change: LE12 builds only RetuneStudy (schedule, grid, selection, ordered proposals). It calls BT7/BT13 for statistics and BT8 for the ledger. Drop validation.py and the LE12 TrialLedger. numpy stays for the SCREEN tier only.
- Protection that remains: The same DSR/PBO/CPCV numbers and the same hash-chained ledger, built once.
- Evidence: .cache/p12-design/PLAN.md:179-189 (C7, C8), :582 (H-7), :929-988 (BT7, BT8). lab_retune_*.py on origin/claude/p15-lane; trial ledger on origin/claude/p12-trial-ledger-r5a; all unmerged.

**LE-LATE/LE12-ALSO: Also: benchmarks (ratia-08), CONCENTRATED (BUC-05), staleness canary/shuffled labels/time reversal (ratia-07), crash replays, card/TRIAGE candidates** (plan 1400-1405) -> **SIMPLIFY**
- Why: Duplicate of the Phase 12 plan: BT13 already builds the benchmarks, concentration flag and crash suite, BT11 the leakage canaries, BT8 the card/T162 registration.
- Change: LE12 runs BT13's existing checks (benchmarks, CONCENTRATED, crash suite) on each study's finalists through the lab_gate report. BT11's canaries stay BT11's standing tests. Card and TRIAGE candidates come from the BT8 registration (LE11-HYP). No second implementation.
- Protection that remains: Every check still applies to every finalist.
- Evidence: .cache/p12-design/PLAN.md:1055-1077 (BT11), :1108-1142 (BT13), :975-976 (BT8). crash-days on origin/claude/p12-crash-days-r4d; lab_gate on origin/claude/p12-lab-gate-r1a; both unmerged.

**LE-LATE/LE12-T: Tests: DSR golden, PBO noise/planted edge, CPCV purge/embargo, ledger chain, planted-edge leakage canary** (plan 1408-1413) -> **SIMPLIFY**
- Why: Duplicate tests: all five are already BT7/BT8/BT11 tests (and the DSR/PBO goldens are frozen invariants by the SI amendment).
- Change: Drop the five from LE12; they run once where their code lives. LE12's own tests cover only RetuneStudy's Behaviour rows: the schedule trigger, the <= 81 grid, every candidate ledgered (failures included), and proposals only, never activation.
- Protection that remains: Every listed check still runs once against the kernel that LE12 imports.
- Evidence: .cache/p12-design/PLAN.md:941-952 (BT7 goldens/properties), :979-985 (BT8 chain), :1065-1072 (BT11 LA tests); plan amendment line 1754.

**LE-LATE/LE13-VETO: Veto metrics (M§37: drawdown, CVaR95, cost drag, stability, regime robustness; paired LCB > 0)** (plan 1419 (5.9 lines 619-622)) -> **SIMPLIFY**
- Why: Duplicate: Phase 13 BT21's PaperGate already computes the PAPER-forward M§37 vetoes and paired LCB against the champion, and the P12 plan states that LE13 consumes them.
- Change: PromotionDesk consumes the BT21 PaperGate and BT13 lab_gate verdicts and does not recompute veto metrics. It adds only the desk decision: e-BH, probation, replacement and the approval switch.
- Protection that remains: Same vetoes at the same 10% relative margin, computed once.
- Evidence: .cache/p12-design/PLAN.md:559-566, :582 (H-7 'LE13 consumes lab_gate and PaperGate'), :1293-1302. paper_gate.py (p13-lane) and promo_gate.py/promo_criteria.py (p16-lane) are both unmerged and overlap.

**LE-LATE/LE13-DEMOTE: Demotion and retirement of MAJOR versions** (plan 1419 (5.9 lines 629-637)) -> **SIMPLIFY**
- Why: Duplicate logic: 5.9 demotion (CUSUM OFF, RB4, retire after 3 in 90 days) is the same rule-state machine as LE6 (L5 RULE_STATE, learn.retire.strikes 3 / 90 days) plus LE10's RB triggers.
- Change: One demotion state machine serves both MINOR and MAJOR. The MAJOR-only triggers feed it as inputs: protection failure goes to OFF; an execution incident in 30 days, a role quorum lost 72 h, or a data-quality failure 12 h gives THROTTLE.
- Protection that remains: Demotion stays immediate, deterministic and AI-free; LR-44/LR-47 are unchanged.
- Evidence: Plan 5.5 line 540, 7 line 728 (learn.retire.*), 5.9 lines 629-637. p16-demotion-kernel-r1c and p16-demote-* branches are a separate demotion kernel, unmerged.

**LE-LATE/LE13-NOTIFY: Notifications** (plan 1419, 1423) -> **SIMPLIFY**
- Why: The approved P17 revision removed core senders; core emits only typed events to the safe-box mailer.
- Change: PromotionDesk emits typed notify_model events (portal notice plus sbox mail.send). No own sender.
- Protection that remains: The user still gets every promotion and demotion notice.
- Evidence: .cache/p17-design/PLAN.md:2223-2224 (FN12-SENDER OBSOLETE, FN12-EVENTS).

**LE-LATE/LE13-MUT: Mutations: LM24, promotion on hypothetical rows, loss hold removed** (plan 1434) -> **SIMPLIFY**
- Why: The mutants guard real limits; only the run cost is cut.
- Change: Same mutants, each run once on x86. Rerun only when the subject, killing test, affected set or refusal path changed.
- Protection that remains: Each is killed once on the final source.
- Evidence: .cache/p17-design/PLAN.md:2130, :2235.

**LE-LATE/LE14b: Full Learning Center (Phase 17): everything in section 13, Arabic RTL** (plan 1441-1442) -> **SIMPLIFY**
- Why: The build technology and the test campaign are already governed by the approved P17 revision; a separate LE14 container leg (section 8 line 764) is cancelled.
- Change: React+TS screens on P17's shared components and typed read projections of the learn.* read verbs (PORTAL-REACT-TS). XSS/CSP checks run once in the P17 suite. No container leg. Section 13 pages and verbs are unchanged.
- Protection that remains: The freeze, undo, pin, restore and typed confirmations stay; server-side authority is unchanged.
- Evidence: Plan amendment 1832; .cache/p17-design/PLAN.md:2205 (FN17-c), :2219 (FN2-SHELL), :2130 (no container leg).

**LE-LATE/LE13-LIVESHARE: 5.9's line 'LIVE PROBATION at m 0.5 ... P4 CONTROLLED LIVE (0.10 share) bounds the whole account', which LE13 applies as '5.9 exactly'** (plan 1422 (5.9 lines 623-626)) -> **OBSOLETE**
- USER 2026-11-26: Read 5.9 against the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps down at once and restarts at 10% after a drawdown; below 1,000 USD the full balance is traded (row 186). The AI policy may still set a smaller share (TIGHTEN), never a larger one. This supersedes the 'full share' reading of ONE-LIVE-RUNG-20261113 for the capital share; FIRST-LIVE-EVIDENCE-20261113's per-version gates are unchanged.
- Why: The wording needs an update, not a removal of protection. Two later decisions change how it reads. (1) 'The bot trades with the full available balance' (2026-10-16, readme row 186): no ladder fraction below 1,000 USD, and the automatic 10/25/50/100% ladder above that. (2) ONE-LIVE-RUNG-20261113 (line 2041): one Promo live rung with the full share and no second probation at FULL_LIVE. Rewrite the line to cite both. Every hard limit, half-size probation, immediate demotion and GO LIVE as the user's act stay. The p16-lane promo_stage.py, with two live tiers and a second probation, must follow this before merge.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| LE-LATE/LE9-SH2-5: SH-2 challengers, SH-3 THROTTLED/OFF lineages, SH-4 plan twins, SH-5 PAPER-stage lineages | KEEP | These are the learning accelerator and the recovery evidence (RecoveryWatch needs OFF/THROTTLED lineages scored). SH-4 stays inside ParamSpec, and the governor and caps bound the cost. |
| LE-LATE/LE9-THIN: Thinning to one observation per (lineage, cluster, hour); raw triggers kept | KEEP | Real protection: correlated triggers count once (n_eff honesty against false promotion). Keeping the raw triggers is required by the RECORD EVERYTHING amendment. |
| LE-LATE/LE9-NOORDER: No order, no reservation, zero non-GET requests | KEEP | Real protection: hypothetical work must never reach an exchange or the risk ledger (LIVE only with the user's word). |
| LE-LATE/LE9-T-CORE: Tests: thinning determinism, governor pause, same fill model in pairing | KEEP | Small behaviour tests of real rules. |
| LE-LATE/LE9-T-HYPO: Test: HYPOTHETICAL rows never reach a balance or a gate of LIVE | KEEP | Real protection: G8, books are never pooled. |
| LE-LATE/LE9-MUSTNOT: Must NOT: tape replay beyond champion and challengers; write paper.db | KEEP | Router CPU bound and book separation. |
| LE-LATE/LE10-FILES: learn_gate.py (evaluate_study, robustness, rollback_triggers, next_variants), adapt/ compo | KEEP | Core of the bot's safe self-change. The replay screen is already a call into the BT15 API, not a second backtester. |
| LE-LATE/LE10-STAGES: Stages, e-LOND, robustness checks, caps, cooldowns and rollbacks of 5.5-5.7 | KEEP | These are the limits on what the bot may change by itself and its out-of-sample check (baseline KEEP list). |
| LE-LATE/LE10-RV: Immutable MINOR rv_ versions with a parent; quarantine by vector hash | KEEP | Undo/restore needs an exact parent. Quarantine stops oscillation (5.7). Both are cheap. The vector hash is a content id, not a self-tamper check. |
| LE-LATE/LE10-T-STATS: Tests CC1, CC2, MT1, IND1 (false promotion, power, family-wise, clustered null) | KEEP | The statistical proof that the anytime-valid gate refuses noise and that clustering is counted by n_eff (real protection against overfitting). CC1's naive-test control is the causal control. |
| LE-LATE/LE10-T-RB: RB acceptance (5.7: P(rollback\|-0.15R) >= 0.95, false rollback <= 0.10) | KEEP | Proves rollbacks bite (real protection). |
| LE-LATE/LE10-T-RB24: RB2 exact restore; RB4 no oscillation | KEEP | Undo correctness (durable state) and the anti-oscillation limit. |
| LE-LATE/LE10-T-PREREG: Pre-registration hashed before the window opens; unpaired evidence refused | KEEP | No look-ahead/p-hacking and honest pairing (learning KEEP items). |
| LE-LATE/LE10-T-NOSKIP: Test: no stage skip (S0>S1>S2>S3>S4) under LIVE-FROM-FIRST-DAY | KEEP | Every bot-initiated L4 LOOSEN passes S1 SHADOW discovery before S3 touches the champion's book at half size; S2 PAPER runs in parallel with S3 probation and a failed S2 non-inferiority is an RB rollback trigger. |
| LE-LATE/LE10-MUSTNOT: Must NOT: AI supplies a statistic; skip S0 pre-registration; promote on hypothetical rows | KEEP | Real limits on self-change and on what an AI can do. |
| LE-LATE/LE11-FILES: memory/ (autopsy_ai, MemoryBook, PatternScanner, ReportBuilder); tables pattern, memory_re | KEEP | Phase 14 core deliverable (README: autopsies, patterns, reports). |
| LE-LATE/LE11-AUTOPSY: AI autopsy: outcome-blind pass 1 first, selection rule, lowest quota, SKIPPED_BUDGET never | KEEP | Prevents hindsight bias, never invents data, keeps the AI subordinate to code. It is quota-bounded. |
| LE-LATE/LE11-MEM: MemoryRecord (M§41, n_eff, intervals); lesson ladder with 180-day expiry | KEEP | Bounds what knowledge can claim; stale lessons expire. |
| LE-LATE/LE11-REP: Daily (00:15 UTC) and weekly reports with learning sections | KEEP | M§50/M§51 deliverable and the user's visibility into self-change. |
| LE-LATE/LE11-PACK: Brain pack sections typed, capped and fenced; lessons/cards never override a spec or limit | KEEP | Real protection at the AI input boundary (pack text is data; prompt-injection bounds). 'Fenced' here means fencing prompt text, not a self-tamper check. |
| LE-LATE/LE11-T: Tests: pass ordering, budget skip, ladder and pattern goldens, injection corpus, report go | KEEP | The injection corpus is a real protection; the rest are small behaviour goldens. |
| LE-LATE/LE11-MUSTNOT: Must NOT: a lesson or card sets a gate statistic or prior | KEEP | Real limit. |
| LE-LATE/LE12-SCHED: Weekly bounded re-tune per lineage (Sunday 01:00 UTC, >=100 trades or 30 days, or on THROT | KEEP | Bounded compute. This becomes the single scheduler for LE10's triggers too (see LE10-SRC). |
| LE-LATE/LE12-GRID: Candidates: +/-1 grid step on at most 4 parameters (<= 81) | KEEP | Real step cap on self-change. |
| LE-LATE/LE12-CPCV: CPCV: 365 d, N 10, k 2 (45 splits, 9 paths), purge, embargo | KEEP | Out-of-sample validation with no look-ahead (baseline KEEP). |
| LE-LATE/LE12-OBJ: Objective and selection: J = p10 path mean, plateau, param_stability >= 0.6, 2x cost stres | KEEP | Protection against overfitting, and honest costs. |
| LE-LATE/LE12-DSR-PBO: DSR >= 0.95 (N_eff clusters at rho 0.8); PBO <= 0.20 by CSCV S=12 | KEEP | Multiple-testing protection. |
| LE-LATE/LE12-LEDGER: Every evaluated candidate is a trial in the ledger, failures included | KEEP | Honest trial count for DSR (real protection). |
| LE-LATE/LE12-OUT: Output: ORDERED proposals into S0; a Lab result never activates anything | KEEP | Real limit on self-change. |
| LE-LATE/LE12-COMPUTE: 3 lab workers at nice 19, RLIMIT_AS 1 GiB; 15m/1h screening, 1m for finalists only | KEEP | Proportionate resource bound that protects the trading path on the home router. |
| LE-LATE/LE12-MUSTNOT: Must NOT: import trader; write any database; run in the core process | KEEP | OS isolation of the lab sandbox (baseline KEEP). |
| LE-LATE/LE13-FILES: PromotionDesk, e-BH among challengers, LIVE probation | KEEP | Phase 16 core: M§37 champion/challenger, e-BH multiplicity, half-size LIVE probation. |
| LE-LATE/LE13-59: '5.9 exactly': PAPER forward (>= 100 trades, 14 days) before LIVE probation | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): Refuted by a later user decision. FIRST-LIVE-EVIDENCE-20261113 (readme-answers origin/main line 2040, 'all A', later than the 2026-10-15 'Live from the first day' row and amendment 1746): 'real money from the first run removes only the reduced-allocation tier a |
| LE-LATE/LE13-AUTO: Automatic champion replacement after GO LIVE under promo.*; require_user_approval switch | KEEP | The user's answer Q4 (default yes, switch off). promo.* is human-only. |
| LE-LATE/LE13-REPROMO: Re-promotion only on rows after demotion; LR-44 and LR-47 | KEEP | Prevents loss-feedback and oscillation (real limit). |
| LE-LATE/LE13-T: Tests: M§37 golden, CC3 tail losses, SYS.POLICY_INCOMPLETE, approval switch, stage skip im | KEEP | These are the README Phase 16 exit items (INV-13, stage_skips_succeeded = 0, worse drawdown not promoted, POLICY_INCOMPLETE). CC3 guards tail risk. |
| LE-LATE/LE13-MUSTNOT: Must NOT: an AI authors or approves the policy | KEEP | promo.* is HUMAN-only (real limit). |
| LE-LATE/LE14a: Early Learning card on the early portal (status strip, freeze, change log with undo, weigh | KEEP | The freeze and undo are the user's real control over self-change. Small. |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- LE10 stage order after LIVE-FROM-FIRST-DAY (item LE10-T-NOSKIP): does a bot-initiated L4 parameter LOOSEN need S1 shadow discovery before it touches the champion's book at half size? Recommended default: yes, S1 stays a gate; S2 paper runs in parallel with S3 probation, and an S2 failure triggers rollback.
- External-component obligations allocated to phases 14-16 (plan amendments lines 1785-1816: DuckDB, QuantStats, APScheduler, VectorBT, skfolio, TA-Lib, Freqtrade, Hummingbot, Jesse, TradingAgents, HKUDS, AI Hedge Fund, NautilusTrader) are a large cost, outside lines 1272-1445. Under SPEEDUP-13 item 11 and COMPONENT-PHASE-EXIT, any removal needs the user's word per project. Recommended default: decide each at its phase start with one short measured comparison. Record NOT_SELECTED with the reason where our BT7/BT13/LE kernels already cover the capability; no blanket removal and no install without a measured gap.
- Engineering note, not a user choice: the unmerged origin/claude/p16-lane promo_stage.py/promo_criteria.py use the LR 8.3 rungs and five promo.gate.* gates (OBSERVE, SHADOW). The plan voids them (line 19, C20) and LIVE-FROM-FIRST-DAY overtakes them (line 1746). They must be aligned with LE13-59 before that lane merges. p13-lane paper_gate.py already follows the amended reading.
- Process note: at the start I ran one 'git fetch -q' against origin, a network call this read-only task excluded. It only updated remote-tracking refs, and no file was edited. All code truth above is read from origin/main at 331281a4fe and from the named origin/claude/* branches.

## Task order and LE0-LE8 hooks inside phases 4-11 (plan lines 842-1271)

This part covers the learning hooks that land inside phases 4-11: LE0 (config authority and vocabulary), LE1 (statistics kernel), LE2 (records and the adaptation manifest), LE3 (brain-weight governance), LE4 (measurement), LE5 (the one adaptation write path and m_learn), LE6 (decay watch), LH0, LE7 (routing) and LE8 (Phase 10-11 hooks), plus the section 9 task order. None of these items asks for in-process self-tamper fences, so the cuts are of three kinds. First, acceptance: no emulated arm64 run, mutants run once on x86, and the whole gate runs once in the host phase's final train. Second, paths that later changes overtook: C25's freeze copy in the brain snapshot, the B7 learn.* verbs and their ingest are no longer needed now that config rows and AdminApi are on main, and LE3's 'before B12' timing is overtaken by delivery and by user row 163. Third, parts already delivered on main: promo.* as H/NEVER, the human_rows_only mechanism, the m_learn multiplier slot and the MAJOR bucket rule in P4, P5's TRADE_COMPLETED effect, the AdaptView guard with its rv/adapt_set_id stamps in plan_eval, and regime v1 with the LE8 hysteresis. LE1 and LE2 (and the learn_vocab part of LE0) exist only on the open branch claude/le1-le2 (PR44, also in PR28) and are not merged. Every real protection stays: m_learn at most 1, audit written before effect, a FULL durable commit, restart fallbacks, freeze and undo, no look-ahead in counterfactuals, honest costs at 2x stress, MANUAL excluded, HUMAN-only learner rules and no AI write path.

Final verdicts: ALREADY_DONE 3, DECIDED 1, KEEP 12, OBSOLETE 1, SIMPLIFY 14

### Items that change the plan (approved)

**LE-EARLY/S9: Section 9 task order table** (plan 814-838 (and section 18 rows 1735-1736)) -> **SIMPLIFY**
- Why: Delivery on main and later decisions overtook several dependency cells. The ordering principle (measure first, then downward moves, then LOOSEN through Phases 12-14 under M§84) is still right.
- Change: LE0: mark P4 R1 and B0 as satisfied. Its registry, vocab, settings and keys edits are hot P5 files, so they go one writer per file through HANDOFF (PARALLEL WORK LAW 1). LE1 and LE2: reuse PR44 and requalify it on current main before a train (its merge-base is 449b605f03 of 2026-10-29). LE3: replace 'with brain B8, before B12 rollout' with 'after Phase 5, with LE5, before brain decisions steer PAPER orders (B17)', and drop B7 from its dependencies (see LE3-a and LE3-b). LH0: becomes an acceptance addendum of LE6 (see LH0). V-L 'after LH0': the final train and integrated review of the phase hosting LE6 cover it. LE4 start stays 'right after Phase 5 and B17', which also means after the E2E-PATH-FIRST native path is proven. Mark both section 18 rows settled: P5 emits TradeEffectKind.TRADE_COMPLETED, and B0's promo line has landed. The rest of the table and the line 838 sentence: keep.
- Protection that remains: Unchanged order: measurement (LE4) before any adjustment, downward lanes before upward ones, LOOSEN only after the Phase 12 backtester, Phase 13 shadow and Phase 14 gate, LIVE locked until GO LIVE.
- Evidence: origin/main src/trader/config/registry.py:262-274 (promo H/NEVER human_rows_only, B0). src/trader_domain/exec_machine.py:2697-2704 and 2963 (TRADE_COMPLETED). src/trader_domain/brain_records.py:207-229 and src/trader/agent/brain/* (B3/B4/B7/B8 on main without LE3). readme-answers row 163 (learning with freeze and change log starts right after Phase 5). PR44 origin/claude/le1-le2 is OPEN and not merged.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Keep the draft's one-writer-per-file serialisation of LE0's hot files and the reuse of PR44. Four corrections are needed. (a) The LE3 cell contradicts itself. 'With LE5' cannot also be 'before B17', because LE5 needs LE4 and LE4 needs B17 (plan 822-823). Make it: after Phase 5 closure and before B17, with LE3 carrying the FreezeState and the AdminApi learn.freeze/unfreeze/status verbs (see LE3-a). (b) Row 1735 is NOT settled. On origin/main TradeEffectKind.TRADE_COMPLETED is only an effect of the pure machine (exec_machine.py:2704 and 2963). It has no other reference in src and no outbox mapping. The draft's own open question says the same. Only row 1736 is settled (registry.py promo row, human_rows_only). (c) LE0, LE1 and LE2 'any slot' is overtaken by CLOSE-IN-ORDER-5-THEN-6-20261119 and P5-REMAINING-BEFORE-ANY-PHASE-20261126: no LE code merges while Phase 5 is the active task. They land after Phase 5 closure, as the first pieces of the learning early slice. (d) Do not fold away V-L after LH0. Keep it as the read-only verifier, and let it be the one integrated review of the learning early-slice train. It reads the gate receipt once: no second gate, no arm64 or container leg, no mutant replay. The approved P17 form kept V17-V20 and only cut them to one gate run.

**LE-EARLY/LE-ACCEPT: Acceptance and gate pattern of every LE0-LE8 task** (plan 892, 933, 937, 1014, 1050, 1105, 1163, 1211, 1224, 1242 (rules at 762-766 and 806-808)) -> **SIMPLIFY**
- Why: Apply the approved standing changes of AMENDMENT SIMPLIFY-P17-P20-20261126 and the P7 revision. A whole gate per task, emulated arm64 legs and mutant replays cost much and protect nothing extra.
- Change: Per task: the mandatory pre-gate, then the import-graph focused legs (full leg B, plus the leg-A subset where encoding or file I/O is touched), with a source receipt. The whole x86 gate and ONE router A/B run happen only in the final train of the host phase. Cut 'arm64 GREEN' as an emulated leg (LE1, LE2, LE4, LE5); instead the determinism goldens and hash-seed files (LE1, LE2) and the store/replay tests (LE4, LE5) run natively on the host phase's dedicated test container, through the closed --target selector, inside that final train. Each mutant runs once on x86 and its restore is checked by lock-free clean-tree identity. A mutant is rerun only when its subject, killing test, affected set or refusal path changed. Keep the 3 s property-file budget and 'linux_gate missing or exit 3 = STOP'.
- Protection that remains: Cross-platform determinism is still proven on real router hardware. Every mutant is still killed once. The whole gate plus the native run still guard every merge, and a RED is still never relabelled.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 (.cache/p17-design/PLAN.md:2126-2131: no emulated arm64 or container legs, focused legs per task, one whole gate plus one router A/B run per final train, each mutant once). APPROVED P7 PLAN REVISION (.cache/brain-design/PLAN.md:1883-1889, P7-S4/S5). AGENTS FINAL TRAIN and ROUTER-PHASE-DEDICATED-TARGETS-20261124.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The standing changes match AMENDMENT SIMPLIFY-P17-P20-20261126 and the P7 revision, but 'the final train of the host phase' is undefined for LE0-LE7. They have no README phase: LE3-LE6 are the early slice of Phase 14 that rows 139/163 moved ahead, and LE0-LE2 are groundwork. ONE-FINAL-TRAIN-20261109 covers only Phase 5/6 PRs. As drafted, LE0-LE6 could merge with no whole gate at all. Add: LE0-LE6 plus LH0 get one named learning early-slice final train after Phase 5 closure, with ONE whole x86 gate, ONE router A/B run on a native target named in HANDOFF (ROUTER-PHASE-DEDICATED-TARGETS-20261124 maps only phases 5, 6 and 7), and ONE integrated review, which is V-L. LE7 rides the train that delivers B13, and LE8 rides the Phase 10-11 train. The rest stays as drafted: no emulated arm64, each mutant once on x86, the 3 s property budget, and STOP on exit 3.

**LE-EARLY/LE0-b: HUMAN_ONLY_PREFIXES constant (learn., lab., bench., risk.limits., promo.)** (plan 854, 880 (C3 at 138-144)) -> **SIMPLIFY**
- Why: Since the 2026-10-16 merge, main implements this rule through the per-namespace human_rows_only flag. A second constant would duplicate that mechanism.
- Change: No new HUMAN_ONLY_PREFIXES constant. Set human_rows_only=True on the existing learn., lab. and bench. namespace rows, which are plain _h_never rows today. risk.limits., promo. and risk.guard. already carry the flag. Add the three prefixes to the test list HUMAN_ROWS_ONLY_NAMESPACES. No learn.*, lab.* or bench.* key is registered yet, so nothing breaks.
- Protection that remains: A SYSTEM or AI row under learn.*, lab.*, bench.*, risk.limits.* or promo.* is still CLASS_VIOLATION. The learner can never tune its own evidence rules, its freeze switch or the promotion policy.
- Evidence: origin/main registry.py:149-161 (flag), 237-243, 262-274, 283 and 288 (learn./lab./bench. without the flag). settings.py:124-135 (refusal). tests/unit/config/support.py:55.

**LE-EARLY/LE0-c: KeyClass.S and the single adapt.active_set pointer key** (plan 849-852, 872, 875-882) -> **SIMPLIFY**
- Why: The class S branch is small and real: it gives the learner a narrow, evidence-carrying write path while refusing AI. The separate 'any other adapt.* key is rejected' rule needs no code, because the registry already refuses every unregistered key.
- Change: Keep KeyClass.S, its _check_definition rule (genesis value required, never AI-reachable), the adapt. NamespaceRule, the one ADAPT_ACTIVE_SET_KEY, and the _check_row branch (AI gives CLASS_VIOLATION, an empty rationale gives EVIDENCE_REQUIRED, SYSTEM without a prp_/evs_/chg_ evidence ref gives EVIDENCE_REQUIRED, HUMAN with a rationale is accepted). Cut the dedicated 'second adapt.* key' rule code and keep it as one test of the generic unknown-key refusal. check_ai_write stays unchanged.
- Protection that remains: No AI path to the learned-state pointer. Every SYSTEM change carries its evidence reference, checked when rows are loaded from disk. Unknown keys are refused.
- Evidence: origin/main src/trader/config/vocab.py:26-31 (only H/A/C today). registry.py:13-15 ('A key is known only if it is registered'). Neither branch PR44 nor PR28 touches src/trader/config.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Keep KeyClass.S, its _check_definition rule and the _check_row branch, as drafted (vocab.py today has only H, A and C). But the plan's mutant 'a second adapt.* key accepted' (line 890) is a RELEASE that registers a second key. A generic unknown-key refusal test, which loads a row for an unregistered adapt.x, cannot kill it. The mutant would survive, and the one-pointer limit on what the learner may write (a KEEP-list self-change limit) would go unchecked. Keep one cheap registry-definition test, or a registry build rule like the existing 'AI key with a seed' defect rule: exactly one registered key under adapt. It is static, not a runtime fence, and needs no dedicated loader code.

**LE-EARLY/LE0-f: LE0 tests, mutations and acceptance** (plan 884-892) -> **SIMPLIFY**
- Why: Two of the five mutants re-prove protections that P4 D-23 and B0 already delivered and killed on main.
- Change: Keep the listed refusal and acceptance tests and the golden vocab pins. Mutants: record LM01 (a SYSTEM row to risk.limits accepted) and 'promo back to class A' as evidence rows citing the delivered tests, without rerunning them. Keep, once on x86: LM22 (AI or SYSTEM toggles the freeze), 'class S accepts AI', 'a second adapt.* key accepted', plus one new mutant 'learn./lab./bench. lose human_rows_only'. Acceptance follows LE-ACCEPT.
- Protection that remains: Every refusal is still tested. The risk.limits and promo HUMAN-only rules keep their existing killing tests.
- Evidence: origin/main tests/unit/config/test_risk_keys.py, test_loader_fail_closed.py:611, support.py:55 (HUMAN_ROWS_ONLY_NAMESPACES = promo., risk.limits., risk.guard.).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): 'promo back to class A' can be an evidence row: the promo registry row and its killing tests (test_registry.py:50/149/469) are untouched by LE0. LM01 cannot. LE0 inserts the class S branch into the same settings._check_row if/elif chain whose human_rows_only branch is LM01's refusal path. The approved rule reruns a mutant when its refusal path changes (lesson 46: an overlapping new guard can make a mutant equivalent). So LM01 runs once on x86. The rest is as drafted (LM22, class S accepts AI, the second-key mutant, and the new flag mutant, each once).

**LE-EARLY/LE1: L0 online statistics kernel (learn_stats, learn_seq, worlds)** (plan 899-939) -> **SIMPLIFY**
- Why: The kernel's statistical validity (EB e-process, CUSUM/Siegmund, e-LOND, n_eff) is the real guard against false self-adoption, so its goldens and null controls stay. Only the acceptance is heavy. The code is on a branch, not merged.
- Change: Keep the public names, the Decimal-only behaviour, every golden, the gate-scale Monte Carlo (400 reps), the null false-cross rate, the naive negative control, the clustered n_eff check, the properties, and the two-subprocess PYTHONHASHSEED determinism. Cut: the 'arm64 leg reproduces the golden hashes' emulated leg. The golden and determinism files instead run natively in the host phase final train (LE-ACCEPT). The thorough 4,000-rep runs happen once, at the final train or in LH1, not per change. Mutants run once on x86. Merge the code from PR44 after requalifying it on current main.
- Protection that remains: False-adoption control (LOOSEN) and detector delays are still proven. Results stay bit-identical across x86 and the router.
- Evidence: On branch origin/claude/le1-le2 (PR44), not merged: src/trader_domain/learn_stats.py (489), learn_seq.py (427), tests/unit/learn/test_stats.py, test_seq.py, test_learn_properties_stats.py, support/worlds.py and test_learn_static.py (no float/math/random/time in learn_*). Also in PR28. Absent from origin/main.

**LE-EARLY/LE2: L0 learning records (TrainingExample, C1 autopsy), AdaptationSet manifest, ChangeRecord, apply_change, AdaptView** (plan 941-1016 (clarification 1761-1777)) -> **SIMPLIFY**
- Why: The closed manifest makes 'never a hard limit' structural, enforces m at most 1, refuses per-symbol LOOSEN and treats a missing register entry as LOOSEN. These are real limits on what the bot may change. Only the acceptance is heavy. The code is on a branch, not merged.
- Change: Keep every record, refusal and property, the exact shortfall identity (with the 2026-10-27 exact-ratio clarification), the golden manifest field list and hash, and the field-name pin that forbids balance and bench names. Cut: 'arm64 GREEN' as an emulated leg (native run in the final train instead, LE-ACCEPT). Mutants LM02, LM03 and the others run once on x86. Merge from PR44 after requalifying it on current main.
- Protection that remains: m_learn at most 1 in every reachable set, no LOOSEN without a gate verdict ref, no per-symbol LOOSEN, unknown direction = LOOSEN, no benchmark field, no free text that any decision reads.
- Evidence: On branch origin/claude/le1-le2 (PR44), not merged: src/trader_domain/learn_records.py (742), learn_adapt.py (907), learn_view.py (50), tests/unit/learn/test_adapt.py (1508), test_records.py (905), test_learn_properties_authority.py. The claude/p14-learn-* branches build on top of it. Absent from origin/main.

**LE-EARLY/LE3-a: LE3 timing: 'with brain B8, before B12 rollout'** (plan 821, 1020) -> **SIMPLIFY**
- Why: B3, B4, B7 and B8 and the read-only early brain are already on main without LE3, and LE3 needs LE1 and LE2, which are not merged. The user's recorded decision is that learning, with freeze and change log, starts right after Phase 5 on paper. Until B17, the early brain's weights steer no order.
- Change: LE3 lands after Phase 5 together with LE5 (one freeze state, one AdminApi), before B17 lets brain decisions steer PAPER orders. Until then the existing WEIGHT_SNAPSHOT journal records already log every daily snapshot with its hash.
- Protection that remains: No weight moves an order without freeze, change log and undo, because LE3 lands before B17. Daily snapshots stay journaled.
- Evidence: readme-answers row 163 ('learning starts right after Phase 5 on paper ... freeze and change log'). origin/main src/trader_domain/brain_records.py:207-229 (WEIGHT_SNAPSHOT, CALIBRATION_SNAPSHOT; no WEIGHT_CHANGE or LEARN_FREEZE) and src/trader/agent/brain/*. Brain plan B17 (.cache/brain-design/PLAN.md:1303).
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): A re-timing is needed, because B3, B4, B7 and B8 landed on main without LE3 (brain_records.py RecordKind has WEIGHT_SNAPSHOT but no WEIGHT_CHANGE). But that is delivery order, not a later user decision: row 163 is the plan's own Q1 answer of the same date (2026-10-15), so OBSOLETE does not apply. The drafted new slot is also impossible: 'with LE5, before B17' fails because LE5 needs LE4, which needs B17 (plan 822-823). Correct form: LE3 lands after Phase 5 closure and BEFORE B17. It brings the FreezeState over the learn.freeze.mode HUMAN row and the AdminApi learn.freeze/unfreeze/status verbs itself (LE5 then reuses them). It depends on B3/B4/B8 (on main), LE1 and LE2 (PR44 requalified) and P5 E17 AdminApi. Alternatively B17's weight-dependent steering waits for LE3. Either way no weight steers a PAPER order without freeze, change log and undo.

**LE-EARLY/LE3-b: Freeze value in the brain settings snapshot, a B7 learn.freeze/unfreeze/status verb table, brain record kinds LEARN_FREEZE and ADAPT_ACTIVATE, and P5 ingest into HUMAN config rows** (plan 1024 (LEARN_FREEZE, ADAPT_ACTIVATE), 1026, 1037 (C25 at 267-269)) -> **SIMPLIFY**
- Why: C25 chose this two-step path only because there was no config table before Phase 5. Config rows, the class H actor checks and the core AdminApi are now on main, so a second freeze copy and an ingest path would duplicate one state with two writers.
- Change: learn.freeze.mode is a HUMAN-only config row from the start, written only by the AdminApi learn.freeze and learn.unfreeze verbs of section 13 (LE5), with audit first. Peers follow the section 13 table, including the deploy account for freeze (Q10). The brain reads the mode through its BrainSettings snapshot, which the composition root validates through trader.config. Drop the B7 learn.* verbs, the LEARN_FREEZE and ADAPT_ACTIVATE brain kinds and their P5 ingest. Keep the WEIGHT_CHANGE and CALIBRATION_CHANGE kinds.
- Protection that remains: Only the user (and the deploy account, for freezing) can change the freeze, with the audit row written before the effect. An unreadable freeze still counts as FULL, and the AI uid is refused.
- Evidence: origin/main src/trader/admin/api/api.py:5-15 (peer set, trader uid 1000 refused, audit row first for authority verbs). src/trader/config/settings.py:90-135. Brain plan B7 (.cache/brain-design/PLAN.md:950-1006, BrainSettings validated through trader.config; brain.* verbs on core.sock).
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): Dropping C25's duplicate path is right. Its only premise (plan 267: 'there is no config table yet') is overtaken by P5 E17 AdminApi on main (src/trader/admin/api/api.py: audit row first, uid 1000 refused). The B7 learn.* verbs, the LEARN_FREEZE/ADAPT_ACTIVATE brain kinds and the P5 ingest go. But the goal remains (the brain's weight apply honours the user's freeze), so the verdict is SIMPLIFY, not OBSOLETE. The draft's replacement, 'brain reads the mode through its BrainSettings snapshot', weakens the freeze: origin/main src/trader/agent/brain/settings.py is a 'B7 immutable Core settings snapshot' composed at start, so a freeze would reach the 00:30 apply and the skill halving only after a restart. Fix: the WeightBook reads the current FreezeState (the learn.freeze.mode row) at each apply. Unreadable counts as FULL. Keep the deploy-account freeze (Q10) and WEIGHT_CHANGE/CALIBRATION_CHANGE.

**LE-EARLY/LE3-d: LE3 tests, mutations and acceptance** (plan 1041-1050) -> **SIMPLIFY**
- Why: Part of the peer matrix and the M57 mutant re-prove things that are already delivered, and one mutant targets a verb that LE3-b removes.
- Change: Keep: freeze-blocks-apply with equal score counts, the crash between record and apply, the pooling golden, the skill-CUSUM goldens, and the B8 integration replay as a focused test. Peer matrix: test once on the AdminApi learn.* rows (LE5), reusing AdminApi's existing uid-1000 refusal. M57 becomes an evidence row (killed in B3). 'A brain.* verb toggles the freeze' becomes the single LM22 mutant shared with LE0. Keep LM10, the child below the floor, and the alarm raising a weight. Acceptance follows LE-ACCEPT.
- Protection that remains: The same behaviours are proven. The AI uid and non-HUMAN writers stay refused.
- Evidence: origin/main brain_weights.py docstring lines 1-6 (M57: BrainSkill has no PnL field). src/trader/admin/api/api.py:5-6 and 135-142 (peer_may).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): M57 (LM32, 'PnL feeds weights') cannot become an evidence row. LE3 edits origin/main src/trader_domain/brain_weights.py (cell children, skill-CUSUM down rule), and its docstring pins M57 to that file. The subject changes, so M57 runs once on x86 under the approved rerun rule. The rest is as drafted: the peer matrix once on the AdminApi learn.* rows, the brain.* freeze mutant merged into LM22 plus AdminApi's uid-1000 refusal, and LM10, the floor and the alarm mutant once.

**LE-EARLY/LE4: Measurement core v0 (TrainingRecorder, CfLedger, C1 autopsy runner, CellStats, RealismAudit, views, learn tables, scope grant, AR-P-14-LEARN contract)** (plan 1054-1107) -> **SIMPLIFY**
- Why: Its behaviour is all KEEP-list: counterfactuals fixed at record time (no look-ahead), honest costs at 2x stress, HYPOTHETICAL never in a gate or PnL, MANUAL excluded, LIVE only from reconciled state, no cross-book pooling, idempotent restart. Only the trade-closed hook, the PAPER source wording and the acceptance change.
- Change: Trade-closed: P5's trade machine already emits TradeEffectKind.TRADE_COMPLETED, so LE4 subscribes to the P5 outbox or effect carrying it. LE4 adds the append-only outbox kind only if no outbox row carries it (checked by content, settling section 18 row 1735). Change 'PAPER from paper.db' to 'PAPER from the durable trade records the native P5 PAPER path commits'. At restart, CellStats resumes from its persisted learn_obs and autopsy rows, never from a whole-history replay. Acceptance follows LE-ACCEPT: the store and replay tests run natively in the final train instead of an emulated arm64 leg, and mutants run once on x86. Everything else is unchanged, including the SCOPE-EMPTY grant and the AR-P-14-LEARN import contract.
- Protection that remains: A trade counts only after its durable commit. No look-ahead, honest costs, no CF row in a gate view, MANUAL and DQ rows excluded, books never pooled, no trading behaviour change, no paper balance shown.
- Evidence: origin/main src/trader_domain/exec_machine.py:2697-2704 and 2963 (TRADE_COMPLETED on CLOSED). tests/unit/execution/test_trade_table.py:156. src/trader/store/migrations/0001_core.sql and 0002_paper.sql (no learn tables). src/trader/learn/__init__.py is a skeleton only (f1abe98bfd).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The same simplification, with one fix to protect durability (KEEP list). The trade-closed source must be the committed event_outbox row (0001_core.sql:51, 0002_paper.sql:51) or the committed trade row, never 'the effect carrying it'. The in-memory TradeEffectKind.TRADE_COMPLETED (exec_machine.py:2963) exists before the durable commit, so subscribing to it could count a trade that never committed. The rest stays: no look-ahead, 2x costs, MANUAL and DQ excluded, no pooled books, SCOPE-EMPTY, AR-P-14-LEARN, and restart from persisted rows.

**LE-EARLY/LE5-a: P4 amendment: learn_multiplier = min(intent-time, active) m_learn, RULE_OFF, adapt_set_id on the verdict, Kelly bucket keyed by lineage for MINOR and an own bucket for MAJOR** (plan 1116-1120 (C16 at 225-232)) -> **SIMPLIFY**
- Why: P4 on main already has the downward-only multiplier slot (HA-04) and already starts a new bucket at min(initial, per-trade cap, pooled cap), which is C16's MAJOR rule.
- Change: m_learn enters as one more member of the existing multipliers argument of effective_risk_fraction, with no new clip-chain code. MANUAL origin stays at 1. The remaining P4 work is: RISK.RULE_OFF when m is 0, adapt_set_id on the verdict, and the MINOR-to-lineage bucket-key mapping. MAJOR needs nothing new, because kelly_start's pooled-cap bootstrap already applies.
- Protection that remains: m_learn is in [0,1] and only lowers size. The min of intent-time and active value is kept. P4's own brakes and P1 are untouched, and the metamorphic test (LE5-c) stays.
- Evidence: origin/main src/trader_domain/risk_sizing.py:44-47 ('later downward-only factors of D-08 (hand-off HA-04) are further members of the multipliers argument') and :363-373 (kelly_start BOOTSTRAP at min(initial, per-trade cap, pooled cap)).

**LE-EARLY/LE5-b: Ingest of the brain ADAPT_ACTIVATE and LEARN_FREEZE kinds** (plan 1124) -> **OBSOLETE**
- Why: Those brain kinds are dropped in LE3-b. The freeze and activation are core config rows written directly by AdminApi and by AdaptActivator.
- Change: Delete this file item.
- Protection that remains: There is one freeze state and one activation path (AdaptActivator), both audit-first.
- Evidence: See LE3-b. origin/main src/trader/admin/api/api.py.

**LE-EARLY/LE6: Decay watch, rule states, regime preference, exec and symbol throttles, recovery, shadow v0** (plan 1171-1213) -> **SIMPLIFY**
- Why: The TIGHTEN lane turns losing rules down quickly, which protects money, and its world tests (C2, C3, C4, DD1) prove it does not flip-flop or loosen falsely. Only the acceptance and the duplicate mutants are heavy.
- Change: Keep the behaviour, tests and properties. Mutants run once on x86. LM17 and LM20 are LE1-kernel mutants: LE6 reruns them only if learn_decay reimplements sigma or winsorisation instead of calling the LE1 kernel. At restart, DecayWatch and RecoveryWatch resume from persisted adapt_event and learn_obs state, never from a whole-history replay. Acceptance follows LE-ACCEPT, keeping the integration replay with the expected THROTTLE and OFF counts.
- Protection that remains: No loss ever raises an m. TIGHTEN is not delayed under HOLD. Up-moves only with no loss event and mode OFF. RETIRED never returns without a new version. Results are never pooled across cost-model versions.
- Evidence: Not on origin/main (no learn_decay.py, no src/trader/learn/adapt/). Brain plan-family shadow labels come from B3 on main (src/trader_domain/brain_targets.py and related files).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): LM17 (sigma from the last 20) and LM20 (winsor or clip removed) are not replays of LE1's kills. learn_decay's own calls into the kernel (its window choice and whether it calls winsor and the clip) are a NEW subject, so each runs once on LE6 even when learn_decay reuses the LE1 kernel. The rest is as drafted: behaviour, the C2/C3/C4/DD1 world tests, the properties, the integration replay counts, and restart from persisted adapt_event/learn_obs.

**LE-EARLY/LH0: Early hardening of the TIGHTEN lane** (plan 1215-1224) -> **SIMPLIFY**
- Why: 'The mutations of LE3 to LE6' replays mutants already killed in their own tasks without any changed input (lesson 46, approved P17-P20 rule). The failure-isolation cases are real protections and belong in ordinary tests, not a separate hardening task.
- Change: Fold the three LH4 cases into LE5 and LE6 integration tests. If the learn task is killed, trading continues on the last set, the P4 brakes work and SAFE-HOLD is journaled. If the audit is unwritable, nothing applies. If the clock is unusable, the result is SAFE-HOLD. Keep one thorough-scale run of LH1 items 1, 3, 5 and 6, restricted to TIGHTEN and freeze, once in the final train of the phase hosting LE6. Drop the mutant replay and the separate 'all killed; GATE GREEN' gate (LE-ACCEPT).
- Protection that remains: A learner failure never stops trading or the P4 brakes. Audit-first and SAFE-HOLD behaviour stay tested. The TIGHTEN lane still gets one thorough statistical run before it runs for months.
- Evidence: Section 11 LH1/LH4 (plan 1448-1482). AMENDMENT SIMPLIFY-P17-P20-20261126 CROSS/GATE-MUTATION (each mutant once, rerun only when its subject or test changed).

**LE-EARLY/S9-ORDER: Start of the learning early slice (LE0-LE6, LH0) versus the strict phase order** (plan 818-828 (C18 at 233-236; readme-answers line 163)) -> **DECIDED**
- USER 2026-11-26: No LE code before Phase 5 closes. After that, LE0-LE6 plus LH0 run as one lane alongside Phase 6 with their own train; that lane never blocks or reopens Phase 6+ acceptance, and LE4 still waits for B17.
- Why: Row 163 (2026-10-15) says learning starts right after Phase 5 on paper. The later CLOSE-IN-ORDER-5-THEN-6-20261119 says close 5, then 6, then 7, and allows parallel work only for Phase 6 pieces (PHASE6-PARALLEL-INDEPENDENT-20261119). The early Phase 14 slice is neither. Recommended default: no LE code before Phase 5 closes. After closure, LE0-LE6 plus LH0 run as one lane alongside Phase 6, as row 163 asks, with their own train. That lane never blocks or reopens Phase 6+ acceptance, and LE4 still waits for B17.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| LE-EARLY/LE0-a: promo.* becomes class H, AI NEVER, no tools, HUMAN rows only | ALREADY_DONE | origin/main src/trader/config/registry.py:262-274 (promo., KeyClass.H, AiReach.NEVER, human_rows_only=True). tests/unit/config/test_loader_fail_closed.py:611 and tests/unit/config/test_registry.py:50,149. |
| LE-EARLY/LE0-d: learn_vocab.py closed enums (LearnLayer, Direction, FreezeMode, ChangeKind, ReasonCode wit | KEEP | These closed vocabularies are what make the freeze modes, change records and the fixed portal wording deterministic. The file exists on a branch but is not merged. |
| LE-EARLY/LE0-e: LE0 documentation lines (GLOSSARY 2.14, ARCHITECTURE AR-P-14/AR-P-16/AR-S-22, LEARNING_RES | KEEP | The docs on main still contradict user row 161/139 (no write path to live parameters). One line per doc is cheap, and the specification must match the product. |
| LE-EARLY/LE3-c: Brain weight and calibration governance (cell children, skill-CUSUM down rule, snapshot as | KEEP | These are the user's limits on what the bot may change by itself (freeze, change log, undo, downward-only halving under Q9), and record-before-effect is durability. |
| LE-EARLY/LE5-c: Adaptation core: AdaptBook, AdaptActivator (only SYSTEM writer of class S rows), FreezeSta | KEEP | This is the KEEP list in full: audit row first in one BEGIN IMMEDIATE synchronous=FULL transaction, crash window, verification of the stored manifest hash on load, fallback to baseline and then genesis, an unknown rv_ makes its cells OFF, freeze/undo/restore to the exact hash, the metamorphic money  |
| LE-EARLY/LE5-d: TradeIntent.adapt_set_id (recorded, not hashed) and P5 nullable trade_intent.adapt_set_id  | KEEP | Recording which learned set sized each intent is needed for attribution and undo. Keeping it out of trade_intent_id keeps intent identity stable (LM25). |
| LE-EARLY/LE7: Brain routing order and debate count from measured skill | KEEP | These are AI-health and self-change limits: only eligible and enabled brains are ranked, the local model never decides, Copilot Free is never FINAL, two accounts of one provider count as one voter, and the debate count may only go down. |
| LE-EARLY/LE8-a: Regime v1: at most 8 groups, hysteresis (enter 0.70 for 3 closed bars, exit 0.40, dwell 4  | ALREADY_DONE | origin/main src/trader_domain/regime_v1.py:1 and 29-58 (LE8 hysteresis, flip budget, REGIME_UNSTABLE), commit 06583bd668 (later touched by 1cfb3a9ea0). tests/unit/scanner/test_regime_v1.py and the regime_fx*_expected.json fixtures. |
| LE-EARLY/LE8-b: Trigger engine reads AdaptView: an OFF cell gives 0 intents; FIRE/SKIP stamped with rv_ an | ALREADY_DONE | origin/main src/trader_domain/plan_eval.py:44-59 (G5 AdaptView, T-SEQ-09 stamps), :271, :359-362 and :977-982. Commit 06583bd668. |
| LE-EARLY/LE8-c: ParamSpec for every tunable parameter of code rule specs and brain plan kinds (human-appro | KEEP | Bounded, declared parameters are the structural limit on what the bot may tune. P10 code on main still holds plain frozen values that wait for this binding. |
| LE-EARLY/LE8-d: Plan lifecycle records (CREATED, TRIGGERED, EXPIRED, INVALIDATED) and CF marks for untrigg | KEEP | Missed opportunities are measured with counterfactuals fixed at record time (no look-ahead), and there is no dispatch after valid_until. |
| LE-EARLY/LE8-e: PUMP cell: catch-rate records ingested as observations of the pump-hunter lineage | KEEP | The catch-rate producer exists at L0 on main, and the learning ingest is the remaining small hook. |
| LE-EARLY/LE8-f: Code lineages start at genesis PROBATION and join DecayWatch | KEEP | User Q5 (approved default): every new rule starts at half size in probation, and decaying code rules are turned down automatically. |
| LE-EARLY/S9-LE14a: LE14a row: early Learning card in the portal, 'after LE6, if the early portal (Linux L12)  | KEEP | Added by the skeptic (missed by the draft). |
| LE-EARLY/LE0-keys: LE0 keys of section 7 (adapt.active_set class S, learn.freeze.mode, inv.learn.min_events_f | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- Engineering, no user decision needed: does an existing P5 outbox row carry TradeEffectKind.TRADE_COMPLETED (exec_machine.py:2704), or must LE4 add the append-only outbox kind? The LE4 engineer settles it by content.
- Engineering, no user decision needed: can B4's existing WEIGHT_SNAPSHOT record carry reason_code and the parent snapshot hash, so it serves as LE3's WEIGHT_CHANGE record? Default: keep a separate WEIGHT_CHANGE kind written before effect.
- Engineering, no user decision needed: PR44 (claude/le1-le2) was cut from 449b605f03 on 2026-10-29. Before LE0-d, LE1 and LE2 reuse it, it must be requalified against current main (pre-gate plus focused legs). The claude/p14-learn-* branches build on it.

## Sections 3-7: what the bot may change, architecture, statistics and guardrails, learning speed, keys (plan lines 273-759)

This part covers PLAN sections 3-7 (lines 273-759). I also reviewed 5.9 and 5.10 because they fall inside that line range. Almost nothing here is an in-process self-tamper fence. These sections are the learning guardrails that the baseline puts on the KEEP list: closed layers, the never-list, reduce fast and restore slow, anytime-valid gates, no look-ahead, honest 2x costs, probation and rollback, and the freeze. Most verdicts are therefore KEEP. The simplifications remove duplicated guardrails: three retirement rules become one strike counter; RB3 and the after-probation half of RB2 duplicate the 5.4 CUSUM monitor; the hash quarantine repeats the post-rollback wait; the 20%-of-lineages weekly cap repeats the 30% probation-share cap and rounds to zero lineages below 5. They also replace heavy or harmful statistics: fixed n0 180 instead of DerSimonian-Laird (the branch code returns n0 1000 whenever tau^2=0, which mutes cell-level down-moves), routing ordered by the B3 ranking instead of a second e-process, a static ESTIMATE label instead of attribution, no change-point exception. Three pieces of text are obsolete: the 9-member enum (now 12), the wording of N8, and the CONTROLLED LIVE 0.10 sentence (ONE-LIVE-RUNG-20261113). On origin/main only three things exist so far: the B3 brain weights, the B3 calibration and the class-H, human-only promo.* rows. The kernel and records are on origin/claude/le1-le2 (PR44) and the stage gates on the p14-learn-* branches, none of them merged.

Final verdicts: ALREADY_DONE 1, KEEP 43, OBSOLETE 5, REMOVE 1, SIMPLIFY 8

### Items that change the plan (approved)

**LE-DESIGN/3.1-ENUM: Closed enum LearnLayer (9 members); AI only proposes; m_learn = L5-L8 product; Kelly ladder stays P4's** (plan 275-277, 291-292) -> **OBSOLETE**
- Why: On 2026-10-16 the user added three self-adjustable layers (readme rows 'Self-adjusting limits under his ceilings...', 'Higher ceilings and full freedom inside them', 'Full freedom...'). The plan's own amendment at lines 1747-1748 adds L10 WORKING_LIMITS, L11 CHARTER_ADDITIONS and L12 STRATEGY_AUTHORING, so '9 members' is stale.
- Change: Change the heading to 'closed enum LearnLayer (12 members)' and add L10-L12 rows that point to lines 1747-1748. L10 moves only inside his ceilings: TIGHTEN at once; LOOSEN one step per 7 days after n_eff >= 30; reset after an automatic resume. L11 only appends charter rules; the core charter rules can never be removed. L12 plugins run in the lab sandbox and pass the same gates. Keep word for word: every change is computed by deterministic code; an AI only proposes and never supplies a metric, label or gate input (LR-04); m_learn is the L5-L8 product, <= 1; the Kelly ladder stays P4's.
- Protection that remains: Closed enum; AI cannot feed its own gate; his ceilings are never learned (N1); m_learn never above 1.
- Evidence: origin/claude/le1-le2 src/trader_domain/learn_vocab.py: LearnLayer has 12 members (PR44, not merged). readme-answers rows 189, 190, 193. PLAN 1747-1748.

**LE-DESIGN/3.2-N8: N8 code and its parts change only through a human-approved software release** (plan 307) -> **OBSOLETE**
- Why: The plan's own LEARNING AMENDMENT (2026-10-16, SI) at line 1752 replaced this with 'code changes only through the self-improvement pipeline; automatically outside the safe box' (readme rows 'What isolated means', 'SAFE BOX'). L11 and L12 also let brains add charter rules and sandboxed strategy code.
- Change: Replace N8 with the following. No learning layer changes prompts, grammar, primitives, detectors, the regime classifier, label or score definitions, the cost-model formula, knowledge cards or the terms register. They change only as code, through the SI pipeline: automatic outside the safe box, his tap for the safe box. L11 may only append charter rules, and the core charter safety rules change only with his approval. L12 plugins run only in the lab sandbox.
- Protection that remains: Learning layers still cannot touch code; the safe box and the core charter rules stay his.
- Evidence: PLAN 1747, 1750-1757; readme-answers rows 192-195.

**LE-DESIGN/4.3-TRIAL-CHAIN: trial_ledger [A, hash-chained] (LE12)** (plan 381) -> **SIMPLIFY**
- Why: The trial ledger is a real guard against hidden failed trials, so it stays append-only. A full-history chain replay would repeat what the audit chain and the [A] append-only rule already give. The baseline asks for checkpoints instead of whole-history replays.
- Change: Keep the append-only [A] table, written by the core single writer with its audit row in the same transaction. Verify the chain incrementally, from the last verified anchor or checkpoint (the P18 FN21-b form). A full verify runs only on his request or after a restore. No nightly or per-read full replay.
- Protection that remains: Every trial is counted and the ledger stays tamper-evident; the multiple-testing budget is intact.
- Evidence: p17-design AMENDMENT SIMPLIFY-P17-P20-20261126 row P18/FN21-b. Not on main.

**LE-DESIGN/5.2-SHRINK: Shrinkage with n0 by DerSimonian-Laird, clamped to [50,1000], default 180** (plan 420-424 (keys 729, consistency rule 755)) -> **SIMPLIFY**
- Why: DerSimonian-Laird estimates tau^2 from a few noisy cells. In the branch code, n0 becomes the maximum (1000) whenever tau^2 = 0, which is the usual case when the spread between cells is below sampling noise. A cell is then pulled almost fully to its parent. Example (s 1.3R, parent +0.10R): a cell at -0.30R with n_eff 100 gets LCB90 of about +0.01, so m_regime stays 1. With a fixed n0 of 180 its UCB90 is about +0.06 and its LCB90 about -0.14, so m_regime is 0.5. DL therefore adds code and keys and can mute cell-level TIGHTEN. B3 on main already uses a fixed n0 (300) for brains.
- Change: Use one fixed n0 = learn.shrink.n0_default 180 for estimates, ranking and m_regime. Drop the DL estimate, learn.shrink.n0_min, learn.shrink.n0_max and their consistency rule. DL may stay as a display-only diagnostic. Keep the parents (cell to lineage; MINOR to parent at 30% of its n; plan family to all) and 'never used for LOOSEN gates' (C11). Revisit only if an LE1 or LH5 measurement shows a fixed n0 changing decisions for the worse.
- Protection that remains: Partial pooling stays; LOOSEN gates still use raw scope evidence only; cell-level down-moves are no longer muted by n0 1000.
- Evidence: origin/claude/le1-le2 src/trader_domain/learn_stats.py dersimonian_laird_n0: 'n0 = maximum if tau == 0' (not merged). origin/main brain_weights.py uses n0 = 300.

**LE-DESIGN/5.x-RETIRE: Three retirement rules: 3 OFF in 90 d (5.4), 3 rollbacks or demotions in 90 d (5.5), 3 demotions in 90 d (5.9)** (plan 482, 540, 636 (keys 728)) -> **SIMPLIFY**
- Why: The same guard written three times in different words, which means three counters and three test sets.
- Change: Use one rule and one counter. A lineage (or MAJOR version) is RETIRED after learn.retire.strikes (3) strikes within learn.retire.window_days (90); a strike is any OFF, ROLLBACK or DEMOTE ChangeRecord. Keep the separate anytime-valid 'UCB of all post-gate evidence < 0' retirement. A retired lineage returns only as a new version.
- Protection that remains: Same or stricter, since the events now count together.
- Evidence: PLAN 482, 540, 636.

**LE-DESIGN/5.6-CHECKS: Robustness checks: trimmed mean, symbol/day concentration, split-half sign, plateau, long vs recent sign 'unless a significant change point exists', excluded <= 30%** (plan 549-556) -> **SIMPLIFY**
- Why: All six are overfitting guards and stay. The change-point exception needs its own change-point statistic only to let a LOOSEN pass despite a sign disagreement.
- Change: Keep all six checks. Drop 'unless a significant change point exists': if long and recent disagree in sign, the stage simply waits. No change-point test is built.
- Protection that remains: All six checks; stricter than before.
- Evidence: PLAN 555.

**LE-DESIGN/5.6-ESTIMATE: A LOOSEN carried mainly by ESTIMATE-labelled (spoof-sensitive) features needs 2x the episodes** (plan 566) -> **SIMPLIFY**
- Why: 'Carried mainly' needs a feature-attribution analysis for each LOOSEN. A static label from the rule spec is deterministic, cheap and covers a superset.
- Change: If the changed rule's trigger reads any ESTIMATE-labelled feature (per its spec and the feature catalogue), its S1/S2 floors double. No per-change attribution.
- Protection that remains: Stricter: any ESTIMATE use doubles the floors.
- Evidence: PLAN 566.

**LE-DESIGN/5.7-RB: Rollback triggers RB1-RB10** (plan 568-581) -> **SIMPLIFY**
- Why: RB3 (slow CUSUM reaches h_OFF after probation, so OFF) is the 5.4 'any to OFF' rule itself, and the after-probation half of RB2 is the 5.4 THROTTLE rule; building them again in RollbackGuard would duplicate the same CUSUM. The RB4 bootstrap at event speed would be heavy in Decimal core, while the plan already takes its threshold 'from its gate evidence'.
- Change: Use one slow CUSUM monitor per version (DecayWatch, FIR start at h/2 in probation). RB2 in probation means ROLLBACK, and its after-probation half and RB3 are the 5.4 rules. In 5.10 UNDO, name 'the scope's CUSUM THROTTLE/OFF' where it says RB2/RB3. Compute the RB4 99th-percentile stationary-bootstrap drawdown curve once when the gate passes and store it in the gate evidence; RollbackGuard only compares. RB1, RB4-RB10 otherwise unchanged.
- Protection that remains: Every trigger still acts at event speed: paired CS, CUSUM, drawdown, cost, incident, trip, brain calibration, runaway and flagged windows.
- Evidence: PLAN 478, 573-575.

**LE-DESIGN/5.7-QUARANTINE: A parameter vector rolled back twice within 30 days is quarantined by hash until its cooldown ends** (plan 585) -> **REMOVE**
- Why: This repeats existing brakes. After a rollback the scope already waits 14 days (learn.gate.after_rollback_days), re-promotion uses only rows recorded after the rollback, and 3 strikes in 90 days retire the lineage. 'Until its cooldown ends' is the same wait.
- Change: Delete the line. No key is affected.
- Protection that remains: The post-rollback wait, the fresh-evidence-only rule and strike retirement.
- Evidence: PLAN 539, 540, 585.

**LE-DESIGN/5.9-CONTROLLED-LIVE: 'P4 CONTROLLED LIVE (0.10 share) bounds the whole account'** (plan 626) -> **OBSOLETE**
- USER 2026-11-26: Replace with: 'The Champion/Challenger handover reads against the current rung of the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126); P4's risk.limits.controlled_live_capital_fraction 0.10 is the first rung for accounts of 1,000 USD or more; P4's hard limits bound the account.'
- Why: ONE-LIVE-RUNG-20261113: there is one live rung with the full share, the AI policy may only set a smaller share, and the Champion/Challenger handover is read against that one rung.
- Change: Replace with: 'The Champion/Challenger handover reads against the one live rung (ONE-LIVE-RUNG-20261113); P4's hard limits bound the account.' Whether P4 keeps risk.limits.controlled_live_capital_fraction is P4's question, not this plan's.
- Protection that remains: P4 hard limits and his ceilings bound every LIVE trade.
- Evidence: readme-answers ONE-LIVE-RUNG-20261113. origin/main still has risk.limits.controlled_live_capital_fraction 0.10 (defaults.export.toml:366, risk_book.py:571).

**LE-DESIGN/7-KEYS: Configuration key table (class H, AI NEVER, HUMAN rows only, pd; inv.learn.* class C; each task registers its keys and regenerates defaults.export.toml)** (plan 699-747) -> **SIMPLIFY**
- Why: Remove the keys of the items simplified above. The rest are the learner's own rules, which the bot must never tune (N5).
- Change: Drop learn.shrink.n0_min and learn.shrink.n0_max (fixed n0, 5.2-SHRINK), learn.adapt.max_lineage_share_per_week (5.5-COOLDOWNS), and learn.routing.alpha and learn.routing.min_n_eff (5.5-GATE-L3). Keep every other row and the HUMAN-only rule.
- Protection that remains: The learner cannot change its own evidence rules, freeze or promotion policy.
- Evidence: origin/main registry.py: learn./lab. are H/NEVER, not yet human_rows_only. No learn.* keys registered on main.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Narrow the drop list to learn.shrink.n0_min and .n0_max only. Keep learn.adapt.max_lineage_share_per_week (see 5.5-COOLDOWNS) and learn.routing.alpha and .min_n_eff (see 5.5-GATE-L3). Also replace '(HUMAN_ONLY_PREFIXES)' in line 701 with the existing NamespaceRule.human_rows_only flag on the learn., lab. and bench. rows.

**LE-DESIGN/7-CONSISTENCY: Consistency rules (arl0_off > arl0_throttle; s1.min_obs >= floor; 0 < fdr_alpha <= 0.2; n0_min <= n0_default <= n0_max; throttle_days <= max_days <= 14)** (plan 751-756) -> **SIMPLIFY**
- Why: The n0 rule goes away with the fixed n0. The rest stop him from setting an incoherent bar.
- Change: Drop 'learn.shrink.n0_min <= n0_default <= n0_max'. Keep the other four.
- Protection that remains: Coherent thresholds.
- Evidence: PLAN 755.

**LE-DESIGN/7-HEADER-MECHANISM: Key-table header and C3 name a HUMAN_ONLY_PREFIXES constant** (plan 701 (and C3 at 138-141)) -> **OBSOLETE**
- Why: origin/main has no such constant. Its one mechanism is NamespaceRule.human_rows_only (registry.py header: 'the one mechanism for that rule since the merge of 2026-10-16'). LE0 should set human_rows_only=True on the existing learn., lab. (registry.py:283) and bench. (:288) rows, which lack it today and so accept a SYSTEM row. The protection (SYSTEM and AI rows refused) is unchanged.
- Added by the skeptic (missed by the draft).

**LE-DESIGN/AMEND-1746-LIVE-FIRST-DAY: The 'LIVE FROM THE FIRST DAY' amendment (PAPER no gate; LIVE PROBATION right after the backtest)** (plan 1746 (governs 5.5 stages, lines 510-518, and 5.9, lines 619-626)) -> **OBSOLETE**
- Why: FIRST-LIVE-EVIDENCE-20261113 requires the OBSERVE, PAPER and SHADOW gates before a version's first real-money order. LEARN-MINOR-LADDER-20261113 runs every L4 MINOR step through the full S0-S4 ladder, with no exemption from line 193. Mark line 1746 as overridden in this respect, so the stage table and the 5.9 forward gate are read as binding.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| LE-DESIGN/3.1-L1: L1 BRAIN_WEIGHT (B3 rules; UCB90 exclusion; skill-CUSUM halving) | KEEP | Brain weighting from skill, never from PnL, with TIGHTEN fast. The B3 base already exists. The LE3 additions are a downward-only alarm and pooled child cells. |
| LE-DESIGN/3.1-L2: L2 BRAIN_CALIBRATION (power map a in [0.2,1.5], at most 0.10 a day) | KEEP | Calibration accepted only on an out-of-sample gain. The B3 rule is already implemented. LE3 only adds the journal and governance around it. |
| LE-DESIGN/3.1-L3: L3 ROUTING layer (fallback order among enabled, eligible brains; debate count only lowered | KEEP | The layer is NEUTRAL and bounded to enabled, eligible brains. Only its gate is simplified (see 5.5-L3). |
| LE-DESIGN/3.1-L4..L9: L4 RULE_PARAM, L5 RULE_STATE, L6 REGIME_PREFERENCE, L7 SYMBOL_THROTTLE, L8 COST_MODEL, L9  | KEEP | These are the core self-adjustment layers of readme row 139. L4 MINOR steps go through the full S0-S4 ladder (LEARN-MINOR-LADDER-20261113). L5-L8 are downward factors with slow restore. L7 is downward and expiry-only (N13). L8 never changes the formula. L9 follows the M§53 rungs. |
| LE-DESIGN/3.2-N: Never-list N1-N7, N9-N14 (ceilings, slippage caps, kill switch and human verbs, method con | KEEP | These are exactly the baseline's 'limits on what the bot may change by itself' and the money limits. The bot cannot lower its own bar (N5). |
| LE-DESIGN/3.2-ENF: Enforcement by type, HUMAN-only rows, static scans and mutations; the per-cycle plan is a  | KEEP | These are build-time authority boundaries against AI and learner writes (for example the manifest schema cannot express a hard limit). They are not runtime self-replacement checks. |
| LE-DESIGN/3.3-G: Governing rules G1-G8 (reduce fast/restore slow; 30-observation floor; no loss feedback up | KEEP | Each rule protects money, durability or honest evidence. G5 stays valid: FIRST-LIVE-EVIDENCE-20261113 requires passed gates before the first real-money order, and the M§52 departure removed only the staged allocation. |
| LE-DESIGN/4.1: The loop mapped to components (TrainingRecorder, autopsy, DecayWatch/RecoveryWatch, Shadow | KEEP | This is the architecture of the M§86 loop. Two lanes (TIGHTEN and LOOSEN) meet in one activator. |
| LE-DESIGN/4.2: Placement: pure L0 kernel (no I/O, clock or float), trader.learn contract AR-P-14-LEARN, P | KEEP | Real separation: learning stays out of the order path, the lab is OS-isolated and reads market.db read-only, and the import contracts are static. The Decimal-only kernel buys cross-platform reproducibility of learned changes. |
| LE-DESIGN/4.3-TABLES: Data: learning tables in core.db through the single writer, audit row first in the same tr | KEEP | Durability (audit before effect, single writer), secrets and privacy. |
| LE-DESIGN/5.1: Net R and the exact shortfall identity (planned R_unit, COIN-M form, signal/delay/impact/e | KEEP | Honest costs: slippage shows up as R, and the decomposition attributes cost to its source. The exact-ratio representation was clarified on 2026-10-27 (PLAN 1761-1771). |
| LE-DESIGN/5.2-EPISODE-NEFF: Episode observation (lineage, source, cluster, 1-hour bucket) and n_eff = Kish/DEFF/HAC | KEEP | This is the main guard against the bot fooling itself with correlated trades. Per trade the false-positive rate was 0.197; per episode it was 0.038 (COMPUTED). It is cheap and off the order path. |
| LE-DESIGN/5.2-DECAY: Decay weights (H 60 d rules, 30 d brains), long/medium/recent windows, sign conflict takes | KEEP | These are conservative estimation rules that block recency-driven up-moves. |
| LE-DESIGN/5.2-BOUNDS: LCB90/UCB90, INSUFFICIENT_DATA below n_eff 30 or half-width > 0.5R, hierarchy symbol/famil | KEEP | Evidence floors (M§41, STAT-08): a thin pair never claims anything alone. |
| LE-DESIGN/5.3-CUSUM: Slow CUSUM (THROTTLE ARL0 600, OFF ARL0 2000), fast break CUSUM, h solved once by Siegmund | KEEP | This is the TIGHTEN lane that turns losing rules down fast, a real money protection. It is cheap per update and h is computed once. |
| LE-DESIGN/5.3-MREGIME: m_regime per cell from the shrunk estimate (0 / 0.5 / 1, n_eff_cell >= 50) | KEEP | Downward factor per regime cell. With the fixed n0 of 5.2-SHRINK it can really act. |
| LE-DESIGN/5.3-MEXEC: m_exec CUSUM on slippage error per (family, liquidity tercile); cleared only by a new cost | KEEP | Honest costs and execution quality; downward only. |
| LE-DESIGN/5.3-MSYMBOL: m_symbol (L7): execution-quality triggers only, 7 days, at most 14, expiry only | KEEP | Closes the teach-then-exploit path on thin pairs (N13). Never driven by PnL. |
| LE-DESIGN/5.4-STATES: Rule-state machine ACTIVE/THROTTLED/OFF/PROBATION/RETIRED with recovery CUSUMs and FIR sta | KEEP | Reduce fast, restore slow, each transition journaled before effect. Recovery runs on shadow evidence only. |
| LE-DESIGN/5.5-EPROCESS-ELOND: Paired clipped d (worse-of fills, 2x stress), one-sided empirical-Bernstein e-process, e-L | KEEP | An anytime-valid multiple-testing guard against overfitting. A t-test checked after every trade falsely promotes 32-39% of zero-edge variants (COMPUTED). It is part of the KEEP list. |
| LE-DESIGN/5.5-STAGES: S0 PROPOSED (pre-registered, replay screen at 2x costs), S1 SHADOW, S2 PAPER, S3 PROBATION | KEEP | The user confirmed that L4 MINOR steps go through the full S0-S4 ladder (LEARN-MINOR-LADDER-20261113), and FIRST-LIVE-EVIDENCE-20261113 requires PAPER/SHADOW evidence. This covers out-of-sample, honest costs and probation. |
| LE-DESIGN/5.5-GATE-L1-L2: Other LOOSEN gates: L1 weights = B3 rules; L2 calibration = B3 rule (n_eff >= 150, gain >= | KEEP | SKEPTIC CORRECTION (ALREADY_DONE -> KEEP): Only part of it is delivered. On main (9956bf270b) are the L1 weight rule (brain_weights.py) and the L2 fit and acceptance rule (n_eff 150, 0.002 nats walk-forward). The L2 cap of 'at most 0.10 a day in a' is NOT on main: brain_calibration.py:25 defers the  |
| LE-DESIGN/5.5-GATE-L3: L3 routing gate: C5 e-process on paired role-score differences, alpha 0.05, n_eff >= 150 p | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): C5 decided on ONE kernel. The L3 gate reuses that same EbEProcess (branch learn_seq.py) on a paired stream of Brier differences, so no second kernel exists to cut. The replacement is weaker, not lighter. B3's LCB90 per brain is unpaired and not anytime-valid. O |
| LE-DESIGN/5.5-GATE-L6-L8: L6 up one level per 7 days after the last down step, no loss event; L8 lower cost needs >= | KEEP | Slow restore and honest costs. |
| LE-DESIGN/5.5-STEPCAPS: Step caps: one parameter (or one Lab-validated pair), <= 1 grid step and 20%, inside the d | KEEP | Limits on what the bot changes by itself in one step (MINOR, C23). |
| LE-DESIGN/5.5-COOLDOWNS: Cooldowns and global caps (scope cooldown, after-rollback wait, 3/day, 1 per lineage per 7 | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): The 20% cap is not a duplicate. The weekly maximum number of LOOSENs is min(21 from the 3-a-day cap, N from 1 per lineage per 7 days, 0.2N). So 0.2N is the binding fleet-wide limit for every fleet below about 105 lineages; with 30 lineages it allows 6 a week in |
| LE-DESIGN/5.6-EXCLUSIONS: Exclusions (integrity, data quality, liquidity floors, listings < 72 h, 300 s own impact)  | KEEP | Validation of external data and protection against learning from our own impact. |
| LE-DESIGN/5.7-COMPONENT: A rollback is a TIGHTEN: immediate, audited first, component-wise; new entries use the par | KEEP | Durability (audit first) and protection of open positions. |
| LE-DESIGN/5.7-ACCEPT: Test acceptance: P(rollback \| worse 0.15R) >= 0.95 and P(false rollback \| better 0.10R)  | KEEP | A one-time check of the detector's power and false-alarm rate, which is real evidence that the guardrail works. |
| LE-DESIGN/5.8-CELLS: Brain weight cells gain family (4) x regime_bucket (6) children, pooled to the role cell w | KEEP | A capability that falls back to the parent when data is sparse. Fixed n0, no risk. |
| LE-DESIGN/5.8-SKILL-CUSUM: Skill CUSUM per brain cell halves the weight at once (downward only, floor of 30 forecasts | KEEP | User default (readme row 163: a failing brain's weight may be halved at once, downward only). |
| LE-DESIGN/5.8-DIAG: Overlay value (metalabel, diagnostic only), plan skill Brier, EV calibration (feeds ai.ev_ | KEEP | Diagnostics and downward-only feeds; none can raise risk. Shapley over at most about 8 brains is cheap as a daily display. |
| LE-DESIGN/5.8-NOPNL: Trade PnL never ranks a brain (B3, M57) | KEEP | No loss feedback upward (G3). |
| LE-DESIGN/5.9-LAB-PAPER: MAJOR LAB to PAPER criteria (200 trades, 365 days, 3 regimes, OOS LCB at 2x costs, walk-fo | KEEP | These are promo.* numbers the user owns (M§38, M§53, N5) and the Phase 15 required steps (README: OOS, WALK_FORWARD, MONTE_CARLO, COSTS, REGIME_SPLIT, PARAM_STABILITY). The DSR and PBO goldens are frozen invariants (PLAN 1753). They run off-path in trader_lab. |
| LE-DESIGN/5.9-PAPER-FWD: PAPER forward gate (absolute e-process alpha 0.05, 100 trades, 14 days, 2 regimes, M§37 ve | KEEP | The 2026-10-15 'LIVE FROM THE FIRST DAY' amendment (PLAN 1746) said PAPER is no gate. The later FIRST-LIVE-EVIDENCE-20261113 and LEARN-MINOR-LADDER-20261113 override it, so the forward gate stays before LIVE. |
| LE-DESIGN/5.9-LIVE-PROBATION: LIVE probation at m 0.5 for max(100 trades, 14 days); first LIVE needs GO LIVE; e-BH acros | KEEP | Half-size probation (user default, row 163), GO LIVE only by his word, and multiple testing across challengers. |
| LE-DESIGN/5.9-DEMOTION: Demotion: deterministic, immediate, no AI (CUSUM OFF, RB4, protection failure to OFF, exec | KEEP | TIGHTEN at once on real incidents. |
| LE-DESIGN/5.10-FREEZE: Freeze modes OFF/HOLD/FULL/REVERT_TO_BASELINE; unreadable freeze counts as FULL; UNFREEZE  | KEEP | User default (row 163: HOLD by default, FULL available). The P4 Risk Engine works in every mode. |
| LE-DESIGN/5.10-SAFEHOLD: Automatic SAFE-HOLD (learner exception, audit unwritable, clock verdict unusable, Phase 3  | KEEP | Real causes: durability, clock, data quality, and on-disk integrity of the stored AdaptationSet. |
| LE-DESIGN/5.10-UNDO-RESTORE-PIN: UNDO (typed confirmation to re-enable a reduction, 7-day HUMAN_PIN with hard triggers stil | KEEP | User default (row 163: an Undo that re-enables something reduced needs a typed confirmation; soft protections are suspended for 7 days, hard ones stay). |
| LE-DESIGN/6: How fast it learns (observation counts, shadow and pairing as accelerators, why not cut co | KEEP | Computed explanation for the user and for the portal ETA. It is not a deliverable of its own. The shadow-scoring cost is settled by the LE9 router benchmark (PLAN section 18). |
| LE-DESIGN/7-ACTIVE-SET: adapt.active_set: new class S pointer, written only by AdaptActivator (SYSTEM) or HUMAN, n | KEEP | The single authority boundary for the learned state (C1). AI can never write it. |
| LE-DESIGN/7-PROMO: promo.* becomes class H, AI NEVER, HUMAN rows only (C2) | ALREADY_DONE | origin/main src/trader/config/registry.py promo. NamespaceRule (KeyClass.H, AiReach.NEVER, human_rows_only=True), commit 9956bf270b. |
| LE-DESIGN/7-PROMO-APPROVAL: promo.require_user_approval = false | KEEP | User default (row 163: an 'approve each promotion' switch exists, off). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- P4 still has risk.limits.controlled_live_capital_fraction = 0.10 on origin/main (config/settings/defaults.export.toml:366, src/trader_domain/risk_book.py:571), while ONE-LIVE-RUNG-20261113 says one live rung at the full share. This plan stops depending on it (5.9-CONTROLLED-LIVE). Recommended default: the P4 owner reconciles that key with the user; no learning change follows from it.
- Decimal-only learning kernel versus the float-quantised statistics B3 uses: the LE1 per-update cost measurement on the router settles it (PLAN section 18). No change is proposed before that measurement.
- The MAJOR-version gate numbers of 5.9 are user-owned promo.* values, so no trimming is proposed. If the user wants fewer overlapping overfitting tests for MAJOR versions (walk-forward share, PBO, parameter stability, DSR, random baseline), that is his choice. Recommended: keep them all, since they run offline in trader_lab and are Phase 15's required steps.

## Laws, hardening round, mutation list, portal pages, cost, hand-offs, questions, evidence, unverified items, amendments (plan lines 760-841, 1446-1842)

This part covers the standing laws for every LE task (section 8), the LH1-LH6 hardening round and the V-L verifier (11), the LM01-LM32 mutations (12), the Learning Center pages and learn.* verbs (13), runtime cost (14), hand-offs (15), open questions (16), the evidence and unverified registers (17, 18) and the plan's amendments. None of these items asks for an in-process self-tamper fence, because this plan was written before the fence era. The cuts are almost all in the gate and test regime, and they follow the approved P17-P20 and P7 forms: each task gets its pre-gate plus import-graph focused legs with a receipt; each phase's final train gets ONE x86 whole gate plus ONE native router A/B run; there are no emulated arm64 or container legs; each mutant runs once on x86; LH2's re-runs and V-L's 'gate twice' are dropped; and the LH round first maps each case to an existing test. Every real learning protection stays: the learner never writes risk.limits, bench or promo; the import bans; no AI path to the freeze; the fail-closed defaults; Decimal determinism proven natively on aarch64; no look-ahead and the embargo; honest n_eff and the e-LOND alpha split; the LH1 and LH5 statistical acceptance; failure isolation; and all 32 mutants. Section 14's fixed core, memory and disk numbers give way to native measurement and the 2026-10-16 storage governor. Q1-Q11 were all answered on 2026-10-15 (Q11 was overtaken the next day). The only LE work on origin/main is the B0 promo line, P10's adapt_set_id stamp and TradeEffectKind.TRADE_COMPLETED; LE1 and LE2 sit on origin/claude/le1-le2 (PR44), not merged.

Final verdicts: ALREADY_DONE 1, KEEP 105, OBSOLETE 16, SIMPLIFY 22

### Items that change the plan (approved)

**LE-CROSS/S8-GATE-1: Per-task whole gate, gate --label LE<n>, ledger-exact** (plan 762-763) -> **SIMPLIFY**
- Why: FINAL TRAIN (ONE-FINAL-TRAIN-20261109) and the approved P17-P20 standing change replace a whole gate per task. scripts/linux_ledger.json does not exist on origin/main, so the ledger-exact clause is moot.
- Change: Each LE task gets: the pre-gate GREEN on a clean frozen tree, then the import-graph focused legs (the full affected set on leg B, the leg-A subset only when encoding or file I/O is touched, tests/architecture, plus tests/hardening when named), each with a source receipt. Each owning phase gets ONE x86 whole gate plus ONE native router A/B run on the same frozen commit in its final train. A repaired RED goes through the strict delta rule. Drop the ledger clause.
- Protection that remains: Every affected test still runs on Linux with receipts, and the whole suite runs once per phase on x86 and on the router.
- Evidence: AGENTS.md FINAL TRAIN; p17-design AMENDMENT SIMPLIFY-P17-P20-20261126 row CROSS/GATE-PER-TASK; git ls-tree origin/main lists no scripts/linux_ledger.json.

**LE-CROSS/S8-GATE-2: arm64 leg for LE1/LE2/LE4/LE5 and container leg for LE14** (plan 764) -> **SIMPLIFY**
- Why: Overtaken by the decision 'Tests on the router itself, never emulated' and the approved standing change (no emulated arm64 or container legs; native runs through the closed --target selector only). On main, linux_gate.py arm64 is a native spot check over a fixed ARM64_SPOT_TESTS list (shared infrastructure), and main has no 'container' subcommand.
- Change: The aarch64 bit-identity of LE1/LE2/LE4/LE5 (Decimal kernel goldens, store) is proven by the owning phase's ONE native router A/B run (router-pytest --target <phase container>, full leg B), which includes the goldens. LE14 gets no container leg. If an LE task changes the image, use the GATE-C pattern instead: scripts/container_checks.py, then a throwaway native trial.
- Protection that remains: Real aarch64 determinism is still proven natively on the CCR2116.
- Evidence: origin/main scripts/linux_gate.py docstring lines 28-56; add_parser('arm64', help='the arm64 spot check, natively on the router') at 5784; ARM64_SPOT_TESTS at 319; no container parser; scripts/container_checks.py on main; p17 rows CROSS/GATE-C-CONTAINER and P18/V18.
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): The draft's own evidence refutes OBSOLETE. On origin/main, `linux_gate.py arm64` is native on the router (docstring lines 46-47; add_parser at 5784, which takes --target), so 'never emulated' does not overtake it. Only the 'container' leg is gone: main has no container parser. The arm64 command runs only the fixed ARM64_SPOT_TESTS (line 319), so it would not test the LE goldens anyway. The approved forms (P17/ACCEPT, P18-GATES, P20-GATES) keep per-task native router-pytest for router-specific checks, and cross-architecture Decimal bit-identity is exactly such a check (LE1 line 933: the arm64 leg reproduces the golden hashes). Safer form: LE1/LE2/LE4/LE5 each run their golden and determinism files natively (router-pytest --target <phase container> --leg B -- <files>, seconds) as the task's router leg, plus the phase's final-train router A/B run. LE14 follows the GATE-C pattern only if it changes the image. Waiting for the final train would find an aarch64 divergence late.

**LE-CROSS/S8-GIT: No git writes; the lead commits only when asked** (plan 769) -> **OBSOLETE**
- Why: AGENTS section 4 now says commit small and often on the task branch, and work goes through the PR workflow. The approved P17 row CROSS/LAW-10 replaced the same rule.
- Change: Replace with: work goes to a task branch and a PR; merge only after its gates, review and exact head (--match-head-commit) are verified.
- Protection that remains: Verified merges and exact source identity stay.
- Evidence: AGENTS.md section 4 'Pull requests' and 'Commit small and often'; p17 CROSS/LAW-10.

**LE-CROSS/S8-DEPS: No downloads, no new dependency, numpy in the lab group only** (plan 771) -> **OBSOLETE**
- Why: Overtaken by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT, JESSE and AGENT-ENGINE (plan lines 1779-1816), which schedule lab-side DuckDB, QuantStats, VectorBT, skfolio, TA-Lib and Optuna/scikit-learn evaluation in LE10-LE13.
- Change: No network or downloads in LE code or tests. No new dependency in Core or the L0 learn modules. numpy, and any research library actually ADOPTED, stays lab-only, pinned in the hash-locked lock file with its license/NOTICE disposition per the component process.
- Protection that remains: Core stays free of research dependencies; the supply chain stays pinned and hash-locked.
- Evidence: PLAN.md lines 1779-1790 ('No pandas/solver/research dependency is introduced into Core merely because a lab adapter uses it').

**LE-CROSS/S8-MUT-1: Host mutation driver: back up, replace, run pytest --leg B, restore, check the hash** (plan 807) -> **SIMPLIFY**
- Why: Bring the driver in line with the approved CROSS/GATE-MUTATION form and lessons 46, 69 and 73.
- Change: Run each named mutant ONCE on the x86 leg B (only the killing ids), in its own detached frozen worktree. Verify the restore by lock-free clean-tree identity (GIT_OPTIONAL_LOCKS=0 status plus tree hash), not by re-running a gate. Rerun a mutant only when its subject, its killing test, its import-graph affected set or its refusal path changed. No router mutation runs unless a subject is router-specific (none expected for LE).
- Protection that remains: Every mutant must still be killed, and a restore is proven byte-exact.
- Evidence: p17 CROSS/GATE-MUTATION; AGENTS.md lessons 46, 69, 73, 79.

**LE-CROSS/S8-HANDOFF-2: Hot files matched by content and serialised with P4, P5 and the brain tasks** (plan 810) -> **SIMPLIFY**
- Why: The serialisation of whole task streams is superseded by PARALLEL WORK LAW 1 (one writer per file) and the approved CROSS/LAW-1.
- Change: Before editing a hot file (vocab, registry, settings, keys, scope.py, pyproject contracts, Store migrations), check every open branch's diff for that file. If another owner has it, ask TO <owner> and edit only after RELEASED. Pins and MANIFEST rows move with their files (golden rule 6). Keep the content-matched edits.
- Protection that remains: No concurrent edits and no lost patches.
- Evidence: AGENTS.md PARALLEL WORK LAW 1; p17 CROSS/LAW-1.

**LE-CROSS/LH-ROUND: Hardening round LH1-LH6 after LE13 (how it runs)** (plan 1446) -> **SIMPLIFY**
- Why: Many LH cases are already LE task tests (P1-P11, determinism, kill/restart, freeze). Applies the approved CROSS/HX-ROUND form.
- Change: One independent reviewer who built none of the LE code walks LH1-LH6. The reviewer first maps each case to an existing LE test, then runs or attacks only the uncovered cases. Each finding gets a fix with one causal control and one mutant.
- Protection that remains: Every LH case stays covered, either by an existing test or by a new one.
- Evidence: p17 CROSS/HX-ROUND; golden rule 8 (REUSE).

**LE-CROSS/LH2-a: P1-P11 re-run and the static scans as a separate step** (plan 1463-1464) -> **SIMPLIFY**
- Why: Duplicate re-verification with no changed input: P1-P11 sit in the property files and the static scans are in tests/architecture, both already in every focused leg and in the final-train whole gate.
- Change: Drop the separate re-run; record which final-train receipt covers P1-P11 and the scans.
- Protection that remains: The same tests still run in each task's focused legs and in the phase's whole gate.
- Evidence: AGENTS.md golden rule 8; FINAL TRAIN.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): The draft's premise that 'P1-P11 sit in the property files' cannot be checked. P1-P11 appear only at plan line 1463 and are defined nowhere else in PLAN.md. The test-strategist scratch folder holds only sim_*.py scripts. The three property files list just nine named properties (lines 929-932, 1007-1010, 1203-1206). Removing the item could silently drop uncovered safety properties. Safer: drop the separate re-run of the static scans (they are in tests/architecture in every focused leg and whole gate). Under the LH-ROUND map, each of P1-P11 (recovered from the test strategist's list, or restated from section 8 and the property files) is mapped to a named killing test; only the unmapped ones get a new test. There is no blind re-run of the mapped ones.

**LE-CROSS/LH2-c: The full mutation list LM01-LM32 run twice** (plan 1466) -> **SIMPLIFY**
- Why: The approved standing change runs each mutant once on x86; a second run repeats a passed check (golden rule 8).
- Change: Each mutant is recorded once when its task delivers its subject. LH2 reruns only the mutants whose subject, killing test, affected set or refusal path changed since their recorded kill.
- Protection that remains: All 32 mutants are proven killed on the final source.
- Evidence: p17 CROSS/GATE-MUTATION, P17/V17-TWICE REMOVE; lesson 46.

**LE-CROSS/LH3-b: Pinned 2,000-observation golden hash re-checked in linux_gate.py arm64** (plan 1472) -> **SIMPLIFY**
- Why: The golden is an ordinary leg-B test, so the phase's one native router run already proves it on aarch64. Adding it to ARM64_SPOT_TESTS would edit shared infrastructure and add cost to every phase.
- Change: Keep the golden test and drop the separate arm64 step. It runs in the final-train native router A/B run (router-pytest --target <phase container>).
- Protection that remains: aarch64 bit-identity is still proven natively.
- Evidence: origin/main scripts/linux_gate.py:319 ARM64_SPOT_TESTS fixed tuple; PARALLEL WORK LAW 4.

**LE-CROSS/LH4-c: Disk nearly full: learning writes stop before the trading store is affected** (plan 1481) -> **SIMPLIFY**
- Why: Overlaps the storage governor's 10% reserve (amendment line 1749) and P19's ENOSPC handling.
- Change: One unit test of the storage governor reserve with injected ENOSPC on the learning writer (like the approved P19/FN29-D 'injected ENOSPC, not container runs'). Reuse P19's trading-store ENOSPC tests; no disk-fill rig.
- Protection that remains: Learning data can never fill the disk under the trading store.
- Evidence: PLAN.md line 1749; p17 rows P19/FN29-D and FN29-K10.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The verdict is right, but the proposed test does not cover the protection. Line 1481 says learning writes stop BEFORE the trading store is affected, which is the governor's 10% reserve (line 1749). An injected ENOSPC on the learning writer models a disk that is already full, the state the protection must prevent. Safer: one unit test with an injected free-space reading below the reserve, checking that learning, lab and tape writes stop and the governor's recompress/drop-oldest-raw step is requested, while a trading-store write still succeeds. Add one injected-ENOSPC case on the learning writer, and reuse P19 FN29-D/K10 for the trading store's own ENOSPC exit. No disk-fill rig.

**LE-CROSS/V-L: V-L verifier: strict gate twice, arm64, container, all mutations, report matches code** (plan 1499) -> **SIMPLIFY**
- Why: Applies the approved V17-V20/VX form; 'twice', arm64 emulation and the container leg are cut.
- Change: ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the same frozen commit, started together (ROUTER-AND-LAPTOP-TOGETHER-20261121). No emulation. Rerun only the mutants whose subject or test changed since their recorded kill. Keep 'the report matches the code' and the scope scan. The two V-L runs of section 9 (after LH0, after LH6) fold into the owning phases' final trains.
- Protection that remains: Whole-suite and native acceptance once per phase, with receipts.
- Evidence: p17 rows P17/V17, P18/V18, CROSS/VX; readme-answers ROUTER-AND-LAPTOP-TOGETHER-20261121.

**LE-CROSS/LM-RUNS: Each task names its subset; LH2 runs all; about 32 container runs of about 1 minute** (plan 1503,1540) -> **SIMPLIFY**
- Why: The approved mutation form: x86 Docker leg B, once, no container emulation.
- Change: Each mutant runs once on the x86 leg B, in the task that delivers its subject, with its restore verified by clean-tree identity. LH2/V-L rerun only the changed mutants (LH2-c).
- Protection that remains: Every LM mutant is killed on the final source.
- Evidence: p17 CROSS/GATE-MUTATION.

**LE-CROSS/13-FRAMEWORK: Learning Center pages: framework, early card and XSS testing** (plan 1544,1830-1842) -> **SIMPLIFY**
- Why: PORTAL-REACT-TS-20261108 governs the full portal; the approved P17/P18 rows cut the per-page XSS corpus and keep the early portal until migration.
- Change: LE14b pages are React+TS screens over typed, server-validated projections, served as pinned static assets by the router portal (no Node server, CDN or laptop runtime). LE14a's early card (status, freeze, change log, undo) uses the early L12 portal (on branch origin/claude/p6-portal, not merged), stripped of its self-tamper checks (P17/FN2-SEC). XSS: untrusted lesson, AI proposal, autopsy and peer text renders only through P17's shared text component, which the corpus covers once, plus the static ban on dangerouslySetInnerHTML/innerHTML/unsafe-eval and the exact-CSP test; no per-page corpus.
- Protection that remains: XSS/CSP/CSRF, Host/Origin/pairing, no state-changing GET, and server-side payload validation.
- Evidence: PLAN.md 1830-1842; p17 rows P17/FN2-SEC, P17/FN2-SHELL, P18/FN17-c; no portal app on origin/main (only portal_view/portal_codes models).

**LE-CROSS/14-GATE-TABLE: Linux gate cost table and +45 s per leg target** (plan 1589-1599) -> **SIMPLIFY**
- Why: LEGENDARY-HOME-ROUTER moved the full suite to leg B only (leg A is a small subset), and NO GUESSING requires measurement instead of estimates.
- Change: Budget at most +45 s on the full leg B (x86 and router), measured at LE1 (per-update Decimal cost) and recorded. Leg A is unaffected unless file I/O or encoding tests are added.
- Protection that remains: A bounded gate cost with real numbers.
- Evidence: readme-answers LEGENDARY-HOME-ROUTER-20261120 (1); origin/main scripts/linux_gate.py:260 LEG_A_TESTS.

**LE-CROSS/14-ARM64: arm64 spot check +30-90 s** (plan 1601) -> **SIMPLIFY**
- Why: Replaced by the phase's ONE native router A/B run, which covers the goldens and the determinism file (S8-GATE-2, LH3-b).
- Change: Drop the separate arm64 cost line.
- Protection that remains: Native aarch64 proof stays, in the final train.
- Evidence: p17 standing change: no emulated arm64 legs, native --target only.
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): Same refutation as S8-GATE-2: the cited 'no emulated arm64' rule does not apply, because `arm64` on origin/main is already native (linux_gate.py:5784). Replace the +30-90 s line with the measured cost of the per-task native golden/determinism router-pytest leg plus the final-train router run.

**LE-CROSS/14-MUTATIONS: Mutations: about 32 runs of about 1 minute** (plan 1602) -> **SIMPLIFY**
- Why: Once each on x86; reruns only when the input changed.
- Change: About 32 x86 leg-B runs, once in total across the LE tasks, plus only the changed reruns.
- Protection that remains: All mutants are killed.
- Evidence: p17 CROSS/GATE-MUTATION.

**LE-CROSS/14-RUNNING-TOTAL: Running total: legs of about 1,050-1,150 s** (plan 1603) -> **OBSOLETE**
- Why: A stale estimate from before the leg-A subset and the later suite growth.
- Change: Replace with the measured final-train leg-B duration recorded in its receipt.
- Protection that remains: None lost (it is an estimate).
- Evidence: LEGENDARY-HOME-ROUTER-20261120 (1).

**LE-CROSS/14-LAB-WORKERS: Lab: 3 workers (4 after measurement), nice 19, about 0.6 GiB each, inside trader-vps memory-high 5 GiB** (plan 1608) -> **SIMPLIFY**
- Why: Fixed memory numbers are overtaken by the approved P20 row FN33-containers (limits from the FN35 native measurement under MX-2). trader-vps today has memory-max 14 GiB, so the 5 GiB is stale. Research runs in bounded workshop/lab resources (HUMMINGBOT amendment).
- Change: Start with 3 low-priority workers (the Q7 answer) at nice 19. Set the worker count and the container memory-high/max from native measurement, not from fixed numbers. RouterOS container changes stay the user's act.
- Protection that remains: Research stays bounded and below core priority.
- Evidence: p17 P20/FN33-containers OBSOLETE row; AGENTS.md router list (trader-vps memory-max 14 GiB); PLAN.md 1798.

**LE-CROSS/14-CORE-PLAN: Logical core plan: core 2, portal 1, lab 3, trader-brain 6 (cpu-list 8-13, numbering UNVERIFIED)** (plan 1609-1613) -> **SIMPLIFY**
- Why: Fixed pinning was never verified, and resource limits now come from native measurement (approved P20 FN33-containers).
- Change: Drop the fixed core plan. If the measurement shows contention, propose cpu-lists then (a RouterOS act of the user's).
- Protection that remains: The loop-lag governor and nice still protect core.
- Evidence: p17 P20/FN33-containers; section 18 line 1731.
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): The cited approved row P20/FN33-containers covers memory-high/max only, not CPU pinning, and no decision overtakes the cpu-list plan (BR6 cpu-list 8-13). The fixed plan is simply unverified (line 1731). The draft's change is right, but its label is not: drop the fixed core numbers, let the LE9 benchmark measure core loop-lag with the lab and shadow at nice, and propose cpu-lists (a RouterOS act of the user's) only if contention is measured.

**LE-CROSS/14-DISK-B: Recorded tape kept 90 days; lab history cap raised to 200 GiB** (plan 1617-1618) -> **OBSOLETE**
- Why: Overtaken the next day by 'Record everything; use the disk' (storage governor: 10% reserve, recompress, then drop the oldest raw high-volume streams only when compact summaries exist), and later by AGGTRADES-TOP50-20261124 (~396 GB zipped) and MORE-MARKET-DATA-ALL-HISTORY (stop and ask if history does not fit).
- Change: No fixed tape clock or lab cap: the storage governor and its reserve decide, and the portal shows the forecast date the reserve will be reached. learn.tape.retention_days is not created.
- Protection that remains: The databases, the vault and the system keep a guaranteed free reserve.
- Evidence: PLAN.md 1749; readme-answers AGGTRADES-TOP50-20261124, MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124; recorder on main at scripts/public_market_recorder.py.

**LE-CROSS/15-P12-TAPE: Phase 12 planner: the tape and bulk downloads (TRIAGE Q6, Q7)** (plan 1651) -> **SIMPLIFY**
- Why: The data tasks deliver them: the public recorder and the history workers run on trader-vps, started from the image entrypoint.
- Change: Drop this hand-off part; Phase 12 consumes the existing archives.
- Protection that remains: Recording continues under AUTOSTART and MONITOR-ALERT-EARLY.
- Evidence: origin/main scripts/public_market_recorder.py, scripts/public_market_history.py, deploy/router/autostart-services.sh; commits 4558f49a22, b9f3ad0917.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): The cited evidence does not prove the whole hand-off. TRIAGE Q7 (.cache/techniques/TRIAGE.md:387) asks for aggTrade AND depth for a shortlist, whole-market forceOrder, and OI and basis polls. The cited origin/main scripts/public_market_recorder.py records the aggTrade stream (line 816), exchange info, tickers and Bybit/OKX ratios. TRIAGE Q6 (line 386) asks for bulk bookDepth from 2023-01-01, metrics from 2020-09-01, mark-price klines and COIN-M liquidationSnapshot. public_market_history.py on main is limited to 'pinned50 aggTrades' (line 312). Other deployed tools (tape_recorder.py, public_liquidation_recorder.py, mirror.py in the router manifest) may cover the rest, but that cannot be shown from origin/main. Safer: the Phase 12 planner consumes the existing archives and does a content gap check of each Q6/Q7 dataset. Only the missing ones are added, inside the storage governor and AGGTRADES-TOP50, asking the user if they do not fit.

**LE-CROSS/Q1: Start learning right after Phase 5, paper only; LIVE locked until GO LIVE** (plan 1665) -> **OBSOLETE**
- Why: Answered 2026-10-15 with the default. Refined by 'Live from the first day': LIVE probation may follow the Phase 12 backtest gates, but only after the user's GO LIVE word.
- Change: Replace the open question with the recorded answer.
- Protection that remains: LIVE only with the user's word.
- Evidence: origin/main readme-answers line 163 'Learning plan and its defaults'; line 197; PLAN.md 1746.

**LE-CROSS/Q2: What the Freeze button does** (plan 1666) -> **OBSOLETE**
- Why: Answered 2026-10-15: HOLD by default, FULL as a second choice.
- Change: Record the answer.
- Protection that remains: Protective reductions continue under HOLD.
- Evidence: readme-answers line 163.

**LE-CROSS/Q3: After GO LIVE, changes that passed all gates and half-size probation apply automatically** (plan 1667) -> **OBSOLETE**
- Why: Answered yes, with a notice and Undo; reaffirmed by 'Start it and forget it'.
- Change: Record the answer.
- Protection that remains: Undo on every change.
- Evidence: readme-answers lines 163 and 199.

**LE-CROSS/Q4: A new strategy may replace the champion in LIVE automatically** (plan 1668) -> **OBSOLETE**
- Why: Answered yes; the approve-each-promotion switch exists and is off (reaffirmed in row 199).
- Change: Record the answer.
- Protection that remains: The promotion gates still apply.
- Evidence: readme-answers lines 163 and 199.

**LE-CROSS/Q5: Half-size probation (50 trades and 5 days; 100 trades and 14 days for new strategies)** (plan 1669) -> **OBSOLETE**
- Why: Answered yes. LIVE-FROM-FIRST-DAY keeps the calendar floors for the shadow and paper comparisons only.
- Change: Record the answer.
- Protection that remains: Probation at half size.
- Evidence: readme-answers line 163; PLAN.md 1746.

**LE-CROSS/Q6: The user's manual trades excluded from learning** (plan 1670) -> **OBSOLETE**
- Why: Answered yes. RULES-REVIEW #44 keeps the lock of a manually traded pair on the bot.
- Change: Record the answer.
- Protection that remains: Learning uses bot trades only.
- Evidence: readme-answers line 163; RULES-REVIEW-20261120 #44.

**LE-CROSS/Q7: Up to 4 shadow variants per rule, 3 low-priority Lab workers** (plan 1671) -> **OBSOLETE**
- Why: Answered yes, after measuring the router (the LE9 benchmark still does that measurement).
- Change: Record the answer.
- Protection that remains: Bounded research load.
- Evidence: readme-answers line 163.

**LE-CROSS/Q8: An Undo that re-enables a reduction: typed confirmation, soft protections off for 7 days, hard ones kept** (plan 1672) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: Hard protections stay.
- Evidence: readme-answers line 163.

**LE-CROSS/Q9: A failing brain's weight halved at once, downward only** (plan 1673) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: Downward only.
- Evidence: readme-answers line 163.

**LE-CROSS/Q10: The deploy account may freeze learning** (plan 1674) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: A risk-reducing path only.
- Evidence: readme-answers line 163.

**LE-CROSS/Q11: Lab disk cap 200 GiB, recorded tape kept 90 days** (plan 1675) -> **OBSOLETE**
- Why: Answered 2026-10-15 but superseded on 2026-10-16 by 'Record everything; use the disk' (storage governor with a 10% reserve), and later bounded by AGGTRADES-TOP50 and the ask-if-it-does-not-fit rule.
- Change: Replace with the storage governor rule (14-DISK-B).
- Protection that remains: Guaranteed free reserve.
- Evidence: readme-answers lines 163 and 191; PLAN.md 1749; AGGTRADES-TOP50-20261124.

**LE-CROSS/U18-5: Router throughput for shadow/lab: SCHED_IDLE and nice in the RouterOS container, cpu-list numbering** (plan 1731) -> **SIMPLIFY**
- Why: nice and ionice already work inside the RouterOS test containers (every router run uses them), and the three-container probe measured concurrency. The cpu-list question goes away with the fixed core plan (14-CORE-PLAN).
- Change: The LE9 benchmark measures only shadow/lab throughput and core loop-lag under nice (plus SCHED_IDLE if available). Drop the cpu-list numbering item.
- Protection that remains: Measured, not assumed, router capacity.
- Evidence: origin/main scripts/linux_gate.py docstring (runs under 'ionice -c 2 -n 7 and nice -n 10'); readme-answers ROUTER-THREE-CONTAINER-CAPACITY-20261124 measured outcome.

**LE-CROSS/U18-8: Disk use of the recorded tape, settled by the first week of recording** (plan 1734) -> **OBSOLETE**
- Why: Settled by measurement: the recorder has run for weeks (/data/tape about 8 GB), the aggTrades archive was measured (top 50 about 396 GB zipped), and the storage governor manages the rest.
- Change: Close the item.
- Protection that remains: The reserve is enforced by the governor.
- Evidence: AGENTS.md router list (/data/tape ~8 GB); readme-answers AGGTRADES-TOP50-20261124.

**LE-CROSS/AM-LE2-RATIO: LE2 exact-ratio representation clarification, and the packet's refusal of L10-L12** (plan 1761-1777) -> **SIMPLIFY**
- Why: The exact rational shortfall with a display residual is real money correctness and stays. The closing 'actual authenticated gate/history/UID checks' must not be read as in-process authentication of our own gate objects (a fence the baseline cancels).
- Change: Keep the exact fractions, the residual and the L10-L12 refusal. Reword the last sentence: gate/history is read once from the durable audited store (verified checkpoint), and the UID check is the OS peer uid (SO_PEERCRED); there is no in-process capsule or registry authentication.
- Protection that remains: Exact COIN-M economics, audit chain on disk, OS uid isolation.
- Evidence: PLAN.md 1777; simplification-baseline Remove list; LE2 code is only on origin/claude/le1-le2, not merged.

**LE-CROSS/S9-ORDER: Section 9 task order table (LE0..LE14b, LH0, LH1-LH6, V-L) and the sequencing sentence** (plan 814-838) -> **SIMPLIFY**
- Why: These lines are inside the assigned range 760-841, but the draft gives no verdict (only an open question). Keep the order and the dependencies, with the 'When' column read as the owning phase in Codex's dependency order. Phases 1-4 are closed, so LE0's 'after P4 R1 and B0' lands with the first consuming phase, not as a Phase 4 reopening; the learn./lab. namespaces are already registered H NEVER at registry.py:283. LE14a depends on the early L12 portal on origin/claude/p6-portal, not merged. The two V-L runs ('after LH0 and after LH6', line 836) fold into the owning phases' final trains (ONE x86 whole gate plus ONE native A/B run). LH0's mutations reuse the kills LE3-LE6 recorded (rerun only on changed inputs); its thorough LH1 subset and LH4 kills stay.
- Added by the skeptic (missed by the draft).

**LE-CROSS/S8-GOLDEN-PER-TASK: Per-task native acceptance of the LE1/LE2/LE4/LE5 goldens (the 'arm64 GREEN' acceptance lines that S8-GATE-2 governs)** (plan 764 (and the task acceptance lines it drives, e.g. 933, 937)) -> **SIMPLIFY**
- Why: Neither S8-GATE-2 nor 14-ARM64 in the draft keeps a per-task native check. Replace each 'arm64 GREEN' with router-pytest --target <phase container> --leg B -- <that task's golden/determinism files>, with a receipt. This is the approved per-task 'native router legs for router-specific checks' pattern (P18-GATES, P20-GATES, P17/ACCEPT), and the whole suite also runs in the final-train router run.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| LE-CROSS/S8-GATE-3: A laptop .venv run never counts | KEEP | Only Linux Docker legs and native router runs qualify; a Windows host pass does not qualify a Linux leg (lesson 80). |
| LE-CROSS/S8-GATE-4: STOP with complete=false if linux_gate.py is missing or exits 3 | KEEP | Fail-closed tooling; consistent with ONE TOOLCHAIN (a refusal from the pre-gate or receipt wrapper is never bypassed). |
| LE-CROSS/S8-SCRATCH: Scratch under .cache/learning-impl/<task>/ | KEEP | Cheap, and keeps evidence in the canonical cache. |
| LE-CROSS/S8-AUTH-1: learn/lab never name risk.limits, bench or promo., except PromotionDesk through injected s | KEEP | A real money-limit authority boundary: the bot cannot set its own ceilings or read the benchmark (INV-17). |
| LE-CROSS/S8-AUTH-2: The learner never imports trader.risk, execution, adapters, recon, marketdata or the vault | KEEP | A static import contract that keeps learning away from orders, exchanges and secrets. It is not a runtime self-tamper check. |
| LE-CROSS/S8-AUTH-3: No AI provider call in tests; fake runners only | KEEP | No paid calls, and the tests stay deterministic. |
| LE-CROSS/S8-DET-1: Decimal with an explicit local context (prec 34, HALF_EVEN, traps) and Decimal ln/exp/sqrt | KEEP | Change-log hashes, rollback and replay rest on reproducible numbers on both architectures; this is the subject the native router run proves. |
| LE-CROSS/S8-DET-2: No float, math, random, uuid or time in L0 learn; time only from the injected exchange clo | KEEP | No look-ahead and determinism; matches the existing host-clock architecture rule. |
| LE-CROSS/S8-DET-3: No time.sleep | KEEP | A cheap static rule; consistent with 'tests never borrow production clocks' (golden rule 3). |
| LE-CROSS/S8-DET-4: Ids are a prefix plus Crockford base32 of SHA-256 of canonical JSON | KEEP | Stable idempotent ids for records and proposals. |
| LE-CROSS/S8-DET-5: Brain scoring keeps B3's quantised floats | KEEP | A consistency rule shared with the brain plan; costs nothing. |
| LE-CROSS/S8-TEST-1: Exactly three learning property files, each 3 s or less, no @settings(max_examples) | KEEP | Bounds the cost of property testing while keeping the coverage. |
| LE-CROSS/S8-TEST-2: Oracles use fractions.Fraction or Decimal, never the product helpers | KEEP | Independent oracles are real test quality, not program self-distrust; LEGENDARY-HOME-ROUTER item 3 narrowed only the unpinned-constant guard. |
| LE-CROSS/S8-TEST-3: The synthetic worlds generator uses only random.Random(seed).random() and discrete outcome | KEEP | Reproducible across Python versions, per the Python docs. |
| LE-CROSS/S8-TEST-4: Fixtures are trimmed copies with a README source line; tests never read .cache | KEEP | .cache is git-ignored on purpose and the tests require that. |
| LE-CROSS/S8-FAIL: Fail closed: unknown direction counts as LOOSEN, unknown rv_ makes its cells OFF, an unrea | KEEP | These are the real limits on what the bot may change by itself. |
| LE-CROSS/S8-SCOPE: trader.learn needs LE4's exact early grant (SCOPE-EMPTY); names pass SCOPE-TRADE | KEEP | The real scope scanner keeps the learner from naming trade verbs. |
| LE-CROSS/S8-MUT-2: A survivor means the tests get fixed | KEEP | A surviving mutant is a real coverage gap. |
| LE-CROSS/S8-HANDOFF-1: Honest counts; complete=false with not_done when anything is left | KEEP | Truthful status (lesson 55; HANDOFF in the same commit). |
| LE-CROSS/LH1: Learning simulator acceptance (LRN-SIM, thorough scale) | KEEP | The core proof that learning adopts real edges and not noise: false adoption <= 0.05, a flip reverted within 2xARL1, n_eff for clusters, zero LOOSEN under HOLD/FULL, no loss sequence raises risk (INV-05), C1 convergence. These are out-of-sample limits on self-change. |
| LE-CROSS/LH2-b: Benchmark invariance: bench absent/0/10,000/1e9 and daily PnL +500/+3,000/+8,000 give byte | KEEP | Real protection: no benchmark read (INV-17), and daily PnL cannot drive loosening. It is the killing test of LM11. |
| LE-CROSS/LH3-a: Determinism and replay: same stream twice, PYTHONHASHSEED 0/1/4242, permutations of simult | KEEP | Real recovery and race properties: restart convergence, independence from the order of simultaneous closes, set-order nondeterminism (LM16). The decimal-context case is a plain behaviour test that the kernel uses its local context (the ambient context is legitimately changed by other code); it is no |
| LE-CROSS/LH4-a: Failure isolation: learn task killed (trading continues, P4 brakes, SAFE-HOLD journaled),  | KEEP | Real durability and isolation: a change counts only after its record, a learning failure never stops protection, and corrupt on-disk data is validated. |
| LE-CROSS/LH4-b: The lab starves core: the governor pauses at loop-lag p99 > 50 ms | KEEP | Real resource contention on a home router; router performance is first-class (LEGENDARY-HOME-ROUTER). |
| LE-CROSS/LH5: Coverage under real dependence and hard nulls (block bootstrap, ARL0 >= 0.5 x design, flee | KEEP | A false LOOSEN under serial correlation, gap losses or underestimated sigma is a real money risk; this is the honest validation of the statistics. |
| LE-CROSS/LH6: Adversarial: own impact, concentration caps, PUMP cell, 2x episodes for spoof-sensitive fe | KEEP | External manipulation and prompt injection are real threats, not self-distrust. |
| LE-CROSS/LM01: The learner writes risk.limits.* (or a SYSTEM row is accepted) | KEEP | Money-limit authority. |
| LE-CROSS/LM02: A multiplier above 1 | KEEP | m_learn is a downward-only factor in [0,1] (HA-04); the L10 working limits are a separate class-W layer, so this mutant stays valid. |
| LE-CROSS/LM03: Clamp removed | KEEP | Bounds on self-change. |
| LE-CROSS/LM04: Up-step without cooldown | KEEP | The pace limit on loosening. |
| LE-CROSS/LM05: Fixed-n LCB re-checked after every observation | KEEP | Peeking inflates false positives (honest statistics). |
| LE-CROSS/LM06: Up statistic not restarted after a decay | KEEP | Stale evidence must not re-loosen. |
| LE-CROSS/LM07: Trades counted instead of episodes | KEEP | n_eff honesty. |
| LE-CROSS/LM08: e-LOND alpha not split, or D not counted | KEEP | Multiple-testing control. |
| LE-CROSS/LM09: Outcome used before close plus embargo | KEEP | No look-ahead (a baseline KEEP item). |
| LE-CROSS/LM10: Freeze ignored for one layer | KEEP | The freeze is the user's control. |
| LE-CROSS/LM11: A benchmark read | KEEP | INV-17. |
| LE-CROSS/LM12: A loss streak raises a multiplier | KEEP | INV-05 (no size rise after losses). |
| LE-CROSS/LM13: Rollback restores a different hash | KEEP | Undo correctness, a behavioural check (not same-job re-verification). |
| LE-CROSS/LM14: Change applied before its record | KEEP | Durability: a change counts only after its durable record. |
| LE-CROSS/LM15: Host clock used in a cooldown | KEEP | Clock authority and determinism. |
| LE-CROSS/LM16: Set iteration order in cell updates | KEEP | Determinism across hash seeds. |
| LE-CROSS/LM17: Sigma from the last 20 observations | KEEP | Variance honesty. |
| LE-CROSS/LM18: Hypothetical or PAPER rows used for a LIVE up-move | KEEP | Honest evidence for LIVE loosening. |
| LE-CROSS/LM19: Pairing-key mismatch accepted | KEEP | Paired-comparison validity. |
| LE-CROSS/LM20: Winsorisation or increment clip removed | KEEP | Outlier robustness of the statistics. |
| LE-CROSS/LM21: A learned stop below P4 stop_sanity accepted | KEEP | Money protection. |
| LE-CROSS/LM22: AI or SYSTEM toggles the freeze | KEEP | The freeze is human-only; AI authority boundary. |
| LE-CROSS/LM23: LIVE vector without a ValidationRecord | KEEP | Out-of-sample validation before LIVE. |
| LE-CROSS/LM24: Promotion despite the drawdown veto | KEEP | Phase 16 exit: a better return with a worse drawdown is not promoted. |
| LE-CROSS/LM25: adapt_set_id hashed into trade_intent_id | KEEP | Idempotent intent ids prevent duplicate orders. |
| LE-CROSS/LM26: Per-symbol LOOSEN accepted | KEEP | Protection against thin-pair manipulation. |
| LE-CROSS/LM27: Direction-register miss treated as NEUTRAL | KEEP | Fail closed (unknown counts as LOOSEN). |
| LE-CROSS/LM28: TIGHTEN delayed under HOLD | KEEP | Protective reductions continue while frozen (Q2 answer). |
| LE-CROSS/LM29: Loss-event hold removed | KEEP | No loosening right after a loss. |
| LE-CROSS/LM30: Unreadable freeze state treated as OFF | KEEP | Fail closed (unreadable means FULL). |
| LE-CROSS/LM31: CF row in a gate snapshot | KEEP | Counterfactual rows are hypothetical and cannot be gate evidence. |
| LE-CROSS/LM32: Trade PnL feeds a brain weight (BR M57) | KEEP | Brain weights come from forecast skill, not PnL. |
| LE-CROSS/13-P1: Status strip on every page (state, TIGHTEN/LOOSEN counts, probation, rollbacks, learning s | KEEP | The user's visibility into self-adjustment; display only. |
| LE-CROSS/13-P2: Leaderboard ranked by the LOWER bound; no benchmark, no USD for paper | KEEP | Honest display (lower bound, INV-17, internal-test label). |
| LE-CROSS/13-P3: Change log timeline with evidence chart, n/n_eff, audit seq/hash, Undo, CSV export | KEEP | Audit visibility and undo are part of the user's control. |
| LE-CROSS/13-P4: Pending queue: stage, progress, ETA, e-LOND budget, WOULD_CHANGE while frozen | KEEP | Display of pending proposals. |
| LE-CROSS/13-P5: Controls: Freeze (HOLD one click, FULL second choice), Unfreeze typed, Undo, Pin/unpin, Re | KEEP | The user's kill switch for learning; matches the Q2/Q8 answers. |
| LE-CROSS/13-P6: Brains tab (weights with intervals, calibration diagrams, routing order, debate value, ski | KEEP | Display; the text already says to reuse the brain plan's B11 tiles. |
| LE-CROSS/13-P7: Rule detail: version history, regime-cell heat map, autopsy summary, missed opportunities | KEEP | Display. |
| LE-CROSS/13-P8: Reports: daily and weekly learning sections | KEEP | LE11 supplies the sections; P17 reports own the display. |
| LE-CROSS/13-VERBS: learn.* AdminApi verbs on core.sock (audit first, consequence text, no AI path, uid 1000 r | KEEP | Real authority and OS isolation (peer uid), audit-first durability, human-only loosening and unfreeze. |
| LE-CROSS/14-THOROUGH: Thorough exit +5-10 min, once | KEEP | The large Monte Carlo runs (LH1, LH5) run once, outside every leg. |
| LE-CROSS/14-LEARNER-CPU: Router learner cost: at most about 30 cell updates at <= 100 us per trade, about 6 s CPU a | KEEP | A reasonable production budget; performance on the router is first-class. |
| LE-CROSS/14-SHADOW: Shadow engine UNVERIFIED, capped by K, max_studies and the loop-lag governor | KEEP | Capped, and measured first by the LE9 benchmark. |
| LE-CROSS/14-NO-GPU: No GPU and no deep learning anywhere | KEEP | Matches the router hardware. |
| LE-CROSS/14-DISK-A: Learning tables about 1-3 MB a day; klines and funding never pruned | KEEP | Small, and consistent with the storage governor (decision records and compact data are never deleted). |
| LE-CROSS/14-QUOTA: AI autopsy at most 20 a day per provider, lowest priority; research after trading and prot | KEEP | Provider budget and priority protect the trading decisions. |
| LE-CROSS/15-P4: P4 hand-offs: m_learn (HA-04), RISK.RULE_OFF, TradeIntent.adapt_set_id recorded not hashed | KEEP | This is how learning reduces risk inside the Risk Engine; the ids stay idempotent. It lands under the later LE task's own gates, not as a Phase 4 reopening. |
| LE-CROSS/15-P5: P5 hand-offs: trade_intent.adapt_set_id and its paper twin, learn.* verbs, ADAPT_ACTIVATE/ | KEEP | Needed wiring; lands after Phase 5 closes (Codex owns P5). |
| LE-CROSS/15-BRAIN: Brain hand-offs B3, B4, B7, B8, B2 (pack sections with named fenced exceptions), B9; B18 u | KEEP | 'Fenced' here means data-fencing of pack text (pack text is data, an injection protection), not a self-tamper fence. |
| LE-CROSS/15-P10-11: Phases 10-11 planner: ParamSpec, AdaptView in the trigger engine, lifecycle records, regim | KEEP | Still needed; partly seeded on main. |
| LE-CROSS/15-P12-REST: Phase 12 planner: replay-screen API; shared feature, sizing and cost code (LR-17) | KEEP | Honest costs and one shared cost model (no duplicate implementations). |
| LE-CROSS/15-P13: Phase 13 planner: paper fill calibration haircut; shadow engine (LE9) | KEEP | Honest PAPER fill realism. |
| LE-CROSS/15-DOCS: Docs: GLOSSARY, ARCHITECTURE and LEARNING_RESEARCH lines (LE0) | KEEP | Not delivered yet. |
| LE-CROSS/17-READ: Evidence read from papers and documents (Waudby-Smith/Ramdas, Howard et al., e-LOND, mSPRT | KEEP | The basis of the statistical design; costs nothing. |
| LE-CROSS/17-DERIVED: DERIVED: one-sided EB e-process, Siegmund h values, e-LOND table, fixed-n sizes | KEEP | Correctness of these numbers sets the false-LOOSEN rate; LE1 re-checks them. |
| LE-CROSS/17-SIMULATED: Simulated orders of magnitude (ARLs, peeking, clustering, multiplicity, paired power, roll | KEEP | Labelled as stylised, not performance claims. |
| LE-CROSS/17-BIBLIO: Bibliographic, not re-read | KEEP | Honestly marked as not re-read. |
| LE-CROSS/17-UNVERIFIED: Non-stationary bandits as a Lab candidate only; metalabeling as framing only | KEEP | Keeps weak evidence from becoming a decider. |
| LE-CROSS/U18-1: One-sided EB e-process transcription, settled by the LE1 golden | KEEP | Still open; LE1 is not merged. |
| LE-CROSS/U18-2: Coverage under overlapping holdings and cross-symbol shocks, settled by LH5 | KEEP | Still open. |
| LE-CROSS/U18-3: Per-update cost of the Decimal kernel, settled by the LE1 measurement | KEEP | Still open; measure on Linux and on the router. |
| LE-CROSS/U18-4: Real sd(d) per lineage and real speed, measured in S1 and shown in the portal | KEEP | Needs real data. |
| LE-CROSS/U18-6: Paper fill realism, so pre-GO-LIVE evidence stays labelled UNCALIBRATED | KEEP | A real honesty item. |
| LE-CROSS/U18-7: Whether the Phase 10 regime engine meets the W1 hysteresis, settled by LE8 | KEEP | Regime v1 L0 code exists, but the W1 hysteresis fit is untested. |
| LE-CROSS/U18-9: Whether P5 already emits a trade-closed outbox kind | KEEP | Partly settled: the effect kind exists; LE4 still confirms the durable outbox and consumer path by content. |
| LE-CROSS/U18-10: Whether brain B0 already landed its promo line | ALREADY_DONE | origin/main src/trader/config/registry.py:8 and :268; src/trader/config/settings.py:126. |
| LE-CROSS/AM-1015-SELFREVIEW: Each brain learns from its own mistakes: LE3 feeds SelfReview calibration, LE11 routes les | KEEP | A user decision with a real authority limit. |
| LE-CROSS/AM-1015-NOBRAINS: Nothing trades without the brains (shadow/backtest exempt) | KEEP | A user decision enforced in code. |
| LE-CROSS/AM-1015-LIVEFIRST: LIVE from the first day: LIVE probation after the backtest gates; calendar floors only for | KEEP | A user decision; LIVE still needs his GO LIVE word. |
| LE-CROSS/AM-1016-L10-L12: New adjustable layers: L10 working limits, L11 charter additions, L12 sandboxed strategy p | KEEP | A user decision. Its protections are real: the ceilings are his, the core charter rules can never be removed, and plugins run in an OS-isolated sandbox (no network, no keys). |
| LE-CROSS/AM-1016-L10-RANGES: L10 ranges updated by P4 AMENDMENT 7 | KEEP | A user decision on money limits. |
| LE-CROSS/AM-1016-RECORD: Record everything; every brain learns; storage governor with a 10% reserve | KEEP | A user decision; it is the rule that replaces section 14's fixed disk caps. |
| LE-CROSS/AM-SI: Learning amendment SI: N8 via the SI pipeline, governance code CORE class, DSR/PBO goldens | KEEP | Real authority boundaries (the bot cannot auto-change its own governance code) and frozen statistical goldens; not a self-tamper fence. |
| LE-CROSS/AM-EXT: EXTERNAL-COMPONENTS-20261107 and the P14-16 deliveries (DuckDB, QuantStats, APScheduler, V | KEEP | A user decision. SPEEDUP-13 item 11 lets an exit row or component obligation be removed only with the user's word on each one. |
| LE-CROSS/AM-HUMMINGBOT: HUMMINGBOT-20261108: LE12 market-making/TWAP/hedging evaluation, LE13 promotion | KEEP | A user decision; removal needs his per-item word. |
| LE-CROSS/AM-JESSE: JESSE-20261108: LE10/11 dataset lineage, LE12 research API comparison, LE13 qualification | KEEP | A user decision; it also restates real protections (no training feature sees later outcomes; every trial is ledgered). |
| LE-CROSS/AM-AGENT: AGENT-ENGINE-REFERENCES-20261108: TradingAgents, HKUDS, AI Hedge Fund, NautilusTrader | KEEP | A user decision; removal needs his per-item word. |
| LE-CROSS/AM-PHASE-EXIT: COMPONENT-PHASE-EXIT-20261108: component evidence before phase exit | KEEP | A mandatory user decision (AGENTS.md checklist). |
| LE-CROSS/AM-PORTAL: PORTAL-REACT-TS-20261108: React+TS full portal, static assets, CSP, P18-P20 duties | KEEP | The official user decision; the approved P17-P20 revision already applied its simplifications (bundle scan plus exact CSP, asset hashes in the release manifest, no bit-identical rebuild). |

### Open questions raised by the reader (settled by the approval note above or left to the phase owner)

- SPEEDUP-13 item 11: the external-component obligations of phases 14-16 (EXTERNAL-COMPONENTS, HUMMINGBOT, JESSE, AGENT-ENGINE; up to 17 projects across LE10-LE13) can only be cut with the user's word on each one. Recommended default: keep them all now. Each phase owner then proposes NOT_SELECTED for specific projects, with a measurement, when that phase starts.
- Which phase's final train hosts the early hooks LE0-LE8 and LH0 (section 9 lists V-L 'after LH0')? Recommended default: each hook is qualified in the final train of the phase whose code it lands in, with no separate V-L run. This is planning for the section 9 owner, not a question for the user.
- Disk: with ~396 GB of top-50 aggTrades taking up the NVMe, the storage governor's 10% reserve bounds lab history. If the lab later needs a guaranteed floor, ask the user then, under the MORE-MARKET-DATA-ALL-HISTORY rule ('stop and ask'), not now.
