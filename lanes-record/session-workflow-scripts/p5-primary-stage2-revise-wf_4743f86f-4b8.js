export const meta = {
  name: 'p5-primary-stage2-revise',
  description: 'Revise the stage-2 PRIMARY receiver design to answer every blocking/major finding, re-review, final check',
  phases: [
    { title: 'Revise', detail: 'one revision answering every finding with a change or measured evidence' },
    { title: 'Challenge', detail: 'three adversarial reviews of the revision' },
    { title: 'Final', detail: 'second revision only if findings remain' },
  ],
}
const HEAD = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
const REC = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-primary-receiver'
const MODEL = 'opus'
const CTX = `Context: Phase 5 native PAPER PRIMARY effect receiver, stage 2 (Claude 85437152 owns paper_order_records.py, paper_financial_source.py, risk/native_paper.py, store/repos/paper.py, paper_risk.py, paper_runtime.py, paper_service.py and new paper_primary_effects.py; Root's agents own paper_recovery.py/paper_prepared.py/nonflat files and protection files; venue.py hooks belong to Root's protection agent). Read these inputs fully (read-only): ${REC}/STAGE2_DESIGN_RESULT.json (keys: design, challenge:1..3, M1..M4 maps), ${REC}/PROTECTION_ABI_ANSWER_RESULT.json (the actor/Source ABI and startup ordering already sent to Root, with its review), ${REC}/ROOT_MESSAGES_NOTES.md (Root's binding answers: completion is a retained WRITE with the original write budget and physical worker retirement; reciprocal exclusion with S9; receiver before operating restore, never concurrently; read-side and replay verification mandatory; idempotence after later publications; unknown kinds remain debt; no new authority, empty debt or catch-all fallback; VERIFY_ORDER only by genuine QUERY through the existing evidence/apply_evidence contracts, never a self-written ACK; protection dispatch only after PRIMARY resources and reaper retirement). Stage 1 is on origin claude/p5-primary-receiver d485cd542.
Measure, never guess; cite file:line on ${HEAD}. You start in your own isolated worktree: git fetch origin && git checkout --detach ${HEAD}. READ-ONLY. No Docker, router, network or secrets. Host python probes of pure modules are allowed if they import from your worktree (prove the origin).`
const DESIGN = { type: 'object', properties: { design_markdown: { type: 'string' }, finding_dispositions: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, disposition: { type: 'string' } }, required: ['finding', 'disposition'] } }, build_slices: { type: 'array', items: { type: 'object', properties: { title: { type: 'string' }, files: { type: 'array', items: { type: 'string' } }, depends_on: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } } }, required: ['title', 'files', 'depends_on', 'tests'] } }, root_decisions_needed: { type: 'array', items: { type: 'string' } }, measurements_still_needed: { type: 'array', items: { type: 'string' } } }, required: ['design_markdown', 'finding_dispositions', 'build_slices', 'root_decisions_needed', 'measurements_still_needed'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] }, issue: { type: 'string' }, evidence: { type: 'string' }, change: { type: 'string' } }, required: ['severity', 'issue', 'evidence', 'change'] } } }, required: ['verdict', 'findings'] }
const LENSES = [
  'FINANCIAL SAFETY AND AUTHORITY: self-ACK, unauthenticated receiver or actor-less write, new authority, QUERY rows that harm open orders, debts dropped, original refusals weakened.',
  'DURABILITY, CONCURRENCY AND STARTUP: one write horizon not renewed per FULL; cancellation preserved (never converted); unknown outcome typed; read-side verification inside the owned task before retirement; replay position; idempotence after later publications; S9 exclusion; RAM install path named and pinned.',
  'CONTRACT FIDELITY AND TESTABILITY: real codecs (evidence codec, not a guessed note_payload), real producers for every positive (name a genuine terminal no-fill PRIMARY producer), closed censuses and pins, import contracts.',
]
const revisePrompt = (prev, findings, n) => `${CTX}
TASK REVISION ${n}: rewrite the stage-2 design so that EVERY blocking and major finding below is answered by a concrete change or by measured evidence that it is wrong. Required directions (verify each): query ONLY terminal PRIMARY orders (never write a QUERY row for a non-terminal ACKED order); authenticate the receiver by an issued actor (no actor-less write path); name and pin the exact RAM install site after a QUERY publication; one write horizon for the whole receiver stage, never renewed per FULL; keep CancelledError as CancelledError, typed unknown only for a genuinely unobserved FULL; read-side verification inside the owned task before retirement; the real evidence codec; no witness passed through a public parameter; a genuine producer for each positive test. Keep what was sound. Align with the ABI already sent to Root (receiver stage open/complete/close, one closed read bridge).
${prev ? 'PREVIOUS DESIGN: ' + JSON.stringify(prev).slice(0, 60000) : 'PREVIOUS DESIGN: the "design" key of STAGE2_DESIGN_RESULT.json'}
FINDINGS: ${findings ? JSON.stringify(findings).slice(0, 30000) : 'the BLOCKING and MAJOR findings of challenge:1..3 in STAGE2_DESIGN_RESULT.json'}`
const challenge = async (d, round) => (await parallel(LENSES.map((lens, i) => () => agent(`${CTX}
TASK ADVERSARIAL REVIEW (round ${round}), lens: ${lens}
Verify against ${HEAD}; try hard to break it. Design:
${JSON.stringify(d).slice(0, 90000)}`, { label: `challenge${round}:${i + 1}`, phase: round === 1 ? 'Challenge' : 'Final', schema: REVIEW, isolation: 'worktree', model: MODEL })))).filter(Boolean)

phase('Revise')
const r1 = await agent(revisePrompt(null, null, 1), { label: 'revise1', phase: 'Revise', schema: DESIGN, isolation: 'worktree', model: MODEL })
const reviews1 = r1 ? await challenge(r1, 1) : []
const must1 = reviews1.flatMap(r => r.findings.filter(f => f.severity !== 'MINOR'))
log(`revision 1: ${must1.length} blocking/major findings`)
let r2 = null
let reviews2 = []
if (r1 && must1.length) {
  phase('Final')
  r2 = await agent(revisePrompt(r1, must1, 2), { label: 'revise2', phase: 'Final', schema: DESIGN, isolation: 'worktree', model: MODEL })
  reviews2 = r2 ? await challenge(r2, 2) : []
}
return { revise1: r1, reviews1, revise2: r2, reviews2 }
