export const meta = {
  name: 'p6-released-repairs',
  description: 'Author, independently review and fix the four P6 repairs Codex released to Claude, one stacked branch each',
  phases: [
    { title: 'Author', detail: 'causal test first, then the fix, in each goal worktree' },
    { title: 'Review', detail: 'one independent non-author review per goal' },
    { title: 'Fix', detail: 'apply upheld review findings, rerun focused leg' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const REVIEW = ROOT + '/.cache/p6-full-closure/claude-integrated-review-pr48-20261105/review-result.json'
const RELEASE = ROOT + '/.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/ROOT_RELEASE_TO_CLAUDE_20261105.json'
const BASE = 'defa168ffc327bd79f5fb27503e0261021c208ef'

const GOALS = [
  { key: 'signin-cleanup', idx: [2], src: 'src/trader_safebox/attestd/signin.py', test: 'tests/safebox/attestd/test_signin.py',
    contract: 'Post-terminal cancel/disconnect must not cancel owned cleanup, latch unrelated HelperClient or leak provider lease. No helper_client edit released; if an actual ABI extension of helper_client is required, STOP and report it (do not edit helper_client). Finding[4] remains separately unverified, no real sign-in/credential output inference.' },
  { key: 'attest-strict', idx: [9], src: 'src/trader_harness/supervisor/attest_result.py', test: 'tests/unit/brain/test_attest_result.py',
    contract: 'An attested CallKind without genuine attestation must not become CallOutcome.OK; preserve closed refusal/unavailable and original callback/identity rules.' },
  { key: 'supervisor-ssh', idx: [26, 27], src: 'deploy/router/supervisor.py', test: 'tests/unit/deploy/test_supervisor.py',
    contract: 'Keep SSH supervision available on actual Core-writable bad clock.mark/managed-path and log/status/mark write failure. Product clock/custody/effect readiness stays fail-closed; no healing unexpected paths, broader kill rights or fake state.' },
  { key: 'renewal-busy', idx: [29], src: 'deploy/router/brain_startup_coordinator.py', test: 'tests/unit/deploy/test_brain_startup_coordinator.py',
    contract: 'A legitimately busy provider must not abort renewal for every provider or invent a fresh observation for the busy one. Keep actual lease expiry/policy/native observation constraints and Root parent publication API.' },
]

const COMMON = `
Hard rules (project AGENTS.md applies; these are the ones this task needs):
- You may edit ONLY these two files: SRC and TEST named below. Never edit any other tracked file. If a correct fix truly needs another file (for example helper_client.py, supervisor_image.py, Dockerfile, MANIFEST), STOP, make no partial product change, and report exactly what is needed and why in your result.
- Never weaken, delete or rewrite an existing assertion or test; only ADD tests (a new test function, or new parametrize rows). Never use the parameter name 'request' in @pytest.mark.parametrize.
- Read/write text with explicit encoding="utf-8" in any Python you run.
- Run tests ONLY through the project's Linux gate in Docker, from the worktree directory:
    C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <test paths or node ids>
  (it can wait for a free Docker slot; that is normal). Never run the full 'gate' command, never the router.
  Static checks: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check <files>; ... -m ruff format --check <files>; and mypy: from the worktree run  MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <SRC>  (use the same mypy config the repo uses: pyproject.toml).
- Commit in the worktree on its current branch with a clear message whose last line is exactly:
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  Do NOT push. Do NOT switch branches. Do NOT rebase/reset/force anything.
- No secrets anywhere. Never open credential files.
`

const RESULT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'BLOCKED'] },
    head: { type: 'string', description: 'full commit sha of the worktree HEAD after your commits' },
    causal_tests: { type: 'array', items: { type: 'string' }, description: 'node ids of the new tests' },
    red_before: { type: 'string', description: 'exact pytest summary line of the new tests on the pre-fix source (must show them failing)' },
    green_after: { type: 'string', description: 'exact pytest summary line of the whole TEST file after the fix' },
    static: { type: 'string', description: 'ruff check / ruff format --check / mypy results' },
    summary: { type: 'string', description: 'what was wrong, what changed, why it satisfies the contract' },
    blocked_reason: { type: 'string' },
  },
  required: ['status', 'head', 'summary'],
}

const VERDICT = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['high', 'medium', 'low'] },
      file: { type: 'string' }, line: { type: 'number' },
      problem: { type: 'string' }, required_fix: { type: 'string' } },
      required: ['severity', 'file', 'problem', 'required_fix'] } },
    causal_ok: { type: 'boolean', description: 'the new tests would fail on the pre-fix source and pass after' },
    notes: { type: 'string' },
  },
  required: ['verdict', 'findings', 'causal_ok'],
}

