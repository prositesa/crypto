export const meta = {
  name: 'lane-c-p10-p12',
  description: 'Parallel lane C (other phases): P10 Lane E L0 parts of OP6, OP7, OP15 (new files); P12 prep P12-P4 statistics goldens, P12-P6 ExperimentSpec drafts, P12-P3 router benchmark kit',
  phases: [
    { title: 'Implement', detail: 'six parallel tracks' },
    { title: 'Review', detail: 'independent reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const P10 = `${MAIN}/.cache/p10-design/PLAN.md`
const P12 = `${MAIN}/.cache/p12-design/PLAN.md`
const FV = `${MAIN}/.cache/fv-design/PLAN.md`

const RULES = `
WORKSPACE (strict): code and tests go ONLY in the git worktree ${WT} (branch of PR #4) and ONLY as NEW files (P10 "Lane E": no hot file); scratch/design outputs ONLY under ${WT}/.cache/. Never edit tracked files under ${MAIN} outside the worktree, and never edit an EXISTING tracked file (if a new module must be registered somewhere, e.g. an architecture rule list, stop and report the exact change). NEVER run git commit/stash/checkout/reset/restore/merge/rebase/push, sync_state.py, or "linux_gate.py gate"; never touch ${WT}/.cache/claude-85437152/mutroot-a or mutroot-b. Many engineers edit other files now (Phase 4 MV14/R12, MV5/MV6, KR0). No router, account, model, e-mail or LIVE action; public market data reads only if your task says so, keyless, rate-limited.
CONTEXT: the user's 2026-10-23 amendment applies: all four exchanges built completely with every product, futures-only by default (${FV}); the P10 and P12 plans have "AMENDMENT FV" texts at their end if any — read them. Respect the user's decisions in ${MAIN}/docs/spec/readme-answers.md.
LAWS: L0 trader_domain imports no other project package; no host clock/uuid/random/numpy/socket/env in L0; exact arithmetic (Fraction/Decimal) where the plan says; frozen typed values; refusal reasons as values; every behaviour has a test that fails without it; match the house style of existing trader_domain modules (e.g. risk_sizing.py, brain_scoring.py).
COMMANDS (from ${WT}): Windows: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<track> <paths>; ruff: ${MAIN}/.venv/Scripts/ruff.exe check/format; mypy: PYTHONPATH as above ${MAIN}/.venv/Scripts/mypy.exe --strict <files>; Linux (authoritative; slots busy, it queues): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider. Code tracks finish with focused Windows+Linux green plus ONE Linux run of tests/architecture with your new tests; ruff + mypy --strict clean. Known ledger failures (ignore): test_process_boundaries pywin32 IMP-3. Mutations: draft the plan-listed ones {id, edit, path, old, new, tests}, verify only on a scratch COPY of src (${WT}/.cache/claude-85437152/mut/<track>/src). Report exact observed numbers.`

const REPORT = { type: 'object', properties: { status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, files_changed: { type: 'array', items: { type: 'string' } }, tests_added: { type: 'array', items: { type: 'string' } }, windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' }, deviations_from_plan: { type: 'string' }, needs_other_files: { type: 'string' }, mutations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } }, verified: { type: 'string' } }, required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } }, open_issues: { type: 'string' } }, required: ['status', 'files_changed', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'] }
const FINDINGS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }

function track(s) {
  return agent(`You are the engineer for ${s.id}.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nImplement it completely, then report.`, { label: `impl:${s.id}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel(s.lenses.map(l => () => agent(`Independent REVIEWER (${l}) for ${s.id} in ${WT}. Do not edit the shared tree (experiments only on scratch copies under ${WT}/.cache/claude-85437152/mut/rv-${s.id}/). Task: ${s.spec}\nOwned files: ${s.owns}\nEngineer's report: ${JSON.stringify(impl)}\nInspect the new files against the plan text; recompute formulas independently; report real defects with evidence; no style nits.`, { label: `review-${l.split(' ')[0]}:${s.id}`, phase: 'Review', schema: FINDINGS }))).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { id: s.id, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { id: s.id, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for ${s.id} again.\n${RULES}\n\nTASK: ${s.spec}\nFILES YOU OWN: ${s.owns}\nVerify each reviewer finding; fix real ones (with tests where code), rebut wrong ones with evidence; re-run checks; report.\nFINDINGS: ${JSON.stringify(all)}`, { label: `fix:${s.id}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } }).then(fix => ({ id: s.id, impl: r.impl, reviews: r.reviews, fix }))
    })
}

const CODE_LENSES = ['plan conformance and correctness', 'test strength']
const T = [
  { id: 'OPE-6', lenses: CODE_LENSES, owns: 'the NEW L0 module(s) and tests that P10 OP6 names for its L0 part', spec: `P10 Lane E, L0 part of OP6 (${P10} section "Lane E" around line 664 and the OP6 task text around line 1083): trigger vocabulary, armings, evaluator — WITHOUT intent_of_plan and WITHOUT ParamSpec binding (those come with OP6 proper after LE2). Use the B2 decision vocabulary already in src/trader_domain/brain_*.py (ArmingV1 etc. per P10 6.10 / HB-01/HB-02) and the FX fixtures in ${MAIN}/.cache/p10-design/fixtures/. Fraction oracles where the plan gives them.` },
  { id: 'OPE-7', lenses: CODE_LENSES, owns: 'the NEW L0 module(s) and tests that P10 OP7 names for its L0 part', spec: `P10 Lane E, L0 part of OP7 (${P10} "Lane E" and the OP7 task text around line 1228): scan features, BTC state, surges, regime v1, ranking — pure L0, no event-model binding beyond what exists, no ParamSpec binding; FX-3 pump-shape tables and FX-4 crash-day klines in ${MAIN}/.cache/p10-design/fixtures/ as goldens.` },
  { id: 'OPE-15', lenses: CODE_LENSES, owns: 'the NEW L0 module(s) and tests that P10 OP15 names for its L0 part', spec: `P10 Lane E, L0 part of OP15 (${P10} "Lane E" and the OP15 task text around line 1922): position management (break-even after +1R, trailing after +1.5R, INVALIDATED-only brain close, stop never removed — the user's P4 AMENDMENT 6 rules) — WITHOUT the P4 liquidation binding (that comes later); Fraction oracles.` },
  { id: 'P12-P4', lenses: ['math correctness (recompute each golden independently)'], owns: `${WT}/.cache/p12-design-work/fixtures/ (new)`, spec: `P12-P4 (${MAIN}/.cache/ROADMAP.md): DSR (deflated Sharpe ratio), PBO (probability of backtest overfitting), CPCV goldens and the SL-C1 parity fixture as the P12 plan (${P12}) specifies, into ${WT}/.cache/p12-design-work/fixtures/ (JSON + README with formulas, sources (original papers by Bailey/Lopez de Prado), and how each value was computed, with exact rational or high-precision values and a reference script).` },
  { id: 'P12-P6', lenses: ['fidelity (each draft traceable to the CANON testing order and the card rules; nothing invented)'], owns: `${WT}/.cache/p12-design-work/experiments/ (new)`, spec: `P12-P6 (${MAIN}/.cache/ROADMAP.md): the card test rules as ExperimentSpec drafts (data only) per ${P12}; the queue order is the CANON "Strategy Lab testing order" (find it in the plans). One JSON per experiment plus an INDEX.md in queue order.` },
  { id: 'P12-P3', lenses: ['feasibility and safety (runs read-only on the router, bounded time, no network writes)'], owns: `${WT}/.cache/p12-design-work/bench/ (new)`, spec: `P12-P3 (${MAIN}/.cache/ROADMAP.md): the router benchmark kit for LE9/R-02 (bars per second per core, VenueCore cost, nice/SCHED_IDLE, memory) as specified in ${P12}: scripts plus a README the USER runs later on the router (do not run anything on the router; you cannot reach it). Python stdlib only, deterministic synthetic inputs, bounded runtime, output a single JSON. Test the kit locally on the laptop with a short run.` },
]
phase('Implement')
return await Promise.all(T.map(t => track(t)))
