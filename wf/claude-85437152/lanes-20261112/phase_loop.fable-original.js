export const meta = {
  name: 'phase-lane-loop',
  description: 'One phase, its own agents, rounds of plan/build/review/integrate until no buildable work is left',
  phases: [
    { title: 'Plan', detail: 'pick the next independent slices of the phase' },
    { title: 'Build', detail: 'implement each slice in its own isolated worktree' },
    { title: 'Review', detail: 'independent adversarial review with tests' },
    { title: 'Fix', detail: 'fix blocking/major findings, then re-review' },
    { title: 'Integrate', detail: 'merge reviewed slices into the phase lane branch' },
  ],
}

const SP = args.sp
const l = args.lane
const MAX_ROUNDS = args.maxRounds || 8
const K = args.slicesPerRound || 4
const MODEL = args.model || 'fable'
const START = args.startRound || 1
const RELEASE = args.release ? `
9. ${args.release}
` : ''
const LANE = `claude/p${l.num}-lane`

const COMMON = `
PROJECT RULES (binding; AGENTS.md also applies in full):
1. Work ONLY inside the git worktree you start in (your current directory). Never cd into, edit, commit, checkout, switch, stash or reset in C:/Users/NSDAA/CRYPTO itself or any other worktree (lesson 78). Use GIT_OPTIONAL_LOCKS=0 for read-only git calls.
2. Push only the branch your task names. Never force-push; never push main, codex/*, kimi/* or another phase's branches.
3. Stay inside this phase's own area (its own packages, modules, tests and scripts). FORBIDDEN: scripts/linux_gate.py, tests/conftest.py, tests/support/**, src/trader_safebox/data/MANIFEST.toml, AGENTS.md, CLAUDE.md, docs/HANDOFF.md, docs/spec/**, pyproject.toml, deps/**, .claude/**, _wf/**, .cache/**, every file listed in ${SP}/open_branch_files.txt (files changed on other owners' open branches) unless it changes only on this lane's own base, and core Phase 5/6 runtime files owned by Root (src/trader/sys/service/app.py, admin_composition.py, execution_bootstrap.py, oms_runtime.py, market_source, candle_store, quality, safebox runtime). If the work needs a forbidden or shared edit, STOP and report it as a blocker.
4. No Docker, no router, no SSH, no network downloads, no pip installs, no provider CLIs or sign-ins, no LIVE or paid request. Never run a recursive grep/find/rg over .cache, _wf, .claude or the repository root (they hold hundreds of GB of logs and archives and 1100+ worktrees; measured 2026-11-12: such searches ran for hours after their tool call returned and loaded the laptop the Linux legs share); search only src/, tests/, scripts/, docs/ or one named file, with the Grep tool or 'timeout 60'. Never open credential files, .env files or .claude/settings.local.json. No secret in any file.
5. MEASURE BEFORE YOU ACT: read the real contracts (constructors, validators, Settings keys, enums, codecs, schemas) from source before writing code or fixtures. AGENTS.md lessons: no production clocks in tests (FUNCTIONAL_JOURNAL_WAIT_MS), no busy spin, nested processes through run_bounded, raw-string regexes, explicit encoding="utf-8", every control runs its subject on a concrete input and has a mutant that turns it RED (lesson 81), sha/MANIFEST pins move with their files, no weakened assertion or guard.
6. NO TEST RUNS ON WINDOWS (user 2026-11-12, AGENTS lesson 82): never run pytest or any test or probe of product code on this Windows host, and never cite a Windows/host run as evidence. The product is Linux-only on the router; tests run only on Linux: the coordinator runs the focused Linux Docker legs and the router legs of each lane branch. Your checks here are the static pre-gate only (rule 7). Write tests so they pass on Linux, read the real contracts to get them right, and report every test you add or touch as UNRUN-PENDING-LINUX.
7. Commit with explicit paths (never git add -A or git add .), a message with what changed and the measured host result, ending with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Run the pre-gate on the clean committed tree: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base <base sha you were given> ; fix and recommit until GREEN or report its exact RED lines. Do not run the Docker legs it prints; report them.
8. NO GUESSING: a fix states its measured cause. RED stays RED; counts come from the actual output.${RELEASE}
`

