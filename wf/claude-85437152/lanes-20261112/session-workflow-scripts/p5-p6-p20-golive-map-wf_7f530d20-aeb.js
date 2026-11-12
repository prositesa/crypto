export const meta = {
  name: 'p5-p6-p20-golive-map',
  description: 'Read-only map of phases 5, 6, 20, Codex/Kimi unpublished work and the GO LIVE path',
  phases: [
    { title: 'Map', detail: 'one reader per area' },
    { title: 'Critic', detail: 'cross-check and find what is missing' },
  ],
}

const OUT = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p5-p20'
const COMMON = `
You work for Claude session 85437152 (machine win-naji). Repository: C:/Users/NSDAA/CRYPTO (prositesa/crypto), main = origin/main.
The user (owner) decided on 2026-10-29 (docs/spec/readme-answers.md, last two sections): Claude now owns EVERY phase 5-20 and must
finish the project: close every phase (a phase or part that does not really depend on a still-open phase closes now), deploy to the
router through scripts/sync_state.py deploy, then PAPER, then trading (GO LIVE and the exchange keys stay the user's own acts).
ROOT Codex (session 01a18144) was told by the user at ~16:54 to hand everything over and stop; Kimi Code is idle since 03:03.
Their branches, worktrees (C:/Users/NSDAA/.codex/worktrees/*/CRYPTO and C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-* and kimi-*)
and sync-wip snapshot refs (refs/remotes/origin/sync-wip/* after 'git fetch origin') are now Claude's to continue, never discard.
Run 'git fetch origin' first and re-read docs/HANDOFF.md from origin/main (Codex may have just written its handover there).

STRICTLY READ-ONLY on git state and on every worktree: you may run git fetch, git show / diff / log / ls-tree / merge-tree,
'git -C <worktree> status --porcelain' and plain file reads. Do NOT checkout, switch, commit, push, reset, stash, clean, create or
remove worktrees, or edit any tracked file. The ONLY file you may write is your own map file named below. Never open credential
files (auth.json, *.credentials*, .sandbox-secrets, .env, ssh keys), never contact the router, never run a gate or long test suite.
Use 'C:/Program Files/GitHub CLI/gh.exe' read-only for PR metadata.

Classify every remaining item's dependencies: CODE (needs a component not on origin/main: name it, branch/PR), MERGED (already on
origin/main: not a blocker), FORMAL-ONLY (only an earlier phase's formal exit: no longer a blocker), CALENDAR (soak/observation wall
time), USER-ACT (router command, sign-in, key entry, approval, paid step). Cite paths, plan lines, commit ids. Plain English, short
sentences. Say UNVERIFIED for anything you could not check. HANDOFF text from Codex is very dense (abbreviations, no spaces); decode
it carefully and say what each row really means.
`
const SCHEMA = {
  type: 'object',
  properties: {
    scope: { type: 'string' },
    map_file: { type: 'string' },
    exit_criteria: { type: 'array', items: { type: 'string' } },
    done: { type: 'array', items: { type: 'string' } },
    remaining: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, what: { type: 'string' }, where: { type: 'string' }, size: { type: 'string' }, deps: { type: 'array', items: { type: 'string' } }, blocked_now: { type: 'boolean' }, blocker: { type: 'string' } }, required: ['id', 'what', 'deps', 'blocked_now'] } },
    prs_and_branches: { type: 'array', items: { type: 'string' } },
    unpublished_work: { type: 'array', items: { type: 'string' } },
    user_acts: { type: 'array', items: { type: 'string' } },
    can_close_fully_now: { type: 'string' },
    proposed_slices: { type: 'array', items: { type: 'string' } },
  },
  required: ['scope', 'map_file', 'done', 'remaining', 'can_close_fully_now', 'proposed_slices'],
}
const READERS = [
  { key: 'p5', file: 'p5_map.md', prompt: `Scope: PHASE 5 order management and reconciliation (AR-P-05 in docs/ARCHITECTURE.md). Plan: .cache/p5-design/PLAN.md (tasks E0-E15 and their acceptance), .cache/ROADMAP.md S6. Code and evidence: origin/main, PR20 (codex/p5-e2-order-state, +55k lines, 100+ commits), PR41 (codex/p5-e15-paper-venue, +72k lines) and every other codex/p5-* branch; HANDOFF board rows starting "P5 " and the ROOT Now lines; Codex evidence under .cache (search for p5-*, native-*, *acceptance* folders). For each E-task: DONE (merged on main, with commit) / QUALIFIED-NOT-MERGED (branch + evidence) / IN-PROGRESS / NOT STARTED, and what exactly is left. Then: what Phase 5's formal exit needs (gates, reviews, soaks), and how PR20 and PR41 relate (PR41 seems to be built on PR20; check merge-base and whether merging PR20 first then PR41 is the path). Note the known failures Codex hit (RED gates, ARM timeouts, 'v8 host result') and their causes as far as recorded.` },
  { key: 'p6', file: 'p6_map.md', prompt: `Scope: PHASE 6 ChatGPT provider and the shared harness (AR-P-06: Gateway, supervisor, environment allow-list, init-report assertion, Shim, ToolGateway, Evidence Pack v1; PRB-06/08/09/18; stub-MCP lockdown probe; VP-02/04/14; lockdown_violations = 0; auth_soak_days = 10). Plans: .cache/si-design/PLAN.md (SafeBox, SI tasks), .cache/brain-design/PLAN.md (B6, B10, AMENDMENT 6), .cache/linux-design/PLAN.md (L8-L10 image/supervisor), .cache/claude-85437152/p7-p10/P78-2-design/design.md (its R1-R13 requests to the Phase 6 owner: attestd/spawn helper/runner changes Claude and Gemini need). Code: origin/main (PR35/37/38/39/40 SI pieces merged), PR25 (codex/p6-supervisor-runtime), other codex/p6-* branches; HANDOFF rows 'P6 ', 'Phase6 ', 'Core L8', 'Brain logical worker identity'. Map done/remaining per task and what the formal exit needs.` },
  { key: 'p20', file: 'p20_map.md', prompt: `Scope: PHASE 20 Linux router deployment and the path from now to "deployed on the router and trading". Plans: .cache/p17-design/PLAN.md (Phase 20 parts), .cache/linux-design/PLAN.md, .cache/ROADMAP.md (S12, S13 GO LIVE, section 6 'THE USER'S OWN ACTS BEFORE GO LIVE'), docs/DEPLOYMENT_DESKTOP.md, docs/README.md phase rows (GO LIVE needs phase_gate passed rows 1-19; AR-D-04). Code: origin/main deploy/router/**, scripts/sync_state.py deploy and .cache/sync-router/manifest.json + inventory.json (what is deployed on the router today, read the files only), PR30 (kimi/p20-first-run-wizard), PR34 (kimi/p20-release-model), PR25 (image/supervisor). List every step from the current state to: product image running on trader-vps, PAPER running, then LIVE armed by the user - and which are USER-ACT (RouterOS BR0-BR5, key entry, sign-ins, GO LIVE).` },
  { key: 'wip', file: 'wip_inventory.md', prompt: `Scope: inventory of UNPUBLISHED and UNMERGED work of Codex and Kimi so nothing is lost when Claude takes over. For every worktree in 'git worktree list' (C:/Users/NSDAA/CRYPTO) whose branch starts with codex/ or kimi/, and every C:/Users/NSDAA/.codex/worktrees/*/CRYPTO: branch, HEAD, whether HEAD is pushed (git rev-parse origin/<branch>), commits not on origin, commits not on origin/main, uncommitted files (git -C <wt> status --porcelain, names only - do not print secrets), and the newest sync-wip ref for that branch (origin/sync-wip/*). Also list every remote branch codex/* and kimi/* with: merged into main or not, has an open PR or not, last commit date. Classify each: MERGED (retire later), OPEN-PR, UNMERGED-NO-PR (needs a decision), WIP-ONLY. Flag anything that exists ONLY locally (not pushed and no sync-wip copy).` },
]

