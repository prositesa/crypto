"""Reviser: G7 KRAKEN golden table with f_v(KRAKEN) = 0.0010 (KRC-14/QR-09) and B = 3.
long: L <= floor(1/((B+1) d (1-m) + m)); short: floor(1/((B+1) d (1+m) + m)); cap min(50, floor(1/(2 MM))).
Also checks that every approved L leaves the exact isolated liquidation at least 3 d beyond the stop."""
from fractions import Fraction as F
from math import floor
FV = F(10, 10000)
def liq_dist(L, m, side):
    # isolated line, distance from entry as a fraction: long (1/L - m)/(1 - m); short (1/L - m)/(1 + m)
    return (F(1, L) - m) / ((1 - m) if side == 'long' else (1 + m))
worst = []
for MM in [F(5,1000), F(1,100), F(25,1000)]:
    m = MM + FV; cap = min(50, floor(1/(2*MM)))
    cells = []
    for bp in [30, 50, 100, 150, 200]:
        d = F(bp, 10000)
        Ll = min(cap, floor(1/(4*d*(1-m)+m))); Ls = min(cap, floor(1/(4*d*(1+m)+m)))
        cells.append(f"{Ll}/{Ls}")
    print(f"| {float(MM)*100:.1f} % | " + " | ".join(cells) + " |")
# property check over a fine grid
bad = 0
for MMb in range(5, 101):
    MM = F(MMb, 10000); m = MM + FV; cap = min(50, floor(1/(2*MM)))
    for bp in range(5, 501):
        d = F(bp, 10000)
        for side in ('long', 'short'):
            k = (1 - m) if side == 'long' else (1 + m)
            L = min(cap, floor(1/(4*d*k+m)))
            if L < 1: continue
            if liq_dist(L, m, side) - d < 3*d: bad += 1
print("cells violating 3 d:", bad)
