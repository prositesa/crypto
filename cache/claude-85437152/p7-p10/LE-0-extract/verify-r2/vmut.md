| Id | Finding | Result | First failure / summary | s |
|---|---|---|---|---|
| baseline | - | PASS | 416 passed in 31.11s | 32.4 |
| F1-env | F1 | KILLED | FAILED tests/unit/learn/test_worlds.py::test_the_exit_option_alone_selects_the_thorough_sizes_and_both_off_detectors | 1 failed, 415 passed in 39.08s | 40.4 |
| F1-off | F1 | KILLED | FAILED tests/unit/learn/test_worlds.py::test_gate_and_thorough_sizes_are_the_planned_ones[thorough] | 1 failed, 412 passed in 36.81s | 38.4 |
| F2-old-guard | F2 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_every_plan_5_4_transition_applies_with_its_direction[THROTTLED-ACTIVE-LOOSEN] | 1 failed, 33 passed in 5.00s | 6.4 |
| F2-no-T2A | F2 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_every_plan_5_4_transition_applies_with_its_direction[THROTTLED-ACTIVE-LOOSEN] | 1 failed, 33 passed in 2.10s | 3.5 |
| F2-add-O2T | F2 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_move_outside_plan_5_4_is_loosen_and_refused_even_with_a_gate[OFF-THROTTLED] | 1 failed, 46 passed in 1.60s | 3.3 |
| F2-T2A-tighten | F2 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_every_plan_5_4_transition_applies_with_its_direction[THROTTLED-ACTIVE-LOOSEN] | 1 failed, 33 passed in 1.82s | 3.2 |
| F2-retired-free | F2 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_move_outside_plan_5_4_is_loosen_and_refused_even_with_a_gate[RETIRED-ACTIVE] | 1 failed, 50 passed in 1.50s | 2.9 |
| R-A2 | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_regime_preference_moves_up_at_most_one_level | 1 failed, 99 passed in 1.80s | 3.2 |
| R-A4 | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate[CODE-UNDO-False] | 1 failed, 91 passed in 1.82s | 3.2 |
| R-A9 | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_stale_or_absent_execution_factor_is_refused | 1 failed, 101 passed in 1.86s | 3.4 |
| R-A10 | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_reference_slots_bind_their_exact_old_value[WEIGHTS-brain_weights_ref] | 1 failed, 102 passed in 1.87s | 3.4 |
| R-A11 | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_move_outside_plan_5_4_is_loosen_and_refused_even_with_a_gate[THROTTLED-THROTTLED] | 1 failed, 43 passed in 1.68s | 3.4 |
| R-A8-set | F3 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_bindings_are_distinct_canonical_and_acyclic[repeated-change-id] | 1 failed, 142 passed in 1.92s | 3.8 |
| R-R1 | F4 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_recorded_shortfall_binds_its_execution_inputs | 1 failed, 306 passed in 10.93s | 12.4 |
| R-R2 | F4 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[dq-fail] | 1 failed, 320 passed in 10.90s | 12.3 |
| R-R3 | F4 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_brain_probability_vector_is_complete_and_sums_to_one_hundred[sum-110] | 1 failed, 316 passed in 14.32s | 16.3 |
| R-R4 | F4 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_multiplier_chain_records_m_learn_once[no-m_learn] | 1 failed, 314 passed in 14.80s | 16.3 |
| R-R5 | F4 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_frozen_plan_entry_and_stop_bind_the_shortfall_risk[planned_entry-value0] | 1 failed, 307 passed in 15.62s | 17.3 |
| A01-code | F5 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate[CODE-UNDO-False] | 1 failed, 91 passed in 3.12s | 4.9 |
| A01-ai | F5 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate[AI-UNDO-False] | 1 failed, 93 passed in 2.46s | 4.4 |
| A02 | F5 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate[HUMAN-EFFECT-False] | 1 failed, 89 passed in 3.43s | 5.4 |
| A02-effect | F5 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate[HUMAN-EFFECT-False] | 1 failed, 89 passed in 3.96s | 5.6 |
| G-human-noconf | F5 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_human_undo_exception_requires_explicit_confirmation_but_is_only_a_candidate | 1 failed, 14 passed in 3.16s | 5.3 |
| A12 | F6 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_old_value_and_new_identity_bind_exactly[stale-old-value] | 1 failed, 110 passed in 3.83s | 5.9 |
| A33 | F6 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_stale_neutral_regime_proposal_cannot_raise_the_stored_factor | 1 failed, 100 passed in 3.95s | 6.0 |
| A35-ref | F6 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_reference_slots_bind_their_exact_old_value[WEIGHTS-brain_weights_ref] | 1 failed, 102 passed in 3.52s | 5.5 |
| A36 | F6 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_champion_change_names_the_actual_incumbent_and_its_own_lineage | 1 failed, 147 passed in 3.16s | 5.3 |
| A18 | F7 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_direction_follows_its_registered_raise_direction[TIGHTEN-new1-LOOSEN] | 1 failed, 117 passed in 4.09s | 6.2 |
| A19 | F7 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_direction_follows_its_registered_raise_direction[NEUTRAL-new5-NEUTRAL] | 1 failed, 121 passed in 3.98s | 6.3 |
| A23-row | F7 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_every_plan_5_4_transition_applies_with_its_direction[OFF-RETIRED-TIGHTEN] | 1 failed, 37 passed in 3.49s | 5.6 |
| A23-factor | F7 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_every_plan_5_4_transition_applies_with_its_direction[OFF-RETIRED-TIGHTEN] | 1 failed, 37 passed in 3.68s | 5.9 |
| A03 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_candidate_clocks_are_ordered[effect-before-manifest] | 1 failed, 96 passed in 3.38s | 5.1 |
| A04 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_candidate_clocks_are_ordered[cooldown-before-effect] | 1 failed, 97 passed in 3.25s | 4.9 |
| A05 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_candidate_clocks_are_ordered[probation-before-effect] | 1 failed, 98 passed in 3.53s | 5.4 |
| A07 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_throttle_has_a_real_bounded_expiry[10] | 1 failed, 17 passed in 2.98s | 4.9 |
| A08 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_symbol_throttle_of_exactly_fourteen_days_is_allowed | 1 failed, 19 passed in 2.34s | 3.8 |
| A09 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_downward_only_including_time_extension_and_human_restore | 1 failed, 15 passed in 2.37s | 3.9 |
| A10 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_exact_twenty_percent_step_and_exact_fifty_percent_frequency_rise_are_allowed | 1 failed, 109 passed in 2.71s | 4.7 |
| A11 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_exact_twenty_percent_step_and_exact_fifty_percent_frequency_rise_are_allowed | 1 failed, 109 passed in 3.00s | 5.1 |
| A11-step | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_bounds_grid_step_relative_and_frequency_caps[updates2] | 1 failed, 25 passed in 3.36s | 5.7 |
| A16 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_a_champion_change_names_the_actual_incumbent_and_its_own_lineage | 1 failed, 147 passed in 4.01s | 6.2 |
| A17 | F8 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_multiplier_query_cannot_borrow_another_familys_execution_factor | 1 failed, 157 passed in 3.03s | 4.9 |
| A20 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_param_spec_refuses_mixed_direction_and_off_grid_values[updates0-single registered direction] | 1 failed, 124 passed in 2.89s | 5.0 |
| A21 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_param_spec_refuses_mixed_direction_and_off_grid_values[updates1-grid] | 1 failed, 125 passed in 2.80s | 4.3 |
| A25 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_bindings_are_distinct_canonical_and_acyclic[unsorted-symbols] | 1 failed, 133 passed in 2.68s | 4.4 |
| A27 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_bindings_are_distinct_canonical_and_acyclic[duplicate-symbol] | 1 failed, 138 passed in 2.55s | 4.3 |
| A28 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_bindings_are_distinct_canonical_and_acyclic[own-parent] | 1 failed, 141 passed in 2.14s | 4.0 |
| A29 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_bindings_are_distinct_canonical_and_acyclic[repeated-change-id] | 1 failed, 142 passed in 2.34s | 3.8 |
| A31 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_evidence_snapshot_refuses_disordered_windows_bounds_and_reasons[updates0-window is ordered] | 1 failed, 148 passed in 2.78s | 4.9 |
| A32 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_proposer_provenance_is_complete_for_ai_and_absent_otherwise[AI-updates0-provenance] | 1 failed, 152 passed in 2.76s | 4.7 |
| A37 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_only_a_state_change_carries_both_states[REGIME-ACTIVE-ACTIVE] | 1 failed, 59 passed in 1.81s | 3.6 |
| A38-sorted | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_challenger_lists_are_non_empty_sorted_and_distinct[versions1] | 1 failed, 144 passed in 2.26s | 4.0 |
| A38-dup | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_challenger_lists_are_non_empty_sorted_and_distinct[versions2] | 1 failed, 145 passed in 2.39s | 3.9 |
| V01 | F9 | KILLED | FAILED tests/unit/learn/test_adapt.py::test_manifest_view_needs_a_native_book_and_native_lookups | 1 failed, 158 passed in 2.40s | 4.0 |
| R06 | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[quality-flag] | 1 failed, 319 passed in 11.93s | 13.6 |
| R07-unknown | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[dq-unknown] | 1 failed, 321 passed in 11.72s | 13.5 |
| R07-fail | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[dq-fail] | 1 failed, 320 passed in 11.88s | 13.5 |
| R08-fees | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[no-fees] | 1 failed, 322 passed in 11.96s | 13.5 |
| R08-funding | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[no-funding] | 1 failed, 323 passed in 12.55s | 14.2 |
| R09 | F10 | KILLED | FAILED tests/unit/learn/test_records.py::test_a_quality_tainted_or_cash_incomplete_example_is_recorded_but_excluded[no-ledger] | 1 failed, 324 passed in 12.45s | 13.9 |
| R14-entry | F11 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_frozen_plan_entry_and_stop_bind_the_shortfall_risk[planned_entry-value0] | 1 failed, 307 passed in 12.25s | 13.9 |
| R14-stop | F11 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_frozen_plan_entry_and_stop_bind_the_shortfall_risk[planned_stop-value1] | 1 failed, 308 passed in 11.71s | 13.8 |
| R16-side | F11 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_identity_side_and_instrument_bind_the_execution | 1 failed, 309 passed in 10.81s | 12.1 |
| R16-margin | F11 | KILLED | FAILED tests/unit/learn/test_records.py::test_the_identity_side_and_instrument_bind_the_execution | 1 failed, 309 passed in 10.95s | 12.7 |
| Q02 | F12 | KILLED | FAILED tests/unit/learn/test_seq.py::test_impossible_native_cusum_state_is_rejected_instead_of_becoming_an_alarm | 1 failed, 338 passed in 11.20s | 12.8 |
| Q03 | F12 | KILLED | FAILED tests/unit/learn/test_seq.py::test_tampered_eb_state_after_observations_is_refused | 1 failed, 346 passed in 11.29s | 13.1 |
| Q07-res | F12 | KILLED | FAILED tests/unit/learn/test_seq.py::test_tampered_eb_state_after_observations_is_refused | 1 failed, 346 passed in 11.10s | 12.8 |
| Q07-lam | F12 | KILLED | FAILED tests/unit/learn/test_seq.py::test_tampered_eb_state_after_observations_is_refused | 1 failed, 346 passed in 11.95s | 13.3 |
| Q07-wx | F12 | KILLED | FAILED tests/unit/learn/test_seq.py::test_tampered_eb_state_after_observations_is_refused | 1 failed, 346 passed in 12.11s | 13.5 |
| Q11 | F13 | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_single_observation_cannot_cross_any_clipped_design_cusum | 1 failed, 169 passed in 10.05s | 11.5 |
| Q11-wide | F13 | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_single_observation_cannot_cross_any_clipped_design_cusum | 1 failed, 169 passed in 9.22s | 10.9 |

Mutants: 71; KILLED 71; not killed: []
