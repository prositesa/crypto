# Completeness critic: maps for phases 11-19 (and the PR/P7-10 maps)

Written 2026-10-29 ~17:30 +0300 by a read-only critic agent for Claude 85437152 (win-naji).
Read-only on git: `git fetch`, `git show/diff/log/ls-tree/merge-tree/merge-base/rev-parse`, `git -C <wt>
--no-optional-locks diff`, `gh pr list`. No checkout, commit, push, gate or router contact. The only other
write was a scratch decode file in this session's scratchpad (UTF-8 copy of one Codex message; not in the repo).

Location: the assigned path `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/critic.md` was refused by
the session's worktree write guard. This file sits at the same relative path inside the worktree
`.claude/worktrees/project-status-remaining-dd262f/.cache/...`, beside six of the eight maps. Copy it with
them to the canonical `.cache` (see P0-2).

Base: origin/main = `49bafc04c` (17:00). 17 open PRs (gh, 17:24): 46, 45, 44, 43, 42, 41, 36, 34, 33, 31,
30, 29, 28, 27, 26, 25, 20. No PR head moved after the maps were written.

Maps read: p11_map.md, p12_p13_map.md, p17_map.md, p18_map.md, p19_map.md, prs_misc_map.md (worktree
`.cache` only), p14_p16_map.md (canonical `.cache` only), p7_p10_deps_map.md (both).

## 0. Premise and housekeeping

- P0-1 OWNERSHIP. The computed task says ROOT Codex is actively working PR20/PR25/PR41. Main says otherwise:
  readme-answers.md:1394-1420 (568a33b1a, user gives phases 5-20 to Claude) and 49bafc04c (ROOT stopped,
  Claude 85437152 designated successor); PR41 head 28eeee8c7 (17:01) "release ROOT claims". Extra check:
  no file in any `C:/Users/NSDAA/.codex/worktrees/*` changed after 17:02; the newest Codex session
  (rollout ...17-07-14-01a187fc, cwd p5-dispatch-runtime) is idle: the user asked it to pause until told,
  and it acknowledged. So nobody is building P5/P6 now. The class of those deps stays CODE, but "ROOT
  active, do not touch" in p12_p13, p14_p16 and p18 is stale. The lead must reconcile this with the
  computed task's "do not push to PR20/PR25/PR41" before planning P5/P6 work.
- P0-2 MAP LOCATION. Six maps exist only in the worktree `.cache`
  (`.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/p11-p19/`); the canonical
  directory holds only p14_p16_map.md and p7_p10_deps_map.md (and p14_p16 is NOT in the worktree copy).
  AGENTS.md says cache paths resolve to the original checkout. Copy them before the next sync.
- P0-3 PARALLEL MAPS. `.cache/claude-85437152/p5-p20/` holds p5_map.md, p6_map.md, p20_map.md (17:18-17:23,
  another run). Not reviewed here, except p5_map lines 30 and 174-181, which agree: E9, E12, E13, E14, E16,
  E17, E18, E19 have no code on any ref.

## 1. DONE / existence claims that are wrong or overstated

1. p19_map 1.3 says no `guard_view.py` exists on any origin branch or sync-wip ref. WRONG.
   `origin/sync-wip/win-naji/kimi/p17-portal-view` (fae1e94ae) adds `src/trader_domain/guard_view.py`
   (118 lines: ProtectionState, ProtectionView) and `tests/unit/domain/test_guard_view.py` (109 lines). The
   same two files sit untracked in `.claude/worktrees/kimi-p17-portal-view` (hash-identical to the snapshot).
   p17_map has this right (FN0-b). See collision C5.
2. p18_map R18-02 says the Kraken secret fields are CODE in PR43. WRONG: they are on main.
   `src/trader/adapters/base/transport/scrub.py:18-22` (KR4, commit 598201443) names APIKey, Authent,
   api_key, original_challenge, signed_challenge; Bybit/OKX headers at :13-16; tests
   `tests/unit/transport/test_scrub_kraken.py`, `test_scrub_venue_headers.py` on main. prs_misc_map
   section 3 also shows PR43 has no unique content. R18-02 is MERGED-deps-only.
3. Minor location errors (no effect on class): `src/trader/sys/service/risk_wiring.py`,
   `src/trader/bus/outbox.py` and `src/trader/admin/audit/audit.py` are on PR20 as well as PR41
   (p7_p10 says risk_wiring "only in PR41"; p19 lists outbox/audit under PR41). PR20 is an ancestor of PR41.
