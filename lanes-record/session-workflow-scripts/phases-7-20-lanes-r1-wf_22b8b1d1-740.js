export const meta = {
  name: 'phases-7-20-lanes-r1',
  description: 'One agent lane per phase 7-20: scout, build first slice, review, fix',
  phases: [
    { title: 'Scout', detail: 'read-only status and first independent slice per phase' },
    { title: 'Build', detail: 'implement the slice in an isolated worktree on a claude/pNN branch' },
    { title: 'Review', detail: 'independent adversarial review with tests' },
    { title: 'Fix', detail: 'fix blocking/major findings' },
  ],
}

const SP = args.sp
const L = args.lanes

const COMMON = `
PROJECT RULES FOR THIS LANE (binding; AGENTS.md also applies in full):
1. Work ONLY inside the git worktree you start in (your current directory). Never cd into, edit, commit, checkout, switch, stash or reset in C:/Users/NSDAA/CRYPTO itself or in any other worktree (lesson 78). Use GIT_OPTIONAL_LOCKS=0 for read-only git calls.
2. Push only your lane branch: git push -u origin <branch>. Never force-push; never push main, codex/*, kimi/* or another lane's branch.
3. Edit only the slice's listed files plus new files inside the phase's own package/test folders. FORBIDDEN: scripts/linux_gate.py, tests/conftest.py, tests/support/**, src/trader_safebox/data/MANIFEST.toml, AGENTS.md, CLAUDE.md, docs/HANDOFF.md, docs/spec/**, pyproject.toml, deps/**, .claude/**, _wf/**, .cache/**, and every file listed in ${SP}/open_branch_files.txt (files changed on other owners' open branches) unless it is changed only on your own base branch. If the slice needs a forbidden edit, STOP and report it as a blocker instead.
4. No Docker, no router, no SSH, no network downloads, no pip installs, no provider CLIs or sign-ins, no LIVE or paid request. Never open credential files, .env files or .claude/settings.local.json. No secret in any file.
5. MEASURE BEFORE YOU ACT: read the real contracts (constructors, validators, Settings keys, enums, codecs, report schemas) from source before writing code or fixtures. Follow the AGENTS.md lessons: tests never use production clocks (FUNCTIONAL_JOURNAL_WAIT_MS from tests/support/journal_wait.py), no busy spin, nested processes through run_bounded, raw-string regexes, explicit encoding="utf-8", every control runs its subject on a concrete input and has a mutant that turns it RED (lesson 81), sha/MANIFEST pins move with their files.
6. Host tests: first prove the import origin: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader,sys;print(trader.__file__)" must print a path INSIDE your worktree (lesson 36; add other packages under src the same way). Then run only your new/changed tests and their direct neighbours: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest <paths> -q -p no:cacheprovider --basetemp=${SP}/bt-<lane>-<n> . A Windows host pass is HOST evidence only (lesson 80): report it as such.
7. Commit with explicit paths (never git add -A or git add .), a message stating what changed and the measured host result, ending with the line: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Then run the pre-gate on the clean committed tree: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base <base_sha> . Fix and recommit until it is GREEN, or report its exact RED lines. Do NOT run the Docker legs it prints; report the printed affected set.
8. Never weaken an assertion, a product guard or an existing test to pass. A fix states its measured cause (NO GUESSING). RED stays RED; report counts exactly from the output.
`

const SCOUT = {
  type: 'object',
  properties: {
    phase: { type: 'string' },
    status_summary: { type: 'string' },
    done_on_main: { type: 'array', items: { type: 'string' } },
    delivered_on_branches: { type: 'array', items: { type: 'string' } },
    remaining: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          task: { type: 'string' },
          depends_on: { type: 'string' },
          independent_now: { type: 'boolean' },
        },
        required: ['task', 'depends_on', 'independent_now'],
      },
    },
    first_slice: {
      type: ['object', 'null'],
      properties: {
        title: { type: 'string' },
        goal: { type: 'string' },
        plan_reference: { type: 'string' },
        base_ref: { type: 'string' },
        base_sha: { type: 'string' },
        branch_name: { type: 'string' },
        owned_files: { type: 'array', items: { type: 'string' } },
        new_files: { type: 'array', items: { type: 'string' } },
        tests_to_add: { type: 'array', items: { type: 'string' } },
        host_test_paths: { type: 'array', items: { type: 'string' } },
        contracts_to_read_first: { type: 'array', items: { type: 'string' } },
        why_independent: { type: 'string' },
        est_lines: { type: 'number' },
      },
      required: ['title', 'goal', 'plan_reference', 'base_ref', 'base_sha', 'branch_name', 'owned_files', 'new_files', 'host_test_paths', 'why_independent'],
    },
    no_slice_reason: { type: 'string' },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['phase', 'status_summary', 'remaining', 'first_slice', 'blockers'],
}

