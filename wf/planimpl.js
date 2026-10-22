export const meta = {
  name: 'plan-impl',
  description: 'Generic implementation of tasks from one design plan: tasks in order with the Linux gate green after each (one full gate per task, targeted runs while working), independent review, fixes, final verify. args: {plan, tasks:[{id,from,to,title}], root?, label, context?}',
  whenToUse: 'Implementing a slice of any .cache/<x>-design/PLAN.md (first used for the multi-venue tasks MV0-MV1 between P4 R4 and R5)',
  phases: [
    { title: 'Build', detail: 'the tasks, strictly in order' },
    { title: 'Review', detail: 'independent adversaries in parallel' },
    { title: 'Fix', detail: 'confirmed critical and major findings, then a final Linux verify' },
  ],
}

// args.main: the main tree of the machine (default the laptop's); a cloud session passes /home/user/crypto.
const MAIN = (args && args.main) || 'C:/Users/NSDAA/CRYPTO'
const CLOUD = MAIN.startsWith('/')
if (!args || !Array.isArray(args.tasks) || !args.tasks.length || !args.label) throw new Error('args needs tasks[], label (and plan, or a plan per task)')
for (const t of args.tasks) if (!(t.plan || args.plan)) throw new Error('task ' + t.id + ' has no plan')
const ROOT = args.root || MAIN
const PLAN = args.plan || args.tasks[0].plan
const PLANS = [...new Set(args.tasks.map(t => t.plan || args.plan))]
const LABEL = args.label

