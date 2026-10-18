"""Reviewer probe F8: a short whose tiers repeat a line oscillates to CALC_FAILURE."""
from decimal import Decimal
from fractions import Fraction

from tests.unit.risk.money_support import make_table
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_money import liquidation_price
from trader_domain.venues import MarginModel

TABLE = make_table([
    ("0", "1000", "0.01", "0", 125), ("1000", "2000", "0.0201", "10.1", 62),
    ("2000", "3000", "0.0317", "33.3", 31), ("3000", "4000", "0.0517", "93.3", 15),
    ("4000", "5000", "0.0573", "115.7", 7), ("5000", "6000", "0.0573", "115.7", 3),
])


def test_probe_F8() -> None:
    q, ep, w = Fraction("31.14"), Fraction(100), Fraction("3114")
    for i, t in enumerate(TABLE.tiers):
        m, cum = Fraction(t.maint_margin_ratio), Fraction(t.cum)
        root = (w + cum + q * ep) / (q * (1 + m))
        print("tier", i, "root", float(root), "size", float(q * root))
    est = liquidation_price(TABLE, model=MarginModel.BINANCE_USDM, side=PositionDirection.SHORT,
        quantity=Decimal("31.14"), entry_price=Decimal("100.0"), wallet=Decimal("3114"),
        contract_size=None, contract_value=None, tick=Decimal("0.1"), cross=None, venue_terms=None)
    print("F8", est)
    assert est.status.value == "PRICE"
