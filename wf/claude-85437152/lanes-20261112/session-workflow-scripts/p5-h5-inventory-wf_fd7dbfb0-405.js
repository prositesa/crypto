export const meta = {
  name: 'p5-h5-inventory',
  description: 'P5 H5 mutation round: build the exact row inventory with existing kill evidence, then a completeness check',
  phases: [
    { title: 'Inventory', detail: 'every M5, F, H1-H4 and gate mutation row with target, killing test and evidence' },
    { title: 'Critic', detail: 'completeness and accuracy check against the plans' },
  ],
}
const ROOT = 'C:/Users/NSDAA/CRYPTO'
const OUT = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/h5'
const ROW = { type: 'object', properties: {
  id: { type: 'string' }, group: { type: 'string', enum: ['M5', 'F', 'H1', 'H2', 'H3', 'H4', 'GATE', 'E1-NEW', 'OTHER'] },
  fault: { type: 'string', description: 'the mutation, one line' },
  target: { type: 'string', description: 'source file::function (or test-only) the mutant changes' },
  killing_test: { type: 'string', description: 'designated killing test node id from the plan, or "" if the plan names none' },
  test_exists: { type: 'boolean', description: 'the killing test node exists in the train-3 tree' },
  evidence: { type: 'string', description: 'existing in-suite mutation test / campaign receipt proving the kill (path::test or .cache path), or ""' },
  status: { type: 'string', enum: ['KILL_PROVEN_IN_SUITE', 'KILL_RECEIPT_ON_FILE', 'NEEDS_RUN', 'TEST_MISSING', 'OWNER_OTHER', 'UNKNOWN'] },
  owner_note: { type: 'string' } }, required: ['id', 'group', 'fault', 'target', 'killing_test', 'status'] }
const INV = { type: 'object', properties: {
  rows: { type: 'array', items: ROW },
  sources: { type: 'array', items: { type: 'string' }, description: 'plan sections and files read' },
  counts: { type: 'object' }, notes: { type: 'string' } }, required: ['rows', 'sources', 'notes'] }

phase('Inventory')
const inv = await agent(`Read-only inventory for Phase 5 task H5 (mutation round). Do not edit tracked files, commit or run Docker. Work from the train-3 tree: git -C ${ROOT} fetch origin; use 'git -C ${ROOT} show origin/claude/train-20261106c:<path>' (or a detached worktree YOU create under ${OUT}/tree and remove at the end) to read files; it contains main + H1/H2/H4 (merged) + SI5, H3, Recon, SI8.
H5 definition (.cache/p5-design/PLAN.md line ~1815, in ${ROOT}): "Every M5-01..M5-94 row of the test strategy, F-01..F-07, and every H1-H4 mutation (at least 25 new): one line each with the killing test id. Survivors are fixed in the tests." Plus line ~2300 "H5 adds the gate mutations" (the SI safe-box gate; .cache/si-design/PLAN.md lists SI mutation rows per SI task, e.g. SI5 mutations) and the E1 clarification near lines 1095-1180 (four NEW adopted E1 IDs replace undocumented E1 slots; E1/E2 campaign rules; those IDs are cited, never old IDs as recovered).
Build ONE row per mutation:
- M5-01..M5-94 from the test-strategy table(s) in .cache/p5-design/PLAN.md (and any amendment that replaced rows): id, fault, target, designated killing test id.
- F-01..F-07 likewise.
- H1, H2, H3, H4 mutations: from tests/hardening/h1..h4 (mutation test files, mutants.py, catalogue.py) and their REPORTs in ${ROOT}/.cache/hardening/h1..h4/REPORT.md: each mutant id with the in-suite test that kills it (these are in-suite proofs).
- GATE mutations: the safe-box gate mutation rows the SI plan (and SI5/SI6/SI7/SI8 tasks) name, with killing tests, and in-suite mutation tests already in tests/safebox (e.g. test_mutations.py files, mutants named in tests).
- E1-NEW: the four NEW adopted E1 ids and any E2 ids named by the clarification, with their status as the plan states (UNKNOWN labels stay UNKNOWN; ROOT native release required -> status OWNER_OTHER with owner_note).
For each row check whether the killing test node exists in the train-3 tree (grep the def), and look for existing kill evidence: an in-suite mutation test that applies that mutant and asserts the kill, or a campaign receipt under ${ROOT}/.cache (search .cache/p5-design, .cache/continuation-20261024/phase5-continuation, .cache/hardening, .cache/mutation* etc. for the row id). Set status accordingly; do not claim a kill without evidence.
Write the full result also to ${OUT}/inventory.json (mkdir -p; UTF-8). Return the structured result.`, { label: 'inventory', phase: 'Inventory', schema: INV })

phase('Critic')
const crit = await agent(`Completeness and accuracy critic (read-only; no edits/commits/Docker) for a Phase 5 H5 mutation inventory written to ${OUT}/inventory.json (also below, possibly truncated). Check against ${ROOT}/.cache/p5-design/PLAN.md (H5 at ~1815, test strategy M5 rows, F-01..F-07, E1 clarification ~1095-1180, line ~2300 gate mutations), ${ROOT}/.cache/si-design/PLAN.md (gate mutation rows), tests/hardening/h1..h4 and ${ROOT}/.cache/hardening/h*/REPORT.md, using the train-3 tree (git -C ${ROOT} show origin/claude/train-20261106c:<path>).
Find: missing rows (any M5 id 01..94 absent, any F id, any H-suite mutant, any gate mutation row), duplicated or mis-attributed rows, wrong killing test ids, claimed evidence that does not exist or does not actually apply that mutant, statuses that overclaim. Return the corrections as a list and a corrected count summary.
Inventory: ${JSON.stringify(inv).slice(0, 60000)}`, { label: 'critic', phase: 'Critic', schema: { type: 'object', properties: {
  missing: { type: 'array', items: { type: 'string' } }, wrong: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, problem: { type: 'string' }, correction: { type: 'string' } }, required: ['id', 'problem', 'correction'] } },
  summary: { type: 'string' } }, required: ['missing', 'wrong', 'summary'] } })
return { inv, crit }
