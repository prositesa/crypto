export const meta = {
  name: 'mv21-mv23-build',
  description: 'Build MV23 TwoLegCoordinator and the MV21 VenueRegistry library (new files), one review each, fixes',
  phases: [{ title: 'Build' }, { title: 'Review' }, { title: 'Fix' }],
}

const COMMON = `Project rules (CLAUDE.md/AGENTS.md are in your context; note AGENTS.md section 4 "Test authoring, three mistakes not to repeat"): never push to codex/* branches; never force-push; commits end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; read/write text with explicit UTF-8; do NOT edit docs/HANDOFF.md or docs/spec/readme-answers.md.
OWNERSHIP: Claude owns MV21, MV23, MV24 since the user's decision of 2026-11-06. Codex owns E17 (service composition, src/trader/sys/service/*), SI9, MV22, the native order machine (PR134: adds src/trader/store/migrations/0005_order_machine.sql and edits engine/journal/store files) and Phase 6. Work in NEW files; touch an existing file only where unavoidable and then only the needed lines, and list each such touch in your result. Before adding a store migration, check every open PR for migrations (gh "C:/Program Files/GitHub CLI/gh.exe" pr diff <n> --repo prositesa/crypto --name-only) and avoid a number collision; prefer no new migration (use existing journal/audit/outbox facilities) unless the plan requires one, and then report it.
PLANS (authoritative): .cache/mv-design/PLAN.md (MV tasks; section 4.7 two-leg behaviour; MV16/MV17 fakes; MV20 venue profiles), .cache/p5-design/PLAN.md (E14 execution tools/TWAP, journal, recon, start sequence S0-S9, K3), docs/spec/RULES-PRECEDENCE.md and readme-answers amendments. Read the relevant sections before designing; cite plan lines in docstrings/tests.
Docker legs: 6 slots shared with Codex; Claude may hold at most 4. Start a leg only when docker ps --format "{{.Names}}" | grep -c "^trader-linux-slot-" is 3 or less; otherwise wait. Command from your worktree: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <LABEL> -- <paths>. Never the full gate, never the router. Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check / ruff format --check; MYPYPATH="$PWD/src;$PWD" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m mypy --strict <files>. Architecture contracts live in tests/architecture (import-linter, scope rules); run tests/architecture with your changed tests.
Before coding, write a short design note .cache/mv-impl/<TASK>/DESIGN.md in C:/Users/NSDAA/CRYPTO (git-ignored): plan lines covered, public names, ports/protocols used, what is deferred and why.`

const MV23 = `${COMMON}
TASK MV23 Two-leg coordinator (.cache/mv-design/PLAN.md "### MV23", ~line 1745, and section 4.7). Branch claude/p5-mv23-two-leg from origin/main (new branch; stop if it exists). In your isolated worktree: git fetch origin; git checkout --detach origin/main.
Build: NEW src/trader/execution/two_leg.py (or the exact P5 package name the plan gives) with public names TwoLegCoordinator and LegState, plus its journal rows (prefer existing journal facilities) and tests.
Behaviour (plan): the thinner leg first; the second leg for exactly the FILLED quantity within leg_timeout_ms; a shortfall unwound by role lgu (SYSTEM, reduce-only, never waiting for a brain); coupled exits, divergence exit, unknown-venue hold, margin-drift exit and funding-change re-evaluation; each leg has its own exchange-side stop, verified (INV-01); deterministic ids; restart replay; works in SIMULATION, PAPER and LIVE.
Ports: the plan says MV23 needs the E14 execution tools and the MV21 registry. MV21 is being built in parallel by another agent (NEW src/trader/sys/venues/registry.py, VenueBundle). Do NOT depend on its code: define the narrow per-venue port protocol the coordinator needs (e.g. a LegVenue protocol over the existing E14 tools/engine ports) in two_leg.py, documented so a VenueBundle can satisfy it later; wiring into the registry/service is deferred.
Tests (plan): FakeBinance (SL-C2 perpetual against quarterly) and FakeBybit plus FakeOKX (SL-C7) from tests/contract/venue; partial fills; timeout; ADL on one leg; a venue down mid-legging; restart replay; and the task's mutations M23-1 (the unwind waits for a brain), M23-2 (the coupled close missing), M23-3 (the second leg sized by the order rather than the fill), each as an in-suite mutation test that applies the mutant and asserts a call-phase kill (follow the style of tests/hardening/h1/test_mutations.py or the MV16 meta-mutations).
Verify: ruff, format, mypy --strict; Docker leg A then B on your new tests + tests/architecture (labels MV23-A-<sha9>, MV23-B-<sha9>), at most 3 runs. Commit, push: git push origin HEAD:refs/heads/claude/p5-mv23-two-leg. Return the structured result.`

