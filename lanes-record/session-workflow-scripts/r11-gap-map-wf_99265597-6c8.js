export const meta = {
  name: 'r11-gap-map',
  description: 'Read-only map of remaining R11/R12 work: plan + amendments vs actual code and tests',
  phases: [
    { title: 'Read', detail: 'parallel readers per requirement group' },
    { title: 'Synthesize', detail: 'ordered implementable slice list' },
  ],
}

const ROOT = 'C:/Users/NSDAA/CRYPTO'
const COMMON = `You are a READ-ONLY auditor in the project at ${ROOT} (use absolute paths under that folder; it is the canonical checkout on branch main). Do NOT edit, create or delete any file, do NOT run git write commands, do NOT run docker, scripts/linux_gate.py, sync_state.py, or any test suite. You may read files, grep, and list directories. The Phase 4 plan is ${ROOT}/.cache/p4-design/PLAN.md (git-ignored cache, still readable). Current product code is under ${ROOT}/src/trader/ and tests under ${ROOT}/tests/. Architecture rules (grants, tripwires) live in ${ROOT}/tests/architecture/rules/. Be concrete: cite file:line for every claim of DONE, and for MISSING say exactly what file/class/function/test the plan requires that does not exist. Distinguish DONE (code + tests exist and match), PARTIAL (exists but missing named pieces), MISSING, and BLOCKED (needs router, live account, user decision, or another phase). Keep the output compact.`

const ITEM = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    requirement: { type: 'string' },
    plan_ref: { type: 'string' },
    status: { type: 'string', enum: ['DONE', 'PARTIAL', 'MISSING', 'BLOCKED'] },
    evidence: { type: 'string' },
    missing_pieces: { type: 'string' },
    blocker: { type: 'string' },
  },
  required: ['id', 'requirement', 'plan_ref', 'status', 'evidence', 'missing_pieces'],
}
const SCHEMA = {
  type: 'object',
  properties: { group: { type: 'string' }, items: { type: 'array', items: ITEM }, notes: { type: 'string' } },
  required: ['group', 'items'],
}

