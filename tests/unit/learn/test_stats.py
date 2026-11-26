"""LE1 independent exact statistics/unknown/domain/window examples."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from trader_domain.learn_stats import (
    LEARN_CTX,
    DecayedMoments,
    Observation,
    bounds,
    conservative_mean,
    dersimonian_laird_n0,
    design_effect,
    hac_factor,
    n_eff,
    n_required_fixed,
    normal_cdf,
    normal_quantile,
    shrink,
    wilson,
    winsor,
)

D = Decimal
DAY_NS = 86_400_000_000_000


def test_context_precision_rounding_and_fatal_traps_are_explicit() -> None:
    assert LEARN_CTX.prec == 34
    assert LEARN_CTX.rounding == "ROUND_HALF_EVEN"
    assert all(
        trapped
        for error, trapped in LEARN_CTX.traps.items()
        if error.__name__ in {"DivisionByZero", "InvalidOperation", "Overflow", "FloatOperation"}
    )


@pytest.mark.parametrize("value", [0.5, True, "0.5", D("NaN"), D("Infinity")])
def test_statistics_never_convert_native_corruption(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        winsor(value)


def test_winsor_clips_finite_extremes_without_allocating_or_changing_unknown() -> None:
    assert winsor(D("1e1000000")) == D(3)
    assert winsor(D("-1e1000000")) == D(-3)
    assert winsor(D("0.125")) == D("0.125")


def test_kish_and_dependence_corrections_match_fraction_oracle() -> None:
    weights = (D(1), D(2), D(3))
    exact = Fraction(6 * 6, 1 + 4 + 9) / 2 / 3
    expected = D(exact.numerator) / D(exact.denominator)
    assert n_eff(weights, deff=D(2), hac=D(3)) == expected.quantize(D("1e-12"))
    assert n_eff(weights, deff=None, hac=D(1)) is None
    assert n_eff((D(0),), deff=D(1), hac=D(1)) is None
    with pytest.raises(ValueError, match="increase"):
        n_eff(weights, deff=D("0.9"), hac=D(1))


def test_cluster_ratio_and_hac_use_actual_labels_and_order() -> None:
    values = (D(-1), D(-1), D(1), D(1))
    assert design_effect(values, ("a", "a", "b", "b")) == D(3)
    assert design_effect(values, ("a",) * 4) is None
    assert hac_factor(values, lags=1) == D("1.25")
    assert hac_factor(values, lags=None) is None
    assert hac_factor(values, lags=4) is None
    assert hac_factor(values, lags=0) == D(1)


def test_online_long_medium_recent_windows_preserve_exact_half_life_and_boundaries() -> None:
    state = DecayedMoments(half_life_ns=60 * DAY_NS, max_window_observations=10)
    state.update(Observation(0, "a", D(1)))
    state.update(Observation(60 * DAY_NS, "b", D(3)))
    long, medium, recent = state.snapshot()
    assert long.mean == D(2)
    assert medium.mean == D("2.333333333333")
    assert medium.kish == D("1.8")
    assert recent.count == 1
    assert recent.variance is None
    state.advance(74 * DAY_NS)
    assert state.snapshot()[2].count == 1
    state.advance(74 * DAY_NS + 1)
    assert state.snapshot()[2].count == 0
    assert state.snapshot()[0].count == 2


def test_every_observation_is_winsorised_at_3r_before_it_reaches_any_window() -> None:
    state = DecayedMoments(half_life_ns=60 * DAY_NS, max_window_observations=10)
    state.update(Observation(0, "a", D(100)))
    state.update(Observation(1, "b", D(1)))
    long, medium, recent = state.snapshot()
    assert long.mean == D(2)
    assert long.variance == D(2)
    assert medium.mean is not None
    assert recent.mean is not None
    assert max(medium.mean, recent.mean) < D(3)


def test_window_capacity_is_not_silent_pruning_or_a_partial_update() -> None:
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=1)
    state.update(Observation(0, "a", D(1)))
    before = state.snapshot()
    with pytest.raises(ValueError, match="capacity"):
        state.update(Observation(1, "b", D(2)))
    assert state.snapshot() == before
    state.update(Observation(91 * DAY_NS, "b", D(2)))
    assert state.snapshot()[0].count == 2
    assert state.snapshot()[1].count == 1


def test_canonical_time_order_and_native_corruption_are_not_repaired() -> None:
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=10)
    state.update(Observation(2, "b", D(1)))
    with pytest.raises(ValueError, match="order"):
        state.update(Observation(2, "a", D(2)))
    bad = Observation(3, "c", D(2))
    object.__setattr__(bad, "value", 2.0)
    with pytest.raises(TypeError, match="native Decimal"):
        state.update(bad)


def test_dl_worked_example_estimates_tau_and_n0_with_explicit_bounds() -> None:
    result = dersimonian_laird_n0(
        (D(0), D(1), D(2)),
        (D(1),) * 3,
        within_variance=D(100),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    )
    # Q=2, df=2, tau=0: infinite prior strength is capped at the supplied1000.
    assert result.tau_squared == D(0)
    assert result.n0 == D(1000)
    assert result.used_default is False
    positive = dersimonian_laird_n0(
        (D(0), D(2), D(4)),
        (D(1),) * 3,
        within_variance=D(600),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    )
    assert positive.tau_squared == D(3)
    assert positive.n0 == D(200)
    missing = dersimonian_laird_n0(
        (), (), within_variance=D(1), minimum=D(50), maximum=D(1000), fallback=D(180)
    )
    assert missing.used_default is True
    assert missing.tau_squared is None


def test_shrinkage_bounds_and_wilson_have_independent_simple_goldens() -> None:
    estimate = shrink(D(1), D(2), D(4), D(0), D(12))
    assert estimate.mean == D("0.25")
    assert estimate.standard_error == D("0.5")
    interval = bounds(estimate.mean, estimate.standard_error)
    assert (interval.lower, interval.upper) == (D("-0.3908"), D("0.8908"))
    assert wilson(0, 0) is None
    zero = wilson(0, 1)
    one = wilson(1, 1)
    assert zero is not None
    assert one is not None
    assert zero.lower == D(0)
    assert one.upper == D(1)


def test_opposite_sign_and_missing_history_never_becomes_recent_only_evidence() -> None:
    assert conservative_mean(D("-0.2"), D("0.1")) == D("0.1")
    assert conservative_mean(D("-0.1"), D("0.2")) == D("-0.1")
    assert conservative_mean(None, D("0.2")) is None
    assert conservative_mean(D(0), D("0.2")) == D(0)


@pytest.mark.parametrize(
    ("probability", "expected"),
    [
        (D("0.5"), D(0)),
        (D("0.95"), D("1.644853626951")),
        (D("0.8"), D("0.841621233573")),
        (D("0.05"), D("-1.644853626951")),
    ],
)
def test_normal_quantiles_match_independent_published_values(
    probability: Decimal, expected: Decimal
) -> None:
    assert normal_quantile(probability) == expected


def test_fixed_n_rounds_up_and_is_not_an_anytime_or_calendar_gate() -> None:
    assert n_required_fixed(D("0.2"), D("1.3"), D("0.05"), D("0.8")) == 262
    assert n_required_fixed(D(0), D(1), D("0.05"), D("0.8")) is None
    assert n_required_fixed(D("0.2"), D(0), D("0.05"), D("0.8")) is None
    with pytest.raises(ValueError, match="domain"):
        normal_quantile(D("1e-100"))


def test_design_effect_and_hac_factor_are_floored_at_one() -> None:
    # PLAN 5.2: DEFF_hat floored at 1. Cluster sums cancel to 0 here, so the raw ratio is 0.
    assert design_effect((D(-1), D(1), D(-1), D(1)), ("a", "a", "b", "b")) == D(1)
    # Alternating values: negative lag-1 autocovariance gives a raw HAC ratio below one.
    assert hac_factor((D(1), D(-1), D(1), D(-1)), lags=1) == D(1)
    assert design_effect((D(1), D(1)), ("a", "b")) == D(1)
    with pytest.raises(ValueError, match="cluster identities"):
        design_effect((D(1), D(2)), ("a",))


def _dl(within: str, variances: tuple[Decimal, ...] = (D(1),) * 3) -> Decimal:
    return dersimonian_laird_n0(
        tuple(D(2 * index) for index in range(len(variances))),
        variances,
        within_variance=D(within),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    ).n0


def test_dersimonian_laird_prior_is_clamped_to_its_explicit_bounds() -> None:
    # Means 0, 2, 4 with unit variances: tau^2 = 3, so n0 = within/3 before the clamp.
    assert _dl("600") == D(200)
    assert _dl("30") == D(50)
    assert _dl("6000") == D(1000)


def test_a_nonpositive_cell_variance_falls_back_to_the_explicit_default() -> None:
    result = dersimonian_laird_n0(
        (D(0), D(2)),
        (D(1), D(0)),
        within_variance=D(100),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    )
    assert (result.n0, result.tau_squared, result.used_default) == (D(180), None, True)
    with pytest.raises(ValueError, match="explicit prior bounds"):
        dersimonian_laird_n0(
            (D(0),), (D(1),), within_variance=D(1), minimum=D(50), maximum=D(40), fallback=D(45)
        )


def test_window_capacity_counts_an_item_exactly_at_the_window_edge() -> None:
    # The medium window is 90 days: an item at 0 is still inside it at exactly 90 days.
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=1)
    state.update(Observation(0, "a", D(1)))
    with pytest.raises(ValueError, match="capacity"):
        state.update(Observation(90 * DAY_NS, "b", D(2)))
    state.update(Observation(90 * DAY_NS + 1, "b", D(2)))
    assert state.snapshot()[1].count == 1


def test_exchange_time_cannot_regress() -> None:
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=10)
    state.update(Observation(10, "a", D(1)))
    before = state.snapshot()
    with pytest.raises(ValueError, match="regressed"):
        state.advance(5)
    assert state.snapshot() == before
    state.advance(10)
    assert state.snapshot() == before


def test_negative_kish_weights_and_impossible_wilson_counts_are_refused() -> None:
    with pytest.raises(ValueError, match="negative"):
        n_eff((D(1), D(-1), D(2)), deff=D(1), hac=D(1))
    with pytest.raises(ValueError, match="Wilson"):
        wilson(3, 2)
    with pytest.raises(ValueError, match="Wilson"):
        wilson(1, 2, z=D(0))
    interval = wilson(2, 2)
    assert interval is not None
    assert interval.upper == D(1)


@pytest.mark.parametrize(
    ("z", "expected"),
    [
        (D(0), D("0.5")),
        (D(1), D("0.841344746069")),
        (D(-1), D("0.158655253931")),
        (D("1.959963984540"), D("0.975")),
        (D("-1.644853626951"), D("0.05")),
        (D(4), D("0.999968328758")),
        (D(16), D(1)),
        (D(-16), D(0)),
        (D("1e1000"), D(1)),
    ],
)
def test_normal_cdf_matches_independent_published_values(z: Decimal, expected: Decimal) -> None:
    # Published standard-normal values (Abramowitz and Stegun 26.2; Phi(4) = 0.99996832875817).
    assert abs(normal_cdf(z) - expected) <= D("1e-12")


def test_ambient_decimal_precision_cannot_change_product_statistics() -> None:
    expected = shrink(D("0.2"), D("1.3"), D(40), D("0.01"), D(180))
    with localcontext() as context:
        context.prec = 3
        assert shrink(D("0.2"), D("1.3"), D(40), D("0.01"), D(180)) == expected
        assert n_required_fixed(D("0.2"), D("1.3"), D("0.05"), D("0.8")) == 262
