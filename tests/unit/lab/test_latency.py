"""BT9 labelled planned budgets and exact empirical-CDF/counter-stream boundaries."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest
from pydantic import ValidationError

from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.latency_model import (
    LATENCY_CURVE_NS,
    MS_NS,
    EmpiricalLatencyCurve,
    LatencyBudget,
    LatencyKnot,
    Profile,
    StreamCadence,
    WritePath,
    inverse_latency,
    matching_delay,
    planned_budget,
    protection_activation_delay,
    sample_cadence,
    sample_latency,
)

D = Decimal


def _curve() -> EmpiricalLatencyCurve:
    return EmpiricalLatencyCurve(
        curve_ref="synthetic-ecdf",
        model_version="latency-v1",
        measurement_ref="synthetic-only-not-calibration",
        knots=(
            LatencyKnot(probability=D(0), duration_ns=10),
            LatencyKnot(probability=D("0.5"), duration_ns=100),
            LatencyKnot(probability=D(1), duration_ns=1000),
        ),
    )


@pytest.mark.parametrize(
    ("profile", "path", "see", "decision", "order", "ack", "algo"),
    [
        (Profile.BASE, WritePath.FRESH, 150, 5, 354, 144, 50),
        (Profile.STRESS, WritePath.FRESH, 400, 50, 900, 400, 3000),
        (Profile.BASE, WritePath.PREOPENED_SINGLE_USE, 150, 5, 144, 144, 50),
        (Profile.STRESS, WritePath.PREOPENED_SINGLE_USE, 400, 50, 400, 400, 3000),
    ],
)
def test_planned_latency_table_is_explicit_unmeasured_and_warm_path_counterfactual(
    profile: Profile,
    path: WritePath,
    see: int,
    decision: int,
    order: int,
    ack: int,
    algo: int,
) -> None:
    budget = planned_budget(version="planned-v1", profile=profile, path=path)
    assert (
        budget.see_ns,
        budget.decision_ns,
        budget.order_ns,
        budget.ack_ns,
        budget.algo_ns,
    ) == tuple(x * MS_NS for x in (see, decision, order, ack, algo))
    assert budget.algo_source == "UNVERIFIED"
    assert budget.source == (
        "COUNTERFACTUAL_PREOPENED"
        if path is WritePath.PREOPENED_SINGLE_USE
        else "PLANNED_UNMEASURED"
    )
    assert LatencyBudget.from_bytes(budget.canonical_bytes()) == budget


def test_fresh_ordinary_match_protection_window_and_exchange_stop_pay_different_components() -> (
    None
):
    budget = planned_budget(version="v1", profile=Profile.BASE, path=WritePath.FRESH)
    assert (
        matching_delay(budget, exchange_triggered_stop=False, cadence_ns=0).delay_ns == 509 * MS_NS
    )
    assert protection_activation_delay(budget).delay_ns == 503 * MS_NS
    stop = matching_delay(budget, exchange_triggered_stop=True, cadence_ns=1000 * MS_NS)
    assert stop.delay_ns == 50 * MS_NS
    assert stop.algo_source == "UNVERIFIED"
    assert LATENCY_CURVE_NS == (
        0,
        5 * MS_NS,
        300 * MS_NS,
        510 * MS_NS,
        1000 * MS_NS,
        5000 * MS_NS,
        60000 * MS_NS,
    )


def test_inverse_cdf_preserves_exact_boundary_instead_of_binary_float_ties() -> None:
    curve = _curve()
    assert [
        inverse_latency(curve, x)
        for x in (Fraction(0), Fraction(1, 2), Fraction(1, 2) + Fraction(1, 10**30), Fraction(1))
    ] == [10, 100, 1000, 1000]
    with localcontext() as ctx:
        ctx.prec = 6
        assert inverse_latency(curve, Fraction(1, 2) + Fraction(1, 10**30)) == 1000


def test_inverse_cdf_reuses_existing_ratio_allocation_bound_before_comparison() -> None:
    with pytest.raises(ValueError, match="allocation"):
        inverse_latency(_curve(), Fraction(1, 1 << 8193))


def test_latency_sample_reuses_official_splitmix_word_and_records_actual_counter() -> None:
    stream = SplitMix64Stream(0)
    sample = sample_latency(_curve(), stream)
    assert (sample.seed, sample.counter, sample.raw_word) == (0, 0, 0xE220A8397B1DCDAF)
    assert sample.duration_ns == 1000
    assert stream.counter == 1
    assert sample == sample_latency(_curve(), SplitMix64Stream(0))
    assert sample_latency(_curve(), stream).counter == 1


def test_cadence_has_planned_bounds_and_zero_streams_do_not_consume_rng() -> None:
    stream = SplitMix64Stream(0)
    assert sample_cadence(StreamCadence.AGG_TRADE, stream) == 0
    assert sample_cadence(StreamCadence.BOOK_TICKER, stream) == 0
    assert stream.counter == 0
    value = sample_cadence(StreamCadence.DEPTH_100MS, stream)
    assert value == (100 * MS_NS * 0xE220A8397B1DCDAF + (1 << 64) - 1) // (1 << 64)
    assert 0 <= value <= 100 * MS_NS
    assert 0 <= sample_cadence(StreamCadence.MARK_1S, stream) <= 1000 * MS_NS


@pytest.mark.parametrize("bad", [0.5, True, "0.5", D("NaN"), D("Infinity")])
def test_empirical_curve_rejects_native_corruption(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        LatencyKnot(probability=bad, duration_ns=10)
    with pytest.raises((TypeError, ValueError)):
        inverse_latency(_curve(), bad)


def test_partial_nonmonotone_or_forged_cdf_and_budget_cannot_become_a_runtime_path() -> None:
    for knots in (
        (
            LatencyKnot(probability=D("0.5"), duration_ns=10),
            LatencyKnot(probability=D(1), duration_ns=20),
        ),
        (
            LatencyKnot(probability=D(0), duration_ns=20),
            LatencyKnot(probability=D(1), duration_ns=10),
        ),
        (
            LatencyKnot(probability=D(0), duration_ns=10),
            LatencyKnot(probability=D(0), duration_ns=20),
        ),
    ):
        with pytest.raises(ValidationError):
            _curve().model_validate(_curve().model_copy(update={"knots": knots}))
    budget = planned_budget(version="v", profile=Profile.BASE, path=WritePath.PREOPENED_SINGLE_USE)
    with pytest.raises(ValidationError, match="counterfactual"):
        matching_delay(
            budget.model_copy(update={"source": "PLANNED_UNMEASURED"}),
            exchange_triggered_stop=False,
            cadence_ns=0,
        )
    with pytest.raises(ValidationError):
        protection_activation_delay(budget.model_copy(update={"ack_ns": "144"}))
    bad_profile: Any = "BASE"
    with pytest.raises((TypeError, ValueError)):
        planned_budget(version="v", profile=bad_profile, path=WritePath.FRESH)
