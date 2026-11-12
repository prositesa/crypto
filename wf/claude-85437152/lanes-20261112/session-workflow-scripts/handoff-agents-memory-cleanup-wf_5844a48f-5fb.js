export const meta = {
  name: 'handoff-agents-memory-cleanup',
  description: 'Audit HANDOFF, AGENTS.md and shared memory for dead or stale entries, then adversarially verify each removal',
  phases: [
    { title: 'Audit', detail: 'one auditor per HANDOFF chunk, AGENTS.md and memory' },
    { title: 'Verify', detail: 'independent skeptic per audit checks every proposed removal' },
  ],
}

const D = 'C:/Users/NSDAA/AppData/Local/Temp/c85/cleanup'
const REPO = 'C:/Users/NSDAA/CRYPTO'
const MEM = 'C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory'
const GH = '"/c/Program Files/GitHub CLI/gh.exe"'

const CONTEXT = `
CONTEXT (today 2026-11-07). Project repo: ${REPO} (canonical checkout; origin/main = 7fa212b6c, refs already fetched: do NOT run git fetch, pull, commit, push, checkout or any write; read-only git and gh only).
Snapshot of docs/HANDOFF.md at origin/main: ${D}/HANDOFF.md. PR facts from GitHub (fresh): ${D}/prs_open.json (43 open), ${D}/prs_merged.json (merged, with mergedAt/mergeCommit), ${D}/prs_closed.json (closed incl. merged). gh is ${GH} --repo prositesa/crypto. Decision record: git -C ${REPO} show origin/main:docs/spec/readme-answers.md (1704 lines; grep it, do not read it whole).
Assistants: "Claude 85437152" (Claude); "Codex 01a187fc", also written Root / ROOT01a187fc / Root01a187fc (Codex); "Kimi Code".
Current truth established this week (verified by Claude): Claude 85437152 is ACTIVE again on Phase 5 items the user moved to him on 2026-11-05/06: DB_WRITE_FAILED class (REPAIRED, PR139 merged in train 4, train-4 full gate GREEN first run); integration trains of Codex's PRs (trains 1, 3 and 4 VERIFIED MERGED; train 5 = PR92, 94, 101, 95, 127, 130, 100, 103 is gating now (full gate TRAIN5R-dc3e7f6ee running, router GREEN) and needs Codex's MERGE ACK; train 6 = PR104, 105, 107, 108 waits for Codex's fixes); B2 (PR137, carrying Codex PR102) and B3 (PR138) merged; H1-H5 hardening merged; MV21, MV23, MV24 taken from Codex 2026-11-06 (branches claude/p5-mv21-registry, claude/p5-mv23-two-leg in progress). Codex owns the rest of Phase 5 and Phase 6 (then 7, 8). Phases 5 and 6 are NOT complete.
HANDOFF RULES (AGENTS.md section 4, user 2026-10-24 and 2026-10-31): HANDOFF says only what is true NOW. Replace superseded claims; remove finished, merged and historical entries (git keeps history). One current Now entry per subject and one work-board row per open task. Never upgrade a RED to GREEN, never invent facts, never drop a current blocker, current RED, pending user-only act, open dependency, or the exact next step of a live task.`

const RULES = `
CLASSIFY EACH ENTRY (list only DELETE and REPLACE; KEEP entries are not listed):
- DELETE when it is provably dead: (a) its subject PR is MERGED or CLOSED (check the json files / gh) and every remaining item it names is either done or tracked in another live entry (name that entry's line); (b) it is superseded by a newer entry or row about the same task (give that line number); (c) it is a "TO <assistant>" message whose request has been fulfilled, answered or superseded (show how); (d) it is a historical narrative of a decision that docs/spec/readme-answers.md already records and that adds no current instruction (show the readme-answers grep hit); (e) a duplicate of another live entry; (f) an empty/placeholder row.
- REPLACE when the entry is live but carries stale parts: give new_text keeping every CURRENT fact (status of the current source, source sha, saved evidence path, owner, remaining work, blockers, exact next step) and dropping superseded history (earlier runs on earlier sources, merged sub-items, old dated narration). Keep the original's format (bullet "- **title**" or table row "| a | b | c |" with the same column count). For entries owned by Codex or Kimi, REPLACE only to remove parts provably false now (say which) and keep their remaining words verbatim.
- If uncertain, do not list it (KEEP). You may add a KEEP_FLAG op (no new_text) for something suspicious you could not prove.
Evidence must be concrete: PR number + state from json, a sha + "git merge-base --is-ancestor <sha> origin/main" result, or a line number of the superseding entry. Never classify by age alone: an old entry about a still-open task stays.`

