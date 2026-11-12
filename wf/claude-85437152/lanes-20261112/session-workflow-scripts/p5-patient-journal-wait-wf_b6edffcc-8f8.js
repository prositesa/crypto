export const meta = {
  name: 'p5-patient-journal-wait',
  description: 'Repair the DB_WRITE_FAILED test-flake class: patient journal wait in functional tests, one review, fixes, then adapt H5',
  phases: [
    { title: 'Implement', detail: 'claude/p5-patient-journal-wait from main' },
    { title: 'Review', detail: 'one independent non-author review' },
    { title: 'Fix', detail: 'apply the review' },
    { title: 'H5', detail: 'drop the H5 patient twins on top of the repair' },
  ],
}

const COMMON = `
Project rules you must follow (CLAUDE.md/AGENTS.md are already in your context): no secret in any file; never push to codex/* branches; never force-push; commit messages end with the line
"Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>". Read and write project text with explicit UTF-8. Do NOT edit docs/HANDOFF.md or docs/spec/readme-answers.md (the main session does that).
Docker legs (6 slots shared with other assistants): from your worktree run
  C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <LABEL> -- <paths>
If all 6 slots are busy, wait (check with: docker ps --format "{{.Names}}" | grep -c "^trader-linux-slot-"). Never run the full gate. Never run anything on the router.
Static checks: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check <files>; ... -m ruff format --check <files>; for mypy use MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <changed test files>.
pytest reserves the parameter name "request"; never use it in parametrize.
`

const EVIDENCE = `
DIAGNOSIS (established by the main session; cite it, do not redo it):
- Product: DbJournal(owner, timeout_ms=...) calls WriterThread.call(op, wait_timeout_ms=timeout_ms) -> future.result(timeout=ms/1000); a TimeoutError is normalised to SinkFailureError("DB_WRITE_FAILED") "from None" (src/trader/store/journal_db.py _io). ExecutionStoreRuntime(clock, journal_timeout_ms=...) builds DbJournal/IntentRepository with that budget; oms.py bounded writes use the same budget. The product value is the plan key exec.journal.db_timeout_ms = 500 (.cache/p5-design/PLAN.md:1251) and MUST NOT change.
- Whole-gate failures (fingerprint 17c43ab4, ~12 in Claude's TRAIN1/TRAIN3 gates, more in Codex's PR95/98/106/108/127 gates) are tests that pass 500 ms (the product value) as their rig budget.
- A full-suite diagnostic leg (local only) caught a real one: test_engine.py::test_preflight_that_reaches_the_cutoff_never_hands_the_frame_to_the_gate[False], DbJournal.reserve, queue wait 0.3 ms, the writer thread sat inside src/trader/store/connection.py:399 'conn.execute("COMMIT")' (FULL synchronous -> fsync) for the whole 500 ms; no GC overlapped the wait; only 3 threads in the process. Slow samples (claim_sent 342 ms / 170 ms) are in the same COMMIT. In isolated runs of tests/unit/execution 676 of 685 bounded calls finish under 50 ms.
- Conclusion: the failing tests are functional tests whose subject is NOT the wait budget; an fsync stall of the laptop's Docker volume during COMMIT exceeds the product's 500 ms caller wait and turns them into timing tests. The repair is test-side only.
`

