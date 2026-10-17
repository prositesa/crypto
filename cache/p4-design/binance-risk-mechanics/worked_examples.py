"""Worked examples for Binance futures liquidation, margin, funding and fee mechanics.
Every result is re-checked by plugging the liquidation price back into the defining equation
   margin balance (WB - TMM1 + UPNL1 + uPnL at P) == maintenance margin (notional at P * MMR - cum).
Bracket values marked ASSUMED are illustrative, not live Binance brackets."""
from decimal import Decimal as D, getcontext

getcontext().prec = 40


def q(x, n="0.0001"):
    return D(x).quantize(D(n))


# ---------- USD-M (linear), one-way ----------
def lp_linear(WB, TMM1, UPNL1, cum, side, n, ep, mmr):
    return (WB - TMM1 + UPNL1 + cum - side * n * ep) / (n * mmr - side * n)


def check_linear(WB, TMM1, UPNL1, cum, side, n, ep, mmr, p):
    bal = WB - TMM1 + UPNL1 + side * n * (p - ep)
    mm = n * p * mmr - cum
    return bal - mm


print("== USD-M isolated (TMM1=UPNL1=0)")
cases = [
    ("L1 BTCUSDT long 0.010 @100000 10x mmr0.4%", 1, D("0.010"), D("100000"), D(10), D("0.004"), D(0)),
    ("L2 ETHUSDT short 1.000 @4000 5x mmr0.5%", -1, D("1.000"), D("4000"), D(5), D("0.005"), D(0)),
    ("L3 XAUUSDT long 2.000 @4150 3x mmr1.0%", 1, D("2.000"), D("4150"), D(3), D("0.010"), D(0)),
]
for name, side, n, ep, lev, mmr, cum in cases:
    WB = n * ep / lev
    p = lp_linear(WB, 0, 0, cum, side, n, ep, mmr)
    cf = ep * (1 - D(1) / lev) / (1 - mmr) if side == 1 else ep * (1 + D(1) / lev) / (1 + mmr)
    print(f"{name}: WB={q(WB)} LP={q(p)} move={q((p / ep - 1) * 100, '0.01')}% "
          f"residual={q(check_linear(WB, 0, 0, cum, side, n, ep, mmr, p), '0.00000001')} closed form={q(cf)}")

print("== USD-M bracket re-check (ASSUMED illustrative table, cum by recursion)")
table = [  # floor, cap, maxLev, mmr
    (D(0), D(50000), 125, D("0.004")),
    (D(50000), D(600000), 100, D("0.005")),
    (D(600000), D(3000000), 75, D("0.0065")),
    (D(3000000), D(12000000), 50, D("0.01")),
]
cums = [D(0)]
for i in range(1, len(table)):
    cums.append(cums[-1] + table[i][0] * (table[i][3] - table[i - 1][3]))
for (f, c, lv, m), cu in zip(table, cums):
    print(f"   tier floor {f} cap {c} maxLev {lv} mmr {m} cum {cu}")
for i in range(1, len(table)):
    f = table[i][0]
    a = f * table[i - 1][3] - cums[i - 1]
    b = f * table[i][3] - cums[i]
    print(f"   MM continuity at {f}: lower tier {a} upper tier {b}")
n, ep, WB = D(8), D(100000), D(80000)
for tier in range(len(table)):
    m, cu = table[tier][3], cums[tier]
    p = lp_linear(WB, 0, 0, cu, 1, n, ep, m)
    notional = n * p
    inside = table[tier][0] <= notional < table[tier][1]
    print(f"   L4 long 8 BTC @100000 10x try tier {tier + 1}: LP={q(p)} notional at LP={q(notional, '0.01')} "
          f"inside={inside} residual={q(check_linear(WB, 0, 0, cu, 1, n, ep, m, p), '0.000001')}")

print("== USD-M cross, own example (single-asset USDT pool)")
WB = D(10000)
A = dict(side=1, n=D("0.10"), ep=D(100000), mp=D(98000), mmr=D("0.004"), cum=D(0))
B = dict(side=-1, n=D("2"), ep=D(4000), mp=D(4100), mmr=D("0.004"), cum=D(0))
for X in (A, B):
    X["mm"] = X["n"] * X["mp"] * X["mmr"] - X["cum"]
    X["upnl"] = X["side"] * X["n"] * (X["mp"] - X["ep"])
