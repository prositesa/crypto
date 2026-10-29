# Phases 12 and 13: closure map (backtesting, paper trading)

Claude session 85437152, machine win-naji, 2026-10-29. This was a read-only run. The only write is this file.
No checkout, commit, push, gate, router contact or credential file was used.

Path note: the task named `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/p12_p13_map.md`. The file tool
refused that base-checkout path from this worktree session and pointed here instead:
`C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/p11-p19/p12_p13_map.md`.

The user's rule (docs/spec/readme-answers.md, last section, 2026-10-29) says this. A phase, or a part of
one, that does not really depend on a phase that is still open closes now, formal exit included. A real
dependency waits only for the exact component it names. ROOT Codex (01a18144) keeps PR20, PR25 and PR41.

Refs read (after `git fetch origin`):

| Ref | Head | Note |
|---|---|---|
| origin/main | f87b6e9ce | 2026-10-29 16:54 +0300 |
| PR28 codex/p11-position-management | a578b26f4 | 2026-10-27 05:31; DRAFT; 55 ahead / 378 behind main; idle; now Claude's (HANDOFF board row "Phases 11-16") |
| PR44 claude/le1-le2 | 14a33ea01 | Claude; LE1/LE2 out of PR28; merges into main cleanly (merge-tree, no conflict) |
| PR45 claude/p10-op2 | 33799a53b | Claude; OP2 Phase 4 amendments (FAST limits, DepthFact) |
| PR20 codex/p5-e2-order-state | f3e0b7be3 | ROOT, active; 345 ahead / 25 behind |
| PR41 codex/p5-e15-paper-venue | 92b5628c5 | ROOT, active (last commit 2026-10-29 16:52); contains PR20 (PR20 head is an ancestor); 425 ahead / 25 behind |
| PR25 codex/p6-supervisor-runtime | 101593c92 | ROOT, listed active by the user; last commit 2026-10-27 04:07 |

Plans: `.cache/p12-design/PLAN.md` (1616 lines; BT0-BT22, BH1-BH7, AMENDMENT 1 at :1522-1534),
`.cache/ROADMAP.md` S9 (:415-423) and S10 (:425-442).

Dependency classes used below:
- CODE: needs a component that is not on origin/main yet (name, owner, branch, active or not).
- MERGED: the component is on origin/main (path cited). Not a blocker.
- FORMAL-ONLY: only an earlier phase's formal exit. Not a blocker any more (user, 2026-10-29).
- CALENDAR: the phase's own soak or observation time.
- USER-ACT: a router command, sign-in, approval or paid step only the user performs.

---------------------------------------------------------------------------------------------------

## 1. Short answer

- **Phase 12 cannot close fully now.** Its heart (BT10 LabVenue, BT12 runner, BT14 SIMULATION, BT15 tools)
  really needs ROOT's Phase 5 code. The named pieces are `src/trader_domain/venue_core.py`,
  `src/trader_domain/exec_plan.py`, the store migration framework (E4), and for BT14 also ExecEngine, Guard,
  OMS, Recon and the E19 campaigns. BT15 also needs AdminApi (E17) and tool.sock (E18). Those last two are not
  built on any branch yet.
- **A large part of Phase 12 can close now.** The L0 lab vocabulary, chunk codec, tape import, statistics,
  cost and latency models and universe lookup exist in PR28 (BT1, BT2, BT3, BT7, BT9 core, BT6 lookup). They
  depend only on main plus Claude's own PR44. BT0 guardrails, BT5 importer and parts of BT8, BT11 and BT13 can
  be built now with no Phase 5 or 6 dependency.
- **Phase 13 cannot close fully now.** BT18 PaperBroker is "PaperVenue v2": it extends ROOT's PR41
  (`src/trader/adapters/paper/venue.py`, paper.db migration `0002_paper.sql`). That is a hard CODE dependency.
- **Phase 13 parts that do not need PR41:** the BT17 fresh-connection latency probe and stream-lag measurement,
  the BT19 FillCalibrator math, the BT21 PaperEvidence and PaperGate math, the informational readiness
  computation, and the BT22 zero-non-GET transport-spy test scaffold.
- **The PAPER 7-day soak is NOT a Phase 13 requirement.** See section 6. No CALENDAR item gates the Phase 13 exit.

---------------------------------------------------------------------------------------------------

## 2. Components already on origin/main (MERGED; not blockers)

