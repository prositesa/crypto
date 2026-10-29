# Phases 7-10: dependency map under the 2026-10-29 rule

Written 2026-10-29 (evening) by a read-only mapping agent for Claude 85437152 (win-naji).
Nothing tracked was edited. The only write is this file (git-ignored `.cache/`).

Refs read (after `git fetch origin`):

| Ref | Head |
|---|---|
| origin/main | `49bafc04c` (17:00, "docs: stop ROOT and hand off all unfinished work to Claude") |
| PR #46 `claude/p7-p8-providers` | `4f06a5b3d` (9 ahead, 7 behind, merge-tree clean) |
| PR #42 `claude/p7-p8-docs` | `a551ce7b6` (5 ahead, 18 behind, clean) |
| PR #31 `codex/p9-ensemble` | `18bcba079` (73 ahead, 9 behind, clean) |
| PR #44 `claude/le1-le2` | `14a33ea01` (11 ahead, 18 behind, clean) |
| PR #45 `claude/p10-op2` | `33799a53b` (9 ahead, 15 behind, clean; moving, a workflow is running) |
| PR #25 `codex/p6-supervisor-runtime` | `101593c92` (86 ahead, 404 behind; CONFLICT AGENTS.md, HANDOFF, pyproject.toml) |
| PR #20 `codex/p5-e2-order-state` | `f3e0b7be3` (345 ahead, 26 behind; CONFLICT HANDOFF) |
| PR #41 `codex/p5-e15-paper-venue` | `28eeee8c7` (426 ahead, 26 behind; CONFLICT HANDOFF, readme-answers) |

Inputs: `.cache/claude-85437152/p7-p10/p7p8_map.md`, `p9p10_map.md`, `P78-2-design/design.md` (rev 2),
`.cache/brain-design/PLAN.md` (B6-B17, AMENDMENT 6 at :1565), `.cache/p10-design/PLAN.md` (section 6.0 at :672,
OP texts, LR-1..LR-10 from :2573), `P10-1-readings/op-order.md`, `.cache/ROADMAP.md`, `.cache/si-design/PLAN.md`
4.7 (:784-798), docs/ARCHITECTURE.md AR-P rows, `src/trader/config/keys.py`, PR bodies of #31, #42, #46.

---------------------------------------------------------------------------------------------------

## 0. Corrections to the task's premises (checked)

1. **ROOT is no longer active.** The task says ROOT Codex is actively working phases 5 and 6 and owns PR20,
   PR25 and PR41. That changed at 16:56-17:00 today. origin/main `568a33b1a` records the user's words: Claude owns
   phases 5 to 20 (readme-answers.md:1394-1416, "Claude takes every phase from 5 to 20"). `49bafc04c` records
   that ROOT and its agents STOPPED and that Claude 85437152 is the designated successor of all ROOT 5/6 work
   (HANDOFF board rows "Claude85437152 / win-naji designated successor; ROOT stopped by user"). PR41 got a last
   ROOT commit `28eeee8c7` at 17:01 ("release ROOT claims and retain exact Claude handoff"). So every P5/P6
   component below now has **owner = Claude, not actively worked by anyone**. A real dependency still waits for the
   named component, but nobody else will build it: Claude must.
2. **No soak or observation clock applies to phases 7-10.** `docs/spec/RULES-PRECEDENCE.md` (lines 18-21 on
   main) voids "Soak requirements (24 h, 48 h, 7-day) ... as product rules", provider lockdown probes, the PRB-nn
   plan and the AP-40 terms gate. So AR-P-07 `auth_soak_days = 14` (ARCHITECTURE.md:357 on main) is VOID. I found
   no "OBSERVE 7 days" requirement for Phase 10: `.cache/p10-design/PLAN.md` V10 (:1909-1918) has none, and the
   learning plan calls its OBSERVE/SHADOW rungs void (`.cache/learning-design/PLAN.md:19`). Result: **no CALENDAR
   blocker** in phases 7-10. Only short wall-clock steps remain (one 15-minute brain cycle, the 10-minute M0 soak,
   the OP8 labelled soak).
3. **The terms gate is not a gate.** It is a chip shown beside Enable (RULES-PRECEDENCE amendment of M§4/M§80,
   2026-10-15). Enabling Gemini/Claude/Kimi is a USER-ACT, approved in advance for Gemini (readme-answers
   2026-10-29 answer 4).
4. **R1-R13 are not in PR20, PR25 or PR41.** Checked with `git diff origin/main...<branch>` on
   `src/trader_safebox/attestd`, `src/trader_harness/supervisor`, `deploy/router/brain_spawn_helper.py`: no
   change in PR20/PR41. PR25 changes `deploy/router/{Dockerfile,entrypoint.sh,supervisor.py,...}` but its
   `supervisor.py` has no brain table (no `attestd`, `1101`, `1120`, `1131`, `brain` string). No remote branch
   holds unmerged attestd/runner/helper work except stale sync-wip snapshots from 2026-10-26 (`p6-b6-link`,
   `kimi/p6-chatgpt-provider`, the latter only deletes link.py). So **R1-R13 are NOT STARTED anywhere.**
5. **A dependency the design note missed: the charter core.** SI plan 4.7 (`.cache/si-design/PLAN.md:788-794`)
   says attestd "fetches the charter core from sbox (charter.get on attest.sock)" and puts it first in every
   call's system text; brain AMENDMENT 6 (`brain PLAN:1577`) moves the charter core into sbox. The store is SI7
   `src/trader_safebox/consent/charter.py` (`si-design PLAN:2008-2016`). No branch has `src/trader_safebox/consent/`.
   PR #31 composes production with `charter_hash=None` (`src/trader/sys/service/brain.py:260` on PR31) and its
   runtime refuses every call without it (`runtime.py:217`). So any REAL decision/forecast call (B12 acceptance)
   needs the charter source. The design note's R1-R13 list does not name it. I call it **R14 (charter source)**.
