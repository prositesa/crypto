export const meta = {
  name: 'p5-r1-pr20-pr41',
  description: 'Phase 5 round 1: finish the PR41 PAPER bridge, review/fix/gate/merge PR20, then PR41',
  phases: [
    { title: 'Bridge', detail: 'PR41: v9 fixture, v8 patch, the remaining bridge cases, Linux A/B' },
    { title: 'Review20', detail: 'PR20 per-component plan + test-strength reviews' },
    { title: 'Fix20', detail: 'fix PR20 findings, verify' },
    { title: 'Gate20', detail: 'PR20 authoritative gate + integrated review' },
    { title: 'Merge20', detail: 'verified merge of PR20' },
    { title: 'PR41', detail: 'PR41 on main: reviews, fix, gate, merge' },
  ],
}

const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/p5-r1`
const PR20B = 'codex/p5-e2-order-state'
const PR41B = 'codex/p5-e15-paper-venue'
const RULES = `
You work for Claude session 85437152 (machine win-naji). The user gave Claude every phase 5-20 on 2026-10-29 (docs/spec/readme-answers.md,
last sections); ROOT Codex stopped and handed over (its receipt: ${MAIN}/.cache/continuation-20261024/p5-e15-paper-venue-v1/root-user-directed-claude-handoff-20261029.json,
and HANDOFF on origin/main). Phase 5 = order management and reconciliation; plan ${MAIN}/.cache/p5-design/PLAN.md (tasks E0-E19, H1-H5, V,
every AMENDMENT and the E1/E2 errata); a decoded map of the current state: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md (read sections 2-6 first).
PR20 = ${PR20B} (E2-E8, E10, half of E11), PR41 = ${PR41B} (PR20 + E15 PaperVenue and the PAPER bridge). Neither is on main.
Rules:
- Work ONLY in your own isolated worktree. Fetch first. Branch X: 'git checkout -B work origin/X' and push with 'git push origin HEAD:X';
  before pushing, 'git fetch origin && git merge --no-edit origin/X' if X moved (another fixer may have pushed). Ordinary merges only;
  never rebase, force-push, reset or delete a shared branch. Do not touch Codex's worktrees under C:/Users/NSDAA/.codex/worktrees.
- NEVER create, copy or move a worktree, a repository copy, or any file/dir named .git under ${MAIN}/.cache. Scratch copies and pytest
  --basetemp go under your own worktree (a git-ignored .tmp-* dir) or the OS temp dir. Evidence logs go to ${EV}/<step>/.
- Do NOT edit docs/HANDOFF.md or docs/spec/readme-answers.md except to resolve a merge conflict, where you take origin/main's version.
- Linux checks from your worktree: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' then '--leg B' (Docker,
  shared slots; one leg at a time). The authoritative full gate is 'scripts/linux_gate.py gate --label <label>' (about 2 h; run it ONLY
  when your task says so). Windows: '${MAIN}/.venv/Scripts/python.exe' for ruff/mypy and pure-module pytest.
- Keep every original RED record; never relabel RED as GREEN; never weaken an assertion, a product limit, a leverage request, a
  fixture's financial values or a timeout to make a test pass (user 2026-10-29: the ARM leverage-1 proposal was rejected except the
  two shared synthetic OMS fixtures he approved). Do not widen the LIVE-only DurableRiskRepository / core.db / SQL 0003 CHECK to PAPER.
  Do not repeat a GREEN check whose inputs did not change.
- The arm64 leg: heavy risk-math tests time out under emulation; that blocker is being decided separately. Do NOT start arm64 runs.
  If the full gate's own arm64 spot step fails ONLY by an arm64 timeout, report it as ARM-TIMEOUT (not a code failure).
- No secret in any file, commit, log or message; never open credential files; no router access; no LIVE or paid calls.
- Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- Report in plain English, short sentences, with commits, paths and exact counts.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, changes: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, open_points: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const GATE = { type: 'object', properties: { result: { type: 'string' }, head: { type: 'string' }, tree: { type: 'string' }, failures: { type: 'array', items: { type: 'string' } }, arm_timeout_only: { type: 'boolean' }, log: { type: 'string' } }, required: ['result', 'head', 'failures'] }
const serious = rs => rs.filter(Boolean).flatMap(r => r.findings || []).filter(f => /blocker|major/i.test(f.severity || ''))

