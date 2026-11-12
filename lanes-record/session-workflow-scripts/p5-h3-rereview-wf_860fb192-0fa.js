export const meta = {
  name: 'p5-h3-rereview',
  description: 'Independent re-review of the P5 H3 review-fix delta, then apply any fixes',
  phases: [
    { title: 'Re-review', detail: 'non-author check of c8d0e1e4c vs the 21 review issues; one full h3 leg A' },
    { title: 'Fix', detail: 'only if blocker/major issues remain' },
  ],
}

const WT = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-h3'
const REVIEWS = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/h3_reviews.json'
const FIXSUM = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/h3_fix.txt'

const ISSUES = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    leg_a: { type: 'string', description: 'verbatim final pytest line + GREEN/RED line of the full tests/hardening/h3 leg A run' },
    issues: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
      file: { type: 'string' }, line: { type: 'integer' },
      problem: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'file', 'line', 'problem', 'fix'] } },
    disposition_check: { type: 'string', description: 'per original issue number 1-21: HOLDS / DOES NOT HOLD + one line' },
  },
  required: ['verdict', 'leg_a', 'issues', 'disposition_check'],
}

phase('Re-review')
const review = await agent(`You are an INDEPENDENT, NON-AUTHOR re-reviewer of the Phase 5 hardening task H3 (write-path containment adversary, tests only) on branch claude/p5-h3-containment, worktree ${WT}. Read-only: do NOT edit, commit or push anything.

Context:
- Owner plan: C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md, task H3 (around line 1795-1810) and the P5 AMENDMENT 5 H3 additions (around line 2298: gate adversary: envelope mismatch, parameter smuggling, a write smuggled as a read, unicode/encoding tricks, oversize frames, peer spoofing (vps root as uid 1012), mail.send imitating a safe-box e-mail, timing). src/trader/config/keys.py:177 hardening_h3_pass.
- The first independent review (two reviewers, one REJECT, one ACCEPT_WITH_FIXES) is in ${REVIEWS}. The fixer's account of what it did for each of the 21 issues is in ${FIXSUM}.
- The fix delta is commit c8d0e1e4c over 57bf4379f (git -C ${WT} diff 57bf4379f c8d0e1e4c -- tests/hardening/h3). HEAD e0229b988 only merges docs-only main on top.

Do:
1. For every one of the 21 original issues, verify against the actual code whether the fixer's disposition holds (a test that actually exercises the named path and would fail on the defect; not vacuous; not passing trivially because nothing is reachable). Especially: the new test_gate_adversary.py G01-G08 must drive the REAL GateWrite/GateRead/serve_sbox/peers/mail code from src/trader_safebox (not a re-implementation), each attack must assert a categorical refusal AND zero connections/requests on the venue fake, and the control case must prove the clean path really reaches the fake (so zero-bytes is meaningful). Check test_spies.py self-tests every seam's verdict. Check the Recon RepairExecutor / S7 / S8 tests really reach the production face and fail closed at SBOX_SOFTWARE_LOCK_CLOSED, with the forced-open mutation reaching sbox.sock.
2. Look for NEW problems the delta introduced: weakened or removed assertions, xfail/skip, over-broad allowances in assert_contained (the public-stream allowance must not admit other origins), flakiness (timeouts, real network, sleeps), reliance on host-specific paths, reserved pytest param name 'request' in parametrize.
3. Run the whole H3 directory ONCE natively in leg A from the worktree: cd ${WT} && C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- tests/hardening/h3   (it may wait for a Docker slot; that is normal; run it in the foreground with a long timeout, up to 60 minutes; if your Bash tool times out, run it in background and wait for it). Report the verbatim final pytest summary line and the GREEN/RED line. A failure is reported as is, never relabelled.
4. Verdict: ACCEPT if nothing blocker/major remains; ACCEPT_WITH_FIXES if only fixable issues remain; REJECT if scope is still missing. Remaining open items that are honestly recorded as not covered (AI-origin LIVE entry needs brain-authority fixtures; signer __context__ needs a src change) are acceptable ONLY if recorded in the test docstrings; check they are.
Return the structured result.`, { label: 'h3-rereview', phase: 'Re-review', schema: ISSUES })

if (!review) return { review: null, fix: null }
const serious = review.issues.filter(i => i.severity !== 'minor')
log(`re-review verdict ${review.verdict}; ${review.issues.length} issues (${serious.length} blocker/major)`)
if (review.issues.length === 0) return { review, fix: null }

phase('Fix')
const fix = await agent(`You are fixing the remaining independent re-review issues of Phase 5 H3 (tests only) in worktree ${WT}, branch claude/p5-h3-containment (HEAD e0229b988). Edit ONLY files under tests/hardening/h3/. Never edit src/, never weaken an existing assertion, never add xfail/skip, never use the reserved pytest parametrize name 'request'.

Issues to address (apply each, or decline with a concrete reason if it would need a src change or is wrong; a fix that needs product source is recorded as a product finding in the relevant test docstring instead):
${JSON.stringify(review.issues, null, 1)}

Then:
- Static on tests/hardening/h3 with the laptop venv: cd ${WT} && MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff format tests/hardening/h3 && C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check tests/hardening/h3 && MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict tests/hardening/h3
- Native leg A on the changed modules only (the full directory already ran in review): C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <changed test files under tests/hardening/h3>   (waits for a Docker slot; normal). If something fails, fix the test bug (not the assertion intent) and rerun only the failed scope. Report verbatim final lines.
- Commit ONLY tests/hardening/h3 changes with message "P5 H3: apply the re-review fixes (tests only)" and a trailer line "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", then git push origin HEAD:claude/p5-h3-containment (never force).
Return: commit sha, pushed yes/no, verbatim leg A lines, static results, and per issue APPLIED/DECLINED + one line.`, { label: 'h3-refix', phase: 'Fix' })

return { review, fix }
