"""Scratch: check the Binance USD-M cross one-way worked example (FAQ b3c689c1...)."""
from decimal import Decimal as D, getcontext
getcontext().prec = 50

def lp(wb, tmm, upnl, cum, side, pos, ep, mmr):
    num = wb - tmm + upnl + cum - side * pos * ep
    den = pos * mmr - side * pos
    return num / den

wb = D("1535443.01")
eth = lp(wb, D("71200.81144"), D("-56354.57"), D("135365"), 1, D("3683.979"), D("1456.84"), D("0.10"))
btc = lp(wb, D("356512.508"), D("-448192.89"), D("16300"), 1, D("109.488"), D("32481.98"), D("0.025"))
print("ETH", eth, eth.quantize(D("0.01")))
print("BTC", btc, btc.quantize(D("0.01")))
# maintenance margin examples
print("MM eth", D("1335.18")*D("3683.979")*D("0.10") - D("135365"))
print("MM btc", D("31967.27")*D("109.488")*D("0.025") - D("16300"))
print("MM 10btc", 10*D("26000")*D("0.01") - D("1300"))
