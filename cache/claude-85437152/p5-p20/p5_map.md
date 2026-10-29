# Phase 5 map: order management and reconciliation (AR-P-05)

Read-only map for Claude 85437152 (win-naji), written 2026-10-29 about 17:20 +0300.
Nothing was checked out, committed, pushed, run or deployed to make it. Only `git fetch`,
`git show/diff/log/ls-tree/merge-tree`, `git -C <worktree> status --porcelain`, plain file reads
and read-only `gh pr view/list` were used.

## 0. Snapshot this map is bound to

| Thing | Value |
|---|---|
| origin/main | `49bafc04c` "docs: stop ROOT and hand off all unfinished work to Claude" (17:00:00) |
| PR20 `codex/p5-e2-order-state` | head `f3e0b7be3` (15:44), DRAFT, GitHub says CONFLICTING |
| PR41 `codex/p5-e15-paper-venue` | head `28eeee8c7` (17:01, Codex's handover docs commit), DRAFT, CONFLICTING |
| PR41 source (last code commit) | `5d7017f1c` "Correct only synthetic partial-book crossing fixture" (16:32) |
| other P5 branches | `codex/p5-dispatch-runtime 70946cc70`, `codex/p5-e10-venue-core b4190b5d7`, `codex/p5-e2-cold-fixtures 11a37cfdc`, `codex/p5-e0-guardrails 528abcecb` (merged), `codex/p5-e1-vocabulary 8984f8625` (merged) |
| Plan | `.cache/p5-design/PLAN.md` (2436 lines): tasks E0-E19, hardening H1-H5, verifier V |
| Roadmap | `.cache/ROADMAP.md` section S6, rows 67-98 |
| Architecture | `docs/ARCHITECTURE.md` line 355, row AR-P-05 |
| Codex handover | main commit `49bafc04c` (HANDOFF + readme-answers) and PR41 commit `28eeee8c7`; receipt `.cache/continuation-20261024/p5-e15-paper-venue-v1/root-user-directed-claude-handoff-20261029.json` |

Note: the task text says "E0-E15". The plan really has E0-E19 plus H1-H5 and V. The phase exit needs all
of them, so this map covers all of them.

## 1. Bottom line

- Phase 5 is far from its exit. Only E0 and E1 are merged on main (PR14, PR15).
- PR20 and PR41 hold a lot of work that passed bounded checks but is not merged: E2, the pure E3 model,
  E4, E5, E6, the keyless E7 client, most of E8, E10 and about half of E11 (PR20), plus most of E15 (PR41).
- No code exists anywhere (any ref, any worktree) for E9, E12, E13, E14, E16, E17, E18, E19, H1-H5, V.
  The missing files include `src/trader/execution/engine.py` (ExecEngine), `execution/guard.py`,
  `recon/recon.py`, `adapters/binance/user_stream.py`, `adapters/binance/recon_reads.py`,
  `sys/control/live_gate.py`, `admin/api/api.py`.
- No authoritative full gate (`scripts/linux_gate.py gate --label ...`) has run on any PR20 or PR41
  source. Every PR20/PR41 result is a bounded, focused run. The PR20 "foundation" gate is recorded as
  NOT_RUN in `.cache/continuation-20261024/p5-e11-execution-store-runtime/foundation-acceptance-v1/acceptance-preflight.json`.
- The arm64 leg is a real blocker: the heavy risk-math tests time out on the arm64 image, which very
  likely runs under emulation. See section 6.
- Nothing is lost. All P5 worktrees are clean and every P5 branch is pushed. The sync-wip snapshots are
  older than the branch heads. Only a few `.cache` evidence files written after 16:12 are not yet in
  `sync-state` (section 3.4).

## 2. What Codex handed over (decoded)

Codex HANDOFF rows are very dense. Here is what the handover really says, in plain words.

- ROOT Codex (session 01a18144) and its three helper agents are STOPPED by the user. Zero checks are
  running. Every unfinished ROOT claim on phases 5 and 6 is released to Claude 85437152.
- Both phases 5 and 6 are fully OPEN. No phase is claimed closed.
- PR41 code is at `5d7017f1c`; its docs at `92b5628c5` and now `28eeee8c7`. PR20's head `f3e0b7be3`
  was merged into PR41 by an ordinary merge (`e92e715ef`). Neither is on main.
- "22 qualified HOST controls retained": 22 PAPER-bridge test cases passed in a Windows-host preflight
  (not the Linux gate). They are listed in the receipt JSON. They count as authoring evidence only.
- "CID A44/B44 accepted dcd8a3aa": the E1 client-id fix (`a7e1b8f5b` "accept original native client
  IDs in intent targets") passed 44 cases in each Linux leg; ROOT accepted it.
- "architecture ONLY A16 accepted 638a47a7": 16 architecture tests passed on the combined PR20+PR41
  source `e92`; the 530 files those tests scan still match the current source.
- "last v9 failed": the 9th Windows-host preflight of the PAPER bridge stopped at its first failing
  case `test_paper_native_boundaries::test_priced_inverse_pending_preserves_exact403_available_cash_and_working_identity`.
  Cause: the test fixture builds the order with the `sim.order` helper, which hard-codes the SIMULATION
  book, while the profile is PAPER. `OrderRequest` correctly refuses a client id whose book differs
  from the request's book. This is a test-fixture bug, not a product bug. Codex says: do not fake ids;
  fix the PAPER fixture's client id/book alignment after checking the original producer and every PAPER
  fixture caller.
- "cached canonical clone fix UNAPPLIED": a ready patch for the v8 failure exists only in `.cache`:
  `.cache/continuation-20261024/p5-e15-paper-venue-v1/native-paper-context-h1-v1/two-instrument-canonical-financial-clone-repair-v1/candidate.patch`
  (sha256 `7d5ccf3e...`, 64 lines, touches only `tests/unit/risk/test_paper_native_context.py`). It
  clones the PAPER financial Policy/Inputs through the original canonical JSON validators instead of
  passing a read-only mappingproxy, which pydantic refuses. It was never applied.
- "Remaining 14 host cases": the failed boundary case, 6 other boundary cases, 3 Root engine cases,
  2 legacy cases, 2 epoch/actual-owner cases.
- "Linux functional 37 NOTRUN": the first governed Linux A/B run of the 37-case PAPER bridge bundle
  (with the real StoreReader/RootStore fixture) has never run.
- Exact next step written by Codex: read the v9 result and the candidate evidence; update the claim;
  fix the PAPER fixture CID/book alignment; apply and review the bounded canonical-clone patch; run
  ONLY the 14 failed/unrun host cases; keep the 22 and the A16 evidence; then freeze and run ONE first
  Linux 37-case A/B.
- Codex warnings worth keeping: do not widen the LIVE-only `DurableRiskRepository` / core.db /
  `0003` SQL CHECK (book LIVE) for PAPER; do not treat hash-only data as owner authority; the canonical
  docs changed after the frozen archives (user amendments in `f87b6e9ce`), so the current effective
  inputs must be re-qualified before the next gate; no LIVE, paid, router deploy, or Kimi/ROOT monitoring.

Decoding key for Codex shorthand used below:
"A/B" = the two pytest legs of the Linux gate. "FIRST" = first run on that frozen source. "fresh" =
newly run cases; "retained" = earlier passes carried forward by an input-hash proof (not re-run).
"distinct A61 = R5A59+R6A1+R7A1" = a union of passes over three source revisions, not one run.
"native" = run inside the Linux Docker gate image. "HOST" = Windows-host authoring preflight (not
acceptance). "ARM" = the aarch64 image leg (the router's CPU). "CLOSED0" = review with zero open
findings. "bounded" = component scope only. "ordinary union/integration" = a plain git merge of a
dependency branch. "FROZEN" = no new commits allowed. "no replay" = do not re-run unchanged GREEN tests
(user rule 2026-10-28). "S9" = step S9 of the start sequence (RiskState restore). "H1" inside the PAPER
risk rows = the Phase 4 working-order ledger "H1" in `src/trader/risk/memory_store.py`, NOT hardening
task H1. "GR1" = the SafeBox ceiling-guard rule GR-1 (`.cache/si-design/PLAN.md` 4.5).

## 3. Branches, PRs, worktrees and snapshots

### 3.1 Topology (verified with `git merge-base --is-ancestor`)

```
main -- 8cdd9236c (merge-base of PR20 and PR41 with main; 2026-10-29 07:46)
  cold-fixtures 11a37cfdc  is inside  dispatch-runtime 70946cc70  is inside  PR20 f3e0b7be3  is inside  PR41 28eeee8c7
  cold-fixtures 11a37cfdc  is inside  e10-venue-core b4190b5d7    is inside  PR20 f3e0b7be3
```

- PR20 head is an ancestor of PR41. PR41 = PR20 + 81 more commits (95 files, +16,845/-413).
- PR20 vs main: 345 commits ahead, 181 files, +55,538/-273. PR41 vs main: 426 ahead, 263 files,
  +72,239/-542.
- The three helper branches (cold-fixtures, dispatch-runtime, e10-venue-core) are fully inside PR20.
  They need no separate merge. Their own merge-base with main is the older `618087811` (10-27).
- Since `8cdd9236c`, main changed ONLY `docs/HANDOFF.md` and `docs/spec/readme-answers.md`.
- `git merge-tree --write-tree origin/main <branch>`: PR20 conflicts only in `docs/HANDOFF.md`;
  PR41 conflicts only in `docs/HANDOFF.md` and `docs/spec/readme-answers.md`. All code merges cleanly.

### 3.2 PR20 then PR41 is the right merge path

Yes. Merge PR20 into main first (after its gates and review), then PR41. After PR20 lands, PR41's diff
against main shrinks to its own 81 commits: the E15 PaperVenue, the PAPER money codec, the mark-price
and gap suppliers, the PAPER financial root and the risk-bridge work. Merging PR41 alone would bring all
of PR20 in one unreviewable step (+72k lines). That goes against the user's "one goal per PR, smaller
reviewable scope" rule (readme-answers 2026-10-27). For review, PR41 can be retargeted to the PR20
branch so its page shows only the E15 delta. The two doc conflicts must be resolved by hand, keeping
both sides' current lines.

### 3.3 Worktrees (all clean; `status --porcelain` = 0 lines, untracked included)

| Worktree | Checked-out branch | Head |
|---|---|---|
| `C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO` | `codex/p5-e15-paper-venue` (PR41; the folder name is misleading) | `28eeee8c7` |
| `C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO` | `codex/p5-e10-venue-core` (folder name misleading) | `b4190b5d7` |
| `C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state` | `codex/p5-e2-order-state` (PR20) | `f3e0b7be3` |
| `C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e0-guardrails` | `codex/p5-e0-guardrails` (merged) | `528abcecb` |
| `C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e1-vocabulary` | `codex/p5-e1-vocabulary` (merged) | `8984f8625` |

All local `codex/p5-*` branches equal their `origin/` refs. No kimi or claude P5 branch exists.

### 3.4 sync-wip snapshots and unpublished bits

`origin/sync-wip/win-naji/codex/p5-*` (7 refs). For each, the snapshot's base commit is an ancestor of
the branch head. The files it changed are either identical on the head or newer on the head:
- `p5-e15-paper-venue` snapshot `29016d393` (16:19): only an OLDER copy of the partial-book fixture
  (bid 99 / ask 100, the v7 "touch-not-cross" bug), which `5d7017f1c` corrected to 98 / 99. Stale; do
  not restore.
- `p5-e2-cold-fixtures` snapshot `dcc805570`: an older `bus/outbox.py` and its test; the branch head is
  newer (`4cfc4da77`). Stale.
- `p5-dispatch-runtime`, `p5-e1-vocabulary`: only HANDOFF/readme-answers text differs (older docs).
- `p5-e0-guardrails`, `p5-e10-venue-core`, `p5-e2-order-state`: fully contained in the branch heads.

Not yet in `origin/sync-state` (its last commit `ef46f5116` is from 16:12): the handover receipt
(16:59), the v8 result (16:40), the v9 result (16:51) and the unapplied `candidate.patch`. Until the
next sync they exist only in the laptop's `.cache`. Why sync-state has not moved since 16:12 is
UNVERIFIED (Codex mentioned an earlier `LOCK_BUSY`).

## 4. Task-by-task status

Legend. Status: DONE (merged on main), QUALIFIED-NOT-MERGED (bounded proofs exist on a branch),
IN-PROGRESS (some code, real scope missing), NOT STARTED (no code in any ref). Dependency classes:
CODE (needs a component not on main), MERGED (already on main), FORMAL-ONLY (only an earlier phase's
formal exit), CALENDAR, USER-ACT.

| Task | Status | Where / evidence | What is left | Dependencies |
|---|---|---|---|---|
| **E0** guardrails | DONE | PR14 merged `32df6e5ed` (head `528abcecb`); strict A/B 35,397 each GREEN; 5 mutation obligations closed (`56f6bb2d`) | Nothing for E0 itself. Its scanners must keep passing as later code lands. | MERGED |
| **E1** L0 vocabulary | DONE (+1 follow-up fix not merged) | PR15 merged `2ece3f739`; strict A/B 36,115 each; 8 causal faults (4 original + 4 NEW adopted by erratum, PLAN 1079-1131) | (a) The client-id consumer fix `a7e1b8f5b` (A44/B44 accepted `dcd8a3aa`) is in PR20/PR41, not main. (b) Original mutation IDs M5-14, M5-15, M5-21, M5-87 are UNKNOWN for good; H5 must cite the NEW IDs. | MERGED; the fix rides with PR20 |
| **E2** L0 machines, plan, journal | QUALIFIED-NOT-MERGED | PR20: `src/trader_domain/exec_machine.py`, `exec_plan.py`, `exec_journal.py`; tables O1-O19, A1-A13, intent/trade/plan, entry config keys (43 PASS), journal sink, RiskVerdict boundary (59 PASS). P-file 1: 8 PASS in 1.95 s on `54f4fa35d` (user limit <3 s, 2026-10-28). 8-fault campaign closed on the OLD source `269904` | Re-qualify the 8 E2 faults on the current source (CF06/CF07 targets changed; a retarget is prepared, native 0). OP1/OP2 were not re-run on the final source. 7 original M5 IDs (M5-10, 18, 22, 23, 24, 25, 34) stay UNKNOWN. Authoritative P5-E2 gate never run. | MERGED (E1) |
| **E3** L0 recon model, user events | IN-PROGRESS (pure model largely written) | PR20: `src/trader_domain/recon_model.py` (4,369 lines), `venue_protection.py`; `tests/unit/recon/*` incl. RP-2..RP-5 properties; native protection evidence 150 PASS; UserEvent normalisation already on main via E1 | Private history, exchange cut, OMS ABSENT policy and the VALID_STOP consumer are still open (HANDOFF line 112). Mutations M5-31, 45, 46, 47, 55 have no defined payload (listed as debt in acceptance-preflight). No E3 gate. | MERGED (E1); real consumers need E11/E13 (CODE) |
| **E4** Store, migrations, audit, DbJournal, RiskStore | QUALIFIED-NOT-MERGED | PR20: `store/migrations/0001_core.sql` (33 STRICT tables), `0002_paper.sql` (8), `0003_risk_publication.sql`, `writer_thread.py`, `journal_db.py`, `repos/*`, `admin/audit/*`; 15 PASS after the original 59 PASS + 6 FAIL | arm64 GREEN (the plan requires it). Mutations: the new M5-07 witness is written but has not run natively; M5-08, M5-85, audit-trigger-removed and core-NORMAL witnesses exist but have no current trial credit. | MERGED; ARM blocker (section 6) |
| **E5** EmergencyJournal, VolatileJournal, replay | QUALIFIED-NOT-MERGED | PR20: `execution/ejournal.py`, `volatile.py`, `emergency_config.py`, `admin/audit/replay.py`; latest 10 PASS (identity fix); earlier 21 PASS + 7 FAIL preserved | arm64 GREEN; mutations (fsync skipped, replay twice, entry fallback); the full RC-C01 path needs E7/E13/service | CODE (E13, service) for full scope; ARM blocker |
| **E6** FakeBinance wire truth (tests only) | QUALIFIED-NOT-MERGED | PR20: `tests/contract/venue/*` (binance_venue, server, stream, faults, wire_facts, fidelity, determinism); 155 distinct bounded cases (132 retained + 23 fresh); F-01..F-07 meta-mutants passed originally | E6 gate; F-01..07 re-credited in H5 | MERGED |
| **E7** write path (now a keyless SafeBox client) | QUALIFIED-NOT-MERGED (client only) | PR20: `src/trader/adapters/base/sbox_client.py`, `tests/unit/transport/test_sbox_client.py`, `test_software_live_lock.py`; 26 PASS. The original direct-Core write path (incl. `tests/contract/transport/test_write_contract.py`) was reverted by `cfef307ea`, per P5 AMENDMENT 5 and the E7/SI5 ABI v1 (PLAN 2376-2422) | The real SafeBox `gate.write` server (SI5 producer), PA1 peer pin, trusted profile, response-cap interop, phase-lock producer wiring, arm64 Ed25519 test | CODE: SI5 sbox producer/listener (HANDOFF "whole SI5/P6 OPEN"; only the peer/frame prerequisite PR38 is merged) |
| **E8** Binance trade face, endpoints, licence | IN-PROGRESS | PR20: `adapters/binance/trade_endpoints.py`, `trade_face.py`, `parse_trade.py`, `license.py` (`LiveLockOpen`), amend counter; 36 PASS | `recon_reads.py` (BinanceReconReads, all signed reads of PLAN 4.5) does not exist anywhere; LG-6; arm64; mutations M5-83, M5-27, licence-without-phase_gate, COIN-M algo verified | CODE: SI6 (guard view/permissions; the plan orders SI6 before E8), SI5 |
| **E9** private user-data streams | NOT STARTED | no `adapters/binance/user_stream.py` in any ref | everything | CODE: E8; possibly SI5 for the listenKey call (UNVERIFIED where the API-key header lives in the SafeBox design). U1 yes is taken (MERGED decision) |
| **E10** VenueCore + SimExchange | QUALIFIED-NOT-MERGED (closest to done) | in PR20 via `codex/p5-e10-venue-core`: `trader_domain/venue_core.py`, `venue_profile.py`, `adapters/sim/*`; final `54f4fa35d`: A4+B4 GREEN; finite v3 campaign killed M5-70, M5-74, M5-75, M5-78 (4 mutants, 5 named AssertionErrors), ROOT acceptance `ddbc9257`; OP3 thorough 1440/1440 examples, 0 fail; funding-bankruptcy expansion (user 2026-10-28) done | Current full gate + ARM + verified merge (through PR20). Codex also proposed an "own E10 PR"; not needed, because E10 is already inside PR20. | MERGED |
| **E11** ExecEngine, dispatch, OMS, rate, intake | IN-PROGRESS (about half) | PR20: `execution/dispatch.py` (Domain-only dispatch, A32/B32), `oms.py`, `rate.py`, `intake.py`, `bus/outbox.py` (A227/B5), `store/runtime.py`, ownership supplier (R7 A61/B61), `sys/service/trade_wiring.py`, `production_ports.py` | `execution/engine.py` (ExecEngine) and `bus/timers.py` do not exist (they are only pinned as names in `tests/architecture/test_tripwires.py`); no P-file 2 (`test_dispatch_properties.py`, stateful DP-1..9); no `test_crash_points.py` (CP-1..CP-C); no RC-FT01..05/17/20 tests; no "20 identical intents give 1 dispatch" test; manual symbol lock; RiskGate recheck wiring; mutations M5-01..12, 16, 17, 19, 20, 68, 69, 79, 80, 90 | CODE: E8 face (in PR20), E13 Recon for P-file 2 (not started); ARM blocker |
| **E12** protection, Guard jobs, settings writes | NOT STARTED | no `execution/guard.py`, `protection.py`, `settings_writes.py` | everything (stop after first fill, three-way verify, backstop, TP, trailing, Guard jobs, settings read-back) | CODE: E11 ExecEngine; SI6 guard view |
| **E13** Recon, start sequence S0-S11, AccountReader, RiskState restore | NOT STARTED (PAPER bridge pieces in PR41 feed it) | no `recon/recon.py`, `recovery.py`, `account.py`. PR41's PAPER bridge (AccountReader/Engine derived inputs, S9-like restore for PAPER) is partial preparation | everything, incl. the RC-FT11..31 set, midnight rebuild, clock-jump test | CODE: E12, E9, E8 recon reads |
| **E14** execution tools (GTX, IOC/FOK, slippage cap, TWAP, failover) | NOT STARTED (plan-level rules exist in E2) | `exec_plan.py` already maps GTX/IOC/capped IOC and the GTX TTL key; no `execution/tools.py`, no `test_execution_tools.py` | tools, TWAP, failover, M5-91..94 | CODE: E13 (sequential), E11 |
| **E15** PaperVenue v1 | IN-PROGRESS (much code, not accepted) | PR41: `adapters/paper/venue.py` (1,283 lines), `gap_replay.py`, `market.py`, `state.py`, `wire.py`; `binance/market_client.py` + `parse_mark_price_klines.py` (mark-price supplier A142); `trader_domain/paper_financial.py`, `paper_cash.py`, `paper_gap.py`, `venue_gap.py`; PAPER-only 400-digit codec (user 2026-10-29); PaperVenue A31/B53; PAPER financial root A151/B114; outage replay B114 incl. gap56; gap-history supplier A12/B12 | (1) the PAPER native bridge (Codex's exact next step, section 2); (2) complete adverse gap matching, partial-minute/midnight boundaries, funding/FX, contract-print supplier composition, trade lifecycle; (3) FM-01..FM-16 and the D-37 parity test against FakeBinance (no tests named FM-xx or D-37 exist); (4) mutations M5-71, 72, 73, 76, 77 (E10 covered 70/74/75/78; the original definitions were not found in `.cache` markdown); (5) E15 gate | MERGED (PR20 is inside PR41); CODE for the lifecycle: E11 ExecEngine, E13 |
| **E16** sys control, LiveGate, GO LIVE package, STOP LIVE, emergency mode | NOT STARTED | no `sys/control/*`, no `execution/emergency.py` | everything; arm64 + container | CODE: E15; SI7 (ceilings/consent/notary); container image/supervisor (P6 L9, PR25 open) |
| **E17** AdminApi on core.sock, service composition, portal wiring, ctl | NOT STARTED | no `admin/api/*`, no `trader_domain/admin_wire.py` | everything; arm64 + container | CODE: E16; SI8 (after E16); MV21/MV22 follow it; Phase 17 portal pieces for the dash buttons (PR26 open) |
| **E18** early-brain PAPER intake on tool.sock | NOT STARTED | no `trader_domain/tool_wire.py` | everything | CODE: E17. U3 yes is taken (MERGED decision) |
| **E19** campaigns, real SIGKILL tests, exit keys | NOT STARTED | no `tests/sim/*`, no `tests/integration/execution/test_crash_kill.py` | everything, incl. the four AR-P-05 exit keys | CODE: E18; SI9 (trader-sbox container switch-over, after E17 and before E19) |
| **H1-H4** adversaries | NOT STARTED | none | at least 8, 8, 8 and 6 new mutations | CODE: E19 (+ MV24 feeds H1-H5) |
| **H5** mutation round | NOT STARTED | none | every M5-01..M5-94 + F-01..F-07 + at least 25 new, each with its killing test. Many original M5 definitions are lost (E1/E2 errata), so each task needs an adopted replacement catalogue, as E1 and E2 got. | CODE: H1-H4 |
| **V** final verifier | NOT STARTED | none | strict gate x86 twice, arm64, container, thorough property exit (about 9-15 min), scope scan, clean tree; then the user's acceptance checks | CODE: H5; USER-ACT at the end |

Multi-venue scope inside Phase 5 (P5 AMENDMENT 4 and FV, PLAN 2097-2118 and 2328-2348): per-venue
WRITE_TABLE, user stream, recon, settings and a PaperVenue per VenueId. The MV plan slots MV16 (after
E6), MV17/MV18 (after E8), MV19 (after E9), MV20 (after E10), MV21-MV23 (after E17; MV21/MV22 are on the
Binance critical path) and MV24 (after E19, feeding H1-H5) into Phase 5 (`.cache/mv-design/PLAN.md`
4.12). ROOT's last rows also list "all required venues incl. Kraken" as open. The plans do not settle
whether the Phase 5 exit needs Bybit/OKX/Kraken trade faces, or only Binance plus the per-venue seams
(UNVERIFIED). Settle that scope before planning E8-E19 work.

## 5. What the Phase 5 formal exit needs

From `docs/ARCHITECTURE.md` AR-P-05, PLAN section 9 (each task's "Acceptance"), section 10 (H1-H5, V)
and section 15, and the user's closure contract (readme-answers 2026-10-25, 10-27 and 10-29):

1. Exit keys (AR-P-05): `duplicate_orders = 0`; `unprotected_after_recovery = 0`;
   `live_writes_enabled = false` (transport spy on the production wiring: zero non-GET to any
   non-loopback origin); `required_sim_contracts` = all AR-DEMO-02 SIM cases for Phase 5.
   Also the M§78 crash test in both forms (in-process from E11, real SIGKILL from E19), a crash at
   every journal state, and the emergency close with core.db full (RC-FT23).
2. Every task's acceptance GREEN: P5-E0..E19 gates; arm64 GREEN for E4, E5, E7, E8, E9, E16, E17 and
   E19; container GREEN for E16-E19; P-file 1 < 3 s at dev (user decision); P-file 2 at or under 3 s
   at dev.
3. Hardening H1-H5 by adversaries who did not write the code, and the H5 mapping of every mutation row.
4. V: strict gate on x86_64 twice, arm64, container, thorough property exit, scope scan, clean
   `git status`, report matches the code.
5. Independent integrated review; verified merges of PR20, PR41 and every later P5 PR into main;
   current HANDOFF and shared memory.
6. Required deployment to the router through `python -I scripts/sync_state.py deploy` (only from the
   laptop on his home network).
7. User acceptance checks (PLAN section 15): `ssh deploy@172.31.0.2 status` shows core RUNNING with the
   recon state; the portal shows his real account from the user-data stream (needs U1 and the
   container key); `trader-ctl core recon` shows MATCH on his real account; STOP LIVE and Emergency
   Stop answer and write audit rows; GO LIVE shows the 8 items and answers "locked until all phases
   pass"; PAPER orders from the early brain appear in `trader-ctl core orders`. Plus the U13 router
   measurements and his `user_approval` phase-gate row.

Calendar: AR-P-05 sets no soak days for Phase 5 (Phase 6 has `auth_soak_days = 10`, Phase 7 has 14),
so Phase 5 has no soak of its own. UNVERIFIED that no other document adds one.

FORMAL-ONLY dependencies that no longer block (user 2026-10-29, "phases close as soon as they do not
depend on an open phase"): Phase 4 is closed and merged (PR9). The "after P4-V, LX-V, B12" start
conditions of E0 are met or only formal. Nothing in Phase 5 waits on the formal exit of a later phase.

## 6. Known failures Codex hit, with recorded causes

Codex preserved all original failures as historical evidence; none were relabelled GREEN.

**ARM (arm64) timeouts, the main open blocker.**
- ARM56 run on source `e5890fde2`: stock 5,400 s limit, exit 137, timed out, no pytest summary
  (`.../foundation-acceptance-v1/arm-registration-v1/original-arm56-v1/terminal-timeout-observation.json`).
  Last test: `tests/unit/execution/test_native_oms_outcome.py::test_native_fill_commits_original_effects_and_complete_financial_successors`.
  The writer thread was busy inside exact Fraction risk math: `risk_evaluate.search` tries every
  allowed leverage level, each with a liquidation binary search. A read-only cost map found no safe
  optimisation and did not prove a deadlock.
- User 2026-10-29: he rejected a leverage-1 fixture change, then approved 1x only for the two shared
  OMS fixtures (31 cases) and ONE focused ARM attempt with a 180 s outer limit. That attempt (source
  `c5f0d8505`, 2 cases) ended with exit 124, an external timeout. On x86_64 the same 31 cases took
  496 s (about 16 s per case).
- The arm64 image ran as "Linux/WSL2/glibc2.41 aarch64" on this AMD64 laptop, so it very likely runs
  under emulation. That would explain the large slowdown. UNVERIFIED (the emulation mode is not recorded).
- Codex's current rule is "no further profiler/performance hunt". Under the user's 2026-10-28 rule, the
  next step is to report this blocker with options BEFORE any more ARM cycles.

**E2 P-file 1 timing.** The original limit was 1.5 s. Runs of 2.06 s, 2.07 s, 2.03 s and 2.53 s were RED.
The user changed the limit to 3 s (2026-10-28). The final source `54f4fa35d` passed 8 tests in 1.95 s.

**Bounded component REDs.** Each was fixed later by a fixture fix or a narrow source fix, and the
originals were kept:
- E4: first 59 PASS + 6 FAIL. E5: 21 PASS + 7 FAIL. E6: 134 PASS + 16 FAIL. E7: E0 and import-graph FAIL.
- Dispatch: 370 A31 PASS + 1 hygiene FAIL.
- E11 ownership: R5 RED 59/2 and R6 RED 1/1 (configured clock fixture), then R7 A61/B61 GREEN.
- PAPER financial root: D3 39 fail, D4 30-9, D5 48-2, then D6 A151/B114 GREEN (expected count 22 vs 24
  and the GENESIS fixture identity).
- Mark-price supplier: A140 PASS + 2 FAIL (fixtures assumed bars closed inside the 147 ms clock
  uncertainty).
- Outage replay: original A30/34 RED.
- E2 normal-order: 3 FAIL and 2 CALL FAIL reports. E1: cff8 RED and 5420 INFRA.

**PAPER bridge Windows-host preflights v1-v9.** The results are in
`.cache/continuation-20261024/p5-e15-paper-venue-v1/native-paper-joint-host-preflight-v*/result.json`.
They ran on Python 3.14.6 on Windows, and each is labelled
"HOST_AUTHORING_PREFLIGHT_ONLY_NOT_ORIGINAL_LINUX_PYTEST_OR_PHASE_ACCEPTANCE". Each stopped at its first
failure, and the source identity held every time. Every cause was in test fixtures, not product code:
- v1: the RiskInputs bracket cap `'1E+12'` was not canonical, and a tier tuple was empty.
- v2: the reservation needs the original fixed reservation id.
- v3: the expected-error regex did not match (account validation fired first).
- v4: invalid identity or evidence text.
- v5: `registered_authorities` got a mappingproxy; pydantic wants a dict.
- v6: "book updates must advance; one update cannot refill its budget" (fixture book timing).
- v7: IndexError, no fill. The partial-book fixture only touched the price (bid 99 / ask 100 against
  LIMIT 100) and did not cross. Fixed in `5d7017f1c` (98 / 99). Not a latency problem (profile latency 0).
- v8 ("the v8 host result", recorded in `92b5628c5`): `PaperFinancialPolicy.steps.venues` got a
  mappingproxy. The fix is the unapplied canonical-clone `candidate.patch`.
- v9 (Root51492 EXIT1, recorded in `28eeee8c7`): `OrderRequest` "client id and request must name the
  same book". The `sim.order` helper hard-codes SIMULATION while the profile is PAPER.

## 7. Dependency summary

- CODE (not on main): PR20 foundation (E2-E8, E10, E11 parts) and PR41 (E15) themselves. The SafeBox
  runtime pieces: SI5 producer/listener (for E7/E8), SI6 (before E8, for E12), SI7 and SI8 (around
  E16/E17), and the SI9 container switch-over (before E19). The Linux container/supervisor runtime
  (P6 L9/L10; PR25 `codex/p6-supervisor-runtime`, open draft). Multi-venue MV16-MV24 and the Kraken
  equivalents (scope UNVERIFIED). Phase 17 portal pieces for E17's dash buttons (PR26 open).
- MERGED (not blockers): E0 (PR14), E1 (PR15), Phase 4 (PR9), SafeBox components PR32/35/37/38/39/40,
  Core service PR23, the L8 service, and the user's U1/U3/U4/U5 decisions.
- FORMAL-ONLY: the P4-V / LX-V / B12 start conditions; no later phase gates Phase 5.
- CALENDAR: none for Phase 5 in AR-P-05 (UNVERIFIED elsewhere).
- USER-ACT: the router deploy needs the laptop on his home network; his exchange key entered through
  the sealed vault intake for the real-account checks; RouterOS acts for SI9 (trader-sbox container);
  the U13 measurements; the phase-5 `user_approval` row; a decision on the ARM approach (section 6);
  a decision on the multi-venue scope of the exit.

## 8. Proposed order of work

1. PR41 PAPER bridge: fix the PAPER fixture CID/book (v9), apply and review `candidate.patch` (v8),
   run only the 14 failed/unrun host cases, then ONE first Linux A/B of the 37-case bundle.
2. Report the ARM blocker to the user with options before any new ARM cycle: a native arm64 run in the
   router container; a separate long-timeout ARM job for the heavy risk-math files; or a reviewed
   performance change in the risk math.
3. PR20 foundation acceptance: commit and freeze the M5-07 witness, A3/B3 registration, ARM10 (per
   step 2), the first `linux_gate.py gate --label PR20-foundation`, mutation trials with the adopted
   catalogues, an independent integrated review, the two doc conflicts resolved, a verified merge.
4. PR41 E15 acceptance and verified merge on top of PR20.
5. E11 remainder: ExecEngine, Timers, crash points, P-file 2, RC-FTs, manual lock, mutations.
6. The SafeBox runtime lane (SI5 producer, SI6) in parallel; then E8 recon reads + LG-6; then E9.
7. E12 Guard/protection; E13 Recon/start sequence/AccountReader/RiskState restore (absorbs the PAPER
   bridge S9 work); E14 tools.
8. E16 (+SI7, SI8), E17 (+MV21/MV22), E18; SI9 with his RouterOS act; E19 (+MV24).
9. H1-H5 with replacement mutation catalogues for the lost M5 IDs; then V.
10. `sync_state.py deploy`, his acceptance checks, his `user_approval` row.

## 9. UNVERIFIED items

- Whether the arm64 image runs under emulation (very likely; not recorded).
- Whether Phase 5's exit requires Bybit/OKX/Kraken trade faces or only Binance plus the per-venue seams.
- Where the listenKey call lives in the SafeBox design (the E9 dependency on SI5).
- The definitions of M5-71, 72, 73, 76, 77 and most other M5 rows (not found in `.cache` markdown).
- Why `sync-state` has not advanced since 16:12.
- That no soak/calendar requirement for Phase 5 exists outside AR-P-05.
