export const meta = {
  name: 'si9-fixes-and-key-owners',
  description: 'Fix the SI9 review findings, then implement the released key-owner producers, then one review',
  phases: [
    { title: 'Implement', detail: 'one agent: review fixes first, then N1-N4 + W1-W4 key-owner producers' },
    { title: 'Review', detail: 'one independent review of the new delta' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DIR = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const COMMON = `
Project: AI crypto trader; production Linux on a MikroTik router; SafeBox "sbox" (uid 1010) is the vault/signing box; Root0
is the image root supervisor; Root (Codex) is the coordinator. YOUR WORKTREE (only place you may write):
${WT}, branch claude/p6-si9-init, HEAD 50103d665 (SI9 steps 1-4 + health already implemented and pushed). Read AGENTS.md
and CLAUDE.md there. CONTRACTS (read fully): ${DIR}/ROOT_SI9_ENGINEERING_ACK.json, ${DIR}/ROOT_SI9_C1_C5_LITERAL_SUPPLEMENT.json,
${DIR}/ROOT_SI9_KEY_OWNER_ABI_ACK.json (sha a17c8d43; the key-owner decisions), ${DIR}/CLAUDE_SI9_KEY_OWNER_ABI_PROPOSAL.md
(the proposal Root ACKed, with its N1-N4 new files and W1-W4 wiring), and ${DIR}/SI9_STEPS_2_4_IMPL_AND_REVIEW.json (the
previous implementer's report and the independent review findings). Rules: no secrets; no production init, key move,
RouterOS, READY from binding, LIVE; never weaken an existing check/assertion; every new refusal gets a causal test;
explicit UTF-8 IO; parametrize names never "request"; MANIFEST rows only for changed pinned files; keep KERNEL_SHA and any
pin literal equal to the new bytes. Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{python,ruff,mypy,lint-imports}.exe; run
tests with src first: <venv python> -I -c "import sys; sys.path[:0]=['src','.']; import pytest; sys.exit(pytest.main([...]))".
Linux-only tests cannot run here: write them correctly and list them. NEVER run Docker, ssh, router, scripts/linux_gate.py,
sync_state.py; never open credential/.env files or .claude/settings.local.json; never touch other worktrees; do not push.
Remove any pytest-of-* temp directory you create inside the worktree before finishing (the tree must be clean).
Commit in small steps (git add <exact files>; messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>").
`

phase('Implement')
const impl = await agent(`${COMMON}
PART 1, REVIEW FIXES (do first, each with causal tests):
 F1 (medium) init_owner.initialize must call read_binding(vault) BEFORE touching sbox.db: if a binding exists, only resume
    an existing ledger whose verified row 1 is SBOX_INIT and matches that binding; never create sbox.db or a new genesis then
    (STUCK otherwise). Test: vault already bound + sbox.db missing/empty -> refused, no file created, no row written.
 F2 (medium) add causal tests for every new refusal the review listed with zero references, Root side in
    deploy/router/safebox_state.py (_prepare_init, run_init, open_init_metadata: intent differs, vault refused, lock refused,
    record empty, directory refused, private mount/mounts unavailable, namespace differs, daemon generation changed, held
    record changed, custody changed, identity refused, root exchange verb refused, init metadata differs) using the
    monkeypatch-tmp approach of tests/unit/deploy/test_safebox_initialization.py:216-236 (MOUNT, ROOT_UID, SBOX_UID ...),
    plus Root crash/retry: existing INIT_INTENT/state_id reused, INIT_BASIS preserved, changed pins/basis freeze; and the
    daemon side in init_owner.py (init request differs, native owner/process refused, descriptor changed, bound ledger
    refused for symlink/second hard link, bound/init inputs refused, owner self-close refused, root init verb unavailable,
    init payload refused).
 F3 (low) a re-run of trader-safebox init with INIT_RESULT present must not print a bare success without the daemon: it
    must re-verify through the daemon (or report the exact existing state without claiming BOUND when the daemon is not
    bound); test it.
 F5 (low) tests for the positive path of bootstrap._metadata_slots (all three root:root 0400) and bootstrap._bound with
    the production owner/paths; rename/restate test_bootstrap_source_has_no_normal_serve_or_environment_key_import so its
    name matches the new guarded behaviour without weakening it.
 Report F4 (PA-2 key-mode pin parser mismatch) and F6 (pre-existing PA-2 pins path) as notes only; do not change PA-2.
PART 2, KEY-OWNER PRODUCERS exactly per ROOT_SI9_KEY_OWNER_ABI_ACK (it overrides the proposal where they differ): NEW files
 N1-N4 (deploy/router/adv12_keyowner.py, deploy/router/adv12_pins.py and their whole tests, or the exact names the ACK
 fixes) and the W1-W4 wiring the ACK releases (supervisor.py _UIDS row + KERNEL_SHA, supervisor_image call sites,
 Dockerfile user + COPY, image-context/container_checks rows). sbgk1011: raw32 0600 key in an immutable Root directory,
 created only if absent, never regenerated; changed key / leftover temp -> HOLD (no deletion); identity record per the ACK.
 bench: PLAN Root0400 with the fixed 1210 child reading via FD7, no private output; the current PA1 native Root protected
 read-only si-out/bench.identity only; PA-2 content-only 65534 REFUSED; a missing real bench keeps init HOLD (never a fake
 or local key). Pins: written only in explicit init step 0, seq 1, no LF, no auto-repin; must satisfy parse_held_pins /
 require_init_pins already on the branch. Bake the producer caller and image rows (no disconnected-only delivery). Then
 prepare (do NOT implement) the "exact minimal IMAGE first-start leaf proposal" for the real bench identity the ACK asks
 for, as a short markdown section in your final report.
FINAL REPORT: commits (sha + subject), files, tests added, what ran locally, the exact Linux-only native selectors, MANIFEST
and pin changes, the bench leaf proposal, open questions.`, { label: 'impl:si9-fixes+keyowners', phase: 'Implement' })

phase('Review')
const review = await agent(`${COMMON}
You are the ONE independent reviewer (read-only, do NOT edit or commit). Review git diff 50103d665..HEAD in ${WT} against
the contracts and the earlier review findings. Report only real defects with evidence: unfixed or wrongly fixed F1/F3,
refusals still without causal tests, key custody holes (private key readable by Root or others, regeneration possible,
deletion of leftovers, fake/local bench key, PA-2 substitution), pins written outside init step 0 or with LF, disconnected
producers, wrong MANIFEST/KERNEL_SHA/pin literals, weakened existing tests. Run the local tests you can.
Implementer report: ` + JSON.stringify(impl), { label: 'review:si9-fixes+keyowners', phase: 'Review' })
return { impl, review }
