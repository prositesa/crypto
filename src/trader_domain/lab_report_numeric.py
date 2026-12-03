"""Exact report observations and the original statistical precision boundary.

Financial ratios retain their original numerator/denominator through totals,
grouping and comparisons. Only original Decimal statistical consumers require a
precision-34 conversion. Existing Decimal observations pass through unchanged.
"""

from collections.abc import Sequence
from decimal import Decimal, localcontext
from fractions import Fraction

from trader_domain.learn_records import ExactRatio
from trader_domain.learn_stats import LEARN_CTX, native_decimal

type ReportNumber = Decimal | ExactRatio


def as_fraction(value: ReportNumber) -> Fraction:
    """Keep original ratios exact and retain the existing native Decimal check."""
    return value.fraction() if isinstance(value, ExactRatio) else Fraction(native_decimal(value))


def statistical_values(values: Sequence[ReportNumber], *, max_values: int) -> tuple[Decimal, ...]:
    """Admit the caller's original count before conversion, without rounding Decimals."""
    if type(max_values) is not int or max_values < 0:
        raise ValueError("statistical conversion requires an admitted nonnegative count")
    if not isinstance(values, tuple | list) or len(values) > max_values:
        raise ValueError("observations are a bounded explicit sequence")
    with localcontext(LEARN_CTX):
        return tuple(
            Decimal(value.numerator) / Decimal(value.denominator)
            if isinstance(value, ExactRatio)
            else native_decimal(value)
            for value in values
        )
