export const meta = {
  name: 'p5-si8-safebox-page',
  description: 'P5 SI8: build the safe-box page (sbweb), independent review, apply fixes',
  phases: [
    { title: 'Author', detail: 'build SI8 on claude/p5-si8-page in a worktree' },
    { title: 'Review', detail: 'independent non-author review' },
    { title: 'Fix', detail: 'apply blocker/major review fixes, re-check' },
  ],
}

const CTX = `Project: prositesa/crypto (AI trader). Canonical checkout C:/Users/NSDAA/CRYPTO (Windows laptop, Git Bash). The git-ignored design plans live ONLY in the canonical checkout: read them by absolute path C:/Users/NSDAA/CRYPTO/.cache/... (a linked worktree has no .cache).
Task: Phase 5 task SI8 "The safe-box page (sbweb on tcp/844)" of the safe-box plan C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md: the task text is lines 2052-2090; the page design is section 4.8 (lines 814-915); web.sock's sbweb row and the socket rules are 4.4 (465-555); approval-card restrictions (no AI prose, ATK-08) are 4.13 (1218-1318); container/user ids in 4.1 (288-378: sbweb uid 1012, tcp/844, MX-2 caps). Mockup: C:/Users/NSDAA/CRYPTO/.cache/si-design/governance-portal/SafeBox.dc.html (follow it MINUS the AI elements 4.13 forbids). Style: light console style of C:/Users/NSDAA/CRYPTO/.cache/linux-design/PLAN.md AMENDMENT 2 (line 749 on). Arabic, RTL, phone first, plain HTML/CSS/JS, no framework, no third-party asset.
Existing code to build on (main): src/trader_safebox/gate/web.py (web.sock: SO_PEERCRED uid 1012 admission, device store with sha256(cookie), verbs view/halt/venue.stop/si.freeze/release.rollback_parent; VIEW_SECTIONS enum; pairing and devices handlers are explicitly left to SI8), src/trader_safebox/consent/acts.py (SI7 web.sock handlers: ceilings.save, golive, start ...), consent/live.py, consent/halt.py, approve/phrase.py, approve/fingerprints.py, approve/keys.py, gate/admission.py, gate/server.py, data/peers.toml (view_sections). Read the existing tests under tests/safebox/ for the fixtures and conventions.
Rules (AGENTS.md is injected; the ones that matter here): no secret in any file/commit/output; no network beyond localhost in tests; never use 'request' as a pytest parametrize name; the strict gate judge admits NO xfail and NO skip; UTF-8 explicit encoding in Python file IO; never force-push/rebase shared branches; do not touch files of other owners: src/trader_safebox/attestd/*, src/trader_harness/*, src/trader/service*, E17 admin files, deploy/router/*. Allowed: NEW src/trader_safebox/approve/web.py (+ any NEW approve/*.py helpers, e.g. pairing.py), NEW src/trader_safebox/approve/static/*, ADDITIONS to src/trader_safebox/gate/web.py (pairing/devices/view handlers SI8 needs) and to src/trader_safebox/data/peers.toml or MANIFEST.toml only if a test requires it, pyproject import-contract lists only if an architecture test requires it, NEW tests under tests/safebox/approve/ (and tests/architecture only if a contract list must name the new module). Keep the change one reviewable goal (SI8).
Checks: static with the laptop venv: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check / ruff format --check / mypy (strict) on the changed paths with MYPYPATH="<worktree>/src;<worktree>". Native tests ONLY through Docker: from the worktree root C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths> (Docker slots are shared with other assistants' gates and may wait a long time; that is normal, run it in the background and wait for it; at most 3 leg A runs in total; also include tests/architecture in one run). A native Windows hand-run is NOT evidence. If a test genuinely needs root (binding 844) or the router container, do not fake it: list it as uncovered with the reason.`

const AUTHOR = { type: 'object', properties: {
  worktree: { type: 'string' }, branch: { type: 'string' }, commit: { type: 'string' },
  pushed: { type: 'boolean' }, files: { type: 'array', items: { type: 'string' } },
  coverage: { type: 'array', items: { type: 'string' } }, mutations: { type: 'array', items: { type: 'string' } },
  uncovered: { type: 'array', items: { type: 'string' } }, leg_a_result: { type: 'string' },
  static_result: { type: 'string' }, notes: { type: 'string' } },
  required: ['worktree', 'branch', 'commit', 'pushed', 'files', 'coverage', 'uncovered', 'leg_a_result', 'static_result'] }

