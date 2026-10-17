# Refuter scratch for QR-01: worst-case liquidation multiple under G7 (m=0.005) with Kraken's venue cap 1/IM (IM = 2*MM tier 1)
from fractions import Fraction as F
from math import floor
FT = F(5, 10000)   # plan's f_taker
FV = F(6, 10000)   # guard f_v
def g7(d): return min(50, floor(1 / (4 * d + F(5, 1000))))
def dl_long(L, m): return (F(1) / L - m) / (1 - m)
def dl_short(L, m): return (F(1) / L - m) / (1 + m)
for MM in [F(5,1000), F(1,100), F(2,100), F(25,1000), F(5,100), F(1,10)]:
    m = MM + FT
    cap = floor(1 / (2 * MM))
    worst = None
    for bp in range(5, 1001):  # d from 0.05% to 10%
        d = F(bp, 10000)
        L = min(g7(d), cap)
        r = min((dl_long(L, m) - d) / d, (dl_short(L, m) - d) / d)
        if worst is None or r < worst[0]:
            worst = (r, d, L)
    print(f"MM {float(MM)*100:.2f}% cap {cap}x: worst beyond-stop multiple {float(worst[0]):.2f} at d={float(worst[1])*100:.2f}% L={worst[2]}")
# Margin lost on liquidation (isolated) per 1 USD of planned stop loss, at G7 L vs rule L (alt MM 1%, d 1%)
d = F(1,100); m = F(1,100)+FT
Lg = g7(d); Lr = floor(1/(4*d*(1+m)+m))
print("alt d=1%: G7 L", Lg, "rule L", Lr, "margin/planned-loss at G7", float((F(1)/Lg)/d), "at rule", float((F(1)/Lr)/d))
# Proposed fix (guard m = MM+f_v, (1+m) form) vs core exact long line (m = MM + f_taker): where guard is stricter
diffs = []
for MM in [F(5,1000), F(1,100), F(25,1000)]:
    for bp in range(5, 501):
        d = F(bp, 10000)
        mc = MM + FT; mg = MM + FV
        Lc = min(50, floor(1/(4*d*(1-mc)+mc)), floor(1/(2*MM)))
        Lg2 = min(50, floor(1/(4*d*(1+mg)+mg)), floor(1/(2*MM)))
        if Lg2 < Lc: diffs.append((float(MM), float(d)*100, Lc, Lg2))
print("core-exact-long > guard-fix cases:", len(diffs), diffs[:6])
