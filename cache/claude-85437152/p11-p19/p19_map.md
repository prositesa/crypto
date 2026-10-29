# Phase 19 (crash recovery): read-only closure map

Author: Claude 85437152 subagent, machine win-naji, 2026-10-29 (~17:10 local).
Method: read-only. `git fetch origin`, `git show/diff/log/ls-tree/merge-tree`, `gh pr view/list`, plain
file reads. Nothing was checked out, committed, pushed or run (no gate, no test suite, no router).

Location note: the assigned path `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19/p19_map.md` was refused
by the session's write guard (this session runs in the linked worktree
`C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f`). This file is the same map, written
in that worktree's git-ignored `.cache/`. Copy it to the canonical CRYPTO `.cache/` path when the parent
session can (AGENTS.md: cache paths resolve to the original checkout).

Refs read:
- origin/main = `49bafc04c` ("docs: stop ROOT and hand off all unfinished work to Claude", 17:00).
  The run started at `f87b6e9ce`; main moved twice during the read (`568a33b1a`, `49bafc04c`). Both are
  docs-only commits (HANDOFF and readme-answers).
- Plan: `.cache/p17-design/PLAN.md` (2050 lines), Phase 19 is :1377-1502 (FN23-FN29, V19).
- PR29 `kimi/p19-outage-model` head `1780e1987`; PR33 `kimi/p19-resume-model` head `88f60dc83`.
- Branch `kimi/p19-power-primitives` (local branch and `origin/sync-backup/win-naji/kimi/p19-power-primitives`).
- P5 plan `.cache/p5-design/PLAN.md`; P10 plan `.cache/p10-design/PLAN.md`.

## 0. Ownership correction (important)

The task text says ROOT Codex is actively working phases 5 and 6 (PR20, PR25, PR41). That is out of date.
- main `568a33b1a` (16:56) and readme-answers :1394-1420 ("Claude takes every phase from 5 to 20"): Claude
  85437152 owns phases 5 to 20.
