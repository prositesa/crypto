export const meta = {
  name: 'nautilus-p5-reconcile',
  description: 'Resolve cross-topic contradictions, add the missing replace comparison, consolidate deduplicated NautilusTrader rows and verify',
  phases: [
    { title: 'Resolve', detail: 'contradictions/unsupported claims resolver and replace-row writer' },
    { title: 'Consolidate', detail: 'one deduplicated final row set' },
    { title: 'Check', detail: 'independent check of resolutions and anchors' },
  ],
}

const FIN = 'C:/Users/NSDAA/CRYPTO/.cache/external-components-20261107/nautilus-20261108/current-p5/FINAL_ROWS_AND_CRITIC.json'
const UP = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/ext-naut/repo'
const NREF = '45110e967c8263075d059e24e138f4ae2b7b3a8c'
const COMMON = `Context: a READ-ONLY Phase 5 reference qualification of NautilusTrader v1.231.0 (commit 27a8e54e7ac3c57d6cbf8891f0283dfbaee97317, LGPL-3.0, sparse read-only copy at ${UP}) against our native OMS/Recon at git ref ${NREF} in C:/Users/NSDAA/CRYPTO (read native files ONLY with git -C C:/Users/NSDAA/CRYPTO show ${NREF}:<path>; git grep at that ref is allowed). ${FIN} holds "finals" (5 topics x 9 rows) and a "critic" with uncovered scope, HARD contradictions, duplicates and unsupported claims. READ ONLY, return JSON only: no edits, tests, installs, or upstream execution. Native segment_sha256 = sha256 of lines start..end from git show, each line with its LF (C:/Python314/python.exe -I). Coverage: NATIVE_COVERS, NATIVE_STRONGER, DIFFERENT_BY_DESIGN, POSSIBLE_GAP (finding for the owner, never a defect claim). Disposition: REFERENCE_ONLY or NOT_SELECTED. A runtime claim ("the system does X at runtime") needs a src producer/caller anchor; if only the machine rule exists, say "machine rule only, no runtime producer at this ref". Plain words.`

const RESOLUTION = {
  type: 'object',
  properties: {
    contradictions: { type: 'array', items: { type: 'object', properties: { claim_pair: { type: 'string' }, measured_truth: { type: 'string' }, evidence_anchors: { type: 'array', items: { type: 'string' } }, which_rows_change: { type: 'string' } }, required: ['claim_pair', 'measured_truth', 'evidence_anchors', 'which_rows_change'] } },
    unsupported: { type: 'array', items: { type: 'object', properties: { claim: { type: 'string' }, action: { type: 'string', enum: ['ANCHOR_ADDED', 'CLAIM_CORRECTED', 'CLAIM_REMOVED'] }, detail: { type: 'string' } }, required: ['claim', 'action', 'detail'] } },
    label_decisions: { type: 'array', items: { type: 'string' } },
  },
  required: ['contradictions', 'unsupported', 'label_decisions'],
}
const ROW = {
  type: 'object',
  properties: {
    subject: { type: 'string' }, coverage: { type: 'string', enum: ['NATIVE_COVERS', 'NATIVE_STRONGER', 'DIFFERENT_BY_DESIGN', 'POSSIBLE_GAP'] }, disposition: { type: 'string', enum: ['REFERENCE_ONLY', 'NOT_SELECTED'] },
    upstream_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' } }, required: ['path', 'node', 'start', 'end'] } },
    native_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' }, segment_sha256: { type: 'string' } }, required: ['path', 'node', 'start', 'end', 'segment_sha256'] } },
    native_tests: { type: 'array', items: { type: 'string' } }, measured_comparison: { type: 'string' }, owner_finding: { type: 'string' }, rationale: { type: 'string' },
  },
  required: ['subject', 'coverage', 'disposition', 'upstream_anchors', 'native_anchors', 'native_tests', 'measured_comparison', 'owner_finding', 'rationale'],
}
const REPLACE = { type: 'object', properties: { rows: { type: 'array', items: ROW } }, required: ['rows'] }
const CONSOLIDATED = { type: 'object', properties: { rows: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, topic: { type: 'string' }, merged_from: { type: 'array', items: { type: 'string' } }, ...ROW.properties }, required: ['id', 'topic', 'merged_from', ...ROW.required] } } }, required: ['rows'] }
const CHECK = { type: 'object', properties: { contradictions_left: { type: 'array', items: { type: 'string' } }, duplicates_left: { type: 'array', items: { type: 'string' } }, anchors_spot_checked: { type: 'integer' }, anchor_mismatches: { type: 'array', items: { type: 'string' } }, runtime_claims_without_producer: { type: 'array', items: { type: 'string' } }, scope_uncovered: { type: 'array', items: { type: 'string' } }, verdict: { type: 'string', enum: ['READY_FOR_ROOT_REVIEW', 'NEEDS_FIXES'] } }, required: ['contradictions_left', 'duplicates_left', 'anchors_spot_checked', 'anchor_mismatches', 'runtime_claims_without_producer', 'scope_uncovered', 'verdict'] }

