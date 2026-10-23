# F44 H-3: the Phases 10-11 design puts the trigger engine, features and regime in L0

| Field | Value |
|---|---|
| Verdict | VERIFIED (REPO evidence, not web) |
| Plan line(s) | P10 PLAN:448, 458, 545; P12 PLAN:1520, 136, 578, 738 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding LOW F44); original in pre-review/F44-h-3-the-phases-10-11-design-puts-the-trigger-engine-features.md |

## Question

Does the Phases 10-11 PLAN place trigger evaluation, plan schema, rule specs, features, regime and intent_of in pure L0?

## Answer

A repository question, not a web one, and the P10 PLAN now answers it: section 4.2 places plan_vocab, plan_eval (evaluate and intent_of_plan), rule_specs, scan_features, btc_state, regime_v1, surge and manage_eval in src/trader_domain (no I/O, no clock read), and 4.4 hands them to Phase 12 to replay identically. In the repository (2026-10-23), plan_vocab, plan_eval, arming, scan_features, btc_state, regime_v1, surge and manage_eval (with manage_vocab) exist only as untracked work in progress in the worktree project-status-remaining-dd262f (src/trader_domain/); rule_specs.py is not written yet, and intent_of_plan is not implemented yet (the plan_eval.py docstring says it comes with OP6 itself). P10 does not name the MarketFacts port with available_ns or a prefix-invariance property.

## Sources (official only, unless labelled)

1. (repository, not web)
   - Note: REPO: .cache/p10-design/PLAN.md:448-458 and :545; src/trader_domain/plan_vocab.py, plan_eval.py, arming.py, scan_features.py, btc_state.py, regime_v1.py, surge.py, manage_eval.py present (untracked) in the worktree project-status-remaining-dd262f; rule_specs.py absent; plan_eval.py lines 57-58 defer intent_of_plan to OP6
   - Accessed: 2026-10-23

## What it changes in the plan

BT12 (P12 PLAN:738) need not stop for H-3 placement; it should check available_ns and the prefix-invariance property in code, since P10 does not state them.