4. p18_map cites `runner.py:114` for the tree-digest refusal; on main it is `runner.py:115-116`
   (`tree_unpinned`). Line drift only.
5. Everything else checked holds (section 6).

## 2. Remaining scope the maps missed

1. M-1 NO phase_gate WRITER (all phases). Every formal exit "records results in phase_gate" (AR-P-00,
   ARCHITECTURE.md:320), and AR-D-04 (`LIVE_LOCK_PHASE = 19`, keys.py:119) needs passed rows 1..19.
   The table exists only in PR20/PR41 `src/trader/store/migrations/0001_core.sql:871-889` (append-only,
   `audit_seq` FK to `audit_log`). No code on any ref inserts a phase_gate row, and no plan task names the
   writer (grep of every `.cache/*/PLAN.md`: verifiers "write phase_gate rows" but no component/verb).
   Class: CODE (needs P5 E4 store + audit chain, PR20/PR41) plus a missing task. No map lists it.
2. M-2 EXIT NAMES BEYOND 11-19. `PHASE_EXIT_NAMES` (keys.py:142-147) has only phases 1 and 4. Phases 2, 3
   and 5-10 have none either, so the live lock cannot open even if 11-19 close. Outside 11-19 scope, but it
   belongs on the same keys slot (C1).
3. M-3 GATE SUBCOMMANDS. `scripts/linux_gate.py` has image, gate, pytest, tool, arm64, lock, run, inner on
   main, PR41 and PR25 (add_parser at main :1489-1510). No `container` and no `perf` anywhere. Needed by
   OP18 and V11 (container, perf), BT22 (container), FN gate (c) and V17, FN15/17/18/19/22 and V18, V19,
   V-L (container). Only p7_p10 (GC) and prs_misc list it; p11, p12_p13, p17, p18, p19 do not name it as a
   CODE dep of their exit.
4. M-4 ORPHANED LEARNING/BRAIN TASKS.
   - LE7 (learning PLAN:1226): p7_p10 proposes excluding it from Phase 9; p14_p16 does not list it. Nobody
     owns it.
   - LE14a (learning PLAN:1438, early Learning card after LE6 on L12): in neither p14_p16 nor p17.
   - LE8 parts (learning PLAN:1246-1270): plan lifecycle records with CF marks (MEAS-09, needs LE4
     CfLedger), PUMP cell ingestion (needs OP14), code lineages at genesis PROBATION joining DecayWatch (LE6).
     Only the ParamSpec part is mapped (P10 OP6-C/OP7-C, P11-08).
   - B16 and B17: p7_p10 proposes them outside Phase 9; no map owns them, yet LE4 (P14), OP9/OP10 (P10),
     P11-15/16 (P11) and BT19/BT20 (P13) all wait for them.
5. M-5 P12 AMENDMENT 1 (p12 PLAN:1530-1534) items missing from both p12_p13 and p14_p16 task lists:
   SL-C7 (cross-exchange lead-lag on OUR recorded streams), SL-C8 (funding divergence, MV15/MV23), SL-C9
   (many-small-edges allocator), the CAPACITY estimate stored in the promotion record with the allocator
   cap, and the BINANCE_ONLY / CONFIRMED / OTHER_VENUE_CANDIDATE verdicts that LE13 must enforce. p12_p13's
   BT16 key list says "SL-C1..C6" only. The CANON order (PLAN:1530) puts open-interest and funding rule
   families "after 6-12 months of our own recorded data": a CALENDAR item for those families
   (UNVERIFIED whether it gates an exit); SL-C7 also needs recorded multi-venue streams (CALENDAR).
6. M-6 SCOPE ROWS FOR NEW PACKAGES. p19 slices create `trader.sys.power` and `trader.sys.recovery`
   (FN24/FN27); neither is in any package set in `tests/architecture/rules/scope.py` (main :659-818;
   `trader.sys.control` is already in PHASE_5_PACKAGES :750-755, `trader.sys.preflight` in PHASE_2).
   p17's `trader.notify` and new trader_dash modules likewise. p19_map's collision list omits scope.py /
   pyproject.toml / test_tripwires.py. (Whether SCOPE-EMPTY fires on a brand-new subpackage: UNVERIFIED;
   the usual practice on main is an explicit package row.)
7. M-7 KEY NAMESPACES. `registry.py` on main has no `manage.`, `plans.`, `arming.` or `power.` namespace
   rule (only exec., protect., runtime., notify., ui. among the relevant ones). OP1 (p10 PLAN:759-790) adds
   plans./arming./manage. p19 needs `arming.restart.max_gap_s`, `plans.restart.max_gap_s` (PR33 gap) and
   `power.on_battery.block_after_min` (FN24, p17 PLAN:1403); no task owns a `power.` namespace rule.
