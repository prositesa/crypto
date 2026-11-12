export const meta = {
  name: 'p6-released-repairs-2',
  description: 'P6 released repairs round 2: author attest-strict and supervisor-ssh in isolated worktrees, review all three, apply fixes',
  phases: [
    { title: 'Author', detail: 'attest-strict, supervisor-ssh' },
    { title: 'Review', detail: 'one independent review per goal (incl. signin-cleanup)' },
    { title: 'Fix', detail: 'apply upheld findings, push' },
  ],
}
const ROOT = 'C:/Users/NSDAA/CRYPTO'
const REVIEW = ROOT + '/.cache/p6-full-closure/claude-integrated-review-pr48-20261105/review-result.json'
const PRIOR = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/tasks/w1jqiyo0c.output'
const BASE = 'defa168ffc327bd79f5fb27503e0261021c208ef'
const SCR = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/p6r2'

const G = {
  signin: { key: 'signin-cleanup', idx: [2], src: 'src/trader_safebox/attestd/signin.py', test: 'tests/safebox/attestd/test_signin.py', prior: 0,
    contract: 'Post-terminal cancel/disconnect must not cancel owned cleanup, latch unrelated HelperClient or leak provider lease. No helper_client edit released. Finding[4] remains separately unverified.',
    extra: 'Other test files exercising SignInRelay: tests/safebox/attestd/test_signin_server.py, test_signin_protocol.py, test_execution.py.' },
  attest: { key: 'attest-strict', idx: [9], src: 'src/trader_harness/supervisor/attest_result.py', test: 'tests/unit/brain/test_attest_result.py', prior: 1,
    contract: 'An attested CallKind without genuine attestation must not become CallOutcome.OK; preserve closed refusal/unavailable and original callback/identity rules.',
    extra: '' },
  ssh: { key: 'supervisor-ssh', idx: [26, 27], src: 'deploy/router/supervisor.py', test: 'tests/unit/deploy/test_supervisor.py', prior: 2,
    contract: 'Keep SSH supervision available on actual Core-writable bad clock.mark/managed-path and log/status/mark write failure. Product clock/custody/effect readiness stays fail-closed; no healing unexpected paths, broader kill rights or fake state.',
    extra: 'DECISION by the orchestrator (Claude 85437152) for the constructor case: use option (a): change supervisor.py only; hold (keep sshd supervised, keep Core/product starts HELD) instead of raising ONLY when the state directory is the actual Core-writable one (state uid == CORE_UID); keep raising for root-owned or self-owned state, so the existing pinned assertion tests/unit/deploy/test_supervisor.py:621-623 stays unchanged and passing. The entrypoint.sh symlink check (managed path) is outside the release: do NOT edit entrypoint.sh; report it as residual for Root if the supervisor.py change cannot cover it.' },
}

const RULES = (g) => `
Rules (AGENTS.md applies):
- Allowed files ONLY: ${g.src} and ${g.test}. Any other file needed -> STOP that part, report exactly what and why (Root owns supervisor_image.py, entrypoint.sh, Dockerfile, MANIFEST, helper_client.py, brain_* pins).
- Only ADD tests; never weaken/delete/rewrite existing assertions; no 'request' parametrize name; UTF-8 explicit.
- Tests ONLY via Docker from your worktree root: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>  (may wait for a free slot). Max 2 runs per agent. Logs ONLY under ${SCR}/<unique-name>.log (mkdir -p it).
- Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check and -m ruff format --check on changed files; mypy --strict with MYPYPATH="<worktree>/src;<worktree>" using the repo pyproject.
- Commit messages end with the exact line: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Push with plain git push (never force). Never rebase/reset.
- No secrets; never open credential files; no real sign-in.`

const RES = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'BLOCKED', 'PARTIAL'] }, worktree: { type: 'string' }, branch: { type: 'string' }, head: { type: 'string' },
  causal_tests: { type: 'array', items: { type: 'string' } }, red_before: { type: 'string' }, green_after: { type: 'string' },
  static: { type: 'string' }, summary: { type: 'string' }, residual_for_root: { type: 'string' } },
  required: ['status', 'branch', 'head', 'summary'] }
const VER = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['high', 'medium', 'low'] }, file: { type: 'string' }, line: { type: 'number' }, problem: { type: 'string' }, required_fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'required_fix'] } },
  causal_ok: { type: 'boolean' }, notes: { type: 'string' } }, required: ['verdict', 'findings', 'causal_ok'] }

