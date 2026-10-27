"""LE1 primary-equation goldens, deliberate invalid states and diagnostic boundaries."""

import os
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal, localcontext
from typing import Any

import pytest

from trader_domain.learn_seq import (
    CusumState,
    EbEProcess,
    ELondBudget,
    MixtureEta,
    h_for_arl0,
    siegmund_arl,
)
from trader_domain.learn_stats import LEARN_CTX, quantize

D = Decimal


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


@pytest.mark.parametrize("value", [D("-1e1000000"), D("1e1000000"), D(-100), D(100)])
def test_one_observation_cannot_cross_cusum_even_for_fir_or_extreme_native_decimal(
    value: Decimal,
) -> None:
    for fir in (False, True):
        state = _cusum(fir=fir).update(value)
        assert state.alarm is False
        assert state.score <= state.h


def test_impossible_native_cusum_state_is_rejected_instead_of_becoming_an_alarm() -> None:
    state = _cusum()
    with pytest.raises(ValueError, match="state"):
        replace(state, score=state.h * 2)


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


@pytest.mark.parametrize("seed", ["0", "4242"])
def test_kernel_hash_is_identical_in_isolated_hash_seed_processes(seed: str) -> None:
    code = (
        "from decimal import Decimal as D; from functools import reduce; "
        "from trader_domain.learn_seq import EbEProcess; "
        "from trader_domain.canonical_json import canonical_sha256; "
        "s=reduce(lambda state,x:state.update(x),map(D,('0','1','.25','.75','.5')),"
        "EbEProcess(alpha=D('.05'))); print(canonical_sha256(s.snapshot()))"
    )
    run = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=10,
        env={**os.environ, "PYTHONHASHSEED": seed},
    )
    assert run.stdout.strip() == "66d4eb9a557a842af471935a0ece138b24b118ccd4cb94de9c13f82096b7e0b7"