- main `49bafc04c` (17:00) and PR41 head `28eeee8c7` (17:01, "docs: release ROOT claims and retain exact
  Claude handoff"): ROOT 01a18144 and its three agents STOPPED; zero running checks; Claude 85437152 is the
  designated successor of every unfinished P5/P6 claim (PR20, PR25, PR41).
- So every "P5 component" dependency below is owned by Claude 85437152 now, and nobody is actively
  building it at this moment. This map does not act on that; it only records it.

## 1. What exists today

### 1.1 On origin/main (MERGED; usable now)
| Component | Path | Use in Phase 19 |
|---|---|---|
| Volume check: ext4/xfs/btrfs only, USB refused, mount table parser | `src/trader/store/volume.py` (MountEntry :107-115 has NO mount options field) | FN23 extends it with ro / nobarrier / barrier=0 / data=writeback |
| Store writer open with `create=True`, reader with `create=False` | `src/trader/store/store.py:176`, `:212` | FN23 "create=False outside init" |
| Checkpoint by the writer only | `src/trader/store/connection.py:62-71, :408-411` | FN27 checkpoint(TRUNCATE) |
| Authorizer: `quick_check`/`integrity_check` allowed; `VACUUM INTO` refused until a Store method owns it | `src/trader/store/authorizer.py:22-26, :80, :113-115` | FN27 snapshots need a new Store method |
| Writer lock with dead-holder wait for `core --emergency` paths | `src/trader/store/writer_lock.py:4, :53` | FN25/FN26 restart paths |
| Core heartbeat file `run_dir/core.alive`, atomic + fsync, every `runtime.heartbeat.interval_s` | `src/trader/sys/service/app.py:44, :179-266, :308-316` | FN24 base. It lives in `run_dir` = `/run/trader-core` (PR25 `deploy/router/bootstrap.toml:7`), so it likely does NOT survive a host reboot. FN24's alive.json must be on /data. CoreHealth has no boot_id / non_flat / last_protect_verified_ns (`src/trader_domain/health_wire.py:62-70`). |
| `runtime.heartbeat.interval_s` = 5 s | `src/trader/config/keys.py:614-621` | Plan FN24 says 10 s (PLAN :1399). keys.py says L8's 5 s supersedes the old 10 s. Main wins; FN24 text must follow 5 s (or register a separate key). |
| Clock NO_TRADE state, `NTC.CLOCK_SKEW` code | `src/trader_domain/clock.py:177, :221-225`; `src/trader_domain/risk_codes.py:90`; note `src/trader/marketdata/clock_sync.py:28` ("belongs to Power, Phase 19") | FN24 owns the wiring |
| Vault HKDF (sole AEAD/HKDF importer) and core vault key on fd 3 | `src/trader/admin/vault/fileformat.py:7, :180-206`; `src/trader/sys/service/app.py:406` (`--vault-key-fd`) | FN23 install_id = HKDF(vault key, "trader-install-id-v1") |
| Phase 4 resume and HUMAN-only trips | `src/trader/risk/resume.py`; `src/trader_domain/risk_state.py:96` (ENGINE_FAULT) | FN25 "no HUMAN-only trip pending"; CRASH_LOOP = ENGINE_FAULT |
| LiveAuthorization type (shape only; "nothing in Phase 4 makes one") | `src/trader_domain/risk_inputs.py:1967-2019`; `src/trader/risk/inputs.py:1012-1015` | FN25 needs the DURABLE lva_ (P5) |
| Memory EmergencyJournal sink (P4) | `src/trader/risk/engine.py:249-263` | Durable EJ is P5 |
| Pure arming sheet (DISARMED etc.) | `src/trader_domain/arming.py` | S13 pure rules sit beside it |
| Phase 19 deferred keys | `src/trader/config/deferred.py:46` (`_PHASE_RECOVERY = 19`), `:176-181` (protect.watch.*), `:208-226` (runtime.restart.*, runtime.power.gap_detect_s, runtime.backup.*) | Register when FN24-FN27 land. runtime.restart.* lose to L9 (PLAN C30 :455-457). |
| Phase gate evaluator | `src/trader/config/phase_gate.py` ("a phase with no registered exit names cannot be evaluated at all") | Phase 19 needs exit names |
| PHASE_EXIT_NAMES: only phases 1 and 4 | `src/trader/config/keys.py:133-147` | see section 4 |

### 1.2 Phase 19 code not on main
| Item | Where | State |
|---|---|---|
| `src/trader_domain/outage_model.py` + `tests/unit/domain/test_outage_model.py` (BootClass, classify_boot by boot UUID, OutageWindow [start,end] 10 s precision, PositionState, ProtectionState, OutageEventKind, OutageRecord S12 with UNKNOWN vs known-empty) | PR29 `kimi/p19-outage-model` @ `1780e1987` (DRAFT) | Original `c79908a1` full gate GREEN A/B 37898 each. Repair `1780e1987` (closed end `recovered_ms == end`) passed A/B 14 each + tools only; needs a NEW authoritative gate (PR29 comment by prositesa; HANDOFF :73). |
| Uncommitted extra invariant: `verified_at_ms` of a positions_after row may not be after `recovered_ms` (+4 source lines, +20 test lines) | worktree `C:/Users/NSDAA/CRYPTO/.claude/worktrees/kimi-p19-outage-model` (dirty), identical to snapshot `origin/sync-wip/win-naji/kimi/p19-outage-model` @ `7feaca3d7` (10-27 10:50) | Never committed, never gated. Preserved in sync-wip. |
| `src/trader_domain/resume_model.py` + test (S14 predicate over 8 facts + human trip + crashes_in_hour > 10; ArmingDecision gap <= 120 s; plan gap <= 900 s and NOT_CROSSED; fresh false->true) | PR33 `kimi/p19-resume-model` @ `88f60dc83` (DRAFT) | A4/B4 17 PASS each, ARCH 105, tools GREEN. No full gate (HANDOFF :75). |
| `kimi/p19-power-primitives` | local branch + worktree `C:/Users/NSDAA/CRYPTO/.claude/worktrees/kimi-p19-power-primitives`; backup ref `origin/sync-backup/win-naji/kimi/p19-power-primitives` @ `9a9cbc4fd` | EMPTY. `9a9cbc4fd` is an ancestor of main (0 commits ahead), worktree clean, no sync-wip, no PR, no origin branch. Only recorded in sync-state `7149b2e12` (machines/win-naji.json). It holds nothing to preserve. |

Merge check (`git merge-tree --write-tree origin/main <ref>`): PR29, PR33, the sync-wip `7feaca3d7`, and
PR29+PR33 together all conflict ONLY in `docs/HANDOFF.md`. Code merges clean. PR29 is ~375 commits behind
main, PR33 ~361 behind (counted at `f87b6e9ce`).

### 1.3 Phase 19 code that does not exist anywhere
Checked every origin branch and every sync-wip/sync-backup ref: no `src/trader/sys/power/`,
`src/trader/sys/control/`, `src/trader/sys/recovery/`, `src/trader/sys/preflight/data_volume.py`,
`backup_model.py`, `guard_view.py`, `scripts/router_drills/`, `tests/integration/recovery/`.

## 2. Phase 5/6/other components Phase 19 needs (where they are)

| Component (plan ref) | Where now | Owner / active? |
|---|---|---|
| P5 E4 store schema incl. `live_authorization`, `phase_gate`, `ntc_window`, `protection_check`, `reconciliation_run`, `event_outbox`, `audit_anchor`; `store/migrate.py`, `writer_thread.py`, `runtime.py` | PR20 `codex/p5-e2-order-state` @ `f3e0b7be3` and PR41 `codex/p5-e15-paper-venue` @ `28eeee8c7` (`src/trader/store/migrations/0001_core.sql:891` live_authorization, `:871` phase_gate) | Claude 85437152 (successor since `49bafc04c`); NOT active now. Both DRAFT, CONFLICTING. |
| P5 E5 EmergencyJournal / VolatileJournal / emergency config (HO19-02) | PR20/PR41 `src/trader/execution/ejournal.py`, `volatile.py`, `emergency_config.py` | same |
| P5 E10 SimExchange | PR20/PR41 `src/trader/adapters/sim/exchange.py` | same |
| P5 E15 mark-price klines supplier (for S13 gap check) | PR41 `src/trader_domain/mark_price_klines.py`, `src/trader/adapters/binance/parse_mark_price_klines.py` | same |
| P5 outbox / bus | PR41 `src/trader/bus/outbox.py` | same |
| P5 audit chain replay | PR41 `src/trader/admin/audit/{audit,anchor,replay}.py` | same |
| P5 E12 protection service (VERIFIED protection, last_protect_verified_ns) | NOT STARTED (only pure `venue_protection.py` in PR20/PR41) | Claude (P5 successor) |
| P5 E13 Recon + start sequence S0-S11 + quick_check at S1 hook + RiskState restore (P5 PLAN :1540-1563) | NOT STARTED (no `src/trader/recon/recon.py` on any ref; main has only the stub `src/trader/recon/__init__.py`) | Claude (P5 successor) |
| P5 E16 LiveGate, durable lva_ mint, GO LIVE package, STOP LIVE, `core --emergency STOP|CLOSE_ALL`, heartbeat non_flat + last_protect_verified_ns (HO19-01, P5 PLAN :1630, :1878) | NOT STARTED | Claude (P5 successor) |
| P5 E17 AdminApi on core.sock (verbs), service composition | NOT STARTED beyond main's health server `src/trader/sys/service/server.py` | Claude (P5 successor) |
| P5 E19 kill campaigns CP-1..CP-C (K1 of FN29) (P5 PLAN :1742-1765) | NOT STARTED | Claude (P5 successor) |
| P5 durability sentinel (HO19-03) | NOT STARTED (part of E13 section 7) | Claude |
| SafeBox consent record / ceiling_set_sha256 (the lva_ binds consent_id, P5 PLAN :2204-2216) | P6 SI parts merged (PR35/37/38/39/40); sbox consent/ceiling runtime UNVERIFIED | Claude (P6 successor) |
| L9 supervisor: RestartPolicy with CRASH_LOOP (>10 crashes/h, `CRASH_LIMIT = 10`), backoff to 300 s, exit 78 = CONFIGURATION retry 5 min, PID 1 entrypoint STOP_GRACE, wrappers, `scripts/container_checks.py` | PR25 `codex/p6-supervisor-runtime` @ `101593c92`: `deploy/router/supervisor.py:41-60, :115-138`, `entrypoint.sh`, `wrappers.sh`, `bootstrap.toml` | Claude (P6 successor); DRAFT, CONFLICTING (AGENTS.md, HANDOFF, pyproject.toml), ~403 behind. NOT active. |
| P10 OP11 ArmingBook / PlanBook / TriggerEngine (S13 hooks; P10 PLAN :1562, restart rule :1592) | NOT STARTED (main `src/trader/plans/__init__.py` only) | Claude 85437152 (phases 7-10) |
| P17 FN0 (keys, codes, admin_wire verb schemas incl. guard.status/outage.list/drills.status, PLAN :764, :605) | Only `portal_view.py` in PR26 `kimi/p17-portal-view` | Claude (took over Kimi's P17) |
| P17 FN12 SMTP notifier + outbox consumer + templates (PLAN :1163; "EARLY SLOT after P5 E17") | NOT STARTED (`src/trader/notify` on no ref) | Claude |
| P17 portal server / static pages (K7, FN28 page) | NOT STARTED (main `src/trader_dash/` is a stub) | Claude |
| P18 FN21 audit verify + anchors (HO19-04) | NOT STARTED (PR27 holds only FN15 sink scanner) | Claude |
| P12 BT4 product tape recorder, BT6 nightly sync (FN26 uid 1006 services, REC1/MIR1) | BT4 NOT STARTED; BT6 partly in PR28 `codex/p11-position-management` (`src/trader/labdata/universe.py`) | Claude (took over 11-16) |
| P20 FN31 activation + UPDATE_HOLD (FN25 UPDATE_HOLD branch; FN27 "snapshot before every activation") | Only pure `release_model.py` in PR34 `kimi/p20-release-model` (`UPDATE_HOLD_REQUIRED` :56, :169) | Claude (owns 5-20 since `568a33b1a`) |
| P20 FN33 RS9 UPS script; FN35 router rollout where "He runs DR-1..DR-8" (PLAN :1563-1577, :1598-1601) | NOT STARTED | Claude + USER |

## 3. Item-by-item classification

Legend: CODE (component not on main), MERGED (on main, not a blocker), FORMAL-ONLY (not a blocker, user
2026-10-29, readme-answers :1364-1392), CALENDAR (wall time), USER-ACT (only he can do it).

### Phase-level
- PLAN :1377 "needs V18 and his approval": FORMAL-ONLY. Not a blocker.
- FN25 :1408 "Needs: P5 AMENDMENT 3 implemented (E13 start sequence)": CODE, real (P5 E13 + E16). Not formal.

### PR29 / PR33 (pure L0; closable now)
- P19-A1 Refresh PR29 on main (HANDOFF-only conflict), commit Kimi's preserved `verified_at_ms <= recovered_ms`
  invariant from sync-wip `7feaca3d7`, new full gate, independent review, merge. Deps: none (MERGED only).
- P19-A2 PR33: same refresh, plus two plan gaps found here:
  1. `ARMING_MAX_GAP_S = 120` and `PLAN_MAX_GAP_S = 900` are literals; the plan names keys
     `arming.restart.max_gap_s` and `plans.restart.max_gap_s` (PLAN :1413-1416). Neither key is registered on
     main. Either keep the L0 literals as defaults and register keys whose values are passed in, or take
     them as parameters.
  2. The `same_limit_set` fact must follow the SafeBox amendment (P5 PLAN :2210-2213: lva_ binds consent_id;
     check is CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == consent hash) and multi-venue
     (account/key per venue). Booleans aggregated by the producer are fine; the docstring and tests should
     say so. Deps: none (MERGED only).

### FN23 data-volume anchor, durability, fsync rule (PLAN :1380-1394)
| Part | Class | Detail |
|---|---|---|
| Mount options check (ro -> HALTED STORE_READONLY; nobarrier, barrier=0, data=writeback refused) | MERGED base | extend `src/trader/store/volume.py` (MountEntry has no options field today) |
| install.json anchor, exit 78 WRONG_VOLUME_OR_KEY / DATA_VOLUME_MISSING, legacy core.db upgrade | MERGED base | HKDF in `src/trader/admin/vault/fileformat.py`; vault key fd on main. A `trader-ctl init` / first-run token does not exist anywhere; FN23 defines it (the P20 wizard FN34 calls it later; PR30 holds only pure wizard_model). |
| `create=False` outside init | MERGED base | `src/trader/store/store.py:176` |
| fsync EIO/ENOSPC or SQLite IOERR -> log, stop writing, exit 75, never retry | MERGED base | store on main; durable journals arrive with PR20/PR41 |
| Static tests (no fsync retry; no `*-wal`/`*-shm` names outside database_file; no plain open "w" under /data/state, /data/vault, /data/portal) | MERGED base | write now; they automatically cover PR20/PR41 journals when those merge |
| "Safety exits go through the VolatileJournal" when read-only | CODE | P5 E5 `src/trader/execution/volatile.py` (PR20/PR41) |
| Container checks D1, D2 | CODE | `scripts/container_checks.py` only on PR25 |
| Exit 78 handled as CONFIGURATION, exit 75 counted as crash | CODE | PR25 `supervisor.py:121-138` (already matches) |
| Mount options of the real nvme1 (PLAN :1875) | read at rollout | read on the router at FN35 through the existing laptop deploy path |

### FN24 power (PLAN :1396-1405)
| Part | Class | Detail |
|---|---|---|
| Persistent alive.json on /data with boot_id (2 fsyncs per interval) | MERGED base | reuse the `Heartbeat` writer pattern of `src/trader/sys/service/app.py:179-266`; the existing `core.alive` sits in /run (likely lost on reboot) |
| Boot class PROCESS_RESTART / HOST_REBOOT from `/proc/sys/kernel/random/boot_id` | MERGED after A1 | `classify_boot` in PR29 |
| Outage window [alive.ts, now], 10 s precision | MERGED after A1 | `OutageWindow` in PR29. Precision must follow the 5 s key (keys.py:614-621) - plan conflict to settle in text |
| NTC.CLOCK_SKEW blocks entries only | MERGED base | `src/trader_domain/clock.py:221-225`, `risk_codes.py:90`; wiring into the entry gate is new code on P4 (merged) |
| NTC.ON_BATTERY state, key `power.on_battery.block_after_min` (30) | MERGED base | new code + key; code name collides with PR45 `src/trader_domain/risk_codes.py` edit (sequence it) |
| Root wrapper `trader-ctl power on-battery|on-mains` | CODE | wrappers mechanism only on PR25 `deploy/router/wrappers.sh` |
| RS9 RouterOS UPS script calling the wrapper; a UPS | USER-ACT | Q13 purchase (PLAN :1813-1815, "strongly recommended"); RS9 is his router command (FN33/FN35, PLAN :1600, :1871) |
| Tests: classification goldens, alive.json kill -9 loop, clock-jump variant | MERGED base | doable now |

### FN25 resume after restart (PLAN :1407-1429)
| Part | Class | Detail |
|---|---|---|
| Pure predicate, arming/plan gap rules, fresh transition | MERGED after A2 | PR33 |
| S12 OutageRecord (pure) | MERGED after A1 | PR29 |
| S12 persistence in core.db + outbox | CODE | P5 E4 migrations + `bus/outbox.py` (PR20/PR41); a new outage table/migration |
| Recovery-done e-mail; WAITING_FOR_YOU urgent e-mail every 6 h | CODE | P17 FN12 notifier (not started; needs P5 E17) |
| Facts: reconciliation clean, every position VERIFIED, EJ merged, durability | CODE | P5 E13 (not started), E12 (not started), E5 (PR20/PR41) |
| Facts: clock usable | MERGED | clock.py |
| Fact: quick_check ok | CODE (internal) | FN27 + E13 S1 hook |
| Facts: same ceiling/limit hash, account, key | CODE | P5 E16 durable lva_ + SafeBox consent (P6; runtime UNVERIFIED) |
| Fact: no HUMAN-only trip | MERGED | `src/trader/risk/resume.py` |
| CRASH_LOOP > 10/h -> ENGINE_FAULT (HUMAN) | CODE | PR25 supervisor (constants match) + main ENGINE_FAULT |
| S13 hooks: reload unexpired plans only if invalidation not crossed (REST 1m + mark klines, <= 1500 bars), arming gap | CODE | P10 OP11 (not started); mark-price klines in PR41; 1m REST klines MERGED (Phase 3) |
| UPDATE_HOLD enter/leave | CODE | P20 FN31 (only pure release_model in PR34) |
| Kill -9 at SP-S0a..SP-S14 x 4 states (60 cases); S7 precedes any write | CODE | P5 E13 start sequence |
| Mutations: resume while recon DIRTY; S13 skipped; CRASH_LOOP resumed by SYSTEM | CODE | same |

### FN26 supervisor watchdog auto-trigger, PID 1, start order, tape services (PLAN :1431-1444)
| Part | Class | Detail |
|---|---|---|
| L9 supervisor, PID 1 entrypoint, CRASH_LOOP policy | CODE | PR25 (DRAFT, conflicting, Claude's now) |
| Auto-trigger `core --emergency STOP` (every 300 s max, 60 s grace) | CODE | P5 E16 `core --emergency` + heartbeat non_flat/last_protect_verified_ns (HO19-01) |
| `protect.watch.emergency_after_s` 120 | MERGED (deferred key) | `deferred.py:176-181`, register then |
| Start order after the clock gate; REST priority | CODE | PR25 supervisor + P5 E13 core-ready/S11 signal |
| tape-recorder + archive-sync under uid 1006; `trader-ctl data adopt-tape` | CODE | P12 BT4 (not started) / BT6 (partial PR28); wrappers on PR25; legacy-tape row can run first |
| Image 0.2.3 on the router | USER-ACT | RouterOS container image swap is his command; build on laptop Docker |
| K6, K9 tests; order golden | CODE | PR25 + E16 |

### FN27 store recovery, snapshots, restore drill (PLAN :1446-1457)
| Part | Class | Detail |
|---|---|---|
| backup_model.py retention 4/14/8/5, 50 GiB cap, never the newest | MERGED base | pure, doable now |
| Snapshot: `VACUUM INTO` new file, quick_check on the copy, COMPLETE marker last; every 6 h, 00:30 UTC daily | MERGED base | needs a new Store method that owns `VACUUM INTO` (authorizer refuses it today, `authorizer.py:22-26`); authorizer.py is also edited by PR20 and PR41 (collision, sequence after them or coordinate) |
| Checkpoint(TRUNCATE) on graceful stop and hourly idle | MERGED base | `connection.py:408` |
| market.db quick_check (60 s) -> rename .corrupt-<utc> and rebuild | MERGED base | market.db is Phase 3 |
| core.db quick_check at S1, HALTED on failure | CODE (hook) | P5 E13 S1 |
| Snapshot before migration / before activation | CODE | P5 E4 `migrate.py` (PR41); P20 FN31 |
| Restore converges (cancel our entries by id, adopt protection, DURABILITY_VIOLATION, RC-FT18) | CODE | P5 E13 recon + E11 ExecEngine (PR20/PR41 partial) |
| Root wrapper `trader-ctl store restore <snapshot>` (core stopped) | CODE | PR25 wrappers |
| Monthly drill: open newest read-only, integrity/schema/row counts | MERGED base | doable now; the urgent e-mail on failure is CODE (FN12) |
| Tests: kill -9 mid-snapshot never COMPLETE; retention property; N-hour-old restore converges (K3, D14 fixtures) | first two MERGED base; third CODE (E13) | |

### FN28 dead-man view and e-mails (PLAN :1459-1471)
| Part | Class | Detail |
|---|---|---|
| `src/trader_domain/guard_view.py` "if the router dies now" rows; goldens from a fixture outage | MERGED base | pure, doable now with PR29 types |
| Verbs guard.status, outage.list, drills.status | CODE | P17 FN0 admin_wire + P5 E17 AdminApi |
| Live data (positions, stop/TP/trailing ids, VERIFIED age, liq price) | CODE | P5 E12/E13 |
| Portal page "الحارس" (static/guard.*) | CODE | P17 portal (not started) |
| Same table in recovery and daily e-mails | CODE | P17 FN12 |
| External heartbeat ping (notify.heartbeat_url in vault; only while every position VERIFIED) | CODE + USER-ACT | FN12 SCOPE-NET grant; Q9: he creates the healthchecks.io account and types the URL (PLAN :1791-1792; readme-answers :181) |

### FN29 kill-test harness, drill kit, V19 (PLAN :1473-1502)
| Case | Class | Needs |
|---|---|---|
| K1 P5 CP set on router image, no P5 code change (HO19-03) | CODE | P5 E19 (not started) |
| K2 FN25's 60 cases | CODE | FN25 runtime <- P5 E13 |
| K3 kills in checkpoint, migration, snapshot, restore | partly MERGED base (checkpoint, snapshot), partly CODE (migrate.py PR41; restore <- E13) | |
| K4 EJ append and replay | CODE | P5 E5 (PR20/PR41) |
| K5 emergency steps | CODE | P5 E16 |
| K6, K9 | CODE | PR25 + E16 |
| K7 portal kill, core unaffected | CODE | P17 portal |
| K8 200-iteration container SIGKILL loop over a SimExchange session | CODE | P5 E10 SimExchange (PR20/PR41) + E13 |
| K10 fsync EIO; D1-D3 no volume / read-only / disk full | MERGED base (after FN23) | doable now (container form needs PR25 container_checks) |
| C1-C2 clock 3 h behind; NTP step while running | MERGED base (after FN24) | doable now |
| G1 S13 | CODE | P10 OP11 |
| REC1/MIR1 tape + archive services killed at every write point | CODE | FN26 services <- P12 BT4/BT6 |
| Drill kit scripts `scripts/router_drills/` (stdlib, writes only /data/selftest) | MERGED base | writing the kit is doable now |
| Running DR-1..DR-8 on the router with recorded outputs | USER-ACT + CODE | the product must run on the router (P20 image/rollout component, FN30/FN35; plan FN35 :1601 "He runs DR-1..DR-8"); DR-3 12 physical power cuts, DR-4 disk missing, DR-8 brain container stop are his physical/RouterOS acts; DR-6 needs the UPS (Q13 purchase) or a recorded user_approval waiver |
| DR-9 closePosition stop while flat | NOT a V19 item | readme-answers :181 Q5: runs automatically after GO LIVE at minimum size; GO LIVE itself needs phase 19 passed, so DR-9 cannot be inside V19. PLAN :1499 text "his act" is superseded; MV29 replaces it with DR-9-V (PLAN :1929). |
| RD-Q-58 SQLite grade (WARN WAL_RESET_EXPOSURE on Debian trixie 3.46.1) "decide before V19" | USER-ACT (decision) | readme-answers :60 "Stay WARN for now"; PLAN :1894, :1990 |
| V19: gate twice, arm64, container, mutation list twice, drill_pass_fraction 1.0 row (AR-D-04), his Arabic report | CODE + USER-ACT | all of the above; user_approval is his |
| CALENDAR | none fixed | AR-P-19 has no soak key. Real drills need wall time on the router (12 power cuts, restore, NTP late), not a fixed soak. |

## 4. Exit criteria

- ARCHITECTURE.md:369 (on main `49bafc04c`; the task said ~356-370): AR-P-19 | 19 Crash recovery | resume
  protocol, `Power`, restart policy, restore drill, `ctl watch` | kill -9 at every journal state; VP-05, 06, 12;
  network cut; DB restore | `drill_pass_fraction` = 1.0; a pass unlocks GO LIVE (AR-D-04, ARCHITECTURE.md:322).
  - VP-05/VP-06/VP-12 are retired Windows laptop probes (Modern Standby, Task Scheduler `ctl watch`;
    docs/DEPLOYMENT_DESKTOP.md rows DP-RV07, DP-RV08, DP-RV21 marked historical). On Linux they map to FN29
    K/D/C cases and the supervisor watchdog (EX-RV-10 in EXECUTION.md). AR-P-19 needs a doc amendment that
    says so (owner-document edit, same commit as the exit names).
  - "`ctl watch`" on Linux = FN26 supervisor auto-trigger.
- Plan acceptance: PLAN :1501-1502 "V19: the gate twice; arm64; container; the mutation list twice;
  drill_pass_fraction 1.0 recorded as phase_gate row 19 evidence (AR-D-04); his Arabic report. Acceptance: V19
  GREEN, then his approval closes Phase 19." Global per-case acceptance PLAN :1500: duplicate_orders 0;
  unprotected_after_recovery 0; no entry dispatched before S11; chains verify; quick_check ok.
- keys.py: `PHASE_EXIT_NAMES` (`src/trader/config/keys.py:142-147`) has phases 1 and 4 only, and
  `REQUIRED_EXIT_RESULT = True` (boolean). `phase_gate.py` cannot evaluate a phase with no names, and AR-D-04
  needs passed rows for 1..19 (`LIVE_LOCK_PHASE = 19`, keys.py:119). A fraction must become a boolean name.
- Proposed (needs a keys.py lease; keys.py is also edited by PR20, PR41, PR31):
  ```
  PHASE_19_EXIT_NAMES = (
      "drill_pass_fraction_one",         # AR-P-19: every K/D/C/G/REC/MIR case and DR-1..DR-8 passed (or a named user_approval waiver, e.g. DR-6 without a UPS)
      "kill_every_journal_state",        # AR-P-19 test column; K1, K2 (60 cases), K3, K4, K8
      "duplicate_orders_zero",           # PLAN :1500
      "unprotected_after_recovery_zero", # PLAN :1500
      "no_entry_before_s11",             # PLAN :1500
      "restore_drill_pass",              # AR-P-19 "DB restore"; FN27 + DR-7
      "mutations_killed_twice",          # PLAN :1501
      "arm64_container_green",           # PLAN :1501
  )
  19: (*PHASE_19_EXIT_NAMES, *COMMON_EXIT_NAMES)   # regression_green, docs_updated, user_approval
  ```

## 5. What can close now vs what waits

Can close fully now: NO. The formal exit needs K1/K2/K4/K5/K8 (P5 E5/E10/E13/E16/E19), FN26 (PR25 + E16),
G1 (P10 OP11), K7 (P17 portal), REC1/MIR1 (P12 BT4/BT6), and drills on the router (USER-ACT, product
deployed). None of these is a formal-exit wait; each is a named component.

Can close now (no real dependency): PR29 + PR33 (A1, A2); FN23 core; FN24 core; FN27 snapshot/retention/
checkpoint/market.db/monthly-drill core; FN28 pure guard_view; FN29 drill-kit scripts and K10/D1-D3/C1-C2
harness; exit names + AR-P-19 Linux amendment.

## 6. Proposed slices (in order)

1. S1 Merge PR29 and PR33 as they are scoped (pure L0): merge main into each branch (HANDOFF conflict only),
   commit the preserved `verified_at_ms` invariant from `7feaca3d7`, settle the two PR33 gaps (keys for the
   120 s / 900 s gaps; SafeBox/multi-venue wording), one authoritative gate per branch (or one combined PR),
   independent review, verified merge. Retire the empty `kimi/p19-power-primitives` branch name only after
   recording it (nothing to preserve).
2. S2 FN23 core (new branch, e.g. `claude/p19-fn23-volume`): volume.py mount options, install.json anchor
   and `trader-ctl init`, exit 75/78 rules, static tests, K10 + D1-D3 unit tests. Leave VolatileJournal hook
   and container checks D1/D2 as named TODOs for PR20/PR41 and PR25.
3. S3 FN24 core: persistent alive.json on /data with boot_id, outage window, CLOCK_SKEW entry block,
   ON_BATTERY state and key, C1-C2 tests. Sequence the risk_codes.py edit after PR45. Wrapper waits for PR25.
4. S4 FN27 core: backup_model.py, a Store snapshot method owning `VACUUM INTO` (after PR20/PR41 authorizer
   edits land, or rebased on them), retention job, checkpoint policy, market.db recovery, monthly drill
   (no e-mail yet), snapshot kill tests.
5. S5 FN28 pure guard_view.py with goldens; FN29 drill-kit scripts (stdlib) with recorded-output format.
6. S6 Exit names (keys.py lease) + AR-P-19 Linux amendment in ARCHITECTURE.md (same commit).
7. S7 After P5 E5/E12/E13/E16/E17 and PR25 land (all Claude's now): FN25 runtime `sys/control/resume.py` and
   the 60-case kill matrix; FN26 auto-trigger on the supervisor; FN27 restore convergence; FN28 verbs and
   page (also needs P17 FN0/FN12/portal); FN29 K1/K4/K5/K8/K7, G1 (after P10 OP11), REC1/MIR1 (after BT4/BT6).
8. S8 Router: image with FN26 (user's RouterOS swap), DR-1..DR-8 run by him, RD-Q-58 decision, UPS or a
   DR-6 waiver, V19 twice, his Arabic report and approval.

## 7. Collisions to respect

- `src/trader/config/keys.py`, `deferred.py`: edited by PR20, PR41, PR31 (and PR25 touches config).
- `src/trader/store/authorizer.py`: edited by PR20, PR41 (FN27 `VACUUM INTO`).
- `src/trader/sys/service/app.py`: edited by PR20, PR41, PR31 (FN24 heartbeat).
- `src/trader_domain/risk_codes.py`: edited by PR45 `claude/p10-op2` (FN23/FN24 NTC codes).
- `docs/HANDOFF.md`: the only conflict of PR29/PR33.
- `volume.py`, `store.py`, `connection.py`, `fileformat.py`: no open PR edits them (checked PR20, PR41, PR25,
  PR31, PR45).

## 8. User acts (his alone)

- Q13 buy a UPS (or approve a recorded DR-6 waiver); RS9 RouterOS UPS script when it exists.
- Q9 create the external heartbeat account (healthchecks.io) and type the ping URL at the shell.
- RouterOS container image swap for the FN26 image; DR-3 physical power cuts; DR-4 disk unplug; DR-8 brain
  container stop; the rest of DR-1..DR-8 per the FN35 run blocks.
- RD-Q-58: final SQLite grade decision before V19 (currently "Stay WARN for now", readme-answers :60).
- user_approval row of the Phase 19 exit.

## 9. UNVERIFIED

- Whether `/run/trader-core` on the RouterOS container is tmpfs (assumed lost on host reboot).
- SafeBox consent/ceiling runtime on main (P6 merged PRs not read in full).
- Whether P5 E12/E13/E16/E17/E19 have uncommitted work in a Codex worktree that is not in any sync-wip ref
  (no ref holds recon/control/power files; worktrees under `C:/Users/NSDAA/.codex/worktrees/` not opened).
- Whether "drill_pass_fraction = 1.0" requires the router DR drills or only the container leg (plan text
  implies both: PLAN :1490 "with recorded outputs" and :1501).
- Real nvme1 mount options (PLAN :1875).
