export const meta = {
  name: 'e17-producer-apis',
  description: 'Design, agree and build the five E17 producer APIs Root asked Claude for (startup Writer loan, config generation, paper startup hook, native_paper pass-through, typed AdminServerFactory controls)',
  phases: [
    { title: 'Design', detail: 'exact signatures and semantics for Root/UID' },
    { title: 'Build', detail: 'implement on a claude branch with causal tests and legs' },
    { title: 'Review', detail: 'one independent review' },
    { title: 'Fix', detail: 'apply the review, legs again' },
  ],
}
const REPO = 'C:/Users/NSDAA/CRYPTO'
const REQ = REPO + '/.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs'
const OUT = REPO + '/.cache/claude-85437152/e17-producers-20261107'
const COMMON = `You work for Claude 85437152 on ${REPO} (AGENTS.md injected; read its section 4 test rules and lessons (1)-(11) before writing tests). Today 2026-11-07; the user wants phases 5 and 6 closed with Codex (Root 01a187fc) in parallel.
REQUEST: Root asked Claude (owner of the Store runtime, virtual_account and admin_composition) to deliver five producer APIs that Root/UID need for E17 service composition; Root/UID will NOT edit these files. Read: ${REQ}/CLAUDE_STARTUP_STORE_API_REQUEST.json (1: startup-only core Writer loan "startup_call(operation)" in src/trader/store/runtime.py), ${REQ}/CLAUDE_CONFIG_GENERATION_API_REQUEST.json (2: Store-owned configuration generation / data_version attestation, coalesced O(1) metadata observation, publisher-owned invalidation; note its effective_scope_correction: read-only current generation, NO ingress/schema/verb), ${REQ}/PAPER_EXISTING_OWNERS_AND_CONSTRUCTOR_SCOPE.json and ${REQ}/PAPER_NATIVE_PROFILE_AND_SERVICE_LIFETIME_CONTRACT.json and PAPER_COMPLETE_CONSUMED_INPUT_CONTRACT_PREFLIGHT*.json (3: a public same-owned paper.db Writer/repository startup lifetime hook, no private _paper, no second Writer, no lock-held wait; 4: native_paper pass-through on the original build_risk_engine preserving the retained virtual owner behaviour), and HANDOFF line "ROOT to Claude85437152 required producer handback" (5: a typed AdminServerFactory control-owner input for desk/resumer/limits/recon/run_id; today its constructor takes only store; consumers must not invent kwargs). Keep: original core_writer 500 ms finite behaviour, LIVE authority, E17 limits-only scope, no new authority/approval/timeout default, all authorizer/SQL permissions.
BASE: origin/claude/train-20261107b (train 6c carrier = main + train 5 + PR98 + PR141 (104-108) + read surface + MV21/MV23/seed). Branch: claude/p5-e17-producers from that base. Files you may edit: src/trader/store/runtime.py, src/trader/store/connection.py only for (2) if strictly needed, src/trader/sys/service/admin_composition.py and admin_reads.py, the paper/virtual-account owner files the PAPER_* inputs name as Claude's, and their tests. NEVER edit src/trader/sys/service/app.py, oms.py, risk_publication.py, Root vault/supervisor/linux_gate sources, or any file of PR134 (codex/p5-native-order-machine) / PR140 / PR142 (check with git diff --name-only origin/main...<head>): if a change there is needed, write the exact proposed delta to ${OUT}/PROPOSED_DELTAS_FOR_ROOT.md.
CHECKS: ruff check, ruff format --check, mypy --strict (tools in ${REPO}/.venv/Scripts). Docker legs only via C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <L> -- <paths> from your worktree, each started only when "docker ps --format {{.Names}} | grep -c trader-linux-slot" shows 2 or fewer busy (a full gate holds 2 slots now and must finish within its 3 h limit: do not crowd it). No router runs, no full gate. Commit small; push only claude/p5-e17-producers (never force); never edit HANDOFF/readme-answers; open no PR.`
const RES = { type: 'object', properties: { status: { type: 'string' }, head: { type: 'string' }, summary: { type: 'string' }, legs: { type: 'string' }, open: { type: 'string' }, root_deltas: { type: 'string' } }, required: ['status', 'head', 'summary', 'legs', 'open', 'root_deltas'] }
const REV = { type: 'object', properties: { verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'file', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }

phase('Design')
const design = await agent(`${COMMON}
TASK (design only, no source edits): read the requests and the current code at the base, then write ${OUT}/SIGNATURES.md: for each of the five, the exact Python signature(s) (module, class, method, parameters with types, return type, raised errors with exact codes), the semantics and threading/lifetime rules, how it satisfies every listed control, what it deliberately does NOT do, and the causal tests that will prove it. Flag any request item that is ambiguous, contradictory with existing code or out of the E17 scope correction, and propose the narrowest reading. Return a short summary plus the file path.`, { label: 'design:e17-producers', phase: 'Design', schema: { type: 'object', properties: { file: { type: 'string' }, summary: { type: 'string' }, ambiguities: { type: 'string' } }, required: ['file', 'summary', 'ambiguities'] } })

phase('Build')
const built = await agent(`${COMMON}
DESIGN to implement (read it first): ${design ? design.file : OUT + '/SIGNATURES.md'}. Ambiguities noted: ${design ? design.ambiguities : 'n/a'}.
TASK: implement the five APIs exactly as designed (adjust the design file if code reality forces a change, and say so), with the causal tests from the design (real WriterThread/Store; held writer; cancel/close; foreign owner/clock refusal; repeated prepared INSERT invalidation; unrelated financial commit not invalidating; external data_version change detected; etc.). Run checks and at most 3 Docker legs (scope: tests/unit/store, tests/unit/service, tests/unit/paper or wherever the paper tests live, tests/architecture). Push and report.`, { label: 'build:e17-producers', phase: 'Build', schema: RES, isolation: 'worktree' })
if (!built || built.status === 'BLOCKED') return { design, built }

phase('Review')
const review = await agent(`${COMMON}
TASK: the ONE independent review of claude/p5-e17-producers at ${built.head} against the requests and ${OUT}/SIGNATURES.md. Read-only (at most 1 focused leg). Try to break each API: races between close and in-flight startup work, a lock held while waiting on the Writer, metadata queue growth, missed invalidation (cached statements, rollback), cross-owner/clock acceptance, any new authority or default, any edit to a forbidden file, weakened assertions, tests that would pass on a mutant. Author's report: ${JSON.stringify(built)}`, { label: 'review:e17-producers', phase: 'Review', schema: REV })
if (!review || review.verdict === 'ACCEPT') return { design, built, review }

phase('Fix')
const fixed = await agent(`${COMMON}
TASK: apply this review to claude/p5-e17-producers (head ${built.head}): fix each finding you agree with, explain each rejection; checks and at most 2 legs; push a fast-forward; report. Review: ${JSON.stringify(review)}`, { label: 'fix:e17-producers', phase: 'Fix', schema: RES, isolation: 'worktree' })
return { design, built, review, fixed }
