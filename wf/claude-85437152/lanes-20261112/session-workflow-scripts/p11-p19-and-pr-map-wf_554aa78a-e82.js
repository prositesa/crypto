export const meta = {
  name: 'p11-p19-and-pr-map',
  description: 'Read-only map of phases 11-19, every open PR and the real 5/6 dependencies of 7-10',
  phases: [
    { title: 'Map', detail: 'one reader per phase group / PR set' },
    { title: 'Critic', detail: 'cross-check maps, find what is missing' },
    { title: 'Plan', detail: 'one ordered lane plan for 7-19 and the PRs' },
  ],
}

const OUT = 'C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p11-p19'
const COMMON = `
You work for Claude session 85437152 (machine win-naji). Repository: C:/Users/NSDAA/CRYPTO (prositesa/crypto), main = origin/main.
The user (owner) decided on 2026-10-29 (docs/spec/readme-answers.md, last section): Claude closes phases 7-19 COMPLETELY, and a
phase or a part of one that does not REALLY depend on a still-open phase closes now (formal exit included); a real dependency waits only
for the exact named component, never for a whole phase's formal exit. Claude also closes every open pull request except ROOT Codex's
actively worked PR20 (codex/p5-e2-order-state), PR25 (codex/p6-supervisor-runtime) and PR41 (codex/p5-e15-paper-venue); ROOT Codex
(session 01a18144) is actively working phases 5 and 6 right now in its own worktrees (C:/Users/NSDAA/.codex/worktrees/*).

STRICTLY READ-ONLY on git state: you may run 'git fetch origin' and read with git show / git diff / git log / git merge-tree /
'git ls-tree' and plain file reads. Do NOT checkout, switch, commit, push, reset, stash, create worktrees or edit any tracked file.
The ONLY file you may write is your own map file named below (create the directory if needed). Never open credential files
(auth.json, *.credentials*, .sandbox-secrets, .env), never contact the router, never run a gate or a long test suite (a quick
'git merge-tree --write-tree origin/main origin/<branch>' to detect conflicts is fine). Use 'C:/Program Files/GitHub CLI/gh.exe'
for PR metadata (read-only: pr view / pr list / api GET).

Classify every remaining item's dependencies precisely:
- CODE: needs a component (module/class/service) that is not on origin/main yet -> name it, its owner, its branch/PR and whether that
  owner is actively working it;
- MERGED: the needed component is already on origin/main (cite path) -> NOT a blocker;
- FORMAL-ONLY: only the earlier phase's formal exit -> NOT a blocker any more (user 2026-10-29);
- CALENDAR: the phase's own soak/observation time (e.g. PAPER 7 days, OBSERVE 7 days, sign-in soaks) -> a requirement, needs wall time;
- USER-ACT: a router command, sign-in, approval or paid step that only the user performs.
Cite file paths, plan line numbers, commit ids. Plain English, short sentences. Say UNVERIFIED for anything you could not check.
Also list exit criteria: the AR-P-xx row in docs/ARCHITECTURE.md (around line 356-370), the plan's acceptance section, and the
existing src/trader/config/keys.py PHASE_EXIT_NAMES (only phases 1 and 4 are defined today) - propose exit names for your phase(s).
`

