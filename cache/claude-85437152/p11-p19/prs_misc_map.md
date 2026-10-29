# Open pull requests outside the phase 11-19 maps: PR30, PR34, PR43 and the table of all open PRs

Written 2026-10-29 (~17:10 +0300) by a read-only mapping agent for Claude session 85437152 on win-naji.
Read-only on git: only `git fetch`, `git show/diff/log/merge-tree/ls-tree`, `gh pr view/list`. Nothing was
checked out, committed, pushed or closed. Base: `origin/main` = `49bafc04c` (fetched ~17:05 +0300).
Conflict checks: `git merge-tree --write-tree origin/main origin/<branch>` (local; GitHub shows UNKNOWN for most).

Location note: the task named `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/prs_misc_map.md`; the
write tool refused the base checkout from this worktree session, so this file is in the worktree's `.cache`
(same place as the sibling maps p11_map.md, p12_p13_map.md, p17_map.md). Copy it to the base `.cache` if the
lead wants it there.

## 0. A premise of the computed task is out of date (read first)

The computed task says ROOT Codex (01a18144) is actively working phases 5-6 (PR20, PR25, PR41) and that phase 20
is not taken. Two commits on main AFTER `f87b6e9ce` change that:

- `568a33b1a` (16:56 +0300) readme-answers "2026-10-29 — Claude takes every phase from 5 to 20 and finishes the
  project": Claude owns phases 5-20, including PR20, PR25, PR41 and every Codex branch, Codex's PR28 and Kimi's
  PR26, PR27, PR29, PR30, PR33, PR34, PR36. It says it "replaces ... the 'phase 20 is not taken' line".
- `49bafc04c` (17:00 +0300) "docs: stop ROOT and hand off all unfinished work to Claude", and on the PR41 branch
  `28eeee8c7` (17:01 +0300) "docs: release ROOT claims and retain exact Claude handoff" (HANDOFF rows: ROOT
  01a18144 and its three subagents STOPPED, designated successor Claude 85437152).

So, per the newest recorded user words, no PR is ROOT-active any more and PR30/PR34 belong to a Claude-owned
phase 20. This map still keeps PR20/PR25/PR41 out of its own scope (other maps), and treats PR30/PR34 as bounded
pieces to qualify and merge. The lead should re-read readme-answers (tail) before acting on "ROOT-active".

## 1. Table of ALL open pull requests (17)

Owner "now" follows readme-answers `568a33b1a` and HANDOFF `49bafc04c`. Size = `git diff --shortstat
origin/main...branch`. Ahead/behind = commits vs origin/main `49bafc04c`. Last activity = last commit on the branch.

