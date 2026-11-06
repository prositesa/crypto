Independent review RV-H5-A-12b3d1caf (ACCEPT_WITH_FIXES) and what was done with each finding
(fixes in tests/hardening/h5 only; no product source and no test outside tests/hardening/h5
changed):

- **HIGH, load-sensitive baseline (NEW-M5-16-CF01, now NEW-E11-CF-09).** The reviewer's leg A at
  12b3d1caf (label RV-H5-A-12b3d1caf) was RED: 1 failed, 728 passed in 1807 s; the failure was
  BASELINE_RED of test_engine.py::test_indeterminate_answer_stays_unknown_with_the_cid on
  UNMUTATED code (SinkFailureError DB_WRITE_FAILED: DbJournal.reserve waited more than its
  500 ms writer budget while two other gate slots were busy). The harness rightly gave no credit.
  That RED is kept as evidence, SHA-256 verified copies in
  .cache/hardening/h5/review-RV-H5-A-12b3d1caf/ (pytest-A.log af6368524b0e7032...,
  summary.json 83a74a8f2b4d15db..., rv-legA.log de5ded8615681956...). Resolution: every RUN row
  was checked for a designated test that waits for the Core writer with a short budget
  (WriterThread.call with wait_timeout_ms via ExecutionStoreRuntime(journal_timeout_ms=500) or
  DbJournal(timeout_ms=500)). Seven rows have one: M5-04, M5-07, NEW-E11-CF-03, NEW-E11-CF-05,
  NEW-E11-CF-06, NEW-E11-CF-09 and NEW-E11-CF-16. Each is now killed by a patient twin
  (tests/hardening/h5/test_patient_kills.py) that runs the SAME test body with only the rig's wait
  budget raised to 30 s (a drifted rig is refused with ValueError, never credited). The other
  designated tests use no writer wait (Repository and PaperRepository calls, MemoryJournal rigs)
  or wait seconds on sockets and threads (tests/safebox/gate: 2-10 s), not 500 ms. The
  GREEN-before/after rule is unchanged. The row was re-run alone with every changed row on leg A
  (run 1, d33c03472): RED, 9 failed, 413 passed, all nine BASELINE_RED with VOLUME_NOT_LOCAL_DISK
  because that commit's new short child basetemp lay under /tmp, the container's overlay, where a
  Store refuses its database (a harness fault of the fix, not of the rows; fixed in 440401a3e:
  the short directory is made under the parent run's own basetemp on the leg's ext4 volume).
  The other 8 RUN rows of run 1 (NEW-E5-CF-01, E12-ADOPTED-RC-FT09, M5-54-E13, M5-13 and the
  root-pin-free GATE-SI5-02/13/17 and SI6R-M19) were KILLED there, and every harness self-test,
  the new ones included, passed. Then both legs ran whole at 440401a3e (Runs
  above). The in-tree tests themselves keep their 500 ms
  budget; their own load flakes in the full gate (train-1 run-0002, train-3 run-0002) stay with
  the E4/E11 test owners (P5).
- **HIGH, M5-34.** M5-34 is the UNKNOWN row again (E2 clarification PLAN.md:1167-1170), with the
  former role row M5-34-E2 folded in; the E12 owner's RC-FT09 payload (anchor, replacement and
  both killing nodes unchanged) is filed as E12-ADOPTED-RC-FT09. M5 counts: RUN 48, UNKNOWN 46,
  IN_SUITE 1.
- **MEDIUM, the E5 volatile fault (NEW-M5-26-CF01, now NEW-E5-CF-01).** Its former payload
  (claim_sent's check alone) only changed the refusal code (reserve already refuses every
  non-safety record) and was withdrawn. The new payload is one anchor spanning reserve and
  claim_sent with both safety checks dropped (a non-safety record is reserved and claimed),
  killed by tests/hardening/h5/test_assembly_kills.py, which asserts both refusals.
