"""Laptop timing of the validation kernels in pure Python (stdlib), to size the router budget."""
import itertools, math, random, statistics, time
rng = random.Random(3)
T, N, S = 365, 81, 12
mat = [[rng.gauss(0, 1) for _ in range(N)] for _ in range(T)]
blocks = [list(range(T))[i * T // S:(i + 1) * T // S] for i in range(S)]
# precompute per block sums and sums of squares per config: CSCV then costs O(C(S,S/2) * N)
t0 = time.perf_counter()
bs = [[sum(mat[i][j] for i in b) for j in range(N)] for b in blocks]
bq = [[sum(mat[i][j] ** 2 for i in b) for j in range(N)] for b in blocks]
bn = [len(b) for b in blocks]
lam = []
for comb in itertools.combinations(range(S), S // 2):
    oos = [b for b in range(S) if b not in comb]
    def sr(bset, j):
        n = sum(bn[b] for b in bset); s = sum(bs[b][j] for b in bset); q = sum(bq[b][j] for b in bset)
        m = s / n; v = q / n - m * m
        return m / math.sqrt(v) if v > 0 else 0.0
    isp = [sr(comb, j) for j in range(N)]
    star = max(range(N), key=lambda j: (isp[j], -j))
    oo = [sr(oos, j) for j in range(N)]
    rank = 1 + sum(1 for j in range(N) if oo[j] < oo[star])
    w = rank / (N + 1); lam.append(math.log(w / (1 - w)))
t1 = time.perf_counter()
print(f"CSCV S=12 (924 combos) N=81 T=365: {t1 - t0:.2f} s; PBO on pure noise {sum(1 for x in lam if x <= 0) / len(lam):.3f}")
x = [rng.gauss(0.1, 1.3) for _ in range(2000)]
t0 = time.perf_counter()
dds = []
for _ in range(5000):
    n = len(x); i = int(rng.random() * n); eq = peak = dd = 0.0
    for _k in range(n):
        eq += x[i]; peak = max(peak, eq); dd = max(dd, peak - eq)
        i = int(rng.random() * n) if rng.random() < 0.02 else (i + 1) % n
    dds.append(dd)
t1 = time.perf_counter()
dds.sort()
print(f"stationary bootstrap 5000 draws x 2000 episodes (b=50): {t1 - t0:.2f} s; p95 DD {dds[4750]:.1f} R")
