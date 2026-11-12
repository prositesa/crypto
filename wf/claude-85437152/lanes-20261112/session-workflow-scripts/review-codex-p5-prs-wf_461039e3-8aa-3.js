export const meta = {
  name: 'review-codex-p5-prs-3',
  description: 'Independent read-only reviews of three merged Codex Phase 5 PRs',
  phases: [{ title: 'Review', detail: 'one reviewer per PR, read-only' }],
}

const SCHEMA = {
  type: 'object',
  properties: {
    pr: { type: 'integer' },
    verdict: { type: 'string', enum: ['no_blocking_findings', 'has_blocking_findings'] },
    summary: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
          file: { type: 'string' },
          line: { type: 'integer' },
          title: { type: 'string' },
          detail: { type: 'string' },
          failure_scenario: { type: 'string' },
        },
        required: ['severity', 'file', 'title', 'detail', 'failure_scenario'],
      },
    },
  },
  required: ['pr', 'verdict', 'summary', 'findings'],
}

const COMMON = `
You are an INDEPENDENT reviewer (you did not write this code) of one pull request in the GitHub repository
prositesa/crypto. Work READ-ONLY from the existing worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-mv11
(run git with that path as cwd; it has the remote origin). Never edit, commit, push, checkout, switch, stash or reset;
never comment on GitHub; never run pytest; never touch secrets or the router. Use:
  "/c/Program Files/GitHub CLI/gh.exe" pr view PRNUM --repo prositesa/crypto --json title,body,headRefName,headRefOid,baseRefName
  "/c/Program Files/GitHub CLI/gh.exe" pr diff PRNUM --repo prositesa/crypto
  git fetch -q origin <headRefName>   and   git show origin/<headRefName>:<path>   to read whole files at the PR head
  git show origin/main:<path>   for the base.
Project rules you can rely on: AGENTS.md and CLAUDE.md in the worktree; the Phase 5 plan is
C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md (amendments at its end override earlier text; AMENDMENT 5 moved signing,
GO LIVE and limits to the safe box). Money is exact (Decimal/Fraction), no host clock outside the clock module, every
authority effect is audited first, risk-reducing paths must work when core.db is not writable, protection stays on.

Find REAL correctness defects introduced or exposed by this PR, ranked: concurrency/lifetime bugs (lost or double
effects, deadlocks, unbounded waits, work dropped on timeout/shutdown), wrong ordering versus the plan (audit-first,
admission before submit, tx1/tx2), money or state corruption, error paths that report success, refusals that let an
unsafe write through, tests that do not actually exercise what they claim. Do not report style, naming or speculative
redesigns. Each finding needs file and line at the PR head, what is wrong, and a concrete failure scenario
(inputs/state -> wrong outcome). A blocker = must be fixed before merge (safety, money, lost/double trade effect).
If you find nothing serious, say so plainly with verdict no_blocking_findings. Keep the summary under 120 words.`

const PRS = [
  { n: 81, focus: 'ALREADY MERGED into main: the admin service composition factory (compose_admin / AdminPorts wiring of the core.sock AdminApi reads and effects). Review the merged diff for defects that remain on main.' },
  { n: 82, focus: 'ALREADY MERGED into main: reading bounded LIVE fills through the Core Store owner for the admin fills.list read. Review the merged diff for defects that remain on main.' },
  { n: 77, focus: 'ALREADY MERGED into main: the SafeBox SI5 echo work (see the PR title and body). Review the merged diff for defects that remain on main.' },
]

phase('Review')
const results = await parallel(PRS.map(p => () =>
  agent(COMMON.replaceAll('PRNUM', String(p.n)) + `\nYour PR is #${p.n}. Its subject: ${p.focus}`,
        { label: `review:pr${p.n}`, phase: 'Review', schema: SCHEMA })
))
return results.filter(Boolean)