phase('Map')
const maps = await parallel(READERS.map(r => () =>
  agent(`${COMMON}\nYour map file: ${OUT}/${r.file} (write the full markdown map there; the structured return is its summary).\n\n${r.prompt}`,
    { label: `map:${r.key}`, phase: 'Map', schema: SCHEMA })))
const got = maps.map((m, i) => ({ key: READERS[i].key, m })).filter(x => x.m)
log(`maps: ${got.map(x => x.key).join(', ')}`)

phase('Critic')
const critic = await agent(`${COMMON}
You are the completeness critic for the maps under ${OUT}/ (${READERS.map(r => r.file).join(', ')}). Read them, then check against
the plans, HANDOFF and origin/main: (1) DONE claims that are not really merged/qualified; (2) remaining scope the maps missed (compare
with each plan's full task list and the AR-P row); (3) wrong dependency classes; (4) unpublished work the inventory missed; (5) any
step on the path to the router and trading that nobody listed. Write ${OUT}/critic.md and return the findings.
Summaries:
${JSON.stringify(got, null, 1).slice(0, 120000)}`,
  { label: 'critic', phase: 'Critic', schema: { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, map: { type: 'string' }, problem: { type: 'string' }, correction: { type: 'string' } }, required: ['severity', 'problem', 'correction'] } } }, required: ['findings'] } })

return { maps: got.map(x => ({ key: x.key, can_close: x.m.can_close_fully_now, remaining: x.m.remaining.length, slices: x.m.proposed_slices })), critic: critic && critic.findings }