pA = lp_linear(WB, B["mm"], B["upnl"], A["cum"], A["side"], A["n"], A["ep"], A["mmr"])
pB = lp_linear(WB, A["mm"], A["upnl"], B["cum"], B["side"], B["n"], B["ep"], B["mmr"])
print(f"  A long 0.10 BTC LP={q(pA)} residual="
      f"{q(check_linear(WB, B['mm'], B['upnl'], A['cum'], 1, A['n'], A['ep'], A['mmr'], pA), '0.000001')}")
print(f"  B short 2 ETH LP={q(pB)} residual="
      f"{q(check_linear(WB, A['mm'], A['upnl'], B['cum'], -1, B['n'], B['ep'], B['mmr'], pB), '0.000001')}")
tot_mm = A["mm"] + B["mm"]
mb = WB + A["upnl"] + B["upnl"]
print(f"  uPnL A {A['upnl']} B {B['upnl']} margin balance {mb} total MM {q(tot_mm)} "
      f"margin ratio {q(tot_mm / mb * 100, '0.001')}%")


# ---------- COIN-M (inverse), one-way ----------
def lp_inverse(WB, TMM1, UPNL1, cum, side, n, ep, mmr, cs):
    return n * (mmr + side) / ((WB - TMM1 + UPNL1 + cum) / cs + side * n / ep)


def check_inverse(WB, TMM1, UPNL1, cum, side, n, ep, mmr, cs, p):
    upnl = side * n * cs * (1 / ep - 1 / p)
    bal = WB - TMM1 + UPNL1 + upnl
    mm = n * cs / p * mmr - cum
    return bal - mm


print("== COIN-M isolated (contractSize LIVE: BTCUSD 100 USD, ETHUSD 10 USD; mmr ASSUMED)")
ccases = [
    ("C1 BTCUSD_PERP long 10 cont @100000 10x mmr0.4%", 1, D(10), D(100000), D(10), D("0.004"), D(100)),
    ("C2 BTCUSD_PERP short 10 cont @100000 10x mmr0.4%", -1, D(10), D(100000), D(10), D("0.004"), D(100)),
    ("C3 BTCUSD_PERP short 10 cont @100000 2x mmr0.4%", -1, D(10), D(100000), D(2), D("0.004"), D(100)),
    ("C4 ETHUSD_PERP long 50 cont @4000 5x mmr0.5%", 1, D(50), D(4000), D(5), D("0.005"), D(10)),
]
for name, side, n, ep, lev, mmr, cs in ccases:
    WB = n * cs / ep / lev
    p = lp_inverse(WB, 0, 0, D(0), side, n, ep, mmr, cs)
    cf = ep * (1 + mmr) / (1 + D(1) / lev) if side == 1 else ep * (1 - mmr) / (1 - D(1) / lev)
    print(f"{name}: WB={q(WB, '0.00000001')} coin, LP={q(p)} move={q((p / ep - 1) * 100, '0.01')}% "
          f"closed form={q(cf)} residual={q(check_inverse(WB, 0, 0, D(0), side, n, ep, mmr, cs, p), '0.0000000001')}")
n, cs, ep = D(10), D(100), D(100000)
WB = n * cs / ep
den = WB / cs - n / ep
print(f"C5 BTCUSD_PERP short 10 cont @100000 1x: denominator {den} -> no finite liquidation price")

print("== COIN-M cross, two BTC-margined contracts (wallet 0.05 BTC)")
WB = D("0.05")
cs = D(100)
P = dict(side=1, n=D(30), ep=D(100000), mp=D(97000), mmr=D("0.004"), cum=D(0))
Q = dict(side=-1, n=D(10), ep=D(102000), mp=D(97800), mmr=D("0.004"), cum=D(0))
for X in (P, Q):
    X["mm"] = X["n"] * cs / X["mp"] * X["mmr"] - X["cum"]
    X["upnl"] = X["side"] * X["n"] * cs * (1 / X["ep"] - 1 / X["mp"])
pP = lp_inverse(WB, Q["mm"], Q["upnl"], P["cum"], 1, P["n"], P["ep"], P["mmr"], cs)
print(f"  long PERP 30 cont LP={q(pP)} (short quarterly frozen at its mark) residual="
      f"{q(check_inverse(WB, Q['mm'], Q['upnl'], P['cum'], 1, P['n'], P['ep'], P['mmr'], cs, pP), '0.0000000001')}")
