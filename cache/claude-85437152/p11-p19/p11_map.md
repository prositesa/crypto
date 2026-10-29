# Phase 11 (position management): done, remaining, real dependencies, exit

Written 2026-10-29 by Claude 85437152 (win-naji), a read-only map. No tracked file and no branch was changed.
Intended location was `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/p11_map.md`; the Write tool refused the
base checkout from this worktree session, so this copy lives in the session worktree's git-ignored `.cache/`.

Checked on origin/main `49bafc04c` (it moved twice while this map was written: `f87b6e9ce`, then `568a33b1a`, then
`49bafc04c`; the last two commits change only HANDOFF and readme-answers). Also checked: PR28
`codex/p11-position-management` head `a578b26f4`, PR44 `claude/le1-le2` head `14a33ea01`, PR20
`codex/p5-e2-order-state` head `f3e0b7be3`, PR41 `codex/p5-e15-paper-venue` head `92b5628c5`, PR45 `claude/p10-op2`.

Scope: M§84 phase "11 position management". Plan: `.cache/p10-design/PLAN.md` (one plan for phases 10 and 11):
OP15 (line 1920), OP16 (2028), OP17 (2099), OP18 (2138), hardening (2209-2274), verifier V (2275-2287), dependency
table (672-694). Roadmap: `.cache/ROADMAP.md` S8 rows 123-132 (lines 404-413).

## 0. Facts that change the picture

1. Owners changed today. `49bafc04c` (17:00) and `568a33b1a` (16:56): the user stopped ROOT Codex 01a18144 and its
   agents. Claude 85437152 is the designated successor for phases 5 and 6 (PR20, PR41, PR25) and owns phases 5-20
   (readme-answers, sections "Claude takes every phase from 5 to 20" and "توقف ROOT وتسليم عمله إلى كلاودي").
   HANDOFF says ROOT runs zero checks now. So every Phase 5 component Phase 11 needs is now Claude's own work. Nobody
   is working it at this minute (UNVERIFIED whether Claude has started P5 yet).
   NOTE: the computed task text still calls PR20/PR25/PR41 "ROOT's actively worked PRs"; main `49bafc04c` supersedes
   that. This map pushes nothing to them either way.
2. The user's rule of 2026-10-29 (readme-answers 1364-1392): a phase or part that does not really depend on an open
   phase closes now, formal exit included. So PLAN Q14 (line 2401, "close Phase 10 before Phase 11 code starts") and
   V10's note (line 1909) are FORMAL-ONLY now. They block nothing.
3. Much of Phase 11 already exists:
   - On main: the whole L0 of OP15 (Lane E, commit `06583bd66`, 2026-10-23).
   - On PR28 (draft, frozen since 2026-10-27): an ExitEngine-like runtime, the ReviewDue queue, and Kraken
     continuous-hourly funding.

## 1. What Phase 11 needs (plan, AR-P-11, spec)

- M§22 (master-prompt line 69): monitor open positions; HOLD, REDUCE, PARTIAL CLOSE, MOVE PROTECTION, CLOSE under
  the Risk Engine. M§23 (line 72): the exit reasons; protection stays independent from AI. ADD is not management:
  K37 makes it a brain plan of kind ADD (manage_vocab.py docstring).
- AR-P-11 (`docs/ARCHITECTURE.md:361`): "ExitEngine and ReviewDue; risk-reducing management, protection and
  wind-down". The tests column names MANAGE validation, exit reasons, deadlines, replacement safety and held-position
  reviews. The exit column has no `<name>` values yet ("Full Phase 11 acceptance remains separate...").
- GLOSSARY: `ExitEngine` and `ReviewDue` are core components (`docs/GLOSSARY.md:523-524`); line 500 says an
  "Engine" is code and a "Manager" is an AI role.
- PLAN tasks:
  - OP15 L0 rules PM-1..PM-9 and property file 3 (PP-1..PP-9), mutations M10-29..M10-44. Needs P4 R4 and OP6.
  - OP16 ExitEngine (`src/trader/plans/exits.py`): consumes ticks, bar closes, funding, BTC/regime, POSITION_*,
    fills, STOP_TRIGGERED, PROTECTION_MISSING; acts through P5 primitives; SYSTEM origin; state_ver; replace gap;
    stands down for Guard; manual positions untouched; 14 `manage.*` keys. Needs OP15, OP11, P5 E12, HO11-01..03.
  - OP17 ReviewDue (`src/trader/plans/review.py`) plus the brain side (ReviewV1, MANAGE pack, ReviewSink, quota
    purposes FAST_REVIEW and MANAGE). Needs OP16 and OP10.
  - OP18 crash-day campaigns X-M1..X-M3, kill points TP-D/E/F, a 24 h power-cut day, TrainingExample fields,
    management views, the thorough run. Needs OP16, OP17, P5 E19.
  - Hardening H1-H5 (shared with Phase 10; H4 is the position round), then V (lines 2275-2287): the user runs
    `ctl plans status`, `ctl manage status`, `ctl bench trigger` on the router and approves closing Phase 11.
