export const meta = {
  name: 'precondition-census-s2s3',
  description: 'Correct R1/R2 of the precondition census design, implement the narrow S2/S3 lease on a new branch, then review',
  phases: [
    { title: 'Implement', detail: 'R1/R2 correction addendum + S2/S3 source and tests, local commit in an isolated worktree' },
    { title: 'Review', detail: 'one independent skeptical reviewer' },
  ],
}
const B = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const BASE = '8e96edfe40701ad4d4504073d46d5d563a830023'
const BR = 'claude/p6-precond-s2s3'
const IMPL_SCHEMA = { type: 'object', properties: {
  worktree: { type: 'string' }, branch: { type: 'string' }, commit: { type: 'string' },
  addendum_path: { type: 'string' }, addendum_sha256: { type: 'string' },
  files: { type: 'array', items: { type: 'string' } }, pins: { type: 'string' },
  local_checks: { type: 'string' }, pregate: { type: 'string' },
  deviations: { type: 'array', items: { type: 'string' } }, open_items: { type: 'array', items: { type: 'string' } } },
  required: ['worktree', 'branch', 'commit', 'addendum_path', 'addendum_sha256', 'files', 'pins', 'local_checks', 'pregate', 'deviations', 'open_items'] }
const REVIEW_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
  findings: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, file: { type: 'string' }, claim: { type: 'string' }, evidence: { type: 'string' } },
    required: ['severity', 'file', 'claim', 'evidence'] } } },
  required: ['verdict', 'findings'] }