const PLAN = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    phase_area: { type: 'string' },
    status_summary: { type: 'string' },
    done: { type: 'array', items: { type: 'string' } },
    remaining: {
      type: 'array',
      items: {
        type: 'object',
        properties: { task: { type: 'string' }, state: { type: 'string', enum: ['BUILDABLE_NOW', 'BLOCKED'] }, blocked_by: { type: 'string' } },
        required: ['task', 'state', 'blocked_by'],
      },
    },
    slices: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          goal: { type: 'string' },
          plan_reference: { type: 'string' },
          branch_name: { type: 'string' },
          owned_files: { type: 'array', items: { type: 'string' } },
          new_files: { type: 'array', items: { type: 'string' } },
          host_test_paths: { type: 'array', items: { type: 'string' } },
          contracts_to_read_first: { type: 'array', items: { type: 'string' } },
        },
        required: ['title', 'goal', 'plan_reference', 'branch_name', 'owned_files', 'new_files', 'host_test_paths'],
      },
    },
    no_more_buildable_work: { type: 'boolean' },
  },
  required: ['lane_head', 'status_summary', 'remaining', 'slices', 'no_more_buildable_work'],
}

const BUILD = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    head_sha: { type: 'string' },
    pushed: { type: 'boolean' },
    files_changed: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['branch', 'head_sha', 'pushed', 'files_changed', 'host_tests', 'pregate', 'summary', 'blockers'],
}

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['CLEAN', 'FINDINGS'] },
    tests_rerun: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] },
          file: { type: 'string' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'file', 'issue', 'fix'],
      },
    },
  },
  required: ['verdict', 'findings'],
}

const INTEGRATE = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    pushed: { type: 'boolean' },
    merged: { type: 'array', items: { type: 'string' } },
    skipped: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
  },
  required: ['lane_head', 'pushed', 'merged', 'skipped', 'host_tests', 'pregate', 'summary'],
}

function planPrompt(round, history) {
  return `You are the PLANNER of the Phase ${l.num} lane (${l.title}), round ${round}. Your lane works ALONE on this phase until everything buildable now is built (user decision PARALLEL-PHASES-7-20-20261112 in docs/spec/readme-answers.md: Claude runs agents for each phase 7-20 in parallel with Root's Phase 5/6 closure; dependencies and acceptance order unchanged, so router/native runs, merges to main, deployment, LIVE and user acts are NOT part of this lane).
You start in your own isolated worktree. The lane integration branch is ${LANE} on origin.
${round === 1 ? `ROUND 1 SETUP: if origin/${LANE} does not exist yet, create it from the right base and push it: the base is the saved branch to continue on (${l.branches}) when one exists and still holds unmerged phase work, otherwise origin/main. Read-only otherwise.` : 'Read-only: do not commit or push.'}
Sources: board rows in docs/HANDOFF.md on main starting with ${l.rows.map(r => JSON.stringify(r)).join(', ')}; plans ${l.plans}; .cache/ROADMAP.md rows of this phase; the code on origin/${LANE}.
${round === 1 ? `An earlier scout of this phase already mapped it: read the "p${Number(l.num)}" entry of ${SP}/seeds_r1.json (UTF-8 JSON; status, remaining tasks and a proposed first slice). Reuse it, verify it against the source, do not redo it.` : ''}
Work done by this lane so far: ${history.length ? JSON.stringify(history).slice(0, 8000) : 'none yet'}

Return: the lane head sha; the phase's own area (directories it may edit); an honest status; every remaining task of the phase as BUILDABLE_NOW (can be implemented and host-tested now against existing contracts) or BLOCKED (name the exact blocker: an unfinished Phase 5/6 or earlier-phase item, a router/native run, a user act, a network download, a shared/forbidden file, a decision); and up to ${K} slices for this round, each a coherent BUILDABLE_NOW task or part of one sized for about 1-3 hours of agent work, with DISJOINT file sets (no file in two slices), no forbidden file (see rules), branch names claude/p${l.num}-<slug>-r${round}<letter> that do not exist on origin. Prefer the highest-value tasks on the path to the phase's exit criteria. Set no_more_buildable_work true only when nothing BUILDABLE_NOW is left. Cite file paths/lines/commits for claims.
${COMMON}`
}