- Kraken: P10 AMENDMENT 4 (`.cache/kr-design/PLAN.md:2340-2353`): PM-6 on CONTINUOUS_HOURLY is cumulative, with the
  NEAR 2025-10-31 golden (closes at hour 20 having paid 0.249 R) and two named mutations.
- User defaults (readme-answers:176): exchange stop always, never widened; break-even at 1R; trailing after 1.5R plus
  an exchange trailing stop; fixed time stop; up to 3 targets; funding avoidance; correlation watch; reviews close or
  tighten only. P4 AMENDMENT 6 (readme-answers:167): a brain may close only when the plan is INVALIDATED.

## 2. What is DONE (with evidence)

| Item | Where | Evidence |
|---|---|---|
| OP0 guardrails for Phase 11 | main: `tests/architecture/rules/scope.py:741-745` (`_PHASE_11`, empty packages and grants), `:241` reserves `ExitEngine`; `test_tripwires.py:1508-1524`; `plans_static.py` PLN rules | merged with PR23/PR24 (`f00e8bf86`) |
| OP15 L0 (Lane E): `manage_vocab.py` (904 lines), `manage_eval.py` (1120 lines); PM-1..PM-9, `decide_manage`, `manage_merge` | main `src/trader_domain/`, commit `06583bd66` | `tests/unit/position/` (test_manage_eval 93 tests, test_manage_vocab 28, property file 3 PP-1..PP-8, Fraction oracle `oracle.py`); commit message: Linux leg B position tests passed |
| PM-6 continuous hourly (Kraken) | PR28 `6fda52cd8`: `manage_vocab.py` +74, `manage_eval.py` +48 (`continuous_funding_close_due`), NEW `tests/unit/position/test_continuous_funding.py` (16 tests) | HANDOFF on PR28 (`f0567b1c6`): 47 PASS, ready `13d65`; cache `C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p11-position-management/continuous-funding-v1/` |
| ExitEngine-like runtime `PositionManager` | PR28 NEW `src/trader/positions/manager.py` (907 lines): journalled prepare/dispatch/progress, fresh RiskGate check, state version, idempotent outbox, recovery, Guard stand-down, LIVE_STOPPED wind-down, stop/trail identities; ports `ManagementJournal`, `ManagementExecutionPort`, `RiskGate`, `ExchangeClock` | 44 PASS + 3 retained = 47 qualified (`2986e4be4`, raw `84aad1e8`); strict native boundary 21 + 2 = 23 (`695156ac1`); 35 tests in `test_manager_runtime.py` (981 lines); cache `position-manager-runtime-v1/` |
| ReviewDue queue | PR28 NEW `src/trader/plans/review.py` (724 lines; Protocols `ReviewQueueStore`, `ReviewProducer`, `ReviewSink`), `tests/unit/position/test_review_due.py` (20 tests) | 25 distinct qualified (`c47725808`, raw `b6af3cf8`); cache `review-due-v1/` |
| Package metadata for `trader.positions` (33rd contract) | PR28 `695156ac1`, `b420c340d`: `pyproject.toml`, `contracts.py`, `scope.py`, `test_tripwires.py`, `test_import_contracts.py` | 95 PASS + 1 preflight (HANDOFF `f0567b1c6`) |
| Crash-day data FX-4 | `C:/Users/NSDAA/CRYPTO/.cache/p10-design/fixtures/fx4/` (3 days, 8 symbols, LEAN 720,774 bytes) | CAPTURED (fixtures README line 11) |
| Liquidation and portfolio math (P4) | main `src/trader_domain/risk_money.py:764` `liquidation_price`; `risk_book.py:1102` `BookMetrics`, `:1156` `book_metrics` | Phase 4 closed (PR9) |

No fresh whole gate anywhere: every PR28 count is bounded and source-pinned. No Phase 11 gate label has run.
Codex's worktree `C:/Users/NSDAA/.codex/worktrees/p11-position-management/` holds only its name file (no
uncommitted work). The PR28 sync-wip `5ce6f694f` differs from committed source only in HANDOFF.

