export const meta = {
  name: 'si9-second-review-round',
  description: 'Fix the second SI9 review findings and the pre-existing dockerignore build gap, then one short verification review',
  phases: [
    { title: 'Implement', detail: 'one agent, small fixes with causal tests' },
    { title: 'Verify', detail: 'one reviewer checks the fixes only' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Worktree (only place you may write): ${WT}, branch claude/p6-si9-init, HEAD d5143cb56. Read AGENTS.md/CLAUDE.md there.
Contracts: ${DIR}/ROOT_SI9_ENGINEERING_ACK.json, ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json, ROOT_SI9_KEY_OWNER_ABI_ACK.json; the
second review's findings are in ${DIR}/SI9_FIXES_KEYOWNERS_IMPL_AND_REVIEW.json (field "review"). Rules: no secrets; no
production init/key move/RouterOS/READY/LIVE; never weaken existing checks or assertions; every new refusal gets a causal
test; explicit UTF-8 IO; no parametrize name "request"; MANIFEST rows and KERNEL_SHA/pin literals must equal the new bytes.
Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy,lint-imports}.exe; tests with src first:
<venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))". Linux-only tests
cannot run on Windows: write them correctly and list them. NEVER run Docker, ssh, router, linux_gate.py, sync_state.py;
never open credential/.env files or .claude/settings.local.json; never touch other worktrees; do not push; delete any
pytest-of-* directory you create in the worktree. Small commits, git add <exact files>, messages ending with
"Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
`
phase('Implement')
const impl = await agent(`${COMMON}
Fix exactly these, each with causal tests (and say which mutant each test kills):
 R1 supervisor_image._sbgk_identity: test the REAL function (not a stub): the KeyOwnerHold -> word mapping, the
    OSError/ValueError/RuntimeError/SupervisorError -> HELD_CUSTODY mapping, and that it calls
    ensure_identity(k, state, "sbgk", generate=True) (a generate=False mutant must fail a test).
 R2 adv12_keyowner._generate post-generator checks: a generator that exits 0 with valid output but leaves a changed staging
    identity, an extra entry, a wrong uid/gid/mode/nlink/size key, a mismatched held directory, or an EEXIST no-replace
    rename -> HELD_CUSTODY (one test each).
 R3 init_owner._bound_ledger: "init ledger refused" on the BOUND path for symlinked, hard-linked and foreign-uid sbox.db;
    and open the existing ledger WITHOUT create (sqlite URI mode=rw or the Ledger's existing read-only/existing-only API if
    one exists; do not add CREATE TABLE to a foreign file); test that a non-ledger SQLite file and a vanished file are
    refused without being created or modified.
 R4 adv12_pins._root_directory PA-2 directory-level branch: a test where only the directory owner is the PA-2 overflow uid.
 R5 small untested branches: _sbox_init_pins generic hold, _pinned with malformed/incomplete pins.json -> HELD_CUSTODY,
    _hold_dir OSError for symlinked keys/sbgk/trust, identity record with a second link or as a symlink, bench refusals in
    _adopt_private and _private_fd.
 R6 hardening: adv12_keyowner may generate sbgk only if releases/INIT_INTENT and INIT_RESULT are also absent; test both.
 R7 leftover temporaries of _publish_dir (/data/sb/.keys-*, .trust-*) and _immutable (trust/.*.tmp) are HELD like
    .sbgk.new, never silently ignored; tests.
 R8 pre-existing build gap: deploy/router/.dockerignore must re-admit brain_account_operations.py, safebox_state.py and
    release_manifest.py (the Dockerfile COPYs / build_image_context ROUTER_FILES already use them); update the static
    expectation in tests/unit/deploy/test_entrypoint_static.py (and any other test that pins the allowed set) so the
    set equals the Dockerfile/ROUTER_FILES needs; add a test that every ROUTER_FILES name copied by the Dockerfile is
    admitted by .dockerignore (so this class cannot recur).
FINAL REPORT: commits, files, tests added (with mutants killed), local results, Linux-only selectors, MANIFEST/pin changes.`,
  { label: 'impl:si9-round3', phase: 'Implement' })
phase('Verify')
const review = await agent(`${COMMON}
Read-only reviewer (do NOT edit/commit). Check git diff d5143cb56..HEAD in ${WT}: is each of R1-R8 actually fixed and tested
(would each listed mutant really fail a test?), any new defect, weakened test, stale MANIFEST/KERNEL_SHA/pin literal?
Implementer report: ` + JSON.stringify(impl), { label: 'verify:si9-round3', phase: 'Verify' })
return { impl, review }
