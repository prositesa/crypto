export const meta = {
  name: 'p5-h5-mutation-round',
  description: 'P5 H5: in-suite mutation harness, per-area catalogues and survivor-killing tests, assembly, one review, fixes',
  phases: [
    { title: 'Harness', detail: 'tests/hardening/h5 subprocess mutation runner with strict kill rules' },
    { title: 'Areas', detail: 'catalogue rows + NEW faults for UNKNOWN slots + survivor tests, per area' },
    { title: 'Assemble', detail: 'merge areas, H5 table, legs A/B' },
    { title: 'Review', detail: 'one independent review' },
    { title: 'Fix', detail: 'apply upheld findings' },
  ],
}
const ROOT = 'C:/Users/NSDAA/CRYPTO'
const SCR = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/h5'
const INV = SCR + '/inventory.json'
const CRIT = 'C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/tasks/wutb52nm2.output'
const BASE = '4bdc6ba4b'
const BR = 'claude/p5-h5-mutation-round'
const RULES = `
Rules (AGENTS.md applies):
- Work in YOUR isolated worktree. git fetch origin. Never 'git checkout <branch>' by a name another worktree may hold; use detached checkouts and publish with 'git push origin HEAD:refs/heads/<branch>' (fast-forward only; never force/rebase/reset).
- Tests only: you add files under tests/hardening/h5/ (and the H5 table under .cache/hardening/h5/ in ${ROOT}, which is git-ignored, written with UTF-8). Never edit product source, never edit existing tests outside tests/hardening/h5/. If a survivor can only be killed by changing an existing test file, add the killing test in tests/hardening/h5/ instead.
- Never weaken anything; never use the parametrize name 'request'; UTF-8 explicit.
- Docker only: C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A -- <paths> (and --leg B for final selections). At most 3 runs per agent. Logs only under ${SCR}/runs/<unique>.log (mkdir -p). Never the full 'gate' or the router.
- Static: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m ruff check/format --check (--no-cache if needed); mypy --strict with MYPYPATH="<worktree>/src;<worktree>" (--cache-dir=nul if needed).
- Commit messages end with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- No secrets.`
const KILL = `Kill rules (PLAN.md ~1179, applied to every row): a valid GREEN baseline of the designated killing test(s) on unmutated code, run before and after the mutant; an exact, complete mutation (anchor occurs exactly once in the named target, replacement applied, an applied-marker proves it); kill credit ONLY if the designated test fails in its CALL phase with AssertionError, pytest.fail.Exception or 'DID NOT RAISE'; syntax/import/collection/setup/type/timeout/unexpected-runtime/INFRA failures and no-ops get ZERO credit and are reported as such; the source on disk is never modified (byte-exact by construction).`

const RES = { type: 'object', properties: {
  status: { type: 'string', enum: ['DONE', 'PARTIAL', 'BLOCKED'] }, branch: { type: 'string' }, head: { type: 'string' },
  summary: { type: 'string' }, rows: { type: 'object', description: 'counts: killed, survivor_fixed, survivor_open, unknown_kept, new_faults, zero_credit' },
  legs: { type: 'string' }, open: { type: 'string' } }, required: ['status', 'head', 'summary', 'legs'] }