function buildPrompt(round, s, laneHead) {
  return `You are a BUILDER of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree. git fetch origin; git checkout -b ${s.branch_name} ${laneHead} (the lane head of origin/${LANE}). Read the plan section and the contracts FIRST, then implement this slice fully (source and tests), commit, run the pre-gate with --base ${laneHead}, and push ${s.branch_name}. Do not open a pull request and do not touch ${LANE}.
Slice: ${JSON.stringify(s, null, 1)}
${COMMON}
Return branch, head sha, pushed, files changed, the tests added or touched marked UNRUN-PENDING-LINUX (host_tests field), the pre-gate verdict (RED lines if any), a summary and blockers.`
}

function reviewPrompt(round, s, b, laneHead, label) {
  return `You are an independent ${label} of the Phase ${l.num} lane (${l.title}), round ${round}. Be adversarial: find what is wrong.
You start in your own isolated worktree: git fetch origin ${b.branch}; git checkout --detach origin/${b.branch} (expect ${b.head_sha}); review git diff ${laneHead}..HEAD. Never commit or push.
Slice claimed: ${JSON.stringify(s)}
Author summary: ${b.summary}
Check correctness against the plan section and the REAL contracts consumed; that tests exercise the actual subject on concrete inputs and would turn RED under a mutant (no literal-pass rows, no mock replacing the subject, no production clock or busy spin); scope (no forbidden or other-owner file, phase area only); AGENTS.md lessons. Do NOT run any test on this Windows host (lesson 82); review the tests by reading them against the source, and run only the pre-gate (C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base ${laneHead}). No Docker, router, network or secrets.
Grade findings BLOCKING (wrong behaviour, fake/missing test of the subject, forbidden scope, RED), MAJOR (real gap to fix before merge) or MINOR. Verdict CLEAN only with no BLOCKING/MAJOR.`
}

function fixPrompt(round, s, b, r, laneHead) {
  return `You are the FIXER for a slice of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin ${b.branch}; git checkout -B ${b.branch} origin/${b.branch} (expect ${b.head_sha}). Fix each BLOCKING/MAJOR finding with its measured cause (if a finding is wrong, leave it and give evidence):
${JSON.stringify(r.findings.filter(f => f.severity !== 'MINOR'), null, 1)}
Slice: ${JSON.stringify(s)}
Recommit, rerun the pre-gate (--base ${laneHead}) and push the same branch fast-forward.
${COMMON}
Return the builder fields with the new head sha and how each finding was handled.`
}

function integratePrompt(round, laneHead, ready) {
  return `You are the INTEGRATOR of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin; git checkout -B ${LANE} origin/${LANE} (expect ${laneHead}). Merge these reviewed slice branches with ordinary merges (git merge --no-ff origin/<branch>), in order: ${JSON.stringify(ready)}.
A conflict you cannot resolve mechanically without changing either side's meaning: abort that merge (git merge --abort) and list the branch as skipped with the reason. After the merges run NO tests on this Windows host (lesson 82); run the pre-gate with --base $(git merge-base HEAD origin/main). If the pre-gate fails because of the combination, fix it only with a measured cause in a separate commit, otherwise revert the offending merge and list it skipped. Report tests as UNRUN-PENDING-LINUX. Push ${LANE} as a fast-forward (never force).
${COMMON}
Return the new lane head, pushed, merged and skipped branches (with reasons), host_tests = UNRUN-PENDING-LINUX, the pre-gate verdict and a summary.`
}