const BUILD = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    head_sha: { type: 'string' },
    base_sha: { type: 'string' },
    pushed: { type: 'boolean' },
    worktree: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    pregate_affected_legs: { type: 'string' },
    summary: { type: 'string' },
    remaining_in_slice: { type: 'array', items: { type: 'string' } },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['branch', 'head_sha', 'pushed', 'files_changed', 'host_tests', 'pregate', 'summary', 'blockers'],
}

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['CLEAN', 'FINDINGS'] },
    tests_rerun: { type: 'string' },
    scope_ok: { type: 'boolean' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] },
          file: { type: 'string' },
          line: { type: 'number' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'file', 'issue', 'fix'],
      },
    },
  },
  required: ['verdict', 'scope_ok', 'findings'],
}

function scoutPrompt(l) {
  return `You are the SCOUT of agent lane ${l.id}: ${l.title}.
READ-ONLY. You run in the canonical checkout C:/Users/NSDAA/CRYPTO: never edit, create, commit, checkout, switch, stash or reset anything there. Use only read commands (GIT_OPTIONAL_LOCKS=0 git log/show/diff/ls-tree, file reads); git fetch origin <branch> is allowed.

Context: today the user decided (docs/spec/readme-answers.md, PARALLEL-PHASES-7-20-20261112) that Claude runs one agent lane per phase 7..20 in parallel with Root/Codex's Phase 5/6 closure. Dependencies and acceptance order are unchanged: no phase is accepted before what it depends on; no router/native runs; no edit of shared infrastructure or of files on other owners' open branches.

Start from: the board row(s) in docs/HANDOFF.md on main starting with ${l.rows.map(r => JSON.stringify(r)).join(', ')}; plans: ${l.plans}; saved branches/PRs: ${l.branches}. Also .cache/ROADMAP.md rows for this phase (task ids and dependencies). Read the phase's plan sections, what is on main under src/ and tests/, and what the saved branches add (git log / git diff --stat origin/main...origin/<branch>). Target this phase only; reuse the evidence the rows cite instead of re-deriving it.

Return:
(1) An honest status: merged on main, delivered on saved branches, and every remaining task with its dependencies and whether it can be built NOW (without unfinished Phase 5/6 runtime or another unfinished phase, against existing contracts and fixtures).
(2) The FIRST bounded slice for a builder agent: the highest-value remaining task (or a coherent part of it) that advances this phase toward closure, is independent now, and needs no forbidden file. Forbidden: scripts/linux_gate.py, tests/conftest.py, tests/support/**, src/trader_safebox/data/MANIFEST.toml, AGENTS.md, docs/HANDOFF.md, docs/spec/**, pyproject.toml, deps/**, and every file listed in ${SP}/open_branch_files.txt (tab-separated branch and path; files changed on other owners' open branches) unless it changes only on the lane's own base branch. Size it for about 1-2 hours of agent work (roughly 150-600 lines including tests). Prefer finishing saved partial work over new design. Give base_ref (origin/main, or a saved branch to continue on), its exact base_sha, a new branch_name claude/p${l.num}-<short-slug> that does not exist on origin, the existing files to edit, the new files, the tests to add, the exact host pytest paths, the plan section the builder must follow, and the contracts (file:symbol) to read first.
If no independent slice exists, set first_slice to null and give no_slice_reason naming the exact blocking dependency. Cite a path, line or commit for every claim.`
}

function buildPrompt(l, s) {
  return `You are the BUILDER of agent lane ${l.id}: ${l.title}.
You start in your own fresh isolated git worktree. Implement exactly this slice, chosen by the lane scout:
${JSON.stringify(s.first_slice, null, 1)}

Phase status from the scout (context only): ${s.status_summary}

Steps: git fetch origin; create the branch with git checkout -b ${s.first_slice.branch_name} ${s.first_slice.base_sha} (verify the sha equals ${s.first_slice.base_ref}); read the plan section and the listed contracts FIRST; implement source and tests fully; run the host tests; commit; run the pre-gate; push the branch. Do not open a pull request.
${COMMON}
Return the branch, head sha, base sha, whether pushed, your worktree path, files changed, the exact host test result line(s), the pre-gate verdict with any RED lines and the printed affected Docker legs, a short summary, what remains of the slice, and blockers.`
}