const GROUPS = [
  { key: 'E2-E3', files: 'src/trader_domain/exec_machine.py, exec_plan.py, exec_journal.py, recon_model.py, venue_protection.py and their tests (tests/unit/execution, tests/unit/recon, P-file 1)' },
  { key: 'E4-E5', files: 'src/trader/store/** (migrations 0001-0003, writer_thread.py, journal_db.py, repos/*, runtime.py), src/trader/admin/audit/*, src/trader/execution/ejournal.py, volatile.py, emergency_config.py and their tests' },
  { key: 'E6-E7-E8', files: 'tests/contract/venue/* (FakeBinance), src/trader/adapters/base/sbox_client.py, src/trader/adapters/binance/trade_endpoints.py, trade_face.py, parse_trade.py, license.py and their tests' },
  { key: 'E10', files: 'src/trader_domain/venue_core.py, venue_profile.py, src/trader/adapters/sim/* and their tests' },
  { key: 'E11', files: 'src/trader/execution/dispatch.py, oms.py, rate.py, intake.py, src/trader/bus/outbox.py, src/trader/sys/service/trade_wiring.py, production_ports.py and their tests' },
]

// ---- Bridge (PR41) runs in parallel with the PR20 reviews
const bridgeP = (async () => {
  const impl = await agent(`${RULES}
TASK (PR41 PAPER bridge, Codex's exact next step; read the receipt JSON and p5_map.md section 2 first):
1. Check out ${PR41B} (head 28eeee8c7 or newer).
2. v9 failure: tests/unit/risk/test_paper_native_boundaries.py::test_priced_inverse_pending_preserves_exact403_available_cash_and_working_identity
   stops because the fixture builds orders with the tests.unit.sim.order helper, which hard-codes BookLetter.SIMULATION while the
   profile is PAPER, and OrderRequest correctly refuses a client id whose book differs. Inspect EVERY PAPER order builder in that file
   and its helpers; build PAPER orders with the real client-id producer and the PAPER book. No invented ids, no assertion changes.
3. v8 failure: review the unapplied patch ${MAIN}/.cache/continuation-20261024/p5-e15-paper-venue-v1/native-paper-context-h1-v1/two-instrument-canonical-financial-clone-repair-v1/candidate.patch
   (tests only: clones PAPER financial Policy/Inputs through the canonical JSON codecs instead of passing a mappingproxy). Apply it if
   sound (commit it crediting Codex), else write the equivalent fix.
4. Run the PAPER bridge test files on Linux leg A and leg B (tests/unit/risk/test_paper_native_inputs.py, test_paper_native_context.py,
   test_paper_native_boundaries.py and the other files of the 37-case bundle named in the receipt / HANDOFF). Fix fixture faults one by
   one (never product code unless it is truly wrong; if product code is wrong, fix it minimally and say so). Ruff/format/mypy clean.
5. Push to ${PR41B}. Report the head, every failure you met and its cause.`, { label: 'bridge:impl', phase: 'Bridge', schema: IMPL, isolation: 'worktree' })
  if (!impl) return null
  const rv = await parallel([
    () => agent(`${RULES}
INDEPENDENT REVIEW, read-only (no commit/push): the PAPER bridge changes on ${PR41B} at ${impl.head_sha} since 28eeee8c7
('git diff 28eeee8c7 ${impl.head_sha}'). Are the fixture fixes honest (no faked ids, no weakened assertions or values, real producers
used)? Does the product code still refuse what it must? Findings with severity/file/problem/evidence/fix.`, { label: 'bridge:review', phase: 'Bridge', schema: REVIEW, isolation: 'worktree' }),
  ])
  const f = serious(rv)
  if (!f.length) return { impl, rv }
  const fix = await agent(`${RULES}
FIX these findings on ${PR41B} (head ${impl.head_sha}); re-run the affected tests on Linux A and B; push.
${JSON.stringify(f, null, 1)}`, { label: 'bridge:fix', phase: 'Bridge', schema: IMPL, isolation: 'worktree' })
  return { impl, rv, fix }
})()

