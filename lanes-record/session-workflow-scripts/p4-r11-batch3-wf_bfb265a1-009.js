export const meta = {
  name: 'p4-r11-batch3',
  description: 'R11 batch 3: G1+G2 production PAPER/SIM decisions (paper leverage bound, unkeyed terms D13), C8 recheck, C9a Portfolio + book statistics; then AMD4 resume driver',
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
const SI = `${MAIN}/.cache/si-design/PLAN.md`
const SLICES = `${WT}/.cache/claude-85437152/slices.json`
const B1 = `${WT}/.cache/claude-85437152/batch1`
const B2 = `${WT}/.cache/claude-85437152/batch2`

const RULES = `
WORKSPACE (strict):
- Work ONLY in the git worktree ${WT} (branch claude/project-status-remaining-dd262f, the branch of PR #4). Edit files ONLY under that path; never under ${MAIN} outside it. Reading ${MAIN}/.cache plans is fine.
- NEVER run git commit, stash, checkout, reset, restore, merge, rebase or push; never sync_state.py; never "linux_gate.py gate"; never edit scripts/linux_ledger.json or scripts/linux_gate.py. A whole gate of the previous commit (75946797) runs from a snapshot; your edits do not affect it, but it holds 2 of the 3 Docker slots for about an hour, so your Linux runs queue for the remaining slot.
- Other engineers edit OTHER files in this worktree at the same time. Edit only the files your slice owns. If you must change a file you do not own, stop and report the exact change. A failure in a file you do not own is probably another engineer mid-edit: re-run later, report if it persists.
- No router, network, account, model, e-mail or LIVE action.

STATE: R11 batch 1 (C2 lifecycle with L0 revoke/Revoke, C3 virtual book, C4 guard selection, H-5, tripwire, determinism, AMD6 property) is on main (gate P4-R11-B1 GREEN). Batch 2 is committed on this branch: F1 cash re-derivation, P9 fence property, AMD3 properties, R13, C5 RiskCollector (src/trader/risk/inputs.py), C6 build_risk_engine + K8 (src/trader/admin/ctl/virtual_account.py), C7 RiskEngine.evaluate (src/trader/risk/engine.py). Batch reports: ${B1}/*.json, ${B2}/*.json. HANDOFF "Now" (first entries of ${WT}/docs/HANDOFF.md) lists the open gaps G1-G4 and the batch-2 facts. Build on it; do not redo it.

PROJECT LAWS: ${CPLAN} sections 2-3 (lines 44-91), ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, and the P4 plan lines your slice cites (${P4}). trader.risk imports trader_domain only; no host clock/uuid/random/numpy/socket/env in risk code; exactly three property files in the phase; no change to accepted L0 decision arithmetic unless your slice says so; exact types and identity checks are house style (match neighbouring code, naming and comment density); a risk-reducing intent is never blocked. Every behaviour gets a test that FAILS if the behaviour is removed. Note: module-scoped runtime fixtures age during a long test file; an executable evaluate needs current facts (build a fresh runtime in such tests).

COMMANDS (from ${WT}):
- Windows tests: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/<slice> <paths>  (ctl tests need Linux: fcntl)
- Lint: ${MAIN}/.venv/Scripts/ruff.exe check <files>; ruff.exe format <your files>
- Types: PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/mypy.exe --strict <your files>
- Linux (authoritative): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- <paths> -q -p no:cacheprovider
Before finishing: focused tests green on Windows (where possible) and Linux, then ONE broader Linux run of tests/unit/risk tests/architecture (plus tests/unit/ctl and tests/unit/config if you touched them); ruff and mypy --strict clean. Known ledger failures (ignore): tests/architecture/test_process_boundaries.py pywin32 IMP-3; ctl collect errors test_entry.py/test_key_model_wiring.py/test_market_entry.py; test_real_wiring.py skip.
MUTATIONS: draft each mutation your slice's plan lists (plus your own for key behaviours) as {id, edit, path, old, new, tests} with old an EXACT unique substring; verify them only on a scratch COPY of src (copy ${WT}/src to ${WT}/.cache/claude-85437152/mut/<slice>/src and point PYTHONPATH at it), never the shared tree.
REPORT exact observed numbers only.`

const REPORT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] },
    files_changed: { type: 'array', items: { type: 'string' } },
    tests_added: { type: 'array', items: { type: 'string' } },
    windows_result: { type: 'string' }, linux_result: { type: 'string' }, lint_types: { type: 'string' },
    deviations_from_plan: { type: 'string' }, needs_other_files: { type: 'string' },
    decisions_proposed: { type: 'string' },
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
      () => agent(`Independent REVIEWER (lens: plan conformance and correctness) for slice ${s.id} (${s.key}) in ${WT}. READ-ONLY: no edits, no git writes. Inspect: cd ${WT} && git diff -- <files>; git status --porcelain (read new files). Owned files: ${s.owns}. Spec: ${s.spec}\nLaws: ${CPLAN} sections 2-3, ${MAIN}/.cache/p4-impl/CHUNK-B-BRIEF.md, cited lines of ${P4}.\nEngineer's report: ${JSON.stringify(impl)}\nFind real defects with file:line evidence: unmet plan requirements, must-NOT violations, boundary errors, a reduction that could be blocked, host time/uuid/random, accepted L0 arithmetic changed, identity fences weakened, assertions weakened without equal replacement, edits outside owned files, a proposed decision that LOOSENS a risk limit. You may run focused Windows tests (PYTHONPATH="${WTW}\\src" ${MAIN}/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=${WT}/.cache/claude-85437152/pt/rv-${s.key} ...). No style nits.`, { label: `review-plan:${s.key}`, phase: 'Review', schema: FINDINGS }),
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

