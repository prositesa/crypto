export const meta = {
  name: 'p5-r9-e13-si7-mv19',
  description: 'Phase 5: E13 reconciliation runtime + start sequence, SafeBox SI7, MV19 Bybit/OKX user streams (impl + one review + fix)',
  phases: [{ title: 'E13' }, { title: 'SI7' }, { title: 'MV19' }],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of Phase 5. Plans: ${MAIN}/.cache/p5-design/PLAN.md, ${MAIN}/.cache/si-design/PLAN.md,
${MAIN}/.cache/mv-design/PLAN.md. REUSE Codex's existing logic, do not rewrite it: trader_domain/recon_model.py (reconciliation decisions),
venue_protection.py, exec_machine.py, exec_plan.py, adapters/binance/parse_account.py, store/repos/reconciliation.py; and the lane code on the base
branches named below (E12 protection, E9 user stream + E8 recon reads, SI5/SI6 SafeBox, MV17 trade faces). Spend tokens on code, not on re-reading.
Rules: own isolated worktree; create your branch as told, push, open a DRAFT PR into main with 'C:/Program Files/GitHub CLI/gh.exe pr create --repo
prositesa/crypto --draft ...' (body ends with: 🤖 Generated with [Claude Code](https://claude.com/claude-code)); before each push fetch and merge your
branch; ordinary merges only; never rebase/force-push. When you merge two base branches and a test pins a count (e.g. len(PHASE_5_GRANTS)), compute the
real merged count. Never create any file/dir named .git or a repo copy under ${MAIN}/.cache. docs/HANDOFF.md and readme-answers: do not edit. Linux:
'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>' (one leg at a time). No full gate. Windows ${MAIN}/.venv/Scripts/python.exe
for ruff/format/mypy. Live lock stays closed; journal before effect; no duplicate order; never weaken an assertion, limit or rule. No secret anywhere.
Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Report briefly: branch, head, PR, built per plan item, counts per leg, left.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, built: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const serious = r => ((r && r.findings) || []).filter(f => /blocker|major/i.test(f.severity || ''))
async function lane(L) {
  const impl = await agent(`${RULES}\nLANE ${L.key}: ${L.task}`, { label: `${L.key}:impl`, phase: L.key, schema: IMPL, isolation: 'worktree' })
  if (!impl) return { lane: L.key, impl: null }
  const rv = await agent(`${RULES}
INDEPENDENT REVIEW of lane ${L.key} (one agent, both parts), no commit/push. origin/${impl.branch} at ${impl.head_sha}, detached. It had to build: ${L.task}
Part 1 plan conformance and safety (live lock, journal before effect, no duplicate order, no lost money state, reuse instead of a second copy): findings
blocker/major/minor with file:line, evidence, fix. Part 2: 12-20 mutants of the new code on scratch copies in your worktree, its tests on Linux leg B,
restore byte-exact; survivors are findings. Report killed/survived.`, { label: `${L.key}:review`, phase: L.key, schema: REVIEW, isolation: 'worktree' })
  const f = serious(rv)
  const fix = f.length ? await agent(`${RULES}\nFIX on ${impl.branch} (head ${impl.head_sha}) every finding below; tests for survivors; Linux A and B for the touched tests; ruff/format/mypy; push. If a finding is wrong, give evidence.\n${JSON.stringify(f, null, 1)}`, { label: `${L.key}:fix`, phase: L.key, schema: IMPL, isolation: 'worktree' }) : null
  return { lane: L.key, branch: impl.branch, head: (fix && fix.head_sha) || impl.head_sha, pr: impl.pr, left: (fix && fix.left) || impl.left, review: { verdict: rv && rv.verdict, killed: rv && rv.killed, survived: rv && rv.survived, serious: f.length } }
}
const LANES = [
  { key: 'E13', task: `Create branch claude/p5-e13-recon from origin/claude/p5-e12-protection (PR #58, which holds PR #52's engine) and ordinary-merge
origin/claude/p5-e9-streams (PR #59, which holds SI5 and the E8 recon reads + E9 user stream). Build P5 E13 per the plan: src/trader/recon/recon.py (the
reconciliation runtime: read the venue through E8's BinanceReconReads and E9's stream, decide with recon_model, act through ExecEngine/E12), recovery.py
(the start sequence S0-S11 incl. RiskState restore S9 and the PAPER restore pieces already on main), account.py (AccountReader), the midnight rebuild,
the clock-jump handling, and the RC-FT11..31 tests of the plan, with SimExchange/FakeBinance. Absorb what E11/E12 left for E13 (query-lag rules,
foreign orders, ABSENT decided by fills).` },
  { key: 'SI7', task: `Create branch claude/p5-si7 from origin/claude/p5-si6 (PR #56, SafeBox SI6 on SI5). Build SafeBox SI7 per si-design: ceilings (his
hard limits as the production source for guard_seams, replacing default_seams in sbx.main), consent, and the notary, with the plan's tests and named
mutations; Bybit/OKX through the minimal loopback fakes until MV11/MV16. Nothing may raise a ceiling without his consent record.` },
  { key: 'MV19', task: `Create branch claude/p5-mv19-streams from origin/claude/p5-mv17-trade (PR #57) and ordinary-merge origin/claude/p5-e9-streams
(PR #59). Build MV19 per the multi-venue plan: Bybit and OKX private user streams through the SafeBox relay (core holds no key), decoded into the E1
UserEvent/OrderEvent types like E9 does for Binance, with gap/reconnect handling and tests on loopback fakes. Kraken only if the plan puts it here.` },
]
return await parallel(LANES.map(L => () => lane(L)))
