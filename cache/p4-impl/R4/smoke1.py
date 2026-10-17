from decimal import Decimal as D
from trader_domain.risk_money import *
from trader_domain.risk_inputs import BracketTable, BracketTier, BracketBasis, BracketSource
from trader_domain.exchange_models import PositionDirection as PD
from trader_domain.risk_intent import OrderKind

def table(tiers, basis=BracketBasis.NOTIONAL, sym="X"):
    return BracketTable(symbol=sym, source=BracketSource.SIGNED_READ, basis=basis,
        tiers=tuple(BracketTier(floor=D(f), cap=D(c), maint_margin_ratio=D(m), cum=D(cu), max_leverage=l) for f,c,m,cu,l in tiers), as_of_utc_ns=1)
FAQ_BTC = table([("0","50000","0.004","0",125),("50000","250000","0.005","50",100),("250000","1000000","0.01","1300",50),("1000000","10000000","0.025","16300",20),("10000000","20000000","0.05","266300",10)])
FAQ_ETH = table([("0","10000","0.005","0",100),("10000","100000","0.0065","15",75),("100000","500000","0.01","365",50),("500000","1000000","0.02","5365",25),("1000000","2000000","0.05","35365",10),("2000000","5000000","0.10","135365",5),("5000000","10000000","0.125","260365",4)])
print(cum_continuity_report(FAQ_BTC), cum_continuity_report(FAQ_ETH).continuous)
print("G1", maintenance_margin(FAQ_BTC, quantity=D(10), price=D(26000), contract_size=None))
print("G2", maintenance_margin(FAQ_ETH, quantity=D("3683.979"), price=D("1335.18"), contract_size=None))
print("G3", maintenance_margin(FAQ_BTC, quantity=D("109.488"), price=D("31967.27"), contract_size=None))
print("G4", liquidation_price(FAQ_ETH, side=PD.LONG, quantity=D("3683.979"), entry_price=D("1456.84"), wallet=D("1535443.01"), contract_size=None, tick=D("0.01"), cross=CrossPool(other_maintenance=D("71200.81144"), other_upnl=D("-56354.57"))))
print("G5", liquidation_price(FAQ_BTC, side=PD.LONG, quantity=D("109.488"), entry_price=D("32481.98"), wallet=D("1535443.01"), contract_size=None, tick=D("0.01"), cross=CrossPool(other_maintenance=D("356512.508"), other_upnl=D("-448192.89"))))
print("G6", liquidation_price(FAQ_BTC, side=PD.LONG, quantity=D("0.02"), entry_price=D("50000"), wallet=D("500"), contract_size=None, tick=D("0.01"), cross=None))
CM = table([("0","1000","0.004","0",125)], basis=BracketBasis.QUANTITY)
for wb in ("0.2","0.1","0.02","0.01"):
    for s in (PD.LONG, PD.SHORT):
        print("G13", wb, s, liquidation_price(CM, side=s, quantity=D(100), entry_price=D(50000), wallet=D(wb), contract_size=D(100), tick=D("0.01"), cross=None))
print("G9", inverse_pnl(PD.LONG, D(100), D(100), D(50000), D(55000)), "G10", inverse_pnl(PD.SHORT, D(100), D(100), D(50000), D(45500)), inverse_pnl(PD.LONG, D(100), D(100), D(50000), D(45500)))
print("G11", coin_value(D(257), D(100), D("82714.4")))
print("G12", maintenance_margin(CM, quantity=D(100), price=D(25000), contract_size=D(100)))
print("cost", cost_to_open(OrderKind.LIMIT, PD.SHORT, quantity=D(1), order_price=D("9253.30"), last_price=D("9258.99"), mark_price=D("9259.84"), leverage=20, contract_size=None))
print("cost long", cost_to_open(OrderKind.LIMIT, PD.LONG, quantity=D(1), order_price=D("9253.30"), last_price=D("9258.99"), mark_price=D("9259.84"), leverage=20, contract_size=None))
print(combined_entry([(D(10),D(50000)),(D(10),D(45000))], side=PD.LONG, contract_size=D(100)), combined_entry([(D(10),D(50000)),(D(10),D(45000))], side=PD.LONG, contract_size=None))
SYN = table([("0","50000","0.010","0",20),("50000","250000","0.020","500",10),("250000","1000000","0.050","8000",5)])
print("syn", liquidation_price(SYN, side=PD.LONG, quantity=D("2.6"), entry_price=D(100000), wallet=D(52000), contract_size=None, tick=D("0.1"), cross=None))
print(loss_per_unit(side=PD.LONG, entry_price=D(110000), stop_price=D(108000), stop_slippage=D(0), costs=CostTerms(entry_fee_rate=D(0), exit_fee_rate=D(0), funding_rate=D(0), funding_intervals=0, slippage_k=D(2)), contract_size=D(100)))
