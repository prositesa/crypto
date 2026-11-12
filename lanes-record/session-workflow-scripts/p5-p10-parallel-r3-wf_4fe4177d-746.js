export const meta = {
  name: 'p5-p10-parallel-r3',
  description: 'Parallel build lanes for phases 5, 6 and 9: SafeBox SI5 gate runtime, attestd root helper policy, Phase 6 runner, PR31 B7 completion',
  phases: [
    { title: 'SI5', detail: 'SafeBox gate runtime (Phase 5 prerequisite), two slices' },
    { title: 'Helper', detail: 'root spawn helper production policy R11/R5/R9' },
    { title: 'Runner', detail: 'Phase 6 runner R12: transport, __main__, kinds, providers' },
    { title: 'PR31', detail: 'finish B7 on PR31 (core link server is on the Phase 6 path)' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/r3`
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of phases 5-20 (docs/spec/readme-answers.md last sections). The user wants
phases 5, 6, 7, 8, 9, 10 closed completely, built in parallel, closed in that order, and asked to spend the quota carefully: work
efficiently, read only what you need, do not re-run what already passed with unchanged inputs.
Plans: ${MAIN}/.cache/si-design/PLAN.md (SafeBox), ${MAIN}/.cache/brain-design/PLAN.md (B6, B7, B10, B13, AMENDMENT 6),
${MAIN}/.cache/p5-design/PLAN.md, ${MAIN}/.cache/linux-design/PLAN.md. Decoded state: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md, p6_map.md,
and the runtime design note ${MAIN}/.cache/claude-85437152/p7-p10/P78-2-design/design.md (R1-R13 with files and tests).
Rules:
- Work ONLY in your own isolated worktree. Fetch first. Branch X: 'git checkout -B work origin/X'; before every push 'git fetch origin && git merge
  --no-edit origin/X'; push 'git push origin HEAD:X'. New branches: create from the named base and push; open a DRAFT PR into main with
  'C:/Program Files/GitHub CLI/gh.exe pr create --repo prositesa/crypto --draft --base main --head <branch> --title ... --body ...' (body ends with
  the line: 🤖 Generated with [Claude Code](https://claude.com/claude-code)). Ordinary merges only; never rebase/force-push/reset/delete shared branches.
- NEVER create, copy or move a worktree, repository copy or any file/dir named .git under ${MAIN}/.cache. Scratch and pytest --basetemp under your own
  worktree (git-ignored .tmp-*) or the OS temp dir. Evidence logs to ${EV}/<task>/.
- docs/HANDOFF.md, docs/spec/readme-answers.md: do not edit; on merge conflicts take origin/main's version. src/trader/config/keys.py and other hot
  shared files: only the rows your slice strictly needs.
- Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' then '--leg B' (shared Docker slots, one leg at a time). No full
  gate, no arm64. Windows ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy --strict.
- SAFE_BOX rules for src/trader_safebox/** and tests/safebox/** (si-design): trader_safebox imports no trader* package (AR-SB-01); data tables
  append-only with their pins in the same commit; frozen invariants untouched. Every refusal path has a test.
- Keep every original RED; never weaken an assertion, limit or product rule. No secret anywhere; no credential files; no router; no LIVE/paid calls;
  no CLI downloads.
- Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- Report briefly: branch, head, PR, what is built per plan item, test counts per leg, what is left.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, built: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const serious = r => ((r && r.findings) || []).filter(f => /blocker|major/i.test(f.severity || ''))

async function slice(lane, s, phase) {
  const impl = await agent(`${RULES}\nLANE ${lane}, SLICE ${s.id}: ${s.task}`, { label: `${s.id}:impl`, phase, schema: IMPL, isolation: 'worktree' })
  if (!impl) return { id: s.id, impl: null }
  const rv = await agent(`${RULES}
INDEPENDENT REVIEW of slice ${s.id} (one agent does both parts): do not commit or push. Check out origin/${impl.branch} at ${impl.head_sha} detached.
What the slice had to build: ${s.task}
Part 1, plan conformance and safety: findings (blocker/major/minor, file:line, problem, evidence, fix).
Part 2, test strength: 12-20 meaningful mutants of the code this slice adds, on scratch copies in your worktree, run the relevant tests (Linux
leg B where needed), restore byte-exact; each survivor is a finding naming the test that should kill it. Report killed/survived.`, { label: `${s.id}:review`, phase, schema: REVIEW, isolation: 'worktree' })
  const f = serious(rv)
  let fix = null
  if (f.length) fix = await agent(`${RULES}\nFIX on ${impl.branch} (head ${impl.head_sha}) every finding below: tests for surviving mutants, fixes for wrong code. Linux A and B for the touched tests, ruff/format/mypy, push. If a finding is wrong, give evidence.\n${JSON.stringify(f, null, 1)}`, { label: `${s.id}:fix`, phase, schema: IMPL, isolation: 'worktree' })
  return { id: s.id, branch: impl.branch, head: (fix && fix.head_sha) || impl.head_sha, pr: impl.pr, left: (fix && fix.left) || impl.left, review: { verdict: rv && rv.verdict, killed: rv && rv.killed, survived: rv && rv.survived, serious: f.length } }
}
async function lane(name, phase, slices) {
  const out = []
  for (const s of slices) { const r = await slice(name, s, phase); out.push(r); if (!r.impl && !r.head) break }
  return { lane: name, out }
}

const LANES = [
  ['SI5', 'SI5', [
    { id: 'SI5-a', task: `Create branch claude/p5-si5-gate from origin/codex/p5-e2-order-state (PR20, which holds FakeBinance tests/contract/venue; the PR diff shrinks once PR20 merges), push, open a DRAFT PR. Build the SafeBox SI5 box process per si-design SI5 (and SI 4.x it cites; the E7/SI5 ABI v1 in p5-design PLAN lines ~2376-2422): the sbox listener and server on gate.sock using the merged peer admission and gate.write framing (src/trader_safebox/gate/admission.py, peers.py, conn.py), rootsock, the gate journal, clock, request weight/rate accounting, ledger, selftest, and sbx.py entry. Refuse everything the plan refuses (unknown peers, oversized frames, writes while the live lock is closed). Tests in tests/safebox/gate/.` },
    { id: 'SI5-b', task: `On branch claude/p5-si5-gate (continue the previous slice), build the venue IO half of SI5: senders and http client with the allow-listed request builders (merged SI2 src/trader_safebox/venues/*), signing through the merged SI4 KeyManager, websock, listenkey (sbox owns the Binance listenKey; core never receives it) and relay via stream.attach. Loopback tests against FakeBinance (Binance) and the minimal Bybit/OKX loopback fakes the plan describes until MV11/MV16 exist. No real network, no real keys.` },
  ]],
  ['Helper', 'Helper', [
    { id: 'HELPER-a', task: `Create branch claude/p6-helper-policy from origin/claude/p6-attestd-runkinds (PR48; it adds the R3 per-profile rows), push, open a DRAFT PR. In deploy/router/brain_spawn_helper.py (IMAGE file; its entry is HELD: _main raises 'IMAGE root policy loader is not installed') build design.md R11 RootPolicy (resolve, verify_tree, render from the SF-1-verified deciders table), the accept loop and the uid table (ai 1101-1109, attestd 1120, brn 1131-1139), R5 account-entry check (lstat only, never read credential contents), and R9 orphan sweep. Keep the existing kernel (staging, setpriv/prlimit, process group, RSS poll, deadline, fd handoff) unchanged unless a test proves it wrong. Tests in tests/unit/deploy/ or the existing helper test file, including the root-native leg markers the design names (they may be skipped only where the gate allows).` },
  ]],
  ['Runner', 'Runner', [
    { id: 'RUNNER-a', task: `Create branch claude/p6-runner from origin/claude/p6-attestd-runkinds (PR48), push, open a DRAFT PR. In src/trader_harness/supervisor/** build design.md R12: lift the GROK_CLI-only and DECISION-only limits of attest_client.py (claude, agy and codex providers; FORECASTER/PROBE/STATUS/VERSION and the attested kinds as PR48's protocol allows), a concrete CallPort over attestd.sock that reads PR48's CallOutput v1 + sealed memfd (verify sha256 before parsing, then the L0 parse_stdout + classify + lockdown_fault), a __main__ with process_guard (PR_SET_DUMPABLE 0), reason mapping, no retry, and the T-S1..T-S7 tests that run under the UID 1000 gate. The sign-in client waits for the attestd sign-in relay (R7, not built yet): leave a clear refusal. Use the fake CLIs from tests/unit/brain/fakecli/ if present on main, else minimal fakes.` },
  ]],
  ['PR31', 'PR31', [
    { id: 'P9-B7-finish', task: `PR #31 branch codex/p9-ensemble (head 62dedaae3 or newer). Its B7 slice was reviewed as incomplete and the fixer was cut off by a usage limit (it may have pushed part of the fix: compare 18bcba079..HEAD first). Read the B7 review findings in the run journal summary at ${MAIN}/.cache/claude-85437152/p7-p10/P9-1-B7/ (review files) and the brain plan B7, then finish B7: the core link server on brain.sock with real SO_PEERCRED peer checks (a missing brainrun group refuses, never faked), provider book, budgets, canary gate, the BrainAdmin verbs the plan lists, the journal-before-effect crash test and SIGTERM mid-write, tests/integration/brain/test_core_runner_loopback.py, mutations M30, M32, M33, M62, M69-M71, M75, M78. Cross-container peer identity stays OPEN for B10 (record it). Push.` },
  ]],
]

const only = args && args.only
const res = await parallel(LANES.filter(([n]) => !only || n === only).map(([n, p, s]) => () => lane(n, p, s)))
return res
