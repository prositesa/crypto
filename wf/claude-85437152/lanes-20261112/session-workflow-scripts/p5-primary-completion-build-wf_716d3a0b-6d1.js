export const meta = {
  name: 'p5-primary-completion-build',
  description: 'Build the Store-level authenticated PRIMARY effect completion, review it three ways, fix until clean',
  phases: [
    { title: 'Build', detail: 'one builder on claude/p5-primary-receiver from f82a4948' },
    { title: 'Review', detail: 'three independent adversarial reviews with tests' },
    { title: 'Fix', detail: 'fix and re-review, up to two rounds' },
  ],
}

const SP = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad'
const BASE = 'f82a4948613e0dcaa63019f430eda318c7499290'
const BR = 'claude/p5-primary-receiver'
const REC = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-primary-receiver/DESIGN_WORKFLOW_RESULT.json'
const ARGS = (typeof args === 'object' && args) || {}
const MODEL = ARGS.model || 'fable'
const DONE_LABELS = new Set(ARGS.fableDone || [])
const mdl = (label) => (DONE_LABELS.has(label) ? 'fable' : MODEL)

const SCOPE = `SCOPE (Root release 2026-11-12 10:18 UTC and Claude's pre-edit claim on main HANDOFF): Phase 5 native PAPER PRIMARY effect completion, STORE LEVEL ONLY. Files you may edit: src/trader/store/repos/paper_risk.py, src/trader/sys/service/paper_order_records.py; files you may add: src/trader/sys/service/paper_primary_effects.py, tests/unit/store/test_paper_primary_effect_completion.py, tests/unit/service/test_native_paper_primary_effect_receiver.py. NOTHING else: never edit src/trader/store/repos/paper.py, src/trader/risk/native_paper.py, src/trader/sys/service/paper_financial_source.py, paper_recovery.py, paper_service.py, app.py, the S9 agent's recovery files or tests/unit/service/test_native_paper_operating_recovery.py, test_native_paper_primary_observed.py, test_native_paper_market_refresh.py, scripts/linux_gate.py, tests/conftest.py, tests/support/**, MANIFEST, AGENTS/HANDOFF/docs/spec, pyproject/deps. No startup wiring.
WHAT TO BUILD: (1) a separate outbox kind PAPER_PRIMARY_EFFECT_COMPLETION_V1 plus an audit action (read the AuditLog action/prefix grammar and outbox helpers first, lesson 18; precedent PAPER_CONFIGURATION_ACTIVATION_V1), no SQL migration; (2) a PaperRiskRepository method that, inside ONE caller-held Writer transaction on the same paper.db owner, takes only the debt IDENTITY (publication_id, dispatch_key, saved_sequence, event_ordinal) and RE-DERIVES from durable facts whether each effect of that debt is discharged; it never accepts a caller-supplied result, verdict or witness; (3) per-kind discharge rules: reservation kinds (RELEASE_UNFILLED with exact quantity, KEEP_RESERVATION, RELEASE_RESERVATION) are checked against the durable reservation ledger AS COMMITTED BY THE DEBT EVENT ITSELF (H1 lifecycle in the same PRIMARY_OBSERVED FULL, native_paper.py:1274-1376), never against the head state; MEASURE what H1 really applies for a terminal STREAM event without a native quantity before writing the KEEP_RESERVATION rule (review finding); VERIFY_ORDER, PROTECT_FILL, ADOPT, TWO_STABLE_READS, INCIDENT, CHECK_EXCESS, FREEZE_ENTRY, QUARANTINE_ENTRY, CLOCK_RESYNC, INTENT_FAILED, HOLD_SYMBOL_LOCK and any other kind get a typed refusal and the debt stays (blockers 1-2 await Root); a debt is completed only when EVERY effect of it is discharged; (4) idempotence by exact debt identity: completing an already-completed debt returns the existing completion without a new row; a conflicting row refuses; (5) primary_effects_pending omits a debt only when an authentic completion row exists and re-verifies (same Writer owner, exact identity, audit row joined, payload codec canonical, completion after the debt event); a completion row that does not verify raises, never skips; (6) a pure verification function for completion rows that a later replay (_consume in paper.py, S9-leased, not now) can call. Keep every original refusal control and assertion; DUPLICATE-disposition events never double-discharge.
TESTS on a real Store/Writer and real PRIMARY_OBSERVED events produced by the original producers (reuse the fixtures of the existing native PAPER tests by importing, not by editing them): positive completion of a reservation-only debt; refusal and retained debt for VERIFY_ORDER and PROTECT_FILL; idempotent retry; conflicting completion refused; tampered completion row raises in primary_effects_pending; rollback of the transaction leaves the debt; ordering (only the first pending debt of a dispatch may complete if the enumerator requires order; measure it). Each new control has a mutant that turns it RED (lesson 81) recorded in the test docstring or a sibling test.
Design record (read it first; it is input, not truth): ${REC} (keys design, challenge:1, challenge:2, U1/U2/U3 maps). The two review findings (self-ACK writer, KEEP_RESERVATION contradiction, head-vs-event state, idempotence on whole payload bytes, replay weaker than write) are binding requirements.`

