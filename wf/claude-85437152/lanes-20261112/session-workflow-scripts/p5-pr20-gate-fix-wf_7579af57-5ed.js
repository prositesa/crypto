export const meta = {
  name: 'p5-pr20-gate-fix',
  description: 'Fix the 21 whole-gate failures and 1 mypy error of PR20 (config registration, binance_read scope law vs trade face, layout, hypothesis), then a combined review',
  phases: [{ title: 'Fix', detail: 'one fixer, then one review' }],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const RULES = `You work for Claude session 85437152 (machine win-naji), owner of Phase 5. Spend the quota carefully; read only what you need.
Own isolated worktree; branch codex/p5-e2-order-state (PR20): 'git checkout -B work origin/codex/p5-e2-order-state' (head d41d1cf77 or newer);
before pushing 'git fetch origin && git merge --no-edit origin/codex/p5-e2-order-state'; push 'git push origin HEAD:codex/p5-e2-order-state'.
Ordinary merges only. Never create any file/dir named .git or a repo copy under ${MAIN}/.cache. docs/HANDOFF.md: do not edit. If a fix needs a
user-decision row in docs/spec/readme-answers.md, do NOT invent a user decision: record it as a lead (Claude 85437152) engineering decision only if
the repository's rules allow config decision rows elsewhere (find where 'decision row' tests read from) and say so in the report.
Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>' (one leg at a time). No full gate (the lead runs it).
Windows ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy --strict. Never weaken an assertion, a scope law or a product limit to pass; if a rule
must change because the plan says so, cite the plan line. Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>.`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, head_sha: { type: 'string' }, fixes: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'head_sha', 'checks'] }
const fix = await agent(`${RULES}
TASK: the authoritative gate PR20-foundation-d41d1cf77 is RED: 21 failed per leg (42501 passed) and 1 new mypy error. The full list with
messages is in ${MAIN}/.cache/claude-85437152/p5-r5/failures.json (and summary.json). Fix every one at its real cause:
1. mypy: tests/unit/ctl/test_risk_command.py:2092 [assignment].
2. tests/unit/binance_read/test_scope_law.py fails on src/trader/adapters/binance/trade_endpoints.py and trade_face.py (the Phase 2 read-only scope
   law of the binance package: no write names/paths/methods, import allow-list). Read .cache/p5-design/PLAN.md E8 and P5 AMENDMENT 5 (and any
   amendment of the binance_read scope law) to see where the write face is meant to live or how the law is amended for E8; apply exactly that
   (moving the trade face into its own package or an explicit, plan-backed, narrowly-scoped law change with its own tests). Keep every other part of
   the read-only law intact.
3. tests/unit/config/* (decision rows, export/scan comments, committed example, type table): the new exec.* keys (exec.ejournal.*, exec.entry.*,
   exec.journal.*) are not fully registered; register them the way the existing keys are (keys.py registry, the type table, the export comments,
   regenerate the committed example with 'python -m trader.config.export' if that is the documented way, decision rows where the tests read them).
4. tests/unit/scaffold/test_layout.py::test_every_source_directory_is_a_regular_package: add the missing __init__.py (find which directory).
5. tests/unit/scaffold/test_hypothesis.py seeds 1 and 2: they run the property suites under fixed seeds; find the inner failures in the gate log
   (${MAIN}/.claude/worktrees/c85-pr20/.cache/linux-gate/PR20-foundation-d41d1cf77/run-0001/pytest-A.log) and fix their causes (likely the config
   ones above, maybe more).
Run on Linux leg A and leg B: tests/unit/config, tests/unit/binance_read, tests/unit/scaffold, tests/unit/ctl/test_risk_command.py, tests/architecture
and every test file of anything you move; ruff/format/mypy whole-tree check on the touched files. Push. Report every fix and the counts.`, { label: 'fix:pr20-gate', phase: 'Fix', schema: IMPL, isolation: 'worktree' })
if (!fix) return { fix: null }
const rv = await agent(`${RULES}
INDEPENDENT REVIEW, read-only, no commit/push: the fixes on origin/codex/p5-e2-order-state from d41d1cf77 to ${fix.head_sha} ('git diff d41d1cf77 ${fix.head_sha}').
They fixed the whole-gate failures listed in ${MAIN}/.cache/claude-85437152/p5-r5/failures.json. Check: was any assertion, scope law or limit weakened?
Is a scope-law change backed by the plan and narrow? Are the config keys registered completely and consistently (no invented user decisions)?
Did anything move that other code or tests still import from the old place? Findings blocker/major/minor with file:line, evidence and fix; say plainly if none.`,
  { label: 'review:pr20-gate', phase: 'Fix', schema: { type: 'object', properties: { verdict: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem'] } } }, required: ['verdict', 'findings'] }, isolation: 'worktree' })
return { fix, review: rv }
