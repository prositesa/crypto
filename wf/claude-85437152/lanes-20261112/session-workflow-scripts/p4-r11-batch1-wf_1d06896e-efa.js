export const meta = {
  name: 'p4-r11-batch1',
  description: 'Implement, review and fix R11 batch 1 (C2 lifecycle, C3 virtual book, C4 guard selection, H5 authority, AMD6 tripwire, determinism, AMD6 property) in the worktree',
  phases: [
    { title: 'Implement', detail: 'one engineer per file-disjoint slice' },
    { title: 'Review', detail: 'plan/correctness and test-strength reviewers per slice' },
    { title: 'Fix', detail: 'apply confirmed findings, re-run focused tests' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const CPLAN = `${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md`
const P4 = `${MAIN}/.cache/p4-design/PLAN.md`
const SLICES = `${WT}/.cache/claude-85437152/slices.json`

const RULES = `
WORKSPACE (strict):
- You work ONLY in the git worktree ${WT} (branch claude/project-status-remaining-dd262f, same commit as main). Edit files ONLY under that path. NEVER edit, create or delete anything under ${MAIN} outside the worktree path (that is the user's primary checkout; a Linux gate is running there). Reading files under ${MAIN}/.cache (plans) is fine.
- NEVER run git commit, stash, checkout, reset, restore, merge, rebase or push. NEVER run scripts/sync_state.py. NEVER run "linux_gate.py gate" (the whole gate is the lead's job). NEVER edit scripts/linux_ledger.json or scripts/linux_gate.py.
- Other engineers are editing OTHER files in this same worktree at the same time (file-disjoint slices). Edit only the files your slice owns (listed below). If you find you must change a file you do not own, do not edit it: stop and report exactly what change is needed. If a test or import outside your slice breaks, it is probably another engineer mid-edit: do not fix it, re-run later, and report it if it persists.
- No router, network, account, model, e-mail or LIVE action.

PROJECT LAWS (read them first): ${CPLAN} sections 2 and 3 (lines 44-91), ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, and the P4 plan lines your slice cites in ${P4}. Key ones: trader.risk imports trader_domain only; no host clock, uuid, random, numpy, socket or env in risk code (test_risk_static); exactly three property files in the phase; no change to accepted L0 decision arithmetic (risk_evaluate/risk_verify/risk_ceilings formulas) unless your slice explicitly requires an additive gate; no limit value or key class change; exact types and identity checks are the house style (read the neighbouring code and match its naming, comment density and idiom); a risk-reducing intent is never blocked. Every behaviour you add gets a test that would FAIL if the behaviour were removed.

COMMANDS (Windows iteration, from ${WT}):
- Tests: cd ${WT} && PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <test paths>
  (PYTHONPATH is required: without it the venv imports the main checkout's src, not yours.)
- Lint: ${MAIN}/.venv/Scripts/ruff.exe check <files> ; ${MAIN}/.venv/Scripts/ruff.exe format --check <files> (you may run "ruff format <your files>")
- Types: cd ${WT} && PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/mypy.exe --strict <your src and test files>
- Linux (authoritative focused run, x86_64 Python 3.14.8, queues for a free Docker slot, fine to wait): cd ${WT} && C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <test paths> -q
Before you finish: your focused tests green on Windows AND on Linux (one Linux run of your test files plus tests/architecture and tests/unit/risk), ruff check, ruff format --check and mypy --strict clean on every file you touched. Known Windows-only failures exist in the repo (CA/certificate related); Linux is authoritative.

REPORT exact numbers from the actual runs (passed/failed counts, command used). Never claim a result you did not observe.`

const REPORT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] },
    files_changed: { type: 'array', items: { type: 'string' } },
    tests_added: { type: 'array', items: { type: 'string' } },
    windows_result: { type: 'string' },
    linux_result: { type: 'string' },
    lint_types: { type: 'string' },
    deviations_from_plan: { type: 'string' },
    needs_other_files: { type: 'string' },
    mutations: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } } },
      required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } },
    open_issues: { type: 'string' },
  },
  required: ['status', 'files_changed', 'tests_added', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'],
}

const FINDINGS = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
      file: { type: 'string' }, line: { type: 'string' },
      problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'file', 'problem', 'evidence', 'fix'] } },
    verdict: { type: 'string' },
  },
  required: ['findings', 'verdict'],
}

const MUT_NOTE = 'Draft each mutation the plan lists for this slice as a mutations.json entry {id, edit, path, old, new, tests} where old is an EXACT unique substring of the final file and tests are pytest node paths that must fail with the mutation. Do not apply mutations in the shared tree.'

