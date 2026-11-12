export const meta = {
  name: 'p5-hardening-h1-h2-h4',
  description: 'Author Phase 5 hardening adversaries H1, H2, H4 as tests-only packages, each independently reviewed',
  phases: [
    { title: 'Author', detail: 'one author per hardening task in its own worktree' },
    { title: 'Review', detail: 'one independent adversarial reviewer per task' },
  ],
}

const COMMON = `You are working on the prositesa/crypto project (an AI crypto-trading system; Linux runtime on a MikroTik router). Phase 5 (order management, execution, reconciliation, safe-box gate) needs its HARDENING ROUND: independent adversaries who did not write the code. The plan is C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md: section "10. HARDENING ROUND" (around line 1770) defines H1-H5, and AMENDMENT text around line 2296 adds safe-box gate items. Read both for your task, plus docs/spec/RULES-PRECEDENCE.md for precedence.

The finished H3 adversary is your PATTERN (structure, spies, in-test tripwire mutations that rewrite a temp copy of source text and assert that a guard bites, MutantNotAppliedError for missing anchors). Read it with: git -C C:/Users/NSDAA/CRYPTO show origin/claude/p5-h3-containment:tests/hardening/h3/<file> (files: __init__.py? spies.py, test_write_paths.py, test_tripwire_mutations.py, test_secret_canary.py; list them with git ls-tree).

HARD RULES:
- TESTS ONLY. Write only new files under tests/hardening/<your task dir>/ (plus an __init__.py if the package layout needs one; check how tests/hardening/h3 and tests/hardening/__init__.py are laid out on origin/claude/p5-h3-containment and on main). Never edit src/, deploy/, scripts/, pyproject.toml, other tests, docs or .cache plans.
- The strict gate admits NO xfail, NO skip (other than its one approved router-only skip) and NO failure. So: a test that would expose a real product DEFECT must NOT be committed as failing/xfail/skip. Instead write a minimal standalone reproducer under C:/Users/NSDAA/CRYPTO/.cache/hardening/<task>/defects/<short-name>.py (not collected by pytest) and describe the defect in your final report (file:line of the product code, scenario, expected vs actual). Committed tests must PASS and must be meaningful (each one would fail if the guarded behaviour broke; prove that with in-test mutations where the plan asks for mutations).
- Never run pytest natively on Windows (it leaves a stray pytest-of-NSDAA dir that breaks layout tests). Run tests ONLY through Docker with: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/hardening/<dir>   (from your worktree root). The laptop is heavily loaded: the command may print "all slots are busy; waiting" for a long time; that is normal, just wait. Limit yourself to at most 3 such runs. Static checks: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check <paths>; -m ruff format <paths>; and with env MYPYPATH="<worktree>/src;<worktree>" run -m mypy --strict <paths>. pytest reserves the parameter name "request": never use it in parametrize.
- Use explicit encoding="utf-8" for every file read/write in Python. No secrets, no network beyond loopback, no sleep-based timing (use the project's fake clocks/fakes), no touching the router or the product container.
- Use the project's existing fakes and seams (grep tests/ and src/ for FakeExchange, fake venues, SimExchange, PaperVenue, FakeClock, EmergencyJournal, gate fakes under tests/safebox/gate/). Prefer real production components wired with fakes over re-implementations.
- Some plan items need components that do not exist yet (for example parts of E17 composition or the E19 real-child kill loop). Do NOT fake them into existence. List each such item as UNCOVERED with the reason (what is missing, searched where).
- When done, commit your files on your worktree's current branch with a clear message ending with the line: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Do NOT push.

Your final answer (structured) must report: worktree path, branch, commit sha, files, what each test file covers (mapped to the plan bullets), number of mutations and what they mutate, the last Docker leg-A result line (passed/failed counts), static check results, UNCOVERED items with reasons, and DEFECTS found (with reproducer paths).`

