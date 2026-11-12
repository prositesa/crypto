export const meta = {
  name: 'p5-read-surface-integration',
  description: 'Port Codex-released PR83/85/87/89/97 read surfaces onto train 6b, fix their review findings and patient test waits, one review, fixes',
  phases: [
    { title: 'Build', detail: 'plan the unmerged delta of each PR, port, fix findings, legs' },
    { title: 'Review', detail: 'one independent integrated review' },
    { title: 'Fix', detail: 'apply the review, legs again' },
  ],
}
const REPO = 'C:/Users/NSDAA/CRYPTO'
const DISP = REPO + '/.cache/p6-full-closure/phase56-pr-closure-20261107/ROOT_CLAUDE_LEGACY_DRAFT_DISPOSITION.json'
const OUT = REPO + '/.cache/claude-85437152/read-surface-20261107'
const COMMON = `
You work for Claude 85437152 on ${REPO} (AGENTS.md rules are injected). Today 2026-11-07. The user wants phases 5 and 6 closed today by Claude and Codex together.
SCOPE AND OWNERSHIP: Codex (Root 01a187fc) released five old Phase 5 drafts to Claude: PR83 f194f8482 (E17 Store-backed admin read projections), PR85 94a3be697 (control fallback codec), PR87 9397474c9 (native risk reads), PR89 cba0d47a4 (LIVE authority read), PR97 b8d3827ad (risk status through the admin read service). Read Root's disposition ${DISP}: Claude's goal is ONE coherent admin/native-risk/live-authority read-only integration plus the remaining patient functional-test repair, on a claude/* branch that later rides an integration train; Claude's file lease is its claude_file_lease list; active_source_exclusions (src/trader/sys/service/app.py, src/trader/execution/oms.py, src/trader/store/repos/risk_publication.py, Root vault/supervisor/linux_gate sources) must NOT be edited: keep the base bytes, and if a goal truly needs a change there, write the exact proposed delta (unified diff + reason) to ${OUT}/PROPOSED_DELTAS_FOR_ROOT.md instead. Any other path outside the lease: only if strictly needed for these five goals and not changed by another open Codex/Kimi PR (list: C:/Users/NSDAA/AppData/Local/Temp/c85/cleanup/codex_leased_files.txt); name each such path in your report.
BASE: branch claude/p5-read-surface cut from origin/claude/train-20261107a (51da28087 = main + train 5 carrier 966bbe112 + PR98 resolved b4e0f3217 + PR141 3b4e2213b, which contains PR104/105/107/108: reader snapshots, read worker, admin read isolation, verified audit snapshot budget). The five PR heads are 600-900 commits behind main: PORT each PR's still-unmerged goal onto the base (do not blindly merge the old branches; much of their code may already be on main through PR76/78/81/82 and train 6). Keep each PR's commits reachable by recording their heads in your commit messages, and keep their authors' tests where still meaningful.
REVIEW FINDINGS TO FIX (Claude's independent reviews of 2026-11-05; full text in each PR's GitHub comments: "/c/Program Files/GitHub CLI/gh.exe" pr view <n> --repo prositesa/crypto --comments):
- PR83 MAJOR: 500-row verified admin reads ran on the single core.db WriterThread, not a mode=ro reader, and a timed-out read kept running, which can push the 500 ms execution journal wait into DB_DEGRADED: the reads must use train 6's reader thread / read isolation (PR105/107/108/141). Minor: a read-time tamper becomes UNAVAILABLE with no security event.
- PR85 MAJOR test gap: the chain-refusal test never damages a row; plus 3 minors in the PR comments.
- PR87 BLOCKER: NativeRiskReads.states() takes DurableRiskRepository._publication (plain Lock, no timeout) in financial_digest() before any deadline check, so the read is unbounded and the PR's own held-lock test is RED; MAJOR: the risk read runs synchronously on Core's event loop where asyncio.timeout cannot interrupt it; minors: timed-out head reads stay queued on the writer; ManualClock never advances so deadline branches are untested. risk_publication.py is Root's: fix on the read side (a bounded, off-loop read path) and propose any needed risk_publication delta to Root.
- PR89 minors: stop_live/emergency flags are process memory only; no live_authorized=True test.
- PR97: no review yet: review its goal yourself while porting.
- Train 6 test debt (now in Claude's lease): 500 ms FUNCTIONAL writer/reader waits in tests/unit/store/test_reader_thread.py (around lines 91/269/430) and tests/unit/service/test_admin_read_isolation.py (around 26/29/157/207), and tests/unit/service/test_admin_{fills,journal,reads}.py: functional rigs use FUNCTIONAL_JOURNAL_WAIT_MS (tests/support/journal_wait.py); keep every budget that IS the subject of a test (timeout tests, validation, read-budget subjects) unchanged, per that module's docstring KEEP rule and Root's "budgets" note in the disposition.
RULES: AGENTS.md section 4 test rules (patient functional waits; run tests/hardening before moving/renaming product code; read paths tested with a real clock at production-sized data); never the parametrize name "request"; no assertion weakened; ruff check, ruff format --check, mypy --strict clean. Docker legs only via C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <L> -- <paths> from your worktree, each started only when "docker ps --format {{.Names}} | grep -c trader-linux-slot" shows 3 or fewer busy (wait and re-check otherwise). Commit small, push only branch claude/p5-read-surface (never force), never edit docs/HANDOFF.md or readme-answers, open no PR, never push to codex/* branches. Write notes only inside your worktree and ${OUT}/.`

const RESULT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] },
    branch: { type: 'string' }, head: { type: 'string' },
    per_pr: { type: 'string', description: 'for each of 83/85/87/89/97: what was already on the base, what was ported, which findings fixed and how' },
    test_waits: { type: 'string' }, legs: { type: 'string' },
    files_outside_lease: { type: 'string' }, proposed_root_deltas: { type: 'string' }, open: { type: 'string' },
  },
  required: ['status', 'branch', 'head', 'per_pr', 'test_waits', 'legs', 'files_outside_lease', 'proposed_root_deltas', 'open'],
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
TASK: first write your plan to ${OUT}/PLAN.md (per PR: its unmerged delta against the base, overlaps, order), then port, fix, test, run legs (at most 3 runs; scope: the changed test files, tests/unit/service, tests/unit/store, tests/architecture, tests/hardening if product code moved), push, and report.`, { label: 'build:read-surface', phase: 'Build', schema: RESULT, isolation: 'worktree' })
if (!built || built.status === 'BLOCKED') return { built }

phase('Review')
const review = await agent(`${COMMON}
TASK: you are the ONE independent integrated reviewer of claude/p5-read-surface at ${built.head} (diff against origin/claude/train-20261107a). Read-only (at most 1 focused leg). Check: every listed finding is really fixed (try to break each fix), reads are bounded and off the writer/loop, timed-out work is cancelled or cannot block execution, tamper produces a security event, no assertion weakened, subject budgets unchanged and functional waits patient, excluded files untouched, ported goals complete and not duplicating code already on the base, tests meaningful (mutations of the fixes would fail them). Author's report: ${JSON.stringify(built)}`, { label: 'review:read-surface', phase: 'Review', schema: REVIEW })
if (!review || review.verdict === 'ACCEPT') return { built, review }

phase('Fix')
const fixed = await agent(`${COMMON}
TASK: apply this independent review to claude/p5-read-surface (head ${built.head}): fix every finding you agree with and explain each you reject; checks and legs (at most 2 runs), push a fast-forward, report. Review: ${JSON.stringify(review)}`, { label: 'fix:read-surface', phase: 'Fix', schema: RESULT, isolation: 'worktree' })
return { built, review, fixed }
