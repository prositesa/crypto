export const meta = {
  name: 'si9-round4-small-fixes',
  description: 'Fix the round-3 SI9 findings (owned-directory scan, verify_bound_state create, _same_ledger tests)',
  phases: [
    { title: 'Implement', detail: 'one agent, three small fixes with causal tests' },
    { title: 'Verify', detail: 'one reviewer checks only these fixes' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Worktree (only place you may write): ${WT}, branch claude/p6-si9-init, HEAD 909e80724. Contracts: ${DIR}/ROOT_SI9_KEY_OWNER_ABI_ACK.json
(Q5: "No scan outside the literal owned directory"), ROOT_SI9_ENGINEERING_ACK.json, ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json.
Findings: ${DIR}/SI9_ROUND3_IMPL_AND_REVIEW.json field "review" (findings 1, 3, 4). Rules: never weaken checks/tests; every
new refusal gets a causal test; explicit UTF-8 IO; MANIFEST rows and pin literals equal new bytes; no Docker/ssh/router/
linux_gate.py/sync_state.py; no credential/.env files or .claude/settings.local.json; no other worktree; do not push; delete
any pytest-of-* dir you create. Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy}.exe; tests with src first:
<venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))". Commits: git add
<exact files>, messages ending "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
`
phase('Implement')
const impl = await agent(`${COMMON}
Fix exactly:
 1 (medium) adv12_keyowner R7 must not list /data/sb or /data/si: give _publish_dir FIXED temporary names (e.g. .keys.new and
   .trust.new, like .sbgk.new) and detect leftovers only by a no-follow lstat of those exact names; keep identity-record
   temporaries detection only inside the owned trust directory and only for this owner's own fixed name if possible (if the
   shared safebox_state._immutable naming makes the identity temp indistinguishable from the pins temp, keep HOLD fail-closed
   and document it in the module docstring as a Root decision point). Update the R7 tests accordingly (exact names) and add a
   test proving no directory listing of the base mount happens (e.g. monkeypatch os.listdir/os.scandir to fail on the base).
 2 (low) init_owner.verify_bound_state: open with Ledger(path, create=False) and apply the same _same_ledger post-open check;
   tests: empty sbox.db, foreign SQLite file, file unlinked after lstat -> refused, file bytes unchanged, nothing created.
 3 (low) _same_ledger: causal tests for the nlink branch (os.link after open) and the OSError branch (unlink after open ->
   InitRefusedError, not a raw FileNotFoundError).
Report commits, tests (with the mutant each kills), local results, Linux-only selectors.`, { label: 'impl:si9-round4', phase: 'Implement' })
phase('Verify')
const review = await agent(`${COMMON}
Read-only reviewer (no edits/commits). Check git diff 909e80724..HEAD: are findings 1, 3, 4 fixed and causally tested, any
new defect, any scan outside owned directories left, stale MANIFEST rows? Implementer report: ` + JSON.stringify(impl),
  { label: 'verify:si9-round4', phase: 'Verify' })
return { impl, review }
