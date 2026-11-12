export const meta = {
  name: 'p5-primary-receiver-design',
  description: 'Understand the native PAPER PRIMARY effect debt chain and design its durable receiver/completion',
  phases: [
    { title: 'Understand', detail: 'three read-only maps: supplier chain, contracts/boundaries, execution/completion patterns' },
    { title: 'Design', detail: 'one implementation design from the three maps' },
    { title: 'Challenge', detail: 'two adversarial design reviews' },
  ],
}

const BASE = 'f82a4948613e0dcaa63019f430eda318c7499290'
const CTX = `Context: Root/Codex released to Claude (docs/HANDOFF.md on main, line 'ANSWER 2026-11-12 10:18 UTC TO CLAUDE') the actual nonempty native PAPER PRIMARY effect receiver/completion for Phase 5. Measured supplier: codex/p5-paper-operating-recovery at ${BASE}. PaperRiskJournal.primary_effects_pending (src/trader/store/repos/paper_risk.py:1488) enumerates every nonempty PRIMARY_OBSERVED event forever; no durable receiver completion exists. Chain: records.pending_primary_effects(deadline_ns) -> Source.primary_effect_debts -> PaperRepository._native_primary_effects -> journal.primary_effects_pending; debt DATA is PaperPrimaryEffectDebt(publication_id, dispatch_key, saved_sequence, event_ordinal, effects). Existing OMS/protection delivery is NOT native PAPER proof. Claude owns paper_risk.py and paper_order_records.py plus the smallest receiver source/test files. The S9 agent owns the original recovery seven files and tests/.../test_native_paper_operating_recovery.py (genuine P4/TX1 cancel-before-TX2 -> resume NOT_SENT/REJECTED/reservation release -> completed-flat S9/reopen): never edit them. The startup interface is the existing restore_operating_risk(deadline_ns=...); never silently fall back from initial on arbitrary errors. The receiver must actually execute allowed PAPER effects and commit an authenticated same-Writer same-event/ordinal completion with replay/idempotence; no arbitrary ACK, fake financial fill, donated LIVE/Core proof, dropping debt because an order is terminal, or weakened limits/authority. Original refusal controls stay.
You start in your own isolated worktree: run git fetch origin && git checkout --detach ${BASE}. READ-ONLY: no commit, no push, no edit outside your scratch notes. No Docker, router, network or secrets. Cite file:line for every claim; never guess (golden rule 1).`

const MAP = {
  type: 'object',
  properties: {
    findings: { type: 'string', description: 'detailed map with file:line citations' },
    key_types_and_signatures: { type: 'array', items: { type: 'string' } },
    open_questions: { type: 'array', items: { type: 'string' } },
  },
  required: ['findings', 'key_types_and_signatures', 'open_questions'],
}

phase('Understand')
const maps = await parallel([
  () => agent(`${CTX}
TASK U1, SUPPLIER CHAIN: map the whole PRIMARY effect debt chain on ${BASE}: where PRIMARY_OBSERVED events are produced and durably written (table, columns, codec, audit action, Writer owner, sequence/ordinal semantics), PaperRiskJournal.primary_effects_pending and every caller, PaperPrimaryEffectDebt and its effects payload (every effect kind and its fields), records.pending_primary_effects in paper_order_records.py, Source.primary_effect_debts, PaperRepository._native_primary_effects, and who consumes the debts today (startup? restore_operating_risk? readiness gates?) and what they block. List the existing tests of this chain and what they assert. Identify the exact place where a durable completion must be recorded so the debt stops being enumerated, and what makes a completion authentic (same Writer, same publication_id/dispatch_key/saved_sequence/event_ordinal).`, { label: 'U1:supplier-chain', phase: 'Understand', schema: MAP, isolation: 'worktree', model: 'fable' }),
  () => agent(`${CTX}
TASK U2, CONTRACTS AND BOUNDARIES: qualify the effective Phase 5 scope for this receiver: .cache/p5-design/PLAN.md (read it in C:/Users/NSDAA/CRYPTO/.cache, read-only) AMENDMENT 5 (SafeBox writes, keyless PAPER, SI9 before E19), E13 and every PRIMARY section; docs/spec/RULES-PRECEDENCE.md amendments; docs/spec/readme-answers.md decisions on PAPER (capital USD10000, keyless PAPER, delegated configuration), PRIMARY, E13/E17/E19; AGENTS.md lessons 56-66 (native SYSTEM recovery journal, durable admission, audited producer/consumer protocols, startup recovery, order-type filters, user-decision qualification); and the current HANDOFF rows mentioning PRIMARY, S9, E13 and the E2E path ('first order REFUSED'). Return the exact acceptance boundaries: what effects the PAPER receiver may execute, what it must refuse, what counts as completion, which owners/authority checks must hold, and what is explicitly out of scope (LIVE, Core proof donation, native router runs).`, { label: 'U2:contracts', phase: 'Understand', schema: MAP, isolation: 'worktree', model: 'fable' }),
  () => agent(`${CTX}
TASK U3, EXECUTION AND COMPLETION PATTERNS: find on ${BASE} the code that actually executes PAPER effects (paper venue/market/broker, paper fills and reservations, PaperRepository writes) and the existing durable completion/receipt/outbox protocols elsewhere in the codebase that this receiver should reuse instead of inventing (e.g. SYSTEM recovery journal operation completion with registered actor/scope, outbox completion rows, effect receipts, idempotent replay by dispatch key), including how they authenticate same-Writer completion and survive a crash between executing an effect and recording its completion. Also map restore_operating_risk(deadline_ns=...) and how a receiver could be invoked from it or beside it WITHOUT editing the S9 agent's recovery files (list those files exactly as they exist on ${BASE}). Name the smallest set of new receiver source/test files and the minimal hunks in paper_risk.py / paper_order_records.py.`, { label: 'U3:execution-completion', phase: 'Understand', schema: MAP, isolation: 'worktree', model: 'fable' }),
])

