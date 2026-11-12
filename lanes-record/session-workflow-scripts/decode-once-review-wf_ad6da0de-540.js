export const meta = {
  name: 'decode-once-review',
  description: 'Independent three-lens review of the control-note decode-once fix (equivalence, forgery, tests)',
  phases: [
    { title: 'Review', detail: 'three independent lenses in parallel, read-only' },
    { title: 'Verify', detail: 'one skeptic re-checks every reported defect' },
  ],
}

const CTX = `
Repository worktree (read-only for you): C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-decode1, branch
claude/p5-stop-decode-once. Base 518926fcf (Root's PR158 head). Commits: 2849b6434 + 218e922e0 add
tests/unit/service/test_control_fallback_decode_once.py (RED on the base: decode made 129 canonical_bytes + 64
canonical_sha256 calls for 64 rows); 6db9c5a97 changes src/trader/sys/service/control_fallback_codec.py: decode now calls
_stored(line) (loads_strict + canonical_bytes(row) == line check) once per row and a new _stored_note() checks
seq/previous/action/actor/hash/payload type, then builds lead/opening/tail byte strings and takes the canonical payload
and hash body as slices of the verified line, instead of canonical_sha256(body) and _closed_note()'s
canonical_bytes(payload). Read the diff: GIT_OPTIONAL_LOCKS=0 git -C <worktree> diff 518926fcf..6db9c5a97 . Also read
src/trader_domain/canonical_json.py (canonical_bytes = json.dumps(_plain(v,0), sort_keys=True, separators=(",",":"),
ensure_ascii=True, allow_nan=False); loads_strict). Purpose: TRAIN7C measured on the router that the full decode inside
the STOP note's 500 ms deadline took 440-451 ms. Owner's constraint: NOTHING may be waived: every byte read, zero-tail
count, canonical stored-bytes check, seq, previous link, sha256 hash, closed-note action/actor/payload limits
(4096 bytes, no "live_authorized", at_utc_ns int >= 0), head checks, five fsyncs, 500 ms deadline.
Rules: read-only. Do not edit/commit/push; no Docker, ssh, router, linux_gate.py, sync_state.py. You MAY run local
Python to test claims: C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I -c "import sys; sys.path[:0]=['src','.']; ..."
from inside the worktree (the venv's installed trader package is a DIFFERENT checkout, so always prepend src). Never
open credential/.env files or .claude/settings.local.json.
Report only real defects with a concrete failing input (bytes/row) or a concrete missing check; no style nits.
`

const FINDINGS = {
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
          failing_input: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'title', 'evidence', 'failing_input', 'fix'],
      },
    },
    checked: { type: 'string' },
  },
  required: ['verdict', 'findings', 'checked'],
}

const LENSES = [
  { key: 'equivalence', prompt: `Lens: EXACT EQUIVALENCE. Prove or refute that the new decode returns the same result and raises
the same exception type and message as the frozen original (_original_decode in the test file, identical to the base
decode) for EVERY possible (anchor, data) input. Consider: payload slice boundaries when payload JSON contains the
substrings '"payload":', ',"previous":', '"seq":', escaped quotes, unicode escapes, nested objects with those keys; the
MAX_NESTING depth difference between canonical_bytes(payload) at depth 0 and the payload at depth 1 inside the row;
dict vs Mapping (type(payload) is dict vs isinstance Mapping); bool/int subclass cases for seq and at_utc_ns; check
ORDER differences that could change which exception is raised (all refusals should be SinkFailureError
CONTROL_FALLBACK_CHAIN in both, but a ValueError/CanonicalJsonError path must stay identical); empty lines; a line
without trailing newline at end; bytes.splitlines boundaries (\\r, \\r\\n). Write and run small Python checks.` },
  { key: 'forgery', prompt: `Lens: FORGERY / SOUNDNESS. Act as an attacker who can write arbitrary bytes into the note log
and head (non-root tampering that the chain is meant to detect). Try to construct a log the NEW decode ACCEPTS but the
ORIGINAL refuses (or with a different returned payload/rows), e.g. a hash computed over a body text that differs from
the canonical body the original would compute, a payload slice that differs from canonical_bytes(payload), a
"live_authorized" hidden from the raw-bytes check, an oversized payload passing the size check, an at_utc_ns that the
slice-based path misjudges. Run concrete attempts in Python against both functions (import _original_decode from the
test file by path). Report any acceptance difference as BLOCKER.` },
  { key: 'tests', prompt: `Lens: TEST QUALITY AND CAUSALITY. Judge tests/unit/service/test_control_fallback_decode_once.py:
is _original_decode truly a verbatim copy of the base decode (compare with git show 518926fcf:src/trader/sys/service/
control_fallback_codec.py)? Does the witness test fail on the base for the stated reason and pass after the fix? Do the
parity cases cover the refusal families and the slice edge cases, or are there important missing cases (name them
concretely)? Any flaky, slow, or environment-dependent test? Any test that would pass even if the new code were wrong
(vacuous)? Also check the change keeps encode_note/check_payload unchanged and that no other module imported the
removed names. Run the tests locally with src prepended.` },
]

phase('Review')
const reviews = await parallel(LENSES.map(l => () =>
  agent(`${CTX}\n${l.prompt}`, { label: `review:${l.key}`, phase: 'Review', schema: FINDINGS })))

const all = reviews.filter(Boolean).flatMap((r, i) => (r.findings || []).map(f => ({ lens: LENSES[i].key, ...f })))
log(`${all.length} finding(s) reported across ${reviews.filter(Boolean).length} lenses`)
if (!all.length) return { reviews, verified: [] }

phase('Verify')
const verified = await agent(`${CTX}
You are a skeptic. Re-check EACH reported finding below by reproducing it concretely (run Python with src prepended).
A finding is CONFIRMED only if you reproduce the failing input or the missing check yourself.
Findings (JSON): ${JSON.stringify(all)}`, {
  label: 'verify:findings', phase: 'Verify',
  schema: {
    type: 'object',
    properties: {
      results: {
        type: 'array',
        items: {
          type: 'object',
          properties: {
            title: { type: 'string' },
            confirmed: { type: 'boolean' },
            reproduction: { type: 'string' },
          },
          required: ['title', 'confirmed', 'reproduction'],
        },
      },
    },
    required: ['results'],
  },
})
return { reviews, verified }
