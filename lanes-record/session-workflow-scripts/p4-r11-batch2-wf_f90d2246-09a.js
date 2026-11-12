export const meta = {
  name: 'p4-r11-batch2',
  description: 'R11 batch 2: F1 cash epoch, C5 collector (+D11/D12), P9 fence property, AMD3 authority properties, R13; then C6 wiring+K8; then C7 evaluate',
  phases: [
    { title: 'Implement', detail: 'engineer per slice, dependency ordered' },
    { title: 'Review', detail: 'plan/correctness + test-strength reviewers' },
    { title: 'Fix', detail: 'apply confirmed findings' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const WTW = 'C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const CPLAN = `${MAIN}/.cache/p4-impl/R11/claude-completion-20261022/PLAN.md`
const P4 = `${MAIN}/.cache/p4-design/PLAN.md`
const SLICES = `${WT}/.cache/claude-85437152/slices.json`
const B1 = `${WT}/.cache/claude-85437152/batch1`

const RULES = `
WORKSPACE (strict):
- Work ONLY in the git worktree ${WT} (branch claude/project-status-remaining-dd262f). Edit files ONLY under that path; never under ${MAIN} outside it. Reading ${MAIN}/.cache plans is fine.
- NEVER run git commit, stash, checkout, reset, restore, merge, rebase or push; never sync_state.py; never "linux_gate.py gate"; never edit scripts/linux_ledger.json or scripts/linux_gate.py. A whole gate of the previous commit is running from a snapshot; your edits do not affect it.
- Other engineers edit OTHER files in this worktree at the same time. Edit only the files your slice owns. If you must change a file you do not own, stop and report the exact change. A failure in a file you do not own is probably another engineer mid-edit: re-run later, report if it persists.
- No router, network, account, model, e-mail or LIVE action.

STATE: R11 batch 1 is committed at 01bfee03 (C2 lifecycle with L0 revoke/Revoke; C3 virtual book with owned-clock account reads and per-root paper guard facts; C4 select_guard/assemble_limits/StaticGuard/VirtualGuardSource; H-5 LAB_ASSUMED_ARMED; AMD6 tripwire; test_determinism.py; AMD6 property). Batch 1 reports with open items: ${B1}/*.json. HANDOFF "Now": ${WT}/docs/HANDOFF.md (first entries). Do not redo batch 1 work; build on it.

PROJECT LAWS: ${CPLAN} sections 2-3 (lines 44-91), ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, and the P4 plan lines your slice cites (${P4}). trader.risk imports trader_domain only; no host clock/uuid/random/numpy/socket/env in risk code; exactly three property files in the phase; no change to accepted L0 decision arithmetic unless your slice says so; exact types and identity checks are house style (match neighbouring code, its naming and comment density); a risk-reducing intent is never blocked. Every behaviour gets a test that FAILS if the behaviour is removed.

COMMANDS (from ${WT}):
- Windows tests: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<your-slice-id> <paths>
- Lint: ${MAIN}/.venv/Scripts/ruff.exe check <files>; ruff.exe format <your files>; format --check
- Types: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/mypy.exe --strict <your files>
- Linux (authoritative; ONE Docker slot is free while the gate runs, so keep Linux runs focused on your own test files until the end): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider
Before finishing: focused tests green on Windows (where they can run; ctl tests need Linux) and Linux, then ONE broader Linux run of tests/unit/risk tests/architecture (plus tests/unit/ctl or tests/unit/config if you touched them); ruff and mypy --strict clean on touched files. Known ledger failures (ignore): tests/architecture/test_process_boundaries.py pywin32 IMP-3; ctl collect errors test_entry.py/test_key_model_wiring.py/test_market_entry.py (pywintypes); test_real_wiring.py skip.
MUTATIONS: draft each mutation your slice's plan lists (plus your own for key behaviours) as {id, edit, path, old, new, tests} with old an EXACT unique substring; verify them only on a scratch COPY of src (never the shared tree), e.g. copy src to ${WT}/.cache/claude-85437152/mut/<slice>/src and run Windows pytest with PYTHONPATH pointed at the copy.
REPORT exact observed numbers only.`

const REPORT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] },
    files_changed: { type: 'array', items: { type: 'string' } },
    tests_added: { type: 'array', items: { type: 'string' } },
    windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' },
    deviations_from_plan: { type: 'string' }, needs_other_files: { type: 'string' },
    mutations: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, edit: { type: 'string' }, path: { type: 'string' }, old: { type: 'string' }, new: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } }, verified: { type: 'string' } },
      required: ['id', 'edit', 'path', 'old', 'new', 'tests'] } },
    open_issues: { type: 'string' },
  },
  required: ['status', 'files_changed', 'tests_added', 'windows_result', 'linux_result', 'lint_types', 'deviations_from_plan', 'open_issues'],
}
const FINDINGS = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, line: { type: 'string' },
      problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'file', 'problem', 'evidence', 'fix'] } },
    verdict: { type: 'string' },
  },
  required: ['findings', 'verdict'],
}

