"""Shared funding-history scalar representation bounds for the supported USD-M facts."""

from decimal import Decimal
from typing import Final

from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
)
from trader_domain.market_models import MAX_INT64


FUNDING_HISTORY_MAX_LIMIT: Final = 1000
"""Documented maximum rows in one funding-history request, not a risk limit."""




def _time(value: object) -> None:
    """Use the existing nonnegative int64 representation, without a clock comparison."""
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("funding history time must be a native nonnegative int64")


def _number(value: object, *, nonnegative: bool = False) -> None:
    """Preserve finite Decimal scale/sign within the original representation bounds."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("funding history number must be a native finite Decimal")
    if (
        len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
        or (nonnegative and value < 0)
    ):
        raise ValueError("funding history number exceeds representation bounds")
