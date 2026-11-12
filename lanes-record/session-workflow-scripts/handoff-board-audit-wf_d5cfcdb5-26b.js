export const meta = {
  name: 'handoff-board-audit',
  description: 'Judge each HANDOFF work-board row DONE/PARTIAL/OPEN with git+gh evidence, then adversarially verify',
  phases: [
    { title: 'Judge', detail: 'one agent per chunk of ~28 rows, read-only git/gh evidence' },
    { title: 'Verify', detail: 'one skeptic per chunk tries to refute every DONE/PARTIAL verdict' },
  ],
}

const S = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad'
const COMMON = `
Project: canonical git checkout C:/Users/NSDAA/CRYPTO (GitHub prositesa/crypto). Shell is Git Bash on Windows.
gh is "/c/Program Files/GitHub CLI/gh.exe" (signed in, read-only use only). Prefix every git command with GIT_OPTIONAL_LOCKS=0.
Do NOT fetch, checkout, commit, push, edit or create any file in the repository. Do NOT run Docker, ssh, linux_gate.py,
sync_state.py, or any gh command that changes state. Never open credential/.env files or .claude/settings.local.json.
Inputs:
- HANDOFF snapshot taken at origin/main 2dc6fa117: ${S}/handoff_snapshot.md ("## Now (current entries only)" section
  holds the newest status lines; the work board is "## Work board"). Columns are | Task | Machine(owner) | State |.
- GitHub PR states: ${S}/prs.json (array of {number,state,mergedAt,headRefName,title,isDraft}; state OPEN/MERGED/CLOSED).
  CLOSED means closed WITHOUT merge.
Project rule: the board keeps ONE row per OPEN task; finished, merged and historical rows must be removed (git keeps
history). Many rows were left on the board after their work merged; the goal is to find exactly which ones are finished.
No phase from 5 to 20 is fully closed, so any row whose scope is a whole phase closure or a multi-phase programme is OPEN.
`

const JUDGE_SCHEMA = {
  type: 'object',
  properties: {
    rows: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          line: { type: 'integer' },
          task: { type: 'string' },
          owner: { type: 'string' },
          verdict: { type: 'string', enum: ['DONE', 'PARTIAL', 'OPEN'] },
          evidence: { type: 'string' },
          remaining: { type: 'string' },
        },
        required: ['line', 'task', 'owner', 'verdict', 'evidence', 'remaining'],
      },
    },
  },
  required: ['rows'],
}

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          line: { type: 'integer' },
          confirmed: { type: 'boolean' },
          final_verdict: { type: 'string', enum: ['DONE', 'PARTIAL', 'OPEN'] },
          final_remaining: { type: 'string' },
          reason: { type: 'string' },
        },
        required: ['line', 'confirmed', 'final_verdict', 'final_remaining', 'reason'],
      },
    },
  },
  required: ['verdicts'],
}

const chunks = [1, 2, 3, 4, 5]

const results = await pipeline(
  chunks,
  k => agent(`${COMMON}
Your chunk: ${S}/board_chunk_${k}.txt. Each entry is "ROW line=<n>" followed by the full table row. Judge EVERY row in it.
Verdicts:
- DONE: everything the row asks for is finished AND on origin/main. Verify with evidence: referenced PRs MERGED in
  prs.json (or gh pr view N --repo prositesa/crypto --json state,mergeCommit), and/or a named commit/branch head is an
  ancestor of origin/main (git merge-base --is-ancestor <sha> origin/main; git branch -r --contains <sha>). The row text
  must state NO remaining step: no pending gate, review, merge, follow-up, dependency, "next", "remains", "pending",
  "DRAFT" still open, unmerged branch, or open PR continuing it. Also grep the Now section of the snapshot for the task's
  PR numbers/branch names: a newer line that says work remains makes it not DONE. A merged PR alone does not make a row DONE.
- PARTIAL: some stated pieces are finished/merged but the row (or a newer Now line) still names remaining work. In
  "remaining" give ONE short accurate sentence stating only what is still left, with its PR/branch if any.
- OPEN: active, not started, waiting, or evidence insufficient. When uncertain, choose OPEN.
For each row return: line (the number after line=), task (first 80 chars of the Task column), owner (first 40 chars of
the Machine column), verdict, evidence (concise: which PR states/commits/Now lines you checked), remaining ("" for DONE).
Return all ${k === 5 ? 27 : 28} rows.`, { label: `judge:chunk${k}`, phase: 'Judge', schema: JUDGE_SCHEMA }),
  (judged, k) => {
    const cands = (judged && judged.rows ? judged.rows : []).filter(r => r.verdict !== 'OPEN')
    if (!cands.length) return { judged, verified: { verdicts: [] } }
    return agent(`${COMMON}
You are a skeptic. Another reviewer judged these rows of ${S}/board_chunk_${k}.txt as finished (DONE) or partly finished
(PARTIAL). Try hard to REFUTE each verdict. Candidates (JSON):
${JSON.stringify(cands)}
For each DONE: re-read the full row text for ANY unfinished item; grep the snapshot's Now section and the rest of the board
for its PR numbers, branch names and task keywords; confirm every referenced PR is MERGED (not CLOSED-unmerged) and no
OPEN PR in prs.json continues the same task (same headRefName family or title); check named commits are ancestors of
origin/main. If anything suggests remaining work, or you are uncertain, set confirmed=false and final_verdict PARTIAL or OPEN.
For each PARTIAL: check the "remaining" sentence is accurate and complete enough to REPLACE the row's whole state text;
correct it in final_remaining if needed, or downgrade to OPEN if the finished part is not actually verified.
Return one entry per candidate: line, confirmed, final_verdict, final_remaining ("" for DONE), reason.`,
      { label: `verify:chunk${k}`, phase: 'Verify', schema: VERIFY_SCHEMA })
      .then(verified => ({ judged, verified }))
  },
)

const out = []
for (const r of results) {
  if (!r || !r.judged) continue
  const vmap = new Map(((r.verified && r.verified.verdicts) || []).map(v => [v.line, v]))
  for (const row of r.judged.rows) {
    const v = vmap.get(row.line)
    out.push({
      line: row.line, task: row.task, owner: row.owner,
      judge: row.verdict,
      final: v ? v.final_verdict : row.verdict,
      confirmed: v ? v.confirmed : null,
      remaining: v ? v.final_remaining : row.remaining,
      evidence: row.evidence,
      reason: v ? v.reason : '',
    })
  }
}
const missing = results.map((r, i) => (!r || !r.judged) ? i + 1 : null).filter(Boolean)
if (missing.length) log(`chunks without a judge result: ${missing.join(',')}`)
return { rows: out, missing_chunks: missing }
