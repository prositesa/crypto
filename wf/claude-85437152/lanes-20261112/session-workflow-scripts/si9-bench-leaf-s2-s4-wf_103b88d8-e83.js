export const meta = {
  name: 'si9-bench-leaf-s2-s4',
  description: 'Implement the released bench first-start leaf S2-S4 and workshop health, then one review',
  phases: [
    { title: 'Implement', detail: 'one agent in the session worktree' },
    { title: 'Review', detail: 'one independent review' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Worktree (only place you may write): ${WT}, branch claude/p6-si9-init, HEAD c483559d9 (PR166 draft). Read AGENTS.md/CLAUDE.md.
CONTRACT: ${DIR}/ROOT_BENCH_LEAF_ACK.json (sha 5d2560fb; answers Q-B1..13 and releases ONLY S2-S4 IMAGE source + literal
health/census cofactors) over ${DIR}/CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md (rev 2, sha a0a17282) and ROOT_SI9_KEY_OWNER_ABI_ACK.json.
Key literals from the ACK: no custody repair even of an empty 0777 root (HOLD + report); exactly two rw mounts /data/si and
/data/si-out with no equal/overlapping source roots, no foreign private mount, no nested alias; si-out top 0755, export
immutable 0444; no SI14 layout and no jobs; success = EXPORTED then idle (never READY); HOLD = exit 78; a vault key present
in the workshop env refuses; bench HOME /; add a bounded read-only default workshop health (actual role, mounts, existing
export + owner identity / key custody only; no derive, no generate, no key bytes, no effect, no altered timeouts); reuse the
actual census and add only the missing ROLE_LIBRARY_MODES rows; bench ServiceSpec validated before any staging; generation
only when every original absent guard holds and no export exists. The user's RouterOS kit is NOT written now.
Rules: never weaken checks/tests; every new refusal gets a causal test; explicit UTF-8 IO; KERNEL_SHA, every pin literal and
MANIFEST rows equal the new bytes; parametrize names never "request"; no Docker/ssh/router/linux_gate.py/sync_state.py;
never open credential/.env files or .claude/settings.local.json; no other worktree; do not push; delete any pytest-of-* dir
or stray sbox.db you create. Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy,lint-imports}.exe; tests with
src first: <venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))". Linux-only
tests: write correctly and list. Commits: git add <exact files>, messages ending
"Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
`
phase('Implement')
const impl = await agent(`${COMMON}
Implement S2 (supervisor _UIDS bench=1210, groups refused, HOME /; kernel workshop_mount_observation with the separation rule;
Dockerfile 1210 user; KERNEL_SHA refresh), S3 (ROLE=workshop in the closed role set, entrypoint case, --serve-workshop that
refuses a vault key, _serve_workshop/_bench_identity/_workshop_idle, adv12_keyowner.workshop_first_start), S4 (the
/data/si-out/bench.identity export: root 0444 nlink 1 no-replace via the fixed temporary, FROZEN_KEY_MISSING/CHANGED), the
bounded read-only workshop health (--health-workshop or the ACK's literal name; health.sh dispatch for ROLE=workshop following
the brain/sbox convention), the census/ROLE_LIBRARY_MODES rows, and the image rows (build_image_context, container_checks,
.dockerignore, image tests) if new files are added. Tests for every refusal and the success path; the proposal's test list.
FINAL REPORT: commits, files, tests (mutants), local results, Linux-only selectors, pin/MANIFEST changes, open questions.`,
  { label: 'impl:bench-leaf', phase: 'Implement' })
phase('Review')
const review = await agent(`${COMMON}
Read-only reviewer (no edits/commits). Review git diff c483559d9..HEAD against ROOT_BENCH_LEAF_ACK and the key-owner ACK: custody
repair anywhere, mount separation holes, private key exposure, READY claims, jobs/SI14 layout, health with effects, refusals
without causal tests, stale KERNEL_SHA/pins/MANIFEST, weakened tests. Implementer report: ` + JSON.stringify(impl),
  { label: 'review:bench-leaf', phase: 'Review' })
return { impl, review }
