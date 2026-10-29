# LE-0-extract mutations (2026-10-29 11:54:14, Windows .venv, scratch copy C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\LE-0-extract\mutroot)

| Id | Mutation | File | Result | First failing test | s |
|---|---|---|---|---|---|
| baseline | none | - | PASS | 204 passed in 30.80s | 33 |
| LM05 | fixed-n LCB swapped in for the EB e-process | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_worlds.py::test_eb_null_false_cross_and_naive_every_look_negative_control | 18 |
| LM17 | EB sigma from the last 20 observations | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_predictable_lambda_matches_the_prefix_moments_after_it_leaves_its_cap | 4 |
| LM20 | winsorisation removed from DecayedMoments | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 4 |
| LE1-k | CUSUM k sign flipped | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_one_observation_cannot_cross_cusum_even_for_fir_or_extreme_native_decimal[value0] | 4 |
| LE1-h | h not from Siegmund (textbook h = 5) | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_registration_takes_h_from_siegmund_and_the_clip_from_the_class_c_ratio | 4 |
| LM08 | e-LOND discoveries D not counted | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_e_lond_exact_threshold_table_and_discovery_credit | 5 |
| LE1-kish | Kish weights ignored in n_eff | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 4 |
| LE1-kish-w | Kish weights ignored in DecayedMoments | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 4 |
| LM20-clip | CUSUM increment clip removed | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_single_observation_cannot_cross_clipped_cusum | 3 |
| LE1-pen | EB variance penalty dropped from log E | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_eb_e_process_is_nonnegative_for_every_bounded_prefix | 3 |
| LE1-cs | CS running intersection removed | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_predictable_lambda_adapts_from_the_prefix_and_cs_intersection_never_widens | 3 |
| LM02 | a multiplier above 1 (factor ceiling 1 -> 2) | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_change_payloads_refuse_any_factor_above_the_class_c_ceiling_of_one[<lambda>0] | 2 |
| LM03 | structural clamp removed (cell discrete-set check) | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_bound_factors_take_only_their_discrete_values[<lambda>0] | 2 |
| LM03-min | m_learn_of defensive min() removed (expected equivalent) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 21.03s | 22 |
| LE2-bench | a bench field accepted in TradeOutcome | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_learn_properties_authority.py::test_training_example_field_names_exclude_balance_and_bench_recursively | 2 |
| LM26 | per-symbol LOOSEN accepted | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_downward_only_including_time_extension_and_human_restore | 2 |
| LM27 | direction-register miss treated as NEUTRAL | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_missing_parameter_register_is_loosen_not_neutral_and_cannot_apply | 2 |
| LE2-gate | LOOSEN accepted without a gate reference | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_declared_direction_cannot_disguise_a_loosen | 3 |
| LM28 | HOLD lets NEUTRAL through | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_hold_allows_tighten_but_blocks_neutral | 3 |
| LM30 | unreadable freeze state treated as OFF | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 22.09s | 23 |
| LE2-layer | layer outside its payload accepted | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_missing_or_mismatched_capabilities_are_explicitly_refused[WORKING_LIMITS] | 2 |
| LE2-class | declared direction trusted over computed | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_declared_direction_cannot_disguise_a_loosen | 2 |
| LE2-step | 20 percent relative step cap removed | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_bounds_grid_step_relative_and_frequency_caps[updates3] | 2 |
| LE2-absent | unlisted symbol makes m_learn UNKNOWN again | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_adapt_view_book_scope_missing_factors_and_expiry | 2 |
| LE2-expired | expired throttle keeps its stored factor as old | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_an_expired_symbol_throttle_is_factor_one_and_a_new_one_is_a_tighten | 2 |
| LE2-delay | shortfall delay sign flipped | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_exact_shortfall_identity_for_linear_inverse_partial_multi_tp[1-BINANCE_USDM-LONG] | 4 |
| LR-11 | good-loss overrun allowance sign flipped | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_good_bad_loss_truth_table[score0-realised0-NORMAL_LOSS-False-GOOD_LOSS] | 4 |
| N10 | manual trades not forced out of learning | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_manual_and_missing_quality_still_record_everything_but_are_excluded | 4 |
| BASE-extra | record base ignores unknown fields | src/trader_domain/lab_vocab.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_closed_manifest_has_no_generic_config_or_hard_limit_slot | 2 |
| BASE-bound | derived decimal allocation bound off by one | src/trader_domain/lab_vocab.py | KILLED | FAILED tests/unit/learn/test_record_base.py::test_derived_decimal_text_is_bounded_by_its_allocation_not_by_exchange_ranges | 4 |
