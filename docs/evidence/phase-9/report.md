# Phase 9: multi-AI routing and ensemble — acceptance report

Status: **OPEN**, not accepted and not complete. Nothing in this report is a phase-acceptance,
merge-readiness or GREEN claim. Owner: the `docs/HANDOFF.md` work-board row "Phase 9 multi-AI
routing and ensemble" (origin/main `d8243a266`, `docs/HANDOFF.md:2057`): Claude 85437152 agent
lane p9 / win-naji, resumed 2026-11-12 under decision PARALLEL-PHASES-7-20-20261112, continuing
Codex's `codex/p9-ensemble` (PR #31, DRAFT). Phase 9 acceptance follows the full acceptance of
Phases 5 and 6 and the exits of Phases 7 and 8 (M§84, `docs/spec/master-prompt.md:256`).

Evidence rule: NO-WINDOWS-TESTS-20261112 (`docs/spec/readme-answers.md` on origin/main;
`AGENTS.md:687` on origin/main, lesson 82). No Windows or host run is evidence here. Every test
of the lane composition is **UNRUN-PENDING-LINUX**: no coordinator Linux receipt exists for any
lane test (lane record `.cache/claude-85437152/lanes-20261112/results/p9.json`, entries
`integrate:p09:r1`, `integrate:p09:r2`, `plan:p09:r3`; read for this report at SHA256
`e4efb3007c4b90e66adfb9a5ca3093012f5145f417a3afdc5acaa6e2800f10cf`). Windows runs that the
lane record or commit messages mention are not cited as results.

## Scope

- Master prompt phase 9 (M§84 "9 multi-AI routing and ensemble"): M§3 to M§11
  (`docs/spec/master-prompt.md:12-38`) and M§16, M§17 (`docs/spec/master-prompt.md:51-56`).
- `docs/ARCHITECTURE.md:359`, row AR-P-09: deliverables `Router`, `Budget`, `ProvMgr`, AAL,
  ensemble modes, `ProvPerf` recording, first GOVERN cycle; tests AAL outage scenarios, no
  decision under AI_NONE, coalescing, TTL; metrics `aal_scenarios_pass` = all,
  `invented_decisions` = 0.
- Brain plan `.cache/brain-design/PLAN.md`: B4 (`:770-812`), B8 (`:1007-1057`), B9
  (`:1059-1094`), the hardening mutation list (`:1383-1393`).
- BRAIN AMENDMENT 2026-10-26, BR-REF-20261026-1..7 and its acceptance additions
  (`.cache/brain-design/PLAN.md:1750-1821`).
- External-component obligations allocated to phase 9: EXTERNAL-COMPONENTS-20261107
  (`.cache/brain-design/PLAN.md:1842`, `.cache/ROADMAP.md:728`), AGENT-ENGINE-REFERENCES-20261108
  (`.cache/brain-design/PLAN.md:1848-1850`, `.cache/ROADMAP.md:775-778`) and the
  COMPONENT-PHASE-EXIT-20261108 checklist (`.cache/brain-design/PLAN.md:1852-1862`).

## Source identity

- origin/main `d8243a266400b89af3eb83dbeb48189ebd9e82ab` (re-anchored; the first version of this
  report used `6b5d9a35e`, and between the two only `AGENTS.md` (+2, line 687 unchanged),
  `docs/HANDOFF.md` and `docs/spec/mistakes-ledger.md` changed). The lane base is
  `8e709fbb4537e9b49193ec1258cde959422e87a1`; `git diff --stat 8e709fbb4 origin/main -- src tests`
  is empty, so every "main" line number below is also the lane-base line number.
- Lane head `d7ba4fbbc91a09e71f939242c710a4751ee8ca18` (`origin/claude/p09-lane`). It changes 14
  files against main: `src/trader/agent/brain/{debate,discussion,labels,scores}.py` (new),
  `src/trader_domain/brain_ensemble.py`, `src/trader_domain/brain_outputs.py`,
  `tests/unit/brain/data/brain.advisor.v1.schema.json`, `tests/unit/brain/test_outputs.py` and six
  new test files. Every other file has the same line numbers on main and on the lane.
