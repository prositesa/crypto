export const meta = {
  name: 'si9-init-steps-2-4',
  description: 'Implement SI9 init steps 2-4 and --health-sbox per Root ACK + C1-C5 supplement in the session worktree, then one review',
  phases: [
    { title: 'Implement', detail: 'one agent, sequential steps, commits in the session worktree' },
    { title: 'Review', detail: 'one independent review against the ACK and supplement' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Project: AI crypto trader; production is Linux on a MikroTik router (containers trader-vps/brain/sbox/workshop); SafeBox
"sbox" = the separate vault/signing box (uid 1010); Root0 = the image root supervisor; Root (Codex) = coordinator.
YOUR WORKTREE (the only place you may write): ${WT}, branch claude/p6-si9-init (HEAD e62ebcc17 = train 7f integration
d5187e901 + SI9 step 1 state_binding codec 8fdedab73 + sbox health/image wiring abc34dcac/0f3061de3). Read AGENTS.md and
CLAUDE.md there first. THE CONTRACT: read FULLY ${DIR}/ROOT_SI9_ENGINEERING_ACK.json (sha256 c49baf55...) and
${DIR}/ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json (sha256 1c5aa56b...; it answers C1-C5 and fixes the file ownership, request/
result schemas, bounds, pins format, basis, binding custody, health). Also useful: ${DIR}/SI9_DEFAULT_STARTUP_INVENTORY.json
(code map) and .cache/si-design/PLAN.md (SF-P ~369, health ~314, pins ~899, slot 4.13 ~1300-1315, SI9 ~2091-2120).
Rules: no secrets; no production init/key move/RouterOS/READY from binding alone/LIVE; never weaken an existing check or
assertion; every new refusal has a causal test; UTF-8 explicit file IO; pytest parametrize names never "request".
Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy,lint-imports}.exe; run tests with the worktree src first:
<venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))". Linux-only tests
(fcntl, O_NOFOLLOW, uid, FD passing) cannot run on Windows: write them correctly and list them. NEVER run Docker, ssh,
router, scripts/linux_gate.py or sync_state.py; never open credential/.env files or .claude/settings.local.json; never
touch any other worktree; do not push.
`

phase('Implement')
const impl = await agent(`${COMMON}
TASK: implement SI9 steps 2-4 exactly as the ACK + supplement fix them, in small commits (git add <exact files>; message
ending "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"), testing each before the next:
 a) C1 ledger: the SBOX_INIT LedgerKind and the actual first-row accessor the supplement names (MANIFEST row for every
    changed pinned file; read tests/safebox/frozen first).
 b) Effectful binding writer per "binding_custody": it requires an actual verified Ledger + the intent, cross-checks the
    first row kind SBOX_INIT and its hash against the binding before the generation-CAS write; the codec stays DATA.
 c) C2 server init_owner / root listener and the rootsock init handler + conn init-only exchange: exactly the supplement's
    generic v1 init request/result schemas, 1024 inner bounds, 65536 frame / 1000 ms / 300 s / 1 connection, 3 read-only
    ancillary FDs (INIT_INTENT, PinTable, INIT_BASIS) closed on malformed/cancel/disconnect, never a key FD; reuse the
    existing import admission and framing.
 d) C3/C4 Root side: the native Root init client in supervisor*/safebox_state (writes the durable INIT_INTENT Root0400
    no-replace, holds the PinTable and INIT_BASIS snapshot of /opt/sbox-bootstrap/source.json as the supplement says,
    performs the root.sock exchange, finalizes), the _WRAPPERS entry and wrappers.sh trader-safebox init, and the actual
    4/5/6 metadata FD handoff to the uid1010 child for ordinary start.
 e) Bootstrap binding verifier + normal-serve selector: matching authenticated binding (genesis = actual first SBOX_INIT
    row hash, pins = held PinTable hash, state_id = INIT_INTENT) -> normal sbx.serve; anything else -> existing UNRESTORED
    maintenance; never READY from the binding alone; no-binding IMAGE behaviour unchanged.
 f) --health-sbox in supervisor_image.py calling the original _require_live_role(k, "sbox") before reading the status
    word, and health.sh dispatching ROLE=sbox to it (replace the direct role.json read added in 0f3061de3).
 g) The PinTable: the supplement's canonical format1 Root0400 table of the actual ADV12 sbgk + bench public identities with
    a read-only parser role extension; init refuses missing/empty/incomplete pins; no PA2 key generator substitution; the
    key-owner producers themselves are NOT in scope (HOLD).
TESTS: causal controls for every refusal; happy path on real FileVault/Ledger objects in tmp dirs; crash points (after
genesis before binding; after binding before receipt; before Root finalization) stay STUCK and resume only with the
identical intent/binding; wrong UID, wrong FD count/kind, oversize/late frames refused; default normal start selected only
with a matching binding; --health-sbox refuses without a live sbox role.
If any supplement detail cannot be implemented as written against the code, STOP that item, keep committed work, and
report the exact conflict (file:line) instead of inventing. FINAL REPORT: commits (sha, subject), files, tests added, what
ran/passed locally, Linux-only tests to run natively (exact node ids), MANIFEST rows changed, open questions.`,
  { label: 'impl:si9-steps-2-4', phase: 'Implement' })

phase('Review')
const review = await agent(`${COMMON}
You are the ONE independent reviewer (read-only: do NOT edit or commit). Review git diff e62ebcc17..HEAD in ${WT} against the
ACK and the supplement. Report only real defects with evidence: contract deviations, security holes (privilege, FD leaks,
symlink/TOCTOU, Root files written by uid1010, key descriptors, fake READY), lost/weakened existing checks or tests, missing
refusals, crash/retry semantics that can overwrite/reinitialize, wrong MANIFEST rows, vacuous tests. Run the local tests you
can. Implementer's report: ` + '${JSON.stringify(impl)}'.replace('${JSON.stringify(impl)}', JSON.stringify(impl)),
  { label: 'review:si9-steps-2-4', phase: 'Review' })
return { impl, review }