const OP_SCHEMA = {
  type: 'object',
  properties: {
    ops: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          target: { type: 'string', description: 'HANDOFF, AGENTS, or MEMORY:<filename>' },
          start_line: { type: 'integer' },
          end_line: { type: 'integer' },
          sha: { type: 'string', description: 'for HANDOFF: the entry sha from the chunk file; else empty' },
          action: { type: 'string', enum: ['DELETE', 'REPLACE', 'KEEP_FLAG', 'REWRITE_FILE', 'DELETE_FILE'] },
          new_text: { type: 'string' },
          owner: { type: 'string' },
          reason: { type: 'string' },
          evidence: { type: 'string' },
        },
        required: ['target', 'start_line', 'end_line', 'action', 'reason', 'evidence'],
      },
    },
    notes: { type: 'string', description: 'anything the cleanup coordinator must know (cross-chunk dependencies, sections to regenerate)' },
  },
  required: ['ops', 'notes'],
}

const VERDICT_SCHEMA = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          target: { type: 'string' },
          start_line: { type: 'integer' },
          approved: { type: 'boolean' },
          corrected_new_text: { type: 'string', description: 'only if the REPLACE/REWRITE text must be corrected; else empty' },
          reason: { type: 'string' },
        },
        required: ['target', 'start_line', 'approved', 'reason'],
      },
    },
    missed: { type: 'array', items: { type: 'string' }, description: 'dead entries the auditor missed (line + evidence)' },
  },
  required: ['verdicts', 'missed'],
}

const handoffItems = [0, 1, 2, 3, 4, 5, 6].map(k => ({
  key: `handoff-${k}`,
  prompt: `${CONTEXT}
TASK: audit HANDOFF chunk ${k}: ${D}/chunk_${k}.json (a JSON list of {line, section, sha, text}; each text is one full HANDOFF line, i.e. one entry). Blank lines are handled elsewhere; ignore them.
${k === 0 ? 'This chunk holds the Arabic user summary and Closed phases and the first Now entries. The Arabic summary will be rewritten by the coordinator; for its bullets just mark each stale one DELETE with evidence (do not write a new summary).' : ''}
${k === 6 ? 'This chunk holds the sections "Open pull requests (GitHub, 2026-10-31)", "FV rows", "Laptop bootstrap", "Closing the access" and "Checks in a cloud session". For the Open pull requests table: compare with prs_open.json and REPLACE/DELETE rows that are wrong now (merged/closed PRs out; open PRs missing from the table go in notes with owner + one-line purpose). FV rows and the other sections: only remove statements provably obsolete.' : ''}
For every entry, verify its subject against the PR json files, git ancestry and other HANDOFF entries (the full snapshot is ${D}/HANDOFF.md; grep it for the same PR/task to find superseding entries).
${RULES}
For HANDOFF ops: target "HANDOFF", start_line = end_line = the entry's line, sha = the entry's sha from the chunk file.`,
}))

const agentsItem = {
  key: 'agents-md',
  prompt: `${CONTEXT}
TASK: audit AGENTS.md (snapshot ${D}/AGENTS.md, same as origin/main) and CLAUDE.md (git show origin/main:CLAUDE.md) for statements that are no longer true: ownership text in section 2 (check the latest ownership decisions in readme-answers, grep for 2026-11 dates and words like owner, takes, Claude, Codex, Phase), stale PR/branch references, router facts contradicted by newer HANDOFF/readme-answers, duplicated or superseded bullets. AGENTS.md is the rule file: change only statements provably outdated, with the readme-answers or HANDOFF line that proves it; never remove a still-valid rule; keep wording style (English, wrapped near 100 columns).
${RULES}
For ops: target "AGENTS" (or "CLAUDE"), start_line/end_line = the exact 1-based line range in the snapshot, new_text = the full replacement for that range (for REPLACE), sha empty.`,
}

