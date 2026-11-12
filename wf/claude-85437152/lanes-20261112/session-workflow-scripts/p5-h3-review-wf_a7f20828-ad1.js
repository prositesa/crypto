export const meta = {
  name: 'p5-h3-review',
  description: 'Independent review of P5 H3 (PR112) and apply its fixes',
  phases: [
    { title: 'Review', detail: 'two independent reviewers with different lenses' },
    { title: 'Fix', detail: 'apply blocker/major fixes in c85-h3' },
  ],
}

const CTX = `Project prositesa/crypto. PR112 = branch claude/p5-h3-containment, head 57bf4379f, worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-h3 (Windows, Git Bash). It is Phase 5 task H3 "Write-path containment adversary": NEW tests/hardening/h3/{__init__,spies,test_write_paths,test_tripwire_mutations,test_secret_canary}.py, plus Codex's already-reviewed source fix codex/p5-h3-control-gaps d07541c2c (G1 override headers, G2 live_authorized guard, G3 batch-order names), which is OUT of scope for this review except where the tests pin it. Plan (read by absolute path; git-ignored): C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md section "H3 Write-path containment adversary" (about line 1795) and AMENDMENT 5 near its end (core is keyless: no signed request and no non-GET to an exchange host; only the SafeBox signs and sends). Evidence already GREEN (do not rerun whole gates): full gate H3-f3ab7bc10 A/B 48087 each; router h3-arm 211; after merging main, leg A tests/architecture+security+hardening/h3 1723 passed. Rules: strict judge admits no xfail/skip; never 'request' as a parametrize name; utf-8 explicit; tests only (no src edits in fixes, except none); no secrets.`

const REVIEW = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  issues: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, line: { type: 'number' },
    problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } },
  summary: { type: 'string' } }, required: ['verdict', 'issues', 'summary'] }

const LENSES = [
  { key: 'coverage', text: 'LENS: plan conformance and coverage. Does the package cover every H3 requirement in the plan (every component that could write: ctl, Recon, Guard, PAPER, emergency mode, brains/tool paths that exist; every exit point: transports, raw sockets, subprocess, http clients; the secret canary over logs/journal/answers/exceptions)? Are the claimed "not covered" items genuinely not buildable yet? Is anything missing that IS built on main?' },
  { key: 'bite', text: 'LENS: do the tests bite. For the spies, the path tests and each tripwire mutation: would a plausible regression (a new write path, a bypassed spy, a non-GET slipping through a different transport, a secret leaking in a new place) survive? Are kills counted only at the intended property assertion (not a crash, not a rig assert)? Are mutation anchors unique and does a stale anchor fail loudly instead of passing? Check for vacuous assertions (asserting on empty collections that are empty by construction).' },
]

phase('Review')
const reviews = await parallel(LENSES.map(l => () => agent(`${CTX}

You are an INDEPENDENT REVIEWER (non-author), read-only: do not edit, commit or push. ${l.text} Read the test files in full and the source they exercise. Report each issue with severity, file, line, problem and a concrete fix. Do not report style nits.`, { label: `review:h3:${l.key}`, phase: 'Review', schema: REVIEW, effort: 'high' })))

const ok = reviews.filter(Boolean)
const issues = ok.flatMap(r => r.issues)
const needFix = issues.filter(i => i.severity !== 'minor' || true)
if (!ok.length || ok.every(r => r.verdict === 'ACCEPT') && issues.length === 0) return { reviews: ok, fix: null }

phase('Fix')
const fix = await agent(`${CTX}

You are the FIXER. Work IN the worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-h3 on branch claude/p5-h3-containment (no new branch/worktree; tests only, never edit src/). Apply every blocker and major issue below, and each minor that is cheap and clearly right; for any you decline, say why (a finding that would require a src change is a product defect: write it up, do not fix src). Then: ruff check/format and mypy strict with C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe (MYPYPATH="<worktree>/src;<worktree>") on tests/hardening/h3, and ONE Docker run from the worktree root: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/hardening/h3 (slots are shared; it may wait long — run it in the background and wait). Commit 'P5 H3: apply the independent review fixes (tests only)' with trailer 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' and push (retry a transient GitHub 5xx). Never force-push. Issues: ${JSON.stringify(issues)}. Return: commit sha, pushed, the leg A passed/failed line verbatim, and each issue's disposition.`, { label: 'fix:h3', phase: 'Fix', effort: 'high' })

return { reviews: ok, fix }
