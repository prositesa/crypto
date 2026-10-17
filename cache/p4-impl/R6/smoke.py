"""Scratch (P4-R6): smoke numbers for the sizing module."""
from decimal import Decimal as D
from fractions import Fraction
import sys
sys.path[:0] = ["src", "."]
from tests.unit.risk.support import make_limits, make_method
from trader_domain.risk_sizing import *
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.venues import InstrumentKey, MarginModel
from trader_domain.exchange_models import PositionDirection, MarginType

L, M = make_limits(), make_method()
t = kelly_terms(L, M)
print(t)
rs = [D(0)]*50 + [D(5)]*5 + [D(-1)]*10
a = kelly_lcb_fraction(rs, kelly_fraction=D("0.25"), quantile=D("1.2816"))
b = kelly_lcb_fraction(rs + [D("-0.001")], kelly_fraction=D("0.25"), quantile=D("1.2816"))
print("counterexample", a, b, b > a)
print(student_quantile(50, D("1.2816")), float(student_quantile(50, D("1.2816"))))
table = synthetic_paper_table(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), ContractFamily.CRYPTO_PERPETUAL)
case = LeverageCase(side=PositionDirection.LONG, model=MarginModel.BINANCE_USDM, table=table,
  quantity=D("0.030"), entry_price=D("82760.00"), step=D("0.001"), tick=D("0.10"), contract_size=None,
  contract_value=None, venue_terms=None, leverage_caps=(5, 5), requirement=D("0.08"), stress_move=D("0.30"),
  margin_type=MarginType.ISOLATED, equity=D(10000), margin_cap_fraction=D("0.60"), margin_used=D(0),
  stress_cap_fraction=D("0.03"), existing_leverage=None)
print(choose_leverage(case))
import dataclasses
print(choose_leverage(dataclasses.replace(case, quantity=D("0.5"))))
print(choose_leverage(dataclasses.replace(case, quantity=D("0.5"), stress_move=D("0.01"))))
