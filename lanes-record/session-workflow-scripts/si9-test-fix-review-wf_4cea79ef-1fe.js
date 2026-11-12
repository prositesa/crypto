export const meta = {
  name: 'si9-test-fix-review',
  description: 'Independent read-only review of the SI9 x86 RED test-oracle fixes (3ace40125)',
  phases: [{ title: 'Review', detail: 'one skeptical reviewer, read-only' }],
}
const SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          test: { type: 'string' },
          severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] },
          claim: { type: 'string' },
          evidence: { type: 'string' },
        },
        required: ['test', 'severity', 'claim', 'evidence'],
      },
    },
  },
  required: ['verdict', 'findings'],
}
phase('Review')
const r = await agent(`You are an independent skeptical reviewer. READ ONLY: do not edit, commit, checkout, or write any file in the worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f (a receipt run is active there and the tree must stay frozen; read with git show / git diff / cat only, and use GIT_OPTIONAL_LOCKS=0 for every git command). Do not run Docker, pytest or the router.

Review commit 3ace40125 against its parent cd7b6c4bb on branch claude/p6-si9-init: run "GIT_OPTIONAL_LOCKS=0 git -C <worktree> show 3ace40125" and read the full commit message, which states the measured causes. The commit changes ONLY tests (and one safe-box MANIFEST row) to repair 5+5 x86 focused failures. The project forbids weakening assertions or relabelling RED as GREEN. Your job is to find any way the new tests are WEAKER than the original intent, or wrong.

Check each change concretely:
1. tests/unit/deploy/test_image_supervisor.py test_workshop_idle_returns_0_on_term_without_any_child: product deploy/router/supervisor_image.py _workshop_idle (pthread_sigmask SIG_BLOCK {TERM,INT,HUP} then sigwait). The measured fact: while sleeping in rt_sigtimedwait, /proc/<pid>/status SigBlk shows 0 (Linux do_sigtimedwait sets real_blocked and clears the awaited signals from blocked). Verify from your knowledge of the Linux kernel that this is right; verify syscall numbers rt_sigtimedwait x86_64=128 and aarch64=137 (asm-generic); verify CPython signal.sigwait uses rt_sigtimedwait on glibc 64-bit; judge whether the new oracle (wait for the syscall number in /proc/<pid>/syscall, then TERM, then the child's post-return mask == [1,2,15], 'no-child', rc 0, empty stderr) proves at least what the old one intended (blocked, then waited, no child). Consider whether /proc/<pid>/syscall is readable for a same-uid child in a Docker container and in a RouterOS container (ptrace access mode ATTACH_FSCREDS, Yama), and whether any race lets the test pass while the product is broken (e.g. if pthread_sigmask were removed, would the test still pass? if sigwait were replaced by pause()?). Check the finally block closes pipes on every path and cannot mask the original failure.
2. tests/unit/deploy/test_adv12_keyowner.py test_a_leftover_staging_directory_holds_and_is_preserved: read deploy/router/adv12_keyowner.py (_Declared, _directories, _ensure, _generate, _child_dir) and commit c483559d9. The test fake Kernel records ServiceSpec construction in 'spawned' and real forks in 'forks'. Is replacing 'spawned == []' with 'forks == []' plus exactly two declarations a faithful oracle? Is creating the absent trust directory before the staging-leftover HOLD a PRODUCT defect against the module's own docstrings ('HOLDs with nothing created', 'Leftover ... HOLD before any directory is published') or acceptable? Be precise: quote the docstrings and the code order.
3. tests/safebox/test_bound_start.py test_held_records_of_another_intent_are_refused: other_root.mkdir(0o700) added; confirm the test still reaches the intended 'state binding genesis refused' guard and not an earlier refusal.
4. src/trader_safebox/data/MANIFEST.toml: the row for tests/safebox/test_bound_start.py must equal the sha256 of the committed file bytes (git show 3ace40125:tests/safebox/test_bound_start.py | sha256sum).
5. The ENC-3 tripwire (tests/architecture/test_tripwires.py) must accept the new read_text(encoding='utf-8').

Return verdict BLOCKING only for a concrete defect with evidence; otherwise PASS with notes.`, { label: 'review:si9-3ace', phase: 'Review', schema: SCHEMA })
return r