const [res, rep] = await parallel([
  () => agent(`${COMMON}\n\nResolve EVERY item in critic.contradictions_between_topics and critic.unsupported_claims_spotted by measuring the code (both the native ref and the upstream copy). For each contradiction state the measured truth with anchors and which rows must change. For each unsupported claim either add a verified anchor, correct the claim, or remove it. Decide the label conflicts (one label per shared upstream mechanism + native control) with a reason.`, { label: 'resolve', phase: 'Resolve', schema: RESOLUTION }),
  () => agent(`${COMMON}\n\nWrite the rows for the uncovered scope item "pending replace" exactly as critic.uncovered_scope_items describes: (1) the protective stop move (EX-50: place new, verify within protect.replace.max_gap_ms, cancel old by id, refuse without proven coexistence; src/trader/execution/protection.py around 1434-1441 and the ProtectionDesk docstring) versus upstream ModifyOrder/PENDING_UPDATE of a stop trigger; (2) the cancel-plus-new rpl replace of a normal order (exec_plan.py RPL role, EXECUTION.md -5026 fallback) versus upstream, including the race where the old cancel is still unknown while the rpl entry is sent, and whether any src code produces rpl replaces at this ref (git grep). 1 to 3 rows, fully anchored.`, { label: 'replace-rows', phase: 'Resolve', schema: REPLACE }),
])
const cons = await agent(`${COMMON}\n\nProduce ONE consolidated, deduplicated final row set from finals plus these resolutions and replace rows. Merge every duplicate the critic listed into a single row (list merged_from as "topic/subject"), apply every contradiction resolution, label decision and unsupported-claim action, add the replace rows, keep every anchor (recompute any native segment_sha256 you change). Give ids NT01.. in topic order ids, fills, cancel_replace, unknown, reconnect_external. Expect roughly 25 to 35 rows.\n\nRESOLUTIONS:\n${JSON.stringify(res)}\n\nREPLACE ROWS:\n${JSON.stringify(rep)}`, { label: 'consolidate', phase: 'Consolidate', schema: CONSOLIDATED })
const check = cons ? await agent(`${COMMON}\n\nIndependently check this consolidated row set: are all the critic's contradictions gone, any duplicates left, every scope item (client/venue IDs, acknowledgement/fill order, partial/late/duplicate fills, pending cancel/replace, not-found/UNKNOWN, reconnect and external activity) covered, any runtime claim without a src producer anchor? Recompute segment_sha256 for at least 12 native anchors spread across rows.\n\nROWS:\n${JSON.stringify(cons)}`, { label: 'check', phase: 'Check', schema: CHECK }) : null
return { resolutions: res, replace: rep, consolidated: cons, check }
