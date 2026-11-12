export const meta = {
  name: 'p4-r11-batch1-integrate',
  description: 'Apply the C3 equal-strength test replacements in other-owner ctl/risk tests, run the full affected Linux selection, independent review',
  phases: [
    { title: 'Integrate', detail: 'four test files, Linux run' },
    { title: 'Review', detail: 'equal-strength check of replaced assertions' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const NOTE = `${MAIN}/AppData`
const C3 = 'C:/Users/NSDAA/AppData/Local/Temp/claude/C--Users-NSDAA-CRYPTO--claude-worktrees-project-status-remaining-dd262f/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/c3.txt'
const RULES = `Work ONLY inside the git worktree ${WT}. Never edit anything under ${MAIN} outside that path. Never run git commit/stash/checkout/reset/restore/merge/push, never run sync_state.py, never run "linux_gate.py gate", never edit scripts/linux_ledger.json or scripts/linux_gate.py. Windows tests: cd ${WT} && PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <paths>. Linux (authoritative): cd ${WT} && C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider. Lint: ${MAIN}/.venv/Scripts/ruff.exe check/format --check <files>; types: PYTHONPATH as above, ${MAIN}/.venv/Scripts/mypy.exe --strict <files>. Report exact observed numbers only.`

phase('Integrate')
const integ = await agent(`You are the integration engineer for R11 batch 1 in the crypto trader project. ${RULES}

Context: batch 1 changed src under ${WT} (uncommitted). Slice C3 (virtual book, decision D3: an ephemeral account read is stamped with the owned clock's current exchange-corrected time; paper guard facts are re-derived per root) makes some EXISTING tests in files it did not own fail. Its engineer specified exact equal-strength replacements; read them in ${C3} section "### needs_other_files" items 1-4. Apply exactly those to:
1. tests/unit/risk/test_owned_account_source.py (test_duplicate_and_historical_reads_do_not_reseed_renew_or_collect_clock, ~:363)
2. tests/unit/ctl/test_paper_guard_wiring.py (~:238, ~:430-446, ~:874-888)
3. tests/unit/ctl/test_stage_a_wiring.py (~:398-480)
4. tests/unit/ctl/test_native_risk_policy_binding.py::_bound_case (~:114-125)
Only these four files may change. Keep every anti-forgery purpose; never delete an assertion without an equal-strength replacement; add a one-line comment where an assertion's meaning changes saying it follows D3 (R11-C3).
Then run on Linux the full affected selection: tests/unit/risk tests/unit/ctl tests/architecture tests/unit/config . Expected known failure only: tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries (listed in scripts/linux_ledger.json). If anything else fails, diagnose: if it is in one of your four files fix it; if it is in a batch-1 src file or test, report it precisely (file:line, failing assertion, likely cause) without editing.
Also list (do not delete) every untracked file or directory at the worktree root that is not source (tmp*, pytest-of-*), with its size and mtime, and say whether anything in the repo creates them (grep for mkdtemp/NamedTemporaryFile/tempfile use with dir=Path.cwd() or dir='.' in tests and src).`, { label: 'integrate', phase: 'Integrate', schema: {
  type: 'object', properties: {
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, files_changed: { type: 'array', items: { type: 'string' } },
    linux_result: { type: 'string' }, windows_result: { type: 'string' }, lint_types: { type: 'string' },
    other_failures: { type: 'string' }, junk_files: { type: 'string' }, notes: { type: 'string' } },
  required: ['status', 'files_changed', 'linux_result', 'other_failures', 'junk_files', 'notes'] } })

phase('Review')
const review = await agent(`Independent READ-ONLY reviewer (do not edit files). In ${WT}, inspect: git diff -- tests/unit/risk/test_owned_account_source.py tests/unit/ctl/test_paper_guard_wiring.py tests/unit/ctl/test_stage_a_wiring.py tests/unit/ctl/test_native_risk_policy_binding.py. The intended replacements are in ${C3} ("### needs_other_files" 1-4); the behaviour change that motivates them is decision D3 of ${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md lines 136-177 (R11-C3). For each removed or changed assertion, decide whether the replacement is of equal strength (it would still catch the forgery/regression the old assertion caught, adapted to D3) or weaker. Also check no other test in those files was weakened. The integrator reported: ${JSON.stringify(integ)}. Report findings with file:line evidence.`, { label: 'review-integration', phase: 'Review', schema: {
  type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] } })
return { integ, review }
