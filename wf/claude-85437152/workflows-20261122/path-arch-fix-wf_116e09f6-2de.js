export const meta = {
  name: 'path-arch-fix',
  description: 'Fix the four architecture-test regressions of the simplify/path line on claude/p5-arch-fix, qualify them on x86, then review independently',
  phases: [
    { title: 'Fix', detail: 'diagnose each failure from its message, fix at the cause, pre-gate, x86 tests/architecture leg' },
    { title: 'Review', detail: 'independent read of the diff' },
  ],
}

const BRIEF = `
Four architecture tests fail on the Phase 5 simplify/path line (branch claude/p5-simplify-path-next, head a232366117). They are identical at path-line commit 0c736c8d8c (receipt C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/BASE-ARCH-0c736c8d-B.json/.stdout.txt) and in C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/PATHNEXT-eec76204-B.stdout.txt (full failure output there; read it first). They are NOT on main or on the integration carrier claude/p5-integration (c0025ed99b, the merge-base): they are regressions introduced by the 442 path-line commits since c0025ed99b, and they block that line's merge.
1. tests/architecture/test_ctl_risk_scope.py::test_actual_public_risk_check_loads_no_credentials_in_a_cold_interpreter: the cold-interpreter dry-run risk check now returns exit 3, decision REJECTED with RISK.CALC_FAILURE and note 'DRY_RUN_FAULT/collection' (expected exit 0, a dry-run verdict).
2. tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract: import-linter contracts 'AR-D-01: core sub-packages form no import cycle' and 'AR-P-04: the risk engine imports no other core package and no satellite' are BROKEN (the output lists the offending import chains).
3. tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src.
4. tests/architecture/test_venue_static.py::test_every_binary_branch_over_the_segments_is_listed_and_guarded.

Work ONLY in your own isolated worktree: fetch origin, create branch claude/p5-arch-fix from origin/claude/p5-simplify-path-next (a232366117), push it to origin (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO itself or another worktree; use git -C for frozen worktrees. Another workflow is concurrently fixing a runtime-reopen stall on claude/p5-simplify-path-next itself (risk repository / paper_financial_source / store files): keep your diff minimal and limited to what these four failures need, so the two branches merge cleanly.

Rules: identify each cause from the test's own output and the code (use git log -S / git log -- <file> over c0025ed99b..a232366117 to find the introducing commit when useful). Fix at the cause; NEVER weaken, skip, allow-list or relax a contract, tripwire, scanner or the test (an architecture rule is product structure; a cycle is fixed by moving or inverting the dependency, not by a contract waiver). Keep the user decisions SIMPLIFY-SELF-TAMPER-FENCES-20261119 and LEGENDARY-HOME-ROUTER-20261120 (docs/spec/readme-answers.md): if a failing tripwire/scanner only exists to protect a removed self-tamper fence, report that instead of reintroducing the fence. Before moving or splitting product code run tests/hardening in the same x86 leg (h1-h5 pin exact source text) and update pins in the same commit (rule 6). Each fix commit message states its measured cause.
Qualification: pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base a232366117 GREEN on a detached frozen worktree at your head (git worktree add --detach <sha> under your worktree's _wf/), then ONE x86 leg through the receipt wrapper with a non-diagnostic label ARCHFIX-<sha8>-B: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> ARCHFIX-<sha8>-B pytest --leg B --label ARCHFIX-<sha8>-B -- tests/architecture tests/hardening <every test the pre-gate prints as affected>. At most 2 Docker slots; Docker Desktop is running (check docker info first). No host pytest on Windows. No router runs (the coordinator schedules native runs). Do not edit docs/HANDOFF.md. Weekly budget is at 91%: no repeated passed checks.
`

phase('Fix')
const work = await agent(BRIEF + `
Return the commits you pushed (sha + one line), each failure's measured cause and fix, the receipt label with verdict and counts copied from the receipt JSON, the final head sha, and anything left unfixed with the reason.`, {
  label: 'arch-fix', phase: 'Fix', isolation: 'worktree',
  schema: {
    type: 'object',
    properties: {
      commits: { type: 'array', items: { type: 'string' } },
      causes_and_fixes: { type: 'array', items: { type: 'string' } },
      receipt: { type: 'string' },
      final_head: { type: 'string' },
      unfixed: { type: 'string' },
    },
    required: ['commits', 'causes_and_fixes', 'receipt', 'final_head', 'unfixed'],
  },
})

if (!work || !work.commits || work.commits.length === 0) {
  log('No commit produced; skipping review.')
  return { work, review: null }
}

phase('Review')
const review = await agent(`Independently review the branch origin/claude/p5-arch-fix against origin/claude/p5-simplify-path-next (read-only: no commits, pushes, test runs or router). Commits: ${work.commits.join(' | ')}. Stated causes and fixes: ${work.causes_and_fixes.join(' | ')}.
Check: (a) each change fixes the stated architecture failure at its cause and does not waive, allow-list, skip or relax any import contract, tripwire, scanner or test; (b) moved/inverted dependencies keep behaviour identical (same call targets, same validation, same error codes), with no new import-time side effect or mutable global; (c) hardening/MANIFEST/sha pins moved in the same commit as their files; (d) correctness bugs introduced by the moves (lost initialisation, changed default, circular import at runtime only on a cold path). Report concrete findings with file:line and a failure scenario; say clearly if none.`, {
  label: 'arch-fix-review', phase: 'Review',
  schema: {
    type: 'object',
    properties: {
      verdict: { type: 'string', enum: ['ACCEPT', 'CHANGES_NEEDED'] },
      findings: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, line: { type: 'integer' }, summary: { type: 'string' }, scenario: { type: 'string' } }, required: ['file', 'summary', 'scenario'] } },
    },
    required: ['verdict', 'findings'],
  },
})
return { work, review }
