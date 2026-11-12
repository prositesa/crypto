export const meta = {
  name: 'takeover-si-dq',
  description: 'Take over Codex lanes: Linux SAFE BOX foundation (SI) and decision-quality uplift (B/LE): targeted state map from HANDOFF NEXT lines, then the next tasks implemented with review',
  phases: [
    { title: 'Map', detail: 'state and next tasks per lane from HANDOFF and cache' },
    { title: 'Implement', detail: 'next tasks per lane' },
    { title: 'Review', detail: 'independent reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const BUSY = 'Files other engineers are editing NOW (do not touch): src/trader_domain/risk_aggregate.py, risk_limits.py, risk_evaluate.py, risk_verify.py, venues.py, contract_family.py, risk_money.py, risk_inputs.py, src/trader/config/keys.py, docs/GLOSSARY.md, src/trader/risk/inputs.py, engine.py, src/trader/admin/ctl/risk*.py, app.py, entry.py, exit_codes.py, the transport package (MV5), the P4 property test files, tests/unit/ctl/test_risk_command.py, new P10 L0 modules (OPE-6/7/15), src/trader/adapters/kraken/. Also never touch .cache/claude-85437152/mutroot-a or mutroot-b.'

const MAPRULES = `You map ONE lane that Claude has just taken over from Codex (user's decision 2026-10-23; Claude and Codex balance work per ${MAIN}/AGENTS.md section 3). READ-ONLY. Do NOT re-read the whole code base: start from the lane's HANDOFF work-board row and the "Now" entries that mention the lane (grep ${MAIN}/docs/HANDOFF.md for the tokens given below; the dense Codex notes there record exact state, evidence paths and NEXT lines), then open ONLY the cache folders and plan sections those entries cite, and only the code files needed to confirm what is adopted. Output: what is DONE and accepted (with gate/evidence), what exists only in .cache and is not adopted, what is RED/blocked and why, the constraints (frozen or SAFE_BOX-class suites that need two other-vendor reviewers plus the user's approval: never touch those; router-only steps; user acts), and an ORDERED list of the next tasks that can START NOW on the laptop without the router, each with the exact files it would own (disjoint from: ${BUSY}), its plan reference, acceptance, and size.`

const TASKS_SCHEMA = { type: 'object', properties: {
  lane: { type: 'string' }, done: { type: 'string' }, cache_only: { type: 'string' }, red_or_blocked: { type: 'string' }, constraints: { type: 'string' },
  next: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, title: { type: 'string' }, owns: { type: 'string' }, spec: { type: 'string' }, plan_ref: { type: 'string' }, acceptance: { type: 'string' }, size: { type: 'string' }, startable_now: { type: 'boolean' } }, required: ['id', 'title', 'owns', 'spec', 'plan_ref', 'acceptance', 'startable_now'] } } },
  required: ['lane', 'done', 'cache_only', 'red_or_blocked', 'constraints', 'next'] }

phase('Map')
const [si, dq] = await parallel([
  () => agent(`${MAPRULES}\nLANE: Linux SAFE BOX foundation (existing SI3/SI7). Board row starts "| Linux SAFE BOX foundation". Tokens to grep: "SAFE BOX", "SI3", "SI7", "Heldauth", "durationAMD", "SCOPEA", "linux-vault-key-20261021", "native-duration". Plan: ${MAIN}/.cache/si-design/PLAN.md (including "SI AMENDMENT FV" at its end) and ${MAIN}/.cache/linux-design/PLAN.md for the vault (L6/L7). Code: ${WT}/src/trader_safebox, tests/safebox, tests/invariants. Note: the ARM duration diagnostic is CLOSED RED and must not be retried with a raised budget (Codex rule); say what lawful next step exists.`, { label: 'map:SI', phase: 'Map', schema: TASKS_SCHEMA }),
  () => agent(`${MAPRULES}\nLANE: Decision-quality uplift (existing B2/B3/B6/B8/LE owners). Board row starts "| Decision-quality uplift". Tokens: "Cohort2", "B8", "CFE", "quality-uplift", "decision-quality", "finite6", "selectiveforget", "BIRTH-HANDOFF01", "funding". Plans: ${MAIN}/docs/spec/decision-quality-requirements-2026-10-19.md (the acceptance map), ${MAIN}/.cache/brain-design/PLAN.md, the learning plan if present (${MAIN}/.cache/le-design/PLAN.md or similar), and ${MAIN}/.cache/brain-design/quality-uplift-20261022/. Code: ${WT}/src/trader_domain/brain_*.py and related tests.`, { label: 'map:DQ', phase: 'Map', schema: TASKS_SCHEMA }),
])
log(`SI next: ${si ? si.next.filter(t => t.startable_now).map(t => t.id).join(', ') : 'none'}; DQ next: ${dq ? dq.next.filter(t => t.startable_now).map(t => t.id).join(', ') : 'none'}`)

