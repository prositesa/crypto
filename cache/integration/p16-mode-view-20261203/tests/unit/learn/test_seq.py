"""LE1 primary-equation goldens, deliberate invalid states and diagnostic boundaries."""

import json
import os
import sys
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest

import trader_domain
from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.learn.support.kernel import bounded_stream, kernel_fingerprint
from trader_domain.learn_seq import (
    CUSUM_CLIP_RATIO,
    CusumState,
    EbEProcess,
    ELondBudget,
    MixtureEta,
    h_for_arl0,
    siegmund_arl,
)
from trader_domain.learn_stats import LEARN_CTX, quantize

if TYPE_CHECKING:
    from collections.abc import Callable

D = Decimal
# The children import the very sources this process imported, whatever is installed.
_SOURCE_ROOT: Final = str(Path(trader_domain.__file__).resolve().parent.parent)
KERNEL_GOLDEN: Final = "89cbb04e9f7ee3fe27ea1540d40d5906ce7114803d1b87d79e57d8bc9b6d572e"


def test_siegmund_literal_design_table_and_zero_drift_limit() -> None:
    with localcontext(LEARN_CTX):
        slow = D("0.15") / (2 * D("1.3"))
        fast = D("0.6") / (2 * D("1.3"))
    assert abs(h_for_arl0(slow, D(600)) - D("15.6")) < D("0.1")
    assert abs(h_for_arl0(slow, D(2000)) - D("23.5")) < D("0.1")
    assert abs(h_for_arl0(fast, D(2000)) - D("10.5")) < D("0.1")
    assert siegmund_arl(D(0), D(2)) == D("10.023556")
    assert siegmund_arl(D("1e-30"), D(2)) == D("10.023556")


def _cusum(*, fir: bool = False) -> CusumState:
    return CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600), fir=fir
    )


# PLAN 5.3 design detectors at sigma 1.3R and mu_ref +0.10R: (mu_bad, ARL0).
DESIGN_DETECTORS: Final = {
    "slow-throttle": (D("-0.05"), D(600)),
    "slow-off": (D("-0.05"), D(2000)),
    "fast-off": (D("-0.5"), D(2000)),
}


@cache
def _design(name: str, *, upper: bool, fir: bool) -> CusumState:
    mu_bad, arl0 = DESIGN_DETECTORS[name]
    return CusumState.register(
        mu_ref=D("0.1"), mu_bad=mu_bad, sigma_ref=D("1.3"), arl0=arl0, upper=upper, fir=fir
    )


@pytest.mark.parametrize("detector", tuple(DESIGN_DETECTORS))
@pytest.mark.parametrize("value", [D("-1e1000000"), D("1e1000000"), D(-1000), D(1000)])
def test_one_observation_cannot_cross_any_design_cusum_even_for_fir_or_extreme_native_decimal(
    detector: str, value: Decimal
) -> None:
    # The fast OFF detector has the smallest h (about 10.5): the clip must hold there too.
    for fir in (False, True):
        for upper in (False, True):
            state = _design(detector, upper=upper, fir=fir).update(value)
            assert state.alarm is False
            assert state.score <= state.h


def test_impossible_native_cusum_state_is_rejected_instead_of_becoming_an_alarm() -> None:
    state = _cusum()
    with pytest.raises(ValueError, match="state"):
        replace(state, score=state.h * 2)
    # After observations the zero-start rule no longer answers: the clipped bound must.
    observed = state.update(D(0))
    with pytest.raises(ValueError, match="clipped-increment bound"):
        replace(observed, score=state.h * 2)
    with pytest.raises(ValueError, match="invalid native CUSUM state"):
        replace(state, sigma_ref=D("0.4"))


def test_the_cusum_alarms_only_strictly_above_h() -> None:
    # PLAN 5.4: THROTTLE when "slow S > h".
    state = _cusum()
    assert replace(state, score=state.h, observations=10).alarm is False
    with localcontext(LEARN_CTX):
        above = state.h + D("1e-12")
    assert replace(state, score=above, observations=10).alarm is True


def test_registration_floors_sigma_ref_at_half_r() -> None:
    # PLAN 5.3: sigma_ref "floored at 0.5R"; k then uses the floored sigma.
    state = CusumState.register(mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("0.3"), arl0=D(600))
    assert state.sigma_ref == D("0.5")
    assert state.k == D("0.15")
    with pytest.raises(ValueError, match="real adverse shift"):
        CusumState.register(mu_ref=D("0.1"), mu_bad=D("0.1"), sigma_ref=D(1), arl0=D(600))


