"""Exact rational stop prices use the original directional exchange-tick rounding."""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_money import stop_fraction_toward_entry


@pytest.mark.parametrize(
    ("side", "expected"),
    [(PositionDirection.LONG, Decimal("99.67")), (PositionDirection.SHORT, Decimal("99.66"))],
)
def test_nonterminating_original_fraction_rounds_once_on_the_native_tick(
    side: PositionDirection, expected: Decimal
) -> None:
    assert stop_fraction_toward_entry(Fraction(299, 3), side=side, tick=Decimal("0.01")) == expected


@pytest.mark.parametrize(
    ("offset", "side", "expected"),
    [
        (1, PositionDirection.LONG, Decimal("100.01")),
        (1, PositionDirection.SHORT, Decimal(100)),
        (-1, PositionDirection.LONG, Decimal(100)),
        (-1, PositionDirection.SHORT, Decimal("99.99")),
    ],
)
def test_a_sub_decimal_context_distance_from_the_grid_does_not_disappear(
    offset: int, side: PositionDirection, expected: Decimal
) -> None:
    original = Fraction(100) + Fraction(offset, 10**100)
    with localcontext() as context:
        context.prec = 2
        actual = stop_fraction_toward_entry(original, side=side, tick=Decimal("0.01"))
    assert actual == expected


@pytest.mark.parametrize("stop", [Fraction(0), Fraction(-1)])
def test_original_fraction_stop_must_be_positive(stop: Fraction) -> None:
    with pytest.raises(ValueError, match="exact positive Fraction"):
        stop_fraction_toward_entry(stop, side=PositionDirection.LONG, tick=Decimal("0.01"))


@pytest.mark.parametrize("tick", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def test_original_tick_must_be_finite_and_positive(tick: Decimal) -> None:
    with pytest.raises(ValueError, match="the tick must be"):
        stop_fraction_toward_entry(Fraction(100), side=PositionDirection.LONG, tick=tick)


def test_flat_has_no_toward_entry_stop_direction() -> None:
    with pytest.raises(ValueError, match="a side is LONG or SHORT"):
        stop_fraction_toward_entry(Fraction(100), side=PositionDirection.FLAT, tick=Decimal("0.01"))


@pytest.mark.parametrize("stop", [Decimal(100), 100, True, "100"])
def test_the_rational_port_does_not_silently_convert_another_source_type(stop: object) -> None:
    with pytest.raises(ValueError, match="Fraction"):
        stop_fraction_toward_entry(stop, side=PositionDirection.LONG, tick=Decimal("0.01"))  # type: ignore[arg-type]