// ---- PR20 reviews per component group (plan + tests), then fixes
phase('Review20')
const reviewed = await pipeline(GROUPS,
  g => parallel([
    () => agent(`${RULES}
INDEPENDENT REVIEW of PR20 component group ${g.key} (plan conformance), read-only: no commit/push. Branch origin/${PR20B} (head f3e0b7be3
or newer). Files: ${g.files}. Read the matching task sections of the plan (including amendments/errata) and p5_map.md section 4. Find:
required behaviour missing from what this PR CLAIMS to deliver for these tasks (do not list whole tasks the map already says are not
started, e.g. ExecEngine), wrong behaviour, safety holes (anything that could send a real order, lose money state, or accept a forged
id/authority), contradictions with docs/spec/RULES-PRECEDENCE.md or readme-answers. Findings: severity blocker/major/minor, file:line,
problem, evidence, fix. Say plainly if none.`, { label: `rv-plan:${g.key}`, phase: 'Review20', schema: REVIEW, isolation: 'worktree' }),
    () => agent(`${RULES}
INDEPENDENT TEST-STRENGTH REVIEW of PR20 component group ${g.key}: no commit/push. Check out origin/${PR20B} detached in your worktree.
Files: ${g.files}. Write 12-25 meaningful mutants of the production code (remove a guard, flip a comparison, drop a field, change a
constant, skip a write/fsync, reorder journal-before-effect), apply each on a scratch copy inside your worktree, run the group's tests
(Linux leg B for anything touching the store/OS; Windows .venv for pure L0), restore byte-exact (check git status clean at the end).
Also check the plan's named mutation IDs for these tasks that p5_map.md lists as without current credit. Each SURVIVING mutant is a
finding (major if it removes required behaviour) naming the test that should kill it. Report killed/survived counts.`, { label: `rv-tests:${g.key}`, phase: 'Review20', schema: REVIEW, isolation: 'worktree' }),
  ]),
  async (rv, g) => {
    const f = serious(rv)
    if (!f.length) return { g: g.key, findings: 0 }
    const fix = await agent(`${RULES}
FIX the PR20 ${g.key} findings below on ${PR20B}: add the missing tests for surviving mutants, fix code that is wrong. Stay in the
group's files (${g.files}) plus their tests. Re-run the group's tests on Linux A and B, ruff/format/mypy. Fetch and merge origin/${PR20B}
before you push (other groups' fixers push to the same branch). If a finding is wrong, give the evidence instead of changing code.
${JSON.stringify(f, null, 1)}`, { label: `fix:${g.key}`, phase: 'Fix20', schema: IMPL, isolation: 'worktree' })
    const ver = fix ? await agent(`${RULES}
VERIFY, read-only: are these PR20 ${g.key} findings really resolved on origin/${PR20B} (head ${fix.head_sha} or newer)? Re-run the
specific mutants/tests yourself on a scratch copy in your worktree. Per finding: RESOLVED or NOT with evidence.
${JSON.stringify(f, null, 1)}`, { label: `verify:${g.key}`, phase: 'Fix20', schema: REVIEW, isolation: 'worktree' }) : null
    return { g: g.key, findings: f.length, fix, ver }
  })
log(`PR20 groups: ${reviewed.filter(Boolean).map(r => `${r.g}:${r.findings}${r.ver ? ' verify ' + (r.ver.verdict || '').slice(0, 30) : ''}`).join('; ')}`)

// ---- PR20 gate + integrated review
phase('Gate20')
let g20 = null
for (let round = 1; round <= 2; round++) {
  const [gate, integ] = await parallel([
    () => agent(`${RULES}
PR20 AUTHORITATIVE GATE round ${round}. Check out ${PR20B} (newest head), 'git merge --no-edit origin/main' (docs conflicts: main's
version), run the PR20 test files once on leg B as a smoke check, push the merge to ${PR20B}, then run
'C:/Python314/python.exe -I scripts/linux_gate.py gate --label PR20-foundation-r${round}' (about 2 h; wait for it). Report GREEN/RED,
the head and tree ('git rev-parse HEAD HEAD^{tree}'), every failure (test id + fingerprint), whether the ONLY failures are arm64
timeouts (arm_timeout_only), and the log path; copy the gate result JSON to ${EV}/gate20-r${round}/.`, { label: `gate20:r${round}`, phase: 'Gate20', schema: GATE, isolation: 'worktree' }),
    () => round === 1 ? agent(`${RULES}
INDEPENDENT INTEGRATED REVIEW of PR20 as one unit, read-only: origin/${PR20B} vs origin/main. Look across components: E2 plans vs E11
dispatch, E4 store schema vs repos vs E5 journals, E7 client vs E8 face vs the software live lock (no live write path may be reachable:
check the transport spy and LiveLockOpen wiring), E10 SimExchange vs E6 FakeBinance contract, import-linter contracts and
tests/architecture rows, anything that only shows when the pieces are together. Findings with severity/file/problem/fix.`, { label: 'integ20', phase: 'Gate20', schema: REVIEW, isolation: 'worktree' }) : Promise.resolve(null),
  ])
  g20 = { gate, integ: integ || (g20 && g20.integ) }
  const ok = gate && (/GREEN/i.test(gate.result || '') || gate.arm_timeout_only)
  const integBad = serious([g20.integ])
  if (ok && !integBad.length) break
  if (round === 2) break
  await agent(`${RULES}
FIX the PR20 gate failures and integrated-review blocker/major findings below on ${PR20B}. Keep the original RED records. Run the
failing tests on Linux A and B. Fetch/merge before push.
Gate: ${JSON.stringify(gate, null, 1)}
Integrated review: ${JSON.stringify(integBad, null, 1)}`, { label: `gatefix20:r${round}`, phase: 'Gate20', schema: IMPL, isolation: 'worktree' })
}

