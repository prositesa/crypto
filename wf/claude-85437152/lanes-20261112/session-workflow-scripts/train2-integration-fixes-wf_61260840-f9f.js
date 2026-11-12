export const meta = {
  name: 'train2-integration-fixes',
  description: 'Fix the integration failures the train-2 gate found, each on its owning branch, with one review',
  phases: [
    { title: 'Fix', detail: 'SI8 rules, Recon vs H2/H4 mutants, SI5 vs guard, H3 pipe + thread leak' },
    { title: 'Review', detail: 'one independent review of all fixes' },
    { title: 'Apply', detail: 'apply upheld review findings' },
  ],
}
const ROOT = 'C:/Users/NSDAA/CRYPTO'
const RUN = ROOT + '/.claude/worktrees/c85-train2/.cache/linux-gate/TRAIN2-97276118d/run-0001'
const SCR = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/t2fix'
const COMMON = `
Context: integration train claude/train-20261106b (97276118d) = train1 b594a6ed5 (main + Kimi PR26/PR117 + hardening H1 77bd3b3bf, H2 0f7cf532f, H4 d83020876) + SI5 PR126 7e77318b7 + H3 PR112 fef68dbde + Recon PR123 bb4598771 + SI8 PR120 926858122. Its full gate is RED; logs: ${RUN}/pytest-A.log and pytest-B.log. Each item below was GREEN on its own branch; these are integration failures.
Rules (AGENTS.md applies):
- Work in YOUR isolated worktree. Get the owning branch with: git fetch origin; git checkout --detach origin/<branch>. Commit there and publish with: git push origin HEAD:refs/heads/<branch> (fast-forward only; never force, rebase or reset). The branch is checked out elsewhere on this machine, so never 'git checkout <branch>' by name.
- Never weaken an existing assertion to make it pass. If an existing pinned count/tuple/anchor must change because the plan-correct code changed, change it to the exact new truth and say why with a plan cite. Never use the parametrize name 'request'.
- Safe-box files (src/trader_safebox, tests/safebox, tests/invariants, deps/locks/safebox.lock) are pinned in src/trader_safebox/data/MANIFEST.toml: every changed/new file there needs its row updated/added (kind FILE, sha256 of the exact bytes); run tests/safebox/frozen.
- Tests ONLY via Docker from your worktree root: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>  (and --leg B once for the final selection). At most 3 runs per agent. Logs only under ${SCR}/<unique>.log (mkdir -p). Never run the full 'gate' command or the router.
- Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check / ruff format --check on changed files (add --no-cache if the sandbox refuses a cache dir); mypy --strict with MYPYPATH="<worktree>/src;<worktree>" (--cache-dir=nul if needed).
- Commit messages end with the exact line: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- UTF-8 explicit in Python. No secrets.`

const RES = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'BLOCKED', 'PARTIAL'] }, branch: { type: 'string' }, head: { type: 'string' },
  cause: { type: 'string' }, fix: { type: 'string' }, legs: { type: 'string', description: 'exact pytest summary lines of your runs and their selections' },
  open: { type: 'string' } }, required: ['status', 'branch', 'head', 'cause', 'fix', 'legs'] }

