# Claude 85437152 launch queue for the weekly reset (2026-11-19 07:00 UTC)

Written 2026-11-18 by Claude before the reset so the first post-reset turn starts work, not reading. Order follows
PHASE56-FIRST (Phase 5 path first, Phase 6 for what serves it, 7-20 paused except checks). Every item names the
evidence it starts from; nothing here waives a gate, review or user-only act.

## 0. First five minutes
- Read the results that ran overnight: .cache/claude-85437152/shard3-20261118/summary.txt (main ef714de8a0 whole
  suite split into 3 router shards, legs A then B) and .cache/claude-85437152/main-base-20261118/x86-gate.txt (x86
  full gate of the same main). These are the baseline for the final train.
- `get_usage`; if Codex returned, re-enable live coordination (SOLO-NO-CODEX-POLL ends).

## 1. Phase 5 path blocker (first priority)
- Measured cause (HANDOFF RESULT DIAG-P5-LOOP-STACKS-T3-A, evidence .cache/claude-85437152/p5-diag-loop-stacks/):
  every market event (apply_book_top, apply_kline, _apply_one_mark, apply_session) runs
  trader_domain.market_source._complete -> admin.ctl.market_source._source_complete -> _updates ->
  _instrument_updates/_series_updates/_quality_operations/risk _publish -> current/require/prepare_instrument/copy_row
  -> _require_checked_market_class (full MRO/vars/annotations re-verification) and _typed (typing introspection).
  On arm64 the loop stays busy for seconds (lag max 13.4 s), so listing and readiness deadlines expire.
- Next: design a repair that keeps every authenticity check but stops repeating the full class re-verification and
  typing introspection per field access within one event (e.g. verify once per completion pass, or per class
  generation token, still failing closed on replacement), plus a deterministic cost test. Qualify natively with the
  same diagnostic case (branch claude/p5-diag-loop-stacks, worktree pattern in HANDOFF) on .3, then continue the path:
  PAPER order -> durable save -> restart -> recovery.
- Base: PR181 head 6815825e96 (protected bootstrap.toml must stay out of any tree that is checked out or shipped:
  use the plumbing-derived commit pattern of claude/p5-diag-composite-bd82).

## 2. Final train for Phases 5/6
- Simulation: branch claude/train56-sim2, .cache/claude-85437152/train56-sim/sim2.json: 13 leaves merge clean,
  19 have code conflicts (PAPER stack 181/180/174/134/149/156/162/164; gate tooling 166/176/178/201/188/177/179/170;
  200; 83; 87). Most leaves are still WIP per their board rows.
- Pre-gate sweep: .cache/claude-85437152/checks-sweep-20261117/ (sweep.log, pregate/prN.txt): 9 green (53 70 87 91
  129 160 169 172 182), the rest red mainly on the self-oracle guard (unpinned subject constants), and the old PAPER
  stack PRs also on lesson-5/6 guards and stale pins that main already fixed.
- Plan: (a) a pin-test generator for self-oracle findings (literal pins written from the PR tree on Linux, never
  self-derived), (b) resolve the gate-tooling conflicts first, then the PAPER stack, (c) carrier pre-gate, x86 full
  gate, router A/B split across test/test2/test3 (shard3 tool), one integrated review, verified merge.

## 3. Tooling
- Router whole-suite legs do not fit one runner budget (MAIN-BASE INFRA). If shard3 shows each shard fits, turn
  .cache/claude-85437152/shard3-20261118/shard_plan.py + _wf/.../shard3_run.sh into a linux_gate option with a
  combined strict judge and coverage proof.
- PR207 (sync pre-status privacy): redesign _screen_merge_history (it refuses every integration because main's own
  history reaches 007735); qualify with a real sync round before merge.

## 4. Phases 7-20 (checks only until 5/6 close)
- Known failures (LINUX_LEGS.md, ROUTER_LEGS.md): p8 9 tests, p9 1, p10 1, p17 1 (router), p18 4 (router
  proc_sweep venv path flagged), p20 1; p7/p8 pre-gate red on pins; p11/p12 pre-gate red; p10 router runner too old.

## 5. Decisions still with the user
- Root's evidence trees (.cache/p6-full-closure, 736,051 files) and Root's 558 worktrees: keep (handover asks) or zip.
- The 1,310 worktrees holding the protected blob: retirement method without reading it.

## Designs prepared on 2026-11-18 (read-only)
- P5_COST_REPAIR_DESIGN.md: recommended repair B (compiled verification plans, no caches), tests, native qualification.
- SHARD_GATE_DESIGN.md: router-gate --shards N, with prerequisites (node-id recording, git_head in linked worktrees, one snapshot for all shards).

## Tool ready (2026-11-19)
- _wf/claude-85437152/pin_gen.py: static (AST-only) pin-test generator for self-oracle findings; validated PR202 6/6 resolved -> pre-gate GREEN, lane p7 4/4; refuses computed values, auto(), custom enum bases, pydantic/dataclass fields; plain Enum/Flag members re-exported through another module are UNSATISFIED by the guard. Apply once on the final train carrier after integration.