def test_an_infeasible_arl0_target_or_reference_is_refused() -> None:
    with localcontext(LEARN_CTX):
        k = D("0.15") / D("2.6")
    # The ARL at h = 0 is about 1.4 observations: a target of 1 cannot be met by any h >= 0.
    with pytest.raises(ValueError, match="feasible"):
        h_for_arl0(k, D(1))
    with pytest.raises(ValueError, match="feasible"):
        h_for_arl0(D(0), D(600))
    with pytest.raises(ValueError, match="negative"):
        siegmund_arl(-k, D(-1))
    assert h_for_arl0(k, D(2)) > 0


def test_cusum_real_adverse_stream_alarms_and_upper_recovery_is_distinct() -> None:
    state = _cusum()
    for _ in range(200):
        state = state.update(D("-0.5"))
    assert state.alarm
    recovery = CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600), upper=True
    )
    for _ in range(200):
        recovery = recovery.update(D("0.5"))
    assert recovery.alarm


def test_eb_matches_independent_fraction_primary_equations_step_by_step() -> None:
    # Fraction atanhrational oracle, primary v7 eq13-15; saved independently beforeproduct.
    golden = (
        ("0.25", "0.15625", "-0.534073590280", "0.159073590280"),
        ("0.5", "0.1875", "-0.516989168410", "0.516989168410"),
        ("0.4375", "0.1494140625", "-0.744257565980", "0.556757565980"),
        ("0.5", "0.13203125", "-0.618895687183", "0.618895687183"),
        ("0.5", "0.110026041667", "-0.618895687183", "0.618895687183"),
    )
    state = EbEProcess(alpha=D("0.05"))
    for value, expected in zip((D(0), D(1), D("0.25"), D("0.75"), D("0.5")), golden, strict=True):
        state = state.update(value)
        assert state.regularized_mean == D(expected[0])
        assert state.regularized_variance == D(expected[1])
        assert quantize(state.log_e) == D(expected[2])
        assert quantize(state.penalty) == D(expected[3])
        assert state.last_lambda == D("0.75")


def test_predictable_lambda_adapts_from_the_prefix_and_cs_intersection_never_widens() -> None:
    state = EbEProcess(alpha=D("0.05"))
    lower, upper = D(0), D(1)
    for index in range(300):
        previous = state
        state = state.update(D(index % 2))
        assert state.confidence_sequence.lower >= lower
        assert state.confidence_sequence.upper <= upper
        lower, upper = state.confidence_sequence.lower, state.confidence_sequence.upper
        if index == 299:
            assert state.last_lambda < D("0.75")
            assert previous.observations == 299
    assert state.crossed() is False


def test_impossible_zero_observation_eb_state_cannot_inject_winning_evidence() -> None:
    with pytest.raises(ValueError, match="state"):
        EbEProcess(alpha=D("0.05"), log_e=D(100))


def test_tampered_eb_state_after_observations_is_refused() -> None:
    state = EbEProcess(alpha=D("0.05")).update(D("0.5"))
    # A forged log E would be a forged discovery: it must match its accumulated equation.
    with pytest.raises(ValueError, match="accumulated equation"):
        replace(state, log_e=D(100))
    tampers: tuple[Callable[[], EbEProcess], ...] = (
        lambda: replace(state, last_lambda=D("0.9")),
        lambda: replace(state, residual_square_sum=D(5)),
        lambda: replace(state, weight_sum=D(10)),
        lambda: replace(state, weighted_x=D("0.8")),
    )
    for tamper in tampers:
        with pytest.raises(ValueError, match="bounded-observation sums"):
            tamper()
    with pytest.raises(ValueError, match="observation state is inconsistent"):
        replace(state, sum_x=D(2))


def test_log_e_exactly_at_ln_one_over_alpha_crosses() -> None:
    # Ville: discovery when E >= 1/alpha, so log E = ln(1/alpha) is a crossing.
    with localcontext(LEARN_CTX):
        level = quantize((1 / D("0.05")).ln())
        state = EbEProcess(
            alpha=D("0.05"),
            observations=10,
            sum_x=D(5),
            residual_square_sum=D(1),
            weighted_x=D("3.75") + level,
            weight_sum=D("7.5"),
            log_e=level,
            last_lambda=D("0.75"),
        )
        below = replace(state, weighted_x=state.weighted_x - D("1e-12"), log_e=level - D("1e-12"))
    assert state.crossed() is True
    assert below.crossed() is False
    assert state.crossed(alpha=D("0.1")) is True
    assert state.crossed(alpha=D("0.01")) is False
    with pytest.raises(ValueError, match="between0and1"):
        state.crossed(alpha=D(1))


