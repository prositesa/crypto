export const meta = {
  name: 'brain-impl',
  description: 'AI brain implementation following .cache/brain-design/PLAN.md: tasks in order with the Linux gate green after each, independent review, fixes, final verify. Runs in a separate git worktree (args.root) so it can go in parallel with Phase 4 in the main tree. args.tasks lists the task ids (stage A now: B0-B4)',
  whenToUse: 'The user asked on 2026-10-15 what can run in parallel to save time; brain stage A is new L0 files plus small config corrections',
  phases: [
    { title: 'Build', detail: 'the tasks, strictly in order' },
    { title: 'Review', detail: 'independent adversaries in parallel' },
    { title: 'Fix', detail: 'confirmed critical and major findings, then a final Linux verify' },
  ],
}

const MAIN = 'C:/Users/NSDAA/CRYPTO'
const ROOT = (args && args.root) || 'C:/Users/NSDAA/CRYPTO-brain'
const PLAN = MAIN + '/.cache/brain-design/PLAN.md'

const TASKS = {
  B0: { from: 567, to: 606, title: 'Vocabulary and configuration corrections' },
  B1: { from: 607, to: 650, title: 'Wire, ids, canonical JSON' },
  B2: { from: 651, to: 702, title: 'Evidence pack and output schemas with strict validation' },
  B3: { from: 703, to: 765, title: 'Targets, labels, scoring, weights, calibration' },
  B4: { from: 766, to: 809, title: 'Pool, role routing, discussion state machine, records' },
  B5: { from: 810, to: 854, title: 'CLI output parsers, provider specs, fixture corpus for Claude and Gemini' },
}
const ids = (args && args.tasks) || ['B0', 'B1', 'B2', 'B3', 'B4']
for (const id of ids) if (!TASKS[id]) throw new Error('unknown task ' + id)

const COMMON = `
YOUR TREE: ${ROOT}. It is a git WORKTREE (branch brain-stage-a, made from commit 6ef8fe1) of the project whose main tree is ${MAIN}. Write code ONLY inside ${ROOT}. The main tree is READ-ONLY for you: at the same time other engineers build Phase 4 (the risk engine) there, uncommitted; never edit, run tests in, or run git commands that change anything in ${MAIN}. The plans and notes you must read live in the main tree's .cache (${MAIN}/.cache/...), which is git-ignored and therefore not in your worktree; read them from there by absolute path. Your own scratch goes under ${ROOT}/.cache/ (git-ignored there too). Run the gate from your tree: cd ${ROOT} && C:/Python314/python.exe -I scripts/linux_gate.py gate --label BR-<task> (it mounts ${ROOT}; several gates may run at once, each takes its own slot).
The tree holds Phases 1-3 hardened, the router image and the Linux port chunk A (L1-L5: scripts/linux_gate.py, Linux locks, the transition ledger, the Linux store, TLS and bootstrap). Product: an autonomous multi-AI crypto trading program, Linux only, in a container on the user's MikroTik router; sole spec docs/spec/master-prompt.md; docs/spec/RULES-PRECEDENCE.md and docs/spec/readme-answers.md record precedence and every decision (the main tree's copy of readme-answers.md has newer rows of 2026-10-15: read it from ${MAIN}/docs/spec/readme-answers.md).
THE PLAN: ${PLAN} (written on 2026-10-15 by a design workflow; authoritative). Read sections 0-6 (lines 1-557) in full, then the AMENDMENTS after line 1493 (the user's later decisions; they bind every task they name), then your own task. Its open questions were answered with the recommended defaults (readme-answers row "Brain plan defaults").
PARALLEL PHASE 4: the Phase 4 engineers in the main tree follow ${MAIN}/.cache/p4-design/PLAN.md. Where the brain plan says "if P4 already created X, import it", P4 has NOT landed in your tree: follow the plan's branch for "this file lands first" (for example create src/trader_domain/canonical_json.py exactly as your task says, matching the P4 plan's canonical rules: sorted keys, ASCII, compact, Decimal as canonical text, floats and NaN refused) and record it in deviations, so the merge can unify the two. Never touch risk.limits.* or any file the P4 plan R0-R7 owns beyond what your task names; when your task grows a tripwire or contract table, add exactly the rows your task names.
LAWS (in addition to the plan's): never revert, stash, reset, checkout or clean; NO git commits; no new downloads; no AI CLI is run, no sign-in, no network except what the gate itself does; no order, cancel, leverage, margin-type, transfer or withdraw code and no signed request; no access to the user's router or any SSH host; no real key or token. Never leave background processes or containers running.
`
const strArr = { type: 'array', items: { type: 'string' } }
const OUT = {
  type: 'object',
  properties: {
    area: { type: 'string' },
    complete: { type: 'boolean' },
    summary: { type: 'string' },
    files_changed: strArr,
    public_names: strArr,
    tests: { type: 'object', properties: { passed: { type: 'number' }, failed: { type: 'number' }, skipped: { type: 'number' }, command: { type: 'string' } } },
    mutations: strArr,
    deviations: strArr,
    not_done: strArr,
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, severity: { type: 'string' }, problem: { type: 'string' }, proposed_fix: { type: 'string' } }, required: ['id', 'severity', 'problem'] } },
  },
  required: ['area', 'complete', 'summary', 'not_done'],
}
async function run(label, phaseName, prompt) {
  let r = await agent(prompt, { label, phase: phaseName, schema: OUT })
  if (!r) { log('retrying ' + label); r = await agent(prompt, { label: label + '-retry', phase: phaseName, schema: OUT }) }
  return r
}
const GATE = 'Finish with the gate exactly as section 6 of the plan defines it (from your tree: C:/Python314/python.exe -I scripts/linux_gate.py gate --label BR-<your task>, against the transition ledger of the port, plus the arm64 leg where the plan requires it). The tree MUST be green before you return. Fix failures at the root, never by weakening a test, a tripwire or the ledger rules. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the gate is green; otherwise complete=false and not_done says exactly what is left.'

