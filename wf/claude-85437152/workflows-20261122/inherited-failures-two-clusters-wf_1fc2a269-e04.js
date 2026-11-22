export const meta = {
  name: 'inherited-failures-two-clusters',
  description: 'Fix two clusters of the 101 inherited x86 failures on the P5 path line in parallel: settings/venue-read setup errors, and donor tests of already-removed fences',
  phases: [
    { title: 'Clusters', detail: 'one agent per cluster, own branch, x86 focused qualification' },
  ],
}

const COMMON = `
Context: branch claude/p5-simplify-path-next, head 4b5cf921a2 (the end-to-end PAPER path is GREEN natively: NATIVE-PATH-4b5cf921-B). The x86 leg PRE-PATH-1048f75e-B (51 pre-gate affected paths at 1048f75ed9) has 101 failures that are ALL inherited: baseline BASE-SEL51-eec76204-B at eec762040c has the same set (102 failed; 0 new at the head). Full outputs: C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/PRE-PATH-1048f75e-B.stdout.txt and BASE-SEL51-eec76204-B.stdout.txt. The path line sits on the integration carrier claude/p5-integration c0025ed99b (merge-base); the simplification wave A (claude/p5-simplify f7d610dc6f) removed many self-tamper fences under user decision SIMPLIFY-SELF-TAMPER-FENCES-20261119 (docs/spec/readme-answers.md; also LEGENDARY-HOME-ROUTER-20261120).
Work ONLY in your own isolated worktree. Create your branch (named below) from origin/claude/p5-simplify-path-next 4b5cf921a2 and push it (ordinary push, never force). Never cd into C:/Users/NSDAA/CRYPTO or another worktree; use git -C for frozen worktrees. Another agent works the other cluster on its own branch at the same time; stay inside your cluster's files.
Rules: measure first (NO GUESSING): for each failure find the introducing commit (git log -S / git log -- <file> over c0025ed99b..4b5cf921a2, and whether it already fails at c0025ed99b) and the actual cause; commit messages state it. Never weaken a product guard, deadline, refusal code or a behaviour assertion to make a test pass. Qualification on x86 only: pre-gate C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <frozen W> --base 4b5cf921a2 GREEN on a detached frozen worktree at your head (git worktree add --detach <sha> under your worktree's _wf/), then ONE leg C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py <W> <LABEL> --delta-base=4b5cf921a2 pytest --leg B --label <LABEL> -- <every path the pre-gate prints as affected> (at most 1 Docker slot; check docker info first). A small diagnostic baseline of only your failing ids at c0025ed99b or 4b5cf921a2 is allowed with --diagnostic. No router runs, no host pytest on Windows, do not edit docs/HANDOFF.md. The weekly budget is at 95% and the session hands over at 98%: push each finished commit immediately, keep exploration minimal, and return early with what you have rather than run out.
Return: commits pushed (sha + one line), per failure id group the measured cause and disposition, receipt labels with verdict and counts copied from the receipt JSON, final head, what remains.`

const SCHEMA = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    commits: { type: 'array', items: { type: 'string' } },
    dispositions: { type: 'array', items: { type: 'string' } },
    receipts: { type: 'array', items: { type: 'string' } },
    final_head: { type: 'string' },
    remaining: { type: 'string' },
  },
  required: ['branch', 'commits', 'dispositions', 'receipts', 'final_head', 'remaining'],
}

phase('Clusters')
const results = await parallel([
  () => agent(COMMON + `
YOUR CLUSTER (branch claude/p5-fix-settings-cluster): the failures whose error is NativePaperPlanUnavailableError PAPER_SETTINGS_ACTIVE_CONFIGURATION_REQUIRED, PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED, or trader.risk.inputs.CollectorUnavailable 'native PAPER source lacks configured venue read ports' (seen in test_native_paper_market_refresh, test_native_paper_query_lifecycle, test_native_paper_system_settings, test_native_paper_economic_currentness, test_default_paper_execution, test_paper_primary_effect_index and others; grep the stdout for those three strings to get the exact ids). Find whether one shared setup path (settings activation / latest P4 / venue read ports wiring in fixtures or product composition) regressed, fix it at its cause (product if the product composition lost a step; fixture if the fixture no longer follows the real composition contract), and requalify those ids.`, { label: 'settings-cluster', phase: 'Clusters', isolation: 'worktree', schema: SCHEMA }),
  () => agent(COMMON + `
YOUR CLUSTER (branch claude/p5-retire-donors): donor/replacement tests whose subject is a self-tamper fence that wave A already REMOVED: tests/unit/service/test_native_paper_service.py::test_defining_provider_changes_refuse_before_binding_and_restore_original_owner (20 parametrized cases) and the donor/replacement/counterfeit tests in test_native_paper_system_journal.py, test_native_paper_system_settings.py, test_native_paper_protection.py and test_native_paper_service.py among the 101 (names with refuse_before_binding, donor, counterfeit, descriptor_before_getter, supplier_replacement, joint_accessor_tuple_and_callee_donation, before_first_consumer, refuses_before_consumer_import), plus the ValueError PAGE_ORIGINAL_CODE_UNKNOWN cases (frozen code-line observer pins). For EACH test: prove from the source that the guarded fence was removed by a wave-A commit (cite sha), and that the test checks only that in-process self-tamper defence (not a real financial/durable/race/external-data guard). Only then retire it in a commit that cites the removing commit and SIMPLIFY-SELF-TAMPER-FENCES-20261119; if a test also carries a genuine behaviour assertion, keep that assertion as a plain behaviour test. If the fence still exists or the test protects something real, do NOT retire it: report it as a real failure with its measured cause. PAGE_ORIGINAL_CODE_UNKNOWN: repair the pins only if the pinned function is unchanged and only moved (compile and compare Code objects), else report.`, { label: 'retire-donors', phase: 'Clusters', isolation: 'worktree', schema: SCHEMA }),
])
return results
