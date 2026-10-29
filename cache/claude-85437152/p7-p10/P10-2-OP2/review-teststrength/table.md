# P10-2-OP2 adversarial review: the reviewer's own mutants (Windows, scratch copy mtree)

Head 2038f8f60 (origin/claude/p10-op2). Every mutant on a scratch copy; touched files
restored and sha256-checked against the worktree after each run (worktree never edited).
A = the slice's tests (OP2 file, 4 OP2 properties, r10 goldens, r10 replay, inputs,
reason codes, intent schema: 705 tests); B = only if A survived: test_engine_aggregate,
test_engine_mutation_guards, test_verify_independence, test_verify_gates,
test_engine_gates (354 tests); K = review kill tests (test_op2_review_kills.py, 32 tests,
final version, results-konly-all.json). The rest of the broad set (r11 v2 context minus
its child-process test, determinism, recheck, limit set, ctl risk-engine and
paper-config wiring: 676 passed + 3 tmp-path ERRORs that also occur on a pristine copy)
ran once per survivor GROUP (combo-g1.json, combo-g2.json): no extra kill.

| id | mutation | existing suite | A | B | review kill tests | first kill |
|---|---|---|---|---|---|---|
| C0 | CONTROL: no edit | SURVIVED | 705 passed in 25.46s | see the C0 broad control: 812 passed | SURVIVED (32 passed in 3.09s) |  |
| R1 | verifier only: the FAST share of the normal risk skipped | SURVIVED | 705 passed in 26.20s | 354 passed in 54.81s | KILLED (1 failed in 1.83s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r1_the_verifier_refuses_a_fast_approval_above_the_fast_share |
| R2 | verifier only: the open-trade gate off by one (<=) | SURVIVED | 705 passed in 27.39s | 354 passed in 56.97s | KILLED (1 failed, 2 passed in 2.00s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r2_the_verifier_refuses_a_new_fast_trade_at_the_open_trade_limit[2-False] |
| R3 | verifier only: the fast day cap off by one (<=) | SURVIVED | 705 passed in 27.14s | 354 passed in 58.58s | KILLED (1 failed, 4 passed in 2.07s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r3_the_verifier_refuses_a_fast_entry_at_the_daily_cap[loss1-False] |
| R3b | verifier only: the fast day check never called | SURVIVED | 705 passed in 29.38s | 354 passed in 56.65s | KILLED (1 failed, 4 passed in 2.01s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r3_the_verifier_refuses_a_fast_entry_at_the_daily_cap[loss1-False] |
| R4 | verifier only: the recorded size factor ignored | SURVIVED | 705 passed in 28.35s | 354 passed in 59.05s | KILLED (1 failed, 5 passed in 2.04s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r4_the_verifier_takes_the_smaller_recorded_size_factor |
| R5 | verifier only: any FAST new trade skips the lowest-leverage check (no L_cur match) | SURVIVED | 705 passed in 27.79s | 354 passed in 55.03s | KILLED (1 failed, 6 passed in 2.01s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r5_the_verifier_skips_the_lowest_leverage_check_only_at_the_leverage_in_force |
| R6 | verifier only: a lower bound aged by the price age alone | SURVIVED | 705 passed in 25.47s | 354 passed in 57.87s | KILLED (1 failed, 7 passed in 2.07s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r6_the_verifier_ages_a_lower_bound_by_the_partial_depth_age |
| R7 | verifier only: the aggregate FAST budget not tightened by the fast limits | SURVIVED | 705 passed in 26.53s | 354 passed in 50.79s | KILLED (1 failed, 31 passed in 3.10s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r7_the_verifier_tightens_the_aggregate_fast_budget_by_the_fast_limits |
| R8 | verifier only: the guard fast latch ignored for a FAST-class intent | SURVIVED | 705 passed in 24.82s | 354 passed in 54.88s | KILLED (1 failed, 29 passed in 3.43s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r8_the_verifier_refuses_a_fast_class_approval_under_a_fast_latch[total] |
| R9 | verifier only: the FAST facts' freshness not checked | SURVIVED | 705 passed in 24.98s | 354 passed in 49.58s | KILLED (1 failed, 8 passed in 2.24s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r9_the_verifier_refuses_fast_facts_older_than_the_account_age |
| R10 | engine: one fresh side's DepthFact opens the gate (all -> any) | SURVIVED | 705 passed in 23.20s | 354 passed in 50.68s | KILLED (1 failed, 9 passed in 2.25s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r10_r26_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |
| R11 | engine+verifier: a DepthFact not aged by the price age | SURVIVED | 705 passed in 27.59s | 354 passed in 53.74s | KILLED (1 failed, 11 passed in 3.89s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r11_a_depth_fact_is_also_aged_by_the_price_age |
| R12 | engine+verifier: the guard fast latches apply to a P4 fast policy only | SURVIVED | 705 passed in 25.29s | 354 passed in 56.79s | KILLED (1 failed, 12 passed in 3.09s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one[total] |
| R13 | engine+verifier: a FAST-class entry not charged to the fast headroom | SURVIVED | 705 passed in 27.68s | 354 passed in 54.36s | KILLED (1 failed, 14 passed in 3.13s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r13_a_fast_class_entry_is_charged_to_the_fast_headroom |
| R14 | engine+verifier: decide() passes the aggregate FAST budget untightened (call site) | SURVIVED | 705 passed in 30.10s | 354 passed in 57.12s | KILLED (1 failed, 16 passed in 3.92s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r14_the_aggregate_fast_budget_is_tightened_by_the_fast_limits_in_decide |
| R15 | engine+verifier: a FAST-class aggregate candidate is not a fast candidate | SURVIVED | 705 passed in 24.30s | 354 passed in 48.81s | KILLED (1 failed, 15 passed in 4.60s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r15_a_fast_class_aggregate_entry_needs_a_known_aggregate_fast_budget |
| R16 | intent: not_after equal to the authority's valid_until refused (> to >=) | SURVIVED | 705 passed in 22.71s | 354 passed in 51.31s | KILLED (1 failed, 17 passed in 3.95s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r16_not_after_may_equal_the_authoritys_valid_until |
| R17 | engine+verifier: the fast cap on the equity now instead of the day-start equity | SURVIVED | 705 passed in 25.37s | 354 passed in 52.03s | KILLED (1 failed, 18 passed in 4.39s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r17_the_fast_cap_is_a_share_of_the_day_start_equity[start0-loss0-True] |
| R18 | the partial-depth age never enters the policy hash | SURVIVED | 705 passed in 25.18s | 354 passed in 56.33s | KILLED (1 failed, 21 passed in 3.54s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r18_the_partial_depth_age_enters_the_policy_hash_when_given |
| R19 | PolicyTerms drops the fast limits on the way to the policy | SURVIVED | 705 passed in 26.24s | 354 passed in 52.22s | KILLED (1 failed, 22 passed in 3.31s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r19_policy_terms_carry_the_fast_limits_into_the_policy |
| R20 | untrusted input: a negative FAST day loss accepted | SURVIVED | 705 passed in 25.73s | 354 passed in 55.76s | KILLED (1 failed, 23 passed in 3.23s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r20_r33_fast_book_facts_refuse_a_negative_value[day_loss_usd] |
| R21 | engine: the FAST daily cap checked for a new trade only (ADD escapes) | KILLED | 1 failed, 48 passed in 3.00s | - | KILLED (1 failed, 28 passed in 4.05s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r28_a_fast_class_widening_draws_on_the_fast_day |
| R22 | engine+verifier: the fast day on a UTC+3 local clock | KILLED | 1 failed, 54 passed in 3.32s | - | SURVIVED (32 passed in 3.95s) |  |
| R23 | engine: the FAST share also applied to a P4 fast policy (policy.fast) | KILLED | 705 passed in 25.75s | 1 failed, 38 passed in 8.35s | SURVIVED (32 passed in 3.25s) |  |
| R24 | engine: L_cur kept whenever it is feasible, whatever its size (no [L*, L_hi] window) | KILLED | 1 failed, 92 passed in 11.92s | - | KILLED (1 failed, 26 passed in 3.64s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r24_a_leverage_in_force_below_l_star_is_never_kept |
| R25 | engine+verifier: the FAST facts aged by the price age instead of the account age | KILLED | 1 failed, 54 passed in 3.82s | - | KILLED (1 failed, 27 passed in 3.28s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r25_the_fast_facts_age_is_the_account_age_not_the_price_age |
| R26 | engine: a missing side's DepthFact counts as fresh | KILLED | 705 passed in 23.06s | 1 failed, 324 passed in 52.41s | KILLED (1 failed, 9 passed in 2.86s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r10_r26_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |
| R27 | engine: a FAST-class intent's recorded class ignored for the guard and gates (_fast = policy.fast) | SURVIVED | 705 passed in 26.04s | 354 passed in 56.74s | KILLED (1 failed, 12 passed in 2.64s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one[total] |
| R28 | engine+verifier: a FAST-class protection widening escapes the FAST day | SURVIVED | 705 passed in 25.43s | 354 passed in 52.44s | KILLED (1 failed, 28 passed in 3.08s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r28_a_fast_class_widening_draws_on_the_fast_day |
| R29 | engine: the L_hi bound of the kept leverage dropped (EQUIVALENCE probe) | SURVIVED | 705 passed in 24.65s | 354 passed in 55.85s | SURVIVED (32 passed in 3.34s) |  |
| R30 | engine: the L* bound of the kept leverage dropped (EQUIVALENCE probe) | SURVIVED | 705 passed in 26.38s | 354 passed in 53.41s | SURVIVED (32 passed in 2.68s) |  |
| R31 | engine: the same-size check of the kept leverage dropped (EQUIVALENCE probe) | SURVIVED | 705 passed in 25.94s | 354 passed in 56.59s | SURVIVED (32 passed in 4.00s) |  |
| R33 | untrusted input: a negative open FAST trade count accepted | SURVIVED | 705 passed in 25.87s | 354 passed in 53.42s | KILLED (1 failed, 24 passed in 2.65s) | FAILED tests/unit/risk/test_op2_review_kills.py::test_r20_r33_fast_book_facts_refuse_a_negative_value[open_trades] |

Group g1 (R1 R2 R3 R4 R5 R6 R7 R8 R9 R33 R29): 676 passed, 1 deselected, 3 errors in 580.92s (0:09:40); errors/failures: ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_follows_every_risk_source_byte_and_nothing_else, ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_refuses_a_tree_without_risk_sources, ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_refuses_split_source_trees

Group g2 (R10 R11 R12 R13 R14 R15 R16 R17 R18 R19 R20 R27 R28 R31): 676 passed, 1 deselected, 3 errors in 579.86s (0:09:39); errors/failures: ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_follows_every_risk_source_byte_and_nothing_else, ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_refuses_a_tree_without_risk_sources, ERROR tests/unit/ctl/test_risk_engine_wiring.py::test_the_release_identity_refuses_split_source_trees

Re-run of the engineer's mutants (mut/mutate.py on rerun/tree):
- M0 SURVIVED: 95 passed in 10.45s
- M1 KILLED: 1 failed in 1.11s
- M2 KILLED: 1 failed, 3 passed in 1.06s
- M3 KILLED: 1 failed in 1.20s
- M3b KILLED: 1 failed in 1.30s
- M4 KILLED: 3 failed, 1 passed in 2.89s
- M5 KILLED: 1 failed in 1.20s
- M6 KILLED: 2 failed, 12 passed in 1.13s
- M7 KILLED: 3 failed in 1.12s
- M8 KILLED: 2 failed, 4 passed in 1.21s
- M8b KILLED: 3 failed, 3 passed in 1.22s
- M9 KILLED: 1 failed in 1.07s
- M10 KILLED: 2 failed, 4 passed in 1.33s
- M11 KILLED: 3 failed in 1.08s
- M12 KILLED: 1 failed in 1.10s
- M13 KILLED: 4 failed, 2 passed in 1.26s
- M14 KILLED: 1 failed in 1.28s
- M15 KILLED: 1 failed in 1.18s
- M16 KILLED: 1 failed in 1.22s
