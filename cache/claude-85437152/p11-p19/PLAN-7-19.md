# PLAN 7-19: one ordered plan to close phases 7-19 and every open PR in scope

Written 2026-10-29 17:46 (+0300) by the planner for Claude session 85437152 (win-naji).
Read-only run. This file is the only write. No git state, gate, router or credential was touched.

Location note: the task named `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/PLAN-7-19.md`.
The harness refused that path (this session runs in the linked worktree
`.claude/worktrees/project-status-remaining-dd262f`), so the plan is here, in the same relative
git-ignored path of this worktree. The lead should copy it to the canonical cache path.

User voice for this run (relayed): «ابدا برضو قفل من ١١ الى ١٩ اقفال تام وانهاء تام لكل اللي مقفل».
The computed task widens it to 7-19 and to every open PR except PR20, PR25, PR41. The user's
earlier rows on main already give 7-10 to Claude (readme-answers 2026-10-29 sections), so 7-19 is
consistent with his words. Phase 20 is NOT closed here; PR30 and PR34 are merged as bounded pieces only.

---------------------------------------------------------------------------------------------------

## 0. Inputs, base and what I checked myself

- Base: origin/main `49bafc04c` (17:00 "docs: stop ROOT and hand off all unfinished work to Claude"),
  refetched 17:46, unchanged.
- Maps read: `p11-p19/p7_p10_deps_map.md` (base 49bafc04c), `p11-p19/p14_p16_map.md` (base f87b6e9ce)
  (both in the canonical `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/`).
- `p11-p19/critic.md`: ABSENT at 17:46. No critic findings could be applied. I re-checked every map
  claim this plan relies on (below). There are NO maps for phases 11, 12, 13, 17, 18 and 19; I mapped
  them myself from `.cache/p10-design/PLAN.md` (OP15-OP18), `.cache/p12-design/PLAN.md` (BT0-BT22) and
  `.cache/p17-design/PLAN.md` (FN0-FN29).
- Also consulted to name P5/P6 components: `.cache/claude-85437152/p5-p20/p5_map.md` (section 4).

Checks run (read-only):
- `git merge-tree --write-tree` of every in-scope PR against origin/main, pairwise among them, and against
  PR41 (contains PR20) and PR25. Results in section 2.
- Kimi worktrees (`.claude/worktrees/kimi-*`): `git status --porcelain`. Two hold uncommitted work; both
  are byte-identical in their sync-wip snapshots (section 2.3).
- PR43 file-by-file against main (section 2.4).
- Codex activity: no file in `~/.codex/sessions` written after 17:08; no Codex worktree file after 17:09.

### 0.1 Conflict in the premises (lead must know; not a user question)

- The computed task says ROOT Codex 01a18144 is actively working phases 5/6 (PR20, PR25, PR41).
- origin/main says the opposite: readme-answers 2026-10-29 "Claude takes every phase from 5 to 20"
  (`docs/spec/readme-answers.md` ~1394-1420) and HANDOFF board row "ROOT closure and merge
  coordination: STOPPED BY USER; handoff designated to Claude85437152". File times agree (section 0).
- This plan obeys the task constraint anyway: no lane pushes to PR20, PR25 or PR41, and every P5/P6
  component is a named CODE blocker. Its owner is written as "Claude (successor per main 49bafc04c),
  not being built by anyone now". If the lead confirms ROOT is stopped, the blocked P6 brain-runtime
  lane (section 8, B-P6) can start at once.

---------------------------------------------------------------------------------------------------

## 1. Bottom line (honest)

- **No phase among 7-19 can close fully today.** Each one needs at least one component that is not on
  main and that nobody is building right now (mostly Phase 5 E4/E10-E19 and Phase 6 runtime: R1-R14,
  B10, L9/L10 supervisor from PR25, L12 portal), plus USER-ACT steps (router, sign-ins, benchmark,
  drills) and the `user_approval` row.
- **What CAN close now:** 13 of the 14 in-scope PRs can be qualified and merged, or closed with a
  record, without any P5/P6 code (PR28 is split, then closed). Plus about 10 new slices on main-only
  dependencies (exit names, LE0, P11 core, P12 lab kernels, learning pure kernels, P18 kits, P19 power and
  store recovery, container gate tooling, FN0 rest, P10 OP1/OP4/OP6-R/OP7-R).
- **No CALENDAR blocker binds any exit 7-19.** Soak and probe gates are void
  (`docs/spec/RULES-PRECEDENCE.md` "Void because it is an addition": soak 24 h/48 h/7-day, PRB-nn).
  AR-P-13 `paper_soak_days = 7` is void (P12 PLAN :231-236 C15; readme "Live from the first day").
  The only wall-time item is Phase 16's LH5, which needs some recorded paper and shadow data (learning
  PLAN :1484-1489, no duration set: UNVERIFIED how much).

---------------------------------------------------------------------------------------------------

## 2. Open PRs: facts (checked 17:32-17:46)

### 2.1 In scope (all except PR20, PR25, PR41)