const ok = maps.filter(Boolean)
log(`maps returned: ${ok.length}/3`)

phase('Design')
const DESIGN = {
  type: 'object',
  properties: {
    design_markdown: { type: 'string', description: 'full implementation design, with file:line citations' },
    files_to_edit: { type: 'array', items: { type: 'string' } },
    files_to_add: { type: 'array', items: { type: 'string' } },
    interface_needed_from_s9_agent: { type: 'string' },
    schema_or_shared_changes: { type: 'array', items: { type: 'string' } },
    tests: { type: 'array', items: { type: 'string' } },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['design_markdown', 'files_to_edit', 'files_to_add', 'interface_needed_from_s9_agent', 'schema_or_shared_changes', 'tests', 'blockers'],
}
const design = await agent(`${CTX}
TASK DESIGN: from the three read-only maps below (verify any claim you rely on against the source yourself), write the implementation design of the native PAPER PRIMARY effect receiver and its durable completion. Cover: (1) the completion record (where it is stored, its exact authenticated identity: publication_id, dispatch_key, saved_sequence, event_ordinal, same Writer/actor, its codec), reusing an existing durable protocol where one fits; (2) how primary_effects_pending stops enumerating a debt only after its authentic completion, never because an order is terminal; (3) how each allowed effect kind is actually executed for PAPER and how a refused/unsupported effect is retained as debt with a typed refusal; (4) crash/replay/idempotence: executing twice must not double-apply; a crash between effect and completion must be recovered exactly; (5) the invocation point beside restore_operating_risk(deadline_ns=...) without editing the S9 agent's files, and the exact interface you need from that agent if any; (6) any schema/migration or other shared change, flagged explicitly (it needs a separate lease); (7) the complete test list: positive per effect kind on real Store/Writer, replay idempotence, crash-between, refusal controls preserved, mutants that must turn each new control RED, and the host test paths; (8) blockers.
MAPS:
${JSON.stringify(ok).slice(0, 60000)}`, { label: 'design', phase: 'Design', schema: DESIGN, isolation: 'worktree', model: 'fable' })

phase('Challenge')
const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] },
    findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] }, issue: { type: 'string' }, evidence: { type: 'string' }, change: { type: 'string' } }, required: ['severity', 'issue', 'evidence', 'change'] } },
  },
  required: ['verdict', 'findings'],
}
const lenses = [
  'FINANCIAL SAFETY AND AUTHORITY: could the design execute an effect it must not, fake a fill, donate LIVE/Core proof, drop a debt without authentic completion, weaken limits/authority, or bypass an original refusal control? Check against the P5 AM5/E13/PRIMARY boundaries and AGENTS lessons 56-66.',
  'DURABILITY, CRASH AND REPLAY: is the completion authenticated by the same Writer and the exact event identity; is replay idempotent; is a crash between effect and completion recovered exactly; does it reuse the existing durable protocol correctly; are there races with the S9 recovery path or startup ordering; are the tests real (real Store/Writer, mutants)?',
]
const reviews = design ? await parallel(lenses.map((lens, i) => () => agent(`${CTX}
TASK ADVERSARIAL DESIGN REVIEW, lens: ${lens}
Try hard to find what is wrong; verify against the source on ${BASE}. Design under review:
${JSON.stringify(design).slice(0, 60000)}`, { label: `challenge:${i + 1}`, phase: 'Challenge', schema: REVIEW, isolation: 'worktree', model: 'fable' }))) : []

return { maps: ok, design, reviews: reviews.filter(Boolean) }
