# Phases 14-16 map: learning engine, Strategy Lab, Champion/Challenger

Written 2026-10-29 by a read-only subagent for Claude session 85437152 (win-naji).
Base: origin/main f87b6e9ce ("HANDOFF/readme-answers: user words of 2026-10-29 ... Claude 85437152
takes 11-19"). No git state was changed. This file is the only write.

User rule applied (docs/spec/readme-answers.md:1364-1392, 2026-10-29): a phase or part that does not
really depend on a still-open phase closes now, formal exit included; a real dependency waits only for
the named component. The later section (readme-answers.md:1394-1416) gives phases 5-20 to Claude
85437152. The computed task says ROOT Codex 01a18144 is still actively working phases 5/6 on PR20,
PR25 and PR41. Both are recorded here; who is writing P5 right now is UNVERIFIED from git alone
(PR41 head 92b5628c5 at 2026-10-29 16:52 +0300, PR20 head f3e0b7be3 at 15:44 +0300).

## 0. Short answer

- Nothing of phases 14, 15 or 16 is on main except placeholders and some groundwork:
  - `src/trader/learn/__init__.py` and `src/trader_lab/__init__.py` are docstrings only.
  - `promo.*` is already class H, AI NEVER, HUMAN rows only (`src/trader/config/registry.py:251-260`,
    brain B0). This is one part of LE0.
  - Phase 10 code on main already reads AdaptView and stamps `adapt_set_id`
    (`src/trader_domain/plan_eval.py:271,359,977-982`) and has the LE8 regime hysteresis
    (`src/trader_domain/regime_v1.py:1-40`).
- The learning kernels LE1/LE2 are in PR44 (`claude/le1-le2`, draft, merges cleanly, gate not run).
- The Phase 12 validation kernel the Lab needs (BT7: DSR, PBO, CPCV, walk-forward) is only in PR28
  (`codex/p11-position-management`, frozen draft, 378 behind main, 2 conflicts).
- No core class of phases 13-16 exists on any pushed branch (checked: TrialLedger, BacktestRunner,
  ShadowEngine, PaperBroker, PaperGate, ChangeGate, PromotionDesk, AdaptActivator, TrainingRecorder,
  RetuneStudy, MemoryBook, PatternScanner, `lab_gate.py`, `replay_screen.py`, `learn_gate.py`,
  `learn_decay.py`).
- No phase of 14-16 can close fully now. Each needs CODE that does not exist yet (P5 E16-E19,
  B17, the Phase 12/13 lab and shadow, LE4-LE6, LE9), a router benchmark run (USER-ACT), recorded
  paper and shadow data for LH5 (CALENDAR) and the user_approval row (USER-ACT).
- What can close now: PR44 (LE1/LE2), LE0 groundwork, and the pure L0 kernels of LE10, LE11,
  LE12 and LE13. None of these needs phase 5 or 6.

## 1. Sources read

| Source | Lines used |
|---|---|
| `.cache/learning-design/PLAN.md` (1777 lines) | task order 814-835; LE0 844; LE1 899; LE2 941; LE3 1018; LE4 1054; LE5 1109; LE6 1171; LH0 1215; LE7 1226; LE8 1246; LE9 1272; LE10 1303; LE11 1346; LE12 1380; LE13 1417; LE14 1438; hardening 1446-1499; 5.9 MAJOR versions 605-637; 5.10 freeze 639-667; keys 699-749; hand-offs 1624-1655; questions 1659-1677; amendments 1740-1777 |
| `.cache/p12-design/PLAN.md` (1616 lines) | C7 179 (trial ledger moves to BT8); C8 182 (gate numbers from the L0 kernel); 4.2 310-393; 4.5 494-570; H-7 582; IP12/IP13 623-645; BT0 752; BT7 929; BT8 957; BT13 1108; BT15 1163; BT16 1176; BT20 1280; BT21 1293; amendments 1530-1536 |
| `.cache/si-design/PLAN.md` | change classes 915-935 (SAFE_BOX 923, LIGHT 928); release_id 1076; learning amendment 3023-3027 |
| `.cache/ROADMAP.md` | S0 205-226; S11 444-458; LE rows 268-276, 304, 377-383, 401; S12 460-490 |
| `docs/ARCHITECTURE.md` (origin/main) | AR-P-00 320; AR-S-22 310; AR-P-14/15/16 364-366 |
| `src/trader/config/keys.py` (origin/main) | PHASE_EXIT_NAMES 142-147 (phases 1 and 4 only) |
| `docs/spec/readme-answers.md` (origin/main) | 139, 141 (learning defaults taken), 152-153 (archive downloads approved), 175 (live from the first day), 1330-1416 (2026-10-29 decisions) |
| `docs/spec/master-prompt.md` | M§33-41 (102-128), M§84 (255-256) |
| `docs/spec/RULES-PRECEDENCE.md` | 54-58 (added techniques for phases 15 and 16) |
| `docs/HANDOFF.md` (origin/main) | 18, 35, 78, 151, 177 |

## 2. Done (verified)

| Item | Where | State |
|---|---|---|
| `promo.*` class H, AI NEVER, HUMAN rows only | origin/main `src/trader/config/registry.py:251-260` | MERGED (B0). This was LE0 conflict C2. |
| `learn.*`, `lab.*` class H, AI NEVER | origin/main `registry.py:269` | MERGED, but NOT human-rows-only yet (LE0 C3 open) |
| AdaptView read by the trigger engine; `adapt_set_id` stamp | origin/main `src/trader_domain/plan_eval.py:271,359,977-982` | MERGED (part of LE8) |
| Regime v1 with LE8 hysteresis (enter 0.70 x3 bars, exit 0.40, 4 h dwell) | origin/main `src/trader_domain/regime_v1.py` | MERGED (part of LE8) |
| P4 working limits, risk sizing, reservations (`risk_reservations.py`, H-1) | origin/main `src/trader_domain/risk_*.py`, `src/trader/risk/engine.py` | MERGED (LE5 amends risk_sizing) |
| Guard steps and ceilings (L10 limits must stay under them) | origin/main `src/trader_safebox/guard/steps.py:60`, `src/trader_domain/guard_wire.py:215-405` | MERGED (ROOT SafeBox code) |
| Brain weights and calibration (B3) | origin/main `src/trader_domain/brain_weights.py`, `brain_calibration.py` | MERGED; LE3 governance not added |
| Paired evaluation pre-registration placeholder | origin/main `src/trader_domain/brain_paired_eval.py:22,81-89,433` | MERGED; says the LE10/LE13 store does not exist yet |
| LE1 kernel (learn_stats, learn_seq) | PR44 `claude/le1-le2` 14a33ea01 | OPEN draft; 204 unit tests on both Linux legs (PR body); lead gate and arm64 NOT run |
| LE2 records and manifest (learn_records, learn_adapt incl. ParamSpec, learn_view) and LE0 enums (learn_vocab) | PR44 | same as above; `release_id` field already present (`learn_adapt.py:92,234,287,424,446`) |
| BT7 validation kernel (lab_stats: PSR, DSR, PBO-CSCV, stationary bootstrap, Politis-White, matched baseline, drawdown; lab_splits: WF classes A-D, purge, CPCV) | PR28 `codex/p11-position-management` a578b26f4 | OPEN draft, frozen since 2026-10-27; imports PR44's `learn_stats` and `learn_records` |
| BT1/BT2/BT3/BT6/BT9 lab kernels (lab_vocab, lab_spec, lab_rng, lab_records, bar_chunk, data_manifest, tape_import, universe, cost_model, latency_model) | PR28 | OPEN draft (Phase 12, not this map) |
| Strategy Lab candidate specs as data (P12-P6): 118 ExperimentSpec drafts | `.cache/p12-design-work/experiments/` | scratch, done |
| DSR, PBO, CPCV goldens and SL-C1 parity fixture (P12-P4) | `.cache/p12-design-work/fixtures/` | scratch, done |
| Router benchmark kit (P12-P3, LE9 precondition) | `.cache/p12-design-work/bench/p12_bench.py`; laptop and qemu-arm64 results only (`bench/results/`) | kit done; router run NOT done |
| Archive downloads approved (stage 1 and 2) | readme-answers.md:153 | approved 2026-10-15; stage 1 started on the router; completion UNVERIFIED |
| Learning plan questions Q1-Q11 | readme-answers.md:141 | defaults taken; no open user question in the LE plan |

Superseded snapshots (nothing to recover):
- `origin/sync-wip/win-naji/claude/le1-le2` 8cacb58bb: its learn_adapt/learn_records equal PR44 commit
  a06a5a563; PR44 is newer.
- `origin/sync-wip/win-naji/wf14-le1-le2` 2c5d92a7d: src identical to PR44 head.
- `origin/sync-wip/win-naji/codex/p11-position-management` 5ce6f694f: src and tests identical to PR28 head.
- `C:/Users/NSDAA/.codex/worktrees/p11-position-management`: empty (only `.codex-worktree-name`).

## 3. Per LE task: done, remaining, dependencies

Classes: CODE (component not on main: name, owner, branch, active?), MERGED (on main, not a
blocker), FORMAL-ONLY (only an earlier phase's formal exit: not a blocker now), CALENDAR (wall time),
USER-ACT (only the user).

| Task | Phase | Status | Real dependencies |
|---|---|---|---|
| LE0 authority and config groundwork (plan 844-897) | groundwork (ROADMAP #27) | PARTLY: promo.* done on main. OPEN: `KeyClass.S` (`vocab.py:26-31` has H/A/C only), `adapt.` namespace with the single key `adapt.active_set`, `HUMAN_ONLY_PREFIXES` (`learn.`, `lab.`, `bench.` human-only), keys `learn.freeze.mode`, `inv.learn.min_events_floor`, `.cusum_clip_ratio`, `.m_ceiling`; `defaults.export.toml`; docs (AR-P-14 exit redefinition, AR-P-16 wording, AR-S-22 LE tables, GLOSSARY 2.14, LEARNING_RESEARCH amendment) | MERGED: P4 R1, B0. No CODE blocker. Hot-file collision only (section 7). Open design: P4 AMENDMENT 6 "class W" for working limits (`.cache/p4-design/PLAN.md:1611`) is not in LE0's class list |
| LE1 statistics kernel (899) | foundation | PR44, not merged | none outside PR44. LE0 is FORMAL-ONLY for LE1 (PR44 names `inv.learn.cusum_clip_ratio` as a constant) |
| LE2 records and manifest (941) | foundation | PR44, not merged | MERGED: P4 R2 TradeIntent (`risk_intent.py`). Open notes in PR44: `entry_vwap`/`exit_vwap` binding goes to LE4; class S AdaptActivator goes to LE5 |
| LE3 brain weights under governance (1018) | Phase 9 lane (ROADMAP #49) | NOT STARTED anywhere | MERGED: B3/B4. CODE: B7/B8 in PR31 `codex/p9-ensemble` (Claude 85437152, Phase 9 lane, active); LE1/LE2 (PR44) |
| LE4 measurement core v0 (1054) | early slice of Phase 14 | NOT STARTED | CODE: P5 E4 store and migrations (`src/trader/store/migrations/0001_core.sql`, `0002_paper.sql`) and P5 E15 paper.db plus `TradeEffectKind.TRADE_COMPLETED` (`src/trader_domain/exec_machine.py:2661`), both only in PR20/PR41 (P5 lane, ROOT active per task text); P5 E19 campaign infrastructure (not on any branch); brain B17 "decisions flow to PAPER" (not started, needs P5-V; brain PLAN 1301); LE1/LE2 (PR44). MERGED: B3 barrier labels (`brain_targets.py`) |
| LE5 adaptation core (1109) | early slice of Phase 14 | NOT STARTED | CODE: LE4; LE0 class S; P5 E17 AdminApi on core.sock (no `class AdminApi` on any branch); `trade_intent` table (PR20/PR41 `0001_core.sql:104`) for the additive `adapt_set_id` column. MERGED: P4 `risk_sizing.py` for `m_learn` |
| LE6 decay watch (1171) | early slice of Phase 14 | NOT STARTED | CODE: LE5 |
| LH0 early TIGHTEN hardening (1215) | early | NOT STARTED | CODE: LE6 |
| LE7 routing order, debate count (1226) | Phase 9 lane | NOT STARTED | CODE: LE5; B13 (needs B12 router rollout and sign-ins) |
| LE8 Phase 10-11 hooks (1246) | Phase 10-11 lane | PARTLY (AdaptView read, stamps, regime hysteresis on main) | CODE: ParamSpec binding OP6/OP12 (Claude P10 lane, PR45 `claude/p10-op2` and later OP PRs) using PR44's `learn_adapt.ParamSpec`; plan lifecycle records and CF marks; PUMP cell; code lineages joining DecayWatch (needs LE6) |
| LE9 = BT20 shadow engine (1272; P12 1280) | Phase 13 | NOT STARTED | CODE: BT18 PaperBroker (needs BT10 FM2 in VenueCore, which needs P5 E10/E15: `src/trader_domain/venue_core.py` in PR41 and branch `codex/p5-e10-venue-core`; and BT17); LE5. USER-ACT: the router benchmark run (P12-P3, ROADMAP S0 says "run later by the user"; kit ready). FORMAL-ONLY: "Phase 12 accepted" before BT17 |
| LE10 paired adaptation lane (1303) | **Phase 14** | NOT STARTED | Pure part `src/trader_domain/learn_gate.py` (evaluate_study, robustness, rollback_triggers, next_variants): needs only PR44, buildable NOW. Core part (ProposalQueue, ChangeGate, ProbationMonitor, RollbackGuard; tables adapt_proposal, adapt_eval): CODE store (P5 E4), LE5 AdaptActivator, LE9 ShadowLedger pairing, BT15 replay-screen API (needs BT8, BT13, P5 E17, E18; BT13 needs BT12, which needs P5 E11-E14 and the Phase 10-11 L0 kernels), RB3 real kill through P5 E19, LE8 ParamSpecs for code lineages |
| LE11 memory, AI autopsy, lessons, patterns, reports (1346) | **Phase 14** | NOT STARTED | Pure part (pattern pipeline V0-V5 statistics, Benjamini-Hochberg 0.10, matched baseline draws, lesson ladder): PR44 plus BT7's `matched_baseline_p` (PR28), buildable NOW. Core part (MemoryBook, PatternScanner, ReportBuilder; tables pattern, memory_record, lesson, hypothesis, report): CODE store (P5 E4), LE4, LE10. AI autopsy: CODE roles TRADE_REVIEWER and RESEARCH_ANALYST (absent from `brain_catalog.Role`, main `brain_catalog.py:77-86`), brain cycle/dispatch (PR31, Claude), pack sections (B2 amendment). Reports at 00:15 UTC need the core scheduler |
| LE12 Lab bridge (1380) | **Phase 15** | NOT STARTED | CODE: BT7 kernel (PR28 only; it imports PR44, so PR44 first); BT8 TrialLedger (needs P5 E4 and LE0); BT12/BT13 backtester (see LE10); LE10 (receives the ordered proposals). SafeBox: the DSR and PBO goldens become frozen invariants in `tests/invariants/` (si-design 3025), a SAFE_BOX path (si-design 923, ROOT SafeBox lane, Phase 6). Real klines for the planted-edge replay test: archive data (approved; on the router, laptop copy UNVERIFIED) |
| LE13 Champion/Challenger (1417) | **Phase 16** | NOT STARTED | Pure part (5.9 rules, M§37 vetoes, CC3 tail veto, e-BH, policy-incomplete check): PR44, buildable NOW. Core PromotionDesk: CODE LE12, `lab_gate.py` (BT13), PaperGate (BT21), LE5 AdaptActivator, LE10 probation and rollback, Notify and the portal notice (Phase 17, Claude now; Kimi's PR26 branch). Runtime LIVE replacement only after GO LIVE (USER-ACT, not needed for the exit) |
| LH1-LH6 hardening (1446-1497), VL2 verifier (1499) | S11 closure (ROADMAP #156-162) | NOT STARTED | CODE: LE13. CALENDAR: LH5 needs "recorded paper and shadow data" (1484-1489), so Phase 13 PAPER and the shadow engine must have run on the router for some time; the plan sets no duration. LH4 kill tests need P5 E19 infrastructure |
| LE14b Learning Center (1438) | Phase 17 | not this map | LE13 |

## 4. Per phase

### Phase 14 learning engine

- ARCHITECTURE AR-P-14 (main `docs/ARCHITECTURE.md:364`): `Learn`: journal, autopsies,
  counterfactuals, patterns, reports, outcome labels, calibration. Tests: one autopsy per closed trade;
  INSUFFICIENT_DATA floor (E-06); no write path to live parameters (M§28). Exit:
  `autopsy_coverage` = 1.0; `live_parameter_write_paths` = 0.
- Conflict: the second key contradicts readme row 139 ("the bot adjusts its own rules"). LE0
  (plan 864-867) replaces it with `live_parameter_write_paths_outside_adapt_activator = 0`,
  `adapt_rows_to_class_h_or_c = 0` and `adapt_upward_without_gate = 0`. Not applied on main yet.
- Plan scope (ROADMAP S11 448-449): LE10, LE11. LE4-LE6 are "the early slice of Phase 14 moved
  ahead by row 139" (plan 1062) and carry the journal, autopsy and counterfactual deliverables.
- Done: nothing of LE4-LE6, LE10, LE11. Foundations in PR44.
- Remaining: LE0, PR44 merge, LE4, LE5, LE6, LH0, LE9 (Phase 13), LE10, LE11; L10 working-limit
  governance (learning amendment 1747-1748; PR44 says L10/L11/L12 are refused for now).
- Acceptance (plan): LE10 "GATE GREEN; thorough exit GREEN" (1342); LE11 tests (1376); LE4-LE6
  gate and arm64.
- Real blockers: P5 E4/E15/E17/E19 (P5 lane), B17, BT8/BT12/BT13/BT15, LE9 and the router benchmark.

### Phase 15 Strategy Lab

- AR-P-15 (main `ARCHITECTURE.md:365`): `LabCtl`, lab tools, walk-forward, Monte Carlo, parameter
  stability, versions. Tests: the pipeline refuses to skip a step; noise strategies fail gates. Exit:
  `required_steps` = [OOS, WALK_FORWARD, MONTE_CARLO, COSTS, REGIME_SPLIT, PARAM_STABILITY];
  `noise_false_pass_fraction_max` = 0.05.
- Plan reality: the P12 plan moved most of AR-P-15 into Phase 12: WF/CPCV/DSR/PBO kernel (BT7),
  trial ledger (BT8, plan C7 179), the validation pipeline with Monte Carlo, regime split, costs and
  `lab_gate` including "a noise strategy fails (false-pass fraction <= 0.05)" (BT13 1108-1142, noise test 1134), the
  M§57 lab tools and M§36 version pointers (BT15 1163-1175). LE12 (re-tune, CPCV re-tune, ordered
  proposals, Lab benchmarks, CONCENTRATED flag, staleness canary, crash replays, knowledge-card
  MAJOR hypotheses) is the Phase 15 task proper.
- Also in Phase 15 by later decisions:
  - Strategy Lab candidates added by RULES-PRECEDENCE:54-55 (Hurst, Kalman, z-score mean reversion,
    entropy; perpetual-quarterly basis; cointegrated pairs).
  - Cross-venue confirmation, capacity estimate, SL-C7..C9 (P12 PLAN 1532-1534). Bybit/OKX history
    readers: status UNVERIFIED (MV lanes).
  - L11 charter additions and L12 strategy authoring in a lab sandbox (learning PLAN 1747-1748).
    L12 plugins "arrive as LIGHT releases" (si-design 928, 3027): CODE on the SI pipeline (SI14
    workshop, SI16 bundle, SI22 release; ROADMAP S12 163+3..163+11; not built). The sandbox
    container or uid is an IMAGE change (USER-ACT import). BRAIN_CHARTER_V1 sits with the SI6
    SAFE_BOX owner (p9p10 map).
- Naming: `LabCtl`, `Learn` and `Promo` are banned class names (`tests/architecture/rules/scope.py:229-234`
  LATER_PHASE_CLASSES). The plans use RetuneStudy, TrialLedger, PromotionDesk.
- Real blockers: Phase 12 components (BT8, BT12, BT13, BT15; Claude now owns 11-19), P5 E4 (for
  BT8), P5 E11-E14 (for BT12), LE10, and for L12 the SI pipeline.

### Phase 16 Champion/Challenger

- AR-P-16 (main `ARCHITECTURE.md:366`): `Promo`, `PromotionPolicy` via GOVERN, vs-champion gate
  (M§37), rollback. Tests: stage skips fail (INV-13); `SYS.POLICY_INCOMPLETE` blocks; better return
  with worse drawdown not promoted. Exit: `stage_skips_succeeded` = 0.
- Void wording: "PromotionPolicy via GOVERN" (RULES-PRECEDENCE void rows 1 and 4; registry.py:248-251
  comment). LE0 rewrites it to "HUMAN-owned promo.* applied by PromotionDesk".
- Plan scope: LE13 (5.9 exactly), then LH1-LH6 and VL2 close S11. Additions: shadow trading,
  walk-forward optimisation, Monte Carlo stress for Phase 16 (RULES-PRECEDENCE:58); "live from the
  first day" (readme 175; learning PLAN 1746): PAPER forward is parallel evidence, not a wait before
  LIVE PROBATION; capacity cap and cross-venue verdict feed the allocator (P12 PLAN 1532-1534).
- Real blockers: LE12, BT13 `lab_gate`, BT21 PaperGate (needs BT19, BT20 = LE9, LE0, LE1, P5 E16,
  E17), LE5, LE10, Notify (Phase 17).

## 5. Dependency register

### CODE (not on main)

| Component | Needed by | Owner and where | Active? |
|---|---|---|---|
| P5 E4 durable store (core.db/paper.db migrations, repos, audit) | LE4, LE5, LE10-LE13, BT8 | P5 lane: PR20 `codex/p5-e2-order-state`, PR41 `codex/p5-e15-paper-venue` | yes per task text (ROOT 01a18144); readme-answers 1402 hands P5 to Claude |
| P5 E15 PaperVenue v1, paper.db, TRADE_COMPLETED effect | LE4, BT10/BT17/BT18 | PR41 (`src/trader/adapters/paper/venue.py:117`, `exec_machine.py:2661`) | yes |
| P5 E10 VenueCore and SimExchange | BT10 (FM2), BT14 | PR41 (`src/trader_domain/venue_core.py`, `src/trader/adapters/sim/exchange.py:84`); branch `codex/p5-e10-venue-core` | yes |
| P5 E11-E14 (dispatch, tools, pre-trade cost) | BT12 | PR20/PR41 (E11 "QUALIFIED", HANDOFF:54) | yes |
| P5 E16 LiveGate, E17 AdminApi, E18 PAPER intake, E19 campaigns and real-kill tests | LE5 (E17), LE10 (E19 RB3), BT15 (E17, E18), BT21 (E16, E17), LH4 | not on any pushed branch | UNVERIFIED (maybe unpushed in ROOT worktrees) |
| Brain B17 decisions flow to PAPER | LE4 end-to-end replay | brain lane, not started (brain PLAN 1301; needs P5-V) | no |
| Brain B7/B8 (journal, cycles, pool) | LE3, LE11 AI autopsy | PR31 `codex/p9-ensemble`, Claude 85437152 | yes |
| Brain roles TRADE_REVIEWER, RESEARCH_ANALYST; pack sections (B2 amendment) | LE11, LE10 proposal source | not started | no |
| Phase 10-11 ParamSpec binding (OP6/OP12), plan lifecycle records | LE8, LE10 code lineages | Claude P10 lane (PR45 and later) | yes |
| Phase 12: BT7 kernel | LE12 | PR28 only (Claude now owns it) | frozen since 2026-10-27 |
| Phase 12: BT8 TrialLedger, BT10 FM2/LabVenue, BT12 BacktestRunner, BT13 validation pipeline and `lab_gate`, BT15 replay-screen | LE10, LE12, LE13 | not started; Claude 85437152 (phases 11-19) | no |
| Phase 13: BT17 feeds, BT18 PaperBroker, BT19 fill calibration, BT20 = LE9 shadow, BT21 PaperGate | LE10, LE13, LH5 | not started; Claude 85437152 | no |
| SI pipeline SI14, SI16, SI22 (LIGHT releases of L12 plugins; release_id at runtime) | Phase 15 L12; release_id values | not built (ROADMAP S12) | no |
| `tests/invariants/**` frozen DSR/PBO goldens | LE12 | SAFE_BOX path (si-design 923), ROOT SafeBox lane | ROOT active on phase 6 |
| Notify and portal notices | LE13 notifications, LE11 report display | Phase 17 (Claude now; PR26 Kimi branch) | Claude |

### MERGED (not blockers)

- P4 risk engine, sizing, working limits, reservations (`src/trader_domain/risk_*.py`).
- B0 promo.* human-only (`registry.py:251-260`); `phase_gate` evaluator (`src/trader/config/phase_gate.py`).
- B3/B4 brain weights and calibration; B3 barrier labels (`brain_targets.py`).
- SafeBox guard steps and CeilingView (`trader_safebox/guard/steps.py`, `guard_wire.py`).
- Phase 10 AdaptView read, `adapt_set_id` stamp, regime v1 hysteresis.
- `canonical_json`, `clock`, `venues`, `risk_records` used by the lab kernels.

### FORMAL-ONLY (not blockers since 2026-10-29)

- The formal exits of phases 5, 6, 12 and 13 before work on 14-16.
- Phase 14 exit before Phase 15, Phase 15 before Phase 16 (M§84 order; amended by readme 1364-1392).
- "Phase 12 accepted" before BT17 (P12 PLAN 1219).
- LE0 before LE1 (task order only).

### CALENDAR

- LH5 needs recorded paper and shadow data (plan 1484-1489): Phase 13 PAPER and LE9 shadow must run on
  the router first. Duration not set by the plan (UNVERIFIED how much is enough).
- Runtime stage floors, NOT exit requirements: LE10 S1 min 3 days, S2 min 2 days, probation 5 days
  (plan 739-740, 727); LE13 PAPER forward 14 days and LIVE probation max(100 trades, 14 days)
  (plan 619-627); LE12 weekly re-tune after 100 trades or 30 days (1385). The first real promotion
  cannot happen before these run; the AR-P-14..16 exit keys do not require them.
- Phase 13 `paper_soak_days` = 7 on main AR-P-13 is void (P12 PLAN 232, 773; readme 175). Not this map.
- Closure contract "required deployment" (readme 1390): deploy and run on the router.

### USER-ACT

- The `user_approval` row of the exits of phases 14, 15 and 16 (readme-answers 1390-1392).
- Running the router benchmark (P12-P3; ROADMAP S0 221 "run later by the user"). LE9 precondition.
- Importing images: the lab uid and per-job supervisor entry (BT8, H-10) and any L12 sandbox
  container (IMAGE class, si-design 924: "he imports it").
- RouterOS container settings for lab workers (cpu-list, SCHED_IDLE), only if the benchmark shows
  they are needed (UNVERIFIED).
- Not needed for the exits: GO LIVE (LE13 replaces a LIVE champion only after GO LIVE); changing
  promo.* values or turning on `promo.require_user_approval` (defaults taken, readme 141).

## 6. Pull requests in scope

| PR | Branch, head | vs main | What is left | Recommendation |
|---|---|---|---|---|
| #44 | `claude/le1-le2` 14a33ea01 (2026-10-29 13:10 +0300), draft | 16 behind, 11 ahead; `git merge-tree` clean (tree ba31e178) | lead gate `linux_gate.py gate --label LE1-LE2` and the arm64 leg; add `tests/unit/learn/test_seq.py`, `test_adapt.py`, `test_records.py` to `ARM64_SPOT_TESTS` (`scripts/linux_gate.py` and its pin in `tests/unit/scaffold/test_linux_gate.py`; both also edited by PR20/PR41); independent review; mark ready; verified merge | Finish and merge FIRST. It unblocks BT7, LE3, OP6/OP12 ParamSpec and every L0 kernel below. Do not duplicate it |
| #28 | `codex/p11-position-management` a578b26f4 (2026-10-27 05:31), draft, frozen | 378 behind, 55 ahead; conflicts in `docs/HANDOFF.md` and `tests/architecture/test_tripwires.py` | its learn_* files are an OLDER copy of PR44 (PR44 adds fixes, e.g. sparse symbol throttles, real hash-seed determinism); unique parts are P11 positions and the P12 lab kernels | Do not merge whole. For 14-16: extract BT7 (lab_stats, lab_splits, lab_rng, lab_spec, lab_records, lab_vocab append) onto main after PR44, dropping PR28's learn_* copies. Close PR28 with a record once its P11 and P12 slices live in their own PRs (P11/P12 map owns that) |

## 7. Collisions (hot files)

- LE0: `src/trader/config/keys.py` (also edited by PR20, PR41, PR31), `registry.py`, `settings.py`,
  `vocab.py`, `config/settings/defaults.export.toml` (PR31), `docs/ARCHITECTURE.md` (PR20, PR41),
  `docs/GLOSSARY.md` (PR45). Lease or wait for those merges.
- PHASE_EXIT_NAMES[14..16]: `keys.py` (same as above).
- PR44 arm64 list: `scripts/linux_gate.py`, `tests/unit/scaffold/test_linux_gate.py` (PR20, PR41).
- LE4/BT0 scope and contracts: `tests/architecture/rules/scope.py`, `test_tripwires.py`,
  `pyproject.toml` (PR20, PR41, PR28, PR25).
- LE4/LE5/BT8 migrations: next free number after P5's `0001_core.sql`..`0003_risk_publication.sql`
  (PR20/PR41); must wait for the P5 store to merge.
- LE12 frozen goldens: `tests/invariants/**` (SAFE_BOX, ROOT).
- ParamSpec name clash: `trader_safebox/venues/common.py:288` has an unrelated `ParamSpec`; PR44's
  is `trader_domain.learn_adapt.ParamSpec` (PR44 body says nothing imports the safe box).

## 8. Exit criteria and proposed exit names

`keys.PHASE_EXIT_NAMES` (main `src/trader/config/keys.py:142-147`) defines phases 1 and 4 only.
`evaluate_phase_exit` needs boolean results equal to `REQUIRED_EXIT_RESULT` (True), so each name is a
boolean "the check passed". Proposal (to register with tests in the LE0 or exit PR; COMMON_EXIT_NAMES
`regression_green`, `docs_updated`, `user_approval` are appended as for phases 1 and 4):

| Phase | Proposed names | Source of each |
|---|---|---|
| 14 | `autopsy_coverage_full`, `insufficient_data_floor`, `write_paths_outside_activator_zero`, `adapt_rows_to_h_or_c_zero`, `adapt_upward_without_gate_zero`, `paired_gate_error_bounds`, `rollback_exact_restore`, `learn_mutations_killed` | AR-P-14 (autopsy 1.0, E-06); LE0 redefinition (plan 864-867); LE10 CC1/CC2/MT1/IND1 and RB2/RB3 (1329-1338); LE4-LE6, LE10, LE11 mutation lists |
| 15 | `required_steps_enforced`, `noise_false_pass_bounded`, `dsr_pbo_goldens`, `trial_ledger_chain_verified`, `cpcv_purge_embargo_exact`, `leakage_canary_catches`, `lab_writes_no_database`, `lab_mutations_killed` | AR-P-15 (steps list, 0.05); LE12 tests (1408-1413) and Must NOT (1415); BT13 noise test (1134) |
| 16 | `stage_skips_zero`, `policy_incomplete_blocks`, `m37_drawdown_veto`, `cc3_tail_veto`, `no_hypothetical_promotion`, `promo_human_only`, `demotion_rollback_exact`, `learning_hardening_green` | AR-P-16; LE13 tests and mutations (1427-1434); LE0 promo rule; LH1-LH6 and VL2 (1446-1499) |

Needs: the user's `user_approval` per phase. The AR-P-14/15/16 doc rows must be amended in the same PR
(LE0 plan 864-867; AR-P-15 to say which steps are BT13's and which are LE12's).

## 9. Proposed slices (in order)

1. PR44 to merge: gate, arm64, spot-list edit (lease), review. No P5/P6 dependency.
2. LE0 groundwork PR plus PHASE_EXIT_NAMES[14..16] and the AR-P-14/15/16 doc amendments. Lease the
   config hot files. Settle the "class W" working-limit design with LE0/LE5 (P4 AMENDMENT 6).
3. BT7 extraction from PR28 onto main, after PR44 (coordinate with the Phase 12 map).
4. Pure L0 learning kernels, each its own small PR on main after PR44:
   a. LE10 `learn_gate.py` (evaluate_study, robustness, rollback_triggers, next_variants) with CC1,
      CC2, MT1, IND1 on worlds and its mutations;
   b. LE13 promotion kernel (5.9 LAB_to_PAPER inputs, PAPER forward e-process, M§37 vetoes, CC3,
      e-BH, demotion rules, POLICY_INCOMPLETE) with the M§37 golden;
   c. LE11 pattern and lesson kernel (V0-V5 statistics, BH 0.10, matched baseline, lesson ladder,
      180-day expiry) with goldens and an injection corpus;
   d. LE12 L0 re-tune helpers (+/-1 grid on at most 4 parameters, J = 10th percentile of path mean,
      plateau selection, stability >= 0.6) on BT7, after slice 3.
5. Ask ROOT (or the SafeBox owner) for the `tests/invariants` lease for the DSR/PBO frozen goldens.
6. After P5 E4/E15/E17/E19 and B17 merge: LE4, LE5, LE6, LH0 (core, migrations, AdminApi verbs).
7. After the Phase 12 pieces (BT8, BT10, BT12, BT13, BT15) and Phase 13 (BT17, BT18, BT20 = LE9,
   BT21) and the router benchmark (USER-ACT): LE10 core, LE11 core, LE12 `trader_lab/retune.py`,
   LE13 PromotionDesk.
8. LH1-LH6 (LH5 after recorded paper and shadow data: CALENDAR), VL2, deploy, exits 14, 15, 16 with
   the user's approval rows.

## 10. UNVERIFIED

- Who is writing P5 right now (task text: ROOT active; readme 1402: Claude owns 5-20).
- Whether P5 E16-E19 exist in unpushed ROOT worktrees.
- Whether archive stage 1 finished and whether a laptop copy of klines exists for the LE12 real-klines test.
- How much recorded paper and shadow data LH5 needs (plan sets no number).
- Whether a real AI autopsy call in acceptance is covered by the 2026-10-29 quota approval (fakes suffice for the gate).
- Status of Bybit/OKX history readers for cross-venue confirmation.
- Whether RouterOS settings must change for lab workers (depends on the benchmark).
- Whether the SAFE_BOX two-vendor review rule (si-design 923) applies to `tests/invariants` before the SI pipeline is live.
- PR44's lab_vocab is described as a strict subset of PR28's; byte compatibility not checked here.