| PR | Branch @ head | vs main (behind/ahead) | Conflicts with main | Content | Disposition |
|---|---|---|---|---|---|
| 42 | claude/p7-p8-docs @a551ce7b6 | 18/5 | none | P7/P8 owner docs, AR-P-07/08 rows, doc-alignment test | merge (G2) |
| 46 | claude/p7-p8-providers @4f06a5b3d | 7/9 | none | fake CLIs, login corpus L01-L21, account matrix, canary, M80 status; carries PR42 as cherry-pick a5bbee00c | merge after PR42 (G2); its round-2 workflow is RUNNING (`p7-p10/P78-3-r2`, files at 17:36) |
| 44 | claude/le1-le2 @14a33ea01 | 18/11 | none | LE1/LE2 kernels (22 new files) | merge (G2) + ARM64 list edit |
| 45 | claude/p10-op2 @33799a53b | 15/9 | none | OP2 Phase 4 amendments | finish running round 2 (`P10-2-OP2/round2`), merge (G3) |
| 31 | codex/p9-ensemble @18bcba079 | 9/73 | none | B7/B8 core, C24 repair; edits keys.py, defaults.export.toml, sys/service/app.py | continue; qualify and merge at its next green point |
| 26 | kimi/p17-portal-view @3bea2dcec | 309/6 | HANDOFF, readme-answers | FN0 `portal_view.py` + test, stage-A fixture fix (contains PR36), obsolete AGENTS.md "Phase 17 exception", duplicate readme rows | refresh, drop doc hunks, add guard_view from snapshot, merge (G1) |
| 36 | kimi/p17-history-boundary @1ae52788d | 309/3 | HANDOFF | the stage-A fixture fix; full gate GREEN A/B37886 on 57a46738d | fully contained in PR26 (ancestor); auto-marked merged when PR26 merges |
| 27 | kimi/p18-secret-sinks @c702e0075 | 381/3 | HANDOFF | FN15 `trader/obs/sink_scanner.py`, `tests/security/test_secret_sinks.py`, obs package registration (pyproject, contracts) | refresh, merge (G1); original gate c1ca310ba RED (obs unregistered), repair focused-green only |
| 29 | kimi/p19-outage-model @1780e1987 | 377/2 | HANDOFF | `outage_model.py` + test; original gate c79908a1 GREEN A/B37898; endpoint repair focused-green | refresh, add snapshot edit, merge (G1) |
| 33 | kimi/p19-resume-model @88f60dc83 | 363/1 | HANDOFF | `resume_model.py` + test (pure) | refresh, merge (G1) |
| 30 | kimi/p20-first-run-wizard @87d3b4415 | 377/1 | HANDOFF | `wizard_model.py` + test (pure) | bounded piece, merge (G1); no P20 exit |
| 34 | kimi/p20-release-model @806143dd0 | 363/4 | HANDOFF | `release_model.py` + test (pure) | bounded piece, merge (G1); no P20 exit |
| 28 | codex/p11-position-management @a578b26f4 | 380/55 | HANDOFF, tests/architecture/test_tripwires.py | P11 positions/review runtime; P12 lab kernels BT1-BT3/BT6/BT7/BT9; OLD copy of LE1/LE2 | do NOT merge whole; split into L15 and L16; close with record after both merge |
| 43 | claude/preserve-lanes-20261023 @667104328 | 1238/1 | 15 files | WIP preserve of KR4/MV7/MV14c from 2026-10-23 | hunk review, then close with record (section 2.4) |

### 2.2 Pairwise and ROOT overlap (merge-tree)

- Lane PRs 42, 46, 44, 45, 31 are mutually clean. Kimi PRs conflict with everyone only on `docs/HANDOFF.md`
  (PR26 also `readme-answers.md`). PR28 conflicts with PR44 on all learn_* files (older copy), and with
  several on `test_tripwires.py`.
- Overlap with ROOT branches (not counting HANDOFF): PR45 x PR41 `risk_evaluate.py`, `risk_replay.py`;
  PR31 x PR41 `sys/service/app.py`; PR27 x PR41 `pyproject.toml`, `tests/architecture/rules/contracts.py`;
  PR28 x PR41 `pyproject.toml`, `test_tripwires.py`; PR26 x PR41 `readme-answers.md`. PR25 conflicts
  with main itself (AGENTS.md, pyproject.toml), so its overlap is inherited.
- Hot files that PR20/PR41 also edit: `keys.py`, `pyproject.toml`, `scripts/linux_gate.py`,
  `tests/unit/scaffold/test_linux_gate.py`, `tests/architecture/rules/{contracts,scope}.py`,
  `test_tripwires.py`, `docs/ARCHITECTURE.md`.
- Consequence: strict file-disjointness from ROOT's branches is IMPOSSIBLE for hot files, PR45 and PR31.
  Rule used: our lanes merge into main; no lane touches a ROOT branch; whoever continues PR20/PR41 later
  resolves against main with a normal merge. Given 0.1, this costs nobody active work.

### 2.3 Uncommitted Kimi work (preserved, must be continued)

- `.claude/worktrees/kimi-p17-portal-view`: untracked `src/trader_domain/guard_view.py`,
  `tests/unit/domain/test_guard_view.py` (02:42). Identical blobs in
  `origin/sync-wip/win-naji/kimi/p17-portal-view` (guard_view blob b4b508a5). Kimi's first host run:
  ruff 4 findings, pytest 6 PASS + 1 FAIL `test_duplicate_instruments_and_future_rows_are_refused`
  (wrong test timestamp, production rule fine) (`.cache/p17-full-closure/guard-view-first-host.json`).
- `.claude/worktrees/kimi-p19-outage-model`: +4 lines in `outage_model.py` (verified_at_ms must not be
  after recovered_ms) and +20 test lines. Identical in `origin/sync-wip/win-naji/kimi/p19-outage-model`
  (blob eac0bbec).
- `kimi/p19-power-primitives` worktree: no unique commits (contained in main). Nothing to carry.

### 2.4 PR43

