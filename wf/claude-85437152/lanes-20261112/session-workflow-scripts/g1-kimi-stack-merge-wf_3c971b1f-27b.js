export const meta = {
  name: 'g1-kimi-stack-merge',
  description: 'Finish, review, stack-gate and merge the six taken-over Kimi PRs (17-20 bounded pieces)',
  phases: [
    { title: 'Prep', detail: 'per PR: WIP commit, merge main, fixes, focused checks' },
    { title: 'Review', detail: 'per PR: plan review + test-strength review, fix, verify' },
    { title: 'Stack', detail: 'one integrated stack branch, authoritative gate + integrated review' },
    { title: 'Merge', detail: 'ordinary GitHub merges in order, tree identity check' },
  ],
}

const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/g1`
const RULES = `
You work for Claude session 85437152 (machine win-naji), which now owns phases 5-20 (user 2026-10-29, docs/spec/readme-answers.md
last sections; Kimi Code's claims were taken over: Kimi is idle since 2026-10-29 03:03). Repository ${MAIN} (prositesa/crypto).
Rules for this task:
- Work ONLY in your own isolated worktree (you were started in one). Fetch first. To work on branch X: 'git checkout -B x-work origin/X'
  (a local name, because X may be checked out in another worktree) and push with 'git push origin HEAD:X'. Ordinary merges only:
  never rebase, never force-push, never reset or delete a shared branch, never touch another PR's branch than the one named.
- NEVER create, copy or move a worktree, a repository copy or any file or directory named .git under ${MAIN}/.cache (that broke the
  shared sync today). Scratch copies and pytest --basetemp go under your own worktree (e.g. <worktree>/.tmp-x, git-ignored) or the OS temp dir.
- Evidence logs go to ${EV}/<PR number>/ (the canonical shared cache, NOT your worktree's .cache).
- Do NOT edit docs/HANDOFF.md (the lead writes it). When merging origin/main into a branch conflicts on docs/HANDOFF.md or
  docs/spec/readme-answers.md, take main's version of those two files exactly (git checkout origin/main -- <file>).
- Linux checks from your worktree: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' and '--leg B'
  (Docker, shared slots: run one leg at a time). Windows quick checks: '${MAIN}/.venv/Scripts/python.exe -m pytest ...', ruff check,
  ruff format --check, mypy --strict on the touched sources. Do NOT run the full 'gate' unless your task says so.
- No secret ever in a file, commit, log or message; never open credential files; no router access; no LIVE or paid calls.
- Commit messages end with the line: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- Do not repeat a GREEN check whose inputs did not change (user 2026-10-27); keep any original RED record, never relabel it.
- Plain English, short sentences in your report. Cite commits and paths.
`
const PRS = [
  { n: 29, branch: 'kimi/p19-outage-model', wt: `${MAIN}/.claude/worktrees/kimi-p19-outage-model`, extra: `Phase 19 outage model (src/trader_domain/outage_model.py + tests). HANDOFF board row 'Phase 19 outage model': original full gate GREEN A/B37898 on c79908a1; a closed-end defect was found later (BEFORE 1 FAIL kept); endpoint repair source 1780e1987 passed 14 tests per leg. Kimi left UNCOMMITTED work in its worktree ${MAIN}/.claude/worktrees/kimi-p19-outage-model (a ~4-line outage_model check and ~20 test lines; a byte-identical copy is in a sync-wip snapshot ref origin/sync-wip/*/kimi/p19-outage-model or similar - find it with 'git for-each-ref refs/remotes/origin/sync-wip'). Read that diff (git -C <kimi worktree> diff; do NOT modify the Kimi worktree), judge it against .cache/p17-design/PLAN.md (Phase 19 outage model task), and if correct apply it on the branch in YOUR worktree and commit it (credit Kimi Code in the message).` },
  { n: 33, branch: 'kimi/p19-resume-model', wt: '', extra: `Phase 19 resume model (src/trader_domain/resume_model.py + tests). HANDOFF row 'Phase 19 resume model': source 88f60dc83 DRAFT, A4/B4 17 PASS each, ARCH 105 PASS, tools GREEN.` },
  { n: 30, branch: 'kimi/p20-first-run-wizard', wt: '', extra: `Phase 20 first-run wizard model (src/trader_domain/wizard_model.py + tests). HANDOFF row 'Phase 20 first-run wizard': source 87d3b4415, 21 PASS each leg, ARCH 105 PASS. A mapper found it may MISS the AMENDMENT 3 states of .cache/p17-design/PLAN.md (phone pairing and the root-certificate step of the first-run flow): read the Phase 20 first-run/wizard sections and every AMENDMENT of that plan, and add the missing states/transitions with tests if they belong to this L0 model.` },
  { n: 34, branch: 'kimi/p20-release-model', wt: '', extra: `Phase 20 release model (src/trader_domain/release_model.py + tests). HANDOFF row 'Phase 20 release model': source 4ed9cd1d4 DRAFT, final A/B 24 PASS each, tools GREEN.` },
  { n: 26, branch: 'kimi/p17-portal-view', wt: `${MAIN}/.claude/worktrees/kimi-p17-portal-view`, extra: `Phase 17 FN0 portal display kernel. PR36 (kimi/p17-history-boundary, the stale-history fixture repair) is ALREADY merged into this branch at 3bea2dcec; PR36 will be closed as contained when this PR merges. HANDOFF row 'Phase 17 FN0 portal display kernel': ORIGINAL full gate RED A37938 PASS / B37937 + 1 FAIL (no sigma BTC, a stale history fixture); the fixture repair came through PR36 (its full gate GREEN A/B37886 on 57a46738d). Kimi left UNCOMMITTED work in ${MAIN}/.claude/worktrees/kimi-p17-portal-view: guard_view.py and its test (Kimi's first run had 1 wrong test timestamp and 4 ruff findings; a byte-identical copy is in a sync-wip snapshot ref). Read it (do NOT modify the Kimi worktree), check it against .cache/p17-design/PLAN.md FN0, fix the timestamp and ruff findings, and commit it on the branch in YOUR worktree (credit Kimi Code). This PR also conflicts with main on docs/spec/readme-answers.md: take main's version.` },
  { n: 27, branch: 'kimi/p18-secret-sinks', wt: '', extra: `Phase 18 FN15 secret-sink scanner (src/trader/obs/__init__.py, src/trader/obs/sink_scanner.py, tests/security/test_secret_sinks.py, plus contract registration). HANDOFF row 'Phase 18 FN15 secret-sink scanner': ORIGINAL full gate RED c1ca held (trader.obs missing from the contract lists); repair source c702e0075: affected B 241 PASS, A 240 retained + the failed one PASS (not a fresh 241). It touches architecture files (pyproject import-linter contracts, tests/architecture); keep those edits minimal and consistent with main.` },
]

const IMPL_SCHEMA = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, changes: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, open_points: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW_SCHEMA = { type: 'object', properties: { verdict: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }

const prep = pr => agent(`${RULES}
TASK: bring PR #${pr.n} (branch ${pr.branch}) to a merge-ready state.
${pr.extra}
Steps: (1) check out the branch in your worktree as described; (2) apply/commit any left-over Kimi work named above; (3) ordinary
'git merge origin/main' (HANDOFF/readme-answers: main's version); (4) read the PR's plan task in .cache/p17-design/PLAN.md and fix
real gaps you find in the PR's own files (stay inside the PR's scope; one concrete goal); (5) run the PR's tests plus
tests/architecture on Linux leg A and leg B, ruff, format, mypy --strict on touched sources; fix failures; (6) push with
'git push origin HEAD:${pr.branch}'; (7) update the PR body with gh ('C:/Program Files/GitHub CLI/gh.exe pr edit ${pr.n} --repo prositesa/crypto --body-file <file>')
to say what is in it, its checks and that Claude 85437152 took it over; keep it DRAFT. Report the final head.`,
  { label: `prep:PR${pr.n}`, phase: 'Prep', schema: IMPL_SCHEMA, isolation: 'worktree' })

const review = (pr, impl) => parallel([
  () => agent(`${RULES}
INDEPENDENT REVIEW (plan conformance), read-only: do not commit or push. PR #${pr.n}, branch origin/${pr.branch} at ${impl.head_sha}.
Read the diff against origin/main ('git diff origin/main...origin/${pr.branch}') and the PR's task in .cache/p17-design/PLAN.md
(every amendment of that plan that touches it). Find: missing required behaviour, wrong behaviour, contradictions with the plan, with
docs/spec/RULES-PRECEDENCE.md or readme-answers, scope creep, anything unsafe. Each finding: severity (blocker/major/minor), file,
problem, evidence, the fix. Say plainly if you find none.`, { label: `review-plan:PR${pr.n}`, phase: 'Review', schema: REVIEW_SCHEMA, isolation: 'worktree' }),
  () => agent(`${RULES}
INDEPENDENT REVIEW (test strength), do not commit or push. PR #${pr.n}, branch origin/${pr.branch} at ${impl.head_sha}.
Check out that commit detached in your worktree. For the PR's production code write 10-20 meaningful mutants (remove a guard, flip a
comparison, drop a field, change a constant), apply each on a scratch copy inside your worktree, run the PR's tests (Windows .venv
is fine for pure L0 modules; Linux leg B for anything that needs Linux), restore byte-exact. Report each surviving mutant as a finding
(severity major if it removes required behaviour) with the test that should kill it.`, { label: `review-tests:PR${pr.n}`, phase: 'Review', schema: REVIEW_SCHEMA, isolation: 'worktree' }),
])

const fixVerify = async (pr, impl, reviews) => {
  const findings = reviews.filter(Boolean).flatMap(r => r.findings || []).filter(f => /blocker|major/i.test(f.severity || ''))
  if (!findings.length) return { pr: pr.n, head: impl.head_sha, fixed: false, findings: 0 }
  const fix = await agent(`${RULES}
FIX the review findings on PR #${pr.n} (branch ${pr.branch}, head ${impl.head_sha}). Check out the branch in your worktree, fix every
blocker and major finding below (add the missing tests for surviving mutants; fix the code where it is wrong), re-run the affected
tests on Linux leg A and B plus ruff/format/mypy, push with 'git push origin HEAD:${pr.branch}'. If you judge a finding wrong, say why
with evidence instead of changing code.
Findings:
${JSON.stringify(findings, null, 1)}`, { label: `fix:PR${pr.n}`, phase: 'Review', schema: IMPL_SCHEMA, isolation: 'worktree' })
  if (!fix) return { pr: pr.n, head: impl.head_sha, fixed: false, findings: findings.length, fix_failed: true }
  const verify = await agent(`${RULES}
VERIFY, read-only (no commit/push): were these findings on PR #${pr.n} really fixed at origin/${pr.branch} ${fix.head_sha}? For each:
RESOLVED or NOT, with evidence (re-run the specific mutant or test yourself on a scratch copy inside your worktree).
Findings:
${JSON.stringify(findings, null, 1)}`, { label: `verify:PR${pr.n}`, phase: 'Review', schema: REVIEW_SCHEMA, isolation: 'worktree' })
  return { pr: pr.n, head: fix.head_sha, fixed: true, findings: findings.length, verify }
}

const results = await pipeline(PRS,
  pr => prep(pr),
  (impl, pr) => impl ? review(pr, impl).then(rv => ({ impl, rv })) : null,
  (x, pr) => x ? fixVerify(pr, x.impl, x.rv) : null)

const ready = results.filter(Boolean)
log(`prepared: ${ready.map(r => `PR${r.pr}@${(r.head || '').slice(0, 9)}${r.verify ? ' verify:' + (r.verify.verdict || '').slice(0, 40) : ''}`).join('; ')}`)
const missing = PRS.filter(p => !ready.find(r => r.pr === p.n)).map(p => p.n)
if (missing.length) log(`NOT prepared (left out of the stack): ${missing.join(', ')}`)

phase('Stack')
const order = PRS.filter(p => ready.find(r => r.pr === p.n))
const stackSpec = order.map(p => `PR #${p.n} origin/${p.branch} @ ${ready.find(r => r.pr === p.n).head}`).join('\n')
let gate = null
for (let round = 1; round <= 2; round++) {
  const [g, integ] = await parallel([
    () => agent(`${RULES}
STACK GATE round ${round}. Build the integrated stack and run the AUTHORITATIVE gate on it:
(1) 'git fetch origin'; 'git checkout -B claude/stack-g1 origin/main'; then for each PR below in this order, 'git merge --no-ff
origin/<branch>' (each head must be exactly the listed one or newer on that branch; record the heads you used). HANDOFF/readme
conflicts: main's version. Any other conflict: stop and report it.
${stackSpec}
(2) push the stack branch: 'git push origin HEAD:claude/stack-g1' (a throwaway integration branch, no PR).
(3) run 'C:/Python314/python.exe -I scripts/linux_gate.py gate --label G1-stack-r${round}' from your worktree (it takes about two
hours; run it in the foreground with a long timeout, or in the background and wait for it to finish; do not start a second gate).
(4) report GREEN or RED with the exact failures (test ids, fingerprints), the tree id of the stack ('git rev-parse HEAD^{tree}'),
the stack head, and the gate log path. Save the gate's result JSON under ${EV}/stack-r${round}/.`, { label: `gate:G1-r${round}`, phase: 'Stack', schema: { type: 'object', properties: { result: { type: 'string' }, stack_head: { type: 'string' }, stack_tree: { type: 'string' }, heads_used: { type: 'array', items: { type: 'string' } }, failures: { type: 'array', items: { type: 'string' } }, log: { type: 'string' } }, required: ['result', 'stack_head', 'failures'] }, isolation: 'worktree' }),
    () => round === 1 ? agent(`${RULES}
INDEPENDENT INTEGRATED REVIEW, read-only. The six PRs below will be merged together into main. Read the combined diff of all of
them against origin/main (merge them locally in your worktree on a scratch branch in this order, never push). Look for problems
that only show when they are together: duplicate or conflicting names, contract/import-linter rows that collide, tests that depend on
each other's fixtures, architecture-rule interactions, inconsistent vocabulary, and anything a single-PR review would miss. Report
findings with severity, file, problem, fix; say plainly if none.
${stackSpec}`, { label: 'integrated-review:G1', phase: 'Stack', schema: REVIEW_SCHEMA, isolation: 'worktree' }) : Promise.resolve(null),
  ])
  gate = { g, integ }
  const red = !g || !/GREEN/i.test(g.result || '')
  const integBad = integ && (integ.findings || []).some(f => /blocker|major/i.test(f.severity || ''))
  if (!red && !integBad) break
  if (round === 2) break
  await agent(`${RULES}
FIX the stack problems found in round ${round}. For each failing test or integrated-review blocker/major finding, find which PR's
branch it belongs to, fix it ON THAT PR's branch (check it out in your worktree, push with git push origin HEAD:<branch>), run the
failing tests on Linux leg A and B. Keep the original RED records. Report the new heads.
Gate: ${JSON.stringify(g, null, 1)}
Integrated review: ${JSON.stringify(integ, null, 1)}`, { label: `stack-fix:r${round}`, phase: 'Stack', schema: IMPL_SCHEMA, isolation: 'worktree' })
}

phase('Merge')
const green = gate && gate.g && /GREEN/i.test(gate.g.result || '') && !(gate.integ && (gate.integ.findings || []).some(f => /blocker|major/i.test(f.severity || '')))
if (!green) { log('stack not green: no merge'); return { ready, gate, merged: false } }
const merge = await agent(`${RULES}
VERIFIED MERGE. The stack claude/stack-g1 at ${gate.g.stack_head} (tree ${gate.g.stack_tree}) passed the authoritative gate and the
integrated review. Merge the PRs on GitHub IN THIS ORDER with ordinary merge commits (never squash or rebase):
${stackSpec}
For each: 'gh pr ready <n> --repo prositesa/crypto', then 'gh pr merge <n> --repo prositesa/crypto --merge --match-head-commit <head used in the stack>'.
Use exactly the heads the stack used (${JSON.stringify(gate.g.heads_used || [])}); if a branch moved since, STOP and report.
After the last merge: fetch, and check that 'git diff <stack tree> origin/main' is empty except for files other people changed on
main meanwhile (list them: only docs/HANDOFF.md, docs/spec/readme-answers.md or files outside these PRs are acceptable). Check each
merge commit has two parents (main, PR head). Then close PR #36 with a comment that it is contained in PR #26 (if GitHub did not mark it merged).
Do not delete any branch. Report every merge commit, the tree check and anything that went wrong.`, { label: 'merge:G1', phase: 'Merge', schema: { type: 'object', properties: { merged: { type: 'array', items: { type: 'string' } }, tree_check: { type: 'string' }, problems: { type: 'array', items: { type: 'string' } } }, required: ['merged', 'tree_check'] } })
return { ready, gate, merge }
