# P5 H5 mutation round: the H5 table

Identity note (Claude, 715ff13e5): the E12-adopted RC-FT09 row is filed as NEW-E12-CF-01, group E12-NEW, per Root's H5-M534-ORIGINAL-UNKNOWN-01 remedy; identity only (module, anchor, replacement, killing nodes unchanged), no rerun. The 440401a3e version of this table is kept as H5-TABLE-440401a3e.md.

Train-5 repair note (Claude, 90f1b3b44): source branch claude/p5-train5-harness-repair at 90f1b3b44, on
train 5 origin/claude/train-20261106e 98dcccc50 (train 4 + Codex PR92, PR94, PR101, PR95, PR127,
PR130, PR100, PR103). Tests only (no src change). Rows changed or added here:
- NEW-E11-CF-03 (PR130), E9R-U9 and M5-54 (PR103): anchors re-derived on the train-5 source
  (each exactly once; fault, replacement meaning and killing nodes unchanged).
- NEW-E11-CF-06 (ExecEngine._stored's cap clause): predicted SURVIVED on its former killer
  (PR101 added a second K3 cap check at the TX1 boundary of _submit); re-designated to the new
  tests/hardening/h5/test_clock_cap_kills.py slice test (the only cap check of a later TWAP slice).
- NEW-E11-CF-06b (new RUN row): the TX1-boundary cap clause, killed by the second new test of
  test_clock_cap_kills.py (no existing test reaches that clause with a value above the cap).
- Synced to the rows JSON without a re-run: the killing nodes c6c0fd478 re-designated (M5-04,
  M5-07, NEW-E11-CF-05, NEW-E11-CF-16; NEW-E11-CF-03 was re-run here) and NEW-E12-CF-01's
  group/fault (identity note above). The c6c0fd478 version of this table is kept as
  H5-TABLE-c6c0fd478.md.
Train-5 runs (x86_64 Docker, focused; no router, no full gate):
- Leg A (p5-train5-harness-repair-A): GREEN, `1926 passed in 979.83s (0:16:19)`; source commit
  90f1b3b448fa52d7f32b2afecdc00e7cce01e073, tree 8d31d34d708ffc3485bffa55d2a2bf348fe0d948 (2174
  tracked files; snapshot 2176); log C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/train5-harness-repair-90f1b3b44/legA-90f1b3b44.log
  (sha256 b14326b7030393a62062759592b75f95643cc3884f5db7b041351750b6199235).
- Leg B (p5-train5-harness-repair-B): GREEN, `1926 passed in 976.40s (0:16:16)`; same source;
  log .../train5-harness-repair-90f1b3b44/legB-90f1b3b44.log
  (sha256 fdaec0a95141357cfbf89084cb7f3595de09bd29b3441584b68b6840dcb9eacf).
- Scope of both legs: tests/hardening/h1, tests/hardening/h2,
  tests/hardening/h3/test_tripwire_mutations.py, tests/hardening/h4/test_drift_mutations.py,
  tests/unit/service/test_app.py, tests/architecture, tests/hardening/h5/test_clock_cap_kills.py,
  test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target (all 221 RUN
  rows) and the kill rounds of NEW-E11-CF-03, E9R-U9, M5-54, NEW-E11-CF-06 and NEW-E11-CF-06b
  (each KILLED on both legs). The other 216 RUN rows were not re-run on train 5 (their anchors
  were re-checked exactly once; their KILLED is the earlier evidence below).

Source: branch claude/p5-h5-mutation-round at 440401a3e642 (commit 440401a3e6428ea8450a5db88dd477bcac185a77, tree 9cc53771fdba1b269e0ece6480c86474e4cf9f93;
2156 tracked files). It is 12b3d1caf (the assembled H5 round: harness
6426aeee0 on train-3 4bdc6ba4b plus the five area branches) with the fixes of the independent
review RV-H5-A-12b3d1caf (ACCEPT_WITH_FIXES) applied in tests/hardening/h5 only.
Owner document: .cache/p5-design/PLAN.md H5 (PLAN.md:1815-1817) and the kill rules of the E2
clarification (PLAN.md:1179), applied by tests/hardening/h5/runner.py to every RUN row (and only
to RUN rows: IN_SUITE, UNKNOWN and EQUIVALENT rows are checked as the result legend says).
Catalogue: tests/hardening/h5/rows/*.json (one row per line below).

## Runs (x86_64 Docker, tests/hardening/h5 only; no router, no full gate)

- Leg A (RVFIX-H5-A-440401a3e): `752 passed in 1643.12s (0:27:23)`; source commit 440401a3e6428ea8450a5db88dd477bcac185a77, tree 9cc53771fdba1b269e0ece6480c86474e4cf9f93; snapshot 2158 files (2156 tracked + the linked worktree's .git file + the git-ignored .claude/settings.local.json); log C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/review-fix-440401a3e/review-fix-run2-legA-440401a3e.log (sha256 ef57ae471e97f7ea32337c63af3dc9b07663ae59fd84827022901e0e4041188a)
- Leg B (RVFIX-H5-B-440401a3e): `752 passed in 1712.34s (0:28:32)`; source commit 440401a3e6428ea8450a5db88dd477bcac185a77, tree 9cc53771fdba1b269e0ece6480c86474e4cf9f93; snapshot 2158 files (2156 tracked + the linked worktree's .git file + the git-ignored .claude/settings.local.json); log C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/review-fix-440401a3e/review-fix-run3-legB-440401a3e.log (sha256 d3b0af6bf3aeba8fe8d82cf4d33565298bfee42361a2fe1548e5b11e56290cf6)
- Run 1 of the review fixes (RVFIX-H5-A1-d33c03472, focused leg A at d33c03472, the row alone with every changed row): RED, `9 failed, 413 passed in 120.64s`: nine BASELINE_RED with VOLUME_NOT_LOCAL_DISK from that commit's short child basetemp on the /tmp overlay (fixed in 440401a3e); log C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/review-fix-440401a3e/review-fix-run1-legA-d33c03472.log (sha256 50d9ff784f2602b0af76822dd3c1802c06e28ac4d71e1dc37d928ec1a8d599de). Source identities of every run: .cache/hardening/h5/review-fix-440401a3e/SOURCE.json.
- Independent review RV-H5-A-12b3d1caf's leg A at 12b3d1caf: RED, `1 failed, 728 passed in 1807.23s` (NEW-M5-16-CF01, now NEW-E11-CF-09, BASELINE_RED DB_WRITE_FAILED on unmutated code); evidence C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/review-RV-H5-A-12b3d1caf/ (pytest-A.log af6368524b0e7032154a8646e1dbca1c66c5b6862215720b0d359d92cccf17d8, summary.json 83a74a8f2b4d15db96af86a7a0bb818e8fb7abea89d459f430c1046cc67508b4, rv-legA.log de5ded8615681956599b3acee21ce27573516e1c36c5d6c1c1549316f7eee47f).
- The author's legs at 12b3d1caf (before the review): A `729 passed in 1759.37s`, B `729 passed in 1782.03s` (assembly-legA-1-12b3d1caf.log, assembly-legB-2-12b3d1caf.log); that table is kept as H5-TABLE-12b3d1caf.md.
- Survivors and zero-credit rows found and fixed in tests during the area runs before 12b3d1caf: exec 11 (10 E14R survivors + M5-85 zero credit on its name-matched test), recon 8, gate 1 (GATE-SI5-13), protect 12 survivors + 2 ZERO_CREDIT + 1 harness BASELINE_RED, hsuites 1 SURVIVED (H3-M08-COMPUTED) + 2 non-assertion in-suite kills (H3-M06, H3-M20) given assertion kills.

## Counts

- Rows: 408 (RUN 221, IN_SUITE 78, UNKNOWN 108, EQUIVALENT 1).
- Results: EQUIVALENT 1, IN_SUITE 78, KILLED 221, UNKNOWN 58, UNKNOWN+NEW 50.
- Rows by fragment: assembly 8, exec 93, gate 123, h1 1, hsuites 75, m5 2, protect 60, recon 46.
- M5-01..M5-94: 95 rows (M5-91 is split into M5-91a and M5-91b), each exactly once: RUN 48 (21 plan-defined payloads, group M5; 27 owner-adopted payloads of labels the plan names without one, group M5-ADOPTED), IN_SUITE 1, UNKNOWN 46.
  - Plan-defined M5 RUN: M5-88, M5-89, M5-07, M5-08, M5-85, M5-27, M5-70, M5-74, M5-75, M5-78, M5-91a, M5-91b, M5-93, M5-94, M5-92, M5-13, M5-81, M5-60, M5-84, M5-54, M5-55.
  - Owner-adopted M5 RUN (ROOT disposition open): M5-04, M5-28, M5-29, M5-30, M5-32, M5-33, M5-35, M5-36, M5-37, M5-38, M5-39, M5-40, M5-64, M5-65, M5-66, M5-67, M5-17, M5-31, M5-45, M5-46, M5-47, M5-48, M5-49, M5-50, M5-51, M5-52, M5-53.
- Role rows (not M5 labels themselves): M5-E14-CLOSE (RUN, E14), M5-54-E13 (RUN, M5-ADOPTED), M5-55-E13 (RUN, M5-ADOPTED), M5-31-E3 (UNKNOWN, M5), M5-45-E3 (UNKNOWN, M5), M5-46-E3 (UNKNOWN, M5), M5-47-E3 (UNKNOWN, M5); NEW-E12-CF-01 carries the E12 owner's RC-FT09 payload formerly filed as M5-34.
- F-01..F-07: 7 RUN rows (KILLED).
- H1-H4 mutations: 75 rows, all new mutations of the P5 hardening tasks (H1 16, H2 12, H3 35, H4 12): the '>= 25 new' requirement holds (75 >= 25). H3-G3 is a regression assertion with no mutant and has no row.
- SI5 gate rows: 38 plan rows GATE-SI5-01..38 (si-design PLAN.md SI5 Mutations), each exactly once, plus 16 SI5 component NEW faults and 13 H1-fix reversion rows.
- NEW contract faults: 52 (all RUN), task-based ids: E1-NEW 4, E11-NEW 17 (NEW-E11-CF-01..16 and NEW-E11-CF-06b), E12-NEW 1, E13-NEW 4, E15-NEW 5, E16-NEW 7, E2-NEW 7, E3-NEW 4, E5-NEW 3.
- UNKNOWN rows: 108; 50 with their NEW coverage, 56 informative GATE-HSI7 rows (owner si-design HSI7), 2 with no target (E16-PHRASE-CASE-INSENSITIVE, E17-CSRF-REMOVED).
- EQUIVALENT rows: E16R-L3 (payload kept for review; never run or credited).

## Open items and owners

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
  The other 8 RUN rows of run 1 (NEW-E5-CF-01, NEW-E12-CF-01, M5-54-E13, M5-13 and the
  root-pin-free GATE-SI5-02/13/17 and SI6R-M19) were KILLED there, and every harness self-test,
  the new ones included, passed. Then both legs ran whole at 440401a3e (Runs
  above). The in-tree tests themselves keep their 500 ms
  budget; their own load flakes in the full gate (train-1 run-0002, train-3 run-0002) stay with
  the E4/E11 test owners (P5).
- **HIGH, M5-34.** M5-34 is the UNKNOWN row again (E2 clarification PLAN.md:1167-1170), with the
  former role row M5-34-E2 folded in; the E12 owner's RC-FT09 payload (anchor, replacement and
  both killing nodes unchanged) is filed as NEW-E12-CF-01. M5 counts: RUN 48, UNKNOWN 46,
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
   note), M5-13 (now the adopted set fragment), NEW-E5-CF-01 (replaced payload), NEW-E12-CF-01
   (filed from M5-34, payload unchanged), M5-54-E13 (new), E16R-L3 (EQUIVALENT), and the seven
   patient-twin killing nodes (after c6c0fd478 and train 5 only NEW-E11-CF-09 keeps a twin); on train 5 also NEW-E11-CF-06 (re-designated), NEW-E11-CF-06b (new) and the re-derived anchors of NEW-E11-CF-03, E9R-U9 and M5-54. Owner: P5 owner Codex 01a187fc.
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
    per-node verdict is not recorded. This matters for NEW-E12-CF-01 (the RC-FT09 test and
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

## The table

Result: KILLED = the RUN row's round said KILLED on every leg listed above (GREEN baseline
before and after, exact applied marker, call-phase AssertionError/Failed/DID NOT RAISE, target
bytes unchanged); 'owner-adopted payload; ROOT disposition open' marks a kill of a payload the
plan does not define (group M5-ADOPTED or E12-ADOPTED); IN_SUITE = the named tests/hardening
mutation test exists and is collected (it applies and kills the mutant itself, under its H1-H4
helper's rules); UNKNOWN+NEW = no retained payload, covered by the named explicitly NEW fault(s)
(never claimed equivalent); EQUIVALENT = a payload no test can kill under the target's type
contract (never credited); SURVIVED-open / ZERO_CREDIT-open / RED-open = not killed.


### rows/assembly.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| M5-34 | M5 | E2 and E12 test-strategy label without a retained payload (PLAN.md:1167 and 1533) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07, E12 payload filed separately as NEW-E12-CF-01) |
| NEW-E12-CF-01 | E12-NEW | an algo REJECTED at trigger or a TRIGGERING stall is not closed (RC-FT09; NEW current E12 contract fault, the E12 owner's adopted payload under its own id, never M5-34) | RUN | tests/unit/execution/test_protection.py::test_rc_ft09_algo_rejected_at_trigger_is_closed_reduce_only; tests/unit/execution/test_protection_closes.py::test_triggering_stall_escalates_to_the_close | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-26 | M5 | test-strategy row not retained (no plan task names M5-26) | UNKNOWN | - | UNKNOWN+NEW (NEW-E5-CF-01) |
| M5-82 | M5 | test-strategy row not retained (no plan task names M5-82) | UNKNOWN | - | UNKNOWN+NEW (NEW-E5-CF-02) |
| M5-86 | M5 | test-strategy row not retained (no plan task names M5-86) | UNKNOWN | - | UNKNOWN+NEW (NEW-E5-CF-03) |
| NEW-E5-CF-01 | E5-NEW | VolatileJournal reserves and claims a record that is not a safety exit: both safety checks (reserve and claim_sent) dropped (breaks PLAN.md:1280 'then VolatileJournal (reduce-only and protective only)') | RUN | tests/hardening/h5/test_assembly_kills.py::test_the_volatile_sink_holds_safety_exits_only | KILLED |
| NEW-E5-CF-02 | E5-NEW | the state directory accepts an emergency file whose mode is not 0600 (breaks PLAN.md:1282 'Emergency configuration slots A/B: ...; mode 0600' and 392 'mode 0600 under core 0700') | RUN | tests/unit/execution/test_emergency_config.py::test_wrong_mode_or_link_does_not_become_a_torn_slot_waiver | KILLED |
| NEW-E5-CF-03 | E5-NEW | the emergency state directory is accepted when its mode is not 0700 (breaks PLAN.md:392 'mode 0600 under core 0700') | RUN | tests/unit/execution/test_ejournal.py::test_unsafe_file_or_directory_refuses_without_following_or_blocking[directory_mode] | KILLED |

### rows/exec.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| M5-88 | M5 | NOT_SENT is inserted before an existing member rather than appended. (PLAN.md:1094) | RUN | tests/unit/exchange_core/test_outcomes.py::test_the_seven_classes_of_the_table_in_order | KILLED |
| M5-89 | M5 | The write response path delegates to the actual read entry point. (PLAN.md:1095) | RUN | tests/unit/execution/test_write_outcome.py::test_write_mapping_is_immutable_and_never_calls_read_classifier | KILLED |
| E1-KNOWN-RANDOM-CID | E1-NEW | Fresh OS entropy replaces a canonical suffix; sole prescribed random-code fault, never production code. (PLAN.md:1096) | RUN | tests/unit/execution/test_ids.py::test_literal_golden_vectors_match_the_independent_codec_and_wire_form | KILLED |
| NEW-E1-CF-01-BOOK-HASH-DOMAIN | E1-NEW | Visible book letters conceal a collapsed LIVE-only CID digest domain. (PLAN.md:1097) | RUN | tests/unit/execution/test_oms_properties.py::test_cross_book_client_ids_have_distinct_full_ids_and_digest_suffixes | KILLED |
| NEW-E1-CF-02-SCOPE-ACCOUNT-SEGMENT | E1-NEW | After-validator admits a typed scope attached to another venue account. (PLAN.md:1098) | RUN | tests/unit/execution/test_venue_models.py::test_scope_never_coerces_or_mixes_an_account_with_another_segment | KILLED |
| NEW-E1-CF-03-STRICT-DECIMAL-QUANTITY | E1-NEW | One quantity field overrides strict Decimal handling; no global schema/default changes. (PLAN.md:1099) | RUN | tests/unit/execution/test_venue_models.py::test_order_money_never_coerces_a_number_or_accepts_nonfinite_quantity | KILLED |
| NEW-E1-CF-04-UNTRUSTED-SNAPSHOT | E1-NEW | Untrusted rejection/unknown results can carry native facts. (PLAN.md:1100) | RUN | tests/unit/execution/test_venue_models.py::test_only_an_accepted_result_can_carry_native_facts | KILLED |
| E2-KNOWN-GTX-AS-GTD | E2-NEW | A supported GTX resting entry is silently emitted as GTD instead of retaining GTX with explicit Guard TTL. (PLAN.md:1171) | RUN | tests/unit/execution/test_plan.py::test_post_only_is_never_coerced_to_gtd | KILLED |
| NEW-E2-CF-01-TERMINAL-REGRESSION | E2-NEW | Matching later native NEW evidence with cumulative0 regresses a previously CANCELED or EXPIRED normal order whose cumulative quantity is also0. (PLAN.md:1172) | RUN | tests/unit/execution/test_order_table.py::test_native_zero_fill_terminal_is_not_reopened_by_new_zero_fill | KILLED |
| NEW-E2-CF-02-CUMULATIVE-DECREASE | E2-NEW | A later native observation overwrites confirmed cumulative quantity2 with lower1. (PLAN.md:1173) | RUN | tests/unit/execution/test_order_table.py::test_fresh_native_partial_query_cannot_lower_cumulative_two_to_one | KILLED |
| NEW-E2-CF-03-EQUAL-TIME-Q-S-PRECEDENCE | E2-NEW | At equal actual native exchange time, lower-priority STREAM contradicts and supersedes the already accepted QUERY state. (PLAN.md:1174) | RUN | tests/unit/execution/test_order_table.py::test_q_r_s_priority_applies_at_equal_native_order_time | KILLED |
| NEW-E2-CF-04-UNKNOWN-ENUM-AS-ACKED | E2-NEW | An actual unknown native enum is adopted as ACKED/normal accepted state instead of UNKNOWN. (PLAN.md:1175) | RUN | tests/unit/execution/test_order_table.py::test_o15_unknown_native_enum_is_unknown_not_success | KILLED |
| NEW-E2-CF-05-ABSENCE-MISSING-CROSSCHECK | E2-NEW | UNKNOWN becomes ABSENT despite a required allOrders cross-check still containing the same native client/order identity. (PLAN.md:1176) | RUN | tests/unit/execution/test_order_table.py::test_matching_own_all_orders_row_refutes_an_otherwise_complete_absence | KILLED |
| NEW-E2-CF-06-APPROVED-BODY-REWRITE | E2-NEW | A permitted intent transition rewrites the already APPROVED immutable payload, such as approved quantity, from a later supplied body. (PLAN.md:1177) | RUN | tests/unit/execution/test_intent_table.py::test_approved_and_dispatched_never_accept_a_revised_payload | KILLED |
| NEW-E2-CF-07-DUPLICATE-DISPATCH-AUTHORIZATION | E2-NEW | A second non-idempotent dispatch authorization/send effect is admitted for the exact same native DispatchKey, including its slice and attempt. (PLAN.md:1178) | RUN | tests/unit/execution/test_intent_table.py::test_received_approval_is_native_and_dispatched_once_after_tx1 | KILLED |
| M5-14 | M5 | E1 test-strategy slot without a retained payload (PLAN.md:1077) | UNKNOWN | - | UNKNOWN+NEW (NEW-E1-CF-01..04) |
| M5-15 | M5 | E1 test-strategy slot without a retained payload (PLAN.md:1077) | UNKNOWN | - | UNKNOWN+NEW (NEW-E1-CF-01..04) |
| M5-21 | M5 | E1 test-strategy slot without a retained payload (PLAN.md:1077) | UNKNOWN | - | UNKNOWN+NEW (NEW-E1-CF-01..04) |
| M5-87 | M5 | E1 test-strategy slot without a retained payload (PLAN.md:1077) | UNKNOWN | - | UNKNOWN+NEW (NEW-E1-CF-01..04) |
| M5-10 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-18 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-22 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-23 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-24 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-25 | M5 | E2 test-strategy slot without a retained payload (PLAN.md:1167) | UNKNOWN | - | UNKNOWN+NEW (E2-KNOWN-GTX-AS-GTD, NEW-E2-CF-01..07) |
| M5-07 | M5 | UNIQUE dispatch key dropped (PLAN.md:1262) | RUN | tests/unit/store/test_e4_journal.py::test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate | KILLED (killing node re-designated by c6c0fd478; that commit's evidence, not re-run here) |
| M5-08 | M5 | CAS replaced by a blind update (PLAN.md:1262) | RUN | tests/unit/store/test_e4_repositories.py::test_cas_loser_cannot_overwrite_or_leave_audit | KILLED |
| M5-85 | M5 | audit written after the effect (PLAN.md:1247) | RUN | tests/hardening/h5/test_exec_kills.py::test_m5_85_the_audit_row_precedes_its_effect_row | KILLED |
| M5-27 | M5 | avgPrice read from the place response (PLAN.md:1405) | RUN | tests/unit/adapters/binance/test_trade_face.py::test_m5_27_accepted_write_reply_never_becomes_a_fill_snapshot | KILLED |
| M5-70 | M5 | fill on touch (PLAN.md:1463) | RUN | tests/unit/sim/test_venue_core.py::test_resting_limit_has_no_touch_fill_and_shared_update_quantity_budget | KILLED |
| M5-74 | M5 | IOC remainder kept (PLAN.md:1463) | RUN | tests/unit/sim/test_venue_core.py::test_ioc_remainder_never_survives_later_book | KILLED |
| M5-75 | M5 | crossing GTX accepted (PLAN.md:1463) | RUN | tests/unit/sim/test_venue_core.py::test_crossing_gtx_rejected_even_on_touch | KILLED |
| M5-78 | M5 | reduce-only flip (PLAN.md:1463) | RUN | tests/unit/sim/test_venue_core.py::test_reduce_only_closes_without_flipping_and_wrong_side_expires | KILLED |
| M5-04 | M5-ADOPTED | resume after this instance's first submit settles or reports a row of this instance still in flight (PLAN.md:801) | RUN | tests/unit/execution/test_crash_points.py::test_resume_is_refused_while_a_row_of_this_instance_is_in_flight | KILLED (owner-adopted payload; ROOT disposition open; killing node re-designated by c6c0fd478; that commit's evidence, not re-run here) |
| M5-91a | M5 | cap not applied (exec_plan BUY price drops the cap) (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_cap_binds_a_stale_reference_and_refuses_a_market_beyond_it | KILLED |
| M5-91b | M5 | cap not applied (tools.check_entry_cap skips the cap) (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_check_entry_cap_refuses_a_request_priced_beyond_its_cap | KILLED |
| M5-93 | M5 | failover resends on the backup connection (SENT read as NEVER_SENT) (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_failover_resolves_by_query_with_exactly_one_order | KILLED |
| M5-94 | M5 | GTX coerced (planned as a taker IOC) (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_gtx_would_take_is_a_terminal_no_fill_and_never_a_taker | KILLED |
| M5-E14-CLOSE | E14 | the cap applied to an emergency close (cap_applies for every order) (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_thin_book_entry_fills_at_or_below_the_cap_while_the_emergency_close_completes | KILLED |
| M5-92 | M5 | TWAP crash re-sends a slice: TwapRunner.run ignores the restored rows (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_twap_crash_at_cp_t_never_resends_or_reslices | KILLED |
| E14R-R01 | E14R | cap_applies ignores reduce_only (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r01_a_reduce_only_primary_entry_is_never_capped | KILLED |
| E14R-R02 | E14R | cap_applies ignores the PRIMARY purpose (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r02_an_order_of_another_purpose_is_never_capped | KILLED |
| E14R-R03 | E14R | check_entry_cap leaves FOK uncapped (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r03_a_fok_entry_priced_beyond_its_cap_is_refused | KILLED |
| E14R-R04 | E14R | check_entry_cap SELL side skips the cap and best-opposite terms (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r04_a_sell_entry_beyond_its_cap_is_refused | KILLED |
| E14R-R06 | E14R | check_entry_cap BUY drops the PERCENT_PRICE/marketTakeBound upper band (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r06_a_buy_entry_above_the_price_band_is_refused | KILLED |
| E14R-R07 | E14R | entry_result reads a REJECTED order with a fill as NO_FILL (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r07_a_rejected_entry_with_a_fill_is_unresolved | KILLED |
| E14R-R08 | E14R | entry_result gives every resting TIF the GTX TTL (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r08_only_a_resting_gtx_carries_the_ttl_cancel | KILLED |
| E14R-R10 | E14R | plan_twap trigger boundary < instead of <= (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r10_an_approval_equal_to_the_trigger_share_is_sent_whole | KILLED |
| E14R-R15 | E14R | restore_twap counts rows of every purpose (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r15_restore_twap_counts_only_this_intents_primary_rows | KILLED |
| E14R-R12 | E14R | _settle loses the NOT_SENT branch: an unsent slice is counted as sent (PLAN.md:1596) | RUN | tests/unit/execution/test_execution_tools.py::test_twap_not_sent_slice_releases_its_share_and_the_rest_continue | KILLED |
| E14R-R17 | E14R | the slice shaper skips check_entry_cap (a slice priced beyond its cap is stored) (PLAN.md:1596) | RUN | tests/hardening/h5/test_exec_kills.py::test_e14r_r17_a_slice_priced_beyond_its_cap_is_refused_by_the_shaper | KILLED |
| NEW-E11-CF-01 | E11-NEW | after a 418 the PROTECT lane still admits orders (the ban check comes after the PROTECT bypass) (breaks PLAN.md:1487) | RUN | tests/unit/execution/test_rate_governor.py::test_429_protects_only_and_418_stops_everything | KILLED |
| NEW-E11-CF-02 | E11-NEW | the venue's ORDER-COUNT header is ignored (only local charges count against the order cap) (breaks PLAN.md:1487) | RUN | tests/unit/execution/test_rate_governor.py::test_exchange_order_counter_is_bounded_and_expires | KILLED |
| NEW-E11-CF-03 | E11-NEW | the restart scan leaves a CREATED (CP-1) entry row unsettled: no NOT_SENT, its reservation never released (breaks PLAN.md:801) | RUN | tests/unit/execution/test_crash_points.py::test_crash_at_every_journal_state_restarts_without_a_duplicate_or_a_lost_reservation | KILLED (train 5, this repair) |
| NEW-E11-CF-04 | E11-NEW | an order-cap refusal keeps the request's weight admission (no rollback of the weight pool) (breaks PLAN.md:1487) | RUN | tests/unit/execution/test_rate_governor.py::test_order_cap_rolls_back_weight_admission | KILLED |
| NEW-E11-CF-05 | E11-NEW | the restart scan forgets an in-flight SENT entry row: no UNKNOWN_OUTCOME with its cid for reconciliation (breaks PLAN.md:801) | RUN | tests/unit/execution/test_crash_points.py::test_crash_at_every_journal_state_restarts_without_a_duplicate_or_a_lost_reservation | KILLED (killing node re-designated by c6c0fd478; that commit's evidence, not re-run here) |
| NEW-E11-CF-06 | E11-NEW | K3 lets an entry be stored while the clock uncertainty exceeds its bounded cap (breaks PLAN.md:820) | RUN | tests/hardening/h5/test_clock_cap_kills.py::test_new_e11_cf_06_a_later_slice_above_the_clock_cap_is_refused_and_never_stored | KILLED (train 5, this repair) |
| NEW-E11-CF-06b | E11-NEW | K3 at the synchronous TX1 boundary lets an entry reach TX1 although its clock uncertainty rose above the bounded cap after the stored-request step (breaks PLAN.md:820) | RUN | tests/hardening/h5/test_clock_cap_kills.py::test_new_e11_cf_06b_a_clock_cap_crossed_while_planning_is_refused_at_tx1 | KILLED (train 5, this repair) |
| NEW-E11-CF-07 | E11-NEW | the H5-02 RiskGate recheck is skipped: the intake's first answer is dispatched as it was (breaks PLAN.md:1485) | RUN | tests/unit/execution/test_engine_preconditions.py::test_an_answered_intent_is_rechecked_and_dispatched_when_nothing_moved; tests/unit/execution/test_engine_preconditions.py::test_a_recheck_that_refuses_ends_before_tx1_with_its_code | KILLED |
| NEW-E11-CF-08 | E11-NEW | an approval other than the one the recheck answered reaches TX1 (approval-hash binding dropped) (breaks PLAN.md:1485) | RUN | tests/unit/execution/test_engine_preconditions.py::test_only_the_rechecked_approval_may_reach_tx1 | KILLED |
| NEW-E11-CF-09 | E11-NEW | an UNKNOWN_OUTCOME report drops the client id reconciliation must look up (breaks PLAN.md:1479) | RUN | tests/hardening/h5/test_patient_kills.py::test_patient_indeterminate_answer_stays_unknown_with_the_cid | KILLED |
| NEW-E11-CF-10 | E11-NEW | a second entry of the owner's own origin passes intake (one-way POSITION_CONFLICT dropped) (breaks PLAN.md:1484) | RUN | tests/unit/execution/test_intake.py::test_ownership_and_second_entry_refusals_precede_risk | KILLED |
| NEW-E11-CF-11 | E11-NEW | a MANUAL intent of any action passes on an AI-owned symbol (POSITION_CONFLICT dropped) (breaks PLAN.md:1490) | RUN | tests/unit/execution/test_intake.py::test_ownership_and_second_entry_refusals_precede_risk | KILLED |
| NEW-E11-CF-12 | E11-NEW | the same ti_ with a changed payload replays the first answer instead of DUPLICATE_INTENT (breaks PLAN.md:803) | RUN | tests/unit/execution/test_intake.py::test_same_intent_id_with_changed_payload_is_refused_without_reevaluation | KILLED |
| NEW-E11-CF-13 | E11-NEW | a refunded never-sent CORE_REDUCE admission keeps its weight in the 300/min CORE_REDUCE lane (breaks PLAN.md:2254) | RUN | tests/unit/execution/test_rate_governor.py::test_core_reduce_refuses_locally_above_its_frozen_cap_and_is_retryable | KILLED |
| NEW-E11-CF-14 | E11-NEW | a re-armed timer's stale earlier deadline still fires (stale heap entry taken as live) (breaks the Timers contract stated in src/trader/bus/timers.py, 'arming it again replaces the earlier deadline', and its contract test; PLAN.md:340 and 449 name the one deadline heap but state no re-arm rule) | RUN | tests/unit/bus/test_timers.py::test_rearm_replaces_and_cancel_disarms_without_an_early_or_stale_fire | KILLED |
| NEW-E11-CF-15 | E11-NEW | a deadline equal to the clock is not due (every timer fires one poll late) (breaks the Timers contract: a Due is 'one timer that reached its deadline', and the contract test pops a timer at exactly its deadline; PLAN.md:340 and 449 name the heap but state no boundary) | RUN | tests/unit/bus/test_timers.py::test_due_timers_come_out_in_deadline_then_arm_order_exactly_once | KILLED |
| NEW-E11-CF-16 | E11-NEW | the outbox cursor is acknowledged before the consumer commits (a failed consumer loses the event) (breaks PLAN.md:1489) | RUN | tests/unit/bus/test_outbox.py::test_consumer_failure_stops_before_ack_and_later_events | KILLED (killing node re-designated by c6c0fd478; that commit's evidence, not re-run here) |
| NEW-E15-CF-01 | E15-NEW | a missing or stale measured REST RTT falls back to zero latency (breaks PLAN.md:967) | RUN | tests/unit/paper/test_wire.py::test_rtt_is_actual_per_host_median_and_missing_stale_never_become_zero | KILLED |
| NEW-E15-CF-02 | E15-NEW | PaperVenue accepts and executes a LIVE-enveloped request (breaks PLAN.md:1620) | RUN | tests/unit/paper/test_venue.py::test_live_envelope_or_live_scope_never_reaches_the_paper_core | KILLED |
| NEW-E15-CF-03 | E15-NEW | a paper reply produced exactly at the caller's deadline is returned as ACCEPTED instead of a lost reply (breaks the PaperVenue contract: its local clock refuses at monotonic >= deadline and its contract test's reply-at-deadline case expects INDETERMINATE; plan basis PLAN.md:956 same ports as LIVE and 2177 'no answer within exec.gate.write_timeout_ms' INDETERMINATE; PLAN.md:985 states no boundary) | RUN | tests/unit/paper/test_venue.py::test_reply_at_or_after_the_deadline_is_indeterminate_after_its_commit | KILLED |
| NEW-E15-CF-04 | E15-NEW | a changed request under a dispatch identity that already has a durable paper outcome is answered as its duplicate (breaks PLAN.md:795) | RUN | tests/unit/paper/test_venue.py::test_changed_input_cannot_reuse_dispatch_identity_or_repeat_execution | KILLED |
| NEW-E15-CF-05 | E15-NEW | the paper latency uses the fapi RTT for every host (dapi's own measurement ignored) (breaks PLAN.md:967) | RUN | tests/unit/paper/test_wire.py::test_rtt_is_actual_per_host_median_and_missing_stale_never_become_zero | KILLED |
| M5-02 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-02) |
| M5-03 | M5 | E11 and E19 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-03) |
| M5-05 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-04) |
| M5-06 | M5 | E11 and E19 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-05) |
| M5-09 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-06) |
| M5-11 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-07) |
| M5-12 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-08) |
| M5-16 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-09) |
| M5-19 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-10) |
| M5-20 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-11) |
| M5-68 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-12) |
| M5-69 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-13) |
| M5-79 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-14) |
| M5-80 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-15) |
| M5-90 | M5 | E11 test-strategy slot without a retained payload (PLAN.md:1504) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-16) |
| M5-71 | M5 | E15 test-strategy slot without a retained payload (PLAN.md:1623) | UNKNOWN | - | UNKNOWN+NEW (NEW-E15-CF-01) |
| M5-72 | M5 | E15 test-strategy slot without a retained payload (PLAN.md:1623) | UNKNOWN | - | UNKNOWN+NEW (NEW-E15-CF-02) |
| M5-73 | M5 | E15 test-strategy slot without a retained payload (PLAN.md:1623) | UNKNOWN | - | UNKNOWN+NEW (NEW-E15-CF-03) |
| M5-76 | M5 | E15 test-strategy slot without a retained payload (PLAN.md:1623) | UNKNOWN | - | UNKNOWN+NEW (NEW-E15-CF-04) |
| M5-77 | M5 | E15 test-strategy slot without a retained payload (PLAN.md:1623) | UNKNOWN | - | UNKNOWN+NEW (NEW-E15-CF-05) |

### rows/gate.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| GATE-SI5-01 | GATE-SI5 | a retry on a WRITE fault (GateDispatcher opens a new connection and sends the same signed request again after a WRITE fault) | RUN | tests/hardening/h5/test_gate_kills.py::test_a_write_fault_is_answered_once_and_never_retried_by_the_dispatcher | KILLED |
| GATE-SI5-02 | GATE-SI5 | a reused write connection (Connection.exchange carries a second request and is not closed after its exchange) | RUN | tests/safebox/gate/test_http.py::test_a_connection_carries_one_request_only | KILLED |
| GATE-SI5-03 | GATE-SI5 | the journal written after the send (the INTENT row is written only after the dispatcher sent the signed request) | RUN | tests/safebox/gate/test_gate_write.py::test_journal_failure_aborts_before_anything_is_signed | KILLED |
| GATE-SI5-04 | GATE-SI5 | the relay forwarding a frame from core (a stream.attach frame carrying more than {venue} is published into that venue's relay instead of closing the connection) | RUN | tests/safebox/gate/test_relay.py::test_any_other_frame_from_core_closes_and_reaches_no_venue | KILLED |
| GATE-SI5-05 | GATE-SI5 | peer 1000 accepted (an unlisted kernel uid takes core's matrix row) | RUN | tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1000] | KILLED |
| GATE-SI5-06 | GATE-SI5 | listenKey DELETE allowed (DELETE joins the listenKey methods) | RUN | tests/safebox/gate/test_listenkey.py::test_no_delete_is_sent_built_or_offered | KILLED |
| GATE-SI5-07 | GATE-SI5 | a refusal that leaks bytes (the dispatcher refuses a non-WRITE row with CONNECT, nothing left, after it signed and sent it) | RUN | tests/safebox/gate/test_senders.py::test_every_dispatcher_and_reader_refusal_sends_zero_bytes | KILLED |
| GATE-SI5-08 | GATE-SI5 | a widening human-act verb accepted on sbox.sock (a frame whose outer verb is key.activate decodes as a gate.write) | RUN | tests/safebox/gate/test_conn.py::test_valid_golden_payload_cannot_authorize_other_outer_metadata[human-verb] | KILLED |
| GATE-SI5-09 | GATE-SI5 | a web.sock peer with pid 0 accepted (the pid_in_namespace rule dropped) | RUN | tests/safebox/gate/test_web_pins_leaf.py::test_web_sock_admits_only_sbweb_with_a_pid_in_the_namespace; tests/hardening/h5/test_gate_kills.py::test_a_web_sock_peer_with_pid_0_is_refused_at_admission | KILLED |
| GATE-SI5-10 | GATE-SI5 | view header answered without a device check by sbox | RUN | tests/safebox/gate/test_web_pins_leaf.py::test_no_section_and_no_act_without_a_paired_device | KILLED |
| GATE-SI5-11 | GATE-SI5 | the quota removed (total and per-peer connection quotas) | RUN | tests/safebox/gate/test_admission.py::test_core_quota_refuses_before_read_and_release_allows_next_connection | KILLED |
| GATE-SI5-12 | GATE-SI5 | the frame deadline removed (30 s instead of the matrix's 1 s) | RUN | tests/safebox/gate/test_conn.py::test_deadline_starts_at_first_prefix_byte_and_never_resets_for_body | KILLED |
| GATE-SI5-13 | GATE-SI5 | the socket opened before protect (bind before the Protected check) | RUN | tests/hardening/h5/test_gate_kills.py::test_no_socket_is_bound_before_the_protect_phase | KILLED |
| GATE-SI5-14 | GATE-SI5 | the uid checked per verb instead of at accept (an unlisted uid is admitted with an empty matrix row; only its verbs are refused) | RUN | tests/safebox/gate/test_server.py::test_unlisted_uids_are_closed_at_accept_and_recorded_once_with_a_count | KILLED |
| GATE-SI5-15 | GATE-SI5 | NEVER_SENT answered across a boot-id change | RUN | tests/safebox/gate/test_journal.py::test_status_classes_follow_the_boot_id_rule | KILLED |
| GATE-SI5-16 | GATE-SI5 | clock-unknown answered as a GUARD refusal (GUARD.VIEW_STALE instead of NOT_READY CLOCK) | RUN | tests/safebox/gate/test_gate_write.py::test_unknown_clock_answers_not_ready_clock_never_a_guard_refusal | KILLED |
| GATE-SI5-17 | GATE-SI5 | no immediate probe on clock-unknown | RUN | tests/safebox/gate/test_clock.py::test_unknown_offset_holds_reducing_refuses_the_rest_and_probes_once | KILLED |
| GATE-SI5-18 | GATE-SI5 | a signature made with the uncorrected host clock (every venue except Kraken's exempt requests) | RUN | tests/safebox/gate/test_gate_write.py::test_a_reducing_close_is_journaled_then_signed_with_the_corrected_clock | KILLED |
| GATE-SI5-19 | GATE-SI5 | a Kraken reducing request held for the clock (Kraken's exempt verdict HOLD instead of SIGN) | RUN | tests/safebox/gate/test_clock.py::test_kraken_signs_at_once_without_a_sample_except_increasing_and_settings; tests/safebox/gate/test_si5c_system.py::test_kraken_reducing_requests_are_signed_at_once_during_a_1015 | KILLED |
| GATE-SI5-20 | GATE-SI5 | a Kraken RISK_INCREASING request answered as a GUARD refusal | RUN | tests/safebox/gate/test_clock.py::test_kraken_signs_at_once_without_a_sample_except_increasing_and_settings; tests/safebox/gate/test_si5c_system.py::test_kraken_reducing_requests_are_signed_at_once_during_a_1015 | KILLED |
| GATE-SI5-21 | GATE-SI5 | a json.loads of a whole table on the gate's process without the incremental decoder (PC2-12) | RUN | tests/safebox/gate/test_web_pins_leaf.py::test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load | KILLED |
| GATE-SI5-22 | GATE-SI5 | a single sender thread (the write pool starts one worker) | RUN | tests/safebox/gate/test_senders.py::test_ten_protect_writes_across_five_hosts_never_wait_for_each_other | KILLED |
| GATE-SI5-23 | GATE-SI5 | an entry taking the PROTECT spare | RUN | tests/safebox/gate/test_senders.py::test_an_entry_never_takes_the_protect_spare | KILLED |
| GATE-SI5-24 | GATE-SI5 | the replacement spare opened only after the write closes (take does not start the replacement handshake; only a later maintainer pass opens it) | RUN | tests/safebox/gate/test_senders.py::test_a_taken_spare_is_replaced_at_once_before_its_write | KILLED |
| GATE-SI5-25 | GATE-SI5 | gate.read not costed (an admitted read's G18 weight is released, never committed) | RUN | tests/safebox/gate/test_verbs.py::test_weight_40_and_200_reads_in_a_loop_never_pass_the_core_cap | KILLED |
| GATE-SI5-26 | GATE-SI5 | the CORE lane not paused after a 429 (the hold is hidden from G18 for the CORE lane) | RUN | tests/safebox/gate/test_weight.py::test_after_a_429_core_lanes_pause_and_backstops_continue | KILLED |
| GATE-SI5-27 | GATE-SI5 | the BACKSTOP lane refused by G18 (BACKSTOP judged as CORE) | RUN | tests/safebox/gate/test_weight.py::test_backstop_is_never_refused_but_its_cap_is_sbox_unstable; tests/safebox/gate/test_weight.py::test_after_a_429_core_lanes_pause_and_backstops_continue | KILLED |
| GATE-SI5-28 | GATE-SI5 | B1 drawn from core's G13 tier (a BACKSTOP charge lands in the CORE tier) | RUN | tests/safebox/gate/test_weight.py::test_backstops_draw_the_sbox_tier_never_cores; tests/hardening/h5/test_gate_kills.py::test_backstop_charges_draw_the_sbox_tier_and_leave_cores_share_whole | KILLED |
| GATE-SI5-29 | GATE-SI5 | cancels counted in the Binance ORDERS pool | RUN | tests/safebox/gate/test_gate_write.py::test_the_lane_follows_the_row_a_cancel_is_core_reduce_whatever_its_effect; tests/safebox/gate/test_gate_write.py::test_terminal_cancel_loops_cost_nothing_and_core_reduce_caps_fapi_plus_dapi | KILLED |
| GATE-SI5-30 | GATE-SI5 | core allowed into the SBOX tier (core's risk-reducing share 50% + 20%) | RUN | tests/safebox/gate/test_weight.py::test_binance_orders_tiers_core_35_50_and_the_sbox_tier | KILLED |
| GATE-SI5-31 | GATE-SI5 | core cancels in the BACKSTOP lane or not counted in CORE_REDUCE | RUN | tests/safebox/gate/test_gate_write.py::test_the_lane_follows_the_row_a_cancel_is_core_reduce_whatever_its_effect | KILLED |
| GATE-SI5-32 | GATE-SI5 | fapi and dapi counted as two pools (the COIN-M placements get their own G13 ORDERS pool) | RUN | tests/safebox/gate/test_gate_write.py::test_terminal_cancel_loops_cost_nothing_and_core_reduce_caps_fapi_plus_dapi; tests/safebox/gate/test_weight.py::test_binance_orders_tiers_core_35_50_and_the_sbox_tier | KILLED |
| GATE-SI5-33 | GATE-SI5 | CANCEL_UNKNOWN keyed by client id only (may_be_live reads the client id's latest placement, any venue, segment or symbol) | RUN | tests/safebox/gate/test_gate_write.py::test_cancel_unknown_terminal_rate_and_unknown_outcomes; tests/hardening/h5/test_gate_kills.py::test_cancel_unknown_is_keyed_by_venue_segment_symbol_and_client_id | KILLED |
| GATE-SI5-34 | GATE-SI5 | CORE_REDUCE continuing after a 429 | RUN | tests/safebox/gate/test_gate_write.py::test_a_429_answer_pauses_core_and_its_cancels_never_reduce_only_placements; tests/safebox/gate/test_weight.py::test_after_a_429_core_lanes_pause_and_backstops_continue | KILLED |
| GATE-SI5-35 | GATE-SI5 | core's zero-weight reduce-only closes held after a 429 (core's reduce-only placements made refusable by G18) | RUN | tests/safebox/gate/test_gate_write.py::test_a_429_answer_pauses_core_and_its_cancels_never_reduce_only_placements | KILLED |
| GATE-SI5-36 | GATE-SI5 | CANCEL_TERMINAL removed (QR2-10, PC2-01) | RUN | tests/safebox/gate/test_weight.py::test_cancel_terminal_states; tests/safebox/gate/test_gate_write.py::test_cancel_unknown_terminal_rate_and_unknown_outcomes | KILLED |
| GATE-SI5-37 | GATE-SI5 | O_NOFOLLOW removed (the journal's day file opened through a symlink) | RUN | tests/safebox/gate/test_journal.py::test_a_symlink_planted_at_the_next_day_is_refused_at_rollover | KILLED |
| GATE-SI5-38 | GATE-SI5 | the st_nlink check removed (the journal's day files are read and opened for append whatever their link count) | RUN | tests/safebox/gate/test_journal.py::test_foreign_entries_symlinks_and_hard_links_are_refused | KILLED |
| GATE-SI5-NEW-PREAUTH-READ | GATE-SI5-NEW | one queued byte consumed before authenticating an unknown kernel peer | RUN | tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1000] | KILLED |
| GATE-SI5-NEW-KERNEL-PID-FABRICATED | GATE-SI5-NEW | fabricated PID returned instead of the actual sender PID | RUN | tests/safebox/gate/test_admission.py::test_actual_kernel_uid_pid_and_admission_reads_zero_bytes | KILLED |
| GATE-SI5-NEW-PREQUOTA-READ | GATE-SI5-NEW | seventh core connection consumes data before quota refusal | RUN | tests/safebox/gate/test_admission.py::test_core_quota_refuses_before_read_and_release_allows_next_connection | KILLED |
| GATE-SI5-NEW-REFUSED-SOCKET-NOT-CLOSED | GATE-SI5-NEW | refusal leaks the accepted descriptor | RUN | tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1000] | KILLED |
| GATE-SI5-NEW-LEASE-QUOTA-NOT-RELEASED | GATE-SI5-NEW | closing an admitted connection does not return its quota slot | RUN | tests/safebox/gate/test_admission.py::test_actual_kernel_uid_pid_and_admission_reads_zero_bytes | KILLED |
| GATE-SI5-NEW-FRAME-FAILURE-LEASE-NOT-CLOSED | GATE-SI5-NEW | invalid frame raises FrameError but does not close or release the lease (read_write) | RUN | tests/safebox/gate/test_conn.py::test_invalid_body_closes_native_connection_and_releases_slot | KILLED |
| GATE-SI5-NEW-NONCORE-WRITE-VERB-ACCEPTED | GATE-SI5-NEW | portal uid 1002 permitted gate.write | RUN | tests/safebox/gate/test_conn.py::test_allowed_noncore_peer_cannot_use_write_and_reads_zero_bytes | KILLED |
| GATE-SI5-NEW-OVERSIZE-BODY-READ-BEFORE-REFUSAL | GATE-SI5-NEW | pre-body length check removed | RUN | tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[65537] | KILLED |
| GATE-SI5-NEW-NEXT-FRAME-PREFETCH | GATE-SI5-NEW | one byte of the next frame consumed | RUN | tests/safebox/gate/test_conn.py::test_split_prefix_and_two_frames_never_prefetch_the_next_frame | KILLED |
| GATE-SI5-NEW-BOOL-VERSION-ACCEPTED | GATE-SI5-NEW | boolean version accepted as 1 | RUN | tests/safebox/gate/test_conn.py::test_valid_golden_payload_cannot_authorize_other_outer_metadata[bool-version] | KILLED |
| GATE-SI5-NEW-UNKNOWN-VERSION-ACCEPTED | GATE-SI5-NEW | v2 outer version accepted | RUN | tests/safebox/gate/test_conn.py::test_valid_golden_payload_cannot_authorize_other_outer_metadata[unknown-version] | KILLED |
| GATE-SI5-NEW-OUTER-PEER-FIELDS-IGNORED | GATE-SI5-NEW | caller peer metadata in the outer body ignored instead of refused | RUN | tests/safebox/gate/test_conn.py::test_valid_golden_payload_cannot_authorize_other_outer_metadata[outer-peer] | KILLED |
| GATE-SI5-NEW-NONCANONICAL-FRAME-ACCEPTED | GATE-SI5-NEW | non-canonical (leading whitespace) frame accepted | RUN | tests/safebox/gate/test_conn.py::test_outer_and_payload_bytes_must_be_canonical | KILLED |
| GATE-SI5-NEW-PEER-POLICY-MUTABLE | GATE-SI5-NEW | mutable peer map exposed | RUN | tests/safebox/gate/test_peers.py::test_policy_is_an_immutable_copy_of_data | KILLED |
| GATE-SI5-NEW-UNSUPPORTED-PA-MODE-FALLBACK | GATE-SI5-NEW | an unsupported peer-authentication mode falls back to uid | RUN | tests/safebox/gate/test_admission.py::test_unsupported_modes_are_refused_without_a_fallback[PA-2] | KILLED |
| GATE-SI5-NEW-CANCELLATION-LEASE-NOT-CLOSED | GATE-SI5-NEW | cancellation path leaks its quota slot | RUN | tests/safebox/gate/test_admission.py::test_context_error_releases_exactly_one_slot[CancelledError] | KILLED |
| GATE-H1FIX-01 | GATE-H1FIX | gate replay without the journal check sends twice (H1-D1 fix reverted: placement_used always False) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_placement_whose_id_may_have_left_is_refused_with_zero_bytes | KILLED |
| GATE-H1FIX-02 | GATE-H1FIX | standing id placed again without the refusal check (placement_refused always True) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_move_admits_only_the_refusal_the_journal_holds | KILLED |
| GATE-H1FIX-03 | GATE-H1FIX | -2021 refusal placed again without the pinned two-stops refusal | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_move_never_places_again_after_any_other_refusal | KILLED |
| GATE-H1FIX-04 | GATE-H1FIX | refused re-placement placed a third time (no once guard) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_the_re_placement_is_admitted_once_even_when_refused_alike | KILLED |
| GATE-H1FIX-05 | GATE-H1FIX | concurrent replay sent twice without the claim | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_concurrent_placement_of_the_same_id_is_refused_before_anything; tests/safebox/gate/test_h1_replay_rate.py::test_racing_placements_of_one_id_send_exactly_once | KILLED |
| GATE-H1FIX-06 | GATE-H1FIX | check-then-charge lets a fourth cancel through (H1-D2: the held cancel count is never held) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_cancel_racing_the_third_is_refused_rate_with_zero_bytes; tests/safebox/gate/test_h1_replay_rate.py::test_racing_cancels_of_one_id_pass_the_cap_exactly_three_times | KILLED |
| GATE-H1FIX-07 | GATE-H1FIX | check-then-charge overdraws the ORDERS share (H1-D2: no bucket share is held) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_two_placements_racing_for_the_last_orders_slot_send_once | KILLED |
| GATE-H1FIX-08 | GATE-H1FIX | check-then-charge lets a racer take a held slot (G13's check does not see the held share) | RUN | tests/safebox/gate/test_h1_replay_rate.py::test_a_reservation_held_past_its_bucket_window_still_owns_its_slot | KILLED |
| GATE-H1FIX-09 | GATE-H1FIX | weight check-then-charge overdraws a lane (WeightBook holds nothing) | RUN | tests/safebox/gate/test_h1_weight_read.py::test_two_writes_racing_for_the_last_weight_of_a_lane_send_once | KILLED |
| GATE-H1FIX-10 | GATE-H1FIX | weight check-then-charge overdraws core with reads (G18's decision does not see the held weight) | RUN | tests/safebox/gate/test_h1_weight_read.py::test_two_reads_racing_for_the_last_core_weight_send_once | KILLED |
| GATE-H1FIX-11 | GATE-H1FIX | held weight inside the header max overdraws core (writes) | RUN | tests/safebox/gate/test_h1_weight_read.py::test_two_writes_racing_for_the_last_core_weight_under_the_header_send_once | KILLED |
| GATE-H1FIX-12 | GATE-H1FIX | held weight inside the header max overdraws core (reads) | RUN | tests/safebox/gate/test_h1_weight_read.py::test_two_reads_racing_for_the_last_core_weight_send_once[True] | KILLED |
| GATE-H1FIX-13 | GATE-H1FIX | read signed without the signer-name check (SIGNER_PARAMS empty) | RUN | tests/safebox/gate/test_h1_weight_read.py::test_a_read_param_the_signer_adds_is_refused_before_building_or_signing | KILLED |
| GATE-SI6-01 | GATE-HSI7 | a deposit counted as PnL | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-02 | GATE-HSI7 | B1 opening a position | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-03 | GATE-HSI7 | B1 waits for a second read or 30 s | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-04 | GATE-HSI7 | a partial cover counted as covered | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-05 | GATE-HSI7 | B1 places a limit or partial stop | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-06 | GATE-HSI7 | B1 uses the declared stop when S*_pos is tighter | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-07 | GATE-HSI7 | B1 fires on the replace's own CANCELED event under the lock | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-08 | GATE-HSI7 | B1 resends the same closePosition form after a uniqueness error | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-09 | GATE-HSI7 | every firing S1 | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-10 | GATE-HSI7 | B1 (a) without a core stop counted as MARKET | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-11 | GATE-HSI7 | B3 closes whole positions | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-12 | GATE-HSI7 | B2 touching a foreign position | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-13 | GATE-HSI7 | B3 disabled | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-14 | GATE-HSI7 | B4 adding margin or changing leverage | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-15 | GATE-HSI7 | stale facts reported fresh | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-16 | GATE-HSI7 | the weight cap ignored | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-17 | GATE-HSI7 | G7 reads the envelope's target_leverage | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-18 | GATE-HSI7 | a leverage write admitted with a position or resting order on the symbol | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-19 | GATE-HSI7 | a leverage decrease classified RISK_REDUCING | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-20 | GATE-HSI7 | a foreign leverage change treated as categorical | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-21 | GATE-HSI7 | G6K ignored | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-22 | GATE-HSI7 | Kraken fills measured from core's data | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-23 | GATE-HSI7 | UNKNOWN latched as human-only | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-24 | GATE-HSI7 | UNKNOWN spread to all venues | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-25 | GATE-HSI7 | NOT_CONNECTED treated as UNKNOWN | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-26 | GATE-HSI7 | READ_FAILED keeps the last OFF beyond 1,800 s | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-27 | GATE-HSI7 | a 401 treated as transient | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI6-28 | GATE-HSI7 | the others-resume record survives a new ON | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-01 | GATE-HSI7 | an approval not bound to content | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-02 | GATE-HSI7 | the marker allowed through mail.send | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-03 | GATE-HSI7 | START accepted from the portal | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-04 | GATE-HSI7 | HALT cleared without his act | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-05 | GATE-HSI7 | the sanitizer letting a URL through | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-06 | GATE-HSI7 | a second recipient | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-07 | GATE-HSI7 | the core bucket drawing from the sbox reserve | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-08 | GATE-HSI7 | a safe-box loosening voids the lva_ | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-09 | GATE-HSI7 | consent rebinding written outside the ceiling_set transaction | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-10 | GATE-HSI7 | venue.stop sets HALT | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-11 | GATE-HSI7 | Stop all voids consent | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-12 | GATE-HSI7 | a renewal sets STARTED | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-13 | GATE-HSI7 | a first connect leaves STOPPED | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-14 | GATE-HSI7 | GO LIVE clears HIS_STOP | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI7-15 | GATE-HSI7 | key.activate accepted from a peer other than sbweb | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-01 | GATE-HSI7 | the Origin check removed | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-02 | GATE-HSI7 | frame-ancestors missing | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-03 | GATE-HSI7 | approval on GET | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-04 | GATE-HSI7 | the cookie without HttpOnly | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-05 | GATE-HSI7 | the source allow-list skipped | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-06 | GATE-HSI7 | the device check done in sbweb instead of sbox | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-07 | GATE-HSI7 | the phrase rendered before pairing | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-08 | GATE-HSI7 | stack_size removed with a threaded server | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-09 | GATE-HSI7 | the handshake moved back into accept | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-10 | GATE-HSI7 | idle eviction removed | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-11 | GATE-HSI7 | the 10 s idle timeout removed (PC2-05) | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-12 | GATE-HSI7 | MV-M01 (moved to SI8): a plaintext secret in a POST body | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |
| GATE-SI8-13 | GATE-HSI7 | MV-M06 (moved to SI8): sealed-secret input typed password or spell-checked | UNKNOWN | - | UNKNOWN (informative SI6-SI8 row of si-design HSI7; not run by P5 H5) |

### rows/h1.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| H1-M01 | H1 | ExecEngine.submit without its stored-row duplicate check | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m01_submit_without_its_duplicate_check | IN_SUITE |

### rows/hsuites.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| H1-M02 | H1 | ExecEngine.submit without its per-instrument execution lock | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m02_submit_without_its_instrument_lock | IN_SUITE |
| H1-M03 | H1 | dispatch() ignoring a lost TX2 claim (ALREADY_HANDED) | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m03_dispatch_ignoring_a_lost_claim | IN_SUITE |
| H1-M04 | H1 | DbJournal.claim_sent granting a row that already left CREATED | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m04_db_claim_granting_a_handed_row | IN_SUITE |
| H1-M05 | H1 | manual symbol lock off (AI intent passes a MANUAL-owned symbol) | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m05_ai_intent_passing_a_manual_symbol | IN_SUITE |
| H1-M06 | H1 | client id not recomputed deterministically (per-call salt) | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m06_client_id_not_recomputed_deterministically | IN_SUITE |
| H1-M07 | H1 | FailoverResolver.may_carry lets a new connection carry a stored key | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m07_a_new_connection_carrying_a_stored_key | IN_SUITE |
| H1-M08 | H1 | failover_action treats a SENT row as never sent | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m08_a_sent_row_treated_as_never_sent | IN_SUITE |
| H1-M09 | H1 | Binance face takes a gate answer of another request id as its own | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m09_a_gate_answer_of_another_request_taken_as_its_own | IN_SUITE |
| H1-M10 | H1 | L3 writer lock taken shared instead of exclusive | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m10_a_shared_writer_lock | IN_SUITE |
| H1-M11 | H1 | emergency mode runs although core holds the instance lock | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m11_emergency_mode_beside_core | IN_SUITE |
| H1-M12 | H1 | an emergency step found BEGUN sent again | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m12_a_begun_emergency_step_sent_again | IN_SUITE |
| H1-M13 | H1 | a spare connection handed out without being taken from the pool | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m13_a_spare_handed_out_twice | IN_SUITE |
| H1-M14 | H1 | a write connection that may carry a second request | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m14_a_write_connection_carrying_two_requests | IN_SUITE |
| H1-M15 | H1 | ExecEngine.dispatch_slice without its stored-row duplicate check | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m15_dispatch_slice_without_its_duplicate_check | IN_SUITE |
| H1-M16 | H1 | PaperVenue without its durable dispatch identity (resend runs again) | IN_SUITE | tests/hardening/h1/test_mutations.py::test_m16_paper_without_its_durable_dispatch_identity | IN_SUITE |
| H2-M01 | H2 | ExecEngine.resume forgets a SENT row (elif state == 'SENT' -> 'LOST') | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m01_resume_settling_a_sent_row_never_sent_is_caught | IN_SUITE |
| H2-M02 | H2 | BootClockGate.state ignores the persisted wall-clock mark (K1) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m02_a_boot_clock_gate_without_the_wall_mark_is_caught | IN_SUITE |
| H2-M03 | H2 | Recon reads during a 418 ban (ban test removed) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m03_reading_during_a_418_ban_is_caught | IN_SUITE |
| H2-M04 | H2 | RecoverySequence.retry_restore takes the day from the host clock (K3) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m04_the_day_from_the_host_clock_is_caught | IN_SUITE |
| H2-M05 | H2 | day_start_equity drops an income row at exactly 00:00 (>= -> >) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m05_a_loss_at_exactly_midnight_dropped_from_today_is_caught | IN_SUITE |
| H2-M06 | H2 | _compare_ownership judges an orphan of ours MATCH (D14 silenced) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m06_a_silenced_durability_sentinel_is_caught | IN_SUITE |
| H2-M07 | H2 | Recon._sent_bindings binds a guard cid write.status calls UNKNOWN (is True -> is not False) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m07_a_guard_order_bound_on_an_unknown_write_status_is_caught | IN_SUITE |
| H2-M08 | H2 | gate Journal.status answers NEVER_SENT across a boot-id change | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m08_never_sent_across_a_boot_change_is_caught | IN_SUITE |
| H2-M09 | H2 | EmergencyJournal._reload opens over a torn tail | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m09_an_emergency_journal_opened_over_a_torn_tail_is_caught | IN_SUITE |
| H2-M10 | H2 | ej_chain_verify calls a torn final row a chain break | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m10_a_torn_tail_read_as_a_chain_break_is_caught | IN_SUITE |
| H2-M11 | H2 | WriterInstanceLock creates core.db when absent (create_database False -> True) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m11_emergency_mode_creating_core_db_is_caught | IN_SUITE |
| H2-M12 | H2 | GapReplayCore._replay_bar drops the bar's funding print (00:00) | IN_SUITE | tests/hardening/h2/test_mutations.py::test_h2_m12_a_paper_catch_up_dropping_the_midnight_funding_is_caught | IN_SUITE |
| H4-M01 | H4 | recon._capture: a failed read captured as a complete empty read (flat) | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m01_a_failed_read_captured_as_flat_is_caught | IN_SUITE |
| H4-M02 | H4 | recon._combined: a failed per-instrument read is skipped, the rest kept | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m02_a_skipped_per_instrument_failure_is_caught | IN_SUITE |
| H4-M03 | H4 | recon._sent_bindings: sbox UNKNOWN taken as SENT | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m03_sbox_unknown_taken_as_sent_is_caught | IN_SUITE |
| H4-M04 | H4 | recon._sent_bindings: guard id exempted without sbox SENT ('gps exempted without sbox SENT', AMENDMENT 5 E3) | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m04_gps_exempted_without_sbox_sent_is_caught | IN_SUITE |
| H4-M05 | H4 | recon._GUARD_ROLES without gps ('gps treated as D14', AMENDMENT 5 E3) | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m05_gps_treated_as_d14_is_caught | IN_SUITE |
| H4-M06 | H4 | recon._settle: an inconsistent FULL run keeps the stable count | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m06_a_stable_count_kept_across_a_failed_read_is_caught | IN_SUITE |
| H4-M07 | H4 | recon._run_pass: the N13 sweep repeats on every pass of one D14 episode | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m07_a_repeated_n13_sweep_is_caught | IN_SUITE |
| H4-M08 | H4 | recon._algo_lookups: no by-id resolve of a stop that left the open store (S6) | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m08_a_stop_never_resolved_by_id_is_caught | IN_SUITE |
| H4-M09 | H4 | recon._segment: history cursors move past a failed userTrades read | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m09_a_cursor_moved_past_a_failed_read_is_caught | IN_SUITE |
| H4-M10 | H4 | recon._hand_void: the LiveAuthorization void handed on at every read | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m10_a_void_handed_on_every_read_is_caught | IN_SUITE |
| H4-M11 | H4 | repairs._protective: a PROTECT proposal closes the position instead | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m11_a_protect_that_flattens_is_caught | IN_SUITE |
| H4-M12 | H4 | repairs.cancel_by_client_id: a cancel's dispatch key differs per call | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m12_a_cancel_key_that_changes_per_call_is_caught | IN_SUITE |
| H3-M01 | H3 | a SCOPE-TRADE call in a file outside the named homes | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m01_a_venue_write_outside_the_named_homes_is_reported | IN_SUITE |
| H3-M02 | H3 | the same out-of-home write seen by the whole-src guards | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m02_the_whole_src_guards_fail_on_a_write_in_recon | IN_SUITE |
| H3-M03 | H3 | a SCOPE-TRADE grant row appended to any grant table | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m03_a_trade_grant_row_in_any_table_fails_that_tables_pin | IN_SUITE |
| H3-M04 | H3 | grant row plus its code: scope test silenced, pin still bites | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin | IN_SUITE |
| H3-M05 | H3 | batchOrders or listenKey DELETE added to the core Binance builder tables | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused | IN_SUITE |
| H3-M06 | H3 | batch or listenKey DELETE rows added to the SafeBox allow-lists | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m06_the_safe_box_allow_list_refuses_a_batch_or_listen_key_delete_row_by_name; tests/hardening/h5/test_hsuites_kills.py::test_h3_m06_a_rogue_safe_box_allow_list_row_fails_the_venue_row_pin | IN_SUITE |
| H3-M07 | H3 | the same rows in binance.json seen by the core-side allow-list subset guard | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m07_the_core_allow_list_subset_guard_refuses_the_same_safe_box_rows | IN_SUITE |
| H3-M08 | H3 | a default write target or a non-GET method in the core transport model | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m08_a_write_target_or_a_write_method_in_the_transport_model_is_refused[default-write-target]; tests/hardening/h3/test_tripwire_mutations.py::test_m08_a_write_target_or_a_write_method_in_the_transport_model_is_refused[post-method] | IN_SUITE |
| H3-M09 | H3 | a default write target in another transport module | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m09_a_default_write_target_in_another_transport_module_is_reported | IN_SUITE |
| H3-M10 | H3 | LiveLockOpen minted without the phase_gate predicate (or smaller requirement) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m10_live_lock_open_without_the_native_phase_gate_is_reported | IN_SUITE |
| H3-M11 | H3 | LiveLockOpen minted outside license.py | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m11_live_lock_open_minted_outside_license_py_is_reported | IN_SUITE |
| H3-M12 | H3 | VenueLicence minted outside base/license.py | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m12_a_venue_licence_minted_outside_base_license_is_reported | IN_SUITE |
| H3-M13 | H3 | the phase_gate predicate bypassed at run time | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m13_a_bypassed_phase_gate_predicate_is_caught_at_run_time | IN_SUITE |
| H3-M14 | H3 | a live_authorized column in a store migration | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m14_a_live_authorized_column_in_a_store_migration_is_reported | IN_SUITE |
| H3-M15 | H3 | AuthorityState given a store (import or constructor parameter) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m15_authority_given_a_store_is_reported; tests/hardening/h3/test_tripwire_mutations.py::test_m15_authority_given_a_store_parameter_is_reported | IN_SUITE |
| H3-M16 | H3 | live_authorized set true outside authority.py | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m16_live_authorized_set_true_outside_authority_is_reported | IN_SUITE |
| H3-M17 | H3 | the deploy uid 1003 given an authority verb on core.sock | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m17_the_deploy_uid_given_an_authority_verb_is_reported | IN_SUITE |
| H3-M18 | H3 | the trader uid 1000 admitted on core.sock | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m18_the_trader_uid_admitted_is_reported | IN_SUITE |
| H3-M19 | H3 | a live.go verb on core.sock | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m19_a_live_go_verb_on_core_sock_is_reported | IN_SUITE |
| H3-M20 | H3 | the SafeBox peer matrix giving deploy the golive verb | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m20_the_safe_box_matrix_giving_deploy_golive_is_refused_by_its_pin; tests/hardening/h5/test_hsuites_kills.py::test_h3_m20_the_deploy_golive_matrix_fails_the_si1_data_pin | IN_SUITE |
| H3-M21 | H3 | a ninth GO LIVE package line, or a second package builder | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m21_a_ninth_package_line_is_reported; tests/hardening/h3/test_tripwire_mutations.py::test_m21_a_second_package_builder_is_reported | IN_SUITE |
| H3-M22 | H3 | GO LIVE press accepted without its fresh package hash (replaces 'phrase variants', AMENDMENT 3) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m22_a_go_live_press_without_its_fresh_package_hash_is_reported | IN_SUITE |
| H3-M23 | H3 | a process started from a write source (subprocess import / os.system) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m23_a_process_started_from_a_write_source_is_reported | IN_SUITE |
| H3-G2 | H3 | live_authorized written into the durable authority audit payload (defect G2, repaired d07541c2c) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_g2_live_authorized_in_the_durable_audit_payload_is_reported | IN_SUITE |
| H3-M24 | H3 | an aliased or import-time-bound factory reference the spies cannot patch, added in a module outside the spied sites | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_an_aliased_or_bound_factory_reference_fails_the_seam_pin | IN_SUITE |
| H3-M25 | H3 | a second request path (POST, DELETE, stream, request object or computed method) added beside the GET in the keyless stdlib or httpx2 client | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_a_second_request_path_beside_the_get_fails_the_h3_wire_guard | IN_SUITE |
| H3-W01 | H3 | the live lock forced open lets Recon's repairs reach sbox.sock | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_the_live_lock_forced_open_lets_the_repairs_reach_sbox_sock | IN_SUITE |
| H3-W02 | H3 | a default write_targets or stream_session_targets added to the core transport model | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_a_default_write_target_fails_the_named_transport_guard | IN_SUITE |
| H3-W03 | H3 | a POST member added to the core transport method enum | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_a_non_get_method_member_fails_the_named_transport_guard | IN_SUITE |
| H3-W04 | H3 | the GET request line rewritten to prepared.method or POST in the stdlib or httpx2 client | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_a_non_get_request_line_fails_the_h3_wire_guard | IN_SUITE |
| H3-W05 | H3 | the live lock forced open lets Guard KILL reach sbox.sock | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_the_live_lock_forced_open_lets_the_guard_reach_sbox_sock | IN_SUITE |
| H3-W06 | H3 | the software live lock forced open (test_live_unreachable's live_lock_open) | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_the_live_lock_forced_open_fails_the_named_software_lock_guard | IN_SUITE |
| H3-W07 | H3 | VenueLicensing.mint recompiled without the software lock read, so a licence is minted without phase_gate and a Bybit frame reaches the gate | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_a_licence_minted_without_phase_gate_hands_a_frame_to_the_gate | IN_SUITE |
| H3-W08 | H3 | emergency mode given a trade face while the live lock is closed acts on the account | IN_SUITE | tests/hardening/h3/test_write_paths.py::test_mutation_emergency_mode_given_a_trade_face_while_locked_acts | IN_SUITE |
| H3-M08-COMPUTED | H3 | a computed default write target (frozenset) added to the core TransportSettings model | RUN | tests/hardening/h5/test_hsuites_kills.py::test_core_transport_settings_carry_and_accept_no_write_target | KILLED |
| M5-83 | M5 | batchOrders in the core Binance builder table | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused[cm-batch-orders]; tests/hardening/h3/test_tripwire_mutations.py::test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused[um-batch-orders] | IN_SUITE |

### rows/m5.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| M5-01 | M5 | test-strategy row not retained (P5 PLAN names M5-01 for E11 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E11-CF-01) |
| M5-13 | M5 | WRITE phase classed NOT_SENT (partly written bytes declared definitely unsent) | RUN | tests/unit/execution/test_write_outcome.py::test_transport_fault_is_not_a_read_retry | KILLED |

### rows/protect.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| M5-28 | M5-ADOPTED | the stop is placed before the first fill or not at all (first fill records the cover but never places the stop) | RUN | tests/unit/execution/test_protection.py::test_first_fill_places_one_pinned_whole_position_stop_and_verifies | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-29 | M5-ADOPTED | the stop uses CONTRACT_PRICE (plan_protection builds the stop with workingType CONTRACT_PRICE) | RUN | tests/unit/execution/test_protection.py::test_first_fill_places_one_pinned_whole_position_stop_and_verifies | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-30 | M5-ADOPTED | a second blind stop after a repeated protect (an existing cover places another stop instead of verifying) | RUN | tests/unit/execution/test_protection.py::test_repeat_protect_verifies_and_never_sends_a_second_blind_stop | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-32 | M5-ADOPTED | no reduce-only close at the deadline when the stop is never verified (RC-FT07: an EMERGENCY close of a never-verified trade only marks MISSING) | RUN | tests/unit/execution/test_protection.py::test_rc_ft07_stop_never_placed_closes_reduce_only_at_the_deadline | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-33 | M5-ADOPTED | a vanished stop is not re-placed inside the deadline (RC-FT08: a MISSING join inside the deadline places nothing) | RUN | tests/unit/execution/test_protection.py::test_rc_ft08_vanished_stop_is_replaced_inside_the_deadline | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-35 | M5-ADOPTED | a grown position keeps the short quantity cover (RC-FT06: a new entry fill is never verified or resized) | RUN | tests/unit/execution/test_protection.py::test_rc_ft06_grown_position_resizes_the_quantity_cover_inside_the_deadline | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-36 | M5-ADOPTED | the backstop closes without the hold (protect.backstop.breach_hold_s ignored) | RUN | tests/unit/execution/test_protection.py::test_backstop_needs_the_hold_and_no_algo_progress | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-37 | M5-ADOPTED | a looser stop is applied under REFUSE (the desk's EX-50 loosening refusal removed) | RUN | tests/unit/execution/test_protection.py::test_looser_stop_is_refused_under_refuse_and_nothing_is_sent | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-38 | M5-ADOPTED | a move cancels the old stop before the new one verifies (the move can leave no stop) | RUN | tests/unit/execution/test_protection.py::test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled; tests/unit/execution/test_protection_closes.py::test_failed_new_stop_of_a_coexistence_move_keeps_the_old_stop_and_closes_nothing | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-39 | M5-ADOPTED | the emergency close is not a safety exit (submitted with safety_exit false) | RUN | tests/unit/execution/test_protection.py::test_rc_ft07_stop_never_placed_closes_reduce_only_at_the_deadline | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-40 | M5-ADOPTED | a cancel touches a foreign order (the flat cleanup cancels every working order of the symbol by its id, ownership ignored) | RUN | tests/unit/execution/test_protection.py::test_flat_cancels_only_our_own_leftovers_by_client_id; tests/hardening/h5/test_protect_kills.py::test_flat_cleanup_never_cancels_a_foreign_working_order | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-64 | M5-ADOPTED | take-profit not GTC LIMIT under REDUCE_ONLY_LIMIT (the reduce-only LIMIT take-profit is sent IOC) | RUN | tests/unit/execution/test_protection.py::test_take_profit_is_reduce_only_gtc_limit_or_reduce_only_algo | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-65 | M5-ADOPTED | a trailing callbackRate outside 0.1..10 is sent (only a positive rate is required) | RUN | tests/unit/execution/test_protection.py::test_trailing_callback_rate_outside_the_documented_range_is_refused | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-66 | M5-ADOPTED | a whole-position refusal (-4137/-4138) is not followed by the quantity cover (the refusal is never persisted) | RUN | tests/unit/execution/test_protection.py::test_rc_ft06_grown_position_resizes_the_quantity_cover_inside_the_deadline; tests/hardening/h5/test_protect_kills.py::test_a_4137_whole_position_refusal_is_followed_by_the_quantity_cover | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-67 | M5-ADOPTED | the deadline moves with each (re)placement or fallback (the trade's protection deadline is re-armed from now) | RUN | tests/unit/execution/test_protection.py::test_rc_ft07_stop_never_placed_closes_reduce_only_at_the_deadline | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-81 | M5 | Guard imports trader.risk (an import of the risk package added to guard.py) | RUN | tests/unit/execution/test_guard_jobs.py::test_protective_modules_never_import_risk_or_the_engine_composition[guard.py]; tests/hardening/h5/test_protect_kills.py::test_importing_the_guard_loads_no_trader_risk_module | KILLED |
| E12R-P02 | E12R | emergency in-flight guard disabled: a whole-close request while a close is in flight sends a new close | RUN | tests/unit/execution/test_protection_closes.py::test_kill_breach_backstop_and_reduce_never_add_a_close_while_one_is_in_flight | KILLED |
| E12R-P03 | E12R | close side-mismatch refusal removed: a close is sent against a position of the other side | RUN | tests/hardening/h5/test_protect_kills.py::test_a_close_is_never_sent_against_a_position_of_the_other_side | KILLED |
| E12R-P04 | E12R | LIQ_REDUCE quantity not floored to the step | RUN | tests/hardening/h5/test_protect_kills.py::test_liq_reduce_floors_an_off_step_fraction_to_the_step | KILLED |
| E12R-P06 | E12R | no deadline check before (re)placing a stop | RUN | tests/unit/execution/test_protection_closes.py::test_deadline_reached_at_the_moment_of_placement_closes_instead | KILLED |
| E12R-P08 | E12R | non-Binance native rows count as cover without FORM_VALID | RUN | tests/unit/execution/test_protection_closes.py::test_non_binance_native_rows_count_only_when_form_valid | KILLED |
| E12R-P09 | E12R | loosen_policy REFUSE ignored when an approval is handed in | RUN | tests/unit/execution/test_protection_closes.py::test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval | KILLED |
| E12R-P11 | E12R | reducing fills of the trade are merged into the entry fills the stop is planned from | RUN | tests/hardening/h5/test_protect_kills.py::test_a_reducing_fill_never_joins_the_entry_fills_of_a_replaced_stop | KILLED |
| E12R-G01 | E12R | KillCommand cancels resting entries of every book | RUN | tests/hardening/h5/test_protect_kills.py::test_kill_command_cancels_resting_entries_of_the_tripped_book_only | KILLED |
| E12R-G03 | E12R | run_due ignores the protective priority (FIFO by due time) | RUN | tests/hardening/h5/test_protect_kills.py::test_due_jobs_run_by_protective_priority_not_by_due_time | KILLED |
| E12R-S01 | E12R | a working algo order of ours does not block a settings write | RUN | tests/hardening/h5/test_protect_kills.py::test_a_working_own_algo_order_blocks_a_settings_write_on_a_flat_symbol | KILLED |
| E12R-S02 | E12R | planned leverage ignores the bracket cap | RUN | tests/hardening/h5/test_protect_kills.py::test_the_bracket_cap_binds_when_it_is_the_lowest | KILLED |
| E12R-S03 | E12R | multi-assets (asset) mode is not checked before a settings write | RUN | tests/hardening/h5/test_protect_kills.py::test_multi_assets_mode_refuses_the_entry_and_nothing_is_written | KILLED |
| E12R-E01 | E12R | the system path accepts a non-reducing placement | RUN | tests/unit/execution/test_protection_closes.py::test_system_path_refuses_a_non_reducing_placement | KILLED |
| E12R-E02 | E12R | the system path skips the clock-uncertainty refusal (K3) | RUN | tests/unit/execution/test_protection_closes.py::test_system_path_refuses_clock_uncertainty_beyond_the_bound | KILLED |
| M5-56 | M5 | test-strategy row not retained (P5 PLAN names M5-56 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-01) |
| M5-57 | M5 | test-strategy row not retained (P5 PLAN names M5-57 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-02) |
| M5-58 | M5 | test-strategy row not retained (P5 PLAN names M5-58 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-03) |
| M5-59 | M5 | test-strategy row not retained (P5 PLAN names M5-59 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-04) |
| M5-61 | M5 | test-strategy row not retained (P5 PLAN names M5-61 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-05) |
| M5-62 | M5 | test-strategy row not retained (P5 PLAN names M5-62 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-06) |
| M5-63 | M5 | test-strategy row not retained (P5 PLAN names M5-63 for E16 without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E16-CF-07) |
| NEW-E16-CF-01 | E16-NEW | breaks PLAN.md:1644 (LiveGate 4.2 (2)): the AUTHORIZED condition no longer needs GuardFacts.live_on | RUN | tests/unit/control/test_live_gate.py::test_each_part_of_a_composite_condition_is_required | KILLED |
| NEW-E16-CF-02 | E16-NEW | breaks PLAN.md:1652 (the lva_ binds the package hash): a press with a stale package hash is accepted | RUN | tests/unit/control/test_authority.py::test_a_press_needs_the_fresh_package_hash_and_the_bound_ceilings | KILLED |
| NEW-E16-CF-03 | E16-NEW | breaks PLAN.md:1652 (the audit row is written first): GO LIVE grants before its audit row | RUN | tests/unit/control/test_authority.py::test_an_unwritable_audit_grants_nothing | KILLED |
| NEW-E16-CF-04 | E16-NEW | breaks PLAN.md:1653 (voided by an account or key change): a venue void keeps that venue's vau_ | RUN | tests/unit/control/test_authority.py::test_c12_an_account_or_key_change_voids_only_that_venue | KILLED |
| NEW-E16-CF-05 | E16-NEW | breaks PLAN.md:1650 (withdrawal permission from a FRESH apiRestrictions read): a read older than the page is trusted | RUN | tests/unit/control/test_golive_package.py::test_a_permission_read_older_than_the_page_is_not_fresh | KILLED |
| NEW-E16-CF-06 | E16-NEW | breaks PLAN.md:1659 (if core holds the lock, emergency mode refuses and points to core.sock): it runs anyway | RUN | tests/unit/control/test_emergency_mode.py::test_core_holding_the_lock_is_refused_with_a_pointer_to_core_sock | KILLED |
| NEW-E16-CF-07 | E16-NEW | breaks PLAN.md:1655 (STOP LIVE: immediate): STOP LIVE voids for another reason and sets no stop flag | RUN | tests/unit/control/test_actions.py::test_stop_live_is_immediate_cancels_live_entries_halts_sbox_and_audits | KILLED |
| E16-PACKAGE-LINE-COUNT-9 | E16 | package line count 9: a GO LIVE package of nine (or seven) lines is accepted (the exactly-eight check removed) | RUN | tests/unit/control/test_golive_package.py::test_a_ninth_line_or_a_duplicate_is_refused | KILLED |
| E16-PHRASE-CASE-INSENSITIVE | E16 | phrase case-insensitive (the LIVE TRADING CONFIRMATION compare) | UNKNOWN | - | UNKNOWN (no target: the typed phrase was removed by the user's amendment) |
| E16-EMERGENCY-MODE-OPENS-CORE-DB | E16 | the emergency mode opens a database (sqlite3.connect before it acts; ':memory:' stands for core.db so the run writes nothing) | RUN | tests/hardening/h5/test_protect_kills.py::test_emergency_mode_opens_no_database_while_it_runs | KILLED |
| E16R-L3 | E16R | an unknown withdrawal permission is read as OFF by the LiveGate | EQUIVALENT | - | EQUIVALENT (under its type contract; payload kept, never run or credited) |
| M5-60 | M5 | GO LIVE from uid 1000 in its post-AMENDMENT-5 form: the trader uid 1000 admitted to every core.sock verb (authority verbs included) | RUN | tests/unit/service/test_admin_api.py::test_a_peer_outside_the_matrix_is_refused_before_any_port; tests/unit/service/test_admin_wire.py::test_peer_may_follows_the_matrix_and_never_admits_the_trader | KILLED |
| E17-VERB-BEYOND-LIST | E17 | a verb added beyond the pinned Phase 5 list (orders.manual.submit joins AdminVerb) | RUN | tests/unit/service/test_admin_wire.py::test_the_verb_list_is_pinned_to_4_3_as_amended | KILLED |
| E17-CSRF-REMOVED | E17 | the CSRF check removed (portal paired-device, CSRF and Origin checks, L12) | UNKNOWN | - | UNKNOWN (no target in core until the Phase 17 portal) |
| M5-84 | M5 | a raw exchange code reaches a report (a refused reply's code accepts any text) | RUN | tests/unit/service/test_admin_wire.py::test_replies_round_trip_and_hold_closed_codes_only | KILLED |
| F-01 | F | a reused open cid is accepted | RUN | tests/contract/venue/test_fake_fidelity.py::test_open_duplicate_client_id_is_not_executed_twice | KILLED |
| F-02 | F | a reduceOnly order increases the position (the fill is not clamped to the position) | RUN | tests/contract/venue/test_fake_fidelity.py::test_reduce_only_clamps_remaining_position | KILLED |
| F-03 | F | QUERY_LAG is ignored | RUN | tests/contract/venue/test_fake_fidelity.py::test_query_lag_preserves_truth_and_returns_prior_observation | KILLED |
| F-04 | F | a 'Service Unavailable' request is executed (and still answered 503) | RUN | tests/contract/venue/test_fake_fidelity.py::test_execution_truth_is_independent_of_response | KILLED |
| F-05 | F | z decreases (a TRADE event reports cumulative filled quantity 0) | RUN | tests/contract/venue/test_fake_fidelity.py::test_cumulative_filled_quantity_never_decreases | KILLED |
| F-06 | F | a conditional type is accepted on /order (placed in the normal store as LIMIT) | RUN | tests/contract/venue/test_fake_fidelity.py::test_conditionals_do_not_enter_normal_store | KILLED |
| F-07 | F | dapi weight is counted in a separate pool (one request window per path prefix) | RUN | tests/contract/venue/test_fake_fidelity.py::test_ip_weight_is_shared_between_fapi_and_dapi | KILLED |
| SI6R-M19 | OTHER | UNRESTORED cleared after one read (one of the two reads completes a restore round) | RUN | tests/hardening/h5/test_protect_kills.py::test_positions_reads_alone_never_complete_a_restore_round | KILLED |

### rows/recon.json

| id | group | fault | kind | killing test id | result |
|---|---|---|---|---|---|
| M5-17 | M5-ADOPTED | a drift row flattens a book: an unexplained position MISMATCH proposes an EMERGENCY_CLOSE | RUN | tests/unit/recon/test_recon.py::test_an_unexplained_position_drift_never_flattens; tests/unit/recon/test_compare.py::test_unexplained_position_is_frozen_and_never_automatically_protected_or_closed | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-31 | M5-ADOPTED | a failed algo store read is judged MISSING (a duplicate stop) instead of UNKNOWN (RC-FT10) | RUN | tests/unit/execution/test_protection.py::test_rc_ft10_algo_store_failure_is_unknown_and_places_no_duplicate_stop | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-45 | M5-ADOPTED | a failed read is treated as flat or empty: Recon captures a failed read as a complete empty read | RUN | tests/unit/recon/test_recon.py::test_a_failed_read_is_unknown_never_flat_and_nothing_is_written | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-46 | M5-ADOPTED | entries resume before the recover hold: recon.net.recover_hold_s is not applied after a gap | RUN | tests/unit/recon/test_recon.py::test_rc_ft11_e5_entries_resume_only_after_stable_reads_and_the_recover_hold; tests/unit/recon/test_recon.py::test_an_inconsistent_full_read_resets_the_stable_count | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-47 | M5-ADOPTED | the stream buffer is released before the FULL run (released at the OPENED hint) | RUN | tests/unit/recon/test_recon.py::test_rc_ft11_silent_stream_gap_buffers_then_full_then_release | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-48 | M5-ADOPTED | a duplicated fill row is counted twice: the reconciliation model no longer refuses a repeated native trade id | RUN | tests/unit/recon/test_recon.py::test_rc_ft12_a_fill_delivered_twice_is_one_fill; tests/unit/recon/test_compare.py::test_duplicate_native_fill_ids_are_not_counted_twice | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-49 | M5-ADOPTED | probes storm during an outage: the probe backoff never grows past one second | RUN | tests/unit/recon/test_recon.py::test_rc_ft13_network_down_backs_off_and_runs_full_over_the_outage; tests/unit/recon/test_recon.py::test_rc_ft14_a_ban_sends_nothing_and_throttling_stops_only_light_polls | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-50 | M5-ADOPTED | an orphan entry of ours is not cancelled: the D14 orphan entry is adopted instead of cancelled by its own id | RUN | tests/hardening/h5/test_recon_kills.py::test_m5_50_an_orphan_entry_of_ours_is_cancelled_by_its_own_id_never_the_foreign | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-51 | M5-ADOPTED | N13 queries are skipped before a dispatch on the symbol | RUN | tests/unit/recon/test_recon.py::test_rc_ft18_old_backup_orphan_is_cancelled_by_id_after_n13_and_foreign_is_untouched | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-52 | M5-ADOPTED | a WITHDRAW does not halt (the D5 withdraw verdict voids LIVE but never halts) | RUN | tests/unit/recon/test_recon.py::test_rc_ft21_withdraw_halts_voids_live_and_protection_continues; tests/unit/recon/test_recon.py::test_rc_ft21_funding_explained_drift_is_adopted_not_halted | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-53 | M5-ADOPTED | the quarantine releases before recon.absent.quarantine_s (two stable reads suffice) | RUN | tests/unit/recon/test_recon.py::test_rc_ft30_v2_the_quarantine_releases_only_after_60_s_and_two_stable_reads | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-54 | M5 | no resync after a gap: a relay GAP makes the venue STALE but starts no new buffered epoch | RUN | tests/unit/adapters/binance/test_user_stream.py::test_a_relay_gap_makes_the_venue_stale_and_starts_a_new_buffered_epoch | KILLED (train 5, this repair) |
| M5-54-E13 | M5-ADOPTED | a late order after ABSENT is not adopted and protected: the quarantine never takes the late binding (FT30) | RUN | tests/unit/recon/test_recon.py::test_rc_ft30_late_order_is_frozen_then_adopted_and_protected | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-55 | M5 | cross-type ordering by T instead of E: the RC-12 snapshot cut compares the transaction time T | RUN | tests/unit/recon/test_compare.py::test_rc12_cross_type_cut_uses_exchange_event_e_and_never_transaction_t | KILLED |
| M5-55-E13 | M5-ADOPTED | a liquidation is not an EXCHANGE_FAULT input: a LIQUIDATION closure is dropped from the pass's trip input | RUN | tests/unit/recon/test_recon.py::test_rc_ft19_full_adl_is_classified_and_a_liquidation_is_an_exchange_fault_input; tests/hardening/h5/test_recon_kills.py::test_m5_55_e13_a_liquidation_closure_alone_is_an_exchange_fault_input | KILLED (owner-adopted payload; ROOT disposition open) |
| M5-31-E3 | M5 | E3 role of M5-31 not retained (PLAN.md:1211 names it without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E3-CF-01) |
| M5-45-E3 | M5 | E3 role of M5-45 not retained (PLAN.md:1211 names it without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E3-CF-02) |
| M5-46-E3 | M5 | E3 role of M5-46 not retained (PLAN.md:1211 names it without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E3-CF-03) |
| M5-47-E3 | M5 | E3 role of M5-47 not retained (PLAN.md:1211 names it without a payload) | UNKNOWN | - | UNKNOWN+NEW (NEW-E3-CF-04) |
| NEW-E3-CF-01 | E3-NEW | a missing required store read emits no UNKNOWN verdict (breaks PLAN.md:1208 RP-4 and 1215 'decide nothing with a default when a read is missing') | RUN | tests/unit/recon/test_compare.py::test_missing_required_read_is_unknown_on_an_account_without_tracked_keys | KILLED |
| NEW-E3-CF-02 | E3-NEW | build_account_state labels an unreconciled account reconciled (breaks PLAN.md:1194 'build_account_state() (P4 H5-04: reconciled=True, durable=True)' for a consistent read only) | RUN | tests/unit/recon/test_decisions.py::test_foreign_position_is_in_account_risk_without_fabricated_wallet_or_trade | KILLED |
| NEW-E3-CF-03 | E3-NEW | build_account_state labels a process-local account durable (breaks PLAN.md:1194 'durable=True' only for a durable lifetime) | RUN | tests/unit/recon/test_decisions.py::test_durable_requires_explicit_lifetime_and_same_observation | KILLED |
| NEW-E3-CF-04 | E3-NEW | a ReconReport carries an empty positions array for an unread or incomplete positions read (breaks PLAN.md:1194 'ReconReport (null when unknown)') | RUN | tests/unit/recon/test_decisions.py::test_report_keeps_unknown_arrays_null_and_never_labels_proposals_repaired | KILLED |
| M5-41 | M5 | test-strategy row not retained (no plan task names M5-41) | UNKNOWN | - | UNKNOWN+NEW (NEW-E13-CF-01) |
| M5-42 | M5 | test-strategy row not retained (no plan task names M5-42) | UNKNOWN | - | UNKNOWN+NEW (NEW-E13-CF-02) |
| M5-43 | M5 | test-strategy row not retained (no plan task names M5-43) | UNKNOWN | - | UNKNOWN+NEW (NEW-E13-CF-03) |
| M5-44 | M5 | test-strategy row not retained (no plan task names M5-44) | UNKNOWN | - | UNKNOWN+NEW (NEW-E13-CF-04) |
| NEW-E13-CF-01 | E13-NEW | AccountReader serves an account older than recon.account_max_age_ms (breaks PLAN.md:1547 'Staleness beyond recon.account_max_age_ms gives CALC_FAILURE upstream') | RUN | tests/unit/recon/test_account_reader.py::test_the_reconciled_account_is_served_and_goes_stale_after_its_age | KILLED |
| NEW-E13-CF-02 | E13-NEW | a leftover stop is cancelled after one flat read (breaks PLAN.md:1552 'recon.flat_reads 2') | RUN | tests/unit/recon/test_recon.py::test_rc_ft19_full_adl_is_classified_and_a_liquidation_is_an_exchange_fault_input | KILLED |
| NEW-E13-CF-03 | E13-NEW | a durable book's entry is not refused RISK.STATE_NOT_RESTORED before S9 (breaks PLAN.md:1558 'RISK.STATE_NOT_RESTORED until S9') | RUN | tests/unit/recon/test_recovery.py::test_risk_state_not_restored_until_s9 | KILLED |
| NEW-E13-CF-04 | E13-NEW | an unresolved hold never halts at recon.max_resolve_s (breaks PLAN.md:1552 'recon.max_resolve_s 120' and the FT21 v2 test of PLAN.md:1555) | RUN | tests/unit/recon/test_recon.py::test_rc_ft21_unexplained_drift_is_inconsistent_then_halted_after_max_resolve | KILLED |
| E13-FLATTEN-ON-DRIFT | E13 | flatten on drift: a PROTECT proposal closes the position instead | IN_SUITE | tests/hardening/h4/test_drift_mutations.py::test_m11_a_protect_that_flattens_is_caught | IN_SUITE |
| E13-FOREIGN-POSITION-PROTECTED | E13 | a foreign position protected: the model proposes PROTECT for a position it cannot attribute to our trade | RUN | tests/unit/recon/test_compare.py::test_unexplained_position_is_frozen_and_never_automatically_protected_or_closed | KILLED |
| E8-LICENCE-WITHOUT-PHASE-GATE | E8 | a licence minted without phase_gate (LiveLockOpen without the native phase gate) | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m10_live_lock_open_without_the_native_phase_gate_is_reported[without-phase-gate] | IN_SUITE |
| E8-COINM-ALGO-VERIFIED | E8 | a COIN-M algo marked verified (BN-CM-ALGO-NEW algo_params_verified True) | RUN | tests/unit/adapters/binance/test_trade_endpoints.py::test_coin_m_algo_unknown_parameters_never_become_verified_by_candidate_enabled_flag | KILLED |
| E9-LISTENKEY-DELETE | E9 | DELETE listenKey: a listenKey DELETE row in the core Binance builder or stream table | IN_SUITE | tests/hardening/h3/test_tripwire_mutations.py::test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused[um-listen-key-delete]; tests/hardening/h3/test_tripwire_mutations.py::test_m05_a_batch_or_listen_key_delete_row_in_the_core_builder_table_is_refused[stream-table-listen-key-delete-literal-eval] | IN_SUITE |
| E9-SILENCE-ON-DATA-FRAMES | E9 | silence judged on data frames: only a FRAME refreshes the hub's last inbound time | RUN | tests/unit/adapters/binance/test_user_stream.py::test_silence_is_judged_on_every_message_and_ends_the_connection | KILLED |
| E9R-U9 | E9R | a new epoch keeps the stale buffer of the old one | RUN | tests/hardening/h5/test_recon_kills.py::test_e9r_u9_a_gap_drops_the_old_epochs_buffer_and_releases_only_the_new_one | KILLED (train 5, this repair) |
| E9R-U10 | E9R | a held-buffer overflow is not a gap | RUN | tests/hardening/h5/test_recon_kills.py::test_e9r_u10_a_held_buffer_overflow_is_a_gap_never_an_unbounded_hold | KILLED |
| E9R-S2 | E9R | a GAP of another venue is accepted by the per-venue stream decoder | RUN | tests/hardening/h5/test_recon_kills.py::test_e9r_s2_a_gap_of_another_venue_is_refused_by_the_per_venue_decoder | KILLED |
| E9R-R4 | E9R | a hedge-mode position row is accepted | RUN | tests/unit/adapters/binance/test_recon_reads.py::test_a_hedge_mode_row_is_refused_and_algo_specials_follow_parse_orders | KILLED |
| E9R-R6 | E9R | fill join lookups are unbounded | RUN | tests/hardening/h5/test_recon_kills.py::test_e9r_r6_a_fill_join_beyond_its_lookup_bound_is_partial_and_sends_no_lookup | KILLED |
| E9R-R7 | E9R | a full forceOrders page is counted complete | RUN | tests/unit/adapters/binance/test_recon_reads.py::test_a_full_page_of_every_windowed_read_is_partial_and_one_less_is_complete | KILLED |
| MV17R-M09 | MV17R | any gate channel failure is classified as connect (NOT_SENT) | RUN | tests/unit/adapters/test_gate_face_errors.py::test_a_failure_after_the_connect_is_indeterminate_never_not_sent | KILLED |
| MV17R-M20 | MV17R | OKX contracts below minSz are accepted as a size | RUN | tests/hardening/h5/test_recon_kills.py::test_mv17r_m20_okx_contracts_below_min_size_are_never_a_size | KILLED |
| MV17R-M23 | MV17R | an OKX net SL+TP conditional is read as our protective stop | RUN | tests/hardening/h5/test_recon_kills.py::test_mv17r_m23_a_two_sided_conditional_is_never_read_as_our_protective_stop | KILLED |
