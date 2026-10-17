"""Old-rule regression multiples (G7 m = 0.005) recomputed with the plan's F_V 0.0010 in the Kraken line."""
from fractions import Fraction as F
from math import floor
FV = F(10, 10000)
def old(d, MM): return min(50, floor(1 / (4 * d + F(5, 1000))), floor(1 / (2 * MM)))
for MM, bp, side in ((F(1,100), 37, 'short'), (F(25,1000), 112, 'short'), (F(25,1000), 100, 'long'), (F(25,1000), 100, 'short')):
    d = F(bp, 10000); L = old(d, MM)
    for fee in (F(5,10000), FV):
        m = MM + fee; k = (1 - m) if side == 'long' else (1 + m)
        dist = (F(1, L) - m) / k
        print(f"MM {float(MM)*100}% d {bp/100}% {side} L {L} fee {float(fee)}: liq {float((dist-d)/d):.2f}x d beyond the stop")
