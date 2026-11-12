export const meta = {
  name: 'nautilus-p5-reference',
  description: 'Compare NautilusTrader v1.231.0 order/cancel/recon/UNKNOWN handling with our native OMS and Recon, then adversarially verify each topic',
  phases: [
    { title: 'Compare', detail: 'one read-only agent per topic, both codebases, anchored rows' },
    { title: 'Verify', detail: 'one skeptic per topic re-checks anchors and claims' },
  ],
}

const UP = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/ext-naut/repo'
const PIN = '27a8e54e7ac3c57d6cbf8891f0283dfbaee97317'
const NATIVE = 'C:/Users/NSDAA/CRYPTO'
const NREF = '45110e967c8263075d059e24e138f4ae2b7b3a8c'
const COMMON = `Task: a bounded READ-ONLY reference comparison for Phase 5 of a Python 3.14 crypto trading system (decision COMPONENT-PHASE-EXIT-20261108; plan text: "existing OMS/reconciliation owner evaluates selected event/order tests and documentation against our actual state machine: client/venue IDs, acknowledgement/fill order, partial/late/duplicate fills, pending cancel/replace, not-found/UNKNOWN, reconnect and external activity. Record coverage/gap disposition without rewriting a proven component ... Initial comparison does not itself assert a defect").
Upstream: NautilusTrader v1.231.0, commit ${PIN}, a sparse read-only copy at ${UP} (folders nautilus_trader/model/orders, nautilus_trader/execution, nautilus_trader/live, crates/model/src/orders, crates/execution/src, crates/live/src, docs/concepts, tests/unit_tests/{execution,live,model/orders}). License LGPL-3.0: read it, never copy code into our project. Do NOT execute, import, build or install anything from it.
Native (ours): git repo ${NATIVE}; read files ONLY at ref ${NREF} with \`git -C ${NATIVE} show ${NREF}:<path>\` (the working tree may move). Main native areas: src/trader_domain/exec_machine.py (order state machine), src/trader/execution/oms.py, src/trader/execution/dispatch.py, src/trader/execution/ejournal.py, src/trader_domain/exec_journal.py, src/trader/recon/{recon,recovery,repairs,account}.py, src/trader_domain/recon_model.py, venue_gap.py, venue_amend.py, order_book.py, adapters under src/trader/adapters/{binance,bybit,okx}, and tests under tests/unit/execution, tests/unit/recon (find exact files with git grep at ${NREF}).
Rules: READ ONLY. No edits, no tests, no Docker, no network beyond what is already local, no credential files. Every claim needs anchors: upstream {path, node (function/class/doc heading), start, end} at the pin, and native {path, node, start, end} at ${NREF}, plus for native anchors the sha256 of the exact source lines start..end (UTF-8, as read from git show; compute with C:/Python314/python.exe -I). State what each side does, measured from the code/tests/docs, not from memory. For each subject decide: NATIVE_COVERS (our control covers the case, name the control and its test), NATIVE_STRONGER, DIFFERENT_BY_DESIGN (say why ours is intentional, e.g. exchange is the source of truth, fail-closed UNKNOWN), or POSSIBLE_GAP (a case upstream handles that we do not, with the exact missing behaviour and why it matters; this is a finding for the owner, not a defect claim). Proposed disposition per row: REFERENCE_ONLY (useful comparison we keep as reference) or NOT_SELECTED (an upstream mechanism we deliberately do not adopt, with rationale). Never propose installing, running or porting upstream code, a second engine, a Rust rewrite or letting a simulator override exchange reconciliation.`

