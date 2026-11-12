export const meta = {
  name: 'p6-r1-pr25-attestd',
  description: 'Phase 6 round 1: finish/gate/merge PR25 (supervisor, image, release) and attestd R1+R3+R4 then R2+R8',
  phases: [
    { title: 'PR25', detail: 'refresh, close L9 open rows, reviews, fix, gate, merge' },
    { title: 'Attestd', detail: 'R1+R3+R4, then R2+R8 on a new branch, reviews, fix, gate, merge' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const EV = `${MAIN}/.cache/claude-85437152/p6-r1`
const RULES = `
You work for Claude session 85437152 (machine win-naji), owner of phases 5-20 since 2026-10-29 (docs/spec/readme-answers.md last
sections; ROOT Codex stopped and handed over). Phase 6 = ChatGPT provider and the shared harness. Read first:
${MAIN}/.cache/claude-85437152/p5-p20/p6_map.md (decoded state, sections 0-7), the P7/P8 runtime design note
${MAIN}/.cache/claude-85437152/p7-p10/P78-2-design/design.md (its R1-R13 requests), .cache/brain-design/PLAN.md (B6, B10, B13,
AMENDMENT 6), .cache/si-design/PLAN.md (SafeBox; SI 4.7 attestd), .cache/linux-design/PLAN.md (L9, L10).
Rules:
- Work ONLY in your own isolated worktree. Fetch first. Branch X: 'git checkout -B work origin/X', push 'git push origin HEAD:X';
  fetch+merge origin/X before pushing if it moved. Ordinary merges only; never rebase/force-push/reset/delete shared branches.
- NEVER create, copy or move a worktree, repository copy or any file/dir named .git under ${MAIN}/.cache. Scratch and pytest --basetemp
  under your own worktree (git-ignored .tmp-*) or the OS temp dir. Evidence logs to ${EV}/<step>/.
- docs/HANDOFF.md and docs/spec/readme-answers.md: do not edit; on merge conflicts take origin/main's version.
- Linux checks: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths>' then '--leg B' (one leg at a time; shared
  Docker slots). Full gate 'scripts/linux_gate.py gate --label <label>' ONLY when your task says so. Windows .venv
  (${MAIN}/.venv/Scripts/python.exe) for ruff/format/mypy. SAFE_BOX files (src/trader_safebox/**, tests/safebox/**) follow the
  SafeBox rules of si-design (append-only data tables with their sha pins in the same commit; frozen invariants untouched).
- Do NOT start arm64 runs (emulated arm64 times out; decided separately). If the gate's own arm64 spot step fails ONLY by timeout,
  report ARM-TIMEOUT. Keep every original RED; never weaken an assertion, limit or product rule to pass.
- No secret anywhere; never open credential files; no router access; no LIVE/paid calls; no CLI downloads.
- Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- Report plainly, short sentences, with commits, paths, exact counts.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, changes: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, open_points: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }
const GATE = { type: 'object', properties: { result: { type: 'string' }, head: { type: 'string' }, tree: { type: 'string' }, failures: { type: 'array', items: { type: 'string' } }, arm_timeout_only: { type: 'boolean' }, log: { type: 'string' } }, required: ['result', 'head', 'failures'] }
const MERGE = { type: 'object', properties: { merge_commit: { type: 'string' }, checks: { type: 'string' }, problems: { type: 'array', items: { type: 'string' } } }, required: ['merge_commit', 'checks'] }
const serious = rs => rs.filter(Boolean).flatMap(r => r.findings || []).filter(f => /blocker|major/i.test(f.severity || ''))

async function lane(L) {
  const impl = await agent(`${RULES}\n${L.impl}`, { label: `${L.key}:impl`, phase: L.phase, schema: IMPL, isolation: 'worktree' })
  if (!impl) return { lane: L.key, impl: null }
  let head = impl.head_sha
  for (let r = 1; r <= 2; r++) {
    const rv = await parallel([
      () => agent(`${RULES}
INDEPENDENT REVIEW (plan conformance and safety), read-only, no commit/push: ${L.branch} at ${head} vs origin/main.
${L.reviewFocus}
Findings: severity blocker/major/minor, file:line, problem, evidence, fix. Say plainly if none.`, { label: `${L.key}:rv-plan${r}`, phase: L.phase, schema: REVIEW, isolation: 'worktree' }),
      () => agent(`${RULES}
INDEPENDENT TEST-STRENGTH REVIEW, no commit/push: check out ${L.branch} at ${head} detached. ${L.mutFocus} Write 12-25 meaningful
mutants of the production code this branch adds or changes, apply each on a scratch copy inside your worktree, run the relevant tests
(Linux leg B where the code needs Linux), restore byte-exact (git status clean at the end). Surviving mutants are findings (major if
they remove required behaviour), each naming the test that should kill it. Report killed/survived counts.`, { label: `${L.key}:rv-tests${r}`, phase: L.phase, schema: REVIEW, isolation: 'worktree' }),
    ])
    const f = serious(rv)
    if (!f.length) break
    const fix = await agent(`${RULES}
FIX on ${L.branch} (head ${head}) every blocker/major finding below: add tests for surviving mutants, fix wrong code. Re-run affected
tests on Linux A and B, ruff/format/mypy. Push. If a finding is wrong, give evidence instead.
${JSON.stringify(f, null, 1)}`, { label: `${L.key}:fix${r}`, phase: L.phase, schema: IMPL, isolation: 'worktree' })
    if (fix && fix.head_sha) head = fix.head_sha
  }
  let gate = null
  for (let r = 1; r <= 2; r++) {
    gate = await agent(`${RULES}
AUTHORITATIVE GATE round ${r} for ${L.branch}: check out its newest head, 'git merge --no-edit origin/main' (docs conflicts: main's
version), push, then 'C:/Python314/python.exe -I scripts/linux_gate.py gate --label ${L.key}-r${r}' (about 2 h; wait). Report result,
head, tree ('git rev-parse HEAD HEAD^{tree}'), failures with ids, arm_timeout_only, log path; copy the result JSON to ${EV}/${L.key}-gate-r${r}/.`, { label: `${L.key}:gate${r}`, phase: L.phase, schema: GATE, isolation: 'worktree' })
    if (gate && /GREEN/i.test(gate.result || '')) break
    if (r === 2 || !gate) break
    await agent(`${RULES}
FIX the gate failures of ${L.branch} below (keep the RED record; fix the cause), run the failing tests on Linux A and B, push.
${JSON.stringify(gate, null, 1)}`, { label: `${L.key}:gatefix`, phase: L.phase, schema: IMPL, isolation: 'worktree' })
  }
  if (!gate || !/GREEN/i.test(gate.result || '')) return { lane: L.key, impl, gate, merged: null }
  const integ = await agent(`${RULES}
INDEPENDENT INTEGRATED REVIEW, read-only: ${L.branch} at ${gate.head} as one unit against origin/main, including how it fits the code
already on main (contracts, architecture rules, other components it touches). Blocker/major findings only if real; say plainly if none.`, { label: `${L.key}:integ`, phase: L.phase, schema: REVIEW, isolation: 'worktree' })
  if (serious([integ]).length) return { lane: L.key, impl, gate, integ, merged: null }
  const merged = await agent(`${RULES}
VERIFIED MERGE of ${L.prText}: confirm origin/${L.branch} still equals ${gate.head} (else STOP); update the PR body with gh (what it
delivers, what remains open, gate label ${L.key}, reviews, arm64 deferred to the phase V step); 'gh pr ready <n> --repo prositesa/crypto';
'gh pr merge <n> --repo prositesa/crypto --merge --match-head-commit ${gate.head}'. Then fetch and check the merge commit's parents and
that 'git diff ${gate.tree} origin/main' is empty except docs changed on main meanwhile (list them). Do not delete branches.`, { label: `${L.key}:merge`, phase: L.phase, schema: MERGE })
  return { lane: L.key, impl, gate, integ, merged }
}

const LANES = [
  { key: 'P6-PR25', phase: 'PR25', branch: 'codex/p6-supervisor-runtime', prText: 'PR #25 (branch codex/p6-supervisor-runtime)',
    impl: `TASK P6-S1 (p6_map.md P6-R1): finish PR #25. Check out codex/p6-supervisor-runtime (head 101593c92), ordinary 'git merge origin/main':
resolve AGENTS.md (keep main's text plus the branch's three new rules only if they still fit main; main's rules win on conflict), docs/HANDOFF.md
(main's version) and pyproject.toml (main's package-data list is a superset; keep every entry of both). Note brain_work.py is also in PR31 with
the same blob. Then close the PR's own open L9 rows that need no router and no Phase 5 code: the integrated OCI batch disposition, C1-C7 under
the gate's container step if it exists (if a check needs arm64 emulation, leave it and record it), service declaration, wrapper coupling,
watchdog registry, health. Leave L10 activation/broker/schema ranges HELD (they need the PR20 store) and say so in the PR body. Run the PR's
tests (tests/unit/deploy/, tests/unit/brain/test_work.py, scripts tests) plus tests/architecture on Linux A and B; ruff/format/mypy. Push.
Update the PR body (Claude 85437152 took it over; what is in it; what stays open).`,
    reviewFocus: `Files: deploy/router/** (supervisor.py, supervisor_image.py, trader_release.py, release_manifest.py, wrappers.sh, entrypoint.sh, Dockerfile, sshd_config, health.sh), scripts/container_checks.py, scripts/deploy/build_bundle.py, src/trader_domain/brain_work.py, src/trader/config/bootstrap.py. Check against linux-design L9/L10 and the brain plan B10: privilege separation (uids/gids, no root where not needed), PID1 behaviour, release activation safety (no partial activation, rollback), SSH ForceCommand restrictions, no secret in image or logs, refusal paths.`,
    mutFocus: 'Focus: supervisor restart/kill logic, release manifest validation, wrapper argument checks, identity refusals.' },
  { key: 'P6-ATTESTD', phase: 'Attestd', branch: 'claude/p6-attestd-runkinds', prText: 'the PR of branch claude/p6-attestd-runkinds',
    impl: `TASK P6-S3 (p6_map.md P6-R4; design.md R1, R2, R3, R4, R8): create branch claude/p6-attestd-runkinds from origin/main, push, and open a
DRAFT PR into main with gh. Implement in src/trader_safebox/attestd/** and tests/safebox/attestd/** (SAFE_BOX rules apply):
 R1 non-attested run kinds FORECASTER (and ADVISOR if distinct), PROBE, STATUS, VERSION in call.run; wire.CallKind unchanged; an attested kind
    still submits exactly one frame, a non-attested kind none, an unknown kind refuses.
 R3 per-profile rows: status/version/login/logout argv, account entries, the schema placement the design recommends (S2: core-supplied,
    attestd-bound schema id + bytes, table lists allowed ids per kind), stderr cap row; update DECIDERS_PROFILE_SHA256 (or the equivalent pin)
    in the same commit. Codex login rows stay fail-closed (no real device-auth capture yet).
 R4 environment-prefix parity with the B5 forbidden predicate (add ANTHROPIC_, OPENAI_, CLAUDE_CODE_USE_, XDG_, TRADER_VAULT_KEY prefixes;
    keep the stricter _TOKEN and case rules); a parity test against trader_domain.brain_specs.
 R2 CallOutput v1 reply with a sealed memfd handoff (stdout/stderr bytes drained by attestd, sealed WRITE/GROW/SHRINK/SEAL, sha256 bound in
    the reply), closed pre-spawn CallFault codes; the 4 MiB stdout cap holds through the handoff.
 R8 owned-pipe drainer for claude/agy/codex (stdout 4 MiB, stderr 256 KiB, concurrent drain, no deadlock with 10 MB stderr), the minimal
    answer extractor for attested kinds, the final rendered-prompt size count.
Do R1+R3+R4 first, commit, then R2+R8. trader_safebox must not import trader* packages (AR-SB-01). Tests for every refusal. Linux A and B for
tests/safebox, ruff/format/mypy. Push and keep the PR DRAFT.`,
    reviewFocus: `Files: src/trader_safebox/attestd/** and tests/safebox/attestd/**. Check against design.md R1-R4/R8, si-design SI 4.7 and brain AMENDMENT 6: no attested kind can skip attestation; no non-attested kind can produce an attestation frame; schema-id table enforcement; memfd sealing really prevents writes; caps cannot be bypassed; env refusal parity; AR-SB-01 import rule; data-table pins updated in the same commit; no credential path read.`,
    mutFocus: 'Focus: kind dispatch, frame submission count, env predicate, cap enforcement, memfd seals, schema-id checks.' },
]

const results = await parallel(LANES.map(L => () => lane(L)))
return results
