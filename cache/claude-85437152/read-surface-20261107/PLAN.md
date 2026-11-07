# Claude 85437152: one read-surface integration of PR83/85/87/89/97 (2026-11-07)

Branch `claude/p5-read-surface`, cut from `origin/claude/train-20261107a` 51da28087
(main + train5 carrier 966bbe112 + PR98 b4e0f3217 + PR141 3b4e2213b with PR104/105/107/108).
Lease: Root disposition `ROOT_CLAUDE_LEGACY_DRAFT_DISPOSITION.json` (claude_file_lease).
Not edited: app.py, oms.py, risk_publication.py, Root vault/supervisor/linux_gate, durable_repository.py
(Codex PR134). Needed changes there go to PROPOSED_DELTAS_FOR_ROOT.md.

## What each PR still adds over the base (git diff base..head and per-commit stats)

| PR | head | already on base | still unmerged goal | port |
|---|---|---|---|---|
| 83 | f194f8482 | orders/fills/journal LIVE reads, AdminReadRepository, compose_admin/AdminServerFactory, api.py, runtime.core_writer (via PR76/78/81/82); reads now on the mode=ro ReaderThread with cancel-aware deadline (PR105/107/108/141) | live.status + risk.status in StoreAdminReads (same code as 89/97); native Core1001/Portal1002 witness tests/unit/service/test_admin_native.py (612 lines, Root-runner script, no pytest test functions); composition test "never invents authority or financial state" | live/risk via 89/97 below; native witness copied byte-identical; composition test adapted |
| 85 | 94a3be697 | nothing (its admin_reads/test_admin_* diffs are merges of 89/97/fills/journal) | control_fallback_codec.py + test_control_fallback_codec.py (Root stack 129..142 carries the same codec bytes and an 18-line-shorter test) | codec + tests, then fixes |
| 87 | 9397474c9 | its admin.py/fills/journal deltas are older versions of base code | native_risk_reads.py (NativeRiskReads), observe_head in risk_publication.py (Root file, NOT ported), test_native_risk_reads.py | rewritten read path (below), authors' tests kept and adapted |
| 89 | cba0d47a4 | nothing | live.status projection from AuthorityState + test_admin_live_status.py | port + fixes |
| 97 | b8d3827ad | nothing | risk.status projection through typed RiskReadPort + test_admin_risk_status.py | port + own review + fixes |

Overlap: Root stack 129..142 also merged the OLD 89/97 admin_reads.py bytes and changes
admin_composition.py (compose_admin(store, *, authority=None), SafetyRuntime in AdminServerFactory).
I keep those call shapes (StoreAdminReads(owner, *, timeout_ms, authority=None, risk=None),
compose_admin(store, *, authority=None, ...)) so the later train resolves by taking these read-surface
bytes plus Root's SafetyRuntime factory body.

## Findings and fixes (order of work)

1. PR83 MAJOR (reads on the single writer; timed-out read kept running): already fixed on the base by
   PR105/107/108/141 (ReaderThread, admission, check() deadline, cancellation). Kept and re-witnessed by
   the existing isolation and real-clock long-history tests; the new risk read also runs on that reader.
2. PR83 MINOR (tamper silently UNAVAILABLE): StoreAdminReads gets an optional integrity observer
   (integrity: Callable[[str], None] | None), called with a closed code on AuditIntegrityError; the reply
   stays UNAVAILABLE, nothing is written by the read. compose_admin passes it through; production binding
   to the service log is a proposed app.py delta for Root.
3. PR87 BLOCKER + MAJOR + minors: RiskReadPort.states() becomes async. NativeRiskReads runs ONE
   operation on the core writer's ReaderThread (off the event loop, admission-limited, cancel-aware):
   bounded acquire(timeout=remaining) of the publication lock (never an unbounded wait), capture of the
   published root+digest, release; then in the same mode=ro snapshot verify_new() and compare the newest
   risk_publication row (digest of its stored body) with the captured digest. No writer job is queued
   (no observe_head, no runtime.core_writer probe on the read path). Tests: real held lock returns
   UNAVAILABLE within the real budget; ManualClock advanced inside the read hits the deadline branches.
4. PR89 minors: rows say what they are (stop_live_this_process, emergency_this_process; the
   authority's flags are process memory, durable voids live in core.db/fallback); a test holds an actual
   restored lva_ so live_authorized=True is observed and no lva_ id is projected.
5. PR85 MAJOR test gap: two-row chains with each row check damaged (hash, previous, seq, head count,
   non-canonical row, format, capacity, refused action, live_authorized key), each expecting exactly
   SinkFailureError CONTROL_FALLBACK_CHAIN. Minors: decode maps torn/non-JSON rows and stored-row payload
   refusals to SinkFailureError; stored notes are not bounded by now (a backward wall-clock step keeps
   the journal readable), encode_note still refuses a future note.
6. PR97 own review: same sync-on-loop defect as 87 (fixed by 3); projection reads facts only.
7. Train-6 test debt: test_reader_thread.py DbJournal 500 (the one left after PR141), isolation
   runtime.journal.reserve (500), test_admin_{reads,fills,journal}.py writer commits and projection read
   rigs move to FUNCTIONAL_JOURNAL_WAIT_MS; budgets that are the subject stay (timeout_ms=1, validation
   values, read-budget subjects, the composed 500 ms runtime and the long-history 500 ms tests).

## Checks
ruff check / ruff format --check / mypy --strict on changed files; Docker legs (at most 3 runs, slot rule)
on the changed tests + tests/unit/service + tests/unit/store + tests/architecture. No product code is
moved or renamed, so tests/hardening is in scope only if an H5 anchor names a changed line (checked by grep).

## Results (2026-11-07, pushed claude/p5-read-surface 7a47b8ba8)
Commits: 12980158a codec (PR85), d4148d106 read surface (PR83/87/89/97), 02e152be0 functional waits,
5a010d566 head SQL into Store (AR-R-01), 7a47b8ba8 annotation (WLW-3).
- Local (Windows, pure): codec tests 37 passed; 12/12 codec decode mutants killed.
- Leg A C85-READSURF-A on 02e152be0, scope tests/unit/service tests/unit/store tests/architecture:
  2980 passed, 1 failed (import contract AR-R-01: sqlite3 in native_risk_reads). legA-run1.log
- Leg B C85-READSURF-B same source/scope: 2980 passed, same 1 failed. legB-run1.log
- Leg A C85-READSURF-A2 on 5a010d566, tests/architecture + 8 affected admin/risk service files:
  1522 passed, 10 failed, all tests/architecture/test_working_limits_writers.py (WLW-3, the
  module-level `type _Captured` alias). legA-run2.log
- 7a47b8ba8: local static re-check test_working_limits_writers.py + import contracts 150 passed.
  Docker run budget (3) used: a leg A/B confirmation of 7a47b8ba8 is still OPEN (train gate).