| Needed by | Component | Path on main |
|---|---|---|
| BT1 | canonical JSON encoder (BR B1 / P4 R2) | `src/trader_domain/canonical_json.py` |
| BT0, BT12 | Phase 4 risk engine complete (merged via PR9, HANDOFF summary) | `src/trader_domain/risk_evaluate.py`, `risk_sizing.py`, `risk_limits.py` |
| BT12 (H-5) | `liquidity_input_admissible`, `authority_admissible`, `LiquiditySource.LIQUIDITY_PROXY`, `AuthorityKind.LAB_ASSUMED_ARMED` | `src/trader_domain/risk_inputs.py:1767-1799`, `risk_intent.py:217-225`, used at `risk_evaluate.py:1517,1582,1693` |
| BT12 (P4) | `bracket_admissible` | `src/trader_domain/risk_inputs.py:843` |
| BT12 (H-1, first part) | reservation ledger | `src/trader_domain/risk_reservations.py` (its docstring: "the first part of H-1"; virtual settlement still open) |
| BT12 (H-1) | EPHEMERAL VirtualAccount genesis and projections | `src/trader_domain/virtual_account.py` (no fills, funding or settlement: "P5/P13") |
| BT12 (H-3, partial) | Phase 10 L0 kernels | `plan_eval.py`, `plan_vocab.py`, `arming.py`, `regime_v1.py`, `scan_features.py`, `scan_rank.py`, `surge.py`, `btc_state.py`, `manage_eval.py`, `manage_vocab.py` under `src/trader_domain/` |
| BT8, BT13, BT21 (LE0) | `promo.*` class H, AI NEVER, human rows only; `learn.`, `lab.`, `paper.`, `sim.` class H | `src/trader/config/registry.py:253-270` |
| BT5 | HttpTransport (Phase 2) | `src/trader/adapters/base/transport/` |
| BT17 | exchange clock and offset estimator | `src/trader_domain/clock.py`, `clock_service.py` |
| BT9, BT10 | order book and liquidation rows | `src/trader_domain/order_book.py`, `venue_liquidation.py` |
| BT18 (paper config) | paper config and paper.* deferred keys | `src/trader_domain/paper_config.py`; `src/trader/config/deferred.py:193-198` |
| ctl | read-only core.sock health/market service | `src/trader/sys/service/server.py` (NOT the E17 AdminApi) |
| lab package skeleton | `trader_lab` (docstring names Phase 12) | `src/trader_lab/__init__.py` |

