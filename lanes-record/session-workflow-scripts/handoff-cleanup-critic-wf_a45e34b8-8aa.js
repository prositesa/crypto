export const meta = {
  name: 'handoff-cleanup-critic',
  description: 'Check the cleaned HANDOFF loses no current fact: every removed or rewritten entry against the new file',
  phases: [{ title: 'Critic', detail: 'four critics, one per part of the removal archive' }],
}
const A = 'C:/Users/NSDAA/AppData/Local/Temp/c85/cleanup/apply'
const SCHEMA = {
  type: 'object',
  properties: {
    problems: { type: 'array', items: { type: 'object', properties: {
      snapshot_line: { type: 'integer' },
      kind: { type: 'string', enum: ['RESTORE_LINE', 'AMEND_REPLACEMENT', 'ADD_FACT_TO_LINE'] },
      lost_fact: { type: 'string', description: 'the exact current fact that would be lost, quoted from the original' },
      why_current: { type: 'string', description: 'evidence that it is still current (open PR, unmerged sha, no later entry superseding it)' },
      fix: { type: 'string', description: 'for AMEND_REPLACEMENT/ADD_FACT_TO_LINE: the exact text to add and where (quote the start of the target line in new_post.md); for RESTORE_LINE: nothing' },
    }, required: ['snapshot_line', 'kind', 'lost_fact', 'why_current', 'fix'] } },
    checked: { type: 'integer' },
  },
  required: ['problems', 'checked'],
}
const res = await parallel([0, 1, 2, 3].map(k => () => agent(`You are a completeness critic for a cleanup of the project's docs/HANDOFF.md (repo C:/Users/NSDAA/CRYPTO; read-only: git, gh "/c/Program Files/GitHub CLI/gh.exe" --repo prositesa/crypto and file reads only; write nothing).
The cleanup removed or rewrote entries that two earlier agents judged dead or stale. ${A}/archive_part${k}.md lists some of them: for each, the action (DELETE or REPLACE), the snapshot line, reason, evidence, the ORIGINAL text and, for REPLACE, the replacement. The proposed new HANDOFF is ${A}/new_post.md.
Rule (AGENTS.md section 4): HANDOFF keeps only what is true now, but must never lose a CURRENT fact of a LIVE task: an open task's current status/result on its current source, a current RED or blocker, a pending request still unanswered, a pending user-only act, an open dependency, the exact next step, or the only pointer to retained evidence of an open task. History of merged/finished/superseded work may go.
For EACH archived item: decide whether every current fact in its original is either (a) provably dead (merged/closed PR, superseded by a newer entry; verify) or (b) still present in new_post.md (grep it; for a REPLACE check the replacement too). Report ONLY real problems, each with the exact lost fact quoted and evidence it is current. Be strict but do not report history (older runs on older sources, merged sub-items). Count how many items you checked.`, { label: `critic:part${k}`, phase: 'Critic', schema: SCHEMA })))
return res
