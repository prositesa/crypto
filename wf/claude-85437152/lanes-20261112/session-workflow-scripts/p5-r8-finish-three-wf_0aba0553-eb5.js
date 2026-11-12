export const meta = {
  name: 'p5-r8-finish-three',
  description: 'Finish the open parts of PR57 (architecture failures) and PR60 (native slice reservation) before the stacked gate',
  phases: [{ title: 'PR57' }, { title: 'PR60' }],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const RULES = `You work for Claude session 85437152, owner of Phase 5. Spend tokens on code only. Own isolated worktree; on the named branch: fetch,
'git checkout -B work origin/<branch>', before each push 'git fetch origin && git merge --no-edit origin/<branch>', push 'git push origin HEAD:<branch>';
ordinary merges, never rebase/force-push. Never create any file/dir named .git or a repo copy under ${MAIN}/.cache. docs/HANDOFF.md and
readme-answers: do not edit. Linux: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>' (one leg at a time). No full gate.
Windows ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy. Never weaken an assertion, scope law, limit or product rule; a rule change needs its plan
line. Live lock stays closed; no secret anywhere. Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Report briefly:
head, what you did per item, counts per leg, what stays open (and update the PR body's "open" list with gh).`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, head_sha: { type: 'string' }, done: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'head_sha', 'checks'] }
const [a, b] = await parallel([
  () => agent(`${RULES}
PR #57 branch claude/p5-mv17-trade (Bybit/OKX signed reads and trade faces behind the venue licence). Its fixer reported both Linux legs RED only on 11
failures in tests/architecture (find them by running tests/architecture on leg B). First merge origin/main into the branch (it now holds PR #20, #41, #52;
HANDOFF/readme conflicts: main's version; for test count pins such as len(PHASE_5_GRANTS) compute the real merged count). Fix the 11 at their real cause
against .cache/mv-design/PLAN.md MV9/MV17/MV18 and tests/architecture/rules/scope_mv.py (exact grants, plan lines cited). Then run tests/architecture,
tests/unit/adapters/bybit, tests/unit/adapters/okx, tests/unit/boundary and the PR's own tests on legs A and B. Leave the F6 reads and FakeBybit/FakeOKX
(MV11/MV16) open, listed in the PR body.`, { label: 'pr57:fix', phase: 'PR57', schema: IMPL, isolation: 'worktree' }),
  () => agent(`${RULES}
PR #60 branch claude/p5-e14-tools (E14 execution tools). Its fixer left it NOT GREEN: the native SliceAdmission port does not exist. The risk ledger
binds one client id per reservation (one OrderBinding, one DISPATCH event); TWAP needs a native publication that binds each later slice's client id to the
same reservation, releases a NOT_SENT or REJECTED slice's share, and releases the unsent remainder when the run ends (max_slices, a stop). First merge
origin/main (holds PR #20, #41, #52; for count pins compute the real merged count). Build the SliceAdmission port in the risk ledger per
.cache/p5-design/PLAN.md E14 and the P4 R8 rules (.cache/p4-design/PLAN.md; every P4 golden byte-identical), wire the production SliceReservation guard to
it, with tests: every slice bound to the same reservation, shares released on NOT_SENT/REJECTED, remainder released at the end, no over-reservation, restart
replays the same ledger. Run tests/unit/execution, tests/unit/risk, tests/architecture on legs A and B.`, { label: 'pr60:fix', phase: 'PR60', schema: IMPL, isolation: 'worktree' }),
])
return { pr57: a, pr60: b }
