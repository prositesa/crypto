export const meta = {
  name: 'mistakes-ledger',
  description: 'Compile every Claude/Codex/Kimi mistake since project start, its cost and the rule it produced, into one ledger',
  phases: [
    { title: 'Sweep', detail: 'three read-only sweeps over different sources' },
    { title: 'Synthesize', detail: 'dedup, attribute, write the ledger markdown' },
  ],
}
const COMMON = `READ ONLY: never edit, write, commit, checkout or stash anything; no Docker, pytest, ssh or router. Read project files with "GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show origin/main:<path>" and "git -C C:/Users/NSDAA/CRYPTO log origin/main ...". Never open credential files, .env files, .claude/settings.local.json or conversation transcripts. The goal: a complete ledger of MISTAKES made in this project by the AI assistants (Claude, Codex/Root and its helpers UID/E11/Recon/P6, Kimi Code, Gemini) since the start, each with: date (as exact as the source allows), who (Claude / Codex(Root) / Kimi / helper name / unknown), the mistake in one sentence, its measured cost or impact (e.g. a RED gate, hours lost, a rerun, a blocked owner, a user objection), the root cause, and the rule/lesson/decision that now prevents it with its exact reference (AGENTS.md lesson number or rule name, readme-answers decision id, memory note name). Only real mistakes with evidence; no speculation; cite the source of each item.`
const ITEM = { type: 'object', properties: {
  date: { type: 'string' }, who: { type: 'string' }, mistake: { type: 'string' }, cost: { type: 'string' },
  cause: { type: 'string' }, prevention: { type: 'string' }, source: { type: 'string' } },
  required: ['date', 'who', 'mistake', 'cost', 'cause', 'prevention', 'source'] }
const LIST = { type: 'object', properties: { items: { type: 'array', items: ITEM } }, required: ['items'] }
const SOURCES = [
  { key: 'agents', prompt: `${COMMON}\n\nYOUR SOURCE: AGENTS.md on origin/main, the whole file: every numbered lesson (1)-(77) in section 4 and every unnumbered rule bullet that says it was born from a mistake (e.g. PRE-GATE, NO GUESSING, PARALLEL WORK LAW, live coordination, check orchestration fail-fast, UTF-8 on Windows, lean agent use, test-authoring rules). For each, reconstruct the concrete mistake behind it (the lesson text usually names the incident: TRAIN5R2 sat 3 h, train6c-arm RED, ruff RUF043, PR141 audit read, TRAIN6E MANIFEST, E17 SIGNATURES sat 2 h, etc.) and who made it where the text says (Root/Codex lessons often say 'Root, 2026-11-07'). Use git log -S or git log --grep on AGENTS.md to date a lesson when its text has no date. One item per distinct mistake.` },
  { key: 'decisions', prompt: `${COMMON}\n\nYOUR SOURCES: (1) docs/spec/readme-answers.md on origin/main: every user decision that answered a mistake or objection (e.g. the user objecting to English replies, to repeated gates, to finished rows on the board, to agents for trivial things, to Codex starving Docker, 'stop guessing', 'errors become rules', BOARD-PRUNE, ONE-FINAL-TRAIN, WASTE-RULES, E2E-PATH-FIRST, the 2026-11-07 'no more mistakes' preflight rule). (2) The memory notes in C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/ (read MEMORY.md and every feedback_*.md and project_*.md; they record user corrections with Why lines). (3) docs/spec/dev-error-protection.md and docs/spec/RULES-PRECEDENCE.md if they list incidents. One item per distinct mistake; attribute it to who made it.` },
  { key: 'history', prompt: `${COMMON}\n\nYOUR SOURCE: git history on origin/main and the incident evidence notes. Use "git log origin/main --format='%h %ad %s' --date=short" filtered with --grep for words like RED, UNQUALIFIED, slip, revert, mistake, wrong, regression, lesson, correction, preserve, INFRA, starved, stale, takeover, and "git log -p --follow docs/HANDOFF.md" sparingly (search the patch text with -G for 'slip|UNQUALIFIED|mistake|wrong|starv|sat [0-9]+ h|reverted|CORRECTION') to find incidents that never became a numbered lesson: wrong merges, superseded PRs closed early, wrong-scope experiments preserved as UNQUALIFIED, receipts written after the fact, Docker slot starvation, router queue collisions, wrong assumptions in native controls (e.g. 2026-11-09 SI9 adv12 EACCES precondition, branch switch during a receipt run, hand-picked focused lists missing test_sbx_si7, git add -A committing pytest folders, a detached inbox watcher), takeovers after usage limits, Kimi's ended subscription, Windows-runtime code that had to be removed (M1/M56 amendment), the Gemini access limitation. Also list the evidence notes under C:/Users/NSDAA/CRYPTO/.cache/ whose names contain UNQUALIFIED or NOTE (use a bounded find with -maxdepth 4, names only). One item per distinct incident with its commit or file as source.` },
]
phase('Sweep')
const swept = await parallel(SOURCES.map(s => () => agent(s.prompt, { label: `sweep:${s.key}`, phase: 'Sweep', schema: LIST })))
const all = swept.filter(Boolean).flatMap(r => r.items)
log(`swept ${all.length} raw items`)
phase('Synthesize')
const ledger = await agent(`You write ONE markdown document from raw items gathered by three sweeps of this project's own records. ${COMMON.split('The goal:')[0]}

RAW ITEMS (JSON): ${JSON.stringify(all)}

Write the file docs/spec/mistakes-ledger.md as your FINAL TEXT ONLY (no preamble, no code fence around the whole document). Requirements:
- Title "# Mistakes ledger: what went wrong, what it cost, what now prevents it".
- A short intro (3-4 lines): purpose (every assistant reads it at session start with AGENTS.md; the lessons stay authoritative in AGENTS.md section 4; this file is the history and the index), how to add an entry (same commit as the fix, per lesson-rule of 2026-11-07), and that entries are facts with sources, never blame.
- Deduplicate: one entry per distinct mistake; merge items that are the same incident; keep the earliest date.
- Group by category with ### headings, e.g.: Tests and gates; Merges, trains and PR hygiene; Native/router testing; Coordination between assistants and parallel work; Communication with the user; Evidence, receipts and HANDOFF accuracy; Windows/Linux runtime; Resource use (Docker slots, quota, agents); Product correctness defects found by hardening.
- Each entry as a compact table row or a tight bullet: date | who | mistake | cost | cause | what prevents it now (exact AGENTS lesson number/rule, readme-answers decision id, memory note) | source. Keep each field short. Who must be one of Claude, Codex/Root, Root helper (name), Kimi, Gemini, unknown.
- End with a short "Patterns" section (5-8 bullets) naming the recurring root causes (e.g. acting on unmeasured assumptions, hand-picked scopes, replaying instead of reusing evidence, working in a moving tree) and a one-line count summary per assistant.
- English only. No speculation: drop any raw item without a concrete source.`, { label: 'synthesize:ledger', phase: 'Synthesize' })
return { raw_count: all.length, ledger }