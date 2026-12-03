"""Exact initial-risk amount for supplied linear-contract operands."""

from decimal import Decimal
from fractions import Fraction


def linear_initial_risk(
    *,
    planned_entry: Decimal,
    initial_stop: Decimal,
    quantity: Fraction,
    contract_multiplier: Decimal,
) -> Fraction:
    """Return exact linear risk; callers retain native quantity, spec and source checks."""
    return (
        abs(Fraction(planned_entry) - Fraction(initial_stop))
        * quantity
        * Fraction(contract_multiplier)
    )