const G12 = { id: 'B3-G12', key: 'G12-paper-production', owns: 'src/trader/risk/paper_guard.py, src/trader/admin/ctl/virtual_account.py, tests/unit/risk/test_paper_guard_source.py, tests/unit/ctl/test_risk_engine_wiring.py, tests/unit/ctl/test_paper_guard_wiring.py, NEW tests/unit/ctl/test_paper_engine_end_to_end.py, NEW src/trader/risk/paper_leverage.py (only if the producer does not fit paper_guard.py)',
  spec: `Close HANDOFF gaps G1 and G2 so that the production composition decides PAPER and SIMULATION entries WITHOUT test fixtures. G1: no virtual leverage-bound producer exists, so build_risk_engine(..., leverage=None) gives every PAPER/SIM entry guard_leverage None -> CALC_FAILURE. Find what guard.leverage_bound is (P4 AMENDMENT 8 around lines 1640-1760, especially 1653 PaperGuardFacts and 1732; the safe-box design ${SI} for leverage_bound / G-rules) and produce the PAPER/SIM bound from the same paper facts the PaperGuardOwner derives (the virtual twin of what the safe box gives LIVE), through the existing GuardSources.virtual_leverage slot and C5's GuardRead.read_leverage/judge_leverage API (read ${B2}/P4-10-C5-collector.json). It may only ever be as tight as or tighter than what the safe box would give; never invent a looser bound. G2: max_price_age_ns and the 7 other UnkeyedTerms (stop and entry slippage bps, operating, bracket, schedule and integrity ages, integrity_enabled) have no settings source; with operating_max_age_ns None every entry is CALC_FAILURE (read ${B2}/P4-11-C6-wiring-K8.json findings_resolution item 4). Propose decision D13: for each term, the existing keys it derives from (prefer existing Phase 3/4 keys such as data.max_age_ms.*, exec/risk keys; the CONSERVATIVE choice when several fit, e.g. the shorter age) or, only if no key fits, a code constant with a stated owner — NO new key class, no default value change. Implement D13 in policy_terms_from_settings so build_risk_engine works from defaults with unkeyed optional. Report D13 as a table in decisions_proposed. Acceptance test (NEW test_paper_engine_end_to_end.py, Linux): from default settings, the production runtime and build_risk_engine with NO leverage or unkeyed fixture, a SIMULATION and a PAPER entry are evaluated APPROVED (or clipped) with a committed reservation, a second entry on a fresh read also binds (F1), and an entry above a cap is refused with the cap's code. Keep the existing fixture-driven tests valid.` }