const IMPL = `${COMMON}
${EVIDENCE}
TASK: implement the repair on a NEW branch claude/p5-patient-journal-wait.
In your isolated worktree: git fetch origin; git checkout --detach origin/main. When done: git push origin HEAD:refs/heads/claude/p5-patient-journal-wait (create only; the branch must not exist yet - if it exists, stop and report).

1. Add ONE shared test-only constant, e.g. FUNCTIONAL_JOURNAL_WAIT_MS: Final = 30_000, in an existing shared test-support module if one fits (look under tests/ for a helpers/support module already imported by tests/unit/execution and tests/unit/store), otherwise a new small module (for example tests/support/journal_wait.py with an __init__.py if the package needs one). It must import nothing from trader/trader_domain (import-linter contracts read test imports). It must NOT live under tests/safebox or tests/invariants (pinned by src/trader_safebox/data/MANIFEST.toml), and must not touch tests/conftest.py. Its docstring states, briefly and plainly: the product budget stays exec.journal.db_timeout_ms 500 (plan line); functional tests use this patient caller wait because a FULL-sync COMMIT on a loaded development volume was measured blocking 500 ms (the evidence above, one line); tests whose SUBJECT is the wait budget keep their own small budget with a deterministic block.
2. Find every test site that gives the Core writer / journal a caller wait budget: ExecutionStoreRuntime(..., journal_timeout_ms=N), DbJournal(..., timeout_ms=N), EmergencyReplay(..., db_timeout_ms=N), IntentRepository(..., timeout_ms=N), StoreAdminReads(..., timeout_ms=N), StoreControlAudit(..., timeout_ms=N), and any rig helper that forwards such a value (grep widely: journal_timeout_ms, db_timeout_ms, timeout_ms=, wait_timeout_ms=). Expected about 90 sites in about 37 files.
3. For each site decide CHANGE or KEEP:
   - CHANGE (use the constant) when the value is only the rig's wait and the test's subject is something else.
   - KEEP when the test exercises the timeout or the budget itself (a deliberately blocked writer expecting DB_WRITE_FAILED / TimeoutError, e.g. tests/unit/execution/test_ejournal.py with timeout_ms=20 and a block event), when the exact number is asserted or checked to propagate (e.g. a test asserting store.journal_timeout_ms == 777 or settings wiring), or when the test checks validation of the value (zero, negative, bool).
   - Read each test body before deciding; a test that blocks the writer and waits for a timeout would now wait 30 s: KEEP it.
   - DO NOT TOUCH these four files at all (they are open in Codex's PRs; the same change comes later on another branch): tests/unit/execution/test_engine.py, tests/unit/service/test_admin_fills.py, tests/unit/service/test_admin_journal.py, tests/unit/service/test_admin_reads.py.
   - Do not change busy_timeout_ms (no evidence for it), product source under src/, any assertion, any payload, or any test's control flow; only the budget argument changes (plus the import of the constant).
4. Check that no test or architecture rule pins the bytes/AST/sha256 of a file you changed (grep tests and src for the changed file names next to sha256/AST pins; MANIFEST covers only safebox/invariants). If one does, report it instead of editing the pin.
5. Run: ruff check + ruff format --check + mypy --strict on the changed files; then Docker leg A on [all changed test files + tests/architecture] (label PJW-A-<sha9>), and if GREEN, leg B on the same (label PJW-B-<sha9>). At most 3 Docker runs total. Commit first, run on the committed tree.
6. Commit message: "test: functional tests wait patiently for the Core writer (DB_WRITE_FAILED flake class)" plus a short body with the evidence and the KEEP rule.
Return the structured result. In sites_kept list EVERY kept site with its reason; in sites_changed give the count per file.`

const RESULT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'BLOCKED'] },
    head: { type: 'string' },
    branch: { type: 'string' },
    summary: { type: 'string' },
    sites_changed: { type: 'string' },
    sites_kept: { type: 'string' },
    legs: { type: 'string' },
    open: { type: 'string' },
  },
  required: ['status', 'head', 'branch', 'summary', 'legs', 'open'],
}

const VERDICT = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['HIGH', 'MEDIUM', 'LOW'] },
          file: { type: 'string' },
          problem: { type: 'string' },
          required_fix: { type: 'string' },
        },
        required: ['severity', 'file', 'problem', 'required_fix'],
      },
    },
    leg: { type: 'string' },
  },
  required: ['verdict', 'findings', 'leg'],
}

phase('Implement')
const impl = await agent(IMPL, { label: 'implement', phase: 'Implement', schema: RESULT, isolation: 'worktree' })
if (!impl || impl.status !== 'DONE') {
  return { impl, stopped: 'implementation not DONE' }
}

phase('Review')
const REVIEW = `${COMMON}
${EVIDENCE}
You are the ONE independent non-author reviewer of branch claude/p5-patient-journal-wait (head ${impl.head}), whose goal is: functional tests use one shared patient caller wait for the Core writer instead of the product's 500 ms, so an fsync stall during COMMIT cannot fail them; the product budget is unchanged; tests whose subject is the timeout/budget keep small budgets.
Read-only: no edits, commits or pushes to any branch. You may create a detached worktree of origin/claude/p5-patient-journal-wait for ONE Docker leg A run (label RV-PJW-A-<sha9>) on the changed test files + tests/architecture, then remove that worktree.
Check, with file:line evidence:
1. Any CHANGED site whose test actually exercises the timeout or the budget (a blocked writer expecting DB_WRITE_FAILED/TimeoutError, a test asserting the number, a validation test) - that would weaken a test (HIGH).
2. Any MISSED functional site with a 500 ms (or 777/2000) Core-writer wait outside the four excluded files (tests/unit/execution/test_engine.py, tests/unit/service/test_admin_{fills,journal,reads}.py) (MEDIUM).
3. Any assertion, payload, control-flow, busy_timeout or src/ change (HIGH).
4. The constant's module: no trader imports, not under tests/safebox or tests/invariants, not tests/conftest.py, honest docstring (LOW/MEDIUM).
5. Any sha256/AST pin of a changed file that the change breaks (HIGH).
6. Whether the KEEP list (from the author: ${JSON.stringify(impl.sites_kept || '').slice(0, 4000)}) is right.
Author summary: ${JSON.stringify(impl.summary).slice(0, 3000)}`
const review = await agent(REVIEW, { label: 'review', phase: 'Review', schema: VERDICT })

