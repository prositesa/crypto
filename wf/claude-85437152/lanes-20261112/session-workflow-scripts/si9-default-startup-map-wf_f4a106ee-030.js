export const meta = {
  name: 'si9-default-startup-map',
  description: 'Map the Phase 6 SI9 default startup / Root / SafeBox runtime integration gap and propose the smallest missing producer with a disjoint lease',
  phases: [
    { title: 'Read', detail: 'three read-only readers: spec, current source, board/PR/evidence' },
    { title: 'Synthesize', detail: 'smallest genuinely missing producer/caller and disjoint lease' },
    { title: 'Challenge', detail: 'skeptic refutes the proposal against open branches, leases and user-only acts' },
  ],
}

const RULES = `
STRICT RULES: read-only. Work ONLY from the canonical repo C:/Users/NSDAA/CRYPTO using git object reads, never inside any
.claude/worktrees/* directory (one of them is frozen under a running gate; do not run git status/checkout/commit there).
Read source at the train carrier commit with: GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show 2ea3da335:<path>
and search with: GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO grep -n <pattern> 2ea3da335 -- <paths>.
Current docs: GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show origin/main:docs/HANDOFF.md (and docs/spec/*.md).
gh is "/c/Program Files/GitHub CLI/gh.exe" (read-only: pr view/list, repo prositesa/crypto). You may read files under
C:/Users/NSDAA/CRYPTO/.cache/ (plans/evidence). No Docker, ssh, router, linux_gate.py, sync_state.py; no edits, commits
or pushes; never open credential/.env files or .claude/settings.local.json. Shell is Git Bash on Windows.
Context: phases 5 and 6 of an AI crypto trader (production on a MikroTik router in Linux containers: trader-vps/brain/
sbox/workshop; SafeBox = the separate vault/signing box; SI = SafeBox integration plan items; Root = Codex's
coordinator). The coordinator asked Claude to take "the existing Phase 6 SI9 actual default startup / Root / SafeBox
native runtime integration prerequisite": first replace superseded blockers by exact source+evidence qualification, then
name the smallest GENUINELY missing producer/caller plus a disjoint file lease, then implement it. No new design, no fake
charter/READY/privilege, no production tests, no RouterOS or user-only act.
Be concrete: file paths, function names, commit shas, PR numbers, exact quoted lines (short). Say UNKNOWN when unsure.
`

const READ = {
  type: 'object',
  properties: {
    findings: { type: 'string' },
    required_producers_or_callers: { type: 'array', items: { type: 'string' } },
    implemented: { type: 'array', items: { type: 'string' } },
    missing_or_held: { type: 'array', items: { type: 'string' } },
    owners_and_open_branches: { type: 'array', items: { type: 'string' } },
  },
  required: ['findings', 'required_producers_or_callers', 'implemented', 'missing_or_held', 'owners_and_open_branches'],
}