function reviewPrompt(l, s, b) {
  return `You are the independent REVIEWER of agent lane ${l.id}: ${l.title}. Be adversarial: your job is to find what is wrong, not to approve.
You start in your own isolated worktree. Run: git fetch origin ${b.branch}; git checkout --detach origin/${b.branch} (expect head ${b.head_sha}); review git diff ${b.base_sha}..HEAD. Never commit or push.
The slice it claims to implement: ${JSON.stringify(s.first_slice)}
Builder summary: ${b.summary}

Check: (a) correctness against the plan section and against the REAL contracts it consumes (read them); (b) the tests exercise the actual subject on concrete inputs, would turn RED under a mutant of the subject, and contain no literal-pass control rows, no mocks replacing the subject and no production clocks or busy spins; (c) scope: no forbidden file (scripts/linux_gate.py, tests/conftest.py, tests/support/**, safe-box MANIFEST, AGENTS/HANDOFF/docs/spec, pyproject/deps, any file in ${SP}/open_branch_files.txt not on its own base branch); (d) AGENTS.md lessons (raw regex strings, explicit UTF-8, pins moving with files, no weakened assertions). Rerun the tests with the import-origin proof: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must point into your worktree, then PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest ${(s.first_slice.host_test_paths || []).join(' ')} -q -p no:cacheprovider --basetemp=${SP}/rv-${l.id} ; and the pre-gate: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base ${b.base_sha} . No Docker, router, network or secrets.
Grade each finding BLOCKING (wrong behaviour, fake or missing test of the subject, forbidden scope, RED), MAJOR (real gap that must be fixed before merge) or MINOR. Return verdict CLEAN only if there is no BLOCKING or MAJOR finding.`
}

function fixPrompt(l, s, b, r) {
  const must = r.findings.filter(f => f.severity !== 'MINOR')
  return `You are the FIXER of agent lane ${l.id}: ${l.title}.
You start in your own fresh isolated worktree. Run: git fetch origin ${b.branch}; git checkout -B ${b.branch} origin/${b.branch} (expect head ${b.head_sha}). Fix these review findings (BLOCKING/MAJOR), each with its measured cause; if you are sure a finding is wrong, leave it and give the evidence:
${JSON.stringify(must, null, 1)}
Slice: ${JSON.stringify(s.first_slice)}
Then rerun the host tests, commit, rerun the pre-gate (base ${b.base_sha}) and push the same branch as a fast-forward.
${COMMON}
Return the same fields as the builder (branch, new head sha, base sha, pushed, worktree, files changed, host tests, pre-gate, summary incl. how each finding was handled, remaining, blockers).`
}

phase('Scout')
const scouts = await parallel(L.map(l => () => agent(scoutPrompt(l), { label: `scout:${l.id}`, phase: 'Scout', schema: SCOUT })))

const claimed = new Map()
const plan = []
L.forEach((l, i) => {
  const s = scouts[i]
  if (!s) { log(`${l.id}: scout returned nothing`); return }
  if (!s.first_slice) { log(`${l.id}: no independent slice now: ${(s.no_slice_reason || '').slice(0, 200)}`); return }
  const files = [...(s.first_slice.owned_files || []), ...(s.first_slice.new_files || [])]
  const clash = files.filter(f => claimed.has(f))
  if (clash.length) { log(`${l.id}: slice held back this round, files also claimed by ${clash.map(f => claimed.get(f) + ':' + f).join(', ')}`); return }
  files.forEach(f => claimed.set(f, l.id))
  plan.push({ l, s })
})
log(`building ${plan.length} of ${L.length} lanes: ${plan.map(p => p.l.id).join(', ')}`)

const results = await pipeline(
  plan,
  p => agent(buildPrompt(p.l, p.s), { label: `build:${p.l.id}`, phase: 'Build', schema: BUILD, isolation: 'worktree' }),
  (b, p) => (b && b.pushed && b.head_sha)
    ? agent(reviewPrompt(p.l, p.s, b), { label: `review:${p.l.id}`, phase: 'Review', schema: REVIEW, isolation: 'worktree' }).then(r => ({ b, r }))
    : { b, r: null },
  (br, p) => {
    if (br && br.r && br.r.findings && br.r.findings.some(f => f.severity !== 'MINOR')) {
      return agent(fixPrompt(p.l, p.s, br.b, br.r), { label: `fix:${p.l.id}`, phase: 'Fix', schema: BUILD, isolation: 'worktree' }).then(f => ({ ...br, f }))
    }
    return br
  },
)

return {
  scouts: L.map((l, i) => ({ id: l.id, scout: scouts[i] })),
  results: results.map((r, i) => ({ id: plan[i].l.id, slice: plan[i].s.first_slice, ...(r || {}) })),
}
