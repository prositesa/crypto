# P5 H1 duplicate-order adversary: report

Branch claude/p5-h1-duplicates at b135cd365 (author commit 5eb67b46e plus the review fixes). Tests only.

## Covered

There are 144 test items: concurrency 4, crash matrix 113, gate path 7, instances 3, paper 1, mutations 16.

- **Concurrency.** 20 identical intents in flight give 1 POST and 19 DUPLICATE. Interleaved restarts over 5 engine instances also give 1 POST.
- **Manual/AI race.** Tested in both directions; exactly one order is placed. This uses the RowOccupancy test model.
- **Crash matrix.** 5 crash points x 20 faults x 4 lags x 2 boot modes = 800 cases.
  - Faults: none, drop-response, 503 unknown, 408, -1006, -1007, WRITE_UNKNOWN, refuse 503/-1008/-1001, connect-fail, 429, 418, clock skew, SYMBOL_RESTRICT, PERMISSION_FLIP, GUARD.RATE, GUARD.ALLOWLIST, GATE_DOWN, NOT_READY_CLOCK.
  - Invariants: at most 1 POST per cid and no other write; O2 only on CREATED rows; resubmits and a resubmit past the horizon are DUPLICATE; a failover query by id under lag never re-sends.
  - Every crash point must fire for at least one fault; CP-1, CP-2a and CP-2b also fire with no fault.
- **Lost commit / N13.** The same cid is recomputed, a by-id read finds the order, 1 order executes, and the POST count is pinned at 2.
- **TWAP crash after each slice.** No resend and no re-slice; the unstored slice gets exactly EXEC_SLICE_NOT_ADMITTED.
- **Live TWAP engine re-dispatching stored slice keys.** DUPLICATE, with no new submit and no new TX1.
- **AMENDMENT 5.** A crossed GUARD.RATE retry; refused-then-resent on the core side and on the real GateWrite; Spares and single-use Connection reuse.
- **Instances.** A second core instance (flock); emergency mode racing core; two Emergency Stops racing.
- **PAPER.** Scripted wire faults well above 10x the configured rate. A dispatch never executes twice.

## Mutations (H5 table)

| Id | Mutation | Killed by |
|---|---|---|
| H1-M01 | submit duplicate check removed | 20 identical intents |
| H1-M02 | submit instrument lock removed | manual/AI race |
| H1-M03 | dispatch ignores ALREADY_HANDED | real-Store 20 callers (test_dispatch_runtime) |
| H1-M04 | DbJournal.claim_sent regrants | real-Store 20 callers (test_dispatch_runtime) |
| H1-M05 | manual symbol lock off | manual/AI race |
| H1-M06 | client id salted | lost commit / N13 |
| H1-M07 | may_carry always True | cell CP-2b / none / lag 0 (unit-level kill: no src caller) |
| H1-M08 | SENT treated as NEVER_SENT | the same cell (via resolve) |
| H1-M09 | request_id binding removed | crossed GUARD.RATE answer |
| H1-M10 | flock shared | second core instance |
| H1-M11 | emergency mode without the lock | emergency mode racing core |
| H1-M12 | BEGUN step resent | two Emergency Stops |
| H1-M13 | Spares.get instead of pop | 20 threads taking spares |
| H1-M14 | single-use check removed | one write connection, two requests |
| H1-M15 | dispatch_slice duplicate check removed | live TWAP engine re-dispatching a stored slice key |
| H1-M16 | PaperVenue identity bypassed | PAPER faults |

## Product defects

D1 and D2, both owned by the SafeBox gate. Reproducers are in .cache/hardening/h1/defects/; each exits 1 while its defect is present. Both reproduced on Linux in leg A run 1.

## Uncovered

1. N13 hold with the engine: E17 composition is missing. It is pinned by test_recon::test_n13_finds_a_lost_commit_close_judges_it_and_holds_dispatch_meanwhile.
2. Recon's ABSENT/quarantine decision under lag is pinned by RC-FT30 (tests/unit/recon/test_recon.py:517-600).
3. FailoverResolver has no caller in src; H1 checks its contract only.
4. The manual/AI race does not use the production StoreOccupiedInstruments (no ExecEngine over a real Store exists).
5. PAPER through the product's HashFaultSource; no engine-over-PaperVenue rig exists.
6. Emergency mode through a real trade face (Phase 19).
7. SIGKILL and power-cut crash forms (E19/H2).
8. The matrix runs on MemoryJournal, not the full Store.
9. gate.write end to end over sbox.sock (H3).
10. Failover to another host: none exists (BX-ENV-06).
11. Leg B, the full suite and the router legs have not run.

