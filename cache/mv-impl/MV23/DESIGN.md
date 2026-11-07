# MV23 two-leg coordinator: design note (Claude, 2026-11-06)

Source: origin/main 0d241ea1e. Branch claude/p5-mv23-two-leg. Owner: Claude (user 2026-11-06).
(Written in the worktree's ignored .cache because this agent may not write the shared checkout;
copy to C:/Users/NSDAA/CRYPTO/.cache/mv-impl/MV23/ when the worktree is integrated.)

## Plan lines covered
- .cache/mv-design/PLAN.md section 4.7 (lines 509-530): execution bullets (thinner leg first as
  capped IOC; second leg for exactly the filled quantity within two_leg.leg_timeout_ms 2000;
  shortfall unwound at once by role lgu, reduce-only, SYSTEM, never waiting for a brain; own
  exchange-side stop per leg on its venue's mark; coupled exits on stop/liquidation/ADL/close;
  divergence |P_L/P_S - 1| >= 0.01; UNKNOWN venue: healthy leg held up to 900 s then alert;
  margin ratio below 2x maintenance closes both; funding interval/cap change re-evaluated at the
  next funding time).
- MV23 task (lines 1745-1769): public names TwoLegCoordinator, LegState; INV-01 stop verified;
  deterministic ids; restart replay; SIMULATION, PAPER, LIVE; mutations M23-1..M23-3.
- P5 PLAN E14 (capped IOC; reduce-only/emergency closes never capped), section 2 step 6
  (INV-01: protection placed and verified on the first fill), exec_ids C-01/AMEND4 (lgu role).

## Public names (src/trader/execution/two_leg.py, NEW)
TwoLegCoordinator, LegState, PairPhase, ExitReason, LegOutcome, VenueHealth, TwoLegKeys,
LegPlan, PairPlan, LegOrder, LegFill, LegStop, LegView, FundingTerms, LegReport, PairReport,
TwoLegError; ports LegVenue, PairJournal, PairAuthority, CarryReview, AlertSink, Pause;
helpers leg_intent_id, leg_client_id, JOURNAL_PREFIX.

## Ports
- LegVenue (per VenueId): depth, enter (capped IOC entry, AI origin), reduce (reduce-only SYSTEM
  close), protect (exchange-side stop on mark), resolve (query by the deterministic client id,
  never a resend), observe (position, mark, margin ratio, stop live, funding terms, health).
  Method names avoid the VENUE_WRITES names (EXC-6: only dispatch.py calls those). Production:
  a VenueBundle (MV21) adapter over ExecEngine.submit (TWO_LEG approval) / submit_system
  (role lgu, purpose EXCESS_CLOSE or EMERGENCY, slice 3) and the recon reads. Deferred.
- PairJournal = AuditLog.append(action, payload, AuditContext(...)) and
  AuditLog.rows_with_prefix("two_leg.") (existing audit facility: no migration).
- PairAuthority (TWO_LEG authority still valid: entries only), CarryReview (the risk re-check
  on new funding terms; never used by an unwind), AlertSink (notifier), Pause (injected wait).

## Deferred (and why)
- Wiring into VenueRegistry/VenueBundle and trader.sys.service: MV21 (parallel) and E17 (Codex).
- Config keys two_leg.*: MV15 registers them (class H); TwoLegKeys carries the plan defaults.
- TwoLegIntent/decide_two_leg (MV15, not built): PairPlan is the approved pair handed in.
- Cleanup of a leftover stop after a coupled exit: P5 Guard CLEANUP.