| PR | Branch (head) | Draft | Original owner -> owner now | Last commit (+0300) | Ahead/behind | Size | Conflicts with main | Note |
|---|---|---|---|---|---|---|---|---|
| 46 | claude/p7-p8-providers (`4f06a5b3d`) | draft | Claude 85437152 (own) | 10-29 16:23 | 9/7 | 67 f, +6040 -10 | none | P7/P8 map |
| 45 | claude/p10-op2 (`33799a53b`) | draft | Claude 85437152 (own) | 10-29 16:50 | 9/15 | 19 f, +2753 -82 | none | P10 map; appends to `tests/unit/risk/test_engine_limit_properties.py` (also touched by PR43) |
| 44 | claude/le1-le2 (`14a33ea01`) | draft | Claude 85437152 (own) | 10-29 13:10 | 11/18 | 22 f, +6953 | none | LE1/LE2 reworked out of PR28: 6 files equal to PR28, 12 differ, 4 new |
| 43 | claude/preserve-lanes-20261023 (`667104328`) | NOT draft | Claude 85437152 (own) | 10-29 11:02 | 1/1238 | 84 f, +14173 -99 | 15 files (section 3) | close with a record (section 3) |
| 42 | claude/p7-p8-docs (`a551ce7b6`) | draft | Claude 85437152 (own) | 10-29 15:10 | 5/18 | 12 f, +1151 -105 | none | P7/P8 map |
| 41 | codex/p5-e15-paper-venue (`28eeee8c7`) | draft | ROOT Codex -> Claude (ROOT stopped 17:00) | 10-29 17:01 | 426/26 | 263 f, +72239 -542 | HANDOFF.md, readme-answers.md | P5 map; CONTAINS PR20 (PR20 head is an ancestor) |
| 36 | kimi/p17-history-boundary (`1ae52788d`) | draft | Kimi Code -> Claude (taken over) | 10-27 10:13 | 3/309 | 2 f, +54 -15 | HANDOFF.md | P17 map; CONTAINED in PR26 (PR36 head is an ancestor of PR26 head) |
| 34 | kimi/p20-release-model (`806143dd0`) | draft | Kimi Code -> Claude (closure; phase 20 now Claude's) | 10-27 10:20 | 4/363 | 3 f, +412 -7 | HANDOFF.md | this map, section 2 |
| 33 | kimi/p19-resume-model (`88f60dc83`) | draft | Kimi Code -> Claude (taken over) | 10-27 05:16 | 1/363 | 3 f, +280 -7 | HANDOFF.md | P19 map |
| 31 | codex/p9-ensemble (`18bcba079`) | draft | Codex -> Claude (phase 9, since 10-29 11:15) | 10-29 16:08 | 73/9 | 57 f, +14225 -105 | none | P9 map; edits `src/trader/config/keys.py` |
| 30 | kimi/p20-first-run-wizard (`87d3b4415`) | draft | Kimi Code -> Claude (closure; phase 20 now Claude's) | 10-27 00:41 | 1/377 | 3 f, +302 -3 | HANDOFF.md | this map, section 2 |
| 29 | kimi/p19-outage-model (`1780e1987`) | draft | Kimi Code -> Claude (taken over) | 10-27 06:53 | 2/377 | 3 f, +392 -3 | HANDOFF.md | P19 map; not contained in PR33 |
| 28 | codex/p11-position-management (`a578b26f4`) | draft | Codex -> Claude (idle since 10-27) | 10-27 05:31 | 55/380 | 64 f, +16381 -37 | HANDOFF.md, tests/architecture/test_tripwires.py | P11-16 map |
| 27 | kimi/p18-secret-sinks (`c702e0075`) | draft | Kimi Code -> Claude (taken over) | 10-27 05:48 | 3/381 | 9 f, +423 -11 | HANDOFF.md | P18 map |
| 26 | kimi/p17-portal-view (`3bea2dcec`) | draft | Kimi Code -> Claude (taken over) | 10-29 02:32 | 6/309 | 7 f, +661 -53 | HANDOFF.md, readme-answers.md | P17 map; holds PR36 |
| 25 | codex/p6-supervisor-runtime (`101593c92`) | draft | ROOT Codex -> Claude (ROOT stopped 17:00) | 10-27 04:07 | 86/404 | 32 f, +11038 -61 | AGENTS.md, HANDOFF.md, pyproject.toml | P6 map; holds `deploy/router/trader_release.py` (activation HELD) |
| 20 | codex/p5-e2-order-state (`f3e0b7be3`) | draft | ROOT Codex -> Claude (ROOT stopped 17:00) | 10-29 15:44 | 345/26 | 181 f, +55538 -273 | HANDOFF.md | P5 map; edits keys.py; inside PR41 |

Only PR43 has code conflicts with main. Every other conflict is in shared docs (HANDOFF, readme-answers,
AGENTS) or, for PR28, `tests/architecture/test_tripwires.py`; PR25 also `pyproject.toml`.
`gh` showed MERGEABLE/CLEAN for 42, 44, 45, 46, 31, CONFLICTING for 43, UNKNOWN for the rest (not computed yet).

## 2. Phase 20 bounded pieces: PR30 (FN34 wizard model) and PR34 (FN31 release model)

### 2.1 What they are

- PR30 `87d3b4415` (one commit): NEW `src/trader_domain/wizard_model.py` (150 lines), NEW
  `tests/unit/domain/test_wizard_model.py` (7 test functions, 21 cases), HANDOFF edit. Pure, frozen, stdlib-only
  (dataclasses, enum, types, typing) ten-step state machine; e-mail and safety flags required before completion.
- PR34 `90c6f865a`..`806143dd0` (4 commits; final source `4ed9cd1d4`; `806143dd0` only edits HANDOFF): NEW
  `src/trader_domain/release_model.py` (216 lines), NEW `tests/unit/domain/test_release_model.py` (13 test
  functions, 24 cases), HANDOFF edit. Pure G1-G8 activation/rollback state machine with UPDATE_HOLD, brain
  disarm, STUCK_SAFE and an ordered gate history.
- Neither file exists on main or in any other open PR. No newer unfinished edits: the sync-wip refs
  `sync-wip/win-naji/kimi/p20-first-run-wizard` and `.../kimi/p20-release-model` hold the same blobs
  (`97d8897cca`, `d093fc71d3`).
- Plan: `.cache/p17-design/PLAN.md` "PHASE 20" (line 1505); FN31 line 1519; FN34 line 1583; FN35/V20 lines
  1598-1611; the gate, section 5.2 (line 689). M§79 (master-prompt line 241) and RULES-PRECEDENCE line 48
  ("first-run wizard with the same ten steps").

### 2.2 Gate evidence (HANDOFF rows "Phase 20 first-run wizard", line 158, and "Phase 20 release model", line 160)

Evidence directories: `.cache/p20-first-run-wizard/linux-gate/`, `.cache/p20-release-model/linux-gate/`.
All runs: x86_64, Python 3.14.8, snapshot 1474 files (main is far larger now). `summary.json` records
`head: unknown`, so the binding of each run to a commit is UNVERIFIED (PR30 has one source commit; PR34's source
is `4ed9cd1d4`).

| PR | Label | Verdict | What ran |
|---|---|---|---|
| 30 | P20-WIZARD-A / -B | GREEN | focused pytest legs (the new test file) |
| 30 | P20-WIZARD-TOOLS | RED | ruff-check, ruff-format, mypy failed (kept) |
| 30 | P20-WIZARD-A2 / -B2 | GREEN | focused legs: 21 passed each |
| 30 | P20-WIZARD-ARCH | GREEN | architecture tests: 105 passed |
| 30 | P20-WIZARD-TOOLS2 | GREEN | ruff, format, mypy, lint-imports (32 contracts), lock verify |
| 34 | P20-RELEASE-A/-B, -A2/-B2, -A3/-B3 | GREEN | focused legs, 23 passed |
| 34 | P20-RELEASE-TOOLS, -TOOLS2 | RED | ruff/format (kept) |
| 34 | P20-RELEASE-TOOLS3 | GREEN | tools |
| 34 | P20-RELEASE-ARCH | GREEN | architecture: 105 passed |
| 34 | P20-RELEASE-INVARIANT-BEFORE-B | RED | direct ACTIVE accepted (the bug the invariants fix; kept) |
| 34 | P20-RELEASE-INVARIANT-A / -B | RED | 1 failure `test_wrong_gate_and_terminal_state_are_refused` (kept) |
| 34 | P20-RELEASE-INVARIANT-FINAL-A / -B | GREEN | focused legs |
| 34 | P20-RELEASE-TOOLS4 / -TOOLS5 | RED | complexity, line length (kept) |
| 34 | P20-RELEASE-FINAL2-A / -B | GREEN | focused legs: 24 passed each, 0 fail/error/skip/deselected |
| 34 | P20-RELEASE-TOOLS6 | GREEN | ruff, format (1095 files), mypy (1070), 32 contracts, locks |

No run is the authoritative gate (a) of plan section 5.2 ("the full pytest suite in legs A and B" plus tools)
on the committed source. HANDOFF itself says "fullgate/review/deploy OPEN" and "not FN34/FN31/P20 acceptance".
PR34 has one PR comment (2026-10-27 07:20Z) repeating the same evidence; no reviews on either PR.

### 2.3 Dependency classification

The pure models (what the PRs contain):

| Need | Class | Evidence |
|---|---|---|
| `tests.conftest.PROJECT_ROOT` (test import) | MERGED | `tests/conftest.py:35` on main |
| any other project module | none | both modules import only dataclasses/enum/types/typing; both test files assert it |
| phase 17/18/19 formal exits | FORMAL-ONLY | not a blocker (user 2026-10-29) |
| soak time | none | a pure model has no calendar step |
| user act | none | none for the models |

The rest of FN34 and FN31 (NOT in these PRs; listed so nobody calls the PRs FN or phase acceptance):

| Item | Class | Component / owner / where |
|---|---|---|
| FN34 `src/trader/admin/api/wizard.py` (wizard.status verb), `static/wizard.*` | CODE | not on main (main has `src/trader/admin/ctl` and `vault` only), in no PR; needs the portal kernel (Phase 17 FN0: PR26 `src/trader_domain/portal_view.py`, now Claude's) and the admin_wire verbs (P17 PLAN 4.4, line 582) |
| FN34 real provider test states (Connected / Authentication Required / ...) | CODE | Phase 7/8 providers (PR46, PR42) and Phase 9 routing (PR31); Claude, active today |
| FN34 safe-box steps (phone pairing, new root certificate) | CODE + USER-ACT | SI lane safe-box page (branch UNVERIFIED); his iPhone pairing and "full trust" toggle (P17 PLAN line 2000) |
| FN34 e-mail step | USER-ACT | Gmail app password with 2-Step Verification (P17 PLAN line 1984); `trader-safebox mail set` wrapper (AMENDMENT 3, line 1934) |
| FN31 activation transaction on the router | CODE | `deploy/router/trader_release.py` exists only on PR25 (`codex/p6-supervisor-runtime`); its docstring: "activation and native broker composition remain HELD"; owner now Claude |
| FN31 preconditions "no order SENT/UNKNOWN", "every position VERIFIED" | CODE | Phase 5 OMS/recon: PR20 + PR41 (`codex/p5-*`), owner now Claude |
| FN31 G0 "safe box READY", staged activation at his START, pending/tries rule | CODE + USER-ACT | P17 AMENDMENT 3 (line 1941); SI lane; START is his press |
| FN31 gate (c) `linux_gate.py container` | CODE | not on main: `scripts/linux_gate.py` has image/gate/pytest/tool/arm64/lock/run only; plan 5.2 says "(from Linux L9)"; also absent on PR25 |
| FN31 G8 10-minute stability | CALENDAR | 10 minutes per activation drill |
| Phase 20 exit (V20, FN35 drills, RS0-RS9, D1-D6, clean installs on the router) | USER-ACT + CALENDAR | his RouterOS run blocks and drills (P17 PLAN lines 1598-1611); `user_approval` |

### 2.4 What is left to qualify and merge PR30 and PR34 (bounded pieces only)

Common to both:
1. Bring the branch up to date with an ordinary merge of origin/main (no rebase, no force push). The only
   conflict is `docs/HANDOFF.md` (merge-tree). Keep main's HANDOFF and re-apply the PR's row update.
2. Run the authoritative gate (a) on the merged head: `C:/Python314/python.exe -I scripts/linux_gate.py gate
   --label P20-WIZARD` (resp. `P20-RELEASE`): tools + full legs A and B. The old 1474-file evidence does not
   qualify the merged tree. Whether a newer main test (an L0 inventory or rule added since 10-27) reacts to a
   new `trader_domain` module is UNVERIFIED until this gate runs (I found no module list that needs them:
   `tests/architecture/rules/plans_static.py` lists only plan modules).
   FN34 is "gate a"; FN31 is "gate a, c", and (c) does not exist yet, so the bounded PR34 merge can claim (a) only.
3. Independent integrated review (not the author), then mark ready and merge; record the merge in HANDOFF.

PR30 specific (plan reconciliation before review; record the decision in the PR body):
- P17 AMENDMENT 2 (line 1929): "FN34: wizard step 'exchanges'" (multi-venue), and the FV amendment (four venues).
  The model has one `exchange_ready` flag.
- P17 AMENDMENT 3 (line 1950): steps "pair your phone with the safe box" and "install the new safe-box root
  certificate"; the e-mail step becomes the sbox wrapper (line 1934). Not modelled.
- RULES-PRECEDENCE "User amendment of portal secret entry (2026-10-25)" (line 70): exchange and provider
  credentials may now be entered in the portal. The FN34 test "no secret input on any portal page" is superseded
  for the UI; the model holds no secret and stays valid.
- Provider set: M§79/M§80 name ChatGPT, Claude, Gemini (steps 4-6), and RULES-PRECEDENCE keeps "the same ten
  steps", but readme-answers 2026-10-25 agreed six providers (Grok, Gemini/AGY, ChatGPT/Codex, Claude, Kimi,
  Copilot). The model requires all three tests to be CONNECTED to finish, so an honestly UNAVAILABLE or
  AUTHENTICATION_REQUIRED provider (M§80) blocks completion forever. Review question: intended, or should a
  provider step accept an honest non-CONNECTED state the way LOCAL_AI accepts SKIPPED? Decide; do not guess.
- Choice: extend the model (extra required flags like the existing e-mail/safety flags, keeping ten steps) or
  merge it as "M§79 ten steps only" and open FN34 follow-ups. Either way, say it in HANDOFF.

PR34 specific:
- P17 AMENDMENT 3 for FN31 (line 1941): G0 "safe box READY", stage from the sbgk token, G8 refinement for SI
  releases, the si peer, staged activation at his START, `/data/releases/current` pending/tries rule. The model
  has G1-G8 only.
- Plan rollback rule (line 1538): "any failure means an automatic rollback, then the same gates". The model ends
  in terminal ROLLED_BACK and runs no gate for the restored release. Review question.
- Plan mutations for FN31 (line 1543): "skip G5; activate with LIVE RUNNING; a rollback across the schema; the
  lva_ voided by UPDATE_HOLD". The first three apply to the model now (scratch script under `.cache/<label>/`,
  the test goes RED, restore, gate GREEN: plan 5.2 "Mutation discipline"). Not done yet.
- Same choice as PR30: merge as the bounded G1-G8 model with follow-ups recorded, or extend first.

Neither PR depends on a phase 5/6 component. Both can be qualified and merged now.

### 2.5 Phase 20 exit criteria (for reference; phase 20 is not closed by these PRs)

- `docs/ARCHITECTURE.md` line 370, AR-P-20: "clean Linux deployment, upgrade keeps DB, removal";
  `clean_installs` = 3; `upgrade_preserves_data` = true. AR-P-00 (line 320) adds `regression_green`,
  `docs_updated`, `user_approval`.
- Plan acceptance: FN31 "GATE (a), (c)"; FN34 "GATE (a)"; FN35 "V20 GREEN, then the hardening round (section 7)";
  V20 (line 1602): "the gate twice; arm64; container; every mutation of FN30-FN34 twice; the deployment
  checklist below; his Arabic report"; the GO LIVE deployment checklist (lines 1603-1610).
- `src/trader/config/keys.py` lines 133-147 on main: `PHASE_EXIT_NAMES` has phases 1 and 4 only.
- PROPOSED (not on any branch): `PHASE_20_EXIT_NAMES = ("clean_installs", "upgrade_preserves_data",
  "v20_gate_twice", "v20_mutations_killed", "deployment_checklist_complete")`, with `COMMON_EXIT_NAMES`.
  The first two are AR-P-20's own names; the other three come from V20/FN35. Collision: `keys.py` is edited
  today by PR20, PR31 and PR41, so adding phase 20 there waits for (or joins) that slot.

## 3. PR43 `claude/preserve-lanes-20261023` (`667104328`): file-by-file record

Commit `667104328` (2026-10-29 11:02 +0300), parent `730bc988d` (2026-10-23 23:52). Message: "Not reviewed or
gated. Kept so nothing is lost ... main may already hold newer versions of these lanes." 84 files.

Findings:
1. The 84 files are byte-identical to the sync-wip snapshot `9c72aa5f4` (`origin/sync-wip/win-naji/
   project-status-remaining-dd262f`, 2026-10-24 00:14), which already preserved them (`git diff --name-only
   9c72aa5f4 667104328 -- <84 files>` is empty). The later ref `origin/sync-wip/win-naji/claude/preserve-lanes-
   20261023` (`2d7d56bf1`) only adds 283 pytest temp files under `pytest-of-NSDAA/` (no project work).
2. Codex preserved and then corrected this same work on 2026-10-24 in three commits that reached main through
   PR9 (merge `bcdf167c2`, 2026-10-24 22:14):
   - `598201443` "feat: preserve Kraken public stream seam and ping configuration" (KR4, 26 files);
   - `14d760171` "feat: preserve Bybit public reads and truthful bracket provenance" (MV7, 66 files);
   - `1cdbe35b6` "test: preserve multivenue properties and exercise 60 concurrent admissions" (MV14c, 6 files).
   HANDOFF (main) entries of 2026-10-24 at lines 3380-3437 describe the corrections; board row line 279
   says the MV0-MV1-MV14/KR0-KR1-KR12 prerequisite scope is in merged PR9.
3. 69 of 84 files are byte-identical to main. The other 15 are OLDER versions: main's version came later
   (Codex's fixes), and nothing in PR43's version of them is missing on main. Checked by reading every
   PR43-only line of `git diff origin/main 667104328`:
   - `bybit/client.py`: main adds the retCode 10009 600 s IP-ban stop (peer finding).
   - `bybit/parse_instruments.py`: main adds the `NON_ASCII_SYMBOL` exclusion.
   - `bybit/parse_market.py` + `tests/unit/adapters/bybit/test_parse_market.py`: PR43 labels public tiers
     `SIGNED_READ` (a false label, its own docstring says so); main uses `BracketSource.VENUE_PUBLIC_READ`.
   - `bybit/settings.py`: main bounds the deadlines by `MAX_DEADLINE_MS`.
   - `stream_seam.py`, `tests/unit/stream/test_kraken_dialect.py`: line-length reflow only.
   - `scope_mv.py`: main adds the OKX MV8 URL grants (`162653b06`).
   - `test_tripwires.py`, `test_scope_kr_rule.py`: main adds the SI4 safe-box signing rows and later guards
     (`3c318e2e9`, `ba5451342`); the PR43-only lines are old forms of the same assertions.
   - risk `strategies.py`, `test_engine_evaluate.py`, `test_engine_gate_properties.py`,
     `test_engine_limit_properties.py`, `test_risk_math_properties.py`: main has RK-T06 with 60 candidates
     (20 per venue) and real approvals, the thorough-profile 10000 rule, finer property domains and `event()`
     statistics (`1cdbe35b6`, `0525a5d58`, `8e0abbd73`, `97e636807`); PR43 has the older 20-candidate,
     all-CALC_FAILURE version and coarser integer domains of the same tests.
4. Unique content in PR43: NONE. No plan task needs to absorb anything from it.
5. Open debts of these lanes that are NOT in PR43 (from the 2026-10-24 HANDOFF entries) and their owners:
   - KR4 (`.cache/kr-design/PLAN.md` line 1257): KR9 (line 1441) must consume the configured `ws_ping_s` once the
     Kraken hub exists. Full Linux + ARM acceptance of the KR4 checkpoint was "still pending" on 10-24; board
     row 279 says the prerequisite scope is in merged PR9 (exact KR4 coverage there UNVERIFIED).
   - MV7 (`.cache/mv-design/PLAN.md` line 1128): MV12 (line 1280) must consume the richer `BybitDecodedFrame`
     before integration is claimed.
   - MV14c (part of MV14, line 1359): in PR9 / accepted Phase 4 scope.
   - Phase 10: `.cache/claude-85437152/p7-p10/P10-1-readings/op-order.md` step 3 (line 128) waits for "PR #43
     reconciled" before OP4 (stream side) and before OP2a's properties go into P4's four property files.
     With this record that wait is over: OP4 builds on main's `stream_seam.py`, and OP2a's properties go into
     main's property files (PR45 already appends there).
6. Recommendation: CLOSE PR43 without merging (keep the branch), with a comment that cites findings 1-4 and this
   file; update the HANDOFF row "Open pull request closure" and the op-order step 3 note. A close needs no gate.
   Merging it would only revert Codex's fixes in 15 files.

Per-file table (lane = the main commit that preserved the file; "main last" = last main commit touching it):

| # | File | Lane (main commit) | State vs main | main last |
|---|---|---|---|---|
| 1 | `src/trader/adapters/base/transport/scrub.py` | KR4 (598201443) | identical | `598201443` |
| 2 | `src/trader/adapters/base/transport/stream_model.py` | KR4 (598201443) | identical | `598201443` |
| 3 | `src/trader/adapters/base/transport/stream_policy.py` | KR4 (598201443) | identical | `598201443` |
| 4 | `src/trader/adapters/base/transport/ws_transport.py` | KR4 (598201443) | identical | `598201443` |
| 5 | `src/trader/adapters/bybit/__init__.py` | MV7 (14d760171) | identical | `14d760171` |
| 6 | `src/trader/adapters/bybit/budget.py` | MV7 (14d760171) | identical | `14d760171` |
| 7 | `src/trader/adapters/bybit/client.py` | MV7 (14d760171) | OLDER, superseded (diff +1/-7 PR side) | `14d760171` |
| 8 | `src/trader/adapters/bybit/endpoints.py` | MV7 (14d760171) | identical | `14d760171` |
| 9 | `src/trader/adapters/bybit/market_client.py` | MV7 (14d760171) | identical | `14d760171` |
| 10 | `src/trader/adapters/bybit/outcomes.py` | MV7 (14d760171) | identical | `14d760171` |
| 11 | `src/trader/adapters/bybit/parse_instruments.py` | MV7 (14d760171) | OLDER, superseded (diff +3/-12 PR side) | `14d760171` |
| 12 | `src/trader/adapters/bybit/parse_market.py` | MV7 (14d760171) | OLDER, superseded (diff +5/-4 PR side) | `14d760171` |
| 13 | `src/trader/adapters/bybit/parsing.py` | MV7 (14d760171) | identical | `14d760171` |
| 14 | `src/trader/adapters/bybit/settings.py` | MV7 (14d760171) | OLDER, superseded (diff +4/-5 PR side) | `14d760171` |
| 15 | `src/trader/adapters/bybit/stream_catalog.py` | MV7 (14d760171) | identical | `14d760171` |
| 16 | `src/trader/adapters/bybit/stream_codec.py` | MV7 (14d760171) | identical | `14d760171` |
| 17 | `src/trader/adapters/kraken/__init__.py` | KR4 (598201443) | identical | `598201443` |
| 18 | `src/trader_domain/stream_seam.py` | KR4 (598201443) | OLDER, superseded (diff +2/-3 PR side) | `598201443` |
| 19 | `tests/architecture/rules/scope_kr.py` | KR4 (598201443) | identical | `598201443` |
| 20 | `tests/architecture/rules/scope_mv.py` | MV7 (14d760171) | OLDER, superseded (diff +0/-5 PR side) | `162653b06` |
| 21 | `tests/architecture/test_tripwires.py` | KR4 (598201443) | OLDER, superseded (diff +13/-1144 PR side) | `3c318e2e9` |
| 22 | `tests/contract/stream/suite.py` | KR4 (598201443) | identical | `598201443` |
| 23 | `tests/contract/stream/test_ws_transport_keepalive.py` | KR4 (598201443) | identical | `598201443` |
| 24 | `tests/unit/adapters/bybit/__init__.py` | MV7 (14d760171) | identical | `14d760171` |
| 25 | `tests/unit/adapters/bybit/data/README.md` | MV7 (14d760171) | identical | `14d760171` |
| 26 | `tests/unit/adapters/bybit/data/error_instruments_bad_category.json` | MV7 (14d760171) | identical | `14d760171` |
| 27 | `tests/unit/adapters/bybit/data/error_tickers_unknown_symbol.json` | MV7 (14d760171) | identical | `14d760171` |
| 28 | `tests/unit/adapters/bybit/data/error_unknown_path_404.json` | MV7 (14d760171) | identical | `14d760171` |
| 29 | `tests/unit/adapters/bybit/data/funding_history_btcusdt_l10.json` | MV7 (14d760171) | identical | `14d760171` |
| 30 | `tests/unit/adapters/bybit/data/funding_history_pufferusdt_l10.json` | MV7 (14d760171) | identical | `14d760171` |
| 31 | `tests/unit/adapters/bybit/data/index_price_kline_btcusdt_1m_l5.json` | MV7 (14d760171) | identical | `14d760171` |
| 32 | `tests/unit/adapters/bybit/data/instruments_linear_all_rules.json` | MV7 (14d760171) | identical | `14d760171` |
| 33 | `tests/unit/adapters/bybit/data/instruments_linear_all_selected.json` | MV7 (14d760171) | identical | `14d760171` |
| 34 | `tests/unit/adapters/bybit/data/instruments_linear_closed_page1_selected.json` | MV7 (14d760171) | identical | `14d760171` |
| 35 | `tests/unit/adapters/bybit/data/instruments_linear_closed_page2_cursor.json` | MV7 (14d760171) | identical | `14d760171` |
| 36 | `tests/unit/adapters/bybit/data/instruments_linear_delivering.json` | MV7 (14d760171) | identical | `14d760171` |
| 37 | `tests/unit/adapters/bybit/data/instruments_linear_page1_limit3.json` | MV7 (14d760171) | identical | `14d760171` |
| 38 | `tests/unit/adapters/bybit/data/instruments_linear_page2_cursor.json` | MV7 (14d760171) | identical | `14d760171` |
| 39 | `tests/unit/adapters/bybit/data/instruments_linear_prelaunch.json` | MV7 (14d760171) | identical | `14d760171` |
| 40 | `tests/unit/adapters/bybit/data/kline_btcusdt_1m_l10.json` | MV7 (14d760171) | identical | `14d760171` |
| 41 | `tests/unit/adapters/bybit/data/kline_btcusdt_d_l3.json` | MV7 (14d760171) | identical | `14d760171` |
| 42 | `tests/unit/adapters/bybit/data/kline_btcusdt_interval7_empty.json` | MV7 (14d760171) | identical | `14d760171` |
| 43 | `tests/unit/adapters/bybit/data/mark_price_kline_btcusdt_1m_l5.json` | MV7 (14d760171) | identical | `14d760171` |
| 44 | `tests/unit/adapters/bybit/data/open_interest_btcusdt_5min_l5.json` | MV7 (14d760171) | identical | `14d760171` |
| 45 | `tests/unit/adapters/bybit/data/orderbook_btcusdt_l50.json` | MV7 (14d760171) | identical | `14d760171` |
| 46 | `tests/unit/adapters/bybit/data/orderbook_rlusdusdt_l50.json` | MV7 (14d760171) | identical | `14d760171` |
| 47 | `tests/unit/adapters/bybit/data/recent_trade_btcusdt_l20.json` | MV7 (14d760171) | identical | `14d760171` |
| 48 | `tests/unit/adapters/bybit/data/risk_limit_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 49 | `tests/unit/adapters/bybit/data/risk_limit_rlusdusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 50 | `tests/unit/adapters/bybit/data/system_status.json` | MV7 (14d760171) | identical | `14d760171` |
| 51 | `tests/unit/adapters/bybit/data/tickers_linear_all_selected.json` | MV7 (14d760171) | identical | `14d760171` |
| 52 | `tests/unit/adapters/bybit/data/tickers_linear_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 53 | `tests/unit/adapters/bybit/data/time.json` | MV7 (14d760171) | identical | `14d760171` |
| 54 | `tests/unit/adapters/bybit/data/time_bytick.json` | MV7 (14d760171) | identical | `14d760171` |
| 55 | `tests/unit/adapters/bybit/data/ws_all_liquidation.json` | MV7 (14d760171) | identical | `14d760171` |
| 56 | `tests/unit/adapters/bybit/data/ws_control.json` | MV7 (14d760171) | identical | `14d760171` |
| 57 | `tests/unit/adapters/bybit/data/ws_kline_1_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 58 | `tests/unit/adapters/bybit/data/ws_orderbook1_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 59 | `tests/unit/adapters/bybit/data/ws_orderbook50_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 60 | `tests/unit/adapters/bybit/data/ws_public_trade_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 61 | `tests/unit/adapters/bybit/data/ws_tickers_btcusdt.json` | MV7 (14d760171) | identical | `14d760171` |
| 62 | `tests/unit/adapters/bybit/support.py` | MV7 (14d760171) | identical | `14d760171` |
| 63 | `tests/unit/adapters/bybit/test_budget.py` | MV7 (14d760171) | identical | `14d760171` |
| 64 | `tests/unit/adapters/bybit/test_market_client.py` | MV7 (14d760171) | identical | `14d760171` |
| 65 | `tests/unit/adapters/bybit/test_outcomes.py` | MV7 (14d760171) | identical | `14d760171` |
| 66 | `tests/unit/adapters/bybit/test_parse_instruments.py` | MV7 (14d760171) | identical | `14d760171` |
| 67 | `tests/unit/adapters/bybit/test_parse_market.py` | MV7 (14d760171) | OLDER, superseded (diff +1/-1 PR side) | `14d760171` |
| 68 | `tests/unit/adapters/bybit/test_settings_and_table.py` | MV7 (14d760171) | identical | `14d760171` |
| 69 | `tests/unit/adapters/bybit/test_stream_catalog.py` | MV7 (14d760171) | identical | `14d760171` |
| 70 | `tests/unit/adapters/bybit/test_stream_codec.py` | MV7 (14d760171) | identical | `14d760171` |
| 71 | `tests/unit/boundary/test_scope_kr_rule.py` | KR4 (598201443) | OLDER, superseded (diff +7/-12 PR side) | `ba5451342` |
| 72 | `tests/unit/domain/test_stream_seam.py` | KR4 (598201443) | identical | `598201443` |
| 73 | `tests/unit/risk/strategies.py` | MV14c (1cdbe35b6) | OLDER, superseded (diff +4/-7 PR side) | `0525a5d58` |
| 74 | `tests/unit/risk/test_engine_evaluate.py` | MV14c (1cdbe35b6) | OLDER, superseded (diff +18/-80 PR side) | `1cdbe35b6` |
| 75 | `tests/unit/risk/test_engine_gate_properties.py` | MV14c (1cdbe35b6) | OLDER, superseded (diff +4/-83 PR side) | `97e636807` |
| 76 | `tests/unit/risk/test_engine_limit_properties.py` | MV14c (1cdbe35b6) | OLDER, superseded (diff +7/-95 PR side) | `8e0abbd73` |
| 77 | `tests/unit/risk/test_risk_math_properties.py` | MV14c (1cdbe35b6) | OLDER, superseded (diff +5/-147 PR side) | `97e636807` |
| 78 | `tests/unit/stream/test_dialect_controls.py` | KR4 (598201443) | identical | `598201443` |
| 79 | `tests/unit/stream/test_kraken_dialect.py` | KR4 (598201443) | OLDER, superseded (diff +1/-2 PR side) | `598201443` |
| 80 | `tests/unit/stream/test_no_raw_send.py` | KR4 (598201443) | identical | `598201443` |
| 81 | `tests/unit/stream/test_ping_and_budget.py` | KR4 (598201443) | identical | `598201443` |
| 82 | `tests/unit/transport/test_scrub_kraken.py` | KR4 (598201443) | identical | `598201443` |
| 83 | `tests/unit/transport/test_scrub_venue_headers.py` | KR4 (598201443) | identical | `598201443` |
| 84 | `tests/unit/transport/test_stream_policy.py` | KR4 (598201443) | identical | `598201443` |

Counts: 69 identical, 15 older-superseded, 0 unique. Lanes: KR4 19 files, MV7 60 files, MV14c 5 files.

## 4. Remaining items in this scope

| Id | What | Deps (class) | Blocked now? | Size |
|---|---|---|---|---|
| PRM-1 | Close PR43 with a record (comment citing section 3; keep branch); HANDOFF board row "Open pull request closure"; op-order step 3 note "PR #43 settled: dropped, OP4 and OP2a properties unblocked" | none | no | S |
| PRM-2 | PR30: merge main (HANDOFF conflict only), decide FN34 amendment handling (exchanges step, safe-box pairing/root cert, sbox e-mail, portal secret entry, provider completion rule), gate (a) `P20-WIZARD`, independent review, ready, merge | none for the pure model (MERGED: tests/conftest.py PROJECT_ROOT) | no | S-M |
| PRM-3 | PR34: merge main (HANDOFF conflict only), decide FN31 AMENDMENT 3 handling (G0, staged START, pending/tries, re-gating after rollback), model mutations (skip G5, LIVE without UPDATE_HOLD, rollback across schema), gate (a) `P20-RELEASE`, independent review, ready, merge | none for the pure model | no | S-M |
| PRM-4 | Record PR36 as contained in PR26 (close PR36 when PR26 merges, or merge PR36 first) | PR26 (P17 map, Claude) | no (record now) | S |
| PRM-5 | Record PR20 as contained in PR41 (merging PR41 carries PR20) | PR41 (P5 map, Claude) | no (record now) | S |
| PRM-6 | Add `PHASE_EXIT_NAMES[20]` (proposal in 2.5) | CODE slot: `src/trader/config/keys.py` edited by PR20, PR31, PR41 | yes, until that slot lands | S |
| PRM-7 | Rest of FN34/FN31 and the Phase 20 exit (not PR work) | CODE: admin api/static wizard (not built), PR26 portal kernel, PR25 trader_release.py activation, PR20/PR41 OMS facts, SI safe-box READY, `linux_gate.py container`; CALENDAR: G8 10 min; USER-ACT: RouterOS run blocks, drills, phone pairing, Gmail app password, START, user_approval | yes | L |

## 5. Proposed slices

1. S1 (now, no gate): close PR43 with the record; one HANDOFF commit on main (board row + "Now"), op-order note.
   Also record the PR36-in-PR26 and PR20-in-PR41 containment in the same HANDOFF commit.
2. S2 (now): PR30 qualification on its own branch (merge main, reconciliation decision in PR body, gate (a)
   `P20-WIZARD`, review, merge).
3. S3 (now, can run after S2 or in parallel on its own branch): PR34 qualification (merge main, 3 model
   mutations, gate (a) `P20-RELEASE`, review, merge). Gate runs share the laptop Docker; run them one after
   the other.
4. S4 (later, with the keys.py slot): phase 20 exit names.

## 6. Collisions

- Ownership premise: the computed task calls PR20/PR25/PR41 ROOT-active and phase 20 untaken; main `568a33b1a`
  and `49bafc04c` (and PR41 `28eeee8c7`) say ROOT stopped and Claude owns phases 5-20. Newer user words win.
- PR43 and PR45 both edit `tests/unit/risk/test_engine_limit_properties.py`; closing PR43 removes the clash.
- PR43 conflicts with main in 15 code files; it must not be merged.
- PR36 is inside PR26; PR20 is inside PR41: merge order matters, never merge the inner one after the outer one
  with a different resolution.
- PR44 vs PR28: 12 learn files differ and 4 are new in PR44; PR28 must be reconciled against PR44 when it lands.
- `src/trader/config/keys.py`: edited by PR20, PR31, PR41; phase exit names for any phase join that slot.
- `deploy/router/trader_release.py`: on PR25 only; FN30 (image-receive) and FN31 (activate) both extend it later.
- PR28 conflicts with main in `tests/architecture/test_tripwires.py`; PR25 in `AGENTS.md` and `pyproject.toml`.
- Map file location: written in the worktree `.cache` (tool refused the base checkout), like the sibling maps.

## 7. User acts in this scope

- None for PR43, PR30, PR34 as bounded merges (closing/merging PRs on his repo is already authorized by his
  words «ابدا قفل المعلقات» and the 2026-10-29 readme-answers rows).
- Phase 20 itself (not this scope): RouterOS run blocks RS0-RS9 and drills DR-1..DR-8, D1-D6; phone pairing and
  root-certificate full trust; Gmail app password; the START press for staged activation; the phase 20
  `user_approval`.
