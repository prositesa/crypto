export const meta = {
  name: 'p6-pr48-integrated-review',
  description: 'Independent integrated review of Phase 6 PR48 (incl. PR70 content): 12 subsystem reviewers + phase-scope reviewer, each finding adversarially verified',
  phases: [
    { title: 'Review', detail: 'one reviewer per subsystem group plus a phase-scope reviewer' },
    { title: 'Verify', detail: 'three skeptics try to refute each finding' },
  ],
}

const HEAD = '4c1386f1efd689b21a1f80d6f506fc2323129d60'
const BASE = 'af6a47350a6559883945c34a1d4b13160a835435'
const REPO = 'C:/Users/NSDAA/CRYPTO'
const GROUPS = args.groups

const PREAMBLE = `You are an independent code reviewer for the prositesa/crypto project (an AI crypto-trading system whose production runtime is Linux containers on a MikroTik router). You review Phase 6 pull request PR48 (branch claude/p6-attestd-runkinds), which already contains the content of PR70 (Core STATUS intent). Phase 6 = the AI Brain providers path: core link server -> runner (src/trader_harness/supervisor) -> attestd (SAFE_BOX, src/trader_safebox/attestd) -> root spawn helper (deploy/router/brain_spawn_helper.py) -> official provider CLIs (claude/codex/agy/...) as dedicated users in a brain container, plus the core brain runtime (src/trader/agent/brain) and its service composition (src/trader/sys/service/brain*).

STRICT RULES (read-only review):
- The repository is the canonical checkout ${REPO}. You MUST NOT modify anything: no edits, no git checkout/switch/stash/reset/commit/fetch/worktree, no file writes anywhere in ${REPO}. Use read-only git commands only, e.g.
  git -C ${REPO} show ${HEAD}:<path>            (file content at the PR head)
  git -C ${REPO} diff ${BASE} ${HEAD} -- <paths> (what the PR changed)
  git -C ${REPO} grep -n <pattern> ${HEAD} -- <paths>
- Never run pytest or any test natively on this Windows host; never start Docker; never touch the router; never open credential files (.env, keys, ~/.ssh, vaults). No secret may appear in your output.
- Design references (read the parts relevant to your files with the Read tool or grep): ${REPO}/.cache/brain-design/PLAN.md (Brain plan; its AMENDMENT sections win over earlier text), ${REPO}/.cache/si-design/PLAN.md (SAFE_BOX / attestd / safe-box rules), ${REPO}/.cache/claude-85437152/p5-p20/p6_map.md (Phase 6 map), ${REPO}/.cache/claude-85437152/p7-p10/P78-2-design/design.md (P6-S3 design R1-R12), ${REPO}/docs/spec/RULES-PRECEDENCE.md. Architecture rule AR-SB-01: trader_safebox imports no trader* package.

WHAT TO REPORT: only real defects with a concrete consequence: correctness bugs, security/containment violations (fail-open paths, peer/UID checks that can be bypassed, secret or token material reaching logs/replies/files, environment or argv leakage into spawned CLIs, path traversal/symlink issues, unbounded reads or memory, missing size caps, race conditions/TOCTOU, resource leaks of fds/processes/threads, exceptions swallowed into a success result, wrong error mapping, deadlocks), and plan deviations whose effect is concrete (a MUST in the plan that the code violates). NOT style, naming, docs wording, or speculative "could be cleaner" items. Prefer few precise findings over many vague ones; zero findings is an acceptable answer.

For EACH finding: cite the exact path and line number AT THE PR HEAD (verify with git show ... | cat -n or grep -n), quote the relevant code (a few lines), give a concrete failure scenario (inputs/state -> wrong outcome), severity (critical/high/medium/low), and the plan reference if it is a plan deviation. Read enough surrounding code (callers, callees, tests under tests/ at the head) to be sure the defect is reachable and not already handled elsewhere. If a test at the head pins the behaviour as intended, say so and judge whether the intent itself is wrong per the plan.`

const FINDINGS = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'integer' },
          severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
          category: { type: 'string' },
          code_excerpt: { type: 'string' },
          scenario: { type: 'string' },
          plan_ref: { type: 'string' },
        },
        required: ['title', 'file', 'line', 'severity', 'category', 'scenario'],
      },
    },
    coverage_note: { type: 'string' },
  },
  required: ['findings', 'coverage_note'],
}

const VERDICT = {
  type: 'object',
  properties: {
    refuted: { type: 'boolean' },
    reason: { type: 'string' },
    severity_if_real: { type: 'string', enum: ['critical', 'high', 'medium', 'low', 'none'] },
  },
  required: ['refuted', 'reason', 'severity_if_real'],
}

const SCOPE = {
  type: 'object',
  properties: {
    findings: FINDINGS.properties.findings,
    implemented: { type: 'array', items: { type: 'string' } },
    missing_for_phase6_acceptance: { type: 'array', items: { type: 'string' } },
    coverage_note: { type: 'string' },
  },
  required: ['findings', 'implemented', 'missing_for_phase6_acceptance', 'coverage_note'],
}