const history = []
let laneHead = null
let finalPlan = null
let emptyRounds = 0

for (let round = START; round < START + MAX_ROUNDS; round++) {
  const p = await agent(planPrompt(round, history), { label: `plan:p${l.num}:r${round}`, phase: 'Plan', schema: PLAN, isolation: 'worktree', model: MODEL })
  if (!p) { log(`p${l.num} round ${round}: planner returned nothing; stopping`); break }
  finalPlan = p
  laneHead = p.lane_head
  if (p.no_more_buildable_work || !p.slices || p.slices.length === 0) {
    log(`p${l.num}: no buildable work left after round ${round - 1}`)
    break
  }
  const seen = new Set()
  const slices = p.slices.slice(0, K).filter(s => {
    const files = [...(s.owned_files || []), ...(s.new_files || [])]
    if (files.some(f => seen.has(f))) { log(`p${l.num} r${round}: dropped overlapping slice ${s.title}`); return false }
    files.forEach(f => seen.add(f))
    return true
  })
  log(`p${l.num} round ${round}: ${slices.length} slices on ${LANE}@${(laneHead || '').slice(0, 9)}`)

  const done = await pipeline(
    slices,
    s => agent(buildPrompt(round, s, laneHead), { label: `build:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Build', schema: BUILD, isolation: 'worktree', model: MODEL }),
    (b, s) => (b && b.pushed && b.head_sha)
      ? agent(reviewPrompt(round, s, b, laneHead, 'REVIEWER'), { label: `review:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Review', schema: REVIEW, isolation: 'worktree', model: MODEL }).then(r => ({ s, b, r }))
      : { s, b, r: null },
    async (x) => {
      if (!x || !x.r) return { ...x, ready: false }
      if (x.r.verdict === 'CLEAN') return { ...x, ready: true }
      const f = await agent(fixPrompt(round, x.s, x.b, x.r, laneHead), { label: `fix:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: BUILD, isolation: 'worktree', model: MODEL })
      if (!f || !f.pushed) return { ...x, f, ready: false }
      const r2 = await agent(reviewPrompt(round, x.s, f, laneHead, 'RE-REVIEWER (after fixes)'), { label: `rereview:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: REVIEW, isolation: 'worktree', model: MODEL })
      return { ...x, f, r2, ready: !!r2 && r2.verdict === 'CLEAN' }
    },
  )
  const ready = done.filter(x => x && x.ready).map(x => x.s.branch_name)
  const record = {
    round,
    slices: done.filter(Boolean).map(x => ({
      title: x.s && x.s.title, branch: x.s && x.s.branch_name, ready: !!x.ready,
      build: x.b && x.b.summary, review: x.r && x.r.verdict, rereview: x.r2 && x.r2.verdict,
      open_findings: ((x.r2 || x.r || {}).findings || []).filter(f => f.severity !== 'MINOR').map(f => f.issue).slice(0, 5),
    })),
  }
  if (ready.length) {
    const ig = await agent(integratePrompt(round, laneHead, ready), { label: `integrate:p${l.num}:r${round}`, phase: 'Integrate', schema: INTEGRATE, isolation: 'worktree', model: MODEL })
    record.integrate = ig
    if (ig && ig.pushed) laneHead = ig.lane_head
  }
  history.push(record)
  const merged = record.integrate && record.integrate.merged ? record.integrate.merged.length : 0
  emptyRounds = merged ? 0 : emptyRounds + 1
  log(`p${l.num} round ${round}: merged ${merged}/${slices.length}`)
  if (emptyRounds >= 2) { log(`p${l.num}: two rounds without a merged slice; stopping for coordinator review`); break }
}

return { phase: l.num, lane: LANE, lane_head: laneHead, history, final_plan: finalPlan }