const TOPICS = [
  { key: 'ids', focus: 'Client and venue order identity: client order id generation/uniqueness/length limits, venue id assignment, mapping both ways, ids across restarts, duplicate client id rejection, scope (per account/instrument/venue), what happens when the venue id arrives late or never.' },
  { key: 'fills', focus: 'Acknowledgement versus fill ordering and fill facts: fill before ack, ack after fill, partial fills and cumulative quantity/average price, overfill detection, duplicate trade ids, late fills after a terminal state, fill after cancel acknowledged, conflicting quantities between REST and stream.' },
  { key: 'cancel_replace', focus: 'Pending cancel and pending replace/amend: states (PENDING_CANCEL, PENDING_UPDATE), cancel rejected, cancel-fill race, amend acknowledged versus fill during amend, what state is restored on reject, idempotence of repeated cancels.' },
  { key: 'unknown', focus: 'Not-found and UNKNOWN handling: order status query returns not found, timeouts with no answer, in-flight order checks and their intervals, how long until an order is declared lost/expired, what is inferred versus fail-closed, interaction with the e-journal/dispatch of a possibly-sent order.' },
  { key: 'reconnect_external', focus: 'Reconnect and external activity: startup and periodic reconciliation (order/fill/position status reports, mass status), stream gap handling and resync, orders or fills on the account that our system did not create (external orders), inferred/synthetic fills to close position gaps, position mismatch handling and halting.' },
]

const ROWS = {
  type: 'object',
  properties: {
    topic: { type: 'string' },
    rows: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          subject: { type: 'string' },
          upstream_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' } }, required: ['path', 'node', 'start', 'end'] } },
          native_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' }, segment_sha256: { type: 'string' } }, required: ['path', 'node', 'start', 'end', 'segment_sha256'] } },
          upstream_behaviour: { type: 'string' },
          native_behaviour: { type: 'string' },
          native_tests: { type: 'array', items: { type: 'string' } },
          coverage: { type: 'string', enum: ['NATIVE_COVERS', 'NATIVE_STRONGER', 'DIFFERENT_BY_DESIGN', 'POSSIBLE_GAP'] },
          gap_detail: { type: 'string' },
          disposition: { type: 'string', enum: ['REFERENCE_ONLY', 'NOT_SELECTED'] },
          rationale: { type: 'string' },
        },
        required: ['subject', 'upstream_anchors', 'native_anchors', 'upstream_behaviour', 'native_behaviour', 'native_tests', 'coverage', 'gap_detail', 'disposition', 'rationale'],
      },
    },
    open_questions: { type: 'string' },
  },
  required: ['topic', 'rows'],
}

const VERDICT = {
  type: 'object',
  properties: {
    checked_rows: { type: 'integer' },
    wrong_anchors: { type: 'array', items: { type: 'string' } },
    wrong_claims: { type: 'array', items: { type: 'string' } },
    coverage_corrections: { type: 'array', items: { type: 'string' } },
    missed_subjects: { type: 'array', items: { type: 'string' } },
    overall: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_CORRECTIONS', 'REJECT'] },
  },
  required: ['checked_rows', 'wrong_anchors', 'wrong_claims', 'coverage_corrections', 'missed_subjects', 'overall'],
}

const out = await pipeline(
  TOPICS,
  t => agent(`${COMMON}\n\nYour topic: ${t.key}. Focus: ${t.focus}\nProduce 3 to 7 rows, each a distinct subject inside this topic, most important first.`, { label: `compare:${t.key}`, phase: 'Compare', schema: ROWS }),
  (r, t) => r ? agent(`${COMMON}\n\nYou are an independent skeptic for topic ${t.key}. Re-open every anchor (upstream file at the pin, native via git show at ${NREF}) and recompute each native segment_sha256. Try to REFUTE each row: wrong line ranges or nodes, a behaviour claim the code does not support, a NATIVE_COVERS without a real control/test, a POSSIBLE_GAP that our code actually handles (or a real gap labelled covered), a disposition that would adopt upstream code. Also name important subjects of the topic the rows missed. Rows (JSON):\n${JSON.stringify(r)}`, { label: `verify:${t.key}`, phase: 'Verify', schema: VERDICT }).then(v => ({ key: t.key, compare: r, verdict: v })) : null,
)
return out.filter(Boolean)
