export const meta = {
  name: 'p5-si5-gate-h1-fix',
  description: 'Fix SafeBox gate defects H1-D1 (replayed client id) and H1-D2 (G13 check-then-charge race), review, apply fixes',
  phases: [
    { title: 'Author', detail: 'source fix + tests in a worktree' },
    { title: 'Review', detail: 'independent review' },
    { title: 'Fix', detail: 'apply review fixes' },
  ],
}

const CTX = `Project prositesa/crypto (Windows laptop, Git Bash). SafeBox task SI5 gate (src/trader_safebox/gate/server.py: GateWrite, RateBook usage, the gate journal) has two defects found by the non-author H1 adversary. Reproducers (read them; they run on Linux only): C:/Users/NSDAA/CRYPTO/.cache/hardening/h1/defects/gate_replayed_client_id.py and gate_cancel_rate_race.py (both import tests/safebox/gate/fakes.py helpers).
D1: GateWrite._limits (about line 465) consults the journal only for cancels (may_be_live / outcome_unknown); a PLACE is never checked against the journal, so _handle writes a second INTENT row and the dispatcher sends the same newClientOrderId again (two POSTs with one client id). Required: a placement whose client id already has a journal placement row in any state other than NOT_SENT is refused BEFORE anything is signed (zero bytes, no new row, an explicit refusal code consistent with the existing codes in src/trader_safebox/codes.py / wire.py; reuse an existing code if one fits, otherwise add one in the same style), and this must also hold for two CONCURRENT gate.write threads with the same client id (exactly one may proceed).
D2: G13 is check-then-charge across threads: _limits (RateBook.check and check_cancel_rate, each under the RateBook lock) runs before the journal write and only _send charges. Required: the check and the charge (a reservation) are atomic per bucket, so the per-client-id cancel cap ("at most 3 cancels per client id a minute", si-design 4.5 G13) and the ORDERS buckets can never be exceeded by racing threads; a reservation for a request that is then never sent (zero bytes) is released exactly as the existing accounting expects; a racing loser is REFUSED GUARD.RATE with zero bytes.
Spec: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md 4.4 (the gate, no automatic retry), 4.5 G13, HSI2 (about line 3185-3195), task SI5 (search "**SI5"). Latency: the SI5 gate budget is p99 5 ms / p99.9 6 ms on the router (readme-answers 2026-10-31), so do NOT serialize all gate.write calls behind one global lock held across the network send; lock only the per-client-id / per-bucket decision.
Rules: explicit utf-8; strict judge admits no xfail/skip; never 'request' as a parametrize name; no time.sleep/host clock in tests (use the existing fake clocks and threading.Event/Barrier); no secrets; never force-push. Allowed files: src/trader_safebox/gate/server.py, gate/journal.py, gate/weight.py and the codes/wire enums only if strictly needed, NEW tests/safebox/gate/test_h1_replay_rate.py (and edits to existing tests/safebox/gate tests only where a behaviour change legitimately changes an expectation; say which and why). Do not touch src/trader_safebox/attestd, gate/web.py (SI8 is being written there), or anything outside SafeBox.
Checks: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff format/check + mypy strict (MYPYPATH="<worktree>/src;<worktree>") on the changed paths; Docker from the worktree root: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/safebox/gate tests/architecture (slots are shared and may wait long; run in the background and wait; at most 2 runs per agent). Turn both reproducer scenarios into passing regression tests (they must fail on the old code: show that by a one-line in-memory mutant reverting the fix, in the same style as tests/hardening/h3/test_tripwire_mutations.py, or by stating the old-code failure from a run).`

const OUT = { type: 'object', properties: {
  worktree: { type: 'string' }, branch: { type: 'string' }, commit: { type: 'string' }, pushed: { type: 'boolean' },
  files: { type: 'array', items: { type: 'string' } }, design: { type: 'string' },
  leg_a_result: { type: 'string' }, static_result: { type: 'string' }, notes: { type: 'string' } },
  required: ['worktree', 'branch', 'commit', 'pushed', 'files', 'design', 'leg_a_result', 'static_result'] }
const REVIEW = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  issues: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, line: { type: 'number' },
    problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } },
  summary: { type: 'string' } }, required: ['verdict', 'issues', 'summary'] }

phase('Author')
const author = await agent(`${CTX}

You are the AUTHOR. Create branch claude/p5-si5-gate-h1 from origin/main (git fetch origin first) in your isolated worktree, implement both fixes and the tests, commit 'fix(safebox): refuse a replayed placement client id and make G13 check+charge atomic (H1-D1, H1-D2)' with trailer 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>', push (retry a transient GitHub 5xx). Return the structured result; leg_a_result quotes the actual passed/failed line.`, { label: 'author:si5-h1', phase: 'Author', schema: OUT, isolation: 'worktree', effort: 'high' })
if (!author) return { author: null }

phase('Review')
const review = await agent(`${CTX}

You are an INDEPENDENT REVIEWER (non-author), read-only. Review ${author.branch} at ${author.commit} in ${author.worktree}. Author's design: ${author.design}. Check: correctness of both fixes under concurrency (can two threads still both proceed? can a reservation leak and starve the bucket? is a FAULT-unknown placement treated as live? is NOT_SENT correctly allowed to retry? restart: is the check durable across a gate restart via the journal?), no regression of existing gate behaviours (cancels, replace_stop, PA-2, latches, journal retention), latency (no global lock across the network send), test strength (do the new tests fail on the old code?), rule compliance (allowed files only). You may run the Docker leg A once yourself if the author's evidence is missing. Report issues with severity/file/line/problem/fix.`, { label: 'review:si5-h1', phase: 'Review', schema: REVIEW, effort: 'high' })
if (!review || (review.verdict === 'ACCEPT' && review.issues.length === 0)) return { author, review, fix: null }

phase('Fix')
const fix = await agent(`${CTX}

You are the FIXER. Work IN ${author.worktree} on branch ${author.branch} (no new worktree/branch). Apply every blocker/major issue and cheap clearly-right minors; explain any you decline. Re-run static checks and ONE Docker leg A over tests/safebox/gate tests/architecture, commit 'fix(safebox): apply the independent review fixes (H1-D1, H1-D2)' with the Co-Authored-By trailer, push. Issues: ${JSON.stringify(review.issues)}. Return the structured result with notes listing each disposition.`, { label: 'fix:si5-h1', phase: 'Fix', schema: OUT, effort: 'high' })
return { author, review, fix }
