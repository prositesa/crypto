"""Scratch (P4-R5): write the R5 mutation table for .cache/p4-impl/mutate.py."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = "src/trader_domain/risk_stats.py"
U = "tests/unit/risk/test_stats.py::"
I = "tests/integration/risk/test_replay_volatility.py::"
P = "tests/unit/risk/test_risk_math_properties.py::"

TABLE = [
    ("M62", "upper tail: the best outcomes instead of the worst",
     "key=lambda t: (-losses[t], scenarios.days[t])", "key=lambda t: (losses[t], scenarios.days[t])",
     [U + "test_cv01_golden_cvar_on_minus_five_to_four", P + "test_cv01_the_fhs_cvar_is_the_mean_of_the_ceil_worst_losses"]),
    ("M63", "too few samples: min_1h_bars ignored",
     "if len(bars) < max(method.min_1h_bars, SEED_BARS + WARMUP_BARS + 1):",
     "if len(bars) < SEED_BARS + WARMUP_BARS + 1:",
     [U + "test_vt05_m63_fewer_bars_than_the_minimum_are_insufficient"]),
    ("M64", "NaN propagates: the finite check of the kernels dropped",
     "        if not math.isfinite(value):\n            raise _failure(\"a statistic met a NaN or an infinity\")",
     "        if False:\n            raise _failure(\"a statistic met a NaN or an infinity\")",
     [U + "test_vt01_a_kernel_never_returns_a_number_it_cannot_stand_behind", U + "test_vt01_quantize_ratio_refuses_what_has_no_decimal"]),
    ("M70", "forming bar read: closed flag and last-closed bound ignored",
     "not bar.closed or bar.timeframe is not timeframe or last is None or bar.open_time_ms > last",
     "bar.timeframe is not timeframe or last is None",
     [U + "test_vt05_m70_a_forming_bar_makes_the_series_incomplete", U + "test_vt07_the_forming_bar_never_reaches_a_number", I + "test_rp4_the_forming_bar_changes_the_atr_so_it_is_never_read"]),
    ("M71", "no floor on sigma_now",
     "sigma_now=max(measured, floor),", "sigma_now=measured,",
     [U + "test_m71_a_quiet_series_gets_the_family_floor"]),
    ("M72", "premium series accepted as prices",
     "    if any(bar.kind is not CandleKind.TRADE for bar in bars):\n        return VolQuality.UNRELIABLE\n    last = clock.last_closed(timeframe)\n    if any(\n        not bar.closed",
     "    if False:\n        return VolQuality.UNRELIABLE\n    last = clock.last_closed(timeframe)\n    if any(\n        not bar.closed",
     [U + "test_vt05_m72_premium_and_mark_bars_are_not_prices", I + "test_rp3_premium_index_klines_are_refused_as_prices"]),
    ("M73", "default sigma: no reading becomes the floor",
     "    if not readings:\n        return _no_estimate(series, VolQuality.INSUFFICIENT, floor)",
     "    if not readings:\n        readings = [float(floor)]",
     [U + "test_vt05_m73_no_daily_reading_is_insufficient_never_a_default_sigma"]),
    ("M-abs", "|rho| changed to rho",
     "measured.append(quantize_ratio(abs(rho)))", "measured.append(quantize_ratio(rho))",
     [U + "test_cr_rho_used_takes_the_absolute_value_of_a_negative_correlation"]),
    ("M-ceil", "ceil changed to floor in k",
     "return math.ceil(window * (1 - Fraction(alpha)))", "return math.floor(window * (1 - Fraction(alpha)))",
     [U + "test_cv01_golden_cvar_on_minus_five_to_four", U + "test_cv01_fhs_golden_on_the_captured_book_uses_k_ceil"]),
    ("M-shrink", "seasonal shrinkage removed",
     "raw.append((len(own) * ratio + shrinkage) / (len(own) + shrinkage))", "raw.append(ratio)",
     [U + "test_vt01_seasonal_profile_shrinks_each_hour_toward_one_with_n0_30"]),
    ("M-crash", "crash constant dropped from the stress move",
     "        crash_move(series.coin),\n    )", "        None,\n    )",
     [U + "test_cv04_the_crash_constant_is_present_even_on_a_calm_window"]),
    ("M-lambda", "wrong lambda in the 1h EWMA (0.94 for the half-life factor)",
     "path = _ewma(squares, method.ewma_lambda, SEED_BARS)", "path = _ewma(squares, 0.94, SEED_BARS)",
     [I + "test_vt09_the_captured_sigmas_replay_at_1e_9", U + "test_vol_estimate_agrees_with_the_plan_oracle_on_a_synthetic_series"]),
    ("A1", "D-18 add-on dropped",
     "addon=multiplier * sum(shorts.values(), Fraction(0)),", "addon=Fraction(0),",
     [U + "test_cv06_a_short_history_coin_adds_its_normal_tail_at_rho_one"]),
    ("A2", "bisection returns the infeasible end",
     "return _EXACT.multiply(Decimal(math.floor(low / step)), candidate.step)",
     "return _EXACT.multiply(Decimal(math.floor(high / step)), candidate.step)",
     [U + "test_cv02_the_answer_is_the_feasible_end_floored_to_the_step", U + "test_cv02_the_bisection_is_maximal_within_one_step"]),
    ("A3", "missing rho across groups 0.5 lowered to 0.4",
     "MISSING_RHO_ACROSS_GROUPS: Final = Decimal(\"0.5\")", "MISSING_RHO_ACROSS_GROUPS: Final = Decimal(\"0.4\")",
     [U + "test_cr05_a_missing_rho_is_one_within_a_group_and_a_half_across"]),
    ("A4", "ISOLATED stress loss not bounded by the margin",
     "return _money_up(min(notional * move, notional / leverage) + fees)", "return _money_up(notional * move + fees)",
     [U + "test_position_stress_loss_goldens", P + "test_the_stress_loss_is_the_sum_of_the_plan_terms_rounded_up"]),
    ("A5", "stale gate removed",
     "    if not _fresh(bars, Timeframe.H1, clock):\n        return VolQuality.STALE",
     "    if False:\n        return VolQuality.STALE",
     [U + "test_vt05_a_series_that_stopped_before_the_last_closed_bar_is_stale"]),
    ("A6", "same coin no longer forced to rho 1",
     "    if first.coin == second.coin:\n        return MISSING_RHO_SAME_GROUP",
     "    if False:\n        return MISSING_RHO_SAME_GROUP",
     [U + "test_cr02_the_same_coin_is_one_bet_with_rho_one"]),
    ("A7", "scenario floor -0.99 removed",
     "max(SCENARIO_FLOOR, quantize_ratio(z * scale))", "quantize_ratio(z * scale)",
     [U + "test_fhs_scenario_uses_the_sigma_known_the_day_before_and_the_floor"]),
    ("A8", "z uses the sigma of the same day (look-ahead)",
     "known = variances[index - 1]", "known = variances[index]",
     [U + "test_fhs_scenario_uses_the_sigma_known_the_day_before_and_the_floor"]),
    ("A9", "zero-range share gate removed",
     "    if not _zero_range_share_ok(bars, method):\n        return VolQuality.UNRELIABLE",
     "    if False:\n        return VolQuality.UNRELIABLE",
     [U + "test_vt05_more_than_a_fifth_of_zero_range_bars_in_the_last_168_is_unreliable"]),
    ("A10", "union of clusters below the threshold",
     "        if value >= threshold:\n            a, b = root(first), root(second)",
     "        if value > threshold:\n            a, b = root(first), root(second)",
     [U + "test_clusters_join_at_the_threshold_and_not_below"]),
    ("A11", "normal floor dropped from cvar_used",
     "        return max(self.tail.value, self.normal) + self.addon", "        return self.tail.value + self.addon",
     [U + "test_cv06_a_short_history_coin_adds_its_normal_tail_at_rho_one", P + "test_cv02_the_cvar_bisection_is_maximal_within_one_step"]),
    ("A12", "hedge credit: signed notionals in the portfolio sigma",
     "scaled = {c: abs(v) * Fraction(scenarios.sigmas[c]) for c, v in exposures.items() if v}",
     "scaled = {c: v * Fraction(scenarios.sigmas[c]) for c, v in exposures.items() if v}",
     [U + "test_the_normal_floor_gives_no_hedge_credit"]),
]

source = (ROOT / SRC).read_text(encoding="utf-8")
rows = []
for ident, edit, old, new, tests in TABLE:
    assert source.count(old) == 1, (ident, source.count(old))
    rows.append({"id": ident, "edit": edit, "path": SRC, "old": old, "new": new, "tests": tests})
(ROOT / ".cache/p4-impl/R5/mutations.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
print(len(rows))
