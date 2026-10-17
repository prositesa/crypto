export const meta = {
  name: 'linux-port-impl',
  description: 'Linux-only port of the trading program in chunks, following .cache/linux-design/PLAN.md: tasks one after another with the Linux gate green after each, independent review, fixes, final Linux verify. args.chunk is A (L1-L5), B (L6-L10) or C (H1-H3 and L12)',
  whenToUse: 'After the Phase 3 hardening run finished; the user approved the Linux port, downloads and D1-D5 on 2026-10-15',
  phases: [
    { title: 'Build', detail: 'the tasks of the chunk, strictly in order' },
    { title: 'Review', detail: 'independent adversaries in parallel' },
    { title: 'Fix', detail: 'confirmed critical and major findings, then a final Linux verify' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const PLAN = ROOT + '/.cache/linux-design/PLAN.md'

const TASKS = {
  L1: { from: 127, to: 204, title: 'Linux runner, Linux locks, transition ledger' },
  L2: { from: 205, to: 236, title: 'Store: file identity, names and volume on Linux' },
  L3: { from: 237, to: 259, title: 'Store: the single-writer lock and process fixtures on Linux' },
  L4: { from: 260, to: 279, title: 'Transport on Linux: TLS trust and selector-loop evidence' },
  L5: { from: 280, to: 301, title: 'Configuration, bootstrap, preflight and command texts' },
  L6: { from: 302, to: 357, title: 'Encrypted file vault beside the old one' },
  L7: { from: 358, to: 387, title: 'Switch-over and removal of every Windows-only part; the ledger closes' },
  L8: { from: 388, to: 424, title: 'Core service entry, 24/7' },
  L9: { from: 425, to: 481, title: 'Image 0.2.0: accounts, supervisor, key flow, wrappers, logs, health' },
  L10: { from: 482, to: 503, title: 'Release channel: bundles, trader-release, deploy client' },
  H1: { from: 504, to: 527, title: 'Hardening: vault and key flow security' },
  H2: { from: 528, to: 545, title: 'Hardening: scope tripwires and contracts keep their teeth' },
  H3: { from: 546, to: 553, title: 'Hardening: Linux gate on x86_64 and arm64' },
  L12: { from: 586, to: 631, title: 'Early portal page skeleton: health plus live market data from the Phase 3 hub' },
}
const CHUNKS = { A: ['L1', 'L2', 'L3', 'L4', 'L5'], B: ['L6', 'L7', 'L8', 'L9', 'L10'], C: ['H1', 'H2', 'H3', 'L12'] }
const chunk = (args && args.chunk) || 'A'
if (!CHUNKS[chunk]) throw new Error('args.chunk must be A, B or C')

const COMMON = `
PROJECT ROOT ${ROOT} (git; HEAD f3d76a2 holds Phases 1-3, the Phase 3 hardening fixes and deploy/router/ (container image 0.1.2); the tree was clean when the port started; earlier tasks of this port may have changed it since: build on the tree as it is). The user dropped Windows ENTIRELY on 2026-10-15: the product is Linux only and runs in a container on his MikroTik CCR2116 (linux/arm64); the laptop is only the development screen.
THE PLAN: ${PLAN} (735 lines, written on 2026-10-15 by a design workflow). It is authoritative. Read lines 1-124 (how the reports were merged, THE LINUX GATE AND THE TRANSITION LEDGER, the STANDING LAWS, the start condition, WHAT MUST NOT CHANGE) and lines 632 to the END of the file (decisions, user actions, router commands, unverified items, and the amendments appended after line 735, including the PORTAL STYLE amendment that binds L12) in full, then your own task. The user APPROVED the plan's decisions D1-D5 with their defaults on 2026-10-15 (D1 git in the runner and the PyPI JSON index read; D3 hybrid delivery; D4 the USB HDD with a permanent WARN; D5 portal from the laptop only with one-time-code pairing). Where the repository differs from the plan, follow the repository for facts and the plan for decisions, and report the deviation.
LAWS (in addition to the plan's): never revert, stash, reset, checkout or clean; NO git commits; scratch only under .cache/; downloads only those the plan lists as approved; no access to the user's router, its container or any SSH host; no real key, no vault or exchange command against real secrets; public market data only within the Phase 3 limits. Several agents may run at the same time: never leave background processes or containers running; kill a hung one by its id before you finish.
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
const GATE = 'Finish with GATE(your task) exactly as the plan defines it in section 1 (the Linux gate through scripts/linux_gate.py once L1 has created it; L1 itself creates it and must end green against its own ledger), plus the arm64 and container legs where the plan requires them for your task. The tree MUST be green before you return. Fix failures at the root, never by weakening a test, a tripwire or the ledger rules. Return honest counts, one line per mutation (the edit and the failing test id), and set complete=true ONLY if every item of your task is done and the gate is green; otherwise complete=false and not_done says exactly what is left.'

function taskPrompt(id, extra) {
  const t = TASKS[id]
  return COMMON + `
ROLE: Engineer for task ${id}: ${t.title}. Your task text is lines ${t.from}-${t.to} of ${PLAN}; read it completely, every line of the plan it points to, and the source files it names, before you write code.${extra || ''}
${GATE}`
}

phase('Build')
const done = []
for (const id of CHUNKS[chunk]) {
  let r = await run(id, 'Build', taskPrompt(id))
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
REVIEW RULES: you do NOT change the tree. Anything that needs a modified file (mutations, planted violations) is done on a COPY under .cache/review-linux/<your label>/work and run through the Linux runner with that copy mounted (scripts/linux_gate.py, or the runner image directly); never mutate the real tree. Findings with severity critical, major or minor, each with evidence and a proposed fix. A claim without a reproduction is not a finding.
`
const REVIEWS = {
  A: [
    ['A-store', 'Store adversary for L2 and L3 on Linux: the writer lock (flock on the sidecar, never lockf, never opening or closing the database file in a probe), process death and stale holders, bind-mount and symlink aliases, inode identity, volume classification from mountinfo (the USB HDD is a WARN), names and path limits; plant at least 25 mutations on a copy and report survivors.'],
    ['A-runner', 'Runner, locks and ledger auditor for L1, L4 and L5: the Linux locks are hash-pinned for x86_64 and aarch64 with the same versions minus pywin32 and honour the cooldown policy; the ledger compares by set equality, only shrinks and refuses entries owned by earlier tasks; TLS trusts only the Debian CA bundle and fails closed; bootstrap paths are POSIX and the data and the vault never live under /home/trader; run the gate yourself and the arm64 leg on its spot list; try to make the gate pass while a test is broken (it must not).'],
    ['A-mutation', 'Mutation tester for L1 to L5: at least 40 targeted mutations on copies, run through the Linux runner; survivors that protect a lock, an identity check, a trust decision, a path rule or the ledger are major.'],
  ],
  B: [
    ['B-vault', 'Vault and key-flow adversary for L6, L7 and L9: AES-GCM format, nonces never reused, AAD binding, atomic replace and backups, wrong or missing key fails closed, the key never appears in logs, argv, exceptions, the environment of ANY Python process or SSH session, image layers or Config.Env; the AI tools running as trader cannot read the vault; try symlink and hard-link attacks on the paths root prepares; at least 25 mutations.'],
    ['B-service', 'Service and image adversary for L8, L9 and L10 under the Linux runner and the container leg: graceful stop within the RouterOS stop-time, PID 1 catches SIGTERM (SigCgt), restart with backoff, the Unix socket API answers only the pinned verbs and checks SO_PEERCRED, health, logs, bundles with hash verification and automatic rollback, the deploy account cannot do more than deploy; at least 25 mutations.'],
    ['B-scope', 'Scope and tripwire auditor for L6 to L10: plant violations on a copy (an order or listenKey string, a network module outside the granted rows, a second SCOPE-CRED row, a secret written to the environment) and prove each is caught; the read-only rule still holds; the tables grew only by the exact rows the plan names.'],
  ],
  C: [
    ['C-portal', 'Portal adversary for L12: it is reachable only from 192.168.0.100 by design (the router firewall) and the one-time-code pairing cannot be bypassed or replayed; it shows only public data and health, never secrets; it cannot send orders or change settings; it survives the hub being down (UNKNOWN, never a fake value); Arabic first renders correctly; at least 20 mutations.'],
    ['C-final', 'Final whole-port reviewer: run GATE strictly (no ledger), the arm64 leg and the container leg; scan the whole diff against HEAD for anything Windows-only left behind, for secrets, for write-capable exchange code, and for tripwire tables that grew beyond the plan; compare the result with the plan task by task and list what is missing.'],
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
ROLE: Final verifier. Do NOT change anything. Run GATE (the Linux gate as the plan defines it for the last task of this chunk, including the arm64 and container legs where required) and report exact counts and every failure (a failure that does not reproduce on a second run is reported as flaky with the evidence). Scan git status and git diff HEAD for anything outside the plan (Windows-only code left where the plan removes it, secrets, write-capable exchange code, stray files in the project root, caches that are not git-ignored). The minor findings that were NOT fixed: ${JSON.stringify(findings.filter(f => !(f.severity === 'critical' || f.severity === 'major')))}`)
return { chunk, build: done, review: reviews, fix, final: last, findings }
