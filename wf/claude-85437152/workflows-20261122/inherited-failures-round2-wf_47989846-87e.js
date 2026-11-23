export const meta = {
  name: 'inherited-failures-round2',
  description: 'Fix the next inherited-failure blockers in parallel: the settings policy-hash blocker and production settings preparation; and three test-hygiene items',
  phases: [
    { title: 'Fix', detail: 'two isolated agents on their own branches, x86 qualification with baselines' },
  ],
}

const COMMON = `
Context: Phase 5 P5 path line. claude/p5-simplify-path-next 4b5cf921a2 has the end-to-end PAPER path GREEN natively (NATIVE-PATH-4b5cf921-B). The x86 51-path selection (paths in C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/PRE-PATH-1048f75e-B.json under scope.required) has 101 INHERITED failures (baseline BASE-SEL51-eec76204-B identical); outputs PRE-PATH-1048f75e-B.stdout.txt and PRE-SETCLU2-f966c259-B.stdout.txt in that receipts folder. Read the HANDOFF entry 'TO CODEX: CLAUDE AT 98%' in C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md (items (1)-(6)) and the ledger entry of 2026-11-23 in docs/spec/mistakes-ledger.md first: they hold every measurement so far.
Work ONLY in your own isolated worktree; check out the branch named below from origin and push each finished commit to it (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO or another worktree; use git -C for frozen worktrees. The other agent works its own branch and files at the same time.
Rules: measure first (NO GUESSING); each fix commit message states its measured cause. Never weaken a product guard, deadline, refusal code or behaviour assertion; never filter warnings. Qualification on x86 only: pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base <your branch's starting sha> GREEN on a detached frozen worktree at your head (git worktree add --detach <sha> under your worktree's _wf/), then ONE leg C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> --delta-base=<starting sha> pytest --leg B --label <LABEL> -- <pre-gate affected paths> (list tests/unit/service/test_native_paper_entry_publication.py LAST unless it is fixed on your branch: it poisons later tests in-process). Compare the failed-id set with the inherited set to show what you fixed and that nothing is new. Bounded --diagnostic DIAG runs are allowed (one test, from a detached frozen worktree, DIAG commit reverted after). At most 1 Docker slot each; no router runs; no host pytest on Windows; do not edit docs/HANDOFF.md. The weekly budget is at 96% and the session stops at 98%: push each finished commit at once, keep exploration minimal, and return with what you have rather than run out.
Return: commits pushed (sha + one line), per item the measured cause and disposition, receipt labels with verdict and counts copied from the receipt JSON, how many inherited ids your branch now passes, final head, what remains.`

const SCHEMA = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    commits: { type: 'array', items: { type: 'string' } },
    dispositions: { type: 'array', items: { type: 'string' } },
    receipts: { type: 'array', items: { type: 'string' } },
    fixed_ids: { type: 'string' },
    final_head: { type: 'string' },
    remaining: { type: 'string' },
  },
  required: ['branch', 'commits', 'dispositions', 'receipts', 'fixed_ids', 'final_head', 'remaining'],
}

phase('Fix')
const results = await parallel([
  () => agent(COMMON + `
YOUR BRANCH: claude/p5-fix-settings-cluster (head 23a797556a; tree = f966c259ef, which moved the ACTIVE check after the setting's own READ). Items:
(1) The former ACTIVE_CONFIGURATION ids (~70: query_lifecycle, market_refresh, system_journal, economic_currentness, protection, primary_observed, primary_effect_receiver, paper_runtime diagnostic profile, ...) now stop at PAPER_SYSTEM_ORIGINAL_PARENT_OR_HORIZON_CHANGED in paper_order_records._system_stage (~line 1206): the P4 verdict's policy_hash differs from the setting read's decision_policy_hash(packet.policy, packet.aggregate) (DIAG-SYSSTAGE-6d7c2dc1-B), while the judge hashes decision_policy_hash(then_policy, _bound_scope(packet, snapshot)) (risk/engine.py ~1233); both sides come from b650ea97a2. Measure which part differs (policy content vs bound/unbound aggregate/states) with one bounded DIAG, then make the setting read compute the SAME hash the judge recorded, over the same inputs (bound scope, decision-time policy), at its cause; do not drop the comparison. Then requalify and report how far those ids get; if they reach another blocker, measure and fix it the same way while budget allows.
(2) Production NativePaperExecution._prepare_settings: intake.evaluate returns REJECTED (NTC EXCHANGE_INCONSISTENT, EXCHANGE_DEGRADED, NETWORK_DOWN, WITHDRAWAL_PERMISSION_DETECTED, AI_UNAVAILABLE, MALFORMED_AI_RESPONSE, RISK.CALC_FAILURE, LIQUIDITY_UNKNOWN, INSTRUMENT_UNMAPPED) so test_default_paper_execution::test_original_settings_preparation_uses_same_retained_intake_parent (and the ioc_expiry section of test_default_paper_full_path) fail with PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED. Measure the cause (candidate only: _prepare_settings lacks the retry_observation context and post-evaluate _observe_market that _submit gained in 20a5d1ac9d/c3b7ce5151) and fix it at its cause.`, { label: 'settings-round2', phase: 'Fix', isolation: 'worktree', schema: SCHEMA }),
  () => agent(COMMON + `
YOUR BRANCH: create claude/p5-fix-test-hygiene from origin/claude/p5-simplify-path-next 4b5cf921a2. Items (test files only unless a measurement proves a product defect):
(3) tests/unit/service/test_native_paper_economic_operation.py _actual_owners builds RiskCollector(venues={}) with _UnknownOperating and an engine that is not service-issued, so _collect_preview_packet falls back to RiskCollector.collect and _capture_native_paper (risk/inputs.py) refuses 'native PAPER source lacks configured venue read ports' (affects test_native_paper_system_settings::test_actual_setting_input_read_has_no_decision_or_physical_effect and ::test_actual_setting_input_read_refuses_donors_and_restores[alias, code, property]). Rewrite the fixture to the real composition contract (runtime_inputs gives the collector its venue ports; the order_records controlled chain passes VenueSources for BINANCE). Keep every assertion.
(4) tests/unit/service/test_native_paper_entry_publication.py (helper near line 195) sets a heap type's __new__ with type.__setattr__ and deletes it, after which NativePaperEntryPublication owner_type(...) raises TypeError object.__new__() in every later test of the process (92 errors in PRE-SETCLU-f966c259-B). Move that hostile control into a bounded fresh interpreter (the existing run_bounded helper, tests/unit/scaffold/test_hypothesis.py; require child exit, expected output and empty diagnostic stderr) with the same assertions, so it no longer leaks.
(6) tests/unit/service/test_native_paper_market_refresh.py: four observer tests (test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt, _call_cost_diagnostic, _copy_contributor_diagnostic, _stack_location_diagnostic) fail ValueError PAGE_ORIGINAL_CODE_UNKNOWN: the observer page_configuration (test_native_paper_order_records.py ~1382-1411) pins functions by absolute line numbers; fetch_klines, add_history and _SourceOperations._complete only moved (Code-equal), CandleStore._complete_source_series changed in wave A 2ce4f89a49 (fence lines removed), and absolute in-function line numbers are hard-coded. Make the observer locate each function by its current Code object (qualified name + code identity) and in-function events relative to the function, not by absolute file lines, so it follows moves; keep the behavioural assertions (fills once, OMS debt retained) exactly. If a diagnostic-only test's purpose is gone, say so with evidence instead of deleting it.`, { label: 'test-hygiene', phase: 'Fix', isolation: 'worktree', schema: SCHEMA }),
])
return results
