from decimal import Decimal as D
from fractions import Fraction as F
from trader_domain.risk_money import *
from trader_domain.exchange_models import PositionDirection as PD
from trader_domain.risk_inputs import BracketBasis
from tests.unit.risk.money_support import *
CM = one_tier("0.004", basis=BracketBasis.QUANTITY)
# other legs at their marks
q_mm = maintenance_margin(CM, quantity=D(10), price=D(97800), contract_size=D(100))
q_up = inverse_pnl(PD.SHORT, D(10), D(100), D(102000), D(97800))
p_mm = maintenance_margin(CM, quantity=D(30), price=D(97000), contract_size=D(100))
p_up = inverse_pnl(PD.LONG, D(30), D(100), D(100000), D(97000))
print(q_mm, q_up, p_mm, p_up)
e = liquidation_price(CM, side=PD.LONG, quantity=D(30), entry_price=D(100000), wallet=D("0.05"), contract_size=D(100), tick=D("0.01"), cross=CrossPool(other_maintenance=q_mm, other_upnl=q_up))
print(e)
w = F(D("0.05")) - F(q_mm) + F(q_up)
r = plan_root(w, F(0), 1, F(30), F(100000), F(D("0.004")), F(100)); print(float(r), r)
# exact (unrounded) TMM/UPNL
qmm = F(10*100, 97800)*F(4,1000); qup = -1*F(1000)*(F(1,102000)-F(1,97800))
print(float(plan_root(F(D("0.05"))-qmm+qup, F(0), 1, F(30), F(100000), F(4,1000), F(100))))
e2 = liquidation_price(CM, side=PD.SHORT, quantity=D(10), entry_price=D(102000), wallet=D("0.05"), contract_size=D(100), tick=D("0.01"), cross=CrossPool(other_maintenance=p_mm, other_upnl=p_up))
print(e2, float(plan_root(F(D("0.05"))-F(p_mm)+F(p_up), F(0), -1, F(10), F(102000), F(4,1000), F(100))))
# USD-M cross own example
T = one_tier("0.004")
a_mm = maintenance_margin(T, quantity=D("0.10"), price=D(98000), contract_size=None); a_up = linear_pnl(PD.LONG, D("0.10"), D(100000), D(98000))
b_mm = maintenance_margin(T, quantity=D(2), price=D(4100), contract_size=None); b_up = linear_pnl(PD.SHORT, D(2), D(4000), D(4100))
print(a_mm, a_up, b_mm, b_up)
print(liquidation_price(T, side=PD.LONG, quantity=D("0.10"), entry_price=D(100000), wallet=D(10000), contract_size=None, tick=D("0.01"), cross=CrossPool(other_maintenance=b_mm, other_upnl=b_up)))
print(liquidation_price(T, side=PD.SHORT, quantity=D(2), entry_price=D(4000), wallet=D(10000), contract_size=None, tick=D("0.01"), cross=CrossPool(other_maintenance=a_mm, other_upnl=a_up)))
print(fee_estimate(quantity=D(10), price=D(10104), rate=D("0.0005"), contract_size=D(100)), coin_value(D(10), D(100), D(10104)))
print(funding_estimate(side=PD.LONG, quantity=D("0.010"), mark_price=D(100000), rate=D("0.0001"), intervals=21, contract_size=None))