- 84 files. 69 are byte-identical to main. 15 differ, and main has the later versions. Lines PR43 added
  that main lacks verbatim: bybit client 1, parse_instruments 3, parse_market 5, settings 4, stream_seam 2,
  test_tripwires 3, test_parse_market 1, test_scope_kr_rule 6, risk strategies 4, test_engine_evaluate 17,
  test_engine_limit_properties 2, test_kraken_dialect 1, others 0.
- Action: review those ~49 lines hunk by hunk. Each is either superseded on main (most likely) or a real
  missing fix. Real fixes go into a small MV/KR follow-up PR; then close PR43 with the record. No gate
  for the close.

---------------------------------------------------------------------------------------------------

## 3. Hot shared files: one writer at a time (token order)

| Token | Files | Writer order |
|---|---|---|
| H-HANDOFF | `docs/HANDOFF.md` | The lead (main session) ONLY. Lanes resolve HANDOFF conflicts by taking main's version and add no rows; each lane keeps its live state in its PR body and `.cache/claude-85437152/<lane>/STATE.md`. The lead writes board + Now on main once per wave (before a gate starts and after its merges). This deviates from AGENTS.md "record each step in HANDOFF on that branch": the lead records the deviation in Now. |
| H-ANSWERS | `docs/spec/readme-answers.md` | The lead only, in the same commit as the work a decision changes (AGENTS.md rule). |
| H-KEYS | `src/trader/config/{keys,registry,deferred,settings,vocab}.py`, `config/settings/defaults.export.toml`, `tests/unit/config/*` | PR31 (if green by G4) -> L13 config/exit names + LE0 -> L21 FN0 keys -> later OP1/OP2b keys -> manage.* keys (OP16) -> BT8/lab keys. If PR31 is not green by G4, L13 goes first and PR31 refreshes from main. |
| H-ARCH | `pyproject.toml` (import-linter), `tests/architecture/rules/{contracts,scope}.py`, `tests/architecture/test_tripwires.py`, `tests/architecture/test_import_contracts*.py` | PR27 (G1) -> L15 trader.positions (G3) -> L16 BT0 PHASE_12/13 (G5) -> L19 power/recovery homes if scope needs them (G6) -> later. |
| H-GATE | `scripts/linux_gate.py`, `tests/unit/scaffold/test_linux_gate.py` | PR44 ARM64 list (G2) -> L15 (carries the ARM64 appends of L15 and L17 in G3) -> L20 container + perf subcommands (G4) -> L16 appends (G5). One append commit per wave, by the lane that holds the token. |
| H-DOCS | `docs/ARCHITECTURE.md`, `docs/GLOSSARY.md` | PR42 (G2) -> PR45 GLOSSARY (G3) -> L13 (AR-P-09..19 rows, AR-R-02(e), AR-S-21/22, GLOSSARY 2.14) (G4) -> later. L16 (BT0) does NOT edit ARCHITECTURE.md; its doc rows ride in L13. |

---------------------------------------------------------------------------------------------------

## 4. Integrated gates (stacking)

