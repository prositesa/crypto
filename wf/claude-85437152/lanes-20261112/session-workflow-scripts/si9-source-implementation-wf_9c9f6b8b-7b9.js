export const meta = {
  name: 'si9-source-implementation',
  description: 'Implement the released SI9 sources in two disjoint worktrees: sbox health + image wiring, and state binding + init + startup verifier',
  phases: [
    { title: 'Implement', detail: 'two implementation agents in separate pre-made worktrees, disjoint files' },
    { title: 'Review', detail: 'one independent review per branch' },
  ],
}

const COMMON = `
You implement released source for an AI crypto trader (Linux product on a MikroTik router; SafeBox = separate vault/signing
box "sbox"; Root = coordinator Codex). Read AGENTS.md and CLAUDE.md in your worktree first (rules: no secrets, no
production tests, no RouterOS, no fake READY/charter/privilege, never weaken assertions, errors-become-rules, UTF-8 file IO).
The coordinator's engineering ACK is C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/
ROOT_SI9_ENGINEERING_ACK.json (sha256 c49baf55...): READ IT FULLY; it is the contract. The read-only inventory that
located the code is SI9_DEFAULT_STARTUP_INVENTORY.json in the same folder (read its "source" and "syn" parts).
Spec: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md (rule SF-P ~line 369, health 4.1 ~line 314, pins ~899, slot 4.13
~1300-1315, SI9 ~2091-2120). Shell: Git Bash on Windows. Python tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy,
lint-imports}.exe; the venv's installed trader package is a DIFFERENT checkout, so run tests with the worktree's src first:
<venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))". Tests needing
fcntl/Linux cannot run on Windows: write them correctly anyway and say which you could not run; NEVER run Docker, ssh,
router or scripts/linux_gate.py, sync_state.py; never open credential/.env files or .claude/settings.local.json.
Work ONLY inside your assigned worktree; commit there in small commits (git add <exact files>; never git add -A) with
messages ending "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; do NOT push; never touch other worktrees.
If src/trader_safebox/data/MANIFEST.toml pins a file you change, update ONLY that row (read how rows are computed and the
test that checks them, tests/safebox/frozen). Run ruff check, ruff format, mypy --strict on changed files and the tests you
can run. Pytest reserves the parametrize name "request": never use it. Return a precise report: commits (sha + subject),
files changed, tests added, what ran and passed locally, what could not run (and why), open questions for Root.
`

const HEALTH = `${COMMON}
YOUR WORKTREE: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-si9health (branch claude/p6-si9-health, base d5187e901).
YOUR FILES ONLY: NEW deploy/router/sbox_health.py; NEW tests/unit/deploy/test_sbox_health.py; deploy/router/health.sh;
deploy/router/Dockerfile; deploy/router/.dockerignore; scripts/deploy/build_image_context.py; scripts/container_checks.py;
tests/unit/deploy/test_image_context.py; tests/unit/deploy/test_entrypoint_static.py; tests/unit/deploy/test_container_checks.py;
MANIFEST rows only if one of these is pinned. TASK: (1) trader-sbox-health per PLAN 4.1:314 and the ACK "health" block:
stdlib only, shebang convention like deploy/router/supervisor_image.py, no trader_* import, no socket; reads
/run/sbox-local/status.json (written by src/trader_safebox/sbx.py _write_status as {"at_ns":<int>,"word":"<W>"}\\n with W
in READY, KEY_MISSING, UNRESTORED, HALT, LIVE_OFF; check the exact writer format first) with O_RDONLY|O_NOFOLLOW|O_CLOEXEC,
regular file, nlink 1, bounded read; malformed/unknown word/symlink/oversize = missing -> exit 1, no echo; older than 30 s
-> exit 1; a future at_ns is not older than 30 s (ACK); otherwise print the word, exit 0; any argv argument -> exit 1. It
never claims READY itself. (2) Wire it into the image: Dockerfile COPY --chmod=0755 to /usr/local/bin/trader-sbox-health,
.dockerignore allow line, build_image_context ROUTER_FILES, container_checks SOURCE_FILES/BAKED_FILES (all in one commit;
test_container_checks requires SOURCE_FILES == ROUTER_FILES and BAKED_FILES equal to the Dockerfile COPY destinations),
and health.sh role-aware dispatch: when the trusted image role is sbox (follow the existing /run/brain/role convention;
find how ROLE=sbox is selected by entrypoint.sh/supervisor_image.py and use the same trusted marker or the closest
existing trusted role signal; if none exists say so and propose the smallest) exec trader-sbox-health instead of the vps
check. Keep the single image HEALTHCHECK line unchanged. Update the whole image tests' expectations (router file count etc.).
(3) Causal tests: the REAL sbx._write_status output for each of the 5 words (parametrize name "word"), stale 30 s + 1 ns,
missing, malformed variants (parametrize name "payload"), symlink, argv refused, no socket/http import (AST), plus the
health.sh dispatch static test. Kill two mutants (stale accepted; unknown word accepted) and report it.`