const GROUPS = [
  { key: 'r11-core', prompt: `Group R11-CORE. Read PLAN.md lines 1111-1160 (R11 Application layer trader.risk) and compare against src/trader/risk/*.py (engine.py, reservations.py, inputs.py, virtual_account.py, memory_store.py, and note portfolio.py is required by the plan) plus tests/unit/risk/test_engine_app.py and related tests, the two SCOPE-LATER grant rows in PHASE_4_GRANTS (find where PHASE_4_GRANTS is defined under tests/architecture), and test_risk_keys.py K8. One item per bullet of the plan: RiskEngine.evaluate (per-book asyncio.Lock RK-12, inputs for candidate and every book symbol, L0 evaluate call, RiskCheckRecord written before return, audit-failure rules INV-20, reserve on approval), dry_run, recheck RK-13, feasibility RK-64, ReservationLedger (reserve, mark_dispatched, apply_fill, release, UNKNOWN keeps, expiry), Portfolio + metrics(), VirtualAccount, memory sinks labelled + UNRESTORED, each listed test (RK-T06 20 concurrent, dry_run equals evaluate, duplicate id, stale, recheck triggers, audit order, reservation lifecycle, UNRESTORED, grant pin), and each listed mutation (M07, lock removed, audit after return, dry_run reserves, recheck ignores limit change, UNRESTORED as fresh) — for mutations check if a mutation-guard test exists (e.g. tests/unit/risk/test_engine_mutation_guards.py) or mutation evidence under .cache.` },
  { key: 'r11-amend', prompt: `Group R11-AMENDMENTS. Read PLAN.md lines 1540-1820 (all P4 AMENDMENTS and the guard/ceiling split section, and the COIN-M collateral allowance). Extract EVERY obligation that names R11 (e.g. brain authority existence verified by core before decide(), the authority properties/goldens/mutations, GO LIVE actor matrix effects, AMENDMENT 5 RiskScope / VenueRegistry ports / RiskGate assembling RiskInputs from every connected venue / stale venue rule MV-0, AMENDMENT 6 room-for-trades items that R11 owns, R11 CeilingSource + GuardFactsSource by book, limit set composition, ceilings-hash/steps change triggers recheck H5-02, RiskCheckRecord gains ceiling_set_sha256 guard_facts_sha256 facts_seq, FakeGuard tests, pinned dry_run fixture, entry_cap_bps read by R11, PaperGuardFacts usage, COIN-M items for R11) and check each against src/trader/risk/ and src/trader_domain/ (risk_ceilings.py etc.) and tests. One item per obligation.` },
  { key: 'r12', prompt: `Group R12. Read PLAN.md lines 1163-1207 (R12 ctl risk) plus the R12 bullets of the guard amendment around lines 1779-1783. Compare against src/trader/admin/ctl/ (there is currently no risk.py there; check for risk_wiring.py, risk_render.py, command registration in app.py/__main__.py) and tests/unit/ctl/ and tests/integration/risk/data/. List each required file, subcommand behaviour, flag, exit code, golden test, and data fixture as an item. Also report which existing ctl modules (wiring.py, virtual_account.py, market_wiring.py) and risk modules could be reused, with file:line.` },
  { key: 'r13-r14-h', prompt: `Group R13-R14-HARDENING. Read PLAN.md lines 1208-1245 (R13 conditional, R14 phase exit), 1383-1500 (hardening round H1-H4, H5) and the R13/R14/H1-H4/V bullets around lines 1784-1800. Check what exists: PHASE_EXIT_NAMES in keys.py (find it under src/), ARM64_SPOT_TESTS in scripts/linux_gate.py, docs/evidence/phase-4/report.md, the three property files, tests/safebox/frozen/test_guard_properties.py, the R13 preflight check_leverage_cap in src/trader/sys/preflight/checks.py, and readme-answers (docs/spec/readme-answers.md) for whether the user said yes to R13 / D-14. One item per deliverable.` },
  { key: 'handoff-debts', prompt: `Group HANDOFF-DEBTS. Read ${ROOT}/docs/HANDOFF.md lines 134-1180 (the dense "Now" log written by Codex) and the work board near the end of the file (search for "## Work board"). The board says for P4 chunk B: "FullR11/69/18P/ENTRY/nativeClock/UTC/SI3/LE/financialauthority incomplete". Decode each of these tokens (what "69" and "18P" refer to — likely counts in docs/spec/decision-quality-requirements-2026-10-19.md; ENTRY; nativeClock / ClockUTC; SI3; LE; financial authority; the funding BIRTH-HANDOFF01 custody barrier; scanner STOP32096). For each, report what it means, what is already done (with evidence paths), what concrete work remains, and whether it needs the router/live account/user decision (BLOCKED) or can be done locally now. Also read docs/spec/decision-quality-requirements-2026-10-19.md sections "Implementation audit and acceptance map" and "Every original item: current state and missing acceptance" (around lines 256-515) and list items marked incomplete that are owned by R11 or R12.` },
]

phase('Read')
const results = await parallel(GROUPS.map(g => () =>
  agent(`${COMMON}\n\n${g.prompt}`, { label: `read:${g.key}`, phase: 'Read', schema: SCHEMA })))
const ok = results.filter(Boolean)
log(`${ok.length}/${GROUPS.length} groups mapped`)

phase('Synthesize')
const synth = await agent(`${COMMON}\n\nYou receive gap maps from ${ok.length} auditors (JSON below). Spot-check the 5 most load-bearing MISSING/PARTIAL claims yourself by reading the cited files (auditors can be wrong). Then produce an ORDERED list of implementation slices to finish Phase 4 (R11 remainder, MV14 if it is between R11 and R12 and in scope, R12, R13 only if the user said yes, R14, H1-H4), skipping anything BLOCKED (list blocked items separately with the blocker). Each slice: id, title, files to create/modify, tests to add, plan refs, depends_on, size (S/M/L), and acceptance (what must pass). Slices must be small enough for one focused implementation agent and must not overlap files with a slice that could run in parallel. Mark which slices can run in parallel.\n\nGAP MAPS:\n${JSON.stringify(ok)}`, {
  label: 'synthesize', phase: 'Synthesize',
  schema: {
    type: 'object',
    properties: {
      slices: { type: 'array', items: { type: 'object', properties: {
        id: { type: 'string' }, title: { type: 'string' }, files: { type: 'string' }, tests: { type: 'string' },
        plan_refs: { type: 'string' }, depends_on: { type: 'string' }, size: { type: 'string' },
        acceptance: { type: 'string' }, parallel_ok_with: { type: 'string' } },
        required: ['id', 'title', 'files', 'tests', 'plan_refs', 'depends_on', 'size', 'acceptance'] } },
      blocked: { type: 'array', items: { type: 'object', properties: { item: { type: 'string' }, blocker: { type: 'string' } }, required: ['item', 'blocker'] } },
      corrections: { type: 'string' },
    },
    required: ['slices', 'blocked'],
  },
})
return { groups: ok, plan: synth }
