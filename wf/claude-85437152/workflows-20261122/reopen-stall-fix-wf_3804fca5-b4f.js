export const meta = {
  name: 'reopen-stall-fix',
  description: 'Measure the native runtime-reopen stall on trader-test, fix it at the measured place, rerun the four path tests natively, then review the fix independently',
  phases: [
    { title: 'Measure and fix', detail: 'bounded native DIAG, fix with causal control + mutant, native rerun' },
    { title: 'Review', detail: 'independent read of the fix diff' },
  ],
}

const BRIEF = `
You continue the Phase 5 end-to-end PAPER path (start -> one PAPER order -> stored -> restart -> correct recovery) on branch claude/p5-simplify-path-next, head a232366117 (tree equal to eec762040c). Work ONLY in your own isolated worktree: fetch origin and check out a local branch tracking origin/claude/p5-simplify-path-next there; push each finished commit to origin claude/p5-simplify-path-next (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO itself or into another worktree; use git -C for frozen worktrees.

Where it stands (measured, receipts under C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/):
- NATIVE-PATH-124f1037-B: both order-records tests PASS natively on trader-test (TX1, TX2, O2 never-sent settlement).
- The two restart tests fail natively:
  tests/unit/service/test_native_paper_operating_recovery.py::test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph (reopen start job times out: paper_runtime.start -> collect TimeoutError at the 30 s setup bound)
  tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database (assert NoneType is NativePaperRuntime; probably the same stall, UNCONFIRMED)
- DIAG-REOPEN-eb3e4073-B (DIAG commit eb3e407386, reverted by a232366117; reuse its instrumentation by cherry-picking it into a new DIAG commit and extending it) measured the reopen: configuration load 0.53 s, prepare_runtime 1.48 s, bootstrap 7.94 s (first start 0.90 s), initialize_native_risk 2.61 s (first 1.28 s), NativePaperRiskRepository(backend, ...) construction plus final_methods["check_restored_runtime"] (src/.../paper_financial_source.py) over 17.4 s and never finished (first start 0.77 s). Whole-history context replays are NOT the cause (first start had 0 full context replays, full sync 0.56 s): do not assume replays.

Your job:
1. ONE bounded native DIAG (receipt wrapper with --diagnostic, router-pytest --leg B, target trader-test only, one job at a time): time each step inside NativePaperRiskRepository construction and check_restored_runtime (per call wall time and call counts, bounded output, no values/secrets), and split why bootstrap grows from 0.9 s to 7.9 s on the reopen. Run only the reopen test for the DIAG. Commit the DIAG as "DIAG (temporary, to be reverted): ..." on the branch, run it from a NEW detached frozen worktree (git worktree add --detach <exact sha> under your worktree's _wf/), then revert the DIAG commit.
2. Fix ONLY at the measured place (NO GUESSING: the commit message states the measured cause with numbers). Never weaken an assertion, guard, deadline or the 30 s bound; never skip authenticated work; keep the user decisions SIMPLIFY-SELF-TAMPER-FENCES-20261119 and LEGENDARY-HOME-ROUTER-20261120 in mind (validate once at the boundary, no repeated in-process self-tamper fences). Add a causal control test that fails before and passes after, and one mutant commit (then revert it) proving the control bites, run natively.
3. Pre-gate: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base eec762040c must be GREEN on the fixed head before the native rerun.
4. Rerun the four path tests natively from a new detached frozen worktree at the fixed head, one router-pytest --leg B job (non-diagnostic label NATIVE-PATH-<sha8>-B):
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_created_only_o2_after_original_horizon_expires
  tests/unit/service/test_native_paper_operating_recovery.py::test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph
  tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database
  plus your new control test. If the default-service test still fails for a different measured reason, do one more bounded DIAG for it and fix at its measured place the same way.

Tools: receipt wrapper C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> [--diagnostic] router-pytest --leg B --label <LABEL> -- <node ids>. router-pytest accepts node ids and -k/-m/-x/-q/-v only. Router SSH only through Windows OpenSSH (sync_state/linux_gate choose it). Never trader-vps. If a router run leaves a run dir, clean it with C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/router_clean_run.py run from a frozen worktree. Host pytest is forbidden on Windows; x86 Docker legs are handled by the coordinator, do not start Docker work. The weekly budget is at 91%: no repeated passed checks, no extra exploration beyond what the measurement needs. Do not edit docs/HANDOFF.md (the coordinator records results).
`

phase('Measure and fix')
const work = await agent(BRIEF + `
Return: the commits you pushed (sha + one line each), every receipt label with its verdict and counts copied from the receipt JSON, the measured cause with numbers, the fix description, the head sha the final native run used, the frozen worktree paths, and what remains.`, {
  label: 'reopen-measure-fix', phase: 'Measure and fix', isolation: 'worktree',
  schema: {
    type: 'object',
    properties: {
      commits: { type: 'array', items: { type: 'string' } },
      receipts: { type: 'array', items: { type: 'string' } },
      measured_cause: { type: 'string' },
      fix: { type: 'string' },
      fix_commits: { type: 'array', items: { type: 'string' } },
      final_head: { type: 'string' },
      four_tests_native: { type: 'string' },
      frozen_worktrees: { type: 'array', items: { type: 'string' } },
      remaining: { type: 'string' },
    },
    required: ['commits', 'receipts', 'measured_cause', 'fix', 'fix_commits', 'final_head', 'four_tests_native', 'remaining'],
  },
})

if (!work || !work.fix_commits || work.fix_commits.length === 0) {
  log('No fix commit was produced; skipping review.')
  return { work, review: null }
}

phase('Review')
const review = await agent(`Independently review a product fix on origin/claude/p5-simplify-path-next (read-only: do not commit, push, run tests or touch the router). Fetch origin and read the diff of these fix commits: ${work.fix_commits.join(', ')} (and the control test they add). The author's stated measured cause: ${work.measured_cause}. Stated fix: ${work.fix}.
Check: (a) the change addresses that measured cause and nothing unrelated; (b) it does not weaken any assertion, guard, deadline, durable-write check, audit or financial validation, and still validates authenticated data once at its boundary; (c) the control test would fail on the pre-fix code and pass after (read the code path, reason concretely); (d) correctness bugs: missed invalidation, stale trust reused after a foreign write or rollback, a cache that can outlive its owner, error paths that now skip cleanup. Report concrete findings only, each with file:line and a failure scenario; say clearly if you find none.`, {
  label: 'reopen-fix-review', phase: 'Review',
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