phase('Harness')
const h = await agent(`Build the Phase 5 H5 in-suite mutation harness. In your isolated worktree: git fetch origin; git checkout --detach origin/claude/train-20261106c (= ${BASE}: main + H1-H4 + SI5 + H3 + Recon + SI8). Create files ONLY under tests/hardening/h5/.
Design (implement exactly, keep it small and strict):
1. tests/hardening/h5/catalogue.py: a typed, frozen catalogue loader for JSON fragments tests/hardening/h5/rows/*.json. Row fields: id (e.g. M5-07, F-03, GATE-SI5-08, NEW-M5-12-CF01, E12R-P06), group, fault (one line), module (dotted import name of the target), anchor (exact text, must occur exactly once in that module's source), replacement, killing (list of pytest node ids), kind ('RUN' = this harness runs it; 'IN_SUITE' = an existing tests/hardening mutation test already applies and kills it, give that node in 'killing' and no anchor; 'UNKNOWN' = no payload retained, reason in 'note', never run). Validation refuses duplicates and malformed rows.
2. tests/hardening/h5/plugin.py: a pytest plugin loaded only in the CHILD process (-p tests.hardening.h5.plugin) that, when env H5_ROW names a row, installs an import hook (importlib meta-path finder/loader) so the target module is compiled from its source with the anchor replaced (refuse unless count==1), and writes an applied-marker JSON (row id, module, source sha256, mutated sha256) to the path in env H5_MARK when the module is imported. It must not touch disk sources.
3. tests/hardening/h5/runner.py + test_mutation_round.py: parametrized over every RUN row: (a) baseline: subprocess 'python -m pytest -q -p no:cacheprovider --junitxml=<tmp> <killing nodes>' with no H5_ROW must pass; (b) mutant: same with H5_ROW and H5_MARK; require the marker (complete mutation) and classify from the junit XML: KILLED only if a designated node failed in its call phase with AssertionError / pytest.fail.Exception (Failed) / 'DID NOT RAISE'; otherwise fail the test with the classification (SURVIVED, ZERO_CREDIT:<setup|collection|import|timeout|other>); (c) baseline again GREEN. IN_SUITE rows: assert the node exists (AST) and is collected in this suite. UNKNOWN rows: assert they carry a note and no anchor. Give each subprocess a timeout and the same interpreter (sys.executable). Children inherit the environment the gate sets (they run inside the same container leg).
4. Seed rows/ with 4 rows proving the harness: one real KILLED row (pick an existing well-known mutation from the inventory with a designated in-tree test, e.g. M5-07 dispatch key UNIQUE dropped if its anchor is unique, verify), one IN_SUITE row (e.g. H1-M01), one UNKNOWN row, and a self-test file test_harness_self.py proving: a bad anchor (0 or 2 occurrences) is refused, a no-op replacement is ZERO_CREDIT/not KILLED, a mutant that breaks import is ZERO_CREDIT, a mutant the test does not notice is SURVIVED (use a tiny fixture module/test under tests/hardening/h5/fixtures/ for the self-tests).
Inventory for context: ${INV} (325 rows) and critic corrections in ${CRIT} (result.crit).
${KILL}
${RULES}
Run leg A on tests/hardening/h5. Commit; publish the branch with: git push origin HEAD:refs/heads/${BR}. Report head.`, { label: 'harness', phase: 'Harness', schema: RES, isolation: 'worktree' })

if (!h || h.status === 'BLOCKED') return { harness: h }

const AREAS = [
  { key: 'exec', scope: 'execution engine/OMS/ids/models/journal (E1 NEW ids, E2 rows incl. its 8 NEW contract faults on the CURRENT source, E4/E5/E7/E8/E10/E11/E14/E15/E18/E19 rows), store (M5-07, M5-08 etc.), E14 review survivors R01,R02,R03,R04,R06,R07,R08,R10,R12,R15,R17 (from .cache/claude-85437152/r6/e14-review and e14/fix-round)' },
  { key: 'recon', scope: 'Recon/E3/E13 rows (M5-28..M5-55 area, M5-31/45/46/47 per E3 notes), E9/E8 user-stream and Binance adapter rows (M5-54 re-derived on src/trader/adapters/base/user_stream.py), E9R survivors U9,U10,S2,R4,R6,R7, MV17 review survivors M09,M20,M23 (.cache/claude-85437152/r6/mv17-review)' },
  { key: 'gate', scope: 'the safe-box gate mutations P5 H5 owns: every SI5 plan row and SI5 NEW component fault re-derived on the CURRENT gate source (the 9 stale SI5R receipts included), the H1-fix gate rows (D1/D2/G18/read params/two-stops re-placement); SI6-SI8 rows are recorded as INFORMATIVE owned by si-design HSI7 (do not run them here) except where the inventory already marks them in-suite' },
  { key: 'protect', scope: 'E12/E16/E17 rows and the E12 review survivors P02,P03,P04,P06,P08,P09,P11,G01,G03,S01,S02,S03,E01,E02 and E16 review L3 (.cache/claude-85437152/r6/e12-review, e16-review), F-01..F-07, and remaining OTHER rows' },
  { key: 'hsuites', scope: 'every H1-H4 mutation as IN_SUITE rows with their killing nodes (H1 16, H2 12, H3 M01..M25 plus the eight unlabelled test_write_paths.py mutants W01..W08 the critic listed, H4 12; H2-M03/H4-M09 at their re-anchored names), and every M5 id whose only proof is an H-suite mutant, with the exact node' },
]

