"""SAFE BOX unified G7 bound with c_v = F_V (0.0010) for KRAKEN: golden table and 3d check on Kraken's model."""
from fractions import Fraction as F
import math
B = 3
FV = F(1, 1000)
ft = F(5, 10000)
def sb(d, MM, cv):
    m = max(F(5, 1000), MM + cv)
    return math.floor((1 - (B + 1) * d) / ((B + 1) * d + m))
def beyond(L, d, m, side):
    dist = (F(1, L) - m) / (1 - m) if side == "long" else (F(1, L) - m) / (1 + m)
    return dist / d - 1
bad = 0
for MM in (F(5,1000), F(75,10000), F(1,100), F(15,1000), F(2,100), F(25,1000), F(5,100)):
    vmax = math.floor(1 / (2 * MM))
    for dbp in range(10, 501):
        d = F(dbp, 10000)
        L = min(50, vmax, sb(d, MM, FV))
        if L < 1: continue
        for side in ("long", "short"):
            # Kraken's own model uses the real taker fee; test also with the 10 bps ceiling
            for fee in (ft, FV):
                if beyond(L, d, MM + fee, side) < B:
                    bad += 1
print("cells below 3d with c_v = F_V:", bad)
print("golden (one bound, both sides) MM x d:")
for MM in (F(5,1000), F(1,100), F(25,1000)):
    vmax = math.floor(1 / (2 * MM))
    print(" MM %.3f:" % MM, [min(50, vmax, sb(F(x,1000), MM, FV)) for x in (3, 5, 10, 15, 20)])