function runSlice(s) {
  return agent(`You are the engineer for slice ${s.id} (${s.key}) of Phase 4 in the crypto trader project.\n${RULES}\n\nYOUR SLICE: ${s.spec}\nFILES YOU OWN: ${s.owns}\n\nImplement it completely with tests, then report.`, { label: `impl:${s.key}`, phase: 'Implement', schema: REPORT })
    .then(impl => impl ? parallel([
      () => agent(`Independent REVIEWER (lens: plan conformance and correctness) for slice ${s.id} (${s.key}) in ${WT}. READ-ONLY: no edits, no git writes. Inspect: cd ${WT} && git diff -- <files>; git status --porcelain (read new files). Owned files: ${s.owns}. Spec: ${s.spec}\nLaws: ${CPLAN} sections 2-3, ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, cited lines of ${P4}.\nEngineer's report: ${JSON.stringify(impl)}\nFind real defects with file:line evidence: unmet plan requirements, must-NOT violations, boundary errors, a reduction that could be blocked, host time/uuid/random, accepted L0 arithmetic changed, identity fences weakened, assertions weakened without equal replacement, edits outside owned files. You may run focused Windows tests (PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/rv-${s.key} ...). No style nits.`, { label: `review-plan:${s.key}`, phase: 'Review', schema: FINDINGS }),
      () => agent(`Independent REVIEWER (lens: test strength) for slice ${s.id} (${s.key}) in ${WT}. Do NOT edit the shared tree. Inspect: cd ${WT} && git diff -- <files>; git status --porcelain. Owned files: ${s.owns}. Spec: ${s.spec}\nEngineer's report: ${JSON.stringify(impl)}\nFor each required behaviour and each listed/drafted mutation decide whether a test FAILS when it is removed. Verify up to 8 of the most important ones empirically ONLY on a scratch copy: copy ${WT}/src to ${WT}/.cache/claude-85437152/mut/rv-${s.key}/src, mutate the copy, run the relevant tests with PYTHONPATH pointed at the copy's src (Windows) — never mutate the shared tree. Report surviving mutants and missing tests as findings with the concrete test to add.`, { label: `review-tests:${s.key}`, phase: 'Review', schema: FINDINGS }),
    ]).then(rv => ({ impl, reviews: rv.filter(Boolean) })) : null)
    .then(r => {
      if (!r) return { slice: s.id, key: s.key, impl: null }
      const all = r.reviews.flatMap(x => x.findings || [])
      if (!all.length) return { slice: s.id, key: s.key, impl: r.impl, reviews: r.reviews, fix: null }
      return agent(`You are the engineer for slice ${s.id} (${s.key}) again.\n${RULES}\n\nYOUR SLICE: ${s.spec}\nFILES YOU OWN: ${s.owns}\n\nTwo independent reviewers reported the findings below. Verify each against the code; fix real ones (with the test that proves the fix); rebut wrong ones with evidence. Re-run Windows and Linux focused tests, then the broader Linux run, ruff, mypy, and report.\n\nFINDINGS:\n${JSON.stringify(all)}`, { label: `fix:${s.key}`, phase: 'Fix', schema: { ...REPORT, properties: { ...REPORT.properties, findings_resolution: { type: 'string' } } } })
        .then(fix => ({ slice: s.id, key: s.key, impl: r.impl, reviews: r.reviews, fix }))
    })
}

const F1 = { id: 'B2-F1', key: 'F1-cash-epoch', owns: 'src/trader/risk/memory_store.py, src/trader/risk/cash.py, tests/unit/risk/test_memory_store.py, tests/unit/risk/test_cash_memory.py, tests/unit/risk/test_cash_pool_cost.py, tests/unit/risk/test_cash_requirement.py, tests/unit/risk/test_cash_verifier_cost.py, and the ONE existing test that pins the gap (find test_a_second_entry_on_its_own_fresh_read_is_refused_by_the_one_cash_epoch; you may flip it in its file, touching nothing else there)',
  spec: `Batch-1 open item F1 (read ${B1}/P4-02-C3-virtual-book.json fix.open_issues and findings_resolution F1). The cash rule binds every positive hold to ONE financial epoch (memory_store.py ~1011; projection cash.py:160-171 from accounts, markets, fees, brackets, book_terms, release). With D3 every account read and every fresh market read is a new epoch, so a second ENTRY decided on its own later read is refused SOURCE_CHANGED while the first hold is positive. RK-T06 (20 concurrent entries, each on its own read under the per-book lock) needs the book to keep working across reads. Implement option (a): when a new decision's epoch differs, re-derive every retained hold under the NEW epoch's inputs and keep max(original, recomputed) per hold (never lower a hold; a hold whose re-derivation fails — missing price, fee, bracket — keeps the decision REFUSED fail-closed with a clear reason). Read the accepted cash design first (HANDOFF entries about the cash budget/CashBudgetRejected, memory_store.py docstrings, cash.py) and keep every accepted invariant: no hold is ever lowered by a new read, no double counting, the CAS/audit publication unchanged, durable/UNRESTORED behaviour unchanged, exact types. Flip the pinned gap test into the positive case (a second entry on a fresh read binds when cash suffices; is refused CASH when re-derived holds plus the new requirement exceed cash; is refused fail-closed when a held symbol's re-derivation input is missing). Add a boundary test where the re-derived hold is HIGHER than the original (price moved against) and the new entry is refused because of it.` }