phase('Implement')
const impl = await agent(`You work in your OWN isolated git worktree. FIRST: run 'git checkout -b ${BR} ${BASE}' there and verify 'git rev-parse HEAD' == ${BASE} and a clean status. Only after that, edit. Make a local commit only; the commit message ends with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>". No push, no other worktree, no Docker, ssh, router or linux_gate legs. Never write in C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-* or run-* worktrees: they are frozen evidence (AGENTS lesson 78). Tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{ruff,mypy,lint-imports}.exe. Run host pytest with C:/Python314/python.exe -I, site.addsitedir('C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages'), sys.path[:0]=['src','.'] and --basetemp=C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/pt-tmp/precond. Stage explicit paths only (AGENTS golden rules 1b, lessons 73-78).

READ IN FULL:
(a) The design v2 ${B}/CLAUDE_NATIVE_PRECONDITION_CENSUS_DESIGN_V2.json (sha256 97dc493c...). Its draft code is in C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/census_v2/.
(b) Recon's review ${B}/RECON_PRECONDITION_V2_REVIEW.json: findings V2-R1 and V2-R2, plus its qualified points.
(c) Root's binding disposition ${B}/ROOT_PRECONDITION_V2_Q1_Q8_DISPOSITION.json (Q1-Q8, R1, R2).

STEP 1, the R1/R2 correction addendum. This is not a new broad design. Write ${B}/CLAUDE_NATIVE_PRECONDITION_CENSUS_V2_R1R2.json (Python, utf-8, \\n). It must state the exact corrected semantics:
- R1: a close failure anywhere (early proc close, child close, base close, final list) keeps a distinct FD_RETIREMENT outcome. Errno folding must never hide it. All other known closes still complete. The original error is kept as the cause. An ambiguous FD number is never re-closed. FD_RETIREMENT refuses before the fence, even in RECORD_ONLY.
- R2: RECORD_ONLY optional binding/declaration/program/compare failures stay diagnostic UNKNOWN / recorded_refusals. They never turn the original successful role verdict RED after effects. Already-mandatory source/declaration/FD-retirement refusals stay distinct and before the fence. Add no hidden new gate.
- Root's answers Q1-Q8 as binding (Q3: S2 exact root@172.31.0.3 int 22; Q4: residue recorded, never blanket NAMESPACE_FOREIGN; stop descendant sampling at unsafe ancestors; Q5: no automatic enforcement, _PRECONDITION_ENFORCED stays empty, promotion only through a separate reviewed switch; Q6: per-purpose caps; Q7: fd3 later).
Report its sha256.

STEP 2, implement ONLY the narrow lease Root granted (Q8): the existing installed-control S2/S3 producer, its constants, pins and affected tests.
- S2: in scripts/linux_gate.py _router_role_run, before root_role_mkrun_command. A second read-only census after the unchanged check_target and the exact pack, with literal .3/int22, the declaration read by AST from the PACKED control bytes, and the record run_dir/precondition-census.json.
- S3: in router_role_inner_main, after RouterLock.acquire and before _RootRoleFence. The module load moves above it. It uses the module's own _role_parent/_role_close, _role_uid_preabsence and _adv12_production_words. It keeps their original post-fence checks.
- ROLE_PRECONDITIONS goes in scripts/linux_si9_root_control.py only.
- router_role_main findings follow the R2 semantics.
- NOT S1: _router_run, router_main, target_command, target_answer_problems and check_target stay byte-identical. CLEAN/RETIRE/fence/nonce and run_installed_role stay unchanged. The adv12 oracle (tests/unit/deploy/test_si9_native_controls.py) and its pins stay unchanged.
- Update the UNCHANGED digest pins in tests/unit/scaffold/test_linux_gate_retire.py only for the functions you really changed. Add tests/unit/scaffold/test_linux_gate_precondition.py with host DATA tests using the existing fakes (_FakeRouter / _Trader patterns). Required tests:
  - every refusal path: no mkrun, no fence and no prefix call;
  - the R1 injections: early proc, child, base and final close failures, each also with a simultaneous reader failure, each giving FD_RETIREMENT before the fence;
  - the R2 control: a successful role result with S2 record-only BINDING and DECLARATION failures stays successful and is visibly unqualified;
  - prefix-parent symlink and g/o-write cases;
  - adv12_production/adv12_mounts EACCES is never read as ABSENT;
  - the S2 literal target refusal;
  - a positive control.
- Keep the record bounded, canonical and written with O_EXCL. No arbitrary path or command, no private data or key bytes.

BEFORE FINISHING:
- ruff check, ruff format --check and mypy --strict on the changed files; lint-imports.
- GIT_OPTIONAL_LOCKS=0 C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py <your worktree> --base ${BASE} must be GREEN.
- Host tests of the changed and new test files, compared against the base. Linux-only APIs that fail on Windows on both sides are named as such.
- Report the worktree path, branch, commit, addendum path and sha256, files, pins changed, checks, the pregate line, deviations and open items. Never claim a native result.`, { label: 'implement:precond-s2s3', phase: 'Implement', schema: IMPL_SCHEMA, isolation: 'worktree' })
if (!impl) return { impl: null }
phase('Review')
const review = await agent(`Independent skeptical reviewer, READ ONLY. Work in ${impl.worktree} with GIT_OPTIONAL_LOCKS=0 git show/diff/log and cat. Do not edit, and do not run Docker, ssh, router or pytest legs.
Review git diff ${BASE}..${impl.commit} (branch ${BR}). It implements the native precondition census S2/S3. The rules it must follow:
- ${B}/ROOT_PRECONDITION_V2_Q1_Q8_DISPOSITION.json (binding answers and R1/R2);
- ${B}/RECON_PRECONDITION_V2_REVIEW.json;
- the addendum ${impl.addendum_path} (sha256 ${impl.addendum_sha256});
- the base design ${B}/CLAUDE_NATIVE_PRECONDITION_CENSUS_DESIGN_V2.json.
Find concrete defects with file:line evidence:
- R1 not closed: any close failure that can be folded into an errno word, or that lets the fence run, or any ambiguous re-close.
- R2 not closed: any record-only failure that can turn a successful role verdict RED after effects.
- Any change to _router_run, router_main, target_command, target_answer_problems, check_target, CLEAN/RETIRE, the fence, nonce handling, run_installed_role or the adv12 oracle and its pins.
- S2 not limited to the literal root@172.31.0.3 int 22, or S2 reading the declaration from anything other than the packed bytes.
- S3 running after the fence, or not using the module's own readers.
- A refusal word that can be read as ABSENT or OK.
- An unbounded or non-O_EXCL record.
- Private reads, or an arbitrary path or command.
- _PRECONDITION_ENFORCED not empty, or any automatic promotion.
- UNCHANGED digest pins that do not match the committed functions (recompute them as the test does).
- Tests that would pass on the base code.
Mark a finding BLOCKING only for a concrete defect; otherwise give PASS with notes.`, { label: 'review:precond-s2s3', phase: 'Review', schema: REVIEW_SCHEMA })
return { impl, review }