def test_large_evidence_keeps_log_value_when_display_number_is_unrepresentable() -> None:
    state = EbEProcess(alpha=D("0.05"))
    for _ in range(200):
        state = state.update(D(1))
    assert state.crossed()
    assert state.e_value() is None
    assert state.log_e > D(50)


@pytest.mark.parametrize("value", [0.5, True, "0.5", D("NaN"), D(-1), D(2)])
def test_eb_rejects_corrupt_native_observations_without_coercion(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        EbEProcess(alpha=D("0.05")).update(value)


def test_e_lond_exact_threshold_table_and_discovery_credit() -> None:
    budget = ELondBudget(alpha=D("0.1"))
    for threshold in (20, 60, 120, 200):
        assert budget.next_threshold == D(threshold)
        budget, passed = budget.advance(log_e_value=D(-100))
        assert passed is False
    with localcontext(LEARN_CTX):
        first, passed = ELondBudget(alpha=D("0.1")).advance(log_e_value=D(20).ln())
    assert passed
    assert first.discoveries == 1
    assert first.next_threshold == D(30)


def test_e_lond_rejects_corrupt_counts_and_exhausted_resolution_never_approves() -> None:
    with pytest.raises(ValueError, match="budget state"):
        ELondBudget(alpha=D("0.1"), tests=1, discoveries=2)
    budget = ELondBudget(alpha=D("0.1"), tests=1_000_000)
    assert budget.next_threshold is None
    _, passed = budget.advance(log_e_value=D(1000))
    assert passed is False


def test_mixture_boundary_is_diagnostic_with_explicit_rho_and_unknown_eta() -> None:
    estimate = MixtureEta(alpha=D("0.05"), rho=D(1))
    with localcontext(LEARN_CTX):
        expected = (D(2) * (D(2) / D("0.0025")).ln()).sqrt()
    assert estimate.boundary(D(1)) == quantize(expected)
    needed = estimate.n_needed(mu=D("0.2"), sd=D("1.3"), observed=10, maximum=100_000)
    assert needed is not None
    assert needed > 0
    assert estimate.n_needed(mu=D(0), sd=D(1), observed=0, maximum=100_000) is None
    assert estimate.days(needed, observations_per_day=D(0)) is None
    assert estimate.days(20, observations_per_day=D(10)) == D(2)


def test_mixture_need_is_unknown_without_variance_edge_or_search_room() -> None:
    estimate = MixtureEta(alpha=D("0.05"), rho=D(1))
    assert estimate.n_needed(mu=D("0.2"), sd=D(0), observed=0, maximum=1000) is None
    assert estimate.n_needed(mu=D("-0.1"), sd=D(1), observed=0, maximum=1000) is None
    assert estimate.n_needed(mu=D("0.01"), sd=D("1.3"), observed=0, maximum=10) is None
    with pytest.raises(ValueError, match="search bound/sd"):
        estimate.n_needed(mu=D("0.2"), sd=D(-1), observed=0, maximum=1000)
    with pytest.raises(ValueError, match="search bound/sd"):
        estimate.n_needed(mu=D("0.2"), sd=D(1), observed=0, maximum=0)


def _fraction_ln2() -> Fraction:
    """ln 2 = 2 atanh(1/3) as an exact partial sum; 80 terms leave an error below 1e-75."""
    third = Fraction(1, 3)
    return 2 * sum((third ** (2 * k + 1) / (2 * k + 1) for k in range(80)), Fraction())


def _decimal(value: Fraction) -> Decimal:
    context = Context(prec=60, rounding=ROUND_HALF_EVEN)
    return (context.divide(D(value.numerator), D(value.denominator))).quantize(D("1e-12"))


def test_eb_golden_is_reproduced_by_an_inline_fraction_oracle_of_eq13_to_15() -> None:
    # While lambda sits at its 0.75 cap, psi_E = (-ln(1/4) - 3/4)/4 = (2 ln2 - 3/4)/4 exactly,
    # so log E and the penalty are rationals in ln2: no product helper enters the oracle.
    psi = (2 * _fraction_ln2() - Fraction(3, 4)) / 4
    cap = Fraction(3, 4)
    state = EbEProcess(alpha=D("0.05"))
    xs = (Fraction(0), Fraction(1), Fraction(1, 4), Fraction(3, 4), Fraction(1, 2))
    total = log_e = penalty = residuals = Fraction()
    for t, x in enumerate(xs, 1):
        previous_mean = (Fraction(1, 2) + total) / t
        variance_term = 4 * (x - previous_mean) ** 2
        log_e += cap * (x - Fraction(1, 2)) - variance_term * psi
        penalty += variance_term * psi
        total += x
        mean = (Fraction(1, 2) + total) / (t + 1)
        residuals += (x - mean) ** 2
        state = state.update(D(x.numerator) / D(x.denominator))
        assert state.last_lambda == D("0.75")
        assert quantize(state.log_e) == _decimal(log_e)
        assert quantize(state.penalty) == _decimal(penalty)
        assert state.regularized_mean == _decimal(mean)
        assert state.regularized_variance == _decimal((Fraction(1, 4) + residuals) / (t + 1))


def test_predictable_lambda_matches_the_prefix_moments_after_it_leaves_its_cap() -> None:
    # Oracle: exact Fraction prefix moments (eq. 13-15 definitions), then the plain Decimal
    # formula of PLAN 5.5 for lambda_t; the product keeps running Decimal sums instead.
    alpha = D("0.05")
    state = EbEProcess(alpha=alpha)
    total = residuals = Fraction()
    below_cap = 0
    for t, value in enumerate(bounded_stream(), 1):
        x = Fraction(value)
        variance = (Fraction(1, 4) + residuals) / t
        with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
            raw = (
                2
                * (2 / alpha).ln()
                / (D(variance.numerator) / D(variance.denominator) * t * D(t + 1).ln())
            ).sqrt()
        expected = min(D("0.75"), raw)
        state = state.update(value)
        assert quantize(state.last_lambda) == quantize(expected), t
        below_cap += int(expected < D("0.75"))
        total += x
        residuals += (x - (Fraction(1, 2) + total) / (t + 1)) ** 2
    assert below_cap > 40


def test_registration_takes_h_from_siegmund_and_the_clip_from_the_class_c_ratio() -> None:
    state = _cusum()
    assert D("0.5") == CUSUM_CLIP_RATIO
    assert state.h == h_for_arl0(state.k, D(600))
    assert abs(state.h - D("15.6")) < D("0.1")
    # A huge adverse value moves the score by exactly h x ratio - k, the clipped maximum.
    with localcontext(LEARN_CTX):
        expected = quantize(state.h * CUSUM_CLIP_RATIO - state.k)
    assert state.update(D(-1000)).score == expected
    assert _cusum(fir=True).score == quantize(state.h / 2)


def _child_output(seed: str) -> dict[str, Any]:
    # No -I: it implies -E, which would discard PYTHONHASHSEED (house rule, risk D3).
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTHON")
    }
    environment["PYTHONHASHSEED"] = seed
    environment["PYTHONPATH"] = os.pathsep.join((_SOURCE_ROOT, str(PROJECT_ROOT)))
    code = (
        "import json, os, sys; "
        "from tests.unit.learn.support.kernel import kernel_fingerprint; "
        "print(json.dumps({'seed': os.environ['PYTHONHASHSEED'], "
        "'randomized': sys.flags.hash_randomization, 'str_hash': hash('learning-kernel'), "
        "'fingerprint': kernel_fingerprint()}))"
    )
    compile(code, "<isolated-codec>", "exec")
    done = run_owned(
        [sys.executable, "-s", "-P", "-B", "-c", code],
        cwd=PROJECT_ROOT,
        env=environment,
        encoding="utf-8",
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert done.returncode == 0, done.stderr
    result: dict[str, Any] = json.loads(done.stdout)
    return result


def test_kernel_golden_hash_in_this_process() -> None:
    assert kernel_fingerprint() == KERNEL_GOLDEN


def test_kernel_hash_is_identical_in_fresh_processes_with_different_hash_seeds() -> None:
    zero, other = _child_output("0"), _child_output("4242")
    # The seeds really applied (a -I or -E child would ignore them and differ at random).
    assert (zero["seed"], other["seed"]) == ("0", "4242")
    # Seed 0 switches randomisation off; any other fixed seed keeps it on with that seed.
    assert (zero["randomized"], other["randomized"]) == (0, 1)
    assert zero["str_hash"] != other["str_hash"]
    assert zero["fingerprint"] == other["fingerprint"] == KERNEL_GOLDEN