const RULES = `
WORKSPACE (strict): code and tests ONLY in the git worktree ${WT} (branch of PR #4); scratch ONLY under ${WT}/.cache/. Never edit tracked files under ${MAIN} outside the worktree. NEVER run git commit/stash/checkout/reset/restore/merge/rebase/push, sync_state.py, or "linux_gate.py gate"; never edit scripts/linux_ledger.json or scripts/linux_gate.py. ${BUSY} Never change a frozen or SAFE_BOX-class test suite (tests/invariants, tests/safebox/frozen, or anything whose header says it needs other-vendor reviewers and the user's approval). No router, account, model, e-mail or LIVE action.
LAWS: the lane plan's own laws; ${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md sections 2-3 for house style; every behaviour has a test that fails without it; match neighbouring code.
COMMANDS (from ${WT}): Windows: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<task> <paths>; ruff: ${MAIN}/.venv/Scripts/ruff.exe check/format; mypy: PYTHONPATH as above ${MAIN}/.venv/Scripts/mypy.exe --strict <files>; Linux (authoritative; slots busy, it queues): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider. Finish with focused Windows+Linux green plus ONE broader Linux run of tests/architecture and your test packages; ruff + mypy --strict clean. Mutations only on a scratch COPY of src. Report exact observed numbers.`
const REPORT = { type: 'object', properties: { status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, files_changed: { type: 'array', items: { type: 'string' } }, tests_added: { type: 'array', items: { type: 'string' } }, windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' }, deviations_from_plan: { type: 'string' }, needs_other_files: { type: 'string' }, mutations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } } }, required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } }, open_issues: { type: 'string' } }, required: ['status', 'files_changed', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'] }
const FINDINGS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }

function run(t, laneMap) {
  const spec = `${t.title}. ${t.spec}\nPlan: ${t.plan_ref}\nAcceptance: ${t.acceptance}\nLane state (from the take-over map): done=${laneMap.done}\ncache_only=${laneMap.cache_only}\nred/blocked=${laneMap.red_or_blocked}\nconstraints=${laneMap.constraints}`
  return agent(`You are the engineer for ${t.id} (${laneMap.lane}).\n${RULES}\n\nTASK: ${spec}\nFILES YOU OWN: ${t.owns}\nImplement it completely, then report.`, { label: `impl:${t.id}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel([
      () => agent(`Independent REVIEWER (plan conformance and correctness) for ${t.id} in ${WT}. READ-ONLY. Task: ${spec}\nOwned files: ${t.owns}\nEngineer's report: ${JSON.stringify(impl)}\nInspect git -C ${WT} diff/status and new files against the plan; report real defects with evidence (including any touch of frozen/SAFE_BOX-class suites or busy files).`, { label: `review-plan:${t.id}`, phase: 'Review', schema: FINDINGS }),
      () => agent(`Independent REVIEWER (test strength) for ${t.id} in ${WT}. Do not edit the shared tree; mutation experiments only on a scratch copy under ${WT}/.cache/claude-85437152/mut/rv-${t.id}/. Task: ${spec}\nOwned files: ${t.owns}\nEngineer's report: ${JSON.stringify(impl)}\nReport surviving mutants and missing tests with the concrete test to add.`, { label: `review-tests:${t.id}`, phase: 'Review', schema: FINDINGS }),
    ]).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { id: t.id, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { id: t.id, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for ${t.id} again.\n${RULES}\n\nTASK: ${spec}\nFILES YOU OWN: ${t.owns}\nVerify each reviewer finding; fix real ones with tests; rebut wrong ones with evidence; re-run checks; report.\nFINDINGS: ${JSON.stringify(all)}`, { label: `fix:${t.id}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } }).then(fix => ({ id: t.id, impl: r.impl, reviews: r.reviews, fix }))
    })
}

phase('Implement')
const pick = m => m ? m.next.filter(t => t.startable_now).slice(0, 2) : []
const siTasks = pick(si), dqTasks = pick(dq)
// within a lane run sequentially (tasks may share files); lanes in parallel
const lane = (tasks, m) => tasks.reduce((p, t) => p.then(acc => run(t, m).then(x => [...acc, x])), Promise.resolve([]))
const [siOut, dqOut] = await Promise.all([lane(siTasks, si), lane(dqTasks, dq)])
return { si_map: si, dq_map: dq, si: siOut, dq: dqOut }
