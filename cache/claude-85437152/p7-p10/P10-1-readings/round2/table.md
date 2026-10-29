| case | mutant or fix | pytest summary | failed (first) |
|---|---|---|---|
| probes-main | none (main) | 3 failed, 10 passed in 1.13s | test_r2_a_late_pre_activation_trade_beyond_the_level_never_fires_at_the_next_trade |
| PREACT-main | none (main) | 1 failed in 0.50s | test_r2_a_late_pre_activation_trade_beyond_the_level_never_fires_at_the_next_trade |
| FIXPREACT-probe | FIX-PREACT | 1 passed in 0.63s | - |
| FIXPREACT-suite | FIX-PREACT | 386 passed in 60.58s (0:01:00) | - |
| FIXBTCAGE-probe | FIX-BTCAGE | 3 passed in 0.45s | - |
| FIXBTCAGE-suite | FIX-BTCAGE | 386 passed in 46.60s | - |
| R10-probe | R10 | 1 failed in 0.44s | test_rv_the_formula_tag_and_the_default_classifier_are_pinned |
| V05-probe | V05 | 6 failed in 0.42s | test_rv_btc_shock_without_a_ref_is_refused_in_every_block[1-arm] |
| P19-probe | P19 | 1 failed in 0.66s | test_rv_a_late_evaluation_inside_the_hour_of_margin_still_finds_its_4h_reference |
| P24-probe | P24 | 1 failed in 0.72s | test_r2_a_return_on_an_illiquid_stream_reads_a_reference_20_minutes_older_than_t_minus_w |
| R10-suite | R10 | 51 passed in 57.49s | - |
| V05-suite | V05 | 385 passed, 1 deselected in 57.14s | - |
| P19-suite | P19 | 386 passed in 48.52s | - |
| P14-suite | P14 | 386 passed in 42.99s | - |