function authorPrompt(g) {
  return `You are the AUTHOR of a Phase 6 repair released to Claude by its owner (Codex). In YOUR isolated worktree: git fetch origin, then create and check out branch claude/p6-${g.key} from ${BASE} (git checkout -b claude/p6-${g.key} ${BASE}). Work only there.
Finding(s): entries ${JSON.stringify(g.idx)} of json.load(open(r"${REVIEW}", encoding="utf-8"))["result"]["confirmed"] (or ["confirmed"] if no "result"). Re-verify against the code.
A previous author was blocked from writing but analysed this goal fully: read json.load(open(r"${PRIOR}", encoding="utf-8"))["result"]["results"][${g.prior}]["author"] (its summary and blocked_reason hold the verified analysis and the planned fix). Reuse it; do not redo analysis you can confirm quickly.
Contract: ${g.contract}
${g.extra}
SRC = ${g.src}; TEST = ${g.test}
${RULES(g)}
Method: (1) causal tests in TEST, commit test-only, run leg A on them -> they must FAIL on unfixed SRC (record exact summary line); (2) minimal fix in SRC; (3) leg A on the whole TEST file (+ other test files importing the changed SRC functions); static; (4) commit fix, push -u origin claude/p6-${g.key}. Report your worktree path and final head.`
}
function reviewPrompt(g, a, where) {
  return `Independent NON-AUTHOR review of a Phase 6 repair (read-only: no edits, no commits, no Docker). Branch claude/p6-${g.key} at ${a.head} (git fetch origin; review with: git diff ${BASE}..${a.head}; ${where}).
Finding(s) ${JSON.stringify(g.idx)} in ${REVIEW} ("confirmed" list). Owner contract: ${g.contract} ${g.extra}
Allowed files: ${g.src}, ${g.test}; any other changed file is HIGH.
Author report: ${JSON.stringify(a)}
Judge by reading code: does the fix remove every variant of the failure scenario (incl. those in the reviewers' reasons)? Every fail-closed/refusal/identity/lease/custody/kill-rights property the contract keeps is preserved? No swallowed exception that hides a real fault, no fake state, no new fail-open path? Tests causal and real; existing tests/assertions unchanged (test diff additions only)? Async cancellation/races/resource leaks/typing. Concrete findings only, each with a required fix.`
}
function fixPrompt(g, a, r, how) {
  return `Apply an independent review to the Phase 6 repair on branch claude/p6-${g.key} (head ${a.head}). ${how}
Contract: ${g.contract} ${g.extra}
SRC = ${g.src}; TEST = ${g.test}
${RULES(g)}
Author report: ${JSON.stringify(a)}
Review: ${JSON.stringify(r)}
Fix every real finding (causal test for each behavioural fix); for any you judge wrong, explain with evidence and change nothing. Then ONE leg A run over the whole TEST file (+ related files named in the report), static, commit, push. If verdict is ACCEPT with no findings, make no change and just report the head and the last known green line. Report final head.`
}

const signinA = { status: 'DONE', branch: 'claude/p6-signin-cleanup', head: '5f6b330ea2fa4e341df8c0fbf4470ac68f9c37d8',
  causal_tests: ['tests/safebox/attestd/test_signin.py::test_a_control_after_the_relay_ended_on_its_own_never_interrupts_its_cleanup (6 params)'],
  red_before: '6 failed in 2.93s (test commit 8416df4e0 on unfixed signin.py)', green_after: '168 passed in 4.77s (test_signin.py, test_signin_server.py, test_signin_protocol.py, test_execution.py)',
  summary: 'Prior author analysis: see results[0].author in ' + PRIOR + '. Fix: _Session.cleaning set before awaiting the owned close in _run finally; cancel() calls task.cancel() only when cancelling()==0 and not cleaning, so later controls wait for the same cleanup receipt.' }

const flows = [
  { g: G.signin, author: async () => signinA },
  { g: G.attest, author: () => agent(authorPrompt(G.attest), { label: 'author:attest-strict', phase: 'Author', schema: RES, isolation: 'worktree' }) },
  { g: G.ssh, author: () => agent(authorPrompt(G.ssh), { label: 'author:supervisor-ssh', phase: 'Author', schema: RES, isolation: 'worktree' }) },
]

const out = await pipeline(
  flows,
  f => f.author(),
  (a, f) => {
    if (!a || a.status === 'BLOCKED') return { key: f.g.key, author: a, review: null, fix: null }
    const where = a.worktree ? `author worktree ${a.worktree}` : `use: git show ${a.head}:<path> from ${ROOT}`
    return agent(reviewPrompt(f.g, a, where), { label: `review:${f.g.key}`, phase: 'Review', schema: VER })
      .then(r => ({ key: f.g.key, author: a, review: r }))
  },
  (x, f) => {
    if (!x.review) return x
    if (x.review.verdict === 'ACCEPT' && x.review.findings.length === 0) return { ...x, fix: null }
    const isSignin = f.g.key === 'signin-cleanup'
    const how = isSignin
      ? `Work in YOUR isolated worktree: git fetch origin; git checkout -b claude/p6-signin-cleanup origin/claude/p6-signin-cleanup (it is ${x.author.head}); push to the same branch.`
      : `Work IN the author's worktree ${x.author.worktree} on its current branch (cd there first); push to the same branch.`
    return agent(fixPrompt(f.g, x.author, x.review, how), { label: `fix:${f.g.key}`, phase: 'Fix', schema: RES, ...(isSignin ? { isolation: 'worktree' } : {}) })
      .then(fx => ({ ...x, fix: fx }))
  },
)
return { results: out }
