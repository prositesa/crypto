export const meta = {
  name: 'p5-r7-debts-exit',
  description: 'Phase 5 extra lanes: PAPER persistence growth, risk_publication growth, Phase 5 exit names + report skeleton (impl + one review + fix)',
  phases: [{ title: 'PaperDelta' }, { title: 'RiskDelta' }, { title: 'Exit' }],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of Phase 5. Plans: ${MAIN}/.cache/p5-design/PLAN.md, ${MAIN}/.cache/p4-design/PLAN.md.
Decoded state: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md. Spend tokens on code, not on re-reading. Six other Phase 5 lanes run in parallel
(E12, E9-E8, SI6, E16, E14, MV17) on their own branches; do not touch their files.
Rules: own isolated worktree; create your branch from the named base, push, open a DRAFT PR into main with 'C:/Program Files/GitHub CLI/gh.exe pr create
--repo prositesa/crypto --draft ...' (body ends with: 🤖 Generated with [Claude Code](https://claude.com/claude-code)); before each push fetch and merge your
branch; ordinary merges only; never rebase/force-push. Never create any file/dir named .git or a repo copy under ${MAIN}/.cache. docs/HANDOFF.md and
docs/spec/readme-answers.md: do not edit (no invented user decisions). Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>'
(Docker is busy; one leg at a time). No full gate. Windows ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy. Never weaken an assertion, limit,
hash/golden byte-identity rule or product rule. No secret anywhere. Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>.
Report briefly: branch, head, PR, what is built, counts per leg, left.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, built: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const serious = r => ((r && r.findings) || []).filter(f => /blocker|major/i.test(f.severity || ''))
async function lane(L) {
  const impl = await agent(`${RULES}\nLANE ${L.key}: ${L.task}`, { label: `${L.key}:impl`, phase: L.key, schema: IMPL, isolation: 'worktree' })
  if (!impl) return { lane: L.key, impl: null }
  const rv = await agent(`${RULES}
INDEPENDENT REVIEW of lane ${L.key} (one agent, both parts), no commit/push. Check out origin/${impl.branch} at ${impl.head_sha} detached.
It had to build: ${L.task}
Part 1 correctness and safety (no lost money state, hash chains and goldens intact, restart/replay equal to before): findings blocker/major/minor with
file:line, evidence, fix. Part 2: 12-20 mutants of the new code on scratch copies in your worktree, run its tests (Linux leg B), restore byte-exact;
survivors are findings. Report killed/survived.`, { label: `${L.key}:review`, phase: L.key, schema: REVIEW, isolation: 'worktree' })
  const f = serious(rv)
  const fix = f.length ? await agent(`${RULES}\nFIX on ${impl.branch} (head ${impl.head_sha}) every finding below; tests for survivors; Linux A and B for the touched tests; ruff/format/mypy; push. If a finding is wrong, give evidence.\n${JSON.stringify(f, null, 1)}`, { label: `${L.key}:fix`, phase: L.key, schema: IMPL, isolation: 'worktree' }) : null
  return { lane: L.key, branch: impl.branch, head: (fix && fix.head_sha) || impl.head_sha, pr: impl.pr, left: (fix && fix.left) || impl.left, review: { verdict: rv && rv.verdict, killed: rv && rv.killed, survived: rv && rv.survived, serious: f.length } }
}
const LANES = [
  { key: 'PaperDelta', task: `Branch claude/p5-paper-delta from origin/codex/p5-e15-paper-venue (PR #41 head 117639e28; do NOT push to PR #41's branch). The PR #41
review's major finding: every PaperVenue transition stores the full PaperState (all engines, all order/fill/income history) in the audit payload and the
outbox; refresh() commits even when nothing changed; every latest/operation/batches call re-verifies the whole audit chain and replays everything, so
storage grows quadratically and each call slows linearly (src/trader/store/repos/paper.py ~166-220, 284-305; src/trader/adapters/paper/venue.py ~493-595).
Fix it without weakening any check: delta transitions plus verified checkpoints, incremental verification from the last verified sequence (the chain
must still prove every byte), skip a no-op refresh, index operation ids. Restart and replay must give exactly the same state as before; existing rows
stay readable. Add a test that counts the work per call over many transitions (bounded, not growing with history).` },
  { key: 'RiskDelta', task: `Branch claude/p5-risk-delta from origin/main (PR #20 is merged there). PR #20's E4-E5 fixer left this open (P4/R8 design): each
risk_publication row stores the whole cumulative NativeFinancialState; records, receipts, contexts and ledger tombstones grow with every decision in the
P4 in-memory root (src/trader/risk/memory_store.py), so bytes per row and encode/decode per decision are O(history); also RiskAuditSink.records() plus
verify_chain in SqlRiskStore.save and the ownership-history scan are linear per call. Design and build a bounded scheme within the P4 R8 rules
(.cache/p4-design/PLAN.md R8; every P4 golden byte-identical, check MVP-7 / the KR1 legacy-bytes rule in trader_domain/risk_inputs.py): e.g. periodic
verified snapshots plus deltas, incremental chain verification. Restart must restore exactly the same RiskState. Test that work per decision is bounded.` },
  { key: 'Exit', task: `Branch claude/p5-exit-names from origin/main. (1) Draft PHASE_EXIT_NAMES[5] for src/trader/config/keys.py from AR-P-05 in docs/ARCHITECTURE.md
(duplicate_orders = 0, unprotected_after_recovery = 0, live_writes_enabled = false via the transport spy, required_sim_contracts = all AR-DEMO-02 SIM cases)
plus the plan's section 9/10/15 acceptance (P-file limits, arm64 on the router per readme-answers 'Tests on the router itself', container checks, H1-H5,
V) and the common exit names; register them with tests the way phases 1 and 4 are registered (check phase_exit_key_name and the existing tests). (2) Write
the Phase 5 report skeleton docs/evidence/phase-5/report.md in the format of the existing phase reports (find docs/evidence/phase-4 or phase-1), filling
in what is already true (merged PR20 with its gate and router evidence) and leaving every open item explicitly OPEN. Do not mark anything passed that
is not.` },
]
return await parallel(LANES.map(L => () => lane(L)))
