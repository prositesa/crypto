export const meta = {
  name: 'stop-remedy-adversarial-check',
  description: 'Two independent skeptics test the STOP 500 ms remedy: hunt a non-waiver code fix; refute the router-only proposal',
  phases: [
    { title: 'Check', detail: 'product-remedy hunter and governance skeptic in parallel' },
  ],
}

const EVIDENCE = `
Context (Windows laptop, canonical repo C:/Users/NSDAA/CRYPTO; source under review is the worktree
C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-train7c at commit bc3d37391; read files there; Git Bash shell; prefix git
commands with GIT_OPTIONAL_LOCKS=0). READ-ONLY: do not edit, create, commit or push anything; no Docker, ssh, router,
linux_gate.py runs, sync_state.py; never open credential/.env files or .claude/settings.local.json.

Measured facts:
- Full gate TRAIN7C on bc3d37391 failed ONE test in leg B only:
  tests/unit/service/test_control_runtime.py::test_real_system_clock_default_16mib_prefix_and_stop_observation
  (SystemClock, default 16 MiB prefix with 2048 rows, product timeout exec.journal.db_timeout_ms=500): the STOP
  ControlFallback.note took 977 ms -> CONTROL_FALLBACK_HELD. Leg A passed it 45 s later (152 ms). Six earlier gate
  records of the test: 132-252 ms.
- Diagnostic (calls the original test unchanged, times each real fsync, read+decode and the refusing check inside
  note()): idle Docker 12/12 PASS, note 95-181 ms = read+decode 68-92 ms + five fsyncs 4-29 ms each. Under a
  concurrent leg A (as in the gate): 39/40 PASS, single fsyncs up to 182 ms, read+decode up to 162 ms; iteration 8
  failed exactly like the gate: the FIRST fsync (poison of .control-notes.head) alone took 1050 ms -> _sync deadline
  check CONTROL_FSYNC_LATE at 1161 ms -> CONTROL_FALLBACK_HELD.
- The test owner (Root/Codex) released the cause+repair to Claude ONLY inside src/trader/sys/service/control_fallback.py,
  control_fallback_files.py, control_fallback_codec.py and the owned real-clock tests, with: NO timeout, history,
  deadline, scan, bytes, FSYNC, custody or guard waiver, no guessed load fix, no rerun-a-red-away.
Key files: src/trader/sys/service/control_fallback*.py, tests/unit/service/test_control_runtime.py (test at line 866),
scripts/linux_gate.py (ROUTER_ONLY_REASON ~line 476, ROUTER_ONLY_TESTS, on_router_target, allowsets),
tests/unit/scaffold/test_linux_gate.py (~line 1121 guard), tests/safebox/gate/test_si5c_system.py,
docs/spec/readme-answers.md (2026-10-31 "SafeBox latency acceptance runs on the router only"; 2026-11-06 "read paths are
tested with a real clock at production-sized data"; "Tests on the router itself, never emulated"), AGENTS.md,
docs/spec/RULES-PRECEDENCE.md, docs/HANDOFF.md.
`

const HUNTER = {
  type: 'object',
  properties: {
    nonwaiver_code_remedy_exists: { type: 'boolean' },
    candidates: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          change: { type: 'string' },
          would_pass_a_single_1050ms_fsync: { type: 'boolean' },
          waives_what: { type: 'string' },
          verdict: { type: 'string' },
        },
        required: ['change', 'would_pass_a_single_1050ms_fsync', 'waives_what', 'verdict'],
      },
    },
    other_observations: { type: 'string' },
  },
  required: ['nonwaiver_code_remedy_exists', 'candidates', 'other_observations'],
}

const SKEPTIC = {
  type: 'object',
  properties: {
    proposal_allowed_by_existing_decisions: { type: 'string', enum: ['YES', 'NO', 'NEEDS_NEW_DECISION'] },
    supporting_decisions: { type: 'array', items: { type: 'string' } },
    conflicting_decisions: { type: 'array', items: { type: 'string' } },
    who_must_approve: { type: 'string' },
    files_to_change: { type: 'array', items: { type: 'string' } },
    router_runs_execute_this_test: { type: 'string' },
    coverage_holes_or_risks: { type: 'string' },
    better_alternative: { type: 'string' },
  },
  required: ['proposal_allowed_by_existing_decisions', 'supporting_decisions', 'conflicting_decisions',
    'who_must_approve', 'files_to_change', 'router_runs_execute_this_test', 'coverage_holes_or_risks',
    'better_alternative'],
}

phase('Check')
const [hunter, skeptic] = await parallel([
  () => agent(`${EVIDENCE}
Your job: try hard to FIND a change inside the three control_fallback*.py files that would make the STOP note succeed
within its 500 ms deadline even when ONE fsync takes ~1050 ms, WITHOUT any of the forbidden waivers (deadline start
moved after the read, any fsync removed/replaced by fdatasync/no-op, the full custody read+decode skipped or reduced,
bytes/history/scan reduced, guard or failure latch weakened, timeout changed). Read the code path in full
(ControlFallback.note -> ControlFiles.start/read/poison/append/_anchor/_sync, decode in the codec). For each candidate
you consider (including parallelising, reordering, pre-poisoning, splitting deadlines per fsync, etc.) state whether it
would pass a single 1050 ms fsync and exactly what it waives. Also say whether any of the five fsyncs is genuinely
redundant for durability (report it, but it still counts as an FSYNC waiver under the release). Be rigorous: default to
"no remedy" unless you have a concrete change that waives nothing.`, { label: 'hunter:code-remedy', phase: 'Check', schema: HUNTER }),
  () => agent(`${EVIDENCE}
Proposal under test (by Claude): keep the 500 ms deadline and every fsync unchanged, and judge this ONE real-clock node
only in router runs on trader-test (where the gate allows no skip, so failing or skipped there is RED), skipping it on
the laptop's Docker legs A/B with its own exact reason in the gate's strict allowset, exactly like the SI5 latency
acceptance precedent (2026-10-31). Your job: try hard to REFUTE it. Check the decision record, AGENTS.md rules (never
weaken assertions, never relabel RED, test-on-router rules, the 2026-11-06 real-clock production-sized read-path rule),
RULES-PRECEDENCE, and the gate code/guard design: is the SI5 allowset deliberately limited to that one node by a
decision that forbids extension? Who must approve an extension (test owner Root, the gate owner, the user)? Which exact
files must change? Do router runs (router-gate / router-pytest full legs) actually execute this test, so it is still
judged somewhere authoritative, or would it silently lose coverage? Is there a better alternative that keeps the laptop
gate meaningful (e.g., a serialized real-clock phase, an fsync-latency precondition probe that is not a waiver)?
Default to refuting if a rule is ambiguous.`, { label: 'skeptic:router-only', phase: 'Check', schema: SKEPTIC }),
])
return { hunter, skeptic }