const INIT = `${COMMON}
YOUR WORKTREE: C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-si9init (branch claude/p6-si9-init, base d5187e901).
YOUR FILES ONLY: NEW src/trader_safebox/vault/state_binding.py; NEW tests for it; src/trader_safebox/gate/rootsock.py;
src/trader_safebox/gate/conn.py; deploy/router/wrappers.sh; src/trader_safebox/bootstrap.py; src/trader_safebox/sbx.py;
existing tests that cover those files (extend, never weaken); MANIFEST rows only for changed pinned files. Do NOT edit
deploy/router/supervisor*.py, safebox_state.py, ledger internals beyond using its public API, Dockerfile/health files (other
agent), or any sbgk/bench key producer (key provenance is a separate proposal).
TASK, in this order, each step committed and tested before the next:
(1) state_binding.py: the closed binding codec per the ACK "binding" block (entry si9_state_binding_v1, namespace trader,
exact 3 fields sbox_db_genesis_sha256 / pins_sha256 / state_id, canonical ASCII JSON, strict validation: 64 lowercase hex,
state_id 32 lowercase hex, refuse extra/missing/typed-wrong fields) and the init-intent codec per "init_intent"
(format trader.sbox-init-intent.v1, fields format/state_id/basis_sha256/pins_sha256) and the genesis payload per "genesis"
(first event SBOX_INIT, format trader.sbox-init.v1). Reuse the project's canonical JSON helpers
(trader_domain.canonical_json or the safebox equivalent; check what safebox code may import under the import-linter
contracts). Write/read the binding ONLY through the existing FileVault generation-CAS batch API and authenticated readback
(read src/trader_safebox/vault/ and how import_legacy uses FileVault). Whole controls: round trips, every refusal.
(2) Bootstrap binding verifier + normal-serve selector: on ordinary start, with the separate mount and the held native
metadata, the vault present and an authenticated binding whose sbox_db_genesis_sha256 equals the actual first verified
ledger row hash, pins_sha256 equals the held pins bytes hash and state_id equals the INIT_INTENT state_id -> select normal
sbx.serve; ANY absence/mismatch -> the existing maintenance/UNRESTORED path (STUCK), never re-initialisation, never
READY from the binding alone (READY still needs the existing vault/clock readiness). Keep the IMAGE bootstrap behaviour
for the no-binding case exactly as today.
(3) root.sock explicit init handler + init-only ancillary exchange per the ACK "transport" and "completion" blocks: same
native Root0/PID-namespace root.sock admission already used by vault.import_legacy (study rootsock.py, conn.py, the import
path and their tests first and reuse them); purpose-specific closed handshake; exactly 3 read-only FDs (INIT_INTENT, trust
pins, IMAGE-or-slot basis); bounds 65536 bytes / 1000 ms frame / 300 s idle / 1 connection; close all ancillary FDs on
malformed/cancel/disconnect; never a key descriptor (the master key stays the sbox FD3). Init refuses: missing/empty/
incomplete real pins, a pins file that is not the held trust pins, an existing different binding, a partial or foreign
transaction, a missing imported vault, a non-separate mount (follow existing checks). Sequence: verify held intent/pins/
basis -> create the real DB genesis with the SBOX_INIT event (closed payload) through the existing ledger API (no empty/zero/
SBOX_START substitute) -> fsync -> write the exact-3 binding via generation CAS -> authenticated readback + full ledger
verification -> correlation receipt to Root (JSON only; Root finalizes; UID1010 never writes Root files). Retry with the
same intent and an identical authenticated binding returns the same result; any mismatch stays STUCK. (4) the trader-safebox
init wrapper in wrappers.sh following the existing trader-vault wrapper pattern (root-only, fixed argv, no secrets on argv).
TESTS: causal controls for each refusal, the happy path on real FileVault/ledger objects in tmp dirs, crash points (after
genesis before binding; after binding before receipt) staying STUCK and resuming only with the identical intent/binding,
wrong UID and wrong FD count refused, default normal-start selected only with a matching binding. List the native selectors
Root should run on trader-test (router-pytest A and B) and which tests could not run on Windows.
If you find that an ACK detail cannot be implemented as written against the actual code, STOP that step, keep what is done,
and report the exact conflict instead of inventing a design.`

phase('Implement')
const [health, init] = await parallel([
  () => agent(HEALTH, { label: 'impl:sbox-health', phase: 'Implement' }),
  () => agent(INIT, { label: 'impl:si9-init', phase: 'Implement' }),
])

phase('Review')
const REVIEW = (wt, br, report) => `${COMMON}
You are an independent reviewer (read-only: do NOT edit or commit). Worktree ${wt} (branch ${br}, base d5187e901). Review
git diff d5187e901..HEAD there against ROOT_SI9_ENGINEERING_ACK.json and the spec. Report only real defects with concrete
evidence: contract deviations from the ACK, security holes (privilege, FD handling, symlink/TOCTOU, fake READY, secret
exposure), lost or weakened existing checks/tests, missing refusals, wrong MANIFEST rows, tests that are vacuous or would not
fail on a broken implementation. You may run local tests with src prepended. Implementer's report: ${JSON.stringify(report)}`
const [rh, ri] = await parallel([
  () => agent(REVIEW('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-si9health', 'claude/p6-si9-health', health), { label: 'review:sbox-health', phase: 'Review' }),
  () => agent(REVIEW('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-si9init', 'claude/p6-si9-init', init), { label: 'review:si9-init', phase: 'Review' }),
])
return { health, init, review_health: rh, review_init: ri }