6. **The "shared harness" is AR-P-06.** M§84 itself (master-prompt.md:256) only lists the phases. The shared
   harness wording is AR-P-06 "6 ChatGPT provider, shared harness" (ARCHITECTURE.md:356). The runner
   (`src/trader_harness/supervisor/*`) docstrings say "Phase 6 (AR-P-06)" (design note section 1).
7. **Reverse dependency worth knowing.** P5-E0's formal prerequisites include B12 (ROADMAP #67 "P4-V, LX-V, B12
   (P5 AMENDMENT 1)"). B12 is the P7/P8 router acceptance. Under the 2026-10-29 rule this is FORMAL-ONLY for P5,
   but it shows the circle: P7/P8 acceptance needs P6 runtime pieces, and the P5 plan formally waits for B12.

---------------------------------------------------------------------------------------------------

## 1. Legend

- **CODE**: needs a component not on origin/main. Named, with branch/PR and whether anyone works it now.
- **MERGED**: the component is on origin/main (path cited). Not a blocker.
- **FORMAL-ONLY**: only an earlier phase's formal exit or a plan ordering rule. Not a blocker since 2026-10-29.
- **CALENDAR**: own soak/observation wall time. (None binding here; see 0.2.)
- **USER-ACT**: router command, sign-in, approval or paid step only the user does.

---------------------------------------------------------------------------------------------------

## 2. Shared runtime chain (the components phases 7, 8 and 9 all wait for)

Owner of every row: Claude 85437152 since 2026-10-29 17:00 (ROOT stopped). "Active" = someone is building it now.

