export const meta = {
  name: 'default-service-start-fix',
  description: 'Measure the native default-service restart (service.start returns None at its 30 s observation), fix at the measured place, fix the leaked socket, rerun the path tests natively, review',
  phases: [
    { title: 'Measure and fix', detail: 'bounded native DIAG of preparation and post-start steps, fix with control + mutant, native rerun' },
    { title: 'Review', detail: 'independent read of the fix diff' },
  ],
}

const BRIEF = `
You continue the Phase 5 end-to-end PAPER path on branch claude/p5-simplify-path-next, head f757898ec5 (tree 4906e45a = b56e8a1a79). Work ONLY in your own isolated worktree: fetch origin, check out a local branch tracking origin/claude/p5-simplify-path-next, push each finished commit there (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO or another worktree; use git -C for frozen worktrees. Another workflow works concurrently on a separate branch claude/p5-arch-fix (architecture tests: import cycles, tripwires, venue static, ctl dry-run risk check); keep your diff to what this test needs.

State (receipts in C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/): NATIVE-PATH-b56e8a1a-B on trader-test: both order-records tests and the restart reopen test (test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph) PASS natively. Still failing natively:
  tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database
  service.start() returns None (assert NoneType is NativePaperRuntime) and teardown errors with unclosed loopback sockets (fd 39/30); that test's leaked socket ResourceWarning was then collected by the next test.
Measured by DIAG-SERVICE-032eca53-B (DIAG commit 032eca535a, reverted by fdc40a724b; reuse its instrumentation by cherry-picking into a new DIAG commit and extending it): service.start()'s single 30 s observation (EXEC_REPORT_WAIT_MS) covers service preparation 4393 ms (not instrumented) + the whole runtime start 26622 ms, which includes the test's DELIBERATE 4500 ms _slow_risk_initialisation delay (the test's subject; never remove or shorten it). Without that delay the runtime start is ~22.1 s, check_restored_runtime now 3389 ms. R.checked_restored came at +31.02 s, so start returned None at +30.01 s, before clock calibration, _stage_inputs, restore_startup_risk and configuration activation ran: their cost is unmeasured. Measured candidates in the runtime start: NativePaperRiskRepository ctor decode_root 3904 ms (decodes the restore bytes OUTSIDE a job scope; holds 2 of the 5 scoped full replays, longest 1876 ms; restore_native_risk/initialize_native_risk/check_restored_runtime already run inside the publish-job replay scope paper.owner.call(_in_job_scope(...)) in src/trader/sys/service/paper_financial_source.py); three graph.snapshot calls 1792/1773/1770 ms each re-decoding bytes every consumer decodes again; boot.flat_history 5935 ms (whole-history replay that verifies the store at its boundary; validating once at the boundary is legitimate, repeating it is not).

Your job:
1. ONE bounded native DIAG (--diagnostic, router-pytest --leg B, trader-test only, one job, only this test): instrument service preparation and every post-start step up to start's return (clock calibration, _stage_inputs, restore_startup_risk, configuration activation), plus the candidates above, with call counts and wall times; bounded output, no values. Run from a NEW detached frozen worktree (git worktree add --detach <sha> under your worktree's _wf/), then revert the DIAG commit.
2. Fix at the measured places (NO GUESSING: commit messages state the measured cause with numbers). Allowed direction (user decisions SIMPLIFY-SELF-TAMPER-FENCES-20261119 and LEGENDARY-HOME-ROUTER-20261120): validate authenticated data once at its boundary, decode once per job, reuse within the same synchronous job/same owner; drop repeated in-process re-checks of the same immutable state. Forbidden: weakening any assertion, guard, durable-write check, audit, financial validation, deadline, the 30 s observation or the test's 4500 ms delay; skipping authenticated bytes. Each fix gets a causal control (fails before, passes after) and one mutant commit (then reverted) run natively.
3. The socket leak: find which owner leaves the loopback sockets open when start fails (lesson 71: read the fd numbers in the leaking test, fix the leaking path, not the test that collected the warning) and make cleanup close them on every path.
4. Review nit from the previous fix (tests/unit/service/test_native_paper_operating_recovery.py around line 632, test_restored_runtime_final_join_runs_once_in_one_replay_job): raise the count AssertionError 'from failure' (or add the failure as a note) so the first start error is preserved, and do not let the monitoring window stay open after check_restored_runtime raises (clear it in a finally around that call or equivalent; remember sys.monitoring PY_UNWIND is global-only in Python 3.14).
5. Pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base eec762040c GREEN on the fixed head, then rerun natively from a new frozen worktree, one router-pytest --leg B job, non-diagnostic label NATIVE-PATH-<sha8>-B: the four path tests
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_created_only_o2_after_original_horizon_expires
  tests/unit/service/test_native_paper_operating_recovery.py::test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph
  tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database
  plus tests/unit/service/test_native_paper_operating_recovery.py::test_restored_runtime_final_join_runs_once_in_one_replay_job and your new controls.
Tools: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> [--diagnostic] router-pytest --leg B --label <LABEL> -- <node ids> (node ids and -k/-m/-x/-q/-v only). Never trader-vps. No host pytest on Windows; no Docker work (coordinator runs x86). Do not edit docs/HANDOFF.md. Weekly budget 92%: no repeated passed checks, no exploration beyond what the measurement needs.
`

phase('Measure and fix')
const work = await agent(BRIEF + `
Return the commits pushed (sha + one line), every receipt label with verdict and counts copied from the receipt JSON, the measured causes with numbers, the fixes, the fix commit shas, the head the final native run used, the result of each path test natively, frozen worktree paths, and what remains.`, {
  label: 'service-measure-fix', phase: 'Measure and fix', isolation: 'worktree',
  schema: {
    type: 'object',
    properties: {
      commits: { type: 'array', items: { type: 'string' } },
      receipts: { type: 'array', items: { type: 'string' } },
      measured_cause: { type: 'string' },
      fix: { type: 'string' },
      fix_commits: { type: 'array', items: { type: 'string' } },
      final_head: { type: 'string' },
      path_tests_native: { type: 'string' },
      frozen_worktrees: { type: 'array', items: { type: 'string' } },
      remaining: { type: 'string' },
    },
    required: ['commits', 'receipts', 'measured_cause', 'fix', 'fix_commits', 'final_head', 'path_tests_native', 'remaining'],
  },
})

if (!work || !work.fix_commits || work.fix_commits.length === 0) {
  log('No fix commit was produced; skipping review.')
  return { work, review: null }
}

phase('Review')
const review = await agent(`Independently review product/test fixes on origin/claude/p5-simplify-path-next (read-only: do not commit, push, run tests or touch the router). Fetch origin and read the diff of these commits: ${work.fix_commits.join(', ')} (and the controls they add). Stated measured cause: ${work.measured_cause}. Stated fix: ${work.fix}.
Check: (a) each change addresses its measured cause and nothing unrelated; (b) no assertion, guard, deadline, the 30 s start observation, the test's deliberate 4500 ms delay, durable-write check, audit or financial validation is weakened, and authenticated data is still validated once at its boundary; (c) reuse of decoded/validated objects cannot cross an owner, a job boundary after a foreign write or rollback, or outlive its owner; (d) the socket-leak fix closes the resources on every failure path without masking the original error; (e) each control would fail on the pre-fix code and pass after. Report concrete findings only, with file:line and a failure scenario; say clearly if none.`, {
  label: 'service-fix-review', phase: 'Review',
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
