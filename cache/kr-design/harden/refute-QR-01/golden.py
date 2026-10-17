from fractions import Fraction as F
from math import floor
FV = F(6, 10000)
def g7(d): return min(50, floor(1 / (4 * d + F(5, 1000))))
for MM in [F(5,1000), F(1,100), F(25,1000)]:
    m = MM + FV; cap = min(50, floor(1/(2*MM)))
    row = []
    for bp in [30, 50, 100, 150, 200]:
        d = F(bp, 10000)
        Ll = min(cap, floor(1/(4*d*(1-m)+m))); Ls = min(cap, floor(1/(4*d*(1+m)+m)))
        row.append(f"d {bp/100:.1f}%: long {Ll} short {Ls} (G7-old {min(cap,g7(d))})")
    print(f"MM {float(MM)*100:.1f}% cap {cap}: " + "; ".join(row))
