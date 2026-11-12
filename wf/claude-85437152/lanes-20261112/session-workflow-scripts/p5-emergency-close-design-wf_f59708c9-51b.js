export const meta = {
  name: 'p5-emergency-close-design',
  description: 'Design the native PAPER emergency reduce-only close that discharges PROTECT_FILL after a restart',
  phases: [
    { title: 'Map', detail: 'four read-only source maps on 04e44aca' },
    { title: 'Design', detail: 'one implementation design with exact hunks per file' },
    { title: 'Challenge', detail: 'three adversarial reviews' },
    { title: 'Revise', detail: 'one revision answering every finding, then a final check' },
  ],
}
const HEAD = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
const ABI = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-primary-receiver/PROTECTION_ABI_ANSWER_RESULT.json'
const PROP = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/PROTECTION_PRODUCER_PROPOSAL.json'
const NOTES = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-primary-receiver/ROOT_MESSAGES_NOTES.md'
const MODEL = 'opus'
const CTX = `Context: Phase 5, native PAPER trading on the project's own simulated venue (never LIVE, no exchange write). After a fill, the PRIMARY_OBSERVED event carries a PROTECT_FILL effect debt. The unchanged Guard/ProtectionDesk (src/trader/execution/protection.py, guard.py) must place and three-way verify a reduce-only stop within the first-fill deadline (protect.verify_deadline_ms 5000 ms, config/keys.py:2701-2705, never extended, protection.py:758-767); when the deadline passes or protection fails it goes to _emergency (protection.py:809-812): a reduce-only EMERGENCY close (flatten) plus cancel of working orders/algos. The plan says the same (.cache/p5-design/PLAN.md E12 1511-1537). At a restart that deadline has always passed, so every pending PROTECT_FILL debt needs the emergency close; native PAPER has NO journal role for it today, so recovery stays held forever (BLOCKING finding of the ABI review in ${ABI}).
Ownership (docs/HANDOFF.md on origin/main): Claude 85437152 owns the shared native PAPER files paper_order_records.py, paper_financial_source.py, risk/native_paper.py, store/repos/paper.py, paper_risk.py, paper_runtime.py, paper_service.py and the new paper_primary_effects.py. Root's protection agent owns new paper_protection.py / paper_protection_records.py and the venue.py lease for the reducing emergency submit_order and cancel_order/cancel_algo hooks; Root's nonflat agent owns paper_recovery.py + paper_prepared.py + new paper_nonflat_recovery.py. Unchanged: execution/protection.py, guard.py, exec_plan.py, every PRIMARY/ENTRY guard, LIVE paths. Root's messages: ${NOTES}. Protection proposal: ${PROP}. The ABI answer and its review: ${ABI}.
Rules: no new authority beyond a distinct issued REDUCING role; no renewed deadline; no SETTING parent; no ENTRY admission; reduce-only only; same-Writer journal and replay; UNKNOWN never treated as success or as empty; INDETERMINATE dispatch rows must be resolved by genuine QUERY evidence, never by fiat; nothing that weakens an original refusal. Measure, never guess; cite file:line on ${HEAD}.
You start in your own isolated worktree: git fetch origin && git checkout --detach ${HEAD}. READ-ONLY: no commit, push or edit. No Docker, router, network, secrets or credential files.`
const MAP = { type: 'object', properties: { findings: { type: 'string' }, signatures: { type: 'array', items: { type: 'string' } }, open_questions: { type: 'array', items: { type: 'string' } } }, required: ['findings', 'signatures', 'open_questions'] }

phase('Map')
const maps = (await parallel([
  () => agent(`${CTX}
TASK E1, THE DESK'S EMERGENCY PATH: trace ProtectionDesk._emergency and everything it calls (emergency close order shape: side, quantity or close-position, reduce-only, client id derivation, purpose/DispatchPurpose, envelope; cancel of working orders and algos; verification of the close (_verify_close, order_by_client_id) and its deadlines; what it writes to its checkpoint; how it ends: FLAT, failed, escalated). List every port/write/read it uses with exact signatures and what ExecEngine.submit_system does for it (TX1/TX2, dispatch rows, purposes). State exactly which calls the native PAPER path must accept for the emergency role and which it must refuse.`, { label: 'E1:desk-emergency', phase: 'Map', schema: MAP, isolation: 'worktree', model: MODEL }),
  () => agent(`${CTX}
TASK E2, NATIVE JOURNAL ROLES: map how native PAPER issues and authenticates journal roles today: the PRIMARY economic actor (NativePaperOrderRecords, issuer at risk/native_paper.py ~4911-5041), the SYSTEM actor for SETTING_LEVERAGE (paper_order_records.py ~1123/1220, prepare_native_paper_system ~1011), DispatchPurpose values, how a dispatch row moves SENT -> OUTCOME/NOT_SENT/INDETERMINATE, how its reduction and replay work in paper.py/_consume and paper_risk.py, and the closed censuses (store-method list ~4569-4597, issuer module/name lists). Then state the minimal set of additions for a distinct issued EMERGENCY reducing role (close + cancels) with replay, and exactly where each goes, without widening SETTING or PRIMARY.`, { label: 'E2:journal-roles', phase: 'Map', schema: MAP, isolation: 'worktree', model: MODEL }),
  () => agent(`${CTX}
TASK E3, VENUE AND SOURCE BRIDGE FOR WRITES: map how PaperVenue handles submit_order with reduce_only / close semantics and cancel_order / cancel_algo (src/trader/adapters/paper/venue.py), the envelope check in _write (~867-874), how a PRIMARY write is handed through the Source (submit_economic / economic_in_task / _run_economic in paper_financial_source.py) and what an EMERGENCY reducing write needs from the Source (fences: actor, task, lease, deadline, machine snapshot) and from the venue side (the hooks the protection agent owns). Give exact signatures for an emergency write bridge and a cancel bridge in the Source, and the exact venue hunks to request from the protection agent.`, { label: 'E3:write-bridge', phase: 'Map', schema: MAP, isolation: 'worktree', model: MODEL }),
  () => agent(`${CTX}
TASK E4, RECOVERY AND DISCHARGE: map how S9 operating recovery (paper_recovery.py, paper_service.py startup, restore_startup_risk / restore_startup_state) treats pending PRIMARY effects, INDETERMINATE or SENT dispatch rows and nonzero positions; what a FLAT readback must prove to discharge PROTECT_FILL (position zero from the genuine venue read at the current Saved, ledger reduce-only fills covering the filled quantity, no working orders/algos left); and how the emergency close's own dispatch must end (OUTCOME by QUERY evidence) so S9 is not wedged. Include what the nonflat agent's integration.patch (a6fcbe0e, path under .cache/p6-full-closure/native-execution-prerequisites-20261107/.../nonflat-recovery-v1/claude-integration-v2/) expects from Claude's files, if you can find it read-only.`, { label: 'E4:recovery-discharge', phase: 'Map', schema: MAP, isolation: 'worktree', model: MODEL }),
])).filter(Boolean)
log(`maps: ${maps.length}/4`)