const REVIEW = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  issues: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, line: { type: 'number' },
    problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } },
  summary: { type: 'string' } }, required: ['verdict', 'issues', 'summary'] }

phase('Author')
const author = await agent(`${CTX}

You are the AUTHOR. Build SI8 completely: the sbweb entry (asyncio TLS server per 4.8/PC2-05: handshake timeout 5 s off the accept path, 16 connections, 10 s idle, oldest-idle eviction, small thread stack if threads are used, long verbs as polled sbox jobs), the POST checks (Origin, Host, source allow-list, CSRF, no state change on GET, frame-ancestors/CSP, cookie HttpOnly+Secure+SameSite=Strict), pairing (start/status/finish, pre-pair token single-use), the device cookie (the device check is done by sbox on web.sock, never in sbweb), the anti-phishing phrase header shown only after the device cookie verifies, and every section of 4.8 rendered ONLY from web.sock view {section}. Implement the SI8 tests listed in the plan (refusals, flooding, replay, phrase, static checks, every section renders from view alone, the load test with the numbers in the plan, using a self-signed test certificate generated in the test with the locked 'cryptography' package where allowed by the import contracts, or a fixture certificate created at test time; never commit a private key) and the SI8 mutations listed in the plan as in-test tripwires (an executed in-memory copy of the real source with one anchored replacement; a missing anchor raises a non-AssertionError; the scenario must pass on the real module and fail on the mutant), following the pattern of tests/hardening/h3/test_tripwire_mutations.py if it exists on main, otherwise your own equivalent.
Work in your isolated worktree. Create branch claude/p5-si8-page from origin/main (git fetch origin first), commit with message 'P5 SI8: the safe-box page (sbweb on tcp/844)' and a trailer line 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>', push it to origin (retry on a transient GitHub 5xx). Return the structured result; leg_a_result must quote the actual passed/failed line or say NOT AVAILABLE and why.`, { label: 'author:si8', phase: 'Author', schema: AUTHOR, isolation: 'worktree', effort: 'high' })

if (!author) return { author: null }

phase('Review')
const review = await agent(`${CTX}

You are an INDEPENDENT REVIEWER (not the author). Review the SI8 implementation at worktree ${author.worktree}, branch ${author.branch}, commit ${author.commit}, against the plan text (SI8 task, 4.8, 4.4, 4.13, PC2-04/05, MX-2). Read-only: do not edit files. Check: (1) every required behaviour and section is present and rendered from web.sock view alone; (2) security: Origin/Host/source allow-list/CSRF/frame-ancestors/cookie flags/no GET state change/pre-pair token replay/device check in sbox not sbweb/phrase never before cookie verifies and never in any sbox.sock answer/no secret shown/no third-party asset/no AI prose on approval cards; (3) the TLS server limits (handshake timeout off accept, 16 conns, idle 10 s, eviction); (4) test strength: do the tests actually bite (would a plausible bug survive?), are the plan's mutations all present and do they assert the intended property; (5) rule compliance (allowed files only, no xfail/skip, no 'request' parametrize, no secrets, explicit utf-8); (6) whether the author's leg A evidence is real Docker pytest output. You may run the Docker leg A yourself once if the author has none: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths> from the worktree root. Author's claims: ${JSON.stringify({ coverage: author.coverage, uncovered: author.uncovered, leg_a: author.leg_a_result, static: author.static_result, mutations: author.mutations || [] })}. Report each issue with severity, file, line, problem and a concrete fix.`, { label: 'review:si8', phase: 'Review', schema: REVIEW, effort: 'high' })

if (!review || review.verdict === 'ACCEPT') return { author, review, fix: null }

phase('Fix')
const fix = await agent(`${CTX}

You are the FIXER (you may be the same model as the author but act on the reviewer's findings). Work IN the existing worktree ${author.worktree} on branch ${author.branch} (do not create another worktree or branch). Apply every blocker and major fix below, and each minor fix that is cheap and clearly right; for any you decline, say why. Then run ruff/mypy and ONE Docker leg A over the SI8 tests plus tests/architecture, commit ('P5 SI8: apply the independent review fixes' + the Co-Authored-By trailer), push. Reviewer verdict ${review.verdict}; issues: ${JSON.stringify(review.issues)}. Return the structured result (same fields as the author's), with notes listing each issue's disposition.`, { label: 'fix:si8', phase: 'Fix', schema: AUTHOR, effort: 'high' })

return { author, review, fix }