print(f"  uPnL PERP {q(P['upnl'], '0.00000001')} BTC, quarterly {q(Q['upnl'], '0.00000001')} BTC")

print("== Funding effect on the isolated long L1 (USD-M)")
n, ep, lev, mmr = D("0.010"), D(100000), D(10), D("0.004")
WB0 = n * ep / lev
rate = D("0.0001")
mark = D(100000)
for k in (0, 21, 90):
    wb_k = WB0 - k * n * mark * rate
    p = lp_linear(wb_k, 0, 0, D(0), 1, n, ep, mmr)
    print(f"  after {k} payments of 0.01%: WB={q(wb_k)} LP={q(p)}")
for cap in (D("0.003"), D("0.005"), D("0.02")):
    print(f"  one payment at cap {cap}: {q(n * mark * cap)} USDT = {q(n * mark * cap / WB0 * 100, '0.01')}% of the 10x margin")

print("== Fees (example rates 0.02% maker / 0.05% taker from the Binance fee FAQ, hypothetical)")
notional = D(1000)
mk, tk = D("0.0002"), D("0.0005")
print(f"  notional {notional}: round trip taker/taker {2 * notional * tk}, maker/taker {notional * (mk + tk)}; "
      f"taker/taker at 10x = {q(2 * notional * tk / (notional / 10) * 100, '0.01')}% of margin")
n, cs, px = D(10), D(100), D(10104)
print(f"  COIN-M FAQ check: 10 x 100 / 10104 = {q(n * cs / px, '0.00000001')} BTC, 0.05% = "
      f"{q(n * cs / px * D('0.0005'), '0.000000001')} BTC (FAQ 0.000049485)")

print("== Open-loss cost (Binance FAQ example 1)")
order, last, mark, qty, lev = D("9253.30"), D("9258.99"), D("9259.84"), D(1), D(20)
assume_short = max(last * D("1.0015"), mark, order)
im = assume_short * qty / lev
ol = qty * abs(min(D(0), -1 * (mark - order)))
print(f"  short: assuming {q(assume_short, '0.01')} IM {q(im, '0.01')} open loss {q(ol, '0.01')} cost {q(im + ol, '0.01')} "
      f"(FAQ 9272.88 / 463.64 / 6.54 / 470.18)")
print(f"  long: IM {q(order * qty / lev, '0.01')} open loss 0 (FAQ 462.66)")

print("== Leverage ceiling from a stop distance (linear long, cum 0): L <= 1/(MMR + (1-MMR)*d)")
for mmr in (D("0.004"), D("0.01"), D("0.025")):
    for d in (D("0.04"), D("0.10"), D("0.20")):
        print(f"  mmr {mmr} required liquidation distance {d}: L <= {q(1 / (mmr + (1 - mmr) * d), '0.01')}")

print("== COIN-M cross, second leg of the same example (short quarterly, long perp frozen at its mark)")
pQ = lp_inverse(WB, P["mm"], P["upnl"], Q["cum"], -1, Q["n"], Q["ep"], Q["mmr"], cs)
print(f"  short quarterly 10 cont LP={q(pQ)} residual="
      f"{q(check_inverse(WB, P['mm'], P['upnl'], Q['cum'], -1, Q['n'], Q['ep'], Q['mmr'], cs, pQ), '0.0000000001')}")
print("== COIN-M maintenance margin, Binance FAQ example: 100 cont BTCUSD at mark 25000, level 1 mmr 0.4% cum 0")
nn = D(100) * D(100) / D(25000)
print(f"  notional {nn} BTC, MM {nn * D('0.004')} BTC (FAQ 0.4 BTC and 0.0016 BTC)")
print("== COIN-M USD delta of a BTC-margined account: wallet W coin plus contracts")
W, P0 = D("0.05"), D(100000)
for side, n in ((0, D(0)), (-1, D(50)), (1, D(50))):
    delta_coin = W + side * n * D(100) / P0
    print(f"  wallet {W} BTC, side {side} {n} cont: USD delta = {q(delta_coin * P0, '0.01')} USD per 100% move "
          f"({q(delta_coin, '0.0001')} BTC)")
