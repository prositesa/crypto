export const meta = {
  name: 'train5-harness-repair',
  description: 'Repair the hardening suites broken by Codex PR130/PR101/PR103 on train 5 (tests only), one review, fixes',
  phases: [{ title: 'Implement' }, { title: 'Review' }, { title: 'Fix' }],
}

const COMMON = `Project rules (CLAUDE.md/AGENTS.md are in your context): never push to codex/* branches; never force-push; commits end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; read/write text with explicit UTF-8; do NOT edit docs/HANDOFF.md or docs/spec/readme-answers.md. Tests only: no file under src/ changes.
Docker legs (6 slots shared; wait if all busy: docker ps --format "{{.Names}}" | grep -c "^trader-linux-slot-"): from your worktree
  C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <LABEL> -- <paths or node ids>
Never run the full gate or the router. Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check / ruff format --check <files>; MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <files>. pytest reserves the parametrize name "request".
H5 harness: tests/hardening/h5/ (catalogue.py rows/*.json, plugin.py, runner.py, test_mutation_round.py). A RUN row's anchor must occur exactly once in its target module; KILLED needs a call-phase assertion failure in a designated killing node with GREEN baselines before and after. Node ids for single rows: tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[<ROW-ID>] and ...::test_run_row_anchor_occurs_exactly_once_in_its_target[<ROW-ID>] (check the exact test names in test_mutation_round.py).`

const TASK = `${COMMON}
CONTEXT: train 5 = origin/claude/train-20261106e (98dcccc50): main-equivalent train 4 (claude/train-20261106d: DB_WRITE_FAILED repair PR139 with tests/support/journal_wait.py FUNCTIONAL_JOURNAL_WAIT_MS, H5 mutation round, B2/B3) + Codex's PR92, PR94, PR101, PR95, PR127, PR130, PR100, PR103. An independent integrated review found these breaks, all in test code we own:
1. PR130 turned ExecEngine.submit, dispatch_slice and resume into thin settlement wrappers; the bodies are now _submit, _dispatch_slice, _resume (src/trader/execution/engine.py ~566/577, 734/752, 975/986). The H1/H2 mutation helpers find their anchor inside the named method, so H1-M01, H1-M02 (anchors 'if self._journal.dispatch_state(key) is not None:' and 'async with lock:'), H1-M15 ('elif state == "SENT":' in dispatch_slice) and H2-M01 (resume) raise MutantNotAppliedError: tests/hardening/h1/test_mutations.py:96, :105, :275 and tests/hardening/h2/test_mutations.py:78. Point them at ExecEngine._submit (M01, M02), ExecEngine._dispatch_slice (M15) and ExecEngine._resume (H2-M01); verify each anchor occurs exactly once there; the public wrappers call self._<name> so a class-patched mutant is still reached. Change nothing else in those tests.
2. Three H5 RUN anchors no longer occur (keep each row's killing nodes):
   - tests/hardening/h5/rows/exec.json NEW-E11-CF-03 (PR130; engine.py ~1027 now 'reports.append(await self._settle_never_sent(record))'): suggested anchor '                if state == "CREATED":\\n                    reports.append(await self._settle_never_sent(record))\\n                elif state == "SENT":\\n' with replacement '                if state == "SENT":\\n';
   - tests/hardening/h5/rows/recon.json E9R-U9 (PR103, user_stream.py _new_epoch ~244 'for _, identity, _ in self._buffer'): suggested anchor '        self._held = True\\n        self._forget(identity for _, identity, _ in self._buffer)\\n        self._buffer.clear()\\n', replacement '        self._held = True\\n';
   - tests/hardening/h5/rows/recon.json M5-54 (PR103, _inline_gap now returns self._tag(lost)... over several lines ~345): suggested anchor '        self._new_epoch()\\n        return (\\n            *released,\\n            self._tag(lost),\\n', replacement the same without the _new_epoch line.
   Verify each against the actual train-5 source text and that the fault still means what the row's 'fault' says (re-derive if the suggestion is wrong); update the row notes in one line ('anchor re-derived after PR130/PR103').
3. NEW-E11-CF-06 (exec.json; deletes 'or uncertainty > bounds.clock_uncertainty_ns' in ExecEngine._stored) is predicted to SURVIVE: PR101 added a second K3 cap check at the TX1 boundary in _submit (engine.py ~631-641), so test_engine...test_refusals_before_tx1_store_and_send_nothing[uncertainty_cap] still sees CLOCK_SKEW. _stored's check is the only K3 cap guard on the TWAP slice path (_dispatch_slice -> _stored) and no test covers that path. Do: (a) keep CF-06 (or rename CF-06a, keeping ids unique and noting it) on the _stored anchor and give it a NEW killing test in tests/hardening/h5/ (NOT in tests/unit/execution, which is Codex's): a TWAP/slice entry whose LATER slice sees clock uncertainty above the cap is refused CLOCK_SKEW with nothing stored or sent for that slice (build it from the existing engine/TWAP rigs; read tests/unit/execution/test_engine.py and the TWAP tests to reuse rigs; use FUNCTIONAL_JOURNAL_WAIT_MS for any Core writer wait); (b) add a new RUN row NEW-E11-CF-06b anchored on the new TX1-boundary check (exact text from engine.py), killed by the existing uncertainty_cap test (through tests/hardening/h5/test_patient_kills.py's twin if test_engine's engine_rig still waits 500 ms; check). Both rows must come out KILLED.
4. tests/unit/service/test_app.py:618, :693, :745, :816 (added by PR130) build ExecutionStoreRuntime(journal_timeout_ms=500) for functional run_service/Store tests: switch these four to FUNCTIONAL_JOURNAL_WAIT_MS (import from tests.support.journal_wait); budget_ms on core_database_settings stays; no other change.
5. Then check for any OTHER anchor breakage: run the static anchor test for ALL H5 RUN rows (the exactly-once test, cheap) and the H1/H2/H3/H4 mutation test files.
In your isolated worktree: git fetch origin; git checkout --detach origin/claude/train-20261106e; make the changes; commit (one or two commits, clear messages); push: git push origin HEAD:refs/heads/claude/p5-train5-harness-repair (new branch; stop if it exists).
Verification (at most 4 Docker runs): leg A then leg B on [tests/hardening/h1 tests/hardening/h2 tests/unit/service/test_app.py tests/architecture + the H5 node ids for: all exactly-once anchor checks, and the kill runs of NEW-E11-CF-03, E9R-U9, M5-54, NEW-E11-CF-06(a), NEW-E11-CF-06b + the new slice test file]. Also update C:/Users/NSDAA/CRYPTO/.cache/hardening/h5/H5-TABLE.md (keep the previous as H5-TABLE-c6c0fd478.md): rows changed/added and counts.
Return the structured result.`

