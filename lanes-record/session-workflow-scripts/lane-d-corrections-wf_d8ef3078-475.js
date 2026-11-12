export const meta = {
  name: 'lane-d-corrections',
  description: 'Apply the fidelity reviewers corrections to the lane-D VERIFICATION sections (append-only addenda), one agent per plan group',
  phases: [{ title: 'Correct', detail: 'one agent per group, append-only' }],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const GROUPS = [
  { key: 'mv-kr', plans: ['mv-design', 'kr-design'] }, { key: 'brain', plans: ['brain-design'] },
  { key: 'p10-p12', plans: ['p10-design', 'p12-design'] }, { key: 'p17-linux', plans: ['p17-design', 'linux-design'] },
  { key: 'si', plans: ['si-design'] }, { key: 'fv', plans: ['fv-design'] },
]
phase('Correct')
const out = await parallel(GROUPS.map(g => () => agent(`You correct the lane-D fact verification for group ${g.key}. Read the reviewer findings for this group in ${MAIN}/.cache/verify-20261023/review-findings.json (entry "group": "${g.key}"), the group's files in ${MAIN}/.cache/verify-20261023/${g.key}/ (INDEX.md and per-fact files), and the appended "VERIFICATION 2026-10-23 (lane D)" section at the end of ${g.plans.map(p => `${MAIN}/.cache/${p}/PLAN.md`).join(', ')}. For each finding: check it yourself against the OFFICIAL source (ToolSearch "select:WebSearch,WebFetch"; quotes at most 25 words; URL and date 2026-10-23); decide REAL or REJECTED. Then: (1) fix the per-fact files and INDEX.md under ${MAIN}/.cache/verify-20261023/${g.key}/ in place (these are evidence files, edit with Python via Bash; keep a copy of each original under ${MAIN}/.cache/verify-20261023/${g.key}/pre-review/); (2) APPEND to the end of each affected plan a subsection "VERIFICATION 2026-10-23 (lane D) — review corrections" listing each REAL correction (fact, corrected verdict, URL, what plan text it changes) and each REJECTED finding with the reason; never rewrite earlier lines; back up the plan bytes first to ${MAIN}/.cache/verify-20261023/${g.key}/backup-r2/<plan>.md and verify afterwards that the plan equals backup + appended text. Do not edit tracked files; no git writes; no router/account action. Return a short summary.`, { label: `correct:${g.key}`, phase: 'Correct', schema: { type: 'object', properties: { real: { type: 'number' }, rejected: { type: 'number' }, summary: { type: 'string' } }, required: ['real', 'rejected', 'summary'] } })))
return out