const S = [
  { id: 'P4-01', key: 'C2-lifecycle', owns: 'src/trader_domain/risk_reservations.py, src/trader/risk/reservations.py, src/trader/risk/memory_store.py, tests/unit/risk/test_reservations.py, tests/unit/risk/test_memory_store.py',
    spec: `R11-C2 reservation lifecycle on the stored ledger. Spec: ${CPLAN} lines 108-135 (and slice P4-01 in ${SLICES}). P4 refs 1133-1137, H5-03 1460-1462. ${MUT_NOTE}` },
  { id: 'P4-02', key: 'C3-virtual-book', owns: 'src/trader_domain/virtual_account.py, src/trader/risk/virtual_account.py, src/trader/risk/paper_guard.py, src/trader/admin/ctl/virtual_account.py (only if a constructor signature changes), tests/unit/risk/test_virtual_account.py, tests/unit/risk/test_paper_guard_source.py, tests/unit/ctl/test_native_guard_policy_binding.py, and any tests/unit/ctl/*virtual_account* test file',
    spec: `R11-C3 ephemeral virtual book that keeps working after its first decision, re-derived paper guard facts per root, and (per slice P4-02 in ${SLICES}) the offline CeilingView values taken from the risk.limits.* offline-copy keys instead of the constants near paper_guard.py:364-388 if that is a pure move with identical values. Spec: ${CPLAN} lines 136-177. src/trader/risk/memory_store.py is owned by another engineer in this batch: if the commit check you need lives there, implement through the existing seams in paper_guard.py or STOP and report the exact change needed. ${MUT_NOTE}` },
  { id: 'P4-03', key: 'C4-guard-selection', owns: 'src/trader/risk/inputs.py, tests/unit/risk/fakes.py, tests/unit/risk/test_engine_app.py, NEW tests/unit/risk/test_guard_selection.py',
    spec: `R11-C4 book-selected guard and ceiling sources, composed limit set, CLASS_VIOLATION at load, AuthoritySource, StaticGuard test double, and the pinned OFFLINE guard selection labelled 'guard facts: OFFLINE (dry run)'. Spec: ${CPLAN} lines 178-215 and slice P4-03 in ${SLICES}. P4 refs 1611, 1686-1694, 1732, 1766, 1773-1777, 1791. Before relying on L0 behaviour when limits are None, check it (unknown in the plan section 7). The virtual guard of non-LIVE books is being reworked by another engineer (paper_guard.py, slice P4-02): take it as an injected parameter, do not edit paper_guard.py. ${MUT_NOTE}` },
  { id: 'P4-04', key: 'H5-authority', owns: 'src/trader_domain/risk_intent.py, src/trader_domain/risk_inputs.py, src/trader_domain/risk_evaluate.py, src/trader_domain/risk_verify.py, tests/unit/risk/test_intent_schema.py, tests/unit/risk/test_r9_contracts.py, tests/unit/risk/test_verify_independence.py',
    spec: `Chunk-B residual H-5 authority half (decision D5): append AuthorityKind.LAB_ASSUMED_ARMED and an authority_admissible(book, kind) next to liquidity_input_admissible (risk_inputs.py:~1517), called from the L0 entry gate and re-checked independently in risk_verify. LAB_ASSUMED_ARMED is admissible only on BACKTEST/SIMULATION; on PAPER/LIVE an entry gets RISK.NO_BRAIN_AUTHORITY; reductions unaffected. All existing R9/R10 goldens must stay byte-unchanged (run tests/unit/risk fully). guard_wire.AuthorityKind (trader_safebox) is a separate enum: do not touch. Spec: slice P4-04 in ${SLICES}; P4 refs 1573 (H-1/H-5), 1560, 1691; also read ${MAIN}/.cache/p12-design/PLAN.md around line 580 if present. Mutation 'assumed authority on PAPER' must be drafted. ${MUT_NOTE}` },
  { id: 'P4-05', key: 'AMD6-tripwire', owns: 'NEW tests/architecture/test_working_limits_writers.py',
    spec: `AMD6 tripwire (slice P4-05 in ${SLICES}; P4 ref 1609-1620): an AST scan proving that only src/trader_domain/risk_state.py constructs WorkingLimits or assigns RiskState.working (resets and step.lower); no src/trader module and no AI tool writes them; a seeded violation (an in-memory source string) is caught; an explicit allow-list with a comment that the future learning-governance writer needs a named row. Look at the existing architecture tests (tests/architecture/) for the house style of AST scans and seeded violations.` },
  { id: 'P4-06', key: 'determinism', owns: 'NEW tests/unit/risk/test_determinism.py',
    spec: `R10 debt test_determinism.py (slice P4-06 in ${SLICES}; needed by R14 ARM64_SPOT_TESTS and H2; also read ${MAIN}/.cache/p4-impl/R10/determinism-design.md if present). The same intent and inputs give byte-identical verdict, RiskCheckRecord and hashes across repeated runs, across shuffled set/dict insertion order and across two PYTHONHASHSEED subprocesses (subprocess with sys.executable -I, must work on Linux and Windows); pin the SHA-256 of one golden verdict and record for the arm64 comparison. Reuse fixtures from existing golden tests (tests/unit/risk/test_risk_math_golden.py, support modules). NOTE: another engineer is adding an authority gate to risk_evaluate (P4-04) that must keep goldens byte-unchanged; pick a MANUAL-origin golden so your pinned hash is independent of it.` },
  { id: 'P4-07', key: 'AMD6-property', owns: 'tests/unit/risk/test_engine_limit_properties.py (property file 2; keep generators in-file or in tests/unit/risk/strategies.py ONLY if you add new functions there without changing existing ones)',
    spec: `AMD6/7 property (slice P4-07 in ${SLICES}; P4 refs 1609-1631): a Hypothesis property over arbitrary RiskState.working including values above the ceiling: every APPROVED quantity respects min(working, guard step, ceiling). Today P1 never varies state.working (test_engine_limit_properties.py:21-76). Write the oracle independently (Fraction arithmetic), never calling engine helpers for the expected bound. Keep the default Hypothesis profile of the file. Still exactly three property files.` },
]

