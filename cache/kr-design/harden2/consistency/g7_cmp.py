"""Compare SAFE BOX G7 (si 4.5, round 1) with Kraken [J] G7 on Kraken's own liquidation model (kr 4.4).
Read-only arithmetic; no network."""
from fractions import Fraction as F
import math

B = 3
def sb_L(d, MM, c_v=F(0)):
    m_eff = max(F(5, 1000), MM + c_v)
    if (B + 1) * d >= 1:
        return 0
    return min(50, math.floor((1 - (B + 1) * d) / ((B + 1) * d + m_eff)))

def kr_L(d, MM, side, fv=F(1, 1000)):
    m = MM + fv
    x = 4 * d * (1 - m) + m if side == "long" else 4 * d * (1 + m) + m
    return min(50, math.floor(1 / x))

def beyond(L, d, m, side):
    # liquidation distance from entry, as a fraction of price, Kraken model LP=(Q*EP -/+ C)/(Q*(1 -/+ m))
    if L == 0:
        return None
    dist = (F(1, L) - m) / (1 - m) if side == "long" else (F(1, L) - m) / (1 + m)
    return dist / d - 1  # multiples of the stop distance beyond the stop

ftaker = F(5, 10000)  # Kraken published taker 5 bps (kr 4.5); kraken_isolated_line m = mmr + f_taker
worst = []
for MM in (F(5, 1000), F(1, 100), F(25, 1000), F(5, 100)):
    for dbp in range(10, 501, 1):  # d from 0.10 % to 5.00 %
        d = F(dbp, 10000)
        L = sb_L(d, MM)
        for side in ("long", "short"):
            b = beyond(L, d, MM + ftaker, side)
            if b is not None and b < B:
                worst.append((float(b), float(MM), float(d), side, L, kr_L(d, MM, side)))
worst.sort()
print("cells where SAFE BOX G7 (c_v=0 on Kraken) leaves liquidation < 3d beyond the stop on Kraken's model:", len(worst))
for row in worst[:8]:
    print("  beyond=%.3f d  MM=%.3f d=%.4f %s  L_SB=%d  L_KR[J]=%d" % row)
for MM, d in ((F(5,1000), F(5,1000)), (F(1,100), F(15,1000))):
    for side in ("long","short"):
        L = sb_L(d, MM); Lk = kr_L(d, MM, side)
        print("MM %.3f d %.4f %s: SB L=%d beyond=%.3f ; [J] L=%d beyond=%.3f" % (MM, d, side, L, beyond(L,d,MM+ftaker,side), Lk, beyond(Lk,d,MM+ftaker,side)))

print("\nWith Kraken's venue max floor(1/(2*MM)) applied to both (KR15 golden convention):")
worst2 = []
for MM in (F(5, 1000), F(75, 10000), F(1, 100), F(15, 1000), F(2, 100), F(25, 1000), F(5, 100)):
    vmax = math.floor(1 / (2 * MM))
    for dbp in range(10, 501, 1):
        d = F(dbp, 10000)
        L = min(vmax, sb_L(d, MM))
        for side in ("long", "short"):
            b = beyond(L, d, MM + ftaker, side)
            if b is not None and b < B:
                worst2.append((float(b), float(MM), float(d), side, L, min(vmax, kr_L(d, MM, side))))
worst2.sort()
print("cells below 3d:", len(worst2))
for row in worst2[:10]:
    print("  beyond=%.3f d  MM=%.4f d=%.4f %s  L_SB=%d  L_KR[J]=%d" % row)
