export const meta = {
  name: 'native-precondition-census-design',
  description: 'Design the released linux_gate native precondition census (lesson 75), then one adversarial review',
  phases: [
    { title: 'Design', detail: 'one designer reads the released nodes and writes the concrete census fields and source delta' },
    { title: 'Critique', detail: 'one adversarial reviewer of the design' },
  ],
}
const W = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const B = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
const OUT = B + '/CLAUDE_NATIVE_PRECONDITION_CENSUS_DESIGN.json'
const DESIGN_SCHEMA = { type: 'object', properties: {
  written_path: { type: 'string' }, sha256: { type: 'string' },
  sites: { type: 'array', items: { type: 'object', properties: {
    site: { type: 'string' }, function_and_line: { type: 'string' }, before_effect: { type: 'string' },
    census_fields: { type: 'array', items: { type: 'string' } }, source: { type: 'string' },
    refusal_words: { type: 'array', items: { type: 'string' } }, why: { type: 'string' } },
    required: ['site', 'function_and_line', 'before_effect', 'census_fields', 'source', 'refusal_words', 'why'] } },
  unchanged_semantics: { type: 'string' }, tests: { type: 'array', items: { type: 'string' } },
  open_questions_for_root: { type: 'array', items: { type: 'string' } } },
  required: ['written_path', 'sha256', 'sites', 'unchanged_semantics', 'tests', 'open_questions_for_root'] }
const CRIT_SCHEMA = { type: 'object', properties: {
  verdict: { type: 'string', enum: ['SOUND', 'NEEDS_CHANGES'] },
  findings: { type: 'array', items: { type: 'object', properties: {
    severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, claim: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } },
    required: ['severity', 'claim', 'evidence', 'fix'] } } },
  required: ['verdict', 'findings'] }
phase('Design')
const design = await agent(`DESIGN ONLY, no source edits, no commits, no Docker/ssh/router/pytest. Repository (read with cat/grep/sed or GIT_OPTIONAL_LOCKS=0 git show): ${W} at claude/p6-si9-init 8e96edfe4.

TASK: the "native precondition census" that Root released to Claude on 2026-11-09 (docs/HANDOFF.md line starting 'ANSWER 2026-11-09 16:10 UTC TO CLAUDE: FULL16:00', read it whole). Root's exact scope: "purpose-specific read-only public metadata in target_command/target_answer_problems/check_target BEFORE copy, router_role_main/_router_role_run BEFORE remote mkrun, and control startup BEFORE protected-prefix creation; closed literal targets/current source binding, no arbitrary command/path probe, no private data reads, unchanged successful control/CLEAN/fence semantics. Publish concrete census fields/source delta for review". The rule it implements is AGENTS.md lesson 75 (read it). The incident it prevents: ${B}/ROOT_D856_ACTUAL_ADV12_RESULT.json and ${B}/CLAUDE_SI9_ADV12_FAILURE_PROPOSALS.json (an oracle assumed, unmeasured, that DAC-capped Root could search /data on trader-test; EACCES was correctly refused; a foreign layout + marker were retained and blocked .3 until a governed retirement). Also read the retirement census code in scripts/linux_gate.py (router-role-retire, phase census: it already reads /data public metadata, ACLs and root groups; reuse its readers and word vocabulary rather than inventing new ones) and the router target code: RouterTarget/ROUTER_TEST_TARGETS/check_target/target_command/target_answer_problems, router_role_main/_router_role_run, and in scripts/linux_si9_root_control.py the control startup up to the protected-prefix creation and the existing uncapped ROOT_UNCAPPED cofactor lines of the adv12 case (do not duplicate those; the census is generic, per run, before any effect).

PRODUCE a concrete design: for each of the three sites, the exact function and line where the census runs, the effect it must precede, each census field (name, exact source: which literal path/proc file/syscall, read-only public metadata only, e.g. lstat owner/uid/gid/mode, ACL xattr PRESENT/ABSENT, /proc/self/status CapEff/CapBnd words, /proc/self/mountinfo bytes digest + selected closed mount points, uid/gid/groups, free blocks of the run parent, presence of retained run/nonce markers or foreign layouts under the closed test-run prefixes, running container identity), the closed refusal words (an unreadable precondition is a word such as EACCES/REFUSED, never ABSENT/OK), how the census output binds to the current source (head/tree/program sha) and lands in the run evidence, what is refused before effects (e.g. a retained foreign marker, an unmeasured precondition a control declares it needs), and how each control declares the preconditions it relies on (a closed per-case list in the source, checked against the census before its first effect). Keep it minimal: no new framework, no arbitrary path or command, no private data/key bytes, successful runs keep identical semantics and outputs except the added census record. Include the exact source delta (functions to add/change, signatures), the size bound of the census record, and the tests (host DATA tests with fakes like the existing router tests; each refusal path with a no-contact/no-effect assertion; a positive control). List open questions for Root.

WRITE the design as one JSON file to ${OUT} with Python (encoding utf-8, newline \\n) and report its sha256; then return the structured summary.`, { label: 'design:precondition-census', phase: 'Design', schema: DESIGN_SCHEMA })
if (!design) return { design: null }
phase('Critique')
const critique = await agent(`Adversarial reviewer, READ ONLY (cat/grep/git show in ${W} at 8e96edfe4; no edits, Docker, ssh, router or pytest). Read the design ${OUT} (sha256 ${design.sha256}), AGENTS.md lesson 75, Root's release (docs/HANDOFF.md line starting 'ANSWER 2026-11-09 16:10 UTC TO CLAUDE: FULL16:00') and the code it changes (scripts/linux_gate.py router target/role/retire code, scripts/linux_si9_root_control.py control startup). Try to REFUTE it. Concrete defects only, with file:line evidence: a census read that is not public metadata or could read private data/key bytes; an arbitrary path/command; a refusal word that can be read as absence/OK; a census that runs after the effect it must precede; successful control/CLEAN/fence semantics or outputs changed beyond the added record; a precondition the d856 incident needed that the design still leaves unmeasured; a record that is unbounded; source binding that a stale or foreign source could satisfy; reuse of existing retirement-census readers ignored in favour of a duplicate; tests that would pass without the change. Mark blocking only for real defects, with a concrete fix each.`, { label: 'critique:precondition-census', phase: 'Critique', schema: CRIT_SCHEMA })
return { design, critique }