function taskPrompt(id, extra) {
  const t = TASKS[id]
  return COMMON + `
ROLE: Engineer for task ${id}: ${t.title}. Your task text is lines ${t.from}-${t.to} of ${PLAN}; read it completely, every line of the plan it points to, and the source files it names, before you write code.${extra || ''}
${GATE}`
}

phase('Build')
const done = []
for (const id of ids) {
  let r = await run(id, 'Build', taskPrompt(id))
  let attempt = 1
  while (r && !r.complete && attempt < 3) {
    attempt += 1
    log(id + ' incomplete, continuation ' + attempt + ': ' + (r.not_done || []).join(' | ').slice(0, 300))
    r = await run(id + '-cont' + attempt, 'Build', taskPrompt(id, ' A previous engineer worked on this task and stopped before finishing. Read your tree (git status, git diff, the files named in this report) and CONTINUE, do not restart. Previous report: ' + JSON.stringify({ summary: r.summary, files_changed: r.files_changed, not_done: r.not_done, deviations: r.deviations })))
  }
  if (!r || !r.complete) throw new Error(id + ' did not finish green after ' + attempt + ' attempts: stop here and look at the tree')
  log(id + ': ' + r.summary.slice(0, 400))
  done.push(r)
}
const touched = JSON.stringify(done.map(r => ({ area: r.area, files: r.files_changed, names: r.public_names, deviations: r.deviations, not_done: r.not_done })))

const REVIEW_RULES = `
REVIEW RULES: you do NOT change the tree. Anything that needs a modified file (mutations, planted violations) is done on a COPY under ${ROOT}/.cache/review-brain/<your label>/work and run through the Linux runner with that copy mounted; never mutate the real tree. Findings with severity critical, major or minor, each with evidence and a proposed fix. A claim without a reproduction is not a finding.
`
const REVIEWS = [
  ['R-contract', 'Contract auditor: every public name, field, cap, enum and golden of the tasks matches the plan text exactly; strict validation (extra=forbid, frozen, no floats in canonical JSON, ABSTAIN never mapped to LONG, SHORT or HOLD, UNKNOWN never PASS, NO_DECISION never shown as NO_TRADE); L0 purity (no I/O, no clock, no uuid or random, no trader.* import); the config corrections of B0 (enable checks, promo reach NEVER, risk.limits untouched); tripwire and contract tables grew only by the exact rows the plan names.'],
  ['R-mutation', 'Mutation tester: at least 40 targeted mutations on copies run through the Linux runner, covering ids and canonical bytes, schema validation, scoring and calibration arithmetic, the discussion state machine transitions and quorum, and the routing fallback; survivors that protect a validation, a formula or a state transition are major.'],
]

phase('Review')
const reviews = await parallel(REVIEWS.map(([label, brief]) => () => run(label, 'Review', COMMON + REVIEW_RULES + `
ROLE: ${brief}
The engineers reported: ${touched}
Plan: ${PLAN}.`)))

phase('Fix')
const findings = []
for (const c of reviews) { if (c && c.findings) for (const f of c.findings) findings.push({ from: c.area, ...f }) }
const blocking = findings.filter(f => f.severity === 'critical' || f.severity === 'major')
log('findings total ' + findings.length + ', critical or major ' + blocking.length)
let fix = null
if (blocking.length > 0) {
  fix = await run('fix', 'Fix', COMMON + `
ROLE: Engineer. Fix at the root every finding below (each came from an independent adversarial reviewer): for a surviving mutant add the stronger assertion; for a real defect fix the code and add a regression test; for a planted violation that was not caught, strengthen the tripwire. If you judge a finding wrong, say why in deviations and change nothing for it. Findings: ${JSON.stringify(blocking)}.
${GATE}`)
}
const last = await run('final-verify', 'Fix', COMMON + `
ROLE: Final verifier. Do NOT change anything. Run the gate in ${ROOT} for the last task (label BR-final, including the arm64 leg where required) and report exact counts and every failure (a failure that does not reproduce on a second run is reported as flaky with the evidence). Scan git status and git diff HEAD in ${ROOT} for anything outside the plan (secrets, write-capable exchange code, stray files in the project root, caches that are not git-ignored). List every file that the Phase 4 plan (${MAIN}/.cache/p4-design/PLAN.md, tasks R0-R7) also edits, so the merge knows where to look. The minor findings that were NOT fixed: ${JSON.stringify(findings.filter(f => !(f.severity === 'critical' || f.severity === 'major')))}`)
return { tasks: ids, build: done, review: reviews, fix, final: last, findings }
