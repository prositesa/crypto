export const meta = {
  name: 'p5-r4-engine-si5c',
  description: 'Phase 5: E11 ExecEngine (request builder, engine, timers, crash points) and SafeBox SI5 remainder, lean (impl + one review + fix)',
  phases: [
    { title: 'Engine', detail: 'E11-a builder+engine, E11-b timers/crash points/P-file 2' },
    { title: 'SI5c', detail: 'SI5 listeners, verbs, sbx wiring, latch, stress tests' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/r4`
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of Phase 5 (docs/spec/readme-answers.md last sections: phases closed one
after another; Phase 6 is Kimi's, Phase 7 is Codex's: do not touch their files or PRs). Plan: ${MAIN}/.cache/p5-design/PLAN.md and
${MAIN}/.cache/si-design/PLAN.md; decoded state: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md. The user asked to spend the quota carefully:
read only what you need, do not re-run what already passed with unchanged inputs.
Rules: own isolated worktree only; fetch first; 'git checkout -B work origin/X', before each push 'git fetch origin && git merge --no-edit origin/X',
push 'git push origin HEAD:X'; ordinary merges only, never rebase/force-push/reset/delete shared branches. Never create any file/dir named .git or a
repo copy under ${MAIN}/.cache; scratch and pytest --basetemp under your worktree (.tmp-*) or the OS temp dir; evidence to ${EV}/<task>/.
docs/HANDOFF.md and readme-answers: do not edit (conflicts: origin/main's version). Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest
--leg A -- <paths>' then '--leg B' (shared Docker; Codex runs a Phase 7 gate too; one leg at a time). No full gate, no arm64, no router. Windows
${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy --strict. SAFE_BOX rules for src/trader_safebox/** (no trader* imports, pins in the same
commit, frozen invariants untouched). Never weaken an assertion, limit or product rule. No secret anywhere, no credential files, no LIVE/paid calls.
Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. PR bodies end with: 🤖 Generated with [Claude Code](https://claude.com/claude-code).
Report briefly: branch, head, PR, what is built per plan item, test counts per leg, what is left.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, built: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const serious = r => ((r && r.findings) || []).filter(f => /blocker|major/i.test(f.severity || ''))
async function slice(s, phase) {
  const impl = await agent(`${RULES}\nSLICE ${s.id}: ${s.task}`, { label: `${s.id}:impl`, phase, schema: IMPL, isolation: 'worktree' })
  if (!impl) return { id: s.id, impl: null }
  const rv = await agent(`${RULES}
INDEPENDENT REVIEW of slice ${s.id} (one agent, both parts), no commit/push. Check out origin/${impl.branch} at ${impl.head_sha} detached.
The slice had to build: ${s.task}
Part 1 plan conformance and safety (above all: no path may send a real write while the software live lock is closed; journal before effect;
no duplicate order): findings blocker/major/minor with file:line, problem, evidence, fix. Part 2: 12-20 mutants of the new code on scratch
copies in your worktree, run its tests (Linux leg B where needed), restore byte-exact; survivors are findings. Report killed/survived.`, { label: `${s.id}:review`, phase, schema: REVIEW, isolation: 'worktree' })
  const f = serious(rv)
  const fix = f.length ? await agent(`${RULES}\nFIX on ${impl.branch} (head ${impl.head_sha}) every finding below; tests for survivors; Linux A and B for the touched tests; ruff/format/mypy; push. If a finding is wrong, give evidence.\n${JSON.stringify(f, null, 1)}`, { label: `${s.id}:fix`, phase, schema: IMPL, isolation: 'worktree' }) : null
  return { id: s.id, branch: impl.branch, head: (fix && fix.head_sha) || impl.head_sha, pr: impl.pr, left: (fix && fix.left) || impl.left, review: { verdict: rv && rv.verdict, killed: rv && rv.killed, survived: rv && rv.survived, serious: f.length } }
}
async function lane(phase, slices) { const out = []; for (const s of slices) { const r = await slice(s, phase); out.push(r); if (!r.head) break } return out }

const ENGINE = [
  { id: 'E11-a', task: `Create branch claude/p5-e11-engine from origin/codex/p5-e2-order-state (PR20, head 90ab47820 or newer), push, open a DRAFT PR
into main (it shrinks once PR20 merges). Build E11's missing core per p5-design PLAN E11 and the PR20 integrated review (major M1 and minors):
(1) ONE pure request builder for every Binance write in the domain layer (a trader_domain module), used both where the dispatch row's stored
request and its gate_request_sha256 are produced and inside the trade face (src/trader/adapters/binance/trade_face.py _order_params/_new_params
must call it), so the face's rebuilt request always hashes equal; (2) src/trader/execution/engine.py ExecEngine: intent -> plan (E2) -> dispatch
(E11 dispatch.py) -> outcome handling through oms.py, calling the O2 never-sent publisher after a NOT_SENT dispatch or a refusal before tx2,
computing AcceptanceBounds from exec.acceptance_margin_ms, the clock uncertainty and exec.gate.write_timeout_ms, and wiring GovernorRateSource
into the BinanceTradeFace composition; (3) the post-claim NOT_SENT case gets its own stage (dispatch.py:263-267 vs oms.py:521-524) and
production_ports.py:120 uses the same send_window/AcceptanceBounds as the dispatcher; (4) one test that runs the whole chain with the REAL face
and a fake gate: stored dispatch row -> mark SENT -> StoreDispatchContexts -> face -> gate; plus "20 identical intents give 1 dispatch".
Keep the software live lock: nothing in production wiring may build a live client while the lock is closed.` },
  { id: 'E11-b', task: `On branch claude/p5-e11-engine (continue the previous slice), build the rest of E11 per the plan: src/trader/bus/timers.py
(Timers), crash points CP-1..CP-C with tests/unit/execution/test_crash_points.py (in-process crash at every journal state, restart, no duplicate
order, no lost protection), P-file 2 tests/unit/execution/test_dispatch_properties.py (stateful DP-1..DP-9, dev profile at or under 3 s), the
RC-FT01..05/17/20 tests, the manual symbol lock, the RiskGate recheck wiring, and the named E11 mutations of the plan (M5-01..12, 16, 17, 19,
20, 68, 69, 79, 80, 90; where the original definition is lost, write and record an adopted replacement as E1/E2 did).` },
]
const SI5C = [
  { id: 'SI5-c', task: `On branch claude/p5-si5-gate (PR #49, head edf925eec or newer), finish SI5 per si-design: the web.sock, sbgk.sock and
attest.sock listeners; the PA-2 pins and the signed PEER_PINS export; the verbs write.status (keyed so a later cancel row does not hide the
placement answer), gate.read, gate.replace_stop, stream.attach, halt, venue.stop and tls.portal_leaf; wiring of the venue-IO half into sbx;
the SBOX_UNSTABLE latch enforcement; SF-1 fsio use where the plan says; the incremental decoder; and the plan's tests: kill -9 at each step,
the 2,000-connection flood, the 20-minute ping (may use a virtual clock if the plan allows), the static host-literal test, the peer-matrix test,
the 1,000-DELETE CANCEL_TERMINAL loop, the Kraken 1015 hold and the gate.read weight loop, and the bench/perf assertion. Decide M09 (per-host cap
and PROTECT) from PLAN.md:546 and record why.` },
]
const [engine, si5c] = await parallel([() => lane('Engine', ENGINE), () => lane('SI5c', SI5C)])
return { engine, si5c }
