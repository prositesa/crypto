"""Temporary stop calculation uses exact observed quantities and risk limits."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import TypedDict, Unpack

import pytest

from trader_safebox.guard.accounting import Leg, w_exact_legs
from trader_safebox.guard.money import GuardInputError, Side
from trader_safebox.guard.position_risk import (
    PositionRiskFacts,
    assess_temporary_price,
    temporary_price_valid,
    temporary_stop,
)


class _FactChanges(TypedDict, total=False):
    side: Side
    entry: Decimal
    mark: Decimal
    quantity: Decimal
    quantity_multiplier: Decimal
    tick: Decimal
    fee: Decimal
    slippage: Decimal
    equity: Decimal
    risk_fraction: Decimal
    entry_basis_proven: bool
    single_leg_proven: bool
    canary_step: Decimal | None
    minimum_order_quantity: Decimal | None
    known_budget_usd: Decimal | None
    liquidation_price: Decimal | None
    liquidation_buffer_mult: int | None
    minimum_price: Decimal | None
    maximum_price: Decimal | None


def facts(**changes: Unpack[_FactChanges]) -> PositionRiskFacts:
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
        entry_basis_proven=True,
        single_leg_proven=True,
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
def test_exact_grid_and_crossed_entry(side: Side, mark: str, expected: str, within: bool) -> None:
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


def test_pending_tick_is_rechecked_against_current_limits_not_the_new_optimum() -> None:
    current = facts(mark=Decimal(101))
    assert temporary_stop(current).price == Decimal(95)
    assert temporary_price_valid(current, Decimal(96))
    assert not temporary_price_valid(current, Decimal("96.5"))  # off the real grid
    assert not temporary_price_valid(current, Decimal(94))  # exceeds the known budget
    assert not temporary_price_valid(replace(current, risk_fraction=Decimal("0.03")), Decimal(96))
    assert not temporary_price_valid(replace(current, fee=Decimal("0.01")), Decimal(96))
    assert not temporary_price_valid(current, Decimal(101))  # through the current mark
    buffer = replace(current, liquidation_price=Decimal(90), liquidation_buffer_mult=2)
    assert not temporary_price_valid(buffer, Decimal(96))
    assert temporary_price_valid(buffer, Decimal(97))
    canary = replace(
        current,
        quantity=Decimal(2),
        risk_fraction=Decimal("0.1"),
        canary_step=Decimal("0.1"),
        minimum_order_quantity=Decimal(1),
    )
    assert not temporary_price_valid(canary, Decimal(98))
    assert temporary_price_valid(canary, Decimal(99))
    breached = replace(current, mark=Decimal(90))
    assert temporary_price_valid(breached, Decimal(89))
    assert not temporary_price_valid(
        breached, Decimal(88)
    )  # worse than the feasible emergency tick
    unproven = replace(breached, entry_basis_proven=False, single_leg_proven=False)
    assessment = assess_temporary_price(unproven, Decimal(89))
    assert assessment is not None
    assert assessment.w > assessment.budget
    assert assessment.within_budget is None  # estimate and history do not prove W or FIT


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


def test_average_entry_does_not_prove_w_for_unknown_fill_legs() -> None:
    result = temporary_stop(
        facts(
            mark=Decimal(101),
            quantity=Decimal(2),
            risk_fraction=Decimal(0),
            single_leg_proven=False,
        )
    )
    assert result.price == Decimal(100)
    assert result.w == 0
    legs = (
        Leg(price=Decimal(90), size=Decimal(1), contract_size=None),
        Leg(price=Decimal(110), size=Decimal(1), contract_size=None),
    )
    assert w_exact_legs(legs, stop=result.price, f_v=Decimal(0), a=Decimal(0)) == 20
    assert result.within_budget is None


def test_unproven_average_basis_does_not_prove_even_an_over_budget_w() -> None:
    result = temporary_stop(
        facts(
            mark=Decimal(90),
            risk_fraction=Decimal(0),
            entry_basis_proven=False,
            single_leg_proven=False,
        )
    )
    assert result.w > result.budget
    assert result.within_budget is None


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
            side=side,
            mark=Decimal(mark),
            risk_fraction=Decimal("0.5"),
            liquidation_price=Decimal(liquidation),
            liquidation_buffer_mult=4,
        )
    )
    assert result.price == Decimal(expected)
    assert result.within_liquidation_buffer is safe