const RULES = `RULES: work only inside your own isolated worktree; never touch C:/Users/NSDAA/CRYPTO itself or other worktrees (lesson 78); GIT_OPTIONAL_LOCKS=0 for read-only git. No Docker, router, SSH, network, pip, LIVE, secrets, credential files. Read real contracts before code/fixtures (golden rules 1 and 5); FUNCTIONAL_JOURNAL_WAIT_MS for functional waits; no busy spin; raw-string regexes; explicit utf-8; pins move with files (run tests/hardening if a pinned source changes). Host tests: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must print a path in your worktree, then PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest <paths> -q -p no:cacheprovider --basetemp=${SP}/bt-prim-<unique> ; also run the existing tests importing paper_risk.py / paper_order_records.py (find them with git grep) to prove nothing regressed. Commit with explicit paths and a message with measured results ending with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Pre-gate on the clean tree: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base ${BASE} ; GREEN or report RED lines; do not run its Docker legs. Push only ${BR} (fast-forward, never force). Never weaken an assertion or guard; NO GUESSING.`

const BUILD = { type: 'object', properties: { head_sha: { type: 'string' }, pushed: { type: 'boolean' }, files_changed: { type: 'array', items: { type: 'string' } }, host_tests: { type: 'string' }, existing_tests: { type: 'string' }, pregate: { type: 'string' }, measured_facts: { type: 'array', items: { type: 'string' } }, summary: { type: 'string' }, blockers: { type: 'array', items: { type: 'string' } } }, required: ['head_sha', 'pushed', 'files_changed', 'host_tests', 'existing_tests', 'pregate', 'summary', 'blockers'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string', enum: ['CLEAN', 'FINDINGS'] }, tests_rerun: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] }, file: { type: 'string' }, issue: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'issue', 'fix'] } } }, required: ['verdict', 'findings'] }

phase('Build')
let b = await agent(`You are the BUILDER. You start in your own fresh isolated worktree: git fetch origin; git checkout -b ${BR} ${BASE}.
${SCOPE}
${RULES}
Return head sha, pushed, files changed, host test results for the new tests and for the existing affected tests, pre-gate verdict, the facts you measured (with file:line), summary and blockers.`, { label: 'build', phase: 'Build', schema: BUILD, isolation: 'worktree', model: mdl('build') })
if (!b || !b.pushed) return { build: b, note: 'builder did not push' }

const LENSES = [
  'FINANCIAL SAFETY AND AUTHORITY: does any path discharge an effect that was not actually discharged in durable state, accept caller data as proof, double-discharge a DUPLICATE event, weaken an original refusal, or let a debt disappear without an authentic completion?',
  'DURABILITY, IDEMPOTENCE AND REPLAY: same Writer owner and transaction; exact identity join; event-time (not head) ledger; idempotent retry and conflicting-row refusal; tampered rows raise; rollback leaves the debt; is the verification function complete enough for a later replay?',
  'TEST QUALITY AND SCOPE: are the tests on real Store/Writer and real producers; would each control fail under a mutant of its subject; any literal-pass row, mock of the subject, production clock or busy spin; any file outside the claimed five; did the existing affected tests run and pass?',
]
let round = 0
let reviews = []
while (round < 3) {
  round++
  phase('Review')
  reviews = (await parallel(LENSES.map((lens, i) => () => agent(`You are independent REVIEWER ${i + 1} (round ${round}). Be adversarial. Lens: ${lens}
You start in your own isolated worktree: git fetch origin ${BR}; git checkout --detach origin/${BR} (expect ${b.head_sha}); review git diff ${BASE}..HEAD and rerun the new and affected tests and the pre-gate as in the rules. Never commit or push.
${SCOPE}
${RULES}
Builder summary: ${b.summary}
Grade BLOCKING / MAJOR / MINOR; verdict CLEAN only with no BLOCKING or MAJOR.`, { label: `review${i + 1}:r${round}`, phase: 'Review', schema: REVIEW, isolation: 'worktree', model: mdl(`review${i + 1}:r${round}`) })))).filter(Boolean)
  const must = reviews.flatMap(r => r.findings.filter(f => f.severity !== 'MINOR'))
  log(`round ${round}: ${must.length} blocking/major findings`)
  if (!must.length || round === 3) break
  phase('Fix')
  const f = await agent(`You are the FIXER (round ${round}). You start in your own fresh isolated worktree: git fetch origin ${BR}; git checkout -B ${BR} origin/${BR} (expect ${b.head_sha}). Fix every finding below with its measured cause, or leave it with evidence if it is wrong:
${JSON.stringify(must, null, 1)}
${SCOPE}
${RULES}
Return the builder fields with the new head sha and how each finding was handled.`, { label: `fix:r${round}`, phase: 'Fix', schema: BUILD, isolation: 'worktree', model: mdl(`fix:r${round}`) })
  if (!f || !f.pushed) { log('fixer did not push'); break }
  b = f
}
return { build: b, rounds: round, reviews }
