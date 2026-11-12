export const meta = {
  name: 'si9-route-a-design',
  description: 'Read-only design of the SI9 route A native ADV-12 controls inside the governed root-control harness',
  phases: [{ title: 'Design', detail: 'one architect, read-only, exact feasibility per control' }],
}
const SCHEMA = {
  type: 'object',
  properties: {
    harness_pattern: { type: 'string' },
    case_name: { type: 'string' },
    files: { type: 'array', items: { type: 'object', properties: { path: { type: 'string' }, change: { type: 'string' } }, required: ['path', 'change'] } },
    linux_gate_nodes: { type: 'array', items: { type: 'string' } },
    controls: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, feasible_in_trader_test: { type: 'boolean' }, method: { type: 'string' }, oracle: { type: 'string' }, blocker: { type: 'string' } },
      required: ['id', 'feasible_in_trader_test', 'method', 'oracle', 'blocker'] } },
    kernel_sha_or_manifest_impact: { type: 'string' },
    risks: { type: 'array', items: { type: 'string' } },
    open_questions_for_root: { type: 'array', items: { type: 'string' } },
  },
  required: ['harness_pattern', 'case_name', 'files', 'linux_gate_nodes', 'controls', 'kernel_sha_or_manifest_impact', 'risks', 'open_questions_for_root'],
}
phase('Design')
return await agent(`You are the architect for one bounded task. READ ONLY: do not edit, commit, checkout, stash or write any file anywhere; do not run Docker, pytest, ssh or the router. Read from the source of branch claude/p6-si9-init head b34786de5 using "GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show b34786de5:<path>" (never the session worktree, which is busy).

TASK CONTEXT. Phase 6 task SI9 (safe-box initialization and the ADV-12 key owners) passed its native unit packet on the router. Root (the owner of the router harness) accepted "route A": the uid/capability/FD controls run natively as root inside the throwaway router test container trader-test (aarch64, image 0.1.3, Python 3.14.8, root login only there) as SOURCE-PINNED ORACLE FUNCTIONS executed by the governed root-control harness scripts/linux_si9_root_control.py, dispatched by scripts/linux_gate.py (router-pytest --root-control <closed case>). Root RELEASED to Claude: a NEW tests/unit/deploy/test_si9_native_controls.py, one new fixed source-pinned oracle case in scripts/linux_si9_root_control.py, its existing tests in tests/unit/scaffold/test_linux_si9_root_control.py, and, only if needed, narrow scripts/linux_gate.py edits (new fixed case argument/dispatch/report identity + matching existing gate tests), with the exact linux_gate nodes claimed BEFORE editing. Constraints from Root: preserve every original case and the source/archive/installed-harness before-after identity, exact oracle AST and output schema discipline, owned empty layout, no_new_privs/caps/FDs/timer/cleanup; no arbitrary command/path/payload/UID API; route A can never claim route B (real image, RouterOS mount table, workshop/sbox containers).

The controls to design (from .cache/p6-full-closure/claude-si9-operating-inventory-20261109/CLAUDE_SI9_KEY_OWNER_ABI_PROPOSAL.md section 6 and CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md near line 488, at C:/Users/NSDAA/CRYPTO/.cache/...; read both):
- C-SB-ADV12-1 real uid 1011 custody of the sbgk key; EACCES for 1010/1012/1013/1000; a restart keeps inode and identity.
- C-SB-ADV12-2 an unmounted /data/sb creates nothing.
- C-SB-ADV12-3 Root without CAP_DAC_OVERRIDE / CAP_DAC_READ_SEARCH completes (never grant a capability to pass).
- C-SB-ADV12-4 real Root -> 1210 DERIVE through FD7 with no CAP_DAC_OVERRIDE/DAC_READ_SEARCH; 1201-1206/1221-1226 get EACCES on bench.key; the child sees only FD7.
- C-WS-ADV12-3 /data/si emptied while the export exists: FROZEN_KEY_MISSING, no new key.
- C-WS-ADV12-5 TRADER_VAULT_KEY in the workshop env: WORKSHOP_VAULT_KEY_REFUSED, exit 78.
- end-to-end Root trader-safebox init (root.sock + the 3-FD exchange) in a temporary layout, if feasible in route A at all.

READ: scripts/linux_si9_root_control.py fully (run(), run_installed_role(), _role_oracle and its ROLE_ORACLE_AST_SHA256 / ROLE_NATIVE_ASSERTIONS pinning, _child, _retire, main and CASE), the linux_gate.py router root-control parts (RouterJob.__post_init__ closed set near line 1899, step, _router_root_control near 5204, the report validators near 5237-5340, the dispatch near 4888/4951/5136), tests/unit/scaffold/test_linux_si9_root_control.py and the related parts of tests/unit/scaffold/test_linux_gate_router.py, tests/unit/deploy/test_safebox_role.py (_root_sbox_role and kernel: the existing oracle pattern), deploy/router/adv12_keyowner.py, deploy/router/adv12_pins.py, deploy/router/supervisor.py (ServiceSpec, _UIDS, _fork_exec, PRIVATE_READ_FD, NativeClock), deploy/router/supervisor_image.py (_serve_workshop, _workshop_idle, _sbox_init, the vault-key refusal), deploy/router/safebox_state.py (run_init), and tests/unit/deploy/test_adv12_keyowner.py (its World fixture, Kernel fake and the monkeypatched SB/SI/uids).

DELIVER a precise design: (1) which harness pattern to extend (the simple si9-fd3 style run() or the installed-role run_installed_role lifecycle) and why, minimal yet keeping all harness discipline; (2) the case name; (3) per control: feasible in trader-test or not, the exact method (temporary layout under the harness-owned directory, which module constants are redirected and how, real uids used, how caps are dropped with prctl/capset as root before calling the owner, how EACCES is observed by a child as each uid, how 'the child sees only FD7' is observed via /proc/self/fd), the exact oracle (expected words, exit codes, stat fields), or the blocker; (4) the exact linux_gate.py nodes that must change; (5) files to add/change, and whether KERNEL_SHA (supervisor.py) or the safe-box MANIFEST is affected; (6) risks (e.g. trader-test lacking those uids is fine for setuid, but does it lack capabilities to drop, does the image have prctl via ctypes, does PR_SET_NO_NEW_PRIVS conflict with setuid); (7) concrete questions for Root that the code does not decide. Be exact, cite file:line from b34786de5.`, { label: 'design:si9-route-a', phase: 'Design', schema: SCHEMA })