| Id | Component | Files | State | Phase label | Active? |
|---|---|---|---|---|---|
| R1 | attestd non-attested run kinds (FORECASTER, PROBE, STATUS, VERSION; ADVISOR per U8) | `src/trader_safebox/attestd/{protocol,server}.py` | NOT STARTED (`protocol.py:157` takes only `wire.CallKind`) | P6 / SAFE_BOX | no |
| R2 | `CallOutput v1` reply, sealed memfd, closed `CallFault` codes | `attestd/{protocol,server,call_fault_execution}.py` | NOT STARTED | P6 / SAFE_BOX | no |
| R3 | `deciders.toml` rows (account entries, status/version/login/logout argv, agy settings, caps) + schema placement S1/S2 + loader | `attestd/data/deciders.toml`, `spawn_profile.py`; `brain_specs.DECIDERS_PROFILE_SHA256` in the same commit | NOT STARTED | P6 / SAFE_BOX | no |
| R4 | B5's forbidden env prefixes in `spawn_profile._check_environment` | `attestd/spawn_profile.py` | NOT STARTED | P6 / SAFE_BOX | no |
| R5 | helper account-entry check (D1 union ancestor rule) | `deploy/router/brain_spawn_helper.py` | NOT STARTED | P6 / IMAGE | no |
| R6 | helper PTY sign-in launch mode + Remove step | `brain_spawn_helper.py` | NOT STARTED (`_launch` refuses > 300 s, no PTY path) | P6 / IMAGE | no |
| R7 | attestd sign-in relay + sign-in frames | `attestd/signin.py` (new), `protocol.py`, `server.py` | NOT STARTED | P6 / SAFE_BOX | no |
| R8 | attestd owned-pipe drainer, live sign-in stop, answer extractor, rendered-prompt count | `attestd/drain.py` (new) | NOT STARTED | P6 / SAFE_BOX | no |
| R9 | helper uid-wide orphan sweep | `brain_spawn_helper.py` | NOT STARTED | P6 / IMAGE | no |
| R10 | helper agy settings writer (Gemini only) | `brain_spawn_helper.py` | NOT STARTED | P6 / IMAGE | no |
| R11 | production `RootPolicy` + root supervisor brain table, uids 1101/1102/1120/1131/1132 | `deploy/router/supervisor.py` (exists only in PR #25, no brain rows), `brain_spawn_helper.py` | NOT STARTED (base L9 supervisor in PR #25, unmerged, conflicts with main) | P6 / IMAGE (B10) | no |
| R12 | Phase 6 runner: lift GROK-only/DECISION-only `CallContext` (`attest_client.py:236-244` on main), concrete `CallPort`, `__main__` + process_guard, sign-in client, post-sign-in sequence | `src/trader_harness/supervisor/{attest_client,runner}.py`, `__main__.py`, `signin.py` (new) | NOT STARTED | P6 (AR-P-06) | no |
| R13 | architecture + gate: PRV-02/SCOPE-PROVCRED (`contracts.py:695-701` deferred row) incl. `antigravity-oauth-token`, AR-B-11-SPAWN, M66, ARM64 spot tests, root-native gate step | `tests/architecture/rules/{contracts,scope}.py`, `pyproject.toml`, `scripts/linux_gate.py` | NOT STARTED | P6 / shared | no |
| R14 | charter source: SI7 charter-core store + sbox `charter.get` on attest.sock (+ SI6 ForecastPreparer for PR31's production composition) | `src/trader_safebox/consent/charter.py` (SI7), sbox service; `peers.toml:45,53,111` already declares `charter.get` | NOT STARTED (no `consent/` on any branch) | SI lane (HANDOFF files SI2-SI5 under P6; SI6/SI7 have no board row: phase label UNVERIFIED) | no |
| B10 | image 0.2.1 ROLE=brain: entrypoint ROLE dispatch, supervisor brain table, `health-brain.sh`, `trader_release cli-install/cli-activate`, `scripts/container_checks.py` C8-C14 | `deploy/router/*`, `scripts/` | NOT STARTED; needs L9/L10 base from PR #25 (unmerged) | P6 L9/L10 base + brain plan B10 | no |
| GC | container gate (c) `linux_gate.py container` | `scripts/linux_gate.py` (subparsers :1489-1510 on main: image, gate, pytest, tool, arm64, lock, run, inner) | NOT STARTED on any branch | tooling (LX) | no |
| L12 | early portal app (health, market, Trade page; routes, templates) | `src/trader_dash/` (main has only `__init__.py`, `py.typed`) | NOT STARTED on any branch | LX lane (ROADMAP #43); phase label UNVERIFIED | no |
| B11 | Brains tiles, sign-in modal, account switch, discussion room, decision log | `src/trader_dash/` routes, `tests/unit/dash/test_brains*.py` | NOT STARTED (needs L12; PR #26 has only `trader_domain/portal_view.py`) | brain plan B11 / P17 overlap (both Claude now) | no |
| CORE | B7/B8 core: link server, provider book, account book, budgets, settings, canary gate, cycle, pool | PR #31 (`src/trader/agent/brain/*`, `sys/service/brain*.py`) | IN PR #31 (draft, Claude P9 lane, clean merge) | P9 lane | yes (Claude) |

What IS on main (MERGED, not blockers): B5 specs/parsers/fixtures for claude_cli and agy_cli
(`src/trader_domain/brain_specs.py:483` CLAUDE_SPEC, `:564` AGY_SPEC; `brain_cli.py`; CAPTURED S01, S02, S10 for
both in `tests/fixtures/brain/{claude_cli,agy_cli}/`), `src/trader_harness/providers/{claude,gemini}/prep.py`,
the attestd skeleton (`server.py`, `protocol.py`, `slots.py`, `spawn_profile.py`, `call_fault_execution.py`), the
root helper kernel (`deploy/router/brain_spawn_helper.py`, entry point HELD), the bounded runner
(`src/trader_harness/supervisor/{runner,link,env,attest_client}.py`), `providers_state.py`,
`guard_wire.AuthorityStatementV1` (`src/trader_domain/guard_wire.py:682`) and its sbox decoder
(`src/trader_safebox/wire.py:561`), `scripts/linux_uid_peer_fixture.py`.

---------------------------------------------------------------------------------------------------

## 3. Phase 7 (Claude provider, claude_cli)

### 3.1 Done
- On main: B5 (spec, parsers, S01-S26, CAPTURED S01/S02/S10), `providers/claude/prep.py`; full strict gate
  P6-PRIMITIVE-CENSUS-COHERENT-FINAL A/B 37885 GREEN on those pins (p7p8_map correction 3).
- PR #46 (draft): fake CLIs (T1), login corpus L01-L21 (T2), account matrix 113 rows (T3), `brain_canary.py` (T4),
  agy unverified rows (T5), `brain_status.py` + `providers/claude/status.py` (M§80 map). 66/66 mutants killed;
  Linux broad 5462 pass (PR body, `.cache/claude-85437152/p7-p10/P78-3/`).
- PR #42 (draft): AR-P-07/08 and owner docs aligned; exit-name proposal in
  `.cache/claude-85437152/p7-p10/P78-1-docs/exit-names-proposal.md`.

### 3.2 Remaining, classified

| Item | Class | Needs (exact) |
|---|---|---|
| Merge PR #42 and PR #46 | MERGED deps only | main only; run the authoritative gate, integrated review, verified merge |
| T7 doc corrections (D1/D2) | FORMAL-ONLY | waited for "ROOT acknowledgement"; Claude now owns P6, so the lead can record D1-D4 itself |
| B6 end-to-end S01-S26 through runner -> attestd -> helper with fake CLIs; T-S1..T-S7; property file 4 (runner half) | CODE | R1, R2, R3, R4, R5, R8, R9, R11 (RootPolicy part), R12; owner Claude; not started |
| PTY sign-in relay (phishing/password refusal, TTL kill) | CODE | R6, R7, R12 |
| B6 mutation subset M14-M29, M35-M37, M58-M68, M73 (ROOT-side rows) | CODE | R5-R9, R11, R12, R13 (design note section 10) |
| arm64 spot tests for spawn/socket/PTY; root-native gate step | CODE | R13, GC |
| Pre-call account check in production (D1) | CODE | R3 + R5 (prep.py stays the oracle) |
| Canary on the router (`canary_pass`) | CODE + USER-ACT | CORE (PR #31 canary gate, `CURRENT_CANARY_REQUIRED`), R1 (PROBE kind), R12, R14 (charter), B10; user sign-in |
| Release pin: install 2.1.292 at `/data/bin/claude_cli/2.1.292`, measure `tree_sha256`, fill `deciders.toml` and `CLAUDE_SPEC` | CODE + USER-ACT | B10 (`trader_release cli-install`); download approved 2026-10-29 (answer 4), so only the transfer and BR steps remain |
| Portal tile + sign-in modal + enable with chip | CODE | L12 + B11 |
| HB1-HB5 hardening (ROADMAP #53-57; B12 needs HB5) | CODE | B11 (and B6/B10 for HB1's T-S/C8-C14 re-run) |
| B12 router acceptance: one cycle with Claude PREDICTION records, C8-C14 subset, portal tiles/pool/discussion room | CODE + USER-ACT | everything above + CORE + B9 discussion room (PR #31 lane) + BR0-BR5 + sign-in |
| Register `PHASE_EXIT_NAMES[7]` | MERGED deps only | `keys.py:142-147`; hot file shared with PR #20/#41/#31 (all Claude now): serialise |
| `auth_soak_days = 14`, PRB-01..07/18, VP-01, `lockdown_violations` | VOID | RULES-PRECEDENCE; not CALENDAR |
| P6 formal exit before P7 exit (M§84) | FORMAL-ONLY | not a blocker since 2026-10-29 |
| Confirm Claude "extra usage" is off | USER-ACT (recommended, not a gate) | his claude.ai settings |

### 3.3 Exit criteria
- AR-P-07 on main (ARCHITECTURE.md:357): PRB-01..07, 18; VP-01; `lockdown_violations = 0`; `auth_soak_days = 14`.
  All VOID. PR #42's rewrite (its :357) moves acceptance onto B5, B6, B12, M§79 step 5, M§80.
- Plan acceptance: B5 (brain PLAN:812-855) gate GREEN with CAPTURED S01/S02/S10-S11; B6 (:857-946) gates (a)+(b)
  GREEN plus the mutations; B12 (:1200-1234) router acceptance.
- `keys.PHASE_EXIT_NAMES` has only phases 1 and 4 (keys.py:142-147 on main and on every lane branch).
- Proposed names (from the P78-1 proposal, unchanged): `fixture_matrix_captured`, `runner_scenarios_pass`,
  `mutations_killed`, `arm64_spot_green`, `m80_statuses_mapped`, `secrets_absent_from_logs`,
  `official_signin_connected`, `enable_with_chip_journaled`, `canary_pass`, `router_cycle_predictions`, plus
  COMMON (`regression_green`, `docs_updated`, `user_approval`). Add: `charter_bound` (every call's system text
  starts with the stored charter core; `charter_core_sha256` matches) because of R14.

### 3.4 Can Phase 7 close fully now? NO.
Minimal set it waits for: R1, R2, R3, R4, R5, R6, R7, R8, R9, R11, R12, R13, R14, B10 (on the PR #25 L9/L10 base),
GC, L12, B11, HB1-HB5, CORE (PR #31 merged), the B9 discussion room (for the B12 portal check), then the user's
BR0-BR5 and sign-in. None of these is being built by anyone right now; all are Claude's.
Parts that CAN close now (no P5/P6 need): PR #42 and PR #46 merges, exit-name registration, the Claude-side
mutation tables.

---------------------------------------------------------------------------------------------------

## 4. Phase 8 (Gemini provider, agy_cli; local model see 4.4)

### 4.1 Done
- On main: B5 agy spec/parsers/fixtures (CAPTURED S01, S02, S10; S13-S17 SYNTHETIC), `providers/gemini/prep.py`
  (`merge_settings`, `settings_refusal` oracles), `brain_catalog` NOT_ALLOWED chip.
- PR #46: agy fakes, login cells (accounts.google.com paste-code), matrix rows incl. agy root-uid refusal,
  `providers/gemini/status.py`, telemetry/auto-update rows marked UNVERIFIED.

### 4.2 Remaining, classified

| Item | Class | Needs (exact) |
|---|---|---|
| Everything in Phase 7's list for agy_cli | CODE | same R1-R9, R11-R14, B10, GC, L12, B11, HB, CORE |
| agy settings applied before each call (`toolPermission` strict, `useG1Credits` false) | CODE | R10 (+R3 settings rows) |
| Auto-update off proven on the pin; no telemetry-off claim | CODE + USER-ACT (one router observation) | R10, B10; capture on the router |
| `never_decides_alone`: repair for agy's CAPTURED runner-side schema break (s02 -> ABSTAIN `PROV.INVALID_OUTPUT`) | CODE (P9 lane, not P5/P6) | change in PR #31 `cycle.py:517-555`, `budget.py:126-193` + lead decision U9 on the repair message (design note section 8) |
| agy pin: move from 1.3.5 (no longer served) to the current release | USER-ACT done | user approved the current release download (readme-answers 2026-10-29 answer 4). Code: `AGY_VERSION_PIN` (`brain_specs.py:84`), `deciders.toml`. Whether CAPTURED S01/S02/S10 must be re-captured on the new pin: UNVERIFIED |
| Quota/model texts S13-S17 CAPTURED (`m80_statuses_mapped` extra condition) | USER-ACT approved + wall time UNVERIFIED | real calls approved; a quota text appears only when a quota is actually hit |
| Enable Gemini knowingly with NOT_ALLOWED chip | USER-ACT (approved in advance) | B11 enable route + journal |
| Gemini sign-in from portal (paste code) | USER-ACT | R6, R7, R12, B11 first |
| B12: one cycle with PREDICTION records from Claude, then Gemini | CODE + USER-ACT | as Phase 7 |
| P7 formal exit before P8 (M§84) | FORMAL-ONLY | not a blocker |

### 4.3 Exit criteria
- AR-P-08 on main (ARCHITECTURE.md:358): "Gemini slot ... DISABLED", `prb15_thresholds_met`,
  `gemini_enabled_without_prb12 = false`. VOID/SUPERSEDED (gemini-priority-2026-10-23, RULES-PRECEDENCE).
  PR #42 rewrites it (B5, B6 for agy, single repair/abstention/seat fallback, B12 Claude-then-Gemini).
- Proposed names (P78-1 proposal): `fixture_matrix_captured`, `runner_scenarios_pass`, `mutations_killed`,
  `arm64_spot_green`, `m80_statuses_mapped`, `secrets_absent_from_logs`, `official_signin_connected`,
  `enable_with_chip_journaled`, `settings_applied`, `canary_pass`, `never_decides_alone`,
  `router_cycle_claude_then_gemini` + COMMON. Add `charter_bound` as for Phase 7.

### 4.4 The local model
- RD-Q-02 (2026-10-09) put it in Phase 8; ARCHITECTURE AR-P-08 on main keeps it there.
- The user's later answer (readme-answers 2026-10-29, "Phase 9 scope", answer 3) lists "the local model" among the
  B13/B14 waves that Phase 9 must wire. Reading: the later answer governs, so the local model is a Phase 9 (B14)
  item. This is an interpretation: RD-Q-02 was not explicitly revoked (UNVERIFIED). Record the reading in
  readme-answers with the P8 exit, or ask once at the P8 user_approval.
- If kept in Phase 8: add `local_model_connected`, `local_role_limits_tested`; then P8 also waits for B14-local
  (section 5).

### 4.5 Can Phase 8 close fully now? NO.
Minimal set: Phase 7's set + R10 + the PR #31 U9 repair fix, then Gemini sign-in and enable. Real P5 code: none.
Real P6 code: R1-R13 (+R14 SI). All Claude's, none active.

---------------------------------------------------------------------------------------------------

## 5. Phase 9 (multi-AI routing and ensemble)

Scope by the user (readme-answers 2026-10-29 answer 3): closes only with EVERY provider of the brain plan wired into
routing and the ensemble: Codex, Claude, Gemini, plus B13 (Grok, Copilot) and B14 (Kimi, local model), each with
his sign-in. B15 (Mistral) is opt-in only; DeepSeek was removed 2026-10-23. So B15 is out.

### 5.1 Done
- PR #31 (draft, clean merge onto main): B7 link server, provider book, account book + C13 switch rules, budgets,
  settings, journal, admin verbs, kernel-peer loopback test (`tests/integration/brain/test_core_runner_loopback.py`,
  `18bcba079`); B8 cycle, pack, pool, routing; C24 single repair for core-invalid answers. 57 files, +14,225.
- Main: `providers_state.py`, B2/B3/B4 domain modules, codex_cli and grok_cli specs/parsers/corpora (PR13).

### 5.2 Remaining, classified

| Item | Class | Needs (exact) |
|---|---|---|
| Finish B7: mutations M30, M32, M33, M62, M69-M71, M75, M78; journal-before-effect crash; SIGTERM mid-write | MERGED deps only | main + PR #31 |
| B8 rest: `labels.py`, `scores.py`, `readviews.py` (absent on every ref), daily 00:30 snapshots, CLIMATOLOGY/NAIVE MOMENTUM baselines, SelfReview builder (AMENDMENT 3), BrainProject, knowledge-card selection (AMENDMENT 2), PROMPT_SET_BP1, `test_cycle_replay.py` | MERGED deps only | main (Phase 3 MarketClient) + PR #31 |
| BR-AUTH: DecisionV1 `authority` sub-object + validator | MERGED deps only | `guard_wire.py:682`, `trader_safebox/wire.py:561` on main |
| BR-AUTH test leg "then SI6A's authority.register with a fake ledger" | CODE | SI6A (attestd authority; ROADMAP 75+2; needs SI6, B10) - not started |
| B9 `discussion.py` (absent everywhere), advisor.v1 appends, injection corpus | MERGED deps only | B8 (PR #31) |
| Worker-graph identity BR-REF-20261026 (`worker_work_id`) | MERGED deps only | PR #31 `brain_work.py` (PR #25 adds a file of the same size; merge-tree PR31 x PR25 shows no conflict there) |
| LE-3 governed weights/calibration, freeze verbs | MERGED deps only | PR #44 (LE1/LE2, Claude, draft) + PR #31 |
| U9 repair fix for runner-side ABSTAIN (agy) | MERGED deps only | PR #31 + lead decision |
| AAL levels (AI_FULL/AI_SINGLE/AI_LOCAL_ONLY/AI_NONE) and AR-P-09 outage scenarios; no decision under AI_NONE | MERGED deps only | provider book (PR #31). Not implemented on any ref (only a risk code mentions it) |
| Production ForecastPreparer + charter wiring (PR #31 `routing.py:6,48`, `brain_cycle.py:3`) | CODE | R14 (SI6/SI7), not started |
| Real runner path for every provider | CODE | R1-R13 (generalise beyond Claude/agy: codex, grok, copilot, kimi rows in R3/R11) |
| B10, GC, L12, B11, HB1-HB5, B12, BR-VB1 | CODE + USER-ACT | as Phase 7 |
| B13 Codex: production runtime beyond the bounded P6 slice (PR13) | CODE | R1-R13, B10, B12 |
| B13 Grok: runtime (spec/parsers/corpus merged PR13) | CODE | R1-R13, B10, B12 |
| B13 Copilot: spec rows, parsers, prep module, CAPTURED S01/S02/S10-S11, remove `_never_true` (keys.py:440), EARLY_BRAIN_PACKAGES row | CODE (not started; no COPILOT_SPEC on any ref) + USER-ACT | B12; captures need real calls (approval scope for non-Claude/agy providers UNVERIFIED); sign-in |
| B14 Kimi: spec, EXTRACT mode, 15 deny rules, lockdown; `_never_true` keys.py:441 | CODE (not started) + USER-ACT | B13; NOT_ALLOWED chip, user enables; sign-in |
| B14 local: `providers/local/ollama.py` (only `__init__.py` exists), SCOPE-NET grant row, ollama supervisor service as ai-local in the brain role, BR6 memory after O3 measurement | CODE + USER-ACT | B10 (IMAGE service), download approval for Ollama + model blob (not given), router measurement |
| Per-provider CLI bundle downloads other than Claude/agy (codex, grok, copilot, kimi) | USER-ACT | per-download approval (B10 rule); only Claude and agy are approved |
| Per-provider sign-in from the portal (codex, grok, copilot, kimi) | USER-ACT | B11 first |
| B16 dry-run every FINAL (pure part: `intent.py`, RiskDryRun Protocol, RISK_REF, `risk_feedback`) | MERGED deps only | `RiskGate.dry_run` on main (`src/trader/risk/engine.py:957`, `risk_ports.py:379`) |
| B16 composition wiring of RiskEngine into the core service | CODE | P5 E17-type wiring: exists only in PR #41 (`src/trader/sys/service/risk_wiring.py`, `entry_publication.py`); main's `sys/service` has none; owner Claude, inactive |
| B17 decisions to PAPER orders | CODE | P5 components: `execution/{intake,dispatch,oms,rate}.py`, `bus/outbox.py` (PR #20/#41), PaperVenue (`adapters/paper/*`, PR #41), E16/E17/E18 (AdminApi on core.sock, early-brain PAPER intake on tool.sock): not started; owner Claude, inactive |
| LE-7 routing order and debate count | CODE | LE5 <- LE4 <- B17/E19 (P5) |
| P8 formal exit before P9 (M§84) | FORMAL-ONLY | not a blocker; but P9's own scope needs P7/P8 RUNTIME (real dependency) |

Scope note (UNVERIFIED, lead decision): AR-P-09 (ARCHITECTURE.md:359) lists Router, Budget, ProvMgr, AAL,
ensemble modes, ProvPerf, first GOVERN cycle. It does not list B16, B17 or LE-7. The brain plan files B16/B17 as
Stage C/D hookups after P4/P5 (PLAN:1277, :1301; ROADMAP #90, #99 in stages S6/S7). Proposal: Phase 9's exit
excludes B16, B17 and LE-7; Phase 10 waits for B16/B17 through OP9/OP10. "First GOVERN cycle" has no brain-plan
task; RISK_GOVERNOR AI writes are void (brain PLAN:56). Treat it as void or define it (UNVERIFIED).

### 5.3 Exit criteria
- AR-P-09 on main (:359): `aal_scenarios_pass = all`; `invented_decisions = 0`. Not void; still the master-prompt
  aligned row.
- Plan acceptance: B7 (PLAN:948), B8 (:1005, gate (a)+(b) GREEN and the integration replay PREDICTION/label counts),
  B9 (:1057, gate GREEN), B13 (:1236, gate GREEN + per-provider portal sign-in), B14 (:1255, gate GREEN + memory
  under cap), HB1-HB5 (:1332), V-B after B12 (:1323).
- Proposed `PHASE_9_EXIT_NAMES`: `aal_scenarios_pass`, `no_invented_decisions`, `cycle_replay_counts`
  (B8 replay), `discussion_rounds_green` (B9 quorum/fallback hops, injection corpus), `single_repair_abstention`
  (C24 + readme 2026-10-15, including the agy runner-side case), `all_providers_wired` (codex, claude, agy, grok,
  copilot, kimi, local: spec, parsers, CAPTURED fixtures, prep, routing), `all_providers_signed_in`
  (portal sign-in + canary per provider), `hardening_hb1_hb5_green`, `mutations_killed`, `arm64_spot_green`,
  `container_gate_green`, `verifier_vb1_closed`, `router_cycle_all_providers`, + COMMON.

### 5.4 Can Phase 9 close fully now? NO.
Minimal set: Phase 7 + Phase 8 sets (R1-R14, B10, GC, L12, B11, HB), the PR #31 rest (B7/B8/B9, BR-AUTH, worker
graph, AAL, U9), PR #44 + LE-3, SI6A (BR-AUTH test leg), B13 Copilot and B14 Kimi/local code, and the user's
downloads approvals (codex, grok, copilot, kimi, Ollama), sign-ins and enables. No Phase 5 component is needed IF
B16/B17/LE-7 are filed outside Phase 9 (proposal above).
Parts that close now: B7 rest, B8 rest, B9, BR-AUTH (minus SI6A leg), worker graph, AAL, U9, LE-3 (after #44) -
all on main + PR #31 only.

---------------------------------------------------------------------------------------------------

## 6. Phase 10 (AI opportunity detection, OP0-OP14 + V10)

### 6.1 Done
- OP0 guardrails on main (PR23/PR24): `scope.py` `_PHASE_10`, contracts AR-P-10-INTEL/PLANS/ROOT-ONLY,
  `plans_static.py` PLN-1..10 (op-order.md section 1).
- Lane E L0 parts of OP6 and OP7 on main (PR24): `plan_vocab.py`, `arming.py`, `plan_eval.py`, `scan_*.py`,
  `btc_state.py`, `surge.py`, `regime_v1.py`, `tests/unit/trigger/`, `tests/unit/scanner/`.
- LR-1..LR-10 lead readings recorded (P10 PLAN:2573-2985).
- PR #45 (draft, running): OP2 recorded intent fields, FAST limits/gates, DepthFact, leverage preference, review
  guards; now also edits `src/trader/risk/inputs.py` (op-order said to avoid it).

### 6.2 Remaining, classified (P10 PLAN section 6.0, :672-694, read under the new rule)

| Item | Class | Needs (exact) |
|---|---|---|
| OP1 universe/authority corrections, key namespaces | MERGED deps only | OP0 (main). Collision: `keys.py` also edited by PR #31, #20, #41 (all Claude): serialise |
| OP2 (finish PR #45; OP2b keys) | MERGED deps only | P4 R14 merged; OP2b keys after OP1. Collision: PR #45 x PR #41 conflict in `risk_evaluate.py`, `risk_replay.py`; both edit `risk/inputs.py` |
| OP3 PLAN origin in intake, tx1 PLAN_EXPIRED, E14 touch ref, manual lock, outbox events | CODE | `execution/intake.py`, `dispatch.py`, `bus/outbox.py` (PR #20/#41, unmerged); P5 E14 execution tools and E17 manual intake (not started). "P5 E19" in the plan table is FORMAL-ONLY (hot-file ordering) |
| OP4 stream side (ALL_TICKERS, liquidations, aggTrade, partial depth, DepthFact, TickTap, WarmBooks, hot tier) | MERGED deps only | Phase 3 (main). Collision: PR #43 MV/KR WIP (Claude) |
| OP5 OI poll, ratio/basis polls, TapeWriter | CODE | P5 E11 rate governor lanes `execution/rate.py` (PR #20/#41). Collision: PR #41 edits `market_client.py`, `market_endpoints.py` |
| OP6-R / OP7-R (LR items into merged L0) | MERGED deps only | main; proposal awaiting lead adoption (LR-10 item 1 (a)) |
| OP6-C ParamSpec bindings, `intent_of_plan` | MERGED deps only after lanes merge | OP2 (PR #45), LE2 (PR #44); hot V1/V2 need OP4; `plan_records.py`/`plan_ports.py` move with OP11 |
| OP7-C ParamSpec, ADOPT cards, S5 producer, NIS-C09, GLOSSARY `rgm_` | MERGED deps only after lanes merge | OP4, LE2 (PR #44), PR #42 (GLOSSARY) |
| OP8 scout service (uid 1004, scout.sock, barstore) | CODE + USER-ACT | L9 supervisor `deploy/router/supervisor.py` (PR #25, unmerged, conflicts with main); SCOPE-NET rows in `scope.py`; GC container leg (not started); then the labelled router soak (user runs it; P10 PLAN:1401) |
| OP9 core intel (hot lane, RegimeKeeper, BtcWatch, OppEngine, candidates) | CODE | OP7, OP8, P4 R11 (merged), B16 (needs PR #41 RiskEngine core wiring) |
| OP10 brain hookup (plan block, ArmingV1, arming cycle) | CODE | B17 (P5 PAPER path), OP6, OP9, LE3 |
| OP11 ArmingBook, PlanBook, TriggerEngine, store migration | CODE | OP3, OP6, OP9, OP10; P5 E11-E13 (ExecEngine/dispatch/OMS in PR #20/#41; E12 protection/guard jobs and E13 recon not found on any ref: `src/trader/recon/` is only `__init__.py` on PR #41); LE5 (<- LE4 <- B17 + E19) |
| OP12 RuleBook and lineages | CODE | OP11, LE5, LE6 |
| OP13 FastLane, prepared entries, SpareWriteConnection, `linux_gate.py perf` | CODE + USER-ACT | OP12; P5 E14 and E17; P5 E7 transport write-path amendment; `perf` subcommand (not on any ref); M0 router numbers F02/F05/F06 (user runs, ~30 min, P10 PLAN:659) |
| OP14 MissedLedger, PathLabeller, views | CODE | OP11-OP13, LE4 |
| V10 exit: gate twice, arm64, perf, all mutations, scope scan, report | CODE (after all above) | all OP tasks |
| V10 router checks `ctl scan top`, `ctl plans status`, `ctl bench trigger` + approval | USER-ACT | P10 PLAN:1916-1917 |
| OP0 "brain B12 merged" | FORMAL-ONLY | hot-file serialisation, not a blocker |
| M§85 "Phase 11 code starts only after Phase 10 passes" | FORMAL-ONLY for P11; not a P10 blocker | - |

### 6.3 Exit criteria
- AR-P-10 on main (:360): "Full OP0-OP14 and V10 evidence required; Phase 11 and shared hardening remain separately
  tracked". Tests: OP0 contracts and PLN-1..10; deterministic ids, replay, fail-closed authority and risk checks.
- Plan acceptance: each OP's "Acceptance" line (gate GREEN, arm64 where listed, container for OP8, perf for OP13),
  V10 (:1909-1918).
- Proposed `PHASE_10_EXIT_NAMES`: `op_tasks_green` (OP0-OP14 gates, arm64/container/perf where listed),
  `pln_guards_green` (PLN-1..10 and AR-P-10-* re-run at V10), `fail_closed_authority` (no fire without valid,
  unexpired brain authority; expiry fails closed), `deterministic_replay`, `perf_fire_path_p99`
  (p99 < 1 ms local fire path), `mutations_killed`, `scope_scan_clean` (named grant rows only, no new signed
  endpoint), `report_matches_code`, `router_soak_recorded` (M0 + OP8 soak numbers), `router_ctl_checks`
  (the three ctl commands) + COMMON (`user_approval` = his V10 approval).

### 6.4 Can Phase 10 close fully now? NO.
It needs most of Phase 5's remaining code, by name: `execution/intake.py`, `dispatch.py`, `oms.py`, `rate.py`,
`bus/outbox.py` (PR #20/#41), the RiskEngine core composition (PR #41 `risk_wiring.py`), PaperVenue (PR #41),
E12 protection/guard jobs, E13 recon/start recovery, E14 execution tools, E16/E17 (AdminApi on core.sock, manual
intake), E18 early-brain PAPER intake, the E7 transport write path for the spare connection; plus B16, B17, LE4,
LE5, LE6 (learning lane, not started), the L9 supervisor (PR #25) for OP8, the container and perf gate subcommands,
and the user's M0 benchmark, OP8 soak and V10 checks. Phase 5's FORMAL exit is not needed; its components are.
Parts that close now: OP1, OP2 (PR #45), OP4, OP6-R/OP7-R, OP6-C/OP7-C (after #44, #45, #42 merge).

---------------------------------------------------------------------------------------------------

## 7. Merge collisions (git merge-tree, read-only)

| Pair | Result |
|---|---|
| each lane PR (#31, #42, #44, #45, #46) vs origin/main `49bafc04c` | clean |
| PR #46 x PR #42 | clean (PR #46 carries `a551ce7b6` as cherry-pick `a5bbee00c`) |
| PR #46 x PR #31 | clean |
| PR #45 x PR #41 | CONFLICT `src/trader_domain/risk_evaluate.py`, `src/trader_domain/risk_replay.py`, HANDOFF |
| PR #45 x PR #20 | HANDOFF only (both edit `src/trader/risk/inputs.py`; auto-merged) |
| PR #31 x PR #41 | CONFLICT `src/trader/sys/service/app.py`, HANDOFF |
| PR #31 x PR #25 | CONFLICT AGENTS.md, HANDOFF, pyproject.toml (not `brain_work.py`) |
| PR #25 vs main | CONFLICT AGENTS.md, HANDOFF, pyproject.toml; 404 behind |
| PR #20 / #41 vs main | HANDOFF (and readme-answers for #41) |
| `keys.py` | edited by PR #20, #41, #31; needed by OP1, OP2b and every exit-name registration |

(PR #45 pairwise checks ran on `1e9e2a458`; its head moved to `33799a53b` while mapping.)

---------------------------------------------------------------------------------------------------

## 8. User acts (consolidated, phases 7-10)

Already approved (readme-answers 2026-10-29 answer 4): Claude bundle (~251 MB) and agy current release (~59 MB)
downloads; subscription-quota calls for canary, acceptance cycle and quota/model captures; enabling Gemini.

Still his:
1. P0 two-container socket probe on the router (BR-O1, ~10 min; ROADMAP S0 row BR-O1).
2. Q12: the trial CLIs were signed in inside trader-vps on 2026-10-25; the plan wanted them signed out before the
   vault key (brain PLAN:154, :1463). Whether a vault key already exists on the router: UNVERIFIED. Decide sign-out
   and re-sign-in into trader-brain.
3. BR1-BR5 RouterOS: firewall, trader-brain container, envlists, memory/CPU limits (brain PLAN:214-288).
4. Sign-ins from the portal: Claude (ai-claude 1101), Gemini paste-code (ai-agy 1102); for Phase 9 also Codex,
   Grok, Copilot, Kimi.
5. Enable each provider with its chip (Claude, Gemini approved; Kimi NOT_ALLOWED needs his explicit enable), set
   models, enable the early brain at the ramp (C33).
6. Download approvals not yet given: codex, grok, copilot, kimi CLI bundles; Ollama + model blob (B14).
7. Real-call approval for B13/B14 provider captures (answer 4 named the Claude/agy steps; scope for other providers
   UNVERIFIED).
8. Recommended: confirm Claude extra usage is off.
9. Phase 10: M0 router benchmark + 10-minute soak (~30 min), OP8 labelled router soak, V10 `ctl` checks.
10. Each phase's `user_approval` exit row; approve the exit names (one question per phase at exit time).

---------------------------------------------------------------------------------------------------

## 9. Proposed slices (Claude-buildable; order)

1. Now, no P5/P6 code: merge PR #42, #46 (gate, integrated review, verified merge); PR #44; PR #31 rest (B7
   mutations, B8 labels/scores/readviews/baselines/SelfReview/knowledge cards/BP1/replay, BR-AUTH, B9, worker
   graph, AAL, U9 agy repair) -> merge PR #31; LE-3.
2. Now, P10: PR #45 (OP2) -> OP1+OP2b in one `keys.py` slot after PR #31 -> settle PR #43 -> OP4 -> OP6-R/OP7-R ->
   OP6-C/OP7-C.
3. P6 runtime slice for 7/8/9 (Claude now owns it): R3+R1 -> R11+R12 -> R2+R8 -> R5 -> R6+R7 -> R9, R10 -> R13
   (design note order, :443-444), plus R14 (SI7 charter store + charter.get), GC container gate.
4. Image/portal slice: rebase/merge PR #25 (L9/L10 base) -> B10 brain role + C8-C14 -> L12 early portal -> B11 ->
   HB1-HB5.
5. Router slice (user acts in section 8) -> B12 -> P7 exit -> P8 exit (exit names registered, approvals).
6. B13 Copilot, B14 Kimi/local code + sign-ins -> BR-VB1 -> P9 exit.
7. P5 components needed by P10 (E11-E19 remainder, B16 wiring, B17, LE4-LE6) -> OP3, OP5, OP8 (needs PR #25),
   OP9-OP14 -> V10 -> P10 exit.

---------------------------------------------------------------------------------------------------

## 10. UNVERIFIED

- Phase labels of L12, SI6, SI6A, SI7 (HANDOFF files L9/L10 and SI2-SI5 under P6; these have no board row).
- Whether the local model stays in Phase 8 (RD-Q-02) or moves to Phase 9 B14 (answer 3 lists it in Phase 9).
- Whether B16, B17, LE-7 and "first GOVERN cycle" belong to Phase 9's exit.
- Whether agy B5 CAPTURED cells must be re-captured on the new (non-1.3.5) pin.
- Whether answer 4's real-call approval covers captures for codex/grok/copilot/kimi.
- Whether a vault key exists on the router (Q12 ordering).
- Whether pushing CLI bundles to the router counts under the 2026-10-27 autonomous-deploy authorisation.
- Router reachability right now (laptop on the home network).
- P5 E12 protection/guard jobs: not found on PR #20/#41 by file name; deeper search not done.
- A ctl-based sign-in path instead of the B11 portal (PR #31 has account/sign-in admin verbs) is a possible
  shortcut for B12; not in the plan; feasibility not checked.
