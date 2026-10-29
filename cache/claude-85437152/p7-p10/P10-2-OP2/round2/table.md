# P10-2-OP2 review round 2: mutation table (L12)

Driver: round2/mutate_r2.py (run 1: mutate_r2.run1.py, the same mutants; the rerun adds a
syntax check of every mutated file and the fixed R11 anchor). Each mutant is applied to a
scratch copy (round2/tree), never the worktree; every touched file is restored and its sha256
checked against the worktree after each run. Windows, C:/Users/NSDAA/CRYPTO/.venv python.
K = test_op2_guards, test_op2_fast_budget, the five OP2 properties, the v1 AST pin and
test_verify_gates' economic-age test (-x); B (only when K passes) = test_engine_gates,
test_verify_gates, test_verify_independence, test_engine_mutation_guards, test_engine_aggregate,
the r10 golden and replay files, test_inputs, test_intent_schema (-x).
Run 1 on worktree head 1e9e2a458 (tests at cf4f62440 + e95bae9e6); rerun on 33799a53b.

| id | mutation | verdict | K | B | first failing test | note |
|---|---|---|---|---|---|---|
| C0 | CONTROL: no edit | CONTROL PASSES | 144 passed in 36.32s | 712 passed in 77.91s (0:01:17) |  |  |
| N1 | engine size: a sample within the price age sets the cap (the round-1 rule) | KILLED | 1 failed in 11.91s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_sample_the_gate_refuses_never_sets_the_depth_cap[older than the snapshot age] |  |
| N2 | engine size: the sample's band not checked (snapshot and price age kept) | KILLED | 1 failed, 1 passed in 9.92s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_sample_the_gate_refuses_never_sets_the_depth_cap[wider than the band] |  |
| N3 | engine size: the sample's snapshot age not checked (band and price age kept) | KILLED | 1 failed in 9.90s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_sample_the_gate_refuses_never_sets_the_depth_cap[older than the snapshot age] |  |
| N4 | engine size: the sample's price age not checked (gate rule only) | KILLED | 1 failed, 2 passed in 9.00s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_sample_older_than_the_price_age_never_sets_the_depth_cap |  |
| N5 | verifier depth: the sample's snapshot age not checked | KILLED | 1 failed, 3 passed in 8.57s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_verifier_sizes_on_the_fact_when_the_sample_does_not_count[older than the snapshot age] |  |
| N6 | verifier depth: the sample's band not checked | KILLED | 1 failed, 4 passed in 8.23s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_verifier_sizes_on_the_fact_when_the_sample_does_not_count[wider than the band] |  |
| N19 | verifier depth: the gate rule never applied (P4's price age even with facts beside) | KILLED | 1 failed, 3 passed in 8.60s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_verifier_sizes_on_the_fact_when_the_sample_does_not_count[older than the snapshot age] |  |
| N20 | verifier depth: the gate rule applied without facts too (P4 economic age changed) | KILLED | 1 failed, 143 passed in 28.29s | - | tests/unit/risk/test_verify_gates.py::test_unjudged_depth_gate_age_is_independent_of_longer_economic_age[5000000001] |  |
| N15 | verifier depth: the facts of both sides not required (only the side taken) | KILLED | 1 failed, 5 passed in 8.72s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |  |
| N16 | verifier: a missing side's fact counts as fresh | KILLED | 1 failed, 5 passed in 7.80s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |  |
| N17 | engine: one side's fresh fact stands for both (all -> any; was R10) | KILLED | 1 failed, 5 passed in 8.17s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |  |
| N7 | engine quality: a warm pair's facts not read (a sample required again) | KILLED | 1 failed, 9 passed in 7.60s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_warm_pair_trades_on_fresh_depth_facts_of_both_sides |  |
| N8 | verifier quality: a warm pair's facts refused (a sample required again) | KILLED | 1 failed, 9 passed in 7.72s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_warm_pair_trades_on_fresh_depth_facts_of_both_sides |  |
| N9 | verifier quality: a warm pair's facts accepted unchecked (EXPECTED MASKED for the candidate by the verifier's depth check) | KILLED | 1 failed, 143 passed in 27.72s | - | tests/unit/risk/test_verify_gates.py::test_unjudged_depth_gate_age_is_independent_of_longer_economic_age[5000000001] | expected masked for the candidate; KILLED by P4's test_verify_gates economic-age test (no facts, stale sample, unjudged book) |
| N10 | engine: the FAST class read from the record (the round-1 rule) | KILLED | 1 failed, 13 passed in 8.45s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_verifier_derives_the_fast_class_itself |  |
| N11 | verifier: the FAST class read from the record | KILLED | 1 failed, 13 passed in 8.78s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_verifier_derives_the_fast_class_itself |  |
| N11b | verifier: the lab's assumed arming is not FAST | KILLED | 1 failed, 14 passed in 9.04s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_lab_assumed_arming_draws_on_the_fast_budget | run 1 SURVIVED (K 144 passed, B 712 passed); the test was strengthened (commit 33799a53b) and the rerun KILLED it |
| N12 | engine: a zero fast limit refuses only new trades | KILLED | 1 failed, 16 passed in 8.15s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_zero_limit_closes_the_fast_path_for_a_widening_too |  |
| N13 | verifier: a zero fast limit refuses only new trades | KILLED | 1 failed, 16 passed in 8.31s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_zero_limit_closes_the_fast_path_for_a_widening_too |  |
| N14 | v1 capture stores a policy with FAST limits (guard removed) | KILLED | 1 failed, 41 passed in 9.67s | - | tests/unit/risk/test_op2_guards.py::test_a_v1_context_refuses_the_fast_limits_and_the_partial_age |  |
| N18 | engine: the same-size check of the kept leverage dropped (any feasible L_cur kept; was R31/R24) | KILLED | 1 failed, 39 passed in 10.19s | - | tests/unit/risk/test_op2_guards.py::test_r24_a_leverage_in_force_below_l_star_is_never_kept |  |
| R1 | verifier only: the FAST share of the normal risk skipped | KILLED | 1 failed, 13 passed in 8.57s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_verifier_derives_the_fast_class_itself |  |
| R2 | verifier only: the open-trade gate off by one (<=) | KILLED | 1 failed, 19 passed in 9.11s | - | tests/unit/risk/test_op2_guards.py::test_r2_the_verifier_refuses_a_new_fast_trade_at_the_open_trade_limit[2-False] |  |
| R3 | verifier only: the fast day cap off by one (<=) | KILLED | 1 failed, 15 passed in 8.28s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_fast_class_widening_draws_on_the_fast_day |  |
| R3b | verifier only: the fast day check never called | KILLED | 1 failed, 15 passed in 8.44s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_fast_class_widening_draws_on_the_fast_day |  |
| R4 | verifier only: the recorded size factor ignored | KILLED | 1 failed, 22 passed in 9.55s | - | tests/unit/risk/test_op2_guards.py::test_r4_the_verifier_takes_the_smaller_recorded_size_factor |  |
| R5 | verifier only: any FAST new trade skips the lowest-leverage check (no L_cur match) | KILLED | 1 failed, 23 passed in 9.86s | - | tests/unit/risk/test_op2_guards.py::test_r5_the_verifier_skips_the_lowest_leverage_check_only_at_the_leverage_in_force |  |
| R6 | verifier only: a lower bound aged by the price age alone | KILLED | 1 failed, 6 passed in 7.83s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[stale] |  |
| R7 | verifier only: the aggregate FAST budget not tightened by the fast limits | KILLED | 1 failed, 29 passed in 10.26s | - | tests/unit/risk/test_op2_guards.py::test_r14_r7_the_aggregate_fast_budget_is_tightened_by_the_fast_limits |  |
| R8 | verifier only: the guard fast latch ignored for a FAST-class intent | KILLED | 1 failed, 25 passed in 10.14s | - | tests/unit/risk/test_op2_guards.py::test_r8_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one[total] |  |
| R9 | verifier only: the FAST facts' freshness not checked | KILLED | 1 failed, 24 passed in 9.14s | - | tests/unit/risk/test_op2_guards.py::test_r9_the_verifier_refuses_fast_facts_older_than_the_account_age |  |
| R11 | engine+verifier: a DepthFact not aged by the price age | KILLED | 1 failed, 7 passed in 8.15s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_depth_fact_is_also_aged_by_the_price_age | run 1 'killed' by a syntax error of its own anchor (INVALID, not counted); rerun with a syntax-valid anchor KILLED it |
| R12 | engine+verifier: the guard fast latches apply to a P4 fast policy only | KILLED | 1 failed, 25 passed in 9.60s | - | tests/unit/risk/test_op2_guards.py::test_r8_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one[total] |  |
| R13 | engine+verifier: a FAST-class entry not charged to the fast headroom | KILLED | 1 failed, 27 passed in 9.95s | - | tests/unit/risk/test_op2_guards.py::test_r13_a_fast_class_entry_is_charged_to_the_fast_headroom |  |
| R14 | engine+verifier: decide() passes the aggregate FAST budget untightened (call site) | KILLED | 1 failed, 29 passed in 10.23s | - | tests/unit/risk/test_op2_guards.py::test_r14_r7_the_aggregate_fast_budget_is_tightened_by_the_fast_limits |  |
| R15 | engine+verifier: a FAST-class aggregate candidate is not a fast candidate | KILLED | 1 failed, 28 passed in 10.16s | - | tests/unit/risk/test_op2_guards.py::test_r15_a_fast_class_aggregate_entry_needs_a_known_aggregate_fast_budget |  |
| R16 | intent: not_after equal to the authority's valid_until refused (> to >=) | KILLED | 1 failed, 30 passed in 9.89s | - | tests/unit/risk/test_op2_guards.py::test_r16_not_after_may_equal_the_authoritys_valid_until |  |
| R17 | engine+verifier: the fast cap on the equity now instead of the day-start equity | KILLED | 1 failed, 31 passed in 9.90s | - | tests/unit/risk/test_op2_guards.py::test_r17_the_fast_cap_is_a_share_of_the_day_start_equity[start0-loss0-True] |  |
| R18 | the partial-depth age never enters the policy hash | KILLED | 1 failed, 34 passed in 9.47s | - | tests/unit/risk/test_op2_guards.py::test_r18_the_partial_depth_age_enters_the_policy_hash_when_given |  |
| R19 | PolicyTerms drops the fast limits on the way to the policy | KILLED | 1 failed, 35 passed in 9.40s | - | tests/unit/risk/test_op2_guards.py::test_r19_policy_terms_carry_the_fast_limits_into_the_policy |  |
| R20 | untrusted input: a negative FAST day loss accepted | KILLED | 1 failed, 36 passed in 9.77s | - | tests/unit/risk/test_op2_guards.py::test_r20_r33_fast_book_facts_refuse_a_negative_value[day_loss_usd] |  |
| R21 | engine: the FAST daily cap checked for a new trade only (a widening escapes) | KILLED | 1 failed, 15 passed in 8.39s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_fast_class_widening_draws_on_the_fast_day |  |
| R22 | engine+verifier: the fast day on a UTC+3 local clock | KILLED | 1 failed, 100 passed in 11.30s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock |  |
| R23 | engine: the FAST share also applied to a P4 fast policy (policy.fast) | KILLED | 144 passed in 27.99s | 1 failed, 198 passed in 16.02s | tests/unit/risk/test_engine_mutation_guards.py::test_each_guard_headroom_isolated_at_its_exact_cash_boundary[request_notional0-fast-venue] |  |
| R25 | engine+verifier: the FAST facts aged by the price age instead of the account age | KILLED | 1 failed, 40 passed in 13.41s | - | tests/unit/risk/test_op2_guards.py::test_r25_the_fast_facts_age_is_the_account_age_not_the_price_age |  |
| R26 | engine: a missing side's DepthFact counts as fresh | KILLED | 1 failed, 5 passed in 9.64s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[missing] |  |
| R27 | engine: the FAST class ignored for the guard and gates (_fast = policy.fast) | KILLED | 1 failed, 25 passed in 10.35s | - | tests/unit/risk/test_op2_guards.py::test_r8_r12_a_fast_latch_blocks_a_fast_class_entry_but_not_a_normal_one[total] |  |
| R28 | engine+verifier: a FAST-class protection widening escapes the FAST gates | KILLED | 1 failed, 15 passed in 9.00s | - | tests/unit/risk/test_op2_guards.py::test_item4_a_fast_class_widening_draws_on_the_fast_day |  |
| R33 | untrusted input: a negative open FAST trade count accepted | KILLED | 1 failed, 37 passed in 10.07s | - | tests/unit/risk/test_op2_guards.py::test_r20_r33_fast_book_facts_refuse_a_negative_value[open_trades] |  |
| M1 | the fast factor skipped (engine and verifier) | KILLED | 1 failed, 13 passed in 10.13s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_verifier_derives_the_fast_class_itself |  |
| M2 | the count gate off by one (> against >=) | KILLED | 1 failed, 14 passed in 8.77s | - | tests/unit/risk/test_op2_guards.py::test_k38_the_lab_assumed_arming_draws_on_the_fast_budget |  |
| M3 | the daily cap on the host clock (the intent's creation stamp) | KILLED | 1 failed, 100 passed in 11.74s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock |  |
| M3b | the daily cap on the read's own day (never released at midnight) | KILLED | 1 failed, 100 passed in 11.87s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock |  |
| M4 | a lower bound treated as exact-and-larger (extrapolated to the band) | KILLED | 1 failed in 7.50s | - | tests/unit/risk/test_op2_guards.py::test_item5_a_sample_the_gate_refuses_never_sets_the_depth_cap[older than the snapshot age] |  |
| M5 | L_cur accepted above L_hi | KILLED | 1 failed, 127 passed in 13.78s | - | tests/unit/risk/test_op2_fast_budget.py::test_item6_a_fast_entry_keeps_the_leverage_in_force_inside_l_star_and_l_hi[6-1] |  |
| M6 | authority_size_factor > 1 accepted | KILLED | 1 failed, 48 passed in 12.18s | - | tests/unit/risk/test_op2_fast_budget.py::test_item1_a_malformed_or_disagreeing_recorded_field_is_refused[changes0-authority_size_factor] |  |
| M7 | FAST budget applied to a REDUCE | KILLED | 1 failed, 106 passed in 11.66s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget[REDUCE] |  |
| M8 | the recorded size factor ignored (registered factor only) | KILLED | 1 failed, 22 passed in 9.30s | - | tests/unit/risk/test_op2_guards.py::test_r4_the_verifier_takes_the_smaller_recorded_size_factor |  |
| M8b | the recorded size factor raises the registered one (max) | KILLED | 1 failed, 22 passed in 9.99s | - | tests/unit/risk/test_op2_guards.py::test_r4_the_verifier_takes_the_smaller_recorded_size_factor |  |
| M9 | the fast cap reads only the fast key (working limit and ceiling dropped) | KILLED | 1 failed, 99 passed in 11.14s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_cap_is_the_smallest_of_the_key_the_working_limit_and_his_ceiling |  |
| M10 | a lower bound aged as a depth snapshot (partial-depth age ignored) | KILLED | 1 failed, 6 passed in 7.35s | - | tests/unit/risk/test_op2_guards.py::test_item5_the_gate_needs_a_fresh_depth_fact_on_both_sides[stale] |  |
| M11 | the budget class not checked against the authority kind | KILLED | 1 failed, 45 passed in 9.69s | - | tests/unit/risk/test_op2_fast_budget.py::test_item1_core_derives_the_budget_class_from_the_authority_kind[PLAN-NORMAL] |  |
| M12 | a recorded field made an input of the ti_ id | KILLED | 1 failed, 43 passed in 9.93s | - | tests/unit/risk/test_op2_fast_budget.py::test_item1_the_recorded_fields_are_not_inputs_of_the_intent_id |  |
| M13 | an absent recorded field written into the dump (P4 bytes change) | KILLED | 1 failed, 44 passed in 11.33s | - | tests/unit/risk/test_op2_fast_budget.py::test_item1_an_intent_without_the_block_dumps_exactly_its_phase_4_members |  |
| M14 | the open-trade limit applied to an ADD | KILLED | 1 failed, 94 passed in 12.58s | - | tests/unit/risk/test_op2_fast_budget.py::test_item4_only_a_new_trade_is_counted |  |
| M15 | unknown fast limits read as no limit (fail open) | KILLED | 1 failed, 78 passed in 11.58s | - | tests/unit/risk/test_op2_fast_budget.py::test_item3_an_unrecorded_arming_draws_on_the_fast_budget_all_the_same |  |
| M16 | the aggregate FAST budget read looser than the fast limits (no tightening) | KILLED | 1 failed, 29 passed in 9.46s | - | tests/unit/risk/test_op2_guards.py::test_r14_r7_the_aggregate_fast_budget_is_tightened_by_the_fast_limits |  |
| C0 | CONTROL: no edit | CONTROL PASSES | 144 passed in 32.86s | 712 passed in 71.49s (0:01:11) |  | control of the rerun tree |

Mutants: 67; KILLED 67; not killed: none. Controls: run 1 C0 and rerun C0 both pass K and B.

Review mutants not re-run: R10 (now N17, the same edit on the moved code), R24 (now N18: the
window was removed, so 'keep any feasible L_cur' is the dropped size check), R29 and R30 (the
[L*, L_hi] window they mutated no longer exists: the size check carries it), R31 (now N18).
