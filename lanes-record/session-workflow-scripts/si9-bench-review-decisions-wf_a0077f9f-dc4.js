export const meta = {
  name: 'si9-bench-review-decisions',
  description: 'Apply Root decisions on the bench leaf (export compare before record write, strict /data mount rule), close test gaps, one review',
  phases: [
    { title: 'Implement', detail: 'one agent, two fixes + tests' },
    { title: 'Review', detail: 'one reviewer' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Worktree (only place you may write): ${WT}, branch claude/p6-si9-init, HEAD 153eaacd1 (PR166 draft). Contracts:
${DIR}/ROOT_BENCH_REVIEW_ACK.json (sha c00d7001; the decisions), ROOT_BENCH_LEAF_ACK.json, ROOT_SI9_KEY_OWNER_ABI_ACK.json;
review findings: ${DIR}/SI9_BENCH_LEAF_IMPL_AND_REVIEW.json field "review". Rules: never weaken checks/tests; every new
refusal gets a causal test; explicit UTF-8 IO; KERNEL_SHA/pin literals/MANIFEST rows equal new bytes; parametrize names never
"request"; no Docker/ssh/router/linux_gate.py/sync_state.py; no credential/.env files or .claude/settings.local.json; no other
worktree; do not push; delete any pytest-of-* or stray sbox.db you create. Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/
{python,ruff,mypy,lint-imports}.exe; tests with src first. Commits: git add <exact files>, messages ending
"Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
`
phase('Implement')
const impl = await agent(`${COMMON}
1. adv12_keyowner: pass the existing bench export into _ensure as the expected value (as sbgk's pinned row) and compare it with
   the derived key BEFORE any owner-record write or other mutation; on mismatch answer FROZEN_KEY_CHANGED with every byte
   unchanged; preserve the original sbgk behaviour and defaults. Causal tests: export A + key B + owner record absent ->
   FROZEN_KEY_CHANGED, no new record, tree bytes unchanged; complete valid baseline still exports/derives.
2. supervisor.workshop_mount_observation: TIGHTEN per the ACK: refuse ANY /data mount; require the exact container root mount
   id and that each leaf (/data/si, /data/si-out) has that exact parent mount id (no line-order proxy); keep all sibling/
   overlap/nested/private refusals and the original ABI. Causal tests: foreign private source mounted at /data refused; a /data
   mount stacked over the leaves (hidden parent) refused; wrong parent id refused; the valid two-leaf baseline accepted; fix
   any existing test fixture whose fake parent ids were wrong (without weakening assertions).
3. Close the review's remaining test gaps if small. KERNEL_SHA refresh if supervisor.py changes.
Report commits, tests (mutants), local results, Linux-only selectors, pin changes.`, { label: 'impl:bench-decisions', phase: 'Implement' })
phase('Review')
const review = await agent(`${COMMON}
Read-only reviewer. Check git diff 153eaacd1..HEAD: both decisions implemented exactly as ROOT_BENCH_REVIEW_ACK says, causal
tests real, no weakened tests, KERNEL_SHA/pins correct, no new defect. Implementer report: ` + JSON.stringify(impl),
  { label: 'review:bench-decisions', phase: 'Review' })
return { impl, review }