phase('Design')
const DESIGN = { type: 'object', properties: { design_markdown: { type: 'string' }, hunks_by_file: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, owner: { type: 'string' }, change: { type: 'string' } }, required: ['file', 'owner', 'change'] } }, tests: { type: 'array', items: { type: 'string' } }, handoff_text: { type: 'string', description: 'at most 2000 characters for Root' }, decisions_needed: { type: 'array', items: { type: 'string' } }, blockers: { type: 'array', items: { type: 'string' } } }, required: ['design_markdown', 'hunks_by_file', 'tests', 'handoff_text', 'decisions_needed', 'blockers'] }
const designPrompt = (extra) => `${CTX}
TASK DESIGN: from the maps below (verify what you rely on against ${HEAD}), design the native PAPER EMERGENCY reduce-only close: (1) the distinct issued reducing role (issuer, actor, lease from the persisted PRIMARY debt and its expired first-fill deadline, never renewed); (2) journal reduction and same-Writer replay of the emergency close and cancel dispatches; (3) the Source write and cancel bridges with fences, and the exact venue hunks requested from the protection agent; (4) terminal resolution of each emergency dispatch by genuine QUERY evidence, so no INDETERMINATE row wedges S9; (5) the FLAT readback that discharges PROTECT_FILL inside the completion WRITE; (6) startup order: where the emergency close runs relative to the receiver stage, protection and S9 operating restore, and the reciprocal exclusion; (7) hunks per file with owner; (8) the full test list on the real Store/Writer and real producers (filled PRIMARY -> restart -> deadline passed -> emergency close -> FLAT -> discharge -> S9 restore; cancel/timeout/unknown outcomes; replay after crash at each step; refusals: non-reducing, wrong actor, renewed deadline, SETTING/ENTRY reuse), each control with a mutant; (9) decisions Root must take and blockers.${extra}
MAPS: ${JSON.stringify(maps).slice(0, 90000)}`
const design = await agent(designPrompt(''), { label: 'design', phase: 'Design', schema: DESIGN, isolation: 'worktree', model: MODEL })

phase('Challenge')
const REVIEW = { type: 'object', properties: { verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] }, issue: { type: 'string' }, evidence: { type: 'string' }, change: { type: 'string' } }, required: ['severity', 'issue', 'evidence', 'change'] } } }, required: ['verdict', 'findings'] }
const LENSES = [
  'FINANCIAL SAFETY AND AUTHORITY: any path that can increase exposure, send a non-reduce-only order, reuse SETTING or ENTRY authority, renew a deadline, discharge PROTECT_FILL without a genuine FLAT readback, or turn UNKNOWN into success.',
  'DURABILITY, REPLAY AND RECOVERY: crash at every step, lost ACK, replay from the journal, INDETERMINATE rows, S9 wedging, races with protection and the receiver stage, startup ordering, retirement of retained tasks.',
  'CONTRACT FIDELITY AND TESTABILITY: does every cited function/line/census exist on the head; are the venue hunks really needed and minimal; closed grammars and pins forgotten; tests that cannot fail or use fake producers.',
]
const challenge = async (d, round) => (await parallel(LENSES.map((lens, i) => () => agent(`${CTX}
TASK ADVERSARIAL REVIEW (round ${round}), lens: ${lens}
Verify against ${HEAD}; try hard to break it. Design:
${JSON.stringify(d).slice(0, 90000)}`, { label: `challenge${round}:${i + 1}`, phase: 'Challenge', schema: REVIEW, isolation: 'worktree', model: MODEL })))).filter(Boolean)
const reviews1 = design ? await challenge(design, 1) : []
const must = reviews1.flatMap(r => r.findings.filter(f => f.severity !== 'MINOR'))
log(`round 1: ${reviews1.length} reviews, ${must.length} blocking/major findings`)

phase('Revise')
let revised = design
let reviews2 = []
if (design && must.length) {
  revised = await agent(designPrompt(`
REVISION: the design below was reviewed; answer EVERY blocking/major finding with a change or with measured evidence that it is wrong. Keep what was sound.
PREVIOUS DESIGN: ${JSON.stringify(design).slice(0, 60000)}
FINDINGS: ${JSON.stringify(must).slice(0, 30000)}`), { label: 'revise', phase: 'Revise', schema: DESIGN, isolation: 'worktree', model: MODEL })
  reviews2 = revised ? await challenge(revised, 2) : []
}
return { maps, design, reviews1, revised, reviews2 }