const MV21 = `${COMMON}
TASK MV21 library part (.cache/mv-design/PLAN.md "### MV21", ~line 1632): Multi-venue composition, per-venue recon and start sequence. Branch claude/p5-mv21-registry from origin/main (new branch; stop if it exists). In your isolated worktree: git fetch origin; git checkout --detach origin/main.
Build: NEW src/trader/sys/venues/registry.py (+ package __init__ if needed) with public names VenueRegistry, VenueBundle, build_registry, and the per-venue START SEQUENCE orchestration as library code: S0-S4 global; S5-S8 per venue IN PARALLEL (a stuck venue never delays another venue's protection); S9 restores per-venue then aggregate risk state; aggregate entries open once every CONNECTED venue has passed S8 or been marked UNKNOWN. Per venue the bundle holds: RateGovernor, ClockOffsetEstimator and K3 gate (Bybit alarm 500 ms; OKX alarm 5 s), Recon, Guard jobs, private stream, circuit breakers; an AccountReader per venue feeds RiskInputs.accounts; locks per (venue_id, symbol) while the book lock stays per BOOK; venue I/O never blocks core's loop; engines get ports from the registry only (AR-R-01-ENG unchanged). Reuse the existing per-venue classes (find them under src/trader/adapters, src/trader/recon, src/trader/execution, src/trader_domain venue_profile etc.); do not rewrite them.
DEFERRED (do not do now): wiring the registry into trader.sys.service composition (src/trader/sys/service/*): that is Codex's E17 area (PR130 in an integration train); write in DESIGN.md exactly which lines of which service files the later wiring branch will touch.
Tests (plan): three-venue start with one venue stuck (protection on the others within the deadline); kill -9 at each state (use the existing SIGKILL child pattern, e.g. tests/unit/store/e4_crash_child.py / tests/hardening/h2/cp_pwr_child.py, with FUNCTIONAL_JOURNAL_WAIT_MS for any Core writer wait); per-venue governors are distinct objects; an UNKNOWN venue's exposure is kept. Mutations M21-1 (serial start), M21-2 (a shared governor across venues), M21-3 (an UNKNOWN venue's exposure dropped) as in-suite mutation tests with call-phase kills.
Verify: ruff, format, mypy --strict; Docker leg A then B on your new tests + tests/architecture (labels MV21-A-<sha9>, MV21-B-<sha9>), at most 3 runs. Commit, push: git push origin HEAD:refs/heads/claude/p5-mv21-registry. Return the structured result.`

const RESULT = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'BLOCKED'] }, head: { type: 'string' }, branch: { type: 'string' }, summary: { type: 'string' },
  existing_files_touched: { type: 'string' }, legs: { type: 'string' }, deferred: { type: 'string' }, open: { type: 'string' } },
  required: ['status', 'head', 'branch', 'summary', 'legs', 'open'] }
const VERDICT = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, required_fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'required_fix'] } } },
  required: ['verdict', 'findings'] }

const TASKS = [
  { key: 'MV23', prompt: MV23, branch: 'claude/p5-mv23-two-leg' },
  { key: 'MV21', prompt: MV21, branch: 'claude/p5-mv21-registry' },
]

const out = await pipeline(
  TASKS,
  (t) => agent(t.prompt, { label: `build:${t.key}`, phase: 'Build', schema: RESULT, isolation: 'worktree' }),
  (built, t) => {
    if (!built || built.status !== 'DONE') return { built, review: null }
    return agent(`${COMMON}
ONE independent non-author review (read-only; no edits/commits/pushes; you may run ONE Docker leg A from a detached worktree you create and remove) of ${t.key} on branch ${t.branch} (head ${built.head}) against origin/main and .cache/mv-design/PLAN.md "### ${t.key}" (and section 4.7 for MV23). Check: every plan behaviour, test and mutation is really implemented (not just named) with plan citations; the mutations are real faults killed in the call phase; safety rules (reduce-only unwind never waits for a brain, own verified stop per leg, UNKNOWN exposure kept, parallel per-venue start) cannot be bypassed; no edit to Codex-owned files beyond what the author listed; no new migration collision with open PRs; no 500 ms functional writer waits; architecture contracts respected; anything the author deferred is truly deferrable. Author summary: ${JSON.stringify(built.summary).slice(0, 4000)} Deferred: ${JSON.stringify(built.deferred || '').slice(0, 1500)}`, { label: `review:${t.key}`, phase: 'Review', schema: VERDICT })
      .then((review) => ({ built, review }))
  },
  (r, t) => {
    if (!r || !r.built || !r.review || r.review.verdict === 'ACCEPT' || !(r.review.findings || []).length) return r
    return agent(`${COMMON}
Apply this independent review to ${t.key} on branch ${t.branch} (head ${r.built.head}). In your isolated worktree: git fetch origin; git checkout --detach origin/${t.branch}. Review: ${JSON.stringify(r.review).slice(0, 10000)}
Fix every finding you agree with (give concrete reasons for any you reject); rerun ruff/format/mypy and Docker leg A then B on the affected tests + tests/architecture (at most 3 runs); commit and push as a fast-forward: git push origin HEAD:refs/heads/${t.branch}.`, { label: `fix:${t.key}`, phase: 'Fix', schema: RESULT, isolation: 'worktree' })
      .then((fixed) => ({ ...r, fixed }))
  },
)
return out
