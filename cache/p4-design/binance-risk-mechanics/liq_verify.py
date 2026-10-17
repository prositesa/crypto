# Verify the USD-M liquidation formula against Binance's official FAQ example (numbers from the FAQ page).
from decimal import Decimal as D, getcontext
getcontext().prec = 40
def lp_usdm(WB, TMM1, UPNL1, cumB, side, pos, ep, mmr):
    num = WB - TMM1 + UPNL1 + cumB - side*pos*ep
    den = pos*mmr - side*pos
    return num/den
WB = D("1535443.01")
eth = dict(pos=D("3683.979"), ep=D("1456.84"), mp=D("1335.18"), mmr=D("0.10"), cum=D("135365"))
btc = dict(pos=D("109.488"), ep=D("32481.98"), mp=D("31967.27"), mmr=D("0.025"), cum=D("16300"))
for c in (eth, btc):
    c["notional"] = c["pos"]*c["mp"]
    c["mm"] = c["notional"]*c["mmr"] - c["cum"]
    c["upnl"] = c["pos"]*(c["mp"]-c["ep"])
    print("notional", c["notional"], "mm", c["mm"], "upnl", c["upnl"])
print("ETH LP", lp_usdm(WB, btc["mm"], btc["upnl"], eth["cum"], 1, eth["pos"], eth["ep"], eth["mmr"]), "FAQ 1153.26")
print("BTC LP", lp_usdm(WB, eth["mm"], eth["upnl"], btc["cum"], 1, btc["pos"], btc["ep"], btc["mmr"]), "FAQ 26316.89")
