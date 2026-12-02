# Phase 14: learning engine

Phase OPEN. P14-CONTINUE-TEST-20261202 authorizes continuation of the existing
`claude/p14-lane`. Native checks use `test` only, sharing the official one-job
lock with P6/P13. Formal dependency is closed P5, not formal P13 acceptance
(PHASE-EXIT-DEPENDENCY-ONLY-20261202).

## Existing source and evidence

The preserved lane is `3caaf9b6c8e40089de0aa5491f795ae11b8402ac`: 39 learning
kernel/test files. PRE-lane-p14-A/B are GREEN and
PROVEN_CLEAN_AND_UNCHANGED on that exact source. ROUTER-lane-p14-B records
2,883 passes but is DIAGNOSTIC_NOT_QUALIFYING; it is not phase acceptance.
Canonical receipts remain `.cache/integration/receipts/`.

Current-main integration preserves the newer PR44 foundations from
`90dc974290` (linear perpetual economics, fixed n0, construction-once DATA and
owned bounded child processes). Four previously unmerged r6 deliveries are
now composed, preserving their actual histories:

| Delivery | Original head | Original evidence |
|---|---|---|
| Gate/stage/admission identity | 652a484c18f72b0bcdcb547601e5353c5a46fb80 | static GREEN; Linux UNRUN |
| Proposal queue | da72d5de3c87b89e469c2332b5d418943e897d8f | static GREEN; review FINDINGS; Linux UNRUN |
| Rollback/report | d8e56616bb9978b71b1325bebb37418341368b1f | static GREEN; review CLEAN with minor notes; Linux UNRUN |
| Hypothesis/memory | 212d0c3723a11219e0eaa13fe0484027a47841e1 | static GREEN; Linux UNRUN |

Their original records are in canonical
`.cache/claude-85437152/lanes-20261112/results/p14.json`. Composed source is
not qualified merely by containing them. External-input constructor checks
remain; cancelled own-DATA self-tamper tests must not restore repeated object
revalidation.

## Measured source gaps

Main has only the `trader.learn` placeholder. The L0 kernels deliberately do
not persist, authenticate or activate anything. Class S, AdaptActivator,
TrainingRecorder, durable gate custody and P14 exit names are absent. The
existing PaperRepository exports quality-bearing cumulative snapshots;
`eligible_paper_results` is the mandatory COMPLETE-only ingestion barrier.

The execution kernel returns TRADE_COMPLETED, but current main and PR217 have
no durable outbox publisher for it. `protection._native_confirm_flat` drops
the returned effect tuple before its checkpoint. The original closed-trade
publication needs a bounded P6-owned integration; a cumulative snapshot or
an enum cannot substitute for original plan/brain/fill/cost provenance.

## One remaining-work list

1. Qualify the composed kernels, reconcile current constructor semantics,
   repair actual failures and the recorded queue/variant-identity findings.
   Include `test_learn_static.py`: its filesystem inputs are not import edges.
2. Implement LE4 ingestion/storage and LE5 audited activation, freeze, undo,
   recovery through the existing Store writer. P6 retains Store registration,
   configuration/class S, financial service and risk paths; prepare precise
   integration offers instead of introducing another database or authority.
3. Implement LE10 runtime proposal/preregistration/e-LOND/stage/probation/
   rollback custody above the existing kernels, retaining original variant,
   evidence, window, book and chronology bindings.
4. Implement LE11 two-pass outcome-blind autopsy with durable budget skips,
   memory/lesson/pattern/hypothesis/report production, and capped brain-pack
   integration. Reuse P12's TrialLedger/sampling and P9's original brain ports;
   do not create another ledger, sampler or scheduler.
5. Complete external-component rows for DuckDB, QuantStats, APScheduler,
   Jesse, TradingAgents and HKUDS. REFERENCE_ONLY needs a concrete comparison;
   ADOPTED needs license/path/tests; NOT_SELECTED needs the user's decision.
6. Prove applicable statistical controls and mutation kills, native start to
   PAPER order to durable result to restart/recovery, timing under recorded
   load, authority/no-look-ahead/incomplete-exclusion and failure isolation.
7. Finish one whole final train and integrated independent source review,
   exact-head merge verification, release/authorized deployment, canonical
   memory and verified owned cleanup. Reuse proven unaffected successes;
   RED, diagnostic and missing evidence retain their original meaning.

## Exit obligations

Autopsy coverage and insufficient-data floors remain. The amended authority
checks require zero live parameter writes outside AdaptActivator, zero
adaptation writes to H/C, and zero upward changes without gates. Registration
of a check is not its measured result. Full S0-S4 for MINOR changes, MAJOR
overfitting controls, paired evidence, capped LOOSEN, probation, rollback,
freeze and exclusion of UNKNOWN/INCOMPLETE PAPER results remain binding.