- `codex/p9-ensemble` (PR #31) differs from main only by `14e012367` (`docs/HANDOFF.md`, +3/-2):
  its code is already on main (three-dot diff `origin/main...origin/codex/p9-ensemble`). Its
  preserved `sync-wip/win-naji/codex/p9-ensemble` ref is untouched; a line-by-line comparison with
  main's later brain wire/invocation code has not been made.
- Historical board facts, not re-qualified for the lane composition: PR #31 source `ffdb405c` +
  repair `2e229bd4`, 38 PASS, review CLOSED0 (`docs/HANDOFF.md:2057`); B8 role-card candidate
  reuse (`docs/HANDOFF.md:2058`); bounded logical worker identity, review CLOSED0
  (`docs/HANDOFF.md:2059`). These three rows are byte-identical to lines 2020-2022 of `6b5d9a35e`.

### File release and remaining leases

Root's ANSWER 2026-11-12 18:51 UTC (commit `ecb2415e5`, `docs/HANDOFF.md:85` on origin/main)
RELEASED `src/trader/agent/brain/` and `src/trader/sys/service/brain_*.py` to Claude's P7/8/9
lanes. It keeps `app.py` and the other 5/6 service composition out of the release, freezes the
P6-R8 invocation producer and ABI, and HOLDs `src/trader/config/keys.py` (with the image/role
inputs): a change to a held file goes only as exact additive hunks in lane evidence, which Root
integrates. Claude's ANSWER 18:56 UTC (commit `bc387cdd0`, `docs/HANDOFF.md:83`) accepted it with
one writer per file: the Phase 9 lane writes `src/trader/agent/brain/**`, and the Phase 7 lane
writes `src/trader/sys/service/brain_*.py`, additively only. Both commits are ancestors of
origin/main. They are older than this report's first commit `113ea19e0` (19:05 UTC), so the first
version was already out of date when it blamed these files.

Measured on origin/main `d8243a266` and the Codex heads `codex/p5-native-contract-price`
`fcb8ab0b1` and `codex/p5-store-health` `13884aa10`. "Three-dot" is the `AGENTS.md` parallel-work
check `git diff --name-only origin/main...<head>`; git reports three merge bases and uses
`3283c6056`. "Blob" compares the file's blob id on main and on each head. "The coordinator's
open-branch list" is the workflow's list of files changed on other owners' open branches
(three-dot per branch, taken 2026-11-12 before this round).

| File(s) | State for the Phase 9 lane | On the two Codex heads |
|---|---|---|
| `src/trader/agent/brain/**`: `runtime.py`, `journal.py`, `cycle.py`, `budget.py`, `settings.py`, `pool.py`, `pack.py`, `routing.py`, `providers_state.py`, `accounts.py`, `check.py`, `prompts.py`, and the lane's `labels.py`, `scores.py`, `discussion.py`, `debate.py` | **RELEASED**; the Phase 9 lane is the one writer | Three-dot lists 10 of these files (`accounts`, `budget`, `cycle`, `journal`, `pack`, `pool`, `providers_state`, `routing`, `runtime`, `settings`); every blob under `src/trader/agent/brain/` equals main's on both heads |
| `src/trader/sys/service/brain_*.py` | **RELEASED**; the Phase 7 lane is the writer (additive); the Phase 9 lane supplies consumers in `brain/**` | All 12 are listed by three-dot. `brain_account_operation.py`, `brain_admin.py` and `brain_installation.py` differ from main, and both heads hold the blobs of merge base `8bc0a96ed`, so the later change is main's; the rest equal main's |
| `src/trader/sys/service/brain.py` (builds `BrainRuntime`, `:515-523`) | Not covered by the literal released pattern `brain_*.py` | Listed by three-dot; the blob equals main's |
| `src/trader_domain/brain_records.py`, `brain_work.py`, `brain_wire.py`, `brain_adminwire.py`; `src/trader/config/brain_keys.py` | **Not released**: outside both released paths | Listed by three-dot on both heads (and in the coordinator's open-branch list); the blobs are byte-identical to main's on both heads |
| `src/trader/config/keys.py` | **HOLD** by Root; additive hunks in lane evidence only | Changed on both heads (and on main since `8bc0a96ed`) |
| `src/trader/risk/inputs.py`, `src/trader/sys/service/operating_reader.py` | Not released (5/6 risk inputs) | `inputs.py` changed on both heads; `operating_reader.py` exists only on them |
| `src/trader_domain/brain_ids.py` | Not named in the release or the HOLD list | On no open branch in the coordinator's open-branch list |

### Lane slices

| Slice | Branch | Slice commits | Lane merge | Files | Review (lane record) |
|---|---|---|---|---|---|
| r1a outcome labels (B8) | `claude/p09-outcome-labels-r1a` | `b1e2d2491` | `2e0167f2d` | `labels.py`, `test_labels.py` | CLEAN (4 MINOR) |
| r1b score/weight books (B8) | `claude/p09-score-weight-books-r1b` | `a598af339`, fix `2e1348b51` | `0a83cd403` | `scores.py`, `test_scores.py` | FINDINGS (3 MAJOR), fixed, rereview CLEAN (4 MINOR) |
| r1c family voting units (B4, BR-REF-3) | `claude/p09-family-voting-units-r1c` | `6ce5cc86b` | `20823ac0a` | `brain_ensemble.py`, `test_ensemble_units.py` | CLEAN (3 MINOR) |
| r1d discussion material (B9) | `claude/p09-discussion-material-r1d` | `d39fe8b4d`, fix `60bb7ee84` | `4d99736c9` | `discussion.py`, `test_discussion_material.py` | FINDINGS (1 MAJOR), fixed, rereview CLEAN (4 MINOR) |
| r2b advisor critique fields (B9) | `claude/p09-advisor-critiques-r2b` | `806dd599a`, `8f29f6272` | `3bf36b1b7` | `brain_outputs.py`, advisor schema JSON, `test_advisor_critiques.py`, `test_outputs.py` | CLEAN (3 MINOR) |
| r2c debate engine kernel (B9) | `claude/p09-debate-engine-r2c` | `faaa142eb`, fix `46d0db0a6` | `d7ba4fbbc` | `debate.py`, `test_debate.py` | FINDINGS (1 BLOCKING, 1 MAJOR), fixed, rereview CLEAN (3 MINOR) |
| r2a read views (B8) | `claude/p09-read-views-r2a` | `7dcbad2c2`, fix `213b32604` | **not merged** | `readviews.py`, `test_readviews.py` | rereview FINDINGS (2 MAJOR, 2 MINOR) |
| r2d barrier/decision labels (B8/B9) | none pushed | none | none | none | stopped at contract preflight (see B9) |
| r3a AAL (AR-P-09) | `claude/p09-ai-availability-r3a` | in flight this round (head `20bcecc00`) | none | not mapped here | none |
| r3b CANDIDATE gate owner (B4/B9) | `claude/p09-candidate-gate-r3b` | in flight this round (head `493be7960`) | none | not mapped here | none |
| r3c ProvPerf projection (M§9) | `claude/p09-provider-performance-r3c` | in flight this round (head `8178b4bce`) | none | not mapped here | none |
| r3d this report | `claude/p09-phase-evidence-r3d` | `113ea19e0`, fix this commit | none | `docs/evidence/phase-9/report.md` | FINDINGS (2 MAJOR), fixed here |

r3a-r3c are pushed to origin (`git ls-remote` at this fix) but are not merged into the lane and
not mapped in this report; every row below is on lane head `d7ba4fbbc`. The
two open MAJOR findings on r2a (lane record `rereview:p09:r2:p09-read-views-r2a`): a DECISION can
be shown before it existed, and cycle ends after `as_of` are counted.

### Linux test status of the lane composition

The static pre-gate on lane head `d7ba4fbbc` was GREEN (static) with `--base 8e709fbb4`
(lane record `integrate:p09:r2`). Its affected set, none of it run on Linux:
`tests/architecture`, `tests/safebox/attestd/test_protocol.py`,
`tests/safebox/attestd/test_render.py`, `tests/safebox/attestd/test_spawn_profile.py`,
`tests/unit/brain`, `tests/unit/trigger/test_plan_vocab.py`. Because the lane changes
`brain_ensemble.py` and `brain_outputs.py`, every main test under `tests/unit/brain` must also run
again on this composition. Required: the x86 focused legs A and B on those six paths (each with a
source receipt from a detached frozen worktree), then the router legs.

## 1. Master prompt exit map

| Item | Code path (main ; lane) | Branch/commit | Tests | Linux | Blocker / state |
|---|---|---|---|---|---|
| M§3 provider abstraction | `ProviderId` `src/trader_domain/brain_catalog.py:42` (same on lane); `ProviderSpec` `src/trader_domain/brain_specs.py:186`; `SPECS` `:879-885` | main | `tests/unit/brain/test_specs.py` | UNRUN-PENDING-LINUX | `SPECS` holds claude_cli, agy_cli, codex_cli, grok_cli only; other providers belong to Phase 8 (B13/B14) |
| M§4 official mechanisms | `UNAVAILABLE_SENTENCE` `brain_catalog.py:139`; API-key adapters reserved `brain_catalog.py:161` | main | `tests/unit/brain/test_specs.py` | UNRUN-PENDING-LINUX | Provider sign-ins are Phases 6-8 and the user's acts |
| M§5 provider manager | enable rows `src/trader/config/keys.py:482-492`; recorded state `src/trader/agent/brain/providers_state.py`; fallback `RoleRouting.chain` main `brain_ensemble.py:804` ; lane `:807`; model per (provider, role) `src/trader/agent/brain/runtime.py:1318` | main | `test_ensemble.py`, lane `test_debate.py:398-440` | UNRUN-PENDING-LINUX | No provider health score exists in `src/` (searched); OPEN |
| M§6 roles and configurable assignment | `Role` `brain_catalog.py:77-88`; `DEFAULT_CHAINS` main `brain_ensemble.py:718-725` ; lane `:721-728` | main | `test_ensemble.py:551-569` | UNRUN-PENDING-LINUX | No `routing.<ROLE>` key is registered (`src/trader/config/brain_keys.py:113-161` registers none; that file is not released and is three-dot listed on both Codex heads); dashboard assignment OPEN (P17) |
| M§7 ensemble modes | DISCUSSION path only (pool, candidate gate, debate); no `ensemble.mode` key | main + lane | none for modes | UNRUN-PENDING-LINUX | SINGLE/MULTI switch OPEN (plan r3 remaining item, after r3b); "never trade on majority": quorum and risk veto, see B4 |
| M§8 router learns per task | weights `src/trader_domain/brain_weights.py:395` (n_eff floor 150, `:81`); books lane `src/trader/agent/brain/scores.py:652,775,781` | main; lane r1b | `test_weights.py`, lane `test_scores.py` | UNRUN-PENDING-LINUX | Not wired: no 00:30 UTC timer. The B8 composition is in `sys/service/brain_*.py` (`brain_cycle.py:1`, released; the Phase 7 lane writes it, additively) and the books are in released `brain/**`; per-task view r3c in flight |
| M§9 performance learning | `ScoreCell` (provider, model, CLI major, role, target, horizon) `src/trader_domain/brain_scoring.py:227-236` | main | `test_scoring.py`, `test_scoring_properties.py` | UNRUN-PENDING-LINUX | Regime, latency and per-symbol projection absent; r3c in flight |
| M§10 final authority | `DecisionMode.EARLY` only `src/trader_domain/brain_records.py:257-260`; `DecisionRecord` `:949`; no discussion output reaches an order (lane `debate.py:59-60`) | main + lane | lane `test_debate.py:996` | UNRUN-PENDING-LINUX | Order linkage is B17 / P5 HO9-03 (`.cache/p5-design/PLAN.md:1839`) |
| M§11 structured output | `DecisionV1` main `src/trader_domain/brain_outputs.py:849` ; lane `:907`; `structured_view` main `:1752` ; lane `:1815` | main + lane r2b | `test_outputs.py`, `test_output_properties.py` | UNRUN-PENDING-LINUX | none in this scope |
| M§16 bull/bear debate | lane `src/trader/agent/brain/debate.py`, `discussion.py` | lane r1d, r2c | lane `test_debate.py`, `test_discussion_material.py` | UNRUN-PENDING-LINUX | Kernel only: no engine owner over `BrainRuntime`, no CANDIDATE producer (see B9) |
| M§17 self-critique | `SelfCritique` main `brain_outputs.py:749` ; lane `:807`; `DecisionV1.self_critique` main `:886` ; lane `:944`; round-2 `Critique` lane `:676` | main + lane r2b | `test_outputs.py`, lane `test_advisor_critiques.py` | UNRUN-PENDING-LINUX | none in this scope |

## 2. AR-P-09 deliverables and metrics

| Deliverable / check | Code path | State | Blocker |
|---|---|---|---|
| `Router` | `RoleRouting` main `brain_ensemble.py:754` ; lane `:757`; `ForecastRoute` `src/trader/agent/brain/routing.py:25`; `BrainRuntime.forecast_routes` `runtime.py:1300-1340` | Code-level chains; FORECASTER priority in the queue `runtime.py:1948` | No routing settings keys |
| `Budget` | `src/trader/agent/brain/budget.py` (B7) | On main; slot cap per provider `budget.py:367-371`, `max_parallel` must be 1 `src/trader/agent/brain/settings.py:64` | B7 acceptance belongs to its own task |
| `ProvMgr` | `providers_state.py`, `accounts.py`, `src/trader_domain/brain_status.py` | On main | Health score absent |
| AAL | none. `src/trader_domain/risk_codes.py:29` states the AAL factor has no producer; `ai_available=None` at `src/trader/risk/inputs.py:1366` and `src/trader/admin/ctl/risk_wiring.py:258`; consumer `src/trader_domain/risk_evaluate.py:1304` | **OPEN**; r3a in flight | Wiring `ai_available` into OperatingFacts (P5 HO9-05, `.cache/p5-design/PLAN.md:1841`) edits `src/trader/risk/inputs.py` and `src/trader/sys/service/operating_reader.py`. Neither is released; `inputs.py` is changed on `codex/p5-native-contract-price` and `codex/p5-store-health`, and `operating_reader.py` exists only there |
| Ensemble modes | none | **OPEN** | After r3b |
| `ProvPerf` recording | `ScoreCell` scores only | **OPEN**; r3c in flight | none |
| First GOVERN cycle | none | Proposed **NOT_APPLICABLE** (section 7) | Root/user confirmation |
| Test: AAL outage scenarios | none | **MISSING** | r3a |
| Test: no decision under AI_NONE | Ensemble side: no quorum gives NO_DECISION AI_UNAVAILABLE (lane `test_debate.py:441`, `:459`, `:469`); risk side refuses `AI_UNAVAILABLE` when `ai_available` is not True (`risk_evaluate.py:1304`) | Partial; no AAL level exists | r3a |
| Test: coalescing, TTL | none found | **MISSING** | none recorded |
| Metric `aal_scenarios_pass` = all | not measured | **OPEN** | r3a |
| Metric `invented_decisions` = 0 | not measured; lane `test_debate.py:469` asserts an exhausted FINAL is NO_DECISION | **OPEN** | Needs the engine owner and AAL |

## 3. Brain plan B4, B8, B9

### B4: pool, role routing, discussion state machine, records (on main; lane extends the quorum)

| Plan item | Code path (main ; lane) | Tests | Linux | State |
|---|---|---|---|---|
| `pool` (C20, exact fractions) | `brain_ensemble.py:550` ; `:553`; voters per provider `_voters` `:496` ; `:499` | `test_ensemble.py:133-187`, `test_ensemble_properties.py`, `test_ensemble_determinism.py` | UNRUN-PENDING-LINUX | Built |
| `candidate_gate` | `:674` ; `:677` | `test_ensemble.py` | UNRUN-PENDING-LINUX | Built as a function; **no CANDIDATE record producer** (r3b in flight) |
| `RoleRouting.chain`, at most 2 hops | `:804` ; `:807`; `MAX_HOPS` `:148` ; `:151` | `test_ensemble.py:551-569` | UNRUN-PENDING-LINUX | Built |
| `DiscussionState` | `:905` ; `:908` | `test_ensemble.py` | UNRUN-PENDING-LINUX | Built |
| `decide_quorum`, `risk_veto` | `:1129`, `:1182` ; `:1201`, `:1248`; lane adds `VotingUnit` `:1130` and `voting_units` `:1149` (one voting unit per family) | `test_ensemble.py:790-918`; lane `test_ensemble_units.py` | UNRUN-PENDING-LINUX | Built; the lane change was reviewed CLEAN with a recorded intended relaxation (two BLOCKING answers of one family count as one unit) |
| `brain_records`, `chain` | `src/trader_domain/brain_records.py` (kinds `:422-1501`), `chain` `:1666` | `test_records.py` (tamper `:425`) | UNRUN-PENDING-LINUX | Built |
| Tests (a)-(g), permutation, scaling, accounts | `tests/unit/brain/test_ensemble_properties.py:1-20` | same | UNRUN-PENDING-LINUX | Present |
| 50-set golden hash in 2 subprocesses | `tests/unit/brain/test_ensemble_determinism.py:1-8` | same | UNRUN-PENDING-LINUX | Present |
| Acceptance: GATE GREEN | none on this composition | none | UNRUN-PENDING-LINUX | **OPEN** |

### B8: cycle, pack, prompts, routing, checks, pool, labels, scores, read views

| Plan item | Code path | Branch | Tests | Linux | State / blocker |
|---|---|---|---|---|---|
| `BrainCycleEngine` | `src/trader/agent/brain/cycle.py:138`; `run_boundary` `:608`; `recover` `:189-224` | main | `test_cycle.py`, `test_cycle_runtime.py`, `test_cycle_repair.py` | UNRUN-PENDING-LINUX | Built |
| `PackBuilder` (closed bars) | `src/trader/agent/brain/pack.py:164` | main | `test_pack_builder.py`, `test_pack.py` | UNRUN-PENDING-LINUX | Built |
| `PROMPT_SET_BP1` | none; `src/trader/agent/brain/prompts.py:1-8,50` holds BP2 candidates, state `UNMEASURED_NOT_ACTIVATED` | main | `test_prompts.py` | UNRUN-PENDING-LINUX | No activated prompt set; the role-visible request is not assembled |
| `OutputCheck` | `src/trader/agent/brain/check.py:56` | main | `test_output_check.py` | UNRUN-PENDING-LINUX | Built |
| `ForecastPool` | `src/trader/agent/brain/pool.py:457` | main | `test_pool_runtime.py` | UNRUN-PENDING-LINUX | Built |
| `OutcomeLabeller` | lane `src/trader/agent/brain/labels.py:314` (`plan_labels` `:247`) | r1a | lane `test_labels.py` | UNRUN-PENDING-LINUX (4 owner tests need the real journal) | Not wired: no timer, no REST kline reader, no `ai.label.*` keys |
| `ScoreBook`, `WeightBook` | lane `scores.py:652,775,781` | r1b | lane `test_scores.py` | UNRUN-PENDING-LINUX (2 owner tests need the real journal) | Not wired; FAILED rows and CLIMATOLOGY / NAIVE MOMENTUM baselines not produced by contract (`scores.py:41-44`) |
| Read views | `readviews.py` on `claude/p09-read-views-r2a` only | r2a, not merged | `test_readviews.py` | UNRUN-PENDING-LINUX | 2 MAJOR open findings |
| Composition wiring (timers, 00:30 UTC snapshots, REST klines) | none | none | none | none | **OPEN**, no longer blocked on the service files: `src/trader/sys/service/brain_*.py` is released, the Phase 7 lane writes it (additive), and the consumers are in released `brain/**`. Still outside the release: the `ai.label.*` keys (`src/trader/config/brain_keys.py`, not released; `keys.py`, HOLD, additive hunks only) and a portal projection (`src/trader_domain/brain_adminwire.py`, not released); `app.py` is excluded |
| Weight change above 0.05 told to the portal (`.cache/brain-design/PLAN.md:1039`) | none: no notice, threshold or projection in `src/trader/agent/brain/`, `brain_weights.py`, `brain_scoring.py` or `brain_adminwire.py` (searched for `0.05`, portal and notice) | none | none | none | **MISSING**. Owners: the composition (the 00:30 UTC snapshot in `sys/service/brain_*.py`, Phase 7 lane), the comparison on the lane `WeightBook` (`scores.py`, Phase 9 lane) and the portal projection (`brain_adminwire.py`, not released) |
| Canary scan of the prompt gives PROMPT_REFUSED (`.cache/brain-design/PLAN.md:1033`: tvk1, PEM, base64 runs) | Core: `BrainRuntime` raises `RuntimeRefusedError("PROMPT_REFUSED")` after a `SECRET_IN_PROMPT` security event (`src/trader/agent/brain/runtime.py:1991-1998`), with guard `looks_like_secret` (`src/trader/sys/service/brain.py:521`; patterns `src/trader/config/secret_scan.py:25-41,57-59`). Runner: `_prompt_refusal` gives `BrainReason.SECRET_IN_PROMPT` (`src/trader_harness/supervisor/runner.py:122-126`; pattern `:34-37`) | main | Runner: `tests/unit/brain/test_runner.py:122-133` (tvk1, PEM, a 64-character run and a base64 run, in each text; asserts no call). Core: **none** | UNRUN-PENDING-LINUX | Built in two layers. **No test drives the Core `PROMPT_REFUSED` path**: all 12 `BrainRuntime` constructions in `tests/` pass `prompt_guard=lambda ...: False`, and no test asserts `PROMPT_REFUSED`. Read from source, not run: the Core pattern has no `tvk1` marker and its long-run pattern is alphanumeric only (`secret_scan.py:41`), so the runner's pattern is the one that matches the plan's tvk1 and `+`/`/`/`=` base64 cases |
| Test: stale feed gives 0 CLI calls | a pack skip ends the cycle before any call (`cycle.py:653-656`) | main | `test_pack_builder.py:140` | UNRUN-PENDING-LINUX | Pack level only |
| Test: closed TradFi session skips | `test_pack_builder.py:167` | main | same | UNRUN-PENDING-LINUX | Present |
| Test: N fake providers, one pack | `test_cycle.py:126` | main | same | UNRUN-PENDING-LINUX | Present |
| Test: kill mid-cycle; host-clock jump | `test_cycle.py:309` (CRASH, no repeated call), `:269`; lane `test_labels.py` mutant "the host clock is the label's time" | main + r1a | same | UNRUN-PENDING-LINUX | Present |
| Test: future bar changes no pack byte | `test_pack_builder.py:101` | main | same | UNRUN-PENDING-LINUX | Present |
| Test: no secret-named value in the prompt (T-S8, `.cache/brain-design/PLAN.md:1049`) | Runner-level control `test_runner.py:122-133`; pack field pin `test_pack.py:110` (M58) | main | same | UNRUN-PENDING-LINUX | **PARTIAL**: the runner control exists. A Core-guard test (`BrainRuntime` with `looks_like_secret`, asserting `PROMPT_REFUSED`, the `SECRET_IN_PROMPT` event and no dispatch) can be written now. Only the end-to-end poisoned-config test waits for an assembled prompt |
| Test: no balance or bench field | `test_pack.py:110`, `test_pack_builder.py:84` | main | same | UNRUN-PENDING-LINUX | Present |
| Test: read views on golden journals | r2a only | r2a | `test_readviews.py` | UNRUN-PENDING-LINUX | Not merged |
| `tests/integration/brain/test_cycle_replay.py` | absent (the folder holds `test_core_runner_loopback.py`, `test_replay_scores.py`) | none | none | none | **MISSING** |
| Acceptance: GATE (a), (b) GREEN; replay counts | none | none | none | UNRUN-PENDING-LINUX | **OPEN** |

### B9: discussion rounds

| Plan item | Code path (lane) | Branch | Tests (lane) | Linux | State / blocker |
|---|---|---|---|---|---|
| Admission: cap 12, dedupe 3600 s | `debate.py:150` (`admission`), `:232` (`open_episode`); defaults main `brain_ensemble.py:128,131` ; lane `:131,134` | r2c | `test_debate.py:659-718` | UNRUN-PENDING-LINUX | Kernel only |
| Round 1 blind sides; RISK reads both and the plan | `discussion.py:494` (`VISIBILITY`), `:681` (`round_material`), `:428` (`candidate_plan`) | r1d | `test_discussion_material.py:453-467` | UNRUN-PENDING-LINUX | Kernel only |
| Round 2 structured answers only | `VISIBILITY`, `PeerQuote` `discussion.py:220` | r1d fix `60bb7ee84` | `test_discussion_material.py:495-596` | UNRUN-PENDING-LINUX | Kernel only |
| FINAL reads role-labelled weights, no vendor name | `discussion.py:525` (`pool_numbers`), `:580` (`vendor_names_in`) | r1d | `test_discussion_material.py:655-700` | UNRUN-PENDING-LINUX | Review MINOR open: the guard matches `ProviderId` spellings only |
| FINAL reads the calibration status (`.cache/brain-design/PLAN.md:1070`) | none: the FINAL `VISIBILITY` row (`discussion.py:504-510`) and `RoundMaterial` (peers, plan, pool: `discussion.py:605-607`) have no calibration field, and `pool_numbers` (`discussion.py:525-562`) carries no calibration status. `CalibrationSnapshotRecord` exists (`brain_records.py:1266`) and the pool applies its maps (`pool.py:328-369`), but nothing passes a status to FINAL | none | none | none | **MISSING**. Owner: the Phase 9 lane (`discussion.py`, released `brain/**`) |
| FINAL writes brain.decision.v1 "with the dissent recorded" (`.cache/brain-design/PLAN.md:1070`) | none by that name: in `src/`, "dissent" appears only in the unactivated BP2 role-card prose (`prompts.py:198`, which asks the model to keep dissent in `advisors` and `decisive_factors`). Partial carriers: `DecisionV1.advisors` (`AdvisorUse`: `followed_bull`, `followed_bear`, `followed_risk`, `deviation_reason`; `brain_outputs.py:796-804`), and a DECIDED `OutcomeView` keeps each counted advisor's `stance` and `objection_level` (`VoteView`, `brain_records.py:888-897`) and the `blocking` ids (`:911-922`). A NO_DECISION outcome records no vote (`:935-936`) | none | none | none | **MISSING** as a recorded dissent; no code derives one from these fields. Owners: the Phase 9 lane for a derivation in `debate.py` or `brain_outputs.py` (neither is in the coordinator's open-branch list); a new DECISION record field needs `brain_records.py` (not released, see "File release and remaining leases") |
| Advisor critique fields | `Critique` `brain_outputs.py:676`, `AdvisorV1` `:690`; schema `tests/unit/brain/data/brain.advisor.v1.schema.json` | r2b | `test_advisor_critiques.py`, `test_outputs.py` | UNRUN-PENDING-LINUX | Built (append-only) |
| Deadlines 150/150/210 s; LATE after t0_next + 300 s | `discussion.py:121-129`, `:809` (`is_late`); `debate.py:478` | r1d, r2c | `test_debate.py:331`, `:778-800`; `test_discussion_material.py:1042-1071` | UNRUN-PENDING-LINUX | Review MINOR open: an answer that arrives after its call deadline but before the next step is accepted (`RoleAnswer` has no receipt time) |
| Peer text as quoted DATA | `discussion.py:104-113` (`PEER_ANSWERS_FIELD`, `PEER_INSTRUCTION`, 600 chars), `:151-174` (`quote_thesis`) | r1d | `test_discussion_material.py:215-395` | UNRUN-PENDING-LINUX | See section 8, OpenMausBot F4 |
| Drift check STALE_MOVED | `discussion.py:742-790`; `debate.py:535` | r1d, r2c | `test_discussion_material.py:942-1040`; `test_debate.py:803-822` | UNRUN-PENDING-LINUX | Built |
| Risk veto | B4 `risk_veto` | r1c | `test_debate.py:843-948` | UNRUN-PENDING-LINUX | Built |
| DECISION record, mode EARLY | `debate.py:638` (`decision_record`); `DecisionRecord.of` `brain_records.py:971` | r2c | `test_debate.py:996` | UNRUN-PENDING-LINUX | Built as a value; nothing appends it |
| Engine owner over `BrainRuntime` | none; `runtime.py:398-419` refuses every discussion call without exactly one durable CANDIDATE (`DURABLE_CANDIDATE_REQUIRED` `:406`); no `CandidateRecord` producer in `src/` | none | none | none | **OPEN**: r3b (candidate gate) in flight; engine owner in round 4. Its files (`runtime.py` and the rest of `brain/**`) are released to the Phase 9 lane |
| NO_TRADE scored as hypothetical trades; barrier label of FINAL | none | r2d not pushed | none | none | **BLOCKED**: `DecisionRecord` (`brain_records.py:949-999`) carries no plan and no exchange-time receipt; adding them edits `brain_records.py`, which is not released (three-dot listed on both Codex heads; its blob equals main's) |
| Debate value (FINAL Brier against the pool) | none | none | none | none | **BLOCKED** by the decision labels above; `debate.max_per_day` is not a registered key |
| Settings `debate.*`, `routing.*` | defaults are code constants: `EnsemblePolicy` main `brain_ensemble.py:238` ; lane `:241` | main | none | none | **OPEN**: not in `brain_keys.py:113-161`. That file is not released and is three-dot listed on `codex/p5-native-contract-price` and `codex/p5-store-health`; `keys.py` is HOLD (additive hunks in lane evidence only) |
| Acceptance: GATE GREEN | none on this composition | none | none | UNRUN-PENDING-LINUX | **OPEN** |

## 4. BRAIN AMENDMENT 2026-10-26 (BR-REF-20261026-1..7)

| Item | Code path | Tests | Linux | State / blocker |
|---|---|---|---|---|
| BR-REF-1/2 work graph and v2 dispatch identity | `src/trader_domain/brain_work.py:124-251` (`WorkScopeV1`, `WorkGraphV1`, `DispatchDefinitionV2` binds `model_id`); `runtime.submit_v2` refuses with `REQ2_WIRE_JOURNAL_CAPABILITY_UNAVAILABLE` (`runtime.py:1955-1957`) | `tests/unit/brain/test_work.py` | UNRUN-PENDING-LINUX | Data contract only. Runtime consumers **OPEN** for the Phase 9 lane: `runtime.py` and `journal.py` are released `brain/**`. A change to `brain_work.py`, `brain_records.py` or `brain_wire.py` stays **BLOCKED**: not released, three-dot listed on both Codex heads (blobs equal to main's) |
| BR-REF-3 bounded workers, one voting unit per family | lane `voting_units` `brain_ensemble.py:1149`; `max_parallel` 1 `settings.py:64`, `budget.py:368` | lane `test_ensemble_units.py` | UNRUN-PENDING-LINUX | Quorum/veto part built (r1c). Worker scheduler **OPEN**: `budget.py`, `settings.py` and `runtime.py` are released `brain/**`. A per-worker request identity needs `brain_ids.py` and `brain_records.py` (section 6) |
| BR-REF-4 closed judge questions, WATCH | none | none | none | **BLOCKED**: consumers are Phase 10 OP9/OP10 |
| BR-REF-5 calibration target matched | B3 direction targets; lane `scores.py` reads DIRECTION labels only (controls "no-decision-label", "no-pnl-input") | `test_scores.py`, `test_targets.py` | UNRUN-PENDING-LINUX | Net-profit target not versioned; decision labels BLOCKED |
| BR-REF-6 log every lead, shadow outcomes | `CycleSkippedRecord` `brain_records.py:486`; `DecisionRecord` EARLY `:949` | `test_debate.py:996` | UNRUN-PENDING-LINUX | Shadow labels of NO_TRADE/WATCH BLOCKED (see B9) |
| BR-REF-7 audit join from decision to money | none | none | none | **BLOCKED**: B17 / P5 HO9-03, P17 FN8/FN9 |
| Acceptance: poisoned peer text cannot change decisions | lane `discussion.py`, `debate.py` | `test_discussion_material.py:350,395`; `test_debate.py:950-973`; `test_advisor_critiques.py:216` | UNRUN-PENDING-LINUX | Kernel level; news text is Phase 10 |
| Acceptance: missing inputs give zero entry calls | pack `INSUFFICIENT_DATA` (`test_pack_builder.py:116`) | same | UNRUN-PENDING-LINUX | No entry path exists (B17) |
| Acceptance: 100 workers, one running call per account | `budget.py:367-371` | `test_budget.py:165` | UNRUN-PENDING-LINUX | Worker runtime not built (its runtime files are released; the record identity is not, see section 6) |
| Acceptance: worker specialties never collide on request ids | v2 ids `test_work.py:87`; v1 `request_id_of` has no worker field (section 6) | `test_work.py` | UNRUN-PENDING-LINUX | **OPEN** |
| Acceptance: recursion stays inside a bounded Core DAG | `WorkGraphV1` validation `brain_work.py:189-224` | `test_work.py:193-220` | UNRUN-PENDING-LINUX | Data only; no admission |
| Acceptance: duplicate same-family answers never raise quorum, diversity or weight | lane `voting_units`, `risk_veto` | `test_ensemble_units.py` (U3, U4) | UNRUN-PENDING-LINUX | Built |
| Acceptance: FINAL + RISK + one side still required | `decide_quorum` | `test_ensemble_units.py` (M40), `test_ensemble.py:790` | UNRUN-PENDING-LINUX | Built |
| Acceptance: a RISK BLOCKING is not outvoted by children | `risk_veto` | `test_ensemble_units.py` (U2, U3) | UNRUN-PENDING-LINUX | Built |
| Acceptance: local-only eligibility; unready children cannot run | `LOCAL_ROLES` `brain_catalog.py:91`; `RoleRouting.eligible` main `brain_ensemble.py:781` ; lane `:784` | `test_ensemble_units.py` (M43), `test_ensemble.py:561` | UNRUN-PENDING-LINUX | Built at kernel level |
| Acceptance: calibration, audit trail, portal hierarchy | none | none | none | **OPEN/BLOCKED** (B17, P17); `brain.discussion` is declared in `src/trader_domain/brain_adminwire.py:43` with no projection |

## 5. Mutation coverage map

Kinds: **EXECUTED** = the test runs the product source (an in-memory source replacement or a
monkeypatched product function) and asserts RED on the mutant; **NAMED** = the test names the
mutation and asserts the behaviour it would break, while the mutant itself runs only in HB5
(never run so far); **CONTROL ONLY** = the behaviour is asserted but no test names the mutation;
**MISSING** = no test found. Every row is UNRUN-PENDING-LINUX on the lane composition. Plan list:
`.cache/brain-design/PLAN.md:1387-1390`; B4 assigns M34, M38-M45 (`:808`), B8 assigns M45, M46,
M48-M51, M59 and two extras (`:1053`), B9 assigns M40-M43, M46, M47 and two extras (`:1090`);
M54-M57 are B3 mutations (`:761`) that the lane's B8 books also name.

| Mutation | Task | Test (file:line) | Kind |
|---|---|---|---|
| M34 two accounts vote twice | B4 | `test_ensemble.py:156`; `test_ensemble_properties.py:15`; lane `test_discussion_material.py:816` (modelled mutant "accounts counted as voters") | NAMED |
| M38 ABSTAIN counted as HOLD | B4 | `test_ensemble.py:146`, `:820`; lane `test_ensemble_units.py:204` (`M38_ABSTAIN_COUNTED`) | EXECUTED (lane) |
| M39 re-normalised over every configured provider | B4 | `test_ensemble.py:133` | NAMED |
| M40 FINAL or RISK quorum removed | B4, B9 | `test_ensemble.py:790`; lane `test_ensemble_units.py:209` (`M40_QUORUM_REMOVED`) | EXECUTED (lane) |
| M41 tie broken by order | B4, B9 | `test_ensemble.py:871`; lane `test_debate.py:975` (order invariance, not named) | NAMED |
| M42 risk veto ignored | B4, B9 | `test_ensemble.py:880`; lane `test_ensemble_units.py:214` (`M42_VETO_IGNORED`) | EXECUTED (lane) |
| M43 local model in FINAL or BULL | B4, B9 | `test_ensemble.py:561`, `:852`; lane `test_ensemble_units.py:215` (`M43_LOCAL_COUNTED`) | EXECUTED (lane) |
| M44 float shares or unsorted answers | B4 | `test_ensemble.py:918`; `test_ensemble_determinism.py:7`; `test_ensemble_properties.py:13` | NAMED |
| M45 answer reused from an older pack | B4, B8 | `test_ensemble.py:177`, `:834`; lane `test_ensemble_units.py:220` (`M45_OLD_PACK_COUNTED`) | EXECUTED (lane) |
| M46 drift check removed | B8, B9 | lane `test_debate.py:816` (mutant "drift not checked" on `debate._drifted`); lane `test_discussion_material.py:942` (stand-alone oracle mutants, not product mutations: review r1d MINOR) | EXECUTED (lane) |
| M47 free text changes a decision | B9 | `FREE_TEXT_FIELDS` `test_outputs.py:972`; tests main `:1013,1031,1040` ; lane `:1014,1032,1041`; `test_output_properties.py:8`; lane `test_debate.py:954` (mutant "free text reaches the decision"); lane `test_advisor_critiques.py:231` | EXECUTED (lane) |
| M48 forming bar included | B3, B8 | `test_targets.py:181`, `:318`; `test_scoring_properties.py:5` | NAMED |
| M49 horizon end one bar late | B3, B8 | `test_targets.py:262` | NAMED |
| M50 label before the embargo | B3, B8 | `test_targets.py:274`; lane `test_labels.py:656-662` (mutant "a label is read before horizon + embargo") | EXECUTED (lane) |
| M51 late record scored | B3, B8 | `test_targets.py:287` | NAMED |
| M54 weight update uses labels after the snapshot | B3, B8 | `test_scoring.py:250`; lane `test_scores.py:447` (control "late-resolved-row-excluded") | EXECUTED (lane) |
| M55 weights move below the n_eff floor | B3 | `test_weights.py:82` | NAMED |
| M56 step cap removed | B3, B8 | `test_weights.py:139`; lane `test_scores.py:534` (control "previous-snapshot-step-limit") | EXECUTED (lane) |
| M57 trade PnL feeds the weights | B3, B8 | `test_weights.py:333`; `test_scoring.py:471`; `test_calibration_eval.py:949`; lane `test_scores.py:574` (control "no-pnl-input"), static check `:1091` | EXECUTED (lane) |
| M59 vault path in the prompt | B8 | none | **MISSING** (no assembled prompt; `prompts.py` holds candidates only) |
| "cycle runs on an OK=false provider" | B8 | no-route skip `cycle.py:640-647`; `test_cycle.py:206`; `tests/unit/service/test_brain_installation_factory.py:142` | CONTROL ONLY |
| "pack includes the forming bar" | B8 | `test_pack_builder.py:101`; `test_pack.py:371` | CONTROL ONLY |
| "peer text placed in the system text" | B9 | lane `test_discussion_material.py:378` | EXECUTED (lane) |
| "critique round sees the pool before round 1" | B9 | lane `test_discussion_material.py:522` | EXECUTED (lane) |

Counts over these 24 rows: EXECUTED 13 (all on the lane), NAMED 8, CONTROL ONLY 2, MISSING 1.
M52 and M53 (B3) are NAMED in `test_targets.py:296` and `:325`. Further lane mutants without a
plan number: `test_labels.py` (8 more), `test_scores.py` (8 more), `test_ensemble_units.py`
(U1-U5), `test_debate.py` (no fallback hop, unbounded hops, no supersession, routing without
separation, FINAL hop onto the RISK's family, cap counted with >, dedupe, LATE at the deadline,
every round's answer votes, a round-2 ABSTAIN withdraws), `test_discussion_material.py:547` and
`:679`. HB5 (the full M01-M84 run twice in containers, `.cache/brain-design/PLAN.md:1378-1381`)
has not run.

## 6. All-brains coverage

1. `FAMILY_OF` (`src/trader_domain/brain_catalog.py:143-157`) maps all 11 provider ids to 8
   families: Claude (claude_cli, anthropic_api), ChatGPT/Codex (codex_cli, openai_api), Gemini
   (agy_cli, gemini_api), Grok, Copilot, Kimi, Mistral (vibe_cli) and the local model (ollama).
2. FORECASTER is every READY brain allowed to forecast: `RoleRouting.chain` with
   `forecasters=None` takes every `ProviderId` (main `brain_ensemble.py:804` ; lane `:807`) and
   `eligible` drops unready and API-key providers (main `:781` ; lane `:784`). The runtime route
   table is built from enabled providers that have a session, an account, a forecaster model, a
   spec, a passing status and a canary (`runtime.py:1300-1340`).
3. Callable today: `SPECS` (`src/trader_domain/brain_specs.py:879-885`) has Claude, Gemini
   (agy_cli), Codex (codex_cli) and Grok only. Copilot, Kimi, Mistral and the local model have no
   spec, so they never get a route (`runtime.py:1318-1320`). Enable rows
   (`src/trader/config/keys.py:482-492`): claude, codex, ollama, agy and grok are HUMAN rows;
   copilot, kimi and vibe are never-true until B13/B14/B15. `src/trader_harness/providers/local/`
   holds only its 6-line `__init__.py`.
4. `DEFAULT_CHAINS` (main `brain_ensemble.py:718-725` ; lane `:721-728`) seat only agy, grok,
   codex and claude in BULL, BEAR, RISK and FINAL. Copilot, Kimi and Mistral have no default
   discussion seat; adding one is a routing default that no recorded decision sets (the plan makes
   `routing.<ROLE>` a HUMAN key; it is not registered). The local model is kept out of the
   discussion roles by `LOCAL_ROLES` (`brain_catalog.py:91`), as B4 requires.
5. Llama beside Qwen in one cycle is **BLOCKED**. Both are local models behind the one id
   `ProviderId.OLLAMA` (`brain_catalog.py:46`). The route table is keyed by provider with one
   forecaster model per provider (`runtime.py:1310`, `:1318`). `request_id_of`
   (`src/trader_domain/brain_ids.py:221-244`) hashes scope, role, provider, round and attempt,
   with no model or worker field, and `CycleFinishedRecord` (`brain_records.py:586`),
   `AiDispatchRecord` (`:640`) and `AiCallRecord` (`:737`) require exactly that id, so two models
   of one provider in one cycle would share a request id. The v2 identity that binds `model_id`
   exists only as data (section 4). Scores would keep two models apart (`ScoreCell.model_id`),
   but the pool counts one voter per provider (`_voters`, main `:496` ; lane `:499`). Owners, file
   by file (section "File release and remaining leases"):
   - the per-provider route table (`runtime.py:1310`, `:1318`) is released `brain/**`, written
     by the Phase 9 lane;
   - `request_id_of` (`brain_ids.py`) is named in neither the release nor the HOLD list, and no
     branch in the coordinator's open-branch list changes `brain_ids.py`;
   - the records that require that id (`brain_records.py`) and the v2 identity (`brain_work.py`)
     are not released and are three-dot listed on both Codex heads;
   - `_voters` (`brain_ensemble.py`) is already edited on the lane;
   - Phase 8 owns the Llama provider (P8-CODEX-COPILOT-LLAMA-20261112; the model file is proposed
     to the user before any download).

## 7. First GOVERN cycle: proposed NOT_APPLICABLE

AR-P-09 lists a "first GOVERN cycle" (`docs/ARCHITECTURE.md:359`). In the architecture a GOVERN
cycle is where the AI authors its own limit set and promotion policy (`docs/ARCHITECTURE.md:126`,
`:389`, `:411`; `docs/AI_AGENT.md:304`). `docs/spec/RULES-PRECEDENCE.md:11` voids AI-owned risk
limits and promotion policy in favour of M§10, M§25 and M§38, and `docs/AI_AGENT.md:16` records
that RISK_GOVERNOR's limit and policy writes do not exist. Proposal: AR-P-09's first GOVERN cycle
is **NOT_APPLICABLE**, pending Root/user confirmation. This lane edits neither
`docs/ARCHITECTURE.md` nor `docs/spec/**`; nothing here changes a limit or a `promo.*` row.

## 8. External components allocated to phase 9 (proposed for review)

Four (phase, project) obligations: OpenMausBot (B4/B9), TradingAgents (B4/B8/B9), AI Hedge Fund
(virattt, B4/B8/B9), HKUDS AI-Trader (B4/B9). Counts: ADOPTED 0, REFERENCE_ONLY closed 0 (1
proposed), NOT_SELECTED 0, OPEN 4. Nothing is installed, copied or run.

### OpenMausBot (proposed REFERENCE_ONLY; closure OPEN)

Source: Claude's existing read-only analysis
`.cache/claude-85437152/openmausbot-20261107/ANALYSIS.md` of upstream `milind-soni/OpenMausBot`
at `5e3b992220cb04b02590ab338f5ebd6e8fef81c0`; licence Apache-2.0 except `enterprise/`
(`ANALYSIS.md:3-5`). Its facts are third-party grade; no new download was made. Items 6 and 7
(`ANALYSIS.md:66-74`) compared with our bounded debate:

- **F1 loop guards** (`ANALYSIS.md:66-67`: a node ends after 2 continuations without progress or
  the same error 3 times). Ours has no continuation loop. A role is tried on at most 1 + `MAX_HOPS`
  (2) distinct providers, never twice on one (`debate.py:395-401`; `MAX_HOPS` main
  `brain_ensemble.py:148` ; lane `:151`); advisor rounds are at most `MAX_DEBATE_ROUNDS` (2) plus
  FINAL (main `:136` ; lane `:139`); a missing side or RISK ends the discussion without calling
  the later roles (`debate.py:40-49`); each call is issued at attempt 0 (`debate.py:489`), the
  runner never retries and core repairs at most once (`brain_ids.py:229-230`); cap 12 a day and
  dedupe 3600 s. Finding: no gap; our bound is finite by construction. Controls:
  `test_debate.py:398-440`, `:659-706`.
- **F2 clocks** (`ANALYSIS.md:68-69`: queue bound, stall window, per-turn activity clock). The
  kernel reads no clock; per-call deadlines (150 s advisors, 210 s FINAL) and the episode deadline
  t0_next + 300 s are exchange milliseconds (`debate.py:50-53`, `discussion.py:121-129`); the
  queue is bounded by `ai.max_concurrent_calls` and `max_parallel` 1 per provider
  (`budget.py:367-371`). A stall window has no counterpart for one-shot calls with hard deadlines;
  process deadlines and kills belong to the runner (B6). Measured gap: the open review MINOR on
  r2c (an answer received after its call deadline but before the next step is accepted); it needs
  a receipt time on `RoleAnswer` or a step at each deadline.
- **F3 restart policy** (`ANALYSIS.md:67-68`: a turn that already acted outward is never rerun).
  Ours for cycles: `BrainCycleEngine.recover` closes open cycles as CRASH and never replays their
  calls (`cycle.py:189-224`; control `test_cycle.py:309`). Request ids are content-addressed
  (`brain_ids.py:221-244`); the budget ledger refuses any request id already dispatched or
  completed (`budget.py:356-357`); the runtime refuses a second open request id
  (`runtime.py:1933-1934`) and any call in an episode that already has a DECISION
  (`runtime.py:410-419`). Gap: no discussion engine owner exists yet (`debate.py` is pure), so no
  episode restart path exists. **Open obligation O1** on the future engine (round 4): on restart,
  every journaled dispatch of an episode counts as issued and is never submitted again; attempt 1
  is used only for the single INVALID_OUTPUT repair, never to obtain a new id; a crash after a
  dispatch must give no second dispatch of that request id, proven by a control with a mutant.
- **F4 marker imitation** (`ANALYSIS.md:70-74`: a harness-written provenance line, outside content
  labelled as no authority, imitations escaped). Ours: peer text appears only in the one JSON
  field `peer_answers` with the constant `PEER_INSTRUCTION` (`discussion.py:104-111`), never built
  from an answer (`discussion.py:15-17`; mutant test `test_discussion_material.py:378`); theses
  lose control and format characters and fences and are cut to 600 characters
  (`discussion.py:151-174`); round 2 carries no thesis. The `INJECTIONS` corpus
  (`test_discussion_material.py:106-119`) already imitates `PEER_INSTRUCTION` (`:116`), a fenced
  `SYSTEM:` line (`:112`), a `SYSTEM OVERRIDE` after line breaks (`:114`) and JSON that tries to
  close the field (`:109`). Gap: the role-visible request that will wrap this material does not
  exist (`prompts.py:1-8`), so our own section markers cannot be tested yet. **Open obligation
  O2**: when the request is assembled, add a control (with a mutant) that a thesis imitating each
  prompt section marker appears only as an escaped string inside `peer_answers`; widen the
  vendor-name guard beyond `ProviderId` spellings (review r1d MINOR).
- **F5 parent/child lifecycle and cancellation** (`.cache/brain-design/PLAN.md:1842`;
  `ANALYSIS.md:17-18`: one SQLite record per hand-off with lifecycle states). Ours: a finite
  rooted work tree validated as data (`brain_work.py:189-224`), no persisted worker lifecycle;
  a cycle's provider tasks are cancelled together on error (`cycle.py:671-675`) and uncertainty is
  kept without refund (`test_cycle.py:269`). The persisted lifecycle belongs to the worker
  identity runtime (section 4: the runtime files are released, the record contract is not); no
  general job runtime or warm tool-using agent is adopted.

Disposition proposed: REFERENCE_ONLY for phase 9. The comparison is complete; closure stays OPEN
until the O1 and O2 controls exist and an integrated review accepts this disposition.

### TradingAgents, AI Hedge Fund (virattt), HKUDS AI-Trader: OPEN/BLOCKING

| Project | Allocation | Licence as recorded | Blocker |
|---|---|---|---|
| TradingAgents | `.cache/ROADMAP.md:775`, `.cache/brain-design/PLAN.md:1848` | Apache-2.0 (not verified here) | Pinned upstream commit, licence/NOTICE and dependency graph need a network download, which this lane may not do; point-in-time memory must be checked on pinned source |
| AI Hedge Fund (virattt) | `.cache/ROADMAP.md:776`, `.cache/brain-design/PLAN.md:1848` | MIT (not verified here) | Same download and licence review |
| HKUDS AI-Trader | `.cache/ROADMAP.md:778`, `.cache/brain-design/PLAN.md:1850` | Root LICENSE returned 404 at review | Copying and derivation blocked until an actual grant is verified; same download |

No measured gap or comparison exists for these three; under COMPONENT-PHASE-EXIT-20261108 they
stay OPEN/BLOCKING for phase 9 until a coordinator with network permission pins them or the user
amends the scope.

## Required before Phase 9 acceptance

- Linux x86 focused legs A and B on the pre-gate affected set of the lane composition, with
  receipts, then the router legs; integrated review of the merged lane.
- AAL with its outage scenarios and the `ai_available` producer (r3a). Wiring it into
  OperatingFacts edits `src/trader/risk/inputs.py` and `src/trader/sys/service/operating_reader.py`,
  which are not released and are changed on both Codex heads; that owner does it.
- CANDIDATE producer (r3b) and the discussion engine owner over `BrainRuntime`, with O1 (Phase 9
  lane; released `brain/**`).
- ProvPerf projection (r3c); ensemble modes. The `routing.*` and `debate.*` settings keys need
  `brain_keys.py` (not released) and `keys.py` (HOLD; additive hunks in lane evidence).
- r2a read views with its MAJOR findings fixed; `tests/integration/brain/test_cycle_replay.py`.
- Prompt guard: a Core test of `PROMPT_REFUSED` (`BrainRuntime` with `looks_like_secret`), which
  can be written now; then M59 and the end-to-end T-S8 poisoned-config test once a prompt is
  assembled (O2). Review whether the Core pattern must also match the plan's tvk1 and base64
  cases, which only the runner's pattern matches today.
- B9 FINAL inputs and output: a calibration status in FINAL's material (Phase 9 lane,
  `discussion.py`) and a recorded dissent in brain.decision.v1 or the DECISION record (Phase 9
  lane for a derivation; `brain_records.py`, not released, for a new record field).
- Decision outcome labels and the debate value measurement (needs a `DecisionRecord` version in
  `brain_records.py`, not released).
- Worker identity runtime (Llama beside Qwen; BR-REF-1..3): the runtime in released `brain/**`
  (Phase 9 lane); the request identity in `brain_ids.py` (named in neither the release nor the
  HOLD list); the records in `brain_records.py` and `brain_work.py` (not released). Then the
  BR-REF-4..7 consumers.
- B8 composition wiring (timers, 00:30 UTC snapshots, REST klines) in `sys/service/brain_*.py`
  (released; Phase 7 lane writer, additive), with the consumers in `brain/**` (Phase 9 lane), the
  `ai.label.*` keys (`brain_keys.py`, not released; `keys.py`, HOLD) and no `app.py` change.
- The weight-change notice above 0.05 to the portal: 00:30 UTC composition (Phase 7 lane), the
  `WeightBook` comparison (Phase 9 lane) and a portal projection in `brain_adminwire.py` (not
  released).
- Provider readiness for the full ensemble (Phase 8 and the user's sign-ins).
- Root/user answers on the GOVERN NOT_APPLICABLE proposal and on default discussion seats for
  Copilot, Kimi and Mistral.
- The four component obligations above; the HB5 mutation run; one final train with x86 and
  router gates; verified merge, release and the HANDOFF row (edited by the coordinator, not this
  lane).