const ok20 = g20 && g20.gate && /GREEN/i.test(g20.gate.result || '') && !serious([g20.integ]).length
phase('Merge20')
let m20 = null
if (ok20) {
  m20 = await agent(`${RULES}
VERIFIED MERGE of PR #20. The gate passed on ${PR20B} head ${g20.gate.head} (tree ${g20.gate.tree}) and the integrated review has no
open blocker/major. Steps: confirm origin/${PR20B} still equals ${g20.gate.head} (else STOP and report); update the PR body with gh (what
it delivers per E-task, what is NOT in it, the gate label PR20-foundation, reviews, the arm64 status: deferred to the Phase 5 V step);
'gh pr ready 20 --repo prositesa/crypto'; 'gh pr merge 20 --repo prositesa/crypto --merge --match-head-commit ${g20.gate.head}'.
Then fetch and check: the merge commit has parents (old main, ${g20.gate.head}); 'git diff ${g20.gate.tree} origin/main' is empty except
docs/HANDOFF.md / readme-answers changed on main meanwhile (list them). Do not delete branches. Report the merge commit and checks.`, { label: 'merge20', phase: 'Merge20', schema: { type: 'object', properties: { merge_commit: { type: 'string' }, checks: { type: 'string' }, problems: { type: 'array', items: { type: 'string' } } }, required: ['merge_commit', 'checks'] } })
} else {
  log('PR20 not merged: gate or integrated review not clean')
}

// ---- PR41 after PR20
phase('PR41')
const bridge = await bridgeP
if (!m20 || !m20.merge_commit) return { reviewed, g20, m20, bridge, pr41: 'skipped: PR20 not merged' }
const E15 = 'src/trader/adapters/paper/*, src/trader/adapters/binance/market_client.py, parse_mark_price_klines.py, src/trader_domain/paper_financial.py, paper_cash.py, paper_gap.py, venue_gap.py, the PAPER money codec, the PAPER risk bridge and their tests'
const rv41 = await parallel([
  () => agent(`${RULES}
PR41 now: first, in your worktree, check out ${PR41B}, 'git merge --no-edit origin/main' (PR20 is merged now; docs conflicts: main's
version), run the PAPER bridge files on leg B as a smoke check, push. THEN review read-only the E15 delta (git diff origin/main...HEAD)
for plan conformance: ${E15}. Report what is complete and accepted-ready as a bounded component, what E15 scope is still missing (list
it, it continues in a later PR), and blocker/major findings in what IS there.`, { label: 'rv41-plan', phase: 'PR41', schema: REVIEW, isolation: 'worktree' }),
  () => agent(`${RULES}
TEST-STRENGTH REVIEW of PR41's E15 delta (${E15}) against origin/main after PR20's merge (merge origin/main into a scratch branch in your
worktree first; never push). 12-25 meaningful mutants, scratch copies, Linux leg B, restore byte-exact. Surviving mutants = findings.`, { label: 'rv41-tests', phase: 'PR41', schema: REVIEW, isolation: 'worktree' }),
])
const f41 = serious(rv41)
if (f41.length) await agent(`${RULES}
FIX the PR41 findings on ${PR41B} (fetch/merge first), Linux A and B for the affected tests, push.
${JSON.stringify(f41, null, 1)}`, { label: 'fix41', phase: 'PR41', schema: IMPL, isolation: 'worktree' })
const gate41 = await agent(`${RULES}
PR41 AUTHORITATIVE GATE: check out ${PR41B} newest, merge origin/main if it moved (push), then
'C:/Python314/python.exe -I scripts/linux_gate.py gate --label PR41-e15-r1' (about 2 h). Report like the PR20 gate (result, head, tree,
failures, arm_timeout_only, log); copy the result JSON to ${EV}/gate41/.`, { label: 'gate41', phase: 'PR41', schema: GATE, isolation: 'worktree' })
let m41 = null
if (gate41 && /GREEN/i.test(gate41.result || '')) {
  m41 = await agent(`${RULES}
VERIFIED MERGE of PR #41 at ${gate41.head} (tree ${gate41.tree}), exactly like PR20's: confirm head unchanged, PR body (bounded E15
component: what is in, what E15 scope continues later, gate PR41-e15-r1, reviews, arm64 deferred), gh pr ready 41, gh pr merge 41
--merge --match-head-commit ${gate41.head}, parent and tree checks. Report.`, { label: 'merge41', phase: 'PR41', schema: { type: 'object', properties: { merge_commit: { type: 'string' }, checks: { type: 'string' }, problems: { type: 'array', items: { type: 'string' } } }, required: ['merge_commit', 'checks'] } })
}
return { reviewed, g20, m20, bridge, rv41, gate41, m41 }
