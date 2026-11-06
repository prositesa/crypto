# P5 H2: unknown-state recovery adversary — report

Task: .cache/p5-design/PLAN.md task H2 plus AMENDMENT 5 (CP-SBX, CP-PWR, write.status UNKNOWN
across a boot-id change). Tests only, nothing under src/ changed.

- Branch: `claude/p5-h2-recovery` (the author's commit daf307e45 plus the review-fix commit
  12b43a8ea). Worktree: C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_00fd4d25-c0e-2.
- Files: tests/hardening/__init__.py, tests/hardening/h2/{__init__,mutants,cp_pwr_child}.py and
  8 test modules (test_kill_loop, test_power_cut, test_lying_flush, test_emergency_store,
  test_ejournal_tail, test_paper_gap, test_safebox_boot, test_mutations).
- Static (review-fix commit): ruff format --check and ruff check pass on 12 files; mypy --strict
  (MYPYPATH=<worktree>/src;<worktree>): no issues in 12 source files.
- Docker leg A: see "Evidence" at the end.

## What is covered

1. **Kill loop at 200 (in-process form) and the power-cut model** (test_kill_loop.py):
   200 deaths in a row on ONE MemoryJournal and ONE SimExchange through E11's crash-point
   harness, at CP-1, CP-2a, CP-2b, CP-3, CP-C or after a completed dispatch, alternating a
   supervisor restart (same kernel boot id) with a host reboot (new boot id), with a 1-15
   minute outage each. After every restart: no client id reaches the venue twice; a SENT row
   stays SENT and is reported UNKNOWN_OUTCOME, never NOT_SENT; only CREATED rows become
   NOT_SENT, once; a second scan is idempotent; the same intent again is DUPLICATE.
2. **CP-PWR (AMENDMENT 5) as a real process death** (test_kill_loop.py + cp_pwr_child.py):
   a CHILD process opens the real FULL Store (ExecutionStoreRuntime over core.db), runs the
   real ExecEngine to CP-2b (TX2 committed, the venue took and filled the order, reply not
   handled), reports what the venue saw, and is SIGKILLed through a pidfd (pattern of
   tests/unit/store/e4_crash_child.py and test_fault_kill.py): no Store close, no checkpoint,
   no lock release (the lock sidecar still names the dead pid: asserted). The test process then
   opens the SAME core.db on a NEW boot id with a monotonic clock restarted LOWER than the dead
   process's, 7 min + 0.5 s later on the wall clock: the row is SENT with the dead boot's
   tx2_boot_id, resume gives UNKNOWN_OUTCOME (never NOT_SENT), the resubmit is DUPLICATE, and
   the new boot writes nothing to the venue (zero POSTs; exactly one POST before the death).
3. **Power cut through the real RecoverySequence S0-S11** (test_power_cut.py): K1 holds every
   request while the wall clock is 10 min behind the mark; the NTP step leaves the gate
   UNSTABLE and invalidates the estimator samples; WAITING at +10 s, RUNNING at +31 s;
   STOP_LOSS_HIT classified from REST alone; the new stream epoch released only after the
   reads; nothing written; steps ordered by monotonic time. 418 at boot: zero requests, S5
   UNREAD=1, DEGRADED, UNRESTORED, STATE_NOT_RESTORED, RUNNING after the ban (S6 no longer
   pinned). 418 right after S7: protection first, zero reads after the ban, DEGRADED and
   UNRESTORED, RESTORED after it lifts. Midnight: day from the corrected clock (K3), day start
   rebuilt to 1003, a loss booked at exactly 00:00:00.000 counts against today. The stream gap
   is PARTLY covered: modelled by the rig's Stream fake (epoch bump, release after the reads),
   no event lost or buffered.
4. **Lying flush** (test_lying_flush.py): the last committed dispatch row deleted after the
   crash: S6 DURABILITY_VIOLATIONS=1, D14 MISMATCH RC-O02, EXCHANGE_INCONSISTENT, an
   exchange_fault input and N13 queries; the stop is ADOPT_ORDER, never cancelled; not RUNNING,
   live not resumed. Control: an honest flush gives 0 and RUNNING.
5. **Emergency mode with core.db absent, corrupt or full** (test_emergency_store.py): real
   WriterInstanceLock (create_database=False), real EcSource and EmergencyConfigStore, the 7.7
   procedures on SimExchange; five core.db states (absent, garbage, SQLite header over garbage,
   empty, "full" = a read-only real db with a hot -journal, a -wal and the dead core's lock
   sidecar). CLOSE_ALL ends DONE, HALTED and flat; core.db and its sidecars keep bytes, size,
   inode and mtime (never created or written); inside the procedures a second non-waiting
   WriterLock acquire is refused (WriterLockHeldError), so the flock is proven held.