const C5 = { id: 'P4-10', key: 'C5-collector', owns: 'src/trader/risk/inputs.py, NEW tests/unit/risk/test_collector.py, tests/unit/risk/test_guard_selection.py, tests/unit/risk/fakes.py',
  spec: `R11-C5 production collector: ${CPLAN} lines 216-252 and slice P4-10 in ${SLICES}; P4 refs 1124, 262, 1602, 1653, 1732. VenueSources, PolicyTerms, RiskCollector implementing PreviewSource (engine.py:49-58) with collect(intent, expected) and collect_book(book, expected); pure projections from OwnedMarketController, PaperConfigurationOwner.fee_rates and the C3 VirtualAccount; guard and limits via the batch-1 C4 select_guard/assemble_limits (pass SI28 canary.other_venues policy as C4 open item F asks; read ${B1}/P4-03-C4-guard-selection.json open_issues). ALSO in inputs.py, two lead decisions (defaults, record nothing else): D11 on LIVE each family's max_leverage = min(core family max_leverage, CeilingView LEVERAGE) (replace option (a) in _live_values and update the two family-leverage assertions in test_guard_selection.py); D12 a ceiling above a core cap keeps the core cap and never yields CALC_FAILURE (the effective value is min(core, ceiling) for every bounded key; update the [known-limitation-a7-per-trade]/[known-limitation-a7-defaults] cases into positive cases: his A7 default view now admits LIVE entries bounded by the core caps). Re-prove C4 open item E: a reduction never calls select_guard/assemble_limits through the production collector (spy, every source forbidden, CLOSE and REDUCE on every book). Binance only connected; a stale second-venue fake contributes 0 per MV-0; never synthesize a zero account; no VenueRegistry, no AGGREGATE, no network, no admin/ctl/market_source.py behaviour change; host time never used.` }

const P9 = { id: 'P4-08', key: 'P9-guard-fence', owns: 'tests/unit/risk/test_engine_limit_properties.py, tests/unit/risk/strategies.py (add new functions only; do not change existing ones)',
  spec: `R14 GUARD-FENCE property P9 in property file 2 (slice P4-08 in ${SLICES}; P4 refs 1786 and AMENDMENT 8 section 3 around 1640-1760). For generated books, ceilings (CeilingView), GuardFacts (live or PaperGuardFacts) and intents, every APPROVED verdict satisfies G4, G6, G6F, G7 and G9g and fits the GuardFacts caps (G8, G9, G10, G16, G17 with risk.guard.fence_margin). The oracle is written in Fraction from the plan text and NEVER calls engine helpers. Coordinate with the AMD6 property already in that file (batch 1 P4-07): keep it intact. Mutants M97 (fence skipped), M99 (B for B+1), M100 (fence margin ignored), M103, M104 (see AMENDMENT 8 mutation list in ${P4}) must be killed — draft them and verify on a scratch copy.` }

const AMD3 = { id: 'P4-09', key: 'AMD3-authority-props', owns: 'tests/unit/risk/test_engine_gate_properties.py (property file 3; AI-origin generators in-file), tests/unit/risk/test_engine_mutation_guards.py, tests/unit/risk/engine_support.py (additive only)',
  spec: `AMD3/AMD8-M2 R11 tests (slice P4-09 in ${SLICES}; P4 refs 1555-1563, 1691). Property: an AI-origin entry with a missing, malformed, unregistered (absent from registered_authorities), expired (at or after valid_until minus risk.guard.authority_margin_ms), out-of-scope, or LAB_ASSUMED_ARMED-on-PAPER/LIVE authority is never APPROVED (RISK.NO_BRAIN_AUTHORITY). Inverse: AI-origin reductions with no authority and the guard unavailable stay APPROVED. Goldens at the valid_until boundary. Today generated intents are MANUAL only (test_engine_gate_properties.py:91, engine_support.py:56). Mutants 'skip the authority gate' and 'accept an expired authority' must be killed (draft and verify on a scratch copy).` }

