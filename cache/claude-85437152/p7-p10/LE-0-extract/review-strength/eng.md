# Reviewer mutation phase 'eng' (2026-10-29 12:22:24; Windows .venv; HYPOTHESIS_PROFILE=gate; scratch copies of C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-8 at a06a5a563; paths ['tests/unit/learn'])

Baseline: exit 0, 30.9 s: `204 passed in 29.65s`

| Id | Category | Mutation | File | Result | First failing test / summary | s |
|---|---|---|---|---|---|---|
| LM05 | engineer | fixed-n LCB swapped in for the EB e-process | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_worlds.py::test_eb_null_false_cross_and_naive_every_look_negative_control | 40.2 |
| LM17 | engineer | EB sigma from the last 20 observations | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_predictable_lambda_matches_the_prefix_moments_after_it_leaves_its_cap | 24.3 |
| LM20 | engineer | winsorisation removed from DecayedMoments | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 24.4 |
| LE1-k | engineer | CUSUM k sign flipped | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_one_observation_cannot_cross_cusum_even_for_fir_or_extreme_native_decimal[value0] | 24.1 |
| LE1-h | engineer | h not from Siegmund (textbook h = 5) | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_registration_takes_h_from_siegmund_and_the_clip_from_the_class_c_ratio | 12.0 |
| LM08 | engineer | e-LOND discoveries D not counted | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_e_lond_exact_threshold_table_and_discovery_credit | 17.5 |
| LE1-kish | engineer | Kish weights ignored in n_eff | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 17.7 |
| LE1-kish-w | engineer | Kish weights ignored in DecayedMoments | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 16.9 |
| LM20-clip | engineer | CUSUM increment clip removed | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_single_observation_cannot_cross_clipped_cusum | 9.9 |
| LE1-pen | engineer | EB variance penalty dropped from log E | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_eb_e_process_is_nonnegative_for_every_bounded_prefix | 12.7 |
| LE1-cs | engineer | CS running intersection removed | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_predictable_lambda_adapts_from_the_prefix_and_cs_intersection_never_widens | 14.1 |
| LM02 | engineer | a multiplier above 1 (factor ceiling 1 -> 2) | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_change_payloads_refuse_any_factor_above_the_class_c_ceiling_of_one[<lambda>0] | 2.2 |
| LM03 | engineer | structural clamp removed (cell discrete-set check) | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_bound_factors_take_only_their_discrete_values[<lambda>0] | 2.2 |
| LM03-min | engineer | m_learn_of defensive min() removed (expected equivalent) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 41.42s | 43.0 |
| LE2-bench | engineer | a bench field accepted in TradeOutcome | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_learn_properties_authority.py::test_training_example_field_names_exclude_balance_and_bench_recursively | 4.5 |
| LM26 | engineer | per-symbol LOOSEN accepted | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_downward_only_including_time_extension_and_human_restore | 2.3 |
| LM27 | engineer | direction-register miss treated as NEUTRAL | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_missing_parameter_register_is_loosen_not_neutral_and_cannot_apply | 2.2 |
| LE2-gate | engineer | LOOSEN accepted without a gate reference | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_declared_direction_cannot_disguise_a_loosen | 3.0 |
| LM28 | engineer | HOLD lets NEUTRAL through | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_hold_allows_tighten_but_blocks_neutral | 2.1 |
| LM30 | engineer | unreadable freeze state treated as OFF | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_unreadable_full_and_restore_freeze_refuse_changes[None] | 2.0 |
| LE2-layer | engineer | layer outside its payload accepted | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_missing_or_mismatched_capabilities_are_explicitly_refused[WORKING_LIMITS] | 2.2 |
| LE2-class | engineer | declared direction trusted over computed | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_declared_direction_cannot_disguise_a_loosen | 2.4 |
| LE2-step | engineer | 20 percent relative step cap removed | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_bounds_grid_step_relative_and_frequency_caps[updates3] | 2.3 |
| LE2-absent | engineer | unlisted symbol makes m_learn UNKNOWN again | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_adapt_view_book_scope_missing_factors_and_expiry | 2.1 |
| LE2-expired | engineer | expired throttle keeps its stored factor as old | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_an_expired_symbol_throttle_is_factor_one_and_a_new_one_is_a_tighten | 2.7 |
| LE2-delay | engineer | shortfall delay sign flipped | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_exact_shortfall_identity_for_linear_inverse_partial_multi_tp[1-BINANCE_USDM-LONG] | 13.6 |
| LR-11 | engineer | good-loss overrun allowance sign flipped | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_good_bad_loss_truth_table[score0-realised0-NORMAL_LOSS-False-GOOD_LOSS] | 16.5 |
| N10 | engineer | manual trades not forced out of learning | src/trader_domain/learn_records.py | KILLED | FAILED tests/unit/learn/test_records.py::test_manual_and_missing_quality_still_record_everything_but_are_excluded | 15.0 |
| BASE-extra | engineer | record base ignores unknown fields | src/trader_domain/lab_vocab.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_closed_manifest_has_no_generic_config_or_hard_limit_slot | 2.9 |
| BASE-bound | engineer | derived decimal allocation bound off by one | src/trader_domain/lab_vocab.py | KILLED | FAILED tests/unit/learn/test_record_base.py::test_derived_decimal_text_is_bounded_by_its_allocation_not_by_exchange_ranges | 12.0 |
