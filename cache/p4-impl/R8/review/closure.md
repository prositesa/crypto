# R8 independent review closure (2026-10-19)

All seven findings in `findings.md` are addressed in the final main-tree implementation.
No unresolved defect remains within this review's scope. This is a read-only source and
evidence review; no tracked file was edited and no tests or completed gates were repeated.
The full cloud gate run-0003 was still running when this closure was written.

Reviewed `risk_state.py` git blob: `337a8829a794b37286f7b4713c1946ac09399e63`.
Its SHA256 is `0cf6068243b7165c3857b3f41bbbfc19cb02f89ae44f7140fa35c196c0b56ed5`,
matching the final mutation evidence's source snapshot.

1. `_clear_guard()` now sets both the remaining resume trades and the multiplier from the
   `RiskPolicy` supplied to `mirror_guard()`. Both default and nondefault (.25 / seven
   trades) policy cases exist. Evidence records the multiplier-only omission killed by
   that strengthened custom-policy case; the final isolated test file is byte-identical
   to the current main test file.

2. `StateTransition.fast_step_reset` explicitly describes the global fast-ladder reset.
   `_engage()` sets it for FAST_LOSS or an aggregate stop, alongside resetting the working
   fast fraction to .02. `_combine()` ORs the flag, so subsequent transitions cannot drop
   the effect. A venue fast latch retains only that VENUE in `step_resets`; it does not
   introduce an AGGREGATE reset of other venues' risk/daily/drawdown ladders. The existing
   HANDOFF explicitly instructs R11 to consume this separate boolean. Mutation M75 kills
   omission of the effect description.

3. `resume()` refuses a DRAWDOWN rebase when either the state or its marked ledger says
   estimated equity. The regression retains the trip and old HWM for estimated400,
   then permits the rebase at fresh169 without generating another flatten on an
   unchanged fresh observation.

4. A zero day-start NAV produces a full-loss fraction instead of dividing by zero.
   The midnight regression remains latched, blocks risk increases and allows reductions.

5. `reference_capital` is now a signed ExactDecimal. `start()` still requires positive
   initial capital through positive units and the equity/NAV identity. The later zero and
   negative references are accepted without altering NAV, drawdown or R-E. The aggregate
   total-loss check multiplies R and has no division by R; negative R cannot produce a
   spurious loss trip for nonnegative equity.

6. The persisted `(closed_utc_ns, trade_ref)` watermark is advanced in the same order
   used for incoming batch sorting. Previously consumed IDs are skipped first, so replay
   remains idempotent. An unseen older outcome raises StateError before a replacement
   state is returned, preserving the later loss/cap rather than silently clearing it.
   The chosen contract is chronological delivery with explicit fail-closed refusal of
   older unseen outcomes; future integration must retain that ordering contract.

7. `release_daily_latch()` now rejects time earlier than `last_observed_ns` and advances
   that watermark on an accepted day transition. The guard-observation regression
   reproduces and rejects the formerly accepted stale release.

Evidence reused: parent reported 72 focused tests passing; reviewed
`mutation-final/summary.md` and `results.json` show 27/27 mutants killed, no infrastructure
errors, byte-exact restoration and an unchanged main mutation source. Current risk source,
state tests and fixture hashes match that snapshot; the final isolated kill-switch test
file matches main after the recorded custom-policy strengthening patch.
