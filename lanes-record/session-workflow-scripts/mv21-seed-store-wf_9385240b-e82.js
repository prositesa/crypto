export const meta = {
  name: 'mv21-seed-store',
  description: 'Build the MV21 durable per-venue last-reconciled account seed store, one independent review, fixes',
  phases: [
    { title: 'Build', detail: 'design against existing tables and open PRs, implement, focused legs' },
    { title: 'Review', detail: 'one independent review' },
    { title: 'Fix', detail: 'apply the review findings, legs again' },
  ],
}

const REPO = 'C:/Users/NSDAA/CRYPTO'
const LEASED = 'C:/Users/NSDAA/AppData/Local/Temp/c85/cleanup/codex_leased_files.txt'
const COMMON = `
You work for Claude 85437152 on the project in ${REPO} (read AGENTS.md rules already injected). Today 2026-11-07. Owner of this task: Claude 85437152 (MV21, user decision 2026-11-06).
BRANCH: claude/p5-mv21-seed-store, cut from origin/claude/p5-mv21-registry (a55bbaed7, PR145, the MV21 library slice). Work in your own git worktree; commit small; push the branch to origin (never force-push; never push any other branch; never touch main, docs/HANDOFF.md or docs/spec/readme-answers.md; open no PR).
FORBIDDEN FILES: every file listed in ${LEASED} (files changed by Codex's or Kimi's open PRs, e.g. src/trader/store/migrate.py, journal_db.py, runtime.py, writer_thread.py, connection.py, repos/models.py, repos/order_machine.py, src/trader/sys/service/app.py). PR134 adds migration 0005_order_machine.sql, so a new migration would clash: prefer NO migration.
THE GOAL (MV PLAN MV-0 and fault M21-3; plan files under ${REPO}/.cache, the MV plan design note ${REPO}/.cache/mv-impl/MV21/DESIGN.md lines 140-160): src/trader/sys/venues/registry.py RetainedAccountReader takes optional seed: Mapping[RiskBook, AccountState] and persist: Callable[[RiskBook, AccountState], None]. Build the durable store behind them: for each (venue, book) the newest RECONCILED AccountState survives a restart (kill -9 included) and seeds the reader at start, so a venue that is UNKNOWN at boot still counts its exposure in full at its last reconciled quantities. persist is called synchronously from Recon._project on core's event loop: it must only hand off to the Store's single writer (non-blocking; never write in place, never block the loop), coalescing so only the newest account per (venue, book) is written; a failed write must never be silently treated as success (fail closed per the store's existing error model). Candidate existing home without migration: account_snapshot (src/trader/store/migrations/0001_core.sql around line 640, LIVE book only) plus position; check whether it can carry venue and every book the reader needs; if it cannot, find another existing facility and explain; a migration only if nothing fits, and then stop and report instead of writing it.
TESTS: unit tests plus a product kill -9 witness against the real Store in a child process (existing pattern: tests/unit/sys/venues/mv21_start_child.py, tests/unit/store/e4_crash_child.py) showing the seed survives and the UNKNOWN venue's exposure is counted after restart; a mutation test killing M21-3 (exposure dropped) and one for a persist that blocks the loop. AGENTS.md section 4 three rules: functional rigs use FUNCTIONAL_JOURNAL_WAIT_MS (tests/support/journal_wait.py); run tests/hardening before moving/renaming product code; test read paths with a real clock at production-sized data. Never use the parametrize name "request".
CHECKS: ruff check, ruff format --check, mypy --strict on changed files (C:/Python314/python.exe -I -m ... inside the worktree or the gate tools). Docker legs only via C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <L> -- <paths> from your worktree, at most 3 runs in total, each started only when "docker ps --format {{.Names}} | grep -c trader-linux-slot" shows 3 or fewer busy (wait otherwise). Scope: tests/unit/sys/venues, your new tests, tests/architecture, tests/unit/store. No full gate, no router.`

const RESULT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'BLOCKED'] },
    branch: { type: 'string' }, head: { type: 'string' },
    summary: { type: 'string' }, legs: { type: 'string' },
    files_touched: { type: 'string' }, open: { type: 'string' },
  },
  required: ['status', 'branch', 'head', 'summary', 'legs', 'files_touched', 'open'],
}
const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'file', 'problem', 'fix'] } },
  },
  required: ['verdict', 'findings'],
}

phase('Build')
const built = await agent(`${COMMON}
TASK: design and build it. Before coding, write the design (chosen table, hand-off path to the writer, coalescing, failure model, seed load at start, what the service must wire later in app.py, which is Codex's) to ${REPO}/.cache/mv-impl/MV21/SEED-DESIGN.md (git-ignored shared cache; that is the only file outside your worktree you may write). Then implement, test, run the checks and legs, push, and report.`, { label: 'build:seed-store', phase: 'Build', schema: RESULT, isolation: 'worktree' })

if (!built || built.status !== 'DONE') return { built }

phase('Review')
const review = await agent(`${COMMON}
TASK: you are the ONE independent reviewer of branch claude/p5-mv21-seed-store at ${built.head} (diff against origin/claude/p5-mv21-registry). Read-only: do not edit, commit or push. Check correctness against MV-0/M21-3, the non-blocking hand-off and coalescing, crash safety (kill -9 between hand-off and commit; torn or stale rows; a seed older than a newer reconciled read), fail-closed behaviour on write errors, book/venue scoping (no cross-venue or cross-book leak), forbidden files untouched, the test quality (would the mutations really fail; real Store; the three AGENTS.md test rules), and that nothing claims more than it does. You may run focused pytest yourself only through the linux_gate legs (at most 1 run, same slot rule). Author's report: ${JSON.stringify(built)}`, { label: 'review:seed-store', phase: 'Review', schema: REVIEW })

if (!review || review.verdict === 'ACCEPT') return { built, review }

phase('Fix')
const fixed = await agent(`${COMMON}
TASK: apply this independent review to branch claude/p5-mv21-seed-store (head ${built.head}): fix every finding you agree with, explain each you reject. Then checks and legs (at most 2 runs), push a fast-forward, report. Review: ${JSON.stringify(review)}`, { label: 'fix:seed-store', phase: 'Fix', schema: RESULT, isolation: 'worktree' })

return { built, review, fixed }