const TASKS = [
  { key: 'si8', branch: 'claude/p5-si8-page', prompt: `Owning branch claude/p5-si8-page (head 926858122). Three failures, both legs:
(a) tests/unit/scaffold/test_layout.py::test_every_source_directory_is_a_regular_package: 'trader_safebox/approve/static' is not a regular package. Read the test and how other non-Python data directories in src (e.g. trader_safebox/data, attestd/data, mail/data, si/data, trader/store migrations) satisfy it; follow the SAME existing pattern (do not invent an exemption if the codebase already solves it, e.g. an __init__.py in data dirs). Keep pyproject package-data and Page() asset loading working.
(b) tests/unit/store/test_single_writer.py::test_only_the_store_opens_databases: src/trader_safebox/approve/pairing.py:129 sqlite3.connect. Read the rule and how other safe-box code that uses sbox.db (gate/journal.py, ledger.py, consent, vault...) opens sqlite legitimately; route pairing through the same sanctioned opener or the same allowance pattern with its plan cite (.cache/si-design/PLAN.md: pairing state lives in sbox.db). Do not widen the rule for anything else.
(c) tests/unit/boundary/test_scope_kr_rule.py::test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant: 65 == 64 SCOPE-STREAM grants; SI8 added the pinned approve/web.py SCOPE-STREAM 'identifier POST' grant (tests/architecture/rules/scope_sb.py PINNED_SB_PAGE_STREAM, already pinned in tests/architecture/test_tripwires.py). Read what this test pins and update it to the exact new truth (the SI8 row named explicitly, not a looser count), mirroring how test_tripwires was updated.
Final legs: tests/unit/scaffold tests/unit/store tests/unit/boundary tests/safebox/approve tests/safebox/frozen tests/architecture (A, then B).` },
  { key: 'recon-mutants', branch: 'claude/p5-recon-h4-fixes', prompt: `Owning branch claude/p5-recon-h4-fixes (head bb4598771). The Recon fix changed lines that two hardening mutation tests anchor on, so on the combined tree their mutants no longer apply (MutantNotAppliedError):
- tests/hardening/h2/test_mutations.py::test_h2_m03_reading_during_a_418_ban_is_caught (anchor 'if self._rate is not None and self._rate.banned():' in tests/hardening/h2/mutants.py)
- tests/hardening/h4/test_drift_mutations.py::test_m09_a_cursor_moved_past_a_failed_read_is_caught (anchor '        if full and all(row is not None and row.complete for row in (fills, all_orders, income)):')
These hardening suites are NOT on the Recon branch yet (they merge before it). Do: git merge --no-edit origin/claude/p5-h2-recovery and origin/claude/p5-h4-drift into your detached checkout of the Recon branch (ordinary merges; resolve any conflict carefully, never dropping either side), then re-anchor each mutant on the NEW Recon code so it reintroduces the SAME defect the mutant is named for (reading during a 418 ban; a cursor moved past a failed read) and the test still kills it. Show for each mutant: applied on the new code, and the suite fails with the mutant / passes without it. Do not change what the mutations mean or weaken their kill assertions.
Final legs: tests/hardening/h2 tests/hardening/h4 tests/unit/recon (A, then B).` },
  { key: 'si5-guard', branch: 'claude/p5-si5-gate-h1', prompt: `Owning branch claude/p5-si5-gate-h1 (head 7e77318b7). REGRESSION: on the combined tree three existing guard tests fail in both legs, which pass on main:
tests/safebox/guard/test_shell.py::test_mv29_d4_with_the_zero_gap_bridge ('BRIDGED' == 'MOVED' at :331), ::test_mv29_d4_with_cancel_first ('CLOSED' == 'MOVED' / 'CLOSED' == 'MOVE_NOT_APPLIED' at :348/:364), ::test_b1s_stop_winning_the_race_is_adopted_and_no_market_close_is_sent.
SI5's branch changed gate.write: D1 refuses a PLACE whose client id was already placed in any state but NOT_SENT (Journal.placement_used + in-memory claim), and G13/G18 are now reserve/commit/release. The SI5 author only ran tests/safebox/gate, not tests/safebox/guard. First reproduce on the SI5 branch head alone (tests/safebox/guard/test_shell.py). Find the exact cause by reading the guard shell (src/trader_safebox/guard/) and the plan: .cache/si-design/PLAN.md (MV29 D4 move-stop, B1s stop race, guard client-id rules) and .cache/mv-design/PLAN.md MV29. Decide with plan citations which side is right: if the guard legitimately reuses a client id (e.g. a stop moved or re-placed under a plan-defined id after the old one is CANCELED/known closed), the SI5 D1 rule must allow exactly that plan-defined case and nothing broader (a replay of a live/unknown id must still be refused); if a G13/G18 reservation path is the cause (e.g. a refused reservation or an unreleased hold), fix that. Never change the guard tests' assertions. Keep every SI5 D1/D2/G18/read-params test green (tests/safebox/gate). Update MANIFEST rows for changed safe-box files.
Final legs: tests/safebox tests/architecture (A, then B).` },
  { key: 'h3-and-leak', branch: 'claude/p5-h3-containment', prompt: `Two failures:
(1) leg B only: tests/hardening/h3/test_gate_adversary.py::test_h3_g05_an_oversize_or_lying_frame_closes_the_connection_with_zero_bytes[true-oversize-body] raised BrokenPipeError at test_gate_adversary.py:200 (the client's send) because the gate closed the connection while the oversize body was still being written. The test's claim is 'closes the connection with zero bytes'. Owning branch claude/p5-h3-containment (head fef68dbde). Make the client helper treat BrokenPipeError/ConnectionResetError DURING ITS OWN SEND as the connection having been closed by the gate (then still assert the close and zero bytes) - do not swallow anything after the send or weaken the zero-bytes assertion. Show the race is real by reading the code path.
(2) both legs: tests/unit/ctl/test_market_loopback_hub.py::test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind failed 'assert 2 == 1' on threading.active_count() at :508: some EARLIER test in the same pytest process leaked a live thread. It passed on train1's router run (tests/hardening h1/h2/h4 + tests/unit/ctl), so the leaker is in what train2 added: tests/hardening/h3, tests/safebox/{gate,approve,...} (SI5/SI8), tests/unit/recon, tests/security. Bisect with Docker leg A runs on the train-2 tree (git checkout --detach origin/claude/train-20261106b, read-only for this part): e.g. 'tests/hardening/h3 tests/unit/ctl/test_market_loopback_hub.py' vs 'tests/safebox tests/unit/ctl/test_market_loopback_hub.py' (pytest runs in path order). Identify the exact leaking test and the thread (name/target). Then fix the leak in the OWNING branch's test or code (H3 -> claude/p5-h3-containment, SI8 approve -> claude/p5-si8-page, SI5 gate -> claude/p5-si5-gate-h1, Recon -> claude/p5-recon-h4-fixes) by making that test/code join/stop its thread; never change test_market_loopback_hub. If the fix is on another branch than H3, publish it there the same way (detached checkout of that branch, push HEAD:refs/heads/<branch>) and report both heads. NOTE: other agents are concurrently fixing claude/p5-si8-page (scaffold/single_writer/stream grant), claude/p5-recon-h4-fixes (mutant anchors) and claude/p5-si5-gate-h1 (guard regression): if your leak fix must go to one of those branches, do NOT push there; instead write the exact patch to ${SCR}/leakfix-<branch>.patch and report it.
Final legs for H3: tests/hardening/h3 (A, then B).` },
]