6. **EmergencyJournal torn tail** (test_ejournal_tail.py): the real preallocated, fsynced
   journal with INTENT a, DISPATCH a, INTENT b, DISPATCH b. Covered cuts: a row of n bytes plus
   its newline keeps 1..n-1 of its bytes; every such cut of the last DISPATCH row, every third
   of the INTENT row (domain checks), about four evenly spaced per row for the physical reopen.
   The chain verifies, torn_tail is set, complete rows are read, a torn DISPATCH never counts
   as sent, DISPATCH a still does; the physical reopen refuses and changes no byte; nonzero
   bytes after the zeros are a broken source. NOT covered: cut == end (defect H2-D1 below).
7. **PAPER gap catch-up against recorded klines, across midnight** (test_paper_gap.py): real
   PaperGapHistoryLoader (scripted GETs) and real GapReplayCore; the 00:00 funding charged once
   before the stop; the stop filled in the 00:02 adverse bar; flat; a detached candidate; after
   publication an overlapping window is refused and the next contiguous one accepted; the same
   funding print twice is refused with no state change; a missing minute is refused by the
   loader before any replay and the core's exported state is unchanged.
8. **AMENDMENT 5 through the safe-box gate** (test_safebox_boot.py): the REAL sbox gate Journal
   crash states reopened on BOOT_B: SENT gives SENT; INTENT only (CP-SBX) gives UNKNOWN; a SENT
   row torn by a power cut gives UNKNOWN; the placement lost gives UNKNOWN across the boot
   change and NEVER_SENT on the same boot. Fed to the real Recon GuardSentStatus port: SENT
   gives GUARD_BACKSTOP, D14 MATCH 'AMEND5:SENT-guard', ADOPT_ORDER, no cancel; every other
   answer gives D14 MISMATCH RC-O02, EXCHANGE_INCONSISTENT, ADOPT_ORDER, never CANCEL_BY_ID.
   CP-SBX on core's own path over the real Store: WRITE_UNKNOWN after the venue executed gives
   UNKNOWN_OUTCOME with the row SENT; after a host reboot UNKNOWN_OUTCOME again, DUPLICATE, one
   POST.
9. **Mutations** (test_mutations.py): 12 mutations plus a guard test (a missing or ambiguous
   anchor raises MutantNotAppliedError).

## Mutations (for the H5 table)

Each rebuilds ONE real product function from its source text in memory (tests/hardening/h2/
mutants.py) and is killed by the named H2 check.

| Id | Product function | Mutation | Killed by |
|---|---|---|---|
| H2-M01 | trader/execution/engine.py ExecEngine.resume | `elif state == "SENT"` -> `"LOST"` (a SENT row forgotten at restart) | check_kill_loop (12 cycles) |
| H2-M02 | trader/recon/recovery.py BootClockGate.state | the K1 wall-clock-before-mark test removed | check_power_cut_recovery |
| H2-M03 | trader/recon/recon.py Recon._run | the 418 ban test removed | check_ban_at_boot |
| H2-M04 | trader/recon/recovery.py RecoverySequence.retry_restore | the day from the host clock instead of the corrected one (K3) | check_midnight_outage |
| H2-M05 | trader/recon/recovery.py day_start_equity | `>= midnight` -> `> midnight` | check_midnight_outage |
| H2-M06 | trader_domain/recon_model.py _compare_ownership | ORPHAN_OURS RC-O02 MISMATCH -> MATCH | check_lying_flush_trips_the_sentinel |
| H2-M07 | trader/recon/recon.py Recon._sent_bindings | `is True` -> `is not False` | check_d14_trips_unless_the_gate_proves_sent(UNKNOWN) |
| H2-M08 | trader_safebox/gate/journal.py Journal.status | NEVER_SENT answered across a boot-id change | check_gate_journal_answers |
| H2-M09 | trader/execution/ejournal.py EmergencyJournal._reload | `or checked.torn_tail` removed | check_physical_reopen_refuses |
| H2-M10 | trader_domain/exec_journal.py ej_chain_verify | a torn final row recorded as a chain break | check_every_torn_prefix |
| H2-M11 | trader/sys/service/emergency_entry.py WriterInstanceLock.try_acquire | create_database=False -> True | check_close_all_without_core_db('absent') |
| H2-M12 | trader_domain/venue_gap.py GapReplayCore._replay_bar | the bar's funding prints dropped | check_midnight_catch_up |

