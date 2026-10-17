"""Scratch: check the 'reduce your chances' FAQ example 25edcd7f under candidate readings."""
from decimal import Decimal as D, getcontext
getcontext().prec = 50

def lp(wb, cum, side, pos, ep, mmr):
    return (wb + cum - side * pos * ep) / (pos * mmr - side * pos)

mmr = D("0.004")
q1 = D(1000) / D(50000)
print("ex1", lp(D(500), 0, 1, q1, D(50000), mmr))
q2 = D(1000) / D(45000)
q = q1 + q2
ep = D(2000) / q
print("ex2 wb500", lp(D(500), 0, 1, q, ep, mmr), "ep", ep)
# reading B: unrealized loss of the first leg taken out of the wallet? (1000*(45000-50000)/50000 = -100)
print("ex2 wb400", lp(D(400), 0, 1, q, ep, mmr))
# reading C: second leg entry computed as 2nd notional at 20x of 45,000 but wallet unchanged, mmr 0.5%
for m in ("0.004", "0.005", "0.0065", "0.01"):
    print("mmr", m, lp(D(500), 0, 1, q, ep, D(m)))
# solve wallet that gives 35857.67
target = D("35857.67")
wb = target * (q * mmr - q) + q * ep
print("implied wb", wb)
