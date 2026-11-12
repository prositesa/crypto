export const meta = {
  name: 'lane-d-verify-unverified',
  description: 'Lane D: verify every UNVERIFIED fact in the MV, KR, brain, P10, P12, P17, Linux, SAFE BOX and FV plans against official sources; append-only VERIFICATION sections; fidelity review',
  phases: [
    { title: 'Verify', detail: 'six research agents, official sources only' },
    { title: 'Review', detail: 'one fidelity reviewer per group' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const GROUPS = [
  { key: 'mv-kr', plans: ['mv-design', 'kr-design'] },
  { key: 'brain', plans: ['brain-design'] },
  { key: 'p10-p12', plans: ['p10-design', 'p12-design'] },
  { key: 'p17-linux', plans: ['p17-design', 'linux-design'] },
  { key: 'si', plans: ['si-design'] },
  { key: 'fv', plans: ['fv-design'] },
]
const RULES = `You verify UNVERIFIED facts in the project's design plans. Do not edit any tracked file, do not run git writes, sync_state.py, linux_gate.py or any test. Load web tools with ToolSearch "select:WebSearch,WebFetch"; use OFFICIAL sources only (vendor/exchange API docs, help centers, official announcements, official product pages, RFCs, original papers); quote at most 25 words per source; give the URL and access date (2026-10-23). Do not log in anywhere, do not create accounts, no router or account action. A fact that can only be settled by the user's own account, key, router or a live drill is marked "NOT WEB-VERIFIABLE (needs <what>)" and left for that step. Country availability is not researched (the user says all four exchanges are allowed for him).`
const ITEM = { type: 'object', properties: { plan: { type: 'string' }, line: { type: 'string' }, fact: { type: 'string' }, verdict: { type: 'string', enum: ['VERIFIED', 'CONTRADICTED', 'STILL UNVERIFIED', 'NOT WEB-VERIFIABLE'] }, evidence: { type: 'string' }, plan_impact: { type: 'string' } }, required: ['plan', 'line', 'fact', 'verdict', 'evidence', 'plan_impact'] }
const OUT = { type: 'object', properties: { items: { type: 'array', items: ITEM }, files: { type: 'array', items: { type: 'string' } }, appended: { type: 'string' }, contradictions_needing_plan_change: { type: 'string' } }, required: ['items', 'files', 'appended', 'contradictions_needing_plan_change'] }
const FIND = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, item: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'item', 'problem', 'fix'] } }, verdict: { type: 'string' } }, required: ['findings', 'verdict'] }

phase('Verify')
const results = await pipeline(GROUPS,
  g => agent(`${RULES}\n\nYOUR PLANS: ${g.plans.map(p => `${MAIN}/.cache/${p}/PLAN.md`).join(', ')}. Find every line containing UNVERIFIED (grep, including appended amendments at the end). For each distinct fact: research it, decide the verdict, and say what it changes in the plan if anything. Write one markdown file per fact under ${WT}/.cache/verify-20261023/${g.key}/ (question, answer, URL, quote, date, verdict, plan line) and an INDEX.md. Then APPEND (append-only; keep the file's own line endings; back up the original bytes first to ${WT}/.cache/verify-20261023/${g.key}/backup/<plan>.md and check afterwards that the plan equals backup + appended text) to the END of each plan a section "VERIFICATION 2026-10-23 (lane D)" listing each fact with its verdict, URL and the plan line it settles; for CONTRADICTED facts state the corrected fact and which task text must change (do not rewrite the original lines). Use Python via Bash for the append (the editing tool may refuse those paths).`, { label: `verify:${g.key}`, phase: 'Verify', schema: OUT }),
  (r, g) => r ? agent(`${RULES}\n\nIndependent FIDELITY REVIEWER for verification group ${g.key}. Read ${WT}/.cache/verify-20261023/${g.key}/INDEX.md and its files, and the appended "VERIFICATION 2026-10-23 (lane D)" sections at the end of ${g.plans.map(p => `${MAIN}/.cache/${p}/PLAN.md`).join(', ')}. Re-check the 5 most load-bearing verdicts yourself on the official sources (especially every CONTRADICTED one). Confirm each plan equals its backup plus only the appended section (byte check with Python). Report wrong verdicts, unofficial sources, quotes over 25 words, or anything else changed. The researcher reported: ${JSON.stringify(r).slice(0, 20000)}`, { label: `review:${g.key}`, phase: 'Review', schema: FIND }).then(rv => ({ group: g.key, result: r, review: rv })) : null)
return results