Notes: H2-M10 patches the module attribute exec_journal.ej_chain_verify, which reaches the
test's own module-attribute calls and ej_replay; EmergencyJournal._reload imports the name
directly and is not affected (reviewer's note). Defence in depth, recorded but not counted:
(1) resume settling a SENT row as never-sent stops at EXEC_CREATED_ORDER_REQUIRED; (2) a PAPER
replay before the processed cut stops at restore_snapshot; (3) removing
GapReplayCore._check_funding's duplicate test still leaves VenueCore.funding refusing. Every
check still passes on the unchanged product and every mutant is still killed after the review
fixes (test_mutations.py in the same leg A run).

## Product defects

- **H2-D1 (owner E5: src/trader/execution/ejournal.py, EmergencyJournal._reload and _append)**:
  a final row that is complete but lost only its terminating newline is judged verified and
  not torn (ej_chain_verify verified=True, torn_tail=False; ej_replay not halted), so the
  journal of the same boot reopens; the next append lands on the same line; the journal then
  fails verification (EJ_INVALID_ROW + EJ_CHAIN_BREAK), the replay halts and the durable,
  fsynced DISPATCH row before it reads back marked_sent=False (an exit that may have left looks
  NOT_SENT to N7). Reachable on a same-boot reopen after a partial write that stopped exactly
  before the newline (for example a short second pwrite in _write_all); after a power cut the
  boot-named file changes, so a new boot does not reopen it. Fix direction: _reload refuses
  (JOURNAL_REPLAY_REQUIRED) or newline-terminates a final row without its newline before any
  append. Reproducer (the physical journal, Linux only; exits 1 while the defect is present):
  C:/Users/NSDAA/CRYPTO/.cache/hardening/h2/defects/ej_unterminated_row_append.py, run as
  `python -I ej_unterminated_row_append.py <repository root>`. Observed in the gate image
  (exit 1): C:/Users/NSDAA/CRYPTO/.cache/hardening/h2/defects/ej_unterminated_row_append.output.txt
  (before the reopen verified=True torn_tail=False; after the append verified=False,
  EJ_CHAIN_BREAK + EJ_INVALID_ROW, replay halted, marked sent a=True b=False c=True). Found by
  the independent reviewer; no committed test asserts on it. Once fixed, add cut == end to
  test_ejournal_tail.

## Uncovered (with reasons; reviewer corrections applied)

1. **Kill -9 loop at 200 on a CHILD core with a venue (E19)**: no harness runs ExecEngine with a
   venue in a child at every crash point. Correction: Store-level SIGKILL children DO exist
   (tests/unit/store/e4_crash_child.py, child_writer.py with test_fault_kill.py); they kill a
   Store, not an engine with a venue. The loop at 200 stays in-process (E11 harness); CP-PWR
   now uses one such child for CP-2b.
2. **CP-PWR's power-loss durability (a lost page cache)**: a SIGKILL leaves the dead process's
   written pages in the kernel cache, and a real power cut cannot be produced in the
   unprivileged Docker leg. The durability of TX2 against real power loss rests on core.db's
   synchronous=FULL settings (tests/unit/store/test_settings.py, test_pragma_guards.py) and the
   kill-survival tests (test_fault_kill.py, test_e4_journal.py); no test cuts real power.
3. **CP-PWR "ends FILLED by venue query" as a settled core row**: nothing in production composes
   Recon with the real Store and OMS (LocalStateSource is a Protocol only; no Recon(...) or
   RecoverySequence(...) construction in src: E17). The row stays SENT/UNKNOWN with no second
   attempt; the OMS settling it from a venue query is not exercised. The former FILLED and
   write_status asserts only checked the SimExchange fake and were removed.
4. **write.status for core's own client ids**: no product consumer reads write.status (or a
   venue query) for core-minted cids after a reboot; the former SimWriteStatus asserts in
   test_safebox_boot were fake-only and were removed.
