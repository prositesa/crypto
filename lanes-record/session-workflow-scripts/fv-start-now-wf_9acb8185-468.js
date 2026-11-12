export const meta = {
  name: 'fv-start-now',
  description: 'FV tasks that can start now: LA-FV1 amendment texts and hand-offs, LA-FV3 keyless fixtures, FV2 L0 cash/margin kernels, FV3 L0 option/structure kernels',
  phases: [
    { title: 'Implement', detail: 'four parallel tasks' },
    { title: 'Review', detail: 'independent reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const FV = `${MAIN}/.cache/fv-design/PLAN.md`

const RULES = `
WORKSPACE: code and tests are written ONLY in the git worktree ${WT} (branch of PR #4). Never edit tracked files under ${MAIN} outside the worktree. NEVER run git commit/stash/checkout/reset/restore/merge/rebase/push, sync_state.py, or "linux_gate.py gate"; never edit scripts/linux_ledger.json or scripts/linux_gate.py. Other engineers edit OTHER files in this worktree now (R11 batch 3: src/trader/risk/{engine,memory_store,inputs,paper_guard,portfolio,resume}.py, src/trader/admin/ctl/virtual_account.py, tests/architecture/rules/scope.py, tests/architecture/test_tripwires.py and their tests): do not touch them. Edit only the files your task owns. No router, account, model, e-mail or LIVE action.
PLAN: ${FV} (program FV; read sections 6 laws, 7 risk model, 9 hand-offs, 11 your task) and the house rules in ${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md sections 2-3 (L0 trader_domain imports no other project package; no host clock/uuid/random/numpy in risk code; exact types; Fraction/Decimal exactness like risk_sizing.py; every behaviour has a test that fails without it; match neighbouring code).
COMMANDS (from ${WT}): Windows tests: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<task> <paths>; ruff: ${MAIN}/.venv/Scripts/ruff.exe check/format; mypy: PYTHONPATH as above ${MAIN}/.venv/Scripts/mypy.exe --strict <files>; Linux (authoritative): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider. Mutations only on a scratch COPY of src (${WT}/.cache/claude-85437152/mut/<task>/src). Report exact observed numbers.`

const REPORT = { type: 'object', properties: { status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, files_changed: { type: 'array', items: { type: 'string' } }, tests_added: { type: 'array', items: { type: 'string' } }, windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' }, deviations_from_plan: { type: 'string' }, mutations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } }, verified: { type: 'string' } }, required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } }, open_issues: { type: 'string' } }, required: ['status', 'files_changed', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'] }
const FINDINGS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }

function slice(s) {
  return agent(`You are the engineer for ${s.id} of the FV program.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nImplement it completely, then report.`, { label: `impl:${s.id}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel(s.lenses.map(l => () => agent(`Independent REVIEWER (${l}) for ${s.id} in ${WT}. Do not edit the shared tree (mutation experiments only on a scratch copy under ${WT}/.cache/claude-85437152/mut/rv-${s.id}/). Plan: ${FV} (section 11 ${s.id}, section 7 formulas). Task: ${s.spec}\nOwned files: ${s.owns}\nEngineer's report: ${JSON.stringify(impl)}\nInspect the change (git -C ${WT} diff / status; read new files; for LA-FV1 compare the appended texts in ${MAIN}/.cache/*/PLAN.md with section 9.2 of the FV plan). Report real defects with evidence; for formulas, recompute independently.`, { label: `review-${l.split(' ')[0]}:${s.id}`, phase: 'Review', schema: FINDINGS }))).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { id: s.id, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { id: s.id, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for ${s.id} again.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nVerify each reviewer finding; fix real ones (with tests), rebut wrong ones with evidence; re-run checks; report.\nFINDINGS: ${JSON.stringify(all)}`, { label: `fix:${s.id}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } }).then(fix => ({ id: s.id, impl: r.impl, reviews: r.reviews, fix }))
    })
}

const TASKS = [
  { id: 'LA-FV1', owns: `the owning plan files under ${MAIN}/.cache/ (p4-design, p5-design, si-design, mv-design, kr-design, brain and other plans named in FV section 9) — APPEND ONLY, plus ${WT}/.cache/claude-85437152/fv/LA-FV1-report.md`,
    lenses: ['fidelity (each appended text equals FV section 9.2 exactly, nothing lost or altered, nothing else in the target plans changed)'],
    spec: `LA-FV1 (FV PLAN section 9.1 and 9.2): append each "AMENDMENT FV" text of section 9.2 VERBATIM to the end of the plan that owns it, under a heading naming it AMENDMENT FV and the date 2026-10-23, and record each section 9.1 futures hand-off (H-FV1 to P4-H2/SI6/P5-E13, H-FV3, H-FV4, H-FV8 gold-RWA coin-map row, H-FV9 Kraken MAIN never portfolio-margined; H-FV2 is closed) in the owning plan the same way. These plans are git-ignored files in the original checkout; the editing tool may refuse paths there, so append with a small Python script via Bash (read bytes, keep the file's existing line endings, append, write), after copying each target's original bytes to ${WT}/.cache/claude-85437152/fv/la-fv1-backup/<plan>/PLAN.md and verifying afterwards that the target equals backup + appended text exactly. Change nothing else. Write a report listing each target, the appended heading, byte counts before/after and sha256.` },
  { id: 'LA-FV3', owns: `${WT}/.cache/fv-fixtures/ (new, git-ignored) and the report ${WT}/.cache/claude-85437152/fv/LA-FV3-report.md`,
    lenses: ['safety and fidelity (keyless public endpoints only, rate limits respected, no secrets, trimmed sizes, provenance recorded)'],
    spec: `LA-FV3 (FV PLAN section 9.3): capture KEYLESS public fixtures for the FV tests from the four exchanges' public REST endpoints (instrument lists per product: spot, margin pairs, dated/inverse futures, options chains, borrow-rate tables where public, a few order books and option tickers), as the plan lists. Use only unauthenticated public endpoints, respect each venue's public rate limits with generous spacing (at most a few requests per second per venue), no WebSocket, no keys, no login. Trim each response to a small representative subset (a few instruments per product, whole field sets kept), store under ${WT}/.cache/fv-fixtures/<venue>/<product>.json with a provenance.json (URL, UTC time, HTTP status, sha256 of the full response and of the trimmed file). Python with the standard library or httpx from ${MAIN}/.venv; run with -I. If an endpoint fails, record it and continue.` },
  { id: 'FV2', owns: `NEW src/trader_domain/risk_cash_margin.py (or the module name FV section 11 FV2 gives), NEW tests/unit/risk/test_fv_cash_margin.py, tests/architecture registration files ONLY if a new L0 module must be listed somewhere (report it if they are owned by others)`,
    lenses: ['math correctness (recompute every formula of FV section 7.1/7.2 independently with Fraction and compare)', 'test strength (mutants on a scratch copy)'],
    spec: `FV2 (FV PLAN section 11 FV2 and the formulas of sections 7.1 Spot and 7.2 Margin, including the OKX ML* equivalent and pending-borrow debt headroom): pure L0 kernels in trader_domain (no I/O, exact arithmetic, typed frozen inputs/outputs, refusal reasons as values), with golden tests from the plan's worked numbers and independent Fraction oracles, boundary tests at each limit, and the mutations FV2 lists. Do not wire them into the Risk Engine (FV9 does that).` },
  { id: 'FV3', owns: `NEW src/trader_domain/risk_options.py (or the module name FV section 11 FV3 gives), NEW tests/unit/risk/test_fv_options.py`,
    lenses: ['math correctness (recompute max loss, payoff at expiry, structure max loss, Greeks inputs/staleness rules of FV section 7.5 independently)', 'test strength (mutants on a scratch copy)'],
    spec: `FV3 (FV PLAN section 11 FV3 and section 7.5 Options and structures): pure L0 kernels: long option max loss = premium + fees, defined-risk structure max loss over all expiry prices (piecewise-linear payoff, check at every strike and the extremes), refusal of undefined-loss shapes (any net short option leg not covered), settlement asset handling, exercise/assignment outcomes at expiry, and the Greeks/IV input validation and staleness rules the plan gives. Exact arithmetic, typed frozen values, refusal reasons as values, goldens and independent oracles, boundary tests, the FV3 mutations. Do not wire into the Risk Engine (FV10 does that).` },
]
phase('Implement')
const out = await Promise.all(TASKS.map(t => slice(t)))
return out
