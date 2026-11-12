export const meta = {
  name: 'p5-primary-stage2-revise3',
  description: 'Revision 3 of the stage-2 PRIMARY receiver design under Root six binding decisions, with three reviews',
  phases: [
    { title: 'Revise', detail: 'one revision applying the six decisions and answering every open finding' },
    { title: 'Challenge', detail: 'three adversarial reviews' },
    { title: 'Final', detail: 'one more revision only if blocking/major findings remain' },
  ],
}
const HEAD = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
const REC = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-primary-receiver'
const UNION = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/nonflat-recovery-v1/protection-union-v3/integration.patch'
const MODEL = 'opus'
const CTX = `Context: Phase 5 native PAPER PRIMARY effect receiver, stage 2 (Claude 85437152 owns paper_order_records.py, paper_financial_source.py, risk/native_paper.py, store/repos/paper.py, paper_risk.py, paper_runtime.py, paper_service.py and new paper_primary_effects.py; Root's agents own protection/nonflat/recovery files and app.py). BINDING inputs, read them fully (read-only): ${REC}/ROOT_STAGE2_SIX_DECISIONS_20261112.json (Root's six decisions: 1 ACKED restart through the existing genuine E2 QUERY path with durable QUERY evidence, exact E2 effects and original RAM source accounting, no exemption, no forever-HELD; 2 MARKET-hosted PRIMARY reception by an explicit durable contract amendment qualifying the MARKET Saved/cut, the SENT PRIMARY dispatch, the received delivery/cursor/ordinal/fill identity, the ordered complete prefix and replay, old SUBMIT evidence still valid, no blind mirror; 3 stage horizon: no new work after expiry, classify after physical retirement from the original completion receipt: COMMITTED_THEN_REFUSED / NOT_SENT / UNKNOWN, a late known FULL is never UNKNOWN and never replayed; 4 budget: explicit writer.check_read_budget per growth-dependent loop under one owned budget, the union census takes deadline_ns and returns four values incl. NativePaperProtectionCensus, never nested read_budget; 5 constructor: keep the retained startup contract, do NOT pass Runtime.start's deadline into constructor replay, no store/runtime.py hunk; 6 Source-owned lifecycle state for reciprocal S9 exclusion bound to runtime/actor/task, set/checked at the admission boundary without an await gap, HELD is registered DATA with remaining debt and no pending physical work, errors stay errors, clean close releases bindings even for HELD). Also: ${REC}/STAGE2_REVISION_RESULT.json (revise2 and challenge2:1..3 findings), ${REC}/ROOT_MESSAGES_NOTES.md, and the current shared-file union patch ${UNION} (sha256 5477beb7..., base 04e) which is the protection+nonflat input Claude will integrate into the same files: align the design with its exact names and signatures.
Measure, never guess; cite file:line on ${HEAD} and hunk lines of the union patch. You start in your own isolated worktree: git fetch origin && git checkout --detach ${HEAD}; you may git apply --check the union patch in your worktree to read the post-union source (do not commit). No Docker, router, network or secrets.`
const DESIGN = { type: 'object', properties: { design_markdown: { type: 'string' }, decision_application: { type: 'array', items: { type: 'object', properties: { decision: { type: 'string' }, how_applied: { type: 'string' } }, required: ['decision', 'how_applied'] } }, finding_dispositions: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, disposition: { type: 'string' } }, required: ['finding', 'disposition'] } }, frozen_outcome_abi: { type: 'string', description: 'exact signatures and outcome types for Root app.py binding' }, build_slices: { type: 'array', items: { type: 'object', properties: { title: { type: 'string' }, files: { type: 'array', items: { type: 'string' } }, depends_on: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } } }, required: ['title', 'files', 'depends_on', 'tests'] } }, open_questions_for_root: { type: 'array', items: { type: 'string' } } }, required: ['design_markdown', 'decision_application', 'finding_dispositions', 'frozen_outcome_abi', 'build_slices', 'open_questions_for_root'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] }, issue: { type: 'string' }, evidence: { type: 'string' }, change: { type: 'string' } }, required: ['severity', 'issue', 'evidence', 'change'] } } }, required: ['verdict', 'findings'] }
const LENSES = [
  'ROOT DECISION FIDELITY AND AUTHORITY: is each of the six decisions applied exactly, with no exemption, no new authority, no self-ACK, no blind mirror, no store/runtime.py hunk, no deadline passed into constructor replay?',
  'DURABILITY, CONCURRENCY AND OUTCOMES: horizon and outcome classes from the original receipt after retirement; cancellation preserved; reciprocal S9 lifecycle state without await gaps; check_read_budget placement in every growth-dependent loop; replay of the amended MARKET reception and QUERY evidence; RAM source accounting.',
  'CONTRACT FIDELITY WITH THE UNION AND TESTABILITY: exact names/signatures of the union patch (census four values, deadline_ns, NativePaperProtectionCensus), closed grammars and pins, real producers for each positive (ACKED QUERY, MARKET reception fill), tests that can fail.',
]
const revise = (prev, findings, n) => agent(`${CTX}
TASK REVISION ${n}: produce the stage-2 design that applies all six binding decisions and answers every open BLOCKING/MAJOR finding (from challenge2 in STAGE2_REVISION_RESULT.json${findings ? ' and the new findings below' : ''}). Give the frozen outcome ABI Root asked for, the ordered build slices (S0 is the ordinary merge of exact ${HEAD} into claude/p5-primary-receiver, then the union patch), and only the questions that truly remain for Root.
${prev ? 'PREVIOUS: ' + JSON.stringify(prev).slice(0, 60000) : 'PREVIOUS: the revise2 key of STAGE2_REVISION_RESULT.json'}
${findings ? 'FINDINGS: ' + JSON.stringify(findings).slice(0, 25000) : ''}`, { label: `revise${n}`, phase: n === 3 ? 'Revise' : 'Final', schema: DESIGN, isolation: 'worktree', model: MODEL })
const challenge = async (d, round) => (await parallel(LENSES.map((lens, i) => () => agent(`${CTX}
TASK ADVERSARIAL REVIEW (round ${round}), lens: ${lens}
Verify against ${HEAD} and the union patch; try hard to break it. Design:
${JSON.stringify(d).slice(0, 90000)}`, { label: `challenge${round}:${i + 1}`, phase: round === 3 ? 'Challenge' : 'Final', schema: REVIEW, isolation: 'worktree', model: MODEL })))).filter(Boolean)

phase('Revise')
const r3 = await revise(null, null, 3)
const reviews3 = r3 ? await challenge(r3, 3) : []
const must3 = reviews3.flatMap(r => r.findings.filter(f => f.severity !== 'MINOR'))
log(`revision 3: ${must3.length} blocking/major findings`)
let r4 = null
let reviews4 = []
if (r3 && must3.length) {
  phase('Final')
  r4 = await revise(r3, must3, 4)
  reviews4 = r4 ? await challenge(r4, 4) : []
}
return { revise3: r3, reviews3, revise4: r4, reviews4 }
