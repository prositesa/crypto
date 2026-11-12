export const meta = {
  name: 'p5-p6-r2-lean',
  description: 'Lean round 2: fix PR20 review findings (4 groups) and PR34, one review each for PR25/PR48, then sync PR41 onto PR20',
  phases: [
    { title: 'Fix', detail: 'PR20 groups E2-E3, E4-E5, E6-E8, E11 and PR34' },
    { title: 'Review6', detail: 'one combined review each for PR25 and PR48, fixes if needed' },
    { title: 'PR41', detail: 'merge PR20 into PR41, refusal-order fix, bridge bundle A/B' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/p5-r2`
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of phases 5-20 since 2026-10-29 (docs/spec/readme-answers.md last
sections). Plans: ${MAIN}/.cache/p5-design/PLAN.md (Phase 5), ${MAIN}/.cache/p17-design/PLAN.md (17-20), ${MAIN}/.cache/si-design/PLAN.md,
${MAIN}/.cache/brain-design/PLAN.md, ${MAIN}/.cache/linux-design/PLAN.md. Decoded state maps: ${MAIN}/.cache/claude-85437152/p5-p20/p5_map.md and p6_map.md.
Rules (the user asked to spend the quota carefully: be efficient, do not re-read or re-run what you do not need):
- Work ONLY in your own isolated worktree. Fetch first. Branch X: 'git checkout -B work origin/X'; before every push 'git fetch origin &&
  git merge --no-edit origin/X' (other fixers push to the same branch), then 'git push origin HEAD:X'. Ordinary merges only; never rebase,
  force-push, reset or delete a shared branch.
- NEVER create, copy or move a worktree, a repository copy or any file/dir named .git under ${MAIN}/.cache. Scratch and pytest --basetemp
  under your own worktree (git-ignored .tmp-*) or the OS temp dir. Evidence logs to ${EV}/<task>/ (write them with plain file writes).
- docs/HANDOFF.md and docs/spec/readme-answers.md: do not edit; on merge conflicts take origin/main's version.
- Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' then '--leg B' (shared Docker slots; one leg at a time;
  a full gate on another branch is running, so expect slower runs). Do NOT run the full 'gate' and do NOT run arm64. Windows
  ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy.
- Keep every original RED; never weaken an assertion, a product limit, a leverage request, fixture money values or a timeout to pass.
  Do not widen the LIVE-only DurableRiskRepository / core.db / SQL 0003 CHECK to PAPER.
- If a finding is wrong, say why with evidence instead of changing code. No secret anywhere; no credential files; no router; no LIVE/paid calls.
- Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- Report briefly: head, what you changed per finding, test counts per leg, anything left.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, done: { type: 'array', items: { type: 'string' } }, rejected: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const serious = r => ((r && r.findings) || []).filter(f => /blocker|major/i.test(f.severity || ''))

const PR20 = 'codex/p5-e2-order-state'
const FIXES = [
  { key: 'E2-E3', branch: PR20, task: `Fix every finding in ${MAIN}/.cache/claude-85437152/p5-r1/findings-E2-E3.json (18 blocker/major from an independent plan review and a mutation review of E2 exec_machine/exec_plan/exec_journal and E3 recon_model/venue_protection). Stay in those files and their tests.` },
  { key: 'E4-E5', branch: PR20, task: `Fix every finding in ${MAIN}/.cache/claude-85437152/p5-r1/findings-E4-E5.json (13 blocker/major, E4 store/migrations/repos/audit and E5 ejournal/volatile/replay). ALSO: 11 tests in tests/architecture/test_working_limits_writers.py (rule WLW-3: RiskState writers in src/trader/risk/durable_state.py and memory_store.py) fail on PR20 (they fail on f3e0b7be3 too, list in ${MAIN}/.cache/claude-85437152/p5-r1/e10-fix-linux/); find whether PR20's code or the rule is wrong against the plans and fix the right side.` },
  { key: 'E6-E8', branch: PR20, task: `Fix every finding in ${MAIN}/.cache/claude-85437152/p5-r1/findings-E6-E7-E8.json (17 blocker/major, E6 FakeBinance contract tests, E7 sbox_client, E8 trade face/endpoints/license; 2 are blockers where the code does not match the plan). Stay in those files and their tests.` },
  { key: 'E11', branch: PR20, task: `Fix the 5 blocker/major findings in ${MAIN}/.cache/claude-85437152/p5-r1/findings-E11.json (E11 dispatch/oms/rate/intake/outbox/trade_wiring/production_ports). Its mutation review did not run, so ALSO write 12-20 meaningful mutants of that code on scratch copies inside your worktree, run its tests (Linux leg B), and add tests for every survivor. Report killed/survived before and after.` },
  { key: 'PR34', branch: 'kimi/p20-release-model', task: `PR #34 (Phase 20 release model, src/trader_domain/release_model.py + tests). An earlier fixer was cut off; the branch moved from 9eb981346 to d6c3d0146, so check what it already did. Fix every remaining finding in ${MAIN}/.cache/claude-85437152/g1-pr34-review-plan.json and g1-pr34-review-tests.json (6 + 3 blocker/major), against .cache/p17-design/PLAN.md. Merge origin/main if needed (docs: main's version).` },
]

phase('Fix')
const fixesP = parallel(FIXES.map(f => () => agent(`${RULES}\nTASK ${f.key} on branch ${f.branch}: ${f.task}\nRun the touched tests on Linux leg A and leg B, ruff/format/mypy clean, push.`, { label: `fix:${f.key}`, phase: 'Fix', schema: IMPL, isolation: 'worktree' })))

phase('Review6')
const REV6 = [
  { key: 'PR25', branch: 'codex/p6-supervisor-runtime', head: '043779f93', focus: `PR #25 (deploy/router/** supervisor, image, release receiver, wrappers, health, entrypoint, Dockerfile, sshd_config; scripts/container_checks.py, scripts/deploy/build_bundle.py; brain_work.py; bootstrap). Check against linux-design L9/L10 and brain B10: privilege separation, PID1, release activation safety (nothing activates a partial or unverified release; rollback), SSH ForceCommand limits, no secret in image/logs, every refusal path. The lead's own delta 7f3aada9e..043779f93 has had no independent review yet: review it closely.` },
  { key: 'PR48', branch: 'claude/p6-attestd-runkinds', head: '627e06235', focus: `PR #48 (src/trader_safebox/attestd/** and tests/safebox/attestd/**: non-attested run kinds, per-profile rows, env-prefix parity, CallOutput with sealed memfd, owned-pipe drainer, answer extractor, rendered-prompt count). Check against .cache/claude-85437152/p7-p10/P78-2-design/design.md R1-R4/R8, si-design SI 4.7 and brain AMENDMENT 6: no attested kind skips attestation, no non-attested kind produces a frame, schema-id table enforced, memfd seals hold, caps cannot be bypassed, AR-SB-01 import rule, data pins updated in the same commit, no credential path read.` },
]
const revs = await parallel(REV6.map(r => () => agent(`${RULES}
INDEPENDENT REVIEW (one agent does both): do not commit or push. Check out origin/${r.branch} (head ${r.head} or newer) detached.
${r.focus}
Part 1, plan conformance and safety: findings with severity blocker/major/minor, file:line, problem, evidence, fix.
Part 2, test strength: 12-20 meaningful mutants of the code the PR adds or changes, on scratch copies in your worktree, run the relevant tests
(Linux leg B where needed), restore byte-exact; each survivor is a finding naming the test that should kill it. Report killed/survived.`, { label: `review:${r.key}`, phase: 'Review6', schema: REVIEW, isolation: 'worktree' })))
const rfix = await parallel(REV6.map((r, i) => () => {
  const f = serious(revs[i])
  if (!f.length) return Promise.resolve({ key: r.key, clean: true })
  return agent(`${RULES}\nFIX on ${r.branch} every finding below (add tests for surviving mutants; fix wrong code). Linux A and B for the touched tests, ruff/format/mypy, push.\n${JSON.stringify(f, null, 1)}`, { label: `fix:${r.key}`, phase: 'Review6', schema: IMPL, isolation: 'worktree' })
}))

const fixes = await fixesP
phase('PR41')
const pr41 = await agent(`${RULES}
TASK PR41 sync (branch codex/p5-e15-paper-venue, head da9d1e901 or newer). PR20 (${PR20}) got fixes today (E10 VenueCore/SimExchange
changes in 7c2524c3e/7ccd53267 plus the group fixes just pushed: ${JSON.stringify(fixes.filter(Boolean).map(x => x.head_sha))}).
1. 'git merge --no-edit origin/${PR20}' into PR41. Expected textual conflicts in VenueCore (_liquidate, _close_row now takes an ownership
   argument, delever) and the changed amend/revise behaviour; resolve them keeping PR20's corrected behaviour and PR41's PAPER features.
   PaperVenue must answer through E1 the same way the Sim now does. tests/unit/paper/test_gap_matching.py expects reduce-only without a
   position to EXPIRE with REDUCE_ONLY; keep that only if the plan allows it for PAPER, else align with FakeBinance (-2022) and say which.
2. Lead decision (Claude 85437152) on the one open bridge RED (test_paper_native_context.py::test_actual_owned_history_h1_cash_for_credits_native_pending_once_without_publish):
   option (b). Inside MemoryRiskRepository._check_context, refuse an executable DecisionContextV3 with the existing native-owner message
   ('native PAPER publication owner is not installed') BEFORE the Phase 4 H1 check; it is PR41's own new refusal and is structural, so it
   precedes state-dependent rules. Do not change the test's assertion. Add a test that the H1 refusal still fires for every non-V3 path.
3. Run the 37-case PAPER bridge bundle (tests/unit/risk/test_paper_native_inputs.py, test_paper_native_context.py,
   test_paper_native_boundaries.py, test_paper_native_engine_context.py, and the two test_r11_context_v2.py selectors), tests/unit/paper,
   tests/unit/sim and tests/contract/venue on Linux leg A and B. Push. Report.`, { label: 'pr41:sync', phase: 'PR41', schema: IMPL, isolation: 'worktree' })
return { fixes, revs: revs.map((r, i) => ({ key: REV6[i].key, verdict: r && r.verdict, killed: r && r.killed, survived: r && r.survived, serious: serious(r).length })), rfix, pr41 }
