export const meta = {
  name: 'phase4-impl',
  description: 'Phase 4 (risk engine) following .cache/p4-design/PLAN.md: tasks one after another with the Linux gate green after each, independent review (the plan hardening round for chunk B), fixes, final verify. args.chunk is A (R0-R7) or B (R8-R14 plus H1-H4)',
  whenToUse: 'After Linux port chunk A is accepted and before chunk B; the user asked for Phase 4 and to continue without asking',
  phases: [
    { title: 'Build', detail: 'the tasks of the chunk, strictly in order' },
    { title: 'Review', detail: 'independent adversaries in parallel' },
    { title: 'Fix', detail: 'confirmed critical and major findings, then a final Linux verify' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const PLAN = ROOT + '/.cache/p4-design/PLAN.md'

const TASKS = {
  R0: { from: 360, to: 418, title: 'Guardrails before any risk code' },
  R1: { from: 419, to: 489, title: 'The hard limits become the user owned limits' },
  R2: { from: 490, to: 616, title: 'L0 decision vocabulary' },
  R3: { from: 617, to: 662, title: 'L0 inputs, ports and instrument filters for both venues' },
  R4: { from: 663, to: 714, title: 'Money and margin math' },
  R5: { from: 715, to: 784, title: 'Statistics' },
  R6: { from: 785, to: 848, title: 'Sizing components' },
  R7: { from: 849, to: 889, title: 'Book metrics and cap headroom' },
  R8: { from: 890, to: 947, title: 'Risk state and the kill switch' },
  R9: { from: 948, to: 1042, title: 'decide(): sizing chain, caps, leverage, independent verifier' },
  R10: { from: 1043, to: 1110, title: 'Gates, families, determinism, benchmark invariance' },
  R11: { from: 1111, to: 1162, title: 'Application layer trader.risk' },
  R12: { from: 1163, to: 1207, title: 'Runnable deliverable: ctl risk' },
  R13: { from: 1208, to: 1224, title: 'Phase 2 leverage cap from the limit set (approved by default)' },
  R14: { from: 1225, to: 1249, title: 'Phase exit' },
}
const CHUNKS = { A: ['R0', 'R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7'], B: ['R8', 'R9', 'R10', 'R11', 'R12', 'R13', 'R14'] }
const chunk = (args && args.chunk) || 'A'
if (!CHUNKS[chunk]) throw new Error('args.chunk must be A or B')

const COMMON = `
PROJECT ROOT ${ROOT} (git; the tree holds Phases 1-3 hardened, the router image, and the Linux port chunk A (L1-L5: the Linux runner scripts/linux_gate.py, Linux locks, the transition ledger, the Linux store, TLS and bootstrap); later port chunks come after Phase 4; build on the tree as it is). Product: an autonomous multi-AI crypto trading program, Linux only, running in a container on the user's MikroTik router; sole spec docs/spec/master-prompt.md (Phase 4 = risk engine); docs/spec/RULES-PRECEDENCE.md and docs/spec/readme-answers.md record precedence and every decision.
THE PLAN: ${PLAN} (1523 lines, written on 2026-10-15 by a design workflow). It is authoritative. Read lines 1-355 (what the planner checked, conflicts resolved, architecture, STANDING LAWS AND THE GATE) and lines 1250-1523 (the proposed starting hard limits, the hardening round, the hand-off interfaces, the runtime cost, what the planner decided) in full, then EVERY AMENDMENT appended after line 1523 (they are the user's later decisions and bind every task they name), then your own task. The plan's open questions were answered with their recommended defaults (docs/spec/readme-answers.md, row "Phase 4 plan and its defaults"): Phase 4 runs now, between port chunks A and B; R13 is approved; TradFi entries blocked while closed and 30 minutes before the close; drawdown action FLATTEN; durable risk state with Phase 5's store; paper starting equity 10,000 USD. Every hard-limit number carries the label "proposed default, not financial advice, to be calibrated" and is valid for BACKTEST, SIMULATION and PAPER only.
LAWS (in addition to the plan's): never revert, stash, reset, checkout or clean; NO git commits; scratch only under .cache/; no new downloads beyond what is already approved for the Linux runner; no order, cancel, leverage, margin-type, transfer or withdraw code and no new signed request (Phase 4 is decision logic only); no access to the user's router or any SSH host; no real key; public market data only within the Phase 3 limits. Several agents may run at the same time: never leave background processes or containers running.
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
const GATE = 'Finish with the gate exactly as section 3 of the plan defines it (C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-<your task>, against the transition ledger of the port, plus the arm64 leg where the plan requires it). The tree MUST be green before you return. Fix failures at the root, never by weakening a test, a tripwire or the ledger rules. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the gate is green; otherwise complete=false and not_done says exactly what is left.'

function taskPrompt(id, extra) {
  const t = TASKS[id]
  return COMMON + `
ROLE: Engineer for task ${id}: ${t.title}. Your task text is lines ${t.from}-${t.to} of ${PLAN}; read it completely, every line of the plan it points to, and the source files it names, before you write code.${extra || ''}
${GATE}`
}

phase('Build')
const done = []
for (const id of CHUNKS[chunk]) {
  // args.firstNote: a run cut off mid-task (for example by a usage limit) left uncommitted edits for the first task.
  const note = (args && args.firstNote && id === CHUNKS[chunk][0]) ? ' ' + args.firstNote : ''
  let r = await run(id, 'Build', taskPrompt(id, note))
  let attempt = 1
  while (r && !r.complete && attempt < 3) {
    attempt += 1
    log(id + ' incomplete, continuation ' + attempt + ': ' + (r.not_done || []).join(' | ').slice(0, 300))
    r = await run(id + '-cont' + attempt, 'Build', taskPrompt(id, ' A previous engineer worked on this task and stopped before finishing. Read the tree (git status, git diff, the files named in this report) and CONTINUE, do not restart. Previous report: ' + JSON.stringify({ summary: r.summary, files_changed: r.files_changed, not_done: r.not_done, deviations: r.deviations })))
  }
  if (!r || !r.complete) throw new Error(id + ' did not finish green after ' + attempt + ' attempts: stop here and look at the tree')
  log(id + ': ' + r.summary.slice(0, 400))
  done.push(r)
}
const touched = JSON.stringify(done.map(r => ({ area: r.area, files: r.files_changed, names: r.public_names, deviations: r.deviations, not_done: r.not_done })))

const REVIEW_RULES = `
REVIEW RULES: you do NOT change the tree. Anything that needs a modified file (mutations, planted violations) is done on a COPY under .cache/review-p4/<your label>/work and run through the Linux runner with that copy mounted (scripts/linux_gate.py, or the runner image directly); never mutate the real tree. Findings with severity critical, major or minor, each with evidence and a proposed fix. A claim without a reproduction is not a finding.
`
const REVIEWS = {
  A: [
    ['A-limits', 'Limit-ownership and configuration auditor for R0 and R1: the hard limits are class H, AI reach NEVER, accepted from HUMAN only, versioned, hashed and audited before effect; plant AI-reachable write paths, partial sets, NaN, inf, negative and unlimited values on a copy and prove each is refused; check the tripwire and contract changes of R0 grew only by the exact rows the plan names.'],
    ['A-math', 'Arithmetic auditor for R2 to R7 with Fraction oracles: margin, liquidation for linear and inverse contracts with the plan worked examples, fees, funding, rounding down to step and tick, min notional, the statistics windows and floors, the sizing components and the cap headroom net of reservations; arm64 hash comparison where the plan asks; at least 30 mutations on a copy.'],
    ['A-mutation', 'Mutation tester for R0 to R7: at least 40 targeted mutations on copies run through the Linux runner; survivors that protect a limit, a formula, a rounding direction or a floor are major.'],
  ],
  B: [
    ['H1', 'Hardening auditor H1 of section 6 of the plan (limit bypass): read lines 1383-1451 and perform it exactly on the finished phase.'],
    ['H2', 'Hardening auditor H2 of section 6 of the plan (arithmetic): read lines 1383-1451 and perform it exactly on the finished phase.'],
    ['H3', 'Hardening auditor H3 of section 6 of the plan (data-quality gating): read lines 1383-1451 and perform it exactly on the finished phase.'],
    ['H4', 'Hardening auditor H4 of section 6 of the plan (mutation testing, about 100 kills): read lines 1383-1451 and perform it exactly on the finished phase.'],
  ],
}

phase('Review')
const reviews = await parallel(REVIEWS[chunk].map(([label, brief]) => () => run(label, 'Review', COMMON + REVIEW_RULES + `
ROLE: ${brief}
The engineers of this chunk reported: ${touched}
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
ROLE: Final verifier. Do NOT change anything. Run the gate as section 3 of the plan defines it for the last task of this chunk (including the arm64 leg where required) and report exact counts and every failure (a failure that does not reproduce on a second run is reported as flaky with the evidence). Scan git status and git diff HEAD for anything outside the plan (Windows-only code left where the plan removes it, secrets, write-capable exchange code, stray files in the project root, caches that are not git-ignored). The minor findings that were NOT fixed: ${JSON.stringify(findings.filter(f => !(f.severity === 'critical' || f.severity === 'major')))}`)
return { chunk, build: done, review: reviews, fix, final: last, findings }