const C8 = { id: 'P4-14', key: 'C8-recheck', owns: 'src/trader/risk/engine.py, src/trader/risk/memory_store.py, tests/unit/risk/fakes.py, NEW tests/unit/risk/test_engine_recheck.py',
  spec: `R11-C8 RiskEngine.recheck (RK-13, H5-02, AMENDMENT 8 P4:1776): ${CPLAN} lines 332-360 and slice P4-14 in ${SLICES}. IMPORTANT name change from batch 1: the L0 transition is revoke(ledger, reservation_id, now_utc_ns) and the lifecycle event is Revoke (the plan's "withdraw" is banned by the scope word list). Triggers: now >= valid_until; limit-set hash changed; kill/trip state of the scope changed; the intent symbol's position changed; ceiling_set_sha256 or guard steps changed; the instrument's state changed (D4). No trigger: return prior unchanged, no record, no ledger change. A trigger: under the book lock, collect a view that excludes exactly the prior's own undispatched reservation, evaluate fresh (reuse C7's evaluate internals), commit ONE unit that revokes the prior reservation and reserves the new one if approved. DISPATCHED or UNKNOWN prior: refuse with a clear reason (D10). Tests per the plan (each trigger alone, valid_until at == and -1 ns, idempotent retry, one live reservation after replacement, fresh rejection revokes the prior). Mutation 'recheck ignores a limit change' must be killed (draft + verify on a scratch copy).` }

const C9A = { id: 'P4-13', key: 'C9a-portfolio', owns: 'NEW src/trader/risk/portfolio.py, src/trader/risk/inputs.py (collect_book statistics only), tests/architecture/rules/scope.py (append the ONE Portfolio grant row and update the comment near line 542), tests/architecture/test_tripwires.py (PHASE_4_LATER_ROWS gets the second row), NEW tests/unit/risk/test_portfolio.py, tests/unit/risk/test_collector.py (collect_book cases only)',
  spec: `R11-C9a Portfolio.metrics() and the second SCOPE-LATER grant: ${CPLAN} lines 361-381 and slice P4-13 in ${SLICES}; P4 refs 1115-1117, 1139, 1488 (H5-12), 1812 (A9 COLLATERAL rows kept). class Portfolio(repository, collector) with async metrics(book, scope: RiskScope) -> BookMetrics: collect_book -> book_exposures -> equity_for_sizing -> book_metrics (risk_book.py ~920, 490, 1116), read-only. Close gap G3: RiskCollector.collect_book returns empty stress moves/clusters; give it the statistics source the entry path uses (Stage A stress moves and clusters at terms.method.cluster_rho, as C6 fixed in collect()), or an explicit refusal when statistics are unavailable — never empty statistics presented as fresh. Grant: Grant("src/trader/risk/portfolio.py", "SCOPE-LATER", "class Portfolio", "ARCHITECTURE AR-P-04", reason); exactly two PHASE_4_GRANTS rows afterwards. Tests: metrics equal L0 book_metrics on the same inputs; per-venue scope; the static book (C3) appears; COLLATERAL rows kept; no repository change; the grant pin tests pass with exactly two rows.` }

const RESUME = { id: 'P4-15', key: 'AMD4-resume', owns: 'NEW src/trader/risk/resume.py, src/trader/risk/memory_store.py (an audited state-event commit unit, only if the existing unit cannot carry it), NEW tests/unit/risk/test_resume_app.py',
  spec: `AMD4 binding of R11 (P4 lines 1565-1578, "One press of GO LIVE, then the bot runs everything"; slice P4-15 in ${SLICES}): the automatic SYSTEM resume driver, application side. src/trader/risk/resume.py assembles ResumeFacts (cool-off, reconciled, clock_usable, an injected brain-delay source defaulting to None) and calls the L0 resume (src/trader_domain/risk_state.py ~1039) with actor SYSTEM; a memory notice sink (delivery belongs to P17). Every resume is audited (RiskEventRecord/RiskStateRecord) and emits one notice. Tests on a ManualClock: each automatic resume at its cool-off boundary; refused while the condition holds; the brain delay holds the resume; a HUMAN-only trip refuses SYSTEM (and HUMAN without a StaticGuard human_resumes record). The existing mutation 'allow SYSTEM to resume ENGINE_FAULT' stays killed. No e-mail or network. C8 (recheck) finished editing memory_store.py before you start.` }

phase('Implement')
const g12P = runSlice(G12)
const c8P = runSlice(C8)
const c9P = runSlice(C9A)
const resP = c8P.then(() => runSlice(RESUME))
const out = await Promise.all([g12P, c8P, c9P, resP])
return out