5. **Production GuardSentStatus adapter** (missing from the author's list): only the Protocol
   exists (trader/recon/recon.py); the GateSentStatus bridge in test_safebox_boot, including
   asking with tx2_boot_id=BOOT_A for a guard cid without a core row, is the test's assumption.
6. **CP-SBX as a real sbox PROCESS killed under core's SignedVenueClient over sbox.sock
   (E19)**: no core-side live composition or campaign harness. Covered from two sides (the real
   gate Journal crash states feeding Recon; SimExchange WRITE_UNKNOWN on core's own path).
7. **Lying flush on the real core.db booted by the production composition**: no production
   LocalStateSource over DbJournal (E17); the E13 rig's MemoryJournal model is used.
8. **418 as a real HTTP 418 turned into Recon's ban**: Recon's rate port has no production
   implementation (Protocol only); the rig's Rate fake sets the ban.
9. **Private stream gap with the real E9 BinanceUserStream**: correction: the component EXISTS
   (src/trader/adapters/binance/user_stream.py, with its release(epoch) seam); this is a
   test-design choice, not a missing component. Partly covered with the rig's Stream fake; a
   fill buffered during the gap and delivered only after the S5 reads is not shown.
10. **S3 "merge any pending EmergencyJournal file"** inside the RecoverySequence: journal_scan
    is injected; no composition merges an EJ file at S3 (the merge itself is in
    tests/unit/execution/test_ej_replay.py).
11. **EmergencyJournal cut == end**: product defect H2-D1 (above).
12. **Emergency mode with a truly full filesystem (ENOSPC)**: not producible in the
    unprivileged Docker leg; modelled as a read-only db with a pending journal and WAL.
    Emergency mode's own trade face is not built before Phase 19 (SimVenue stands in). "Never
    opened or read" is not proven (only "never created or written").
13. **PAPER catch-up at restart as a composed step**: no src caller of PaperGapHistoryLoader or
    GapReplayCore.replay_gap; composed in the test.

## Review issue dispositions

1. MAJOR test_ejournal_tail.py:78 (cut == end not tested; the product misbehaves there):
   APPLIED as a product defect: reproducer and its output under .cache/hardening/h2/defects/
   (H2-D1, owner E5); the module and function docstrings and the loop comment now state
   exactly which cuts are covered and that cut == end is H2-D1; no failing test committed.
2. MAJOR test_kill_loop.py:191 (CP-PWR was a graceful close): APPLIED: CP-PWR now holds the
   first Store in a child (cp_pwr_child.py) and SIGKILLs it after TX2 and the send; the lock
   record naming the dead pid proves no clean close ran; the restart is on a new boot id with a
   lower monotonic clock; the fake-only FILLED and write_status asserts are removed; the
   residual (a lost page cache) is listed UNCOVERED (item 2); the test is renamed
   test_cp_pwr_core_sigkilled_after_the_send_restarts_on_a_new_boot_unknown_never_resent.
3. minor test_safebox_boot.py:257 (write_status and FILLED asserts fake-only): APPLIED: removed
   together with the write_status fault; listed UNCOVERED (item 4).
4. minor test_power_cut.py:106 (the stream gap is not a missing component): APPLIED the wording
   alternative: the docstring and this report say "partly covered with a fake stream".
   Composing BinanceUserStream over a fake StreamHub inside the RecoverySequence is DECLINED
   here: not cheap (a new composition of E9 with the E13 rig, beyond a review fix).
5. minor test_kill_loop.py:8 (the UNCOVERED text was wrong; the GuardSentStatus adapter was
   missing): APPLIED: the docstring is corrected (Store-level children exist) and the
   GuardSentStatus adapter is listed (item 5), also in test_safebox_boot's docstring.
6. minor test_safebox_boot.py:106 (no ADOPT_ORDER assert): APPLIED: both checks assert
   ADOPT_ORDER for GUARD-1 and no CANCEL_BY_ID.
7. minor test_emergency_store.py:131 ("never opened or read" unproven; the sidecar does not
   prove the flock): APPLIED: the wording is softened to "never created or written"; a second
   non-waiting WriterLock acquire inside the procedures must raise WriterLockHeldError.
8. minor test_power_cut.py:142 (S6 pinned during the ban): APPLIED: the S6 assert is dropped;
   S5 UNREAD and the not-RUNNING start are kept.
9. minor test_paper_gap.py:169 (the hole test compared nothing): APPLIED: load and replay are
   split (prepared, loaded, caught_up); export_state is compared before and after the refused
   load.
10. minor mutants.py:84 (assert_bites counts any AssertionError): DECLINED (optional): the
    reviewer traced all 12 mutants to guard-relevant assertions (no live false kill); matching
    messages would couple the helper to assertion texts most checks do not have. Recorded as a
    latent weakness for H5.

## Evidence

- Dev smoke (not authoritative): gate image trader-linux-test:c4c2f8cdce5c, uid 1000, basetemp
  on an ext4 volume: 32 passed.
- Docker leg A (authoritative for this task), on commit 12b43a8ea: GREEN adhoc: pytest-A; report {"exit_status": 0, "outcomes": {"passed": 32}, "failures": [], "skips": {}}; pytest-A 46.8 s; snapshot started 2026-11-05T18:43:40Z (2074 files) from the worktree at 12b43a8ea with no uncommitted change. Command: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/hardening/h2. Branch pushed to origin.