const RESULT = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'BLOCKED'] }, head: { type: 'string' }, summary: { type: 'string' }, legs: { type: 'string' }, open: { type: 'string' } },
  required: ['status', 'head', 'summary', 'legs', 'open'] }
const VERDICT = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, required_fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'required_fix'] } } },
  required: ['verdict', 'findings'] }

phase('Implement')
const impl = await agent(TASK, { label: 'implement', phase: 'Implement', schema: RESULT, isolation: 'worktree' })
if (!impl || impl.status !== 'DONE') return { impl, stopped: 'implement not DONE' }

phase('Review')
const review = await agent(`${COMMON}
ONE independent non-author review (read-only; no edits/commits/pushes; you may run ONE Docker leg A from a detached worktree you create and remove) of branch claude/p5-train5-harness-repair (head ${impl.head}) on top of origin/claude/train-20261106e. Goal: repair the hardening suites broken by Codex's PR130/PR101/PR103 without weakening anything: H1/H2 mutation installs re-pointed to ExecEngine._submit/_dispatch_slice/_resume; three H5 anchors re-derived (NEW-E11-CF-03, E9R-U9, M5-54); NEW-E11-CF-06 kept on ExecEngine._stored with a new slice-path killing test plus a new row NEW-E11-CF-06b on PR101's TX1-boundary K3 check; four PR130 test_app.py rigs switched to FUNCTIONAL_JOURNAL_WAIT_MS.
Check with evidence: each re-pointed mutant still means the same fault and is reached through the public wrapper; each re-derived anchor occurs once and its replacement realises the row's stated fault (not a different, weaker one); the new slice-path test genuinely exercises a LATER slice under excess uncertainty and would fail if _stored's cap check were removed (and not for setup reasons); CF-06b is a real fault killed in the call phase; no assertion, budget or killing node was weakened; nothing under src/ changed; test_app.py changes are only the four budgets.
Author summary: ${JSON.stringify(impl.summary).slice(0, 4000)}`, { label: 'review', phase: 'Review', schema: VERDICT })

let fixed = impl
if (review && review.verdict !== 'ACCEPT' && review.findings && review.findings.length) {
  phase('Fix')
  fixed = await agent(`${COMMON}
Apply this independent review to branch claude/p5-train5-harness-repair (head ${impl.head}). In your isolated worktree: git fetch origin; git checkout --detach origin/claude/p5-train5-harness-repair. Review: ${JSON.stringify(review).slice(0, 10000)}
Fix every finding you agree with (give reasons for any you reject), then rerun the affected nodes on leg A and leg B (at most 3 Docker runs), commit and push as a fast-forward: git push origin HEAD:refs/heads/claude/p5-train5-harness-repair. Update .cache/hardening/h5/H5-TABLE.md if rows changed.`, { label: 'fix', phase: 'Fix', schema: RESULT, isolation: 'worktree' })
}
return { impl, review, fixed }