const R13 = { id: 'P4-23', key: 'R13-leverage-cap', owns: 'src/trader/sys/preflight/checks.py, src/trader/admin/ctl/exchange.py, src/trader/sys/preflight/report.py, tests/unit/ctl/test_preflight_checks.py, tests/unit/ctl/test_exchange_commands.py (and any existing test file that asserts the removed Binance-app text — report it if not owned)',
  spec: `R13 (approved by the user's defaults, docs/spec/readme-answers.md row "Phase 4 plan and its defaults"): P4 lines 1208-1224 and 1784, slice P4-23 in ${SLICES}. check_leverage_cap: FAIL only for an OPEN position above min(global cap, family cap); flat symbols reported as information; remove the 'Lower the leverage in the Binance app' instruction text. admin/ctl/exchange.py: when --max-leverage is absent the cap comes from the effective limit set: offline CeilingView LEVERAGE and the family max_leverage keys, effective = min(family max_leverage, LEVERAGE) (lead decision D11); the flag still wins. Mutations 'a flat symbol judged' and 'the family cap ignored' must be killed (draft and verify on a scratch copy).` }

const C6 = { id: 'P4-11', key: 'C6-wiring-K8', owns: 'src/trader/admin/ctl/virtual_account.py, tests/unit/config/test_risk_keys.py, NEW tests/unit/ctl/test_risk_engine_wiring.py, and production modules that must read a currently-unread Phase 4 key (report each one; prefer reading in src/trader/admin/ctl/virtual_account.py or the risk policy assembly in src/trader/risk/inputs.py — inputs.py is free now, C5 is finished)',
  spec: `R11-C6 composition root and K8: ${CPLAN} lines 253-275 and slice P4-11 in ${SLICES}; P4 refs 1119, 476. build_risk_engine(settings, runtime, ...) -> RiskEngine using the C5 RiskCollector; policy_terms_from_settings(settings) -> PolicyTerms; release identity D8 = sha256 of the sorted source bytes of trader_domain/risk_*.py and trader/risk/*.py computed in the composition root and injected. K8: for each Phase 4 key (test_risk_keys.py:241-246) a production module outside src/trader/config references its key constant or exact name, or RiskLimitSet.from_values consumes it by exact name; a key only defaulted is not read. Compute the real unread set first and wire each one. Wiring test: engine built from default settings dry-runs one SIMULATION entry; changing one key changes the policy hash. No R12 files, no ctl command, no default or class changed.` }

const C7 = { id: 'P4-12', key: 'C7-evaluate', owns: 'src/trader/risk/engine.py, src/trader/risk/memory_store.py (keyword-only audit_tap seam only, plus what evaluate strictly needs), tests/unit/risk/fakes.py, NEW tests/unit/risk/test_engine_evaluate.py',
  spec: `R11-C7 RiskEngine.evaluate with both audit-failure rules: ${CPLAN} lines 276-331 (follow it closely, including ReservationIds/DerivedReservationIds, EmergencyJournal/MemoryEmergencyJournal labelled 'Phase 4 memory sink; the durable store is Phase 5', audit_tap, the 5-step behaviour, D9) and slice P4-12 in ${SLICES}; P4 refs 1121-1128, 1146-1160, INV-20. Use the batch-1 APIs (expire_due, select_guard via the C5 collector, revoke not needed here) and the F1 cash re-derivation (finished before you start). Tests in NEW test_engine_evaluate.py: RK-T06 (20 gathered SIMULATION entries each APPROVED alone that jointly exceed one cap; an independent Fraction oracle over the committed ledger; under the lock every decision commits on its first attempt — commit-attempt spy); dry_run equals evaluate on the same snapshot and leaves no trace; duplicate id; stale intent; audit-order tap spy; both audit-failure rules; UNRESTORED on a durable fake; a reduction completes while the depth source stalls and the guard raises. Mutations (draft for .cache/p4-impl/R11/mutations.json format and verify on a scratch copy): M07 reservations not counted; the lock removed (killed by the first-attempt spy); the audit written after return; dry_run reserves; UNRESTORED treated as fresh. No L0 arithmetic change; no dispatch.` }

phase('Implement')
const f1P = runSlice(F1)
const c5P = runSlice(C5)
const sideP = parallel([() => runSlice(P9), () => runSlice(AMD3), () => runSlice(R13)])
const c6P = c5P.then(() => runSlice(C6))
const c7P = Promise.all([c6P, f1P]).then(() => runSlice(C7))
const [f1, c5, side, c6, c7] = await Promise.all([f1P, c5P, sideP, c6P, c7P])
return [f1, c5, ...side, c6, c7]
