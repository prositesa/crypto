"""Scratch: COIN-M golden values (FAQ 3a55a237...) and the derived inverse liquidation identity."""
from decimal import Decimal as D, Context, ROUND_DOWN, ROUND_UP
from fractions import Fraction as F

ctx = Context(prec=100, rounding=ROUND_DOWN)
def pnl_coin(n, cm, ep, xp, side):
    # side * n * cm * (1/ep - 1/xp)  (exact in Fraction)
    return F(side) * F(n) * F(cm) * (F(1) / F(ep) - F(1) / F(xp))

long_ = pnl_coin(100, 100, 50000, 55000, 1)
short = pnl_coin(100, 100, 50000, 45500, -1)
print("long exact", long_, float(long_), "q8 down", D(long_.numerator) / D(long_.denominator))
print("short exact", short, float(short))
for name, v in (("long", long_), ("short", short)):
    dn = ctx.divide(D(v.numerator), D(v.denominator))
    print(name, "8dp down", dn.quantize(D("1E-8"), rounding=ROUND_DOWN), "8dp up", dn.quantize(D("1E-8"), rounding=ROUND_UP))
# coin value LIVE: 257 contracts at 82714.4, size 100 -> 0.31070768
cv = ctx.divide(D(257) * D(100), D("82714.4")).quantize(D("1E-8"), rounding=ROUND_DOWN)
print("coin value", cv)
# MM example: 100 contracts * 100 / 25000 = 0.4 BTC ; mmr 0.4% -> 0.0016
print("MM", D(100) * D(100) / D(25000) * D("0.004"))
# inverse isolated one-way liquidation price (derived): P = N*CM*(MMR + side) / (WB + cum + side*N*CM/EP)
def lp_inv(wb, cum, side, n, cm, ep, mmr):
    return F(n) * F(cm) * (F(mmr) + side) / (F(wb) + F(cum) + F(side) * F(n) * F(cm) / F(ep))
for side in (1, -1):
    wb = F(2, 10)  # 0.2 BTC isolated wallet = 1x at 50,000 for 100 contracts
    p = lp_inv(wb, 0, side, 100, 100, 50000, F(4, 1000))
    # check: margin balance == maintenance margin at P
    upnl = pnl_coin(100, 100, 50000, p, side)
    mm = F(100) * F(100) / p * F(4, 1000) - 0
    print("side", side, "LP", float(p), "identity", wb + upnl == mm)
    wb = F(2, 100)  # 10x
    p = lp_inv(wb, 0, side, 100, 100, 50000, F(4, 1000))
    upnl = pnl_coin(100, 100, 50000, p, side)
    mm = F(100) * F(100) / p * F(4, 1000)
    print("  10x LP", float(p), "identity", wb + upnl == mm)
