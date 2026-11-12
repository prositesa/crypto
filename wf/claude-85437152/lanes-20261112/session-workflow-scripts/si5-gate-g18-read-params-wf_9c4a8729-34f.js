export const meta = {
  name: 'si5-gate-g18-read-params',
  description: 'SI5 gate: atomic G18 weight reserve/commit/release and gate.read refusing unknown params; author, review, fix',
  phases: [
    { title: 'Author', detail: 'causal tests then fixes on claude/p5-si5-gate-h1' },
    { title: 'Review', detail: 'one independent non-author review' },
    { title: 'Fix', detail: 'apply upheld findings' },
  ],
}
const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_463e8f78-619-1'
const BASE = '44304d59234f10f6e8f66526bf7eb8cc05c6ae8c'
const RULES = `
Rules (AGENTS.md applies; these matter most here):
- Work ONLY in ${WT} on its current branch claude/p5-si5-gate-h1 (HEAD ${BASE}). cd there first. Never switch branches, rebase, reset or force anything.
- Allowed files: src/trader_safebox/gate/{weight.py,server.py,read.py or whichever module implements gate.read,journal.py} and NEW or this-branch test file tests/safebox/gate/test_h1_replay_rate.py or a NEW tests/safebox/gate/test_h1_weight_read.py. Do NOT edit codes.py, wire.py, trader_domain/guard_wire.py, attestd, web.py, bench.py or any existing test file other than this branch's own test_h1_replay_rate.py. If a correct fix truly needs another file, STOP that part and report precisely what and why.
- Never weaken/delete existing assertions. No 'request' parametrize name. UTF-8 explicit.
- Tests run ONLY via Docker: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>  (may wait for a slot). At most 2 such runs per agent; make the second the final selection tests/safebox/gate tests/architecture. Write logs ONLY under C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/si5g18/ (create it) with unique names.
- Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check / ruff format --check on changed files; mypy --strict with MYPYPATH="<worktree>/src;<worktree>".
- Commit with last line exactly: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>  Then git push origin claude/p5-si5-gate-h1 (plain push, never force).
`
const RES = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'BLOCKED', 'PARTIAL'] }, head: { type: 'string' },
  design: { type: 'string' }, causal: { type: 'string', description: 'how each new test was shown to fail on the old code (mutant or old source) with exact results' },
  leg_a: { type: 'string' }, static: { type: 'string' }, open_items: { type: 'string' } },
  required: ['status', 'head', 'design', 'leg_a'] }
const VER = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  issues: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, line: { type: 'number' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } },
  summary: { type: 'string' } }, required: ['verdict', 'issues', 'summary'] }

phase('Author')
const a = await agent(`Two SafeBox SI5 gate defects found by hardening (H1 review and H3 adversary) to fix on the SI5 author branch. Read src/trader_safebox/gate/ (server.py module text lists the gate.write order), the previous commits on this branch (git log 8 -p --stat for c4da6254c and ${BASE}: they made G13 RateBook reserve/commit/release atomic with a held-sum map, and refuse replayed client ids), .cache/si-design/PLAN.md section 4.4 (gate rules G1-G18) in C:/Users/NSDAA/CRYPTO, and tests/safebox/gate.
${RULES}
Defect A (H1-D2 sibling, G18): in GateWrite, WeightBook.check (in _limits) and WeightBook.charge (in _send) are separate, so racing gate.write threads can both pass the last IP-weight share (check-then-charge). Make G18 atomic exactly like the G13 RateBook fix: reserve under the WeightBook lock (check + hold), commit at send time (release hold, append the real charge), release on every path that never sends (G-refusals after G18, NOT_READY, VIEW_STALE, journal abort), settle once, held amounts outside any prunable window. Keep the exchange weight header updates and after-429 hold semantics unchanged. Remove the open-follow-up sentence about G18 in server.py's module text once fixed.
Defect B (H3 finding): gate.read admits unknown params into its signed GET; they are stopped only at signing (zero bytes today). Make gate.read refuse any param not in the read verb's allowlist BEFORE building/signing the GET, with the existing refusal code the read path uses for a malformed request (find it; do not add a new code). Show zero bytes sent and no signing call.
Method: causal tests first (each must fail on ${BASE} source; demonstrate by running against a mutant/old copy as the previous author did, and report exact results), then fixes, then leg A runs, static, commit, push. Report head.`, { label: 'author', phase: 'Author', schema: RES })

phase('Review')
const r = await agent(`Independent non-author review (read-only: no edits, no commits; you MAY run one Docker leg A: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/safebox/gate tests/architecture  from ${WT}, logging under the scratchpad si5g18/ dir with a unique name). Worktree ${WT}, diff: git -C ${WT} diff ${BASE}..HEAD. Author report: ${JSON.stringify(a)}.
Judge: (1) G18 is now atomic under races: no two threads can exceed a weight share; holds can't be pruned; every non-send path releases; commit/release settle once; header-driven weight updates and after-429 hold unchanged; no lock held across journal write or network send; no deadlock with the RateBook lock (lock ordering!). (2) gate.read refuses unknown params before signing with an existing code; legitimate reads still work for every venue read verb (check each allowed param set against the venue fakes/tests). (3) Tests are causal and real; existing tests not weakened; only allowed files changed. Report concrete issues only.`, { label: 'review', phase: 'Review', schema: VER })

phase('Fix')
const f = await agent(`Apply this independent review to your SI5 gate change. ${RULES}
Your report: ${JSON.stringify(a)}
Review: ${JSON.stringify(r)}
Fix every real issue (causal test for each behavioural fix); for any you judge wrong, explain with evidence and change nothing. Final leg A run of tests/safebox/gate tests/architecture, static, commit, push, report head. If verdict was ACCEPT with no issues, just confirm head and results.`, { label: 'fix', phase: 'Fix', schema: RES })
return { author: a, review: r, fix: f }