function groupPrompt(name, files) {
  return `${PREAMBLE}

YOUR SCOPE: the subsystem "${name}". The files of PR48 in your scope (review the PR's changes AND the resulting code at the head; read neighbours only as needed for context):
${files.map(f => '- ' + f).join('\n')}

Start with: git -C ${REPO} diff --stat ${BASE} ${HEAD} -- ${files.join(' ')}
Then read each file at the head. Report findings per the schema. In coverage_note list which files you read fully and anything you could not cover.`
}

const scopePrompt = `${PREAMBLE}

YOUR SCOPE: Phase 6 acceptance completeness, not line-level bugs. Using the plans (Brain PLAN AMENDMENTs, especially AMENDMENT 6 for the provider path; the P6 map; P78-2 design R1-R12; SI plan parts about attestd) and docs/HANDOFF.md at ${REPO} (read its Phase 6 rows), determine: (1) which required Phase 6 components/exit criteria are implemented in PR48 at the head (with file evidence), (2) which are still missing for formal Phase 6 acceptance (e.g. PHASE_EXIT_NAMES[6] in src/trader/config/keys.py, docs/evidence/phase-6/report.md, phase_gate rows, concrete ExecutionPort, runner __main__/transport, helper policy loader, brain image role B10, provider pins like codex tree_sha256, R7 sign-in relay, deployment/router acceptance), (3) any finding where PR48 claims or tests something the plan forbids. Put concrete defects into findings (same rules as above); put completeness gaps into missing_for_phase6_acceptance (each with evidence path:line or "absent: <what you searched>").`

phase('Review')
const items = [
  ...Object.entries(GROUPS).map(([name, files]) => ({ name, kind: 'group', files })),
  { name: 'phase6-scope', kind: 'scope', files: [] },
]
log(`reviewing ${items.length} scopes over ${Object.values(GROUPS).flat().length} changed files at ${HEAD.slice(0, 9)}`)

const results = await pipeline(
  items,
  item => agent(item.kind === 'scope' ? scopePrompt : groupPrompt(item.name, item.files), {
    label: `review:${item.name}`,
    phase: 'Review',
    schema: item.kind === 'scope' ? SCOPE : FINDINGS,
  }),
  (review, item) => {
    if (!review) return { item: item.name, review: null, verified: [] }
    return parallel(review.findings.map(f => () =>
      parallel(['reachability and correctness: is the code path actually reachable at the head, and does it really produce the claimed wrong outcome? Read callers and guards elsewhere.',
                'intent and plan: is this behaviour deliberately specified by the plan/AMENDMENTs or pinned by a test as intended and correct, or already handled by another layer (caller check, wrapper, supervisor, architecture test)?',
                'severity and evidence: does the cited path:line at the head contain the quoted code, and is the consequence as severe as claimed?'].map((lens, k) => () =>
        agent(`${PREAMBLE}

You are a SKEPTIC verifying a single review finding. Try hard to REFUTE it through this lens: ${lens}
Default to refuted=true if, after checking the code at the head, you cannot confirm the defect is real and reachable. If it is real, set severity_if_real to your own assessment.

FINDING (subsystem ${item.name}):
${JSON.stringify(f, null, 2)}`, { label: `verify:${item.name}:${f.file.split('/').pop()}:${f.line}:${k}`, phase: 'Verify', schema: VERDICT })))
        .then(votes => {
          const ok = votes.filter(Boolean)
          const upheld = ok.filter(v => !v.refuted)
          return { ...f, subsystem: item.name, votes: ok.length, upheld: upheld.length,
                   confirmed: upheld.length >= 2,
                   severities: upheld.map(v => v.severity_if_real),
                   reasons: ok.map(v => (v.refuted ? 'REFUTED: ' : 'UPHELD: ') + v.reason) }
        })))
      .then(verified => ({ item: item.name, review, verified: verified.filter(Boolean) }))
  },
)

const all = results.filter(Boolean)
const confirmed = all.flatMap(r => r.verified.filter(v => v.confirmed))
const rejected = all.flatMap(r => r.verified.filter(v => !v.confirmed).map(v => ({ title: v.title, file: v.file, line: v.line, subsystem: v.subsystem, reasons: v.reasons })))
const scope = all.find(r => r.item === 'phase6-scope')
const failedScopes = items.filter(it => !all.find(r => r.item === it.name && r.review)).map(it => it.name)
if (failedScopes.length) log(`scopes with no review result: ${failedScopes.join(', ')}`)
return {
  head: HEAD, base: BASE,
  confirmed,
  rejected,
  coverage: all.map(r => ({ item: r.item, note: r.review ? r.review.coverage_note : 'NO RESULT', raw_findings: r.review ? r.review.findings.length : 0 })),
  scope: scope && scope.review ? { implemented: scope.review.implemented, missing: scope.review.missing_for_phase6_acceptance } : null,
  failedScopes,
}