const SCHEMA = {
  type: 'object',
  properties: {
    scope: { type: 'string' },
    map_file: { type: 'string' },
    exit_criteria: { type: 'array', items: { type: 'string' } },
    done: { type: 'array', items: { type: 'string' } },
    remaining: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          what: { type: 'string' },
          where: { type: 'string' },
          size: { type: 'string' },
          deps: { type: 'array', items: { type: 'string' } },
          blocked_now: { type: 'boolean' },
          blocker: { type: 'string' },
        },
        required: ['id', 'what', 'deps', 'blocked_now'],
      },
    },
    prs: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          number: { type: 'number' },
          branch: { type: 'string' },
          head: { type: 'string' },
          behind_main: { type: 'number' },
          conflicts_with_main: { type: 'string' },
          evidence: { type: 'string' },
          what_is_left_to_merge: { type: 'string' },
          recommendation: { type: 'string' },
        },
        required: ['number', 'branch', 'what_is_left_to_merge', 'recommendation'],
      },
    },
    collisions: { type: 'array', items: { type: 'string' } },
    user_acts: { type: 'array', items: { type: 'string' } },
    can_close_fully_now: { type: 'string' },
    proposed_slices: { type: 'array', items: { type: 'string' } },
  },
  required: ['scope', 'map_file', 'exit_criteria', 'done', 'remaining', 'can_close_fully_now', 'proposed_slices'],
}

