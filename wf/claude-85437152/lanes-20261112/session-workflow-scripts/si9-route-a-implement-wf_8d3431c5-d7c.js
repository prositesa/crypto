export const meta = {
  name: 'si9-route-a-implement',
  description: 'Implement the SI9 route A native ADV-12 controls (installed-role adv12 variant) and review it independently',
  phases: [
    { title: 'Implement', detail: 'one implementer in the session worktree, local commit only' },
    { title: 'Review', detail: 'one independent skeptical reviewer, read-only' },
  ],
}
const W = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const DESIGN = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/CLAUDE_SI9_ROUTE_A_DESIGN.json'
const ACK = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/ROOT_ROUTE_A_DESIGN_ACK.json'
const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    commit: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    linux_gate_nodes_changed: { type: 'array', items: { type: 'string' } },
    adv12_oracle_ast_sha256: { type: 'string' },
    adv12_native_assertions: { type: 'integer' },
    local_checks: { type: 'string' },
    pregate: { type: 'string' },
    deviations_from_design: { type: 'array', items: { type: 'string' } },
    open_items: { type: 'array', items: { type: 'string' } },
  },
  required: ['commit', 'files_changed', 'linux_gate_nodes_changed', 'adv12_oracle_ast_sha256', 'adv12_native_assertions', 'local_checks', 'pregate', 'deviations_from_design', 'open_items'],
}
const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, file: { type: 'string' }, claim: { type: 'string' }, evidence: { type: 'string' } },
      required: ['severity', 'file', 'claim', 'evidence'] } },
  },
  required: ['verdict', 'findings'],
}
phase('Implement')
const impl = await agent(`You implement one bounded, already-designed and owner-ACKed task. Work ONLY in the git worktree ${W}, which is checked out on branch claude/p6-si9-init at b34786de5 (clean). Commit locally there (one or a few commits, message ending with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"); do NOT push, do NOT switch branches, do NOT run Docker, the router, ssh or any linux_gate gate/pytest leg (the coordinator runs those). You may run local static tools and host-runnable pytest: tools are C:/Users/NSDAA/CRYPTO/.venv/Scripts/{ruff,mypy,lint-imports,python}.exe; for pytest put the worktree first: python -I -c "import sys; sys.path[:0]=['src','.']; import pytest; raise SystemExit(pytest.main([...]))" from ${W}. Many of these tests are Linux-only and skip on Windows; that is fine.

READ FIRST, fully: the design ${DESIGN} (JSON; its "result" holds the full design text with file:line references) and Root's binding ACK ${ACK}. Root ACKed Q1/2/3/4/6/7/10/11/12/15 as proposed and REQUIRES these changes: (Q4) the receipt must not rely on a 16 KiB pipe capacity: keep the receipt <= 4096 bytes and check F_GETPIPE_SZ before any wait, otherwise drain concurrently under the original timer; never wait-first then read (no deadlock). (Q5) drop ONLY CAP_DAC_OVERRIDE and CAP_DAC_READ_SEARCH (bits 1 and 2); no FOWNER/FSETID claim. (Q8) C-WS-ADV12-1 first start/restart/export is bounded setup observed only if it actually passes; never production acceptance. (Q9) on oracle failure retain the foreign layout, report INFRA + the uncertainty marker; no new chown/adoption/read cleanup. (Q10) avoid fd 3/4 dup2 aliasing by duplicating originals safely first; exact fd sets; never read key bytes. (Q13) do not guess or extend the 180 s timer; keep the additions minimal; the first governed run measures it. (Q14) end-to-end Root init is ROUTE_B_ONLY; no extra init negative. Also read the AGENTS.md lessons that apply (pregate, NO GUESSING, fixture qualification, lesson 41 async, lesson 46 overlapping guards, lesson 59 binding fence, lesson 69 receipts) — they are in your CLAUDE.md context.

IMPLEMENT exactly the design: NEW tests/unit/deploy/test_si9_native_controls.py (the pinned top-level oracle functions with no decorators and no test_ prefix, plus at least one ordinary host-runnable DATA test so a focused leg is never empty); scripts/linux_si9_root_control.py (ADV12 constants, the adv12 variant of run_installed_role and _adv12_oracle following _role_oracle/_metadata_oracle, ROLE_REQUIRED_SOURCE + the new file, pinned ADV12_ORACLE_AST_SHA256 and ADV12_NATIVE_ASSERTIONS computed from the final functions exactly the way _role_oracle computes its pin); tests/unit/scaffold/test_linux_si9_root_control.py (the AST-pin/free-name test beside the metadata pin, closed case refusals); and ONLY the 8 claimed scripts/linux_gate.py nodes (RouterJob.__post_init__ closed set, RouterJob.step, _InstalledRoleControl.run_installed_role Protocol, router_role_inner_main job set + dispatch, root_role_findings adv12 report, router_role_main flag + qualification INSTALLED_ARM_ADV12_COMPONENT_ONLY, router_main set, _parser --root-control choices) plus the 3 new tests in tests/unit/scaffold/test_linux_gate_router.py. Preserve byte-for-byte every existing pin (ROLE_ORACLE_AST_SHA256, METADATA oracle pin), variant, courier, fence, timer and all product files (no edit to deploy/router/*, src/*, KERNEL_SHA, MANIFEST). Keep everything else of linux_gate.py untouched (the multi-target selector is separate later work).

BEFORE FINISHING: ruff check + ruff format --check + mypy on every changed file; lint-imports; GIT_OPTIONAL_LOCKS=0 C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py ${W} --base b34786de5 must be GREEN; run the host-runnable parts of the changed test files. Report precisely: the commit sha, files, the exact linux_gate nodes changed, the pinned sha and assertion count, local results, the pregate line, any deviation from the design (with reason), and open items. Never claim a native result.`, { label: 'implement:si9-route-a', phase: 'Implement', schema: IMPL_SCHEMA })
if (!impl) return { impl: null }
phase('Review')
const review = await agent(`You are an independent skeptical reviewer. READ ONLY: never edit, commit, checkout or stash in ${W}; use only "GIT_OPTIONAL_LOCKS=0 git -C ${W} show/diff/log" and cat. Do not run Docker, pytest legs or the router.

Review the commits on branch claude/p6-si9-init after b34786de5 (head reported by the implementer: ${impl.commit}). They implement the SI9 route A native ADV-12 controls: read the design ${DESIGN} and Root's binding ACK ${ACK} first, then the diff (git diff b34786de5..${impl.commit}).

Find concrete defects with file:line evidence: (1) any of Root's required fixes missing or wrong (receipt <= 4096 with F_GETPIPE_SZ check or concurrent drain, no wait-first deadlock; only CAP_DAC_OVERRIDE/CAP_DAC_READ_SEARCH dropped, bounding set first while CAP_SETPCAP is effective, then capset, ambient clear; retain-on-failure with INFRA and no chown/adoption/read cleanup; fd 3/4 aliasing avoided; no key bytes read; no timer change); (2) any edit outside the 8 claimed linux_gate nodes, or any change to existing pins, variants, courier, fence, timer, product files, KERNEL_SHA or MANIFEST; (3) oracle correctness: would each control actually bite (a broken key owner, a granted DAC cap, an extra fd in the FD7 child, a regenerated key) or could it pass vacuously; are oracles exact; (4) the AST pin and assertion count: recompute them yourself from the committed file exactly as _role_oracle does and compare to the pinned literals; (5) arbitrary command/path/payload/UID API introduced anywhere; (6) the tests in tests/unit/scaffold for the new case and the new gate tests: do they refuse the right things. Return BLOCKING only for concrete defects; otherwise PASS with notes.`, { label: 'review:si9-route-a', phase: 'Review', schema: REVIEW_SCHEMA })
return { impl, review }