phase('Areas')
const areas = await parallel(AREAS.map(a => () => agent(`H5 area '${a.key}'. In your isolated worktree: git fetch origin; git checkout --detach origin/${BR} (the harness, head ${h.head}). Read tests/hardening/h5/ (catalogue.py, plugin.py, runner.py, rows/) first.
Your rows: ${a.scope}. Take them from the inventory ${INV} with the critic's corrections (${CRIT}, result.crit: missing/wrong). For each row write a catalogue entry in tests/hardening/h5/rows/${a.key}.json (and only that rows file plus, for survivors, tests/hardening/h5/test_${a.key}_kills.py):
- Rows with a known fault: kind RUN with an exact anchor/replacement that reintroduces exactly the named fault on the CURRENT source (verify the anchor occurs once), and the designated killing test node(s) (plan/docstring-designated first; else the strongest real test of that behaviour; say which).
- UNKNOWN slots (M5 ids whose payload was never retained): keep a kind UNKNOWN row with the reason (never invent an old definition), AND add one explicitly NEW contract fault per such slot within that task's scope from .cache/p5-design/PLAN.md (id NEW-<slot>-CF01, fault cites the plan line it breaks, kind RUN), following the E1/E2 clarification precedent (NEW faults replace undocumented slots; never claimed equivalent). E1/E2: cite only the NEW adopted ids; their ROOT native release stays Codex's (note it).
- Run the harness on your rows with leg A (tests/hardening/h5/test_mutation_round.py -k <your ids> or a node selection). Every SURVIVED row: write a real killing test in tests/hardening/h5/test_${a.key}_kills.py exercising the real behaviour (not the mutant text), point the row's killing list at it, and rerun to show KILLED. ZERO_CREDIT rows: fix the anchor or the test selection until it is a real call-phase kill, or report why not.
${KILL}
${RULES}
Final: leg A then leg B on your rows. Commit on a detached HEAD and publish to branch ${BR}-${a.key} (git push origin HEAD:refs/heads/${BR}-${a.key}). Report counts and head.`, { label: `area:${a.key}`, phase: 'Areas', schema: RES, isolation: 'worktree' }).then(r => ({ key: a.key, ...r }))))

phase('Assemble')
const asm = await agent(`Assemble H5. In your isolated worktree: git fetch origin; git checkout --detach origin/${BR}; merge (ordinary --no-ff merges) each area branch that exists: ${AREAS.map(a => 'origin/' + BR + '-' + a.key).join(', ')}. They touch disjoint files (rows/<area>.json, test_<area>_kills.py); resolve any overlap carefully. Area reports: ${JSON.stringify(areas.filter(Boolean)).slice(0, 30000)}
Then: (1) a whole-catalogue validation (no duplicate ids; every M5-01..M5-94, F-01..F-07, every H1-H4 mutant, every SI5 gate row present exactly once; UNKNOWN rows each with their NEW companion); (2) write the H5 table to ${ROOT}/.cache/hardening/h5/H5-TABLE.md (UTF-8): one line per row: id | group | fault | kind | killing test id | result (KILLED / IN_SUITE / UNKNOWN+NEW / SURVIVED-open / ZERO_CREDIT-open), with counts, the '>= 25 new' H1-H4 count, open items and owners; (3) leg A then leg B on tests/hardening/h5 (exact summary lines). Commit, publish to ${BR} (fast-forward). Report head.
${KILL}
${RULES}`, { label: 'assemble', phase: 'Assemble', schema: RES, isolation: 'worktree' })

phase('Review')
const REV = { type: 'object', properties: { verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
  findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, required_fix: { type: 'string' } }, required: ['severity', 'problem', 'required_fix'] } }, notes: { type: 'string' } }, required: ['verdict', 'findings'] }
const rev = await agent(`Independent non-author review (read-only: no edits, commits, pushes; you may run ONE Docker leg A of tests/hardening/h5 from a detached worktree of origin/${BR} you create and remove) of the P5 H5 mutation round on branch ${BR} (head ${asm ? asm.head : '?'}), table ${ROOT}/.cache/hardening/h5/H5-TABLE.md. Assemble report: ${JSON.stringify(asm)}.
Check: the harness really enforces the kill rules (complete mutation proven by marker, call-phase assertion only, zero credit for setup/collection/import/timeout/no-op, before/after GREEN baseline, no disk change); anchors reintroduce exactly the named fault; killing nodes are designated/strong; survivor-killing tests test real behaviour; NEW faults are within task scope, cite the plan and are never claimed equivalent to UNKNOWN old ids; E1/E2 handled per the clarifications; completeness (all M5/F/H1-H4/SI5 rows once); nothing outside tests/hardening/h5 changed; the table is honest. ${KILL}`, { label: 'review', phase: 'Review', schema: REV })

phase('Fix')
let fix = null
if (rev && rev.findings && rev.findings.length) {
  fix = await agent(`Apply this independent review to the H5 mutation round on ${BR}. In your isolated worktree: git fetch origin; git checkout --detach origin/${BR}. Review: ${JSON.stringify(rev)}. Fix every real finding; explain any you judge wrong with evidence. Update the H5 table. Leg A then leg B on tests/hardening/h5. Commit; publish to ${BR} (fast-forward). Report head.
${KILL}
${RULES}`, { label: 'fix', phase: 'Fix', schema: RES, isolation: 'worktree' })
}
return { harness: h, areas, assemble: asm, review: rev, fix }
