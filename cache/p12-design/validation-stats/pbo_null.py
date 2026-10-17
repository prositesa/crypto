"""Sampling distribution of the CSCV PBO on pure-noise trial matrices (null: no config has an edge)."""
import itertools, math, random, statistics, sys

def pbo(mat, S):
    T, N = len(mat), len(mat[0])
    blocks = [list(range(T))[i * T // S:(i + 1) * T // S] for i in range(S)]
    bs = [[sum(mat[i][j] for i in b) for j in range(N)] for b in blocks]
    bq = [[sum(mat[i][j] ** 2 for i in b) for j in range(N)] for b in blocks]
    bn = [len(b) for b in blocks]
    def sr(bset, j):
        n = sum(bn[b] for b in bset); s = sum(bs[b][j] for b in bset); q = sum(bq[b][j] for b in bset)
        m = s / n; v = q / n - m * m
        return m / math.sqrt(v) if v > 0 else 0.0
    bad = tot = 0
    for comb in itertools.combinations(range(S), S // 2):
        oos = [b for b in range(S) if b not in comb]
        isp = [sr(comb, j) for j in range(N)]
        star = max(range(N), key=lambda j: (isp[j], -j))
        oo = [sr(oos, j) for j in range(N)]
        rank = 1 + sum(1 for j in range(N) if oo[j] < oo[star])
        tot += 1; bad += rank / (N + 1) <= 0.5
    return bad / tot

N = int(sys.argv[1]) if len(sys.argv) > 1 else 81
rho = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
reps = 200
vals = []
for seed in range(reps):
    rng = random.Random(seed)
    mat = []
    for _ in range(365):
        common = rng.gauss(0, 1)
        mat.append([math.sqrt(rho) * common + math.sqrt(1 - rho) * rng.gauss(0, 1) for _ in range(N)])
    vals.append(pbo(mat, 12))
vals.sort()
print(f"N={N} rho={rho}: mean PBO {statistics.fmean(vals):.3f}; P(PBO<=0.20) {sum(v <= 0.20 for v in vals) / reps:.3f}; P(PBO<=0.10) {sum(v <= 0.10 for v in vals) / reps:.3f}; p10 {vals[20]:.3f} p50 {vals[100]:.3f} p90 {vals[180]:.3f}")