let fixed = impl
if (review && review.verdict !== 'ACCEPT' && review.findings && review.findings.length) {
  phase('Fix')
  const FIX = `${COMMON}
${EVIDENCE}
Apply this independent review to branch claude/p5-patient-journal-wait (head ${impl.head}). In your isolated worktree: git fetch origin; git checkout --detach origin/claude/p5-patient-journal-wait.
Review: ${JSON.stringify(review).slice(0, 12000)}
Fix every finding you agree with; for any you disagree with, give the concrete reason. Same constraints as the original task: never touch tests/unit/execution/test_engine.py or tests/unit/service/test_admin_{fills,journal,reads}.py, no src/ change, no assertion change.
Then ruff/format/mypy on changed files and Docker leg A then leg B on [changed test files + tests/architecture] (labels PJWF-A-<sha9>, PJWF-B-<sha9>), at most 3 runs. Commit and push as a fast-forward: git push origin HEAD:refs/heads/claude/p5-patient-journal-wait.`
  fixed = await agent(FIX, { label: 'fix', phase: 'Fix', schema: RESULT, isolation: 'worktree' })
  if (!fixed || fixed.status !== 'DONE') {
    return { impl, review, fixed, stopped: 'fix not DONE' }
  }
}

phase('H5')
const H5 = `${COMMON}
${EVIDENCE}
The repair branch claude/p5-patient-journal-wait is at ${fixed.head}. The H5 mutation round branch claude/p5-h5-mutation-round (head 715ff13e5, PR133, tests/hardening/h5 only) added "patient twins" in tests/hardening/h5/test_patient_kills.py for the seven RUN rows whose original killing tests wait 500 ms for the Core writer (M5-04, M5-07, NEW-E11-CF-03/05/06/09/16; check the rows for the exact ids). Each twin re-runs the original test with the rig's wait monkeypatched from 500 ms to 30 s and REFUSES (ValueError) if the rig asks for any other budget. After the repair, those original tests already use the shared patient wait, so the twins would refuse.
In your isolated worktree: git fetch origin; git checkout --detach origin/claude/p5-h5-mutation-round. Merge the repair: git merge --no-ff origin/claude/p5-patient-journal-wait (ordinary merge commit; resolve nothing by dropping either side).
Then:
1. For each of those seven rows whose original killing test is now patient (it is in a file the repair changed), point the row's killing nodes back to the ORIGINAL test node(s) the twin wrapped, and delete the twin. If an original test is in one of the four files the repair did not touch (tests/unit/execution/test_engine.py, tests/unit/service/test_admin_{fills,journal,reads}.py), KEEP its twin and its row unchanged and say so.
2. If test_patient_kills.py ends up empty, delete it; keep the catalogue strict (tests/hardening/h5/catalogue.py loads; anchors unique).
3. Update notes of the changed rows to say the original node is patient since the repair (one line), nothing else.
4. Run the changed rows through the real H5 round on both legs: Docker leg A then leg B on tests/hardening/h5 (labels H5PJW-A-<sha9>, H5PJW-B-<sha9>; each takes about 30 minutes; at most 3 runs).
5. Update the table C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/H5-TABLE.md (git-ignored; keep the previous one as H5-TABLE-715ff13e5.md): rows changed, legs, and that PR133 now depends on the repair PR.
6. Commit ("test(h5): kill the seven writer-wait rows with their original, now patient, tests") and push as a fast-forward: git push origin HEAD:refs/heads/claude/p5-h5-mutation-round.`
const h5 = await agent(H5, { label: 'h5-adapt', phase: 'H5', schema: RESULT, isolation: 'worktree' })

return { impl, review, fixed, h5 }
