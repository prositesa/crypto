# P10-2-OP2 mutation table (L12)

Driver: mut/mutate.py; each mutant applied to a scratch copy (mut/run/tree), never the
worktree; restored byte-exact (sha256 checked against the worktree) after each run.
Windows, C:/Users/NSDAA/CRYPTO/.venv python, pytest on the named tests only.

| id | mutation | verdict | run | first failing test |
|---|---|---|---|---|
| M0 | CONTROL: no edit; the tests every mutant names must pass on the copy | SURVIVED | 95 passed in 14.64s |  |
| M1 | the fast factor skipped (engine and verifier) | KILLED | 1 failed in 2.02s | tests/unit/risk/test_op2_fast_budget.py::test_item3_a_fast_entry_takes_the_fast_share_of_the_normal_risk |
| M2 | the count gate off by one (> against >=) | KILLED | 1 failed, 3 passed in 2.32s | tests/unit/risk/test_op2_fast_budget.py::test_item4_a_new_fast_trade_needs_room_under_the_open_trade_limit[2-True] |
| M3 | the daily cap on the host clock (the intent's creation stamp) | KILLED | 1 failed in 1.77s | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock |
| M3b | the daily cap on the read's own day (never released at midnight) | KILLED | 1 failed in 2.43s | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_day_ends_at_utc_midnight_on_the_exchange_clock |
| M4 | a lower bound treated as exact-and-larger (extrapolated to the band) | KILLED | 3 failed, 1 passed in 3.74s | tests/unit/risk/test_op2_fast_budget.py::test_item5_a_lower_bound_feeds_the_depth_cap_unchanged[ask_usd0-expected0] |
| M5 | L_cur accepted above L_hi | KILLED | 1 failed in 1.45s | tests/unit/risk/test_op2_fast_budget.py::test_item6_a_leverage_above_l_hi_is_never_kept |
| M6 | authority_size_factor > 1 accepted | KILLED | 2 failed, 12 passed in 1.46s | tests/unit/risk/test_op2_fast_budget.py::test_item1_a_malformed_or_disagreeing_recorded_field_is_refused[changes0-authority_size_factor] |
| M7 | FAST budget applied to a REDUCE | KILLED | 3 failed in 1.36s | tests/unit/risk/test_op2_fast_budget.py::test_item4_inverse_every_reduction_close_and_tightening_passes_an_exhausted_fast_budget[REDUCE] |
| M8 | the recorded size factor ignored (registered factor only) | KILLED | 2 failed, 4 passed in 1.56s | tests/unit/risk/test_op2_fast_budget.py::test_item3_the_size_factor_is_the_smaller_of_the_registered_and_the_recorded[registered2-0.5-expected2] |
| M8b | the recorded size factor raises the registered one (max) | KILLED | 3 failed, 3 passed in 1.70s | tests/unit/risk/test_op2_fast_budget.py::test_item3_the_size_factor_is_the_smaller_of_the_registered_and_the_recorded[registered2-0.5-expected2] |
| M9 | the fast cap reads only the fast key (working limit and ceiling dropped) | KILLED | 1 failed in 1.41s | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_fast_cap_is_the_smallest_of_the_key_the_working_limit_and_his_ceiling |
| M10 | a lower bound aged as a depth snapshot (partial-depth age ignored) | KILLED | 2 failed, 4 passed in 1.63s | tests/unit/risk/test_op2_fast_budget.py::test_item5_a_depth_fact_counts_while_fresh_by_its_own_age[1000000001-1000000000-False-False] |
| M11 | the budget class not checked against the authority kind | KILLED | 3 failed in 1.66s | tests/unit/risk/test_op2_fast_budget.py::test_item1_core_derives_the_budget_class_from_the_authority_kind[PLAN-NORMAL] |
| M12 | a recorded field made an input of the ti_ id | KILLED | 1 failed in 1.33s | tests/unit/risk/test_op2_fast_budget.py::test_item1_the_recorded_fields_are_not_inputs_of_the_intent_id |
| M13 | an absent recorded field written into the dump (P4 bytes change) | KILLED | 4 failed, 2 passed in 1.18s | tests/unit/risk/test_op2_fast_budget.py::test_item1_an_intent_without_the_block_dumps_exactly_its_phase_4_members |
| M14 | the open-trade limit applied to an ADD | KILLED | 1 failed in 1.12s | tests/unit/risk/test_op2_fast_budget.py::test_item4_only_a_new_trade_is_counted |
| M15 | unknown fast limits read as no limit (fail open) | KILLED | 1 failed in 1.27s | tests/unit/risk/test_op2_fast_budget.py::test_item4_unknown_fast_limits_or_ceiling_refuse_a_fast_entry |
| M16 | the aggregate FAST budget read looser than the fast limits (no tightening) | KILLED | 1 failed in 1.38s | tests/unit/risk/test_op2_fast_budget.py::test_item4_the_aggregate_fast_budget_is_never_looser_than_the_fast_limits |