- **MEDIUM, owner-adopted M5 payloads.** The 28 rows the review named (M5-04, M5-17, M5-28..M5-40,
  M5-45..M5-53, M5-64..M5-67) less M5-34 (now UNKNOWN) are 27 RUN rows in their own group
  M5-ADOPTED, apart from the 21 plan-defined M5 RUN rows; the role rows M5-55-E13 and the new
  M5-54-E13 are M5-ADOPTED as well. See the ROOT-disposition item below.
- **MEDIUM, NEW ids.** The 39 slot-named NEW faults are renamed task-based: NEW-E11-CF-01..16,
  NEW-E15-CF-01..05, NEW-E16-CF-01..07, NEW-E3-CF-01..04, NEW-E13-CF-01..04, NEW-E5-CF-01..03
  (ids, groups and the 'NEW for M5-nn' fault prefix only; payloads and kills unchanged, except
  NEW-E5-CF-01 above). The slot-to-NEW mapping is kept only in the UNKNOWN rows' notes.
- **LOW.** E16R-L3 is EQUIVALENT under its bool type (new catalogue kind EQUIVALENT: payload kept,
  anchor checked, never run or credited); M5-85's H5 test fails only on the trigger's own 'audit
  was late' refusal and re-raises any other IntegrityError; runner.py pins the project config
  of every child (-c pyproject.toml --rootdir) and gives it a short basetemp under the leg's
  TMPDIR, so the root-pin node is dropped from the 62 gate rows that listed it (and the test
  itself removed); M5-54-E13 row added (RUN); M5-01's note fixed; the 54 GATE-HSI7 notes' doubled
  'tests/tests/' prefix fixed; M5-14/15/21/87 list only NEW-E1-CF-01..04 as their replacement;
  table.json is marked SUPERSEDED (original keys and SHA-256 kept); M5-13's replacement is now
  byte-identical to the adopted E1 set fragment; NEW-E11-CF-14/15 (timers) and NEW-E15-CF-03
  (paper deadline) cite their exact contract basis; self-tests now cover BASELINE_RED (before and
  after), DISK_CHANGED and a lone tests/safebox node; runner and round docstrings say the kill
  rules apply to RUN rows only (IN_SUITE kills rest on the H1-H4 helpers).

Open items:

1. **Router (arm64) legs** of tests/hardening/h5 on trader-test: not run in this step (x86_64
   Docker legs only). The h5 time on the router legs is unmeasured: about 30 min per x86 leg here,
   to be measured against PYTEST_TIMEOUT_S 10800 before tests/hardening/h5 is relied on inside
   router-gate. Owner: P5 (Codex 01a187fc; this workflow Claude 85437152).
2. **One integrated independent review** of the whole H5 table, and the **exact-catalogue
   independent review** of every NEW-* contract fault (E1/E2 clarification, PLAN.md:1106/1179):
   open. Payload changes it must see: M5-32 (its first payload SURVIVED and was replaced, see its
   note), M5-13 (now the adopted set fragment), NEW-E5-CF-01 (replaced payload), E12-ADOPTED-RC-FT09
   (filed from M5-34, payload unchanged), M5-54-E13 (new), E16R-L3 (EQUIVALENT), and the seven
   patient-twin killing nodes. Owner: P5 owner Codex 01a187fc.
3. **E1/E2 ROOT native release** (E1-KNOWN-RANDOM-CID, NEW-E1-CF-01..04, E2-KNOWN-GTX-AS-GTD,
   NEW-E2-CF-01..07): this in-suite H5 run is not that release. Owner: Codex 01a187fc.
4. **ROOT disposition of the owner-adopted payloads** (ROOT_METHOD_ADOPTION_20261106.json rule 1:
   'original undefined M5 labels remain UNKNOWN ... do not report original M5 number KILLED'):
   the 27 M5-ADOPTED RUN rows M5-04, M5-17, M5-28..M5-33, M5-35..M5-40, M5-45..M5-53 and
   M5-64..M5-67 report a kill under the original M5 number of a payload the task owner adopted in
   a test docstring (the plan names the label without a payload); the role rows M5-54-E13 and
   M5-55-E13 carry E13 adoptions. Open ROOT decision. If ROOT applies rule 1, each becomes an
   UNKNOWN row plus a separately named NEW row that keeps its payload and kill. Owner: ROOT
   Codex 01a187fc.
