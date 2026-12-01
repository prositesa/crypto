"""Temporary stop calculation uses exact observed quantities and risk limits."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from trader_safebox.guard.money import GuardInputError, Side
from trader_safebox.guard.position_risk import PositionRiskFacts, temporary_stop


def facts(**changes: object) -> PositionRiskFacts:
    original = PositionRiskFacts(
        side=Side.LONG,
        entry=Decimal(100),
        mark=Decimal(100),
        quantity=Decimal(1),
        quantity_multiplier=Decimal(1),
        tick=Decimal(1),
        fee=Decimal(0),
        slippage=Decimal(0),
        equity=Decimal(100),
        risk_fraction=Decimal("0.05"),
    )
    return replace(original, **changes)


@pytest.mark.parametrize(
    ("side", "mark", "expected", "within"),
    [
        (Side.LONG, "100", "95", True),
        (Side.SHORT, "100", "105", True),
        (Side.LONG, "110", "95", True),
        (Side.SHORT, "90", "105", True),
        (Side.LONG, "90", "89", False),
        (Side.SHORT, "110", "111", False),
    ],
)
def test_exact_grid_and_crossed_entry(
    side: Side, mark: str, expected: str, within: bool
) -> None:
    found = temporary_stop(facts(side=side, mark=Decimal(mark)))
    assert found.price == Decimal(expected)
    assert found.within_budget is within
    assert (found.w <= found.budget) is within


def test_multiplier_fees_and_known_budget_are_applied_without_rounding() -> None:
    found = temporary_stop(
        facts(
            quantity=Decimal(2),
            quantity_multiplier=Decimal("0.5"),
            tick=Decimal("0.1"),
            fee=Decimal("0.001"),
            slippage=Decimal("0.002"),
            known_budget_usd=Decimal(3),
        )
    )
    assert found.price == Decimal("97.4")
    assert found.w == Fraction("2.9922")
    assert found.budget == Fraction(3)
    assert found.within_budget


@pytest.mark.parametrize(
    ("quantity", "price", "budget"),
    [("2", "99", "2.5"), ("1", "90", "10")],
)
def test_canary_uses_minimum_order_w_at_the_candidate(
    quantity: str, price: str, budget: str
) -> None:
    found = temporary_stop(
        facts(
            quantity=Decimal(quantity),
            risk_fraction=Decimal("0.1"),
            canary_step=Decimal("0.1"),
            minimum_order_quantity=Decimal(1),
        )
    )
    assert found.price == Decimal(price)
    assert found.budget == Fraction(budget)
    assert found.within_budget


def test_no_grid_or_incomplete_canary_facts_are_not_guessed() -> None:
    with pytest.raises(GuardInputError, match="no positive stop tick"):
        temporary_stop(facts(mark=Decimal("0.5")))
    with pytest.raises(GuardInputError, match="canary needs"):
        temporary_stop(facts(canary_step=Decimal("0.1")))


@pytest.mark.parametrize(
    ("side", "mark", "liquidation", "expected", "safe"),
    [
        (Side.LONG, "100", "90", "98", True),
        (Side.SHORT, "100", "110", "102", True),
        (Side.LONG, "97", "90", "96", False),
        (Side.SHORT, "103", "110", "104", False),
    ],
)
def test_actual_b4_buffer_or_visible_breach(
    side: Side, mark: str, liquidation: str, expected: str, safe: bool
) -> None:
    result = temporary_stop(
        facts(
            side=side, mark=Decimal(mark), risk_fraction=Decimal("0.5"),
            liquidation_price=Decimal(liquidation), liquidation_buffer_mult=4,
        )
    )
    assert result.price == Decimal(expected)
    assert result.within_liquidation_buffer is safe
