export const meta = {
  name: 'p6-finding29-renewal-busy',
  description: 'P6 finding [29]: a busy provider must not abort renewal for every provider; build on PR48 head, one review, fixes',
  phases: [
    { title: 'Build', detail: 'refresh the unapplied proposal on PR48, causal tests, legs' },
    { title: 'Review', detail: 'one independent review' },
    { title: 'Fix', detail: 'apply the review' },
  ],
}
const REPO = 'C:/Users/NSDAA/CRYPTO'
const COMMON = `You work for Claude 85437152 on ${REPO} (AGENTS.md injected; read section 4 test rules and lessons (1)-(12) and the live-coordination rule). Today 2026-11-07.
TASK OWNER: Claude, P6 released repair [29] "provider renewal busy isolation". Root released a pin-only 3-path lease on PR48 (${REPO}/.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/ROOT_RELEASE_FINDING29_PIN_CHAIN_20261106.json). Lease: deploy/router/brain_startup_coordinator.py and tests/unit/deploy/test_brain_startup_coordinator.py (plus the pin chain the release names). Goal: a legitimately busy provider must not abort renewal for every provider, and must not get an invented fresh observation; keep the actual lease expiry/policy/native observation constraints and Root's parent publication API. An earlier unapplied proposal exists: ${REPO}/.cache/p6-full-closure/claude-renewal-busy-finding29/UNAPPLIED_PROPOSAL_finding29.patch (2026-11-06) - re-derive it against the current PR48 head, do not apply blindly. Original finding text: grep "[29]" in ${REPO}/.cache/handoff-archive/2026-11-07-cleanup.md and the P6 integrated review evidence it names.
BRANCH: claude/p6-renewal-busy from origin/claude/p6-attestd-runkinds (PR48's branch; Claude never pushes PR48 itself; this is a stacked branch Root adopts by a verified parent merge). One goal only. Touch only the leased files (and the pin chain if the release requires it); anything else: write the proposed delta to ${REPO}/.cache/claude-85437152/finding29-20261107/PROPOSED_DELTAS_FOR_ROOT.md.
CHECKS: ruff check, ruff format --check, mypy --strict (tools in ${REPO}/.venv/Scripts). Docker legs only via C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <your worktree> <label> pytest --leg A|B --label <label> -- <paths> (records a source receipt), each started only when "docker ps --format {{.Names}} | grep -c trader-linux-slot" shows 2 or fewer (a full gate holds 2 slots; do not crowd it). Scope: tests/unit/deploy and tests/architecture. No router run, no full gate. Commit small, push only claude/p6-renewal-busy (never force), never edit HANDOFF/readme-answers, open no PR.`
const RES = { type: 'object', properties: { status: { type: 'string' }, head: { type: 'string' }, summary: { type: 'string' }, legs: { type: 'string' }, open: { type: 'string' }, root_deltas: { type: 'string' } }, required: ['status', 'head', 'summary', 'legs', 'open', 'root_deltas'] }
const REV = { type: 'object', properties: { verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
phase('Build')
const built = await agent(`${COMMON}\nBuild it: causal RED first on the PR48 base (a test showing one busy provider aborts renewal for all, or gets an invented observation), then the fix turning it GREEN, plus tests that the busy provider keeps its real expiry/policy and others renew. Legs A and B (at most 3 runs). Push, report.`, { label: 'build:finding29', phase: 'Build', schema: RES, isolation: 'worktree' })
if (!built || built.status === 'BLOCKED') return { built }
phase('Review')
const review = await agent(`${COMMON}\nYou are the ONE independent reviewer of claude/p6-renewal-busy at ${built.head} (diff vs origin/claude/p6-attestd-runkinds). Read-only, at most 1 focused leg. Try to break it: busy vs failed vs unknown providers, expiry races, invented observations, policy bypass, lease-file boundary, weakened assertions, mutants the tests would not kill. Author report: ${JSON.stringify(built)}`, { label: 'review:finding29', phase: 'Review', schema: REV })
if (!review || review.verdict === 'ACCEPT') return { built, review }
phase('Fix')
const fixed = await agent(`${COMMON}\nApply this review to claude/p6-renewal-busy (head ${built.head}); fix what you agree with, explain rejections; checks and at most 2 legs; push fast-forward; report. Review: ${JSON.stringify(review)}`, { label: 'fix:finding29', phase: 'Fix', schema: RES, isolation: 'worktree' })
return { built, review, fixed }