5. **IN_SUITE credit** (78 rows): the H5 run proves that each named tests/hardening mutation test
   exists (AST) and is collected under the project config; the kill itself is that test's run
   through its H1-H4 helper (any scenario AssertionError, no after-baseline). The hsuites area ran
   every in-suite node of its rows GREEN on legs A and B at 152b692d9; the authoritative run is the
   train-3 gate. Owner: P5 gate.
6. **Harness**: the child runs are now pinned to the project config and a short basetemp. The
   H5 twins that worked around the old runner stay the killing nodes of SI6R-M19 (it covers the
   positions-only half; the in-tree node the equity half) and GATE-SI5-13 (abstract address);
   moving them back to in-tree nodes is optional. Owner: P5.
7. **Gate isolation** (tests/hardening/h5 runs inside every full gate, about 660 child pytest runs,
   about 30 min per x86 leg): test_protect_kills.py::test_importing_the_guard_loads_no_trader_risk_module
   reloads trader modules in the gate process, and
   test_protect_kills.py::test_emergency_mode_opens_no_database_while_it_runs installs a permanent
   audit hook (it only records). Both are kept; an isolation problem in the full gate is to be
   traced to them first. Owner: P5 gate.
8. **Source identity**: the linux_gate summary shows head 'unknown' in a linked worktree; this table
   records the commit, tree and tracked-file count next to each leg log (the snapshot adds the
   worktree's .git file). scripts/linux_gate.py is not changed here. Owner: P5 gate script.
9. **GATE-HSI7**: the 56 SI6-SI8 rows are informative and not run by P5 H5; SI8-01..13 are in-suite
   in tests/safebox/approve/test_mutations.py, which the catalogue's IN_SUITE kind cannot name
   (it accepts tests/hardening/ only). Owner: si-design HSI7.
10. **No target**: E16-PHRASE-CASE-INSENSITIVE (the typed phrase was removed by the user's
    amendment, PLAN.md:2093) and E17-CSRF-REMOVED (no core portal until Phase 17; owner Phase 17).
11. **Plan-named task mutations without a number and without an H5 row** (H5's own line,
    PLAN.md:1816, names the M5 rows, F-01..F-07 and H1-H4 only, so these are traceability items):
    E4 'the audit trigger removed', 'synchronous NORMAL on core.db'; E5 'fsync skipped', 'replay
    applied twice changes state', 'an entry allowed to fall back'; E7 'keep-alive reused for a
    write', 'CONNECT classed INDETERMINATE', 'the allow-list check after I/O' ('a default write
    target present' has the H3-M08 rows); E11 'the manual lock ignored'; E18 'LIVE accepted', 'the
    peer check removed', 'a free-text field driving the side'; E19 'the golden changed by a
    reordering'. No kill is claimed for them here. Owner: P5 (Codex 01a187fc).
12. **Multi-node rows**: a RUN row with several designated nodes is KILLED when at least one fails
    by assertion in its call phase and the others pass or fail the same way (runner.py), so the
    per-node verdict is not recorded. This matters for E12-ADOPTED-RC-FT09 (the RC-FT09 test and
    the stall-half test; one mutant removes both closes) and M5-60 (peer-matrix test and peer_may
    test). Owner: P5 (reviewer to confirm).
13. **Second roles** carried by other rows, not separate rows: the E11 roles of M5-10 and M5-17, the
    E19 re-run of M5-03/M5-06 (PLAN.md:1763), the E15 roles of M5-70..M5-78 (as the exec area
    filed them). Owner: P5.
14. **ROOT method adoption** (.cache/hardening/h5/ROOT_METHOD_ADOPTION_20261106.json): the
    catalogue/source-coverage review, the inventory reconciliation it names (325 vs 349) and the
    final integrated review are PENDING with ROOT; nothing here is pre-accepted. Owner: ROOT Codex
    01a187fc.
15. **Phase acceptance**: all kill credit here is component evidence on x86_64 Docker. The P5
    authoritative gate (x86 and router), the V verifier and the user's acceptance remain.