phase('Fix')
const fixes = await parallel(TASKS.map(t => () => agent(t.prompt + '\n' + COMMON, { label: `fix:${t.key}`, phase: 'Fix', schema: RES, isolation: 'worktree' }).then(r => ({ key: t.key, ...r }))))

phase('Review')
const REV = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  findings: { type: 'array', items: { type: 'object', properties: { key: { type: 'string' }, severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, required_fix: { type: 'string' } }, required: ['key', 'severity', 'problem', 'required_fix'] } },
  notes: { type: 'string' } }, required: ['verdict', 'findings'] }
const review = await agent(`Independent non-author review (read-only: no edits, commits, pushes or Docker) of integration fixes made after the train-2 gate went RED. For each fix: git fetch origin; review git diff <old head>..<new head> on its branch (old heads: SI8 926858122, Recon bb4598771, SI5 7e77318b7, H3 fef68dbde).
Fix reports: ${JSON.stringify(fixes.filter(Boolean))}
Judge: root cause really found; fix is the plan-correct one (cite .cache/si-design/PLAN.md, .cache/mv-design/PLAN.md, .cache/p5-design/PLAN.md where relevant); NO existing assertion weakened (only exact-truth pin updates with a cited reason); SI5's D1 relaxation (if any) is no broader than the plan-defined guard case and a live/unknown replay is still refused; mutant re-anchors reintroduce the same named defect; MANIFEST rows exact; nothing outside each branch's scope. Concrete findings only, keyed by fix key.`, { label: 'review', phase: 'Review', schema: REV })

phase('Apply')
let applied = null
if (review && review.findings && review.findings.length) {
  applied = await parallel(TASKS.filter(t => review.findings.some(f => f.key === t.key)).map(t => () => agent(`Apply these independent review findings to your earlier integration fix on ${t.branch}. Earlier report: ${JSON.stringify(fixes.find(f => f && f.key === t.key))}. Findings: ${JSON.stringify(review.findings.filter(f => f.key === t.key))}. Fix each real one (causal evidence for behaviour changes); for any you judge wrong, explain with evidence and change nothing. Rerun the same final legs (A then B).\n` + COMMON, { label: `apply:${t.key}`, phase: 'Apply', schema: RES, isolation: 'worktree' }).then(r => ({ key: t.key, ...r }))))
}
return { fixes, review, applied }
