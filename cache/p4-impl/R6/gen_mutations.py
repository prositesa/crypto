"""Scratch (P4-R6): write the R6 mutation table for .cache/p4-impl/mutate.py."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = "src/trader_domain/risk_sizing.py"
U = "tests/unit/risk/test_sizing.py::"
P = "tests/unit/risk/test_risk_math_properties.py::"

TABLE = [
    ("R6-M40", "M40 a factor above 1: the vol brake loses its upper clamp",
     "    ratio = min(reference / current, _ONE)\n", "    ratio = reference / current\n",
     [U + "test_vt02_the_vol_brake_is_the_ratio_clamped_to_the_floor_and_one",
      P + "test_vt02_vt03_the_vol_brake_is_the_clamped_ratio_and_falls_as_sigma_now_rises"]),
    ("R6-M41", "M41 the cold-start switch takes the larger Kelly after a loss (loss check dropped)",
     "        and not outcomes[-1].is_loss\n", "        and True\n",
     [U + "test_kl03_m41_the_cold_start_switch_never_takes_the_larger_kelly_after_a_loss",
      U + "test_kl07_the_raw_kelly_rises_after_a_small_loss_but_the_cap_does_not"]),
    ("R6-CLAMP", "the clamp removed: the computed value always replaces the cap",
     "    if computed <= old:\n        cap = computed\n", "    if True:\n        cap = computed\n",
     [U + "test_kl07_the_raw_kelly_rises_after_a_small_loss_but_the_cap_does_not",
      U + "test_kl03_m41_the_cold_start_switch_never_takes_the_larger_kelly_after_a_loss",
      P + "test_kl_one_more_loss_never_raises_the_kelly_cap"]),
    ("R6-T0", "t changed to 0 in the lower bound",
     "    lower = mu - t * _upper_root(var / count)\n", "    lower = mu - 0 * t * _upper_root(var / count)\n",
     [U + "test_kl02_t_is_not_zero_a_positive_mean_with_a_negative_bound_has_no_edge",
      U + "test_kl02_golden_kelly_on_the_lower_bound"]),
    ("R6-HIGH", "a step up without a new closed-equity high",
     "        and at_closed_equity_high is True\n", "        and True\n",
     [U + "test_kl06_no_step_up_without_the_week_the_new_high_or_after_a_loss"]),
    ("R6-STRESS", "the leverage search ignoring the stress share",
     "    if notional * move > stress_room:\n", "    if False:\n",
     [U + "test_lq03_the_stress_share_raises_the_leverage_isolated_bounds_the_loss",
      P + "test_lq03_lq05_the_leverage_is_the_smallest_feasible_and_never_enlarges_the_notional"]),
    ("R6-INVERSE", "the inverse requirement treated as linear (inverse wallet as a linear margin)",
     "    margin = quantity * scale * price if cs is None else quantity * cs / price\n",
     "    margin = quantity * scale * price if cs is None else quantity * cs\n",
     [U + "test_the_inverse_requirement_uses_the_inverse_liquidation"]),
    ("R6-O1", "RK-54 window boundary: < changed to <=",
     "        elif now - outcome.closed_utc_ns < window:\n",
     "        elif now - outcome.closed_utc_ns <= window:\n",
     [U + "test_rk54_a_loss_on_the_instrument_clips_a_reentry_within_the_window"]),
    ("R6-O2", "RK-55 side flipped",
     "    return sign * (mark - entry) < 0\n", "    return sign * (mark - entry) > 0\n",
     [U + "test_rk55_an_add_on_the_loss_side_of_the_combined_entry_averages_down"]),
    ("R6-O3", "stop sanity boundary: < changed to <=",
     "    if abs(entry - stop) / entry < max(noise, costs):\n",
     "    if abs(entry - stop) / entry <= max(noise, costs):\n",
     [U + "test_the_stop_is_too_tight_below_half_an_atr_or_four_round_trips"]),
    ("R6-O4", "liquidation requirement: B instead of B + 1 stop distances",
     "        (Fraction(limits.min_liq_buffer_ratio) + 1) * distance,\n",
     "        Fraction(limits.min_liq_buffer_ratio) * distance,\n",
     [U + "test_the_liquidation_requirement_is_the_largest_of_its_four_terms"]),
    ("R6-O5", "NO_EDGE in LIVE keeps the probe instead of zero",
     "        return Decimal(0), RiskCode.KELLY_NO_EDGE\n",
     "        return state.cap, RiskCode.KELLY_NO_EDGE\n",
     [U + "test_kl04_no_edge_is_zero_in_live"]),
    ("R6-O6", "the decay dropped: only the whole record counts",
     "        for window in (results, recent)\n", "        for window in (results,)\n",
     [U + "test_kl07_the_decay_takes_the_smaller_of_the_recent_and_the_whole_record"]),
    ("R6-O7", "an ADD may lower the held leverage",
     "        lowest = max(lowest, held)\n", "        lowest = lowest\n",
     [U + "test_lq06_an_add_keeps_at_least_the_held_leverage"]),
    ("R6-O8", "the step up loses its 25% bound",
     "        cap = min(computed, step, Fraction(terms.max_fraction))\n",
     "        cap = min(computed, Fraction(terms.max_fraction))\n",
     [U + "test_kl06_a_step_up_is_at_most_a_quarter_per_week_with_every_condition"]),
    ("R6-O9", "the brakes are ignored in the effective fraction",
     "    fraction = _ratio_down(base * brake)\n", "    fraction = _ratio_down(base)\n",
     [U + "test_ks07_the_effective_fraction_is_the_braked_minimum_and_names_its_binding",
      P + "test_ks07_the_brakes_only_reduce_and_the_fraction_is_the_braked_minimum"]),
    ("R6-O10", "a step up without the full week",
     "        now - state.last_step_utc_ns >= terms.step_up_period_s * NS_PER_S\n",
     "        now - state.last_step_utc_ns >= 0\n",
     [U + "test_kl06_no_step_up_without_the_week_the_new_high_or_after_a_loss",
      U + "test_kl06_a_decrease_applies_at_once_and_the_clamp_holds_without_a_step"]),
    ("R6-O11", "a new bucket ignores its book's pooled cap",
     "        value = min(value, _positive(pooled_cap, \"the pooled cap\"))\n",
     "        value = max(value, _positive(pooled_cap, \"the pooled cap\"))\n",
     [U + "test_kl03_a_new_bucket_starts_at_the_initial_fraction_or_its_book_below_it"]),
]

rows = [
    {"id": i, "edit": e, "path": SRC, "old": o, "new": n, "tests": t}
    for i, e, o, n, t in TABLE
]
(ROOT / ".cache" / "p4-impl" / "R6" / "mutations.json").write_text(
    json.dumps(rows, indent=1), encoding="utf-8"
)
source = (ROOT / SRC).read_text(encoding="utf-8")
for row in rows:
    count = source.count(row["old"])
    if count != 1:
        print("NOT UNIQUE", row["id"], count)
print(len(rows), "mutations written")
