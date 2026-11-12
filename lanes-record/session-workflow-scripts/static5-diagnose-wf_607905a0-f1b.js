export const meta = {
  name: 'static5-diagnose',
  description: 'Measure the cause of five inherited PR142 static test failures and propose minimal fixes, then adversarially verify each',
  phases: [
    { title: 'Diagnose', detail: 'one read-only agent per failure: cause, original goal, minimal fix' },
    { title: 'Verify', detail: 'one skeptic per proposal: refute cause or fix' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-static5'
const FAIL = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/train7-20261107/static5-failures.json'
const COMMON = `You are diagnosing ONE failing static test in the git worktree ${WT} (branch claude/p6-static5 at PR142 head 42d81c91d, a Python 3.14 trading system; production runs on Linux arm64 router containers). READ ONLY: do not edit, create, stage or commit any file, do not run Docker, pytest, network or router commands, never open credential files. You MAY run git (log, show, blame, diff) and read files, and you MAY run small pure-Python AST/text analysis with C:/Python314/python.exe -I (no imports of the project). The full pytest failure lines (x86 full gate, deterministic, also fails on PR142 head cc4451e7e alone) are in ${FAIL} (JSON list, field id and lines).
Project rules that bind the fix (AGENTS.md section 4): measure the cause, never guess; never weaken an assertion, never skip a test, never add a blanket allowlist, network grant, secret-boundary relaxation or longer product budget; a genuine boundary change needs an exact closed rationale; the safe box (src/trader_safebox, tests/safebox, tests/invariants) is hash-pinned in src/trader_safebox/data/MANIFEST.toml (every changed safe-box file needs its sha256 row updated) and literal sha256 pins of changed files elsewhere must follow. Find the commit that introduced the failing input (git log -S / blame on PR142 history) and read its message and any plan text it cites (.cache/*-design/PLAN.md files exist in C:/Users/NSDAA/CRYPTO/.cache, readable) to learn the intent. State the test's original goal from its own docstring/comments. Propose the smallest fix that keeps both the product intent of the introducing commit and the test's original goal; give exact file paths, line numbers and the concrete change (old text -> new text). If two fixes are possible, compare them. List every MANIFEST row, literal pin and other test that the fix touches or that would also have to change.`

const CASES = [
  { key: 'boundary', id: 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock', hint: 'src/trader_safebox/gate/admission.py now imports the stdlib module array, which is not in the test\'s stdlib allow-list. Measure what array is used for and whether an allowed stdlib alternative already used in the safe box (bytes, memoryview, struct, int.from_bytes) gives identical behaviour, versus adding array to the allow-list with a closed rationale.' },
  { key: 'http_hosts', id: 'tests/safebox/gate/test_http.py::test_every_host_literal_of_the_safe_box_is_in_the_egress_table', hint: 'The scan reports item.com/turn.com in src/trader_safebox/attestd/answer.py, signin.co in attestd/protocol.py and charter.co in attestd/sbox_client.py. Find the exact source strings that the scanner reads as host literals (likely event names such as item.completed / turn.completed or identifiers), read the scanner regex, and decide whether these are real hosts or scanner false positives; if false positives, the fix must be the narrowest scanner correction that still catches every real host literal (show it does on the real ones), not an allowlist entry.' },
  { key: 'si5c_hosts', id: 'tests/safebox/gate/test_si5c_system.py::test_every_host_literal_of_the_safe_box_is_inside_the_allow_list', hint: 'The scan reports (signin.py, claude.ai). Measure how src/trader_safebox/attestd/signin.py uses claude.ai: a host the safe box connects to, or a value it only compares against (for example validating a sign-in URL host printed by a CLI). Read the SI5C allow-list and its stated meaning. Only a host the safe box actually contacts belongs in an egress allow-list; decide the correct fix (scanner scope for comparison-only literals, a separate validated-host table, or an allow-list row with closed rationale) and how test_http.py treats the same file.' },
  { key: 'prep_grok', id: 'tests/unit/brain/test_prep_grok.py::test_scope_adds_only_grok_and_the_exact_local_attestd_link', hint: 'tests/architecture/rules/scope_brain.py EARLY_BRAIN_GRANTS gained SCOPE-NET rows for src/trader/sys/service/brain_status_framing.py and brain_status_listener.py (imports socket). The test pins the exact tuple. Measure whether those grants are real (the modules really import socket and belong to the early-brain scope) and whether the right fix is to update the pinned tuple (keeping strict equality) or to move the rows; check other tests that pin the same tuple (for example tests/architecture/test_status_current_scope.py) for consistency.' },
  { key: 'router_test_image', id: 'tests/unit/scaffold/test_router_test_image.py::test_the_test_sshd_config_is_the_product_one_with_exactly_the_test_changes', hint: 'Only one failure line was captured: AssertionError: assert (AllowUsers, trader) in [(Port, 22), (HostKey, ...), ...]. Reproduce statically: read scripts/router_test_image.py (how the test-container sshd_config is derived from deploy/router/sshd_config) and the test, compute the parsed product directives at 42d81c91d versus main (e8fba51 is main\'s sshd_config, 2e7ad5d is PR142\'s), find what PR142 changed in sshd_config (AllowUsers line moved/changed, Match blocks, SSH maintenance) and why, and decide whether the builder or the test expectation must follow (the test container must stay the product config with exactly the test-only changes: root login allowed only in trader-test).' },
]

const DIAG = {
  type: 'object',
  properties: {
    test_id: { type: 'string' },
    measured_cause: { type: 'string', description: 'what exactly makes the test fail, with file:line evidence' },
    introducing_commit: { type: 'string' },
    introducing_intent: { type: 'string' },
    test_original_goal: { type: 'string' },
    options: { type: 'array', items: { type: 'object', properties: { fix: { type: 'string' }, boundary_change: { type: 'boolean' }, pros_cons: { type: 'string' } }, required: ['fix', 'boundary_change', 'pros_cons'] } },
    recommended_fix: { type: 'string', description: 'exact files, lines, old text -> new text' },
    files_changed: { type: 'array', items: { type: 'string' } },
    manifest_and_pins: { type: 'string', description: 'MANIFEST rows and literal pins that must follow, or none' },
    other_tests_to_run: { type: 'array', items: { type: 'string' } },
    confidence: { type: 'string', enum: ['measured', 'likely', 'uncertain'] },
    open_questions: { type: 'string' },
  },
  required: ['test_id', 'measured_cause', 'test_original_goal', 'options', 'recommended_fix', 'files_changed', 'manifest_and_pins', 'other_tests_to_run', 'confidence'],
}

const VERDICT = {
  type: 'object',
  properties: {
    cause_confirmed: { type: 'boolean' },
    fix_acceptable: { type: 'boolean' },
    problems: { type: 'array', items: { type: 'string' } },
    weakens_or_widens: { type: 'string', description: 'any assertion weakened, allowlist/network/secret widened, or none' },
    missed_impacts: { type: 'array', items: { type: 'string' } },
    corrected_fix: { type: 'string', description: 'the fix you would apply instead, or empty if the proposal is right' },
  },
  required: ['cause_confirmed', 'fix_acceptable', 'problems', 'weakens_or_widens', 'missed_impacts', 'corrected_fix'],
}

const results = await pipeline(
  CASES,
  c => agent(`${COMMON}\n\nFailing test: ${c.id}\nStarting point (verify, do not trust): ${c.hint}`, { label: `diagnose:${c.key}`, phase: 'Diagnose', schema: DIAG }),
  (d, c) => d ? agent(`${COMMON}\n\nYou are an independent skeptic. Another agent diagnosed ${c.id} and proposed a fix. Re-derive the cause yourself from the code and git history, then try to REFUTE the diagnosis and the fix: is the cause wrong or incomplete, does the fix weaken an assertion, widen an allowlist/network/secret boundary without a closed rationale, break the introducing commit's intent, miss a MANIFEST row/pin, or leave another test failing? Default to fix_acceptable=false when uncertain.\n\nProposal (JSON):\n${JSON.stringify(d)}`, { label: `verify:${c.key}`, phase: 'Verify', schema: VERDICT }).then(v => ({ key: c.key, diagnosis: d, verdict: v })) : null,
)
return results.filter(Boolean)
