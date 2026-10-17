"""Proposed fix: the si unified bound with c_KRAKEN = F_V = 0.0010 in m_eff; check the 3d buffer on the Kraken isolated line
(m = MM + 0.0010, the plan's kraken_isolated_line) and print the golden table to replace KR15's."""
from fractions import Fraction as F
from math import floor
FV = F(10, 10000)
def S(MM, d, c):
    me = max(F(5, 1000), MM + c)
    if 4 * d >= 1: return 0
    return min(50, floor(1 / (2 * MM)), floor((1 - 4 * d) / (4 * d + me)))
bad = 0; worst = None
for MMb in range(50, 501, 5):
    MM = F(MMb, 10000)
    for bp in range(5, 2001):
        d = F(bp, 10000); L = S(MM, d, FV)
        if L < 1: continue
        m = MM + FV
        for k in (1 - m, 1 + m):
            dist = (F(1, L) - m) / k
            r = (dist - d) / d
            if worst is None or r < worst[0]: worst = (r, float(MM), bp, L)
            if dist < 4 * d: bad += 1
print('fixed bound: cells violating 3d:', bad, ' tightest beyond-stop multiple:', float(worst[0]), worst[1:])
print('| MM | d 0.3 % | d 0.5 % | d 1 % | d 1.5 % | d 2 % |')
for MMb in (50, 100, 250):
    MM = F(MMb, 10000)
    print(f"| {float(MM)*100} % | " + ' | '.join(str(S(MM, F(bp, 10000), FV)) for bp in (30, 50, 100, 150, 200)) + ' |')
