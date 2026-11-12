export const meta = {
  name: 'train7f-integration-review',
  description: 'Integrated delta review of merging current main (train 8) into the train 7e carrier',
  phases: [
    { title: 'Review', detail: 'conflict-resolution lens and cross-delta interaction lens, read-only' },
    { title: 'Verify', detail: 'one skeptic reproduces each reported defect' },
  ],
}

const CTX = `
Read-only review. Repository: canonical C:/Users/NSDAA/CRYPTO. Use ONLY git object reads from there:
GIT_OPTIONAL_LOCKS=0 git -C C:/Users/NSDAA/CRYPTO show <rev>:<path>, git diff <a> <b> -- <paths>, git log, git grep <rev>.
Do NOT run commands inside .claude/worktrees/* (focused gate legs are running there; the worktree must stay untouched).
No Docker, ssh, router, linux_gate.py, sync_state.py, edits, commits, pushes; never open credential/.env files.
You MAY run small local Python checks against extracted files in a temp directory under
C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/ (use
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I with sys.path set to an extracted tree if needed), but static reading is
usually enough.
Composition under review: d5187e901 (branch claude/train-20261109a) = ordinary merge of origin/main 753351c5a into the
train 7e carrier 2ea3da335. Merge base 9789d355e8c3. Main's non-doc delta since the base (train 8 PR161 and later):
signing.py, admin/ctl/virtual_account.py, store/connection.py, store/runtime.py, store/writer_thread.py,
sys/control/actions.py, sys/service/admin_composition.py, sys/venues/registry.py, sys/venues/start.py and 16 test files.
The train 7e carrier delta since the base is large (PR48 group, PR136, PR142, PR158, PR124, PR68, proc-nlink fix,
decode-once fix, serial runner). Two textual conflicts were resolved: src/trader/store/runtime.py (import block; git
rerere reused an earlier resolution: TYPE_CHECKING now imports Callable and Iterator together) and
src/trader/sys/service/admin_composition.py (import block: main's expanded admin api import plus the carrier's Settings
import). The full gate on 2ea3da335 was GREEN; the new composition is not yet gated.
Report ONLY real defects: a concrete semantic conflict (both sides changed behaviour that now interacts wrongly), a lost
change from either side, a broken invariant, a pin/hash literal that no longer matches, or a test that will now fail.
Give file, symbol, evidence and the failing scenario. No style notes.
`
const FIND = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['NO_DEFECT', 'DEFECTS'] },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['BLOCKER', 'MAJOR', 'MINOR'] },
          title: { type: 'string' },
          evidence: { type: 'string' },
          failing_scenario: { type: 'string' },
        },
        required: ['severity', 'title', 'evidence', 'failing_scenario'],
      },
    },
    checked: { type: 'string' },
  },
  required: ['verdict', 'findings', 'checked'],
}

phase('Review')
const lenses = [
  { key: 'conflicts', prompt: `Lens: CONFLICT RESOLUTIONS AND LOST CHANGES. For each of the 25 main-delta files, prove that
d5187e901 contains main's change AND the carrier's change (compare git diff 9789d355e8c3 753351c5a -- f, git diff
9789d355e8c3 2ea3da335 -- f, and the result at d5187e901). Scrutinise the two resolved files line by line
(store/runtime.py, sys/service/admin_composition.py): every symbol used in the merged body is imported, no import is
unused, no carrier logic or main logic was dropped, and the rerere-reused resolution fits THIS merge. Also check
pin/sha literals in tests that name any of these 25 files (e.g. tests/architecture/test_exec_static.py pins signing.py,
hardening manifests, MANIFEST.toml rows) still match the merged bytes.` },
  { key: 'interactions', prompt: `Lens: CROSS-DELTA SEMANTIC INTERACTIONS. Find places where main's train-8 changes (store
connection/runtime/writer_thread startup loan and configuration generation; admin_composition controls; registry/start
staged venues; signing; virtual_account; control actions) interact with carrier changes (PR48/PR136/PR142/PR158/PR124
etc.) in files that merged WITHOUT a textual conflict: callers whose signatures changed on one side and are called with
the old shape from the other side, new required constructor args, renamed/removed functions still referenced, changed
return types, new invariants (e.g. writer-thread or Store runtime lifecycle) that carrier code violates. Use git grep at
d5187e901 for every symbol main changed or added, and check every carrier-side call site.` },
]
const reviews = await parallel(lenses.map(l => () =>
  agent(`${CTX}\n${l.prompt}`, { label: `review:${l.key}`, phase: 'Review', schema: FIND })))
const all = reviews.filter(Boolean).flatMap((r, i) => (r.findings || []).map(f => ({ lens: lenses[i].key, ...f })))
log(`${all.length} finding(s) reported`)
if (!all.length) return { reviews, verified: null }

phase('Verify')
const verified = await agent(`${CTX}
Skeptic: re-check each reported finding by reproducing it concretely from git objects at d5187e901 (and a local Python
check if needed). CONFIRMED only if you reproduce it yourself.
Findings: ${JSON.stringify(all)}`, {
  label: 'verify', phase: 'Verify',
  schema: {
    type: 'object',
    properties: {
      results: {
        type: 'array',
        items: {
          type: 'object',
          properties: { title: { type: 'string' }, confirmed: { type: 'boolean' }, reproduction: { type: 'string' } },
          required: ['title', 'confirmed', 'reproduction'],
        },
      },
    },
    required: ['results'],
  },
})
return { reviews, verified }
