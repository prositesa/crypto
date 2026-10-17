"""Find a tiny CSCV example (3 configs x 4 blocks, integer block sums) with an exact PBO and no ties."""
import itertools, random
from fractions import Fraction
from math import log

def pbo(m):
    S = len(m[0]); N = len(m)
    out = []
    for comb in itertools.combinations(range(S), S // 2):
        oos = [b for b in range(S) if b not in comb]
        isp = [Fraction(sum(m[j][b] for b in comb), len(comb)) for j in range(N)]
        oosp = [Fraction(sum(m[j][b] for b in oos), len(oos)) for j in range(N)]
        if len(set(isp)) < N or len(set(oosp)) < N:
            return None
        star = max(range(N), key=lambda j: isp[j])
        rank = 1 + sum(1 for j in range(N) if oosp[j] < oosp[star])
        w = Fraction(rank, N + 1)
        out.append((comb, star, rank, w))
    return Fraction(sum(1 for *_, w in out if w <= Fraction(1, 2)), len(out)), out

rng = random.Random(5)
for _ in range(200000):
    m = [[rng.randint(-3, 3) for _ in range(4)] for _ in range(3)]
    r = pbo(m)
    if r and r[0] == Fraction(2, 3):
        print(m); print(r[0])
        for row in r[1]: print(row)
        break
