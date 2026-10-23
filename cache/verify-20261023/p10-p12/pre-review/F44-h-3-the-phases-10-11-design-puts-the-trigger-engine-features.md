# F44 H-3: the Phases 10-11 design puts the trigger engine, features and regime in L0

| Field | Value |
|---|---|
| Verdict | VERIFIED (REPO evidence, not web) |
| Plan line(s) | P10 PLAN:448, 458, 545; P12 PLAN:1520, 136, 578, 738 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the Phases 10-11 PLAN place trigger evaluation, plan schema, rule specs, features, regime and intent_of in pure L0?

## Answer

A repository question, not a web one, and the P10 PLAN now answers it: section 4.2 places plan_vocab, plan_eval (evaluate and intent_of_plan), rule_specs, scan_features, btc_state, regime_v1, surge and manage_eval in src/trader_domain (no I/O, no clock read), and 4.4 hands them to Phase 12 to replay identically. These files exist in this worktree's src/trader_domain/. P10 does not name the MarketFacts port with available_ns or a prefix-invariance property.

## Sources (official only, unless labelled)

1. (repository, not web)
   - Note: REPO: .cache/p10-design/PLAN.md:448-458 and :545; src/trader_domain/plan_eval.py, regime_v1.py, scan_features.py, surge.py present (untracked) in this worktree
   - Accessed: 2026-10-23

## What it changes in the plan

BT12 (P12 PLAN:738) need not stop for H-3 placement; it should check available_ns and the prefix-invariance property in code, since P10 does not state them.
