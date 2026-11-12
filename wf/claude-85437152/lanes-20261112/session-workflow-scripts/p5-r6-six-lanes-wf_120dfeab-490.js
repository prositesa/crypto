export const meta = {
  name: 'p5-r6-six-lanes',
  description: 'Phase 5 in six parallel lanes: E12 protection, E9+E8 recon reads/streams, SafeBox SI6, E16 control, E14 tools, MV17/18 Bybit/OKX trade side (impl + one review + fix each)',
  phases: [
    { title: 'E12' }, { title: 'E9-E8' }, { title: 'SI6' }, { title: 'E16' }, { title: 'E14' }, { title: 'MV17' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/r6`
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of Phase 5 (phases are closed one after another; Phase 6 is Kimi's, Phase 7 Codex's:
do not touch their branches). Plan: ${MAIN}/.cache/p5-design/PLAN.md (task sections and every AMENDMENT/erratum), ${MAIN}/.cache/si-design/PLAN.md,
${MAIN}/.cache/mv-design/PLAN.md. Decoded state: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md. IMPORTANT: Codex already wrote much of the logic: reuse
it, do not rewrite it: trader_domain/recon_model.py (reconciliation decisions), venue_protection.py (protection model), exec_machine.py (order/algo
machines incl. protection cover A1-A13 and emergency close), exec_plan.py (plans incl. GTX/IOC/TTL rules), adapters/binance/parse_account.py,
store/repos/reconciliation.py, the SafeBox (src/trader_safebox: vault, signers, allow-lists, guard rules, SI5 on PR #49), the Bybit/OKX/Kraken
adapters on main. PR #20 is merged on main; PR #41 (PAPER) is about to merge; PR #52 (ExecEngine) and PR #49 (SI5) are open drafts.
The user wants Phase 5 finished fast but correctly; spend tokens on code, not on re-reading.
Rules: own isolated worktree only; create your branch from the named base, push, open a DRAFT PR into main with
'C:/Program Files/GitHub CLI/gh.exe pr create --repo prositesa/crypto --draft ...' (body ends with: 🤖 Generated with [Claude Code](https://claude.com/claude-code));
before each push 'git fetch origin && git merge --no-edit origin/<your branch>'; ordinary merges only; never rebase/force-push/reset/delete shared
branches. Never create any file/dir named .git or a repo copy under ${MAIN}/.cache; scratch and pytest --basetemp under your worktree (.tmp-*) or
the OS temp dir; evidence to ${EV}/<lane>/. docs/HANDOFF.md and readme-answers: do not edit. Hot files (src/trader/config/keys.py, pyproject.toml,
tests/architecture/rules/*): touch only the rows you strictly need, prefer the existing per-task key-table pattern (like PHASE_5_ENTRY_KEYS).
Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' then '--leg B' (Docker is busy: a full gate and other lanes run;
one leg at a time). No full gate. Router runs only if your task says so (none here). Windows ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy.
The software live lock stays: nothing may send a real exchange write while it is closed; journal before effect; no duplicate order. Never weaken an
assertion, limit or product rule. No secret anywhere; no credential files; no LIVE/paid calls. Commit messages end with:
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Report briefly: branch, head, PR, what is built per plan item, test counts per leg, left.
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
Part 1 plan conformance and safety (live lock, journal before effect, no duplicate order, reuse of Codex's logic instead of a second copy): findings
blocker/major/minor with file:line, evidence, fix. Part 2: 12-20 mutants of the new code on scratch copies in your worktree, run its tests (Linux
leg B), restore byte-exact; survivors are findings. Report killed/survived.`, { label: `${L.key}:review`, phase: L.key, schema: REVIEW, isolation: 'worktree' })
  const f = serious(rv)
  const fix = f.length ? await agent(`${RULES}\nFIX on ${impl.branch} (head ${impl.head_sha}) every finding below; tests for survivors; Linux A and B for the touched tests; ruff/format/mypy; push. If a finding is wrong, give evidence.\n${JSON.stringify(f, null, 1)}`, { label: `${L.key}:fix`, phase: L.key, schema: IMPL, isolation: 'worktree' }) : null
  return { lane: L.key, branch: impl.branch, head: (fix && fix.head_sha) || impl.head_sha, pr: impl.pr, left: (fix && fix.left) || impl.left, review: { verdict: rv && rv.verdict, killed: rv && rv.killed, survived: rv && rv.survived, serious: f.length } }
}

const LANES = [
  { key: 'E12', task: `Branch claude/p5-e12-protection from origin/claude/p5-e11-engine (PR #52). Build P5 E12 per the plan: src/trader/execution/guard.py
(Guard jobs), protection.py (stop after the first fill, three-way verify of the stop against position and exchange, backstop, take-profit, trailing,
re-place before the deadline, emergency close after it) driven by exec_machine's protection cover machine and venue_protection's model, and
settings_writes.py (leverage/margin settings writes with read-back). Use ExecEngine (PR #52) for every write. Tests per the plan's E12 acceptance and
mutations, with SimExchange/FakeBinance.` },
  { key: 'E9-E8', task: `Branch claude/p5-e9-streams from origin/claude/p5-si5-gate (PR #49, which holds SI5 stream.attach and the sbox-owned listenKey).
Build P5 E8's missing src/trader/adapters/binance/recon_reads.py (BinanceReconReads: every signed read of PLAN 4.5, through the keyless SafeBox
path, reusing parse_account.py) with LG-6, and E9's src/trader/adapters/binance/user_stream.py: the private user-data stream consumed through the
SafeBox relay (core never holds a listenKey), decoding ORDER_TRADE_UPDATE / ACCOUNT_UPDATE etc. into the existing E1 UserEvent/OrderEvent types,
gap/reconnect handling per the plan. Tests with FakeBinance and the SI5 loopback.` },
  { key: 'SI6', task: `Branch claude/p5-si6 from origin/claude/p5-si5-gate (PR #49). Build SafeBox SI6 per si-design: guard view, market facts, leverage,
funding, backstops B1-B4, canary, facts (src/trader_safebox/guard/{view,market,leverage,funding,backstops,canary,facts}.py) and consent/permissions.py,
wired to the merged guard rules (rules.py, latches, cover, nav, money, staleness, steps) and SI5's gate. Bybit/OKX: the minimal loopback fakes until
MV11/MV16, as the plan says. Tests and the plan's named SI6 mutations.` },
  { key: 'E16', task: `Branch claude/p5-e16-control from origin/codex/p5-e15-paper-venue (PR #41). Build P5 E16 per the plan: src/trader/sys/control/*
(LiveGate, the GO LIVE package with its 8 items that answers "locked until all phases pass" while phase_gate lacks passed rows 1-19, STOP LIVE),
src/trader/execution/emergency.py (emergency mode and emergency close through ExecEngine-compatible ports; if PR #52's engine is needed, depend on its
interfaces only), audit rows for every control action. The software live lock must stay closed in every test. Tests per E16 acceptance.` },
  { key: 'E14', task: `Branch claude/p5-e14-tools from origin/claude/p5-e11-engine (PR #52). Build P5 E14 per the plan: src/trader/execution/tools.py (GTX
post-only with TTL, IOC/FOK, capped-slippage IOC, TWAP slicing, venue failover rules) on top of exec_plan.py's existing rules and the ExecEngine;
tests/unit/execution/test_execution_tools.py and mutations M5-91..94 (adopt replacements where the original definitions are lost, and record them).` },
  { key: 'MV17', task: `Branch claude/p5-mv17-trade from origin/claude/p5-si5-gate (PR #49). Per the multi-venue plan (.cache/mv-design/PLAN.md MV9, MV17, MV18):
Bybit and OKX signed key/account reads and their trade faces behind the venue licence (no licence row = refused), sending through the SafeBox
(allow-list rows of SI2 on main, SI5 senders on PR #49), E1 classification of their answers, and the venue's contract tests with loopback fakes.
Kraken only if the plan puts it in the same task. Nothing may trade without the licence and the live lock.` },
]
const out = await parallel(LANES.map(L => () => lane(L)))
return out