const COMMON = `
YOUR TREE: ${ROOT}${ROOT === MAIN ? ' (the main tree)' : ` (a git worktree of the main tree ${MAIN}; the plans and notes live in the main tree's git-ignored .cache, read them there by absolute path; write only in your tree)`}. The tree holds: ${args.state || 'Phases 1-3 hardened, the router image, the Linux port chunk A and the Phase 4 tasks done so far (see git status and git log)'}. Never revert work you did not write. Product: an autonomous multi-AI crypto trading program, Linux only, in a container on the user's MikroTik router; it trades Binance, Bybit, OKX and Kraken futures (USDT linear perpetuals on Bybit and OKX; Binance USD-M and COIN-M; Kraken USD-settled multi-collateral perpetuals). Read AGENTS.md and the newest entries of docs/HANDOFF.md first; another assistant may have worked here before you. Sole spec docs/spec/master-prompt.md; docs/spec/RULES-PRECEDENCE.md and docs/spec/readme-answers.md (main tree) record precedence and every decision.
THE PLAN(S): ${PLANS.join(' and ')}. Each task names its own plan below; that plan is authoritative for it. Read its sections up to the task list in full (what was checked, conflicts, architecture, standing laws and the gate), every AMENDMENT at its end, then your own task. Other plans it names (.cache/p4-design, p5-design, brain-design, p10-design, p12-design, p17-design, linux-design, each with its AMENDMENTS) are read where your task points to them. ${args.context || ''}
LAWS (in addition to the plan's): never revert, stash, reset, checkout or clean; NO git commits; scratch only under .cache/; no new downloads; no order, cancel, leverage, margin-type, transfer or withdraw code and no new signed request unless your task text says so explicitly; no access to the user's router, any SSH host or any exchange account; no real key; public market data only within the limits your task names. Never leave background processes or containers running.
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
const GATE = CLOUD ? `GATE (cloud session: Docker cannot build the gate image here, so the cloud gate runs the same steps; see .cache/cloud-gate/README.md), efficiently: while you work and for EACH mutation, use targeted runs only: cd ${ROOT} && PYTHONPATH=${ROOT}/src PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC /home/user/venv314/bin/python -m pytest -q -p no:cacheprovider <the test files you touch> (PYTHONPATH makes this tree's src win over the venv's editable install of the main tree), plus /home/user/venv314/bin/ruff check, ruff format --check and mypy --strict for the files you touch (mypy has exactly the 6 ledger errors). Run the FULL gate exactly ONCE, on the final tree: /opt/venv/bin/python /home/user/gate/drive.py ${LABEL}-<task> --src ${ROOT} (about 40 minutes; one run at a time, it waits for a free slot; GREEN means ledger-exact against scripts/linux_ledger.json; the run folder is /home/user/gate/runs/${LABEL}-<task>/). Run it a second time only if the first failed and you changed something. The tree MUST be green before you return. Fix failures at the root, never by weakening a test, a tripwire or the ledger rules. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the full gate is green; otherwise complete=false and not_done says exactly what is left.` : `GATE, efficiently: while you work and for EACH mutation, use targeted runs only (C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B --label ${LABEL}-<task>-work -- <the test files you touch>, plus the plan's lint or type steps for the files you touch). Run the FULL gate exactly ONCE, on the final tree, as the plan's standing laws define it (from ${ROOT}: C:/Python314/python.exe -I scripts/linux_gate.py gate --label ${LABEL}-<task>, ledger-exact while scripts/linux_ledger.json exists, plus the arm64 leg where the task says so); run it a second time only if the first failed and you changed something. The tree MUST be green before you return. Fix failures at the root, never by weakening a test, a tripwire or the ledger rules. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the full gate is green; otherwise complete=false and not_done says exactly what is left.`

function taskPrompt(t, extra) {
  return COMMON + `
ROLE: Engineer for task ${t.id}: ${t.title}. Your task text is lines ${t.from}-${t.to} of ${t.plan || PLAN}; read it completely, every line of the plans it points to, and the source files it names, before you write code.${extra || ''}
${GATE}`
}

phase('Build')
const done = []
for (const t of args.tasks) {
  let r = await run(t.id, 'Build', taskPrompt(t))
  let attempt = 1
  while (r && !r.complete && attempt < 3) {
    attempt += 1
    log(t.id + ' incomplete, continuation ' + attempt + ': ' + (r.not_done || []).join(' | ').slice(0, 300))
    r = await run(t.id + '-cont' + attempt, 'Build', taskPrompt(t, ' A previous engineer worked on this task and stopped before finishing. Read the tree (git status, git diff, the files named in this report) and CONTINUE, do not restart. Previous report: ' + JSON.stringify({ summary: r.summary, files_changed: r.files_changed, not_done: r.not_done, deviations: r.deviations })))
  }
  if (!r || !r.complete) throw new Error(t.id + ' did not finish green after ' + attempt + ' attempts: stop here and look at the tree')
  log(t.id + ': ' + r.summary.slice(0, 400))
  done.push(r)
}
// args.buildOnly: stop after the build (the lead commits each green task and reviews at the end of the slice).
if (args.buildOnly) return { tasks: args.tasks.map(t => t.id), build: done }
const touched = JSON.stringify(done.map(r => ({ area: r.area, files: r.files_changed, names: r.public_names, deviations: r.deviations, not_done: r.not_done })))

const REVIEW_RULES = `
REVIEW RULES: you do NOT change the tree. Anything that needs a modified file (mutations, planted violations) is done on a COPY under ${ROOT}/.cache/review-${LABEL}/<your label>/work and run through the Linux runner with that copy mounted; never mutate the real tree. Findings with severity critical, major or minor, each with evidence and a proposed fix. A claim without a reproduction is not a finding.
`
const REVIEWS = args.reviews || [
  ['contract', 'Contract auditor: every public name, field, enum, code and golden of the tasks matches the plan text exactly; L0 purity; tripwire and contract tables grew only by the exact rows the plan names; nothing earlier (Phases 1-3, P4 R0-R4) changed behaviour except where the task text says so; with only Binance configured the behaviour is byte-identical to before.'],
  ['mutation', 'Mutation tester: at least 30 targeted mutations on copies run through the Linux runner, covering every new validation, key, rule table row and code path of the tasks; survivors that protect a validation, a formula or a venue boundary are major.'],
]

phase('Review')
const reviews = await parallel(REVIEWS.map(([label, brief]) => () => run(label, 'Review', COMMON + REVIEW_RULES + `
ROLE: ${brief}
The engineers reported: ${touched}
Plans: ${PLANS.join(', ')}.`)))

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
ROLE: Final verifier. Do NOT change anything. Run the full gate in ${ROOT} once (label ${LABEL}-final, plus the arm64 leg where the tasks require it) and report exact counts and every failure (a failure that does not reproduce on a second run is reported as flaky with the evidence). Scan git status and git diff HEAD for anything outside the plan (secrets, write-capable exchange code outside the task text, stray files in the project root, caches that are not git-ignored). The minor findings that were NOT fixed: ${JSON.stringify(findings.filter(f => !(f.severity === 'critical' || f.severity === 'major')))}`)
return { tasks: args.tasks.map(t => t.id), build: done, review: reviews, fix, final: last, findings }
