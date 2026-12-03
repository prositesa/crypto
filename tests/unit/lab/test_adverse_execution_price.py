"""Literal price goldens exercise the public port and its unchanged original primitive."""

from decimal import Decimal, localcontext

import pytest

from trader_domain.exchange_models import Side
from trader_domain.fill_model import _adverse, adverse_execution_price

D = Decimal


@pytest.mark.parametrize(
    ("level", "side", "bps", "multiple", "expected"),
    [
        ("100", Side.BUY, "4", 1, "100.04"),
        ("100", Side.SELL, "4", 1, "99.96"),
        ("100", Side.BUY, "4", 2, "100.08"),
        ("100", Side.SELL, "4", 2, "99.92"),
        ("101.1", Side.BUY, "2.5", 2, "101.15055"),
        ("101.1", Side.SELL, "2.5", 2, "101.04945"),
        ("101.1", Side.BUY, "0", 2, "101.1"),
        ("101.1", Side.SELL, "0", 2, "101.1"),
    ],
)
def test_public_delegate_retains_original_literal_prices(
    level: str, side: Side, bps: str, multiple: int, expected: str
) -> None:
    with localcontext() as context:
        context.prec = 2
        assert adverse_execution_price(D(level), side, D(bps), multiple) == D(expected)
        assert _adverse(D(level), side, D(bps), multiple) == D(expected)
