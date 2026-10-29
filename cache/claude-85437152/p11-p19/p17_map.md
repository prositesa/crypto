# Phase 17 (portal / dashboard) closure map

Writer: Claude 85437152 subagent, win-naji, 2026-10-29 (read-only run; this file is the only file written).
Location note: the task named C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/p17_map.md. The session's
worktree guard refused a write into the base checkout, so this file is at the worktree path
C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/p11-p19/p17_map.md.
(An empty folder .cache/claude-85437152/p11-p19 was created in the base checkout by a mkdir before the guard fired.)

Base: origin/main = 568a33b1a (fetched during this run; it was f87b6e9ce at the start, the only change is
docs: HANDOFF + readme-answers "Claude takes every phase from 5 to 20").
Plan: .cache/p17-design/PLAN.md, sha256 6f25a24f... (same hash as Kimi's claim .cache/p17-full-closure/claim.json,
so the plan did not change since Kimi's claim).
User rule used (readme-answers 2026-10-29, "Phases close as soon as they do not depend on 5/6"): a part that does not
REALLY depend on an open phase closes now; a real dependency waits only for the named component; a formal exit of an
earlier phase is no longer a blocker.

Tags: CODE (component not on origin/main), MERGED (on origin/main, path cited), FORMAL-ONLY (not a blocker),
CALENDAR (wall time), USER-ACT (only the user). UNVERIFIED = not checked.

## 1. Verdict

- Phase 17 CANNOT close fully now. The portal is the consumer of phases 5-16. Almost every FN task needs a producer
  that is not on main and, for most of them, not started on any branch.
- What CAN close now (no real dependency): the PR36 fixture repair, and the FN0 pure L0 subset
  (portal_view, guard_view, portal_codes without LEARN, notify_model types, the trader_dash docstring).
  FN0 keys can also be done now, but only as a sequenced change (contested file, two decisions to cite).
- The first hard CODE blockers: P5 E17 (AdminApi + src/trader_domain/admin_wire.py), Linux L9/L10 (PR25) and then
  L12 (not started), P10 OP4/OP5/OP11/OP14, brain B11/B16/B17, P12 BT15/BT21, learning LE12/LE13, SAFE BOX SI7/SI8.
- Phase 17 has no CALENDAR soak of its own (AR-P-17 and the plan name none).

## 2. What exists today

On origin/main (568a33b1a):
- src/trader_dash/__init__.py and py.typed only (docstring still says "127.0.0.1 ... Phase 17"). No app, routes, static.
- No src/trader_domain/admin_wire.py, no src/trader/admin/api/, no portal_view/portal_codes/notify_model/guard_view.
- MERGED producers the portal can reuse:
  - L8 core.sock read-only server: src/trader/sys/service/server.py, schemas src/trader_domain/health_wire.py
    (verbs health, market.snapshot, market.subscribe; peers 0, 1002, 1003).
  - CandleStore: src/trader/marketdata/candle_store.py:391.
  - Code enums for the catalogue: src/trader_domain/risk_codes.py:75 RiskCode (RISK, NTC, MODE, SYS, EXCH members),
    src/trader_domain/market_quality.py:176 NoTradeCode, src/trader_domain/scan_vocab.py:228 MissReason.
  - Portal account-email projection (Codex, B11/FN8 L0): src/trader_domain/brain_identity.py (commit be061a549,
    2026-10-25): EmailState KNOWN/ABSENT/UNKNOWN, IdentityView, project_identity. Display only. No consumer yet.
    HANDOFF row "Portal linked-account email projection": B6/B7/B11 real producer and portal consumer OPEN.
  - Dash libraries are pinned already (pyproject [dash]: fastapi 0.142.2, starlette 1.7.0, uvicorn 0.54.0;
    requirements.lock also has sse-starlette 3.5.0, h11 0.16.0). No new download for FN2. Fonts (Q6) still need his yes.
- Not anywhere (main or any open branch, git grep): WatchControl, TriggerEngine, account.subscribe, catch_rate,
  surges.recent, equity_series, admin_wire, LEARN.* codes, trader_dash routes.

On branches:
- PR26 kimi/p17-portal-view head 3bea2dcec (6 commits ahead, 309 behind main):
  - 3aa28b5c0 portal_view.py (234 lines) + test_portal_view.py (226 lines): upnl_linear, upnl_inverse,
    coin_value_usd, roe, margin_ratio, r_multiple, NetPnl, trading_day_bounds, AgeState, fmt_signed.
  - 171bef00f, 57a46738d, 1ae52788d = PR36 (fixture), merged into PR26 by 3bea2dcec.
  - 8aef86705 docs: AGENTS.md "Phase 17 exception" bullet, HANDOFF, readme-answers (+118 lines).
  - Original full gate on 3aa28b5c0: RED, A 37938 pass, B 37937 pass + 1 FAIL
    tests/unit/ctl/test_stage_a_wiring.py::test_existing_native_listing_closure_blocks_collection_until_actual_composite_repair
    ("RISK.STATS_UNAVAILABLE: no sigma for BTC"). Evidence .cache/p17-portal-view/linux-gate/P17-FN0-PORTAL-VIEW/run-0001
    (summary head "unknown"). The failing test is a Phase 3 ctl test, not portal code.
  - Merged source 3bea2dcec: only the affected history test re-run, A/B 48/48 GREEN
    (.cache/p17-full-closure/history-qualified.json). No full gate, no arm64 on 3bea2dcec.
- PR36 kimi/p17-history-boundary head 1ae52788d (3 ahead, 309 behind): test-only repair of the same test
  (_fresh_history_plan; replan when a bar closes during bootstrap). Full gate GREEN A/B 37886 recorded in HANDOFF on
  57a46738d (.cache/p17-history-boundary/linux-gate/P17-H1-FIXTURE-GATE/run-0001/summary.json says verdict GREEN but
  head "unknown": the binding to 57a46738d is UNVERIFIED from the file itself). Base is 309 commits old.
- UNCOMMITTED Kimi work: sync-wip/win-naji/kimi/p17-portal-view = fae1e94ae (2026-10-29 02:45) adds
  src/trader_domain/guard_view.py (118 lines: ProtectionState, ProtectionView, RouterDownView) and
  tests/unit/domain/test_guard_view.py (109 lines). Host-only check 7/7 + ruff/format/mypy
  (.cache/p17-full-closure/claim.json "guard_view_host"); first host run was 6 pass 1 fail, repaired in the test only
  (guard-view-first-host.json). No Linux leg yet. Must be preserved and committed, not rewritten.
- Kimi's claim .cache/p17-full-closure/claim.json lists FN0 owned paths: admin_wire.py, portal_codes.py,
  notify_model.py, guard_view.py, trader_dash/__init__.py and their tests, plus test_stage_a_wiring.py.

## 3. Task-by-task map (plan .cache/p17-design/PLAN.md section 6, lines 754-1256)

Plan header (PLAN:754-761) needs Phase 16 V, P5 E16/E17, B11/B16/B17, LE13/LE14a, P10 OP14, P12 BT21, Linux L12.
"Phase 16 V" is FORMAL-ONLY now. The named components are classified below per task.

| Id | Task (plan lines) | Dependencies, classified | Blocked now | Size |
|---|---|---|---|---|
| P17-H1 | Stale history fixture (PR36; tests/unit/ctl/test_stage_a_wiring.py) | none real: tests MERGED Phase 3 code. Collision only (see 6). | NO | S |
| FN0-a | portal_view kernel (PLAN:764-835; PR26 3aa28b5c0) | none real. "after P5 E17" early-slot wording is FORMAL-ONLY for L0 files. | NO | S |
| FN0-b | guard_view.py types only | MERGED src/trader_domain/venues.py InstrumentKey; FN0-a AgeState. Kimi WIP fae1e94ae. | NO | S |
| FN0-c | portal_codes.py CODE_TEXT (ar, en) with set equality to emitters' enums | MERGED RiskCode, NoTradeCode, MissReason (paths in 2). CODE: LEARN.* enum (learning plan; not on main, not in PR28/PR44; owner Claude 85437152 under the 11-19 takeover). Build now; the set-equality test forces LEARN rows when the enum lands. | NO (partial) | S-M |
| FN0-d | notify_model.py types only | none real (FORMAL-ONLY). Must apply P17-01 CONTRADICTED (PLAN:1973-1975): no 90-day key countdown; key-health + inactivity notice instead. | NO | S |
| FN0-e | keys.py / registry.py / deferred.py additions + tests/unit/config/test_p17_keys.py | no CODE dependency. Collisions: keys.py/deferred.py also edited by PR20 and PR41 (P5 keys) and keys.py by PR31 (P9). Decisions: phase.live_requires default (20 in plan vs 19, see 6); ui.locale Literal["en"] (keys.py:512); AMENDMENT 3 moves notify.email.to/from and notify.smtp.* out of core keys (PLAN:1934). | NO by code; sequence by file | S-M |
| FN0-f | admin_wire.py: schemas of every 4.4 verb (PLAN:582-616) + static verb-pin test | CODE: P5 E17 creates src/trader_domain/admin_wire.py and src/trader/admin/api/ (.cache/p5-design/PLAN.md:1682-1713). Not on main, not in PR20/PR41/PR25. Owner: P5 (ROOT Codex 01a18144 per the computed task; Claude 85437152 per main 568a33b1a). Not started. | YES | S-M |
| LX-L12 | Early portal (.cache/linux-design/PLAN.md:586-615; ROADMAP:292) = base of FN2 | MERGED L8 core.sock. CODE: L9 supervisor + TLS certificate and L10 trader_release pair/unpair verbs: deploy/router/supervisor.py, trader_release.py exist only on PR25 codex/p6-supervisor-runtime (not merged). USER-ACT: R5 firewall for real use. L12 itself not started anywhere. | YES | L |
| FN1 | Core read verbs and leases (PLAN:837-855) | CODE: P5 E17 (AdminApi verb routing, peer matrix); P10 OP4 WatchControl (.cache/p10-design/PLAN.md:921; not started); P5 account reads for account.income/equity_series. MERGED: CandleStore, L8. | YES | M |
| FN2 | Portal shell v2 (PLAN:857-919) | CODE: FN1, L12, B11 (brain PLAN:1138; not started). Gate (c) needs the L9 image (PR25). New-file parts (security.py, sse.py, devices.py, static/*, asset tests) can be built now on a fake core but cannot close. | YES | L |
| FN3 | Account pages (PLAN:921-952) | CODE: FN2; P5 HO17-01 account.*, orders.list, fills.list, protection.status (Phase 5; not on main). P17-34 VERIFIED: no liquidation price in ACCOUNT_UPDATE. | YES | L |
| FN4 | GO LIVE, pre-live, stop/emergency, limits, ladder (PLAN:954-991) | CODE: FN3; P5 E16 + AMENDMENT 3 (live.go, golive_package, lva_); P12 BT21 (.cache/p12-design/PLAN.md:1293; itself needs P5 E16/E17); SI8 sbweb (AMENDMENT 3 moves GO LIVE, ceilings Save, resumes and START to the safe-box page, PLAN:1933; ROADMAP:358). P4 AMENDMENT 4 parts: MERGED with Phase 4 (PR9) - exact items UNVERIFIED. | YES | M |
| FN5 | Markets list + Trade read side (PLAN:993-1019) | CODE: P10 OP4 + OP5 streams/polls (p10 PLAN:921, :1020; not started), scan.top (P10). Real need from FN4 is only formal order. MERGED: exchangeInfo/universe and funding T (src/trader_domain/market_models.py). | YES | L |
| FN6 | Manual order path in core (PLAN:1021-1080) | CODE: Phase 5 E10-E19 (order manager); P10 TriggerEngine (plan says OP10; the P10 plan puts TriggerEngine in OP11, p10 PLAN:1562); P4 R14 MERGED with Phase 4 (UNVERIFIED in code). arm64 probe = gate b. | YES | L |
| FN7 | Trade page order side (PLAN:1082-1095) | CODE: FN6. | YES | M |
| FN8 | Brains pages (PLAN:1097-1123) | CODE: B11 (not started), B16 (brain PLAN:1277, needs P4 R14 + core wiring), B17 (brain PLAN:1301, needs Phase 5), P10 OP10-OP11, E17 for fastpath.*. MERGED: brain_identity.py email projection. | YES | M |
| FN9 | Scanner, pump hunter, missed (PLAN:1125-1140) | CODE: P10 OP14 views/verbs (p10 PLAN:1856; not started). MERGED: MissReason enum. | YES | S |
| FN10 | Learning Center = LE14b (PLAN:1142-1145) | CODE: LE13 (learning PLAN:1417; Phase 16; not started). | YES | M |
| FN11 | Lab, Champion/Challenger, Library, Reports (PLAN:1147-1161) | CODE: P12 BT15 (p12 PLAN:1163; needs P5 E17/E18) and BT21; LE12 (learning PLAN:1380), LE13. | YES | M |
| FN12 | E-mail notifier + notification centre (PLAN:1163-1211) | CODE: P5 outbox (src/trader/bus/outbox.py only on PR20/PR41); SI7 mail.send in sbox (AMENDMENT 3, PLAN:1934; ROADMAP:356; not on main); E17 notify.* verbs. Pure parts now: notify_model full, templates_ar.py. USER-ACT only for a real send (sender mailbox, app password at `trader-safebox mail set`). | YES | M |
| FN13 | System pages (PLAN:1213-1241) | CODE: FN12; E17 verbs; L9 status.json and L10 release.status (PR25); audit verbs FN21 (Phase 18); archive/tape status files (LA-1/LA-2 router facts, FN26 Phase 19; legacy read gives UNKNOWN). | YES | M |
| P17-AM | Amendment pages: Exchanges (MV28), "الدساتير والإعدادات" (AMENDMENT 2, PLAN:1930), "التطوير الذاتي" (AMENDMENT 3; SI24 needs SI17, SI7, FN13), FV27 per-product portal (needs MV28, KR23, SI8, FV4) | CODE (all upstream not on main). | YES | L |
| FN14 + V17 | Phone/a11y pass and the Phase 17 exit (PLAN:1243-1256) | CODE: FN0-FN13 and the amendment pages. V17 = gate twice, arm64, container (L9 image), every FN0-FN13 mutation twice, scope scan, Arabic report. USER-ACT: his approval (user_approval row). No CALENDAR soak. | YES | M |
| P17-DEPLOY | Portal running on the router (closure contract: required deployment) | CODE: L9/L10 release path (PR25), L12/FN2 app; deploy only through scripts/sync_state.py deploy from the laptop. USER-ACT: R5 firewall / WireGuard reach to 8443; CA trust on his phone (FN34, Phase 20). Router listened on tcp 22 only at the last read (.cache/continuation-20261024/portal-coordination-20261026/router-portal-listener.json, 2026-10-26). | YES | M |

## 4. Exit criteria

- AR-P-17 (docs/ARCHITECTURE.md:367): components Dash, AdminApi, Notify, M§62 pages, GO LIVE and STOP LIVE UI.
  Tests: VP-10 (defined docs/research/runtime.md:606: Host evil.test -> 400; write without or with foreign Origin -> 403;
  non-JSON -> rejected; cookie HttpOnly + SameSite=Strict; no token in logs/Referer; cross-origin SSE read blocked),
  XSS fixtures, `dash` writes refused. Exit key: `vp10_pass` = true.
  - Outdated text in that row (needs an ARCHITECTURE amendment in the exit-names task): typed "LIVE TRADING CONFIRMATION"
    -> one GO LIVE press (RULES-PRECEDENCE M§77 row, docs/spec/RULES-PRECEDENCE.md:50); English UI, Arabic later ->
    Arabic first (P17 PLAN FN2; ui.locale ar); "no off-PC alert channel" -> e-mail required (keys.py:504 source
    "user20261021: e-mail required"); 127.0.0.1 -> router portal 172.31.0.2:8443 (RULES-PRECEDENCE M§62 row :47).
- AR-P-00 (docs/ARCHITECTURE.md:320): plus regression_green, docs_updated, user_approval; results go to phase_gate.
- Plan acceptance: each FN task's gate legs (a; b where marked; c where marked) and its mutations; FN14 V17 GREEN, then
  his approval closes Phase 17 (PLAN:1251-1256).
- Closure contract (readme-answers 2026-10-29): full scope, authoritative gates, mutations, independent integrated
  review, verified merge, required deployment, current HANDOFF and memory.
- src/trader/config/keys.py:142-147 PHASE_EXIT_NAMES defines only phases 1 and 4 today.
- PROPOSED Phase 17 exit names (PROPOSAL; add with the AR-P-17 amendment in the same commit, AR-P-00 naming rule):
  - required by AR-P-17 as written: `vp10_pass`;
  - proposed additions from the same AR-P-17 test column and V17: `xss_fixtures_pass`, `dash_writes_refused`
    (portal holds no DB/vault handle; every write is a core verb from a paired device), `asset_rules_pass` (FN2 static
    rules), `mutations_killed_twice` (V17), `scope_scan_clean` (V17);
  - `PHASE_17_EXIT_NAMES = ("vp10_pass", "xss_fixtures_pass", "dash_writes_refused", "asset_rules_pass",
    "mutations_killed_twice", "scope_scan_clean")`, then `17: (*PHASE_17_EXIT_NAMES, *COMMON_EXIT_NAMES)`.
  - keys.py is a contested file (PR20, PR41, PR31): add this in a small coordinated change.

## 5. Pull requests in scope

| PR | Branch / head | vs main | Conflicts (git merge-tree with 568a33b1a) | Left to merge | Recommendation |
|---|---|---|---|---|---|
| 36 | kimi/p17-history-boundary / 1ae52788d | 309 behind, 3 ahead | docs/HANDOFF.md only | merge main (ordinary merge), resolve HANDOFF to main + one updated row; fresh authoritative full gate on the merged source (old GREEN is on a 309-commit-old base and its summary head is "unknown"); integrated review; verified merge | MERGE FIRST, alone: it is test-only and fixes a time-dependent B-leg failure that can turn any lane's gate RED. Claude may push (taken over). |
| 26 | kimi/p17-portal-view / 3bea2dcec (contains PR36) | 309 behind, 6 ahead | docs/HANDOFF.md, docs/spec/readme-answers.md (docs only; code files merge clean) | merge main; DROP the 8aef86705 AGENTS.md "Phase 17 exception" bullet (it merges clean but is stale since readme 2026-10-29 / 568a33b1a); keep readme rows that are not already on main (check each); commit Kimi's guard_view WIP from fae1e94ae as is; add portal_codes (no LEARN), notify_model types, dash docstring; gate (a) + arm64 (b) on the exact merged source; integrated review; verified merge | CONTINUE ON THE SAME BRANCH, then merge as "FN0 L0 subset". Not FN0 or Phase 17 acceptance. Keys and admin_wire follow as separate PRs. |

Other open PRs touching Phase 17 inputs (not Phase 17 PRs): PR41 also edits tests/unit/ctl/test_stage_a_wiring.py
(commit dc8d9b00d: GuardFacts import + one assert); merge-tree of PR41 with PR36 auto-merges that file (HANDOFF only
conflicts). PR20/PR41 edit keys.py and deferred.py; PR31 edits keys.py; PR20/PR41/PR42 edit docs/ARCHITECTURE.md.

## 6. Collisions and contradictions

1. Ownership: the computed task says ROOT Codex actively works 5/6 and keeps PR20/PR25/PR41. origin/main 568a33b1a
   (16:56) records "Claude owns phases 5 to 20", Codex handing over. Owner of every P5/P6 dependency below is therefore
   "Claude 85437152 from 568a33b1a; ROOT Codex 01a18144 before; Codex hand-over state UNVERIFIED". This map does not
   touch PR20/PR25/PR41.
2. PR26 8aef86705 AGENTS.md bullet (Kimi resumes P17; ROOT continues 5/6) contradicts 568a33b1a. It would merge silently.
3. phase.live_requires: FN0 sets default 20 (PLAN:822, Q3 PLAN:1768). keys.py:119 LIVE_LOCK_PHASE = 19 (default 19,
   range 19-20); readme 2026-10-29 says "RD-Q-03: phases 1 to 19 passed before GO LIVE"; ROADMAP S13 and "P20 not on
   the GO LIVE path" also say 19. Newest record = 19. Do not change it in FN0 without a recorded decision.
4. ui.locale is Literal["en"] (keys.py:512, RD-Q-40) but the plan is Arabic first (ui.locale ar). FN0 keys must widen it
   with the decision cited.
5. Portal secret entry: P17 law 5 (PLAN:657-660, SMTP/vault/Binance secrets only at /container/shell) and FN2 asset rule
   "no type=password" (PLAN:912) vs the user decision 2026-10-25 (docs/spec/user-decision-2026-10-25-portal-secrets.md;
   RULES-PRECEDENCE:71-77) that allows provider and exchange credentials to be entered in the portal; AMENDMENT 3 puts
   key and mail identity entry on the SAFE BOX page (sbweb). Placement (sbweb vs trader_dash) must be written down before
   FN2 asset tests are pinned.
6. AMENDMENT 3 (PLAN:1934): notify.email.to, notify.email.from, notify.smtp.* leave core keys; FN0's key table (PLAN:813-814)
   still lists them. Follow the amendment.
7. P17-01 CONTRADICTED (PLAN:1973-1975, 2029-2030): no documented 90-day key expiry. notify.key_age.* and FN12
   KEY COUNTDOWN must become key-health notices + an inactivity warning.
8. HANDOFF line "Phase 17 H1 history fixture claim" says PR35; PR35 is the merged SI2 PR (codex/p6-si2-allowlist-recovery).
   The fixture PR is PR36 (Kimi's claim.json already notes this).
9. FN6 plan names "P10 OP10 (the TriggerEngine)"; the P10 plan puts TriggerEngine in OP11 (.cache/p10-design/PLAN.md:1562).
10. AR-P-17 text is outdated (see 4). docs/ARCHITECTURE.md is also edited by PR20, PR41 and PR42: sequence the amendment.
11. Gate window: Kimi's claim says never run two full gates in parallel; Phase 7-10 lanes of this session also gate.
    Plan the PR36 and PR26 full gates in free windows.
12. Map location: the requested base-checkout path was refused by the worktree guard (see the header).

## 7. User acts (his only)

- Approve the Phase 17 exit (user_approval row) when V17 is GREEN.
- RouterOS: R5 firewall / WireGuard reach for the portal port (needed to use the deployed portal, not for the gate).
- Install and fully trust the safe-box root CA on laptop and iPhone (FN34/SI9 step; Phase 20) for real use.
- Sender mailbox with 2-step verification and an app password typed at the `trader-safebox mail set` hidden prompt
  (real e-mail only; FN12 gate uses a loopback SMTP fake).
- Exchange keys entered by him (real account numbers on the pages; the gate uses the pre-key state and fakes).
- Optional: yes/no on downloading the two Arabic fonts (Q6, PLAN:1780). System fonts until then.
- Only if he wants it: a word on phase.live_requires (19 is the newest record).

## 8. Proposed slices (in order)

1. S1 PR36: merge main, fresh full gate, review, verified merge. Independent of every phase. Unblocks clean gates.
2. S2 PR26 FN0 L0 subset: merge main, drop the stale AGENTS bullet, commit guard_view WIP, add portal_codes (no LEARN),
   notify_model types (P17-01 applied), dash docstring; Linux legs A/B focused, then gate (a) + arm64 (b); review; merge.
3. S3 FN0 keys PR (keys.py, registry.py, deferred.py, test_p17_keys.py, PHASE_17 exit names + AR-P-17 amendment):
   after the P5 keys.py edits (PR20/PR41) land or in coordination with them; apply 6.3, 6.4, 6.6, 6.7.
4. S4 FN2 new-file shell on a fake core (security.py, sse.py, devices.py, static assets, asset/i18n tests), parked on a
   branch until L12 exists; FN12 pure parts (notify_model full, templates_ar.py) can ride here.
5. Wait list, each for the exact component only: P5 E17 -> FN0-f, FN1, then FN3; PR25 L9/L10 -> L12 -> FN2;
   P10 OP4/OP5 -> FN5; P5 E10-E19 + P10 OP11 -> FN6/FN7; B11/B16/B17 + OP10/OP11 -> FN8; OP14 -> FN9; LE13 -> FN10;
   BT15/BT21 + LE12/LE13 -> FN11 (and BT21 -> FN4 ladder); P5 outbox + SI7 -> FN12; SI8 -> FN4 GO LIVE page;
   MV28/KR23/SI8/FV4 -> amendment pages; all -> FN14/V17 -> deploy -> his approval.

## 9. UNVERIFIED in this run

- That PR36's recorded full gate GREEN A/B 37886 ran on 57a46738d (summary head "unknown").
- Whether GitHub marks PR36 merged automatically when PR26 (which contains it) is merged with a merge commit.
- Which P4 AMENDMENT 4 / R14 items are in code on main (Phase 4 was accepted via PR9; not re-read here).
- Codex's hand-over state after 568a33b1a (HANDOFF Now lines of Codex not re-read in full).
- That guard_view WIP passes on Linux (host Windows check only).