const memoryItem = {
  key: 'memory',
  prompt: `${CONTEXT}
TASK: audit the shared assistant memory in ${MEM}: MEMORY.md (the index loaded every session) and every note it lists. Two notes are huge dated status logs: project_ai-trader-desktop.md (499 KB, 9607 lines; sections: frontmatter+intro lines 1-113, then undated text to 2533, then "Current R10 paused checkpoint", "Latest verified state ... 2026-10-19", "Previous verified receipt", "Index status log (moved 2026-10-22)") and project_pr-workflow.md (138 KB; dated checkpoints). Current status lives in docs/HANDOFF.md, rules in AGENTS.md, decisions in readme-answers; the memory rules say dated memory status is historical when HANDOFF is newer. The coordinator archives the old files in full before writing, so nothing is lost.
Do: (1) for each note decide KEEP / REWRITE_FILE / DELETE_FILE. For a REWRITE_FILE, write the proposed complete new file to ${D}/memory_new/<filename> (create the folder; this is the ONLY place you may write) keeping the frontmatter format (--- name / description / metadata: type ... ---) and only durable, still-true facts that are NOT already in AGENTS.md, readme-answers or HANDOFF (project purpose, non-obvious working preferences, references); aim under 6 KB for each of the two big notes. Do not read the whole 500 KB file: read its first ~300 lines and grep the rest for durable rules (e.g. lines with "user", "always", "never", "rule", "prefers"). (2) MEMORY.md: write the proposed new index to ${D}/memory_new/MEMORY.md: one line per kept note, drop the stale ownership/history lines (e.g. "HISTORICAL 2026-10-29 owners", "2026-10-31 latest ownership", the index note about the moved status log, the Kimi line if it duplicates AGENTS.md), keep the user-feedback pointers that are still valid. (3) Check each small feedback/reference note is still true (e.g. paths it names exist); stale ones REWRITE_FILE or DELETE_FILE.
${RULES}
For ops: target "MEMORY:<filename>", start_line 0, end_line 0, action REWRITE_FILE (new_text = "${D}/memory_new/<filename>") or DELETE_FILE, sha empty.`,
}

const items = [...handoffItems, agentsItem, memoryItem]

const results = await pipeline(
  items,
  it => agent(it.prompt, { label: `audit:${it.key}`, phase: 'Audit', schema: OP_SCHEMA }),
  (audit, it) => {
    if (!audit) return null
    const proposals = audit.ops.filter(o => o.action !== 'KEEP_FLAG')
    if (!proposals.length) return { key: it.key, audit, verify: { verdicts: [], missed: [] } }
    return agent(`${CONTEXT}
You are an independent SKEPTIC. Another agent proposed removing or rewriting entries (${it.key}). Your job is to REFUTE each proposal if it would remove anything still live or lose a current fact. For each op independently re-check the evidence yourself (PR state in the json files or gh, git ancestry, the superseding line really covers the same task and is newer, the "TO X" request really was fulfilled, the REPLACE/REWRITE text keeps every current status/sha/evidence path/blocker/next step and adds nothing invented, Codex/Kimi wording kept except provably false parts). Default to approved=false when uncertain. If a REPLACE is right in spirit but drops or distorts a current fact, set approved=true and give corrected_new_text. For memory REWRITE_FILE ops, read the proposed file named in new_text and check it against the original note and the rules. Also list dead entries the auditor missed (line + evidence) in "missed".
Source material: ${it.key.startsWith('handoff') ? D + '/chunk_' + it.key.split('-')[1] + '.json and ' + D + '/HANDOFF.md' : it.key === 'agents-md' ? D + '/AGENTS.md' : MEM}.
PROPOSALS (JSON):
${JSON.stringify(proposals, null, 1)}`, { label: `verify:${it.key}`, phase: 'Verify', schema: VERDICT_SCHEMA })
      .then(v => ({ key: it.key, audit, verify: v }))
  },
)

return results.filter(Boolean)