function wt(g) { return `${ROOT}/.claude/worktrees/c85-p6-${g.key}` }

function authorPrompt(g) {
  return `You are fixing a confirmed review finding in the Phase 6 source of this repository. Work ONLY in the git worktree ${wt(g)} (branch claude/p6-${g.key}, based on PR48 head ${BASE}). cd there first.

Finding(s): read entries ${JSON.stringify(g.idx)} (0-based) of the "confirmed" list in ${REVIEW} (Python: json.load(open(path, encoding="utf-8"))["result"]["confirmed"][i] if there is a top-level "result", else ["confirmed"][i]). Each has title, file, line, scenario, plan_ref and the reviewers' reasons. Re-verify the scenario against the actual code in the worktree before changing anything.
Release contract from the owner (Codex) in ${RELEASE}: ${g.contract}
SRC = ${g.src}
TEST = ${g.test}
${COMMON}
Method:
1. Write the causal test(s) in TEST first: each reproduces the finding's failure scenario through the real code path (fakes only where the existing test file already uses them). Commit ONLY the test change, then run it with leg A on the unfixed SRC and record the exact pytest summary line showing the new tests FAIL (red_before). If they do not fail, your test does not reproduce the defect: fix the test, not the assertion strength.
2. Make the smallest correct fix in SRC that satisfies the contract and keeps every fail-closed property the contract names. Read the surrounding code and the plan references the finding cites; do not invent new behaviour beyond the contract.
3. Run the whole TEST file with leg A (green_after), plus any other test file that imports SRC's changed functions if you find one with grep (list them in summary). Run ruff check, ruff format --check, mypy --strict on SRC and TEST.
4. Commit the fix. Report the final HEAD sha.`
}

function reviewPrompt(g, a) {
  return `Independent non-author review of a Phase 6 repair. You did not write it. Worktree: ${wt(g)} (branch claude/p6-${g.key}). Diff to review: git -C ${wt(g)} diff ${BASE}..HEAD . Read-only: do NOT edit, commit or run the gate.

The repair addresses confirmed finding(s) ${JSON.stringify(g.idx)} of the "confirmed" list in ${REVIEW}. Owner contract: ${g.contract}
Allowed files: only ${g.src} and ${g.test}; any other changed file is a high finding.
Author's report: ${JSON.stringify(a)}

Judge, by reading the code (not by trusting the report):
- Does the fix remove the finding's failure scenario completely, including every variant the finding and its reviewers' reasons list?
- Does it keep every fail-closed / refusal / identity / lease / custody property the contract says to keep? Any new fail-open path, swallowed exception that hides a real fault, or broadened authority is a high finding.
- Are the new tests causal (would fail on ${BASE} source, pass now) and do they exercise the real path? Were any existing tests or assertions weakened or changed (git diff of the test file must be additions only)?
- Races, cancellation semantics (asyncio shield/cancel/uncancel), exception types, resource leaks, typing.
Only report concrete problems with a required fix. Verdict ACCEPT if none; ACCEPT_WITH_FIXES if fixable problems; REJECT if the approach is wrong.`
}

function fixPrompt(g, a, r) {
  return `Apply an independent review's findings to your Phase 6 repair. Worktree: ${wt(g)} (branch claude/p6-${g.key}, base ${BASE}). cd there first.
Owner contract: ${g.contract}
SRC = ${g.src}
TEST = ${g.test}
${COMMON}
Your earlier report: ${JSON.stringify(a)}
Review verdict and findings: ${JSON.stringify(r)}
For each finding: verify it against the code. Fix every finding that is real (if a fix needs a new test, it must be causal: show it fails without the fix, then passes). If you judge a finding wrong, do not change code for it; say why in summary with evidence. Then rerun the whole TEST file with leg A and the static checks, commit, and report the final HEAD. If the verdict was ACCEPT with no findings, just confirm the head and the green_after line without changes.`
}

const out = await pipeline(
  GOALS,
  g => agent(authorPrompt(g), { label: `author:${g.key}`, phase: 'Author', schema: RESULT }),
  (a, g) => {
    if (!a || a.status !== 'DONE') return { g: g.key, author: a, review: null, fix: null }
    return agent(reviewPrompt(g, a), { label: `review:${g.key}`, phase: 'Review', schema: VERDICT })
      .then(r => ({ g: g.key, author: a, review: r }))
  },
  (x, g) => {
    if (!x.review) return x
    return agent(fixPrompt(g, x.author, x.review), { label: `fix:${g.key}`, phase: 'Fix', schema: RESULT })
      .then(f => ({ ...x, fix: f }))
  },
)
return { results: out }
