export const meta = {
  name: 'nautilus-p5-finalize',
  description: 'Apply the skeptics corrections to each topic and produce final anchored NautilusTrader reference rows, then a completeness critic',
  phases: [
    { title: 'Finalize', detail: 'one agent per topic merges rows + verdict into corrected final rows' },
    { title: 'Critic', detail: 'one agent checks coverage of the plan scope and consistency' },
  ],
}

const RAW = 'C:/Users/NSDAA/CRYPTO/.cache/external-components-20261107/nautilus-20261108/current-p5/RAW_COMPARE_AND_VERIFY.json'
const UP = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/ext-naut/repo'
const NREF = '45110e967c8263075d059e24e138f4ae2b7b3a8c'
const COMMON = `Context: a READ-ONLY Phase 5 reference qualification of NautilusTrader v1.231.0 (commit 27a8e54e7ac3c57d6cbf8891f0283dfbaee97317, LGPL-3.0, sparse copy at ${UP}) against our native OMS/Recon at git ref ${NREF} in C:/Users/NSDAA/CRYPTO (read native files only with git -C C:/Users/NSDAA/CRYPTO show ${NREF}:<path>). The file ${RAW} holds, per topic, the comparer's rows and an independent skeptic's verdict (wrong anchors, wrong claims, coverage corrections, missed subjects). READ ONLY: no edits except none at all (you return JSON), no tests, no installs, nothing executed from upstream. Native segment_sha256 = sha256 of the exact lines start..end from git show, each line with its LF (compute with C:/Python314/python.exe -I). Coverage labels: NATIVE_COVERS, NATIVE_STRONGER, DIFFERENT_BY_DESIGN, POSSIBLE_GAP (a finding for the existing owner, never a defect claim). Dispositions: REFERENCE_ONLY or NOT_SELECTED (never adoption of upstream code, a second engine, a Rust rewrite or simulator-over-exchange). Write plainly, no internal jargon beyond identifiers.`

const TOPICS = ['ids', 'fills', 'cancel_replace', 'unknown', 'reconnect_external']

const FINAL = {
  type: 'object',
  properties: {
    topic: { type: 'string' },
    rows: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          subject: { type: 'string' },
          coverage: { type: 'string', enum: ['NATIVE_COVERS', 'NATIVE_STRONGER', 'DIFFERENT_BY_DESIGN', 'POSSIBLE_GAP'] },
          disposition: { type: 'string', enum: ['REFERENCE_ONLY', 'NOT_SELECTED'] },
          upstream_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' } }, required: ['path', 'node', 'start', 'end'] } },
          native_anchors: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, node: { type: 'string' }, start: { type: 'integer' }, end: { type: 'integer' }, segment_sha256: { type: 'string' } }, required: ['path', 'node', 'start', 'end', 'segment_sha256'] } },
          native_tests: { type: 'array', items: { type: 'string' } },
          measured_comparison: { type: 'string' },
          owner_finding: { type: 'string', description: 'for POSSIBLE_GAP: exact missing behaviour, why it matters, which existing native owner area; else empty' },
          rationale: { type: 'string' },
          corrections_applied: { type: 'string' },
        },
        required: ['subject', 'coverage', 'disposition', 'upstream_anchors', 'native_anchors', 'native_tests', 'measured_comparison', 'owner_finding', 'rationale', 'corrections_applied'],
      },
    },
  },
  required: ['topic', 'rows'],
}

const CRITIC = {
  type: 'object',
  properties: {
    scope_items_covered: { type: 'array', items: { type: 'object', properties: { item: { type: 'string' }, covered_by: { type: 'string' } }, required: ['item', 'covered_by'] } },
    uncovered_scope_items: { type: 'array', items: { type: 'string' } },
    contradictions_between_topics: { type: 'array', items: { type: 'string' } },
    duplicate_rows: { type: 'array', items: { type: 'string' } },
    unsupported_claims_spotted: { type: 'array', items: { type: 'string' } },
    verdict: { type: 'string', enum: ['COMPLETE', 'COMPLETE_WITH_NOTES', 'INCOMPLETE'] },
  },
  required: ['scope_items_covered', 'uncovered_scope_items', 'contradictions_between_topics', 'duplicate_rows', 'unsupported_claims_spotted', 'verdict'],
}

const finals = await parallel(TOPICS.map(t => () => agent(`${COMMON}\n\nTopic: ${t}. Read that topic's entry in ${RAW}. Produce the FINAL rows: start from the comparer's rows, apply EVERY skeptic wrong_claim, wrong_anchor and coverage_correction (re-open the code to confirm each correction before applying it; if a correction is itself wrong, keep the row and say so in corrections_applied), and add a row for each important missed subject the skeptic named (with your own verified anchors). Merge or split rows as the corrections require. Keep each native anchor's segment_sha256 recomputed. 4 to 9 rows.`, { label: `finalize:${t}`, phase: 'Finalize', schema: FINAL })))
const ok = finals.filter(Boolean)
const critic = await agent(`${COMMON}\n\nYou are the completeness critic. The plan scope is exactly: "client/venue IDs, acknowledgement/fill order, partial/late/duplicate fills, pending cancel/replace, not-found/UNKNOWN, reconnect and external activity". Check that every scope item is covered by at least one final row, that no two topics contradict each other on the same native control (for example one says a control exists and another says it does not), list duplicate rows across topics, and spot claims with no anchor. Spot-check at least 8 native anchors by recomputing their segment_sha256. Final rows (JSON):\n${JSON.stringify(ok)}`, { label: 'critic', phase: 'Critic', schema: CRITIC })
return { finals: ok, critic }