Data: Stage 1 and Stage 2 archive downloads were approved on 2026-10-15 (readme-answers row "Archive downloads
approved", line 153 of the file). Stage 1 started on the router with `.cache/archive/mirror.py`. The current
download state on the router is UNVERIFIED (no router contact in this run).

---------------------------------------------------------------------------------------------------

## 3. Phase 12 code in PR28 (now Claude's)

PR28 holds these Phase 12 files (`git diff --stat origin/main...origin/codex/p11-position-management`):

| Task | Files in PR28 | State (PR28 body and HANDOFF line 76) |
|---|---|---|
| BT0 (part) | `tests/architecture/rules/scope.py` (`PHASE_12_PACKAGES = {trader.labdata}`), `test_tripwires.py`, `pyproject.toml` + `contracts.py` contract AR-P-12-LABDATA | Partial. Missing: PHASE_13_PACKAGES, AR-D-01-L0-NONUMPY, AR-P-12-LAB-NONET, AR-P-12-LAB-EXACT, AR-P-12-SIM, AR-P-13-SHADOW, `tests/architecture/test_lab_static.py` (LAB-1/3/5/6), the ARCHITECTURE.md AR-P-12/AR-P-13/AR-S-21/AR-S-22 edits, the re-target of the Deferred row `contracts.py:678` |
| BT1 | `src/trader_domain/replay_events.py`, `data_manifest.py`, `lab_rng.py`, `lab_records.py` (RunSeal), `lab_spec.py`, `lab_vocab.py`; `tests/unit/lab/` | Code present; focused cases recorded, no fresh full gate |
| BT2 | `src/trader_domain/bar_chunk.py`, `src/trader/adapters/binance/archive_paths.py`, `parse_archive.py`; tests | Code present; same |
| BT3 | `src/trader/labdata/tape_import.py` (+`__init__.py`); `tests/unit/lab/test_tape_import.py` | 66 distinct component cases (PR28 body) |
| BT6 (part) | `src/trader/labdata/universe.py` (read-only lookup over a supplied manifest) | 27 distinct cases; original RED kept. Missing: `rest_backfill.py`, `sync.py`, epoch construction, `lab_universe_epoch` store rows, MarketClient reads |
| BT7 | `src/trader_domain/lab_splits.py`, `lab_stats.py`; `test_stats_golden.py`, `test_splits.py`, `test_stats_properties.py` | 58 distinct qualified cases (HANDOFF :17, :76), not a fresh 58 |
| BT9 (part) | `src/trader_domain/cost_model.py`, `latency_model.py`; `test_cost.py`, `test_latency.py` | 40 PASS. Missing: `src/trader/labdata/cost_table.py`, `lab_cost_table` rows, keys |

Open across all of it (PR28 body): config key registration, store, ARM, thorough, mutations, full gates,
integrated review. No BT4, BT5, BT8, BT10-BT22 source exists anywhere.

Import check: every PR28 lab module imports only `trader_domain` (and `trader.adapters.binance` for the parser).
`lab_stats.py`, `cost_model.py`, `latency_model.py` and `labdata/universe.py` import `trader_domain.learn_stats`
and `learn_records` (LE1/LE2). So PR28's Phase 12 code needs PR44 (Claude) first. **It needs nothing from ROOT.**

Merge facts (git merge-tree):
- PR28 vs main: conflicts in `docs/HANDOFF.md` and `tests/architecture/test_tripwires.py`.
- PR44 vs PR28: add/add conflicts in `src/trader_domain/lab_vocab.py`, `learn_adapt.py`, `learn_records.py`,
  `learn_seq.py` and four `tests/unit/learn/` files. PR44's `lab_vocab.py` is about 88 lines shorter than
  PR28's. Porting the lab code onto PR44 needs the union of the two `lab_vocab.py` versions.
- PR28 vs PR41: conflicts in `pyproject.toml` and `tests/architecture/test_tripwires.py`.

---------------------------------------------------------------------------------------------------

## 4. Phase 12 items, classified (PLAN section 6)

| Id | What | Where (plan) | Dependencies, classified | Blocked now? |
|---|---|---|---|---|
| P12-BT0 | Finish guardrails: contracts NONUMPY, LAB-NONET, LAB-EXACT, LABDATA, SIM, P13-SHADOW (NOT_YET_ENFORCED rows for absent packages); `test_lab_static.py`; ARCHITECTURE AR-R-02(e), AR-P-12/13 rows (void OBSERVE, SHADOW, `paper_soak_days`), AR-S-21/22 rows | PLAN:752-779 | "after P4 committed and the brain merge": MERGED/FORMAL-ONLY. Collision only: PR20/PR41 also edit `pyproject.toml`, `contracts.py`, `scope.py`, `test_tripwires.py`, `docs/ARCHITECTURE.md` (PR41 edits the AR-S-21 row) | No (collision to manage) |
| P12-BT1 | L0 lab vocabulary | PLAN:781-801; PR28 | canonical_json MERGED; LE vocab via PR44 (Claude) | No |
| P12-BT2 | chunk codec, archive paths and parser | PLAN:803-821; PR28 | BT1 | No |
| P12-BT3 | tape import | PLAN:823-839; PR28 | BT2; key `lab.tape.silence_alarm_s` to register | No |
| P12-BT4 | product tape recorder in core (RecorderSink, hub wiring, D19 `!forceOrder@arr` on `/market`, 5m statistics with `first_seen_ns`, depth rotation, daily exchangeInfo) | PLAN:841-870 | CODE: D19 stream kinds = Phase 10 OP4 (Claude, `.cache/p10-design/PLAN.md` OP4; not on main: `market_ports.py:311` still counts aggTrade/forceOrder as unknown). Hub wiring in `src/trader/sys/service/app.py` collides with PR31 (Claude). Overlaps OP5 TapeWriter, which needs P5 E11 RateGovernor (CODE, ROOT, not built) - BT4 must keep its own weight governor and not wait for OP5. Router run: core on the router (LX L11) MERGED per HANDOFF summary; actual runtime state UNVERIFIED. Note PLAN:846/849 corrected by lane D F11 (PLAN:1574): one fstream `/market` subscription suffices | Partly (needs OP4) |
| P12-BT5 | import plan, fetch, verify; `HttpTransport.fetch_to_file`; `lab import plan/fetch/verify` ctl; SCOPE-URL grant | PLAN:872-903 | Transport MERGED. Stage 1/2 download approval DONE 2026-10-15 (readme row 153). Router already mirrors with `mirror.py`; BT5 must read those zips or refetch (design point, UNVERIFIED which) | No |
| P12-BT6 | rest of universe: epochs, `rest_backfill.py`, `sync.py`, `lab_universe_epoch` rows, Binance `fetch_funding_history` / `fetch_index_price_klines` | PLAN:905-927; PR28 part | BT5. CODE: `fetch_mark_price_klines` belongs to P5 E15 and exists only in PR41 (`src/trader/adapters/binance/market_client.py:424` there) - reuse after PR41 merges, never duplicate. The two other reads can be added now but edit the same `market_client.py` as PR41 (collision). Store rows need E4 (CODE, ROOT) | Partly |
| P12-BT7 | statistics kernel and splits | PLAN:929-955; PR28 | LE1 `learn_stats` = PR44 (Claude, open) | No (after PR44) |
| P12-BT8 | trial ledger, experiments, jobs, bundle ingest; store migration; `trader_lab` `__main__`/`job`/`bundle`/`pool`; supervisor start under uid `lab` | PLAN:957-988 | CODE: P5 E4 store framework (`src/trader/store/migrate.py`, `migrations/0001_core.sql`, `repos/base.py`, `writer_thread.py`) - ROOT, in PR20 and PR41, active, not on main. CODE: router image supervisor for per-job start (H-10) = `deploy/router/supervisor.py` in PR25 - ROOT, listed active. LE0 MERGED (`registry.py:253`). The lab-side bundle/seal/pool code and the ledger chain logic over an injected sink do not need E4 | Partly |
| P12-BT9 | rest of cost/latency: `src/trader/labdata/cost_table.py`, `lab_cost_table` rows, `lab.slip/cost/latency.*` keys | PLAN:990-1018; PR28 part | "P5 E14 pre-trade estimate": no cost estimate exists in PR20/PR41, so PR28's `cost_model.py` landed first and owns the file (PLAN:341); E14 must reuse it. FORMAL-ONLY for us. CODE (own): BT4 recorder formats. Store rows: E4 (CODE, ROOT) | Partly |
| P12-BT10 | FM2 in VenueCore (H-6 amendments) + `src/trader_domain/fill_model.py` + `src/trader_lab/lab_venue.py` | PLAN:1020-1053 | CODE: `src/trader_domain/venue_core.py` (P5 E10, 1342 lines in PR41, PR41 adds 394 lines over PR20) - ROOT, PR20/PR41, active. The plan itself says BT10 edits `venue_core.py` "after E10/E15 land, and the P5 owner reviews" (PLAN:581). `fill_model.py` tier sources and Rule A can be written as pure L0 now; the VenueCore wiring waits | Yes (main part) |
| P12-BT11 | replay loop, ReplayMarketFacts, archive reader, leakage canaries | PLAN:1055-1077 | BT3, BT6 (own). The replay loop, clock and facts need no venue. CODE: canaries that fill orders need BT10 (=> venue_core, ROOT) | Partly |
| P12-BT12 | BacktestRunner, same decision code, Mode R and Mode B | PLAN:1079-1106; ROADMAP:419 | P4 complete MERGED. H-5 MERGED. H-1 reservations MERGED; virtual settlement of fills/funding: CODE, ROOT (`paper_financial.py`, `paper_cash.py`, `paper_money.py` in PR41) or a new L0 piece (UNVERIFIED which the P4/P5 owners intend). H-2 `exec_plan.plan_protection` / `plan_dispatch` / `cap_price` (`src/trader_domain/exec_plan.py:568,675,196` in PR41): CODE, ROOT, active. VenueCore via BT10: CODE, ROOT. H-3 `intent_of_plan` and `rule_specs.py`: CODE, Claude's own Phase 10 OP6 (not written; `plan_eval.py:74-75` says it comes with OP6). FAST budget: PR45 OP2 (Claude, open). "E11-E14" otherwise FORMAL-ONLY: BT12 must NOT import ExecEngine, Guard or OMS (PLAN:1106) | Yes |
| P12-BT13 | validation pipeline, Monte Carlo, benchmarks, crash suite, `lab_gate.py`, report builder | PLAN:1108-1142 | BT7 (own). `lab_gate.evaluate` and Monte Carlo over a supplied episode series need nothing else. CODE: end-to-end goldens (T162 Donchian) need BT12. Crash-day selector needs the normalised archive (router data, see USER-ACT) | Partly |
| P12-BT14 | SIMULATION rung: real ExecEngine, Guard, OMS, Recon on SimExchange; parity with the lab replay | PLAN:1144-1161 | CODE: SimExchange `src/trader/adapters/sim/exchange.py` (PR20/PR41, ROOT, active). CODE: ExecEngine (E11), Guard jobs (E12), Recon service (E13), E19 campaigns - ROOT, NOT built on any branch (PR41 has `oms.py`, `dispatch.py`, `rate.py`, `recon_model.py`, empty `src/trader/recon/__init__.py`, no `execution/engine.py`; HANDOFF :27 lists "Engine/Guard/Recon" as remaining). Plus BT12 | Yes |
| P12-BT15 | replay-screen API, `lab.run/report/jobs` AdminApi verbs, M§57 `run_backtest`/`run_simulation`/`get_job_result` on tool.sock, M§36 pointers | PLAN:1163-1174 | CODE: AdminApi on core.sock (P5 E17) and tool.sock (P5 E18) - ROOT, not built on any branch (`tool.sock` appears nowhere in src). `replay_screen.py`/`reports.py` logic needs BT8 + BT13 (own) | Yes (verbs) |
| P12-BT16 | acceptance workload, report, Phase 12 exit keys; real-data runs with seals | PLAN:1176-1217; ROADMAP:423 | Every earlier BT. "OP-V (M§84 order)" = FORMAL-ONLY. CODE: `shell_equivalence` needs BT12, `sim_parity` needs BT14 (=> ROOT E11-E13, E19). CODE: cross-venue confirmation (AMENDMENT 1 :1532) needs MV27 (`.cache/mv-design/PLAN.md:1846`, slot "after BT-10 and BT-12, before BT-16", no owner on the HANDOFF board) and KR22 (`.cache/kr-design/PLAN.md:927`); FV26 adds `product_scope` (ROADMAP:144). USER-ACT: native router sample for `rerun_hash_equal` and Q5 router-reproduced seals | Yes |

Hardening BH1-BH7 and BH-fix (PLAN:1360-1376, ROADMAP:435-442) cover both phases. They run after BT22. BH2
needs a native router run of the golden seals (USER-ACT / deploy). BH4 and BH6 attack PaperBroker (CODE via
BT18 => PR41).

---------------------------------------------------------------------------------------------------

## 5. Phase 13 items, classified

Which Phase 13 items need ROOT's E15 PaperVenue (PR41)?

| Id | What | Where (plan) | Needs PR41? | Dependencies, classified | Blocked now? |
|---|---|---|---|---|---|
| P13-BT17a | fresh-connection latency probe `src/trader/sys/latency_probe.py` (GET `/fapi/v1/time` on a new TLS connection every 300 s; connect/tls/ttfb) + additive TransportSettings flag | PLAN:1219-1234 | **No** | Transport MERGED. "Phase 12 accepted" = FORMAL-ONLY. Router measurement needs the code deployed on the router (USER-ACT/deploy, UNVERIFIED path) | No |
| P13-BT17b | stream-lag measurement (E against offset-corrected receive time) for bookTicker, aggTrade, markPrice | PLAN:1225-1229 | **No** | clock offset MERGED. aggTrade stream kind = OP4 D19 (CODE, Claude own Phase 10) | Partly (aggTrade part) |
| P13-BT17c | depth@100ms and aggTrade subscriptions for every symbol with a paper working order or position (HO13-03) | PLAN:1223 | **Yes** (needs the set of paper orders/positions) | CODE: PaperVenue state `src/trader/adapters/paper/state.py`, `venue.py` (PR41, ROOT, active). Can be coded against an L0 port now; the wiring waits | Partly |
| P13-BT18 | PaperBroker = PaperVenue v2: FM2 at T2, queue on live prints (nq), BASE/STRESS fills, whole-margin liquidation, exact funding, MEASURED_WRITE_PATH latency, FillAudit rows, v2 columns of `paper_fill`, gap_replay, SCOPE-LATER "class PaperBroker" | PLAN:1236-1259 | **Yes** | CODE: `src/trader/adapters/paper/{venue,gap_replay,state,market,wire,settings}.py`, `src/trader/store/migrations/0002_paper.sql`, `repos/paper.py` (PR41, ROOT, active). CODE: BT10 FM2 (=> venue_core, ROOT). Own: BT17 | Yes |
| P13-BT19a | FillCalibrator math (bucket, residual, UCB95 haircut, CUSUM k 2 bps ARL0 600, L8 lowering rules, labels) as pure code | PLAN:1261-1278 | **No** | LE1 `learn_stats` (PR44, Claude) | No (after PR44) |
| P13-BT19b | calibration on real paper fills; `learn_realism` extension of LE4 RealismAudit | PLAN:1263 | **Yes** | CODE: BT18. CODE: LE4 (Phase 14, Claude own) which itself needs paper.db and the P5 outbox trade-closed kind (`.cache/learning-design/PLAN.md:1054-1107`; ROOT PR41 paper.db, E11 outbox) | Yes |
| P13-BT20 | Shadow engine (LE9): SH-1..SH-5, thinning, HYPOTHETICAL rows, tables `shadow_run`/`shadow_obs` | PLAN:1280-1291; LE9 `.cache/learning-design/PLAN.md:1272-1301` | Indirect | CODE: BT18 (twin re-marking), FM2 (BT10 => venue_core, ROOT), store (E4, ROOT). CODE: LE5 (Phase 14, Claude own) which needs P5 `trade_intent` table and AdminApi E17 (ROOT). Precondition: router benchmark P3; per-core speed settled by P10 AMENDMENT 1 (lane D F01, PLAN:1545); nice/SCHED_IDLE still UNVERIFIED (F27, PLAN:1555) => USER-ACT router run | Yes |
| P13-BT21a | PaperEvidence and PaperGate math (episodes, n_eff, e-process at 2x stress, e-LOND, BACKTEST_INCONSISTENT z) | PLAN:1293-1336 | **No** | LE0 MERGED; LE1 = PR44 (Claude) | No (after PR44) |
| P13-BT21b | GoLiveReadiness record as an informational page | PLAN:1303-1312 as amended by AMENDMENT 1 :1526-1529 | **No** for the computation | Not a lock any more. Inputs (paper days, fills) come from paper.db (PR41) at run time | No (computation) |
| P13-BT21c | live.go precondition hook, AdminApi verbs `paper.report`, `paper.gate.status`, `golive.readiness`, `live.ladder.proposal` | PLAN:1297-1298 | No (but ROOT) | CODE: P5 E16 LiveGate/live.go and E17 AdminApi - ROOT, not built. Ladder became automatic and part of the single GO LIVE (P5 AMENDMENT 3, `.cache/p5-design/PLAN.md:2086-2094`; P12 AMENDMENT 1 :1531); the BT21 "proposal" text is stale; the owner of the automatic step-up code is UNVERIFIED (P5 E16 or the safe-box guard ladder) | Yes |
| P13-BT22 | `tests/security/test_paper_zero_writes.py`, `tests/integration/paper/test_separation.py`, pump catch-rate report completeness, `docs/evidence/phase-13/report.md`, 24-hour VIRTUAL-clock paper session with faults and restarts, exit keys | PLAN:1337-1356 | **Yes** for the full session | The transport-spy scaffold needs no PR41. The paper session needs BT18 (=> PR41). Catch-rate report needs Phase 10 OP14 (Claude own). USER-ACT: the user opens the Lab and Validation pages (Phase 17 portal pages, Claude own) and records `user_approval` | Yes (full) |

Not needing PR41 at all: BT17a, BT17b (minus aggTrade until OP4), BT19a, BT21a, BT21b, the BT22 spy scaffold.
Needing PR41 (or its E10/E4 contents): BT17c wiring, BT18, BT19b, BT20, BT22 full session, and BH4/BH6.

---------------------------------------------------------------------------------------------------

## 6. Is the PAPER 7-day soak a Phase 13 requirement? No.

- `docs/ARCHITECTURE.md:363` (AR-P-13) still says `paper_soak_days` = 7. That value is void.
- `docs/spec/RULES-PRECEDENCE.md:21` voids "Soak requirements (24 h, 48 h, 7-day)" as product rules.
- PLAN C15 (:231-239): "AR-P-13 `paper_soak_days = 7` is void (RULES-PRECEDENCE.md:21)".
- PLAN AMENDMENT 1 (:1526) and readme-answers row "Live from the first day" (2026-10-15): no minimum paper
  period, no waiting days before GO LIVE. Paper runs beside live as comparison data, never as a gate.
- BT0 (:773) removes `paper_soak_days` from the AR-P-13 row. BT22 (:1352) has the exit key "the void soak absent".
- The 30-day readiness record (Q14) was overridden by the user; readiness is informational (:1529; ROADMAP:433).
- The per-lineage PAPER forward gate (100 trades, n_eff 80, 14 days, 2 regimes; PLAN:559-566) is a promotion
  gate that Phase 16 (LE13) consumes. It is not a Phase 13 exit.
- BT22's 24-hour paper session runs on a virtual clock (:1353). It needs no wall time.

So Phase 13 has **no CALENDAR blocker**. Phase 12 has none either. Real-data runs need router compute time
(Stage 1 normalising about 3.5-7 h on 3 workers, PLAN:1394), which is runtime, not a soak.

---------------------------------------------------------------------------------------------------

## 7. Collisions with active work (not dependencies, but they decide ordering)

| File | Who else edits it | Effect |
|---|---|---|
| `pyproject.toml`, `tests/architecture/rules/contracts.py`, `scope.py`, `test_tripwires.py` | PR20, PR41 (ROOT); PR28 | BT0 contract rows conflict; merge-tree already shows PR28 vs PR41 conflicts |
| `docs/ARCHITECTURE.md` (AR-S-21 row) | PR20, PR41 | BT0 row edits must be rebased after PR41 |
| `src/trader/config/keys.py`, `deferred.py` | PR20, PR41 (paper.* keys move out of deferred in E15), PR31 (Claude) | BT17/BT18 paper.* keys and the new PHASE_EXIT_NAMES |
| `src/trader/adapters/binance/market_client.py` | PR41 (`fetch_mark_price_klines`) | BT6 additive reads |
| `src/trader_domain/venue_core.py` | PR20, PR41 | BT10 H-6 amendments |
| `src/trader/adapters/paper/*`, `src/trader/store/migrations/*` | PR41 | BT18, BT8 migration numbering |
| `src/trader/sys/service/app.py` | PR31 (Claude) | BT4 recorder wiring |
| `src/trader_domain/lab_vocab.py`, `learn_*.py` | PR44 vs PR28 (add/add) | port PR28 lab code onto PR44 |

---------------------------------------------------------------------------------------------------

## 8. Exit criteria

### 8.1 What exists today
- `docs/ARCHITECTURE.md:320` AR-P-00: exit keys are `phase.<nn>.exit.<name>` plus `regression_green`,
  `docs_updated`, `user_approval`.
- `docs/ARCHITECTURE.md:362` AR-P-12: components `LabWorker`, Strategy Spec format, fill model; tests known
  answers, rerun hash, look-ahead probe, `LEAKY_REPLAY` excluded; key `leakage_flags` = 0.
- `docs/ARCHITECTURE.md:363` AR-P-13: `PaperBroker`; books OBSERVE, PAPER, SHADOW (OBSERVE and SHADOW void per
  RULES-PRECEDENCE:13); transport allow-list spy; keys `shadow_order_creating_requests` = 0,
  `shadow_non_allowlisted_requests` = 0, `paper_soak_days` = 7 (void).
- `src/trader/config/keys.py:133-147`: PHASE_EXIT_NAMES defines only phases 1 and 4.
- Plan acceptance: BT16 exit keys PLAN:1204-1213; BT22 exit keys PLAN:1344-1352; hardening PLAN:1360-1376
  (every M12 and M13 mutant re-run, zero survivors).

### 8.2 Proposed exit names (code in `keys.py`, same pattern as phases 1 and 4)

```python
PHASE_12_EXIT_NAMES: Final = (
    "leakage_flags",              # = 0 (AR-P-12, BT11 goldens)
    "rerun_hash_equal",           # x86_64 and a native router sample
    "shell_equivalence",          # BT12 core shell == lab shell hashes
    "sim_parity",                 # BT14, faults off, byte-equal to lab replay
    "survivorship_gap",           # <= 0.02 (lab.universe.coverage_gap_max)
    "trials_without_ledger_row",  # = 0
    "crash_suite_complete",
    "candidate_reports_complete", # T162, SL-C1..C6, 211-card parse report
    "mutation_survivors",         # = 0, M12 list incl. BH re-run
)
PHASE_13_EXIT_NAMES: Final = (
    "paper_non_get_requests",          # = 0
    "shadow_order_creating_requests",  # = 0 (kept from AR-P-13)
    "paper_to_account_paths",          # = 0
    "twin_collisions",                 # = 0
    "gap_replay_goldens",
    "calibration_labels_present",
    "readiness_computed",              # informational, not a lock
    "void_soak_absent",                # paper_soak_days not registered
    "mutation_survivors",              # = 0, M13 list incl. BH re-run
)
# each phase also gets COMMON_EXIT_NAMES (regression_green, docs_updated, user_approval)
```

Keys that need ROOT components before they can ever be true: `shell_equivalence` (BT12 => venue_core,
exec_plan), `sim_parity` (BT14 => ExecEngine, Guard, OMS, Recon, E19), `paper_non_get_requests` over a real
paper session and `gap_replay_goldens` (BT18 => PR41). So neither phase's formal exit can pass now. The rest
can be built and proven now.

---------------------------------------------------------------------------------------------------

## 9. User acts

- None blocks coding now.
- Stage 1/2 archive downloads: already approved (readme row 153). Router state UNVERIFIED.
- Deploying lab code to the router for native seal reruns (`rerun_hash_equal`, Q5, BH2) and the BT17 probe:
  an image or container step on the router (his act, LX D3 per-deploy yes). UNVERIFIED whether a file deploy
  through `sync_state.py deploy` can carry product code instead.
- The P3 router benchmark kit (nice/SCHED_IDLE) before BT20 and production lab jobs.
- `user_approval` rows for the Phase 12 and Phase 13 exits; the BT22 check of the Lab and Validation pages.
- No paid step. No sign-in.

---------------------------------------------------------------------------------------------------

## 10. Proposed slices (each a narrow PR off main; PR28 itself is never rewritten)

1. **Merge PR44 first** (LE1/LE2, Claude). Everything below imports `learn_stats`/`learn_records`.
2. **P12-foundations PR:** port BT1, BT2, BT3, BT7 and the BT9 core and the BT6 lookup from PR28 onto main+PR44
   (union `lab_vocab.py`), register their `lab.*` keys, plus the full BT0 guardrails. Mutations, full gate, ARM.
3. **P12-data PR:** BT5 importer and `fetch_to_file`, then BT6 epochs/backfill/sync (leave
   `fetch_mark_price_klines` to PR41), then BT4 after OP4 D19 lands (Claude Phase 10).
4. **P12-lab-core PR:** BT11 replay loop/facts/reader (no venue), BT13 `lab_gate` + Monte Carlo + validation over
   supplied series, the BT8 lab-side bundle/seal/pool and ledger chain over an injected sink.
5. **P13-independent PR:** BT17a/b probe and stream lag, BT19a FillCalibrator math, BT21a PaperEvidence/PaperGate
   math, BT21b readiness computation, BT22 transport-spy scaffold; register PHASE_12/13 exit names.
6. **Waits for ROOT components (record each in HANDOFF by name):** BT10 and BT12 (venue_core.py, exec_plan.py),
   BT8 store (E4 migrate/repos), BT8 job start (PR25 supervisor), BT14 (SimExchange + ExecEngine/Guard/OMS/Recon
   + E19), BT15 verbs (E17 AdminApi, E18 tool.sock), BT18-BT20 and BT22 session (PR41 PaperVenue, paper.db),
   BT21c (E16 live.go, E17).
7. **Waits for Claude-owned work in other phases:** OP4 D19 (BT4, BT17b), OP6 `intent_of_plan`/`rule_specs`
   (BT12), PR45 OP2 FAST budget (BT12), LE4/LE5 (BT19b, BT20), MV27/KR22/FV26 (BT16 cross-venue and product
   scope; MV27 has no owner on the board), Phase 17 Lab/Validation pages (BT22 acceptance).

## 11. Said plainly

- Phase 12 and Phase 13 cannot be closed fully today. The blocker is real code that ROOT has not merged
  (venue_core, exec_plan, store, PaperVenue) or not built yet (ExecEngine, Guard, Recon, AdminApi, tool.sock,
  LiveGate, campaigns).
- About half of Phase 12 and a quarter of Phase 13 can be finished and proven now.
- Nothing here needs waiting days. There is no paper soak.
- UNVERIFIED in this run: router archive state, router deploy path for lab code, the P3 benchmark result, who
  owns the automatic ladder step-up code, MV27 owner.
