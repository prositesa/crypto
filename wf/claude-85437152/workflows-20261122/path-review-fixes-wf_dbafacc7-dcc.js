export const meta = {
  name: 'path-review-fixes',
  description: 'Apply the review findings on the native path fixes: startup-selection job-scope control, owner-scoped settings identity with a values-replacement control; native run of the controls and mutants',
  phases: [
    { title: 'Fix', detail: 'two controls, owner-scoped memo, mutants, native run' },
  ],
}

phase('Fix')
const work = await agent(`
Branch claude/p5-simplify-path-next, head 1048f75ed9 (its four end-to-end path tests are GREEN natively: NATIVE-PATH-1048f75e-B, 6 passed). Work ONLY in your own isolated worktree: fetch origin, check out a local branch tracking origin/claude/p5-simplify-path-next, push each finished commit there (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO or another worktree; use git -C for frozen worktrees. A coordinator x86 run is using a frozen worktree at 1048f75ed9; do not touch it.

An independent review of 4addba826b and c96b229e21 returned CHANGES_NEEDED with these findings; fix exactly them:
1. src/trader/sys/service/paper_financial_source.py:5001: READ-CENSUS-IN-JOB-SCOPE at the startup-selection site (_read_startup_mode runs its Writer read in _in_job_scope) has no control. Mutant d1b84a438a only reverted the operating site; the count control test_restored_runtime_final_join_runs_once_in_one_replay_job (tests/unit/service/test_native_paper_operating_recovery.py) calls restore_operating_risk directly and never goes through restore_startup_risk. Add a count control that drives the actual restore_startup_risk reopen and asserts the selector read row is in job scope with the same per-row counts (reuse the existing sys.monitoring counting helper in that file), and run a mutant that reverts line 5001 to await paper.owner.run(read) natively: it must turn the control RED.
2+3. src/trader/sys/service/paper_configuration.py (~lines 92-114), SETTINGS-IDENTITY-ONCE: the memo is a process-global module list of up to 4 Settings with strong references (crosses owners, outlives them; brain_admin.py states 'No process-global cache'), and its values-replacement guard (the 'mapping is settings.values' conjunct) has no control; it also assumes Settings.values is a read-only mapping (src/trader/config/settings.py declares Mapping, no enforcement). Replace the global memo with an owner-scoped one: the profile load (NativePaperProfileInputs / its compiled object) captures the Settings object, its values mapping and the identity once; check_current compares compiled.settings and compiled.settings.values by identity against that capture and reuses the captured identity only when both match AND type(values) is MappingProxyType; otherwise it recomputes exactly as before (PAPER_PROFILE_LOAD_LIFETIME_CHANGED on change). No module-level cache. Add a control that replaces values on the same Settings object (object.__setattr__ with a changed MappingProxyType) and expects the recompute/refusal, plus a mutant dropping the values-identity conjunct that turns it RED natively; keep test_settings_identity_runs_once_per_immutable_snapshot passing (one identity per immutable snapshot).
Rules: no weakening of any guard, refusal code, deadline or the 30 s start observation; commit messages state what the review found. Pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base 1048f75ed9 GREEN on a detached frozen worktree at your head (git worktree add --detach <sha> under your worktree's _wf/). Native runs only through C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> [--diagnostic] router-pytest --leg B --label <LABEL> -- <node ids>, trader-test, one job at a time, each from its own detached frozen worktree: each mutant (diagnostic) with only its control, then ONE qualifying run NATIVE-CTRL-<sha8>-B at the final head of: the two new controls, test_restored_runtime_final_join_runs_once_in_one_replay_job, test_settings_identity_runs_once_per_immutable_snapshot and tests/unit/service/test_native_paper_service.py::test_default_service_restores_actual_completed_not_sent_from_same_physical_database (the start must stay within its 30 s observation). No host pytest; no Docker; do not edit docs/HANDOFF.md. Weekly budget is at 94%: be brief, no exploration beyond these changes, no repeated passed checks.
Return the commits pushed (sha + one line), each receipt label with verdict and counts copied from the receipt JSON, the final head, and anything left.`, {
  label: 'review-fixes', phase: 'Fix', isolation: 'worktree',
  schema: {
    type: 'object',
    properties: {
      commits: { type: 'array', items: { type: 'string' } },
      receipts: { type: 'array', items: { type: 'string' } },
      final_head: { type: 'string' },
      remaining: { type: 'string' },
    },
    required: ['commits', 'receipts', 'final_head', 'remaining'],
  },
})
return work