## 3. What is MISSING, with each real dependency

Legend: CODE = needs a component not on main (owner, branch, active?); MERGED = needed thing is on main (not a
blocker); FORMAL-ONLY = only an earlier phase's formal exit (not a blocker); CALENDAR = own soak time; USER-ACT.

### 3a. Can be done now (no real blocker)

| ID | What | Dependencies |
|---|---|---|
| P11-01 | OP15 P4 binding: PM-1 through `risk_money.liquidation_price` (no second formula), recompute after funding (M10-43), PM-7 from `book_metrics`, PP-9 in property file 3, missing mutation kills M10-35, M10-36, M10-40, M10-43 (main's test_manage_eval names only M10-29..34, 37..39, 41, 42, 44) | MERGED (P4 R4 `risk_money.py:764`, `risk_book.py:1102`); OP6 is FORMAL-ONLY here (its L0 `plan_vocab.py`, `plan_eval.py` are on main) |
| P11-02 | PR28 Phase 11 slice moved to its own PR off main: positions runtime, ReviewDue, PM-6 continuous, metadata. Resolve the 2 conflicts with main (`docs/HANDOFF.md`, `tests/architecture/test_tripwires.py`; `git merge-tree` on `49bafc04c`) | none |
| P11-03 | Reconcile PR28 with the plan before merge (lead decision, not the user's): PR28 has class `PositionManager` in NEW package `trader.positions`; plan, AR-P-11, GLOSSARY:500/523 and `scope.py:241` say `ExitEngine` in `src/trader/plans/exits.py` with `PHASE_11_PACKAGES` empty (PLAN 706). "Manager" names an AI role, so the name clashes with GLOSSARY:500. Recommend: rename to `ExitEngine`, move into `trader.plans`, add the SCOPE-LATER grant row for it (PLAN 2032, 2283) | none |
| P11-04 | PM-6 Kraken golden: the NEAR 2025-10-31 series (closes at hour 20 at 0.249 R; kr-design PLAN 2350). PR28's test file says no "live NEAR replay" is claimed (`test_continuous_funding.py:4`) | none (data from `.cache/kr-design/harden/refuter-qr02/fund_horizon.py`; UNVERIFIED that the series file is there) |
| P11-05 | ReviewV1 schema and validator in L0 (PLAN 1495-1500: no ADD, no widening, no horizon), the merge goldens, the LATE-answer refusal | MERGED (`ReviewDirective`, `ReviewOutcome` in `manage_vocab.py`) |
| P11-06 | H4 position arithmetic, L0 part (PLAN 2257-2267): leverage 1-125, brackets, COIN-M inverse, rounding, dust, funding signs 1h/4h/8h, callbackRate edges, break-even near mark, trailing against fixed stop, arm64 goldens with pinned hashes | MERGED (P4 + manage_eval). The replace-gap timing item is in P11-21 |
| P11-07 | Phase 11 exit names: proposal (section 5), then register `PHASE_EXIT_NAMES[11]` in `src/trader/config/keys.py:142-147` and fill AR-P-11's exit column | keys.py is a hot file also edited by PR31, PR20, PR41, all now Claude's: order them, no outside lease needed. User approval of the names is USER-ACT |

### 3b. Really blocked (named component)

| ID | What | Blocker (named) | Owner / active |
|---|---|---|---|
| P11-08 | OP15 ParamSpec binding of the `manage.*` tunables (PLAN 1928; LE8) | CODE: LE2 `ParamSpec` (`src/trader_domain/learn_adapt.py:44` on PR44 `claude/le1-le2`; main's `ParamSpec` in `trader_safebox/venues/common.py:288` is unrelated) | Claude 85437152; PR44 draft, MERGEABLE, updated today; active |
| P11-09 | `manage.*` and `manage.review.*` keys (PLAN 2061-2076, 2120) | CODE (small): OP1 namespace rule for `manage.*` (PLAN 780-781), Phase 10, not started; keys.py hot file | Claude 85437152 (Phase 10 lane); OP1 not started |
| P11-10 | ExitEngine execution adapter: `ManagementExecutionPort` over P5 primitives REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER returning ExecutionReport (HO11-01), trade `state_ver` and MANAGE events (HO11-02), wind-down (HO11-03); P5 PLAN 1852-1861 | CODE: P5 E11 ExecEngine primitives and E12 Guard/`protection.py` (P5 PLAN 1511-1538). Not on main; PR20/PR41 have only `intake.py`, `dispatch.py`, `oms.py`, `rate.py`, `ejournal.py`, `volatile.py`, `emergency_config.py`; `exec_machine.py` has `ExitReason` (line 2602) and PROTECTION_MISSING effects but no `state_ver`, no Guard, no primitives | was ROOT Codex (PR20, PR41); since `49bafc04c` Claude 85437152 is successor; ROOT stopped; not active yet |
| P11-11 | ExitEngine durable journal: `ManagementJournal` on the E4 Store, migration with table `manage_action` and its repo (PLAN 502-503, 2032) | CODE: E4 Store (`src/trader/store/migrate.py`, `migrations/0001-0003`, `repos/*` exist only on PR20/PR41). No `manage_action` anywhere | same as P11-10 |
| P11-12 | OP16 tests through the real ExecEngine on SimExchange: one golden per action, KS-01 inverse, AI_NONE, TradFi/delivery closes, funding windows, stale state_ver (PLAN 2078-2089) | CODE: P5 E11 ExecEngine + E12 Guard + SimExchange (`src/trader/adapters/sim/exchange.py` on PR20/PR41 only) | same as P11-10 |
| P11-13 | ExitEngine production wiring: hot ticks, bar closes, funding countdown, BTC state and regime into the engine; composition root `src/trader/sys/service/plans_wiring.py` | CODE: Phase 10 OP9 (hot lane, RegimeKeeper/BtcWatch) and OP11 (plans_wiring.py), not started anywhere; also the venue producer of `ContinuousFundingFacts` (Kraken ticker; UNVERIFIED which KR task owns it) | Claude 85437152 (Phase 10); not started |
| P11-14 | OP3 items Phase 11 uses: exit reasons group B and the `MANAGE_ACTION` outbox event (PLAN 888-900); SYSTEM origin with a SYSTEM decision record (PLAN 246, HO9-03). Main `IntentOrigin` has only AI and MANUAL (`risk_intent.py:148-156`); PR28 keeps the AI identity instead | CODE: OP3 edits P5 `intake.py`/`dispatch.py`/outbox (on PR20/PR41 only). `ExitReason` group B already exists on PR20/PR41 `exec_machine.py:2602` | Claude 85437152 (Phase 10 OP3 and P5 successor) |
| P11-15 | OP17 brain side: MANAGE pack (M§22 list), POSITION_MANAGER single-brain call, `ReviewSink`, CallBudget purposes FAST_REVIEW and MANAGE (order ARMING > FAST_REVIEW > DISCUSSION > MANAGE > FORECAST, PLAN 1519), `manage.review.max_per_day` 24, the first-missed-cycle alert (REQ-11-12) | CODE: brain runtime and CallBudget of PR31 `codex/p9-ensemble` (`src/trader/agent/brain/budget.py`, `cycle.py`; today only DECISION and PROBE purposes, `brain_wire.py:261`) and OP10 (Phase 10, not started). The plan's OP10 -> B17 link is FORMAL for the review path: reviews go to ExitEngine's merge, not to B17's PAPER intake (my reading; UNVERIFIED with the brain plan owner) | Claude 85437152 (PR31 draft active today; OP10 not started) |
| P11-16 | OP17 FAST-entry HEAD review (every FAST fill) | CODE: FastLane fills (Phase 10 OP13) and P5 fill events | Claude 85437152; not started |
| P11-17 | OP18 crash days X-M1..X-M3 with SimExchange faults (latency, 429/503 bursts, -2021, 30 s gap, slippage x10) and the assertions (PLAN 2152-2167) | CODE: P11-10/11/12 (P5 E11/E12 + SimExchange). FX-4 data is CAPTURED | Claude 85437152 via P5 |
| P11-18 | OP18 kill points TP-D, TP-E, TP-F and the 24 h power-cut day with 3 reboots; trailing state rebuilt from the exchange's algo orders | CODE: P5 E19 real-kill harness (`tests/integration/execution/test_crash_kill.py`, `child_core.py`; absent on main, PR20, PR41) and E13 Recon/start recovery; OP11's kill points (Phase 10) | Claude 85437152 via P5 and Phase 10; not started |
| P11-19 | OP18 record completeness: TrainingExample fields (regime v0/v1 at entry and exit, exit_source, MFE/MAE times, entry-to-stop window, partials, funding paid/received, protection incidents, 24 h path) | CODE: schema in PR44 `learn_records.py` (`TradePath` mfe/mae times lines 656-659, `protection_incident_refs`, `TrainingExample` line 680; regime/exit_source/24 h path coverage UNVERIFIED); the producer is LE4 measurement core (learning PLAN 1054, "right after Phase 5 and B17"), unbuilt | Claude 85437152; PR44 active, LE4 not started |
| P11-20 | Management-state views for the Trading Center and `ctl manage status` | CODE: P5 E17 AdminApi/ctl (UNVERIFIED where it stands) and the Phase 17 portal read views | Claude 85437152 (P5, P17) |
| P11-21 | Hardening H1/H2/H5 Phase 11 parts (review widening, kill -9 at every exits journal point, exits never blocked by writer backlog, mutation re-run of OP15-OP17 lists) and H4 replace-gap timing | CODE: P11-10..P11-18 first | Claude 85437152 |
| P11-22 | Phase exit V, Phase 11 part: gate twice, arm64, container, thorough (property file 3 at 10,000 examples), scope scan (exactly the ExitEngine SCOPE-LATER row), report = code | CODE: everything above. Gate `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>` on laptop Docker | Claude 85437152 |
| P11-23 | Deploy and router acceptance: `ctl plans status`, `ctl manage status`, `ctl bench trigger` on the router; `user_approval` | USER-ACT (router commands and approval). Deploy itself through `python -I scripts/sync_state.py deploy` (assistant, laptop) | the user |

### 3c. CALENDAR and UNVERIFIED items

- CALENDAR: none found. AR-P-11 and OP15-OP18 set no soak. X-M4 (a real cascade from the router tape) is SYNTHETIC
  until one is recorded (PLAN 2149); that is data arrival, not a gate.
- F18 isolated funding (PLAN 2429, review correction at 2533-2537): STILL UNVERIFIED. OP15 keeps the conservative case
  (funding moves isolated margin and the liquidation price). Settling it needs a P5 read of positionRisk around a real
  funding time with an open position, so in practice LIVE (USER-ACT). Not a Phase 11 blocker.
- BX-PROBE-06 (two stops, new-before-old; PLAN 2426, F15): UNVERIFIED; OP16 falls back to P5's replace gap.
- F17 trailing quantity after partial TPs (PLAN 2428): SimExchange model in OP16 plus a P5 probe.
- I2 (PLAN, lane D): Binance callbackRate maximum is now 20; PLAN keeps 10 as a policy cap. Lead choice; record it.
- Reduce-only in TradFi NO_TRADING (PLAN 2427, F16): unprobed; no exit plan depends on it.
- The LIVE path through the safe-box gate (P6 SI5 sign/send) is not needed for SIM/PAPER acceptance. UNVERIFIED
  whether the closure contract's "required deployment" wants Phase 11 running on the router before Phase 20.

## 4. Pull requests in this scope

| PR | Branch | State | Recommendation |
|---|---|---|---|
| 28 | `codex/p11-position-management` head `a578b26f4` | DRAFT, CONFLICTING; 55 ahead, 380 behind main; 64 files, +16381/-37; idle since 2026-10-27 05:31 | Split, then close with a record (user point 2). (a) Phase 11 slice into a new `claude/` PR off main (P11-02/03/04). (b) LE1/LE2 files are superseded by PR44 (11 add/add conflicts PR28 vs PR44: `lab_vocab`, `learn_adapt`, `learn_records`, `learn_seq` and 7 learn test files). (c) Phase 12 slice (BT1/2/3/6/7/9: `adapters/binance/archive_*`, `parse_archive`, `labdata/*`, `trader_domain/lab_*`, `bar_chunk`, `cost_model`, `latency_model`, `data_manifest`, `replay_events`, `PHASE_12_PACKAGES`) goes to the Phase 12 lane. Keep the branch; never delete it |
| 44 | `claude/le1-le2` head `14a33ea01` | DRAFT, MERGEABLE (merge-tree clean on main) | Merge first: P11-08 needs its ParamSpec, P11-19 its TrainingExample |
| 20, 41 | `codex/p5-e2-order-state`, `codex/p5-e15-paper-venue` | DRAFT; ROOT stopped; Claude is successor | Not Phase 11 PRs, but they carry the E4 Store, SimExchange and exec_machine that P11-10..12 need |

## 5. Exit criteria and proposed exit names

Sources: AR-P-11 (`docs/ARCHITECTURE.md:361`), PLAN acceptance lines 2023, 2094, 2133, 2170 and V (2275-2287);
`keys.py:133-147` defines only phases 1 and 4 plus `COMMON_EXIT_NAMES` ("regression_green", "docs_updated",
"user_approval"). Proposal (booleans that pass only when exactly true, like phases 1 and 4; PROPOSAL, not registered):

| Name | Passes when | Source |
|---|---|---|
| `manage_rules_green` | PM-1..PM-9 goldens and property file 3 PP-1..PP-9 pass at dev (at most 3 s) and once at thorough (10,000 examples) | OP15, OP18, PLAN 2023, 2168 |
| `single_liquidation_formula` | PM-1 calls P4 `liquidation_price` only, recomputed after funding; no second product formula | OP15 Must NOT, M10-43 |
| `never_increases_risk` | no ADD, no widening, no H extension by code or review; ReviewV1 validator refuses them; PLN-9 holds | OP15, OP17, PLN-9, M10-35/36/41 |
| `reductions_never_blocked` | reduce and close always accepted; entry gates and kill trips never block them (KS-01 inverse, PP-8) | OP16, M10-37 |
| `exit_engine_sim_goldens` | one golden per management action on SimExchange through the real ExecEngine; trailing order additional; stale state_ver refused; manual untouched; stands down under Guard | OP16 tests |
| `review_path_green` | ReviewDue wake goldens, quota cap, FAST first, late answers ignored, AI_NONE gives HOLD plus alert, merge goldens | OP17 tests |
| `crash_campaigns_pass` | X-M1..X-M3 with faults: no LIQUIDATION_PATH on the mark path, every position protected in time or closed by Guard, limits hold | OP18 |
| `kill_recovery_pass` | TP-D, TP-E, TP-F and the 24 h power-cut day: protection first, no duplicate order, trailing state rebuilt | OP18, H2 |
| `records_complete` | every management action has a `manage_action` row; every closed trade a complete TrainingExample | OP18 |
| `mutations_killed` | M10-29..M10-44, OP16/OP17 lists and the H4/H5 position lines each killed by a named test, tree restored byte for byte | L9, L12, H5 |
| `arm64_spot_green` | position goldens in ARM64_SPOT_TESTS pass under `linux_gate.py arm64` with pinned hashes | OP15/16/18, H4 |
| `router_manage_status` | the user ran `ctl manage status` (and `ctl plans status`, `ctl bench trigger`) on the router; output recorded | V, PLAN 2286 |
| plus `regression_green`, `docs_updated`, `user_approval` | as for every phase | `COMMON_EXIT_NAMES` |

## 6. Can Phase 11 close fully now?

No. Its core rules and much of its runtime can be finished, gated and merged now (3a). Its formal exit really needs
named Phase 5 components (E4 Store, E11 ExecEngine primitives, E12 Guard/protection, E13 recovery, E19 kill harness,
SimExchange), Phase 10 producers (OP1 namespace, OP3, OP9, OP11, OP13), the brain review path (PR31 + OP10), LE2
(PR44) and LE4, plus the user's router run and approval. Since today all of these are Claude's own lanes.

## 7. Proposed slices (order)

1. S1 Merge PR44 (LE1/LE2) after its gate. Unblocks P11-08 and the TrainingExample schema.
2. S2 New PR `claude/p11-exit-core` off main: PR28's Phase 11 slice, renamed and moved to `ExitEngine` in
   `src/trader/plans/exits.py` (plus `review.py`), PM-6 continuous with the NEAR golden, OP15 P4 binding with PP-9 and
   the four missing mutations, ParamSpec binding once S1 lands, the SCOPE-LATER row, ReviewV1 L0 schema and validator,
   H4 L0 goldens. Ports stay injected (no fake production adapter). Gate label `OP15` then `OP16A`, arm64.
3. S3 Phase 11 exit names proposal to the user (one question), registered with OP1's keys slot.
4. S4 (after P5 E4/E11/E12 land, Claude as successor) execution and journal adapters, `manage_action` migration,
   SimExchange goldens, replace-gap campaign: rest of OP16. Gate `OP16`, arm64.
5. S5 (after PR31 and OP10) ReviewSink, MANAGE pack, quota purposes: rest of OP17. Gate `OP17`.
6. S6 (after P5 E13/E19, OP11, LE4) OP18 campaigns, kill points, power-cut day, records, views. Gate `OP18`, arm64,
   container, thorough.
7. S7 H1-H5 Phase 11 parts, then V; deploy through `sync_state.py deploy`; user runs the three `ctl` commands and
   approves; register the exit row.
8. S8 Close PR28 with a record once S2 and the Phase 12 slice hold all its content.
