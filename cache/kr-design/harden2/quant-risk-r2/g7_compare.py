"""Round-2 quant: G7 for KRAKEN as written in kr-design [J] versus the revised SAFE BOX G7 row (si-design 4.5 :600).
[J]: m = MM_tier + F_V (0.0010); long L <= min(50, vmax, floor(1/(4d(1-m)+m))); short floor(1/(4d(1+m)+m)).
si : m_eff = max(0.005, MMR_t + c_v), c_v = 0 off OKX; L <= min(50, floor((1-4d)/(4d+m_eff))).
vmax = floor(1/IM) with IM = 2 MM (LIVE: IM/MM = 2 on all 163 admitted).
Also the exact isolated line check: distance from entry (1/L - m)/(1 -/+ m) >= 4 d."""
from fractions import Fraction as F
from math import floor
FV = F(10, 10000)
def J(MM, d, side):
    m = MM + FV; k = (1 - m) if side == 'long' else (1 + m)
    return min(50, floor(1 / (2 * MM)), floor(1 / (4 * d * k + m)))
def S(MM, d):
    me = max(F(5, 1000), MM)
    if 4 * d >= 1: return 0
    return min(50, floor(1 / (2 * MM)), floor((1 - 4 * d) / (4 * d + me)))
def liq_ok(L, MM, d, side, fee):
    m = MM + fee; k = (1 - m) if side == 'long' else (1 + m)
    return (F(1, L) - m) / k >= 4 * d
print('MM    d%    [J] long/short   si   (si < [J] means a [J]-built core is refused CATEGORICALLY by an si-built guard; si > [J] the reverse)')
diff_lo = diff_hi = 0; ex = []
for MMb in (50, 100, 250, 500):
    MM = F(MMb, 10000)
    for bp in range(5, 1001, 1):
        d = F(bp, 10000)
        jl, js, s = J(MM, d, 'long'), J(MM, d, 'short'), S(MM, d)
        if s < max(jl, js): diff_lo += 1; ex.append(('si<J', float(MM), bp / 100, jl, js, s))
        if s > min(jl, js): diff_hi += 1; ex.append(('si>J', float(MM), bp / 100, jl, js, s))
print('cells (d 0.05..10 %, step 0.01 %) where si is stricter than [J] on some side:', diff_lo, '; where si is looser than [J] on some side:', diff_hi)
for kind in ('si<J', 'si>J'):
    sel = [e for e in ex if e[0] == kind]
    print(kind, 'examples:', sel[:4], '...', sel[-3:])
print()
print('Table at the KR15 golden points (MM, d): [J] long/short | si')
for MMb in (50, 100, 250):
    MM = F(MMb, 10000); row = []
    for bp in (30, 50, 100, 150, 200, 300, 400, 450):
        d = F(bp, 10000); row.append(f"d{bp/100}%: {J(MM,d,'long')}/{J(MM,d,'short')}|{S(MM,d)}")
    print(f"MM {float(MM)*100}%:", '  '.join(row))
# does si's bound keep the 3d buffer on the exact Kraken line (fee 0.0010 in m)?
bad = 0
for MMb in range(50, 501, 5):
    MM = F(MMb, 10000)
    for bp in range(5, 1001):
        d = F(bp, 10000); L = S(MM, d)
        if L >= 1:
            for side in ('long', 'short'):
                if not liq_ok(L, MM, d, side, FV): bad += 1
print('si bound with Kraken m = MM + 0.0010: cells violating the 3d buffer:', bad)