const TASKS = [
  { key: 'h1', dir: 'h1', title: 'H1 Duplicate-order adversary',
    focus: 'Try to obtain two exposure-carrying orders for one intent, or two POSTs with one client id: concurrency (20 identical intents, interleaved restarts); crash points crossed with response faults and query lag; a second core instance (flock); emergency mode racing core; a lost commit plus deterministic-id recomputation (N13); TWAP crash; failover; a manual and an AI intent racing on one symbol; PAPER fault injection at 10x. AMENDMENT: through the safe-box gate.write path: spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original. At least 8 new in-test mutations proving the dedupe/idempotency guards bite.' },
  { key: 'h2', dir: 'h2', title: 'H2 Unknown-state recovery adversary',
    focus: 'Unknown-state recovery: kill -9 loop (as far as the existing in-process crash-point harness allows; the real-child loop at 200 may be UNCOVERED), power-cut model with minute-scale clock jumps, a lying flush (delete the last committed dispatch row: the sentinel must trip), a stream gap during the outage, a 418 during recovery, emergency mode with core.db absent/corrupt/full, an EmergencyJournal torn tail, a midnight-spanning outage, PAPER gap catch-up against recorded klines. AMENDMENT: CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change through the safe-box gate. At least 8 new in-test mutations.' },
  { key: 'h4', dir: 'h4', title: 'H4 Reconciliation drift adversary',
    focus: 'Generated divergences between local state and venue reads: missed fills, external close, liquidation, ADL, foreign orders and positions, leverage/margin/mode changes, balance flows, WITHDRAW, delivery settlement, TradFi closed-session silence, a late order after ABSENT, a durability violation. Required properties: convergence within 3 passes; never flatten on drift; never touch foreign orders/positions; idempotent; fail closed on any failed read. AMENDMENT: sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders. Use the real Recon (src/trader/recon) with fake readers. At least 6 new in-test mutations.' },
]

const AUTHOR_SCHEMA = {
  type: 'object',
  properties: {
    worktree: { type: 'string' }, branch: { type: 'string' }, commit: { type: 'string' },
    files: { type: 'array', items: { type: 'string' } },
    coverage: { type: 'array', items: { type: 'string' } },
    mutations: { type: 'array', items: { type: 'string' } },
    leg_a_result: { type: 'string' }, static_result: { type: 'string' },
    uncovered: { type: 'array', items: { type: 'string' } },
    defects: { type: 'array', items: { type: 'string' } },
  },
  required: ['worktree', 'branch', 'commit', 'files', 'coverage', 'mutations', 'leg_a_result', 'static_result', 'uncovered', 'defects'],
}

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    issues: { type: 'array', items: { type: 'object', properties: {
      file: { type: 'string' }, line: { type: 'integer' }, severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
      problem: { type: 'string' }, fix: { type: 'string' } }, required: ['file', 'problem', 'severity'] } },
    defect_claims_checked: { type: 'array', items: { type: 'string' } },
    summary: { type: 'string' },
  },
  required: ['verdict', 'issues', 'defect_claims_checked', 'summary'],
}

const results = await pipeline(
  TASKS,
  t => agent(`${COMMON}

YOUR TASK: ${t.title}. Package directory: tests/hardening/${t.dir}/.
Scope from the plan: ${t.focus}
Work in your own git worktree (you were started in one). First confirm with git status/git log that you are in a worktree based on current main, not the canonical checkout C:/Users/NSDAA/CRYPTO itself.`, { label: `author:${t.key}`, phase: 'Author', isolation: 'worktree', schema: AUTHOR_SCHEMA }),
  (author, t) => {
    if (!author) return { task: t.key, author: null, review: null }
    return agent(`${COMMON}

You are the INDEPENDENT REVIEWER (read-only: do not edit, commit or run Docker) of the ${t.title} test package that another agent just wrote.
It is in worktree ${author.worktree}, branch ${author.branch}, commit ${author.commit}. Read it with git -C "${author.worktree}" show ${author.commit} --stat and the files themselves.
Author's report: ${JSON.stringify(author)}

Check adversarially:
(1) Every test is meaningful: it would fail if the guarded product behaviour broke. Flag vacuous asserts, tests that only exercise fakes, mutations whose anchors could silently not apply, and mutations that do not actually reach the code path under test.
(2) Coverage matches the plan bullets the author claims, and the UNCOVERED list is honest: search src/ and tests/ to check whether an "uncovered" component actually exists.
(3) Every claimed DEFECT: read the product code at the cited lines and the reproducer; say if it is real.
(4) Rule compliance: tests only, no xfail/skip, no sleep, no network, utf-8, no "request" parametrize, no secrets.
Report the verdict with concrete file:line issues and fixes.`, { label: `review:${t.key}`, phase: 'Review', schema: REVIEW_SCHEMA })
      .then(review => ({ task: t.key, author, review }))
  },
)
return results
