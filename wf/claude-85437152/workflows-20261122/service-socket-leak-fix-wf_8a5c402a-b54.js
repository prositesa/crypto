export const meta = {
  name: 'service-socket-leak-fix',
  description: 'Find and fix the loopback socket left open by the default-service restore test (reproducible alone), then qualify the path tests and controls natively',
  phases: [
    { title: 'Fix', detail: 'measure the owner of the unclosed socket, fix under its owner, native qualifying run' },
  ],
}

phase('Fix')
const work = await agent(`
Branch claude/p5-simplify-path-next, head f2ed7f20fa. Work ONLY in your own isolated worktree: fetch origin, check out a local branch tracking origin/claude/p5-simplify-path-next, push each finished commit there (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO or another worktree; use git -C for frozen worktrees. A coordinator x86 run is using frozen worktree .claude/worktrees/wf_14d4a450-994-1/_wf/final-1048f75e; do not touch it.

Problem (receipts in C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/): tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database passes its body natively but leaves ONE loopback client socket and its asyncio _SelectorSocketTransport unclosed. It reproduces deterministically when the test runs ALONE on trader-test: DIAG-SVCALONE-1048f75e-B (base 1048f75ed9) and DIAG-SVCALONE-f2ed7f20-B both end RED with 'ResourceWarning: unclosed <socket.socket fd=37 ... laddr 127.0.0.1:... raddr 127.0.0.1:...>' plus 'unclosed transport <_SelectorSocketTransport fd=37>' caught at session end; in the combined run NATIVE-CTRL-f2ed7f20-B the same leak (fd 43) failed the test via a pytest unraisable ExceptionGroup. Earlier DIAG-LEAK2-7a51ee88-B tied such transports to anyio connect_tcp's try_connect task (an httpx REST connect) garbage-collected without connection_lost; DIAG commit b5d1f89437 (reverted by 9bcccd50a2) recorded the parent request chain and birth time of each anyio connect transport: reuse it.
1. ONE bounded native DIAG (--diagnostic, trader-test, router-pytest --leg B, only this test, from a detached frozen worktree): name the exact owner of the leaked client connection (which product or fixture object created it: which httpx client / transport / stream session, which request, created during which phase: first start, restart, service.start, close) and why its close path does not run (owner never closed, close skipped on a path, connection opened after close, task cancelled before its finally). Bounded output, no values or secrets. Revert the DIAG commit.
2. Fix under the real owner (product code if the product leaks; the test fixture if the fixture owns it). Close on every path without masking the original error; never suppress or filter the ResourceWarning, never add gc.collect() to hide it, never weaken a deadline or guard. The commit message states the measured owner and cause. Add a causal control if feasible (the run-alone test is itself the causal check: RED before, GREEN after).
3. Pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base f2ed7f20fa GREEN on a detached frozen worktree at your head. Then natively, from a new detached frozen worktree at your head: (a) the service test ALONE (diagnostic label DIAG-SVCALONE-<sha8>-B) must be GREEN with no strict finding; (b) ONE qualifying run NATIVE-PATH-<sha8>-B of:
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation
  tests/unit/service/test_native_paper_order_records.py::test_actual_manual_created_only_o2_after_original_horizon_expires
  tests/unit/service/test_native_paper_operating_recovery.py::test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph
  tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database
  tests/unit/service/test_native_paper_operating_recovery.py::test_restored_runtime_final_join_runs_once_in_one_replay_job
  tests/unit/service/test_native_paper_operating_recovery.py::test_restored_startup_selector_read_runs_in_one_replay_job
  tests/unit/service/test_paper_profiles.py::test_settings_identity_runs_once_per_immutable_snapshot
  tests/unit/service/test_paper_profiles.py::test_settings_values_replacement_recomputes_loan_identity
  (check the exact file of each control with git grep first; node ids must exist).
Tools: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> [--diagnostic] router-pytest --leg B --label <LABEL> -- <node ids> (node ids and -k/-m/-x/-q/-v only), one native job at a time, never trader-vps. No host pytest; no Docker; do not edit docs/HANDOFF.md. The weekly budget is at 95%: be brief and exact, no exploration beyond the leak.
Return the commits pushed (sha + one line), each receipt label with verdict and counts copied from the receipt JSON, the measured owner and cause, the final head, and anything left.`, {
  label: 'socket-leak-fix', phase: 'Fix', isolation: 'worktree',
  schema: {
    type: 'object',
    properties: {
      commits: { type: 'array', items: { type: 'string' } },
      receipts: { type: 'array', items: { type: 'string' } },
      owner_and_cause: { type: 'string' },
      final_head: { type: 'string' },
      remaining: { type: 'string' },
    },
    required: ['commits', 'receipts', 'owner_and_cause', 'final_head', 'remaining'],
  },
})
return work