Method for every stack:
1. Each lane branch first merges origin/main (normal merge; HANDOFF -> main's version; no rebase).
2. Build `claude/stack-gN` = main + the stack's PR branches merged in the listed order (normal merges).
3. One authoritative gate on that tree: `C:/Python314/python.exe -I scripts/linux_gate.py gate --label GN-<names>`
   (legs A and B about 55 min each) plus the arm64 spot step. One integrated independent review over the
   stack diff. Mutations as each lane's plan lists.
4. Hold main (no other merge). Merge the PRs on GitHub one by one in the same order (ordinary merge).
5. Tree-identity check: `git rev-parse origin/main^{tree}` must equal `claude/stack-gN^{tree}`. If not,
   stop and re-gate the difference.
6. If the gate is RED, drop the culprit lane from the stack and re-gate the rest (one extra gate).

Slots: 6 Docker slots shared with ROOT/Codex. Run at most TWO integrated gates at once, and never two
while a ROOT/Codex gate is running (ROOT idle per main).

| Gate | Stack (merge order) | Why it is sound to stack | Earliest start |
|---|---|---|---|
| G1 | PR29, PR33, PR30, PR34, PR26 (+PR36), PR27 | All new files except PR26's `test_stage_a_wiring.py` and PR27's arch files; only one hot writer (PR27 = H-ARCH #1). PR29 and PR36 already had GREEN full gates; PR33/PR30/PR34 focused-green; PR27 is the risk (its original gate was RED) | today, after 1-2 h branch prep |
| G2 | PR42, PR46, PR44 | Mutually clean; PR46 contains PR42's cherry-pick; hot: PR42 H-DOCS, PR44 H-GATE (different files) | when PR46's running round 2 finishes |
| G3 | PR45, L15 (P11 core), L17 (learning pure kernels) | Disjoint files (risk_*; positions/manage_*/arch; new learn_gate etc.); H-GATE held by L15 | after G2 (PR44 merged) |
| G4 | L13 (config, exit names, LE0, AR rows), L18 (P18 kits), L20 (container/perf gate) | keys+docs / security tests+routeros kit / gate script: disjoint | after G3 (PR45 merged) |
| G5 | L16 (P12 lab kernels + BT0), L21 (FN0 rest), L17b (LE12 L0) | arch+lab / keys+portal L0 / learn | after G4 |
| G6 | L19 (P19 power/store), L22-L24 (P10 OP1+OP2b, OP4, OP6-R/OP7-R) | power/store vs P10 files | after G5 |
| own | PR31 | big (57 files, +14k); hot keys.py; conflicts nobody in scope | at its next green point |

---------------------------------------------------------------------------------------------------

## 5. Lanes (one branch + one PR each), in execution order

### Wave A: existing PRs (merge soonest, least risk)

- **L04 PR26 `kimi/p17-portal-view` (Phase 17, FN0 part 1).** Merge main (HANDOFF/readme -> main). Revert
  the obsolete AGENTS.md "Phase 17 exception" hunk and the duplicate readme rows (both superseded on main).
  Commit guard_view.py + test from the sync-wip snapshot; fix the one wrong test timestamp and the 4 ruff
  findings, never the production rule. Focused checks. -> G1. PR36 is closed by this merge.
- **L05 PR29 `kimi/p19-outage-model` (Phase 19, FN24 L0).** Merge main; commit the snapshot edit; focused
  checks. -> G1.
- **L06 PR33 `kimi/p19-resume-model` (Phase 19, FN25 L0).** Merge main. -> G1.
- **L07 PR30 / L08 PR34 (Phase 20 bounded pieces).** Merge main. -> G1. Record "bounded piece, no
  phase-20 exit" in the PR body.
- **L09 PR27 `kimi/p18-secret-sinks` (Phase 18, FN15 part 1).** Merge main (HANDOFF). Holds H-ARCH #1.
  -> G1. Remaining FN15 (core-side prompt guard, container check C-S1) is later.
- **L01 PR42, L02 PR46, L03 PR44.** -> G2. PR44 adds `tests/unit/learn/test_seq.py`, `test_adapt.py`,
  `test_records.py` to `ARM64_SPOT_TESTS` (`scripts/linux_gate.py:185`) and its pin.
- **L10 PR43.** Hunk review (2.4); small MV/KR follow-up only if a real fix is missing; close with record.
- **L11 PR45 `claude/p10-op2`.** Finish the running round 2; -> G3.
- **L12 PR31 `codex/p9-ensemble`.** Continue the running B7 work (`p7-p10/P9-1-B7`). Recommendation:
  qualify and merge PR31 at its current scope (B7/B8 core + C24), then continue B7 mutations, B8 rest,
  B9, AAL, U9, BR-AUTH on a new branch `claude/p9-b8-rest`. This frees the H-KEYS token early.

### Wave B: new slices on main-only dependencies (all buildable now)

- **L13 `claude/config-exit-names-le0` (cross-phase).** `PHASE_EXIT_NAMES` for 7-19 (section 7) in
  `keys.py:133-148` with pins; LE0 (learning PLAN :844-897: `KeyClass.S`, `adapt.active_set`,
  `HUMAN_ONLY_PREFIXES` for `learn.`/`lab.`/`bench.`, `learn.freeze.mode`, `inv.learn.*`); amend AR-P-09..19
  (`ARCHITECTURE.md:359-369`: remove void keys, add the new names), AR-R-02(e), AR-S-21/22, GLOSSARY 2.14.
  Settle LE0 "class W" (P4 AMENDMENT 6, `.cache/p4-design/PLAN.md:1611`) here. Needs PR42 and PR45 merged.
- **L15 `claude/p11-position-core` (Phase 11).** From PR28: `manage_eval.py`/`manage_vocab.py` deltas,
  `src/trader/positions/manager.py` (PositionManager = OP16 core with injected ports),
  `src/trader/plans/review.py` (OP17 ReviewDue queue), `tests/unit/position/{test_continuous_funding,
  test_manager_runtime,test_review_due}.py`, `PHASE_11_PACKAGES = {trader.positions}` (scope.py:743) and
  its contracts. Plus OP15 binding (P10 PLAN :1920-2026): P4 liquidation function injected (merged P4),
  PM parameters as LE2 ParamSpecs (PR44), PP-9 with P4 BookMetrics, M10-29..M10-44. Needs PR44.
- **L16 `claude/p12-lab-kernels` (Phase 12).** BT0 guardrails (P12 PLAN :752-780; PHASE_12/13 packages,
  PINNED_PHASE_12/13_RESTRICTED, AR-D-01-L0-NONUMPY, AR-P-12-LAB-NONET); from PR28: BT1 `lab_vocab`
  (reconcile with PR44's subset), `lab_spec`, `lab_rng`, `lab_records`; BT2 `bar_chunk`, `archive_paths`,
  `parse_archive`; BT3 `labdata/tape_import`, `replay_events`; BT5 `data_manifest` (plus fetch/verify,
  P12 PLAN :872-904); BT6 `labdata/universe`; BT7 `lab_stats`, `lab_splits` (P12 PLAN :929);
  BT9 pure `cost_model`, `latency_model` (binding to P5 E14 waits). Drop PR28's learn_* copies.
  Needs PR44, L13 (AR rows), L15 (H-ARCH).
- **L17 `claude/le-pure-kernels` (Phases 14 and 16).** LE10 `learn_gate.py` (learning PLAN :1303),
  LE13 promotion kernel (:1417: 5.9 rules, M§37 vetoes, CC3, e-BH, POLICY_INCOMPLETE), LE11 pattern and
  lesson kernel (:1346). New trader_domain files + tests. Needs PR44. **L17b** (G5): LE12 L0 re-tune
  helpers (:1380) after L16 (BT7).
- **L18 `claude/p18-security-kits` (Phase 18).** FN22 `deploy/router/routeros/hygiene.rsc` +
  `tests/security/test_threat_model.py` (P17 PLAN :1367); FN19 pure parts (`scripts/lock.py` verify,
  `deps/ai-tools.lock`, `tests/unit/deploy/test_freeze_equals_lock.py`; :1327); FN20 injection corpus and
  P1-P5 properties against PR46's fake CLIs (:1338). Needs PR46.
- **L20 `claude/gate-container-perf` (tooling for 10, 11, 13, 17-19).** `linux_gate.py container` and
  `perf` subcommands (neither exists: subparsers at `linux_gate.py:1489-1510`), `scripts/container_checks.py`.
  Checks that need the L9 supervisor wait for PR25 (UNVERIFIED how many).
- **L21 `claude/p17-fn0-rest` (Phase 17).** `portal_codes.py` (CODE_TEXT set equality), `notify_model.py`
  (types), FN0 keys/registry/deferred (P17 PLAN :764-836). `admin_wire.py` verb schemas: that file is
  created by P5 E17 (not on any ref). Option for the lead: write its L0 schema part now inside this lane,
  since Claude owns E17 too. Needs L04, L13.
- **L19 `claude/p19-power-store` (Phase 19).** FN24 Power `src/trader/sys/power/{heartbeat,boot,outage}.py`
  on PR29's model (:1396); FN23 `sys/preflight/data_volume.py` + store `create=False` (:1380); FN27
  `sys/recovery/{store_policy,snapshots}.py`, `trader_domain/backup_model.py`, restore tool (:1446).
  Container checks D1/D2 need L20. Needs L05, L20.
- **L22-L24 Phase 10 (from p7_p10 map 6.2).** L22 `claude/p10-op1-op2b` (keys; after L21 on H-KEYS),
  L23 `claude/p10-op4-stream` (after L10/PR43 disposition), L24 `claude/p10-op6r-op7r` (LR items into
  merged L0). OP6-C/OP7-C after L23 and PR44.

---------------------------------------------------------------------------------------------------

## 6. Per phase: slices, exit names, what allows the formal exit, exact blockers

Legend: CODE (component not on main: name, owner, branch, active?), MERGED (on main, not a blocker),
FORMAL-ONLY (not a blocker since 2026-10-29), CALENDAR, USER-ACT. "Owner Claude" below means Claude
85437152 by main 49bafc04c; "not active" means nobody is building it now. In every phase the earlier
phases' formal exits are FORMAL-ONLY (readme-answers 2026-10-29, "Phases close as soon as they do not
depend on 5/6").

### Phases 7 and 8 (Claude provider; Gemini and local model)
- Slices now: L01, L02, exit names in L13.
- Formal exit possible when: B6 runner scenarios S01-S26 end to end, PTY sign-in, mutations, canary,
  release pins, portal tile/modal, HB1-HB5, B12 router cycle; then his sign-ins and `user_approval`.
- CODE blockers (all owner Claude, not active; P6 runtime chain, p7_p10 map section 2): R1-R13 (attestd
  run kinds, CallOutput, deciders.toml, helper PTY/sign-in/sweep/agy settings, RootPolicy + supervisor
  brain table, Phase 6 runner, PRV-02 contracts), R14 charter source (SI7 `trader_safebox/consent/charter.py`,
  no branch has it), B10 image ROLE=brain (needs PR25 L9/L10 base), GC (L20), L12 portal, B11, HB1-HB5,
  CORE (PR31), B9 discussion room. P8 adds R10 and the U9 agy repair (PR31 `cycle.py`).
- MERGED: B5 specs/parsers/fixtures, providers/{claude,gemini}/prep.py, attestd skeleton, helper kernel,
  bounded runner (p7_p10 map section 2, end).
- USER-ACT: BR0-BR5, Q12 sign-out, sign-ins (Claude, Gemini), enable with chip. Downloads and quota calls
  already approved (readme 2026-10-29 answer 4).
- Exit names (AR-P-07/08 rows `:357-358` are void; PR42 rewrites them): P78-1 proposal
  (`fixture_matrix_captured`, `runner_scenarios_pass`, `mutations_killed`, `arm64_spot_green`,
  `m80_statuses_mapped`, `secrets_absent_from_logs`, `official_signin_connected`,
  `enable_with_chip_journaled`, `canary_pass`, `router_cycle_predictions`; P8 adds `settings_applied`,
  `never_decides_alone`, `router_cycle_claude_then_gemini`) + `charter_bound` + COMMON.
- Open reading (UNVERIFIED): local model in P8 (RD-Q-02) or P9 B14 (answer 3).
- **Close today: NO.**

### Phase 9 (routing, ensemble)
- Slices now: PR31 merge, `claude/p9-b8-rest` (B7 mutations, B8 labels/scores/readviews/baselines/SelfReview/
  BP1/replay, B9 discussion, BR-AUTH minus SI6A leg, worker graph, AAL levels, U9), LE3 after PR44.
- CODE: everything of P7/P8 above; SI6A (attestd authority, not started); B13 Copilot and B14 Kimi/local
  (not started); B16 wiring (only in PR41 `risk_wiring.py`), B17 PAPER path (P5 E11-E18) unless B16/B17/LE-7
  are filed outside P9 (map 5.2 proposal, lead decision).
- USER-ACT: downloads for codex/grok/copilot/kimi CLIs and Ollama (not approved), sign-ins, enables.
- Exit (AR-P-09 `:359`): `aal_scenarios_pass`, `no_invented_decisions`, `cycle_replay_counts`,
  `discussion_rounds_green`, `single_repair_abstention`, `all_providers_wired`, `all_providers_signed_in`,
  `hardening_hb1_hb5_green`, `mutations_killed`, `arm64_spot_green`, `container_gate_green`,
  `verifier_vb1_closed`, `router_cycle_all_providers` + COMMON.
- **Close today: NO.**

### Phase 10 (opportunity detection)
- Slices now: PR45 (OP2), L22 (OP1+OP2b), L23 (OP4), L24 (OP6-R/OP7-R), then OP6-C/OP7-C.
- CODE: OP3 (`execution/intake.py`, `dispatch.py`, `bus/outbox.py` in PR20/PR41; E14, E17 not started),
  OP5 (E11 `execution/rate.py`), OP8 (PR25 supervisor), OP9 (B16 via PR41 RiskEngine wiring), OP10 (B17),
  OP11 (P5 E11-E13; E12/E13 not started), OP12-OP14 (LE4-LE6), OP13 `perf` (L20) and E7 spare connection.
- USER-ACT: M0 benchmark + 10-min soak (~30 min), OP8 labelled soak, V10 `ctl scan top`, `ctl plans status`,
  `ctl bench trigger`.
- Exit (AR-P-10 `:360`): `op_tasks_green`, `pln_guards_green`, `fail_closed_authority`,
  `deterministic_replay`, `perf_fire_path_p99`, `mutations_killed`, `scope_scan_clean`,
  `report_matches_code`, `router_soak_recorded`, `router_ctl_checks` + COMMON.
- **Close today: NO.**

### Phase 11 (position management)
- Done on main: OP15 L0 `src/trader_domain/manage_vocab.py`, `manage_eval.py` + tests (lane E);
  ExitEngine reserved (`scope.py:229`). PHASE_11_PACKAGES empty (`scope.py:743`).
- Slices: L15 now. Later: OP16 wiring to ExecEngine (P10 PLAN :2028-2097), OP17 brain hookup (:2099-2136),
  OP18 campaigns (:2138-2170), hardening H1-H5 (:2209), shared OP-V.
- Exit (AR-P-11, `ARCHITECTURE.md:361`): no named keys. Proposed `PHASE_11_EXIT_NAMES`:
  `pm_properties_green` (PP-1..PP-9, thorough 10,000), `stop_beyond_liquidation_always`,
  `protective_moves_tighten_only`, `reductions_never_blocked`, `no_add_in_loss`,
  `exit_action_goldens_on_sim`, `review_never_increases_risk`, `crash_days_pass` (X-M1..M3, TP-D/E/F,
  power-cut day), `trailing_rebuilt_on_recovery`, `mutations_killed`, `arm64_spot_green`,
  `container_gate_green` + COMMON.
- CODE: P5 E11 ExecEngine (`execution/engine.py`, on no ref), E12 protection/Guard (`execution/guard.py`,
  `protection.py`, not started), E10 SimExchange (PR20, qualified, not merged), E19 real-kill harness (not
  started), OP10/OP11 (P10, blocked by P5), PR31 + ReviewV1 schema (brain lane, Claude) for OP17's call,
  GC (L20). All owner Claude; only PR31 is active.
- MERGED: P4 liquidation, sizing, BookMetrics (`src/trader_domain/risk_*.py`); OP15 L0.
- USER-ACT: OP-V `ctl plans/manage/bench` and approval.
- Naming question (UNVERIFIED): PR28 uses `PositionManager` in `trader.positions`; the plan names
  `ExitEngine` in `trader/plans/exits.py`. Keep PR28's code, record the mapping in L15.
- **Close today: NO.**

### Phase 12 (backtesting)
- Slices now: L16 (BT0, BT1-BT3, BT5, BT6, BT7, BT9 pure). Later BT4, BT8, BT10-BT16.
- Exit (AR-P-12 `:362` `leakage_flags = 0` + BT16 keys, P12 PLAN :1204-1213). Proposed
  `PHASE_12_EXIT_NAMES`: `leakage_flags`, `rerun_hash_equal`, `shell_equivalence`, `sim_parity`,
  `survivorship_gap`, `trials_without_ledger_row`, `crash_suite_complete`, `slc_reports_complete`,
  `mutation_survivors` + COMMON.
- CODE: BT4 needs core on the router (LX L11; P6 lane); BT8 needs P5 E4 store (PR20); BT9 binding needs
  P5 E14 (not started); BT10 needs P5 E10 + E15 (PR20, PR41); BT12 needs P5 E11-E14 + OP L0 + H-1/H-2/H-5;
  BT14 needs P5 E19; BT15 needs P5 E17, E18 (not started). Owner Claude, not active.
- USER-ACT: router benchmark P12-P3 (kit ready, `.cache/p12-design-work/bench/`); real-data runs on the
  archive (downloads approved 2026-10-15; stage-1 completion UNVERIFIED).
- **Close today: NO.**

### Phase 13 (paper trading)
- Slices now: none beyond BT0's Phase 13 packages (in L16).
- Exit (AR-P-13 `:363`; BT22 keys, P12 PLAN :1343-1351). Proposed `PHASE_13_EXIT_NAMES`:
  `paper_non_get_requests`, `shadow_order_creating_requests`, `shadow_non_allowlisted_requests`,
  `paper_to_account_paths`, `twin_collisions`, `gap_replay_goldens`, `calibration_labels_present`,
  `readiness_computed`, `void_soak_absent` + COMMON. Remove `paper_soak_days` (void).
- CODE: BT17 (P5 E15 PaperVenue, PR41), BT18 (BT10, BT17), BT19 (LE4, LE6), BT20 = LE9 (LE5), BT21
  (P5 E16, E17), GC.
- USER-ACT: router benchmark (BT20 precondition); his check of the Lab and Validation pages.
- CALENDAR: none for the exit (readiness record is a user-owned criterion; he may set it to 0).
- **Close today: NO.**

### Phases 14, 15, 16 (learning, Strategy Lab, Champion/Challenger)
- Slices now: PR44 (G2), L13 (LE0 + AR-P-14/15/16 rewrite), L17 (LE10, LE11, LE13 pure), L17b (LE12 L0).
- Proposed exit names (p14_p16 map section 8, unchanged):
  P14 `autopsy_coverage_full`, `insufficient_data_floor`, `write_paths_outside_activator_zero`,
  `adapt_rows_to_h_or_c_zero`, `adapt_upward_without_gate_zero`, `paired_gate_error_bounds`,
  `rollback_exact_restore`, `learn_mutations_killed`;
  P15 `required_steps_enforced`, `noise_false_pass_bounded`, `dsr_pbo_goldens`, `trial_ledger_chain_verified`,
  `cpcv_purge_embargo_exact`, `leakage_canary_catches`, `lab_writes_no_database`, `lab_mutations_killed`;
  P16 `stage_skips_zero`, `policy_incomplete_blocks`, `m37_drawdown_veto`, `cc3_tail_veto`,
  `no_hypothetical_promotion`, `promo_human_only`, `demotion_rollback_exact`, `learning_hardening_green`;
  each + COMMON.
- CODE: LE4 (P5 E4 store, E15 paper.db + TRADE_COMPLETED, E19, B17), LE5 (LE4, E17 AdminApi), LE6,
  LE9 = BT20, LE10/LE11 cores (store, BT8/BT13/BT15), LE12 (BT8, BT12, BT13; frozen goldens in
  `tests/invariants/**`, a SAFE_BOX path), LE13 core (BT13 `lab_gate`, BT21 PaperGate, Notify from P17),
  brain roles TRADE_REVIEWER and RESEARCH_ANALYST (not started), SI pipeline SI14/SI16/SI22 for L12 plugins.
- MERGED: promo.* human-only (`registry.py:251-260`), AdaptView reads and regime hysteresis
  (`plan_eval.py`, `regime_v1.py`), B3/B4.
- CALENDAR: LH5 recorded paper and shadow data (amount UNVERIFIED).
- USER-ACT: router benchmark; image import for lab uid/workers; `user_approval` x3.
- **Close today: NO.**

### Phase 17 (portal)
- Slices now: L04 (portal_view, guard_view, fixture), L21 (portal_codes, notify_model, FN0 keys).
- Exit (AR-P-17 `:367`: `vp10_pass`). VP-10 is the Windows-era fragment-token check
  (`docs/DEPLOYMENT_DESKTOP.md:160,413`, historical); propose to replace it. Proposed
  `PHASE_17_EXIT_NAMES`: `portal_pages_complete` (FN1-FN13), `dash_writes_refused`, `xss_fixtures_green`,
  `code_text_catalogue_complete`, `pnl_kernel_properties`, `go_live_one_press`, `stop_live_always_reachable`,
  `pairing_token_not_logged` (VP-10 successor), `phone_accessibility_pass`, `mutations_killed`,
  `arm64_spot_green`, `container_gate_green`, `scope_scan_clean` + COMMON.
- CODE: FN1 P5 E17 AdminApi (+OP4); FN2 L12 + B11; FN3 P5 HO17-01; FN4 P5 E16 + BT21; FN5 OP4 + OP5;
  FN6 Phase 5 E10-E19 + OP10; FN8 B11/B16/B17 + OP10/OP11; FN9 OP14; FN10 LE13; FN11 BT15/BT21 +
  LE12/LE13; FN12 P5 E17 (early slot); GC. P17 PLAN :754-762, :837-1256.
- USER-ACT: device pairing on his phone/PC; `user_approval`.
- **Close today: NO** (the most blocked phase).

### Phase 18 (security hardening)
- Slices now: L09 (FN15 scanner), L18 (FN19 pure, FN20 corpus, FN22 kit and threat model).
- Exit (AR-P-18 `:368`: `vp09_level_passed` vacuous at L1, `secrets_found = 0`; PRB-19 void). Proposed
  `PHASE_18_EXIT_NAMES`: `secrets_found_zero`, `secret_in_prompt_refused`, `key_gate_truth_table`,
  `portal_attack_matrix`, `container_hardening_checks`, `supply_chain_locked`, `injection_properties`,
  `audit_tamper_matrix`, `threat_model_complete`, `vp09_level_passed`, `mutations_killed`,
  `arm64_spot_green`, `container_gate_green` + COMMON.
- CODE: FN15 core prompt guard (brain packs, PR31) and C-S1 (GC + image); FN16 permission poll (P5 E13)
  and countdown (FN12 <- E17); FN17 portal (FN2) and CA in `deploy/router/supervisor.py` (PR25 only);
  FN18 image 0.2.2 after B12 rollout + PR25; FN19 image dpkg manifest (B10/PR25); FN20 card-loader lint
  (brain AMENDMENT 2, PR31 B8 rest); FN21 audit chain `admin/audit/*` (P5 E4, PR20) + BT5/BT6 (L16) + FN12.
- MERGED: `src/trader/admin/vault/scrub.py`, `scripts/lock.py`, `deps/locks/*`, P4 R11 authority.
- USER-ACT: canary probes V1, V2, V6 with a throwaway env; RouterOS hygiene steps; `user_approval`.
- **Close today: NO.**

### Phase 19 (crash recovery)
- Slices now: L05 (outage model), L06 (resume model), L19 (FN23, FN24, FN27).
- Exit (AR-P-19 `:369`: `drill_pass_fraction = 1.0`; VP-05/06/12 are Windows-era
  `DEPLOYMENT_DESKTOP.md:285,415,428`, propose void). Proposed `PHASE_19_EXIT_NAMES`:
  `drill_pass_fraction`, `kill_matrix_green` (K1-K10, D1-D3, C1-C2, G1, REC1/MIR1), `duplicate_orders_zero`,
  `unprotected_after_recovery_zero`, `no_entry_before_s11`, `restore_drill_pass`, `data_volume_anchor`,
  `outage_record_complete`, `watchdog_auto_trigger`, `mutations_killed`, `arm64_spot_green`,
  `container_gate_green` + COMMON.
- CODE: FN25 P5 E13 start sequence (not started) + OP11 hooks; FN26 `deploy/router/supervisor.py`
  (PR25, unmerged, conflicts with main); FN28 P5 E17 AdminApi + FN12 + FN2; FN29 P5 E19 + GC.
- MERGED: Store opener (`src/trader/store/connection.py`), core service (`src/trader/sys/service/*`).
- USER-ACT: drills DR-1..DR-8 on the router (DR-3 = 12 power cuts; DR-6 needs a UPS: UNVERIFIED he has
  one); DR-9 only with his explicit yes; `user_approval`.
- **Close today: NO.**

---------------------------------------------------------------------------------------------------

## 7. Exit-name registration (one PR: L13)

- Today `PHASE_EXIT_NAMES` (`src/trader/config/keys.py:142-148`) has phases 1 and 4 only; COMMON_EXIT_NAMES
  (`:140`) = regression_green, docs_updated, user_approval; REQUIRED_EXIT_RESULT = True (`:150`).
- L13 registers 7-19 with the names in section 6 (P7/P8 from `p7-p10/P78-1-docs/exit-names-proposal.md`
  plus `charter_bound`; P9/P10 from p7_p10 map 5.3/6.3). Each name is a boolean "this check passed",
  as `evaluate_phase_exit` expects. The AR-P rows are amended in the same PR.
- Registering a name does not pass anything. Each phase exit still needs its `phase_gate` rows and the
  user's `user_approval` row, asked when that exit is reached (readme 2026-10-29).

---------------------------------------------------------------------------------------------------

## 8. Blocked lanes (start only when the named component lands or the lead confirms ROOT stopped)

- B-P6 `claude/p6-brain-runtime`: R3+R1 -> R11+R12 -> R2+R8 -> R5 -> R6+R7 -> R9, R10 -> R13, plus R14
  (SI7 charter store + `charter.get`). Files: `src/trader_safebox/attestd/*`, `deploy/router/brain_spawn_helper.py`,
  `src/trader_harness/supervisor/*`. Unblocks P7, P8, P9 runtime. Not in PR20/PR25/PR41 (map 0.4), but it is
  P6 SafeBox territory: start only after the lead confirms 0.1.
- B-L9 PR25 base (L9/L10 supervisor): excluded by the task. Unblocks B10, OP8, FN17, FN18, FN19 image part,
  FN26, and the container checks of L20.
- B-P5 E4, E10, E11-E19 (PR20/PR41 and not-started files): excluded by the task. Unblocks P10 OP3/OP5/OP9-OP14,
  P11 OP16-OP18, P12 BT8-BT16, P13 BT17-BT22, P14-16 cores, P17 FN1-FN13, P18 FN16/FN21, P19 FN25/FN28/FN29.
- B-L12/B11 portal base: needs L11 deploy (P6/LX) then B10. Unblocks FN2-FN14.

---------------------------------------------------------------------------------------------------

## 9. User acts (ask only when reached; most are already approved)

Already approved: Claude and agy CLI downloads, quota calls for canary/acceptance/captures, enabling Gemini
(readme 2026-10-29 answer 4); archive downloads stage 1 and 2 (readme 2026-10-15).
Still his, in the order they will be reached: router benchmark P12-P3 and M0 benchmark (~30 min);
BR0-BR5 RouterOS and Q12 sign-out; sign-ins from the portal; enabling providers with their chips;
downloads for codex/grok/copilot/kimi CLIs and Ollama + model; RouterOS hygiene steps and canary probes
V1/V2/V6; recovery drills DR-1..DR-8 (UPS for DR-6); the `user_approval` row of each phase 7-19.

---------------------------------------------------------------------------------------------------

## 10. UNVERIFIED

- ROOT activity: main says stopped; the computed task says active (0.1).
- Whether `linux_gate.py container` can run meaningful checks before PR25's supervisor lands.
- Whether L19's new `trader.sys.power` / `trader.sys.recovery` homes need a scope.py entry (H-ARCH).
- Archive stage-1 completion on the router; a laptop copy of klines.
- How much recorded paper and shadow data LH5 needs.
- Local model phase (P8 vs P9); whether B16/B17/LE-7 belong to P9's exit.
- Whether he has a UPS (DR-6).
- Docker slot use per gate (assumed about 3 of 6).
- PositionManager vs ExitEngine naming for OP16.
- VP-10 / VP-05 / VP-06 / VP-12 status: Windows-era probes; replacing or voiding them is a proposal.
