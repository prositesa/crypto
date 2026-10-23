export const meta = {
  name: 'takeover-round2',
  description: 'Take-over lanes round 2 (cache-only): DQ forget review, B7 call-attempt design, finite6 matcher; SI3 consolidation then transaction owner; SI7 mail sanitizer/templates',
  phases: [
    { title: 'Implement', detail: 'cache-only tasks' },
    { title: 'Review', detail: 'two independent reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const R2 = `${WT}/.cache/claude-85437152/takeover/round2.json`
const RULES = `
WORKSPACE (strict): this round is CACHE-ONLY. Write ONLY inside the cache folder your task owns (under ${MAIN}/.cache/ ; write files there with Python via Bash if the editing tool refuses the path). Do NOT edit any tracked file in ${MAIN} or in the worktree ${WT}; no git writes; never sync_state.py; never "linux_gate.py gate"; never touch ${WT}/.cache/claude-85437152/mutroot-a or mutroot-b. SAFE BOX rule (si-design 4.9): nothing here is adopted into src/trader_safebox; adoption later needs the owner's approval. Frozen/INVARIANT/LOCKED files are never changed. No router, account, model, e-mail or LIVE action.
TESTING: run tests of cache sources with a scratch copy of the tree: copy ${WT}/src and tests into your cache folder (or point PYTHONPATH at a scratch tree that overlays your cache files on the worktree) and run Windows pytest (${MAIN}/.venv/Scripts/python.exe -m pytest -p no:cacheprovider ...) and, for Linux authority, run C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> FROM a scratch copy of the whole worktree that contains your cache files at their tracked paths (scripts/linux_gate.py snapshots the directory it runs from). ruff and mypy --strict clean on your sources. Report exact observed numbers; record every result in your folder.
CONTEXT: read ${R2} for your lane's state map and your task's spec (spec, plan_ref, acceptance); the user's decisions in ${MAIN}/docs/spec/readme-answers.md; HANDOFF "Now" entries of ${MAIN}/docs/HANDOFF.md naming your task.`
const REPORT = { type: 'object', properties: { status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, folder: { type: 'string' }, files: { type: 'array', items: { type: 'string' } }, tests: { type: 'string' }, linux_result: { type: 'string' }, deviations: { type: 'string' }, open_issues: { type: 'string' }, next_step: { type: 'string' } }, required: ['status', 'folder', 'files', 'tests', 'linux_result', 'deviations', 'open_issues', 'next_step'] }
const FINDINGS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }
function run(id) {
  const spec = `Task ${id}: read its full spec, plan_ref, owns and acceptance in ${R2} (lanes dq/si -> tasks -> id ${id}).`
  return agent(`You are the engineer for ${id}.\n${RULES}\n\n${spec}\nImplement it completely, then report.`, { label: `impl:${id}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel([
      () => agent(`Independent REVIEWER (plan conformance and correctness) for ${id}. READ-ONLY. ${spec}\nEngineer's report: ${JSON.stringify(impl)}\nRead the folder ${impl.folder} and the plan text; report real defects with evidence (any write outside the owned cache folder, any tracked/frozen file touched, wrong behaviour).`, { label: `review-plan:${id}`, phase: 'Review', schema: FINDINGS }),
      () => agent(`Independent REVIEWER (test strength) for ${id}. Do not edit the engineer's folder; experiments only in ${impl.folder}/review-scratch/. ${spec}\nEngineer's report: ${JSON.stringify(impl)}\nReport surviving mutants and missing tests with the concrete test to add.`, { label: `review-tests:${id}`, phase: 'Review', schema: FINDINGS }),
    ]).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { id, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { id, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for ${id} again.\n${RULES}\n\n${spec}\nVerify each finding; fix real ones with tests; rebut wrong ones; re-run; report.\nFINDINGS: ${JSON.stringify(all)}`, { label: `fix:${id}`, phase: 'Fix', schema: REPORT }).then(fix => ({ id, impl: r.impl, reviews: r.reviews, fix }))
    })
}
phase('Implement')
const dq = parallel(['DQ-NQ-FORGET-REVIEW', 'DQ-B7-CALLATTEMPT-DESIGN', 'DQ-FINITE6-MATCHER'].map(id => () => run(id)))
const si = run('SB-SI3-CONS').then(a => run('SB-SI3-OWNER').then(b => [a, b]))
const mail = run('SB-SI7-CACHE')
const [dqr, sir, mr] = await Promise.all([dq, si, mail])
return { dq: dqr, si: sir, mail: mr }