8. M-8 BRAIN ROLES. `brain_catalog.Role` (main :77-86; PR31 does not touch brain_catalog.py) lacks
   POSITION_MANAGER (P11 OP17) and TRADE_REVIEWER / RESEARCH_ANALYST (LE11). Both maps need the same enum.
9. M-9 OP17 alert path. REQ-11-12 "alert at the first missed cycle" (p10 PLAN OP17) needs a delivery path
   (outbox + P17 FN12 / SI7 mail.send). p11_map P11-15 does not name it.
10. M-10 DEPLOY STEP. The closure contract (readme-answers 2026-10-29) includes deployment through
    `sync_state.py deploy`. Core on the router needs the L9/L10 release path in PR25
    (`deploy/router/trader_release.py`, activation HELD). p17, p19 and prs_misc name it; p11, p12_p13,
    p14_p16 and p18 do not list it as a closure dependency. Router reachability: UNVERIFIED.

## 3. Wrong dependency classes

1. W-1 p18 proposed exit names `vp09_level_passed` and `prb18_pass`. VOID: RULES-PRECEDENCE.md (main
   :16-20) voids isolation levels L1/L2/L3 and "the probe plan PRB-nn"; AR-P-18 itself calls vp09 vacuous
   at L1 (ARCHITECTURE.md:368). Drop both; keep the env allow-list as a plain security check
   (e.g. `env_allowlist_enforced`, M§56/M§57) if wanted. `secrets_found` = 0 stays.
2. W-2 p18 R18-05 (brain.sock frame sink, `src/trader_harness/supervisor/link.py`, merged) is "blocked:
   ROOT-owned path". Under 49bafc04c Claude owns it; it is free now. Same for the ROOT-path part of R18-24
   (the hygiene.rsc text); the container_checks part still needs PR25 (CODE).
3. W-3 p14_p16 LE4 lists "CODE P5 E19". FORMAL-ONLY: LE4 (learning PLAN:1054-1108) uses the store,
   paper.db, the outbox trade-closed kind, B3 labeller and B9 forecaster plan; it never uses the kill
   harness. Real deps: E4 store + E15 paper.db/outbox (PR20/PR41) and B17.
4. W-4 p19 P19-A2 "deps: none" while it asks to register `arming.restart.max_gap_s` and
   `plans.restart.max_gap_s`. The key part needs OP1's namespace rules (CODE, Claude P10, not started).
   Merge PR33 with the values as parameters/literals; register keys after OP1.
5. W-5 Exit-name approval as USER-ACT (p11 P11-07 "approval of the names"; p7_p10 user act 10). After
   568a33b1a the user asks Claude to stop routine questions; he keeps only router commands, sign-ins, keys,
   unapproved paid steps, GO LIVE, and each exit's `user_approval` row. Exit-name choice is engineering:
   record it in readme-answers/HANDOFF, ask nothing extra.
6. W-6 p17 FN0-f (admin_wire schemas) "blocked: P5 E17 not started". Over-blocked. `admin_wire.py` is a
   pure L0 schema file (p5 PLAN :321, :589, :1686); both E17 and FN0 are Claude's. Write E17's admin_wire
   L0 slice first, then FN0-f extends it (whether the P5 plan allows that split: UNVERIFIED). Do not
   duplicate PR31's `src/trader_domain/brain_adminwire.py` (brain verbs).
7. W-7 p14_p16 "P15-L11-L12" files the cross-venue confirmation and capacity estimate under the SI
   pipeline (SI14/SI16/SI22). Wrong home: they are P12 AMENDMENT 1 lab items. Real deps: MV27 (Bybit/OKX
   history in the lab; mv-design PLAN:1846, no owner on the board), BT12/BT13, then LE13 for the verdicts.
8. W-8 ROOT-active wording (p12_p13 PR20/PR41/PR25 rows "Do not touch (ROOT active)"; p14_p16 LE4
   "ROOT active per task text"; p18 several rows). Class stays CODE; owner is Claude, not active (P0-1).

## 4. File collisions

Cross-map (two proposed slices editing the same file):
- C1 `src/trader/config/keys.py` PHASE_EXIT_NAMES: seven slices propose it (p7_p10 7-10, p11 S3, p12 slice
  5, p14 LE0, p17 S3, p19 S6, prs_misc S4 phase 20), plus manage.*/lab.*/paper.*/runtime.dash.*/ui.*/
  power.* keys, while PR20, PR41 and PR31 also edit keys.py (PR41 also deferred.py). Use ONE keys slot that
  registers every exit name (2, 3, 5-20) after PR31/PR41 land, with the AR-P amendments in the same commit.
