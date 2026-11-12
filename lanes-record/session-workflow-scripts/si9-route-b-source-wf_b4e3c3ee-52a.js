export const meta = {
  name: 'si9-route-b-source',
  description: 'Implement SI9 route B step 4 source (native oracle file, harness cases, gate nodes, step-4 DATA qualification) on a new branch, then review',
  phases: [
    { title: 'Implement', detail: 'isolated worktree, branch claude/p6-si9-routeb from 8e96edfe4, local commit' },
    { title: 'Review', detail: 'one independent skeptical reviewer' },
  ],
}
const B = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const BASE = '8e96edfe40701ad4d4504073d46d5d563a830023'
const BR = 'claude/p6-si9-routeb'
const IMPL_SCHEMA = { type: 'object', properties: {
  worktree: { type: 'string' }, commit: { type: 'string' }, files: { type: 'array', items: { type: 'string' } },
  pins: { type: 'string' }, step4_qualification: { type: 'string' }, local_checks: { type: 'string' }, pregate: { type: 'string' },
  deviations: { type: 'array', items: { type: 'string' } }, open_items: { type: 'array', items: { type: 'string' } } },
  required: ['worktree', 'commit', 'files', 'pins', 'step4_qualification', 'local_checks', 'pregate', 'deviations', 'open_items'] }
const REVIEW_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
  findings: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, file: { type: 'string' }, claim: { type: 'string' }, evidence: { type: 'string' } },
    required: ['severity', 'file', 'claim', 'evidence'] } } },
  required: ['verdict', 'findings'] }
phase('Implement')
const impl = await agent(`You work in your OWN isolated git worktree.

FIRST, before any edit:
- run 'git checkout -b ${BR} ${BASE}';
- verify that HEAD is ${BASE} and that the status is clean.

Rules:
- Make a local commit only. The message states what changed and ends with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
- No push. No Docker, ssh, router or linux_gate legs.
- Never write in .claude/worktrees/c85-*, run-* or wf_80a734bd-fdf-1. Those are frozen evidence or another branch (AGENTS lessons 73 and 78).
- Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{ruff,mypy,lint-imports}.exe.
- Host pytest: C:/Python314/python.exe -I with site.addsitedir('C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages'), sys.path[:0]=['src','.'] and --basetemp=C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/pt-tmp/routeb.
- Stage explicit paths only.

TASK: SI9 route B, step 4 source (Root's 22:28 UTC disposition: 'proceed source/harness/step4/kit preparation and freeze exact packet').

READ IN FULL:
(a) The design ${B}/CLAUDE_SI9_ROUTE_B_DESIGN_V2.json (sha256 3c437230...). Read its source_delta, native_harness, controls, continuity_rules, steps 4 and 5, readiness_rule, failure_rule and window_rule.
(b) Root's binding answers ${B}/ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json. Note Q6 (three closed cases with 600/90/180 s budgets), Q7, Q11 and Q14.
(c) The route A pattern you mirror: tests/unit/deploy/test_si9_native_controls.py, scripts/linux_si9_root_control.py (the ADV12 case: names, AST pin, assertion count, receipt limit, run skeleton) and their scaffold tests.

IMPLEMENT exactly the design's source_delta:
- NEW tests/unit/deploy/test_si9_route_b_controls.py, containing:
  - the native functions _si9b_* and _root_si9b_prepare/_observe/_retire, with the literal tables;
  - the laptop judge (_si9b_table_findings, _si9b_transition_findings, _si9b_judge, ROUTE_B_STEPS);
  - DATA tests: literal parity with the producer words and modes (adv12_keyowner, adv12_pins, safebox_state, supervisor_image); the classifier over producer-shaped observations; mountinfo judge parity with supervisor.workshop_mount_observation and sbox_mount_observation on synthetic tables; the KAT import/init acceptance; and the bootstrap_bound serve qualification (critique B1 / Root Q11, see STEP-4 QUALIFICATION below);
  - AST pin and free-name checks.
- scripts/linux_si9_root_control.py: the ROUTE_B_* constants, run_route_b(case) on the existing simple run() skeleton, and main() accepting exactly one of the three cases. Leave the existing cases byte-identical.
- tests/unit/scaffold/test_linux_si9_root_control.py: new tests only.
- scripts/linux_gate.py, EXACT nodes only: RouterJob.__post_init__ closed root_control set, the _parser --root-control choices, and a closed branch in root_control_findings (qualification ROUTE_B_NATIVE_OBSERVATION_ONLY). Do NOT change _router_root_control, router_main, the role/installed paths, the S1/S2/S3 census code or the retirement program.
- tests/unit/scaffold/test_linux_gate_router.py: new tests only.
- No product file changes. That means deploy/router/**, src/trader_safebox/**, MANIFEST.toml, KERNEL_SHA and the hardening pins.

STEP-4 QUALIFICATION (Root Q11): on x86 DATA, qualify whether the ORIGINAL bootstrap_bound serve path reaches its first status, and pin the health word (W_BOUND) from that actual result.
- Host Windows may be unable to run it. If so, write the test so it runs on the Linux x86 legs, and report it as unrun here.
- If the original serve ends before its first status (for example CONSENT_UNATTESTED), that is a PRODUCT DEFECT. STOP and report it with the measured cause. Do not narrow the oracle and do not fix product code.

BEFORE FINISHING:
- Run ruff check, ruff format --check and mypy --strict on the changed files, then lint-imports.
- Run GIT_OPTIONAL_LOCKS=0 C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <worktree> --base ${BASE}. It must be GREEN.
- Run the host tests of the changed and new files against the base. Name any Linux-only failures.
- Do a mutation check of the new oracle and judge (lesson 46).

REPORT: the worktree, commit, files, pins, the step-4 qualification result or STOP, the checks, the pregate line, deviations and open items. Never claim a native result.`, { label: 'implement:si9-routeb', phase: 'Implement', schema: IMPL_SCHEMA, isolation: 'worktree' })
if (!impl) return { impl: null }
phase('Review')
const review = await agent(`Independent skeptical reviewer. You are READ ONLY: work in ${impl.worktree} using GIT_OPTIONAL_LOCKS=0 git show/diff/log and cat. Do not edit, and do not run Docker, ssh, router commands or pytest legs.

Review git diff ${BASE}..${impl.commit} (SI9 route B step-4 source) against:
- ${B}/CLAUDE_SI9_ROUTE_B_DESIGN_V2.json, especially controls, continuity_rules and source_delta;
- ${B}/ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json.

Find concrete defects, each with file:line evidence:
- a native function that reads key bytes or private data, or writes outside the exact layout names;
- a classifier or judge that can read EACCES or REFUSED as ABSENT, or that passes on missing evidence (Q6 says missing evidence is UNQUALIFIED);
- continuity rules that differ from the design (5-field O0->O1, 9-field O1->O2);
- a budget other than 600/90/180 s;
- any change to existing cases, the route A oracle and its pins, the census S2/S3 or the retirement program;
- linux_gate changes outside the named nodes;
- any product file change;
- pins that do not match the committed oracle (recompute them as the scaffold test does);
- the step-4 bound-serve qualification narrowed or faked;
- tests that would pass on the base.

Mark a finding BLOCKING only when it is a real defect.`, { label: 'review:si9-routeb', phase: 'Review', schema: REVIEW_SCHEMA })
return { impl, review }