const results = await pipeline(
  S,
  s => agent(`You are the engineer for slice ${s.id} (${s.key}) of Phase 4 R11 in the crypto trader project.\n${RULES}\n\nYOUR SLICE: ${s.spec}\nFILES YOU OWN: ${s.owns}\n\nImplement it completely, with tests, then report.`, { label: `impl:${s.key}`, phase: 'Implement', schema: REPORT }),
  (impl, s) => impl ? parallel([
    () => agent(`You are an independent REVIEWER (lens: plan conformance and correctness) for slice ${s.id} (${s.key}) in ${WT}. READ-ONLY: do not edit any file, do not run git write commands. Inspect the change with: cd ${WT} && git diff -- <files> and git status --porcelain (new files are untracked; read them). Files owned by the slice: ${s.owns}. Slice spec: ${s.spec}\nProject laws: ${CPLAN} sections 2-3 (lines 44-91), ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, cited lines of ${P4}.\nThe engineer reported: ${JSON.stringify(impl)}\nFind real defects: plan requirements not met, must-NOT rules broken, wrong behaviour at boundaries, a risk-reducing intent that could be blocked, host-time/uuid/random use, accepted L0 arithmetic changed, exact-type/identity fences weakened, existing test assertions weakened or deleted without an equal-strength replacement, files edited outside the owned list. You may run the focused tests on Windows (PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ...). Report only findings you can support with file:line evidence; no style nits.`, { label: `review-plan:${s.key}`, phase: 'Review', schema: FINDINGS }),
    () => agent(`You are an independent REVIEWER (lens: test strength) for slice ${s.id} (${s.key}) in ${WT}. Do not edit tracked files EXCEPT for the short mutation experiments described here. Inspect the change: cd ${WT} && git diff -- <files>; git status --porcelain (read new files). Files owned by the slice: ${s.owns}. Slice spec: ${s.spec}\nThe engineer reported: ${JSON.stringify(impl)}\nFor each behaviour the spec requires and each mutation it lists or the engineer drafted, decide whether some test FAILS when that behaviour is removed. For up to 6 of the most important ones you may verify empirically: copy the exact original bytes of ONE owned src file to ${WT}/.cache/claude-85437152/mutbak/<name>, apply the one-line mutation with a precise replacement, run only the relevant focused tests on Windows (PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ...), then restore the file from the backup IMMEDIATELY and confirm with a sha256 comparison that it is byte-identical. Never leave a file mutated; never mutate a file the slice does not own. Report surviving mutants and missing tests as findings with the concrete test that should be added.`, { label: `review-tests:${s.key}`, phase: 'Review', schema: FINDINGS }),
  ]).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null,
  (r, s) => {
    if (!r) return null
    const all = r.reviews.flatMap(x => x.findings || [])
    if (!all.length) return { slice: s.id, key: s.key, impl: r.impl, reviews: r.reviews, fix: null }
    return agent(`You are the engineer for slice ${s.id} (${s.key}) again.\n${RULES}\n\nYOUR SLICE: ${s.spec}\nFILES YOU OWN: ${s.owns}\n\nTwo independent reviewers reported the findings below. For each: verify it against the code yourself; fix it if it is real (add or strengthen the test that proves the fix); if it is wrong, say why with evidence. Before finishing, confirm with cd ${WT} && git status --porcelain and sha256 checks that no reviewer left a mutated file (compare against ${WT}/.cache/claude-85437152/mutbak if files exist there; if a file there differs from the current file AND git diff shows an unexplained one-line mutation, restore it). Then re-run Windows and Linux focused tests, ruff and mypy as before and report.\n\nFINDINGS:\n${JSON.stringify(all)}`, { label: `fix:${s.key}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } })
      .then(fix => ({ slice: s.id, key: s.key, impl: r.impl, reviews: r.reviews, fix }))
  },
)
return results