- C2 `docs/ARCHITECTURE.md`: AR-S-22 is amended by both p12 BT0 and p14 LE0. AR-P rows: p11 (361), p12/13
  (362-363), p14 (364-366), p17 (367), p19 (369); AR-P-18 (368) also needs a Linux/void amendment (W-1)
  that no map schedules. PR41 and PR42 edit this file too.
- C3 PR28 split. p11 S2 (positions) and p12 slice 2 (labdata) both need PR28's hunks in `pyproject.toml`:
  PR28 adds `trader.positions` and `trader.labdata` to the SAME source/forbidden lists of many existing
  contracts and adds AR-P-11-POSITIONS and AR-P-12-LABDATA (git diff origin/main...PR28 -- pyproject.toml).
  Plus scope.py (PHASE_11_PACKAGES / PHASE_12), contracts.py, test_import_contracts.py, test_tripwires.py.
  The two split PRs will conflict with each other; serialize them and give one owner the PR28 split.
- C4 BT7 extraction is claimed twice: p12_p13 slice 2 and p14_p16 slice 3 (and p14 LE12-L0 waits on it).
  One owner.
- C5 `src/trader_domain/guard_view.py`: p17 FN0-b (commit Kimi's ProtectionView types to PR26) and p19 S5
  FN28-pure (write the "router dies now" rows) target the same file (p17 PLAN:767 types only; :1460 FN28).
  Also `ProtectionState` (VERIFIED/PENDING/MISSING/UNKNOWN) is defined twice: PR29 `outage_model.py:85` and
  the Kimi guard_view. Pick one definition and import it; sequence FN0-b before FN28.
- C6 `src/trader_domain/risk_codes.py`: p19 FN24 adds NTC.ON_BATTERY (and FN23 store codes); PR45 edits
  risk_codes.py; p17 FN0-c `portal_codes.py` pins set equality with the emitters' enums, so any later code
  needs its portal_codes row in the same commit.
- C7 `src/trader/sys/service/app.py`: p18 R18-03 (log hook), p19 FN24 (alive.json/heartbeat), p12 BT4
  (recorder wiring); PR31 and PR41 also edit it and already conflict with each other there.
- C8 `src/trader_dash/**` and the early portal L12: claimed by p7_p10 slice 4 (L12 -> B11) and p17 (LX-L12
  -> FN2; FN8 Brains pages overlap B11); p18 R18-14 adds a stripper/XSS corpus there. One owner.
- C9 One injection corpus: p17 PLAN:1338 says FN20 is "One prompt-injection corpus"
  (`tests/security/injection/corpus.jsonl`). p18 R18-18 writes it, p7_p10 B9 (PR31 lane) and p14 LE11/LH6
  each plan "an injection corpus", HB2 too (p17 PLAN:1119). Make B9/LE11/HB2 load the FN20 file.
- C10 `src/trader_domain/brain_catalog.py` Role: p11 OP17 and p14 LE11 (M-8).
- C11 UID/GID clash. PR25 creates GIDs 1004 coresock and 1005 supctl (`deploy/router/supervisor_image.py:
  49-50`, Dockerfile:60). Plans want users scout 1004 (p10 PLAN:285, :1341), lab 1005 and tape 1006 (p17
  PLAN:434-436, :490-492). Only p18 flags it, but it hits p10 OP8, p12 BT8 and p19 FN26 too.
- C12 `scripts/linux_gate.py` ARM64_SPOT_TESTS (+ `tests/unit/scaffold/test_linux_gate.py`): every arm64
  task of 11-19 appends there; PR41 and PR44 edit it. Only p14 flags it (for PR44).

With ROOT/P5-P6 PR files (owner now Claude, inactive; still merge conflicts):
- PR27 x PR41: conflict in `pyproject.toml` and `tests/architecture/rules/contracts.py`; PR27 x PR28:
  `pyproject.toml`, `test_tripwires.py` (git merge-tree). p18 reports only "HANDOFF vs main".
- PR28 x PR41: `pyproject.toml`, `test_tripwires.py`; PR28 x PR45 and PR28 x PR31: `test_tripwires.py`;
  PR28 x PR44: 13 learn/lab files (lab_vocab, learn_adapt, learn_records, learn_seq, 8 learn tests,
  test_tripwires).
- `src/trader/store/authorizer.py` (p19 FN27 VACUUM INTO) and `deferred.py` (p19 keys) vs PR41.
- `deploy/router/*`, `scripts/container_checks.py` (PR25) vs p18 FN15-FN19/FN22, p19 FN23/24/26/27, p12 BT8.
- Containment: PR36 is inside PR26; PR20 is inside PR41 (merge-base checks). PR29 is not inside PR33.

## 5. Open PRs

All 17 open PRs are named by at least one map. None is uncovered. But PR20, PR25 and PR41 have no closure
plan in these eight maps (they are the critical path for P11-10..23, BT8/10/12/14/15/18-22, LE4-LE13,
FN1-FN13, FN15 core.db/journal, FN16 dynamic, FN21, FN23-rest..FN29). Their plan is in the separate
p5-p20 maps (P0-3). Kimi sync-wip snapshots: only p17-portal-view (guard_view) and p19-outage-model
(verified_at_ms invariant) hold code not on their PR heads; p18/p19-resume/p20 snapshots differ only in
HANDOFF. Codex sync-wip p10-opportunity's scan_features/plans_static edits already equal main.

## 6. Verified as stated (spot checks on 49bafc04c and PR heads)

manage_vocab.py 904 / manage_eval.py 1120 lines (06583bd66); tests/unit/position files; risk_money.py:764
liquidation_price; risk_book.py:1102/:1156; scope.py:241 ExitEngine reserved, :743 PHASE_11_PACKAGES empty;
PR28 manager.py 907 / review.py 724, 64 files, conflicts HANDOFF + test_tripwires; PR44 clean;
risk_inputs.py:843, :1767-1799; risk_intent.py IntentOrigin AI/MANUAL only (also on PR41); canonical_json,
risk_reservations, virtual_account, paper_config in trader_domain; trader_lab skeleton; venue_core.py,
exec_plan.py, migrate.py, sim/exchange.py on PR20/PR41 not main; no admin/api, admin_wire, recon.py on any
ref; registry.py:253-260 promo human_rows_only, :269 learn./lab.; plan_eval.py AdaptView/adapt_set_id;
Masker, PatternScrubber, ScrubbingLogFilter, looks_like_secret, CORE_PEER_UIDS {0,1002,1003}; no
faulthandler in src; MountEntry has no options field; authorizer refuses VACUUM INTO; heartbeat key 5 s
(keys.py:614-621); deferred.py:46 `_PHASE_RECOVERY = 19`; core.alive in run_dir; 9a9cbc4fd ancestor of main;
PR29/PR33/PR26/PR36/PR27 conflict with main only in docs (PR26 also readme-answers); AR-P rows at 360-370.

## 7. UNVERIFIED

- Whether a phase_gate writer task exists in a plan not grepped (linux-design was grepped; none found).
- Whether SCOPE-EMPTY or another architecture test fails on a new `trader.sys.*` subpackage without a row.
- Whether the P5 plan allows building E17's admin_wire.py L0 slice before E16/E17 runtime.
- Whether VP-10 survives RULES-PRECEDENCE "every other gate ... the master prompt does not state"
  (it is a concrete portal security check, so likely kept).
- Whether the CANON "6-12 months of recorded data" families gate any phase exit.
- Router reachability and the router's current core/deploy state (no router contact).
- Evidence counts quoted from PR bodies and HANDOFF (47 PASS, 204 tests, 30/31 mutants, etc.) were not re-run.

## 8. Suggested corrections to the slice plan (short)

1. Put every PHASE_EXIT_NAMES entry and every AR-P amendment (incl. AR-P-18 void parts) in one keys/docs
   slot after PR31 and PR41 land (C1, C2, M-2, W-1, W-5).
2. Add a task "phase_gate row writer + ctl verb" to the P5 E4/E17 or P17 lane (M-1).
3. Add `linux_gate.py container` and `perf` as named CODE deps of every exit that needs them (M-3).
4. Give LE7, LE14a, LE8 remainder, B16, B17 and the P12 AMENDMENT 1 items explicit owners (M-4, M-5).
5. One owner for the PR28 split and BT7 (C3, C4); one owner for L12/trader_dash (C8); one corpus (C9);
   one ProtectionState and guard_view sequence (C5); settle UIDs 1004-1006 with PR25 before OP8/BT8/FN26 (C11).
6. Fix p18 R18-02 (MERGED), R18-05 (free now), p14 LE4 E19 (FORMAL-ONLY), p19 P19-A2 keys (needs OP1).
7. Copy the six worktree-only maps and this file to the canonical `.cache` path (P0-2).