const READERS = [
  { key: 'p11', file: 'p11_map.md', prompt: `Scope: PHASE 11 position management (M§84: "11 position management"). Plan: .cache/p10-design/PLAN.md (the Phase 11 parts; it covers phases 10 AND 11) and .cache/ROADMAP.md S8. Code: origin/main and PR28 (branch codex/p11-position-management, Codex01a16a93, idle since 2026-10-27; HANDOFF board row "Phases 11-16 position and research runtime"). Note PR44 (claude/le1-le2) already carries LE1/LE2 learning foundations extracted from PR28. Map what Phase 11 needs, what PR28 already has (with its evidence in HANDOFF/branch docs), what is missing, and what really depends on Phase 5 execution (PR20/PR41) or Phase 10.` },
  { key: 'p12-13', file: 'p12_p13_map.md', prompt: `Scope: PHASE 12 backtesting and PHASE 13 paper trading. Plan: .cache/p12-design/PLAN.md, .cache/ROADMAP.md S9 and S10. Code: origin/main and PR28 (codex/p11-position-management; HANDOFF says BT7 qualified 58, BT9 qualified 40, BT6 qualified 27). Phase 13 paper trading likely depends on ROOT's Phase 5 E15 PaperVenue (PR41, codex/p5-e15-paper-venue, ACTIVE) - classify exactly which Phase 13 items need it and which do not, and whether the PAPER 7-day soak is a Phase 13 requirement.` },
  { key: 'p14-16', file: 'p14_p16_map.md', prompt: `Scope: PHASE 14 learning engine, PHASE 15 Strategy Lab, PHASE 16 Champion/Challenger. Plans: .cache/learning-design/PLAN.md (LE1-LE8 and beyond), .cache/si-design/PLAN.md where it defines the Strategy Lab / self-improvement pieces those phases need, .cache/ROADMAP.md S11. Code: origin/main, PR28 (codex/p11-position-management) and PR44 (claude/le1-le2: LE1/LE2 extracted from PR28, under review now - do not duplicate it). Map done/remaining per LE task and per phase, and real dependencies (e.g. on Phase 13 paper data, Phase 12 backtester, SafeBox SI pieces owned by ROOT).` },
  { key: 'p17', file: 'p17_map.md', prompt: `Scope: PHASE 17 dashboard/portal. Plan: .cache/p17-design/PLAN.md (phases 17-20; read the Phase 17 parts), .cache/ROADMAP.md S12 and 'The Phases 17-20 block'. Code: origin/main, PR26 (kimi/p17-portal-view, FN0 portal display kernel; its ORIGINAL full gate was RED A37938/B37937+1 FAIL, a stale history fixture) and PR36 (kimi/p17-history-boundary, already merged into the PR26 branch at 3bea2dcec). Kimi Code (session bf64e024) is idle since 2026-10-29 03:03 at its usage limit; the work is taken over. Also check the portal pieces in Codex's merged work (HANDOFF rows 'Portal linked-account email projection', the B11 portal of the brain plan .cache/brain-design/PLAN.md).` },
  { key: 'p18', file: 'p18_map.md', prompt: `Scope: PHASE 18 security hardening. Plan: .cache/p17-design/PLAN.md (Phase 18 parts), SECURITY.md, docs/SECURITY.md. Code: origin/main and PR27 (kimi/p18-secret-sinks, FN15 secret-sink scanner; ORIGINAL full gate RED c1ca held, repair source c702e0075). Note what of Phase 18 touches SAFE_BOX/IMAGE files owned by ROOT (src/trader_safebox/**, deploy/router/**, src/trader_harness/supervisor/**) - those are collisions, list them.` },
  { key: 'p19', file: 'p19_map.md', prompt: `Scope: PHASE 19 crash recovery. Plan: .cache/p17-design/PLAN.md (Phase 19 parts). Code: origin/main, PR29 (kimi/p19-outage-model), PR33 (kimi/p19-resume-model), and branch kimi/p19-power-primitives (check whether it has a PR and what it holds). Many crash-recovery items probably need Phase 5 execution state (orders/reconciliation, ROOT PR20/PR41) - classify exactly.` },
  { key: 'prs-misc', file: 'prs_misc_map.md', prompt: `Scope: the open pull requests that are NOT a phase 11-19 map's main subject: PR30 (kimi/p20-first-run-wizard) and PR34 (kimi/p20-release-model) - bounded Phase 20 pieces to qualify and merge only (Phase 20 itself is not taken); PR43 (claude/preserve-lanes-20261023: a one-commit WIP preserve of uncommitted KR4, MV7 and MV14c lane edits from 2026-10-23; CONFLICTING with main) - find for every file in it whether the same work already landed on main or in another PR (compare content), what is unique, and which plan task (KR4, MV7, MV14c; .cache/kr-design, .cache/mv-design; Phase 10 plan OP4 reconciles the MV/KR WIP) should absorb it, so the PR can be closed with a record; and an overall table of ALL open PRs (gh pr list --state open) with owner, last activity, mergeability, size and whether it is taken over / ROOT-active / Claude's own. For PR30/PR34 list their gate evidence (HANDOFF rows 'Phase 20 first-run wizard', 'Phase 20 release model') and what is left to qualify them.` },
  { key: 'p7-10-deps', file: 'p7_p10_deps_map.md', prompt: `Scope: PHASES 7 (Claude provider), 8 (Gemini provider + local model), 9 (multi-AI routing and ensemble) and 10 (AI opportunity detection): classify every remaining item's dependency under the new rule. Inputs: the earlier maps .cache/claude-85437152/p7-p10/p7p8_map.md and p9p10_map.md, the P7/P8 runtime design note .cache/claude-85437152/p7-p10/P78-2-design/design.md (its R1-R13 ROOT requests: SAFE_BOX attestd/spawn-helper/Phase-6 runner changes), .cache/brain-design/PLAN.md (B6-B17, AMENDMENT 6), .cache/p10-design/PLAN.md (OP0-OP14 and the 2026-10-29 lead-readings amendment LR-1..LR-10 at its end, plus .cache/claude-85437152/p7-p10/P10-1-readings/op-order.md), and the lane PRs #31, #42, #44, #45, #46 (in progress by a running workflow - read only). For each phase: which items need a component that ROOT has not merged yet (name it and whether it is in PR20/PR25/PR41 or not started anywhere), which items need only things already on main, which are CALENDAR (sign-in soaks 14 days for Phase 7, OBSERVE 7 days for Phase 10, terms gate) and which are USER-ACT. Decide honestly whether each of 7, 8, 9, 10 can close fully now, and if not, the exact minimal set of components it waits for. Note: M§84 Phase 6 'builds the shared harness (its first consumer is ChatGPT)'; Claude/Gemini run on that harness.` },
]

phase('Map')
const maps = await parallel(READERS.map(r => () =>
  agent(`${COMMON}\nYour map file: ${OUT}/${r.file} (write a full markdown map there; the structured return is its summary).\n\n${r.prompt}`,
    { label: `map:${r.key}`, phase: 'Map', schema: SCHEMA })))