phase('Read')
const [spec, source, board] = await parallel([
  () => agent(`${RULES}
Reader 1, SPEC: what the product specification and plans require for SI9 (SafeBox authenticated initialization,
default startup, recovery) and its integration with Root/startup. Read: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
(SI9 and its startup/recovery sections), deploy/router/SI9_SOURCE_PREPARATION.md at 2ea3da335, docs/spec/readme-answers.md
on origin/main (search SI9, Q-SI3-1, A3, "E17 before SI9", default startup, KeyManager), docs/spec/RULES-PRECEDENCE.md, and
the phase 6 plan if referenced. List exactly which producers/callers/handlers SI9 default startup needs, in order.`,
    { label: 'read:spec', phase: 'Read', schema: READ }),
  () => agent(`${RULES}
Reader 2, SOURCE at 2ea3da335: map the actual default startup path and SI9 code. Start from deploy/router/brain_startup.py,
deploy/router/brain_startup_coordinator.py, src/trader_harness/supervisor/startup.py, src/trader_safebox/bootstrap.py,
scripts/linux_si9_root_control.py, src/trader_safebox/si/, src/trader_safebox/vault/, and grep for SI9, "default startup",
"unrestored", HELD, UNAVAILABLE, NotImplementedError, "not yet" in src/ deploy/ scripts/. For each step of default
startup say whether it is implemented and wired (who calls it), implemented but not wired (no production caller), or
missing/HELD (quote the HELD/refusal site). Identify the first missing link in the production call chain.`,
    { label: 'read:source', phase: 'Read', schema: READ }),
  () => agent(`${RULES}
Reader 3, BOARD/PRs/EVIDENCE: from docs/HANDOFF.md on origin/main (the "Now" section and the work board) collect every
current entry about SI9, default startup, installed role, Root control, P0, IMAGE, SafeBox runtime qualification
(board rows such as 'P6 SI9 authenticated initialization and recovery', 'P6 SI9 root-only unrestored startup producer',
'P6 full offline SafeBox release runtime qualification', 'P6 governed native Root control', 'P6 native ARM installed role
control', 'P6 actual sbox role bootstrap'). For each: owner, PR, branch, current blocker, and whether the blocker is
SUPERSEDED by later evidence (cite the later line). Check PR states with gh (PR106, PR128, PR131, PR140, PR142, PR48,
PR163, PR164 and any other cited). List which files each open PR/branch changes in the SI9/startup area
(gh pr view N --json files) so a disjoint lease can be chosen. Note claimed leases in HANDOFF.`,
    { label: 'read:board', phase: 'Read', schema: READ }),
])

phase('Synthesize')
const SYN = {
  type: 'object',
  properties: {
    superseded_blockers: { type: 'array', items: { type: 'string' } },
    current_true_blockers: { type: 'array', items: { type: 'string' } },
    smallest_missing_piece: { type: 'string' },
    why_it_is_missing: { type: 'string' },
    proposed_files_lease: { type: 'array', items: { type: 'string' } },
    files_touched_by_others: { type: 'array', items: { type: 'string' } },
    implementation_outline: { type: 'string' },
    causal_test_and_native_selectors: { type: 'string' },
    user_only_or_forbidden_risks: { type: 'string' },
    confidence: { type: 'string', enum: ['HIGH', 'MEDIUM', 'LOW'] },
  },
  required: ['superseded_blockers', 'current_true_blockers', 'smallest_missing_piece', 'why_it_is_missing',
    'proposed_files_lease', 'files_touched_by_others', 'implementation_outline', 'causal_test_and_native_selectors',
    'user_only_or_forbidden_risks', 'confidence'],
}
const syn = await agent(`${RULES}
Synthesize the three reader reports below into ONE proposal: which current blockers are superseded (with evidence), which
are true now, and the SMALLEST genuinely missing producer or caller in the SI9 default startup / Root / SafeBox runtime
chain that Claude can implement now without overlapping files changed by any open PR/branch or leased by another owner.
Verify key claims yourself with git show/grep at 2ea3da335 before relying on them. If the smallest missing piece depends
on unmerged work of another owner, say so and propose the next independent piece instead.
SPEC: ${JSON.stringify(spec)}
SOURCE: ${JSON.stringify(source)}
BOARD: ${JSON.stringify(board)}`, { label: 'synthesize', phase: 'Synthesize', schema: SYN })

phase('Challenge')
const CH = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['CONFIRMED', 'REVISE', 'REJECT'] },
    problems: { type: 'array', items: { type: 'string' } },
    corrected_proposal: { type: 'string' },
  },
  required: ['verdict', 'problems', 'corrected_proposal'],
}
const challenge = await agent(`${RULES}
You are a skeptic. Try to REFUTE this proposal: (1) is the "missing" piece already implemented somewhere (another branch:
check git branch -r --contains / git log --all -S<symbol>, open PRs' files), (2) is the lease really disjoint from every
open PR/branch and every HANDOFF claim, (3) does it need a user-only act, production test, RouterOS change, credentials,
fake READY/charter/privilege, or a new design contrary to the plans, (4) is it really the smallest next step.
Proposal: ${JSON.stringify(syn)}`, { label: 'challenge', phase: 'Challenge', schema: CH })

return { spec, source, board, syn, challenge }
