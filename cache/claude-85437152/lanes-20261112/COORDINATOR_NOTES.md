# Claude coordinator notes (current, overwritten as things change)

Updated 2026-11-12 19:26 UTC. Record only, not a handover (NO-HANDOVER-NOW-20261112).

## In flight
- PRIMARY S0 DONE (Root Q6 release 19:03 UTC): claude/p5-primary-receiver = 3fa4d014b (merges of exact 04e44aca2,
  bee85fd0c, 471a58ea9; docs conflicts kept both sides; union 5477beb7 applied as written, paper_risk hunks offset +5).
  Pre-gate GREEN static vs 04e (35 files, 91 affected paths). Frozen W .claude/worktrees/c85-prim-s0f; working W
  .claude/worktrees/c85-prim-s0 (local branch c85/prim-s0).
- Stage-1 failures MEASURED (DIAG-svc-*/DIAG-fail-* receipts): the same functional tests fail on base f82 and on d838
  (order_records p4_entry and created_only_o2, primary_observed new_receptions; two more flip between runs); errors are
  in market/funding setup (history state=UNKNOWN, funding_history TIMEOUT deadline_expired, FUNDING_CUT_NO_LONGER_CURRENT);
  the long runs die at 4g in primary_observed holder_definition_refuses_before_donor[property-_PrimaryProgress-window].
  Laptop saturated meanwhile (CPU 1652/2000, 4.7/31.7 GB free, 1147 fsmonitor daemons ~7 GB, runaway agent greps
  stopped). Cause NOT proven. Asked Root (HANDOFF 19:24 UTC) for ONE router slot: router-pytest leg B on 3fa4d014b from
  c85-prim-s0f, the six failing tests + the memory test. Start only after Root's RELEASED line.
- Stage-2 revision 5 restarted with Root's FOUR_DECISIONS (c217cd9a): workflow wf_156119cd-789 (task ws47aieoi).
- Phase 7 release round (Root 18:51 release, one writer: P9 owns src/trader/agent/brain/**, P7 brain_*.py additive +
  README B12, HELD files as hunks in docs/evidence/phase-7/hunks/): workflow wf_c4c5a6fd-5f1 (task w3bhmpwhx), rounds 4+.
- Lanes 9-20, 8b, 8c running (Linux-only prompts). Lane template now also forbids recursive searches of .cache/_wf/root.
- Record loop: _wf/claude-85437152/lanes-20261112/record_loop.sh.

## Next steps
1. On Root's RELEASED: router diagnostic on 3fa4d014b; then the 91-path focused legs (quiet laptop or router).
2. When revision 5/6 ends: save it, post the frozen ABI and Q1/Q4/Q5/Q8 to Root, then build stage-2 slices on 3fa4d014b.
3. Watch lanes; Phase 8 next round takes the hunk route for HELD files.

## Usage rule
RESET-AT-99: the user applied his free reset at 18:35 UTC (both weekly windows 0%). At 99% alert him only, do not stop
the lanes, refresh the HANDOFF record. All agents run on Opus.