const got = maps.map((m, i) => ({ key: READERS[i].key, m })).filter(x => x.m)
log(`maps returned: ${got.map(x => x.key).join(', ')}; missing: ${READERS.filter((r, i) => !maps[i]).map(r => r.key).join(', ') || 'none'}`)

phase('Critic')
const critic = await agent(`${COMMON}
You are the completeness critic. Eight read-only mappers wrote maps under ${OUT}/ (files: ${READERS.map(r => r.file).join(', ')}).
Their structured summaries are below. Read the map files, then check against the plans and origin/main:
(1) items a map claims DONE that are not really on origin/main or in the named branch;
(2) remaining scope a map missed (compare with the plan's full task list for that phase and the AR-P-xx row);
(3) wrong dependency classes (e.g. something marked blocked on ROOT that is already merged, or marked free that needs an unmerged ROOT component);
(4) file collisions between proposed slices of DIFFERENT maps (two lanes that would edit the same file) and with ROOT's active files;
(5) open PRs nobody covered.
Write your findings to ${OUT}/critic.md and return them.
Summaries:
${JSON.stringify(got, null, 1).slice(0, 120000)}`,
  { label: 'critic', phase: 'Critic', schema: { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, map: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, correction: { type: 'string' } }, required: ['severity', 'problem', 'correction'] } } }, required: ['findings'] } })

phase('Plan')
const plan = await agent(`${COMMON}
You are the planner. Read every map under ${OUT}/ and ${OUT}/critic.md (critic findings override the maps where they conflict;
verify any you doubt). Produce ONE ordered execution plan for closing phases 7-19 and every open PR in scope, written to
${OUT}/PLAN-7-19.md and returned. Constraints:
- Lanes must be file-disjoint from each other and from ROOT's active files; each lane = one branch + one PR (reuse existing PR branches
  for taken-over work: PR26/PR36, PR27, PR29, PR33, PR28, PR30, PR34, PR31, PR42, PR44, PR45, PR46).
- The authoritative gate (scripts/linux_gate.py gate, two pytest legs of ~55 min each) uses shared Docker slots (6 total, shared with
  ROOT Codex): plan to qualify small PRs together where sound (one integrated gate over a stack of disjoint PRs on top of main, then
  ordinary merges in that order with a tree-identity check) and say which ones can be stacked.
- Order: first what can merge soonest with least risk (small, already-green PRs), then the phases whose remaining items are all
  unblocked, then the rest. For each phase: the exact list of slices to build, the exit names to propose, what makes the formal exit
  possible now, and the exact named blockers (component + owner) or CALENDAR/USER-ACT items that keep it from closing today.
- Hot shared files (src/trader/config/keys.py, docs/HANDOFF.md, pyproject, import-linter contracts, tests/architecture) need a single
  writer at a time: name a sequence for them.
- Be honest: if a phase cannot close fully today, say exactly why.`,
  { label: 'planner', phase: 'Plan', schema: { type: 'object', properties: { plan_file: { type: 'string' }, summary: { type: 'string' }, closable_now: { type: 'array', items: { type: 'string' } }, blocked: { type: 'array', items: { type: 'string' } }, lanes: { type: 'array', items: { type: 'object', properties: { lane: { type: 'string' }, branch: { type: 'string' }, pr: { type: 'string' }, phase: { type: 'string' }, slices: { type: 'array', items: { type: 'string' } }, files: { type: 'array', items: { type: 'string' } }, after: { type: 'array', items: { type: 'string' } } }, required: ['lane', 'branch', 'phase', 'slices'] } }, user_questions: { type: 'array', items: { type: 'string' } } }, required: ['plan_file', 'summary', 'lanes'] } })

return { maps: got.map(x => ({ key: x.key, can_close: x.m.can_close_fully_now, remaining: x.m.remaining.length, prs: x.m.prs })), critic: critic && critic.findings.length, plan }