## Open items

- E17: bring the lost-commit POST count from 2 to 1.
- SafeBox gate owner: fix D1 and D2.

## Dispositions

Independent review (accept with fixes) issues and their dispositions:

1. [major] Reproducers existed only in the worktree and were never run: APPLIED.
   - Both are now in C:/Users/NSDAA/CRYPTO/.cache/hardening/h1/defects/.
   - Their exit status was inverted against the task rule. Both now exit 1 while the defect is present, printing "DEFECT REPRODUCED", and exit 0 once it is fixed.
   - Both ran once on Linux in leg A run 1, through an uncommitted probe that asserted exit 1 and "DEFECT REPRODUCED". Both probe items passed, so both defects reproduced. The probe and copies were then deleted.
2. [major] M15 was killed only by a status label: APPLIED.
   - New scenario `twap_live_engine_redispatches_a_stored_slice` (class `Redispatch(Clocked)`). Before slices 2 to 5, the same engine, with its reservation held, re-dispatches the previous stored slice key.
   - Each answer must be DUPLICATE, with the venue's submits, that key's TX1 events and its stored row all unchanged. The run must COMPLETE with 6 unique POSTs and one TX1 per key.
   - M15 now kills on this scenario, and run 2 confirms the bite.
3. [minor] QUERY_LAG weak and FailoverResolver unwired: APPLIED in docs.
   - RC-FT30 is cited, an "unwired FailoverResolver" uncovered item is added, and M07 is marked as a unit-level kill.
   - DECLINED the optional switch to SimExchange's QUERY_LAG. That fault is one scripted -2013 answer to one read, so it cannot express "not found until crash + lag".
4. [minor] No check that the injected crash fired: APPLIED in an amended form. The check is per row (every point fires for at least one fault, and CP-1, CP-2a and CP-2b fire without a fault). The reviewer's per-cell assertion was wrong for CP-3 and CP-C (see run 1).
5. [minor] SYMBOL_RESTRICT and PERMISSION_FLIP missing: APPLIED. The matrix is now 5 x 20 = 100 items and 800 cases.
6. [minor] `_slice_status` accepted any ExecEngineError: APPLIED. It returns the error text, and the unstored slice asserts `== "EXEC_SLICE_NOT_ADMITTED"`.
7. [minor] Lost commit accepted 2 POSTs implicitly: APPLIED. `posts(first.venue, original.client_id) == LOST_COMMIT_POSTS_TODAY` (2), with a comment that E17's N13 hold must bring it to 1. It is listed as an E17 open item. The HANDOFF board entry is left to the orchestrator, since this step changes tests only.
8. [minor] RowOccupancy instead of StoreOccupiedInstruments, not listed: APPLIED. Listed under uncovered and noted in support.py's docstring.
9. [minor] The "10x" claim rested on scripted faults: APPLIED the rewording to "scripted faults well above 10x".
   - DECLINED the extra HashFaultSource run. At 10x the default rate (0.02) it would fault only a few of these writes, some with event faults that never touch a submit. The chooser is already pinned by tests/unit/paper/test_wire.py.
10. [minor] D1 citations: APPLIED.
    - D1 now cites HSI2 at si-design PLAN.md:3191 and "no automatic retry" at :431, and marks BX-DC-03 / BX-PROBE-02 as RV.
    - D2 cites G13 at :637 and HSI2 at :3195.
    - Both are routed to the SafeBox gate owner.
11. [minor] M03/M04 call a unit test by name: DECLINED. The reviewer called it acceptable, and the refactor would edit tests/unit/execution, outside H1's file lease.
12. [minor] Only leg A ran: RECORDED as verification debt. Leg B, the full suite (tripwires included) and the router legs have not run.

## Checks

- Static: ruff format and ruff check clean; mypy --strict clean (8 files).
- Leg A run 1: RED, 2 failed (a test bug, fixed); the 2 reproducer probes passed.
- Leg A run 2: 144 passed, GREEN.