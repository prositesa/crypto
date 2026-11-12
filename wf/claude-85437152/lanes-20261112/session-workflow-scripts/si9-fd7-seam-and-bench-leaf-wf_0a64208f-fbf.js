export const meta = {
  name: 'si9-fd7-seam-and-bench-leaf',
  description: 'Implement the FD7 private-read seam and write the exact bench first-start leaf source proposal, then one review',
  phases: [
    { title: 'Implement', detail: 'one agent: FD7 seam with tests, then the leaf proposal file' },
    { title: 'Review', detail: 'one reviewer of the seam and the proposal' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Worktree (only place you may write, besides the one proposal file named below): ${WT}, branch claude/p6-si9-init, HEAD
50e6e9956. Read AGENTS.md/CLAUDE.md. Contracts: ${DIR}/ROOT_SI9_KEY_OWNER_ABI_ACK.json (bench: PLAN Root0400 with the fixed
1210 child reading via FD7, no private output; PA1 native Root protected RO si-out/bench.identity; PA2 refused),
CLAUDE_SI9_KEY_OWNER_ABI_PROPOSAL.md, ROOT_SI9_ENGINEERING_ACK.json, ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json, and the
previous reports SI9_FIXES_KEYOWNERS_IMPL_AND_REVIEW.json (field impl, section "Proposal (not implemented)") and
SI9_ROUND4_IMPL_AND_REVIEW.json. Rules: never weaken checks/tests; every new refusal gets a causal test; explicit UTF-8 IO;
KERNEL_SHA and every pin literal equal the new bytes; MANIFEST rows for changed pinned files; no Docker/ssh/router/
linux_gate.py/sync_state.py; no credential/.env files or .claude/settings.local.json; no other worktree; do not push; delete
any pytest-of-* dir and any stray sbox.db you create. Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy}.exe;
tests with src first: <venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))".
Commits: git add <exact files>, messages ending "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
`
phase('Implement')
const impl = await agent(`${COMMON}
PART 1, IMPLEMENT the FD7 private-read seam (S1) under the N3/W2 lease: in deploy/router/supervisor.py declare
PRIVATE_READ_FD = 7 and let _fork_exec take an optional held O_RDONLY regular-file descriptor (private_read=) that the child
places on slot 7 and keeps (closing everything else as today); refuse it together with key FD3, the readiness FD or the
metadata slots 4/5/6; refuse a non-regular, writable or non-O_RDONLY descriptor. Wire adv12_keyowner's bench derive to use
this real seam instead of the test-only spawner, so bench no longer HOLDs with HELD_DERIVE_SEAM_MISSING when the bench key
exists (it still HOLDs when the key or the workshop export is missing; never a fake/local key). Update KERNEL_SHA and its
test pin. Tests: a real child sees exactly FD 7 read-only and nothing else extra; each refused combination; a writable or
directory descriptor refused; the bench derive path through the real seam; the changed bench HOLD word behaviour.
PART 2, PROPOSAL ONLY (no source): write the exact minimal IMAGE bench first-start leaf source proposal (S2 _UIDS bench=1210
+ Dockerfile user; S3 ROLE=workshop leaf: closed role set, entrypoint case, --serve-workshop, the exact mounts it observes,
census, ensure_identity(bench, generate=True), export, exit/idle with no jobs until SI14; S4 the si-out export record path,
owner, mode, no-replace and freeze rules; S5 the user's RouterOS act for a trader-workshop container) with exact files,
functions, literals, refusals, tests and native selectors, and explicit questions where code/spec do not decide. Save it as
UTF-8 to ${DIR}/CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md using a Bash shell command (cp from a scratch file) if the Write tool refuses
that path, and report its sha256.
FINAL REPORT: commits, files, tests (with mutants killed), local results, Linux-only selectors, KERNEL_SHA/MANIFEST changes,
proposal path + sha256 + its open questions.`, { label: 'impl:si9-fd7+leaf', phase: 'Implement' })
phase('Review')
const review = await agent(`${COMMON}
Read-only reviewer (no edits/commits). Review git diff 50e6e9956..HEAD in ${WT} (the FD7 seam) for FD leaks, privilege, wrong
refusals, untested refusals, stale KERNEL_SHA/pins/MANIFEST; and read ${DIR}/CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md for contract
deviations from the ACKs (fake bench, PA2, private output, jobs before SI14, RouterOS done by code). Implementer report: `
  + JSON.stringify(impl), { label: 'review:si9-fd7+leaf', phase: 'Review' })
return { impl, review }
