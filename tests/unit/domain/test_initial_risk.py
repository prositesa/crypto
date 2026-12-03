"""Literal linear-risk amounts stay exact across quantity and contract units."""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from trader_domain.initial_risk import linear_initial_risk


@pytest.mark.parametrize(
    ("planned_entry", "initial_stop", "quantity", "contract_multiplier", "expected"),
    [
        (Decimal(100), Decimal(90), Fraction(6), Decimal(1), Fraction(60)),
        (Decimal(100), Decimal(110), Fraction(6), Decimal(1), Fraction(60)),
        (
            Decimal("103.01"),
            Decimal("97.99"),
            Fraction(3, 8),
            Decimal("0.01"),
            Fraction(753, 40000),
        ),
        (
            Decimal("2500.125"),
            Decimal("2499.875"),
            Fraction(7, 3),
            Decimal("0.001"),
            Fraction(7, 12000),
        ),
        (
            Decimal("0.00000321"),
            Decimal("0.00000320"),
            Fraction(125000),
            Decimal(10),
            Fraction(1, 80),
        ),
        (
            Decimal("123456789.123456789"),
            Decimal("123456789.123456788"),
            Fraction(7, 10),
            Decimal(1000),
            Fraction(7, 10000000),
        ),
    ],
)
def test_linear_initial_risk_uses_exact_native_operands(
    planned_entry: Decimal,
    initial_stop: Decimal,
    quantity: Fraction,
    contract_multiplier: Decimal,
    expected: Fraction,
) -> None:
    with localcontext() as context:
        context.prec = 3
        actual = linear_initial_risk(
            planned_entry=planned_entry,
            initial_stop=initial_stop,
            quantity=quantity,
            contract_multiplier=contract_multiplier,
        )
    assert actual == expected
