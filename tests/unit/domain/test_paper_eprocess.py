"""Independent unit/domain controls over the unchanged LE1 sequential kernel.

Inputs below are explicit arithmetic fixtures, not native PAPER/STRESS2 evidence.
"""

from __future__ import annotations

from decimal import ROUND_UP, Decimal, localcontext
from typing import TYPE_CHECKING

import pytest

from trader_domain.learn_records import ExactRatio
from trader_domain.learn_seq import EbEProcess
from trader_domain.paper_eprocess import clipped_r_eprocess

if TYPE_CHECKING:
    from trader_domain.lab_report_numeric import ReportNumber


D = Decimal


def _process(
    values: tuple[ReportNumber, ...], *, lower: Decimal, upper: Decimal, alpha: Decimal
) -> EbEProcess:
    return clipped_r_eprocess(
        values, lower_r=lower, upper_r=upper, alpha=alpha, max_values=len(values)
    )


def test_clipping_precedes_original_kernel_and_preserves_zero_null_target() -> None:
    actual = _process((D(-1000), D(0), D(1000)), lower=D(-3), upper=D(3), alpha=D("0.05"))
    expected = EbEProcess(alpha=D("0.05"))
    for point in (D(0), D("0.5"), D(1)):
        expected = expected.update(point)
    assert actual == expected
    assert actual.observations == 3
    assert actual.e_value() == expected.e_value()


def test_asymmetric_policy_uses_its_zero_mean_null_instead_of_a_win_rate() -> None:
    actual = _process((D(-1), D(0), D(3)), lower=D(-1), upper=D(3), alpha=D("0.1"))
    expected = EbEProcess(alpha=D("0.1"), null_mean=D("0.25"))
    for point in (D(0), D("0.25"), D(1)):
        expected = expected.update(point)
    assert actual == expected
    assert actual.alpha == D("0.1")
    assert actual.null_mean == D("0.25")


def test_non_grid_policy_uses_the_actual_le1_quantized_support_without_clamp() -> None:
    actual = _process(
        (D(-1000), D(1000)),
        lower=D("-1.0000000000006"),
        upper=D("3.0000000000006"),
        alpha=D("0.05"),
    )
    effective = _process(
        (D(-1000), D(1000)),
        lower=D("-1.000000000001"),
        upper=D("3.000000000001"),
        alpha=D("0.05"),
    )
    assert actual == effective
    assert actual.observations == 2
    assert actual.sum_x == D(1)


def test_known_zero_support_is_neutral_and_keeps_every_original_input_count() -> None:
    actual = _process(
        (D(-1000), D(0), D(1000)),
        lower=D("-1e-13"),
        upper=D("2e-13"),
        alpha=D("0.07"),
    )
    expected = EbEProcess(alpha=D("0.07"))
    for _ in range(3):
        expected = expected.update(D("0.5"))
    assert actual == expected
    assert actual.observations == 3
    assert actual.log_e == 0
    assert actual.e_value() == D(1)
    assert not actual.crossed()


def test_exact_financial_ratio_uses_original_numeric_bridge_before_le1_clipping() -> None:
    actual = _process(
        (ExactRatio(numerator=1, denominator=3),), lower=D(-3), upper=D(3), alpha=D("0.05")
    )
    expected = EbEProcess(alpha=D("0.05")).update(D("0.5555555555555"))
    assert actual == expected


def test_equal_win_rate_retains_signed_return_magnitudes() -> None:
    negative = _process((D("-0.5"), D("0.1")), lower=D(-1), upper=D(1), alpha=D("0.05"))
    positive = _process((D("-0.1"), D("0.5")), lower=D(-1), upper=D(1), alpha=D("0.05"))
    assert negative.sum_x == D("0.8")
    assert positive.sum_x == D("1.2")
    assert negative.log_e != positive.log_e


def test_supplier_order_is_kept_for_predictable_original_kernel_updates() -> None:
    values = (D(1), D("0.2"), D("-0.6"))
    actual = _process(values, lower=D(-1), upper=D(1), alpha=D("0.05"))
    expected = EbEProcess(alpha=D("0.05"))
    for point in (D(1), D("0.6"), D("0.2")):
        expected = expected.update(point)
    reversed_order = _process(tuple(reversed(values)), lower=D(-1), upper=D(1), alpha=D("0.05"))
    assert actual == expected
    assert actual.sum_x == reversed_order.sum_x
    assert actual.log_e != reversed_order.log_e


def test_arithmetic_uses_original_learning_context_not_ambient_context() -> None:
    values = (ExactRatio(numerator=1, denominator=3), D("-0.123456789123"), D("2.7"))
    expected = _process(values, lower=D(-2), upper=D(3), alpha=D("0.05"))
    with localcontext() as ambient:
        ambient.prec = 6
        ambient.rounding = ROUND_UP
        actual = _process(values, lower=D(-2), upper=D(3), alpha=D("0.05"))
    assert actual == expected


def test_original_display_unavailability_is_not_replaced_with_an_exp_or_cap() -> None:
    actual = _process((D(1),) * 256, lower=D(-1), upper=D(1), alpha=D("0.05"))
    assert actual.observations == 256
    assert actual.log_e > 0
    assert actual.e_value() is None


def test_original_numeric_bridge_enforces_the_admitted_input_count() -> None:
    with pytest.raises(ValueError, match="bounded explicit sequence"):
        clipped_r_eprocess((D(1), D(2)), lower_r=D(-1), upper_r=D(3), alpha=D("0.05"), max_values=1)


@pytest.mark.parametrize(
    ("lower", "upper"), [(D(1), D(2)), (D(-2), D(-1)), (D(0), D(0)), (D(1), D(-1))]
)
def test_absolute_zero_mean_target_requires_a_representable_policy_interval(
    lower: Decimal, upper: Decimal
) -> None:
    with pytest.raises(ValueError, match="clip interval"):
        _process((D(0),), lower=lower, upper=upper, alpha=D("0.05"))


@pytest.mark.parametrize("alpha", [D(0), D(1)])
def test_alpha_remains_an_explicit_original_kernel_policy(alpha: Decimal) -> None:
    with pytest.raises(ValueError, match="mathematical domains"):
        _process((D(0),), lower=D(-1), upper=D(1), alpha=alpha)
